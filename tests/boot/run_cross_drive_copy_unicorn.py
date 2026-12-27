#!/usr/bin/env python3
"""Cross-drive simultaneous open copy test (MC98 B:\\ -> A:\\ pattern)."""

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
PROMPT_A = "A:\\>"

ASM_SRC = r"""
bits 16
cpu 8086
org 0x0100

start:
    push cs
    pop ds
    push cs
    pop es

    ; Switch default drive to B: (like MC98 Left panel active!)
    mov ah, 0x0E
    mov dl, 1
    int 0x21

    ; 1) Open B:\SRC.BIN (read-only)
    mov ax, 0x3D00
    mov dx, path_src
    int 0x21
    jc fail_open
    mov [hdl_in], ax

    ; 2) Create A:\DST.BIN via AH=5Bh (O_CREAT|O_EXCL, like MC98!)
    mov ah, 0x5B
    xor cx, cx
    mov dx, path_dst
    int 0x21
    jc fail_create
    mov [hdl_out], ax

.copy_loop:
    mov bx, [hdl_in]
    mov ah, 0x3F
    mov cx, 512
    mov dx, buf
    int 0x21
    jc fail_read
    test ax, ax
    jz .copy_done
    mov cx, ax
    mov [chunk], ax

    mov bx, [hdl_out]
    mov ah, 0x40
    mov dx, buf
    int 0x21
    jc fail_write
    cmp ax, [chunk]
    jne fail_write
    jmp .copy_loop

.copy_done:
    mov bx, [hdl_out]
    mov ah, 0x3E
    int 0x21
    jc fail_close_out

    mov bx, [hdl_in]
    mov ah, 0x3E
    int 0x21
    jc fail_close_in

    ; 3) Reopen A:\DST.BIN and verify size == 48 and content matches
    mov ax, 0x3D00
    mov dx, path_dst
    int 0x21
    jc fail_reopen
    mov bx, ax
    mov ah, 0x3F
    mov cx, 200
    mov dx, buf
    int 0x21
    jc fail_verify
    push ax
    mov ah, 0x3E
    int 0x21
    pop ax
    cmp ax, 48
    jne fail_size_small
    mov si, buf
    mov di, expected
    mov cx, 48
    repe cmpsb
    jne fail_data

    ; 3) Also copy a multi-cluster 5000B file (B:\BIG.BIN -> A:\BIG.BIN)
    mov ax, 0x3D00
    mov dx, path_big_src
    int 0x21
    jc fail_open
    mov [hdl_in], ax
    mov ah, 0x5B
    xor cx, cx
    mov dx, path_big_dst
    int 0x21
    jc fail_create
    mov [hdl_out], ax
.big_loop:
    mov bx, [hdl_in]
    mov ah, 0x3F
    mov cx, 512
    mov dx, buf
    int 0x21
    jc fail_read
    test ax, ax
    jz .big_done
    mov cx, ax
    mov [chunk], ax
    mov bx, [hdl_out]
    mov ah, 0x40
    mov dx, buf
    int 0x21
    jc fail_write
    cmp ax, [chunk]
    jne fail_write
    jmp .big_loop
.big_done:
    mov bx, [hdl_out]
    mov ah, 0x3E
    int 0x21
    jc fail_close_out
    mov bx, [hdl_in]
    mov ah, 0x3E
    int 0x21
    jc fail_close_in

    ; Reopen A:\BIG.BIN and verify total bytes == 5000
    mov ax, 0x3D00
    mov dx, path_big_dst
    int 0x21
    jc fail_reopen
    mov [hdl_in], ax
    xor di, di
.big_ver:
    mov bx, [hdl_in]
    mov ah, 0x3F
    mov cx, 512
    mov dx, buf
    int 0x21
    jc fail_verify
    test ax, ax
    jz .big_ver_done
    add di, ax
    jmp .big_ver
.big_ver_done:
    mov bx, [hdl_in]
    mov ah, 0x3E
    int 0x21
    cmp di, 5000
    jne fail_size_big

    mov dx, msg_pass
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C00
    int 0x21

fail_open:      mov dx, msg_f1
                jmp die
fail_create:    mov dx, msg_f2
                jmp die
fail_read:      mov dx, msg_f3
                jmp die
fail_write:     mov dx, msg_f4
                jmp die
fail_close_out: mov dx, msg_f5
                jmp die
fail_close_in:  mov dx, msg_f6
                jmp die
fail_reopen:    mov dx, msg_f7
                jmp die
fail_verify:    mov dx, msg_f8
                jmp die
fail_size_small: mov dx, msg_f9
                jmp die
fail_size_big:  mov dx, msg_f9b
                jmp die
fail_data:      mov dx, msg_fa
die:
    mov ah, 0x09
    int 0x21
    mov ax, 0x4C01
    int 0x21

path_src: db "B:\SRC.BIN", 0
path_dst: db "A:\DST.BIN", 0
path_big_src: db "B:\BIG.BIN", 0
path_big_dst: db "A:\BIG.BIN", 0
expected: db "M26DOS-CROSS-DRIVE-COPY-TEST-PAYLOAD-0123456789!"
msg_pass: db "XCOPY:PASS", 0x0D, 0x0A, "$"
msg_f1:   db "XCOPY:FAIL_OPEN", 0x0D, 0x0A, "$"
msg_f2:   db "XCOPY:FAIL_CREATE", 0x0D, 0x0A, "$"
msg_f3:   db "XCOPY:FAIL_READ", 0x0D, 0x0A, "$"
msg_f4:   db "XCOPY:FAIL_WRITE", 0x0D, 0x0A, "$"
msg_f5:   db "XCOPY:FAIL_CLOSE_OUT", 0x0D, 0x0A, "$"
msg_f6:   db "XCOPY:FAIL_CLOSE_IN", 0x0D, 0x0A, "$"
msg_f7:   db "XCOPY:FAIL_REOPEN", 0x0D, 0x0A, "$"
msg_f8:   db "XCOPY:FAIL_VERIFY", 0x0D, 0x0A, "$"
msg_f9:   db "XCOPY:FAIL_SIZE_SMALL", 0x0D, 0x0A, "$"
msg_f9b:  db "XCOPY:FAIL_SIZE_BIG", 0x0D, 0x0A, "$"
msg_fa:   db "XCOPY:FAIL_DATA", 0x0D, 0x0A, "$"
hdl_in:   dw 0
hdl_out:  dw 0
chunk:    dw 0
buf:      times 512 db 0
"""

PAYLOAD = b"M26DOS-CROSS-DRIVE-COPY-TEST-PAYLOAD-0123456789!"


def set_fat12(fat: bytearray, cluster: int, val: int) -> None:
    off = cluster + (cluster >> 1)
    if cluster & 1:
        fat[off] = (fat[off] & 0x0F) | ((val << 4) & 0xF0)
        fat[off + 1] = (val >> 4) & 0xFF
    else:
        fat[off] = val & 0xFF
        fat[off + 1] = (fat[off + 1] & 0xF0) | ((val >> 8) & 0x0F)


def make_2hd_with_files(files: list[tuple[bytes, bytes]]) -> bytes:
    bps = 1024
    img = bytearray(1232 * bps)
    img[0:3] = b"\xEB\x3C\x90"
    img[3:11] = b"M26DOS  "
    struct.pack_into("<H", img, 0x0B, bps)
    img[0x0D] = 1
    struct.pack_into("<H", img, 0x0E, 1)
    img[0x10] = 2
    struct.pack_into("<H", img, 0x11, 192)
    struct.pack_into("<H", img, 0x13, 1232)
    img[0x15] = 0xFE
    struct.pack_into("<H", img, 0x16, 2)
    struct.pack_into("<H", img, 0x18, 8)
    struct.pack_into("<H", img, 0x1A, 2)

    fat = bytearray(2 * bps)
    fat[0:3] = b"\xFE\xFF\xFF"
    root_off = 5 * bps
    data_off = 11 * bps
    cl = 2
    for idx, (name11, content) in enumerate(files):
        first_cl = cl
        off = 0
        while off < len(content):
            chunk = content[off : off + bps]
            img[data_off + (cl - 2) * bps : data_off + (cl - 2) * bps + len(chunk)] = chunk
            off += bps
            if off < len(content):
                set_fat12(fat, cl, cl + 1)
                cl += 1
            else:
                set_fat12(fat, cl, 0x0FFF)
                cl += 1
        ent = bytearray(32)
        ent[0:11] = name11
        ent[11] = 0x20
        struct.pack_into("<H", ent, 26, first_cl)
        struct.pack_into("<I", ent, 28, len(content))
        img[root_off + idx * 32 : root_off + (idx + 1) * 32] = ent

    img[bps : 3 * bps] = fat
    img[3 * bps : 5 * bps] = fat
    return bytes(img)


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


def run_nasm(src: Path, dst: Path) -> None:
    src_rel = src.relative_to(ROOT).as_posix()
    dst_rel = dst.relative_to(ROOT).as_posix()
    subprocess.run(["wsl", "nasm", "-f", "bin", src_rel, "-o", dst_rel], cwd=ROOT, check=True)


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
    ap.add_argument("--hdi", default=str(ROOT / "build" / "m26dos-hdd.hdi"))
    args = ap.parse_args()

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
        asm_path = tmp_path / "xcopy.asm"
        com_path = tmp_path / "XCOPY.COM"
        b_path = tmp_path / "b.img"
        asm_path.write_text(ASM_SRC, encoding="ascii")
        run_nasm(asm_path, com_path)
        b_path.write_bytes(make_2hd_with_files([
            (b"XCOPY   COM", com_path.read_bytes()),
            (b"SRC     BIN", PAYLOAD),
            (b"BIG     BIN", bytes([(i * 37) & 0xFF for i in range(5000)])),
        ]))

        hdi_raw = Path(args.hdi).read_bytes()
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
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT_A in t, 60_000_000, slice_budget=2_000_000)
        assert ok, "A:\\> prompt not reached"

        media_b = bios_harness.load_raw_fd(str(b_path))
        if hasattr(m, "media_drives"):
            m.media_drives[0] = media_b
        elif hasattr(m, "fdc"):
            if hasattr(m.fdc, "media_units"):
                m.fdc.media_units[0] = media_b
            else:
                m.fdc.media = media_b
        m.media = media_b

        send_text(m, bios_harness, "B:\\XCOPY\r")
        text, _, ok = run_until(m, bios_harness, lambda t: "XCOPY:" in t, 20_000_000)
        assert ok, f"XCOPY did not print result:\n{text}"
        assert "XCOPY:PASS" in text, f"XCOPY failed:\n{text}"
        print("PASS: XCOPY:PASS (B:\\SRC.BIN -> A:\\DST.BIN)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
