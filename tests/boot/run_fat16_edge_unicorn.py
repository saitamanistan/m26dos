#!/usr/bin/env python3
"""SPEC-0003 / SPEC-0030 FAT16 edge test:
Verifies on IDE .hdi (FAT16, 512B/sector, spc=1):
  1) Cluster >= 0x0FF8 (0x1000 -> 0x1001) is NOT treated as EOC
  2) INT 21h AH=3Fh advances clusters at 512B boundaries (not hardcoded 1024B)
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
PROMPT = "A:\\>"

ASM_SRC = r"""
bits 16
org 0x0100

start:
    mov ax, 0x3D00
    mov dx, fname
    int 0x21
    jc fail_open
    mov bx, ax

    mov ah, 0x3F
    mov cx, 1024
    mov dx, buf
    int 0x21
    jc fail_read
    cmp ax, 1024
    jne fail_len

    mov ah, 0x3E
    int 0x21

    cmp byte [buf], 'A'
    jne fail_b0
    cmp byte [buf + 511], 'A'
    jne fail_b511
    cmp byte [buf + 512], 'B'
    jne fail_b512
    cmp byte [buf + 1023], 'B'
    jne fail_b1023

    ; Reopen and test AH=42h LSEEK across 512B cluster boundary (0x1000 -> 0x1001)
    mov ax, 0x3D00
    mov dx, fname
    int 0x21
    jc fail_open
    mov bx, ax

    ; SEEK_SET to 512 (start of cluster 0x1001 -> must read 'B')
    mov ax, 0x4200
    xor cx, cx
    mov dx, 512
    int 0x21
    jc fail_seek
    cmp ax, 512
    jne fail_seek
    mov ah, 0x3F
    mov cx, 4
    mov dx, sbuf
    int 0x21
    jc fail_seek
    cmp ax, 4
    jne fail_seek
    cmp byte [sbuf], 'B'
    jne fail_seek
    cmp byte [sbuf + 3], 'B'
    jne fail_seek

    ; SEEK_END to -4 (1020 -> must read 'B')
    mov ax, 0x4202
    mov cx, 0xFFFF
    mov dx, -4
    int 0x21
    jc fail_seek
    cmp ax, 1020
    jne fail_seek
    mov ah, 0x3F
    mov cx, 4
    mov dx, sbuf
    int 0x21
    jc fail_seek
    cmp ax, 4
    jne fail_seek
    cmp byte [sbuf], 'B'
    jne fail_seek

    ; SEEK_SET back to 0 (cluster 0x1000 -> must read 'A')
    mov ax, 0x4200
    xor cx, cx
    xor dx, dx
    int 0x21
    jc fail_seek
    mov ah, 0x3F
    mov cx, 4
    mov dx, sbuf
    int 0x21
    jc fail_seek
    cmp byte [sbuf], 'A'
    jne fail_seek

    mov ah, 0x3E
    int 0x21

    mov dx, msg_ok
    jmp done
fail_open:  mov dx, msg_fopen
    jmp done
fail_read:  mov dx, msg_fread
    jmp done
fail_len:   mov dx, msg_flen
    jmp done
fail_b0:    mov dx, msg_fb0
    jmp done
fail_b511:  mov dx, msg_fb511
    jmp done
fail_b512:  mov dx, msg_fb512
    jmp done
fail_b1023: mov dx, msg_fb1023
    jmp done
fail_seek:  mov dx, msg_fseek
done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

fname:      db "F16HIGH.TXT", 0
msg_ok:     db "F16EDGE:PASS", 0x0D, 0x0A, "$"
msg_fopen:  db "F16EDGE:FAIL_OPEN", 0x0D, 0x0A, "$"
msg_fread:  db "F16EDGE:FAIL_READ", 0x0D, 0x0A, "$"
msg_flen:   db "F16EDGE:FAIL_LEN", 0x0D, 0x0A, "$"
msg_fb0:    db "F16EDGE:FAIL_B0", 0x0D, 0x0A, "$"
msg_fb511:  db "F16EDGE:FAIL_B511", 0x0D, 0x0A, "$"
msg_fb512:  db "F16EDGE:FAIL_B512", 0x0D, 0x0A, "$"
msg_fb1023: db "F16EDGE:FAIL_B1023", 0x0D, 0x0A, "$"
msg_fseek:  db "F16EDGE:FAIL_SEEK", 0x0D, 0x0A, "$"
sbuf:       times 4 db 0
buf:        times 1024 db 0
"""


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
        cwd = ROOT
    elif shutil.which("wsl"):
        src_rel = src.relative_to(ROOT).as_posix()
        dst_rel = dst.relative_to(ROOT).as_posix()
        cmd = ["wsl", "nasm", "-f", "bin", src_rel, "-o", dst_rel]
        cwd = ROOT
    else:
        raise RuntimeError("nasm not found")
    subprocess.run(cmd, cwd=cwd, check=True)


def inject_fat16_file(payload: bytearray, part_lba: int, name11: bytes, cl_chain: list[int], chunks: list[bytes]) -> None:
    bpb_off = part_lba * 512
    spc = payload[bpb_off + 0x0D]
    rsv = struct.unpack_from("<H", payload, bpb_off + 0x0E)[0]
    nfats = payload[bpb_off + 0x10]
    root_ent = struct.unpack_from("<H", payload, bpb_off + 0x11)[0]
    spfat = struct.unpack_from("<H", payload, bpb_off + 0x16)[0]
    fat1_lba = part_lba + rsv
    fat2_lba = fat1_lba + spfat
    root_lba = fat1_lba + nfats * spfat
    root_secs = (root_ent * 32 + 511) // 512
    data_lba = root_lba + root_secs
    cl_bytes = spc * 512

    for i, cl in enumerate(cl_chain):
        nxt = cl_chain[i + 1] if i + 1 < len(cl_chain) else 0xFFFF
        struct.pack_into("<H", payload, fat1_lba * 512 + cl * 2, nxt)
        struct.pack_into("<H", payload, fat2_lba * 512 + cl * 2, nxt)
        off = (data_lba + (cl - 2) * spc) * 512
        payload[off : off + len(chunks[i])] = chunks[i]

    total_len = sum(len(c) for c in chunks)
    for slot in range(root_ent):
        ent_off = root_lba * 512 + slot * 32
        if payload[ent_off] == 0:
            ent = bytearray(32)
            ent[0:11] = name11
            ent[11] = 0x20
            struct.pack_into("<H", ent, 26, cl_chain[0])
            struct.pack_into("<I", ent, 28, total_len)
            payload[ent_off : ent_off + 32] = ent
            return
    raise RuntimeError("no free root slot")


def find_part_lba(payload: bytes) -> int:
    for lba in range(0, 200):
        sec = payload[lba * 512 : (lba + 1) * 512]
        if sec[510:512] == b"\x55\xaa" and sec[11:13] == b"\x00\x02":
            return lba
    raise RuntimeError("BPB not found")


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(
        chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
        for i in range(2000)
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
        asm_path = tmp_path / "f16chk.asm"
        com_path = tmp_path / "F16CHK.COM"
        asm_path.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm_path, com_path)

        hdi_raw = hdi_path.read_bytes()
        hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
        payload = bytearray(hdi_raw[hdr_size:])
        part_lba = find_part_lba(payload)

        # Inject F16HIGH.TXT across clusters 0x1000 -> 0x1001 (above 0x0FF8!)
        inject_fat16_file(payload, part_lba, b"F16HIGH TXT", [0x1000, 0x1001], [b"A" * 512, b"B" * 512])
        # Inject F16CHK.COM at a low cluster (0x0800) so it always loads even before the fix
        inject_fat16_file(payload, part_lba, b"F16CHK  COM", [0x0800], [com_path.read_bytes()])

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
        _, _, ok = run_until(m, bios_harness, lambda t: "m26dos" in t and PROMPT in t, 60_000_000, slice_budget=2_000_000)
        assert ok, "A:\\> prompt not reached"

        send_text(m, bios_harness, "f16chk\r")
        text, _, ok = run_until(m, bios_harness, lambda t: "F16EDGE:" in t, 15_000_000)
        assert ok, f"F16CHK did not output result:\n{text}"
        assert "F16EDGE:PASS" in text, f"F16EDGE failed:\n{text}"

    print("PASS: FAT16 clusters >= 0x0FF8 and 512B cluster boundaries verified!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
