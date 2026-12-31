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

## Compatibility Comparison (JW_CAD Ver 2.22H)

Summary of side-by-side checks across BIOS / DOS combinations on **NP21/W** and **pc98-gui** (see [m26dos#99](https://github.com/saitamanistan/m26dos/issues/99), [m26dos#100](https://github.com/saitamanistan/m26dos/issues/100), [pc98-clean-bios#370](https://github.com/saitamanistan/pc98-clean-bios/issues/370), and [pc98-clean-bios#371](https://github.com/saitamanistan/pc98-clean-bios/issues/371)):

| Item | Baseline: NP21/W Built-in BIOS + FreeDOS(98)¹ | M26BIOS (`pc98-clean-bios`) + FreeDOS(98) | M26BIOS (`pc98-clean-bios`) + M26DOS (`0.1.1`) |
|---|---|---|---|
| **Emulators verified** | NP21/W `rev108beta4` (built-in BIOS reference) | NP21/W `rev107beta9` MCP (`NP21W_MCP_PORT=19801`) | NP21/W `rev107beta9` MCP & **`pc98-gui`** (`back_console.py`) |
| **IDE / ROM config** | `IDE_BIOS=false`, `AIDEBIOS=true` | `BIOS.ROM` / `ITF.ROM` / `font.rom` / `pc98ide.bin` (`ide.rom`), `IDE_BIOS=true`, `AIDEBIOS=false` | Same as left (`pack.py` syncs `dist/banks/` & `dist/roms/`) |
| **OS boot** | OK | Direct boot (`FDXMS286.SYS`, `NP2IDLE.SYS`) OK | Direct boot (`Kernel: HMA`, `Free conv: 606 KB`) → `AUTOEXEC.BAT` OK |
| **Mouse driver** | External `MOUSE.COM` required | External `MOUSE.COM` required (without it exits with "マウスドライバーが組み込まれていません") | **Built-in `INT 33h`** (`CONFIG.SYS` `MOUSE=ON/OFF`, `2e06647`), `AX=0009h` custom cursor & `000Ch`/`0014h` callbacks (`f3e3fc4`) |
| **JW_CAD launch** | OK | OK (~6s with `MOUSE.COM`) | OK (~6s on NP21/W, ~2s on `pc98-gui` after `AH=42h` LSEEK cache fix, `26c268d`) |
| **EMS detected** | Optional (`EMM386.EXE`) | None by default (`EMM386.EXE` commented out) | `EMS:34,16 pages` (built-in EMS) |
| **Text / ESC handling** | Clean | Clean | Clean after `ESC[2J`/`J`/`K` + `ESC[>5h`/`l` fix (`26c268d`) |
| **Layer icons `0`–`F` (GVRAM)** | Displayed inside yellow circles | Displayed (after `GPUT2` / `INT ADh` + 8×8 row-OR fix) | Displayed identically on NP21/W & `pc98-gui` (after `GPUT2` + `outb(0x68, 0x0B)` fix) |
| **Left labels `U`/`_`/`D`, `A`/`L`/`L`** | Displayed | Displayed (via `GPUT2`) | Displayed identically on NP21/W & `pc98-gui` |
| **Bottom bar `電卓` / `HM/CL`** | Displayed | Displayed (via `GPUT2`) | Displayed identically on NP21/W & `pc98-gui` |
| **Initial mouse cursor** | Displayed | Displayed | Displayed (built-in `INT 33h` XOR arrow cursor, `2e06647`) |

¹ Baseline reference originally verified on NP21/W built-in BIOS; FreeDOS(98) (`fdosboot.hdi`) was subsequently verified directly on M26BIOS + `np21x64w_mcp.exe`. On `rev108beta4`, M26BIOS stalled after launching `JW_CAD`; emulator version difference is tracked in [pc98-clean-bios#370](https://github.com/saitamanistan/pc98-clean-bios/issues/370).
