#!/usr/bin/env python3
"""SPEC memory-map test: verify kernel relocates to HMA (ext_mib=1) or TOP (ext_mib=0)."""

import argparse
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)
PROMPT = "A:\\>"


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
        ip += 1
    machine.run(cs, ip, budget=budget)


def run_until(machine, bios_harness, done, limit, slice_budget=500_000):
    total = 0
    while total < limit:
        text = screen_text(machine)
        if done(text):
            return text, total, True
        run_slice(machine, bios_harness, slice_budget)
        total += slice_budget
    return screen_text(machine), total, False


def type_command(machine, bios_harness, command):
    for ch in command + "\r":
        for make in bios_harness._key_bytes(ch):
            machine.kbd_rx += bytes([make])
            machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, bios_harness, 100_000)
        run_slice(machine, bios_harness, 300_000)


def check_mode(bios_harness, banks, image_path, ext_mib, expect_banner, expect_seg):
    media = bios_harness.load_raw_fd(str(image_path))
    machine = bios_harness.Machine(
        banks, media=media, ext_mib=ext_mib, gdc_vsync=True, gdc_vsync_period=200
    )
    machine.run(0xFFFF, 0x0000, budget=1_000_000)
    text, _, ok = run_until(
        machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
    )
    if not ok:
        print(f"FAIL (ext_mib={ext_mib}): prompt not reached")
        return False

    if expect_banner not in text:
        print(f"FAIL (ext_mib={ext_mib}): expected banner {expect_banner!r} missing")
        for r in range(5):
            print(f"  [{r:02d}] {text[r*80:(r+1)*80].rstrip()}")
        return False

    int21_off, int21_seg = struct.unpack_from("<HH", machine.uc.mem_read(0x21 * 4, 4))
    if int21_seg != expect_seg:
        print(
            f"FAIL (ext_mib={ext_mib}): INT 21h seg={int21_seg:#06x} != expected {expect_seg:#06x}"
        )
        return False

    type_command(machine, bios_harness, "VER")
    text, _, ok = run_until(
        machine,
        bios_harness,
        lambda t: "MS-DOS 3.30 compatible" in t and t.count(PROMPT) >= 2,
        limit=10_000_000,
    )
    if not ok:
        print(f"FAIL (ext_mib={ext_mib}): VER command failed after relocation")
        return False

    print(
        f"PASS (ext_mib={ext_mib}): {expect_banner} | INT 21h={int21_seg:04X}:{int21_off:04X}"
    )
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bios-dir", default=str(DEFAULT_BIOS_DIR))
    ap.add_argument("--image", default=str(ROOT / "build" / "m26dos-boot.img"))
    args = ap.parse_args()

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"

    image_path = Path(args.image)
    if not image_path.exists():
        print(f"FAIL: boot image not found: {image_path}")
        return 1

    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    banks = bios_harness.load_banks(str(banks_dir))
    ok_hma = check_mode(
        bios_harness,
        banks,
        image_path,
        1,
        "Kernel: HMA (FFFF:0010) | Free conv: 634 KB",
        0xFFFF,
    )
    ok_top = check_mode(
        bios_harness,
        banks,
        image_path,
        0,
        "Kernel: TOP (9000:0010) | Free conv: 574 KB",
        0x9000,
    )
    return 0 if (ok_hma and ok_top) else 1


if __name__ == "__main__":
    raise SystemExit(main())
