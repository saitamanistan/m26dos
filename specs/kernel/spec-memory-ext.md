# XMS / EMS Driver Policy (`specs/kernel/spec-memory-ext.md`)

- Status: Draft (Design decision)
- Target: 386+ environments (including `pc98-clean-bios` Unicorn core)

## Policy

1. **Module Separation, Enabled by Default, Disableable**
   - Design XMS (`INT 2Fh AX=4300h/4310h`) and EMS (`INT 67h`, minimal LIM 4.0) as modules logically separated from the kernel.
   - Enabled by default, with support for disabling in the future via `CONFIG.SYS` (e.g., `XMS=OFF` / `EMS=OFF`) or build flags so third-party `HIMEM` / `EMM386` drivers can be substituted.
2. **Staged Introduction**
   - **Step A: Minimal XMS (`INT 2Fh AX=4300h/4310h`)**:
     - Calculate extended memory size from `EXPMMSZ` (`0000:0401h`), and prioritize implementing `AH=00h` (version), `AH=01h/02h` (HMA reserve/release), `AH=08h` (Query Free EMB), and `AH=09h/0Ah/0Bh` (Alloc/Free/Move EMB).
     - If the kernel is already using HMA (`FFFF:0010`), `AH=01h` must accurately report HMA in use.
   - **Step B: Minimal EMS (`INT 67h`, LIM 4.0)**:
     - Assuming 386+, evaluate page-frame + V86/paging or physical-memory backup approaches, starting with core functions (`40h`..`4Eh`) relied upon by VZ Editor, Japanese FEPs, and similar applications.

## `UNVERIFIED`

- The exact list of XMS / EMS subfunctions required by VZ Editor / MC98 will be identified and recorded during Phase 5 real-application verification.
- Default EMS page-frame addresses on PC-98 (`C000h`–`DFFFh`, etc.) and collision-avoidance conditions with VRAM / Option ROMs will be verified against `pc98-clean-bios/spec/memory-map.md` prior to implementation.
