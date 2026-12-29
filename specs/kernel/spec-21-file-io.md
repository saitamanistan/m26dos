# SPEC-0003 (Phase 3.7): Handle-Based File Read (`3Dh/3Eh/3Fh`) & `Tab` Completion

- Status: Implemented (Phase 3.7 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/file-io-tab`
- Paired test: `tests/boot/run_file_tab_unicorn.py`

## 1. Identity

Specification adding the minimal `INT 21h` handle-based file read API (`3Dh` OPEN, `3Eh` CLOSE, `3Fh` READ) and **`Tab` completion (command names and root directory 8.3 names)** at the interactive `A:\>` prompt.

## 2. Contracts

### 2.1 `INT 21h` Handle API (minimal 4 slots, handles `5..8`)
| AH | Inputs | On Success (`CF=0`) | On Failure (`CF=1`) |
|---|---|---|---|
| `3Dh` | `AL` = access mode (Phase 3.7 supports read `00h` only), `DS:DX` = ASCIIZ filename | `AX` = handle (`5..8`) | `AX=0002h` (not found) or `AX=0004h` (too many open files) |
| `3Eh` | `BX` = handle (`5..8`) | Close completed | `AX=0006h` (invalid handle) |
| `3Fh` | `BX` = handle, `CX` = byte count to read, `DS:DX` = buffer | `AX` = actual bytes read (`0` at EOF) | `AX=0006h` (invalid handle) |

#### FAT16 / Cluster Boundary & 32-bit File Size Contract (Issue #62)
- **EOC detection**: Only cluster numbers `>= 0x0FF8` on FAT12 and `>= 0xFFF8` on FAT16 are treated as EOC. Valid FAT16 clusters `0x0FF8..0xFFF7` must not be misidentified as EOC mid-chain.
- **Cluster size**: Intra-cluster offset calculations and boundary checks in `AH=3Fh` / `AH=40h` / `AH=42h` (`LSEEK` cluster recalculation) must not hardcode `1024B`, and instead use `1024B` for 2HD FDD and `512 * disk_spc` bytes for HDD.
- **32-bit size and seek**: Parallel `ftab` arrays `ftab_size_hi` / `ftab_pos_hi` store `size` and `pos` as 32-bit values.
  - `AH=3Dh` OPEN reads `size_hi` (`+30`) and `size_lo` (`+28`) from the directory entry.
  - `AH=3Ch` / `5Bh` CREAT initializes `size_hi = 0` and `pos_hi = 0`.
  - `AH=3Fh` READ clamps to the 32-bit remaining count `size - pos` and performs 32-bit addition on `pos`.
  - `AH=40h` WRITE updates `pos` / `size` in 32-bit, and `CX=0` truncation frees the entire cluster chain only when both `pos_hi:pos_lo` are `0`.
  - `ftab_sync_dir_entry` saves `+30` (`size_hi`) of the directory entry from `ftab_size_hi` rather than overwriting it with `0`.
  - `AH=42h` LSEEK processes the 32-bit `CX:DX` offset and returns the new 32-bit position in `DX:AX`.
  - `AH=45h` / `46h` (DUP/DUP2) also duplicate the parallel arrays (`ftab_dir_cl`, `ftab_size_hi`, `ftab_pos_hi`).

### 2.2 `Tab` Completion (`A:\>` Prompt)
- When `Tab` (`0x09`) is pressed on the input line (`cmd_buf`):
  - Performs a case-insensitive prefix search using the current token (after the last space, or from the beginning).
  - Completes the remaining characters using the first candidate matching an internal command (`VER`, `DIR`, `TYPE`, `ECHO`, `CLS`, `HELP`) or a filename in the root directory, and outputs them to the console.
- Does nothing if there is no matching candidate (no beep).

## 3. `UNVERIFIED`

- Writes (`3Ch` CREAT / `40h` WRITE), seeks (`42h` LSEEK), `41h` UNLINK, handle inheritance, and `3Fh` pass-through to standard handles `0..4` will be specified in Phase 4.
- Cycling through multiple candidates and automatic quoting of Japanese LFN names will be extended in Phase 4 (`SPEC-0007`).
