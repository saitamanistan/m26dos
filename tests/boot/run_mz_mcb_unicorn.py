#!/usr/bin/env python3
"""Issue #71 regression test: MZ .EXE e_minalloc/stack MCB floor + INT 21h AH=4Ah.

Asserts:
  1) MZ .EXE with e_minalloc=0x0300 and stack above exec_seg:
     AH=48h(0x0010) before AH=4Ah returns seg >= max(exec_seg + e_minalloc, ss + ceil(sp/16)).
  2) AH=4Ah(ES=PSP_SEG, BX=0x0400) updates MCB header word [PSP_SEG-1:0003h] == 0x0400.
  3) AH=4Ah(ES=blk, BX=0xFFFF) fails with CF=1, AX=0x0008, BX=max_avail.
  4) AH=4Ah on tail block shrinks and re-grows cleanly.
  5) AH=4Ah trying to grow a non-tail block fails with CF=1, AX=0x0008, BX=old_paras.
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
cpu 8086
org 0x0000

; Minimal MZ .EXE image (image_seg = 0x0090 + 0x0002 = 0x0092)
; e_cparhdr = 2 (0x20 bytes header), e_minalloc = 0x0300, e_ss = 0x0100, e_sp = 0x0200
start:
    push cs
    pop ds
    mov [psp_seg], es

    ; 1) Before any AH=4Ah, allocate 0x0010 paras -> must NOT overlap e_minalloc or stack!
    ;    exec_seg = 0x0090 + 0x0040 (1 FDD cluster) = 0x00D0
    ;    exec_seg + e_minalloc = 0x00D0 + 0x0300 = 0x03D0
    ;    ss + ceil(sp/16) = (0x0092 + 0x0100) + 0x0020 = 0x01B2
    mov ah, 0x48
    mov bx, 0x0010
    int 0x21
    jc fail_1
    cmp ax, 0x03D0
    jb fail_1
    mov [blk_a], ax

    ; 2) Allocate a second block (tail)
    mov ah, 0x48
    mov bx, 0x0020
    int 0x21
    jc fail_2
    mov [blk_b], ax

    ; 3) Query max size with AH=4Ah(ES=blk_b, BX=0xFFFF) -> must FAIL with CF=1, AX=8
    mov es, ax
    mov ah, 0x4A
    mov bx, 0xFFFF
    int 0x21
    jnc fail_3
    cmp ax, 0x0008
    jne fail_3
    test bx, bx
    jz fail_3

    ; 4) Resize tail block: shrink to 0x0010, then grow to 0x0030
    mov es, [blk_b]
    mov ah, 0x4A
    mov bx, 0x0010
    int 0x21
    jc fail_4
    mov es, [blk_b]
    mov ah, 0x4A
    mov bx, 0x0030
    int 0x21
    jc fail_4

    ; 5) Try to grow non-tail block (blk_a, size 0x0010) to 0x0020 -> must FAIL with AX=8, BX=0x0010
    mov es, [blk_a]
    mov ah, 0x4A
    mov bx, 0x0020
    int 0x21
    jnc fail_5
    cmp ax, 0x0008
    jne fail_5
    cmp bx, 0x0010
    jne fail_5

    ; Free blk_b and blk_a
    mov es, [blk_b]
    mov ah, 0x49
    int 0x21
    mov es, [blk_a]
    mov ah, 0x49
    int 0x21

    ; 6) Resize PSP block (ES=psp_seg, BX=0x0400) -> MCB header [psp_seg-1:0003h] must be 0x0400
    mov ax, [psp_seg]
    mov es, ax
    mov ah, 0x4A
    mov bx, 0x0400
    int 0x21
    jc fail_6
    mov ax, [psp_seg]
    dec ax
    mov es, ax
    cmp word [es:0x0003], 0x0400
    jne fail_6

    mov dx, msg_ok
    jmp done

fail_1: mov dx, msg_f1
    jmp done
fail_2: mov dx, msg_f2
    jmp done
fail_3: mov dx, msg_f3
    jmp done
fail_4: mov dx, msg_f4
    jmp done
fail_5: mov dx, msg_f5
    jmp done
fail_6: mov dx, msg_f6

done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

psp_seg: dw 0
blk_a:   dw 0
blk_b:   dw 0
msg_ok:  db "MZMCB:PASS", 0x0D, 0x0A, "$"
msg_f1:  db "MZMCB:FAIL1", 0x0D, 0x0A, "$"
msg_f2:  db "MZMCB:FAIL2", 0x0D, 0x0A, "$"
msg_f3:  db "MZMCB:FAIL3", 0x0D, 0x0A, "$"
msg_f4:  db "MZMCB:FAIL4", 0x0D, 0x0A, "$"
msg_f5:  db "MZMCB:FAIL5", 0x0D, 0x0A, "$"
msg_f6:  db "MZMCB:FAIL6", 0x0D, 0x0A, "$"
"""


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
    elif shutil.which("wsl"):
        cmd = ["wsl", "nasm", "-f", "bin", src.relative_to(ROOT).as_posix(), "-o", dst.relative_to(ROOT).as_posix()]
    else:
        raise RuntimeError("nasm not found")
    subprocess.run(cmd, cwd=ROOT, check=True)


def build_mz_exe(code: bytes) -> bytes:
    hdr = bytearray(0x20)
    hdr[0:2] = b"MZ"
    total = len(hdr) + len(code)
    struct.pack_into("<H", hdr, 0x02, total % 512)
    struct.pack_into("<H", hdr, 0x04, (total + 511) // 512)
    struct.pack_into("<H", hdr, 0x06, 0)       # e_crlc
    struct.pack_into("<H", hdr, 0x08, 2)       # e_cparhdr = 2 (0x20)
    struct.pack_into("<H", hdr, 0x0A, 0x0300)  # e_minalloc = 0x0300
    struct.pack_into("<H", hdr, 0x0C, 0xFFFF)  # e_maxalloc
    struct.pack_into("<H", hdr, 0x0E, 0x0100)  # e_ss
    struct.pack_into("<H", hdr, 0x10, 0x0200)  # e_sp
    struct.pack_into("<H", hdr, 0x14, 0)       # e_ip
    struct.pack_into("<H", hdr, 0x16, 0)       # e_cs
    struct.pack_into("<H", hdr, 0x18, 0x1C)    # e_lfarlc
    return bytes(hdr) + code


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
    c = find_free_cluster(fat)
    set_fat12(fat, c, 0x0FFF)
    data[data_off + (c - 2) * bps : data_off + (c - 2) * bps + len(content)] = content
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c)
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
        asm = tmp_path / "mzmcb.asm"
        raw = tmp_path / "mzmcb.bin"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, raw)
        exe_bytes = build_mz_exe(raw.read_bytes())

        fx = tmp_path / "m26dos-mzmcb.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off:fat2_off])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"MZMCB   EXE", exe_bytes)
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

        send_text(machine, bios_harness, "mzmcb\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "MZMCB:" in t, 10_000_000)
        if not ok:
            print("FAIL: MZMCB did not print result")
            return 1
        if "MZMCB:PASS" in text:
            print("PASS: MZMCB:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "MZMCB:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
