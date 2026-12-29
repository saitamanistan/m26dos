# SPEC-0043: `INT 21h AH=65h` (Extended Country Info) / `AX=6602h` (Set Global Code Page)

- Status: Implemented
- Unit: `kernel/int21-ext-country`
- Paired test: `tests/boot/run_ext_country_unicorn.py`

## 1. Identity

MS-DOS 3.30-based contracts for `INT 21h AX=6501h` (Get General Extended Country Information) and `AX=6601h`/`6602h` (Get/Set Global Code Page).

## 2. Contracts

- **`INT 21h AX=6601h`**: `BX = DX = cur_cp` (default `932`), `CF = 0`.
- **`INT 21h AX=6602h`** (`BX` = code page):
  - If `932` (CP932) or `437` (US), sets `cur_cp = BX, CF = 0`.
  - Unsupported code pages return `CF = 1, AX = 0001h` (`cur_cp` is unchanged).
- **`INT 21h AX=6501h`** (`ES:DI` = output buffer, `CX` = buffer length):
  - Writes up to `min(CX, 41)` bytes: `[0]=01h`, `[1..2]=38`, `[3..4]=81` (Japan), `[5..6]=cur_cp`, `[7..40]=country_info_jp` (34B), returns bytes written in `CX`, `CF = 0`.
  - Unsupported `AL` returns `CF = 1, AX = 0001h`.

## 3. `UNVERIFIED`

- Subfunctions `AL=02h/04h/05h/06h/07h` of `65h` (uppercase / collating / DBCS subtables) are targets for future extension.
