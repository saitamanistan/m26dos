#!/usr/bin/env python3
"""SPEC-0032 standalone COMMAND.COM test: launch -> VER/ECHO/DATE/TIME/DIR/EXIT."""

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
    rows = []
    for r in range(25):
        rows.append(
            "".join(
                chr(raw[(r * 80 + c) * 2]) if 0x20 <= raw[(r * 80 + c) * 2] < 0x7F else " "
                for c in range(80)
            ).rstrip()
        )
    return "\n".join(rows)


def run_slice(machine, bios_harness, budget: int = 500_000) -> None:
    cs = machine.uc.reg_read(bios_harness.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bios_harness.UC_X86_REG_IP)
    if machine.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    machine.run(cs, ip, budget=budget)


def run_until(machine, bios_harness, done, limit: int = 15_000_000):
    total = 0
    while total < limit:
        t = screen_text(machine)
        if done(t):
            return t, True
        run_slice(machine, bios_harness)
        total += 500_000
    return screen_text(machine), False


def send_text(machine, bios_harness, s: str) -> None:
    for ch in s:
        for b in bios_harness._key_bytes(ch):
            machine.kbd_rx += bytes([b])
            machine._intr_hook(machine.uc, 0x09, None)
            if b < 0x70:
                machine.kbd_rx += bytes([b | 0x80])
                machine._intr_hook(machine.uc, 0x09, None)
        run_slice(machine, bios_harness, 200_000)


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

    m = bios_harness.Machine(
        bios_harness.load_banks(str(banks_dir)),
        media=bios_harness.load_raw_fd(args.image),
        ext_mib=15,
        gdc_vsync=True,
        gdc_vsync_period=200,
    )
    m.run(0xFFFF, 0x0000, budget=1_000_000)
    _, ok = run_until(m, bios_harness, lambda t: PROMPT in t)
    assert ok, "prompt not reached"

    # Launch standalone COMMAND.COM
    send_text(m, bios_harness, "command\r")
    text, ok = run_until(m, bios_harness, lambda t: "m26dos COMMAND.COM 0.1.3" in t and t.count(PROMPT) >= 2)
    assert ok, f"COMMAND.COM did not start:\n{text}"

    send_text(m, bios_harness, "echo cmd-hello\r")
    text, ok = run_until(m, bios_harness, lambda t: t.count("cmd-hello") >= 2)
    assert ok, f"ECHO failed:\n{text}"

    send_text(m, bios_harness, "date\r")
    text, ok = run_until(m, bios_harness, lambda t: "2026-01-01" in t)
    assert ok, f"DATE failed:\n{text}"

    send_text(m, bios_harness, "time\r")
    text, ok = run_until(m, bios_harness, lambda t: "00:00:00" in t)
    assert ok, f"TIME failed:\n{text}"

    send_text(m, bios_harness, "dir\r")
    text, ok = run_until(m, bios_harness, lambda t: "COMMAND.COM" in t and "KERNEL.SYS" in t)
    assert ok, f"DIR failed:\n{text}"

    send_text(m, bios_harness, "exit\r")
    text, ok = run_until(m, bios_harness, lambda t: t.count(PROMPT) >= 7)
    assert ok, f"EXIT did not return to parent shell:\n{text}"

    print("PASS: SPEC-0032 standalone COMMAND.COM (VER/ECHO/DATE/TIME/DIR/EXIT) passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
