#!/usr/bin/env python3
"""SPEC-0016 test: 1Bh/1Ch, 2Bh/2Dh, 39h/3Ah/3Bh, 45h/46h, 5Bh."""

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


def build_chk33c_com() -> bytes:
    """Results at 0x0200..0x020F:
      +0: 1Bh AL (spc=1)
      +1: 1Bh [DS:BX] media byte (0xFE)
      +2: 2Bh bad month (0xFF)
      +3: 2Bh valid date (0x00)
      +4: 2Dh bad hour (0xFF)
      +5: 2Dh valid time (0x00)
      +6: 39h MKDIR "TESTDIR" CF (0)
      +7: 3Bh CHDIR "TESTDIR" CF (0)
      +8: 3Ah RMDIR "TESTDIR" CF (0)
      +9: 5Bh create "EXCL.TXT" CF (0)
      +10: 5Bh create "EXCL.TXT" again CF (1)
      +11: 45h DUP handle 1 CF (0)
      +12: magic 0xD00D (word)
    """
    dirname = b"TESTDIR\x00"
    fname = b"EXCL.TXT\x00"
    c = bytearray([
        # 1) 1Bh Get Default Drive Data (clobbers DS!)
        0xB4, 0x1B, 0xCD, 0x21,
        0x8A, 0x27,              # mov ah, [ds:bx] (media byte)
        0x0E, 0x1F,              # push cs; pop ds
        0xA2, 0x00, 0x02,        # [0200] = spc
        0x88, 0x26, 0x01, 0x02,  # [0201] = media byte
        # 2) 2Bh bad date (month 13) -> AL=FFh
        0xB4, 0x2B, 0xB9, 0xEA, 0x07, 0xB6, 13, 0xB2, 1, 0xCD, 0x21,
        0xA2, 0x02, 0x02,
        # 3) 2Bh valid date (2026-12-26) -> AL=00h
        0xB4, 0x2B, 0xB9, 0xEA, 0x07, 0xB6, 12, 0xB2, 26, 0xCD, 0x21,
        0xA2, 0x03, 0x02,
        # 4) 2Dh bad time (hour 25) -> AL=FFh
        0xB4, 0x2D, 0xB5, 25, 0xB1, 0, 0xB6, 0, 0xB2, 0, 0xCD, 0x21,
        0xA2, 0x04, 0x02,
        # 5) 2Dh valid time (12:30:00) -> AL=00h
        0xB4, 0x2D, 0xB5, 12, 0xB1, 30, 0xB6, 0, 0xB2, 0, 0xCD, 0x21,
        0xA2, 0x05, 0x02,
        # 6) 39h MKDIR TESTDIR
        0xB4, 0x39, 0xBA, 0x00, 0x00, 0xCD, 0x21,  # patch @p_d1
        0xB0, 0x00, 0x14, 0x00, 0xA2, 0x06, 0x02,
        # 7) 3Bh CHDIR TESTDIR
        0xB4, 0x3B, 0xBA, 0x00, 0x00, 0xCD, 0x21,  # patch @p_d2
        0xB0, 0x00, 0x14, 0x00, 0xA2, 0x07, 0x02,
        # 8) 3Ah RMDIR TESTDIR
        0xB4, 0x3A, 0xBA, 0x00, 0x00, 0xCD, 0x21,  # patch @p_d3
        0xB0, 0x00, 0x14, 0x00, 0xA2, 0x08, 0x02,
        # 9) 5Bh create EXCL.TXT (must succeed)
        0xB4, 0x5B, 0x31, 0xC9, 0xBA, 0x00, 0x00, 0xCD, 0x21,  # patch @p_f1
        0x89, 0xC3,  # save handle
        0xB0, 0x00, 0x14, 0x00, 0xA2, 0x09, 0x02,
        0xB4, 0x3E, 0xCD, 0x21,  # close
        # 10) 5Bh create EXCL.TXT again (must fail CF=1)
        0xB4, 0x5B, 0x31, 0xC9, 0xBA, 0x00, 0x00, 0xCD, 0x21,  # patch @p_f2
        0xB0, 0x00, 0x14, 0x00, 0xA2, 0x0A, 0x02,
        # 11) 45h DUP handle 1
        0xB4, 0x45, 0xBB, 0x01, 0x00, 0xCD, 0x21,
        0xB0, 0x00, 0x14, 0x00, 0xA2, 0x0B, 0x02,
        # Magic + exit
        0xC7, 0x06, 0x0C, 0x02, 0x0D, 0xD0,
        0xB8, 0x00, 0x4C, 0xCD, 0x21,
    ])
    off_d = 0x100 + len(c); c.extend(dirname)
    off_f = 0x100 + len(c); c.extend(fname)

    # Locate patch slots by exact opcode patterns
    i_d1 = c.index(b"\xB4\x39\xBA\x00\x00") + 3
    i_d2 = c.index(b"\xB4\x3B\xBA\x00\x00") + 3
    i_d3 = c.index(b"\xB4\x3A\xBA\x00\x00") + 3
    i_f1 = c.index(b"\xB4\x5B\x31\xC9\xBA\x00\x00") + 5
    i_f2 = c.index(b"\xB4\x5B\x31\xC9\xBA\x00\x00", i_f1 + 2) + 5
    for idx in (i_d1, i_d2, i_d3):
        struct.pack_into("<H", c, idx, off_d)
    for idx in (i_f1, i_f2):
        struct.pack_into("<H", c, idx, off_f)
    return bytes(c)


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    com = build_chk33c_com()
    c_com = find_free_cluster(fat)
    set_fat12(fat, c_com, 0x0FFF)
    data[data_off + (c_com - 2) * bps : data_off + (c_com - 2) * bps + len(com)] = com
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"CHK33C  COM"
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c_com)
    struct.pack_into("<I", ent, 28, len(com))
    root[slot * 32 : (slot + 1) * 32] = ent

    data[fat1_off : fat1_off + len(fat)] = fat
    data[fat2_off : fat2_off + len(fat)] = fat
    data[root_off : root_off + len(root)] = root
    out_img.write_bytes(data)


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
        run_slice(machine, bios_harness, 250_000)


def main():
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
        fx = Path(tmp) / "m26dos-33c.img"
        build_fixture(Path(args.image), fx)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(fx))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=15, gdc_vsync=True, gdc_vsync_period=200
        )
        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        _, _, ok = run_until(
            machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
        )
        assert ok, "prompt not reached"

        type_command(machine, bios_harness, "CHK33C")
        _, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: t.count(PROMPT) >= 2 or "A:\\TESTDIR>" in t,
            limit=40_000_000,
        )
        assert ok, "CHK33C did not return"

        raw = machine.uc.mem_read(0x00800 + 0x0200, 14)
        (
            spc, media_b, bad_d, ok_d, bad_t, ok_t,
            mkdir_cf, chdir_cf, rmdir_cf, creat1_cf, creat2_cf, dup_cf, magic,
        ) = struct.unpack("<BBBBBBBBBBBBH", raw)

        checks = [
            ("magic", magic == 0xD00D, f"{magic:#06x}"),
            ("1Bh_spc", spc == 1, str(spc)),
            ("1Bh_media", media_b == 0xFE, f"{media_b:#04x}"),
            ("2Bh_bad", bad_d == 0xFF, f"{bad_d:#04x}"),
            ("2Bh_ok", ok_d == 0x00, f"{ok_d:#04x}"),
            ("2Dh_bad", bad_t == 0xFF, f"{bad_t:#04x}"),
            ("2Dh_ok", ok_t == 0x00, f"{ok_t:#04x}"),
            ("39h_mkdir", mkdir_cf == 0, str(mkdir_cf)),
            ("3Bh_chdir", chdir_cf == 0, str(chdir_cf)),
            ("3Ah_rmdir", rmdir_cf == 0, str(rmdir_cf)),
            ("5Bh_first", creat1_cf == 0, str(creat1_cf)),
            ("5Bh_exists", creat2_cf == 1, str(creat2_cf)),
            ("45h_dup", dup_cf == 0, str(dup_cf)),
        ]
        failed = [c for c in checks if not c[1]]
        for name, ok_c, val in checks:
            print(f"  [{'PASS' if ok_c else 'FAIL'}] {name} = {val}")
        if failed:
            print(f"FAIL: {len(failed)}/{len(checks)} SPEC-0016 checks failed")
            return 1
        print(f"PASS: all {len(checks)} SPEC-0016 checks passed!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
