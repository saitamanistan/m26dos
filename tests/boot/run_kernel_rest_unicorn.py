#!/usr/bin/env python3
"""SPEC-0035 test: INT 22h/23h/24h/25h/26h + INT 21h AH=05h/5Ch."""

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


def build_krest_com() -> bytes:
    """Results at 0x0200:
      [0200]: INT 24h returned AL (expect 0x03)
      [0201]: INT 25h CF (expect 0)
      [0202]: INT 25h buf[0] (expect 0xEB boot jmp)
      [0203]: INT 21h 5Ch lock valid handle 0 CF (expect 0)
      [0204]: INT 21h 5Ch invalid handle 21 CF (expect 1)
      [0205]: INT 21h 5Ch invalid err AX lo (expect 0x06)
      [0206]: INT 21h 05h completed (expect 1)
      [0208]: magic 0x3500 (word)
    """
    return bytes([
        # 1) INT 24h -> AL=03h (Fail)
        0xCD, 0x24,
        0xA2, 0x00, 0x02,
        # 2) INT 25h read sector 0 of drive 0 (A:) into 0x0300, then pop leftover flags
        0xB0, 0x00,                   # mov al, 0
        0xB9, 0x01, 0x00,             # mov cx, 1
        0xBA, 0x00, 0x00,             # mov dx, 0
        0xBB, 0x00, 0x03,             # mov bx, 0x0300
        0xCD, 0x25,                   # int 25h
        0x9C, 0x58,                   # pushf; pop ax
        0x83, 0xC4, 0x02,             # add sp, 2 (discard INT 25h saved flags!)
        0x24, 0x01,                   # and al, 1
        0xA2, 0x01, 0x02,             # [0201] = CF
        0xA0, 0x00, 0x03,             # al = [0300]
        0xA2, 0x02, 0x02,             # [0202] = boot byte 0
        # 3) INT 21h AH=5Ch valid handle 0 lock
        0xB8, 0x00, 0x5C, 0xBB, 0x00, 0x00, 0xCD, 0x21,
        0x9C, 0x58, 0x24, 0x01, 0xA2, 0x03, 0x02,
        # 4) INT 21h AH=5Ch invalid handle 21 (0x15) -> CF=1, AX=0006h
        0xB8, 0x00, 0x5C, 0xBB, 0x15, 0x00, 0xCD, 0x21,
        0x9C, 0x5B, 0x80, 0xE3, 0x01, 0x88, 0x1E, 0x04, 0x02,
        0xA2, 0x05, 0x02,
        # 5) INT 21h AH=05h printer output 'P'
        0xB4, 0x05, 0xB2, ord("P"), 0xCD, 0x21,
        0xC6, 0x06, 0x06, 0x02, 0x01,
        # Magic + exit
        0xC7, 0x06, 0x08, 0x02, 0x00, 0x35,
        0xB8, 0x00, 0x4C, 0xCD, 0x21,
    ])


def screen_text(m) -> str:
    raw = m.uc.mem_read(0xA0000, 0x4000)
    return "".join(chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " " for i in range(2000))


def run_slice(m, bh, b=500_000):
    cs = m.uc.reg_read(bh.UC_X86_REG_CS)
    ip = m.uc.reg_read(bh.UC_X86_REG_IP)
    if m.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    m.run(cs, ip, budget=b)


def run_until(m, bh, done, limit=15_000_000):
    t = 0
    while t < limit:
        s = screen_text(m)
        if done(s):
            return s, True
        run_slice(m, bh)
        t += 500_000
    return screen_text(m), False


def send_text(m, bh, s: str):
    for ch in s:
        for b in bh._key_bytes(ch):
            m.kbd_rx += bytes([b])
            m._intr_hook(m.uc, 0x09, None)
            if b < 0x70:
                m.kbd_rx += bytes([b | 0x80])
                m._intr_hook(m.uc, 0x09, None)
        run_slice(m, bh, 200_000)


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
    import bios_harness as bh  # noqa: E402

    with tempfile.TemporaryDirectory() as tmp:
        fx = Path(tmp) / "m26dos-krest.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        com = build_krest_com()
        c = find_free_cluster(fat)
        set_fat12(fat, c, 0x0FFF)
        data[11 * bps + (c - 2) * bps : 11 * bps + (c - 2) * bps + len(com)] = com
        slot = next(i for i in range(192) if root[i * 32] == 0)
        ent = bytearray(32)
        ent[0:11] = b"KREST   COM"
        ent[11] = 0x20
        struct.pack_into("<H", ent, 26, c)
        struct.pack_into("<I", ent, 28, len(com))
        root[slot * 32 : (slot + 1) * 32] = ent
        data[bps : 3 * bps] = fat
        data[3 * bps : 5 * bps] = fat
        data[5 * bps : 11 * bps] = root
        fx.write_bytes(data)

        m = bh.Machine(
            bh.load_banks(str(banks_dir)),
            media=bh.load_raw_fd(str(fx)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.run(0xFFFF, 0x0000, budget=1_000_000)
        _, ok = run_until(m, bh, lambda t: PROMPT in t)
        assert ok, "prompt not reached"

        # Check IVT[22h..26h] non-zero
        ivt = m.uc.mem_read(0x22 * 4, 5 * 4)
        vecs = [struct.unpack_from("<HH", ivt, i * 4) for i in range(5)]

        send_text(m, bh, "KREST\r")
        _, ok = run_until(m, bh, lambda t: t.count(PROMPT) >= 2)
        assert ok, "KREST did not return"

        raw = m.uc.mem_read(0x00800 + 0x0200, 10)
        al24, cf25, b0, cf5c_ok, cf5c_bad, err5c, ok05, _, magic = struct.unpack("<BBBBBBBBH", raw)
        checks = [
            ("ivt_22_26_installed", all((o or s) for o, s in vecs), str(vecs)),
            ("magic", magic == 0x3500, hex(magic)),
            ("int24_fail_03", al24 == 0x03, hex(al24)),
            ("int25_cf_0", cf25 == 0, str(cf25)),
            ("int25_bpb_EB", b0 == 0xEB, hex(b0)),
            ("int21_5c_ok_cf_0", cf5c_ok == 0, str(cf5c_ok)),
            ("int21_5c_bad_cf_1", cf5c_bad == 1, str(cf5c_bad)),
            ("int21_5c_bad_err_06", err5c == 0x06, hex(err5c)),
            ("int21_05_ran", ok05 == 1, str(ok05)),
        ]
        for name, ok_c, val in checks:
            print(f"  [{'PASS' if ok_c else 'FAIL'}] {name} = {val}")
        failed = [c for c in checks if not c[1]]
        if failed:
            return 1
        print(f"PASS: all {len(checks)} SPEC-0035 kernel rest checks passed!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
