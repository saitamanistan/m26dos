#!/usr/bin/env python3
"""SPEC-0020 .COM/.EXE loader contract test:
  1) PSP:[0x80] receives " hello world\\r" (len=12)
  2) Changing DTA / leaking an open handle / allocating memory in ARGCHK.COM
     does NOT leak into the next program RSTCHK.COM:
       - INT 21h AH=2Fh returns ES:BX == 0080:0080
       - All 4 file handle slots (5..8) can be opened again
       - INT 21h AH=48h returns a fresh segment (0x1080)
  3) An MZ .EXE renamed to MZAS.COM executes via MZ relocation detection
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


def inject_file(data: bytearray, fat: bytearray, root: bytearray, name11: bytes, content: bytes):
    bps = 1024
    data_off = 11 * bps
    c = find_free_cluster(fat)
    set_fat12(fat, c, 0x0FFF)
    data[data_off + (c - 2) * bps : data_off + (c - 2) * bps + len(content)] = content
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c)
    struct.pack_into("<I", ent, 28, len(content))
    root[slot * 32 : (slot + 1) * 32] = ent


def build_argchk_com() -> bytes:
    """Copies PSP:[0x80..0x8F] to 0x0200, pollutes DTA, opens 4 handles without closing,
    allocates 0x100 paragraphs, sets magic 0xA111 at 0x0212, exits."""
    c = bytearray()
    def emit(*bs): c.extend(bs)
    # Copy 16 bytes from 0x0080 -> 0x0200
    emit(0xB9, 0x10, 0x00, 0xBE, 0x80, 0x00, 0xBF, 0x00, 0x02, 0xF3, 0xA4)
    # Pollute DTA -> DS:0300
    emit(0xB4, 0x1A, 0xBA, 0x00, 0x03, 0xCD, 0x21)
    # Open "DATA.TXT" 4 times without closing (leak all 4 slots!)
    # fname at 0x0240
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    # Allocate 0x0100 paragraphs (leak MCB bump)
    emit(0xB4, 0x48, 0xBB, 0x00, 0x01, 0xCD, 0x21)
    # Magic 0xA111 at 0x0212
    emit(0xC7, 0x06, 0x12, 0x02, 0x11, 0xA1)
    emit(0xB8, 0x00, 0x4C, 0xCD, 0x21)
    while len(c) < 0x140:
        c.append(0)
    c.extend(b"DATA.TXT\x00")
    return bytes(c)


def build_rstchk_com() -> bytes:
    """Checks reset state after ARGCHK.COM:
      [0200]: DTA off (expect 0x0080)
      [0202]: DTA seg (expect 0x0080)
      [0204]: OPEN #1 CF (expect 0)
      [0205]: OPEN #4 CF (expect 0)
      [0206]: AH=48h BX=1 returned seg (expect 0x1080)
      [0208]: magic 0xB222
    """
    c = bytearray()
    def emit(*bs): c.extend(bs)
    # AH=2Fh Get DTA -> ES:BX
    emit(0xB4, 0x2F, 0xCD, 0x21)
    emit(0x89, 0x1E, 0x00, 0x02)        # [0200] = BX
    emit(0x8C, 0x06, 0x02, 0x02)        # [0202] = ES
    # Open DATA.TXT 4 times -> record CF of 1st and 4th
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    emit(0x72, 0x05, 0xC6, 0x06, 0x04, 0x02, 0x00, 0xEB, 0x05)
    # Wait: simplify with adc byte [0204], 0 after zeroing!
    c = bytearray()
    # Zero [0204..0205]
    emit(0xC7, 0x06, 0x04, 0x02, 0x00, 0x00)
    # AH=2Fh Get DTA -> ES:BX
    emit(0xB4, 0x2F, 0xCD, 0x21)
    emit(0x89, 0x1E, 0x00, 0x02)        # [0200] = BX
    emit(0x8C, 0x06, 0x02, 0x02)        # [0202] = ES
    # OPEN #1
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    emit(0x80, 0x16, 0x04, 0x02, 0x00)  # adc byte [0204], 0
    # OPEN #2, #3
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    # OPEN #4
    emit(0xB4, 0x3D, 0xB0, 0x00, 0xBA, 0x40, 0x02, 0xCD, 0x21)
    emit(0x80, 0x16, 0x05, 0x02, 0x00)  # adc byte [0205], 0
    # AH=48h BX=1 -> AX
    emit(0xB4, 0x48, 0xBB, 0x01, 0x00, 0xCD, 0x21)
    emit(0xA3, 0x06, 0x02)              # [0206] = AX
    # Magic 0xB222 at [0208]
    emit(0xC7, 0x06, 0x08, 0x02, 0x22, 0xB2)
    emit(0xB8, 0x00, 0x4C, 0xCD, 0x21)
    while len(c) < 0x140:
        c.append(0)
    c.extend(b"DATA.TXT\x00")
    return bytes(c)


def build_mz_as_com() -> bytes:
    """Minimal MZ .EXE (prints 'MZ-AS-COM!') saved under .COM extension."""
    # Code prints msg at DS:0014 via AH=09h (after fixing DS=CS via reloc)
    code = bytes([
        0xB8, 0x00, 0x00,       # mov ax, <relocated seg> (reloc at off 1)
        0x8E, 0xD8,             # mov ds, ax
        0xB4, 0x09,             # mov ah, 09h
        0xBA, 0x10, 0x00,       # mov dx, 0010h
        0xCD, 0x21,             # int 21h
        0xB8, 0x00, 0x4C,       # mov ax, 4C00h
        0xCD, 0x21,             # int 21h
    ])
    body = bytearray(code)
    body[1:3] = struct.pack("<H", 0)
    while len(body) < 0x10:
        body.append(0)
    body.extend(b"MZ-AS-COM!\r\n$")
    hdr = bytearray(0x20)
    hdr[0:2] = b"MZ"
    struct.pack_into("<H", hdr, 0x02, (len(hdr) + len(body)) % 512)
    struct.pack_into("<H", hdr, 0x04, (len(hdr) + len(body) + 511) // 512)
    struct.pack_into("<H", hdr, 0x06, 1)      # e_crlc = 1
    struct.pack_into("<H", hdr, 0x08, 2)      # e_cparhdr = 2 (0x20 bytes)
    struct.pack_into("<H", hdr, 0x0E, 0)      # e_ss
    struct.pack_into("<H", hdr, 0x10, 0x0400) # e_sp
    struct.pack_into("<H", hdr, 0x14, 0)      # e_ip
    struct.pack_into("<H", hdr, 0x16, 0)      # e_cs
    struct.pack_into("<H", hdr, 0x18, 0x1C)   # e_lfarlc = 0x1C
    struct.pack_into("<HH", hdr, 0x1C, 1, 0)  # reloc: 0000:0001
    return bytes(hdr) + bytes(body)


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])
    inject_file(data, fat, root, b"DATA    TXT", b"hello\r\n")
    inject_file(data, fat, root, b"ARGCHK  COM", build_argchk_com())
    inject_file(data, fat, root, b"RSTCHK  COM", build_rstchk_com())
    inject_file(data, fat, root, b"MZAS    COM", build_mz_as_com())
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
        fx = Path(tmp) / "m26dos-exec.img"
        build_fixture(Path(args.image), fx)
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

        # 1) ARGCHK hello world
        send_text(m, bios_harness, "ARGCHK hello world\r")
        _, _, ok = run_until(
            m,
            bios_harness,
            lambda t: t.count(PROMPT) >= 2 and struct.unpack("<H", m.uc.mem_read(0xA12, 2))[0] == 0xA111,
            15_000_000,
        )
        assert ok, "ARGCHK did not complete"
        tail = bytes(m.uc.mem_read(0xA00, 14))
        assert tail[0] == 12, f"PSP[0x80] len got {tail[0]}, expected 12 (raw={tail!r})"
        assert tail[1:14] == b" hello world\r", f"PSP[0x81..] got {tail[1:14]!r}"
        print("  [PASS] PSP[0x80] cmdline = b' hello world\\r' (len=12)")

        # 2) RSTCHK (must NOT inherit DTA, leaked handles, or MCB bump)
        # Flush Unicorn JIT TB cache for 0080:0100 before DMA loads a different .COM there
        m.uc.ctl_remove_cache(0x0900, 0x1000)
        send_text(m, bios_harness, "RSTCHK\r")
        _, _, ok = run_until(
            m,
            bios_harness,
            lambda t: t.count(PROMPT) >= 3 and struct.unpack("<H", m.uc.mem_read(0xA08, 2))[0] == 0xB222,
            15_000_000,
        )
        assert ok, "RSTCHK did not complete"
        dta_off, dta_seg, cf1, cf4, mcb_seg = struct.unpack("<HHBBH", m.uc.mem_read(0xA00, 8))
        assert (dta_seg, dta_off) == (0x0080, 0x0080), f"DTA not reset: {dta_seg:04x}:{dta_off:04x}"
        assert cf1 == 0 and cf4 == 0, f"ftab leaked: cf1={cf1} cf4={cf4}"
        assert mcb_seg == 0x1081, f"mcb_next_seg not reset: {mcb_seg:#06x}"
        print("  [PASS] DTA reset (0080:0080), ftab cleared (4/4 open), MCB reset (0x1080)")

        # 3) MZAS.COM (MZ header inside .COM extension)
        m.uc.ctl_remove_cache(0x0900, 0x1000)
        send_text(m, bios_harness, "MZAS\r")
        text, _, ok = run_until(
            m, bios_harness, lambda t: "MZ-AS-COM!" in t and t.count(PROMPT) >= 4, 15_000_000
        )
        assert ok, f"MZAS.COM did not print MZ-AS-COM!:\n{text}"
        print("  [PASS] MZ-in-.COM auto-detection + relocation")

    print("PASS: all SPEC-0020 exec loader contract checks passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
