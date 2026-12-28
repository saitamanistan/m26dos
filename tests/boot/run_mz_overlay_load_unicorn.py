#!/usr/bin/env python3
"""Regression test: MZ .EXE loader stops at e_cp/e_cblp (overlayed EXEs like TC.EXE)."""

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

; Minimal MZ .EXE whose resident image is 1 cluster (<= 1024B).
; The file on disk has 2 extra overlay clusters filled with 0xAA.
; The loader MUST stop after the resident cluster so 0x0090 + 0x0040 is NOT 0xAAAA.
start:
    push cs
    pop ds
    ; Resident code at image_seg = 0x0092; load_base + 1 FDD cluster = 0x00D0
    mov ax, 0x00D0
    mov es, ax
    cmp word [es:0x0000], 0xAAAA
    je fail
    mov dx, msg_ok
    jmp done
fail:
    mov dx, msg_fail
done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

msg_ok:   db "MZOVL:PASS", 0x0D, 0x0A, "$"
msg_fail: db "MZOVL:FAIL", 0x0D, 0x0A, "$"
"""


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
    elif shutil.which("wsl"):
        cmd = ["wsl", "nasm", "-f", "bin", src.relative_to(ROOT).as_posix(), "-o", dst.relative_to(ROOT).as_posix()]
    else:
        raise RuntimeError("nasm not found")
    subprocess.run(cmd, cwd=ROOT, check=True)


def build_overlayed_exe(code: bytes) -> bytes:
    hdr = bytearray(0x20)
    hdr[0:2] = b"MZ"
    resident = len(hdr) + len(code)
    assert resident <= 512, f"resident too big: {resident}"
    struct.pack_into("<H", hdr, 0x02, resident % 512)
    struct.pack_into("<H", hdr, 0x04, (resident + 511) // 512)  # e_cp = 1 page (512B)
    struct.pack_into("<H", hdr, 0x06, 0)       # e_crlc
    struct.pack_into("<H", hdr, 0x08, 2)       # e_cparhdr = 2 (0x20)
    struct.pack_into("<H", hdr, 0x0A, 0x0040)  # e_minalloc
    struct.pack_into("<H", hdr, 0x0C, 0xFFFF)  # e_maxalloc
    struct.pack_into("<H", hdr, 0x0E, 0x0040)  # e_ss
    struct.pack_into("<H", hdr, 0x10, 0x0200)  # e_sp
    struct.pack_into("<H", hdr, 0x14, 0)       # e_ip
    struct.pack_into("<H", hdr, 0x16, 0)       # e_cs
    struct.pack_into("<H", hdr, 0x18, 0x1C)    # e_lfarlc
    # Pad first cluster (1024B), then append 2 overlay clusters filled with 0xAA
    first_cl = bytes(hdr) + code + bytes(1024 - resident)
    return first_cl + bytes([0xAA]) * 2048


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
        asm = tmp_path / "mzovl.asm"
        raw = tmp_path / "mzovl.bin"
        asm.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm, raw)
        exe_bytes = build_overlayed_exe(raw.read_bytes())

        fx = tmp_path / "m26dos-mzovl.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat1_off, fat2_off, root_off = bps, 3 * bps, 5 * bps
        fat = bytearray(data[fat1_off:fat2_off])
        root = bytearray(data[root_off : root_off + 6 * bps])
        inject_file(data, fat, root, b"MZOVL   EXE", exe_bytes)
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

        send_text(machine, bios_harness, "mzovl\r")
        text, _, ok = run_until(machine, bios_harness, lambda t: "MZOVL:" in t, 10_000_000)
        if not ok:
            print("FAIL: MZOVL did not print result")
            return 1
        if "MZOVL:PASS" in text:
            print("PASS: MZOVL:PASS")
            return 0
        print("FAIL: MZOVL:FAIL")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
