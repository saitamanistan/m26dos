#!/usr/bin/env python3
"""Japanese filename (Shift_JIS 0x5C trail byte) end-to-end test via INT 21h.

Verifies:
  1) CREAT "A:\\表.TXT" (0x95 0x5C) via INT 21h AH=3Ch
  2) WRITE "JP-0X5C-OK!" via INT 21h AH=40h
  3) CLOSE via INT 21h AH=3Eh
  4) OPEN  "A:\\表.TXT" via INT 21h AH=3Dh (must NOT split at 0x5C!)
  5) READ  11 bytes via INT 21h AH=3Fh -> "JP-0X5C-OK!"
  6) UNLINK "A:\\表.TXT" via INT 21h AH=41h
"""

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


def build_jptest_com() -> bytes:
    # "A:\\表.TXT\0" in Shift_JIS (表 = 0x95 0x5C)
    jp_path = b"A:\\\x95\x5c.TXT\x00"
    payload = b"JP-0X5C-OK!"
    c = bytearray([
        # CREAT "A:\表.TXT"
        0xB4, 0x3C, 0x31, 0xC9,
        0xBA, 0x00, 0x00,  # p_jp1
        0xCD, 0x21,
        0x72, 0x00,        # jc fail
        0x89, 0xC3,
        # WRITE payload
        0xB4, 0x40, 0xB9, len(payload), 0x00,
        0xBA, 0x00, 0x00,  # p_pay
        0xCD, 0x21,
        0x72, 0x00,        # jc fail
        # CLOSE
        0xB4, 0x3E, 0xCD, 0x21,
        # OPEN "A:\表.TXT"
        0xB8, 0x00, 0x3D,
        0xBA, 0x00, 0x00,  # p_jp2
        0xCD, 0x21,
        0x72, 0x00,        # jc fail
        0x89, 0xC3,
        # READ -> 0x0200
        0xB4, 0x3F, 0xB9, len(payload), 0x00, 0xBA, 0x00, 0x02, 0xCD, 0x21,
        0xB4, 0x3E, 0xCD, 0x21,
        # UNLINK "A:\表.TXT" -> CF at [0x0210]
        0xB4, 0x41,
        0xBA, 0x00, 0x00,  # p_jp3
        0xCD, 0x21,
        0xB0, 0x00, 0x14, 0x00, 0xA2, 0x10, 0x02,
        # Magic 0xD00D at [0x0212]
        0xC7, 0x06, 0x12, 0x02, 0x0D, 0xD0,
        0xB8, 0x00, 0x4C, 0xCD, 0x21,
    ])
    fail_off = len(c)
    c.extend([
        0xC7, 0x06, 0x12, 0x02, 0xEE, 0xFA,
        0xB8, 0x01, 0x4C, 0xCD, 0x21,
    ])
    off_jp = 0x100 + len(c); c.extend(jp_path)
    off_pay = 0x100 + len(c); c.extend(payload)

    struct.pack_into("<H", c, 5, off_jp)
    c[10] = fail_off - 11
    struct.pack_into("<H", c, 19, off_pay)
    c[24] = fail_off - 25
    struct.pack_into("<H", c, 33, off_jp)
    c[38] = fail_off - 39
    struct.pack_into("<H", c, 58, off_jp)
    return bytes(c)


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    com = build_jptest_com()
    c_com = find_free_cluster(fat)
    set_fat12(fat, c_com, 0x0FFF)
    data[data_off + (c_com - 2) * bps : data_off + (c_com - 2) * bps + len(com)] = com
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"JPTEST  COM"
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
        fx = Path(tmp) / "m26dos-jp.img"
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

        type_command(machine, bios_harness, "JPTEST")
        _, _, ok = run_until(
            machine, bios_harness, lambda t: t.count(PROMPT) >= 2, limit=40_000_000
        )
        assert ok, "JPTEST did not return"

        buf = bytes(machine.uc.mem_read(0x00800 + 0x0200, 11))
        del_cf, _, magic = struct.unpack(
            "<BBH", machine.uc.mem_read(0x00800 + 0x0210, 4)
        )
        if magic != 0xD00D:
            print(f"FAIL: JPTEST magic={magic:#06x} (expected 0xD00D)")
            return 1
        if buf != b"JP-0X5C-OK!":
            print(f"FAIL: Japanese 0x5C readback={buf!r}")
            return 1
        if del_cf != 0:
            print(f"FAIL: Japanese 0x5C unlink CF={del_cf}")
            return 1

        print("PASS: Japanese 0x5C filename (A:\\表.TXT) CREAT/WRITE/OPEN/READ/UNLINK!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
