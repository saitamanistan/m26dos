#!/usr/bin/env python3
"""E2E test for VZ.COM 1.60 editor: open EDITME.TXT via PSP:[0x80], edit, verify text.

Skips cleanly with exit code 0 if VZ.COM is not present in the image.
"""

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


def send_scancode(machine, bios_harness, code: int) -> None:
    machine.kbd_rx += bytes([code])
    machine._intr_hook(machine.uc, 0x09, None)
    if code < 0x70:
        machine.kbd_rx += bytes([code | 0x80])
        machine._intr_hook(machine.uc, 0x09, None)
    run_slice(machine, bios_harness, 120_000)


def send_text(machine, bios_harness, s: str) -> None:
    for ch in s:
        seq = list(bios_harness._key_bytes(ch))
        for b in seq:
            machine.kbd_rx += bytes([b])
            machine._intr_hook(machine.uc, 0x09, None)
            if b < 0x70:
                machine.kbd_rx += bytes([b | 0x80])
                machine._intr_hook(machine.uc, 0x09, None)
        run_slice(machine, bios_harness, 250_000)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bios-dir", default=str(DEFAULT_BIOS_DIR))
    ap.add_argument("--image", default=str(ROOT / "build" / "m26dos-boot.img"))
    args = ap.parse_args()

    img = Path(args.image)
    if b"VZ      COM" not in img.read_bytes():
        print("SKIP: VZ.COM not present in image")
        return 0

    bios_dir = Path(args.bios_dir)
    banks_dir = bios_dir / "dist" / "banks"
    if not banks_dir.exists():
        banks_dir = bios_dir / "build" / "banks"
    sys.path.insert(0, str(bios_dir / "unicorn-harness" / "bios"))
    import bios_harness  # noqa: E402

    with tempfile.TemporaryDirectory() as tmp:
        fx = Path(tmp) / "m26dos-vzedit.img"
        data = bytearray(img.read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        c = find_free_cluster(fat)
        set_fat12(fat, c, 0x0FFF)
        content = b"HELLO-FROM-VZ\r\n"
        data[11 * bps + (c - 2) * bps : 11 * bps + (c - 2) * bps + len(content)] = content
        slot = next(i for i in range(192) if root[i * 32] == 0)
        ent = bytearray(32)
        ent[0:11] = b"EDITME  TXT"
        ent[11] = 0x20
        struct.pack_into("<H", ent, 26, c)
        struct.pack_into("<I", ent, 28, len(content))
        root[slot * 32 : (slot + 1) * 32] = ent
        data[bps : 3 * bps] = fat
        data[3 * bps : 5 * bps] = fat
        data[5 * bps : 11 * bps] = root
        fx.write_bytes(data)

        banks = bios_harness.load_banks(str(banks_dir))
        m = bios_harness.Machine(
            banks,
            media=bios_harness.load_raw_fd(str(fx)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.run(0xFFFF, 0x0000, budget=1_000_000)
        _, _, ok = run_until(m, bios_harness, lambda t: PROMPT in t, 15_000_000)
        assert ok, "prompt not reached"

        # 1) Open EDITME.TXT via PSP:[0x80] argument
        send_text(m, bios_harness, "vz editme.txt\r")
        text, _, ok = run_until(
            m,
            bios_harness,
            lambda t: "EDITME.TXT" in t and "HELLO-FROM-VZ" in t,
            25_000_000,
        )
        assert ok, f"VZ editor did not open EDITME.TXT:\n{text}"

        # 2) Type "new-" at start of line 1 and verify buffer updated on screen
        send_text(m, bios_harness, "new-")
        text, _, ok = run_until(
            m,
            bios_harness,
            lambda t: "new-HELLO-FROM-VZ" in t,
            10_000_000,
        )
        assert ok, f"VZ editor did not accept typed text:\n{text}"

        # 3) Save via VZ.DEF binding [ESC] S (PC-98 ESC = 0x00) -> filename prompt -> CR
        send_scancode(m, bios_harness, 0x00)
        send_text(m, bios_harness, "s")
        text, _, ok = run_until(m, bios_harness, lambda t: "A:\\EDITME.TXT" in t, 5_000_000)
        assert ok, f"VZ save prompt did not appear:\n{text}"
        send_text(m, bios_harness, "\r")
        text, _, ok = run_until(m, bios_harness, lambda t: "A:\\EDITME.TXT" not in t, 5_000_000)
        assert ok, f"VZ save did not complete:\n{text}"

        # 4) Quit via VZ.DEF binding [ESC] Q -> (Y/N) -> 'y' back to A:\>
        send_scancode(m, bios_harness, 0x00)
        send_text(m, bios_harness, "q")
        text, _, ok = run_until(
            m,
            bios_harness,
            lambda t: ("(Y/N)" in t) or (PROMPT in t and "EDITME.TXT" not in t.splitlines()[0]),
            10_000_000,
        )
        if ok and "(Y/N)" in text:
            send_text(m, bios_harness, "y")
            text, _, ok = run_until(
                m,
                bios_harness,
                lambda t: PROMPT in t and "EDITME.TXT" not in t.splitlines()[0],
                15_000_000,
            )
        assert ok, f"VZ editor did not exit to A:\\> on [ESC] Q:\n{text}"

        # 5) Verify saved file persists on disk via TYPE
        send_text(m, bios_harness, "type editme.txt\r")
        text, _, ok = run_until(
            m,
            bios_harness,
            lambda t: "new-HELLO-FROM-VZ" in t and t.count(PROMPT) >= 3,
            15_000_000,
        )
        assert ok, f"TYPE editme.txt did not show saved content:\n{text}"

        print("PASS: VZ.COM 1.60 opened, edited ('new-'), saved ([ESC]S+CR), quit ([ESC]Q+Y), TYPE readback OK!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
