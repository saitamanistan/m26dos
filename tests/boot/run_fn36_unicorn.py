#!/usr/bin/env python3
"""SPEC-0013: INT 21h AH=36h (Get Disk Free Space) for HDD (FAT16) and DL drive."""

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
PROMPT_A = "A:\\>"

ASM_SRC = r"""
bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds

    ; 1) DL=0 (default = A: HDD FAT16)
    mov ah, 0x36
    xor dl, dl
    int 0x21
    mov [res0 + 0], ax
    mov [res0 + 2], bx
    mov [res0 + 4], cx
    mov [res0 + 6], dx

    ; 2) DL=1 (explicit A: HDD FAT16)
    mov ah, 0x36
    mov dl, 1
    int 0x21
    mov [res1 + 0], ax
    mov [res1 + 2], bx
    mov [res1 + 4], cx
    mov [res1 + 6], dx

    ; 3) DL=2 (explicit B: FDD 2HD FAT12)
    mov ah, 0x36
    mov dl, 2
    int 0x21
    mov [res2 + 0], ax
    mov [res2 + 2], bx
    mov [res2 + 4], cx
    mov [res2 + 6], dx

    ; 4) DL=9 (invalid drive -> AX=FFFFh)
    mov ah, 0x36
    mov dl, 9
    int 0x21
    mov [res_bad], ax

    ; Copy results to 0x0A00 for harness inspection
    xor ax, ax
    mov es, ax
    mov di, 0x0A00
    mov si, res0
    mov cx, 13
    rep movsw

    ; Print marker
    mov dx, msg_done
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

res0:    times 4 dw 0
res1:    times 4 dw 0
res2:    times 4 dw 0
res_bad: dw 0
msg_done: db "FN36:DONE", 0x0D, 0x0A, "$"
"""


def set_fat12(fat: bytearray, cluster: int, val: int) -> None:
    off = cluster + (cluster >> 1)
    if cluster & 1:
        fat[off] = (fat[off] & 0x0F) | ((val << 4) & 0xF0)
        fat[off + 1] = (val >> 4) & 0xFF
    else:
        fat[off] = val & 0xFF
        fat[off + 1] = (fat[off + 1] & 0xF0) | ((val >> 8) & 0x0F)


def make_2hd_with_com(name11: bytes, content: bytes) -> bytes:
    bps = 1024
    img = bytearray(1232 * bps)
    img[0:3] = b"\xEB\x3C\x90"
    img[3:11] = b"M26DOS  "
    struct.pack_into("<H", img, 0x0B, bps)
    img[0x0D] = 1
    struct.pack_into("<H", img, 0x0E, 1)
    img[0x10] = 2
    struct.pack_into("<H", img, 0x11, 192)
    struct.pack_into("<H", img, 0x13, 1232)
    img[0x15] = 0xFE
    struct.pack_into("<H", img, 0x16, 2)
    struct.pack_into("<H", img, 0x18, 8)
    struct.pack_into("<H", img, 0x1A, 2)

    fat = bytearray(2 * bps)
    fat[0:3] = b"\xFE\xFF\xFF"
    set_fat12(fat, 2, 0x0FFF)
    img[bps : 3 * bps] = fat
    img[3 * bps : 5 * bps] = fat

    root_off = 5 * bps
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, 2)
    struct.pack_into("<I", ent, 28, len(content))
    img[root_off : root_off + 32] = ent

    data_off = 11 * bps
    img[data_off : data_off + len(content)] = content
    return bytes(img)


class _HdiSectors(dict):
    def __init__(self, buf: bytearray, sec: int = 512):
        super().__init__()
        self._buf = buf
        self._sec = sec

    def __contains__(self, key):
        off = int(key) * self._sec
        return 0 <= off and off + self._sec <= len(self._buf)

    def get(self, key, default=None):
        if super().__contains__(key):
            return super().get(key)
        off = int(key) * self._sec
        if 0 <= off and off + self._sec <= len(self._buf):
            return bytes(self._buf[off : off + self._sec])
        return default

    def __getitem__(self, key):
        val = self.get(key)
        if val is None:
            raise KeyError(key)
        return val

    def __setitem__(self, key, val):
        off = int(key) * self._sec
        if 0 <= off and off + len(val) <= len(self._buf):
            self._buf[off : off + len(val)] = val
        else:
            super().__setitem__(key, val)


def run_nasm(src: Path, dst: Path) -> None:
    src_rel = src.relative_to(ROOT).as_posix()
    dst_rel = dst.relative_to(ROOT).as_posix()
    subprocess.run(["wsl", "nasm", "-f", "bin", src_rel, "-o", dst_rel], cwd=ROOT, check=True)


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "\n".join(
        "".join(
            chr(raw[(r * 80 + c) * 2]) if 0x20 <= raw[(r * 80 + c) * 2] < 0x7F else " "
            for c in range(80)
        ).rstrip()
        for r in range(25)
    )


def run_slice(machine, bios_harness, budget: int = 500_000) -> None:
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
    ap.add_argument("--hdi", default=str(ROOT / "build" / "m26dos-hdd.hdi"))
    args = ap.parse_args()

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    ide_rom_path = banks_dir / "pc98ide.bin"
    if not ide_rom_path.exists():
        ide_rom_path = banks_dir / "IDE.ROM"
    ide_rom = ide_rom_path.read_bytes() if ide_rom_path.exists() else None

    work_dir = ROOT / "build" / "tests"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        tmp_path = Path(tmp)
        asm_path = tmp_path / "fn36.asm"
        com_path = tmp_path / "FN36.COM"
        b_path = tmp_path / "b.img"
        asm_path.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm_path, com_path)
        b_path.write_bytes(make_2hd_with_com(b"FN36    COM", com_path.read_bytes()))

        hdi_raw = Path(args.hdi).read_bytes()
        hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
        payload = bytearray(hdi_raw[hdr_size:])

        banks = bios_harness.load_banks(str(banks_dir))
        m = bios_harness.Machine(
            banks,
            media=None,
            ide_present=True,
            ide_rom=ide_rom,
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.ide.words[1] = cyls
        m.ide.words[3] = heads
        m.ide.words[6] = spt
        m.ide.sector_size = sec_sz or 512
        m.ide.sectors = _HdiSectors(payload, sec_sz or 512)

        m.run(0xFFFF, 0x0000, budget=2_000_000)
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT_A in t, 60_000_000, slice_budget=2_000_000)
        assert ok, "A:\\> prompt not reached"

        media_b = bios_harness.load_raw_fd(str(b_path))
        if hasattr(m, "media_drives"):
            m.media_drives[0] = media_b
        elif hasattr(m, "fdc"):
            if hasattr(m.fdc, "media_units"):
                m.fdc.media_units[0] = media_b
            else:
                m.fdc.media = media_b
        m.media = media_b

        send_text(m, bios_harness, "B:\\FN36\r")
        text, _, ok = run_until(m, bios_harness, lambda t: "FN36:DONE" in t, 20_000_000)
        assert ok, f"FN36 did not finish:\n{text}"

        vals = struct.unpack("<13H", m.uc.mem_read(0x0A00, 26))
        r0 = vals[0:4]
        r1 = vals[4:8]
        r2 = vals[8:12]
        r_bad = vals[12]

        assert r0[2] == 512, f"HDD DL=0 bps={r0[2]} != 512"
        assert r0[0] >= 1 and r0[3] > 1221, f"HDD DL=0 unexpected spc/total: {r0}"
        assert 0 < r0[1] <= r0[3], f"HDD DL=0 free={r0[1]} total={r0[3]}"
        assert r1 == r0, f"HDD DL=1 mismatch: {r1} != {r0}"
        assert r2[0] == 1 and r2[2] == 1024 and r2[3] == 1221, f"FDD DL=2 mismatch: {r2}"
        assert r2[1] == 1220, f"FDD DL=2 free={r2[1]} != 1220 (1 cluster used)"
        assert r_bad == 0xFFFF, f"invalid DL=9 AX={r_bad:#06x} != 0xFFFF"

        print(f"PASS: FN36 HDD={r0} FDD={r2} bad={r_bad:#06x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
