#!/usr/bin/env python3
"""SPEC-0051 regression test: INT 33h is initialized to a safe IRET stub."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "boot"))
import run_4b01_mz_unicorn as h  # noqa: E402

DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)
PROMPT = "A:\\>"

TEST_ASM = r"""bits 16
cpu 8086
org 0x0100

start:
    ; Verify IVT 33h (0000:00CCh) is non-zero
    xor ax, ax
    mov es, ax
    mov ax, [es:0x33 * 4]
    or ax, [es:0x33 * 4 + 2]
    jz .fail_vec

    ; Call INT 33h AX=0000h (mouse reset) - must return safely with AX=0000h
    xor ax, ax
    int 0x33
    test ax, ax
    jnz .fail_ax

    mov ah, 0x09
    mov dx, msg_ok
    int 0x21
    mov ax, 0x4C00
    int 0x21

.fail_vec:
    mov dx, f_vec
    jmp .die
.fail_ax:
    mov dx, f_ax
.die:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

msg_ok: db "INT33:PASS", 13, 10, "$"
f_vec:  db "INT33:FAIL_VEC", 13, 10, "$"
f_ax:   db "INT33:FAIL_AX", 13, 10, "$"
"""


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
        asm = tmp_path / "int33t.asm"
        com = tmp_path / "INT33T.COM"
        asm.write_text(TEST_ASM, encoding="ascii")
        h.run_nasm(asm, com)

        fx = tmp_path / "test.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        h.inject_file(data, fat, root, b"INT33T  COM", com.read_bytes())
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

        _, _, ok = h.run_until(machine, bios_harness, lambda t: PROMPT in t, 15_000_000)
        if not ok:
            print("FAIL: did not reach prompt")
            return 1

        h.send_text(machine, bios_harness, "int33t\r")
        text, _, ok = h.run_until(machine, bios_harness, lambda t: "INT33:" in t, 15_000_000)
        if not ok:
            print("FAIL: INT33T did not print result")
            return 1
        if "INT33:PASS" in text:
            print("PASS: INT33:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "INT33:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
