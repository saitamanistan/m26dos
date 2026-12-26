#!/usr/bin/env python3
"""SPEC-0017 keyboard test: INT 21h 0Bh/06h/07h/01h/0Ah + shell BS/history."""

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


def build_kbdchk_com() -> bytes:
    """Tests empty/ready polls and 07h/01h/0Ah:
      [0x0200]: AH=0Bh empty (expect 0x00)
      [0x0201]: AH=06h DL=FFh empty ZF (expect 1)
      [0x0202]: AH=07h read 'q' (no echo)
      [0x0203]: AH=01h read 'E' (echoed)
      [0x0204]: AH=0Ah actual len after "AB<BS>C<CR>" (expect 2)
      [0x0205..0207]: AH=0Ah buf (expect "AC\r")
      [0x0208]: magic 0xD00D (word)
    """
    c = bytes([
        # AH=0Bh empty -> [0200]
        0xB4, 0x0B, 0xCD, 0x21,
        0xA2, 0x00, 0x02,
        # AH=06h DL=FFh empty -> ZF at [0201]
        0xB4, 0x06, 0xB2, 0xFF, 0xCD, 0x21,
        0x74, 0x07,              # jz zf_set (skip 5B mov + 2B jmp)
        0xC6, 0x06, 0x01, 0x02, 0x00,
        0xEB, 0x05,
        0xC6, 0x06, 0x01, 0x02, 0x01,
        # AH=07h -> 'q' at [0202]
        0xB4, 0x07, 0xCD, 0x21,
        0xA2, 0x02, 0x02,
        # AH=01h -> 'E' at [0203] (echoed)
        0xB4, 0x01, 0xCD, 0x21,
        0xA2, 0x03, 0x02,
        # AH=0Ah buffer at 0x0210 (max=10)
        0xC6, 0x06, 0x10, 0x02, 10,
        0xB4, 0x0A, 0xBA, 0x10, 0x02, 0xCD, 0x21,
        0xA0, 0x11, 0x02, 0xA2, 0x04, 0x02,  # actual -> [0204]
        0xA0, 0x12, 0x02, 0xA2, 0x05, 0x02,  # 'A'
        0xA0, 0x13, 0x02, 0xA2, 0x06, 0x02,  # 'C'
        0xA0, 0x14, 0x02, 0xA2, 0x07, 0x02,  # '\r'
        # Magic 0xD00D + exit
        0xC7, 0x06, 0x08, 0x02, 0x0D, 0xD0,
        0xB8, 0x00, 0x4C, 0xCD, 0x21,
    ])
    return c


def build_fixture(base_img: Path, out_img: Path) -> None:
    data = bytearray(base_img.read_bytes())
    bps = 1024
    fat1_off, fat2_off, root_off, data_off = bps, 3 * bps, 5 * bps, 11 * bps
    fat = bytearray(data[fat1_off : fat1_off + 2 * bps])
    root = bytearray(data[root_off : root_off + 6 * bps])

    com = build_kbdchk_com()
    c_com = find_free_cluster(fat)
    set_fat12(fat, c_com, 0x0FFF)
    data[data_off + (c_com - 2) * bps : data_off + (c_com - 2) * bps + len(com)] = com
    slot = next(i for i in range(192) if root[i * 32] == 0)
    ent = bytearray(32)
    ent[0:11] = b"KBDCHK  COM"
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


def send_scancode(machine, bios_harness, code: int):
    machine.kbd_rx += bytes([code])
    machine._intr_hook(machine.uc, 0x09, None)
    run_slice(machine, bios_harness, 100_000)


def send_text(machine, bios_harness, s: str):
    for ch in s:
        if ch == "\x08":
            send_scancode(machine, bios_harness, 0x0E)  # PC-98 BS
        else:
            for make in bios_harness._key_bytes(ch):
                send_scancode(machine, bios_harness, make)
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
        fx = Path(tmp) / "m26dos-kbd.img"
        build_fixture(Path(args.image), fx)
        banks = bios_harness.load_banks(str(banks_dir))
        media = bios_harness.load_raw_fd(str(fx))
        machine = bios_harness.Machine(
            banks, media=media, ext_mib=15, gdc_vsync=True, gdc_vsync_period=200
        )
        machine.run(0xFFFF, 0x0000, budget=1_000_000)
        _, _, ok = run_until(
            machine, bios_harness, lambda t: PROMPT in t, limit=15_000_000
        )
        assert ok, "prompt not reached"

        # 1) Shell BS editing: "EX<BS>CHO kb-ok\r" -> prints "kb-ok"
        send_text(machine, bios_harness, "EX\x08CHO kb-ok\r")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: "kb-ok" in t and t.count(PROMPT) >= 2,
            limit=12_000_000,
        )
        assert ok, "shell BS editing failed"

        # 2) Shell UP-arrow history recall (PC-98 scan code 0x3A)
        send_scancode(machine, bios_harness, 0x3A)
        send_text(machine, bios_harness, "\r")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: t.count("kb-ok") >= 3 and t.count(PROMPT) >= 3,
            limit=12_000_000,
        )
        assert ok, "shell UP-arrow history recall failed"

        # 3) KBDCHK.COM: 0Bh empty, 06h empty ZF, 07h 'q' no echo, 01h 'E' echo, 0Ah "AB<BS>C\r"
        send_text(machine, bios_harness, "KBDCHK\r")
        run_slice(machine, bios_harness, 1_000_000)
        send_text(machine, bios_harness, "qEAB\x08C\r")
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: t.count(PROMPT) >= 4,
            limit=15_000_000,
        )
        assert ok, "KBDCHK did not return to prompt"

        raw = machine.uc.mem_read(0x00600 + 0x0200, 10)
        st0b, zf06, c07, c01, act, b0, b1, b2, magic = struct.unpack("<BBBBBBBBH", raw)
        checks = [
            ("magic", magic == 0xD00D, f"{magic:#06x}"),
            ("0Bh_empty", st0b == 0x00, f"{st0b:#04x}"),
            ("06h_empty_zf", zf06 == 1, str(zf06)),
            ("07h_noecho_q", c07 == ord("q"), chr(c07) if 32 <= c07 < 127 else hex(c07)),
            ("01h_echo_E", c01 == ord("E"), chr(c01) if 32 <= c01 < 127 else hex(c01)),
            ("0Ah_actual", act == 2, str(act)),
            ("0Ah_buf", bytes([b0, b1, b2]) == b"AC\r", repr(bytes([b0, b1, b2]))),
        ]
        failed = [c for c in checks if not c[1]]
        for name, ok_c, val in checks:
            print(f"  [{'PASS' if ok_c else 'FAIL'}] {name} = {val}")
        if failed:
            print(f"FAIL: {len(failed)}/{len(checks)} keyboard checks failed")
            return 1
        print(f"PASS: shell BS + UP history + all {len(checks)} INT 21h keyboard checks passed!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
