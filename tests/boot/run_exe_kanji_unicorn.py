#!/usr/bin/env python3
"""SPEC-0011 + SPEC-0006 test: MZ .EXE loader (with relocation) and Shift_JIS kanji TVRAM output."""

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


def build_mz_exe() -> bytes:
    """Build a minimal MZ .EXE with 1 relocation fixup.
    Code at image offset 0x0000:
        mov ax, 0x0000      ; <--- relocated by MZ loader to image_seg + 0x0000
        mov ds, ax
        mov dx, msg_off     ; 0x000E
        mov ah, 0x09
        int 0x21
        mov ax, 0x4C00
        int 0x21
    msg at 0x000E: "EXE-RELOC-OK\r\n$"
    """
    code = bytes([
        0xB8, 0x00, 0x00,  # mov ax, imm16 (reloc at seg=0, off=1)
        0x8E, 0xD8,        # mov ds, ax
        0xBA, 0x0E, 0x00,  # mov dx, 0x000E
        0xB4, 0x09,        # mov ah, 0x09
        0xCD, 0x21,        # int 0x21
        0xB8, 0x00, 0x4C,  # mov ax, 0x4C00  <-- wait len before msg is 17!
        0xCD, 0x21,        # int 0x21
    ])
    msg = b"EXE-RELOC-OK\r\n$"
    # Fix msg_off = 0x0011 (17 bytes)
    code = bytes([
        0xB8, 0x00, 0x00,
        0x8E, 0xD8,
        0xBA, 0x11, 0x00,
        0xB4, 0x09,
        0xCD, 0x21,
        0xB8, 0x00, 0x4C,
        0xCD, 0x21,
    ]) + msg

    # Header = 2 paragraphs (32 bytes), 1 relocation entry at offset 0x1C
    hdr = bytearray(32)
    hdr[0:2] = b"MZ"
    total_size = 32 + len(code)
    pages = (total_size + 511) // 512
    last_page = total_size % 512
    struct.pack_into("<H", hdr, 0x02, last_page)
    struct.pack_into("<H", hdr, 0x04, pages)
    struct.pack_into("<H", hdr, 0x06, 1)      # e_crlc = 1 reloc
    struct.pack_into("<H", hdr, 0x08, 2)      # e_cparhdr = 2 paragraphs (32B)
    struct.pack_into("<H", hdr, 0x0A, 0x10)   # e_minalloc
    struct.pack_into("<H", hdr, 0x0C, 0xFFFF) # e_maxalloc
    struct.pack_into("<H", hdr, 0x0E, 0x0010) # e_ss (image_seg + 0x10)
    struct.pack_into("<H", hdr, 0x10, 0x0100) # e_sp
    struct.pack_into("<H", hdr, 0x14, 0x0000) # e_ip
    struct.pack_into("<H", hdr, 0x16, 0x0000) # e_cs
    struct.pack_into("<H", hdr, 0x18, 0x001C) # e_lfarlc = 0x1C
    # Relocation entry: (off=0x0001, seg=0x0000)
    struct.pack_into("<HH", hdr, 0x1C, 0x0001, 0x0000)
    return bytes(hdr) + code


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    exe = build_mz_exe()
    c_exe = find_free_cluster(fat)
    set_fat12(fat, c_exe, 0x0FFF)
    off = data_off + (c_exe - 2) * bps
    data[off : off + len(exe)] = exe
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"EXETEST EXE"
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c_exe)
    struct.pack_into("<I", ent, 28, len(exe))
    root[slot * 32 : (slot + 1) * 32] = ent

    # Also add a tiny Shift_JIS .COM that prints "表" (0x95 0x5C) via INT 21h AH=09h
    kanji_com = bytes([
        0xBA, 0x0C, 0x01,
        0xB4, 0x09,
        0xCD, 0x21,
        0xB8, 0x00, 0x4C,
        0xCD, 0x21,
        0x95, 0x5C, ord('$'),  # 表$
    ])
    c_kj = find_free_cluster(fat, c_exe + 1)
    set_fat12(fat, c_kj, 0x0FFF)
    off2 = data_off + (c_kj - 2) * bps
    data[off2 : off2 + len(kanji_com)] = kanji_com
    slot2 = next(i for i in range(192) if root[i * 32] == 0)
    ent2 = bytearray(32)
    ent2[0:11] = b"KANJI   COM"
    ent2[11] = 0x20
    struct.pack_into("<H", ent2, 26, c_kj)
    struct.pack_into("<I", ent2, 28, len(kanji_com))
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
        fx = Path(tmp) / "m26dos-exe-kj.img"
        build_fixture(Path(args.image), fx)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(fx))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=15, gdc_vsync=True, gdc_vsync_period=200
        )

        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        text, _, ok = run_until(
            machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
        )
        if not ok:
            print("FAIL: prompt not reached")
            return 1

        # 1) MZ .EXE relocation test
        type_command(machine, bios_harness, "EXETEST")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "EXE-RELOC-OK" in t and t.count(PROMPT) >= 2,
            limit=15_000_000,
        )
        if not ok:
            print("FAIL: EXETEST.EXE did not print EXE-RELOC-OK or return to prompt")
            for r in range(8):
                l = text[r * 80 : (r + 1) * 80].rstrip()
                if l:
                    print(f"  [{r:02d}] {l}")
            return 1

        # 2) Shift_JIS "表" (0x95 0x5C) -> PC-98 TVRAM 2-cell kanji (0x3D29, 0x3DA9)
        type_command(machine, bios_harness, "KANJI")
        text, _, ok = run_until(
            machine, bios_harness, lambda t: t.count(PROMPT) >= 3, limit=15_000_000
        )
        if not ok:
            print("FAIL: KANJI.COM did not return to prompt")
            return 1

        vram = machine.uc.mem_read(0xA0000, 4000)
        words = struct.unpack_from("<2000H", vram)
        found_kanji = any(
            words[i] == 0x3D29 and words[i + 1] == 0x3DA9 for i in range(1999)
        )
        if not found_kanji:
            print("FAIL: Shift_JIS 表 (0x95 0x5C) was not rendered as PC-98 kanji (0x3D29, 0x3DA9)")
            return 1

        print("PASS: MZ .EXE relocation (EXE-RELOC-OK) + Shift_JIS kanji TVRAM (表 -> 3D29h/3DA9h)")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
