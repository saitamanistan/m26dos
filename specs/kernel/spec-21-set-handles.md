# SPEC-0044: `INT 21h AH=67h` (Set Maximum Handle Count)

- Status: Implemented
- Unit: `kernel/int21-set-handles`
- Paired test: `tests/boot/run_set_handles_unicorn.py`

## 1. Identity

Minimal contract for `INT 21h AH=67h` (Set Handle Count) based on MS-DOS 3.30.

## 2. Contracts

- Input: `BX` = requested handle count
- Behavior:
  - `BX <= FTAB_MAX_HDL` (`20`): `CF = 0` (success)
  - `BX > FTAB_MAX_HDL`: `CF = 1, AX = 0004h` (limit exceeded)

## 3. `UNVERIFIED`

- Dynamic JFT relocation beyond `20` handles (extending the caller's PSP) is deferred to future work.
