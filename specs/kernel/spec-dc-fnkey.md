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

## 3. Data Layout

### 3.1 Extended Layout (`AX = 00FFh`, 546 bytes — internal kernel table)

| Offset | Size | Contents | Target Scancodes (`INT 18h AH`) |
|---|---|---|---|
| `0..239` | `15 × 16 B` | `F1..F15` (`F1..F10` + `VF1..VF5`) | `62h..6Bh` (`F1..F10`) |
| `240..479` | `15 × 16 B` | `Shift+F1..F15` | `82h..8Bh` (`Shift+F1..F10`) |
| `480..545` | `11 × 6 B` | `ROLL UP`, `ROLL DN`, `INS`, `DEL`, `↑`, `←`, `→`, `↓`, `HOME CLR`, `HELP`, `Shift+HOME` | `36h..3Fh`, `AEh` |

### 3.2 Legacy Layout (`AX = 0000h`, 386 bytes)

| Offset | Size | Contents | Target Scancodes (`INT 18h AH`) |
|---|---|---|---|
| `0..159` | `10 × 16 B` | `F1..F10` | `62h..6Bh` |
| `160..319` | `10 × 16 B` | `Shift+F1..F10` | `82h..8Bh` |
| `320..385` | `11 × 6 B` | `ROLL UP`, `ROLL DN`, `INS`, `DEL`, `↑`, `←`, `→`, `↓`, `HOME CLR`, `HELP`, `Shift+HOME` | `36h..3Fh`, `AEh` |

- `F1..F15` / `Shift+F1..F15` (16 B): When the first byte is `FEh`, bytes `1..5` are the display label, and the output sequence runs from offset `+6` up to the first `00h` (max 10 B). Otherwise, it runs from `+0` up to the first `00h` (max 16 B).
- Editing/cursor keys (6 B): The output sequence runs from `+0` up to the first `00h` (max 6 B).

## 4. Functions

| `CL` | `AX` | `DS:DX` | Behavior |
|---|---|---|---|
| `0Ch` | `0000h` | 386 B buffer | Copies `F1..F10` (`160 B`), `Shift+F1..F10` (`160 B`), and `E0..E10` (`66 B`) to `DS:DX` |
| `0Ch` | `00FFh` | 546 B buffer | Copies the entire 546 B extended key definition table (`F1..F15`, `Shift+F1..F15`, `E0..E10`) to `DS:DX` |
| `0Ch` | `0001h..0014h` (1..20) | 16 B buffer | Copies a single `F1..F10` (`1..10`, offset `(AX-1)*16`) or `Shift+F1..F10` (`11..20`, offset `240+(AX-11)*16`) entry to `DS:DX` |
| `0Ch` | `0015h..001Fh` (21..31) | 6 B buffer | Copies a single editing/cursor key entry (`ROLL UP`..`Shift+HOME`, `6 B`, offset `480+(AX-21)*6`) to `DS:DX` |
| `0Dh` | `0000h` | 386 B buffer | Copies `F1..F10`, `Shift+F1..F10`, and `E0..E10` from `DS:DX` into the kernel table (leaves `F11..F15` / `Shift+F11..F15` untouched) |
| `0Dh` | `00FFh` | 546 B buffer | Copies 546 B from `DS:DX` into the entire extended key definition table |
| `0Dh` | `0001h..0014h` (1..20) | 16 B buffer | Copies 16 B from `DS:DX` into the single `F1..F10` / `Shift+F1..F10` entry (leaves all other entries untouched) |
| `0Dh` | `0015h..001Fh` (21..31) | 6 B buffer | Copies 6 B from `DS:DX` into the single editing/cursor key entry (leaves all other entries untouched) |
| `0Ch`/`0Dh` | `> 001Fh` | — | Safe no-op (`iret`, table and `DS:DX` preserved) |
| Other (`0Fh`/`11h`/`12h`, etc.) | — | — | Safe no-op (`iret`, `DS:DX` preserved) |

- Real-application observation (`FD98.COM v3.13`): at startup it saves the full 386 B table with `CL=0Ch, AX=0000h`, then updates individual keys such as `F1` via `CL=0Dh, AX=0001h, DS:DX=<16B buffer>` (e.g. `FE 20 20 20 20 20 4C 00...`). Ignoring `AX` and copying all 386 B overwrites `E0..E10` (including arrow keys) with zeroed memory following the 16 B buffer (m26dos#89).
- Real-application observation (`VZ.COM 1.60`, live `pc98-back-console` trace 2027-01-01): calls `INT DCh CL=0Ch/0Dh` with **`AX=00FFh`** using the **546 B** extended table (`15 × 16 B` `F1..F15` + `15 × 16 B` `Shift+F1..F15` + `11 × 6 B` `E0..E10`). Previously copying only 386 B wrote `Shift+F6..F10` (`FE CF D9 C1 ... 7F 46..49`) directly on top of `E0..E10`, causing `RIGHT` (`3Ch`) to insert `ｰ` (`0xB0`) and `DOWN` (`3Dh`) to emit `0x00` (do nothing).

## 5. `INT 21h` Translation Rules

- When `INT 18h AH=00h` returns `AL != 0`: returns `AL` as-is (and `AH` for shell compatibility).
- When `INT 18h AH=00h` returns `AL == 0`: expands the byte sequence from the table entry corresponding to `AH` into an internal FIFO (max 16 B) and returns 1 byte at a time. Thereafter, `kbd_poll` (`AH=0Bh` / `AH=06h DL=FFh`) returns ready (`FFh` / `ZF=0`) while bytes remain in the FIFO.
- Because the original scancode is kept in `AH` on return, shell history navigation (`↑=3Ah`, `↓=3Dh`) is also preserved.
- `AH=0Ch` also clears the FIFO.

## 5b. Function Key Bar Display (`Row 24`, `0000:0711h`, `ESC[>1l`/`1h`)

- `0000:0711h` (`0060:0111h`): `0` = hidden, nonzero = shown.
- `ESC[>1l`: sets `0000:0711h = 01h` and draws `F1..F10` labels on row 24 (`0xA0000 + 24*160`).
- `ESC[>1h`: sets `0000:0711h = 00h` and clears row 24.
- `INT DCh CL=0Dh`: if `0000:0711h != 0`, redraws row 24 after updating `fnkey_tbl`.
- Layout (PC-98 80-column standard): 10 buttons of 6 cells each, attribute `0xE5` (reverse white):
  - `F1..F5` start at columns `4, 11, 18, 25, 32`
  - `F6..F10` start at columns `42, 49, 56, 63, 70` (4-cell center gap)
- Each button renders its 6-cell background (`0x20`, attribute `0xE5`) even when byte 0 is not `FEh` (blank button box when no label is defined). It reads `fnkey_tbl + k*16` (or `fnkey_tbl + 240 + k*16` when `SHIFT` bit 0 of `0000:053Ah` is set, showing `F11..F20` / `Shift+F1..F10`); when byte 0 is `FEh`, bytes `1..5` are rendered (ANK/half-width katakana as 1 cell; Shift_JIS kanji converted to PC-98 JIS as 2 cells) and padded to 6 cells with spaces.
- `clear_screen` redraws row 24 when `0000:0711h != 0` (so the bar appears at boot and after screen clears).
- `scroll_up` preserves row 24 by scrolling only rows `0..23` when `0000:0711h != 0`.
- `kbd_poll` refreshes row 24 when `0000:0711h != 0` and `0000:053Ah & 1` changes.

## 6. `UNVERIFIED`

- Detailed return contracts for `INT DCh CL=0Fh` / `11h` / `12h`.
- Initial default escape sequences for `ROLL UP`/`ROLL DN`/`F1..F10` (currently `↑=0Bh, ↓=0Ah, →=0Ch, ←=08h` are used as defaults, and applications can overwrite them via `CL=0Dh`).
