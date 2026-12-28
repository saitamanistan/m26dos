#!/usr/bin/env python3
"""SPEC-0012 regression test: per-DTA FindFirst/FindNext (AH=4Eh/4Fh) state.

Reproduces Turbo C++ INSTALL.EXE -> UNZIP.EXE bug:
  1) Set DTA to DTA_A, call FindFirst("*.ZIP") -> finds ALPHA.ZIP.
  2) Switch DTA to DTA_B, call FindFirst("*.TXT") -> finds ONE.TXT
     (previously clobbered global kernel ff_* state!).
  3) Switch DTA back to DTA_A, call FindNext -> MUST find BETA.ZIP,
     then FindNext -> GAMMA.ZIP, then FindNext -> CF=1 AX=0012h.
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

ASM_SRC = r"""bits 16
cpu 8086
org 0x0100

start:
    ; 1) DTA_A: FindFirst("*.ZIP") -> ALPHA.ZIP
    mov ah, 0x1A
    mov dx, dta_a
    int 0x21

    mov ah, 0x4E
    mov cx, 0x0020
    mov dx, pat_zip
    int 0x21
    jc .fail_1
    cmp word [dta_a + 0x1E], 'AL'
    jne .fail_1

    ; 2) DTA_B: FindFirst("*.TXT") -> ONE.TXT (nested search!)
    mov ah, 0x1A
    mov dx, dta_b
    int 0x21

    mov ah, 0x4E
    mov cx, 0x0020
    mov dx, pat_txt
    int 0x21
    jc .fail_2
    cmp word [dta_b + 0x1E], 'ON'
    jne .fail_2

    ; 3) Switch back to DTA_A: FindNext MUST yield BETA.ZIP, then GAMMA.ZIP
    mov ah, 0x1A
    mov dx, dta_a
    int 0x21

    mov ah, 0x4F
    int 0x21
    jc .fail_3
    cmp word [dta_a + 0x1E], 'BE'
    jne .fail_3

    mov ah, 0x4F
    int 0x21
    jc .fail_4
    cmp word [dta_a + 0x1E], 'GA'
    jne .fail_4

    mov ah, 0x4F
    int 0x21
    jnc .fail_5
    cmp ax, 0x0012
    jne .fail_5

    mov ah, 0x09
    mov dx, msg_ok
    int 0x21
    mov ax, 0x4C00
    int 0x21

.fail_1:
    mov dx, f1
    jmp .die
.fail_2:
    mov dx, f2
    jmp .die
.fail_3:
    mov dx, f3
    jmp .die
.fail_4:
    mov dx, f4
    jmp .die
.fail_5:
    mov dx, f5
.die:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

pat_zip: db "*.ZIP", 0
pat_txt: db "*.TXT", 0
msg_ok:  db "FINDNEST:PASS", 13, 10, "$"
f1:      db "FINDNEST:FAIL_1", 13, 10, "$"
f2:      db "FINDNEST:FAIL_2", 13, 10, "$"
f3:      db "FINDNEST:FAIL_3", 13, 10, "$"
f4:      db "FINDNEST:FAIL_4", 13, 10, "$"
f5:      db "FINDNEST:FAIL_5", 13, 10, "$"
dta_a:   times 48 db 0
dta_b:   times 48 db 0
"""


def run_nasm(src: Path, dst: Path) -> None:
    if os.name == "nt":
        def wsl_path(p: Path) -> str:
            s = str(p.resolve())
            return f"/mnt/{s[0].lower()}{s[2:].replace(os.sep, '/')}"
        cmd = ["wsl", "nasm", "-f", "bin", wsl_path(src), "-o", wsl_path(dst)]
    else:
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
    subprocess.run(cmd, check=True)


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
    raw = bytes(machine.uc.mem_read(0xA0000, 80 * 25 * 2))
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
        asm = tmp_path / "findnest.asm"
        com = tmp_path / "FINDNEST.COM"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, com)

        fx = tmp_path / "test.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        inject_file(data, fat, root, b"FINDNESTCOM", com.read_bytes())
        inject_file(data, fat, root, b"ALPHA   ZIP", b"A")
        inject_file(data, fat, root, b"ONE     TXT", b"1")
        inject_file(data, fat, root, b"BETA    ZIP", b"B")
        inject_file(data, fat, root, b"GAMMA   ZIP", b"G")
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

        _, _, ok = run_until(machine, bios_harness, lambda t: PROMPT in t, 15_000_000)
        if not ok:
            print("FAIL: did not reach prompt")
            return 1

        send_text(machine, bios_harness, "findnest\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "FINDNEST:" in t, 20_000_000)
        if not ok:
            print("FAIL: FINDNEST did not print result")
            return 1
        if "FINDNEST:PASS" in text:
            print("PASS: FINDNEST:PASS")
            return 0
        for line in [text[i : i + 80].rstrip() for i in range(0, 2000, 80)]:
            if "FINDNEST:" in line:
                print(f"FAIL: {line}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
