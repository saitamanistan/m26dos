#!/usr/bin/env python3
"""SPEC-0052 / Issue #22 test: INT 21h FCB core operations.

Asserts:
  1) AH=29h parses "a:foo*.txt" -> drive=1, "FOO?????TXT", AL=01h
  2) AH=29h parses "c:bad.txt" -> AL=0FFh (invalid drive)
  3) AH=16h FCB Create "FCBTEST.DAT" -> AL=00h
  4) AH=0Fh FCB Open "FCBTEST.DAT" -> AL=00h, rec_size=128
  5) AH=23h FCB File Size -> AL=00h, rand_rec=0
  6) AH=17h FCB Rename "FCBTEST.DAT" -> "FCBREN.DAT" -> AL=00h
  7) AH=13h FCB Delete "FCBREN.DAT" -> AL=00h; reopen returns AL=0FFh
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
    push ds
    pop es

    ; 1) AH=29h parse "a:foo*.txt" -> drive=1, "FOO?????TXT", AL=01h
    mov ah, 0x29
    mov al, 0x01
    mov si, p_wild
    mov di, fcb1
    int 0x21
    cmp al, 0x01
    jne fail_1
    cmp byte [fcb1 + 0], 1
    jne fail_1
    mov si, fcb1 + 1
    mov di, exp_wild
    mov cx, 11
    repe cmpsb
    jne fail_1

    ; 2) AH=29h parse "c:bad.txt" -> AL=0xFF
    mov ah, 0x29
    mov al, 0x00
    mov si, p_bad
    mov di, fcb1
    int 0x21
    cmp al, 0xFF
    jne fail_2

    ; 3) Parse "FCBTEST.DAT" and create via AH=16h
    mov ah, 0x29
    mov al, 0x01
    mov si, p_name1
    mov di, fcb1
    int 0x21
    cmp al, 0x00
    jne fail_3
    mov ah, 0x16
    mov dx, fcb1
    int 0x21
    cmp al, 0x00
    jne fail_3
    mov ah, 0x10
    mov dx, fcb1
    int 0x21
    cmp al, 0x00
    jne fail_3

    ; 4) AH=0Fh Open -> AL=00h, rec_size=128
    mov ah, 0x0F
    mov dx, fcb1
    int 0x21
    cmp al, 0x00
    jne fail_4
    cmp word [fcb1 + 0x0E], 128
    jne fail_4

    ; 5) AH=23h File Size -> AL=00h, rand_rec=0
    mov ah, 0x23
    mov dx, fcb1
    int 0x21
    cmp al, 0x00
    jne fail_5
    cmp word [fcb1 + 0x21], 0
    jne fail_5

    ; 6) AH=17h Rename FCBTEST.DAT -> FCBREN.DAT
    mov si, exp_ren
    mov di, fcb1 + 0x11
    mov cx, 11
    rep movsb
    mov ah, 0x17
    mov dx, fcb1
    int 0x21
    cmp al, 0x00
    jne fail_6

    ; 7) AH=13h Delete FCBREN.DAT -> AL=00h; reopen must return 0xFF
    mov si, exp_ren
    mov di, fcb1 + 1
    mov cx, 11
    rep movsb
    mov ah, 0x13
    mov dx, fcb1
    int 0x21
    cmp al, 0x00
    jne fail_7

    mov ah, 0x0F
    mov dx, fcb1
    int 0x21
    cmp al, 0xFF
    jne fail_7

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
    jmp done
fail_7: mov dx, msg_f7

done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

p_wild:   db "a:foo*.txt", 0
exp_wild: db "FOO?????TXT"
p_bad:    db "c:bad.txt", 0
p_name1:  db "FCBTEST.DAT", 0
exp_ren:  db "FCBREN  DAT"
fcb1:     times 40 db 0
msg_ok:   db "FCBTEST:PASS", 0x0D, 0x0A, "$"
msg_f1:   db "FCBTEST:FAIL1", 0x0D, 0x0A, "$"
msg_f2:   db "FCBTEST:FAIL2", 0x0D, 0x0A, "$"
msg_f3:   db "FCBTEST:FAIL3", 0x0D, 0x0A, "$"
msg_f4:   db "FCBTEST:FAIL4", 0x0D, 0x0A, "$"
msg_f5:   db "FCBTEST:FAIL5", 0x0D, 0x0A, "$"
msg_f6:   db "FCBTEST:FAIL6", 0x0D, 0x0A, "$"
msg_f7:   db "FCBTEST:FAIL7", 0x0D, 0x0A, "$"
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
        asm = tmp_path / "fcbtest.asm"
        com = tmp_path / "FCBTEST.COM"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, com)

        fx = tmp_path / "m26dos-fcbtest.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off:fat2_off])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"FCBTEST COM", com.read_bytes())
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

        send_text(machine, bios_harness, "fcbtest\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "FCBTEST:" in t, 10_000_000)
        if not ok:
            print("FAIL: FCBTEST did not print result")
            return 1
        if "FCBTEST:PASS" in text:
            print("PASS: FCBTEST:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "FCBTEST:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
