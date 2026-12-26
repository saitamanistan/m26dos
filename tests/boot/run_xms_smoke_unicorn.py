#!/usr/bin/env python3
"""SPEC-0009 Phase 3.8 test: INT 2Fh AX=4300h/4310h + XMS AH=00h/01h/08h (ext_mib=15)."""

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


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    # XMSCHK.COM:
    #   1) INT 2Fh AX=4300h -> require AL==80h
    #   2) INT 2Fh AX=4310h -> save ES:BX at [0x0180]
    #   3) call far [0x0180] AH=08h -> store AX at [0x0184]
    #   4) call far [0x0180] AH=01h -> store AX at [0x0186], BL at [0x0188]
    #   5) write magic 0xD00D at [0x018A], print "XMS-DONE$" and exit 4C00h
    msg = b"XMS-DONE$"
    code = bytearray([
        0xB8, 0x00, 0x43,              # mov ax, 0x4300
        0xCD, 0x2F,                    # int 0x2F
        0x3C, 0x80,                    # cmp al, 0x80
        0x75, 0x26,                    # jne fail
        0xB8, 0x10, 0x43,              # mov ax, 0x4310
        0xCD, 0x2F,                    # int 0x2F
        0x89, 0x1E, 0x80, 0x01,        # mov [0x0180], bx
        0x8C, 0x06, 0x82, 0x01,        # mov [0x0182], es
        0xB4, 0x08,                    # mov ah, 0x08 (Query Free EMB)
        0xFF, 0x1E, 0x80, 0x01,        # call far [0x0180]
        0xA3, 0x84, 0x01,              # mov [0x0184], ax (free KB)
        0xB4, 0x01,                    # mov ah, 0x01 (Request HMA -> expect BL=91h)
        0xFF, 0x1E, 0x80, 0x01,        # call far [0x0180]
        0xA3, 0x86, 0x01,              # mov [0x0186], ax
        0x88, 0x1E, 0x88, 0x01,        # mov [0x0188], bl
        0xC7, 0x06, 0x8A, 0x01, 0x0D, 0xD0,  # mov word [0x018A], 0xD00D
        0xBA, 0x00, 0x00,              # mov dx, msg_off (patched)
        0xB4, 0x09,
        0xCD, 0x21,
        0xB8, 0x00, 0x4C,
        0xCD, 0x21,
    ])
    fail_off = len(code)
    code.extend([
        0xC7, 0x06, 0x8A, 0x01, 0xEE, 0xFA,  # mov word [0x018A], 0xFAEE
        0xB8, 0x01, 0x4C,
        0xCD, 0x21,
    ])
    msg_off = 0x100 + len(code)
    code.extend(msg)
    # Patch jne fail (at index 7, next IP = 9)
    code[8] = fail_off - 9
    # Patch msg_off (at index 51)
    struct.pack_into("<H", code, 51, msg_off)

    c_com = find_free_cluster(fat)
    set_fat12(fat, c_com, 0x0FFF)
    off_com = data_off + (c_com - 2) * bps
    data[off_com : off_com + len(code)] = code
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"XMSCHK  COM"
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c_com)
    struct.pack_into("<I", ent, 28, len(code))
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
        fx = Path(tmp) / "m26dos-xms.img"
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

        type_command(machine, bios_harness, "XMSCHK")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: t.count(PROMPT) >= 2,
            limit=15_000_000,
        )
        if not ok:
            print("FAIL: XMSCHK did not return to prompt")
            return 1

        # Result block lives at 0060:0180 (physical 0x00780)
        res = machine.uc.mem_read(0x00800 + 0x0180, 12)
        entry_off, entry_seg, free_kb, hma_ax, hma_bl, _, magic = struct.unpack(
            "<HHHHBBH", res
        )
        if magic != 0xD00D:
            print(f"FAIL: XMS check magic={magic:#06x} (expected 0xD00D)")
            return 1
        want_kb = 15 * 1024 - 64
        if free_kb != want_kb:
            print(f"FAIL: XMS free_kb={free_kb} != expected {want_kb}")
            return 1
        if hma_ax != 0 or hma_bl != 0x91:
            print(f"FAIL: HMA request returned AX={hma_ax:#06x} BL={hma_bl:#04x} (want 0, 0x91)")
            return 1

        print(
            f"PASS: XMS 3.00 | entry={entry_seg:04X}:{entry_off:04X} | free={free_kb} KB | HMA in-use (BL=91h)"
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
