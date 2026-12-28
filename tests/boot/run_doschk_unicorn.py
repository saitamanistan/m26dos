#!/usr/bin/env python3
"""SPEC-0021 DOS-native INT 21h compliance runner (builds and runs DOSCHK.COM)."""

import argparse
import os
import struct
import subprocess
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


def inject_file(data: bytearray, fat: bytearray, root: bytearray, name11: bytes, content: bytes):
    bps = 1024
    data_off = 11 * bps
    prev = 0
    first = 0
    off = 0
    while off < len(content) or (len(content) == 0 and first == 0):
        c = find_free_cluster(fat, start=(prev + 1) if prev else 2)
        if first == 0:
            first = c
        if prev:
            set_fat12(fat, prev, c)
        set_fat12(fat, c, 0x0FFF)
        chunk = content[off : off + bps]
        data[data_off + (c - 2) * bps : data_off + (c - 2) * bps + len(chunk)] = chunk
        prev = c
        off += bps
        if len(content) == 0:
            break
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, first)
    struct.pack_into("<I", ent, 28, len(content))
    root[slot * 32 : (slot + 1) * 32] = ent


def assemble_doschk(out_com: Path) -> bytes:
    src_win = str(ROOT / "tests" / "compliance" / "doschk.asm")
    res = subprocess.run(
        ["wsl", "nasm", "-f", "bin", "tests/compliance/doschk.asm", "-o", "build/DOSCHK.COM"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"nasm failed for {src_win}:\n{res.stderr}")
    com = (ROOT / "build" / "DOSCHK.COM").read_bytes()
    out_com.write_bytes(com)
    return com


def build_fixture(base_img: Path, out_img: Path, com: bytes) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])
    inject_file(data, fat, root, b"DOSCHK  COM", com)
    data[fat1_off : fat1_off + len(fat)] = fat
    data[fat2_off : fat2_off + len(fat)] = fat
    data[root_off : root_off + len(root)] = root
    out_img.write_bytes(data)


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(
        chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
        for i in range(2000)
    )


def run_slice(machine, bios_harness, budget: int):
    cs = machine.uc.reg_read(bios_harness.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bios_harness.UC_X86_REG_IP)
    if machine.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    machine.run(cs, ip, budget=budget)


def run_until(machine, bios_harness, done, limit: int, slice_budget: int = 500_000):
    total = 0
    while total < limit:
        text = screen_text(machine)
        if done(text):
            return text, total, True
        run_slice(machine, bios_harness, slice_budget)
        total += slice_budget
    return screen_text(machine), total, False


def send_text(machine, bios_harness, s: str):
    for ch in s:
        for make in bios_harness._key_bytes(ch):
            machine.kbd_rx += bytes([make])
            machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, bios_harness, 100_000)
        run_slice(machine, bios_harness, 250_000)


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
    import bios_harness  # noqa: E402

    with tempfile.TemporaryDirectory() as tmp:
        com = assemble_doschk(Path(tmp) / "DOSCHK.COM")
        fx = Path(tmp) / "m26dos-doschk.img"
        build_fixture(Path(args.image), fx, com)
        banks = bios_harness.load_banks(str(banks_dir))
        m = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(fx)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.run(0xFFFF, 0x0000, budget=1_000_000)
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 15_000_000)
        assert ok, "prompt not reached"

        send_text(m, bios_harness, "DOSCHK\r")
        _, _, ok = run_until(
            m,
            bios_harness,
            lambda t: "DOSCHK DONE" in t and t.count(PROMPT) >= 2,
            120_000_000,
        )
        assert ok, "DOSCHK did not complete"
        # PSP_SEG = 0x0080 -> 0x0800 + 0x0200 = 0x0A00
        res = bytes(m.uc.mem_read(0x0A00, 72))
        pass_cnt, fail_cnt, total_cnt, magic = struct.unpack_from("<HHHH", res, 0)
        assert magic == 0xC0DE, f"bad magic: {magic:#06x}"
        fails = list(res[8 : 8 + min(fail_cnt, 64)])
        print(f"DOSCHK: {pass_cnt}/{total_cnt} PASS, {fail_cnt} FAIL")
        if fails:
            print(f"  FAILED case IDs: {fails}")
            return 1
        print(f"PASS: all {total_cnt} SPEC-0021 DOSCHK.COM compliance cases passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
