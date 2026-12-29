# SPEC-0036: Subdirectory Navigation & Listing (`3Bh`/`47h`/`4Eh`/`4Fh`/`713Bh`, Shell `CD`/`DIR`)

- Status: Implemented
- Unit: `kernel/subdir-nav`
- Paired test: `tests/boot/run_subdir_unicorn.py`

## 1. Identity

Specification for per-drive current working directory (CWD) retention, `INT 21h` directory navigation, retrieval, and subdirectory listing (`AH=3Bh`, `AH=47h`, `AX=713Bh`, `AH=4Eh`, `AH=4Fh`), as well as `CD` / `DIR` / prompt display in the built-in shell and standalone `COMMAND.COM`.

## 2. Reference evidence

- Standard `INT 21h` directory API contracts of MS-DOS 3.30 / FreeDOS / DOSBox-X:
  - `AH=3Bh` (`CHDIR`): Accepts relative/absolute paths, `.` / `..`, and drive-prefixed paths; on success updates the target drive's CWD and returns `CF=0, AX=0`; on failure returns `CF=1, AX=0003h` (Path not found).
  - `AH=47h` (`GETCWD`): Writes the CWD path of `DL=0` (current) or `1=A:, 2=B:` (without leading/trailing `\`; `""` for root) to `DS:SI` as ASCIIZ. On invalid drive returns `CF=1, AX=000Fh`.
  - `AH=4Eh` / `4Fh` (`FindFirst` / `FindNext`): Traverses the target directory's cluster chain for patterns with a directory component (e.g., `SUB\*.*`, `\SUB\*.*`, `A:\SUB\*.TXT`) or relative patterns when the CWD is a subdirectory (e.g., `*.*`).
- A trailing byte `0x5C` (`\`) as the second byte of a CP932 (DBCS) character is not treated as a path separator (per `spec-cp932.md`).

## 3. Inputs / Outputs / Return Convention

| API | Input | On Success (`CF=0`) | On Failure (`CF=1`) |
|---|---|---|---|
| `INT 21h AH=3Bh` | `DS:DX` = ASCIIZ directory path | `AX=0000h`, updates target drive's CWD | `AX=0003h` (not found / not a directory / invalid drive) |
| `INT 21h AX=713Bh` | `DS:DX` = ASCIIZ directory path | Same contract as `AH=3Bh` | Same contract as `AH=3Bh` |
| `INT 21h AH=47h` | `DL` = `0` (default) / `1` (`A:`) / `2` (`B:`), `DS:SI` = 64B buffer | `AX=0000h`, CWD ASCIIZ written to `DS:SI` (`""` for root) | `AX=000Fh` (invalid drive) |
| `INT 21h AH=4Eh` | `DS:DX` = pattern, `CX` = attributes | Writes 43B FindData to DTA (searches inside target directory) | `AX=0012h` (no match / invalid path / invalid drive) |
| `INT 21h AH=4Fh` | None | Writes next entry to DTA in same directory with same pattern | `AX=0012h` (done) |

## 4. Side Effects

- The kernel retains the following per drive (`A:`, `B:`):
  - `cwd_clusters[drv]` (`uint16_t`): `0` for root; starting cluster number for subdirectories.
  - `cwd_paths[drv]` (`char[64]`): `""` for root; `"DIR"` or `"DIR\SUB"` for subdirectories (no leading/trailing `\`, normalized to uppercase).
- Subdirectory sector scanning temporarily uses `TMP_SEG` one sector at a time and resets `tmp_cache_cl` to `0` when used.
- The prompt of the built-in shell and `COMMAND.COM` is `<drv>:\<cwd>>` (e.g., `A:\>`, `A:\SUB>`).
- Built-in shell and `COMMAND.COM` `CD` / `CHDIR` commands:
  - No argument: displays `<drv>:\<cwd>`.
  - With argument: changes directory via `AH=3Bh` (spaceless forms `CD..` / `CD\` are also accepted). Displays `Invalid directory` on failure.
- `COPY`:
  - When the destination ends with `\` or `/` (e.g., `a:\`), is only a drive specifier (e.g., `a:`), or is an existing directory, appends the source base filename to the destination directory when creating the target file.
  - If creating or writing the copy fails, displays an error message without displaying `1 file(s) copied`.
- `DIR`:
  - If the argument matches an existing directory, lists the contents of that directory.
  - If the argument is not a directory but its parent directory exists (e.g., `dir a:\config.sys`), lists only matching file entries in the parent directory instead of showing `Invalid directory` (`Invalid directory` is shown only when the parent directory itself does not exist).
- Built-in shell `DIR` command:
  - No argument: lists the current directory of the current drive.
  - With argument: lists drive specifiers (`A:`, `B:`) and subdirectory paths (e.g., `SUB`, `\`, `..`).
  - Directory entries (`attr & 0x10`) are displayed as `<DIR>`.

## 5. `UNVERIFIED`

- Hierarchical path resolution for `OPEN`/`CREAT`/`UNLINK`/`RENAME`/`MKDIR`/`RMDIR` targeting files inside subdirectories is outside the scope of this specification (follow-up task).
- Strict H/S/D/V filtering on the `FindFirst` attribute mask (`CX`) and subdirectory traversal for `714Eh`/`714Fh` are follow-up tasks.
- Error handling for deep hierarchies exceeding the 64-byte limit of `cwd_paths`.
