# SPEC-0010 (Phase 3.9): Minimal `CONFIG.SYS` & `AUTOEXEC.BAT` Support

- Status: Implemented (Phase 3.9 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/config-autoexec`
- Paired test: `tests/boot/run_config_autoexec_unicorn.py`

## 1. Identity

Specification for loading `CONFIG.SYS` and `AUTOEXEC.BAT` from the root directory at boot to configure system settings (particularly disabling switches via `XMS=OFF` / `EMS=OFF`) and automatically execute startup commands.

## 2. Contracts

### 2.1 `CONFIG.SYS`
- Immediately after boot (before displaying the banner), reads `CONFIG.SYS` from the root directory (up to 4096 bytes; if absent, continues with defaults).
- Line delimiters are `CR/LF` or `LF`. Blank lines, leading whitespace, and `REM` / `;` comment lines are ignored. Keys and values are case-insensitive.
- Supported directives (Phase 3.9):
  | Directive | Default | Behavior |
  |---|---|---|
  | `XMS=ON` / `XMS=OFF` | `ON` (when `EXPMMSZ > 0`) | When `OFF`, `INT 2Fh AX=4300h` does not return `AL=80h` (disables XMS) |
  | `EMS=ON` / `EMS=OFF` | `ON` | Holds flag `cfg_ems` (for future `INT 67h` integration) |
  | `FILES=N` | `20` | Holds configured value in `cfg_files` |
  | `BUFFERS=N` | `20` | Holds configured value in `cfg_buffers` |
  | `DEVICE=<path> [args]` / `DEVICEHIGH=<path> [args]` | None | Loads and installs the specified `.SYS` device driver as resident after `CONFIG.SYS` parsing completes (up to 4 drivers). `DEVICEHIGH=` places the driver into the built-in UMB pool (`EMS=ON`: `D000:0000..D7FF:FFFF` 32KB, `EMS=OFF`: `C000:0000..D7FF:FFFF` 96KB, detected via 4KB-unit RAM probing) if it fits, and shrinks it to `break_addr` after `INIT` (falling back to conventional memory if it does not fit). When placed in conventional memory, allocates immediately below `mcb_limit_seg` (64KB for >= 32KB, file size + 8KB for < 32KB). Calls `INIT (0x00)` with `DS=dev_load_seg` and links immediately after the `NUL` device header in `SYSVARS`. On error or zero resident size (`break == load_seg:0000`), restores the allocated region and does not link. Places a minimal PC-98 `IO.SYS`-compatible `CON` device header (`next_seg=0060h`, `retf` stub) at `0060:0120` (physical `0720h`), and after all drivers are loaded, if a `CON     ` character device is registered, calls 0-byte `OUTPUT (cmd=8)` 12 times to trigger deferred initialization (e.g., 2nd-stage `INT 6Fh` hook in `ATOK6A.SYS`). |

### 2.2 `AUTOEXEC.BAT`
- Immediately after displaying the banner and free memory, and before entering the interactive `A:\>` loop, reads `AUTOEXEC.BAT` from the root directory (up to 4096 bytes; if absent, proceeds directly to `A:\>`).
- Executes each line sequentially via `exec_command`.
- `@` prefixes (such as `@ECHO OFF`) and `REM` comment lines are ignored.

## 3. `UNVERIFIED`

- `DOS=LOW` (pre-relocator control), `INSTALL=`, `PATH=` / `SET=` (environment variable table), `ECHO OFF` state control, and `IF` / `FOR` / `GOTO` batch syntax will be implemented in later phases.
- `INT 21h AX=5802h/5803h` (linking UMBs into the MCB chain), the `LH` command, and `INT 21h` file I/O routing via character device drivers will be implemented in later phases.
