# SPEC-0032: Standalone `COMMAND.COM` (Pure `INT 21h` Shell Separation Stage 1)

- Status: Implemented
- Unit: `shell/command-com`
- Paired test: `tests/boot/run_command_com_unicorn.py`

## 1. Identity

Standalone executable `COMMAND.COM` (`.COM` format, `org 0x0100`) separated from `KERNEL.SYS`. Uses no kernel-private symbols and operates exclusively through standard `INT 21h` APIs.

## 2. Entry / Boot Integration

- `tools/build_boot.py` / `tools/build_hdd.py` assemble `src/shell/command.asm` into `build/COMMAND.COM` and place it at `/COMMAND.COM` in the image root.
- **Direct launch**: `A:\>command` (`EXIT` returns to the parent shell).
- **Boot shell configuration**: Specifying `SHELL=COMMAND.COM` in `CONFIG.SYS` launches `COMMAND.COM` via `INT 21h AX=4B00h` after kernel initialization.
- **Backward compatibility**: When `SHELL=` is omitted, the existing built-in kernel shell is used, maintaining full compatibility with existing tests that assume a fixed `PSP_SEG=0080h`.

## 3. Built-in Commands (pure `INT 21h`)

| Command | API Used | Behavior |
|---|---|---|
| `VER` | `AH=30h`, `09h` | Prints `m26dos COMMAND.COM 0.1.1` |
| `ECHO <text>` | `AH=02h`/`09h` | Outputs arguments verbatim + newline |
| `DIR` | `AH=4Eh`/`4Fh`, `19h` | Lists current drive root directory (filenames and sizes) |
| `TYPE <file>` | `AH=3Dh`/`3Fh`/`3Eh` | Outputs file contents to stdout |
| `DATE` | `AH=2Ah` | Displays `YYYY-MM-DD` (via PC-98 `INT 1Ch` RTC) |
| `TIME` | `AH=2Ch` | Displays `HH:MM:SS` (via PC-98 `INT 1Ch` RTC) |
| `A:` / `B:` | `AH=0Eh` | Switches current drive |
| `EXIT` | `AH=4Ch` | Exits with `AL=00h` and returns to parent |
| `<external command>` | `AX=4B00h` | Executes `.COM` / `.EXE` (prints `Bad command or file name` if not found) |

## 4. `UNVERIFIED`

- Batch file (`.BAT`) execution from `COMMAND.COM`, redirection (`>` / `<`), pipes (`|`), environment variable expansion (`%VAR%`), and history/Tab completion are Stage 2+.
- Switching `COMMAND.COM` to be the default boot shell will happen after all tests are made independent of `PSP_SEG`.
