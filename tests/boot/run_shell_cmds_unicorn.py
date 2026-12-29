#!/usr/bin/env python3
"""Built-in shell commands test: MD/MKDIR, RD/RMDIR, COPY, REN/RENAME, DEL/ERASE."""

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


def send_cmd(machine, bios_harness, cmd: str):
    for ch in cmd + "\r":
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

    # 1) MKDIR + CD + CD.. + RMDIR
    send_cmd(m, bios_harness, "MKDIR TESTDIR")
    text, _, ok = run_until(m, bios_harness, lambda t: t.count(PROMPT) >= 2, 10_000_000)
    assert ok and "Bad command" not in text, f"MKDIR failed:\n{text}"

    send_cmd(m, bios_harness, "CD TESTDIR")
    text, _, ok = run_until(m, bios_harness, lambda t: "A:\\TESTDIR>" in t, 10_000_000)
    assert ok, f"CD TESTDIR failed:\n{text}"

    send_cmd(m, bios_harness, "CD ..")
    text, _, ok = run_until(m, bios_harness, lambda t: t.rstrip().endswith(PROMPT), 10_000_000)
    assert ok, f"CD .. failed:\n{text}"

    send_cmd(m, bios_harness, "RMDIR TESTDIR")
    text, _, ok = run_until(m, bios_harness, lambda t: t.count(PROMPT) >= 4, 10_000_000)
    assert ok and "Bad command" not in text, f"RMDIR failed:\n{text}"

    # 2) COPY + REN + DEL
    send_cmd(m, bios_harness, "COPY MEM.COM MEMCOPY.COM")
    text, _, ok = run_until(m, bios_harness, lambda t: "1 file(s) copied" in t, 15_000_000)
    assert ok, f"COPY failed:\n{text}"

    send_cmd(m, bios_harness, "REN MEMCOPY.COM MEMREN.COM")
    text, _, ok = run_until(m, bios_harness, lambda t: "Bad command" not in t and t.rstrip().endswith(PROMPT), 10_000_000)
    assert ok, f"REN failed:\n{text}"

    send_cmd(m, bios_harness, "DEL MEMREN.COM")
    text, _, ok = run_until(m, bios_harness, lambda t: "Bad command" not in t and t.rstrip().endswith(PROMPT), 10_000_000)
    assert ok, f"DEL failed:\n{text}"

    # 3) Issue #86: COPY to trailing backslash ("A:\") and DIR on file path
    send_cmd(m, bios_harness, "MKDIR TARO")
    text, _, ok = run_until(m, bios_harness, lambda t: t.rstrip().endswith(PROMPT), 10_000_000)
    assert ok and "Bad command" not in text, f"MKDIR TARO failed:\n{text}"

    send_cmd(m, bios_harness, "COPY MEM.COM TARO\\TEST.DAT")
    text, _, ok = run_until(m, bios_harness, lambda t: t.count("1 file(s) copied") >= 2, 15_000_000)
    assert ok, f"COPY to TARO\\TEST.DAT failed:\n{text}"

    send_cmd(m, bios_harness, "CD TARO")
    text, _, ok = run_until(m, bios_harness, lambda t: "A:\\TARO>" in t, 10_000_000)
    assert ok, f"CD TARO failed:\n{text}"

    send_cmd(m, bios_harness, "COPY TEST.DAT A:\\")
    text, _, ok = run_until(m, bios_harness, lambda t: t.count("1 file(s) copied") >= 3, 15_000_000)
    assert ok, f"COPY TEST.DAT A:\\ failed:\n{text}"

    send_cmd(m, bios_harness, "DIR A:\\TEST.DAT")
    text, _, ok = run_until(m, bios_harness, lambda t: t.rstrip().endswith("A:\\TARO>") and "DIR A:\\TEST.DAT" in t, 15_000_000)
    assert ok, f"DIR A:\\TEST.DAT did not return prompt:\n{text}"
    assert "Invalid directory" not in text, f"DIR A:\\TEST.DAT printed Invalid directory:\n{text}"
    assert "TEST    DAT" in text, f"DIR A:\\TEST.DAT did not list TEST    DAT:\n{text}"

    send_cmd(m, bios_harness, "COPY TEST.DAT A:\\NOEXIST\\")
    text, _, ok = run_until(m, bios_harness, lambda t: "COPY TEST.DAT A:\\NOEXIST\\" in t and t.rstrip().endswith("A:\\TARO>"), 15_000_000)
    assert ok, f"COPY to missing dir did not return prompt:\n{text}"
    assert text.count("1 file(s) copied") == 3, f"Failed COPY must not print copied:\n{text}"

    print("PASS: shell commands (MKDIR, CD, RMDIR, COPY, REN, DEL)!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
