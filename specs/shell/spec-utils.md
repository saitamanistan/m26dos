# SPEC-0034: External Utilities (`MEM.COM` / `CHKDSK.COM` / `SYS.COM` / `FORMAT.COM`)

- Status: Implemented (Stage 1)
- Unit: `shell/utils`
- Paired test: `tests/boot/run_utils_unicorn.py`

## 1. Identity

Standalone `.COM` utilities located in `src/utils/` (`org 0x0100`). Built by `tools/build_boot.py` / `tools/build_hdd.py` and placed in the image root.

## 2. Commands

| Command | API Used | Behavior |
|---|---|---|
| `MEM.COM` | `INT 21h 48h`, `INT 2Fh 4300h/4310h` + XMS `08h`, `INT 67h 42h` | Displays free conventional / XMS / EMS memory (KB) |
| `CHKDSK.COM` | `INT 21h 19h`, `36h`, `1Ah`, `4Eh`/`4Fh` | Displays total capacity, free space (KB), and file count of the current drive |
| `SYS.COM <drv:>` | `INT 21h 3Dh/3Fh/3Ch/40h/3Eh` | Prints `Usage: SYS <drive:>` if no argument. Copies `KERNEL.SYS` / `COMMAND.COM` to the target drive |
| `FORMAT.COM <drv:>` | `INT 21h 19h`, PC-98 `INT 1Bh` | Prints `Usage: FORMAT <drive:>` if no argument. Guards against formatting the current drive with `Cannot format current drive` |

## 3. `UNVERIFIED`

- Writing the LBA 0 boot sector (IPL) on the target drive by `SYS.COM` is Stage 2.
- Physical track formatting (`INT 1Bh AH=0Dh`) and full-sector bad-block checking in `FORMAT.COM` are Stage 2.
- Cross-linked cluster detection and orphaned cluster recovery in `CHKDSK.COM` are Stage 2.
