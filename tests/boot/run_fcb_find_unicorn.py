#!/usr/bin/env python3
"""SPEC-0052 test: INT 21h AH=11h/12h FCB FindFirst / FindNext (normal + extended FFh)."""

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
    push ds
    pop es

    ; Set DTA = dta_buf
    mov ah, 0x1A
    mov dx, dta_buf
    int 0x21

    ; Create two files: ALPHA.TXT and BETA.TXT
    mov ah, 0x3C
    xor cx, cx
    mov dx, fn_a
    int 0x21
    jc fail
    mov bx, ax
    mov ah, 0x3E
    int 0x21

    mov ah, 0x3C
    xor cx, cx
    mov dx, fn_b
    int 0x21
    jc fail
    mov bx, ax
    mov ah, 0x3E
    int 0x21

    ; 1) Normal FCB FindFirst/FindNext for "????????TXT"
    mov ah, 0x11
    mov dx, fcb_norm
    int 0x21
    cmp al, 0x00
    jne fail
    cmp byte [dta_buf + 0], 1   ; drive A: = 1
    jne fail
    call check_match
    mov bx, 1
.n_loop:
    mov ah, 0x12
    mov dx, fcb_norm
    int 0x21
    cmp al, 0x00
    jne .n_done
    call check_match
    inc bx
    cmp bx, 10
    jb .n_loop
.n_done:
    cmp byte [saw_a], 1
    jne fail
    cmp byte [saw_b], 1
    jne fail

    ; 2) Extended FCB (FFh prefix, attr=0x16) FindFirst/FindNext
    mov byte [saw_a], 0
    mov byte [saw_b], 0
    mov ah, 0x11
    mov dx, fcb_ext
    int 0x21
    cmp al, 0x00
    jne fail
    cmp byte [dta_buf + 0], 0xFF
    jne fail
    cmp byte [dta_buf + 7], 1   ; drive A: = 1
    jne fail
    call check_ext_match
.e_loop:
    mov ah, 0x12
    mov dx, fcb_ext
    int 0x21
    cmp al, 0x00
    jne .e_done
    call check_ext_match
    jmp .e_loop
.e_done:
    cmp byte [saw_a], 1
    jne fail
    cmp byte [saw_b], 1
    jne fail

    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

fail:
    mov dx, msg_ng
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

check_match:
    push si
    push di
    push cx
    mov si, dta_buf + 1
    jmp _cmp_names
check_ext_match:
    push si
    push di
    push cx
    mov si, dta_buf + 8
_cmp_names:
    push si
    mov di, sfn_a
    mov cx, 11
    repe cmpsb
    pop si
    jne .chk_b
    mov byte [saw_a], 1
    jmp .cm_done
.chk_b:
    mov di, sfn_b
    mov cx, 11
    repe cmpsb
    jne .cm_done
    mov byte [saw_b], 1
.cm_done:
    pop cx
    pop di
    pop si
    ret

fn_a:     db "ALPHA.TXT", 0
fn_b:     db "BETA.TXT", 0
sfn_a:    db "ALPHA   TXT"
sfn_b:    db "BETA    TXT"
saw_a:    db 0
saw_b:    db 0
msg_ok:   db "FCBFIND-OK", 13, 10, "$"
msg_ng:   db "FCBFIND-NG", 13, 10, "$"

fcb_norm:
    db 0                        ; drive (default)
    db "????????TXT"            ; 11B pattern
    times 25 db 0

fcb_ext:
    db 0xFF                     ; extended FCB signature
    times 5 db 0                ; reserved
    db 0x16                     ; attr mask (H|S|D + normal)
    db 0                        ; drive (default)
    db "????????TXT"            ; 11B pattern
    times 25 db 0

dta_buf:
    times 64 db 0
"""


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


def assemble_com(tmp: Path) -> bytes:
    asm = tmp / "fcbfind.asm"
    com = tmp / "fcbfind.com"
    asm.write_text(ASM_SRC, encoding="ascii")
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(asm), "-o", str(com)]
    else:
        # Use wslpath-style relative path under build/
        cmd = ["wsl", "nasm", "-f", "bin", str(asm).replace("\\", "/").replace("C:/", "/mnt/c/"), "-o", str(com).replace("\\", "/").replace("C:/", "/mnt/c/")]
    subprocess.run(cmd, check=True)
    return com.read_bytes()


def build_fixture(base_img: Path, out_img: Path, com: bytes) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    c_com = find_free_cluster(fat)
    set_fat12(fat, c_com, 0x0FFF)
    off = data_off + (c_com - 2) * bps
    data[off : off + len(com)] = com
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"FCBFIND COM"
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c_com)
    struct.pack_into("<I", ent, 28, len(com))
    root[slot * 32 : (slot + 1) * 32] = ent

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


def type_command(machine, bios_harness, command):
    for ch in command + "\r":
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
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        com = assemble_com(tdir)
        fx = tdir / "m26dos-fcbfind.img"
        build_fixture(Path(args.image), fx, com)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(fx))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=15, gdc_vsync=True, gdc_vsync_period=200
        )

        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        text, _, ok = run_until(
            machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
        )
        if not ok:
            print("FAIL: prompt not reached")
            return 1

        type_command(machine, bios_harness, "FCBFIND")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: ("FCBFIND-OK" in t or "FCBFIND-NG" in t) and t.count(PROMPT) >= 2,
            limit=12_000_000,
        )
        if not ok or "FCBFIND-OK" not in text:
            print("FAIL: FCBFIND did not print FCBFIND-OK")
            for r in range(8):
                l = text[r * 80 : (r + 1) * 80].rstrip()
                if l:
                    print(f"  [{r:02d}] {l}")
            return 1

        print("PASS: INT 21h AH=11h/12h FCB FindFirst/FindNext (normal + extended FFh)")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
