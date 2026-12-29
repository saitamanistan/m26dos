# SPEC-0041: `INT 21h AH=52h` (Get List of Lists / `SYSVARS`)

- Status: Implemented
- Unit: `kernel/int21-sysvars`
- Paired test: `tests/boot/run_sysvars_unicorn.py`

## 1. Identity

Minimal compatibility layout contract for `INT 21h AH=52h` (List of Lists / `SYSVARS`) based on MS-DOS 3.30.

## 2. Contracts

- Input: `AH = 52h`
- Output: `ES:BX` = start address of `sysvars_tbl` (`CF` preserved / unchanged)
- Minimal layout:
  - `[ES:BX - 2]` (`word`): First MCB segment (`PSP_SEG - 2` = `007Eh`, system `'M'` MCB: owner `0008h`, size `0` → next MCB is `PSP_SEG - 1` = `007Fh`)
  - `[ES:BX + 0x00]` (`far ptr`): Pointer to first DPB (`CS:dpb_a`) (`dpb_a` → `dpb_b` → `FFFF:FFFF`, with `blk_dev_hdr` linked at `DPB+12h` of each)
  - `[ES:BX + 0x20]` (`byte`): Number of block devices (`2` = `A:`/`B:`)
  - `[ES:BX + 0x21]` (`byte`): `LASTDRIVE` (`2`)
  - `[ES:BX + 0x22]` (`18B`): `NUL` device header (next=`CS:clk_dev_hdr`, attr=`8004h`, name=`"NUL     "`) → `CLOCK$` device header (next=`CS:blk_dev_hdr`, attr=`8008h`, name=`"CLOCK$  "`) → `blk_dev_hdr` (block device, 2 units) → `FFFF:FFFF`

## 3. `UNVERIFIED`

- Linking actual tables for SFT (`+0x04`) and CDS (`+0x16`) will be extended alongside Issue #19 and related work.
