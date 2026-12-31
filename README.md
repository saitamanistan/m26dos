# m26dos

An **MS-DOS-compatible OS** project targeting `PC98-clean-bios`.
Developed with **Spec-Driven and Test-Driven Development (SDD / TDD)**, using FreeDOS98 / FreeDOS / DOSBox-X as behavioral references.

## Documentation

- [AGENTS.md](./AGENTS.md) — Development policy, conventions, and workflow
- [docs/roadmap.md](./docs/roadmap.md) — Development policy, phases, and TODOs
- [docs/testing-strategy.md](./docs/testing-strategy.md) — Testing strategy (L1–L4, DBCS/VFAT/LFN and VZ verification)
- [docs/clean-room-policy.md](./docs/clean-room-policy.md) — Clean-room implementation policy
- [docs/references.md](./docs/references.md) — Reference repositories and related projects
- [specs/README.md](./specs/README.md) — Specification index and template

## Compatibility Comparison (JW_CAD Ver 2.22H on NP21/W)

Summary of side-by-side checks across BIOS / DOS / emulator combinations (see [m26dos#99](https://github.com/saitamanistan/m26dos/issues/99) and [pc98-clean-bios#370](https://github.com/saitamanistan/pc98-clean-bios/issues/370)):

| Item | Baseline: NP21/W Built-in BIOS + MS-DOS 6.20 | M26BIOS (`pc98-clean-bios`) + MS-DOS 6.20 | M26BIOS (`pc98-clean-bios`) + M26DOS (`0.1.1`) |
|---|---|---|---|
| **NP21/W build tested** | `rev108beta4` | `rev107beta9` MCP (`NP21W_MCP_PORT=19801`)¹ | `rev107beta9` MCP (`NP21W_MCP_PORT=19801`) |
| **IDE / ROM config** | `IDE_BIOS=false`, `AIDEBIOS=true` | `BIOS.ROM` / `ITF.ROM` / `font.rom` / `pc98ide.bin` (`ide.rom`), `IDE_BIOS=true`, `AIDEBIOS=false` | Same as left |
| **OS boot** | Boot menu → MS-DOS 6.20, HIMEM, EMM386, KKCFUNC, WX III, MOUSE.COM OK | Direct boot → MS-DOS 6.20, HIMEM, EMM386, KKCFUNC, WX III, MOUSE.COM OK | Direct boot (`Kernel: HMA`, `Free conv: 606 KB`) → `AUTOEXEC.BAT` OK |
| **JW_CAD launch** | OK (a few seconds) | OK (`MOUSE.COM` required; without it exits cleanly with "マウスドライバーが組み込まれていません") | OK (~6s after `AH=42h` LSEEK cache fix, `26c268d`) |
| **EMS detected** | EMM386 | `EMS:377,185 pages` | `EMS:34,16 pages` (built-in EMS) |
| **Text / ESC handling** | Clean | Clean | Clean after `ESC[2J`/`J`/`K` + `ESC[>5h`/`l` fix (`26c268d`) |
| **Layer icons `0`–`F` (GVRAM)** | Displayed inside yellow circles | Displayed (after Graph-LIO `GPUT2` / `INT ADh` fix) | Displayed (after Graph-LIO `GPUT2` / `INT ADh` fix) |
| **Left labels `U`/`_`/`D`, `A`/`L`/`L`** | Displayed | Displayed (via `GPUT2`) | Displayed (via `GPUT2`) |
| **Bottom bar `電卓` / `HM/CL`** | Displayed | Displayed (via `GPUT2`) | Displayed (via `GPUT2`) |
| **Initial mouse cursor** | Displayed | Not shown initially | Not shown initially (`INT 33h` pending in [m26dos#96](https://github.com/saitamanistan/m26dos/issues/96)) |

¹ On `rev108beta4`, M26BIOS + MS-DOS 6.20 stalled after launching `JW_CAD`; emulator version difference is tracked in [pc98-clean-bios#370](https://github.com/saitamanistan/pc98-clean-bios/issues/370).
