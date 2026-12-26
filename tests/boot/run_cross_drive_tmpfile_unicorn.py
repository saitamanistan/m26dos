#!/usr/bin/env python3
"""SPEC-0019 / SPEC-0026 cross-drive tmpfile & file I/O test (HDD A: + FDD B:).

Reproduces the real-world scenario of booting from IDE HDD (A:) and running a
program from mounted 2HD FDD (B:) that creates, writes, seeks, reads back,
closes, and deletes temporary files on both B: and A:.

Asserts:
  1) Switch default drive to B: (0Eh DL=1) -> 19h == 1
  2) AH=5Ah on "B:\\" succeeds, writes, seeks back, reads exact payload, closes
  3) While cur_drive == 1 (B:), AH=5Ah on "A:\\" succeeds, writes, seeks back,
     reads exact payload, closes (requires per-handle drive tracking in ftab)
  4) While cur_drive == 1 (B:), AH=3Dh opens existing file on "A:\\" and reads
     A:'s content (not B:'s)
  5) Current drive (19h) stays 1 (B:) throughout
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
PROMPT_A = "A:\\>"
PROMPT_B = "B:\\>"

ASM_SRC = r"""
bits 16
org 0x0100

start:
    ; Verify we are running with cur_drive == 1 (B:)
    mov ah, 0x19
    int 0x21
    cmp al, 1
    jne fail_drv0

    ; 1) Create temp file on B:\ via 5Ah, write, seek 0, read back, close
    mov ah, 0x5A
    xor cx, cx
    mov dx, buf_b_root
    int 0x21
    jc fail_1
    mov [hdl_b], ax
    cmp byte [buf_b_root + 3], '\'
    je fail_1

    mov bx, [hdl_b]
    mov ah, 0x40
    mov cx, 8
    mov dx, payload_b
    int 0x21
    jc fail_1
    cmp ax, 8
    jne fail_1

    mov bx, [hdl_b]
    mov ax, 0x4200
    xor cx, cx
    xor dx, dx
    int 0x21
    jc fail_1

    mov bx, [hdl_b]
    mov ah, 0x3F
    mov cx, 8
    mov dx, rdbuf
    int 0x21
    jc fail_1
    cmp ax, 8
    jne fail_1
    mov si, payload_b
    mov di, rdbuf
    mov cx, 8
    repe cmpsb
    jne fail_1

    mov bx, [hdl_b]
    mov ah, 0x3E
    int 0x21
    jc fail_1

    ; 2) While cur_drive == 1 (B:), create temp file on A:\ via 5Ah, write, seek 0, read back, close
    mov ah, 0x5A
    xor cx, cx
    mov dx, buf_a_root
    int 0x21
    jc fail_2
    mov [hdl_a], ax
    cmp byte [buf_a_root + 3], '\'
    je fail_2

    mov bx, [hdl_a]
    mov ah, 0x40
    mov cx, 8
    mov dx, payload_a
    int 0x21
    jc fail_2
    cmp ax, 8
    jne fail_2

    mov bx, [hdl_a]
    mov ax, 0x4200
    xor cx, cx
    xor dx, dx
    int 0x21
    jc fail_2

    mov bx, [hdl_a]
    mov ah, 0x3F
    mov cx, 8
    mov dx, rdbuf
    int 0x21
    jc fail_2
    cmp ax, 8
    jne fail_2
    mov si, payload_a
    mov di, rdbuf
    mov cx, 8
    repe cmpsb
    jne fail_2

    mov bx, [hdl_a]
    mov ah, 0x3E
    int 0x21
    jc fail_2

    ; 3) Reopen A:\ temp file via 3Dh while cur_drive == 1 (B:) and read it back
    mov ax, 0x3D00
    mov dx, buf_a_root
    int 0x21
    jc fail_3
    mov bx, ax
    mov ah, 0x3F
    mov cx, 8
    mov dx, rdbuf
    int 0x21
    jc fail_3
    cmp ax, 8
    jne fail_3
    mov ah, 0x3E
    int 0x21
    jc fail_3
    mov si, payload_a
    mov di, rdbuf
    mov cx, 8
    repe cmpsb
    jne fail_3

    ; 4) Delete temp files
    mov ah, 0x41
    mov dx, buf_b_root
    int 0x21
    mov ah, 0x41
    mov dx, buf_a_root
    int 0x21

    ; 5) Default drive must remain 1 (B:)
    mov ah, 0x19
    int 0x21
    cmp al, 1
    jne fail_drv1

    mov dx, msg_ok
    jmp done

fail_drv0: mov dx, msg_fd0
    jmp done
fail_1:    mov dx, msg_f1
    jmp done
fail_2:    mov dx, msg_f2
    jmp done
fail_3:    mov dx, msg_f3
    jmp done
fail_drv1: mov dx, msg_fd1

done:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

buf_b_root: db "B:\", 0
            times 20 db 0
buf_a_root: db "A:\", 0
            times 20 db 0
payload_b:  db "FDD_B_OK"
payload_a:  db "HDD_A_OK"
rdbuf:      times 8 db 0
hdl_b:      dw 0
hdl_a:      dw 0
msg_ok:     db "XTMP:PASS", 0x0D, 0x0A, "$"
msg_fd0:    db "XTMP:FAIL_DRV0", 0x0D, 0x0A, "$"
msg_f1:     db "XTMP:FAIL_B_5A", 0x0D, 0x0A, "$"
msg_f2:     db "XTMP:FAIL_A_5A", 0x0D, 0x0A, "$"
msg_f3:     db "XTMP:FAIL_A_3D", 0x0D, 0x0A, "$"
msg_fd1:    db "XTMP:FAIL_DRV1", 0x0D, 0x0A, "$"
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


def make_b_disk(base_fd: Path, out_fd: Path, name11: bytes, content: bytes) -> None:
    data = bytearray(base_fd.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(2 * bps)
    fat[0:3] = b"\xFE\xFF\xFF"
    root = bytearray(6 * bps)
    c = find_free_cluster(fat)
    set_fat12(fat, c, 0x0FFF)
    data[data_off + (c - 2) * bps : data_off + (c - 2) * bps + len(content)] = content
    ent = bytearray(32)
    ent[0:11] = name11
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c)
    struct.pack_into("<I", ent, 28, len(content))
    root[0:32] = ent
    data[fat1_off : fat1_off + len(fat)] = fat
    data[fat2_off : fat2_off + len(fat)] = fat
    data[root_off : root_off + len(root)] = root
    out_fd.write_bytes(data)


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

    def __setitem__(self, key, val):
        off = int(key) * self._sec
        if 0 <= off and off + len(val) <= len(self._buf):
            self._buf[off : off + len(val)] = val
        else:
            super().__setitem__(key, val)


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


def run_until(machine, bios_harness, done, limit: int = 20_000_000, slice_budget: int = 500_000):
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
    ap.add_argument("--hdi", default=str(ROOT / "build" / "m26dos-hdd.hdi"))
    ap.add_argument("--fd-base", default=str(ROOT / "build" / "m26dos-boot.img"))
    args = ap.parse_args()

    hdi_path = Path(args.hdi)
    fd_base = Path(args.fd_base)
    if not hdi_path.exists() or not fd_base.exists():
        print(f"SKIP: missing {hdi_path} or {fd_base}")
        return 0

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    ide_rom_path = banks_dir / "pc98ide.bin"
    if not ide_rom_path.exists():
        ide_rom_path = banks_dir / "IDE.ROM"
    ide_rom = ide_rom_path.read_bytes() if ide_rom_path.exists() else None

    work_dir = ROOT / "build" / "tests"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        tmp_path = Path(tmp)
        asm_path = tmp_path / "xtmp.asm"
        com_path = tmp_path / "XTMP.COM"
        fd_b_path = tmp_path / "b_disk.img"
        asm_path.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm_path, com_path)
        make_b_disk(fd_base, fd_b_path, b"XTMP    COM", com_path.read_bytes())

        hdi_raw = hdi_path.read_bytes()
        hdr_size, _, sec_sz, spt, heads, cyls = struct.unpack_from("<IIIIII", hdi_raw, 8)
        payload = bytearray(hdi_raw[hdr_size:])

        banks = bios_harness.load_banks(str(banks_dir))
        m = bios_harness.Machine(
            banks,
            media=None,
            ide_present=True,
            ide_rom=ide_rom,
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.ide.words[1] = cyls
        m.ide.words[3] = heads
        m.ide.words[6] = spt
        m.ide.sector_size = sec_sz or 512
        m.ide.sectors = _HdiSectors(payload, sec_sz or 512)
        m.run(0xFFFF, 0x0000, budget=2_000_000)

        _, _, ok = run_until(m, bios_harness, lambda t: "m26dos" in t and PROMPT_A in t, 60_000_000, slice_budget=2_000_000)
        assert ok, "A:\\> prompt not reached"

        # Mount B: (FD0 / 0x90) after booting from HDD (A:)
        media_b = bios_harness.load_raw_fd(str(fd_b_path))
        if hasattr(m, "media_drives"):
            m.media_drives[0] = media_b
        elif hasattr(m, "fdc"):
            if hasattr(m.fdc, "media_units"):
                m.fdc.media_units[0] = media_b
            else:
                m.fdc.media = media_b
        m.media = media_b

        send_text(m, bios_harness, "b:\r")
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT_B in t, 10_000_000)
        assert ok, "B:\\> prompt not reached"

        send_text(m, bios_harness, "xtmp\r")
        text, _, ok = run_until(m, bios_harness, lambda t: "XTMP:" in t, 20_000_000)
        assert ok, f"XTMP did not print result:\n{text}"
        assert "XTMP:PASS" in text, f"XTMP failed:\n{text}"

    print("PASS: XTMP:PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
