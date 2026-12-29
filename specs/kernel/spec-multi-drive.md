# SPEC-0019: Dual FDD (`A:` / `B:`) Drive Switching

- Status: Implemented (Phase 4.8)
- Unit: `kernel/multi-drive`
- Paired test: `tests/boot/run_int21_batch_unicorn.py` (`drives(0Eh) == 2`)

## 1. Identity

Minimal drive selection, `INT 1Bh` unit switching, and shell prompt integration for a dual PC-98 2HD FDD configuration (`A:` = FD0 / `0x90`, `B:` = FD1 / `0x91`).

## 2. Contracts

| Function | Input | Expected Result |
|---|---|---|
| `INT 21h AH=0Eh` | `DL=drive` (`0=A:`, `1=B:`) | If `DL < 2`, sets `cur_drive = DL`, invalidates cluster cache, and updates `msg_prompt`. Return value: **`AL=2`** |
| `INT 21h AH=19h` | — | `AL=cur_drive` (`0=A:`, `1=B:`) |
| `INT 21h AH=4Eh` / `4Fh` | `DS:DX` = path (e.g., `"B:\*.*"`, `"b:\*.*"`) | If prefixed with `"X:"`, temporarily searches the target drive (`0=A:`, `1=B:`) without modifying `cur_drive` or `msg_prompt`, and carries `ff_drive` over to `4Fh`. If `X:` is `C:` or later, or target drive read fails, returns `CF=1, AX=0012h` |
| `INT 21h AX=714Eh` / `714Fh` | `DS:DX` = path (e.g., `"B:\*.*"`, `"b:\*.*"`) | If prefixed with `"X:"`, temporarily searches the target drive without modifying `cur_drive` or `msg_prompt`, and carries `lfn_ff_drive` over to `714Fh`. If `X:` is `C:` or later, or target drive read fails, returns `CF=1, AX=0012h` |
| `INT 21h AH=43h` | `DS:DX` = path (e.g., `"B:\"`) | If prefixed with `"X:"`, temporarily references the target drive to determine attributes (`cur_drive` is not changed). If `X:` is `C:` or later, or read fails, returns `CF=1` |
| `INT 21h AH=3Ch`/`3Dh`/`5Bh`/`5Ah` | `DS:DX` = path, handle ops (`3Fh`/`40h`/`42h`/`3Eh`/`68h`) | Stores the drive number at create/open time in the handle, and executes subsequent `3Fh`/`40h`/`42h`/`3Eh`/`68h` operations against **that handle's drive** even if `cur_drive` has switched to another drive (restores `cur_drive` on completion) |
| `alloc_free_cluster` | `cur_drive=1` (2HD FDD `B:`) | Even when booted from HDD, searches for free FAT12 clusters within the 2HD default maximum cluster count (`1223`) |
| `fd_read_sectors` / `fd_write_sectors` | — | `cur_drive=0` → `boot_dev` (`0x90`), `cur_drive=1` → `0x91` (FD1, or `0x90`/FD0 when booted from HDD) |
| Shell `A:` / `B:` | Uppercase or lowercase accepted | Switches `cur_drive` and changes prompt to `A:\>` / `B:\>` |

## 3. `UNVERIFIED`

- Detailed DOS extended error codes (`INT 24h` / `AX=000Fh` vs `0012h` / `0003h`) when an FD is not inserted or a nonexistent drive is specified are left for future work.
- Cross-subdirectory moves with `INT 21h AH=56h` (`RENAME`) are left for future work.
