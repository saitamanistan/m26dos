#!/usr/bin/env python3
"""SPEC-0015 test: INT 21h AX=71A0h, 714Eh, 714Fh, 71A1h (VFAT LFN API)."""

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


def lfn_checksum(sfn11: bytes) -> int:
    s = 0
    for b in sfn11:
        s = (((0x80 if (s & 1) else 0) + (s >> 1) + b) & 0xFF)
    return s


def make_lfn_entries(name: str, sfn11: bytes) -> bytes:
    csum = lfn_checksum(sfn11)
    u16 = [ord(c) for c in name]
    n_ent = (len(u16) + 12) // 13
    slot_offs = (1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30)
    out = bytearray()
    for idx in range(n_ent):
        seq = n_ent - idx
        base = (seq - 1) * 13
        ent = bytearray(32)
        ent[0] = seq | (0x40 if idx == 0 else 0)
        ent[11] = 0x0F
        ent[13] = csum
        for k, off in enumerate(slot_offs):
            pos = base + k
            val = u16[pos] if pos < len(u16) else (0x0000 if pos == len(u16) else 0xFFFF)
            struct.pack_into("<H", ent, off, val)
        out.extend(ent)
    return bytes(out)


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


def build_lfnchk_com() -> bytes:
    """
    1) AX=71A0h volume info -> store BX at [0x0190], CX at [0x0192], DX at [0x0194]
    2) AX=714Eh FindFirst "*.*" (SI=1, ES:DI=0x0200) -> loop 714Fh printing cFileName (+2Ch)
    3) AX=71A1h FindClose
    4) Write magic 0xD00D at [0x0196] and exit 4C00h
    """
    root_s = b"A:\\\x00"
    pat_s = b"*.*\x00"
    c = bytearray([
        # 1) AX=71A0h
        0xB8, 0xA0, 0x71,
        0xBA, 0x00, 0x00,  # p_root @4
        0xBF, 0xA0, 0x01,  # ES:DI = 0x01A0 (fsname)
        0xB9, 0x10, 0x00,
        0xCD, 0x21,
        0x72, 0x00,        # jc fail @15
        0x89, 0x1E, 0x90, 0x01,
        0x89, 0x0E, 0x92, 0x01,
        0x89, 0x16, 0x94, 0x01,
        # 2) AX=714Eh FindFirst "*.*"
        0xB8, 0x4E, 0x71,
        0xBA, 0x00, 0x00,  # p_pat @32
        0xB9, 0x37, 0x00,
        0xBE, 0x01, 0x00,  # SI=1 (DOS date/time)
        0xBF, 0x00, 0x02,  # ES:DI=0x0200
        0xCD, 0x21,
        0x72, 0x00,        # jc done @46
        0x89, 0xC3,        # mov bx, ax (search handle)
    ])
    loop_off = len(c)
    c.extend([
        # print ASCIIZ at [0x022C]
        0xBE, 0x2C, 0x02,
    ])
    pr_off = len(c)
    c.extend([
        0xAC,              # lodsb
        0x08, 0xC0,        # or al, al
        0x74, 0x08,        # jz pr_end (skip 6B body + 2B jmp)
        0x88, 0xC2,        # mov dl, al
        0xB4, 0x02,        # mov ah, 02h
        0xCD, 0x21,
        0xEB, 0x00,        # jmp pr_off (patch)
        # newline
        0xB2, 0x0D, 0xB4, 0x02, 0xCD, 0x21,
        0xB2, 0x0A, 0xB4, 0x02, 0xCD, 0x21,
        # 714Fh FindNext
        0xB8, 0x4F, 0x71,
        0xBE, 0x01, 0x00,
        0xBF, 0x00, 0x02,
        0xCD, 0x21,
        0x73, 0x00,        # jnc loop_off (patch)
        # 71A1h FindClose
        0xB8, 0xA1, 0x71,
        0xCD, 0x21,
    ])
    done_off = len(c)
    c.extend([
        0xC7, 0x06, 0x96, 0x01, 0x0D, 0xD0,
        0xB8, 0x00, 0x4C, 0xCD, 0x21,
    ])
    fail_off = len(c)
    c.extend([
        0xC7, 0x06, 0x96, 0x01, 0xEE, 0xFA,
        0xB8, 0x01, 0x4C, 0xCD, 0x21,
    ])

    off_root = 0x100 + len(c); c.extend(root_s)
    off_pat = 0x100 + len(c); c.extend(pat_s)

    struct.pack_into("<H", c, 4, off_root)
    c[15] = fail_off - 16
    struct.pack_into("<H", c, 32, off_pat)
    c[46] = done_off - 47
    # Patch jmp pr_off (pr_off + 11 -> next is pr_off + 13)
    c[pr_off + 12] = (pr_off - (pr_off + 13)) & 0xFF
    # Patch jnc loop_off (pr_off + 36 -> next is pr_off + 38)
    jnc_idx = pr_off + 36
    c[jnc_idx + 1] = (loop_off - (jnc_idx + 2)) & 0xFF
    return bytes(c)


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    # 1) VFAT LFN file
    sfn_txt = b"VERYLO~1TXT"
    txt_body = b"LFN-API-OK"
    c_txt = find_free_cluster(fat)
    set_fat12(fat, c_txt, 0x0FFF)
    data[data_off + (c_txt - 2) * bps : data_off + (c_txt - 2) * bps + len(txt_body)] = txt_body
    lfn_ents = make_lfn_entries("very long filename test.txt", sfn_txt)
    n_lfn = len(lfn_ents) // 32
    slot = next(i for i in range(192) if root[i * 32] == 0)
    root[slot * 32 : (slot + n_lfn) * 32] = lfn_ents
    ent = bytearray(32)
    ent[0:11] = sfn_txt
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c_txt)
    struct.pack_into("<I", ent, 28, len(txt_body))
    root[(slot + n_lfn) * 32 : (slot + n_lfn + 1) * 32] = ent

    # 2) LFNCHK.COM
    com = build_lfnchk_com()
    c_com = find_free_cluster(fat, c_txt + 1)
    set_fat12(fat, c_com, 0x0FFF)
    data[data_off + (c_com - 2) * bps : data_off + (c_com - 2) * bps + len(com)] = com
    slot2 = next(i for i in range(192) if root[i * 32] == 0)
    ent2 = bytearray(32)
    ent2[0:11] = b"LFNCHK  COM"
    ent2[11] = 0x20
    struct.pack_into("<H", ent2, 26, c_com)
    struct.pack_into("<I", ent2, 28, len(com))
    root[slot2 * 32 : (slot2 + 1) * 32] = ent2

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
        fx = Path(tmp) / "m26dos-lfnapi.img"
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

        type_command(machine, bios_harness, "LFNCHK")
        text, _, ok = run_until(
            machine, bios_harness, lambda t: t.count(PROMPT) >= 2, limit=20_000_000
        )
        assert ok, "LFNCHK did not return"

        bx, cx, dx, magic = struct.unpack(
            "<HHHH", machine.uc.mem_read(0x00800 + 0x0190, 8)
        )
        if magic != 0xD00D:
            print(f"FAIL: LFNCHK magic={magic:#06x} (expected 0xD00D)")
            return 1
        if bx != 0x4006 or cx != 255 or dx != 260:
            print(f"FAIL: 71A0h returned BX={bx:#06x} CX={cx} DX={dx}")
            return 1
        if "very long filename test.txt" not in text:
            print("FAIL: 714Eh/714Fh did not return 'very long filename test.txt'")
            return 1

        print(f"PASS: LFN API 71A0h (BX={bx:#06x}, max={cx}/{dx}) + 714Eh/714Fh/71A1h!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
