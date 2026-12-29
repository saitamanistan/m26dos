# SPEC-0014: `INT 21h` Write / Create / Delete / Rename (`3Ch/40h/41h/56h`)

- Status: Implemented (Phase 4.3 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/int21-write-ops`
- Paired test: `tests/boot/run_write_ops_unicorn.py`

## 1. Identity

Specification providing NEC PC-9800 MS-DOS 3.3C-based handle write, create, delete, and rename (`3Ch`, `40h`, `41h`, `56h`) and PC-98 `INT 1Bh` sector write (`AH=55h`: MFM + Seek + WRITE).

## 2. Contracts

| AH | Function | Input | On Success (`CF=0`) | On Failure (`CF=1`) |
|---|---|---|---|---|
| `3Ch` | Create File (`CREAT`) | `DS:DX` = ASCIIZ name, `CX` = attributes | If existing, truncates to size 0 and frees clusters; if new, allocates a free slot. `AX` = handle (`5..8`) | `AX=0003h` (path not found) / `0004h` (handle limit reached) / `0050h` / `0005h` (access denied, including empty filename, trailing `\` on directory, etc.) |
| `40h` | Write Handle (`WRITE`) | `BX` = handle, `CX` = byte count, `DS:DX` = data | `BX=1/2`: console output. `BX=5..`: FAT12/16 write (allocates clusters as needed; syncs FAT1/2 & Dir). **`CX=0`**: truncates the file at current position `pos_lo` (if `pos_lo=0`, frees all clusters; if `pos_lo>0`, frees clusters after the current cluster and marks EOC). `AX` = bytes written | `AX=0006h` (invalid handle) / `0005h` (write error; propagates `CF=1` from `flush_dirty_meta`) |
| `41h` | Delete File (`UNLINK`) | `DS:DX` = ASCIIZ name | Marks Dir entry as `0xE5`, frees FAT12 chain, syncs disk | `AX=0002h` (not found) |
| `56h` | Rename File (`RENAME`) | `DS:DX` = old name, `ES:DI` = new name | Replaces 11-byte name in Dir entry, syncs disk | `AX=0002h` (not found) |

## 3. Side effects

- `fd_write_sectors` writes back 2HD 1024B sectors via PC-98 `INT 1Bh AH=55h` (MFM `0x40` | Seek `0x10` | WRITE `0x05`).
- On create, write, and delete, **FAT1 (LBA 1..2), FAT2 (LBA 3..4), and ROOT (LBA 5..10)** are synchronized.

## 4. `UNVERIFIED`

- Create/delete/rename inside subdirectories and full hierarchical support for `39h/3Ah/3Bh` will be extended in the next stage.
- Exact partial-write return value when the disk is full and `40h` with `CX=0` (file truncation at current position) will be finalized in subsequent tests.
