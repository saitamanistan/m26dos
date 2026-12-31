#!/usr/bin/env python3
"""Regression & perf test for INT 21h AH=42h (LSEEK) on FAT16 HDD.

Creates a ~140KB file (> 256 clusters of 512B) on a temp copy of m26dos-hdd.hdi,
then performs 40 rounds of:
  1) 4201h CX=0 DX=0 (tell)
  2) 4202h CX=0 DX=0 (seek EOF)
  3) 4200h cur (restore pos)
  4) 3Fh 512B read + byte verification
Verifies correctness and asserts INT 1Bh sector reads stay bounded (no O(N^2) FAT rescan).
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
DEFAULT_HDI = ROOT / "build" / "m26dos-hdd.hdi"
DEFAULT_DISK_TOOL = Path(
    os.environ.get("PC98_DISK_DIR", ROOT.parent / "pc98-disk")
) / "pc98-disk"
PROMPT = "A:\\>"

ASM_SRC = r"""
bits 16
org 0x0100

start:
    mov ax, 0x3D00
    mov dx, fname
    int 0x21
    jc fail
    mov [hdl], ax

    mov word [iter], 0
loop_it:
    cmp word [iter], 40
    jae ok_done

    ; 1) tell: AX=4201h CX=0 DX=0
    mov bx, [hdl]
    mov ax, 0x4201
    xor cx, cx
    xor dx, dx
    int 0x21
    jc fail
    mov [cur_lo], ax
    mov [cur_hi], dx

    ; 2) EOF: AX=4202h CX=0 DX=0 -> expect 0x00023000 (143360 = 280 * 512)
    mov bx, [hdl]
    mov ax, 0x4202
    xor cx, cx
    xor dx, dx
    int 0x21
    jc fail
    cmp ax, 0x3000
    jne fail
    cmp dx, 0x0002
    jne fail

    ; 3) restore: AX=4200h cur_hi:cur_lo
    mov bx, [hdl]
    mov ax, 0x4200
    mov cx, [cur_hi]
    mov dx, [cur_lo]
    int 0x21
    jc fail
    cmp ax, [cur_lo]
    jne fail
    cmp dx, [cur_hi]
    jne fail

    ; 4) read 512B and check pattern byte = (iter & 0x1F) + 'A'
    mov bx, [hdl]
    mov ah, 0x3F
    mov cx, 512
    mov dx, buf
    int 0x21
    jc fail
    cmp ax, 512
    jne fail
    mov ax, [iter]
    and al, 0x1F
    add al, 'A'
    cmp byte [buf], al
    jne fail
    cmp byte [buf + 511], al
    jne fail

    inc word [iter]
    jmp loop_it

ok_done:
    mov bx, [hdl]
    mov ah, 0x3E
    int 0x21
    mov dx, msg_ok
    jmp print_exit
fail:
    mov dx, msg_fail
print_exit:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

fname:    db "LSEEKBIG.DAT", 0
msg_ok:   db "LSEEK-PERF-OK$", 0
msg_fail: db "LSEEK-PERF-FAIL$", 0
hdl:      dw 0
iter:     dw 0
cur_lo:   dw 0
cur_hi:   dw 0
buf:      times 512 db 0
"""


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
        subprocess.run(cmd, check=True)
    elif shutil.which("wsl"):
        cmd = ["wsl", "nasm", "-f", "bin", src.name, "-o", dst.name]
        subprocess.run(cmd, cwd=str(src.parent), check=True)
    else:
        raise RuntimeError("nasm not found")


def screen_text(machine) -> str:
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    rows = []
    for r in range(25):
        rows.append(
            "".join(
                chr(raw[(r * 80 + c) * 2]) if 0x20 <= raw[(r * 80 + c) * 2] < 0x7F else " "
                for c in range(80)
            ).rstrip()
        )
    return "\n".join(rows)


def run_slice(machine, bios_harness, budget: int = 500_000) -> None:
    cs = machine.uc.reg_read(bios_harness.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bios_harness.UC_X86_REG_IP)
    if machine.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    machine.run(cs, ip, budget=budget)


def run_until(machine, bios_harness, done, limit: int = 60_000_000, slice_budget: int = 500_000):
    total = 0
    while total < limit:
        t = screen_text(machine)
        if done(t):
            return t, total, True
        run_slice(machine, bios_harness, slice_budget)
        total += slice_budget
    return screen_text(machine), total, False


def send_text(machine, bios_harness, s: str) -> None:
    for ch in s:
        for b in bios_harness._key_bytes(ch):
            machine.kbd_rx += bytes([b])
            machine._intr_hook(machine.uc, 0x09, None)
            if b < 0x70:
                machine.kbd_rx += bytes([b | 0x80])
                machine._intr_hook(machine.uc, 0x09, None)
        run_slice(machine, bios_harness, 200_000)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bios-dir", default=str(DEFAULT_BIOS_DIR))
    ap.add_argument("--hdi", default=str(DEFAULT_HDI))
    ap.add_argument("--max-int1b", type=int, default=60)
    args = ap.parse_args()

    hdi_src = Path(args.hdi)
    if not hdi_src.exists():
        print(f"SKIP: {hdi_src} not found")
        return 0

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402
    from unicorn import UC_HOOK_INTR  # noqa: E402

    ide_rom_path = banks_dir / "pc98ide.bin"
    if not ide_rom_path.exists():
        ide_rom_path = bios_dir / "dist" / "roms" / "pc98ide.bin"
    ide_rom = ide_rom_path.read_bytes() if ide_rom_path.exists() else None

    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        hdi_tmp = td_path / "test.hdi"
        shutil.copy2(hdi_src, hdi_tmp)

        asm_p = td_path / "lseekp.asm"
        com_p = td_path / "LSEEKP.COM"
        asm_p.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm_p, com_p)

        big_p = td_path / "LSEEKBIG.DAT"
        chunks = [bytes([(i & 0x1F) + ord("A")]) * 512 for i in range(280)]
        big_p.write_bytes(b"".join(chunks))

        subprocess.run(
            [sys.executable, str(DEFAULT_DISK_TOOL), "put", str(hdi_tmp), str(com_p), "/LSEEKP.COM"],
            check=True, stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            [sys.executable, str(DEFAULT_DISK_TOOL), "put", str(hdi_tmp), str(big_p), "/LSEEKBIG.DAT"],
            check=True, stdout=subprocess.DEVNULL,
        )

        hdi_raw = hdi_tmp.read_bytes()
        hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
        hdd_payload = bytearray(hdi_raw[hdr_size:])

    banks = bios_harness.load_banks(str(banks_dir))
    m = bios_harness.Machine(
        banks, media=None, ide_present=True, ide_rom=ide_rom,
        ext_mib=15, gdc_vsync=True, gdc_vsync_period=200,
    )

    class _HdiSectors(dict):
        def __init__(self, buf: bytearray, sec: int = 512):
            super().__init__()
            self._buf = buf
            self._sec = sec
        def __contains__(self, key):
            off = int(key) * self._sec
            return 0 <= off and off + self._sec <= len(self._buf)
        def get(self, key, default=None):
            if super().__contains__(key):
                return super().get(key)
            off = int(key) * self._sec
            if 0 <= off and off + self._sec <= len(self._buf):
                return bytes(self._buf[off : off + self._sec])
            return default
        def __getitem__(self, key):
            val = self.get(key)
            if val is None:
                raise KeyError(key)
            return val

    m.ide.words[1] = cyls
    m.ide.words[3] = heads
    m.ide.words[6] = spt
    m.ide.sector_size = sec_sz
    m.ide.sectors = _HdiSectors(hdd_payload, sec_sz)

    m.run(0xFFFF, 0x0000, budget=2_000_000)
    _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 60_000_000, 2_000_000)
    assert ok, "boot prompt not reached"

    int1b_count = [0]
    def on_intr(uc, intno, user_data):
        if intno == 0x1B:
            int1b_count[0] += 1
    m.uc.hook_add(UC_HOOK_INTR, on_intr)

    send_text(m, bios_harness, "lseekp\r")
    text, _, ok = run_until(
        m, bios_harness,
        lambda t: ("LSEEK-PERF-OK" in t or "LSEEK-PERF-FAIL" in t),
        60_000_000, 1_000_000,
    )
    assert ok, f"LSEEKP did not finish:\n{text}"
    assert "LSEEK-PERF-OK" in text, f"LSEEKP failed:\n{text}"
    print(f"INFO: INT 1Bh calls during 40x filelength+read = {int1b_count[0]} (max={args.max_int1b})")
    assert int1b_count[0] <= args.max_int1b, (
        f"FAIL: too many INT 1Bh calls ({int1b_count[0]} > {args.max_int1b}) - LSEEK FAT rescan?"
    )
    print(f"PASS: LSEEK fast-path test passed ({int1b_count[0]} INT 1Bh calls)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
