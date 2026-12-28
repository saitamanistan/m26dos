#!/usr/bin/env python3
"""SPEC-0010 Phase 3.9 test: CONFIG.SYS (XMS=OFF) and AUTOEXEC.BAT auto-execution."""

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


def add_root_file(data, fat, root, name11, payload, start_c=2):
    bps = 1024
    data_off = 11 * bps
    c = find_free_cluster(fat, start_c)
    set_fat12(fat, c, 0x0FFF)
    off = data_off + (c - 2) * bps
    data[off : off + len(payload)] = payload
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c)
    struct.pack_into("<I", ent, 28, len(payload))
    root[slot * 32 : (slot + 1) * 32] = ent
    return c


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    c = add_root_file(
        data,
        fat,
        root,
        b"CONFIG  SYS",
        b"; test config\r\nFILES=30\r\nBUFFERS=20\r\nXMS=OFF\r\n",
    )
    c = add_root_file(
        data,
        fat,
        root,
        b"AUTOEXECBAT",
        b"@ECHO OFF\r\nREM boot script\r\nECHO AUTOEXEC-RAN-OK\r\n",
        c + 1,
    )
    # XMSOFF.COM: call INT 2Fh AX=4300h; write AL to [0x0180], magic 0xCAFE at [0x0182], exit
    com = bytes([
        0xB8, 0x00, 0x43,              # mov ax, 0x4300
        0xCD, 0x2F,                    # int 0x2F
        0xA2, 0x80, 0x01,              # mov [0x0180], al
        0xC7, 0x06, 0x82, 0x01, 0xFE, 0xCA,  # mov word [0x0182], 0xCAFE
        0xB8, 0x00, 0x4C,              # mov ax, 0x4C00
        0xCD, 0x21,
    ])
    add_root_file(data, fat, root, b"XMSOFF  COM", com, c + 1)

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
        fx = Path(tmp) / "m26dos-cfg.img"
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

        if "AUTOEXEC-RAN-OK" not in text:
            print("FAIL: AUTOEXEC.BAT did not run before prompt")
            for r in range(6):
                line = text[r * 80 : (r + 1) * 80].rstrip()
                if line:
                    print(f"  [{r:02d}] {line}")
            return 1

        type_command(machine, bios_harness, "XMSOFF")
        text, _, ok = run_until(
            machine, bios_harness, lambda t: t.count(PROMPT) >= 2, limit=15_000_000
        )
        if not ok:
            print("FAIL: XMSOFF did not return")
            return 1

        al, _, magic = struct.unpack("<BBH", machine.uc.mem_read(0x00800 + 0x0180, 4))
        if magic != 0xCAFE:
            print(f"FAIL: XMSOFF magic={magic:#06x}")
            return 1
        if al == 0x80:
            print("FAIL: CONFIG.SYS XMS=OFF did not disable XMS (AL=80h)")
            return 1

        print(f"PASS: CONFIG.SYS (XMS=OFF -> AL={al:#04x}) + AUTOEXEC.BAT (AUTOEXEC-RAN-OK)")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
