#!/usr/bin/env python3
"""SPEC-0006 ANSI CSI CUP (ESC[r;cH) + DSR (ESC[6n -> ESC[rr;ccR) test."""

import argparse
import os
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)
PROMPT = "A:\\>"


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


def build_dsrtest_com() -> bytes:
    """Build DSRTEST.COM:
    1) Sends ESC[>5l ESC[32;1H ESC[6n (FD startup probe) via AH=09h,
       reads via AH=07h until 'R', checks == "\x1b[25;01R".
    2) Sends ESC[5;10H ESC[6n via AH=09h,
       reads via AH=07h until 'R', checks == "\x1b[05;10R".
    3) Prints "DSR-OK\r\n" on pass or "DSR-NG\r\n" on mismatch, then exits.
    """
    # Assemble small .COM at ORG 0x0100
    # Helpers:
    #   read_dsr (DI=buf): loop { mov ah,7; int 21h; stosb; cmp al,'R'; jne loop }; ret
    #   cmp_str  (SI=got, DI=exp, CX=len): repe cmpsb; ret
    code = bytearray()

    def emit(b: bytes) -> int:
        pos = 0x0100 + len(code)
        code.extend(b)
        return pos

    # Placeholder jumps/addresses patched after data layout
    # 0x0100:
    # mov dx, msg1; mov ah, 9; int 21h
    emit(b"\xBA\x00\x00")
    off_msg1_imm = len(code) - 2
    emit(b"\xB4\x09\xCD\x21")
    # mov di, buf1; call read_dsr
    emit(b"\xBF\x00\x00")
    off_buf1_a = len(code) - 2
    emit(b"\xE8\x00\x00")
    off_call_read1 = len(code) - 2
    # mov si, buf1; mov di, exp1; mov cx, 8; repe cmpsb; jne fail
    emit(b"\xBE\x00\x00")
    off_buf1_b = len(code) - 2
    emit(b"\xBF\x00\x00")
    off_exp1_imm = len(code) - 2
    emit(b"\xB9\x08\x00\xF3\xA6")
    emit(b"\x75\x00")
    off_jne_fail1 = len(code) - 1

    # Test 2: ESC[5;10H ESC[6n -> ESC[05;10R
    emit(b"\xBA\x00\x00")
    off_msg2_imm = len(code) - 2
    emit(b"\xB4\x09\xCD\x21")
    emit(b"\xBF\x00\x00")
    off_buf2_a = len(code) - 2
    emit(b"\xE8\x00\x00")
    off_call_read2 = len(code) - 2
    emit(b"\xBE\x00\x00")
    off_buf2_b = len(code) - 2
    emit(b"\xBF\x00\x00")
    off_exp2_imm = len(code) - 2
    emit(b"\xB9\x08\x00\xF3\xA6")
    emit(b"\x75\x00")
    off_jne_fail2 = len(code) - 1

    # Pass: mov dx, msg_ok; jmp print_exit
    emit(b"\xBA\x00\x00")
    off_ok_imm = len(code) - 2
    emit(b"\xEB\x03")

    # Fail:
    fail_addr = 0x0100 + len(code)
    emit(b"\xBA\x00\x00")
    off_ng_imm = len(code) - 2

    # print_exit:
    emit(b"\xB4\x09\xCD\x21\xB8\x00\x4C\xCD\x21")

    # read_dsr:
    read_dsr_addr = 0x0100 + len(code)
    # mov ah, 7; int 21h; stosb; cmp al, 'R'; jne -9; ret
    emit(b"\xB4\x07\xCD\x21\xAA\x3C\x52\x75\xF7\xC3")

    # Data
    msg1_addr = emit(b"\x1b[>5l\x1b[32;1H\x1b[6n$")
    msg2_addr = emit(b"\x1b[5;10H\x1b[6n$")
    exp1_addr = emit(b"\x1b[25;01R")
    exp2_addr = emit(b"\x1b[05;10R")
    ok_addr = emit(b"\x1b[10;1HDSR-OK\r\n$")
    ng_addr = emit(b"\x1b[10;1HDSR-NG\r\n$")
    buf1_addr = emit(b"\x00" * 16)
    buf2_addr = emit(b"\x00" * 16)

    # Patch addresses
    struct.pack_into("<H", code, off_msg1_imm, msg1_addr)
    struct.pack_into("<H", code, off_buf1_a, buf1_addr)
    struct.pack_into("<H", code, off_buf1_b, buf1_addr)
    struct.pack_into("<H", code, off_exp1_imm, exp1_addr)
    struct.pack_into("<H", code, off_msg2_imm, msg2_addr)
    struct.pack_into("<H", code, off_buf2_a, buf2_addr)
    struct.pack_into("<H", code, off_buf2_b, buf2_addr)
    struct.pack_into("<H", code, off_exp2_imm, exp2_addr)
    struct.pack_into("<H", code, off_ok_imm, ok_addr)
    struct.pack_into("<H", code, off_ng_imm, ng_addr)

    rel1 = read_dsr_addr - (0x0100 + off_call_read1 + 2)
    rel2 = read_dsr_addr - (0x0100 + off_call_read2 + 2)
    struct.pack_into("<h", code, off_call_read1, rel1)
    struct.pack_into("<h", code, off_call_read2, rel2)
    code[off_jne_fail1] = (fail_addr - (0x0100 + off_jne_fail1 + 1)) & 0xFF
    code[off_jne_fail2] = (fail_addr - (0x0100 + off_jne_fail2 + 1)) & 0xFF
    return bytes(code)


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    com = build_dsrtest_com()
    c_com = find_free_cluster(fat)
    set_fat12(fat, c_com, 0x0FFF)
    off = data_off + (c_com - 2) * bps
    data[off : off + len(com)] = com
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"DSRTEST COM"
    ent[11] = 0x20
    struct.pack_into("<H", ent, 26, c_com)
    struct.pack_into("<I", ent, 28, len(com))
    root[slot * 32 : (slot + 1) * 32] = ent

    data[fat1_off : fat1_off + len(fat)] = fat
    data[fat2_off : fat2_off + len(fat)] = fat
    data[root_off : root_off + len(root)] = root
    out_img.write_bytes(data)


def screen_text(machine):
    if hasattr(machine, "screen_text"):
        return machine.screen_text()
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(
        chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
        for i in range(2000)
    )


def run_slice(machine, bios_harness, budget):
    cs = machine.uc.reg_read(bios_harness.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bios_harness.UC_X86_REG_IP)
    if machine.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    machine.run(cs, ip, budget=budget)


def run_until(machine, bios_harness, done, limit, slice_budget=500_000):
    total = 0
    while total < limit:
        text = screen_text(machine)
        if done(text):
            return text, total, True
        run_slice(machine, bios_harness, slice_budget)
        total += slice_budget
    return screen_text(machine), total, False


def type_command(machine, bios_harness, command):
    for ch in command + "\r":
        for make in bios_harness._key_bytes(ch):
            machine.kbd_rx += bytes([make])
            machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, bios_harness, 100_000)
        run_slice(machine, bios_harness, 250_000)


def main():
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

    with tempfile.TemporaryDirectory() as tmp:
        fx = Path(tmp) / "m26dos-dsr.img"
        build_fixture(Path(args.image), fx)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(fx))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=15, gdc_vsync=True, gdc_vsync_period=200
        )

        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        text, _, ok = run_until(
            machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
        )
        if not ok:
            print("FAIL: prompt not reached")
            return 1

        type_command(machine, bios_harness, "DSRTEST")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: ("DSR-OK" in t or "DSR-NG" in t) and t.count(PROMPT) >= 2,
            limit=8_000_000,
        )
        if not ok or "DSR-OK" not in text:
            print("FAIL: DSRTEST did not print DSR-OK and return to prompt")
            for r in range(15):
                l = text[r * 80 : (r + 1) * 80].rstrip()
                if l:
                    print(f"  [{r:02d}] {l}")
            return 1

        # Verify PC-98 DOS console work area (SPEC-0006 §4)
        wa_0712 = machine.uc.mem_read(0x0712, 1)[0]
        wa_0714 = machine.uc.mem_read(0x0714, 1)[0]
        wa_071D = machine.uc.mem_read(0x071D, 1)[0]
        if (wa_0712, wa_0714, wa_071D) != (24, 0xE1, 0xE1):
            print(
                f"FAIL: CON work area mismatch: "
                f"0712={wa_0712:#x} 0714={wa_0714:#x} 071D={wa_071D:#x} "
                f"(expected 0x18, 0xe1, 0xe1)"
            )
            return 1

        print("PASS: ANSI CSI CUP (ESC[32;1H / ESC[5;10H) + DSR (ESC[6n -> ESC[rr;ccR) + CON work area (0712/0714/071D)")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
