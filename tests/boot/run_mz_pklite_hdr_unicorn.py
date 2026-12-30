#!/usr/bin/env python3
"""SPEC-0028 test: MZ .EXE header must be stripped so PSP:0100 == load_module:0000.

Matches PKLITE-style executables (like FILMTN.EXE) that set e_cs=FFF0h, e_ip=0100h
and address load-module data via DS:01xx (DS = PSP).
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


def build_pklite_style_exe() -> bytes:
    """Build an MZ .EXE with e_cparhdr=4, e_cs=FFF0h, e_ip=0100h.

    When launched with DS=PSP, CS:IP=(image_seg+FFF0):0100 == PSP:0100.
    The code prints DS:010E ("PKHDR-OK\\r\\n$") — which is only valid if
    the 64-byte MZ header was stripped so load_module:0000 sits at PSP:0100.
    """
    hdr = bytearray(64)
    hdr[0:2] = b"MZ"
    # Fill header area beyond 0x1C with decoy text so unstripped load fails visibly
    decoy = b"PKLITE-HDR-DECOY-STRING-NOT-CODE-$$$"
    assert len(decoy) == 36
    hdr[0x1C : 0x1C + len(decoy)] = decoy
    assert len(hdr) == 64

    # Load module starts at offset 0x0000 (expected at PSP:0100)
    # 0x0000: mov dx, 0x010E  (BA 0E 01)
    # 0x0003: mov ah, 0x09    (B4 09)
    # 0x0005: int 0x21        (CD 21)
    # 0x0007: mov ax, 0x4C00  (B8 00 4C)
    # 0x000A: int 0x21        (CD 21)
    # 0x000C: nop; nop        (90 90)
    # 0x000E: "PKHDR-OK\r\n$"
    code = bytes([
        0xBA, 0x0E, 0x01,
        0xB4, 0x09,
        0xCD, 0x21,
        0xB8, 0x00, 0x4C,
        0xCD, 0x21,
        0x90, 0x90,
    ]) + b"PKHDR-OK\r\n$"

    total_size = len(hdr) + len(code)
    pages = (total_size + 511) // 512
    last_page = total_size % 512
    struct.pack_into("<H", hdr, 0x02, last_page)
    struct.pack_into("<H", hdr, 0x04, pages)
    struct.pack_into("<H", hdr, 0x06, 0)       # e_crlc = 0
    struct.pack_into("<H", hdr, 0x08, 4)       # e_cparhdr = 4 (64 bytes)
    struct.pack_into("<H", hdr, 0x0A, 0x10)    # e_minalloc
    struct.pack_into("<H", hdr, 0x0C, 0xFFFF)  # e_maxalloc
    struct.pack_into("<H", hdr, 0x0E, 0x0010)  # e_ss
    struct.pack_into("<H", hdr, 0x10, 0x0200)  # e_sp
    struct.pack_into("<H", hdr, 0x14, 0x0100)  # e_ip = 0100h
    struct.pack_into("<H", hdr, 0x16, 0xFFF0)  # e_cs = FFF0h (wraps to PSP:0100)
    struct.pack_into("<H", hdr, 0x18, 0x0040)  # e_lfarlc
    return bytes(hdr) + code


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    exe = build_pklite_style_exe()
    c_exe = find_free_cluster(fat)
    set_fat12(fat, c_exe, 0x0FFF)
    off = data_off + (c_exe - 2) * bps
    data[off : off + len(exe)] = exe
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"PKHDR   EXE"
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c_exe)
    struct.pack_into("<I", ent, 28, len(exe))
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
        fx = Path(tmp) / "m26dos-pkhdr.img"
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

        type_command(machine, bios_harness, "PKHDR")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "PKHDR-OK" in t and t.count(PROMPT) >= 2,
            limit=8_000_000,
        )
        if not ok:
            print("FAIL: PKHDR.EXE did not print PKHDR-OK (MZ header not stripped?)")
            for r in range(8):
                l = text[r * 80 : (r + 1) * 80].rstrip()
                if l:
                    print(f"  [{r:02d}] {l}")
            return 1

        print("PASS: MZ header stripped (PSP:0100 == load_module:0000, PKHDR-OK)")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
