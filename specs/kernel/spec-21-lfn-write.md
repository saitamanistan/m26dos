# SPEC-0023: LFN Operations & Extended Open API (`INT 21h AX=7139h/3Ah/41h/56h/60h/6Ch`)

- Status: Implemented (Phase 4.12)
- Unit: `kernel/int-21-lfn-write`
- Paired test: `tests/boot/run_doschk3_unicorn.py` (source: `tests/compliance/doschk3.asm`)

## 1. Identity

Write, directory, canonicalization, and extended open APIs of `INT 21h AX=71xxh` (Phase 4.12). Fixes the minimal contract that safely dispatches to the existing SFN/FAT12 layer first; multi-entry VFAT writes exceeding 8.3 are expanded in Phase 5.

## 2. Contracts

| `AX` | Function | Input | Output |
|---|---|---|---|
| `7139h` | LFN `MKDIR` | `DS:DX`=ASCIIZ | `CF=0` (`CF=1` if exists/failure) |
| `713Ah` | LFN `RMDIR` | `DS:DX`=ASCIIZ | `CF=0` (`CF=1` if missing/file) |
| `7141h` | LFN `UNLINK` | `DS:DX`=ASCIIZ | `CF=0` (`CF=1` if missing) |
| `7156h` | LFN `RENAME` | `DS:DX`=old, `ES:DI`=new | `CF=0` (`CF=1` if missing) |
| `7160h` | LFN `TRUENAME` | `DS:SI`=src, `ES:DI`=dst | `"A:\..."`, `CF=0` |
| `716Ch` | LFN Extended Open/Create | `DS:SI`=ASCIIZ, `CX`=attr, `DX`=action (`01h`/`10h`/`11h`/`12h`) | `AX`=handle, `CX`=action_taken (`1`/`2`/`3`), `CF=0` |

## 3. `UNVERIFIED`

- Generation of 13-character UTF-16LE directory entry sequences, checksum verification, and orphan cleanup when creating, deleting, or renaming LFN filenames exceeding 8.3 will be connected in Phase 5 alongside the `src/fs/vfat_lfn.c` contract.
- `DX=02h` (Open existing and truncate), `SI` fast hints, and sharing modes for `716Ch` will be expanded in Phase 5.
