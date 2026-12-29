# SPEC-0042: `INT 21h AH=38h` (Japan Country Info) / `AH=59h` (Extended Error Details)

- Status: Implemented
- Unit: `kernel/int21-country-exterr`
- Paired test: `tests/boot/run_country_exterr_unicorn.py`

## 1. Identity

MS-DOS 3.30-based contracts for `INT 21h AH=38h` (Get Country Info — Japan `81`) and `AH=59h` (Extended Error Info `BH`/`BL`/`CH` class classification).

## 2. Contracts

- **`INT 21h AX=3800h`** (`DS:DX` = 34B buffer):
  - Output: `AX=81, BX=81, CF=0`
  - Main table fields:
    - `+0x00` (`word`): Date format = `2` (YY/MM/DD)
    - `+0x02` (`5B`): Currency symbol = `'\'` (`0x5C`) + NUL-padded
    - `+0x07` (`2B`): Thousands separator = `','`, `0`
    - `+0x09` (`2B`): Decimal separator = `'.'`, `0`
    - `+0x0B` (`2B`): Date separator = `'/'`, `0`
    - `+0x0D` (`2B`): Time separator = `':'`, `0`
    - `+0x0F` (`byte`): Currency format = `0`
    - `+0x10` (`byte`): Currency decimal digits = `0`
    - `+0x11` (`byte`): Time format = `1` (24-hour)
    - `+0x16` (`2B`): Data list separator = `','`, `0`
- **`INT 21h AH=59h`** (`BX = 0`):
  - `AX = last_err_ax`
  - Returns `BH` (Error Class) / `BL` (Suggested Action) / `CH` (Locus) according to the error code (e.g., `0002h`/`0003h` → `BH=08h, BL=03h, CH=02h`).

## 3. `UNVERIFIED`

- On real PC-98 MS-DOS 3.3C hardware, the `BH` (OEM byte) value of `AH=30h` and the `case-map` function pointer (`+0x12..+0x15`) of `38h` are unverified.
