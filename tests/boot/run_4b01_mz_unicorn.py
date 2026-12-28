#!/usr/bin/env python3
"""SPEC-0050 regression test: INT 21h AX=4B01h loads & relocates MZ .EXE without executing."""

import argparse
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)
PROMPT = "A:\\>"

# Parent .COM: shrink PSP, call AX=4B01h on TEST.EXE, verify CS:IP/SS:SP/reloc/PSP
PARENT_ASM = r"""bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop es
    mov ah, 0x4A
    mov bx, 0x0200
    int 0x21
    jc .fail_resize

    ; Set cmdline ptr in param block
    mov word [pb_cmd_off], cmdline
    mov [pb_cmd_seg], cs

    mov ax, 0x4B01
    mov dx, exe_name
    push cs
    pop es
    mov bx, pb
    int 0x21
    jc .fail_4b01

    ; Verify AH=51h returns child_psp (non-zero, != CS)
    mov ah, 0x51
    int 0x21
    mov ax, cs
    cmp bx, ax
    je .fail_psp
    mov [child_psp], bx

    ; Verify child PSP[0000] == 0x20CD
    mov es, bx
    cmp word [es:0x0000], 0x20CD
    jne .fail_psp

    ; Verify IP == 0x0005, SP == 0x0400
    cmp word [pb + 0x12], 0x0005
    jne .fail_ip
    cmp word [pb + 0x0E], 0x0400
    jne .fail_sp

    ; image_seg = child_psp + 0x10 (MZ header stripped per MS-DOS contract)
    mov ax, [child_psp]
    add ax, 0x0010
    mov [img_seg], ax

    ; Verify CS == image_seg + e_cs(0x0001)
    mov dx, ax
    inc dx
    cmp [pb + 0x14], dx
    jne .fail_cs

    ; Verify SS == image_seg + e_ss(0x0002)
    mov dx, ax
    add dx, 2
    cmp [pb + 0x10], dx
    jne .fail_ss

    ; Verify relocation applied at image_seg:0001 == image_seg
    mov es, ax
    cmp [es:0x0001], ax
    jne .fail_reloc

    mov ah, 0x09
    mov dx, msg_ok
    int 0x21
    mov ax, 0x4C00
    int 0x21

.fail_resize:
    mov dx, f_resize
    jmp .die
.fail_4b01:
    mov dx, f_4b01
    jmp .die
.fail_psp:
    mov dx, f_psp
    jmp .die
.fail_ip:
    mov dx, f_ip
    jmp .die
.fail_sp:
    mov dx, f_sp
    jmp .die
.fail_cs:
    mov dx, f_cs
    jmp .die
.fail_ss:
    mov dx, f_ss
    jmp .die
.fail_reloc:
    mov dx, f_reloc
.die:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

exe_name:  db "TEST.EXE", 0
cmdline:   db 0, 13
pb:
    dw 0
pb_cmd_off: dw 0
pb_cmd_seg: dw 0
    dd 0, 0
    dw 0, 0, 0, 0
child_psp: dw 0
img_seg:   dw 0
msg_ok:    db "L4B01MZ:PASS", 13, 10, "$"
f_resize:  db "L4B01MZ:FAIL_RESIZE", 13, 10, "$"
f_4b01:    db "L4B01MZ:FAIL_4B01", 13, 10, "$"
f_psp:     db "L4B01MZ:FAIL_PSP", 13, 10, "$"
f_ip:      db "L4B01MZ:FAIL_IP", 13, 10, "$"
f_sp:      db "L4B01MZ:FAIL_SP", 13, 10, "$"
f_cs:      db "L4B01MZ:FAIL_CS", 13, 10, "$"
f_ss:      db "L4B01MZ:FAIL_SS", 13, 10, "$"
f_reloc:   db "L4B01MZ:FAIL_RELOC", 13, 10, "$"
"""


def build_test_exe() -> bytes:
    code = bytearray(0x40)
    code[0] = 0xB8               # mov ax, imm16 (reloc @ 0000:0001)
    code[1:3] = b"\x00\x00"
    hdr = bytearray(0x20)
    hdr[0:2] = b"MZ"
    total = len(hdr) + len(code)
    struct.pack_into("<H", hdr, 0x02, total % 512)
    struct.pack_into("<H", hdr, 0x04, (total + 511) // 512)
    struct.pack_into("<H", hdr, 0x06, 1)        # e_crlc = 1
    struct.pack_into("<H", hdr, 0x08, 2)        # e_cparhdr = 2 (0x20)
    struct.pack_into("<H", hdr, 0x0E, 0x0002)   # e_ss
    struct.pack_into("<H", hdr, 0x10, 0x0400)   # e_sp
    struct.pack_into("<H", hdr, 0x14, 0x0005)   # e_ip
    struct.pack_into("<H", hdr, 0x16, 0x0001)   # e_cs
    struct.pack_into("<H", hdr, 0x18, 0x1C)     # e_lfarlc
    struct.pack_into("<HH", hdr, 0x1C, 1, 0)    # reloc 0000:0001
    return bytes(hdr) + bytes(code)


def run_nasm(src: Path, dst: Path) -> None:
    if os.name == "nt":
        def wsl_path(p: Path) -> str:
            s = str(p.resolve())
            return f"/mnt/{s[0].lower()}{s[2:].replace(os.sep, '/')}"
        cmd = ["wsl", "nasm", "-f", "bin", wsl_path(src), "-o", wsl_path(dst)]
    else:
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
    subprocess.run(cmd, check=True)


def set_fat12(fat: bytearray, cluster: int, val: int) -> None:
    off = cluster + (cluster >> 1)
    if cluster & 1:
        fat[off] = (fat[off] & 0x0F) | ((val << 4) & 0xF0)
        fat[off + 1] = (val >> 4) & 0xFF
    else:
        fat[off] = val & 0xFF
        fat[off + 1] = (fat[off + 1] & 0xF0) | ((val >> 8) & 0x0F)


def find_free_cluster(fat: bytes, start: int = 2) -> int:
    for c in range(start, 1200):
        off = c + (c >> 1)
        val = struct.unpack_from("<H", fat, off)[0]
        val = (val >> 4) if (c & 1) else (val & 0x0FFF)
        if val == 0:
            return c
    raise RuntimeError("no free cluster")


def inject_file(data: bytearray, fat: bytearray, root: bytearray, name11: bytes, content: bytes):
    bps = 1024
    data_off = 11 * bps
    c = find_free_cluster(fat)
    set_fat12(fat, c, 0x0FFF)
    data[data_off + (c - 2) * bps : data_off + (c - 2) * bps + len(content)] = content
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c)
    struct.pack_into("<I", ent, 28, len(content))
    root[slot * 32 : (slot + 1) * 32] = ent


def screen_text(machine) -> str:
    raw = bytes(machine.uc.mem_read(0xA0000, 80 * 25 * 2))
    return "".join(chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " " for i in range(2000))


def run_slice(machine, bios_harness, budget: int):
    cs = machine.uc.reg_read(bios_harness.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bios_harness.UC_X86_REG_IP)
    if machine.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    machine.run(cs, ip, budget=budget)


def run_until(machine, bios_harness, done, limit: int, slice_budget: int = 500_000):
    total = 0
    while total < limit:
        text = screen_text(machine)
        if done(text):
            return text, total, True
        run_slice(machine, bios_harness, slice_budget)
        total += slice_budget
    return screen_text(machine), total, False


def send_text(machine, bios_harness, s: str):
    for ch in s:
        for make in bios_harness._key_bytes(ch):
            machine.kbd_rx += bytes([make])
            machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, bios_harness, 100_000)
        run_slice(machine, bios_harness, 250_000)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bios-dir", default=str(DEFAULT_BIOS_DIR))
    ap.add_argument("--image", default=str(ROOT / "build" / "m26dos-boot.img"))
    args = ap.parse_args()

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    work_dir = ROOT / "build" / "tests"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        tmp_path = Path(tmp)
        asm = tmp_path / "l4b01mz.asm"
        com = tmp_path / "L4B01MZ.COM"
        asm.write_text(PARENT_ASM, encoding="ascii")
        run_nasm(asm, com)

        fx = tmp_path / "test.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        inject_file(data, fat, root, b"L4B01MZ COM", com.read_bytes())
        inject_file(data, fat, root, b"TEST    EXE", build_test_exe())
        data[bps : 3 * bps] = fat
        data[3 * bps : 5 * bps] = fat
        data[5 * bps : 11 * bps] = root
        fx.write_bytes(data)

        banks = bios_harness.load_banks(str(banks_dir))
        machine = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(fx)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        machine.run(0xFFFF, 0x0000, budget=1_000_000)

        _, _, ok = run_until(machine, bios_harness, lambda t: PROMPT in t, 15_000_000)
        if not ok:
            print("FAIL: did not reach prompt")
            return 1

        send_text(machine, bios_harness, "l4b01mz\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "L4B01MZ:" in t, 20_000_000)
        if not ok:
            print("FAIL: L4B01MZ did not print result")
            return 1
        if "L4B01MZ:PASS" in text:
            print("PASS: L4B01MZ:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "L4B01MZ:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
