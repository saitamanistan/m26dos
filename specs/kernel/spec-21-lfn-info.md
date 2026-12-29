# SPEC-0027: LFN Get File Info (`71A6h`) / Time Conversion (`71A7h`)

- Status: Implemented (Phase 4.16)
- Unit: `kernel/int-21-lfn-info`
- Paired test: `tests/boot/run_doschk5_unicorn.py` (source: `tests/compliance/doschk5.asm`)

## 1. Identity

Minimal contracts for `INT 21h AX=71A6h` (Get File Information By Handle) and `AX=71A7h` (DOS date/time ⇔ Win32 FILETIME conversion stub).

## 2. Contracts

- **`AX=71A6h`**:
  - Input: `BX`=handle (`0..8`), `DS:DX`=52-byte output buffer
  - Invalid/unopened handle: `CF=1, AX=0006h`
  - On success: zero-clears 52 bytes, sets `[+00h]`=attributes (`20h`/`80h`), `[+20h]`=serial (`12345678h`), `[+24h]`=low file size (`ftab.size_lo`), `[+2Ch]`=number of links (`1`), `CF=0`
- **`AX=71A7h`**:
  - `BL=00h`: `DS:SI`=FILETIME(8B) → `CX`=DOS time, `DX`=DOS date (minimal stub `0000h`/`0021h`), `CF=0`
  - `BL=01h`: `CX`=DOS time, `DX`=DOS date → `ES:DI`=FILETIME(8B zero-initialized minimal stub), `CF=0`
  - Other `BL`: `CF=1, AX=7100h`

## 3. `UNVERIFIED`

- Exact 100ns FILETIME ⇔ DOS date/time arithmetic (1980 epoch, leap years, time zones) for `71A7h` will be implemented in Phase 5.
