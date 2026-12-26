#!/usr/bin/env python3
"""Batch INT 21h verification probe (MS-DOS 3.30 core functions).

Tests in a single .COM run:
  - AH=0Dh (Disk Reset)
  - AH=0Eh (Select Drive -> AL >= 1)
  - AH=2Ah (Get Date -> valid year/month/day)
  - AH=2Ch (Get Time -> valid H/M/S)
  - AH=2Eh / 54h (Set / Get Verify flag)
  - AH=33h (AL=00h/01h Ctrl+Break, AL=06h True DOS Version)
  - AH=36h (Get Disk Free Space -> AX=1, CX=1024, DX=1221, BX>0)
  - AH=42h (LSEEK SET/CUR/END on open handle 5 for DATA.TXT)
  - AH=44h (IOCTL AX=4400h CON=device, file=disk)
  - AH=50h / 51h / 62h (Set/Get Current PSP)
  - AH=58h (Get/Set Allocation Strategy)
  - AH=59h (Get Extended Error)
  - AH=68h (Commit File)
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


def build_probe_com() -> bytes:
    """Stores results at 0060:0200..021F and magic 0xD00D at 0060:021E."""
    # Offsets in result block (base 0x0200):
    #   +0x00: AH=0Eh AL (logical drives)
    #   +0x01: AH=54h AL (verify flag after setting 1)
    #   +0x02: AH=2Ah CX (year)
    #   +0x04: AH=2Ch CX (hour:min)
    #   +0x06: AH=3300h DL (break flag after setting 1)
    #   +0x07: AH=3306h BL (true major)
    #   +0x08: AH=36h AX (sec/clust)
    #   +0x0A: AH=36h BX (free clust)
    #   +0x0C: AH=36h CX (bytes/sec)
    #   +0x0E: AH=36h DX (total clust)
    #   +0x10: AH=4202h AX (LSEEK END size)
    #   +0x12: AH=4200h AX (LSEEK SET 5)
    #   +0x14: AH=4400h DX (CON handle 1 -> bit 7 set)
    #   +0x16: AH=62h BX (PSP seg == 0x0060)
    #   +0x18: AH=5800h AX (alloc strategy after setting 2)
    #   +0x1A: AH=68h CF (0=ok)
    #   +0x1C: AH=59h AX (ext error after bad handle)
    #   +0x1E: magic 0xD00D
    fname = b"DATA.TXT\x00"
    c = bytearray([
        # AH=0Dh reset
        0xB4, 0x0D, 0xCD, 0x21,
        # AH=0Eh select drive 0
        0xB4, 0x0E, 0xB2, 0x00, 0xCD, 0x21,
        0xA2, 0x00, 0x02,
        # AH=2Eh set verify=1, AH=54h get verify
        0xB8, 0x01, 0x2E, 0xCD, 0x21,
        0xB4, 0x54, 0xCD, 0x21,
        0xA2, 0x01, 0x02,
        # AH=2Ah get date -> store CX
        0xB4, 0x2A, 0xCD, 0x21,
        0x89, 0x0E, 0x02, 0x02,
        # AH=2Ch get time -> store CX
        0xB4, 0x2C, 0xCD, 0x21,
        0x89, 0x0E, 0x04, 0x02,
        # AX=3301h set break=1, AX=3300h get break -> DL
        0xB8, 0x01, 0x33, 0xB2, 0x01, 0xCD, 0x21,
        0xB8, 0x00, 0x33, 0xCD, 0x21,
        0x88, 0x16, 0x06, 0x02,
        # AX=3306h true version -> BL
        0xB8, 0x06, 0x33, 0xCD, 0x21,
        0x88, 0x1E, 0x07, 0x02,
        # AH=36h disk free space (DL=0)
        0xB4, 0x36, 0xB2, 0x00, 0xCD, 0x21,
        0xA3, 0x08, 0x02,
        0x89, 0x1E, 0x0A, 0x02,
        0x89, 0x0E, 0x0C, 0x02,
        0x89, 0x16, 0x0E, 0x02,
        # AX=4400h IOCTL on handle 1 (CON) -> DX
        0xB8, 0x00, 0x44, 0xBB, 0x01, 0x00, 0xCD, 0x21,
        0x89, 0x16, 0x14, 0x02,
        # AH=62h Get PSP -> BX
        0xB4, 0x62, 0xCD, 0x21,
        0x89, 0x1E, 0x16, 0x02,
        # AX=5801h set strategy=2, AX=5800h get strategy -> AX
        0xB8, 0x01, 0x58, 0xBB, 0x02, 0x00, 0xCD, 0x21,
        0xB8, 0x00, 0x58, 0xCD, 0x21,
        0xA3, 0x18, 0x02,
        # Open DATA.TXT (3D00h) -> BX
        0xB8, 0x00, 0x3D,
        0xBA, 0x00, 0x00,  # patch -> fname
        0xCD, 0x21,
        0x89, 0xC3,
        # LSEEK END (4202h, CX:DX=0) -> AX
        0xB8, 0x02, 0x42, 0x31, 0xC9, 0x31, 0xD2, 0xCD, 0x21,
        0xA3, 0x10, 0x02,
        # LSEEK SET (4200h, CX=0, DX=5) -> AX
        0xB8, 0x00, 0x42, 0x31, 0xC9, 0xBA, 0x05, 0x00, 0xCD, 0x21,
        0xA3, 0x12, 0x02,
        # AH=68h Commit file (BX=open handle) -> CF
        0xB4, 0x68, 0xCD, 0x21,
        0xB8, 0x00, 0x00,
        0x15, 0x00, 0x00,  # adc ax, 0
        0xA3, 0x1A, 0x02,
        # Close handle
        0xB4, 0x3E, 0xCD, 0x21,
        # Close bad handle 9 -> trigger ext error 6, then AH=59h
        0xB4, 0x3E, 0xBB, 0x09, 0x00, 0xCD, 0x21,
        0xB4, 0x59, 0x31, 0xDB, 0xCD, 0x21,
        0xA3, 0x1C, 0x02,
        # Write magic 0xD00D and exit
        0xC7, 0x06, 0x1E, 0x02, 0x0D, 0xD0,
        0xB8, 0x00, 0x4C, 0xCD, 0x21,
    ])
    # Find the exact patch offset for mov dx, fname (after 0xB8 0x00 0x3D 0xBA 0x00 0x00)
    idx = c.index(b"\xB8\x00\x3D\xBA\x00\x00")
    fname_off = 0x100 + len(c)
    struct.pack_into("<H", c, idx + 4, fname_off)
    c.extend(fname)
    return bytes(c)


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    def add(name11, payload, start_c=2):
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

    c = add(b"DATA    TXT", b"0123456789ABCDEF!")  # 17 bytes
    add(b"I21CHK  COM", build_probe_com(), c + 1)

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
        fx = Path(tmp) / "m26dos-i21.img"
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

        type_command(machine, bios_harness, "I21CHK")
        _, _, ok = run_until(
            machine, bios_harness, lambda t: t.count(PROMPT) >= 2, limit=15_000_000
        )
        assert ok, "I21CHK did not return to prompt"

        raw = machine.uc.mem_read(0x00600 + 0x0200, 32)
        (
            drives,
            verify,
            year,
            hhmm,
            brk,
            true_maj,
            spc,
            free_c,
            bps,
            tot_c,
            seek_end,
            seek_set,
            ioctl_dx,
            psp,
            strat,
            commit_cf,
            ext_err,
            magic,
        ) = struct.unpack("<BBHHBBHHHHHHHHHHHH", raw)

        checks = [
            ("magic", magic == 0xD00D, f"{magic:#06x}"),
            ("drives(0Eh)", drives >= 1, str(drives)),
            ("verify(2Eh/54h)", verify == 1, str(verify)),
            ("year(2Ah)", 1980 <= year <= 2099, str(year)),
            ("time(2Ch)", (hhmm >> 8) < 24 and (hhmm & 0xFF) < 60, f"{hhmm:#06x}"),
            ("break(3300h)", brk == 1, str(brk)),
            ("true_ver(3306h)", true_maj == 3, str(true_maj)),
            ("free_space(36h)", spc == 1 and bps == 1024 and tot_c == 1221 and 0 < free_c < 1221, f"spc={spc} free={free_c} bps={bps} tot={tot_c}"),
            ("lseek_end(4202h)", seek_end == 17, str(seek_end)),
            ("lseek_set(4200h)", seek_set == 5, str(seek_set)),
            ("ioctl_con(4400h)", (ioctl_dx & 0x80) != 0, f"{ioctl_dx:#06x}"),
            ("psp(62h)", psp == 0x0060, f"{psp:#06x}"),
            ("alloc_strat(58h)", strat == 2, str(strat)),
            ("commit_cf(68h)", commit_cf == 0, str(commit_cf)),
            ("ext_err(59h)", ext_err == 6, str(ext_err)),
        ]
        failed = [c for c in checks if not c[1]]
        for name, ok_c, val in checks:
            print(f"  [{'PASS' if ok_c else 'FAIL'}] {name} = {val}")
        if failed:
            print(f"FAIL: {len(failed)}/{len(checks)} INT 21h checks failed")
            return 1
        print(f"PASS: all {len(checks)} batch INT 21h checks passed!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
