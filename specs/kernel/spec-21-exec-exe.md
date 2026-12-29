# SPEC-0028: `INT 21h AX=4B00h` MZ `.EXE` Child Process Launch

- Status: Implemented (Phase 4.17)
- Unit: `kernel/int-21-exec-exe`
- Paired test: `tests/boot/run_exec_exe_unicorn.py`

## 1. Identity

Extends `SPEC-0024` (`INT 21h AX=4B00h`) so that when a child program is an MZ `.EXE` (header starting with `5A4Dh`/`4D5Ah`), it can be relocated, loaded, executed, and returned to the parent.

## 2. Contracts

- When the first 2 bytes loaded by `AX=4B00h` are `MZ` (`5A4Dh`) or `ZM` (`4D5Ah`):
  - `image_seg = child_psp + 0x10 + e_cparhdr`
  - Applies the relocation table (`e_crlc` entries starting at `e_lfarlc`): `word [(image_seg + rel_seg):rel_off] += image_seg`
  - Child `PSP:[0x16] = exec_parent_psp`, child `PSP:[0x80]` = command line
  - Launches with `DS=ES=child_psp`, `SS:SP=(image_seg+e_ss):e_sp`, `CS:IP=(image_seg+e_cs):e_ip`
  - On child `INT 21h AH=4Ch`, restores parent's `SS:SP`, `CS:IP`, `DS`, `ES`, `BP`, `SI`, `DI`, `cur_psp`, and `mcb_next_seg`, returns with `CF=0`, and returns the child's exit code via `AH=4Dh`.
