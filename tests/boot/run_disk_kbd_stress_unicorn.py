#!/usr/bin/env python3
"""Stress/regression test: resident INT 09h hook driver + concurrent disk I/O and keyboard IRQs."""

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

# Device driver that hooks INT 09h and stores the saved IVT vector and IRQ count
# at a high offset (0xF000) past its file EOF to catch BSS/ROOT_SEG/FAT_SEG overlap.
KBDDRV_ASM = r"""
bits 16
cpu 8086
org 0x0000

SAVED_OFF equ 0xF000
SAVED_SEG equ 0xF002
IRQ_CNT   equ 0xF004
MAGIC_OFF equ 0xF006

dev_hdr:
    dd 0xFFFFFFFF
    dw 0x8000
    dw strategy
    dw interrupt
    db "KBDHOOK "

req_off: dw 0
req_seg: dw 0

strategy:
    mov [cs:req_off], bx
    mov [cs:req_seg], es
    retf

interrupt:
    push ax
    push bx
    push ds
    push es

    mov bx, [cs:req_off]
    mov es, [cs:req_seg]
    cmp byte [es:bx + 2], 0x00
    jne .unknown

    ; Save original INT 09h at high BSS offset 0xF000 and install hook
    xor ax, ax
    mov ds, ax
    mov ax, [0x09 * 4]
    mov [cs:SAVED_OFF], ax
    mov ax, [0x09 * 4 + 2]
    mov [cs:SAVED_SEG], ax
    mov word [cs:IRQ_CNT], 0
    mov word [cs:MAGIC_OFF], 0x5AA5

    cli
    mov word [0x09 * 4], kbd_isr
    mov [0x09 * 4 + 2], cs
    sti

    mov word [es:bx + 0x0E], resident_end
    mov [es:bx + 0x10], cs
    mov word [es:bx + 0x03], 0x0100
    jmp .out

.unknown:
    mov word [es:bx + 0x03], 0x8103
.out:
    pop es
    pop ds
    pop bx
    pop ax
    retf

kbd_isr:
    inc word [cs:IRQ_CNT]
    jmp far [cs:SAVED_OFF]

resident_end:
    times 256 db 0
"""

CHKHOOK_ASM = r"""
bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds

    mov ah, 0x52
    int 0x21
    add bx, 0x22
    mov cx, 8
.walk:
    cmp bx, 0xFFFF
    je .miss
    push cx
    push si
    push di
    mov si, name_drv
    lea di, [bx + 10]
    mov cx, 8
    repe cmpsb
    pop di
    pop si
    pop cx
    je .found
    les bx, [es:bx]
    loop .walk
.miss:
    mov dx, msg_miss
    jmp .fail

.found:
    cmp word [es:0xF006], 0x5AA5
    jne .corrupt
    cmp word [es:0xF004], 1
    jb .no_irq
    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

.corrupt:
    mov dx, msg_corrupt
    jmp .fail
.no_irq:
    mov dx, msg_noirq
.fail:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

name_drv:    db "KBDHOOK "
msg_ok:      db "HOOK-STRESS-OK", 0x0D, 0x0A, "$"
msg_miss:    db "HOOK-FAIL-MISS", 0x0D, 0x0A, "$"
msg_corrupt: db "HOOK-FAIL-CORRUPT", 0x0D, 0x0A, "$"
msg_noirq:   db "HOOK-FAIL-NOIRQ", 0x0D, 0x0A, "$"
"""


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        subprocess.run(["nasm", "-f", "bin", str(src), "-o", str(dst)], check=True)
    else:
        src_rel = os.path.relpath(src, ROOT).replace("\\", "/")
        dst_rel = os.path.relpath(dst, ROOT).replace("\\", "/")
        subprocess.run(["wsl", "nasm", "-f", "bin", src_rel, "-o", dst_rel], cwd=ROOT, check=True)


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


def add_root_file(data, fat, root, name11, payload, start_c=2):
    bps = 1024
    data_off = 11 * bps
    c = find_free_cluster(fat, start_c)
    set_fat12(fat, c, 0x0FFF)
    off = data_off + (c - 2) * bps
    data[off : off + len(payload)] = payload
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c)
    struct.pack_into("<I", ent, 28, len(payload))
    root[slot * 32 : (slot + 1) * 32] = ent
    return c


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "\n".join(
        "".join(
            chr(raw[(r * 80 + c) * 2]) if 0x20 <= raw[(r * 80 + c) * 2] < 0x7F else " "
            for c in range(80)
        ).rstrip()
        for r in range(25)
    )


def run_slice(machine, bios_harness, budget: int = 500_000) -> None:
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


def send_cmd(machine, bios_harness, cmd: str):
    for ch in cmd + "\r":
        for make in bios_harness._key_bytes(ch):
            machine.kbd_rx += bytes([make])
            machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, bios_harness, 100_000)
            if make < 0x70:
                machine.kbd_rx += bytes([make | 0x80])
                machine._intr_hook(machine.uc, 0x09, None)
                run_slice(machine, bios_harness, 60_000)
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
    with tempfile.TemporaryDirectory(dir=work_dir) as td:
        tdir = Path(td)
        (tdir / "kbddrv.asm").write_text(KBDDRV_ASM, encoding="utf-8")
        (tdir / "chkhook.asm").write_text(CHKHOOK_ASM, encoding="utf-8")
        run_nasm(tdir / "kbddrv.asm", tdir / "KBDDRV.SYS")
        run_nasm(tdir / "chkhook.asm", tdir / "CHKHOOK.COM")

        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
        root = bytearray(data[root_off : root_off + 6 * bps])

        cfg = b"DEVICE=KBDDRV.SYS\r\n"
        c = add_root_file(data, fat, root, b"CONFIG  SYS", cfg)
        c = add_root_file(data, fat, root, b"KBDDRV  SYS", (tdir / "KBDDRV.SYS").read_bytes(), c + 1)
        add_root_file(data, fat, root, b"CHKHOOK COM", (tdir / "CHKHOOK.COM").read_bytes(), c + 1)

        data[fat1_off : fat1_off + len(fat)] = fat
        data[fat2_off : fat2_off + len(fat)] = fat
        data[root_off : root_off + len(root)] = root
        img_path = tdir / "stress.img"
        img_path.write_bytes(data)

        banks = bios_harness.load_banks(str(banks_dir))
        m = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(img_path)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.run(0xFFFF, 0x0000, budget=1_000_000)
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 15_000_000)
        assert ok, "prompt not reached"

        # Alternate heavy disk ops (DIR, COPY, DEL) with pipelined key IRQs
        for cmd in ["DIR", "COPY MEM.COM TMP1.COM", "DIR", "DEL TMP1.COM", "CHKHOOK"]:
            send_cmd(m, bios_harness, cmd)
            # Fire extra key break IRQ during disk I/O execution slices
            for _ in range(3):
                m.kbd_rx += bytes([0x9C])  # harmless break code
                m._intr_hook(m.uc, 0x09, None)
                run_slice(m, bios_harness, 400_000)
            if cmd == "CHKHOOK":
                text, _, ok = run_until(m, bios_harness, lambda t: "HOOK-" in t, 15_000_000)
                assert ok and "HOOK-STRESS-OK" in text, f"CHKHOOK failed:\n{text}"
            else:
                _, _, ok = run_until(m, bios_harness, lambda t: t.rstrip().endswith(PROMPT), 15_000_000)
                assert ok, f"hang after {cmd}"

    print("PASS: DISK + INT 09h keyboard hook stress test verified!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
