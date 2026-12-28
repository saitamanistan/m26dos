#!/usr/bin/env python3
"""SPEC-0016 / Issue #11 test: INT 21h AH=1Bh/1Ch dynamic allocation info.

Boots from IDE HDD (A:, FAT16 512B/sector) and verifies:
  1) AH=1Bh (default A: HDD): CX == 512, AL >= 1, DX > 1221, [DS:BX] == 0xF8
  2) AH=1Ch DL=1 (A: HDD): same as 1Bh
  3) AH=1Ch DL=2 (B: 2HD FDD): AL == 1, CX == 1024, DX == 1221, [DS:BX] == 0xFE
  4) AH=1Ch DL=3 (invalid C:): AL == 0xFF
"""

import argparse
import os
import shutil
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
org 0x0100

start:
    ; 1) AH=1Bh on HDD A:
    mov ah, 0x1B
    int 0x21
    ; Save returned values (DS points to kernel)
    mov [cs:ret_al], al
    mov [cs:ret_cx], cx
    mov [cs:ret_dx], dx
    mov al, [ds:bx]
    mov [cs:ret_mid], al
    push cs
    pop ds

    cmp word [ret_cx], 512
    jne fail_1
    cmp byte [ret_al], 1
    jb fail_1
    cmp word [ret_dx], 1221
    jbe fail_1
    cmp byte [ret_mid], 0xF8
    jne fail_1

    ; 2) AH=1Ch DL=1 (A: HDD)
    mov ah, 0x1C
    mov dl, 1
    int 0x21
    mov [cs:ret_al], al
    mov [cs:ret_cx], cx
    mov [cs:ret_dx], dx
    mov al, [ds:bx]
    mov [cs:ret_mid], al
    push cs
    pop ds

    cmp word [ret_cx], 512
    jne fail_2
    cmp byte [ret_mid], 0xF8
    jne fail_2

    ; 3) AH=1Ch DL=2 (B: 2HD FDD)
    mov ah, 0x1C
    mov dl, 2
    int 0x21
    mov [cs:ret_al], al
    mov [cs:ret_cx], cx
    mov [cs:ret_dx], dx
    mov al, [ds:bx]
    mov [cs:ret_mid], al
    push cs
    pop ds

    cmp byte [ret_al], 1
    jne fail_3
    cmp word [ret_cx], 1024
    jne fail_3
    cmp word [ret_dx], 1221
    jne fail_3
    cmp byte [ret_mid], 0xFE
    jne fail_3

    ; 4) AH=1Ch DL=3 (invalid drive C:) -> AL=0xFF
    mov ah, 0x1C
    mov dl, 3
    int 0x21
    push cs
    pop ds
    cmp al, 0xFF
    jne fail_4

    mov dx, msg_ok
    jmp done

fail_1: mov dx, msg_f1
    jmp done
fail_2: mov dx, msg_f2
    jmp done
fail_3: mov dx, msg_f3
    jmp done
fail_4: mov dx, msg_f4

done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

ret_al:  db 0
ret_mid: db 0
ret_cx:  dw 0
ret_dx:  dw 0
msg_ok:  db "ALLOC1B:PASS", 0x0D, 0x0A, "$"
msg_f1:  db "ALLOC1B:FAIL1", 0x0D, 0x0A, "$"
msg_f2:  db "ALLOC1B:FAIL2", 0x0D, 0x0A, "$"
msg_f3:  db "ALLOC1B:FAIL3", 0x0D, 0x0A, "$"
msg_f4:  db "ALLOC1B:FAIL4", 0x0D, 0x0A, "$"
"""


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
    elif shutil.which("wsl"):
        cmd = ["wsl", "nasm", "-f", "bin", src.relative_to(ROOT).as_posix(), "-o", dst.relative_to(ROOT).as_posix()]
    else:
        raise RuntimeError("nasm not found")
    subprocess.run(cmd, cwd=ROOT, check=True)


def find_part_lba(payload: bytes) -> int:
    sec, head, cyl = struct.unpack_from("<BBH", payload, 512 + 8)
    return (cyl * 4 + head) * 17 + sec


def inject_fat16_file(payload: bytearray, part_lba: int, name11: bytes, cluster: int, content: bytes) -> None:
    sec_sz = 512
    part_off = part_lba * sec_sz
    _, spc, res_sec, nfats, root_ent = struct.unpack_from("<HBHBH", payload, part_off + 11)
    spf = struct.unpack_from("<H", payload, part_off + 22)[0]
    fat1_off = part_off + res_sec * sec_sz
    fat2_off = fat1_off + spf * sec_sz
    root_off = fat1_off + nfats * spf * sec_sz
    root_secs = (root_ent * 32 + sec_sz - 1) // sec_sz
    data_off = root_off + root_secs * sec_sz

    struct.pack_into("<H", payload, fat1_off + cluster * 2, 0xFFFF)
    struct.pack_into("<H", payload, fat2_off + cluster * 2, 0xFFFF)
    cl_off = data_off + (cluster - 2) * spc * sec_sz
    payload[cl_off : cl_off + len(content)] = content

    for i in range(root_ent):
        off = root_off + i * 32
        if payload[off] == 0:
            ent = bytearray(32)
            ent[0:11] = name11
            ent[11] = 0x20
            struct.pack_into("<H", ent, 26, cluster)
            struct.pack_into("<I", ent, 28, len(content))
            payload[off : off + 32] = ent
            return
    raise RuntimeError("root full")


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
        v = self.get(key)
        if v is None:
            raise KeyError(key)
        return v

    def __setitem__(self, key, val):
        off = int(key) * self._sec
        if 0 <= off and off + len(val) <= len(self._buf):
            self._buf[off : off + len(val)] = val
        else:
            super().__setitem__(key, val)


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "\n".join(
        "".join(chr(raw[(r * 80 + c) * 2]) if 0x20 <= raw[(r * 80 + c) * 2] < 0x7F else " " for c in range(80)).rstrip()
        for r in range(25)
    )


def run_slice(machine, bios_harness, budget: int = 500_000) -> None:
    cs = machine.uc.reg_read(bios_harness.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bios_harness.UC_X86_REG_IP)
    if machine.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    machine.run(cs, ip, budget=budget)


def run_until(machine, bios_harness, done, limit: int = 20_000_000, slice_budget: int = 500_000):
    total = 0
    while total < limit:
        text = screen_text(machine)
        if done(text):
            return text, total, True
        run_slice(machine, bios_harness, slice_budget)
        total += slice_budget
    return screen_text(machine), total, False


def send_text(machine, bios_harness, s: str) -> None:
    for ch in s:
        for b in bios_harness._key_bytes(ch):
            machine.kbd_rx += bytes([b])
            machine._intr_hook(machine.uc, 0x09, None)
            if b < 0x70:
                machine.kbd_rx += bytes([b | 0x80])
                machine._intr_hook(machine.uc, 0x09, None)
        run_slice(machine, bios_harness, 200_000)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bios-dir", default=str(DEFAULT_BIOS_DIR))
    ap.add_argument("--hdi", default=str(ROOT / "build" / "m26dos-hdd.hdi"))
    args = ap.parse_args()

    hdi_path = Path(args.hdi)
    if not hdi_path.exists():
        print(f"SKIP: {hdi_path} not built yet")
        return 0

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
        asm = tmp_path / "alloc1b.asm"
        com = tmp_path / "ALLOC1B.COM"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, com)

        hdi_raw = hdi_path.read_bytes()
        hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
        payload = bytearray(hdi_raw[hdr_size:])
        part_lba = find_part_lba(payload)
        inject_fat16_file(payload, part_lba, b"ALLOC1B COM", 0x0800, com.read_bytes())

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

        _, _, ok = run_until(m, bios_harness, lambda t: "m26dos" in t and PROMPT_A in t, 60_000_000, slice_budget=2_000_000)
        assert ok, "A:\\> prompt not reached"

        send_text(m, bios_harness, "alloc1b\r")
        text, _, ok = run_until(m, bios_harness, lambda t: "ALLOC1B:" in t, 15_000_000)
        assert ok, f"ALLOC1B did not print result:\n{text}"
        assert "ALLOC1B:PASS" in text, f"ALLOC1B failed:\n{text}"

    print("PASS: ALLOC1B:PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
