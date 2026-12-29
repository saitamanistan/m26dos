# SPEC-0024: `INT 21h AX=4B00h` (`EXEC` — Load and Execute)

- Status: Implemented (Phase 4.13)
- Unit: `kernel/int-21-exec-api`
- Paired test: `tests/boot/run_exec_api_unicorn.py` (`tests/compliance/parent.asm`, `tests/compliance/child.asm`)

## 1. Identity

Contract for an application (`MC98.EXE` / `VZ.COM` / `COMMAND.COM`, etc.) to load and execute a child program (`.COM`) via `INT 21h AX=4B00h` and return to the parent process with an exit code (`AH=4Dh`).

## 2. Contracts

- **Inputs**: `AX=4B00h`, `DS:DX`=ASCIIZ path (supports drive prefix `B:\...` / `B:...` and subdirectory paths), `ES:BX`=14-byte parameter block (`[+2]`/`[+4]`: `cmd_off:cmd_seg`)
- **Cross-drive path resolution**: When `DS:DX` includes a drive prefix or subdirectory, resolves and loads the executable from the target drive/directory via `apply_path_drive` / `resolve_sfn_parent_dir` / `find_dir_sfn_entry`, and restores the original `cur_drive` via `restore_path_drive` before returning.
- **Shell (`COMMAND.COM` / built-in shell)**: When the leading command token has no extension, tries `.COM` → `.EXE` in order and invokes `AX=4B00h` (or load-and-execute). Supports invocations with another drive or path such as `A:\>B:\MIFES`.
- **Child program not found**: `CF=1, AX=0002h` (parent is not destroyed)
- **Unsupported subfunction (`AL != 00h`)**: `CF=1, AX=0001h`
- **Normal execution (`.COM`)**:
  - Loads child PSP (256 B) + `.COM` image at parent's `mcb_next_seg` (returns error `0008h` if unresized or out of bounds).
  - Copies parent PSP into child `PSP:[0x16]` and the parameter block's command line into child `PSP:[0x80]`.
  - When the child executes `INT 20h` / `INT 21h AH=4Ch`, restores parent's `SS:SP`, `CS:IP`, `DS`, `ES`, `BP`, `SI`, `DI`, `cur_psp`, `mcb_next_seg`, `mcb_alloc_tab`, `redir_hdl_1`, `redir_hdl_2`, `dta_seg:dta_off`, returns with `CF=0`, and sets `last_rc = AL` (retrievable via `AH=4Dh`).
  - Sets the initial DTA when launching the child to `child_psp:0080h`.
  - When launching top-level `try_exec_exe`, also sets `cur_psp = PSP_SEG` just like `try_exec_com`.
- **Nesting depth**: Minimum 1 level (`exec_depth <= 1`; multi-level nesting in Phase 5).

## 3. `UNVERIFIED`

- Launching MZ `.EXE` child processes via `4B00h`, `4B01h` (load only), `4B03h` (overlay), and multi-level nesting will be extended in Phase 5.
