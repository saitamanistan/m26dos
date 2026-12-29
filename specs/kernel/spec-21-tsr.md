# SPEC-0025: Terminate and Stay Resident (`INT 21h AH=31h` / `INT 27h`)

- Status: Implemented (Phase 4.14)
- Unit: `kernel/int-21-tsr`
- Paired test: `tests/boot/run_tsr_unicorn.py` (`tests/compliance/tsrchk.asm`, `tests/compliance/tsrcall.asm`)

## 1. Identity

Terminate-and-stay-resident (TSR) contract for `INT 21h AH=31h` (`KEEP`) and `INT 27h`, used by `VZ.COM` resident mode, Japanese FEPs, and similar programs.

## 2. Contracts

- **`INT 21h AH=31h`**:
  - Input: `AL` = exit code, `DX` = resident paragraph count (minimum `0x0010` = 256B for PSP)
  - Behavior:
    1. Set `last_rc = AL` (retrievable via `AH=4Dh`).
    2. Shrink the current `cur_base_psp` MCB size to `DX` paragraphs (`'M'`).
    3. Advance `cur_base_psp` to `cur_base_psp + DX` so subsequent `.COM` / `.EXE` programs do not overwrite the resident region.
    4. Return to the shell loop (clamped at `mcb_limit_seg` if exceeding `mcb_limit_seg`).
- **`INT 27h`**:
  - Input: `DX` = resident byte count (from start of `CS`)
  - Behavior: Set `DX = (DX + 15) >> 4`, `AL = 0`, and terminate-and-stay-resident identically to `INT 21h AH=31h`.
- **`INT 21h AH=34h` (`Get InDOS Flag Address`)**:
  - Output: `ES:BX` = pointer to `InDOS` flag (1 byte, `CS:indos_flag`).
  - Always `0` outside DOS (incrementing/decrementing on `int21_handler` re-entry will be extended when all `iret` exits are unified / `UNVERIFIED`).

## 3. `UNVERIFIED`

- Exact behavior for closing vs. keeping open handles of a TSR program after `AH=31h` will be sorted out in Phase 5.
- Parent MCB chain relinking when a child process (via `AX=4B00h`) calls `AH=31h` and returns to its parent will be extended in Phase 5.
