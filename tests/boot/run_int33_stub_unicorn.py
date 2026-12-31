#!/usr/bin/env python3
"""SPEC-0051 / m26dos#96 test: built-in PC-98 INT 33h mouse driver.

Verifies:
  1) Default (MOUSE=ON):
     - INT 33h AX=0000h returns AX=FFFFh, BX=2
     - AX=0004h (320, 200) + AX=0001h (SHOW) draws cursor on GVRAM
     - AX=0004h (400, 250) moves cursor cleanly (old pos restored, new pos drawn)
     - AX=0002h (HIDE) cleanly restores GVRAM (zeroed)
  2) CONFIG.SYS with MOUSE=OFF:
     - INT 33h AX=0000h returns AX=0000h, BX=0
     - AX=0001h does not draw on GVRAM
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "boot"))
import run_4b01_mz_unicorn as h  # noqa: E402

DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)
PROMPT = "A:\\>"

TEST_ON_ASM = r"""bits 16
cpu 8086
org 0x0100

start:
    ; Verify IVT 33h is non-zero
    xor ax, ax
    mov es, ax
    mov ax, [es:0x33 * 4]
    or ax, [es:0x33 * 4 + 2]
    jz .fail_vec

    ; Reset: expect AX=FFFFh, BX=2
    xor ax, ax
    int 0x33
    cmp ax, 0xFFFF
    jne .fail_reset
    cmp bx, 2
    jne .fail_reset

    ; Move to (320, 200) and show cursor
    mov ax, 0x0004
    mov cx, 320
    mov dx, 200
    int 0x33
    mov ax, 0x0001
    int 0x33

    ; Verify GVRAM B-plane at (320, 200) = A800:(200*80 + 40) is non-zero
    mov ax, 0xA800
    mov es, ax
    mov al, [es:200 * 80 + 40]
    test al, al
    jz .fail_show

    ; Move cursor to (400, 250) -> old (320,200) must clear, new (400,250) non-zero
    mov ax, 0x0004
    mov cx, 400
    mov dx, 250
    int 0x33
    mov al, [es:200 * 80 + 40]
    test al, al
    jnz .fail_move_old
    mov al, [es:250 * 80 + 50]
    test al, al
    jz .fail_move_new

    ; Hide cursor -> (400, 250) must be cleared
    mov ax, 0x0002
    int 0x33
    mov al, [es:250 * 80 + 50]
    test al, al
    jnz .fail_hide

    ; Test AX=000Ch (set callback) + AX=0014h (exchange callback)
    push cs
    pop es
    mov ax, 0x000C
    mov cx, 0x001F
    mov dx, 0x1234
    int 0x33

    mov ax, 0x0014
    mov cx, 0x0003
    mov dx, 0x5678
    int 0x33
    cmp cx, 0x001F
    jne .fail_cb
    cmp dx, 0x1234
    jne .fail_cb
    mov ax, es
    mov bx, cs
    cmp ax, bx
    jne .fail_cb

    ; Test AX=0009h (custom cursor block: 16-word AND mask + 16-word XOR mask)
    push cs
    pop es
    mov ax, 0x0009
    mov bx, 0               ; hot X
    mov cx, 0               ; hot Y
    mov dx, custom_cur
    int 0x33
    mov ax, 0x0004
    mov cx, 160
    mov dx, 100
    int 0x33
    mov ax, 0x0001
    int 0x33
    mov ax, 0xA800
    mov es, ax
    mov al, [es:100 * 80 + 20]
    cmp al, 0xAA
    jne .fail_cur9
    mov ax, 0x0002
    int 0x33
    mov al, [es:100 * 80 + 20]
    test al, al
    jnz .fail_cur9

    mov dx, msg_ok
    jmp .out_ok
.fail_vec:      mov dx, f_vec
                jmp .die
.fail_reset:    mov dx, f_rst
                jmp .die
.fail_show:     mov dx, f_show
                jmp .die
.fail_move_old: mov dx, f_old
                jmp .die
.fail_move_new: mov dx, f_new
                jmp .die
.fail_hide:     mov dx, f_hide
                jmp .die
.fail_cb:       mov dx, f_cb
                jmp .die
.fail_cur9:     mov dx, f_cur9
.die:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21
.out_ok:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

custom_cur:
    times 16 dw 0xFFFF      ; screen (AND) mask
    dw 0xAA00               ; row 0 cursor (XOR) mask
    times 15 dw 0x0000

msg_ok: db "INT33ON:PASS", 13, 10, "$"
f_vec:  db "INT33ON:FAIL_VEC", 13, 10, "$"
f_rst:  db "INT33ON:FAIL_RST", 13, 10, "$"
f_show: db "INT33ON:FAIL_SHOW", 13, 10, "$"
f_old:  db "INT33ON:FAIL_OLD", 13, 10, "$"
f_new:  db "INT33ON:FAIL_NEW", 13, 10, "$"
f_hide: db "INT33ON:FAIL_HIDE", 13, 10, "$"
f_cb:   db "INT33ON:FAIL_CB", 13, 10, "$"
f_cur9: db "INT33ON:FAIL_CUR9", 13, 10, "$"
"""

TEST_OFF_ASM = r"""bits 16
cpu 8086
org 0x0100

start:
    xor ax, ax
    int 0x33
    test ax, ax
    jnz .fail_ax
    test bx, bx
    jnz .fail_ax

    mov ax, 0x0004
    mov cx, 320
    mov dx, 200
    int 0x33
    mov ax, 0x0001
    int 0x33
    mov ax, 0xA800
    mov es, ax
    mov al, [es:200 * 80 + 40]
    test al, al
    jnz .fail_draw

    mov dx, msg_ok
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21
.fail_ax:   mov dx, f_ax
            jmp .die
.fail_draw: mov dx, f_draw
.die:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

msg_ok: db "INT33OFF:PASS", 13, 10, "$"
f_ax:   db "INT33OFF:FAIL_AX", 13, 10, "$"
f_draw: db "INT33OFF:FAIL_DRAW", 13, 10, "$"
"""


def run_case(bios_harness, banks_dir: Path, img_path: Path, asm_src: str,
             com_name: bytes, cmd: str, marker: str, config_sys: bytes | None) -> int:
    work_dir = ROOT / "build" / "tests"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        tmp_path = Path(tmp)
        asm = tmp_path / "t.asm"
        com = tmp_path / "T.COM"
        asm.write_text(asm_src, encoding="ascii")
        h.run_nasm(asm, com)

        fx = tmp_path / "test.img"
        data = bytearray(img_path.read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        h.inject_file(data, fat, root, com_name, com.read_bytes())
        if config_sys is not None:
            h.inject_file(data, fat, root, b"CONFIG  SYS", config_sys)
        data[bps : 3 * bps] = fat
        data[3 * bps : 5 * bps] = fat
        data[5 * bps : 11 * bps] = root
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

        _, _, ok = h.run_until(machine, bios_harness, lambda t: PROMPT in t, 15_000_000)
        if not ok:
            print(f"FAIL ({marker}): did not reach prompt")
            return 1

        h.send_text(machine, bios_harness, cmd + "\r")
        text, _, ok = h.run_until(machine, bios_harness, lambda t: marker + ":" in t, 15_000_000)
        if not ok:
            print(f"FAIL ({marker}): did not print result")
            return 1
        if f"{marker}:PASS" in text:
            print(f"PASS: {marker}:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if f"{marker}:" in line:
                print(f"FAIL: {line}")
        return 1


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

    img_path = Path(args.image)
    rc1 = run_case(bios_harness, banks_dir, img_path, TEST_ON_ASM, b"INT33ON COM", "int33on", "INT33ON", None)
    rc2 = run_case(bios_harness, banks_dir, img_path, TEST_OFF_ASM, b"INT33OFFCOM", "int33off", "INT33OFF", b"MOUSE=OFF\r\n")
    return 1 if (rc1 or rc2) else 0


if __name__ == "__main__":
    raise SystemExit(main())
