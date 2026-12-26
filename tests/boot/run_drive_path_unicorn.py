#!/usr/bin/env python3
"""SPEC-0019 drive-prefixed path test for INT 21h AH=4Eh / AX=714Eh.

Injects a tiny test .COM (DRVPATH.COM) into a temp copy of m26dos-boot.img and runs it
with only FD0 (A:) mounted (FD1/B: empty). Asserts:
  1) 4Eh "A:\\*.*" succeeds (CF=0)
  2) 4Eh "B:\\*.*" fails (CF=1, AX=0012h) instead of leaking A: entries
  3) 4Eh "C:\\*.*" fails (CF=1, AX=0012h)
  4) 714Eh "B:\\*.*" fails (CF=1, AX=0012h)
  5) 714Eh "c:\\*.*" fails (CF=1, AX=0012h)
  6) 19h (Get Default Drive) remains 0 (A:) throughout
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
    ; 1) 4Eh "A:\*.*" -> must succeed (CF=0)
    mov dx, pat_a
    mov cx, 0x37
    mov ah, 0x4E
    int 0x21
    jc fail_1

    ; 2) 4Eh "B:\*.*" -> must fail (CF=1, AX=0012h)
    mov dx, pat_b
    mov cx, 0x37
    mov ah, 0x4E
    int 0x21
    jnc fail_2
    cmp ax, 0x0012
    jne fail_2

    ; 3) 4Eh "C:\*.*" -> must fail (CF=1, AX=0012h)
    mov dx, pat_c
    mov cx, 0x37
    mov ah, 0x4E
    int 0x21
    jnc fail_3
    cmp ax, 0x0012
    jne fail_3

    ; 4) 714Eh "B:\*.*" -> must fail (CF=1, AX=0012h)
    push ds
    pop es
    mov di, lfn_buf
    mov dx, pat_b
    mov cx, 0x37
    xor si, si
    mov ax, 0x714E
    int 0x21
    jnc fail_4
    cmp ax, 0x0012
    jne fail_4

    ; 5) 714Eh "c:\*.*" -> must fail (CF=1, AX=0012h)
    push ds
    pop es
    mov di, lfn_buf
    mov dx, pat_c_low
    mov cx, 0x37
    xor si, si
    mov ax, 0x714E
    int 0x21
    jnc fail_5
    cmp ax, 0x0012
    jne fail_5

    ; 6) 19h must still return 0 (A:)
    mov ah, 0x19
    int 0x21
    test al, al
    jnz fail_6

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

print_exit:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

pat_a:     db "A:\*.*", 0
pat_b:     db "B:\*.*", 0
pat_c:     db "C:\*.*", 0
pat_c_low: db "c:\*.*", 0
msg_ok:    db "DRVPATH:PASS", 0x0D, 0x0A, "$"
msg_f1:    db "DRVPATH:FAIL1", 0x0D, 0x0A, "$"
msg_f2:    db "DRVPATH:FAIL2", 0x0D, 0x0A, "$"
msg_f3:    db "DRVPATH:FAIL3", 0x0D, 0x0A, "$"
msg_f4:    db "DRVPATH:FAIL4", 0x0D, 0x0A, "$"
msg_f5:    db "DRVPATH:FAIL5", 0x0D, 0x0A, "$"
msg_f6:    db "DRVPATH:FAIL6", 0x0D, 0x0A, "$"
lfn_buf:   times 320 db 0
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


def inject_com(base_img: Path, out_img: Path, name11: bytes, payload: bytes) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])
    c = find_free_cluster(fat)
    set_fat12(fat, c, 0x0FFF)
    data[data_off + (c - 2) * bps : data_off + (c - 2) * bps + len(payload)] = payload
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c)
    struct.pack_into("<I", ent, 28, len(payload))
    root[slot * 32 : (slot + 1) * 32] = ent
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
        asm_path = tmp_path / "drvpath.asm"
        com_path = tmp_path / "DRVPATH.COM"
        img_path = tmp_path / "test.img"
        asm_path.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm_path, com_path)
        inject_com(Path(args.image), img_path, b"DRVPATH COM", com_path.read_bytes())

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
        assert ok, "A:\\> prompt not reached"

        send_text(m, bios_harness, "drvpath\r")
        text, _, ok = run_until(m, bios_harness, lambda t: "DRVPATH:" in t, 10_000_000)
        assert ok, f"DRVPATH did not output result:\n{text}"
        assert "DRVPATH:PASS" in text, f"DRVPATH failed:\n{text}"

    print("PASS: drive-prefixed FindFirst (4Eh/714Eh) respected drive letter and kept cur_drive=A:")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
