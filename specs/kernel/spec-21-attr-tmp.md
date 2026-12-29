# SPEC-0026: Set File Attributes (`4301h`) / Temporary File (`5Ah`) / LFN Attributes (`7143h`)

- Status: Implemented (Phase 4.15)
- Unit: `kernel/int-21-attr-tmp`
- Paired test: `tests/boot/run_doschk4_unicorn.py` (source: `tests/compliance/doschk4.asm`)

## 1. Identity

Contracts for `INT 21h AX=4301h` (Set File Attributes), `AH=5Ah` (Create Temporary File), and `AX=7143h` (LFN Get/Set File Attributes, `BL=00h/01h`).

## 2. Contracts

| `AH/AX` | Function | Inputs | Outputs |
|---|---|---|---|
| `4301h` | Set File Attributes | `DS:DX`=ASCIIZ, `CX`=new attr | Updates the `attr` byte of the existing directory entry (preserving `0x10`/`0x08` protected bits) and syncs `ROOT`, `CF=0` (if not found: `CF=1, AX=02h`) |
| `5Ah` | Create Temporary File | `DS:DX`=ASCIIZ directory/prefix buffer (writable), `CX`=attr | If the buffer is non-empty and does not end with `\` / `/` / `:`, appends `\`, then appends a unique 8.3 name (e.g., `T0000XX0.TMP`) and creates it via `AH=5Bh`; returns `AX`=handle, `CF=0`. Retries collisions up to 256 times and returns `CF=1` if unresolvable (no infinite loop). |
| `5Bh` | Create New File (exclusive) | `DS:DX`=ASCIIZ, `CX`=attr | If prefixed with `"X:"`, temporarily switches `cur_drive` and restores it after processing. On invalid drive or disk read failure, returns an error (`AX=000Fh` / `0005h`, etc.) with `CF=1` rather than `AX=0050h` (already-exists collision). If the file already exists, returns `CF=1, AX=0050h`. |
| `3Ch` | Create / Truncate File | `DS:DX`=ASCIIZ, `CX`=attr | If prefixed with `"X:"`, temporarily switches `cur_drive` and restores it after processing. On invalid drive, returns `CF=1, AX=000Fh`. |
| `7143h` | LFN Get/Set File Attributes | `BL=00h` (get) / `01h` (set), `DS:DX`=ASCIIZ, `CX`=attr | Equivalent result to `4300h`/`4301h` (`CF=0`/`1`) |

## 3. `UNVERIFIED`

- `BL=02h..08h` of `7143h` (compressed size retrieval, creation/last-access date/time) will be extended in Phase 5.
- `71A6h` (Get File Info by Handle) and `71A7h` (FileTime conversion) will be added in the next batch.
