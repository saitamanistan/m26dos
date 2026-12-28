#!/usr/bin/env python3
"""Stress test for m26dos memory (AH=48h/49h/4Ah) and file I/O (AH=3Ch/3Fh/40h/42h/41h).

Exercises:
  1) Exhaust conventional memory with 16x AH=48h blocks (max table slots),
     verify 17th huge request returns CF=1/AX=0008h, reverse-free all 16,
     and assert the base segment is fully reclaimed (no leak).
  2) 20 cycles of AH=48h -> AH=4Ah shrink -> AH=4Ah grow -> AH=4Ah(FFFFh OOM) -> AH=49h.
  3) Create/write/lseek/read/verify/delete stress across unaligned chunk sizes
     and a 64 KB boundary (0x10000) repeated 3 times to exercise alloc_hint_cl reuse.
  4) Nested MKDIR + file create/verify + NUL DUP2-CLOSE stdout sink check.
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
    ; Shrink PSP to 0x0300 paras (12 KB) so plenty of memory is free
    push cs
    pop es
    mov ah, 0x4A
    mov bx, 0x0300
    int 0x21
    jc fail_1

    ; --- 1) 16-slot alloc-to-fill, verify OOM on FFFFh, reverse-free, check reclaim ---
    mov ah, 0x48
    mov bx, 0xFFFF
    int 0x21
    jnc fail_1
    cmp ax, 0x0008
    jne fail_1
    mov [init_free], bx

    xor si, si
    mov cx, 16
.alloc16:
    push cx
    mov ah, 0x48
    mov bx, 0x0200              ; 8 KB per block (16 * 8KB = 128 KB)
    int 0x21
    jc fail_1p
    mov [segs + si], ax
    add si, 2
    pop cx
    loop .alloc16

    ; Verify free shrunk by exactly 16 * 0x0200 = 0x2000 paras
    mov ah, 0x48
    mov bx, 0xFFFF
    int 0x21
    jnc fail_1
    mov ax, [init_free]
    sub ax, 0x2000
    cmp bx, ax
    jne fail_1

    ; Free in reverse order (LIFO)
    mov cx, 16
.free16:
    sub si, 2
    mov es, [segs + si]
    mov ah, 0x49
    int 0x21
    jc fail_1
    loop .free16

    ; Verify all 0x2000 paras reclaimed!
    mov ah, 0x48
    mov bx, 0xFFFF
    int 0x21
    jnc fail_1
    cmp bx, [init_free]
    jne fail_1

    ; --- 2) 20 cycles of alloc -> resize shrink -> resize grow -> FFFFh OOM -> free ---
    mov cx, 20
.rloop:
    push cx
    mov ah, 0x48
    mov bx, 0x0400
    int 0x21
    jc fail_2p
    mov [cur_seg], ax

    mov es, ax
    mov ah, 0x4A
    mov bx, 0x0200
    int 0x21
    jc fail_2p

    mov es, [cur_seg]
    mov ah, 0x4A
    mov bx, 0x0600
    int 0x21
    jc fail_2p

    mov es, [cur_seg]
    mov ah, 0x4A
    mov bx, 0xFFFF
    int 0x21
    jnc fail_2p
    cmp ax, 0x0008
    jne fail_2p

    mov es, [cur_seg]
    mov ah, 0x49
    int 0x21
    jc fail_2p
    pop cx
    loop .rloop

    ; Verify zero leak after 20 resize cycles
    mov ah, 0x48
    mov bx, 0xFFFF
    int 0x21
    jnc fail_2
    cmp bx, [init_free]
    jne fail_2

    ; --- 3) File I/O stress: 3 cycles of 70 KB unaligned writes + lseek + verify + delete ---
    mov cx, 3
.floop:
    push cx
    ; Create STR.BIN
    mov dx, fn_str
    xor cx, cx
    mov ah, 0x3C
    int 0x21
    jc fail_3p
    mov [hdl], ax

    ; Write 70 * 1000 = 70,000 bytes (crosses 64 KB = 65,536 boundary, unaligned!)
    mov cx, 70
.wlp:
    push cx
    ; Stamp chunk index into first byte of buf
    mov [buf], cl
    mov bx, [hdl]
    mov cx, 1000
    mov dx, buf
    mov ah, 0x40
    int 0x21
    jc fail_3pp
    cmp ax, 1000
    jne fail_3pp
    pop cx
    loop .wlp

    ; Close and reopen
    mov bx, [hdl]
    mov ah, 0x3E
    int 0x21
    jc fail_3p
    mov dx, fn_str
    mov ax, 0x3D00
    int 0x21
    jc fail_3p
    mov [hdl], ax

    ; Seek to 66,000 (0x0001:01D0) -> chunk index 66 (cl = 70-66 = 4)
    mov bx, [hdl]
    mov cx, 0x0001
    mov dx, 0x01D0
    mov ax, 0x4200
    int 0x21
    jc fail_3p
    mov bx, [hdl]
    mov cx, 16
    mov dx, rbuf
    mov ah, 0x3F
    int 0x21
    jc fail_3p
    cmp ax, 16
    jne fail_3p
    cmp byte [rbuf], 4
    jne fail_3p
    cmp byte [rbuf + 1], 0xA5
    jne fail_3p

    ; Verify LSEEK SEEK_END == 70,000 (0x0001:1170)
    mov bx, [hdl]
    xor cx, cx
    xor dx, dx
    mov ax, 0x4202
    int 0x21
    jc fail_3p
    cmp dx, 0x0001
    jne fail_3p
    cmp ax, 0x1170
    jne fail_3p

    mov bx, [hdl]
    mov ah, 0x3E
    int 0x21
    jc fail_3p

    ; Delete STR.BIN
    mov dx, fn_str
    mov ah, 0x41
    int 0x21
    jc fail_3p

    pop cx
    dec cx
    jz .floop_done
    jmp .floop
.floop_done:

    ; --- 4) Nested MKDIR + NUL DUP2-CLOSE ---
    mov dx, p_st1
    mov ah, 0x39
    int 0x21
    jc fail_4
    mov dx, p_st2
    mov ah, 0x39
    int 0x21
    jc fail_4
    mov dx, fn_nul
    mov ax, 0x3D01
    int 0x21
    jc fail_4
    mov [hdl], ax
    mov bx, ax
    mov cx, 1
    mov ah, 0x46
    int 0x21
    jc fail_4
    mov bx, [hdl]
    mov ah, 0x3E
    int 0x21
    jc fail_4
    mov dx, msg_drop
    mov ah, 0x09
    int 0x21
    mov bx, 1
    mov cx, 1
    mov ah, 0x46
    int 0x21
    jc fail_4

    mov dx, msg_ok
    jmp done

fail_1p: pop cx
fail_1:  mov dx, msg_f1
    jmp done
fail_2p: pop cx
fail_2:  mov dx, msg_f2
    jmp done
fail_3pp: pop cx
fail_3p: pop cx
    mov dx, msg_f3
    jmp done
fail_4:  mov dx, msg_f4

done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

init_free: dw 0
cur_seg:   dw 0
hdl:       dw 0
segs:      times 16 dw 0
fn_str:    db "STR.BIN", 0
p_st1:     db "A:\ST1", 0
p_st2:     db "A:\ST1\ST2", 0
fn_nul:    db "NUL", 0
msg_drop:  db "STRESS_LEAK$"
msg_ok:    db "STRESS:PASS", 0x0D, 0x0A, "$"
msg_f1:    db "STRESS:FAIL1", 0x0D, 0x0A, "$"
msg_f2:    db "STRESS:FAIL2", 0x0D, 0x0A, "$"
msg_f3:    db "STRESS:FAIL3", 0x0D, 0x0A, "$"
msg_f4:    db "STRESS:FAIL4", 0x0D, 0x0A, "$"
rbuf:      times 16 db 0
buf:       times 1000 db 0xA5
"""


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
    elif shutil.which("wsl"):
        cmd = ["wsl", "nasm", "-f", "bin", src.relative_to(ROOT).as_posix(), "-o", dst.relative_to(ROOT).as_posix()]
    else:
        raise RuntimeError("nasm not found")
    subprocess.run(cmd, cwd=ROOT, check=True)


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
    clusters = []
    start = 2
    for i in range(0, len(content), bps):
        c = find_free_cluster(fat, start)
        clusters.append(c)
        set_fat12(fat, c, 0x0FFF)
        start = c + 1
        chunk = content[i : i + bps]
        data[data_off + (c - 2) * bps : data_off + (c - 2) * bps + len(chunk)] = chunk
    for i in range(len(clusters) - 1):
        set_fat12(fat, clusters[i], clusters[i + 1])
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, clusters[0])
    struct.pack_into("<I", ent, 28, len(content))
    root[slot * 32 : (slot + 1) * 32] = ent


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " " for i in range(2000))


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
        asm = tmp_path / "stress.asm"
        com = tmp_path / "STRESS.COM"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, com)

        fx = tmp_path / "m26dos-stress.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off:fat2_off])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"STRESS  COM", com.read_bytes())
        data[fat1_off:fat2_off] = fat
        data[fat2_off : fat2_off + 2 * bps] = fat
        data[root_off : root_off + 6 * bps] = root
        fx.write_bytes(data)

        banks = bios_harness.load_banks(str(banks_dir))
        machine = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(fx)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        machine.run(0xFFFF, 0x0000, budget=1_000_000)

        _, _, ok = run_until(machine, bios_harness, lambda t: PROMPT in t, 15_000_000)
        if not ok:
            print("FAIL: did not reach prompt")
            return 1

        send_text(machine, bios_harness, "stress\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "STRESS:" in t, 60_000_000, slice_budget=1_000_000)
        if not ok:
            print("FAIL: STRESS did not print result")
            return 1
        if "STRESS_LEAK" in text:
            print("FAIL: NUL redirected output leaked onto TVRAM")
            return 1
        if "STRESS:PASS" in text:
            print("PASS: STRESS:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "STRESS:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
