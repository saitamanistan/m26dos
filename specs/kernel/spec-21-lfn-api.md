# SPEC-0015: `INT 21h AX=71xxh` VFAT / LFN API (Core)

- Status: Implemented (Phase 4.4 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/int21-lfn-api`
- Paired test: `tests/boot/run_lfn_api_unicorn.py`

## 1. Identity

Specification implementing volume information query, LFN search (`FindFirst`/`FindNext`/`FindClose`), and get/change current directory among the **VFAT / Long File Name API (`INT 21h AX=71xxh`)** required for `m26dos` M1.

## 2. Contracts

| AX | Function | Input | On Success (`CF=0`) | On Failure (`CF=1`) |
|---|---|---|---|---|
| `71A0h` | Get Volume Information | `DS:DX` = root, `ES:DI` = fsname buf, `CX` = buf size | `BX = 0x4006` (LFN support flags), `CX = 255` (max name), `DX = 260` (max path), `ES:DI` = `"FAT12\0"` | — |
| `714Eh` | LFN `FindFirst` | `DS:DX` = pattern, `CX` = attr, `SI` = fmt (`1`=DOS), `ES:DI` = 318B FindData | `AX = 1` (search handle), `CX = 0`, writes FindData (`+2Ch` `cFileName`, `+130h` `cAlternateFileName`) | `AX = 0012h` |
| `714Fh` | LFN `FindNext` | `BX` = handle (`1`), `SI` = fmt, `ES:DI` = FindData | Writes next FindData | `AX = 0012h` |
| `71A1h` | LFN `FindClose` | `BX` = handle (`1`) | Releases handle | `AX = 0006h` |
| `7147h` | LFN `GetCurDir` | `DL` = drive, `DS:SI` = 260B buf | `""` (`0x00`) | — |
| `713Bh` | LFN `CHDIR` | `DS:DX` = path | `CF=0` | `AX = 0003h` |
| Other `71xxh` | Unimplemented | — | — | `AX = 7100h` |

## 3. `UNVERIFIED`

- `716Ch` (Extended Open/Create), `7141h` (LFN Delete), `7156h` (LFN Rename), `7160h` (LFN/SFN `Truename`), and `7139h/713Ah` (LFN `MKDIR`/`RMDIR`) will be added in the next stage following the same checksum and SFN generation rules as `src/fs/vfat_lfn.c`.
- Conversion for `SI=0` (64-bit Windows FILETIME format) is `UNVERIFIED` (Phase 4.4 supports `SI=1` DOS date/time storage).
