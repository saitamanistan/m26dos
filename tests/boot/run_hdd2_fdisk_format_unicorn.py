#!/usr/bin/env python3
"""Regression test for FDISK.COM + FORMAT.COM on a blank second IDE HDD (HDD2, AL=0x01)."""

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


def assemble_com(asm: str) -> bytes:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        src = Path(td) / "prog.asm"
        dst = Path(td) / "prog.com"
        src.write_text(asm, encoding="utf-8")
        if shutil.which("nasm"):
            cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
        else:
            cmd = ["wsl", "nasm", "-f", "bin", src.name, "-o", dst.name]
        subprocess.run(cmd, cwd=td, check=True)
        return dst.read_bytes()


def find_pc98_disk() -> str:
    env = os.environ.get("PC98_DISK")
    if env and Path(env).exists():
        return env
    cand = ROOT.parent / "pc98-disk" / "pc98-disk.exe"
    if cand.exists():
        return str(cand)
    cand2 = ROOT.parent / "pc98-disk" / "pc98-disk"
    if cand2.exists():
        return str(cand2)
    found = shutil.which("pc98-disk")
    if found:
        return found
    raise RuntimeError("pc98-disk not found")


class _BufSectors(dict):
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
        if 0 <= off and off + self._sec <= len(self._buf):
            self._buf[off : off + self._sec] = val
        else:
            super().__setitem__(key, val)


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
    sys.path.insert(0, str(ROOT / "tests" / "boot"))
    import bios_harness  # noqa: E402
    from run_hdd_boot_unicorn import run_until, send_text  # noqa: E402

    ide_rom_path = banks_dir / "pc98ide.bin"
    if not ide_rom_path.exists():
        ide_rom_path = banks_dir / "IDE.ROM"
    ide_rom = ide_rom_path.read_bytes()

    hdi_raw = hdi_path.read_bytes()
    hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
    hdd1_buf = bytearray(hdi_raw[hdr_size:])
    hdd2_buf = bytearray(len(hdd1_buf))  # blank 20MB second HDD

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
    m.ide.sector_size = sec_sz
    m.ide.sectors = _BufSectors(hdd1_buf, sec_sz)

    slave = m.ide.attach_slave()
    slave.words[1] = cyls
    slave.words[3] = heads
    slave.words[6] = spt
    slave.sector_size = sec_sz
    slave.sectors = _BufSectors(hdd2_buf, sec_sz)

    m.run(0xFFFF, 0x0000, budget=2_000_000)
    s, _, ok = run_until(m, bios_harness, lambda t: "m26dos" in t and PROMPT in t, 60_000_000, slice_budget=2_000_000)
    assert ok, f"HDD boot failed:\n{s[:800]}"

    # 1) FDISK: create partition #1 on HDD2, display it, then exit
    send_text(m, bios_harness, "fdisk\r")
    s, _, ok = run_until(m, bios_harness, lambda t: "Choice:" in t, 25_000_000)
    assert ok, f"FDISK menu not shown:\n{s[:800]}"
    send_text(m, bios_harness, "2y")
    s, _, ok = run_until(m, bios_harness, lambda t: "Partition created." in t, 25_000_000)
    assert ok, f"FDISK create failed:\n{s[:800]}"
    send_text(m, bios_harness, "1")
    s, _, ok = run_until(m, bios_harness, lambda t: "MID=21 SID=81" in t, 25_000_000)
    assert ok, f"FDISK display mismatch:\n{s[:800]}"
    send_text(m, bios_harness, "4")
    s, _, ok = run_until(m, bios_harness, lambda t: t.rstrip().endswith(PROMPT), 25_000_000)
    assert ok, f"FDISK exit did not return to prompt:\n{s[-400:]}"

    # Verify HDD2 LBA 0 signature and LBA 1 PC-98 partition entry
    assert hdd2_buf[510:512] == b"\x55\xAA", "HDD2 LBA 0 missing 0xAA55"
    assert hdd2_buf[512:514] == b"\x21\x81", f"unexpected MID/SID: {hdd2_buf[512:514].hex()}"
    assert hdd2_buf[512 + 16 : 512 + 22] == b"MS-DOS", "unexpected partition label"

    # 2) FORMAT B: format newly partitioned HDD2 as FAT16
    send_text(m, bios_harness, "format b:\r")
    s, _, ok = run_until(m, bios_harness, lambda t: "(HDD2 FAT16)?" in t, 25_000_000)
    assert ok, f"FORMAT B: did not detect HDD2:\n{s[:800]}"
    send_text(m, bios_harness, "y")
    s, _, ok = run_until(m, bios_harness, lambda t: "Format complete (HDD2 FAT16" in t, 60_000_000)
    assert ok, f"FORMAT B: did not complete:\n{s[:800]}"

    # Verify FAT16 BPB & FAT1/FAT2 signatures at part_lba = heads * spt
    part_lba = heads * spt
    part_off = part_lba * 512
    assert hdd2_buf[part_off + 510 : part_off + 512] == b"\x55\xAA", "BPB missing 0xAA55"
    bps, spc, res, nfats, root_ent = struct.unpack_from("<HBHBH", hdd2_buf, part_off + 11)
    spf = struct.unpack_from("<H", hdd2_buf, part_off + 22)[0]
    assert bps == 512 and spc == 1 and res == 1 and nfats == 2 and root_ent == 512
    fat1_off = part_off + res * 512
    fat2_off = fat1_off + spf * 512
    assert hdd2_buf[fat1_off : fat1_off + 4] == b"\xF8\xFF\xFF\xFF", "FAT1 sig mismatch"
    assert hdd2_buf[fat2_off : fat2_off + 4] == b"\xF8\xFF\xFF\xFF", "FAT2 sig mismatch"

    # 3) Reboot with the formatted HDD2 attached and verify kernel mount (IOCTL/ALLOC/MKDIR/CREATE/WRITE/READ/DIR/TYPE)
    test_com = assemble_com(
        r"""
bits 16
org 0x0100

start:
    push cs
    pop ds
    push cs
    pop es

    ; IOCTL 4408h: B: (BL=2) must be fixed disk (AX=1)
    mov ax, 0x4408
    mov bl, 2
    int 0x21
    jc fail_rem
    cmp ax, 1
    jne fail_rem

    ; AH=1Ch: B: (DL=2) must report 512 bytes/sector (clobbers DS per MS-DOS spec)
    push ds
    mov ah, 0x1C
    mov dl, 2
    int 0x21
    pop ds
    cmp al, 0xFF
    je fail_alloc
    cmp cx, 512
    jne fail_alloc

    ; MKDIR B:\SUB
    mov ah, 0x39
    mov dx, dir_sub
    int 0x21
    jc fail_mkdir

    ; CREATE + WRITE + CLOSE B:\AUTOEXEC.BAT
    mov ah, 0x3C
    xor cx, cx
    mov dx, file_root
    int 0x21
    jc fail_cr1
    mov bx, ax
    mov ah, 0x40
    mov cx, payload_len
    mov dx, payload
    int 0x21
    jc fail_wr1
    cmp ax, payload_len
    jne fail_wr1
    mov ah, 0x3E
    int 0x21
    jc fail_cl1

    ; CREATE + WRITE + CLOSE B:\SUB\TEST.BAT
    mov ah, 0x3C
    xor cx, cx
    mov dx, file_sub
    int 0x21
    jc fail_cr2
    mov bx, ax
    mov ah, 0x40
    mov cx, payload_len
    mov dx, payload
    int 0x21
    jc fail_wr2
    cmp ax, payload_len
    jne fail_wr2
    mov ah, 0x3E
    int 0x21
    jc fail_cl2

    ; READ BACK B:\SUB\TEST.BAT and compare
    mov ah, 0x3D
    xor al, al
    mov dx, file_sub
    int 0x21
    jc fail_op
    mov bx, ax
    mov ah, 0x3F
    mov cx, payload_len
    mov dx, rd_buf
    int 0x21
    jc fail_rd
    cmp ax, payload_len
    jne fail_rd
    mov ah, 0x3E
    int 0x21
    mov si, payload
    mov di, rd_buf
    mov cx, payload_len
    cld
    repe cmpsb
    jne fail_cmp

    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

fail_rem:   mov dx, m_rem
            jmp fail_out
fail_alloc: mov dx, m_alloc
            jmp fail_out
fail_mkdir: mov dx, m_mkdir
            jmp fail_out
fail_cr1:   mov dx, m_cr1
            jmp fail_out
fail_wr1:   mov dx, m_wr1
            jmp fail_out
fail_cl1:   mov dx, m_cl1
            jmp fail_out
fail_cr2:   mov dx, m_cr2
            jmp fail_out
fail_wr2:   mov dx, m_wr2
            jmp fail_out
fail_cl2:   mov dx, m_cl2
            jmp fail_out
fail_op:    mov dx, m_op
            jmp fail_out
fail_rd:    mov dx, m_rd
            jmp fail_out
fail_cmp:   mov dx, m_cmp
fail_out:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

dir_sub:   db "B:\SUB", 0
file_root: db "B:\AUTOEXEC.BAT", 0
file_sub:  db "B:\SUB\TEST.BAT", 0
payload:   db "HDD2_OK_PATH=A:\BIN", 13, 10
payload_len equ $ - payload
msg_ok:    db "HDD2T:PASS", 13, 10, "$"
m_rem:     db "HDD2T:FAIL-REM", 13, 10, "$"
m_alloc:   db "HDD2T:FAIL-ALLOC", 13, 10, "$"
m_mkdir:   db "HDD2T:FAIL-MKDIR", 13, 10, "$"
m_cr1:     db "HDD2T:FAIL-CR1", 13, 10, "$"
m_wr1:     db "HDD2T:FAIL-WR1", 13, 10, "$"
m_cl1:     db "HDD2T:FAIL-CL1", 13, 10, "$"
m_cr2:     db "HDD2T:FAIL-CR2", 13, 10, "$"
m_wr2:     db "HDD2T:FAIL-WR2", 13, 10, "$"
m_cl2:     db "HDD2T:FAIL-CL2", 13, 10, "$"
m_op:      db "HDD2T:FAIL-OP", 13, 10, "$"
m_rd:      db "HDD2T:FAIL-RD", 13, 10, "$"
m_cmp:     db "HDD2T:FAIL-CMP", 13, 10, "$"
rd_buf:    times 64 db 0
"""
    )

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        tmp_hdi = Path(td) / "hdd1.hdi"
        tmp_com = Path(td) / "HDD2T.COM"
        tmp_hdi.write_bytes(hdi_raw)
        tmp_com.write_bytes(test_com)
        pc98_disk = find_pc98_disk()
        subprocess.run(
            [sys.executable, pc98_disk, "put", str(tmp_hdi), str(tmp_com), "/HDD2T.COM"],
            cwd=td,
            check=True,
            capture_output=True,
        )
        hdi2_raw = tmp_hdi.read_bytes()
    hdd1_test_buf = bytearray(hdi2_raw[hdr_size:])

    def boot_pair(h1: bytearray, h2: bytearray):
        mx = bios_harness.Machine(
            banks,
            media=None,
            ide_present=True,
            ide_rom=ide_rom,
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        mx.ide.words[1] = cyls
        mx.ide.words[3] = heads
        mx.ide.words[6] = spt
        mx.ide.sector_size = sec_sz
        mx.ide.sectors = _BufSectors(h1, sec_sz)
        sl = mx.ide.attach_slave()
        sl.words[1] = cyls
        sl.words[3] = heads
        sl.words[6] = spt
        sl.sector_size = sec_sz
        sl.sectors = _BufSectors(h2, sec_sz)
        mx.run(0xFFFF, 0x0000, budget=2_000_000)
        sx, _, okx = run_until(mx, bios_harness, lambda t: "m26dos" in t and PROMPT in t, 60_000_000, slice_budget=2_000_000)
        assert okx, f"HDD1+HDD2 boot failed:\n{sx[:800]}"
        return mx

    m2 = boot_pair(hdd1_test_buf, hdd2_buf)

    send_text(m2, bios_harness, "hdd2t\r")
    s, _, ok = run_until(m2, bios_harness, lambda t: "HDD2T:" in t and t.rstrip().endswith(PROMPT), 40_000_000)
    assert ok and "HDD2T:PASS" in s, f"HDD2T failed:\n{s[-800:]}"

    send_text(m2, bios_harness, "dir b:\r")
    s, _, ok = run_until(m2, bios_harness, lambda t: "Directory of B:\\" in t and "SUB" in t and "AUTOEXEC" in t and t.rstrip().endswith(PROMPT), 25_000_000)
    assert ok and "Disk read error" not in s, f"DIR B: failed:\n{s[-600:]}"

    send_text(m2, bios_harness, "type b:\\sub\\test.bat\r")
    s, _, ok = run_until(m2, bios_harness, lambda t: "HDD2_OK_PATH=A:\\BIN" in t and t.rstrip().endswith(PROMPT), 25_000_000)
    assert ok, f"TYPE B:\\SUB\\TEST.BAT failed:\n{s[-600:]}"

    send_text(m2, bios_harness, "dir a:\r")
    s, _, ok = run_until(m2, bios_harness, lambda t: "KERNEL" in t and "COMMAND" in t and t.rstrip().endswith(PROMPT), 25_000_000)
    assert ok, f"DIR A: after B: operations failed:\n{s[-600:]}"

    # 4) Cold reboot: verify HDD2 writes persisted on hdd2_buf (shell DIR B: + TYPE + raw cluster check)
    m3 = boot_pair(bytearray(hdd1_buf), hdd2_buf)
    send_text(m3, bios_harness, "type b:\\sub\\test.bat\r")
    s, _, ok = run_until(m3, bios_harness, lambda t: "HDD2_OK_PATH=A:\\BIN" in t and t.rstrip().endswith(PROMPT), 25_000_000)
    assert ok and "Disk read error" not in s, f"Cold reboot TYPE B:\\SUB\\TEST.BAT failed:\n{s[-600:]}"

    send_text(m3, bios_harness, "dir b:\r")
    s, _, ok = run_until(m3, bios_harness, lambda t: "SUB" in t and "AUTOEXEC" in t and t.rstrip().endswith(PROMPT), 25_000_000)
    assert ok and "Disk read error" not in s, f"Cold reboot DIR B: persistence check failed:\n{s[-600:]}"

    part_off = (heads * spt) * 512
    bps, spc, res, nfats, root_ent = struct.unpack_from("<HBHBH", hdd2_buf, part_off + 11)
    spf = struct.unpack_from("<H", hdd2_buf, part_off + 22)[0]
    root_off = part_off + (res + nfats * spf) * 512
    data_off = root_off + ((root_ent * 32 + 511) // 512) * 512
    # Check ROOT[0] = SUB (with '.' and '..' intact) and SUB[2] = TEST.BAT
    sub_ent = bytes(hdd2_buf[root_off : root_off + 32])
    assert sub_ent[:11] == b"SUB        " and sub_ent[11] == 0x10, f"bad SUB entry: {sub_ent[:12]!r}"
    sub_cl = struct.unpack_from("<H", sub_ent, 26)[0]
    sub_off = data_off + (sub_cl - 2) * spc * 512
    assert bytes(hdd2_buf[sub_off : sub_off + 11]) == b".          ", "missing '.' entry in B:\\SUB"
    assert bytes(hdd2_buf[sub_off + 32 : sub_off + 43]) == b"..         ", "missing '..' entry in B:\\SUB"
    test_ent = bytes(hdd2_buf[sub_off + 64 : sub_off + 96])
    assert test_ent[:11] == b"TEST    BAT", f"bad TEST.BAT entry: {test_ent[:12]!r}"
    test_cl = struct.unpack_from("<H", test_ent, 26)[0]
    test_sz = struct.unpack_from("<I", test_ent, 28)[0]
    test_off = data_off + (test_cl - 2) * spc * 512
    assert bytes(hdd2_buf[test_off : test_off + test_sz]) == b"HDD2_OK_PATH=A:\\BIN\r\n"

    print("PASS: FDISK + FORMAT B: + HDD2 mount (IOCTL/ALLOC/MKDIR/WR/RD/DIR/reboot-persist) verified!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
