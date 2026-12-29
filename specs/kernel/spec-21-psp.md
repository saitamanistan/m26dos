# SPEC-0046: `INT 21h AH=26h/55h` (Create New PSP / Child PSP)

- Status: Implemented
- Unit: `kernel/int21-psp`
- Paired test: `tests/boot/run_psp_unicorn.py`

## 1. Identity

Contract for `INT 21h AH=26h` (Create New PSP) and `AH=55h` (Create Child PSP) based on MS-DOS 3.30.

## 2. Contracts

- **`INT 21h AH=26h`** (`DX` = new PSP segment):
  - Copies 256B from `cur_psp:0000` to `DX:0000`.
  - Sets `[DX:0000h]` to `CD 20` (`INT 20h`).
  - Saves IVT vectors `INT 22h` (`0000:0088`) / `INT 23h` (`0000:008C`) / `INT 24h` (`0000:0090`) into `[DX:000Ah..0015h]`.
- **`INT 21h AH=55h`** (`DX` = child PSP segment, `SI` = memory allocation limit in paragraphs):
  - Performs the same initialization as `26h`, and sets `[DX:0002h] = SI` and `[DX:0016h] = cur_psp` (parent PSP).
  - Does not change `cur_psp` without an explicit switch by the caller (`AH=50h`) (prioritizing test and existing shell safety).

## 3. `UNVERIFIED`

- Automatic switching of `cur_psp` on `55h` invocation and `JFT` inheritance reference count updates are deferred to future work.
