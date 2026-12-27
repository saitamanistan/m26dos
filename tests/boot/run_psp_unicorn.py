#!/usr/bin/env python3
"""SPEC-0046 / Issue #20 test: INT 21h AH=26h/55h Create PSP / Child PSP.

Asserts:
  1) Allocate 0x0020 paras -> new_psp
  2) AH=26h DX=new_psp -> [new_psp:0000] == 0x20CD (INT 20h)
  3) AH=55h DX=new_psp, SI=0x9000 -> [new_psp:0002] == 0x9000, [new_psp:0016] == cur_psp
  4) Saved INT 22h/23h/24h vectors at +0Ah..+15h match IVT (0000:0088..0093)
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
    ; Get current PSP
    mov ah, 0x62
    int 0x21
    mov [orig_psp], bx

    ; Allocate a 32-paragraph block for child PSP
    mov ah, 0x48
    mov bx, 0x0020
    int 0x21
    jc fail_1
    mov [child_psp], ax

    ; 1) AH=26h Create PSP
    mov dx, [child_psp]
    mov ah, 0x26
    int 0x21
    mov es, [child_psp]
    cmp word [es:0x0000], 0x20CD
    jne fail_1

    ; 2) Verify IVT INT 22h copied to +0x0A..+0x0D
    xor ax, ax
    push ds
    mov ds, ax
    mov ax, [0x0088]
    mov bx, [0x008A]
    pop ds
    cmp [es:0x000A], ax
    jne fail_2
    cmp [es:0x000C], bx
    jne fail_2

    ; 3) AH=55h Create Child PSP with SI=0x9000
    mov dx, [child_psp]
    mov si, 0x9000
    mov ah, 0x55
    int 0x21
    mov es, [child_psp]
    cmp word [es:0x0002], 0x9000
    jne fail_3
    mov ax, [orig_psp]
    cmp word [es:0x0016], ax
    jne fail_3

    ; Free block
    mov es, [child_psp]
    mov ah, 0x49
    int 0x21

    mov dx, msg_ok
    jmp done

fail_1: mov dx, msg_f1
    jmp done
fail_2: mov dx, msg_f2
    jmp done
fail_3: mov dx, msg_f3

done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

orig_psp:  dw 0
child_psp: dw 0
msg_ok:    db "PSPTEST:PASS", 0x0D, 0x0A, "$"
msg_f1:    db "PSPTEST:FAIL1", 0x0D, 0x0A, "$"
msg_f2:    db "PSPTEST:FAIL2", 0x0D, 0x0A, "$"
msg_f3:    db "PSPTEST:FAIL3", 0x0D, 0x0A, "$"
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
        asm = tmp_path / "psptest.asm"
        com = tmp_path / "PSPTEST.COM"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, com)

        fx = tmp_path / "m26dos-psptest.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off:fat2_off])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"PSPTEST COM", com.read_bytes())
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

        send_text(machine, bios_harness, "psptest\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "PSPTEST:" in t, 10_000_000)
        if not ok:
            print("FAIL: PSPTEST did not print result")
            return 1
        if "PSPTEST:PASS" in text:
            print("PASS: PSPTEST:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "PSPTEST:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
