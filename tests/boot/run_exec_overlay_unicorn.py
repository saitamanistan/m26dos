#!/usr/bin/env python3
"""SPEC-0050 / Issue #10 test: INT 21h AX=4B01h (load only) & AX=4B03h (overlay).

Asserts:
  1) Create "OVL.BIN" with known 12-byte payload "OVERLAY-DATA"
  2) Allocate 0x0100 paras -> load_seg; call AX=4B03h -> verify [load_seg:0000] == "OVERLAY-DATA"
  3) Call AX=4B03h on missing file -> CF=1, AX=0002h
  4) Call AX=4B01h on "OVL.BIN" -> CF=0, returns CS:IP = seg:0100 and [seg:0100] == "OVERLAY-DATA"
"""

import argparse
import os
import shutil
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

ASM_SRC = r"""
bits 16
org 0x0100

start:
    push ds
    pop es

    ; 1) Create OVL.BIN with 12-byte payload
    mov ah, 0x3C
    xor cx, cx
    mov dx, fname
    int 0x21
    jc fail_1
    mov bx, ax
    push bx
    mov ah, 0x40
    mov cx, 12
    mov dx, payload
    int 0x21
    jc fail_1
    pop bx
    mov ah, 0x3E
    int 0x21

    ; 2) Allocate segment and call AX=4B03h Load Overlay
    mov ah, 0x48
    mov bx, 0x0100
    int 0x21
    jc fail_2
    mov [ovl_seg], ax
    mov [ovl_pb + 0], ax
    mov [ovl_pb + 2], ax

    mov ax, 0x4B03
    mov dx, fname
    push cs
    pop es
    mov bx, ovl_pb
    int 0x21
    jc fail_2

    ; Verify payload at ovl_seg:0000
    mov es, [ovl_seg]
    xor di, di
    mov si, payload
    mov cx, 12
    repe cmpsb
    jne fail_2

    ; 3) AX=4B03h on missing file -> CF=1, AX=0x0002
    mov ax, 0x4B03
    mov dx, nofile
    push cs
    pop es
    mov bx, ovl_pb
    int 0x21
    jnc fail_3
    cmp ax, 0x0002
    jne fail_3

    ; 4) AX=4B01h Load only -> returns CS:IP = seg:0100, payload at seg:0100
    mov ax, 0x4B01
    mov dx, fname
    push cs
    pop es
    mov bx, l01_pb
    int 0x21
    jc fail_4
    cmp word [l01_pb + 0x12], 0x0100
    jne fail_4
    mov ax, [l01_pb + 0x14]
    test ax, ax
    jz fail_4
    mov es, ax
    mov di, 0x0100
    mov si, payload
    mov cx, 12
    repe cmpsb
    jne fail_4

    ; Free overlay seg & delete OVL.BIN
    mov es, [ovl_seg]
    mov ah, 0x49
    int 0x21
    mov ah, 0x41
    mov dx, fname
    int 0x21

    mov dx, msg_ok
    jmp done

fail_1: mov dx, msg_f1
    jmp done
fail_2: mov dx, msg_f2
    jmp done
fail_3: mov dx, msg_f3
    jmp done
fail_4: mov dx, msg_f4

done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

fname:   db "OVL.BIN", 0
nofile:  db "NO_OVL.BIN", 0
payload: db "OVERLAY-DATA"
ovl_seg: dw 0
ovl_pb:  times 4 db 0
l01_pb:  times 22 db 0
msg_ok:  db "EXEC4B:PASS", 0x0D, 0x0A, "$"
msg_f1:  db "EXEC4B:FAIL1", 0x0D, 0x0A, "$"
msg_f2:  db "EXEC4B:FAIL2", 0x0D, 0x0A, "$"
msg_f3:  db "EXEC4B:FAIL3", 0x0D, 0x0A, "$"
msg_f4:  db "EXEC4B:FAIL4", 0x0D, 0x0A, "$"
"""


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
    elif shutil.which("wsl"):
        cmd = ["wsl", "nasm", "-f", "bin", src.relative_to(ROOT).as_posix(), "-o", dst.relative_to(ROOT).as_posix()]
    else:
        raise RuntimeError("nasm not found")
    subprocess.run(cmd, cwd=ROOT, check=True)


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
    raw = machine.uc.mem_read(0xA0000, 0x4000)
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
        asm = tmp_path / "exec4b.asm"
        com = tmp_path / "EXEC4B.COM"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, com)

        fx = tmp_path / "m26dos-exec4b.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off:fat2_off])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"EXEC4B  COM", com.read_bytes())
        data[fat1_off:fat2_off] = fat
        data[fat2_off : fat2_off + 2 * bps] = fat
        data[root_off : root_off + 6 * bps] = root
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

        send_text(machine, bios_harness, "exec4b\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "EXEC4B:" in t, 10_000_000)
        if not ok:
            print("FAIL: EXEC4B did not print result")
            return 1
        if "EXEC4B:PASS" in text:
            print("PASS: EXEC4B:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "EXEC4B:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
