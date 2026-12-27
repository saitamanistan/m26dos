#!/usr/bin/env python3
"""Regression test for m26dos#64 Stage 1: FAT16 HDD root directory > 192 entries.

Verifies that on a 20MB PC-98 IDE HDD (BPB root_entries=512):
  1. Free conv stays 634 KB (memory layout contract preserved).
  2. Creating 210 files in A:\\ succeeds (crossing the 192-entry ROOT_SEG boundary).
  3. Opening & reading back R191.TXT, R192.TXT, R209.TXT returns exact contents.
  4. FindFirst/FindNext enumerates >= 210 root entries including R209.TXT.
  5. Rename R209.TXT -> R209N.TXT works beyond slot 191.
  6. Unlink R192.TXT works beyond slot 191 and subsequent open fails.
  7. Shell `TYPE A:\\R209N.TXT` displays the file contents.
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
    cand = ROOT.parent / "pc98-disk" / "pc98-disk"
    if cand.exists():
        return str(cand)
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


def build_test_com() -> bytes:
    return assemble_com(
        r"""
bits 16
org 0x0100

start:
    push cs
    pop ds
    push cs
    pop es

    ; 1) Create 210 files R000.TXT .. R209.TXT in A:\
    mov word [idx], 0
.mk_loop:
    mov ax, [idx]
    cmp ax, 210
    jae .mk_done
    call fmt_name
    mov ah, 0x3C
    xor cx, cx
    mov dx, name_buf
    int 0x21
    jc fail_create
    mov bx, ax

    ; Write "ROOT-NNN\r\n" (10 bytes)
    mov ah, 0x40
    mov cx, 10
    mov dx, pay_buf
    int 0x21
    jc fail_write
    cmp ax, 10
    jne fail_write

    mov ah, 0x3E
    int 0x21
    jc fail_close

    inc word [idx]
    jmp .mk_loop

.mk_done:
    ; 2) Verify R191, R192, R209 by reading back and comparing
    mov ax, 191
    call check_file
    mov ax, 192
    call check_file
    mov ax, 209
    call check_file

    ; 3) Enumerate A:\R*.TXT via FindFirst/FindNext; expect == 210
    mov ah, 0x1A
    mov dx, dta_buf
    int 0x21
    xor cx, cx
    mov [found_cnt], cx
    mov ah, 0x4E
    mov cx, 0x0000
    mov dx, pat_r
    int 0x21
    jc fail_ff
.ff_loop:
    inc word [found_cnt]
    mov ah, 0x4F
    int 0x21
    jnc .ff_loop
    cmp word [found_cnt], 210
    jne fail_cnt

    ; 4) Rename R209.TXT -> R209N.TXT and verify open
    mov ah, 0x56
    mov dx, name_209
    mov di, name_209n
    int 0x21
    jc fail_ren
    mov ah, 0x3D
    xor al, al
    mov dx, name_209n
    int 0x21
    jc fail_ren_op
    mov bx, ax
    mov ah, 0x3E
    int 0x21

    ; 5) Unlink R192.TXT and verify open fails
    mov ah, 0x41
    mov dx, name_192
    int 0x21
    jc fail_del
    mov ah, 0x3D
    xor al, al
    mov dx, name_192
    int 0x21
    jnc fail_del_still

    ; 6) LFN multi-entry create/write/reopen/read/delete beyond slot 192 (4 contiguous slots)
    mov ax, 0x716C
    mov bx, 0x0002              ; read/write
    xor cx, cx                  ; normal attr
    mov dx, 0x0010              ; create new (fail if exists)
    mov si, lfn_name
    int 0x21
    jc fail_lfn_cr
    mov bx, ax
    mov ah, 0x40
    mov cx, lfn_pay_len
    mov dx, lfn_pay
    int 0x21
    jc fail_lfn_wr
    cmp ax, lfn_pay_len
    jne fail_lfn_wr
    mov ah, 0x3E
    int 0x21
    jc fail_lfn_cl

    ; Reopen LFN and read back
    mov ax, 0x716C
    mov bx, 0x0000              ; read-only
    xor cx, cx
    mov dx, 0x0001              ; open existing
    mov si, lfn_name
    int 0x21
    jc fail_lfn_op
    mov bx, ax
    mov ah, 0x3F
    mov cx, lfn_pay_len
    mov dx, lfn_rd_buf
    int 0x21
    jc fail_lfn_rd
    cmp ax, lfn_pay_len
    jne fail_lfn_rd
    mov ah, 0x3E
    int 0x21
    mov si, lfn_pay
    mov di, lfn_rd_buf
    mov cx, lfn_pay_len
    cld
    repe cmpsb
    jne fail_lfn_cmp

    ; Delete LFN and verify reopen fails
    mov ax, 0x7141
    mov dx, lfn_name
    int 0x21
    jc fail_lfn_del
    mov ax, 0x716C
    mov bx, 0x0000
    xor cx, cx
    mov dx, 0x0001
    mov si, lfn_name
    int 0x21
    jnc fail_lfn_dels

    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

check_file:
    call fmt_name
    mov ah, 0x3D
    xor al, al
    mov dx, name_buf
    int 0x21
    jc fail_open
    mov bx, ax
    mov ah, 0x3F
    mov cx, 10
    mov dx, rd_buf
    int 0x21
    jc fail_read
    cmp ax, 10
    jne fail_read
    mov ah, 0x3E
    int 0x21
    mov si, pay_buf
    mov di, rd_buf
    mov cx, 10
    cld
    repe cmpsb
    jne fail_cmp
    ret

; fmt_name: AX = 0..999 -> sets name_buf = "A:\Rnnn.TXT", pay_buf = "ROOT-nnn\r\n"
fmt_name:
    push ax
    push bx
    push dx
    xor dx, dx
    mov bx, 100
    div bx                      ; AL=hundreds, DX=rem
    add al, '0'
    mov [name_buf + 4], al
    mov [pay_buf + 5], al
    mov ax, dx
    xor dx, dx
    mov bx, 10
    div bx                      ; AL=tens, DL=ones
    add al, '0'
    add dl, '0'
    mov [name_buf + 5], al
    mov [name_buf + 6], dl
    mov [pay_buf + 6], al
    mov [pay_buf + 7], dl
    pop dx
    pop bx
    pop ax
    ret

fail_create:    mov dx, m_cr
                jmp fail_out
fail_write:     mov dx, m_wr
                jmp fail_out
fail_close:     mov dx, m_cl
                jmp fail_out
fail_open:      mov dx, m_op
                jmp fail_out
fail_read:      mov dx, m_rd
                jmp fail_out
fail_cmp:       mov dx, m_cmp
                jmp fail_out
fail_ff:        mov dx, m_ff
                jmp fail_out
fail_cnt:       mov dx, m_cnt
                jmp fail_out
fail_ren:       mov dx, m_ren
                jmp fail_out
fail_ren_op:    mov dx, m_renop
                jmp fail_out
fail_del:       mov dx, m_del
                jmp fail_out
fail_del_still: mov dx, m_dels
                jmp fail_out
fail_lfn_cr:    mov dx, m_lfn_cr
                jmp fail_out
fail_lfn_wr:    mov dx, m_lfn_wr
                jmp fail_out
fail_lfn_cl:    mov dx, m_lfn_cl
                jmp fail_out
fail_lfn_op:    mov dx, m_lfn_op
                jmp fail_out
fail_lfn_rd:    mov dx, m_lfn_rd
                jmp fail_out
fail_lfn_cmp:   mov dx, m_lfn_cmp
                jmp fail_out
fail_lfn_del:   mov dx, m_lfn_del
                jmp fail_out
fail_lfn_dels:  mov dx, m_lfn_dels
fail_out:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

idx:        dw 0
found_cnt:  dw 0
name_buf:   db "A:\R000.TXT", 0
pay_buf:    db "ROOT-000", 13, 10
name_192:   db "A:\R192.TXT", 0
name_209:   db "A:\R209.TXT", 0
name_209n:  db "A:\R209N.TXT", 0
pat_r:      db "A:\R*.TXT", 0
msg_ok:     db "ROOT512:PASS", 13, 10, "$"
m_cr:       db "ROOT512:FAIL-CR", 13, 10, "$"
m_wr:       db "ROOT512:FAIL-WR", 13, 10, "$"
m_cl:       db "ROOT512:FAIL-CL", 13, 10, "$"
m_op:       db "ROOT512:FAIL-OP", 13, 10, "$"
m_rd:       db "ROOT512:FAIL-RD", 13, 10, "$"
m_cmp:      db "ROOT512:FAIL-CMP", 13, 10, "$"
m_ff:       db "ROOT512:FAIL-FF", 13, 10, "$"
m_cnt:      db "ROOT512:FAIL-CNT", 13, 10, "$"
m_ren:      db "ROOT512:FAIL-REN", 13, 10, "$"
m_renop:    db "ROOT512:FAIL-RENOP", 13, 10, "$"
m_del:      db "ROOT512:FAIL-DEL", 13, 10, "$"
m_dels:     db "ROOT512:FAIL-DELS", 13, 10, "$"
lfn_name:   db "A:\LongFileBeyondSlot192BoundaryTest.TXT", 0
lfn_pay:    db "LFN-ROOT512-OK!", 13, 10
lfn_pay_len equ $ - lfn_pay
m_lfn_cr:   db "ROOT512:FAIL-LFN-CR", 13, 10, "$"
m_lfn_wr:   db "ROOT512:FAIL-LFN-WR", 13, 10, "$"
m_lfn_cl:   db "ROOT512:FAIL-LFN-CL", 13, 10, "$"
m_lfn_op:   db "ROOT512:FAIL-LFN-OP", 13, 10, "$"
m_lfn_rd:   db "ROOT512:FAIL-LFN-RD", 13, 10, "$"
m_lfn_cmp:  db "ROOT512:FAIL-LFN-CMP", 13, 10, "$"
m_lfn_del:  db "ROOT512:FAIL-LFN-DEL", 13, 10, "$"
m_lfn_dels: db "ROOT512:FAIL-LFN-DELS", 13, 10, "$"
lfn_rd_buf: times 32 db 0
rd_buf:     times 16 db 0
dta_buf:    times 64 db 0
"""
    )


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

    test_com = build_test_com()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        tmp_hdi = Path(td) / "hdd.hdi"
        tmp_com = Path(td) / "ROOT512.COM"
        tmp_hdi.write_bytes(hdi_path.read_bytes())
        tmp_com.write_bytes(test_com)
        pc98_disk = find_pc98_disk()
        subprocess.run(
            [sys.executable, pc98_disk, "put", str(tmp_hdi), str(tmp_com), "/ROOT512.COM"],
            cwd=td,
            check=True,
            capture_output=True,
        )
        hdi_raw = tmp_hdi.read_bytes()

    hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
    hdd_buf = bytearray(hdi_raw[hdr_size:])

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
    m.ide.sectors = _BufSectors(hdd_buf, sec_sz)

    m.run(0xFFFF, 0x0000, budget=2_000_000)
    s, _, ok = run_until(m, bios_harness, lambda t: "m26dos" in t and PROMPT in t, 60_000_000, slice_budget=2_000_000)
    assert ok and "Free conv: 634 KB" in s, f"HDD boot failed or memory contract changed:\n{s[:800]}"

    send_text(m, bios_harness, "root512\r")
    s, _, ok = run_until(m, bios_harness, lambda t: "ROOT512:" in t and t.rstrip().endswith(PROMPT), 200_000_000, slice_budget=5_000_000)
    assert ok and "ROOT512:PASS" in s, f"ROOT512 failed:\n{s[-800:]}"

    send_text(m, bios_harness, "type a:\\r209n.txt\r")
    s, _, ok = run_until(m, bios_harness, lambda t: "ROOT-209" in t and t.rstrip().endswith(PROMPT), 40_000_000, slice_budget=2_000_000)
    assert ok, f"TYPE A:\\R209N.TXT failed:\n{s[-600:]}"

    print("PASS: m26dos#64 Stage 1 (210 root files, read/find/rename/unlink/TYPE >192, 634KB contract) verified!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
