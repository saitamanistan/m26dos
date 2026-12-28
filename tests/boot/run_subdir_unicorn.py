#!/usr/bin/env python3
"""SPEC-0036 subdirectory navigation & listing test (INT 21h 3Bh/47h/4Eh/4Fh/713Bh + shell CD/DIR).

Injects a directory tree into a temp copy of m26dos-boot.img:
  A:\\SUBDIR\\HELLO.TXT
  A:\\SUBDIR\\NESTED\\DEEP.TXT
and runs SUBDIR.COM + interactive shell checks (`cd SUBDIR`, `dir`, `cd ..`).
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
    ; 1) Initial GETCWD (DL=0) == ""
    mov dl, 0
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc fail_1
    cmp byte [cwd_buf], 0
    jne fail_1

    ; 2) GETCWD invalid drive (DL=5) -> CF=1, AX=000Fh
    mov dl, 5
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jnc fail_2
    cmp ax, 0x000F
    jne fail_2

    ; 3) CHDIR "NOEXIST" -> CF=1, AX=0003h
    mov dx, p_noexist
    mov ah, 0x3B
    int 0x21
    jnc fail_3
    cmp ax, 0x0003
    jne fail_3

    ; 4) CHDIR "SUBDIR" -> CF=0, GETCWD == "SUBDIR"
    mov dx, p_subdir
    mov ah, 0x3B
    int 0x21
    jc fail_4
    mov dl, 1
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc fail_4
    mov si, cwd_buf
    mov di, p_subdir
    call str_eq
    jnc fail_4

    ; 5) FindFirst/FindNext "*.*" inside SUBDIR must find HELLO.TXT and NESTED
    mov dx, dta_buf
    mov ah, 0x1A
    int 0x21
    mov byte [found_flags], 0
    mov dx, pat_all
    mov cx, 0x37
    mov ah, 0x4E
    int 0x21
    jc fail_5
.ff_loop:
    mov si, dta_buf + 30
    mov di, n_hello
    call str_eq
    jnc .chk_nested
    or byte [found_flags], 1
.chk_nested:
    mov si, dta_buf + 30
    mov di, n_nested
    call str_eq
    jnc .ff_next
    or byte [found_flags], 2
.ff_next:
    mov ah, 0x4F
    int 0x21
    jnc .ff_loop
    cmp byte [found_flags], 3
    jne fail_5

    ; 6) CHDIR "NESTED" -> GETCWD == "SUBDIR\NESTED"
    mov dx, p_nested
    mov ah, 0x3B
    int 0x21
    jc fail_6
    mov dl, 0
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc fail_6
    mov si, cwd_buf
    mov di, p_sub_nested
    call str_eq
    jnc fail_6

    ; 7) FindFirst "*.TXT" inside SUBDIR\NESTED -> DEEP.TXT
    mov dx, pat_txt
    mov cx, 0x37
    mov ah, 0x4E
    int 0x21
    jc fail_7
    mov si, dta_buf + 30
    mov di, n_deep
    call str_eq
    jnc fail_7

    ; 8) CHDIR ".." -> GETCWD == "SUBDIR"
    mov dx, p_dotdot
    mov ah, 0x3B
    int 0x21
    jc fail_8
    mov dl, 0
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc fail_8
    mov si, cwd_buf
    mov di, p_subdir
    call str_eq
    jnc fail_8

    ; 9) CHDIR "\" -> GETCWD == ""
    mov dx, p_root
    mov ah, 0x3B
    int 0x21
    jc fail_9
    mov dl, 0
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc fail_9
    cmp byte [cwd_buf], 0
    jne fail_9

    ; 10) FindFirst "SUBDIR\*.TXT" from root -> HELLO.TXT
    mov dx, pat_sub_txt
    mov cx, 0x37
    mov ah, 0x4E
    int 0x21
    jc fail_10
    mov si, dta_buf + 30
    mov di, n_hello
    call str_eq
    jnc fail_10

    ; 11) CHDIR "SUBDIR\NESTED" from root -> GETCWD == "SUBDIR\NESTED"
    mov dx, p_sub_nested
    mov ah, 0x3B
    int 0x21
    jc fail_11
    mov dl, 0
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc fail_11
    mov si, cwd_buf
    mov di, p_sub_nested
    call str_eq
    jnc fail_11

    ; 12) LFN CHDIR (AX=713Bh) "\" -> GETCWD == ""
    mov dx, p_root
    mov ax, 0x713B
    int 0x21
    jc fail_12
    mov dl, 0
    mov si, cwd_buf
    mov ah, 0x47
    int 0x21
    jc fail_12
    cmp byte [cwd_buf], 0
    jne fail_12

    ; 13) LFN CHDIR (AX=713Bh) "NOEXIST" -> CF=1, AX=0003h
    mov dx, p_noexist
    mov ax, 0x713B
    int 0x21
    jnc fail_13
    cmp ax, 0x0003
    jne fail_13

    mov dx, msg_ok
    jmp print_exit

fail_1:  mov dx, msg_f1
    jmp print_exit
fail_2:  mov dx, msg_f2
    jmp print_exit
fail_3:  mov dx, msg_f3
    jmp print_exit
fail_4:  mov dx, msg_f4
    jmp print_exit
fail_5:  mov dx, msg_f5
    jmp print_exit
fail_6:  mov dx, msg_f6
    jmp print_exit
fail_7:  mov dx, msg_f7
    jmp print_exit
fail_8:  mov dx, msg_f8
    jmp print_exit
fail_9:  mov dx, msg_f9
    jmp print_exit
fail_10: mov dx, msg_f10
    jmp print_exit
fail_11: mov dx, msg_f11
    jmp print_exit
fail_12: mov dx, msg_f12
    jmp print_exit
fail_13: mov dx, msg_f13

print_exit:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

; str_eq: DS:SI == DS:DI -> CF=1 if equal, CF=0 if not equal
str_eq:
    push si
    push di
.l:
    mov al, [si]
    cmp al, [di]
    jne .ne
    test al, al
    jz .eq
    inc si
    inc di
    jmp .l
.eq:
    pop di
    pop si
    stc
    ret
.ne:
    pop di
    pop si
    clc
    ret

p_noexist:    db "NOEXIST", 0
p_subdir:     db "SUBDIR", 0
p_nested:     db "NESTED", 0
p_sub_nested: db "SUBDIR\NESTED", 0
p_dotdot:     db "..", 0
p_root:       db "\", 0
pat_all:      db "*.*", 0
pat_txt:      db "*.TXT", 0
pat_sub_txt:  db "SUBDIR\*.TXT", 0
n_hello:      db "HELLO.TXT", 0
n_nested:     db "NESTED", 0
n_deep:       db "DEEP.TXT", 0

msg_ok:   db "SUBDIR:PASS", 0x0D, 0x0A, "$"
msg_f1:   db "SUBDIR:FAIL1", 0x0D, 0x0A, "$"
msg_f2:   db "SUBDIR:FAIL2", 0x0D, 0x0A, "$"
msg_f3:   db "SUBDIR:FAIL3", 0x0D, 0x0A, "$"
msg_f4:   db "SUBDIR:FAIL4", 0x0D, 0x0A, "$"
msg_f5:   db "SUBDIR:FAIL5", 0x0D, 0x0A, "$"
msg_f6:   db "SUBDIR:FAIL6", 0x0D, 0x0A, "$"
msg_f7:   db "SUBDIR:FAIL7", 0x0D, 0x0A, "$"
msg_f8:   db "SUBDIR:FAIL8", 0x0D, 0x0A, "$"
msg_f9:   db "SUBDIR:FAIL9", 0x0D, 0x0A, "$"
msg_f10:  db "SUBDIR:FAIL10", 0x0D, 0x0A, "$"
msg_f11:  db "SUBDIR:FAIL11", 0x0D, 0x0A, "$"
msg_f12:  db "SUBDIR:FAIL12", 0x0D, 0x0A, "$"
msg_f13:  db "SUBDIR:FAIL13", 0x0D, 0x0A, "$"

found_flags: db 0
cwd_buf:     times 64 db 0
dta_buf:     times 48 db 0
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


def make_dirent(name11: bytes, attr: int, cluster: int, size: int = 0) -> bytes:
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = attr
    struct.pack_into("<H", ent, 26, cluster)
    struct.pack_into("<I", ent, 28, size)
    return bytes(ent)


def inject_fixture(base_img: Path, out_img: Path, com_payload: bytes) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    def alloc() -> int:
        c = find_free_cluster(fat)
        set_fat12(fat, c, 0x0FFF)
        return c

    def cl_off(c: int) -> int:
        return data_off + (c - 2) * bps

    # Allocate clusters
    c_com = alloc()
    c_sub = alloc()
    c_hello = alloc()
    c_nest = alloc()
    c_deep = alloc()

    # Write payloads
    data[cl_off(c_com) : cl_off(c_com) + len(com_payload)] = com_payload
    hello_data = b"hello from subdir\r\n"
    data[cl_off(c_hello) : cl_off(c_hello) + len(hello_data)] = hello_data
    deep_data = b"deep file\r\n"
    data[cl_off(c_deep) : cl_off(c_deep) + len(deep_data)] = deep_data

    # SUBDIR entries: ".", "..", "HELLO.TXT", "NESTED"
    sub_sec = bytearray(bps)
    sub_sec[0:32] = make_dirent(b".          ", 0x10, c_sub, 0)
    sub_sec[32:64] = make_dirent(b"..         ", 0x10, 0, 0)
    sub_sec[64:96] = make_dirent(b"HELLO   TXT", 0x20, c_hello, len(hello_data))
    sub_sec[96:128] = make_dirent(b"NESTED     ", 0x10, c_nest, 0)
    data[cl_off(c_sub) : cl_off(c_sub) + bps] = sub_sec

    # NESTED entries: ".", "..", "DEEP.TXT"
    nest_sec = bytearray(bps)
    nest_sec[0:32] = make_dirent(b".          ", 0x10, c_nest, 0)
    nest_sec[32:64] = make_dirent(b"..         ", 0x10, c_sub, 0)
    nest_sec[64:96] = make_dirent(b"DEEP    TXT", 0x20, c_deep, len(deep_data))
    data[cl_off(c_nest) : cl_off(c_nest) + bps] = nest_sec

    # Root directory slots
    slot1 = next(i for i in range(192) if root[i * 32] == 0)
    root[slot1 * 32 : (slot1 + 1) * 32] = make_dirent(
        b"SUBDIR  COM", 0x20, c_com, len(com_payload)
    )
    slot2 = next(i for i in range(slot1 + 1, 192) if root[i * 32] == 0)
    root[slot2 * 32 : (slot2 + 1) * 32] = make_dirent(
        b"SUBDIR     ", 0x10, c_sub, 0
    )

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


def run_slice(machine, bios_harness, budget: int) -> None:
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


def send_text(machine, bios_harness, s: str) -> None:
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

    work_dir = ROOT / "build" / "tests"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        tmp_path = Path(tmp)
        asm_path = tmp_path / "subdir.asm"
        com_path = tmp_path / "SUBDIR.COM"
        img_path = tmp_path / "test.img"
        asm_path.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm_path, com_path)
        inject_fixture(Path(args.image), img_path, com_path.read_bytes())

        banks = bios_harness.load_banks(str(banks_dir))
        m = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(img_path)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )

        m.run(0xFFFF, 0x0000, budget=1_000_000)
        text, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 25_000_000)
        if not ok:
            print("FAIL: did not reach prompt")
            print(text.rstrip())
            return 1

        # API test via SUBDIR.COM
        send_text(m, bios_harness, "subdir\r")
        text, _, ok = run_until(
            m, bios_harness, lambda t: "SUBDIR:" in t and t.count(PROMPT) >= 2, 20_000_000
        )
        if not ok or "SUBDIR:PASS" not in text:
            print("FAIL: SUBDIR.COM API check failed")
            for line in (text[i : i + 80].rstrip() for i in range(0, 2000, 80)):
                if line:
                    print(" |", line)
            return 1

        # Shell interactive check: cd SUBDIR -> prompt A:\SUBDIR>, dir -> HELLO & NESTED, cd .. -> A:\>
        send_text(m, bios_harness, "cd SUBDIR\r")
        text, _, ok = run_until(m, bios_harness, lambda t: "A:\\SUBDIR>" in t, 10_000_000)
        if not ok:
            print("FAIL: shell `cd SUBDIR` did not update prompt to A:\\SUBDIR>")
            return 1

        send_text(m, bios_harness, "dir\r")
        text, _, ok = run_until(
            m, bios_harness, lambda t: "HELLO" in t and "NESTED" in t, 15_000_000
        )
        if not ok:
            print("FAIL: shell `dir` inside SUBDIR did not list HELLO and NESTED")
            return 1

        send_text(m, bios_harness, "cd ..\r")
        text, _, ok = run_until(
            m, bios_harness, lambda t: t.count("A:\\>") >= 3, 10_000_000
        )
        if not ok:
            print("FAIL: shell `cd ..` did not return to A:\\>")
            return 1

        print("PASS: SUBDIR API (3Bh/47h/4Eh/4Fh/713Bh) + shell CD/DIR verified")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
