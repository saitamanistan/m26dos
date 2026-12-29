# SPEC-0016: MS-DOS 3.3C Remaining Core Function Batch (`39h..3Bh/45h/46h/1Bh/1Ch/2Bh/2Dh/5Bh`)

- Status: Implemented (Phase 4.5 — 13/13 checks + Japanese 0x5C filename test Green)
- Unit: `kernel/int21-dos33c-rest`
- Paired test: `tests/boot/run_dos33c_rest_unicorn.py`

## 1. Identity

Specification to implement the remaining major system calls under the PC-9800 MS-DOS 3.3C baseline (create/remove/change directory, allocation info, date/time setting validation, exclusive new file creation, and minimal handle duplication).

## 2. Contracts

| AH | Function | Inputs | On Success | On Failure |
|---|---|---|---|---|
| `1Bh` / `1Ch` | Get Allocation Info | (`1Ch`: `DL`=0:default, 1:`A:`, 2:`B:`, >=3:invalid) | 2HD FDD: `AL=1, CX=1024, DX=1221, DS:BX -> 0xFE`. HDD (`A:`): `AL=disk_spc, CX=512, DX=disk_max_cl-2, DS:BX -> 0xF8` | Invalid drive (`DL>=3`): `AL=0FFh` |
| `2Bh` | Set Date | `CX`=year, `DH`=month, `DL`=day | `1980<=CX<=2099 && 1<=DH<=12 && 1<=DL<=31` → `AL=00h` | `AL=FFh` |
| `2Dh` | Set Time | `CH`=hour, `CL`=minute, `DH`=second, `DL`=1/100 sec | `CH<24 && CL<60 && DH<60` → `AL=00h` | `AL=FFh` |
| `39h` | `MKDIR` | `DS:DX` = ASCIIZ name | Allocates cluster, initializes `.`/`..`, writes `attr=0x10` entry, syncs, `CF=0` | `AX=0005h` |
| `3Ah` | `RMDIR` | `DS:DX` = ASCIIZ name | If `attr=0x10` and empty directory (only `.`/`..`), marks `0xE5`, frees cluster, syncs, `CF=0` | `AX=0003h` / `0005h` |
| `3Bh` | `CHDIR` | `DS:DX` = ASCIIZ path | `"\\"`, `"/"`, `"."`, `"A:\\"`, or existing dir → `CF=0` | `AX=0003h` |
| `45h` | `DUP` | `BX` = handle | `BX=0..4`: `CF=0, AX=BX`. `BX>=5` (in use): duplicates 12B into a free `ftab` slot and returns new handle `AX` (`!= BX`), `CF=0` | Invalid: `AX=0006h` / No free slot: `AX=0004h`, `CF=1` |
| `46h` | `DUP2` | `BX` = handle, `CX` = target | If `BX==CX`, `CF=0`. `BX>=5 && CX>=5`: duplicates `ftab[BX-5]` to `ftab[CX-5]`. **`CX=1/2` and `BX>=5`**: redirects stdout/stderr to `BX` (`AH=40h` writes to `BX`). If `CX=1/2` and `BX=CX`, restores to console | Invalid: `AX=0006h, CF=1` |
| `5Bh` | Create New File | `DS:DX` = ASCIIZ name, `CX` = attr | Not existing → creates and returns handle (`CF=0`) | Already exists → `AX=0050h, CF=1` |

## 3. `UNVERIFIED`

- Relative path resolution inside subdirectories, true `DUP`/`DUP2` redirection (independent handle table reference counting), reentrant execution via `INT 21h` for `4B00h`/`4B03h`, `31h` (TSR), and `INT 22h/23h/24h/28h` hooks will be extended in the next phase.
