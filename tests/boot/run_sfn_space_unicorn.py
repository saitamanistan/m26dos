#!/usr/bin/env python3
"""Regression test for space-padded 8.3 SFN filenames (e.g. Turbo C++ INSTALL.EXE).

Verifies that INT 21h AH=3Dh (Open) and AH=43h (Get Attr) handle space-padded
8.3 paths such as "INCLUDE .ZIP" and "TCHELP  .ZIP" without truncating at the
first space before '.'.
"""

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

ASM_SRC = r"""bits 16
cpu 8086
org 0x0100

start:
    ; 1) Open "INCLUDE .ZIP" (7 chars + 1 space)
    mov ax, 0x3D00
    mov dx, fn_inc
    int 0x21
    jc .fail_open1
    mov bx, ax
    mov ah, 0x3F
    mov cx, 8
    mov dx, buf
    int 0x21
    jc .fail_read1
    cmp ax, 6
    jne .fail_read1
    cmp word [buf], 'IN'
    jne .fail_read1
    mov ah, 0x3E
    int 0x21
    jc .fail_open1

    ; 2) Open "TCHELP  .ZIP" (6 chars + 2 spaces)
    mov ax, 0x3D00
    mov dx, fn_hlp
    int 0x21
    jc .fail_open2
    mov bx, ax
    mov ah, 0x3F
    mov cx, 8
    mov dx, buf
    int 0x21
    jc .fail_read2
    cmp ax, 6
    jne .fail_read2
    cmp word [buf], 'HL'
    jne .fail_read2
    mov ah, 0x3E
    int 0x21
    jc .fail_open2

    ; 3) Get Attr (AH=4300h) on "INCLUDE .ZIP"
    mov ax, 0x4300
    mov dx, fn_inc
    int 0x21
    jc .fail_attr

    mov ah, 0x09
    mov dx, msg_ok
    int 0x21
    mov ax, 0x4C00
    int 0x21

.fail_open1: mov dx, f_open1; jmp .die
.fail_read1: mov dx, f_read1; jmp .die
.fail_open2: mov dx, f_open2; jmp .die
.fail_read2: mov dx, f_read2; jmp .die
.fail_attr:  mov dx, f_attr;  jmp .die
.die:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

fn_inc:  db "INCLUDE .ZIP", 0
fn_hlp:  db "TCHELP  .ZIP", 0
msg_ok:  db "SFNSPC:PASS", 13, 10, "$"
f_open1: db "SFNSPC:FAIL_OPEN1", 13, 10, "$"
f_read1: db "SFNSPC:FAIL_READ1", 13, 10, "$"
f_open2: db "SFNSPC:FAIL_OPEN2", 13, 10, "$"
f_read2: db "SFNSPC:FAIL_READ2", 13, 10, "$"
f_attr:  db "SFNSPC:FAIL_ATTR", 13, 10, "$"
buf:     times 16 db 0
"""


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
        asm = tmp_path / "sfnspc.asm"
        com = tmp_path / "SFNSPC.COM"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, com)

        fx = tmp_path / "test.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        inject_file(data, fat, root, b"SFNSPC  COM", com.read_bytes())
        inject_file(data, fat, root, b"INCLUDE ZIP", b"INC_OK")
        inject_file(data, fat, root, b"TCHELP  ZIP", b"HLP_OK")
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

        send_text(machine, bios_harness, "sfnspc\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "SFNSPC:" in t, 20_000_000)
        if not ok:
            print("FAIL: SFNSPC did not print result")
            return 1
        if "SFNSPC:PASS" in text:
            print("PASS: SFNSPC:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "SFNSPC:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
