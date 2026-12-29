# SPEC-0013: MS-DOS 3.30 `INT 21h` Core Function Batch

- Status: Implemented (Phase 4.2 — 15/15 batch checks Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/int21-batch-core`
- Paired test: `tests/boot/run_int21_batch_unicorn.py`

## 1. Identity

Defines in a single batch the missing read, system-information, and control `INT 21h` functions under the MS-DOS 3.30 baseline of `specs/kernel/INDEX.md`.

## 2. Contracts

| AH / AX | Function | Inputs | Outputs / Side Effects |
|---|---|---|---|
| `0Ah` | Buffered Line Input | `DS:DX` = `[max][actual][buf...]` | Reads until `Enter`, stores `actual` and `CR` |
| `0Ch` | Clear Buffer and Invoke Input | `AL` = `01h/06h/07h/08h/0Ah` | Flushes key buffer and executes the specified function |
| `0Dh` | Disk Flush | — | `CF=0` |
| `0Eh` | Select Current Drive | `DL` = drive | Updates `cur_drive`, `AL` = logical drive count (default `26` or `1`; `1` in Phase 4.2) |
| `2Ah` | Get Date | — | `CX` = year (`2026`), `DH` = month (`12`), `DL` = day (`26`), `AL` = day of week (`6`) (real RTC linkage is `UNVERIFIED`) |
| `2Ch` | Get Time | — | `CH` = hour (`12`), `CL` = minute (`0`), `DH` = second (`0`), `DL` = 1/100 sec (`0`) (real RTC linkage is `UNVERIFIED`) |
| `2Eh` | Set Verify Flag | `AL` = `0/1` | `verify_flag = AL` |
| `3300h/01h` | Get/Set `Ctrl+Break` | `DL` = `0/1` (set) | `DL` = state |
| `3306h` | True DOS Version | — | `BL=3, BH=30, DL=0, DH=0` |
| `36h` | Get Free Disk Space | `DL` = drive (`0`=default, `1`=`A:`, `2`=`B:`, `3`=`C:` (when HDD mounted)) | 2HD FDD: `AX=1`, `CX=1024`, `DX=1221`, `BX`=FAT12 free cluster count. HDD (FAT16): `AX=disk_spc`, `CX=512`, `DX=disk_max_cl-2`, `BX`=FAT16 free cluster count. Invalid drive: `AX=FFFFh` |
| `38h` | Get Country Info | `AL=0`, `DS:DX` = 34B buf | `BX=81` (Japan), `CF=0` (detailed table is `UNVERIFIED`) |
| `42h` | `LSEEK` | `AL=0/1/2`, `BX` = handle, `CX:DX` = offset | Updates `pos_lo` / `curr_cluster`, `DX:AX` = new position, `CF=0` (invalid handle `AX=0006h`) |
| `4400h` | `IOCTL` Device Info | `BX` = handle | `0..4`: `DX=0083h` (CON device), `5..8`: `DX=0000h` (disk file) |
| `50h` | Set Current PSP | `BX` = PSP seg | `cur_psp = BX` |
| `51h`/`62h` | Get Current PSP | — | `BX = cur_psp` |
| `54h` | Get Verify Flag | — | `AL = verify_flag` |
| `5700h` | Get File Date/Time | `BX` = handle | `CX` = time, `DX` = date, `CF=0` (`0` if not stored) |
| `5800h/01h` | Memory Allocation Strategy | `BX` = strategy (set) | `AX = alloc_strat`, `CF=0` |
| `59h` | Get Extended Error Info | `BX=0` | `AX = last_err_ax`, `BH=1, BL=1, CH=1` |
| `60h` | `TRUENAME` | `DS:SI` = src, `ES:DI` = dst | Stores `"A:\\<NAME>\0"`, `CF=0` |
| `68h` | `FFLUSH` | `BX` = handle | `CF=0` if valid handle; `AX=0006h, CF=1` if invalid |

## 3. `UNVERIFIED`

- PC-98 `INT 1Ah` real-time clock linkage for `2Ah`/`2Ch` is not connected (Phase 4.2 returns deterministic fixed values).
- The exact values of the currency/date/time separator fields in the `38h` country info table (34 bytes) are `UNVERIFIED`.
- File positions exceeding 64 KiB (`DX != 0`) and negative seek boundaries in `42h` will be extended to 32-bit arithmetic subsequently.
- Write operations (`3Ch` CREAT, `40h` WRITE, `41h` UNLINK, `39h..3Bh` directory operations, `56h` RENAME) and `INT 21h AX=71xxh` LFN API dispatch will be implemented in the next batch.
