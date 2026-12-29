# SPEC-0039: `INT 21h AH=49h` (MCB Memory Free & Tail Rewind Reclamation)

- Status: Implemented
- Unit: `kernel/int21-mcb-free`
- Paired test: `tests/boot/run_mcb_free_unicorn.py`

## 1. Identity

Contract for tracking allocated blocks, freeing them, and reclaiming contiguous freed tail space in `INT 21h AH=49h` (Free Memory Block) based on MS-DOS 3.30.

## 2. Contracts

- Records `(seg, paras)` allocated via `AH=48h` in an in-kernel table (`MCB_SLOTS = 16`).
- `AH=49h` (`ES` = target segment to free):
  - When a recorded block matches, marks it as freed (`used = 0`).
  - As long as a freed block exists at the tail satisfying `seg + paras == mcb_next_seg`, rewinds `mcb_next_seg` so the space can be reused (preventing memory exhaustion under reverse-order frees or repeated `alloc`/`free` loops).
  - For compatibility, even if `ES` is not in the recorded table, returns `AX=0, CF=0` per the existing minimal contract.

- `AH=4Ah` (`ES` = target segment, `BX` = new size in paragraphs):
  - When `ES == cur_psp` (or top-level `PSP_SEG`), if `ES + BX` does not overflow 16 bits and is `<= mcb_limit_seg`, sets `mcb_next_seg = ES + BX`, updates MCB header `[ES-1:0003h]` to `BX`, and returns `CF=0`. On overflow/exceeding limit, returns `CF=1, AX=0008h, BX=max(0, mcb_limit_seg - ES)`.
  - When `ES` matches an in-use entry in `mcb_alloc_tab`:
    - If it is the tail block (`seg + old_paras == mcb_next_seg`), updates `paras` and `mcb_next_seg` after checking `mcb_limit_seg`. On exceeding limit, returns `CF=1, AX=0008h, BX=max(0, mcb_limit_seg - seg)`.
    - If it is a non-tail block and `BX > old_paras`, returns `CF=1, AX=0008h, BX=old_paras` (`BX <= old_paras` returns `CF=0`).
  - For an unknown segment where `ES + BX` overflows or exceeds `mcb_limit_seg`, returns `CF=1, AX=0008h, BX=max(0, mcb_limit_seg - ES)`.
- Clears `mcb_alloc_tab` on top-level process launch (`reset_proc_state`) so leftover slots from a previous process do not interfere with `AH=49h` rewinding.
- After loading an MZ `.EXE` (`try_exec_exe` / `AX=4B00h`), initial `mcb_next_seg` is the maximum of `exec_seg`, `exec_seg + e_minalloc`, and `exe_ss + ceil(exe_sp / 16)` (capped at `mcb_limit_seg`) (Issue #71).

## 3. `UNVERIFIED`

- Splitting intermediate free blocks and arbitrary-order free lists (standard `'M'`/`'Z'` MCB chain traversal) will be expanded in the next stage together with `INT 21h AH=52h` (SYSVARS first MCB).
