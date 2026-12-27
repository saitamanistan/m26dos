#!/usr/bin/env python3
"""SPEC-0047 / Issue #16 test: INT 21h AH=5Ch record lock/unlock tracking.

Asserts:
  1) Lock handle 5 offset 10 len 20 -> CF=0
  2) Overlapping lock handle 5 offset 15 len 10 -> CF=1, AX=0021h (lock violation)
  3) Non-overlapping lock handle 5 offset 30 len 10 -> CF=0
  4) Unlock handle 5 offset 10 len 20 -> CF=0
  5) Re-lock handle 5 offset 10 len 20 -> CF=0
  6) Unlock non-existent region -> CF=1, AX=0021h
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
    ; 1) Lock [10, 30) -> CF=0
    mov ax, 0x5C00
    mov bx, 5
    xor cx, cx
    mov dx, 10
    xor si, si
    mov di, 20
    int 0x21
    jc fail_1

    ; 2) Overlapping lock [15, 25) -> CF=1, AX=0x0021
    mov ax, 0x5C00
    mov bx, 5
    xor cx, cx
    mov dx, 15
    xor si, si
    mov di, 10
    int 0x21
    jnc fail_2
    cmp ax, 0x0021
    jne fail_2

    ; 3) Non-overlapping lock [30, 40) -> CF=0
    mov ax, 0x5C00
    mov bx, 5
    xor cx, cx
    mov dx, 30
    xor si, si
    mov di, 10
    int 0x21
    jc fail_3

    ; 4) Unlock [10, 30) -> CF=0
    mov ax, 0x5C01
    mov bx, 5
    xor cx, cx
    mov dx, 10
    xor si, si
    mov di, 20
    int 0x21
    jc fail_4

    ; 5) Re-lock [10, 30) -> CF=0
    mov ax, 0x5C00
    mov bx, 5
    xor cx, cx
    mov dx, 10
    xor si, si
    mov di, 20
    int 0x21
    jc fail_5

    ; 6) Unlock unknown [99, 109) -> CF=1, AX=0x0021
    mov ax, 0x5C01
    mov bx, 5
    xor cx, cx
    mov dx, 99
    xor si, si
    mov di, 10
    int 0x21
    jnc fail_6
    cmp ax, 0x0021
    jne fail_6

    mov dx, msg_ok
    jmp done

fail_1: mov dx, msg_f1
    jmp done
fail_2: mov dx, msg_f2
    jmp done
fail_3: mov dx, msg_f3
    jmp done
fail_4: mov dx, msg_f4
    jmp done
fail_5: mov dx, msg_f5
    jmp done
fail_6: mov dx, msg_f6

done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

msg_ok: db "LOCK5C:PASS", 0x0D, 0x0A, "$"
msg_f1: db "LOCK5C:FAIL1", 0x0D, 0x0A, "$"
msg_f2: db "LOCK5C:FAIL2", 0x0D, 0x0A, "$"
msg_f3: db "LOCK5C:FAIL3", 0x0D, 0x0A, "$"
msg_f4: db "LOCK5C:FAIL4", 0x0D, 0x0A, "$"
msg_f5: db "LOCK5C:FAIL5", 0x0D, 0x0A, "$"
msg_f6: db "LOCK5C:FAIL6", 0x0D, 0x0A, "$"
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
        asm = tmp_path / "lock5c.asm"
        com = tmp_path / "LOCK5C.COM"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, com)

        fx = tmp_path / "m26dos-lock5c.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off:fat2_off])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"LOCK5C  COM", com.read_bytes())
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

        send_text(machine, bios_harness, "lock5c\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "LOCK5C:" in t, 10_000_000)
        if not ok:
            print("FAIL: LOCK5C did not print result")
            return 1
        if "LOCK5C:PASS" in text:
            print("PASS: LOCK5C:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "LOCK5C:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
