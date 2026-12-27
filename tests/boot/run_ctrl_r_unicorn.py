#!/usr/bin/env python3
"""Built-in shell Ctrl+R reverse history search test."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)
PROMPT = "A:\\>"


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "\n".join(
        "".join(
            chr(raw[(r * 80 + c) * 2]) if 0x20 <= raw[(r * 80 + c) * 2] < 0x7F else " "
            for c in range(80)
        ).rstrip()
        for r in range(25)
    )


def run_slice(machine, bios_harness, budget: int = 500_000) -> None:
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


def send_raw_key(machine, bios_harness, ascii_code: int, make_code: int):
    # Push a PC-98 key directly into BIOS ring buffer or IRQ1 queue
    # For Ctrl+R (0x12), use BIOS harness Ctrl+key helper if available
    if ascii_code == 0x12:
        # PC-98 CTRL make=0x74, R make=0x13, R break=0x93, CTRL break=0xF4
        for b in (0x74, 0x13, 0x93, 0xF4):
            machine.kbd_rx += bytes([b])
            machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, bios_harness, 100_000)
        run_slice(machine, bios_harness, 250_000)


def send_str(machine, bios_harness, s: str):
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

    banks = bios_harness.load_banks(str(banks_dir))
    m = bios_harness.Machine(
        banks,
        media=bios_harness.load_raw_fd(str(args.image)),
        ext_mib=15,
        gdc_vsync=True,
        gdc_vsync_period=200,
    )
    m.run(0xFFFF, 0x0000, budget=1_000_000)
    _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 15_000_000)
    assert ok, "prompt not reached"

    send_str(m, bios_harness, "ECHO FIRST-UNIQUE\r")
    _, _, ok = run_until(m, bios_harness, lambda t: "FIRST-UNIQUE" in t and t.count(PROMPT) >= 2, 10_000_000)
    assert ok, "ECHO FIRST-UNIQUE failed"

    send_str(m, bios_harness, "VER\r")
    _, _, ok = run_until(m, bios_harness, lambda t: "MS-DOS 3.30 compatible" in t and t.count(PROMPT) >= 3, 10_000_000)
    assert ok, "VER failed"

    # Type substring "UNIQUE", press Ctrl+R, press Enter -> should recall and run ECHO FIRST-UNIQUE
    send_str(m, bios_harness, "UNIQUE")
    send_raw_key(m, bios_harness, 0x12, 0x13)
    send_str(m, bios_harness, "\r")
    text, _, ok = run_until(
        m,
        bios_harness,
        lambda t: t.count("FIRST-UNIQUE") >= 3 and t.count(PROMPT) >= 4,
        10_000_000,
    )
    assert ok, f"Ctrl+R reverse history search failed:\n{text}"
    print("PASS: built-in shell Ctrl+R reverse history search!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
