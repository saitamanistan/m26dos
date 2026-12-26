#!/usr/bin/env python3
"""SPEC-0030 IDE HDD (.hdi) boot test: boots m26dos-hdd.hdi -> m26dos banner + A:\\> + DIR."""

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


def run_until(machine, bios_harness, done, limit: int = 20_000_000, slice_budget: int = 500_000):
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
    ap.add_argument("--hdi", default=str(ROOT / "build" / "m26dos-hdd.hdi"))
    args = ap.parse_args()

    hdi_path = Path(args.hdi)
    if not hdi_path.exists():
        print(f"SKIP: {hdi_path} not built yet")
        return 0

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    ide_rom_path = banks_dir / "pc98ide.bin"
    if not ide_rom_path.exists():
        ide_rom_path = banks_dir / "IDE.ROM"
    ide_rom = ide_rom_path.read_bytes() if ide_rom_path.exists() else None

    hdi_raw = hdi_path.read_bytes()
    hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
    hdd_payload = bytearray(hdi_raw[hdr_size:])

    banks = bios_harness.load_banks(str(banks_dir))
    m = bios_harness.Machine(
        banks,
        media=None,
        ide_present=True,
        ide_rom=ide_rom,
        ext_mib=15,
        gdc_vsync=True,
        gdc_vsync_period=200,
    )
    class _HdiSectors(dict):
        def __init__(self, buf: bytearray, sec: int = 512):
            super().__init__()
            self._buf = buf
            self._sec = sec

        def __contains__(self, key):
            off = int(key) * self._sec
            return 0 <= off and off + self._sec <= len(self._buf)

        def get(self, key, default=None):
            if super().__contains__(key):
                return super().get(key)
            off = int(key) * self._sec
            if 0 <= off and off + self._sec <= len(self._buf):
                return bytes(self._buf[off : off + self._sec])
            return default

        def __getitem__(self, key):
            val = self.get(key)
            if val is None:
                raise KeyError(key)
            return val

        def __setitem__(self, key, val):
            off = int(key) * self._sec
            if 0 <= off and off + self._sec <= len(self._buf):
                self._buf[off : off + self._sec] = val
            else:
                super().__setitem__(key, val)

    # Attach HDI payload + geometry to IDE primary master (IDEStub contract)
    m.ide.words[1] = cyls
    m.ide.words[3] = heads
    m.ide.words[6] = spt
    m.ide.sector_size = sec_sz
    m.ide.sectors = _HdiSectors(hdd_payload, sec_sz)

    m.run(0xFFFF, 0x0000, budget=2_000_000)
    text, _, ok = run_until(m, bios_harness, lambda t: "m26dos" in t and PROMPT in t, 60_000_000, slice_budget=2_000_000)
    assert ok, f"HDD boot did not reach m26dos prompt:\n{text}"

    send_text(m, bios_harness, "dir\r")
    text, _, ok = run_until(
        m,
        bios_harness,
        lambda t: "KERNEL" in t and "SYS" in t and t.count(PROMPT) >= 2,
        20_000_000,
    )
    assert ok, f"DIR on HDD failed:\n{text}"

    print(f"PASS: SPEC-0030 IDE .hdi boot (C={cyls} H={heads} S={spt}) + m26dos + DIR succeeded!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
