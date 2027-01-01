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
    """Tests empty/ready polls, 07h/01h/0Ah, and INT DCh CL=0Ch/0Dh + extended key expansion:
      [0x0200]: AH=0Bh empty (expect 0x00)
      [0x0201]: AH=06h DL=FFh empty ZF (expect 1)
      [0x0202]: AH=07h read 'q' (no echo)
      [0x0203]: AH=01h read 'E' (echoed)
      [0x0204]: AH=0Ah actual len after "AB<BS>C<CR>" (expect 2)
      [0x0205..0207]: AH=0Ah buf (expect "AC\r")
      [0x0208]: magic 0xD00D (word)
      [0x020A]: default UP (3Ah) -> 0x0B
      [0x020B]: default DOWN (3Dh) -> 0x0A
      [0x020C..020D]: custom F1 (FE+5 label+7Fh,21h) -> 0x7F, 0x21
      [0x020E..020F]: custom ROLL UP (7Fh,30h) -> 0x7F, 0x30
      [0x0220]: single-key AX=1 CL=0Dh F1 (FE+5 label+'L') -> 0x4C
      [0x0221]: DOWN (3Dh) preserved after AX=1 CL=0Dh -> 0x0A
      [0x0222]: single-key AX=28 (1Ch) CL=0Ch DOWN[0] -> 0x0A
    """
    c = bytes([
        # AH=0Bh empty -> [0200]
        0xB4, 0x0B, 0xCD, 0x21,
        0xA2, 0x00, 0x08,
        # AH=06h DL=FFh empty -> ZF at [0801]
        0xB4, 0x06, 0xB2, 0xFF, 0xCD, 0x21,
        0x74, 0x07,              # jz zf_set (skip 5B mov + 2B jmp)
        0xC6, 0x06, 0x01, 0x08, 0x00,
        0xEB, 0x05,
        0xC6, 0x06, 0x01, 0x08, 0x01,
        # AH=07h -> 'q' at [0802]
        0xB4, 0x07, 0xCD, 0x21,
        0xA2, 0x02, 0x08,
        # AH=01h -> 'E' at [0803] (echoed)
        0xB4, 0x01, 0xCD, 0x21,
        0xA2, 0x03, 0x08,
        # AH=0Ah buffer at 0x0810 (max=10)
        0xC6, 0x06, 0x10, 0x08, 10,
        0xB4, 0x0A, 0xBA, 0x10, 0x08, 0xCD, 0x21,
        0xA0, 0x11, 0x08, 0xA2, 0x04, 0x08,  # actual -> [0804]
        0xA0, 0x12, 0x08, 0xA2, 0x05, 0x08,  # 'A'
        0xA0, 0x13, 0x08, 0xA2, 0x06, 0x08,  # 'C'
        0xA0, 0x14, 0x08, 0xA2, 0x07, 0x08,  # '\r'
        # Default extended keys via AH=07h: UP (3Ah) -> [080A], DOWN (3Dh) -> [080B]
        0xB4, 0x07, 0xCD, 0x21, 0xA2, 0x0A, 0x08,
        0xB4, 0x07, 0xCD, 0x21, 0xA2, 0x0B, 0x08,
        # INT DCh CL=0Ch, AX=0: get 386B table into 0x0300
        0xB8, 0x00, 0x00,
        0xB1, 0x0C, 0xBA, 0x00, 0x03, 0xCD, 0xDC,
        # Patch F1 (0x0300): FE "HELP " 7F 21 00
        0xC6, 0x06, 0x00, 0x03, 0xFE,
        0xC6, 0x06, 0x06, 0x03, 0x7F,
        0xC6, 0x06, 0x07, 0x03, 0x21,
        0xC6, 0x06, 0x08, 0x03, 0x00,
        # Patch E0 ROLL UP (0x0300 + 320 = 0x0440): 7F 30 00
        0xC6, 0x06, 0x40, 0x04, 0x7F,
        0xC6, 0x06, 0x41, 0x04, 0x30,
        0xC6, 0x06, 0x42, 0x04, 0x00,
        # INT DCh CL=0Dh, AX=0: set 386B table from 0x0300
        0xB8, 0x00, 0x00,
        0xB1, 0x0D, 0xBA, 0x00, 0x03, 0xCD, 0xDC,
        # Read F1 (2 bytes) -> [080C..080D], ROLL UP (2 bytes) -> [080E..080F]
        0xB4, 0x07, 0xCD, 0x21, 0xA2, 0x0C, 0x08,
        0xB4, 0x07, 0xCD, 0x21, 0xA2, 0x0D, 0x08,
        0xB4, 0x07, 0xCD, 0x21, 0xA2, 0x0E, 0x08,
        0xB4, 0x07, 0xCD, 0x21, 0xA2, 0x0F, 0x08,
        # Single-key test (m26dos#89): AX=1, CL=0Dh with 16B F1 entry followed by zeros
        0xC6, 0x06, 0x00, 0x05, 0xFE,
        0xC6, 0x06, 0x06, 0x05, 0x4C,  # 'L'
        0xC6, 0x06, 0x07, 0x05, 0x00,
        0xB8, 0x01, 0x00,              # AX = 1 (F1 only)
        0xB1, 0x0D, 0xBA, 0x00, 0x05, 0xCD, 0xDC,
        # Read F1 -> [0820] (expect 'L'=0x4C), DOWN -> [0821] (expect 0x0A, not zeroed!)
        0xB4, 0x07, 0xCD, 0x21, 0xA2, 0x20, 0x08,
        0xB4, 0x07, 0xCD, 0x21, 0xA2, 0x21, 0x08,
        # Single-key get: AX=28 (1Ch = DOWN), CL=0Ch -> 0x0520, save [0520] -> [0822]
        0xB8, 0x1C, 0x00,
        0xB1, 0x0C, 0xBA, 0x20, 0x05, 0xCD, 0xDC,
        0xA0, 0x20, 0x05, 0xA2, 0x22, 0x08,
        # AX=00FFh extended 546B table get (VZ.COM 1.60): CL=0Ch -> 0x0600, check E7 DOWN at +480+42=0x020A (0x080A? No, use 0x0900)
        # Note: result slots are at 0x0800..0x082F, so put 546B buffer at 0x0900..0x0B21.
        0xC6, 0x06, 0x0A, 0x0B, 0x00,  # clear 0x0900 + 522 = 0x0B0A (E7 DOWN)
        0xB8, 0xFF, 0x00,
        0xB1, 0x0C, 0xBA, 0x00, 0x09, 0xCD, 0xDC,
        0xA0, 0x0A, 0x0B, 0xA2, 0x23, 0x08,  # expect 0x0A
        # AX=00FFh extended 546B table set: patch F2 (0x0910) = 0x5A, put dummy 0xB0 at 0x0A64 (Shift+F6+36),
        # keep E7 DOWN (0x0B0A) = 0x0A, set AX=00FFh, read back F2 via AX=2 -> [0824], E7 DOWN via AX=28 -> [0825]
        0xC6, 0x06, 0x10, 0x09, 0x5A,
        0xC6, 0x06, 0x11, 0x09, 0x00,
        0xC6, 0x06, 0x64, 0x0A, 0xB0,
        0xB8, 0xFF, 0x00,
        0xB1, 0x0D, 0xBA, 0x00, 0x09, 0xCD, 0xDC,
        0xC6, 0x06, 0x30, 0x05, 0x00,
        0xB8, 0x02, 0x00,
        0xB1, 0x0C, 0xBA, 0x30, 0x05, 0xCD, 0xDC,
        0xA0, 0x30, 0x05, 0xA2, 0x24, 0x08,
        0xC6, 0x06, 0x30, 0x05, 0x00,
        0xB8, 0x1C, 0x00,
        0xB1, 0x0C, 0xBA, 0x30, 0x05, 0xCD, 0xDC,
        0xA0, 0x30, 0x05, 0xA2, 0x25, 0x08,
        # Magic 0xD00D + exit
        0xC7, 0x06, 0x08, 0x08, 0x0D, 0xD0,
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

        # 0) Verify row-24 function key bar renders 10 blank 6-cell 0xE5 buttons at boot
        fk_cols = [4, 11, 18, 25, 32, 42, 49, 56, 63, 70]
        attr_row24 = machine.uc.mem_read(0xA2000 + 24 * 160, 160)
        for idx, col in enumerate(fk_cols):
            for c_off in range(6):
                a = attr_row24[(col + c_off) * 2]
                assert a == 0xE5, f"boot fnkey F{idx+1} col {col+c_off}: expected attr 0xE5, got {a:#04x}"
        assert attr_row24[0] == 0xE1, f"boot fnkey gap col 0: expected 0xE1, got {attr_row24[0]:#04x}"
        assert attr_row24[39 * 2] == 0xE1, f"boot fnkey center gap col 39: expected 0xE1, got {attr_row24[39*2]:#04x}"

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

        # 3) KBDCHK.COM: 0Bh empty, 06h empty ZF, 07h 'q' no echo, 01h 'E' echo, 0Ah "AB<BS>C\r",
        #    plus default UP(3Ah)/DOWN(3Dh) and INT DCh CL=0Ch/0Dh F1(62h)/ROLL UP(36h)
        send_text(machine, bios_harness, "KBDCHK\r")
        run_slice(machine, bios_harness, 1_000_000)
        send_text(machine, bios_harness, "qEAB\x08C\r")
        send_scancode(machine, bios_harness, 0x3A)  # UP
        send_scancode(machine, bios_harness, 0x3D)  # DOWN
        run_slice(machine, bios_harness, 400_000)
        send_scancode(machine, bios_harness, 0x62)  # F1
        send_scancode(machine, bios_harness, 0x36)  # ROLL UP
        run_slice(machine, bios_harness, 400_000)
        send_scancode(machine, bios_harness, 0x62)  # F1 (after AX=1 set)
        send_scancode(machine, bios_harness, 0x3D)  # DOWN (must stay 0x0A)
        text, _, ok = run_until(
            machine,
            bios_harness,
            lambda t: t.count(PROMPT) >= 4,
            limit=15_000_000,
        )
        assert ok, "KBDCHK did not return to prompt"

        raw = machine.uc.mem_read(0x00800 + 0x0800, 16)
        raw2 = machine.uc.mem_read(0x00800 + 0x0820, 6)
        f1_single, dn_after_f1, dn_get, ff_get_dn, ff_set_f2, ff_set_dn = (
            raw2[0], raw2[1], raw2[2], raw2[3], raw2[4], raw2[5]
        )
        st0b, zf06, c07, c01, act, b0, b1, b2, magic, up, dn, f1a, f1b, rua, rub = struct.unpack(
            "<BBBBBBBBHBBBBBB", raw
        )
        checks = [
            ("magic", magic == 0xD00D, f"{magic:#06x}"),
            ("0Bh_empty", st0b == 0x00, f"{st0b:#04x}"),
            ("06h_empty_zf", zf06 == 1, str(zf06)),
            ("07h_noecho_q", c07 == ord("q"), chr(c07) if 32 <= c07 < 127 else hex(c07)),
            ("01h_echo_E", c01 == ord("E"), chr(c01) if 32 <= c01 < 127 else hex(c01)),
            ("0Ah_actual", act == 2, str(act)),
            ("0Ah_buf", bytes([b0, b1, b2]) == b"AC\r", repr(bytes([b0, b1, b2]))),
            ("dc_default_up_0Bh", up == 0x0B, f"{up:#04x}"),
            ("dc_default_dn_0Ah", dn == 0x0A, f"{dn:#04x}"),
            ("dc_custom_f1_7F21", (f1a, f1b) == (0x7F, 0x21), f"{f1a:#04x},{f1b:#04x}"),
            ("dc_custom_rollup_7F30", (rua, rub) == (0x7F, 0x30), f"{rua:#04x},{rub:#04x}"),
            ("dc_single_f1_4C", f1_single == 0x4C, f"{f1_single:#04x}"),
            ("dc_single_dn_preserved_0A", dn_after_f1 == 0x0A, f"{dn_after_f1:#04x}"),
            ("dc_single_get_dn_0A", dn_get == 0x0A, f"{dn_get:#04x}"),
            ("dc_ax00ff_get_dn_0A", ff_get_dn == 0x0A, f"{ff_get_dn:#04x}"),
            ("dc_ax00ff_set_f2_5A", ff_set_f2 == 0x5A, f"{ff_set_f2:#04x}"),
            ("dc_ax00ff_set_dn_0A", ff_set_dn == 0x0A, f"{ff_set_dn:#04x}"),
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
