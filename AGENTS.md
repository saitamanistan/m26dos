# AGENTS.md

This document provides guidelines for all developers and AI agents working on the `m26dos` project.

## 1. Project Overview

- **Goal**: Develop an **MS-DOS-compatible OS** that runs on `PC98-clean-bios`.
- **Target**: NEC PC-9801 / PC-9821 compatible environment (assuming boot and BIOS calls via `PC98-clean-bios`).
- **References**:
  - **FreeDOS(98)** / **FreeDOS**: DOS kernel design, `INT 21h` semantics, FAT12/16, device driver architecture, and `COMMAND.COM` compatibility.
  - **DOSBox-X**: Verification of PC-98 mode hardware behavior, BIOS emulation, DOS API edge cases, and candidate test execution environment.
  - **Clean-room implementation policy**: External implementations (FreeDOS98 / FreeDOS / DOSBox-X, etc.) are referenced strictly for investigating behavior, specifications, and edge cases. **Never copy or directly port source code; implement `src/` from scratch based solely on the specifications written in `specs/`** (see [docs/clean-room-policy.md](./docs/clean-room-policy.md) and [docs/references.md](./docs/references.md)).

## 2. Development Policy (Spec-Driven & Test-Driven / `pc98-clean-bios` Style)

This project follows **Spec-Driven Development (SDD)** and **Test-Driven Development (TDD)**.
Just like `pc98-clean-bios`, the core principle is: **"The specifications and their paired tests are the primary asset; the implementation is a replaceable component to pass the tests."**

1. **SPEC / Test Pair First**:
   - Before implementing, create or update a specification under `specs/` (per feature, `(INT, AH/AX)`, etc.; see [specs/README.md](./specs/README.md) for the format).
   - Specifications must record only technical facts: Identity, Reference evidence, Inputs, Outputs / return convention, Side effects, Caller expectations, Status, and `UNVERIFIED`.
   - Do not guess behavior that cannot be confirmed from evidence; explicitly mark it as **`UNVERIFIED`**.
2. **Test First (Red → Green → Refactor)**:
   - Before implementing, write a test in `tests/` encoding only the contract from `specs/`, and confirm it fails as expected (Red).
   - **Never assert on `UNVERIFIED` items** in tests (only record values via probes).
   - Write the minimal implementation to pass the test without modifying the test (Green).
   - Clean up and refactor while keeping tests passing (Refactor).
3. **Keeping Spec and Implementation in Sync**:
   - If ambiguity or compatibility differences are found during implementation, do not bend tests to match the implementation or apply ad-hoc fixes; update `specs/` first and record the evidence.

## 3. Directory Structure

```text
m26dos/
├── AGENTS.md        # This document (guidelines for agents and developers)
├── README.md        # Project overview and entry point
├── specs/           # Specifications (single source of truth for all features)
│   └── README.md    # Specification index and template
├── tests/           # Automated tests, compatibility tests, and boot verification tests
├── src/             # OS source code (split into boot/ kernel/ drivers/ shell/ etc. as needed)
├── tools/           # Build helpers, disk image creation, and test runner scripts
├── docs/            # Architecture notes, research notes, licensing policy, ADRs
├── refs/            # Local checkout directory for reference repositories (external code is git-ignored)
└── build/           # Build artifacts and temporary disk images (git-ignored)
```

## 4. PC-98 / PC98-clean-bios Development Notes

- **Do not assume IBM PC conventions**:
  - Text VRAM (`A000:0000` / `A200:0000` attributes), Kanji ROM, interrupt vectors, and BIOS calls (`INT 18h` CRT/keyboard, `INT 1Bh` disk, `INT 1Ch` timer, `INT 1Ah` printer, `INT 19h` RS-232C, etc.) follow PC-98 conventions.
  - Disk boot (IPL) must follow PC-98 boot sector conventions (FDD/HDD) and be pinned in `specs/` after verifying `PC98-clean-bios` behavior and specs.
- **Fault isolation during verification**:
  - When an issue occurs, isolate whether it is an OS implementation bug, an unimplemented/divergent `PC98-clean-bios` behavior, or an emulator configuration difference, and document the finding.

## 5. Workflow

1. Check relevant `specs/` and existing tests for the target task.
2. If the specification is undefined or incomplete, add to or create files in `specs/`.
3. Add or update the corresponding test in `tests/`, run it, and confirm it fails as expected.
4. Make minimal changes to `src/` (or `tools/`) to make the test pass.
5. Report the changes made and test results (commands run, outcomes, and reasons for any unverified items).

## 6. Conventions

- **Toolchain**: Confirmed choices for assembler, C compiler, emulator, test runner, etc. should be added to this section or `docs/` once finalized.
- **Encoding & Line Endings**: Documentation and source code must use UTF-8 / LF by default (exceptions such as DOS screen output or Shift_JIS resources must be explicitly noted).
- **Small Changes**: Aim for one purpose per task; confirm beforehand before performing broad out-of-scope refactoring or adding major dependencies.
- **External Reference Code**: External repositories cloned under `refs/` are strictly read-only for investigation and reference. Copying or directly translating code into `src/` is prohibited (extract specifications into `specs/` first, then implement).
- **Pre-commit Check**: Verify that no local absolute paths (e.g., user home directories), local disk images, commercial binaries (e.g., VZ editor binary), or secrets are included before committing.
