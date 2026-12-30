# SPEC-0006 (Kanji Display Subset): Shift_JIS → PC-98 Text VRAM 2-Cell Output

- Status: Implemented (Phase 4 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `dev/kanji-con`
- Paired test: `tests/boot/run_exe_kanji_unicorn.py`

## 1. Identity

Specification for converting **Shift_JIS (CP932) 2-byte characters** into 2-cell Kanji codes in PC-98 Text VRAM (`A000:0000`) within `con_putc` (shared by `INT 21h AH=02h/09h`, `INT 29h`, `ECHO`, and `TYPE`).

## 2. Conversion Rules (Standard Shift_JIS → JIS X 0208)

- Lead byte: `0x81..0x9F` or `0xE0..0xFC`
- Trail byte: `0x40..0x7E` or `0x80..0xFC`
- Conversion formula:
  1. `hi = (lead <= 0x9F) ? (lead - 0x71) * 2 + 1 : (lead - 0xB1) * 2 + 1`
  2. `if trail >= 0x9F`: `hi += 1; lo = trail - 0x7E`
  3. `else if trail >= 0x80`: `lo = trail - 0x20`
  4. `else`: `lo = trail - 0x1F`
- PC-98 Text VRAM stored value (`A000:di`, little-endian 16-bit):
  - Left-half cell (`di`): `low = (hi - 0x20)`, `high = lo`
  - Right-half cell (`di + 2`): `low = (hi - 0x20) | 0x80`, `high = lo`
- End-of-line wrap protection: When `cur_col >= 79`, insert a newline first and write the 2 cells starting at column 0.

### Verification Vector: `表` (`0x95 0x5C`)
- `hi = (0x95 - 0x71) * 2 + 1 = 0x49`
- `lo = 0x5C - 0x1F = 0x3D`
- `hi - 0x20 = 0x29`
- Left-cell word = `0x3D29`, right-cell word = `0x3DA9`

## 3. Escape Sequence Handling (CON)

`con_putc` handles the following PC-98 / ANSI / VT52 control sequences without printing them to the screen:
- `ESC [ <row> ; <col> H` / `ESC [ <row> ; <col> f` (CSI CUP / HVP, no private prefix):
  - 1-based decimal `row` and `col` (omitted or `0` defaults to `1`).
  - Converts to 0-based and clamps `row` to `0..SCREEN_ROWS-1` (`0..24`) and `col` to `0..SCREEN_COLS-1` (`0..79`).
  - Updates `cur_row` / `cur_col` and synchronizes the hardware cursor.
- `ESC [ 6 n` (CSI DSR — Device Status Report, no private prefix):
  - Queues the 1-based cursor position response `ESC [ rr ; cc R` (2-digit zero-padded decimal `rr` in `01..25`, `cc` in `01..80`, e.g., `1B 5B 32 35 3B 30 31 52`, no trailing CR) into `kbd_seq_buf` so subsequent `INT 21h` console input calls (`AH=01h/06h/07h/08h/0Bh`) read it.
- Other `ESC [ ... <final>` (CSI, final byte `0x40..0x7E`, including private sequences like `ESC[>5l`, `ESC[>3l`, `ESC[>1h`): Consume the sequence and return to normal mode.
- `ESC = <row> <col>` (cursor positioning): If `row - 0x20` is in `0..24` and `col - 0x20` is in `0..79`, update `cur_row` / `cur_col` and synchronize the cursor.
- Other `ESC <x>` (e.g., `ESC!`, `ESC"`): Consume the second byte and return to normal mode.

## 4. PC-98 DOS Console Work Area (`0060:01xx` / `0000:07xx`)

Applications such as `FILMTN` read the NEC PC-98 `IO.SYS` console work area directly:
- `0000:0712` (`0060:0112`, byte): Bottom screen row index (`SCREEN_ROWS - 1` = `24` / `0x18` for 25-row mode).
- `0000:0714` (`0060:0114`, byte): Default/clear console text attribute (`0xE1` = white, visible, non-reversed, non-blinking).
- `0000:071D` (`0060:011D`, byte): Current console text attribute (`0xE1`).

At kernel initialization (`kernel_body`), `m26dos` zeroes `0000:0700..07DF` (so stale boot-time `KERNEL.SYS` relocator bytes are never exposed as console attributes) and initializes `0000:0712 = 0x18`, `0000:0714 = 0xE1`, `0000:071D = 0xE1`.

## 5. `UNVERIFIED`

- Half-width Katakana (`0xA1..0xDF`) are stored directly as 1-byte values in PC-98 TVRAM (`0x00A1..0x00DF`).
- Special conversions for NEC-selected Kanji and IBM extended Kanji will be added later when integrating `cp932.c`.
