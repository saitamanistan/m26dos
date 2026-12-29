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

`con_putc` handles the following PC-98 / VT52 control sequences without printing them to the screen:
- `ESC [ ... <final>` (CSI, final byte `0x40..0x7E`): Consume the sequence and return to normal mode (e.g., `ESC[>3l`, `ESC[>1h`).
- `ESC = <row> <col>` (cursor positioning): If `row - 0x20` is in `0..24` and `col - 0x20` is in `0..79`, update `cur_row` / `cur_col` and synchronize the cursor.
- Other `ESC <x>` (e.g., `ESC!`, `ESC"`): Consume the second byte and return to normal mode.

## 4. `UNVERIFIED`

- Half-width Katakana (`0xA1..0xDF`) are stored directly as 1-byte values in PC-98 TVRAM (`0x00A1..0x00DF`).
- Special conversions for NEC-selected Kanji and IBM extended Kanji will be added later when integrating `cp932.c`.
