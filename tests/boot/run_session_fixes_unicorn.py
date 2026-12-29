#!/usr/bin/env python3
"""Regression test covering:
  1. INT 21h entry `cld` (DF=1 FindFirst/FindNext must return full 8.3 names)
  2. con_putc escape sequence consumption (ESC[>3l, ESC[>1h, ESC=&+, ESC!)
  3. find_free_dir_slot subdirectory cluster chain extension (>32 entries on 2HD)
  4. PATH built-in + PATH lookup executing a .COM in a subdirectory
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


def build_test_com() -> bytes:
    return assemble_com(
        r"""
bits 16
org 0x0100

start:
    ; 1) Emit PC-98 ESC sequences that must NOT appear on screen
    mov dx, msg_esc
    mov ah, 0x09
    int 0x21

    ; 2) Test FindFirst/FindNext with DF=1 (std)
    mov ah, 0x1A
    mov dx, dta_buf
    int 0x21

    std
    mov ah, 0x4E
    mov cx, 0x0010
    mov dx, pat_all
    int 0x21
    cld
    jc fail_df

    ; First entry name must have length >= 2 (not truncated to 1 char)
    cmp byte [dta_buf + 0x1E + 1], 0
    je fail_df
    ; Also test FindNext with DF=1
    std
    mov ah, 0x4F
    int 0x21
    cld
    jc fail_df
    cmp byte [dta_buf + 0x1E + 1], 0
    je fail_df

    ; 3) Create SUB directory and 36 files inside it (>32 entries = cluster extension)
    mov ah, 0x39
    mov dx, dir_sub
    int 0x21
    jc fail_mkdir

    mov cx, 36
    xor bx, bx
.mk_loop:
    push cx
    push bx
    ; Format SUB\F00.DAT .. SUB\F35.DAT
    mov ax, bx
    mov bl, 10
    div bl
    add al, '0'
    add ah, '0'
    mov [fname_sub + 5], al
    mov [fname_sub + 6], ah
    mov ah, 0x3C
    xor cx, cx
    mov dx, fname_sub
    int 0x21
    jc fail_mkfile
    mov bx, ax
    mov ah, 0x3E
    int 0x21
    jc fail_mkfile
    pop bx
    pop cx
    inc bx
    loop .mk_loop

    ; Verify the 36th file (SUB\F35.DAT) can be reopened
    mov byte [fname_sub + 5], '3'
    mov byte [fname_sub + 6], '5'
    mov ax, 0x3D00
    mov dx, fname_sub
    int 0x21
    jc fail_reopen
    mov bx, ax
    mov ah, 0x3E
    int 0x21

    mov dx, msg_ok
    jmp done
fail_df:
    mov dx, msg_f_df
    jmp done
fail_mkdir:
    mov dx, msg_f_md
    jmp done
fail_mkfile:
    pop bx
    pop cx
    mov dx, msg_f_mf
    jmp done
fail_reopen:
    mov dx, msg_f_ro
done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

msg_esc:   db 0x1B, "[>3l", 0x1B, "[>1h", 0x1B, "=  ", 0x1B, "!", "$"
pat_all:   db "*.*", 0
dir_sub:   db "SUB", 0
fname_sub: db "SUB\F00.DAT", 0
msg_ok:    db "FIXES:PASS$"
msg_f_df:  db "FIXES:FAIL-DF$"
msg_f_md:  db "FIXES:FAIL-MKDIR$"
msg_f_mf:  db "FIXES:FAIL-MKFILE$"
msg_f_ro:  db "FIXES:FAIL-REOPEN$"
dta_buf:   times 44 db 0
"""
    )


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

    payload = build_test_com()
    c = find_free_cluster(fat)
    set_fat12(fat, c, 0x0FFF)
    off = data_off + (c - 2) * bps
    data[off : off + len(payload)] = payload
    slot = free_slot()
    ent = bytearray(32)
    ent[0:11] = b"FIXTEST COM"
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c)
    struct.pack_into("<I", ent, 28, len(payload))
    root[slot * 32 : (slot + 1) * 32] = ent

    # Inject TOOLS\HELLO.COM for PATH lookup verification
    hello = assemble_com(
        r"""
bits 16
org 0x0100
    mov dx, msg
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21
msg: db "PATHOK!$"
"""
    )
    c_dir = find_free_cluster(fat, c + 1)
    set_fat12(fat, c_dir, 0x0FFF)
    c_hi = find_free_cluster(fat, c_dir + 1)
    set_fat12(fat, c_hi, 0x0FFF)
    dir_sec = bytearray(bps)
    dir_sec[0:11] = b".          "
    dir_sec[11] = 0x10
    struct.pack_into("<H", dir_sec, 26, c_dir)
    dir_sec[32:43] = b"..         "
    dir_sec[43] = 0x10
    struct.pack_into("<H", dir_sec, 58, 0)
    dir_sec[64:75] = b"HELLO   COM"
    dir_sec[75] = 0x20
    struct.pack_into("<H", dir_sec, 90, c_hi)
    struct.pack_into("<I", dir_sec, 92, len(hello))
    data[data_off + (c_dir - 2) * bps : data_off + (c_dir - 1) * bps] = dir_sec
    data[data_off + (c_hi - 2) * bps : data_off + (c_hi - 2) * bps + len(hello)] = hello
    s_dir = free_slot()
    e_dir = bytearray(32)
    e_dir[0:11] = b"TOOLS      "
    e_dir[11] = 0x10
    struct.pack_into("<H", e_dir, 26, c_dir)
    root[s_dir * 32 : (s_dir + 1) * 32] = e_dir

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
        img = Path(td) / "fixes.img"
        build_fixture(Path(args.image), img)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(img))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=1, gdc_vsync=True, gdc_vsync_period=200
        )
        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        s, _, ok = run_until(machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000)
        assert ok, "prompt not reached"

        # 1-3) Run FIXTEST (ESC + DF=1 cld + 36-file subdir cluster growth)
        send_keys(machine, bios_harness, "FIXTEST\r")
        s, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "FIXES:" in t and t.count(PROMPT) >= 2,
            limit=80_000_000,
        )
        assert ok and "FIXES:PASS" in s, f"FIXTEST failed:\n{s[:800]}"
        assert "[>3l" not in s and "[>1h" not in s, f"raw ESC leaked:\n{s[:800]}"

        # 4) PATH lookup + run TOOLS\HELLO.COM without path prefix
        send_keys(machine, bios_harness, "PATH A:\\;A:\\TOOLS\rHELLO\r")
        s, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "PATHOK!" in t,
            limit=40_000_000,
        )
        assert ok and "PATHOK!" in s, f"PATH lookup failed:\n{s[:800]}"

    print("PASS: cld(DF=1) + ESC parser + 36-file subdir growth + PATH lookup!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
