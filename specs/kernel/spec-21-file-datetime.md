# SPEC-0038: `INT 21h AH=57h` (Get/Set File Date and Time)

- Status: Implemented
- Unit: `kernel/int21-file-datetime`
- Paired test: `tests/boot/run_file_datetime_unicorn.py`

## 1. Identity

MS-DOS 3.30-based contracts for `INT 21h AX=5700h` (Get File Date and Time) and `AX=5701h` (Set File Date and Time).

## 2. Contracts

| AX | Function | Inputs | On Success (`CF=0`) | On Failure (`CF=1`) |
|---|---|---|---|---|
| `5700h` | Get File Date/Time | `BX` = handle | Returns `CX` = time (`+22`), `DX` = date (`+24`) from the directory entry on the target handle's drive | Invalid handle: `AX=0006h` |
| `5701h` | Set File Date/Time | `BX` = handle, `CX` = time, `DX` = date | Updates `+22` / `+24` of the directory entry on the target handle's drive and marks the corresponding root sector dirty (flushes immediately on cross-drive) | Invalid handle: `AX=0006h` / Unknown `AL`: `AX=0001h` |

## 3. `UNVERIFIED`

- Tracking `dir_idx` for files inside subdirectories will be extended alongside subdirectory support for `3Ch`/`3Dh` (Issue #5).
- Date/time value validation in `5701h` and automatic update rules on `CLOSE` are unverified.
