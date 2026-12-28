#!/usr/bin/env python3
"""Repeated MZ .EXE + AX=4B00h child .EXE stress & state-isolation test.

Reproduces repeated INSTALL.EXE launches from the shell:
  1) Runs PARENT.EXE 4 times from the shell (after a dummy .COM run).
  2) Each PARENT.EXE run:
     - Checks PSP segment via INT 21h AH=51h (equals 0x0080).
     - Resizes PSP via AH=4Ah.
     - Allocates a parent block via AH=48h with sentinel 0xBEEF/0xCAFE.
     - Calls AX=4B00h CHILD.EXE 3 times (12 child launches total).
     - Each CHILD.EXE:
       * Opens NUL, DUP2s to stdout (fd 1), closes NUL fd, prints dropped text.
       * Allocates a block via AH=48h (intentionally not freed on exit).
       * Exits via AH=4Ch with RC=0x33.
     - After each CHILD.EXE returns, PARENT.EXE verifies:
       * AH=4Dh returns RC=0x33.
       * AH=51h returns PARENT PSP (0x0080).
       * Parent sentinel is intact.
       * AH=09h still outputs to console (redir_hdl_1 restored, not stuck at NUL).
     - At end of run, frees parent block and verifies all 16 mcb_alloc_tab slots
       are still usable & reclaimable (no leak from CHILD.EXE).
  3) Also asserts INT 21h IVT segment (0000:0086h) is unchanged after every run.
"""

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
PROMPT = "A:\\>"

CHILD_ASM = r"""bits 16
cpu 8086
org 0x0000

start:
    ; Set DS = CS (image_seg)
    push cs
    pop ds

    ; Open NUL device for writing
    mov ax, 0x3D01
    mov dx, nul_name
    int 0x21
    jc .fail
    mov bx, ax              ; BX = nul fd

    ; DUP2(nul_fd, 1)
    mov ah, 0x46
    mov cx, 1
    int 0x21
    jc .fail

    ; Close nul_fd (sentinel 0xFFFE should remain on stdout)
    mov ah, 0x3E
    int 0x21
    jc .fail

    ; Print marker that MUST be swallowed by NUL
    mov ah, 0x09
    mov dx, msg_swallow
    int 0x21

    ; Set child DTA to own buffer (parent DTA MUST survive child exit)
    mov ah, 0x1A
    mov dx, child_dta
    int 0x21

    ; Allocate 8 paras and intentionally exit without freeing
    mov ah, 0x48
    mov bx, 0x0008
    int 0x21
    jc .fail

    ; Exit cleanly with RC=0x33
    mov ax, 0x4C33
    int 0x21

.fail:
    mov ax, 0x4C99
    int 0x21

nul_name:    db "NUL", 0
msg_swallow: db "SWALLOWED_BY_NUL", 13, 10, "$"
child_dta:   times 48 db 0
"""

PARENT_ASM = r"""bits 16
cpu 8086
org 0x0000

start:
    ; Save PSP in BP, set DS = CS (image_seg)
    mov bp, es
    push cs
    pop ds

    ; Check AH=51h (Get PSP) equals ES (0x0080)
    mov ah, 0x51
    int 0x21
    cmp bx, bp
    jne .fail_psp

    ; Resize PSP to 0x0120 paras (plenty of room for parent + child)
    mov es, bp
    mov ah, 0x4A
    mov bx, 0x0120
    int 0x21
    jc .fail_resize

    ; Allocate a parent block (0x0040 paras) and write sentinel
    mov ah, 0x48
    mov bx, 0x0040
    int 0x21
    jc .fail_alloc
    mov [parent_blk], ax
    mov es, ax
    mov word [es:0x0000], 0xBEEF
    mov word [es:0x03FE], 0xCAFE

    ; Set parent DTA to parent_dta
    mov ah, 0x1A
    mov dx, parent_dta
    int 0x21

    ; Measure baseline free paras
    mov ah, 0x48
    mov bx, 0xFFFF
    int 0x21
    jnc .fail_alloc
    mov [base_free], bx

    ; Launch CHILD.EXE 3 times
    mov word [child_cnt], 3
.child_loop:
    mov word [pb_cmd_off], cmdline
    mov [pb_cmd_seg], cs
    push cs
    pop es
    mov bx, param_blk
    mov dx, child_path
    mov ax, 0x4B00
    int 0x21
    jc .fail_exec

    ; Verify exit code 0x33
    mov ah, 0x4D
    int 0x21
    cmp al, 0x33
    jne .fail_rc

    ; Verify cur_psp restored to parent PSP
    mov ah, 0x51
    int 0x21
    cmp bx, bp
    jne .fail_psp2

    ; Verify parent sentinel intact
    mov es, [parent_blk]
    cmp word [es:0x0000], 0xBEEF
    jne .fail_sent
    cmp word [es:0x03FE], 0xCAFE
    jne .fail_sent

    ; Verify parent DTA restored (AH=2Fh -> ES:BX == CS:parent_dta)
    mov ah, 0x2F
    int 0x21
    mov ax, es
    mov cx, cs
    cmp ax, cx
    jne .fail_dta
    cmp bx, parent_dta
    jne .fail_dta

    ; Verify stdout redirection was restored (this MUST appear on console)
    mov ah, 0x09
    mov dx, msg_back
    int 0x21

    dec word [child_cnt]
    jnz .child_loop

    ; Free parent block and verify all base_free + 0x0040 reclaimed
    mov es, [parent_blk]
    mov ah, 0x49
    int 0x21
    jc .fail_free

    ; Allocate/free 16 blocks to ensure mcb_alloc_tab did not leak slots
    xor si, si
    mov cx, 16
.tab_alloc:
    push cx
    mov ah, 0x48
    mov bx, 0x0020
    int 0x21
    jc .fail_tab
    mov [tab_segs + si], ax
    add si, 2
    pop cx
    loop .tab_alloc

    mov cx, 16
.tab_free:
    sub si, 2
    mov es, [tab_segs + si]
    mov ah, 0x49
    int 0x21
    jc .fail_tab
    loop .tab_free

    ; Confirm free memory returned to base_free + 0x0041 (0x0040 user + 1 MCB header para)
    mov ah, 0x48
    mov bx, 0xFFFF
    int 0x21
    jnc .fail_free
    mov ax, [base_free]
    add ax, 0x0041
    cmp bx, ax
    jne .fail_leak

    mov ah, 0x09
    mov dx, msg_ok
    int 0x21
    mov ax, 0x4C00
    int 0x21

.fail_psp:    mov dx, f_psp;    jmp .die
.fail_psp2:   mov dx, f_psp2;   jmp .die
.fail_resize: mov dx, f_resize; jmp .die
.fail_alloc:  mov dx, f_alloc;  jmp .die
.fail_exec:   mov dx, f_exec;   jmp .die
.fail_rc:     mov dx, f_rc;     jmp .die
.fail_sent:   mov dx, f_sent;   jmp .die
.fail_dta:    mov dx, f_dta;    jmp .die
.fail_free:   mov dx, f_free;   jmp .die
.fail_tab:    mov dx, f_tab;    jmp .die
.fail_leak:   mov dx, f_leak;   jmp .die
.die:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

child_path: db "CHILD.EXE", 0
cmdline:    db 0, 13
param_blk:
    dw 0
pb_cmd_off: dw 0
pb_cmd_seg: dw 0
    dd 0, 0
parent_blk: dw 0
base_free:  dw 0
child_cnt:  dw 0
tab_segs:   times 16 dw 0

msg_back: db "PBACK!", 13, 10, "$"
msg_ok:   db "REPEXEC:PASS", 13, 10, "$"
f_psp:    db "REPEXEC:FAIL_PSP", 13, 10, "$"
f_psp2:   db "REPEXEC:FAIL_PSP2", 13, 10, "$"
f_resize: db "REPEXEC:FAIL_RESIZE", 13, 10, "$"
f_alloc:  db "REPEXEC:FAIL_ALLOC", 13, 10, "$"
f_exec:   db "REPEXEC:FAIL_EXEC", 13, 10, "$"
f_rc:     db "REPEXEC:FAIL_RC", 13, 10, "$"
f_sent:   db "REPEXEC:FAIL_SENT", 13, 10, "$"
f_dta:    db "REPEXEC:FAIL_DTA", 13, 10, "$"
f_free:   db "REPEXEC:FAIL_FREE", 13, 10, "$"
f_tab:    db "REPEXEC:FAIL_TAB", 13, 10, "$"
f_leak:   db "REPEXEC:FAIL_LEAK", 13, 10, "$"
parent_dta: times 48 db 0
"""


def nasm_bin(src: str, tmp: Path, name: str) -> bytes:
    asm = tmp / f"{name}.asm"
    out = tmp / f"{name}.bin"
    asm.write_text(src, encoding="ascii")
    if os.name == "nt":
        def wsl_path(p: Path) -> str:
            s = str(p.resolve())
            return f"/mnt/{s[0].lower()}{s[2:].replace(os.sep, '/')}"
        cmd = ["wsl", "nasm", "-f", "bin", wsl_path(asm), "-o", wsl_path(out)]
    else:
        cmd = ["nasm", "-f", "bin", str(asm), "-o", str(out)]
    subprocess.run(cmd, check=True)
    return out.read_bytes()


def wrap_mz_exe(body: bytes, sp: int = 0x0800) -> bytes:
    hdr_paras = 2
    hdr = bytearray(hdr_paras * 16)
    total = len(hdr) + len(body)
    hdr[0:2] = b"MZ"
    struct.pack_into("<H", hdr, 0x02, total % 512)
    struct.pack_into("<H", hdr, 0x04, (total + 511) // 512)
    struct.pack_into("<H", hdr, 0x06, 0)        # e_crlc
    struct.pack_into("<H", hdr, 0x08, hdr_paras)
    struct.pack_into("<H", hdr, 0x0A, 0x0040)   # e_minalloc (1 KB BSS/data)
    struct.pack_into("<H", hdr, 0x0C, 0xFFFF)   # e_maxalloc
    struct.pack_into("<H", hdr, 0x0E, (len(body) + 15) // 16)  # e_ss
    struct.pack_into("<H", hdr, 0x10, sp)       # e_sp
    struct.pack_into("<H", hdr, 0x14, 0)        # e_ip
    struct.pack_into("<H", hdr, 0x16, 0)        # e_cs
    struct.pack_into("<H", hdr, 0x18, 0x1C)     # e_lfarlc
    return bytes(hdr) + body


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


def inject_file(data: bytearray, fat: bytearray, root: bytearray, name11: bytes, content: bytes):
    bps = 1024
    data_off = 11 * bps
    first = 0
    prev = 0
    pos = 0
    while pos < len(content) or (len(content) == 0 and first == 0):
        c = find_free_cluster(fat, prev + 1 if prev else 2)
        if first == 0:
            first = c
        if prev:
            set_fat12(fat, prev, c)
        set_fat12(fat, c, 0x0FFF)
        chunk = content[pos : pos + bps]
        data[data_off + (c - 2) * bps : data_off + (c - 2) * bps + len(chunk)] = chunk
        prev = c
        pos += bps
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, first)
    struct.pack_into("<I", ent, 28, len(content))
    root[slot * 32 : (slot + 1) * 32] = ent


def inject_files(src_img: Path, dst_img: Path, files: list[tuple[bytes, bytes]]) -> None:
    bps = 1024
    data = bytearray(src_img.read_bytes())
    fat = bytearray(data[1 * bps : 3 * bps])
    root = bytearray(data[5 * bps : 11 * bps])
    for name11, content in files:
        inject_file(data, fat, root, name11, content)
    data[1 * bps : 3 * bps] = fat
    data[3 * bps : 5 * bps] = fat
    data[5 * bps : 11 * bps] = root
    dst_img.write_bytes(data)


def screen_text(machine) -> str:
    raw = bytes(machine.uc.mem_read(0xA0000, 80 * 25 * 2))
    out = []
    for i in range(80 * 25):
        ch = raw[i * 2]
        out.append(chr(ch) if 0x20 <= ch < 0x7F else " ")
    return "".join(out)


def format_screen(text: str) -> str:
    return "\n".join(text[i : i + 80].rstrip() for i in range(0, 2000, 80))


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, default=ROOT / "build" / "m26dos-boot.img")
    parser.add_argument("--bios-dir", type=Path, default=DEFAULT_BIOS_DIR)
    args = parser.parse_args()

    bios_dir = args.bios_dir
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    work_dir = ROOT / "build" / "tests"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as td:
        tmp = Path(td)
        parent_exe = wrap_mz_exe(nasm_bin(PARENT_ASM, tmp, "parent"))
        child_exe = wrap_mz_exe(nasm_bin(CHILD_ASM, tmp, "child"))
        img = tmp / "test.img"
        inject_files(args.image, img, [
            (b"PARENT  EXE", parent_exe),
            (b"CHILD   EXE", child_exe),
        ])

        banks = bios_harness.load_banks(str(banks_dir))
        machine = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(img)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        machine.run(0xFFFF, 0x0000, budget=1_000_000)

        _, _, ok = run_until(machine, bios_harness, lambda t: PROMPT in t, 15_000_000)
        if not ok:
            print("FAIL: shell prompt not reached", file=sys.stderr)
            return 1

        int21_seg_0 = struct.unpack("<H", bytes(machine.uc.mem_read(0x0086, 2)))[0]

        for run_idx in range(1, 5):
            # Clear TVRAM before each run so prompt/marker checks are unambiguous
            machine.uc.mem_write(0xA0000, b"\x00" * (25 * 160))
            send_text(machine, bios_harness, "PARENT\r")
            text, _, ok = run_until(
                machine,
                bios_harness,
                lambda t: "REPEXEC:" in t,
                20_000_000,
                slice_budget=500_000,
            )
            int21_seg = struct.unpack("<H", bytes(machine.uc.mem_read(0x0086, 2)))[0]
            if not ok:
                print(f"FAIL: run {run_idx} did not print REPEXEC:", file=sys.stderr)
                print(format_screen(text), file=sys.stderr)
                return 1
            # Let parent finish AH=4Ch back to shell prompt
            text, _, ok_p = run_until(
                machine,
                bios_harness,
                lambda t: PROMPT in t,
                5_000_000,
                slice_budget=250_000,
            )
            if not ok_p:
                print(f"FAIL: run {run_idx} did not return to prompt", file=sys.stderr)
                print(format_screen(text), file=sys.stderr)
                return 1
            if int21_seg != int21_seg_0:
                print(
                    f"FAIL: run {run_idx} INT 21h IVT seg changed "
                    f"{int21_seg_0:04X} -> {int21_seg:04X}",
                    file=sys.stderr,
                )
                return 1
            if "SWALLOWED_BY_NUL" in text:
                print(f"FAIL: run {run_idx} NUL stdout leaked", file=sys.stderr)
                print(format_screen(text), file=sys.stderr)
                return 1
            if "REPEXEC:FAIL" in text:
                print(f"FAIL: run {run_idx} assertion failed", file=sys.stderr)
                print(format_screen(text), file=sys.stderr)
                return 1
            if "REPEXEC:PASS" not in text:
                print(f"FAIL: run {run_idx} missing REPEXEC:PASS", file=sys.stderr)
                print(format_screen(text), file=sys.stderr)
                return 1
            if text.count("PBACK!") < 3:
                print(
                    f"FAIL: run {run_idx} expected 3x PBACK! after child exit "
                    f"(got {text.count('PBACK!')})",
                    file=sys.stderr,
                )
                print(format_screen(text), file=sys.stderr)
                return 1

    print("PASS: REPEXEC:PASS (4x PARENT.EXE, 12x CHILD.EXE)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
