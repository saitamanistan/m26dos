# Testing Strategy

`m26dos` is developed using **Spec-Driven and Test-Driven Development (SDD / TDD)**.
This document defines a testing structure utilizing **`pc98-clean-bios` testing tools** (Unicorn harness, matrix runner, and boot verification scripts) to cover everything consistently from unit tests to `COMMAND.COM` and VZ editor verification.

> **Reference Path Convention**: Resolve the local path of `pc98-clean-bios` (https://github.com/saitamanistan/pc98-clean-bios) via an environment variable (e.g., `PC98_CLEAN_BIOS_DIR`), and never commit local absolute paths.

## 1. `pc98-clean-bios` Test Tools Used

| Tool (under `pc98-clean-bios`) | Purpose |
|---|---|
| `unicorn-harness/bios/bios_harness.py` | Unit test harness executing function contract tests / API probes in Unicorn Engine (16-bit mode) |
| `tests/run_tests.py` + `tests/cases.json` format | Matrix runner convention managing case definitions as data and checking expected outcomes (`pass` / `red` / `record` / `deferred`) |
| `tests/probes/` + `test-probe-common.h` | Probe approach that calls a target API, records results to a fixed address, and asserts only on the contract |
| `tests/freedos-boot/run_freedos_boot_unicorn.py` | Reference implementation booting from disk image through kernel → `COMMAND.COM` in Unicorn and testing keyboard input and `DIR` |
| `unicorn-harness/core/pc98-cli` | Interactive smoke execution on a headless / 80×25 text console |

## 2. Core Principles

1. **1-to-1 Mapping to SPEC**: Every test is tied to a specification and acceptance criteria in `specs/` (managed via a `cases.json`-style registry).
2. **`pass` / `red` / `record` / `deferred` Expectation Management**:
   - `pass`: Must pass
   - `red`: **Expected to fail** due to unimplemented feature or known defect (switched to `pass` in the same commit as the implementation)
   - `record`: Strictly for recording `UNVERIFIED` values (no assertions)
   - `deferred`: Out of scope for the current milestone
   - Any unexpected outcome (an unexpected `red`, or a case marked `red` that passes) is treated as a runner failure and investigated.
3. **Deterministic Tests**: Tests must not depend on wall-clock timestamps, varying disk image contents, or randomness, always yielding the same result for the same input (utilize `pc98-disk` fixed timestamps, etc.).
4. **Never Commit Commercial Binaries**: Do not store commercial/external distributions such as VZ editor in the repository; load them only during local verification tests (L4).

## 3. Test Layers (4-Tier Architecture)

| Layer | Purpose | Execution Environment (`pc98-clean-bios` integration) | Cadence |
|---|---|---|---|
| **L1: Unit Tests (Unicorn / API & Logic)** | `INT 21h` / `AX=6300h` / `AX=71xxh` contracts, DBCS / CP932 / UTF-16, LFN encode/decode, SFN generation, checksums, FAT math | `pc98-clean-bios` Unicorn harness (`unicorn-harness/bios/bios_harness.py` / `tests/run_tests.py` style) | Every implementation change |
| **L2: FS / Image Integration Tests** | FAT12/16 + VFAT/LFN read/write, delete, rename, directory ops, boundary cases, corruption resilience | `pc98-disk`-generated images + Unicorn harness / probes | On FS changes & pre-commit |
| **L3: Boot / DOS Smoke** | IPL boot, kernel startup, `COMMAND.COM` prompt, history/Tab completion, Japanese & LFN `DIR`, external `.COM` execution & return | `run_freedos_boot_unicorn.py`-style Unicorn boot test / `pc98-cli` | On kernel/IPL/shell changes |
| **L4: Real-App & Compatibility Tests** | **VZ editor** (launch, Japanese edit, save, return), `MC98` integration, LFN interoperability with external tools / DOSBox-X | `pc98-clean-bios` (`pc98-cli` / `pc98-gui`) + optionally DOSBox-X | At milestones / API expansions |

### Probe Methodology (Common to L1 / L2 / L3)
Following the `pc98-clean-bios` testing methodology, two patterns are used as appropriate:

1. **API Probe**: A small `.COM` test program invokes `INT 21h` (e.g., `AX=6300h`, `AX=714Eh`, `AX=716Ch`), records results, registers, and error codes to fixed physical memory addresses and halts; the Unicorn harness asserts solely on the specification contract.
2. **Interactive Smoke**: A test script injects keystrokes and verifies that the expected prompt or Japanese/LFN `DIR` output appears in `COMMAND.COM`'s TVRAM (80×25 text).
- To prevent infinite loops, every Unicorn / `pc98-cli` execution enforces an **instruction count limit / timeout**.

## 4. Directory Structure (`tests/`)

```text
tests/
├── unit/       # L1: Host unit tests (CP932/DBCS, UTF-16, LFN/SFN, path parsing, etc.)
├── fs/         # L2: FAT12/16 & VFAT/LFN image integration tests
├── boot/       # L3: IPL / kernel / COMMAND.COM boot smoke tests
├── probes/     # L3: Source for mini .COM probes verifying INT 21h / LFN / DBCS
├── apps/       # L4: VZ editor / MC98 verification scripts (no binaries committed)
└── fixtures/   # Deterministic test data and LFN image generator helper scripts
```

## 5. M1 Focus Test Areas (Edge Cases)

### Japanese (CP932 / DBCS)
- Lead-byte range boundaries (`0x81-0x9F`, `0xE0-0xFC`): `0x80`, `0x81`, `0x9F`, `0xA0`, `0xDF`, `0xE0`, `0xFC`, `0xFD`
- Filenames and directory names containing characters whose **second byte is `0x5C` (`\`)** (e.g., `表`, `ソ`, `能`, `構`, `十`, `申`) must never be misidentified as path separators
- Mixing half-width Katakana (`0xA1-0xDF`), full-width Kanji, and ASCII
- Safe handling of an invalid trailing lead byte (orphan byte) with no out-of-bounds reads or infinite loops
- `UTF-16LE ⇔ CP932` round-trip and fallback for unmappable characters

### VFAT / Long Filenames (LFN)
- Length boundaries: 1 char, names fitting in 8.3, 13 chars, 14 chars (2 entries), 26 chars, 255 chars (max)
- Special characters & spaces: multiple spaces, multiple `.`s, normalization of leading/trailing spaces and `.`
- SFN generation & collision avoidance: `~1`, `~2`, ..., `~10` generation, uppercasing, illegal-character replacement
- Checksums: generating and verifying valid LFN checksums, skipping mismatched entries / corruption resilience
- Lifecycle: create → `FindFirst`/`FindNext` enumeration → open → read/write → rename → delete → recreate with same name
- Compatibility: accessing the same file via both LFN API (`AX=71xxh`) and SFN API
- BPB / directory structure verification using `pc98-disk analyze`, and optional cross-read verification in DOSBox-X

### Boot / Kernel / `COMMAND.COM` / VZ
- Geometry handling for 2HD (1024B sectors) and 512B sectors (HDD / 2HC, etc.)
- Error codes for nonexistent files/directories, disk full, handle limit exceeded, and out-of-memory
- External `.COM` program execution, normal exit, and return to `COMMAND.COM` after non-zero exit codes
- `COMMAND.COM` interactive features: command history (`↑`/`↓`, consecutive duplicate suppression, ring behavior at capacity), Tab completion (internal/external commands, Japanese/LFN filenames, quoting paths containing spaces, cycling through multiple candidates), basic line editing (`←`/`→`/`BS`/`DEL` at DBCS character boundaries)
- **VZ Editor**: launch → open Japanese file → edit → save → exit back to prompt with saved contents matching

## 6. Fault Isolation Procedure on Test Failure

When a test fails, isolate the root cause in this order:

1. **Check L1/L2**: Is it a logic or data-structure bug in `m26dos`?
2. **Check the Image**: Use `pc98-disk analyze` to verify IPL / BPB / partition / directory structures are intact.
3. **Check BIOS**: Do the actual return values, flags, and BIOS work area match `pc98-clean-bios/spec/`?
4. **Check Execution Environment**: Is it a difference between `pc98-cli`, `pc98-gui`, or emulator settings?

## 7. Completion & Gate Criteria

- **During work / Pre-commit**: All L1 / L2 tests covering modified components are Green.
- **At Phase completion**: L1 + L2 + relevant L3 (`pc98-cli`) tests are Green.
- **At M1 completion**: All acceptance criteria in [SPEC-0001](../specs/SPEC-0001-mvp-scope.md) + L4 (VZ editor operation check) are Green.
