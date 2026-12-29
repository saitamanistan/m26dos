#!/usr/bin/env python3
"""Regression test for Issue #62 (32-bit >64KB file I/O) and Issue #63 (MZ loader bounds check)."""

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


def build_com_program() -> bytes:
    """Build BIGTEST.COM exercising >64KB write/seek/read and truncated MZ rejection."""
    # Offsets from 0x0100:
    # We assemble via nasm into a temp file for exact, bug-free machine code.
    asm = r"""
bits 16
org 0x0100

start:
    ; 1) Fill 16KB write chunk with 0x41 ('A') at buf (0x0800)
    mov di, 0x0800
    mov cx, 0x4000
    mov al, 'A'
    rep stosb

    ; Create BIG.BIN
    mov ah, 0x3C
    xor cx, cx
    mov dx, fname_big
    int 0x21
    jc fail_create
    mov [hdl], ax

    ; Write 4 * 16384 = 65536 bytes of 'A'
    mov bp, 4
.wr_loop:
    mov ah, 0x40
    mov bx, [hdl]
    mov cx, 0x4000
    mov dx, 0x0800
    int 0x21
    jc fail_write
    cmp ax, 0x4000
    jne fail_write
    dec bp
    jnz .wr_loop

    ; Write 4464 bytes of 'Z' (total = 70000 = 0x00011170)
    mov di, 0x0800
    mov cx, 4464
    mov al, 'Z'
    rep stosb
    mov ah, 0x40
    mov bx, [hdl]
    mov cx, 4464
    mov dx, 0x0800
    int 0x21
    jc fail_write
    cmp ax, 4464
    jne fail_write

    ; Close BIG.BIN
    mov ah, 0x3E
    mov bx, [hdl]
    int 0x21
    jc fail_close

    ; Reopen BIG.BIN
    mov ax, 0x3D00
    mov dx, fname_big
    int 0x21
    jc fail_open
    mov [hdl], ax

    ; LSEEK END (4202h, CX:DX=0) -> expect DX:AX == 0x0001:0x1170
    mov ax, 0x4202
    mov bx, [hdl]
    xor cx, cx
    xor dx, dx
    int 0x21
    jc fail_seek
    cmp dx, 0x0001
    jne fail_size
    cmp ax, 0x1170
    jne fail_size

    ; LSEEK SET (4200h, CX:DX=0x0001:0x0000 = 65536)
    mov ax, 0x4200
    mov bx, [hdl]
    mov cx, 0x0001
    xor dx, dx
    int 0x21
    jc fail_seek
    cmp dx, 0x0001
    jne fail_seek
    test ax, ax
    jnz fail_seek

    ; Clear buffer and read 4464 bytes past 64KB
    mov di, 0x0800
    mov cx, 4464
    xor al, al
    rep stosb
    mov ah, 0x3F
    mov bx, [hdl]
    mov cx, 4464
    mov dx, 0x0800
    int 0x21
    jc fail_read
    cmp ax, 4464
    jne fail_read

    ; Verify first and last bytes are 'Z'
    cmp byte [0x0800], 'Z'
    jne fail_data
    cmp byte [0x0800 + 4463], 'Z'
    jne fail_data

    ; Close BIG.BIN
    mov ah, 0x3E
    mov bx, [hdl]
    int 0x21

    ; 2) Try executing truncated BAD.EXE via INT 21h AX=4B00h -> expect CF=1, AX=000Bh
    mov ax, 0x4B00
    mov dx, fname_bad
    push cs
    pop es
    mov bx, exec_pb
    int 0x21
    jnc fail_mz
    cmp ax, 0x000B
    jne fail_mz

    mov dx, msg_ok
    jmp print_exit

fail_create: mov dx, msg_f1
    jmp print_exit
fail_write:  mov dx, msg_f2
    jmp print_exit
fail_close:  mov dx, msg_f3
    jmp print_exit
fail_open:   mov dx, msg_f4
    jmp print_exit
fail_seek:   mov dx, msg_f5
    jmp print_exit
fail_size:   mov dx, msg_f6
    jmp print_exit
fail_read:   mov dx, msg_f7
    jmp print_exit
fail_data:   mov dx, msg_f8
    jmp print_exit
fail_mz:     mov dx, msg_f9

print_exit:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

hdl:        dw 0
fname_big:  db "BIG.BIN", 0
fname_bad:  db "BAD.EXE", 0
exec_pb:    times 14 db 0
msg_ok:     db "LARGE:PASS$"
msg_f1:     db "LARGE:FAIL-CREATE$"
msg_f2:     db "LARGE:FAIL-WRITE$"
msg_f3:     db "LARGE:FAIL-CLOSE$"
msg_f4:     db "LARGE:FAIL-OPEN$"
msg_f5:     db "LARGE:FAIL-SEEK$"
msg_f6:     db "LARGE:FAIL-SIZE$"
msg_f7:     db "LARGE:FAIL-READ$"
msg_f8:     db "LARGE:FAIL-DATA$"
msg_f9:     db "LARGE:FAIL-MZ$"
"""
    import shutil, subprocess
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        src = Path(td) / "bigtest.asm"
        dst = Path(td) / "bigtest.com"
        src.write_text(asm, encoding="utf-8")
        if shutil.which("nasm"):
            cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
        else:
            cmd = ["wsl", "nasm", "-f", "bin", src.name, "-o", dst.name]
        subprocess.run(cmd, cwd=td, check=True)
        return dst.read_bytes()


def build_truncated_mz() -> bytes:
    """512-byte truncated MZ file whose header claims e_cp=10 (5KB)."""
    hdr = bytearray(512)
    struct.pack_into("<H", hdr, 0x00, 0x5A4D)  # 'MZ'
    struct.pack_into("<H", hdr, 0x02, 0)       # e_cblp
    struct.pack_into("<H", hdr, 0x04, 10)      # e_cp (5120 bytes > 512 bytes)
    struct.pack_into("<H", hdr, 0x06, 0)       # e_crlc
    struct.pack_into("<H", hdr, 0x08, 2)       # e_cparhdr
    struct.pack_into("<H", hdr, 0x18, 0x001C)  # e_lfarlc
    return bytes(hdr)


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

    def inject(name11: bytes, payload: bytes) -> None:
        clusters = []
        pos = 0
        start = 2
        while pos < len(payload):
            c = find_free_cluster(fat, start)
            clusters.append(c)
            set_fat12(fat, c, 0x0FFF)
            start = c + 1
            chunk = payload[pos : pos + bps]
            off = data_off + (c - 2) * bps
            data[off : off + len(chunk)] = chunk
            pos += bps
        for a, b in zip(clusters, clusters[1:]):
            set_fat12(fat, a, b)
        slot = free_slot()
        ent = bytearray(32)
        ent[0:11] = name11
        ent[11] = 0x20
        struct.pack_into("<H", ent, 26, clusters[0])
        struct.pack_into("<I", ent, 28, len(payload))
        root[slot * 32 : (slot + 1) * 32] = ent

    inject(b"BIGTEST COM", build_com_program())
    inject(b"BAD     EXE", build_truncated_mz())

    data[fat1_off : fat1_off + len(fat)] = fat
    data[fat2_off : fat2_off + len(fat)] = fat
    data[root_off : root_off + len(root)] = root
    out_img.write_bytes(data)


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
    sys.path.insert(0, str(ROOT / "tests" / "boot"))
    import bios_harness  # noqa: E402
    from run_file_tab_unicorn import run_until, send_keys  # noqa: E402

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        img = Path(td) / "large.img"
        build_fixture(Path(args.image), img)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(img))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=1, gdc_vsync=True, gdc_vsync_period=200
        )
        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        s, _, ok = run_until(
            machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
        )
        if not ok:
            print("FAIL: prompt not reached\n" + s)
            return 1

        send_keys(machine, bios_harness, "BIGTEST\r")
        s, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: ("LARGE:" in t or ":READ" in t) and t.count(PROMPT) >= 2,
            limit=120_000_000,
        )
        if not ok or "LARGE:PASS" not in s:
            print("FAIL: LARGE test failed")
            for r in range(10):
                line = s[r * 80 : (r + 1) * 80].rstrip()
                if line:
                    print(f"  [{r:02d}] {line}")
            return 1

    print("PASS: LARGE:PASS (>64KB write/seek/read + truncated MZ rejected with 000Bh)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
