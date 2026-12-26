#!/usr/bin/env python3
"""SPEC-0014 test: INT 21h 40h (stdout & file), 3Ch (CREAT), 41h (UNLINK), 56h (RENAME)."""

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


def build_wrtest_com() -> bytes:
    """
    1) AH=40h BX=1 (stdout): print "WR-STDOUT-OK\r\n"
    2) AH=3Ch create "NEW.TXT" -> BX
    3) AH=40h write "SAVED-BY-40H!" (13 bytes)
    4) AH=3Eh close
    5) AH=56h rename "NEW.TXT" -> "REN.TXT"
    6) AH=3Dh open "REN.TXT", AH=3Fh read 13B -> 0x0200, AH=3Eh close
    7) AH=41h delete "REN.TXT" -> store CF at [0x0210]
    8) AH=3Dh open "REN.TXT" (must fail CF=1) -> store CF at [0x0211]
    9) Write magic 0xD00D at [0x0212] and exit 4C00h
    """
    stdout_msg = b"WR-STDOUT-OK\r\n"
    payload = b"SAVED-BY-40H!"
    new_name = b"NEW.TXT\x00"
    ren_name = b"REN.TXT\x00"

    c = bytearray([
        # 1) stdout write
        0xB4, 0x40, 0xBB, 0x01, 0x00, 0xB9, len(stdout_msg), 0x00,
        0xBA, 0x00, 0x00,  # p_stdout @9
        0xCD, 0x21,
        # 2) create NEW.TXT
        0xB4, 0x3C, 0x31, 0xC9,
        0xBA, 0x00, 0x00,  # p_new1 @18
        0xCD, 0x21,
        0x72, 0x00,        # jc fail @23
        0x89, 0xC3,        # mov bx, ax
        # 3) write payload
        0xB4, 0x40, 0xB9, len(payload), 0x00,
        0xBA, 0x00, 0x00,  # p_pay @32
        0xCD, 0x21,
        0x72, 0x00,        # jc fail @37
        # 4) close
        0xB4, 0x3E, 0xCD, 0x21,
        # 5) rename NEW.TXT -> REN.TXT
        0xB4, 0x56,
        0xBA, 0x00, 0x00,  # p_new2 @45
        0xBF, 0x00, 0x00,  # p_ren1 @48
        0xCD, 0x21,
        0x72, 0x00,        # jc fail @53
        # 6) open REN.TXT, read 13B -> 0x0200, close
        0xB8, 0x00, 0x3D,
        0xBA, 0x00, 0x00,  # p_ren2 @58
        0xCD, 0x21,
        0x72, 0x00,        # jc fail @63
        0x89, 0xC3,
        0xB4, 0x3F, 0xB9, len(payload), 0x00, 0xBA, 0x00, 0x02, 0xCD, 0x21,
        0xB4, 0x3E, 0xCD, 0x21,
        # 7) delete REN.TXT -> CF at [0x0210]
        0xB4, 0x41,
        0xBA, 0x00, 0x00,  # p_ren3 @83
        0xCD, 0x21,
        0xB0, 0x00, 0x14, 0x00,  # adc al, 0
        0xA2, 0x10, 0x02,
        # 8) open deleted REN.TXT -> CF at [0x0211] (expect 1)
        0xB8, 0x00, 0x3D,
        0xBA, 0x00, 0x00,  # p_ren4 @97
        0xCD, 0x21,
        0xB0, 0x00, 0x14, 0x00,
        0xA2, 0x11, 0x02,
        # 9) magic 0xD00D and exit
        0xC7, 0x06, 0x12, 0x02, 0x0D, 0xD0,
        0xB8, 0x00, 0x4C, 0xCD, 0x21,
    ])
    fail_off = len(c)
    c.extend([
        0xC7, 0x06, 0x12, 0x02, 0xEE, 0xFA,
        0xB8, 0x01, 0x4C, 0xCD, 0x21,
    ])

    off_stdout = 0x100 + len(c); c.extend(stdout_msg)
    off_pay    = 0x100 + len(c); c.extend(payload)
    off_new    = 0x100 + len(c); c.extend(new_name)
    off_ren    = 0x100 + len(c); c.extend(ren_name)

    struct.pack_into("<H", c, 9, off_stdout)
    struct.pack_into("<H", c, 18, off_new)
    c[23] = fail_off - 24
    struct.pack_into("<H", c, 32, off_pay)
    c[37] = fail_off - 38
    struct.pack_into("<H", c, 45, off_new)
    struct.pack_into("<H", c, 48, off_ren)
    c[53] = fail_off - 54
    struct.pack_into("<H", c, 58, off_ren)
    c[63] = fail_off - 64
    struct.pack_into("<H", c, 83, off_ren)
    struct.pack_into("<H", c, 97, off_ren)
    return bytes(c)


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    com = build_wrtest_com()
    c_com = find_free_cluster(fat)
    set_fat12(fat, c_com, 0x0FFF)
    off = data_off + (c_com - 2) * bps
    data[off : off + len(com)] = com
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"WRTEST  COM"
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
    banks_dir = bios_dir / "build" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "dist" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    with tempfile.TemporaryDirectory() as tmp:
        fx = Path(tmp) / "m26dos-wr.img"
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

        type_command(machine, bios_harness, "WRTEST")
        text, _, ok = run_until(
            machine, bios_harness, lambda t: t.count(PROMPT) >= 2, limit=40_000_000
        )
        assert ok, "WRTEST did not return to prompt"

        if "WR-STDOUT-OK" not in text:
            print("FAIL: AH=40h stdout output missing")
            return 1

        buf = bytes(machine.uc.mem_read(0x00600 + 0x0200, 13))
        del_cf, reopen_cf, magic = struct.unpack(
            "<BBH", machine.uc.mem_read(0x00600 + 0x0210, 4)
        )
        if magic != 0xD00D:
            print(f"FAIL: WRTEST magic={magic:#06x} (expected 0xD00D)")
            return 1
        if buf != b"SAVED-BY-40H!":
            print(f"FAIL: readback={buf!r}")
            return 1
        if del_cf != 0 or reopen_cf != 1:
            print(f"FAIL: del_cf={del_cf} reopen_cf={reopen_cf} (want 0, 1)")
            return 1

        print("PASS: 40h stdout + 3Ch CREAT + 40h WRITE + 56h RENAME + 3Dh/3Fh READ + 41h UNLINK!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
