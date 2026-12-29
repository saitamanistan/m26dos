# SPEC-0020: `.COM` / `.EXE` Program Loader Contract

- Status: Implemented (Phase 4.9)
- Unit: `kernel/exec-loader`
- Paired test: `tests/boot/run_exec_contract_unicorn.py`

## 1. Identity

Contract for loading `.COM` and MZ `.EXE` programs launched from the shell, initializing the PSP, and resetting process state.

## 2. Contracts

| Item | Contract |
|---|---|
| `PSP:[0x80]` command-line arguments | If shell `[arg_ptr]` is empty, `len=0, [0x81]=0Dh`. If non-empty, prepend one `' '` character, copy up to 125 characters, and append `0Dh` (`len = 1 + n`, max 126 total). |
| DTA reset | On each `.COM` / `.EXE` launch, initialize `dta_seg = PSP_SEG`, `dta_off = 0x0080`. |
| `ftab` (file handle table) release | Before launching a program (or upon termination return), free all 4 `ftab` slots (handles `5..8`) to prevent exhaustion from unclosed handles in a previous program. |
| `mcb_next_seg` reset | On `.COM` launch, reset `mcb_next_seg = PSP_SEG + 0x1001` (ensuring the 1-paragraph child MCB header does not collide with the parent `.COM` stack at `PSP_SEG:FFFx`). On `.EXE` launch, reset to the load end `exec_seg`. |
| `exec_seg` upper-bound check | For each cluster read, using the actual cluster paragraph count (FDD: `0x40`, HDD: `disk_spc * 32`), if `exec_seg + cluster_paras > mcb_limit_seg` is detected, abort loading and return `CF=1` (preventing corruption of `FAT_SEG` and beyond). |
| MZ load size validation (Issue #63) | In `try_exec_exe` and `INT 21h AH=4Bh` MZ launch, verify that `loaded_paras = exec_seg - load_base` satisfies the minimum header size, `e_cparhdr`, and the image paragraph count required by `e_cp`/`e_cblp`. If insufficient or corrupt, do not relocate or jump, and return an error (`CF=1`; `AX=000Bh` for `AH=4Bh`). |
| `MZ` auto-detection on `.COM` extension | If the first 2 bytes of a `.COM` file are `MZ` (`5A4Dh`) or `ZM` (`4D5Ah`), relocate and launch it as an MZ `.EXE`. |
| `PSP:[0x02]` / `PSP:[0x16]` / MCB | Set `PSP:[0x02] = mcb_limit_seg`, `PSP:[0x16] = PSP_SEG`, and a 16B MCB at `PSP_SEG-1` (`'Z'`, owner=`PSP_SEG`, size=`mcb_limit_seg - PSP_SEG`). |

## 3. `UNVERIFIED`

- Allocation of `PSP:[0x2C]` environment segment (`COMSPEC=...`, etc.) will be addressed in Phase 5.
- Child process launch via `INT 21h AH=4Bh` (`EXEC` API) and parent-child MCB chains will be addressed in Phase 5.
- Exact memory allocation size calculation from `e_minalloc` / `e_maxalloc` will be extended in Phase 5.
