# SPEC-0049: `INT 21h AH=03h/04h` (AUX / RS-232C Character I/O)

- Status: Implemented
- Unit: `kernel/int21-aux`
- Paired test: `tests/boot/run_aux_unicorn.py`

## 1. Identity

Minimal contracts for `INT 21h AH=03h` (AUX single-character input) and `AH=04h` (AUX single-character output) based on MS-DOS 3.30.

## 2. Contracts

- **`INT 21h AH=03h` (AUX Input)**:
  - Output: `AL` = received byte (via PC-98 `INT 19h AH=04h`; `AL=00h` on error)
- **`INT 21h AH=04h` (AUX Output)**:
  - Input: `DL` = byte to transmit
  - Behavior: Outputs via PC-98 `INT 19h AH=03h` (`AL = DL`) and returns.

## 3. `UNVERIFIED`

- Real-hardware RS-232C baud rate initialization (`INT 19h AH=00h`), flow control, and timeout retries are unverified.
