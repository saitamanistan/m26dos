#!/usr/bin/env python3
"""SPEC-0003 Phase 3 smoke test: boot m26dos -> A:\\> -> VER / DIR / ECHO."""

import argparse
import os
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
            if make < 0x70:
                machine.kbd_rx += bytes([make | 0x80])
                machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, bios_harness, 200_000)
        run_slice(machine, bios_harness, 400_000)


def dump_screen(text, rows=20):
    for r in range(rows):
        line = text[r * 80 : (r + 1) * 80].rstrip()
        if line:
            print(f"  [{r:02d}] {line}")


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
    media = bios_harness.load_raw_fd(str(image_path))
    machine = bios_harness.Machine(
        banks, media=media, gdc_vsync=True, gdc_vsync_period=200
    )

    machine.run(0xFFFF, 0x0000, budget=1_000_000)
    text, _, ok = run_until(
        machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
    )
    if not ok:
        print("FAIL: prompt 'A:\\>' did not appear")
        dump_screen(text)
        return 1

    # 1) VER
    run_slice(machine, bios_harness, 500_000)
    type_command(machine, bios_harness, "VER")
    text, _, ok = run_until(
        machine,
        bios_harness,
        lambda t: "MS-DOS 3.30 compatible" in t and "A:\\>" in t[t.rfind("MS-DOS 3.30 compatible") :],
        limit=10_000_000,
    )
    if not ok:
        print("FAIL: VER output missing")
        dump_screen(text)
        return 1

    # 2) DIR
    type_command(machine, bios_harness, "DIR")
    text, _, ok = run_until(
        machine,
        bios_harness,
        lambda t: "KERNEL  SYS" in t and "A:\\>" in t[t.rfind("KERNEL  SYS") :],
        limit=15_000_000,
    )
    if not ok:
        print("FAIL: DIR output missing 'KERNEL  SYS'")
        dump_screen(text)
        return 1

    # 3) ECHO
    type_command(machine, bios_harness, "ECHO hello-m26dos")
    text, _, ok = run_until(
        machine,
        bios_harness,
        lambda t: "hello-m26dos" in t and "A:\\>" in t[t.rfind("hello-m26dos") :],
        limit=15_000_000,
    )
    if not ok:
        print("FAIL: ECHO output missing 'hello-m26dos'")
        dump_screen(text)
        return 1

    print("PASS: shell smoke test (prompt + VER + DIR + ECHO)")
    dump_screen(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
