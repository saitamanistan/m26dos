#!/usr/bin/env python3
"""SPEC-0002 boot smoke test for m26dos using pc98-clean-bios's Unicorn harness.

Usage:
    PC98_CLEAN_BIOS_DIR=../pc98-clean-bios python tests/boot/run_boot_unicorn.py \
        [--banks DIR] [--image IMG] [--expect TEXT] [--max-instructions N]
"""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)


def screen_text(machine):
    if hasattr(machine, "screen_text"):
        return machine.screen_text()
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(
        chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
        for i in range(2000)
    )


def run_slice(machine, bios_harness, budget):
    cs = machine.uc.reg_read(bios_harness.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bios_harness.UC_X86_REG_IP)
    if machine.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        # HLT reached; stop cleanly instead of advancing past CLI; HLT.
        return False
    machine.run(cs, ip, budget=budget)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--bios-dir",
        default=str(DEFAULT_BIOS_DIR),
        help="path to pc98-clean-bios checkout (or set PC98_CLEAN_BIOS_DIR)",
    )
    ap.add_argument(
        "--banks",
        default=None,
        help="directory with pc98bank0-7.bin (default: <bios-dir>/build/banks)",
    )
    ap.add_argument(
        "--image",
        default=str(ROOT / "build" / "m26dos-boot.img"),
        help="2HD raw floppy image to boot",
    )
    ap.add_argument(
        "--expect",
        default="m26dos",
        help="substring expected on the 80x25 TVRAM screen",
    )
    ap.add_argument(
        "--max-instructions",
        type=int,
        default=40_000_000,
        help="instruction budget (default: 40M)",
    )
    args = ap.parse_args()

    bios_dir = Path(args.bios_dir)
    banks_dir = Path(args.banks) if args.banks else bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"

    image_path = Path(args.image)
    if not image_path.exists():
        print(f"FAIL: boot image not found: {image_path}")
        return 1

    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    banks = bios_harness.load_banks(str(banks_dir))
    if banks is None:
        print(f"FAIL: no complete bank set in {banks_dir}")
        return 1

    if hasattr(bios_harness.Machine, "load_fd_file"):
        machine = bios_harness.Machine(
            banks, media=None, gdc_vsync=True, gdc_vsync_period=200
        )
        machine.load_fd_file(str(image_path))
    else:
        media = bios_harness.load_raw_fd(str(image_path))
        machine = bios_harness.Machine(
            banks, media=media, gdc_vsync=True, gdc_vsync_period=200
        )

    # Reset entry point: FFFF:0000
    machine.run(0xFFFF, 0x0000, budget=1_000_000)

    total = 1_000_000
    slice_budget = 1_000_000
    text = screen_text(machine)
    while total < args.max_instructions:
        if args.expect in text:
            print(f"PASS: found {args.expect!r} after <= {total:,} instructions")
            for row in range(5):
                line = text[row * 80 : (row + 1) * 80].rstrip()
                if line:
                    print(f"  [{row:02d}] {line}")
            return 0
        progressed = run_slice(machine, bios_harness, slice_budget)
        text = screen_text(machine)
        total += slice_budget
        if not progressed:
            break

    print(f"FAIL: {args.expect!r} not found within {total:,} instructions")
    for row in range(8):
        line = text[row * 80 : (row + 1) * 80].rstrip()
        if line:
            print(f"  [{row:02d}] {line}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
