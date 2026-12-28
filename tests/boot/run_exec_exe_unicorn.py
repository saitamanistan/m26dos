#!/usr/bin/env python3
"""SPEC-0028 INT 21h AX=4B00h MZ .EXE child execution test."""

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


def build_child_exe() -> bytes:
    """Minimal MZ .EXE with 1 reloc; prints 'CHILD-EXE!' and exits with 0x55."""
    code = bytearray([
        0xB8, 0x00, 0x00,       # mov ax, <image_seg> (reloc @ +1)
        0x8E, 0xD8,             # mov ds, ax
        0xB4, 0x09,             # mov ah, 09h
        0xBA, 0x10, 0x00,       # mov dx, 0010h
        0xCD, 0x21,             # int 21h
        0xB8, 0x55, 0x4C,       # mov ax, 4C55h
        0xCD, 0x21,             # int 21h
    ])
    while len(code) < 0x10:
        code.append(0)
    code.extend(b"CHILD-EXE!\r\n$")
    hdr = bytearray(0x20)
    hdr[0:2] = b"MZ"
    struct.pack_into("<H", hdr, 0x02, (len(hdr) + len(code)) % 512)
    struct.pack_into("<H", hdr, 0x04, (len(hdr) + len(code) + 511) // 512)
    struct.pack_into("<H", hdr, 0x06, 1)       # e_crlc = 1
    struct.pack_into("<H", hdr, 0x08, 2)       # e_cparhdr = 2 (0x20)
    struct.pack_into("<H", hdr, 0x0E, 0)       # e_ss
    struct.pack_into("<H", hdr, 0x10, 0x0400)  # e_sp
    struct.pack_into("<H", hdr, 0x14, 0)       # e_ip
    struct.pack_into("<H", hdr, 0x16, 0)       # e_cs
    struct.pack_into("<H", hdr, 0x18, 0x1C)    # e_lfarlc
    struct.pack_into("<HH", hdr, 0x1C, 1, 0)   # reloc 0000:0001
    return bytes(hdr) + bytes(code)


def build_parent_com() -> bytes:
    # Assemble using nasm inline via temp file
    asm = """bits 16
cpu 8086
org 0x0100
start:
    jmp main
times 0x0100 - ($ - $$) db 0
res_cf:    db 0
res_rc:    dw 0
res_magic: dw 0
main:
    push es
    mov ax, cs
    mov es, ax
    mov ah, 0x4A
    mov bx, 0x0100
    int 0x21
    pop es
    ; Write canary in last paragraph of parent block (CS+0x00FF:0000)
    ; Child MCB MUST NOT overwrite it (Issue #71 / UNZIP crash)
    push es
    mov ax, cs
    add ax, 0x00FF
    mov es, ax
    mov word [es:0x0000], 0xBEEF
    mov word [es:0x000E], 0xCAFE
    pop es
    mov [pb_cmd_seg], cs
    mov word [pb_cmd_off], cmdline
    mov ax, 0x4B00
    mov dx, fn_exe
    push cs
    pop es
    mov bx, param_blk
    int 0x21
    mov byte [res_cf], 0
    jnc .ok
    mov byte [res_cf], 1
    jmp .done
.ok:
    ; Verify parent tail canary was preserved across child exec
    push es
    mov ax, cs
    add ax, 0x00FF
    mov es, ax
    cmp word [es:0x0000], 0xBEEF
    jne .canary_bad
    cmp word [es:0x000E], 0xCAFE
    jne .canary_bad
    pop es
    mov ah, 0x4D
    int 0x21
    mov [res_rc], ax
    mov dx, msg_back
    mov ah, 0x09
    int 0x21
    jmp .done
.canary_bad:
    pop es
    mov byte [res_cf], 2
.done:
    mov word [res_magic], 0xC0D8
    mov ax, 0x4C00
    int 0x21
fn_exe:   db "CHILDX.EXE", 0
cmdline:  db 0, 0x0D
msg_back: db "EXE-PARENT-BACK", 0x0D, 0x0A, '$'
param_blk:
    dw 0
pb_cmd_off: dw 0
pb_cmd_seg: dw 0
    dd 0
    dd 0
"""
    src = ROOT / "build" / "_par_exe.asm"
    out = ROOT / "build" / "_par_exe.com"
    src.write_text(asm, encoding="utf-8")
    res = subprocess.run(
        ["wsl", "nasm", "-f", "bin", "build/_par_exe.asm", "-o", "build/_par_exe.com"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"nasm failed:\n{res.stderr}")
    return out.read_bytes()


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(
        chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
        for i in range(2000)
    )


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

    par_com = build_parent_com()
    child_exe = build_child_exe()

    with tempfile.TemporaryDirectory() as tmp:
        fx = Path(tmp) / "m26dos-exec-exe.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"PAREXE  COM", par_com)
        inject_file(data, fat, root, b"CHILDX  EXE", child_exe)
        data[fat1_off : fat1_off + len(fat)] = fat
        data[fat2_off : fat2_off + len(fat)] = fat
        data[root_off : root_off + len(root)] = root
        fx.write_bytes(data)

        banks = bios_harness.load_banks(str(banks_dir))
        m = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(fx)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.run(0xFFFF, 0x0000, budget=1_000_000)
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 15_000_000)
        assert ok, "prompt not reached"

        send_text(m, bios_harness, "PAREXE\r")
        text, _, ok = run_until(
            m,
            bios_harness,
            lambda t: "EXE-PARENT-BACK" in t and t.count(PROMPT) >= 2 and struct.unpack("<H", m.uc.mem_read(0xA03, 2))[0] == 0xC0D8,
            25_000_000,
        )
        assert ok, f"PAREXE did not complete:\n{text}"
        assert "CHILD-EXE!" in text, f"CHILD-EXE! not printed:\n{text}"
        cf, rc, magic = struct.unpack("<BHH", m.uc.mem_read(0xA00, 5))
        assert cf == 0 and (rc & 0xFF) == 0x55 and magic == 0xC0D8
        print("PASS: SPEC-0028 INT 21h AX=4B00h MZ .EXE child (CHILD-EXE!, EXE-PARENT-BACK, rc=0x55)!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
