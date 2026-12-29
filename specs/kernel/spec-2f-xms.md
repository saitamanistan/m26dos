# SPEC-0009 (Phase 3.8): Minimal XMS Driver (`INT 2Fh AX=4300h/4310h`)

- Status: Implemented (Phase 3.8 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/xms-min`
- Paired test: `tests/boot/run_xms_smoke_unicorn.py`

## 1. Identity

Specification providing a minimal **XMS 3.00** interface (`INT 2Fh AX=4300h/4310h` and `AH=00h/01h/02h/08h`) in 386+ extended-memory environments (`EXPMMSZ > 0`).
When the kernel is resident in HMA (`FFFF:0010`), this fact is reported accurately (`AH=01h` → `BL=91h`, HMA in use).

## 2. Reference evidence

- XMS 2.0 / 3.0 specification and `pc98-clean-bios` XMS test conventions (`15 * 1024 - 64 = 15296 KB` when `ext_mib = 15`).
- PC-98 BIOS work area `0000:0401h` (`EXPMMSZ`: extended memory size above 1 MiB, in 128 KiB units).

## 3. Contracts

### 3.1 `INT 2Fh`
- When `EXPMMSZ == 0`: treated as not installed; returns via `IRET` without modifying input registers.
- When `EXPMMSZ > 0`:
  - `AX = 4300h`: returns via `IRET` with `AL = 80h` (XMS installed).
  - `AX = 4310h`: returns via `IRET` with `ES:BX` = far pointer to `xms_entry`.

### 3.2 `xms_entry` (`far call`)
| AH | Function | Return Value |
|---|---|---|
| `00h` | Get XMS Version | `AX = 0300h` (XMS 3.00), `BX = 0100h`, `DX = 0001h` (HMA exists) |
| `01h` | Request HMA | `AX = 0000h`, `BL = 91h` (HMA in use by resident kernel) |
| `02h` | Release HMA | `AX = 0000h`, `BL = 93h` (not allocated to caller) |
| `08h` | Query Free Extended Memory | `AX = DX = (EXPMMSZ * 128) - 64` (in KB), `BL = 00h` |
| Other | Unimplemented | `AX = 0000h`, `BL = 80h` (not implemented) |

## 4. `UNVERIFIED`

- EMB allocation/free/transfer (`AH=09h/0Ah/0Bh/0Ch/0Dh/0Eh/0Fh`) and UMB requests (`AH=10h/11h`) will be added in the next stage.
- The disabling switch via `XMS=OFF` in `CONFIG.SYS` will be connected when the `CONFIG.SYS` parser is introduced.
