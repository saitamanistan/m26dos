# SPEC-0001: MVP Scope & Overall Architecture (M1)

- Status: Draft
- Target: Minimal OS that boots on `PC98-clean-bios` and runs `COMMAND.COM`
- References: FreeDOS(98) / FreeDOS / DOSBox-X / `PC98-clean-bios` (clean-room reference)

## 1. Purpose & Scope

For Milestone 1 (M1 / MVP), establish a minimal configuration from **boot through launching `COMMAND.COM` and basic operations**.
At this stage, support the following as **initial requirements (mandatory for M1)**:

- **Japanese filenames** (Shift_JIS / CP932 based, handling DBCS lead bytes and the second-byte `0x5C` issue)
- **VFAT** (long filename entries on FAT12 / FAT16 volumes)
- **Long Filenames (LFN)** (create, enumerate, search, open, delete, rename, and directory operations via the `INT 21h AX=71xxh` API family)
- **VZ editor working as the default editor** (launch, load/edit/save Japanese text, and return to `COMMAND.COM` on exit)
- **Interactive features in `COMMAND.COM`** (command history, command/filename completion, line editing; supporting Japanese and LFN completion)

### Out of Scope for M1 (Later Milestones)

- FAT32 (to be added via a separate SPEC when needed)
- Full MS-DOS compatibility for every `INT 21h` call / undocumented internal structures (start with the minimal subset needed for SFT/CDS/DPB, etc.)
- Advanced `CONFIG.SYS` options, TSR compatibility, EMS/XMS, networking
- Full shell batch control syntax (`FOR`, `IF`, `GOTO`, etc. will be extended after the minimal M1 configuration)

## 2. Boot Sequence (Overview)

```text
[PC98-clean-bios]
       │  Load & execute boot sector (IPL)
       ▼
[IPL (boot)]
       │  Search & load kernel from FAT12/16 root directory
       ▼
[Kernel (IO/DOS unified or 2-stage)]
       │  Initialize PC-98 interrupts / console / disk
       │  Initialize DBCS table (CP932)
       │  Initialize FAT12/16 + VFAT/LFN filesystem
       │  Register INT 21h / INT 20h etc. handlers
       │  Build initial MCB / PSP
       ▼
[COMMAND.COM]
       │  Display prompt & accept input
       │  Execute built-in commands / external programs (.COM / .EXE)
```

## 3. M1 Components & Related Specifications

| SPEC | Title | Role |
|---|---|---|
| `SPEC-0001` | MVP Scope & Overall Architecture | This document (overall architecture, boot flow, M1 boundaries) |
| `SPEC-0002` | Boot / IPL & `PC98-clean-bios` Assumptions | PC-98 disk boot conventions, BIOS calls used, memory map |
| `SPEC-0003` | Core Kernel, Memory Management & Process Execution | `MCB`, `PSP`, `EXEC (4Bh)`, `EXIT (4Ch)`, minimal `INT 21h` |
| `SPEC-0004` | Japanese (CP932 / DBCS) Character Processing | DBCS table (`AX=6300h`), path parsing (`0x5C` issue), UTF-16 ⇔ CP932 conversion |
| `SPEC-0005` | FAT12/16 & VFAT / LFN Filesystem | Disk layout, LFN entry read/write, SFN generation, `INT 21h AX=71xxh` |
| `SPEC-0006` | Basic Devices & Console I/O | `CON`, `NUL`, PC-98 text VRAM / keyboard / Kanji display integration |
| `SPEC-0007` | Minimal `COMMAND.COM` | Interactive shell, line editing / history / completion, basic built-in commands, external command launch, LFN & Japanese support |

## 4. Design Assumptions for Japanese / VFAT / LFN

1. **Internal Representation & Encoding Boundary**:
   - LFNs in VFAT directory entries are stored in **UTF-16LE (UCS-2 compatible)**.
   - Multibyte strings for DOS APIs (`INT 21h`) and `COMMAND.COM` I/O use **CP932 (Shift_JIS)**.
   - Place the `UTF-16LE ⇔ CP932` conversion layer as an independent module inside the kernel so conversions and boundary cases can be verified upfront via host-side unit tests.
2. **DBCS Safety**:
   - Path separator `\` (`0x5C`), wildcard, and uppercasing checks must always scan from the start of the string tracking DBCS lead bytes (never misidentify second-byte `0x5C` in characters like `表`, `ソ`, or `能` as a path separator).
   - `INT 21h AX=6300h` returns the CP932 lead-byte ranges (`0x81-0x9F`, `0xE0-0xFC`).
3. **SFN Compatibility**:
   - When creating an LFN entry, generate the corresponding 8.3 short filename (SFN) and checksum per specification, resolving collisions with suffixes (`~1`, `~2`, ...).
   - The same file must be accessible from both standard `INT 21h` file APIs (SFN) and `AX=71xxh` (LFN).

## 5. Acceptance Criteria (M1 Exit Criteria)

- [ ] Boots from a disk image on `PC98-clean-bios` and displays the `COMMAND.COM` prompt via the kernel.
- [ ] In `COMMAND.COM`, directories containing Japanese and long filenames (e.g., `日本語テストファイル名.txt`, `very long filename with spaces.txt`) can be listed via `DIR`, etc.
- [ ] Filenames and directory names containing characters with `0x5C` as the second byte (e.g., `表`, `ソ`) can be created, referenced, and deleted without malfunction.
- [ ] `INT 21h AX=71xxh` (LFN API) supports creating, finding, opening, reading/writing, renaming, and deleting files and directories.
- [ ] Generated FAT12/16 + VFAT images pass inspection in external tools / DOSBox-X without corrupted LFN entries or checksums.
- [ ] `COMMAND.COM` supports command history (↑/↓), Tab completion (commands, Japanese/LFN filenames, quoting paths containing spaces), and basic line editing (←/→/BS/DEL/Home/End).
- [ ] Minimal external `.COM` programs can be executed from `COMMAND.COM` and return to the prompt upon normal exit.
- [ ] **VZ editor** launches as the default editor, loads/edits/saves Japanese text, and returns to the `COMMAND.COM` prompt on exit (ideally also supports launching from `MC98`).

## 6. Related Projects & Environment

- See [docs/references.md](../docs/references.md) for reference repositories and local paths.
- **Candidate Build Toolchain**: Open Watcom V2 (shared with `pc98-clean-bios` / `mc98`), NASM, etc.
- **Disk Image Creation**: Can use `pc98-disk` (https://github.com/saitamanistan/pc98-disk)
- **Verification Environment**: Test tools and Unicorn execution environment (`pc98-cli` / `pc98-gui`) from `pc98-clean-bios` (https://github.com/saitamanistan/pc98-clean-bios)

## 7. Open Decisions (To Be Finalized Next)

- **M1 Boot Media**: Prioritize FDD (2HD 1.25MB) or also include HDD (HDI)?
- **M1 `COMMAND.COM`**: Build our own clean-room minimal `COMMAND.COM`, or also verify existing `COMMAND.COM` compatibility?
- **UTF-16 ⇔ CP932 Mapping Table**: Support all CP932 characters upfront, or start with core ranges + fallbacks in M1 tests and expand incrementally?
- **VZ Editor Version & Placement**: Which VZ version (`VZ.COM` / config files) to test with, and `PATH` / environment variable conventions (e.g., `EDITOR`)?
