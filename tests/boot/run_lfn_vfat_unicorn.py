#!/usr/bin/env python3
"""SPEC-0033 VFAT LFN multi-entry write/open/FindFirst/delete test."""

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


def vfat_checksum(sfn11: bytes) -> int:
    s = 0
    for b in sfn11:
        s = (((s & 1) << 7) + (s >> 1) + b) & 0xFF
    return s


def build_lfn_test_com() -> bytes:
    """Tests creating, writing, FindFirst, re-opening, reading, and deleting
    'VeryLongFileNameTest.txt' (24 chars -> 2 LFN entries + 1 SFN).
    Results written at 0x0200:
      [0200]: create CF (0=ok)
      [0201]: create action_taken CX (expect 2)
      [0202]: write bytes (word, expect 20)
      [0204]: findfirst CF (0=ok)
      [0205]: reopen CF (0=ok)
      [0206]: read bytes (word, expect 20)
      [0208]: delete CF (0=ok)
      [020A]: magic 0x4C46 (word)
      [0220..]: read buffer ("VFAT-LFN-WRITE-OK!\r\n")
      [0260..]: FindData cFileName (at offset 0x2C of FindData at 0x0300)
    """
    code = bytearray()
    def emit(bs): code.extend(bs)

    # Strings placed at 0x01C0 (code stays < 0x00C0 bytes, org=0x0100 -> 0x0100..0x01BF)
    name_off = 0x01C0
    data_off = 0x01E0
    pat_off = 0x01FC

    # 1) 716Ch create new: DS:SI=name, CX=0x20, DX=0x0010, BX=0x0002
    emit(b"\xBE" + struct.pack("<H", name_off))  # mov si, name_off
    emit(b"\xB9\x20\x00")                        # mov cx, 0x20
    emit(b"\xBA\x10\x00")                        # mov dx, 0x0010
    emit(b"\xBB\x02\x00")                        # mov bx, 0x0002
    emit(b"\xB8\x6C\x71\xCD\x21")                # mov ax, 716Ch; int 21h
    emit(b"\x9C\x5B\x80\xE3\x01")                # pushf; pop bx; and bl, 1
    emit(b"\x88\x1E\x00\x02")                    # mov [0200], bl
    emit(b"\x88\x0E\x01\x02")                    # mov [0201], cl
    emit(b"\x89\xC3")                            # mov bx, ax (handle)

    # 2) AH=40h write 20 bytes
    emit(b"\xB9\x14\x00")                        # mov cx, 20
    emit(b"\xBA" + struct.pack("<H", data_off))  # mov dx, data_off
    emit(b"\xB4\x40\xCD\x21")                    # mov ah, 40h; int 21h
    emit(b"\xA3\x02\x02")                        # mov [0202], ax

    # 3) AH=3Eh close
    emit(b"\xB4\x3E\xCD\x21")

    # 4) 714Eh FindFirst "VeryLongFileNameTest.txt" -> ES:DI=0x0300
    emit(b"\xB9\x00\x00")                        # mov cx, 0
    emit(b"\xBA" + struct.pack("<H", pat_off))   # mov dx, pat_off ("*.*")
    emit(b"\xBF\x00\x03")                        # mov di, 0x0300
    emit(b"\xBE\x01\x00")                        # mov si, 1 (DOS time)
    emit(b"\xB8\x4E\x71\xCD\x21")
    emit(b"\x9C\x5B\x80\xE3\x01\x88\x1E\x04\x02")
    # Save search handle and close it
    emit(b"\x89\xC3\xB8\xA1\x71\xCD\x21")

    # 5) 716Ch reopen existing by LFN: DX=0x0001
    emit(b"\xBE" + struct.pack("<H", name_off))
    emit(b"\xB9\x00\x00\xBA\x01\x00\xBB\x00\x00")
    emit(b"\xB8\x6C\x71\xCD\x21")
    emit(b"\x9C\x5B\x80\xE3\x01\x88\x1E\x05\x02")
    emit(b"\x89\xC3")

    # 6) AH=3Fh read 20 bytes into 0x0220
    emit(b"\xB9\x14\x00\xBA\x20\x02\xB4\x3F\xCD\x21")
    emit(b"\xA3\x06\x02")
    emit(b"\xB4\x3E\xCD\x21")

    # 7) 7141h delete by LFN (after pausing? No, let's check raw entries BEFORE delete in separate step?
    #    Better: delete a SECOND copy, or check delete in a second .COM!)
    emit(b"\xC7\x06\x0A\x02\x46\x4C")            # magic 0x4C46
    emit(b"\xB8\x00\x4C\xCD\x21")

    assert len(code) <= (name_off - 0x0100), f"code too large: {len(code)}"
    code.extend(b"\x00" * ((name_off - 0x0100) - len(code)))
    code.extend(b"VeryLongFileNameTest.txt\x00")
    code.extend(b"\x00" * ((data_off - 0x0100) - len(code)))
    code.extend(b"VFAT-LFN-WRITE-OK!\r\n")
    code.extend(b"\x00" * ((pat_off - 0x0100) - len(code)))
    code.extend(b"*.*\x00")
    return bytes(code)


def build_lfn_del_com() -> bytes:
    """Deletes 'VeryLongFileNameTest.txt' via INT 21h AX=7141h; [0208]=CF, [020C]=0x444C."""
    name_off = 0x0140
    code = bytearray()
    code.extend(b"\xBA" + struct.pack("<H", name_off))  # mov dx, name_off
    code.extend(b"\xB8\x41\x71\xCD\x21")                # mov ax, 7141h; int 21h
    code.extend(b"\x9C\x5B\x80\xE3\x01\x88\x1E\x08\x02")
    code.extend(b"\xC7\x06\x0C\x02\x4C\x44")            # magic 0x444C
    code.extend(b"\xB8\x00\x4C\xCD\x21")
    code.extend(b"\x00" * ((name_off - 0x0100) - len(code)))
    code.extend(b"VeryLongFileNameTest.txt\x00")
    return bytes(code)


def screen_text(m) -> str:
    raw = m.uc.mem_read(0xA0000, 0x4000)
    return "".join(chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " " for i in range(2000))


def run_slice(m, bh, b=500_000):
    cs = m.uc.reg_read(bh.UC_X86_REG_CS)
    ip = m.uc.reg_read(bh.UC_X86_REG_IP)
    if m.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    m.run(cs, ip, budget=b)


def run_until(m, bh, done, limit=15_000_000):
    t = 0
    while t < limit:
        s = screen_text(m)
        if done(s):
            return s, True
        run_slice(m, bh)
        t += 500_000
    return screen_text(m), False


def send_text(m, bh, s: str):
    for ch in s:
        for b in bh._key_bytes(ch):
            m.kbd_rx += bytes([b])
            m._intr_hook(m.uc, 0x09, None)
            if b < 0x70:
                m.kbd_rx += bytes([b | 0x80])
                m._intr_hook(m.uc, 0x09, None)
        run_slice(m, bh, 200_000)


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
    import bios_harness as bh  # noqa: E402

    with tempfile.TemporaryDirectory() as tmp:
        fx = Path(tmp) / "m26dos-lfnw.img"
        data = bytearray(Path(args.image).read_bytes())
        bps = 1024
        fat = bytearray(data[bps : 3 * bps])
        root = bytearray(data[5 * bps : 11 * bps])
        for name, com in ((b"LFNTEST COM", build_lfn_test_com()), (b"LFNDEL  COM", build_lfn_del_com())):
            c = find_free_cluster(fat)
            set_fat12(fat, c, 0x0FFF)
            data[11 * bps + (c - 2) * bps : 11 * bps + (c - 2) * bps + len(com)] = com
            slot = next(i for i in range(192) if root[i * 32] == 0)
            ent = bytearray(32)
            ent[0:11] = name
            ent[11] = 0x20
            struct.pack_into("<H", ent, 26, c)
            struct.pack_into("<I", ent, 28, len(com))
            root[slot * 32 : (slot + 1) * 32] = ent
        data[bps : 3 * bps] = fat
        data[3 * bps : 5 * bps] = fat
        data[5 * bps : 11 * bps] = root
        fx.write_bytes(data)

        m = bh.Machine(
            bh.load_banks(str(banks_dir)),
            media=bh.load_raw_fd(str(fx)),
            ext_mib=15,
            gdc_vsync=True,
            gdc_vsync_period=200,
        )
        m.run(0xFFFF, 0x0000, budget=1_000_000)
        _, ok = run_until(m, bh, lambda t: PROMPT in t)
        assert ok, "prompt not reached"

        # 1) Create, write, FindFirst, reopen, read back
        send_text(m, bh, "LFNTEST\r")
        _, ok = run_until(m, bh, lambda t: t.count(PROMPT) >= 2)
        assert ok, "LFNTEST did not return"

        raw = m.uc.mem_read(0x00800 + 0x0200, 12)
        c_cf, c_act, w_len, ff_cf, ro_cf, r_len, _, _, magic = struct.unpack("<BBHBBHBBH", raw)
        read_buf = bytes(m.uc.mem_read(0x00800 + 0x0220, 20))

        # Inspect ROOT_SEG raw directory entries for 0x42 + 0x01 + SFN
        root_mem = bytes(m.uc.mem_read(0x98800, 6144))
        sfn_idx = None
        for i in range(192):
            e = root_mem[i * 32 : (i + 1) * 32]
            if e[0:11] == b"VERYLO~1TXT":
                sfn_idx = i
                break
        assert sfn_idx is not None and sfn_idx >= 2, f"SFN VERYLO~1TXT not found (sfn_idx={sfn_idx})"
        e_lfn2 = root_mem[(sfn_idx - 2) * 32 : (sfn_idx - 1) * 32]
        e_lfn1 = root_mem[(sfn_idx - 1) * 32 : sfn_idx * 32]
        e_sfn = root_mem[sfn_idx * 32 : (sfn_idx + 1) * 32]
        csum = vfat_checksum(e_sfn[0:11])

        checks = [
            ("magic", magic == 0x4C46, hex(magic)),
            ("create_cf", c_cf == 0, str(c_cf)),
            ("create_action_2", c_act == 2, str(c_act)),
            ("write_20", w_len == 20, str(w_len)),
            ("findfirst_cf", ff_cf == 0, str(ff_cf)),
            ("reopen_cf", ro_cf == 0, str(ro_cf)),
            ("read_20", r_len == 20, str(r_len)),
            ("read_data", read_buf == b"VFAT-LFN-WRITE-OK!\r\n", repr(read_buf)),
            ("lfn2_ord_42", e_lfn2[0] == 0x42, hex(e_lfn2[0])),
            ("lfn2_attr_0F", e_lfn2[11] == 0x0F, hex(e_lfn2[11])),
            ("lfn2_csum", e_lfn2[13] == csum, f"{e_lfn2[13]:#x} vs {csum:#x}"),
            ("lfn1_ord_01", e_lfn1[0] == 0x01, hex(e_lfn1[0])),
            ("lfn1_attr_0F", e_lfn1[11] == 0x0F, hex(e_lfn1[11])),
            ("lfn1_csum", e_lfn1[13] == csum, f"{e_lfn1[13]:#x} vs {csum:#x}"),
            ("sfn_size_20", struct.unpack_from("<I", e_sfn, 28)[0] == 20, str(struct.unpack_from("<I", e_sfn, 28)[0])),
        ]

        # 2) Delete via 7141h and verify ALL 3 entries (0x42, 0x01, SFN) marked 0xE5
        m.uc.ctl_remove_cache(0x0900, 0x1000)
        send_text(m, bh, "LFNDEL\r")
        _, ok = run_until(m, bh, lambda t: t.count(PROMPT) >= 3)
        assert ok, "LFNDEL did not return"
        d_cf = m.uc.mem_read(0x00800 + 0x0208, 1)[0]
        d_magic = struct.unpack("<H", m.uc.mem_read(0x00800 + 0x020C, 2))[0]
        root_after = bytes(m.uc.mem_read(0x98800, 6144))
        checks.extend([
            ("del_magic", d_magic == 0x444C, hex(d_magic)),
            ("del_cf", d_cf == 0, str(d_cf)),
            ("del_lfn2_E5", root_after[(sfn_idx - 2) * 32] == 0xE5, hex(root_after[(sfn_idx - 2) * 32])),
            ("del_lfn1_E5", root_after[(sfn_idx - 1) * 32] == 0xE5, hex(root_after[(sfn_idx - 1) * 32])),
            ("del_sfn_E5", root_after[sfn_idx * 32] == 0xE5, hex(root_after[sfn_idx * 32])),
        ])

        for name, ok_c, val in checks:
            print(f"  [{'PASS' if ok_c else 'FAIL'}] {name} = {val}")
        failed = [c for c in checks if not c[1]]
        if failed:
            print(f"FAIL: {len(failed)}/{len(checks)} VFAT LFN checks failed")
            return 1
        print(f"PASS: all {len(checks)} SPEC-0033 VFAT LFN multi-entry write/open/delete checks passed!")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
