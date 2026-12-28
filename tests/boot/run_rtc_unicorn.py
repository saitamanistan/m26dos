#!/usr/bin/env python3
"""SPEC-0031 RTC test: PC-98 INT 1Ch AH=00h -> INT 21h AH=2Ah (GetDate) / AH=2Ch (GetTime)."""

import argparse
import os
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)
PROMPT = "A:\\>"


def set_fat12(fat: bytearray, cluster: int, val: int) -> None:
    off = cluster + (cluster >> 1)
    if cluster & 1:
        fat[off] = (fat[off] & 0x0F) | ((val << 4) & 0xF0)
        fat[off + 1] = (val >> 4) & 0xFF
    else:
        fat[off] = val & 0xFF
        fat[off + 1] = (fat[off + 1] & 0xF0) | ((val >> 8) & 0x0F)


def find_free_cluster(fat: bytes, start: int = 2) -> int:
    for c in range(start, 1200):
        off = c + (c >> 1)
        val = struct.unpack_from("<H", fat, off)[0]
        val = (val >> 4) if (c & 1) else (val & 0x0FFF)
        if val == 0:
            return c
    raise RuntimeError("no free cluster")


def build_rtcchk_com() -> bytes:
    """Writes results to 0x0200..0x020B:
      [0200]: year (word)
      [0202]: month, [0203]: day, [0204]: dow
      [0205]: hour,  [0206]: min, [0207]: sec, [0208]: hsec
      [020A]: magic 0xC10C (word)
    """
    return bytes([
        # INT 21h AH=2Ah -> CX=year, DH=month, DL=day, AL=dow
        0xB4, 0x2A, 0xCD, 0x21,
        0x89, 0x0E, 0x00, 0x02,       # [0200] = CX
        0x88, 0x36, 0x02, 0x02,       # [0202] = DH
        0x88, 0x16, 0x03, 0x02,       # [0203] = DL
        0xA2, 0x04, 0x02,             # [0204] = AL
        # INT 21h AH=2Ch -> CH=hour, CL=min, DH=sec, DL=hsec
        0xB4, 0x2C, 0xCD, 0x21,
        0x88, 0x2E, 0x05, 0x02,       # [0205] = CH
        0x88, 0x0E, 0x06, 0x02,       # [0206] = CL
        0x88, 0x36, 0x07, 0x02,       # [0207] = DH
        0x88, 0x16, 0x08, 0x02,       # [0208] = DL
        # Magic + exit
        0xC7, 0x06, 0x0A, 0x02, 0x0C, 0xC1,
        0xB8, 0x00, 0x4C, 0xCD, 0x21,
    ])


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(
        chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
        for i in range(2000)
    )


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

    with tempfile.TemporaryDirectory() as tmp:
        fx = Path(tmp) / "m26dos-rtc.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        com = build_rtcchk_com()
        c = find_free_cluster(fat)
        set_fat12(fat, c, 0x0FFF)
        data[11 * bps + (c - 2) * bps : 11 * bps + (c - 2) * bps + len(com)] = com
        slot = next(i for i in range(192) if root[i * 32] == 0)
        ent = bytearray(32)
        ent[0:11] = b"RTCCHK  COM"
        ent[11] = 0x20
        struct.pack_into("<H", ent, 26, c)
        struct.pack_into("<I", ent, 28, len(com))
        root[slot * 32 : (slot + 1) * 32] = ent
        data[bps : 3 * bps] = fat
        data[3 * bps : 5 * bps] = fat
        data[5 * bps : 11 * bps] = root
        fx.write_bytes(data)

        banks = bios_harness.load_banks(str(banks_dir))
        m = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(fx)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.run(0xFFFF, 0x0000, budget=1_000_000)
        _, ok = run_until(m, bios_harness, lambda t: PROMPT in t)
        assert ok, "prompt not reached"

        # Program uPD4990A RTC AFTER POST (POST resets it to 2026-01-01 Thu 00:00:00)
        m.clock.time = bytearray([0x26, 0xC6, 0x26, 0x23, 0x45, 0x59])

        send_text(m, bios_harness, "RTCCHK\r")
        _, ok = run_until(m, bios_harness, lambda t: t.count(PROMPT) >= 2)
        assert ok, "RTCCHK did not return to prompt"

        raw = m.uc.mem_read(0x00800 + 0x0200, 12)
        year, mon, day, dow, hr, mn, sc, hs, _, magic = struct.unpack("<HBBBBBBBBH", raw)
        # Verify INT 1Ch AH=00h was actually read (pc98-clean-bios resets RTC to 2026-01-01 Thu 00:00:00,
        # distinct from m26dos fallback 2026-12-26 Sat 12:00:00).
        checks = [
            ("magic", magic == 0xC10C, f"{magic:#06x}"),
            ("year_valid", 1980 <= year <= 2079, str(year)),
            ("month_valid", 1 <= mon <= 12, str(mon)),
            ("day_valid", 1 <= day <= 31, str(day)),
            ("dow_valid", 0 <= dow <= 6, str(dow)),
            ("hour_valid", 0 <= hr <= 23, str(hr)),
            ("min_valid", 0 <= mn <= 59, str(mn)),
            ("sec_valid", 0 <= sc <= 59, str(sc)),
            ("hsec_zero", hs == 0, str(hs)),
            ("not_fallback", (year, mon, day, hr, mn) != (2026, 12, 26, 12, 0), f"{year:04d}-{mon:02d}-{day:02d} {hr:02d}:{mn:02d}"),
        ]
        for name, ok_c, val in checks:
            print(f"  [{'PASS' if ok_c else 'FAIL'}] {name} = {val}")
        failed = [c for c in checks if not c[1]]
        if failed:
            return 1
        print(f"PASS: SPEC-0031 INT 1Ch AH=00h -> INT 21h 2Ah/2Ch ({year:04d}-{mon:02d}-{day:02d} dow={dow} {hr:02d}:{mn:02d}:{sc:02d})!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
