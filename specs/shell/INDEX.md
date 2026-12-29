# Shell & Minimal Commands / Tools Index (`specs/shell/INDEX.md`)

List and priority of `COMMAND.COM` built-in commands and minimal external commands (MS-DOS tools) planned for `m26dos`.
Detailed specifications for each command are written as individual sheets (e.g., `spec-cmd-dir.md`, `spec-tool-format.md`) before implementation, following test-first (Red → Green).

## Priority Legend

- **P0 (M1 Required)**: Essential for boot → `COMMAND.COM` and basic Japanese / VFAT / LFN operations
- **P1 (M1+ / Practical Minimum)**: Strongly useful for OS self-hosting (formatting, system transfer, memory/FS inspection) and VZ / MC98 workflows
- **P2 (3.3 Compat)**: Convenience commands equivalent to MS-DOS 3.30
- **M2+ (6.2 Target)**: Added incrementally toward MS-DOS 6.2 parity

All statuses are currently **Absent** (not yet implemented).

---

## 1. `COMMAND.COM` Interactive Features

| Feature | Priority | Description |
|---|---|---|
| Line Editing | P0 | `←`/`→`/`BS`/`DEL`/`Home`/`End` (respecting DBCS 2-byte boundaries) |
| Command History | P0 | Recall via `↑`/`↓`, consecutive duplicate suppression, bounded ring buffer |
| Tab Completion | P0 | Built-in/external command names, Japanese & LFN filenames, auto-quoting paths with spaces, cycling candidates |
| Environment Variables | P0 | `PATH`, `COMSPEC`, `PROMPT`, `EDITOR` (defaults to `VZ` integration) |
| Redirection / Pipes | P1 | `>`, `>>`, `<` (minimal); `|` is P1–P2 for use with `MORE`, etc. |

---

## 2. `COMMAND.COM` Built-in Commands

| Command | Priority | Notes |
|---|---|---|
| `DIR` | P0 | Japanese / LFN display; `/W`, `/P`, `/A`, `/S` added incrementally |
| `CD` (`CHDIR`) | P0 | Japanese / LFN paths, `0x5C` characters (`表`/`ソ`, etc.) supported |
| `MD` (`MKDIR`) | P0 | Create LFN directories |
| `RD` (`RMDIR`) | P0 | Remove LFN directories |
| `TYPE` | P0 | Display Japanese text (LFN supported) |
| `COPY` | P0 | Single and multi-file copy, LFN supported |
| `DEL` (`ERASE`) | P0 | Wildcards and LFN supported |
| `REN` (`RENAME`) | P0 | LFN rename supported |
| `ECHO` | P0 | Message output / ON/OFF |
| `CLS` | P0 | Clear PC-98 text screen |
| `VER` | P0 | Display `m26dos` version |
| `EXIT` | P0 | Exit shell |
| `PATH` | P0 | Display or set external command search path |
| `SET` | P0 | Display, set, or remove environment variables |
| `PROMPT` | P0 | Prompt format (`$p$g`, etc.) |
| `DATE` / `TIME` | P1 | Integrates with `INT 21h AH=2Ah..2Dh` |
| `VOL` | P1 | Display volume label and info |
| `PAUSE` / `REM` | P1 | Minimal batch execution helpers |
| `IF` / `FOR` / `GOTO` / `SHIFT` / `CALL` | M2+ | Batch control syntax |
| `VERIFY` / `TRUENAME` / `CHCP` / `LH` | M2+ | MS-DOS 3.3–6.2 compatibility extensions |

---

## 3. External Commands / Minimal MS-DOS Tools

During development and CI, use host-side `pc98-disk` to build disk images.
Toward standalone self-hosting and real-hardware operation, implement the following external commands incrementally:

| Command | Priority | Role / Notes |
|---|---|---|
| `SYS` | P1 | Write boot sector (IPL/VBR, preserving BPB) and transfer kernel + `COMMAND.COM` |
| `FORMAT` | P1 | FAT12/16 format (PC-98 2HD 1024B/sec, 2DD, 2HC, etc.), `/S` invokes `SYS`-equivalent |
| `MEM` | P1 | Display conventional memory usage and free memory from MCB chain (useful for VZ / MC98 verification) |
| `ATTRIB` | P1 | Display/change attributes (`R`/`H`/`S`/`A`) with LFN support |
| `CHKDSK` | P1 | Inspect FAT12/16 and **VFAT/LFN checksums and orphaned entries** (also useful for LFN QA) |
| `MORE` | P2 | Pagination supporting Japanese 80×25 |
| `MOVE` | P2 | Move files/directories (LFN supported) |
| `XCOPY` | P2 | Recursive subdirectory copy (LFN supported) |
| `FDISK` | P2 | Display/create PC-98 partition table (required for self-contained HDD boot setup) |
| `TREE` / `LABEL` / `FC` / `FIND` / `SORT` / `DELTREE` | M2+ | Added incrementally toward MS-DOS 6.2 parity |

> **About the Editor**: The default editor is the external **VZ editor** (excluded from this repository as a commercial binary). Configure it to be launchable via the `EDITOR` environment variable and from `COMMAND.COM` / `MC98`.

---

## 4. `UNVERIFIED` / Design Notes

- Whether `FORMAT` performs physical 2HD formatting (FDD controller operations) or starts with logical formatting (initializing BPB/FAT/Root on pre-formatted media) is **undecided** (logical format first is recommended for M1).
- How `SYS` obtains the IPL binary to write (embedded in `SYS.COM` vs separate file) will be decided after finalizing `SPEC-0002` (Boot / IPL).
