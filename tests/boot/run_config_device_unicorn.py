#!/usr/bin/env python3
"""Issue #87 test: CONFIG.SYS DEVICE= / DEVICEHIGH= driver loading and INIT."""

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

TESTDEV_ASM = r"""
bits 16
cpu 8086
org 0x0000

dev_hdr:
    dd 0xFFFFFFFF               ; next driver (filled by DOS)
    dw 0x8000                   ; char device
    dw strategy
    dw interrupt
    db "TESTDEV "               ; 8-byte name

req_off:     dw 0
req_seg:     dw 0
init_magic:  dw 0x0000          ; set to 0x1234 on INIT
arg_magic:   dw 0x0000          ; set to 0xABCD if "/OK" found in cmdline

strategy:
    mov [cs:req_off], bx
    mov [cs:req_seg], es
    retf

interrupt:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es

    mov bx, [cs:req_off]
    mov es, [cs:req_seg]
    cmp byte [es:bx + 2], 0x00  ; INIT command
    jne .done

    mov word [cs:init_magic], 0x1234

    ; Check cmdline at [es:bx + 0x12] (far ptr) for "/OK"
    lds si, [es:bx + 0x12]
    mov cx, 64
.scan:
    lodsb
    cmp al, 0x0D
    je .scan_done
    cmp al, 0x0A
    je .scan_done
    test al, al
    jz .scan_done
    cmp al, '/'
    jne .next
    cmp byte [si], 'O'
    jne .next
    cmp byte [si + 1], 'K'
    jne .next
    mov word [cs:arg_magic], 0xABCD
    jmp .scan_done
.next:
    loop .scan
.scan_done:

    ; Return break address = CS:resident_end
    mov word [es:bx + 0x0E], resident_end
    mov [es:bx + 0x10], cs
    mov word [es:bx + 0x03], 0x0100 ; DONE
    jmp .out

.done:
    mov word [es:bx + 0x03], 0x8103 ; ERROR | DONE | unknown cmd
.out:
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    retf

resident_end:
"""

FAILDEV_ASM = r"""
bits 16
cpu 8086
org 0x0000

dev_hdr:
    dd 0xFFFFFFFF
    dw 0x8000
    dw strategy
    dw interrupt
    db "FAILDEV "

req_off: dw 0
req_seg: dw 0

strategy:
    mov [cs:req_off], bx
    mov [cs:req_seg], es
    retf

interrupt:
    push bx
    push es
    mov bx, [cs:req_off]
    mov es, [cs:req_seg]
    cmp byte [es:bx + 2], 0x00
    jne .done
    ; Return break = CS:0000 and error bit
    mov word [es:bx + 0x0E], 0x0000
    mov [es:bx + 0x10], cs
    mov word [es:bx + 0x03], 0x810C
    jmp .out
.done:
    mov word [es:bx + 0x03], 0x8103
.out:
    pop es
    pop bx
    retf
"""

DEVCHK_ASM = r"""
bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds

    ; Get SYSVARS via INT 21h AH=52h -> ES:BX
    mov ah, 0x52
    int 0x21
    add bx, 0x22                ; ES:BX -> NUL device header

    mov byte [found_test], 0
    mov byte [found_fail], 0
    mov byte [found_umb], 0
    mov cx, 8
.walk:
    cmp bx, 0xFFFF
    je .done_walk

    ; Check "TESTDEV " at ES:BX+10
    push cx
    push si
    push di
    mov si, name_test
    lea di, [bx + 10]
    mov cx, 8
    repe cmpsb
    pop di
    pop si
    pop cx
    jne .chk_fail
    mov byte [found_test], 1
    cmp word [es:bx + 0x16], 0x1234 ; init_magic
    jne .fail_init
    cmp word [es:bx + 0x18], 0xABCD ; arg_magic
    jne .fail_arg
    jmp .step

.chk_fail:
    push cx
    push si
    push di
    mov si, name_fail
    lea di, [bx + 10]
    mov cx, 8
    repe cmpsb
    pop di
    pop si
    pop cx
    jne .chk_umb
    mov byte [found_fail], 1
    jmp .step

.chk_umb:
    push cx
    push si
    push di
    mov si, name_umb
    lea di, [bx + 10]
    mov cx, 8
    repe cmpsb
    pop di
    pop si
    pop cx
    jne .step
    mov ax, es
    cmp ax, 0xD000
    jb .fail_umb
    cmp ax, 0xD800
    jae .fail_umb
    mov byte [found_umb], 1

.step:
    les bx, [es:bx]
    loop .walk

.done_walk:
    cmp byte [found_test], 1
    jne .fail_missing
    cmp byte [found_fail], 0
    jne .fail_unload
    cmp byte [found_umb], 1
    jne .fail_umb

    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

.fail_missing:
    mov dx, msg_miss
    jmp .pfail
.fail_init:
    mov dx, msg_init
    jmp .pfail
.fail_arg:
    mov dx, msg_arg
    jmp .pfail
.fail_unload:
    mov dx, msg_unload
    jmp .pfail
.fail_umb:
    mov dx, msg_umb
.pfail:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

name_test:  db "TESTDEV "
name_fail:  db "FAILDEV "
name_umb:   db "UMBDEV  "
found_test: db 0
found_fail: db 0
found_umb:  db 0
msg_ok:     db "DEV-ALL-OK", 0x0D, 0x0A, "$"
msg_miss:   db "DEV-FAIL-MISS", 0x0D, 0x0A, "$"
msg_init:   db "DEV-FAIL-INIT", 0x0D, 0x0A, "$"
msg_arg:    db "DEV-FAIL-ARG", 0x0D, 0x0A, "$"
msg_unload: db "DEV-FAIL-UNLOAD", 0x0D, 0x0A, "$"
msg_umb:    db "DEV-FAIL-UMB", 0x0D, 0x0A, "$"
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
        (tdir / "testdev.asm").write_text(TESTDEV_ASM, encoding="utf-8")
        (tdir / "umbdev.asm").write_text(TESTDEV_ASM.replace("TESTDEV ", "UMBDEV  "), encoding="utf-8")
        (tdir / "faildev.asm").write_text(FAILDEV_ASM, encoding="utf-8")
        (tdir / "devchk.asm").write_text(DEVCHK_ASM, encoding="utf-8")
        run_nasm(tdir / "testdev.asm", tdir / "TESTDEV.SYS")
        run_nasm(tdir / "umbdev.asm", tdir / "UMBDEV.SYS")
        run_nasm(tdir / "faildev.asm", tdir / "FAILDEV.SYS")
        run_nasm(tdir / "devchk.asm", tdir / "DEVCHK.COM")

        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
        root = bytearray(data[root_off : root_off + 6 * bps])

        cfg = b"DEVICE=TESTDEV.SYS /OK\r\nDEVICEHIGH=UMBDEV.SYS /OK\r\nDEVICEHIGH=FAILDEV.SYS\r\n"
        c = add_root_file(data, fat, root, b"CONFIG  SYS", cfg)
        c = add_root_file(data, fat, root, b"TESTDEV SYS", (tdir / "TESTDEV.SYS").read_bytes(), c + 1)
        c = add_root_file(data, fat, root, b"UMBDEV  SYS", (tdir / "UMBDEV.SYS").read_bytes(), c + 1)
        c = add_root_file(data, fat, root, b"FAILDEV SYS", (tdir / "FAILDEV.SYS").read_bytes(), c + 1)
        add_root_file(data, fat, root, b"DEVCHK  COM", (tdir / "DEVCHK.COM").read_bytes(), c + 1)

        data[fat1_off : fat1_off + len(fat)] = fat
        data[fat2_off : fat2_off + len(fat)] = fat
        data[root_off : root_off + len(root)] = root
        img_path = tdir / "dev-test.img"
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

        send_cmd(m, bios_harness, "DEVCHK")
        text, _, ok = run_until(m, bios_harness, lambda t: "DEV-" in t, 10_000_000)
        assert ok and "DEV-ALL-OK" in text, f"DEVCHK failed:\n{text}"

    print("PASS: CONFIG.SYS DEVICE= / DEVICEHIGH= driver loading verified!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
