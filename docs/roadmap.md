# Development Policy, Phases & TODOs

`m26dos` is a clean-room MS-DOS-compatible OS that integrates our custom PC-98 compatible stack (`pc98-clean-bios` / `pc98-disk` / `mc98`).
This document outlines the development policy, phases, and TODOs up to **M1 (Boot to `COMMAND.COM`, Japanese filenames / VFAT / LFN, and VZ editor operation)**.

## 1. Development Policy

1. **Spec-Driven & Test-Driven (SDD / TDD)**
   - Always define specifications and acceptance criteria in `specs/` first, write failing tests (Red) in `tests/`, and then write the minimal implementation (Green) in `src/`.
2. **Clean-Room Boundary**
   - FreeDOS(98) (`fdkernel`) / FreeDOS / DOSBox-X are used solely to investigate behavior, ABI, and edge cases.
   - Never copy or directly translate code into `src/`; implement from scratch based solely on `specs/` ([clean-room-policy.md](./clean-room-policy.md)).
3. **Host-Side TDD First + Real-Environment (`pc98-clean-bios`) E2E**
   - Pure logic such as DBCS / UTF-16 conversion, FAT12/16, and VFAT/LFN is verified rapidly via **host-side unit tests**.
   - Boot, BIOS calls, console, `COMMAND.COM`, and VZ editor are tested by generating disk images with `pc98-disk` and running automated/interactive verification on `pc98-clean-bios` (`pc98-cli` / `pc98-gui`).
4. **Division of Responsibilities Across the Stack**
   - `pc98-clean-bios`: BIOS ROM / ITF / Unicorn execution environment (`pc98-cli`, `pc98-gui`)
   - `pc98-disk`: Disk image creation, file injection, and recipe builds (`.img`, `.fdi`, `.hdi`, `.nhd`, `.d88`)
   - `mc98`: File manager (real-application testing & VZ integration)
   - `m26dos`: IPL / kernel / VFAT+LFN / minimal `COMMAND.COM`

## 2. Development Phases (Through M1)

```mermaid
flowchart LR
    P0["Phase 0: Foundation & Toolchain"] --> P1["Phase 1: Boot / IPL"]
    P0 --> P2["Phase 2: CP932 & VFAT/LFN"]
    P1 --> P3["Phase 3: Kernel / INT 21h"]
    P2 --> P3
    P3 --> P4["Phase 4: Minimal COMMAND.COM"]
    P4 --> P5["Phase 5: VZ / MC98 Verification (M1 Complete)"]
```

### Phase 0: Infrastructure & Toolchain Setup
- **Goal**: Establish an end-to-end pipeline for building, disk image generation, testing, and booting on `pc98-cli`.
- **Key Deliverables**:
  - Toolchain policy (Open Watcom V2, etc.) and `Makefile` / build script skeleton
  - Test image creation workflow using `pc98-disk` (`tools/`)
  - Integration with host-side / `pc98-clean-bios` unit test tooling (Unicorn harness `unicorn-harness/bios/bios_harness.py`, `tests/run_tests.py` + `cases.json` format)
  - Initial Git commit

### Phase 1: Boot / IPL & `pc98-clean-bios` Integration (`SPEC-0002`)
- **Goal**: Boot the IPL from a disk image on `pc98-clean-bios`, load the kernel into memory, and output characters to the screen.
- **Key Deliverables**:
  - `SPEC-0002` (PC-98 boot conventions, memory map, BIOS calls used: `INT 18h`, `INT 1Bh`, `INT 1Ch`)
  - Minimal IPL (search and load kernel from the FAT12/16 root directory)
  - Smoke test verifying boot on `pc98-cli`

### Phase 2: Japanese (CP932 / DBCS) & FAT12/16 + VFAT/LFN (`SPEC-0004`, `SPEC-0005`)
- **Goal**: Solidify core Japanese, VFAT, and LFN logic via **host-side unit tests** (can run in parallel with Phase 1).
- **Key Deliverables**:
  - `SPEC-0004` (DBCS lead bytes, `0x5C` issue, uppercasing, UTF-16LE ⇔ CP932 conversion)
  - `SPEC-0005` (BPB / FAT12 / FAT16, LFN entry read/write, SFN generation and checksum, `~1` collision resolution, `INT 21h AX=71xxh` spec)
  - Host unit test suite (Japanese filenames, `0x5C` characters like `表`/`ソ`, long filenames, checksum validation, delete/rename/reopen)

### Phase 3: Core Kernel, Memory Management, Minimal `INT 21h` & Devices (`SPEC-0003`, `SPEC-0006`)
- **Goal**: Support file operations, memory allocation, process launch/exit, and console I/O in the kernel.
- **Key Deliverables**:
  - `SPEC-0003` (`MCB`, `PSP`, `EXEC 4Bh`, `EXIT 4Ch`, `DTA`, handle management, minimal `INT 21h` list)
  - `SPEC-0006` (`CON`, `NUL`, text VRAM / keyboard / Kanji output integration)
  - Kernel integration of `INT 21h AX=6300h` (DBCS table) and `AX=71xxh` (LFN API)
  - Execution and return of a minimal external `.COM` test program

### Phase 4: Minimal `COMMAND.COM` (`SPEC-0007`)
- **Goal**: Comfortably handle Japanese and LFN files from an interactive prompt and execute external commands.
- **Key Deliverables**:
  - `SPEC-0007` (prompt, line editing `←/→/BS/DEL/Home/End`, **command history `↑/↓`**, **command/filename Tab completion (Japanese, LFN, auto-quoting spaces)**, environment variables `PATH`/`COMSPEC`/`EDITOR`, minimal built-in commands: `DIR`, `CD`, `TYPE`, `ECHO`, `CLS`, `VER`, `EXIT`, `COPY`/`DEL`/`REN`/`MD`/`RD`)
  - External `.COM` / `.EXE` search and execution (current dir + `PATH`)
  - `DIR` / `CD` / `TYPE`, etc. with Japanese and LFN filenames

### Phase 5: Real-App Verification (VZ Editor / MC98) & M1 Sign-Off
- **Goal**: Verify that the **VZ editor** (as default editor) launches, edits and saves Japanese text, and returns cleanly to `COMMAND.COM`.
- **Key Verification Items**:
  - Identify missing `INT 21h` / `INT 18h` / `INT 29h` / interrupt vector / memory layout behaviors required by VZ and reflect them in `specs/`
  - Load, edit, and save Japanese text in VZ, and return to `COMMAND.COM` upon exit
  - (Desirable) Launch `MC98` and invoke VZ via F8
  - M1 acceptance criteria check ([SPEC-0001](../specs/SPEC-0001-mvp-scope.md))

### Phase 6 and Beyond (M2+)
- FAT32 support
- `CONFIG.SYS` / `AUTOEXEC.BAT` extensions, batch control syntax
- `HIMEM` / `EMM386` / TSR compatibility and broader MS-DOS API compatibility

## 3. TODO (Cross-checked against PC-9800 MS-DOS 3.3C Manual Vol. 1)

### Completed
- [x] Initial Git commit, private repo setup, clean-room & testing policy
- [x] `SPEC-0002`: 2HD FD IPL (<=512B) + minimal kernel boot (verified on `pc98-clean-bios` Unicorn + display)
- [x] `SPEC-0004` / `SPEC-0005`: Clean-room C `CP932` & `VFAT/LFN` unit tests (`-Wall -Wextra -Werror` Green)
- [x] `specs/memory-map.md`: **HMA (634 KB free) / TOP (618 KB free) relocation** with A20 enable & `EXPMMSZ` check + boot-time free memory display
- [x] `SPEC-0003` / `SPEC-0011` / `SPEC-0012` / `SPEC-0013` / `SPEC-0014`:
  - `INT 20h` / `21h` / `29h` / `2Fh` (**XMS 3.00**)
  - Read/control calls (`00h`–`0Eh`, `19h`, `1Ah`, `25h`, `2Ah`, `2Ch`, `2Eh`, `2Fh`, `30h`, `33h`, `35h`, `36h`, `3700h`, `38h`, `3Dh`–`3Fh`, `42h`, `4300h`, `4400h`, `47h`, `48h`–`4Ah`, `4Ch`–`4Fh`, `50h`, `51h`, `54h`, `5700h`, `58h`, `59h`, `60h`, `62h`, `6300h`, `6601h`, `68h`)
  - Write calls (`3Ch` CREAT, `40h` WRITE (`CON`+FAT12), `41h` UNLINK, `56h` RENAME + `INT 1Bh AH=55h` sector write)
  - MZ `.EXE` relocation loader (**`MC98.EXE` dual-pane UI boot verified**)
  - `CONFIG.SYS` (`XMS=OFF/ON`, `EMS=OFF/ON`, `FILES=`, `BUFFERS=`) & `AUTOEXEC.BAT`
  - `A:\>` interactive shell (LFN `DIR`, `TYPE`, `VER`, `ECHO`, `CLS`, `HELP`, `↑/↓` history, `Tab` completion)
- [x] `SPEC-0006`: Shift_JIS → PC-98 JIS X 0208 2-cell Kanji TVRAM output (`表` verified)

### Remaining TODOs (MS-DOS 3.3C `1.11` Baseline)
- [ ] **Directory hierarchy**: `39h` (`MKDIR`), `3Ah` (`RMDIR`), `3Bh` (`CHDIR`) + file operations inside subdirectories
- [ ] **Handle & process extensions**: `45h`/`46h` (`DUP`/`DUP2`), `4B00h`/`4B03h` (`INT 21h EXEC` / Overlay), `31h` (`KEEP`/TSR — VZ resident mode), `5Ah`/`5Bh` (temp / exclusive create)
- [ ] **Disk & system info extensions**: `1Bh`/`1Ch` (drive allocation info), `2Bh`/`2Dh` (set date/time), PC-98 `INT 1Ah` RTC hookup for `2Ah`/`2Ch`, `4401h`–`440Fh` (IOCTL extensions), `38h` (detailed Japan country table)
- [ ] **Interrupt vectors**: `INT 22h` (terminate address), `23h` (`Ctrl+C`), `24h` (critical error), `27h` (TSR), `28h` (idle)
- [ ] **M1 required LFN API (`SPEC-0015`)**: `INT 21h AX=71xxh` (`7139h`, `713Ah`, `713Bh`, `7141h`, `7143h`, `7147h`, `714Eh`, `714Fh`, `7156h`, `7160h`, `716Ch`, `71A0h`, `71A1h`)
- [ ] **Real-app sign-off**: End-to-end verification of `VZ.COM` (edit, save, return) and `MC98.EXE` (view, copy, delete, F8 VZ launch)
- [ ] **Follow-up (3.3C → 6.2)**: FCB operations (`0Fh`–`29h`), **EMS driver (`INT 67h`)**, `.hdi` HDD boot, standalone `COMMAND.COM`, `FORMAT`/`SYS`/`CHKDSK`/`MEM`

## 4. Risk & Fault-Isolation Notes

- **Fault isolation order**:
  1. `m26dos` specification violation or implementation bug (unit tests / `specs/` check)
  2. `pc98-disk` image generation discrepancy (inspect BPB / IPL / directory via `analyze`)
  3. `pc98-clean-bios` unimplemented feature or discrepancy (check `pc98-clean-bios/spec/` and tests; split into a separate task if needed)
- **VZ editor support**: VZ depends on subtle screen control, keyboard handling, interrupt hooks, and `INT 21h` behavior; document required APIs proactively in `SPEC-0003` / `SPEC-0006` before Phase 5.
- **VFAT / LFN and 8.3 compatibility**: Since `pc98-disk` currently assumes 8.3 filenames, create LFN test images using a test fixture generator script in `m26dos`, or consider extending `pc98-disk`.

## 5. Open Decisions

1. **M1 Boot Media**: Prioritize FDD (2HD 1.25MB) first, or include HDD (HDI) from the start?
2. **`COMMAND.COM` Approach**: Focus primarily on our clean-room minimal `COMMAND.COM` (and also check compatibility with existing FreeCOM)?
3. **UTF-16LE ⇔ CP932 Mapping**: Include the full table upfront, or start with core ranges + round-trip tests and expand incrementally?
4. **VZ Editor Version & Environment Variables**: Which VZ version, installation path, and conventions such as `EDITOR` to use for verification?
