#!/usr/bin/env python3
"""SPEC-0024: Cross-drive / path-prefixed EXEC (A:\\>B:\\CHILD, B:\\CHILD.COM)."""

import argparse
import os
import struct
import subprocess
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


def make_2hd_with_com(name11: bytes, com_bytes: bytes) -> bytes:
    """Build a minimal 2HD 1.25MB FAT12 FD image containing one root file."""
    bps = 1024
    img = bytearray(1232 * bps)
    # Minimal BPB (matches m26dos 2HD geometry: 77x2x8, 1024B/sec)
    img[0:3] = b"\xEB\x3C\x90"
    img[3:11] = b"M26DOS  "
    struct.pack_into("<H", img, 0x0B, bps)
    img[0x0D] = 1  # spc
    struct.pack_into("<H", img, 0x0E, 1)  # reserved
    img[0x10] = 2  # num_fats
    struct.pack_into("<H", img, 0x11, 192)  # root_entries
    struct.pack_into("<H", img, 0x13, 1232)  # total_sectors
    img[0x15] = 0xFE  # media
    struct.pack_into("<H", img, 0x16, 2)  # spf
    struct.pack_into("<H", img, 0x18, 8)  # spt
    struct.pack_into("<H", img, 0x1A, 2)  # heads

    fat = bytearray(2 * bps)
    fat[0:3] = b"\xFE\xFF\xFF"
    set_fat12(fat, 2, 0x0FFF)
    img[bps : 3 * bps] = fat
    img[3 * bps : 5 * bps] = fat

    # Root dir entry at slot 0
    root_off = 5 * bps
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, 2)
    struct.pack_into("<I", ent, 28, len(com_bytes))
    img[root_off : root_off + 32] = ent

    # Data cluster 2 at LBA 11
    data_off = 11 * bps
    img[data_off : data_off + len(com_bytes)] = com_bytes
    return bytes(img)


def assemble(src_rel: str, out_rel: str) -> bytes:
    res = subprocess.run(
        ["wsl", "nasm", "-f", "bin", src_rel, "-o", out_rel],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"nasm failed for {src_rel}:\n{res.stderr}")
    return (ROOT / out_rel).read_bytes()


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(
        chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
        for i in range(2000)
    )


def run_slice(machine, bios_harness, budget: int):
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


def send_text(machine, bios_harness, s: str):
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

    child_com = assemble("tests/compliance/child.asm", "build/CHILD.COM")
    b_img = make_2hd_with_com(b"CHILD   COM", child_com)

    with tempfile.TemporaryDirectory() as tmp:
        b_path = Path(tmp) / "drive_b.img"
        b_path.write_bytes(b_img)

        hdi_path = ROOT / "build" / "m26dos-hdd.hdi"
        ide_rom_path = banks_dir / "pc98ide.bin"
        if not ide_rom_path.exists():
            ide_rom_path = banks_dir / "IDE.ROM"
        ide_rom = ide_rom_path.read_bytes() if ide_rom_path.exists() else None
        hdi_raw = hdi_path.read_bytes()
        hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
        payload = bytearray(hdi_raw[hdr_size:])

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
                if 0 <= off and off + len(val) <= len(self._buf):
                    self._buf[off : off + len(val)] = val
                else:
                    super().__setitem__(key, val)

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
        m.ide.words[1] = cyls
        m.ide.words[3] = heads
        m.ide.words[6] = spt
        m.ide.sector_size = sec_sz or 512
        m.ide.sectors = _HdiSectors(payload, sec_sz or 512)
        m.run(0xFFFF, 0x0000, budget=2_000_000)
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 20_000_000, slice_budget=2_000_000)
        assert ok, f"prompt not reached:\n{screen_text(m)}"
        print("BOOTED OK")

        media_b = bios_harness.load_raw_fd(str(b_path))
        if hasattr(m, "media_drives"):
            m.media_drives[0] = media_b
        elif hasattr(m, "fdc"):
            if hasattr(m.fdc, "media_units"):
                m.fdc.media_units[0] = media_b
            else:
                m.fdc.media = media_b
        m.media = media_b

        # 1) Run B:\CHILD.COM hi explicitly from A:\>
        send_text(m, bios_harness, "B:\\CHILD.COM hi\r")
        text, _, ok = run_until(
            m,
            bios_harness,
            lambda t: "CHILD-OK" in t and t.count(PROMPT) >= 2,
            15_000_000,
        )
        assert ok, f"B:\\CHILD.COM hi failed from A:\\>:\n{text}"
        print("STEP 1 OK: B:\\CHILD.COM hi")

        # 2) Run B:\CHILD hi without extension from A:\>
        send_text(m, bios_harness, "B:\\CHILD hi\r")
        text, _, ok = run_until(
            m,
            bios_harness,
            lambda t: t.count("CHILD-OK") >= 2 and t.count(PROMPT) >= 3,
            15_000_000,
        )
        assert ok, f"B:\\CHILD hi (no ext) failed from A:\\>:\n{text}"
        print("STEP 2 OK: B:\\CHILD hi")

        print("PASS: SPEC-0024 cross-drive EXEC (A:\\>B:\\CHILD.COM and A:\\>B:\\CHILD)!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
