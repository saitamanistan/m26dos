#!/usr/bin/env python3
"""E2E smoke test for MC98.EXE two-pane file manager on m26dos + pc98-clean-bios.

Skips cleanly with exit code 0 if MC98.EXE is not present in the image.
When present, positively asserts:
  1) MC98 two-pane UI opens (`TWO PANE FILE MANAGER`, `KERNEL.SYS`, `VZ.DEF`)
  2) Pressing F10 (PC-98 make=0x6B) cleanly exits MC98 back to A:\\>
"""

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


def run_slice(machine, bios_harness, budget: int) -> None:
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


def send_scancode(machine, bios_harness, code: int) -> None:
    machine.kbd_rx += bytes([code])
    machine._intr_hook(machine.uc, 0x09, None)
    run_slice(machine, bios_harness, 150_000)


def send_text(machine, bios_harness, s: str) -> None:
    for ch in s:
        for make in bios_harness._key_bytes(ch):
            send_scancode(machine, bios_harness, make)
        run_slice(machine, bios_harness, 250_000)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bios-dir", default=str(DEFAULT_BIOS_DIR))
    ap.add_argument("--image", default=str(ROOT / "build" / "m26dos-boot.img"))
    args = ap.parse_args()

    img = Path(args.image)
    if b"MC98    EXE" not in img.read_bytes():
        print("SKIP: MC98.EXE not present in image")
        return 0

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    banks = bios_harness.load_banks(str(banks_dir))
    m = bios_harness.Machine(
        banks,
        media=bios_harness.load_raw_fd(str(img)),
        ext_mib=15,
        gdc_vsync=True,
        gdc_vsync_period=200,
    )
    m.run(0xFFFF, 0x0000, budget=1_000_000)
    _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 15_000_000)
    assert ok, "prompt not reached"

    send_text(m, bios_harness, "mc98\r")
    text, _, ok = run_until(
        m,
        bios_harness,
        lambda t: "FILE MANAGER" in t and "KERNEL.SYS" in t and "VZ.DEF" in t,
        25_000_000,
    )
    assert ok, f"MC98 UI did not open:\n{text}"

    # Press F10 (PC-98 make=0x6B) to exit cleanly back to A:\>
    # Newer MC98.EXE prompts "Exit MC98? Y/N" before exiting.
    send_scancode(m, bios_harness, 0x6B)
    text, _, ok = run_until(
        m,
        bios_harness,
        lambda t: ("Exit MC98?" in t) or (PROMPT in t and "FILE MANAGER" not in t),
        15_000_000,
    )
    if ok and "Exit MC98?" in text:
        send_text(m, bios_harness, "y")
        text, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t and "FILE MANAGER" not in t, 15_000_000)
    assert ok, f"MC98 did not exit to A:\\> on F10:\n{text}"

    # Verify blinking cursor restored by shell_loop (WA_CRT_CURON=1, WA_CRT_BLINK=1)
    cur_on = m.uc.mem_read(0x053E, 1)[0]
    cur_bl = m.uc.mem_read(0x053F, 1)[0]
    assert (cur_on, cur_bl) == (1, 1), f"cursor not restored after MC98 exit: on={cur_on} blink={cur_bl}"

    print("PASS: MC98.EXE opened, displayed KERNEL.SYS/VZ.DEF, exited on F10, cursor restored!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
