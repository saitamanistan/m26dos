#!/usr/bin/env python3
"""E2E smoke test for VZ.COM 1.60 filer UI on m26dos + pc98-clean-bios.

Skips cleanly with exit code 0 if VZ.COM is not present in the image
(so CI never depends on external binaries). When VZ.COM is present,
positively asserts that VZ's full-screen filer actually opens and lists
`KERNEL  .SYS` and `<End of Dir>`.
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


def send_text(machine, bios_harness, s: str) -> None:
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

    img = Path(args.image)
    if b"VZ      COM" not in img.read_bytes():
        print("SKIP: VZ.COM not present in image")
        return 0

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    banks = bios_harness.load_banks(str(banks_dir))
    media = bios_harness.load_raw_fd(str(img))
    machine = bios_harness.Machine(
        banks, media=media, ext_mib=15, gdc_vsync=True, gdc_vsync_period=200
    )
    machine.run(0xFFFF, 0x0000, budget=1_000_000)
    _, _, ok = run_until(
        machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
    )
    assert ok, "prompt not reached"

    send_text(machine, bios_harness, "vz\r")
    text, _, ok = run_until(
        machine, bios_harness, lambda t: "Editor Version" in t, limit=20_000_000
    )
    assert ok, f"VZ banner not reached:\n{text}"

    # Press CR to open VZ filer UI
    send_text(machine, bios_harness, "\r")
    text, _, ok = run_until(
        machine,
        bios_harness,
        lambda t: (
            "File  Drive  Mask" in t
            and "KERNEL  .SYS" in t
            and "<End of Dir>" in t
            and "bytes free" in t
        ),
        limit=15_000_000,
    )
    assert ok, f"VZ filer UI did not open cleanly:\n{text}"
    raw_ch = bytes(machine.uc.mem_read(0xA0000, 4000))
    bang_cnt = sum(1 for i in range(2000) if raw_ch[i * 2] == 0x21)
    assert bang_cnt == 0, f"TVRAM corruption detected: {bang_cnt} '!' (0x21) chars"
    assert "Illegal mode!" not in text

    # Verify keyboard responsiveness (INT 28h idle loop): Down arrow moves highlight row 2 -> row 3
    run_slice(machine, bios_harness, 300_000)
    assert machine.uc.mem_read(0xA2000 + 2 * 160 + 4, 1)[0] == 0xC9, "row 2 not initially highlighted"
    machine.kbd_rx += bytes([0x3D])  # PC-98 Down arrow make code
    machine._intr_hook(machine.uc, 0x09, None)
    for _ in range(10):
        run_slice(machine, bios_harness, 300_000)
    assert machine.uc.mem_read(0xA2000 + 3 * 160 + 4, 1)[0] == 0xC9, "Down arrow did not move highlight to row 3"
    print("PASS: VZ.COM 1.60 filer UI clean + Down arrow moves cursor (row 2 -> row 3)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
