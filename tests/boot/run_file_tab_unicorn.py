#!/usr/bin/env python3
"""SPEC-0003 Phase 3.7 test: INT 21h 3Dh/3Fh/3Eh handle I/O + Tab completion."""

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

    def free_slot() -> int:
        for i in range(192):
            if root[i * 32] == 0:
                return i
        raise RuntimeError("root full")

    # 1) DATA.TXT
    c_txt = find_free_cluster(fat)
    set_fat12(fat, c_txt, 0x0FFF)
    txt = b"READ-OK-FROM-3FH!"
    off_txt = data_off + (c_txt - 2) * bps
    data[off_txt : off_txt + len(txt)] = txt
    s1 = free_slot()
    e1 = bytearray(32)
    e1[0:11] = b"DATA    TXT"
    e1[11] = 0x20
    struct.pack_into("<H", e1, 26, c_txt)
    struct.pack_into("<I", e1, 28, len(txt))
    root[s1 * 32 : (s1 + 1) * 32] = e1

    # 2) RDTEST.COM:
    #    Open "DATA.TXT" (3D00h), Read up to 64B (3Fh), append '$', print (09h), close (3Eh), exit (4Ch)
    fname = b"DATA.TXT\x00"
    code = bytearray([
        # mov ax, 0x3D00 ; mov dx, fname_off ; int 0x21 ; jc err
        0xB8, 0x00, 0x3D,
        0xBA, 0x00, 0x00,  # patch -> fname
        0xCD, 0x21,
        0x72, 0x1E,        # jc err (patch)
        # mov bx, ax ; mov ah, 0x3F ; mov cx, 64 ; mov dx, buf_off ; int 0x21 ; jc err
        0x89, 0xC3,
        0xB4, 0x3F,
        0xB9, 0x40, 0x00,
        0xBA, 0x00, 0x00,  # patch -> buf
        0xCD, 0x21,
        0x72, 0x10,        # jc err (patch)
        # mov si, ax ; mov byte [buf + si], '$'
        0x89, 0xC6,
        0xC6, 0x84, 0x00, 0x00, 0x24,  # patch -> buf
        # mov ah, 0x3E ; int 0x21
        0xB4, 0x3E,
        0xCD, 0x21,
        # mov dx, buf_off ; mov ah, 0x09 ; int 0x21
        0xBA, 0x00, 0x00,  # patch -> buf
        0xB4, 0x09,
        0xCD, 0x21,
        # mov ax, 0x4C00 ; int 0x21
        0xB8, 0x00, 0x4C,
        0xCD, 0x21,
    ])
    err_off = len(code)
    err_msg = b"IO-ERR$"
    code.extend([
        0xBA, 0x00, 0x00,  # patch -> err_msg
        0xB4, 0x09,
        0xCD, 0x21,
        0xB8, 0x01, 0x4C,
        0xCD, 0x21,
    ])
    fname_off = 0x100 + len(code)
    code.extend(fname)
    err_msg_off = 0x100 + len(code)
    code.extend(err_msg)
    buf_off = 0x100 + len(code)

    # Patch addresses and relative jumps
    struct.pack_into("<H", code, 4, fname_off)
    code[9] = err_off - 10
    struct.pack_into("<H", code, 18, buf_off)
    code[23] = err_off - 24
    struct.pack_into("<H", code, 28, buf_off)
    struct.pack_into("<H", code, 36, buf_off)
    struct.pack_into("<H", code, err_off + 1, err_msg_off)

    c_com = find_free_cluster(fat, c_txt + 1)
    set_fat12(fat, c_com, 0x0FFF)
    off_com = data_off + (c_com - 2) * bps
    data[off_com : off_com + len(code)] = code
    s2 = free_slot()
    e2 = bytearray(32)
    e2[0:11] = b"RDTEST  COM"
    e2[11] = 0x20
    struct.pack_into("<H", e2, 26, c_com)
    struct.pack_into("<I", e2, 28, len(code))
    root[s2 * 32 : (s2 + 1) * 32] = e2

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


def send_keys(machine, bios_harness, s: str):
    for ch in s:
        if ch == "\t":
            # PC-98 TAB scan code = 0x0F
            machine.kbd_rx += bytes([0x0F])
            machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, bios_harness, 100_000)
        else:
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
        fx = Path(tmp) / "m26dos-file-tab.img"
        build_fixture(Path(args.image), fx)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(fx))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=1, gdc_vsync=True, gdc_vsync_period=200
        )

        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        text, _, ok = run_until(
            machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
        )
        if not ok:
            print("FAIL: prompt not reached")
            return 1

        # 1) Type "RD\t\r" -> Tab completes to "RDTEST" -> executes RDTEST.COM -> prints READ-OK-FROM-3FH!
        send_keys(machine, bios_harness, "RD\t\r")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "READ-OK-FROM-3FH!" in t and t.count(PROMPT) >= 2,
            limit=20_000_000,
        )
        if not ok:
            print("FAIL: Tab completion or 3Dh/3Fh/3Eh handle I/O failed")
            for r in range(10):
                line = text[r * 80 : (r + 1) * 80].rstrip()
                if line:
                    print(f"  [{r:02d}] {line}")
            return 1

        print("PASS: Tab completion (RD -> RDTEST) + INT 21h 3Dh/3Fh/3Eh handle read")
        for r in range(8):
            line = text[r * 80 : (r + 1) * 80].rstrip()
            if line:
                print(f"  [{r:02d}] {line}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
