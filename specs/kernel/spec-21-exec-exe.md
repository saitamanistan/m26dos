# SPEC-0028: `INT 21h AX=4B00h` MZ `.EXE` Child Process Launch

- Status: Implemented (Phase 4.17)
- Unit: `kernel/int-21-exec-exe`
- Paired test: `tests/boot/run_exec_exe_unicorn.py`

## 1. Identity

Extends `SPEC-0024` (`INT 21h AX=4B00h`) so that when a child program is an MZ `.EXE` (header starting with `5A4Dh`/`4D5Ah`), it can be relocated, loaded, executed, and returned to the parent.

## 2. Contracts

- When the first 2 bytes loaded by `AX=4B00h` (or shell `try_exec_exe`) are `MZ` (`5A4Dh`) or `ZM` (`4D5Ah`):
  - `image_seg = child_psp + 0x10` (standard MS-DOS contract: `PSP:0100` is offset `0` of the load module; required by PKLITE-style stubs with `e_cs = FFF0h, e_ip = 0100h` that address the load module via `DS:01xx`)
  - Applies the relocation table (`e_crlc` entries starting at `e_lfarlc`): while the header is still in place at `image_seg`, patch `word [(image_seg + e_cparhdr + rel_seg):rel_off] += image_seg`
  - Strips the `e_cparhdr`-paragraph MZ header by shifting the load module down from `image_seg + e_cparhdr` to `image_seg` (paragraph-by-paragraph copy, safe for >64 KB EXEs)
  - Note: compute `calc_mz_mcb_next` before stripping the header (since it reads `e_minalloc` from `es:0x0A`)
  - Child `PSP:[0x16] = exec_parent_psp`, child `PSP:[0x80]` = command line
  - Launches with `DS=ES=child_psp`, `SS:SP=(image_seg+e_ss):e_sp`, `CS:IP=(image_seg+e_cs):e_ip`
  - On child `INT 21h AH=4Ch`, restores parent's `SS:SP`, `CS:IP`, `DS`, `ES`, `BP`, `SI`, `DI`, `cur_psp`, and `mcb_next_seg`, returns with `CF=0`, and returns the child's exit code via `AH=4Dh`.
