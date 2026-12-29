# Specification Tree (specs)

This directory manages the specifications for `m26dos`.
The fundamental policy follows `pc98-clean-bios`.

> **Core Principle**: The specifications and their paired tests are the primary asset; the implementation is a replaceable component to pass the tests.
> The workflow loop is **Spec → Test (Red) → Implementation (Green) → Refactor**.

> **Clean-Room Boundary**: When writing specifications by consulting external implementations (FreeDOS98 / FreeDOS / DOSBox-X, etc.), document only behaviors, interfaces, and constraints; never copy or paraphrase external source code snippets ([docs/clean-room-policy.md](../docs/clean-room-policy.md)).

## Overview & Index

| ID | Title | Status |
|---|---|---|
| [SPEC-0001](./SPEC-0001-mvp-scope.md) | MVP Scope & Overall Architecture (Boot to `COMMAND.COM`, Japanese/VFAT/LFN, VZ) | Draft |
| [SPEC-0002](./boot/spec-fd-ipl.md) | Boot / IPL & `pc98-clean-bios` Assumptions (2HD FD + Minimal Kernel) | Implemented (Phase 1) |
| [SPEC-0003](./kernel/spec-21-core.md) | Core Kernel, Minimal `INT 21h` & `A:\>` Prompt (Syscall list: [kernel/INDEX.md](./kernel/INDEX.md)) | Implemented (Phase 3) |
| [SPEC-0004](./dbcs/spec-cp932.md) | Japanese (CP932 / DBCS) Character Processing | Implemented (Phase 2) |
| [SPEC-0005](./fs/spec-vfat-lfn.md) | FAT12/16 & VFAT / LFN Filesystem | Implemented (Phase 2) |
| `SPEC-0006` | Basic Devices & Console I/O | Planned |
| `SPEC-0007` | Minimal `COMMAND.COM` (Command & tool list: [shell/INDEX.md](./shell/INDEX.md)) | Planned |

As individual API and feature specifications grow, split them into component subdirectories like `pc98-clean-bios`, and place an `INDEX.md` in each directory (listing Spec / Test pairs and Red/Green status).

```text
specs/
├── SPEC-0001-mvp-scope.md
├── memory-map.md      # (Planned) Overall OS memory layout
├── boot/              # (Planned) IPL / boot sequence
├── kernel/            # (Planned) Per-INT 21h spec-21-XX.md + INDEX.md
├── dbcs/              # (Planned) CP932 / DBCS / UTF-16 conversion
├── fs/                # (Planned) FAT12/16 / VFAT / LFN
├── dev/               # (Planned) CON / NUL / block devices
└── shell/             # (Planned) COMMAND.COM specification
```

## Spec / Test Pair Convention (`pc98-clean-bios` Style)

### 1. Unit
- Create a **Spec sheet and Test pair** for each functional unit (e.g., one `(INT, AH/AX)` value, a small group sharing the same dispatch/mechanism, or a single DBCS rule or LFN operation).
- Naming examples for individual API sheets: `spec-21-4c.md`, `spec-21-714e.md` (place corresponding tests in `tests/` at the same granularity).

### 2. Required Spec Sheet Sections (Technical Facts Only)
1. **Identity**: What the feature or API is
2. **Reference evidence**: Evidence (observable contracts/specs from FreeDOS98 / FreeDOS / DOSBox-X / `pc98-clean-bios`)
3. **Inputs**: Input contract (registers, memory structures, arguments)
4. **Outputs / return convention**: Output registers, flags such as CF, error code conventions
5. **Side effects**: Side effects on memory, internal kernel state, DTA, work areas, and disk structures
6. **Caller expectations**: Behaviors relied upon by `COMMAND.COM`, VZ editor, `MC98`, etc.
7. **Status**: Current implementation status (Absent / Stub / Divergent / Implemented, etc.)
8. **`UNVERIFIED`**: For any specification not confirmed by evidence, **do not fill in by guessing; explicitly mark it as `UNVERIFIED`**

### 3. `UNVERIFIED` and Red/Green Rules
- **Tests must never assert on `UNVERIFIED` items** (recording values via probes for further investigation is allowed).
- Tests encode only the specification contract, never the current implementation's behavior.
- For unimplemented features, confirm new tests fail as **expected Red** before implementing. Rather than relaxing tests to match the implementation, update `specs/` with evidence if the spec needs revision.
- Once implemented, make the **tests pass Green without modification**.
