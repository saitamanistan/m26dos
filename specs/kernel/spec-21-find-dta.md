# SPEC-0012: `DTA` (`1Ah/2Fh`) / Attributes (`4300h`) / Search (`4Eh/4Fh`) / Code Page (`6601h`)

- Status: Implemented (Phase 4.1 — `MC98.EXE` 2-pane UI verified on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/find-dta-cp`
- Target app: `MC98.EXE` (Open Watcom two-pane file manager)

## Contracts

| AH / AX | Input | On Success (`CF=0`) | On Failure (`CF=1`) |
|---|---|---|---|
| `1Ah` | `DS:DX` = DTA address | Save `dta_seg:dta_off` | — |
| `2Fh` | — | `ES:BX` = `dta_seg:dta_off` | — |
| `4300h` | `DS:DX` = ASCIIZ path | `CX` = attributes (root `"A:\"` / `""` / `"."` returns `0x0010`) | `AX=0002h` |
| `4Eh` | `DS:DX` = wildcard pattern, `CX` = attributes | Write 43B FindData to DTA (search state in `+00h..+10h`: `+00h` drive, `+01h..+0Bh` 11B pattern, `+0Ch` attr, `+0Dh` next index, `+0Fh` dir cluster; `+15h` attr, `+16h` time, `+18h` date, `+1Ah` size, `+1Eh` `"NAME.EXT\0"`) | `AX=0012h` |
| `4Fh` | — | Restore search state from current DTA (`+00h..+10h`) and write next entry to DTA (not clobbered by nested `4Eh` in child processes or other DTAs) | `AX=0012h` |
| `6601h` | — | `BX = DX = 932` (CP932) | — |

## `UNVERIFIED`

- Subdirectory search, attribute setting (`4301h`), and strict H/S/D/V rules for the `FindFirst` attribute mask will be refined in the next stage of Phase 4.
