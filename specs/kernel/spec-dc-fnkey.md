# SPEC-0029: PC-98 Extended Key Table (`INT DCh CL=0Ch/0Dh`) and `CON` Input Translation

- Status: Implemented
- Unit: `kernel/intdc-fnkey`
- Paired test: `tests/boot/run_keyboard_unicorn.py`

## 1. Identity

Contract for NEC PC-9800 MS-DOS `INT DCh` function/editing key definition table get/set (`CL=0Ch` / `CL=0Dh`) and byte-sequence translation of `INT 18h AH=00h` extended keys (`AL=00h, AH=scancode`) in `INT 21h` (`01h/06h/07h/08h/0Bh/0Ch`).

## 2. Reference Evidence

- PC-9801 MS-DOS `INT DCh` function definitions (`CL=0Ch`: get key definitions, `CL=0Dh`: set key definitions, 386 bytes total)
- Real-application observation: `VZ.COM 1.60` calls `INT DCh CL=0Ch` (save) → `CL=0Fh` → `CL=0Dh` (set 386 bytes) at startup, assigns `F1..F10` / `Shift+F1..F10` / `ROLL UP`..`HELP` to `7Fh <code>`, and reads keys via `INT 21h AH=06h DL=FFh`.
- **The IBM PC `(00h, scancode)` 2-byte format is not used** (because PC-98 `VZ.COM` ignores `00h` and inserts `3Dh` as ASCII `'='` into the text).

## 3. Data Layout (386 bytes)

| Offset | Size | Contents | Target Scancodes (`INT 18h AH`) |
|---|---|---|---|
| `0..159` | `10 × 16 B` | `F1..F10` | `62h..6Bh` |
| `160..319` | `10 × 16 B` | `Shift+F1..F10` | `82h..8Bh` |
| `320..385` | `11 × 6 B` | `ROLL UP`, `ROLL DN`, `INS`, `DEL`, `↑`, `←`, `→`, `↓`, `HOME CLR`, `HELP`, `Shift+HOME` | `36h..3Fh`, `AEh` |

- `F1..F10` / `Shift+F1..F10` (16 B): When the first byte is `FEh`, bytes `1..5` are the display label, and the output sequence runs from offset `+6` up to the first `00h` (max 10 B). Otherwise, it runs from `+0` up to the first `00h` (max 16 B).
- Editing/cursor keys (6 B): The output sequence runs from `+0` up to the first `00h` (max 6 B).

## 4. Functions

| `CL` | Input | Behavior |
|---|---|---|
| `0Ch` | `DS:DX` = 386 B buffer | Copies the current 386 B key definition table to `DS:DX` |
| `0Dh` | `DS:DX` = 386 B buffer | Copies the 386 B from `DS:DX` into the key definition table |
| Other (`0Fh`/`11h`/`12h`, etc.) | — | Safe no-op (`iret`, `DS:DX` preserved) |

## 5. `INT 21h` Translation Rules

- When `INT 18h AH=00h` returns `AL != 0`: returns `AL` as-is (and `AH` for shell compatibility).
- When `INT 18h AH=00h` returns `AL == 0`: expands the byte sequence from the table entry corresponding to `AH` into an internal FIFO (max 16 B) and returns 1 byte at a time. Thereafter, `kbd_poll` (`AH=0Bh` / `AH=06h DL=FFh`) returns ready (`FFh` / `ZF=0`) while bytes remain in the FIFO.
- Because the original scancode is kept in `AH` on return, shell history navigation (`↑=3Ah`, `↓=3Dh`) is also preserved.
- `AH=0Ch` also clears the FIFO.

## 6. `UNVERIFIED`

- Detailed return contracts for `INT DCh CL=0Fh` / `11h` / `12h`.
- Rendering of `FEh` labels on the function key row (line 25, linked with `0000:0711h`).
- Initial default escape sequences for `ROLL UP`/`ROLL DN`/`F1..F10` (currently `↑=0Bh, ↓=0Ah, →=0Ch, ←=08h` are used as defaults, and applications can overwrite them via `CL=0Dh`).
