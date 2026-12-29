# SPEC-0018: Built-in EMS 4.0 Driver (`INT 67h`)

- Status: Implemented (Phase 4.7)
- Unit: `kernel/int-67-ems`
- Paired test: `tests/boot/run_ems_smoke_unicorn.py`

## 1. Identity

Built-in LIM EMS 4.0-compatible driver (`INT 67h`) for `m26dos`. Uses extended memory (`200000h` and above) on 386+ environments (`pc98-clean-bios` Unicorn core) as a 16 KiB page pool, providing mapping by swapping pages in and out of the page frame **`C000:0000..CFFF:000F`** (physical pages 0..3, 64 KiB total, avoiding conflict with the PC-98 IDE ROM at `D800:0000`).

## 2. Device Identification & Config

- Enabled when `CONFIG.SYS` has `EMS=ON` (default) and `ext_mib >= 3` (calculated from `EXPMMSZ`). When `EMS=OFF`, leaves the `INT 67h` vector as `0000:0000` so an external EMS driver (`EMM386`, etc.) can be substituted.
- The `INT 67h` vector points to stub segment `9E00:0000`.
- Places the 8-byte ASCII string `"EMMXXXX0"` at `9E00:000A` (application detection convention via `AX=3567h` + `[ES:000Ah]`).
- Page frame segment: **`D000h`** (physical pages `0..3` = `D000h, D400h, D800h, DC00h`).
- Page pool starting physical address: **`0x00200000`** (above 2 MiB, maximum 64 pages = 1024 KiB, safely calculated from `EXPMMSZ`).

## 3. Contracts (`INT 67h`)

| `AH` | Function | Input | Output |
|---|---|---|---|
| `40h` | Get Status | — | `AH=00h` (OK) |
| `41h` | Get Page Frame Segment | — | `AH=00h, BX=D000h` |
| `42h` | Get Unallocated Page Count | — | `AH=00h, BX=free, DX=total` |
| `43h` | Allocate Pages | `BX=count` (1..total) | `AH=00h, DX=handle` (`1..8`); `AH=87h/88h` on insufficient pages; `AH=89h` if 0 |
| `44h` | Map/Unmap Handle Page | `AL=phys (0..3)`, `BX=log_page (FFFFh=unmap)`, `DX=handle` | `AH=00h` (writes back currently mapped page to pool and loads new page) |
| `45h` | Deallocate Pages | `DX=handle` | `AH=00h` (frees pages for handle and unmaps) |
| `46h` | Get Version | — | `AH=00h, AL=40h` (LIM EMS 4.0) |
| `47h` / `48h` | Save / Restore Page Map | `DX=handle` | `AH=00h` (minimal stub) |
| `4Bh` | Get Handle Count | — | `AH=00h, BX=active_handles` |
| `4Ch` | Get Handle Pages | `DX=handle` | `AH=00h, BX=pages` |
| `4Dh` | Get All Handle Pages | `ES:DI=buf` | `AH=00h, BX=active_handles` + `(handle, pages)` array |
| `53h` | Get/Set Handle Name | `AL=00h/01h, DX=handle, ES:DI/DS:SI=8B` | `AH=00h` |
| Other | Unsupported | — | `AH=84h` (undefined function) |

## 4. `UNVERIFIED`

- Extended EMS 4.0 subfunctions such as `50h`..`5Dh` required by `VZ.COM` / `EMM386`-compatible applications will be added if real-application testing reveals the need.
- Collision avoidance between the `D000h` page frame and expansion ROM boards on real PC-98 hardware (auto-scan / `FRAME=` specification) is not implemented.
