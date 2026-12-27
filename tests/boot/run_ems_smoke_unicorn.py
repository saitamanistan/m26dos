#!/usr/bin/env python3
"""SPEC-0018 EMS 4.0 smoke test (INT 67h + EMMXXXX0 + C000h page frame).

Verifies:
  1) INT 21h AX=3567h returns ES:000A == "EMMXXXX0"
  2) AH=40h Get Status -> 00h
  3) AH=46h Get Version -> 00h, AL=40h
  4) AH=41h Get Page Frame -> 00h, BX=C000h
  5) AH=42h Get Free/Total Pages -> total > 0, free == total
  6) AH=43h Allocate 2 pages -> handle DX
  7) AH=44h Map log 0 -> phys 0, write 0xBEEF; Map log 1 -> phys 0, write 0xCAFE;
     Remap log 0 -> phys 0, read back 0xBEEF; Remap log 1 -> phys 0, read back 0xCAFE
  8) AH=45h Deallocate handle -> free == total again
  9) CONFIG.SYS EMS=OFF disables INT 67h (no EMMXXXX0)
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


def build_emschk_com() -> bytes:
    """Results written at 0060:0200..021F:
      [0200..0207]: EMMXXXX0 signature read from [INT67_seg:000A]
      [0208]: AH=40h status (expect 00)
      [0209]: AH=46h status (expect 00)
      [020A]: AH=46h version AL (expect 40)
      [020C]: AH=41h frame BX (expect C000)
      [020E]: AH=42h free BX (before alloc)
      [0210]: AH=42h total DX
      [0212]: AH=43h handle DX
      [0214]: readback page 0 word (expect BEEF)
      [0216]: readback page 1 word (expect CAFE)
      [0218]: AH=42h free BX (after free, expect == total)
      [021A]: magic 0xD00D
    """
    code = bytearray()
    def emit(*bs): code.extend(bs)
    def emit_w(w): code.extend(struct.pack("<H", w))

    # INT 21h AX=3567h -> ES:BX
    emit(0xB8, 0x67, 0x35, 0xCD, 0x21)
    # Copy ES:000A (8 bytes) -> DS:0200
    emit(0xB9, 0x08, 0x00)           # mov cx, 8
    emit(0xBE, 0x0A, 0x00)           # mov si, 0x000A
    emit(0xBF, 0x00, 0x02)           # mov di, 0x0200
    # loop: mov al, [es:si]; mov [di], al; inc si; inc di; loop
    emit(0x26, 0x8A, 0x04, 0x88, 0x05, 0x46, 0x47, 0xE2, 0xF7)

    # AH=40h Get Status
    emit(0xB4, 0x40, 0xCD, 0x67)
    emit(0x88, 0x26, 0x08, 0x02)     # mov [0208], ah

    # AH=46h Get Version
    emit(0xB4, 0x46, 0xCD, 0x67)
    emit(0x88, 0x26, 0x09, 0x02)     # mov [0209], ah
    emit(0xA2, 0x0A, 0x02)           # mov [020A], al

    # AH=41h Get Page Frame -> BX
    emit(0xB4, 0x41, 0xCD, 0x67)
    emit(0x89, 0x1E, 0x0C, 0x02)     # mov [020C], bx

    # AH=42h Get Free/Total -> BX/DX
    emit(0xB4, 0x42, 0xCD, 0x67)
    emit(0x89, 0x1E, 0x0E, 0x02)     # mov [020E], bx
    emit(0x89, 0x16, 0x10, 0x02)     # mov [0210], dx

    # AH=43h Alloc 2 pages -> DX=handle
    emit(0xB4, 0x43, 0xBB, 0x02, 0x00, 0xCD, 0x67)
    emit(0x89, 0x16, 0x12, 0x02)     # mov [0212], dx

    # ES = frame seg [020C]
    emit(0x8E, 0x06, 0x0C, 0x02)

    # Map log 0 -> phys 0, write 0xBEEF
    emit(0xB8, 0x00, 0x44, 0xBB, 0x00, 0x00, 0x8B, 0x16, 0x12, 0x02, 0xCD, 0x67)
    emit(0x26, 0xC7, 0x06, 0x00, 0x00, 0xEF, 0xBE)

    # Map log 1 -> phys 0, write 0xCAFE
    emit(0xB8, 0x00, 0x44, 0xBB, 0x01, 0x00, 0x8B, 0x16, 0x12, 0x02, 0xCD, 0x67)
    emit(0x26, 0xC7, 0x06, 0x00, 0x00, 0xFE, 0xCA)

    # Remap log 0 -> phys 0, read back -> [0214]
    emit(0xB8, 0x00, 0x44, 0xBB, 0x00, 0x00, 0x8B, 0x16, 0x12, 0x02, 0xCD, 0x67)
    emit(0x26, 0xA1, 0x00, 0x00, 0xA3, 0x14, 0x02)

    # Remap log 1 -> phys 0, read back -> [0216]
    emit(0xB8, 0x00, 0x44, 0xBB, 0x01, 0x00, 0x8B, 0x16, 0x12, 0x02, 0xCD, 0x67)
    emit(0x26, 0xA1, 0x00, 0x00, 0xA3, 0x16, 0x02)

    # Deallocate handle
    emit(0xB4, 0x45, 0x8B, 0x16, 0x12, 0x02, 0xCD, 0x67)

    # AH=42h free after dealloc -> [0218]
    emit(0xB4, 0x42, 0xCD, 0x67)
    emit(0x89, 0x1E, 0x18, 0x02)

    # Magic + exit
    emit(0xC7, 0x06, 0x1A, 0x02, 0x0D, 0xD0)
    emit(0xB8, 0x00, 0x4C, 0xCD, 0x21)
    return bytes(code)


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


def build_fixture(base_img: Path, out_img: Path, ems_off: bool = False) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])
    inject_file(data, fat, root, b"EMSCHK  COM", build_emschk_com())
    if ems_off:
        inject_file(data, fat, root, b"CONFIG  SYS", b"EMS=OFF\r\n")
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
        # 1) EMS ON (default)
        fx = Path(tmp) / "m26dos-ems.img"
        build_fixture(Path(args.image), fx, ems_off=False)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(fx))
        m = bios_harness.Machine(
            banks, media=media, ext_mib=15, gdc_vsync=True, gdc_vsync_period=200
        )
        m.run(0xFFFF, 0x0000, budget=1_000_000)
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 15_000_000)
        assert ok, "prompt not reached"
        send_text(m, bios_harness, "EMSCHK\r")
        _, _, ok = run_until(
            m,
            bios_harness,
            lambda t: t.count(PROMPT) >= 2 and struct.unpack("<H", m.uc.mem_read(0xA1A, 2))[0] == 0xD00D,
            15_000_000,
        )
        assert ok, "EMSCHK did not complete"
        r = bytes(m.uc.mem_read(0xA00, 0x1C))
        sig = r[0:8]
        st40, st46, ver = r[8], r[9], r[10]
        frame, free0, total, handle = struct.unpack_from("<HHHH", r, 12)
        p0, p1, free1, magic = struct.unpack_from("<HHHH", r, 20)
        checks = [
            ("sig", sig, b"EMMXXXX0"),
            ("40h_status", st40, 0x00),
            ("46h_status", st46, 0x00),
            ("46h_ver", ver, 0x40),
            ("41h_frame", frame, 0xC000),
            ("42h_total_gt0", total > 0, True),
            ("42h_free_eq_total", free0 == total, True),
            ("43h_handle_nz", handle > 0, True),
            ("page0_rw", p0, 0xBEEF),
            ("page1_rw", p1, 0xCAFE),
            ("45h_free_restored", free1 == total, True),
            ("magic", magic, 0xD00D),
        ]
        for name, got, exp in checks:
            assert got == exp, f"{name}: got {got!r}, expected {exp!r}"
            print(f"  [PASS] {name} = {got!r}")

        # 2) EMS=OFF in CONFIG.SYS disables INT 67h
        fx_off = Path(tmp) / "m26dos-ems-off.img"
        build_fixture(Path(args.image), fx_off, ems_off=True)
        m2 = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(fx_off)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m2.run(0xFFFF, 0x0000, budget=1_000_000)
        _, _, ok = run_until(m2, bios_harness, lambda t: PROMPT in t, 15_000_000)
        assert ok, "prompt not reached (EMS=OFF)"
        ivec67 = bytes(m2.uc.mem_read(0x67 * 4, 4))
        assert ivec67 == b"\x00\x00\x00\x00", f"EMS=OFF but INT 67h = {ivec67.hex()}"
        print("  [PASS] EMS=OFF -> INT 67h vector is 0000:0000")

    print("PASS: all 13 SPEC-0018 EMS 4.0 checks passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
