#!/usr/bin/env python3
"""SPEC-0026 regression test for INT 21h AH=5Ah / 5Bh / 3Ch.

Checks:
  1) 5Ah with "A:\\" appends filename directly (no double backslash) and succeeds
  2) 5Ah with "A:\\SUB" inserts '\\' before filename
  3) 5Bh with "C:\\FOO.TMP" fails cleanly (CF=1, AX != 0050h)
  4) 5Bh with "B:\\FOO.TMP" when FD1 (B:) is empty fails cleanly (CF=1, AX != 0050h)
  5) 5Ah with "C:\\" fails cleanly (CF=1, no infinite loop)
  6) 3Ch with "C:\\FOO.TMP" fails cleanly (CF=1)
  7) 19h (Get Default Drive) remains 0 (A:) throughout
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
    ; 1) 5Ah with "A:\" -> CF=0, no double backslash at offset 3
    mov ah, 0x5A
    xor cx, cx
    mov dx, buf_a_root
    int 0x21
    jc fail_1
    cmp byte [buf_a_root + 3], '\'
    je fail_1
    cmp byte [buf_a_root + 3], 0
    je fail_1
    mov bx, ax
    mov ah, 0x3E
    int 0x21
    jc fail_1
    mov ah, 0x41
    mov dx, buf_a_root
    int 0x21

    ; 2) Create A:\SUB, then 5Ah with "A:\SUB" -> must insert '\' at offset 6
    mov ah, 0x39
    mov dx, buf_a_sub
    int 0x21
    jc fail_2
    mov ah, 0x5A
    xor cx, cx
    mov dx, buf_a_sub
    int 0x21
    jc fail_2
    cmp byte [buf_a_sub + 6], '\'
    jne fail_2
    cmp byte [buf_a_sub + 7], 0
    je fail_2
    mov bx, ax
    mov ah, 0x3E
    int 0x21
    mov ah, 0x41
    mov dx, buf_a_sub
    int 0x21
    mov byte [buf_a_sub + 6], 0
    mov ah, 0x3A
    mov dx, buf_a_sub
    int 0x21

    ; 3) 5Bh with "C:\FOO.TMP" -> CF=1, AX != 0050h
    mov ah, 0x5B
    xor cx, cx
    mov dx, path_c
    int 0x21
    jnc fail_3
    cmp ax, 0x0050
    je fail_3

    ; 4) 5Bh with "B:\FOO.TMP" (FD1 empty) -> CF=1, AX != 0050h
    mov ah, 0x5B
    xor cx, cx
    mov dx, path_b
    int 0x21
    jnc fail_4
    cmp ax, 0x0050
    je fail_4

    ; 5) 5Ah with "C:\" -> CF=1 (no infinite loop)
    mov ah, 0x5A
    xor cx, cx
    mov dx, buf_c_root
    int 0x21
    jnc fail_5

    ; 6) 3Ch with "C:\FOO.TMP" -> CF=1
    mov ah, 0x3C
    xor cx, cx
    mov dx, path_c
    int 0x21
    jnc fail_6

    ; 7) Open 6 temp files simultaneously (requires ftab > 4 slots)
    mov byte [buf_multi], 0
    mov cx, 6
    mov si, multi_hdls
.m_open:
    push cx
    mov byte [buf_multi], 0
    mov ah, 0x5A
    xor cx, cx
    mov dx, buf_multi
    int 0x21
    jc fail_8
    mov [si], ax
    add si, 2
    pop cx
    loop .m_open
    mov cx, 6
    mov si, multi_hdls
.m_close:
    push cx
    mov bx, [si]
    add si, 2
    mov ah, 0x3E
    int 0x21
    jc fail_8
    pop cx
    loop .m_close

    ; 8) Default drive must remain 0 (A:)
    mov ah, 0x19
    int 0x21
    test al, al
    jnz fail_7

    mov dx, msg_ok
    jmp print_exit

fail_1: mov dx, msg_f1
    jmp print_exit
fail_2: mov dx, msg_f2
    jmp print_exit
fail_3: mov dx, msg_f3
    jmp print_exit
fail_4: mov dx, msg_f4
    jmp print_exit
fail_5: mov dx, msg_f5
    jmp print_exit
fail_6: mov dx, msg_f6
    jmp print_exit
fail_7: mov dx, msg_f7
    jmp print_exit
fail_8: mov dx, msg_f8

print_exit:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

buf_a_root: db "A:\", 0
            times 20 db 0
buf_a_sub:  db "A:\SUB", 0
            times 20 db 0
buf_c_root: db "C:\", 0
            times 20 db 0
buf_multi:  times 24 db 0
multi_hdls: times 6 dw 0
path_b:     db "B:\FOO.TMP", 0
path_c:     db "C:\FOO.TMP", 0
msg_ok:     db "TMPFILE:PASS", 0x0D, 0x0A, "$"
msg_f1:     db "TMPFILE:FAIL1", 0x0D, 0x0A, "$"
msg_f2:     db "TMPFILE:FAIL2", 0x0D, 0x0A, "$"
msg_f3:     db "TMPFILE:FAIL3", 0x0D, 0x0A, "$"
msg_f4:     db "TMPFILE:FAIL4", 0x0D, 0x0A, "$"
msg_f5:     db "TMPFILE:FAIL5", 0x0D, 0x0A, "$"
msg_f6:     db "TMPFILE:FAIL6", 0x0D, 0x0A, "$"
msg_f7:     db "TMPFILE:FAIL7", 0x0D, 0x0A, "$"
msg_f8:     db "TMPFILE:FAIL8", 0x0D, 0x0A, "$"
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


def assemble_com(tmp_dir: Path) -> bytes:
    src = tmp_dir / "tmpfile.asm"
    out = tmp_dir / "TMPFILE.COM"
    src.write_text(ASM_SRC, encoding="ascii")
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(out)]
    elif shutil.which("wsl"):
        cmd = ["wsl", "nasm", "-f", "bin", src.relative_to(ROOT).as_posix(), "-o", out.relative_to(ROOT).as_posix()]
    else:
        raise RuntimeError("nasm not found")
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"nasm failed:\n{res.stderr}")
    return out.read_bytes()


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(
        chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
        for i in range(2000)
    )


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
        com = assemble_com(tmp_path)
        fx = tmp_path / "m26dos-tmpfile.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off:fat2_off])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"TMPFILE COM", com)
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

        text, _, ok = run_until(machine, bios_harness, lambda t: PROMPT in t, 15_000_000)
        if not ok:
            print("FAIL: did not reach prompt")
            return 1

        send_text(machine, bios_harness, "tmpfile\r")
        text, _, ok = run_until(
            machine, bios_harness, lambda t: "TMPFILE:" in t, 10_000_000
        )
        if not ok:
            print("FAIL: TMPFILE did not print result (possible hang/infinite loop)")
            print(text)
            return 1

        if "TMPFILE:PASS" in text:
            print("PASS: TMPFILE:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "TMPFILE:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
