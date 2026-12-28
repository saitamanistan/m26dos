#!/usr/bin/env python3
"""SPEC-0003 Phase 3.6 test: LFN DIR, TYPE, and external .COM execution in HMA mode."""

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
        ent[12] = 0x00
        ent[13] = csum
        for k, off in enumerate(slot_offs):
            pos = base + k
            if pos < len(u16):
                val = u16[pos]
            elif pos == len(u16):
                val = 0x0000
            else:
                val = 0xFFFF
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


def build_fixture_image(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off = 1 * bps
    fat2_off = 3 * bps
    root_off = 5 * bps
    data_off = 11 * bps

    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    def find_free_slots(count: int) -> int:
        run = 0
        for i in range(192):
            b0 = root[i * 32]
            if b0 == 0x00:
                if i + count <= 192:
                    return i
                break
            run = 0
        raise RuntimeError(f"no {count} contiguous free root entries")

    # 1) Inject VFAT LFN file "very long filename test.txt" (SFN: VERYLO~1TXT)
    sfn_txt = b"VERYLO~1TXT"
    txt_body = b"hello from m26dos TYPE!\r\n"
    c_txt = find_free_cluster(fat)
    set_fat12(fat, c_txt, 0x0FFF)
    off_txt = data_off + (c_txt - 2) * bps
    data[off_txt : off_txt + len(txt_body)] = txt_body

    lfn_ents = make_lfn_entries("very long filename test.txt", sfn_txt)
    n_lfn = len(lfn_ents) // 32
    slot = find_free_slots(n_lfn + 1)
    root[slot * 32 : (slot + n_lfn) * 32] = lfn_ents
    sfn_ent = bytearray(32)
    sfn_ent[0:11] = sfn_txt
    sfn_ent[11] = 0x20  # archive
    struct.pack_into("<H", sfn_ent, 26, c_txt)
    struct.pack_into("<I", sfn_ent, 28, len(txt_body))
    root[(slot + n_lfn) * 32 : (slot + n_lfn + 1) * 32] = sfn_ent

    # 2) Inject external HELLO.COM:
    #    mov dx, 0x0109 ; mov ah, 0x09 ; int 0x21 ; mov ax, 0x4C42 ; int 0x21
    msg = b"Hello from external .COM!\r\n$"
    hello_com = bytes([
        0xBA, 0x09, 0x01,  # mov dx, 0x0109
        0xB4, 0x09,        # mov ah, 0x09
        0xCD, 0x21,        # int 0x21
        0xB8, 0x42, 0x4C,  # mov ax, 0x4C42 (AH=4Ch, AL=42h)
        0xCD, 0x21,        # int 0x21
    ])
    # Fix DX to actual message offset (12 bytes of code -> 0x010C)
    hello_com = bytes([
        0xBA, 0x0C, 0x01,
        0xB4, 0x09,
        0xCD, 0x21,
        0xB8, 0x42, 0x4C,
        0xCD, 0x21,
    ]) + msg

    c_com = find_free_cluster(fat, c_txt + 1)
    set_fat12(fat, c_com, 0x0FFF)
    off_com = data_off + (c_com - 2) * bps
    data[off_com : off_com + len(hello_com)] = hello_com

    slot2 = find_free_slots(1)
    com_ent = bytearray(32)
    com_ent[0:11] = b"HELLO   COM"
    com_ent[11] = 0x20
    struct.pack_into("<H", com_ent, 26, c_com)
    struct.pack_into("<I", com_ent, 28, len(hello_com))
    root[slot2 * 32 : (slot2 + 1) * 32] = com_ent

    # Write updated FAT1/FAT2 and root dir back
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
        run_slice(machine, bios_harness, 300_000)


def dump_screen(text, rows=16):
    for r in range(rows):
        line = text[r * 80 : (r + 1) * 80].rstrip()
        if line:
            print(f"  [{r:02d}] {line}")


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
        fx_img = Path(tmp) / "m26dos-lfn-exec.img"
        build_fixture_image(Path(args.image), fx_img)

        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(fx_img))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=1, gdc_vsync=True, gdc_vsync_period=200
        )

        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        text, _, ok = run_until(
            machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
        )
        if not ok:
            print("FAIL: prompt not reached")
            dump_screen(text)
            return 1

        # 1) DIR shows VFAT LFN and HELLO.COM
        type_command(machine, bios_harness, "DIR")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "very long filename test.txt" in t
            and "HELLO   COM" in t
            and t.count(PROMPT) >= 2,
            limit=15_000_000,
        )
        if not ok:
            print("FAIL: DIR missing LFN or HELLO.COM")
            dump_screen(text)
            return 1

        # 2) TYPE VERYLO~1.TXT
        type_command(machine, bios_harness, "TYPE VERYLO~1.TXT")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "hello from m26dos TYPE!" in t and t.count(PROMPT) >= 3,
            limit=15_000_000,
        )
        if not ok:
            print("FAIL: TYPE output missing")
            dump_screen(text)
            return 1

        # 3) HELLO (external .COM execution + return to prompt)
        type_command(machine, bios_harness, "HELLO")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "Hello from external .COM!" in t and t.count(PROMPT) >= 4,
            limit=15_000_000,
        )
        if not ok:
            print("FAIL: external HELLO.COM did not execute or return to prompt")
            dump_screen(text)
            return 1

        print("PASS: HMA + LFN DIR + TYPE + external HELLO.COM execution")
        dump_screen(text)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
