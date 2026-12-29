# SPEC-0004: Japanese (CP932 / DBCS) Character Processing

- Status: Implemented (Phase 2 — seed mapping table, Green)
- Unit: `dbcs/cp932`
- Paired test: `tests/unit/test_cp932.c` (`tests/unit/run_phase2_tests.py`)

## 1. Identity

Japanese (CP932 / Shift_JIS) DBCS processing contract shared across `m26dos` path parsing, filename comparison, uppercasing, `INT 21h AX=6300h`, and VFAT LFN conversion (UTF-16LE ⇔ CP932).

## 2. Reference evidence

- Microsoft / IBM / NEC PC-98 MS-DOS conventions:
  - The CP932 DBCS lead-byte table returned by `INT 21h AX=6300h` is `(0x81, 0x9F), (0xE0, 0xFC), (0x00, 0x00)`.
  - Valid Shift_JIS / CP932 second-byte (trail-byte) ranges are `0x40..0x7E` and `0x80..0xFC`.
  - Half-width Katakana are single-byte characters `0xA1..0xDF`.
  - Representative characters containing `0x5C` (`\`) as the second byte: `表` (`0x95 0x5C`), `ソ` (`0x83 0x5C`), `能` (`0x94 0x5C`), `構` (`0x8D 0x5C`), `十` (`0x8F 0x5C`), `申` (`0x90 0x5C`).
- FreeDOS(98) (`fdkernel`) and DOSBox-X (clean-room reference): Path separators, wildcards, and uppercasing must always scan from the start of the string while tracking lead-byte state.

## 3. Inputs / Outputs / API Contract (`src/dbcs/cp932.h`)

Defined without dynamic memory allocation and assuming fixed buffers so it can be embedded directly into the 16-bit real-mode kernel.

### 3.1 Lead-Byte & Character Class Predicates
- `int cp932_is_lead_byte(uint8_t b)`:
  - Returns `1` if `0x81..0x9F` or `0xE0..0xFC`, otherwise `0`.
- `int cp932_is_trail_byte(uint8_t b)`:
  - Returns `1` if `0x40..0x7E` or `0x80..0xFC`, otherwise `0`.
- `const uint8_t *cp932_dbcs_table(void)`:
  - Returns the 6-byte static table `{ 0x81, 0x9F, 0xE0, 0xFC, 0x00, 0x00 }` (`DS:SI` source for `INT 21h AX=6300h`).

### 3.2 DBCS-Safe Scanning & Uppercasing
- `size_t cp932_char_len(const uint8_t *s, size_t max_len)`:
  - Returns `0` if `max_len == 0`.
  - Returns `2` if `max_len >= 2` and `is_lead(s[0])` and `is_trail(s[1])`.
  - Otherwise returns `1` (ASCII, half-width Kana, invalid trail byte, or orphan trailing lead byte).
- `uint8_t cp932_ascii_upper(uint8_t b)`:
  - Converts `'a'..'z'` to `'A'..'Z'` only.
- `void cp932_strupr_inplace(uint8_t *s)`:
  - Uppercases only single-byte ASCII `'a'..'z'` while skipping DBCS second bytes (so trailing bytes after `0x81..` falling in `0x61..0x7A` are never corrupted).
- `int cp932_stricmp(const uint8_t *a, const uint8_t *b)`:
  - Case-insensitive comparison preserving DBCS boundaries (folds only single-byte ASCII `'a'..'z'`; returns `0` on match).

### 3.3 Path Separator Lookup (`0x5C` Issue)
- `const char *cp932_last_sep(const char *path)`:
  - Scans from the start along DBCS character boundaries and returns the last position of single-byte `'\'` (`0x5C`) or `'/'` (`0x2F`), or `NULL` if none is found.
  - **Never misidentifies second-byte `0x5C` in characters such as `表` (`95 5C`) or `ソ` (`83 5C`) as a path separator.**
- `const char *cp932_last_dot(const char *name)`:
  - Scans from the start of the base name along DBCS character boundaries and returns the last position of single-byte `'.'` (`0x2E`), or `NULL` if none is found.

### 3.4 UTF-16LE (UCS-2) ⇔ CP932 Conversion
- `int cp932_to_utf16(const uint8_t *src, size_t src_len, uint16_t *dst, size_t dst_cap, size_t *out_len)`:
  - ASCII `0x00..0x7F` → identical `0x0000..0x007F`.
  - Half-width Kana `0xA1..0xDF` → `0xFF61..0xFF9F`.
  - Accurately maps core Kanji and Kana (table-registered characters in Phase 2; expandable to full CP932 later).
  - Unmapped characters or orphan lead bytes do not lock in an **`UNVERIFIED`** replacement policy between `'_'` (`0x005F`) and `0xFFFD` (currently `0x003F` `'?'` replacement is the explicit contract; returns `0` = exact conversion, `1` = replacement occurred, `-1` = insufficient output buffer).
- `int utf16_to_cp932(const uint16_t *src, size_t src_len, uint8_t *dst, size_t dst_cap, size_t *out_len)`:
  - ASCII `0x0000..0x007F` → identical 1-byte value.
  - Half-width Kana `0xFF61..0xFF9F` → 1-byte `0xA1..0xDF`.
  - Registered Japanese characters in the table → 2-byte CP932.
  - Unmapped characters are replaced with **`'?'` (`0x3F`)** (out of `'_'` (`0x5F`) vs `'?'` (`0x3F`)) and return `1`. Insufficient buffer returns `-1`.

## 4. Side effects

- None (all pure functions and static read-only tables).

## 5. Caller expectations

- `SPEC-0005` (VFAT/LFN) uses UTF-16LE ⇔ CP932 conversion, uppercasing, and comparison.
- `SPEC-0007` (`COMMAND.COM`) line editing, Tab completion, and path splitting use `cp932_char_len` / `cp932_last_sep`.
- `INT 21h AX=6300h` returns `cp932_dbcs_table()`.

## 6. Status

- Status: **Implemented (Phase 2)** — All assertions pass in `tests/unit/run_phase2_tests.py` (`test_cp932`) (Red → Green). Full CP932 extended Kanji table will be swapped in later.

## 7. `UNVERIFIED`

- Complete mapping entries for NEC special characters, IBM extended Kanji, and user-defined areas (`0x8740..0x879C`, `0xED40..0xFC4B`, `0xF040..0xF9FC`) are not included in Phase 2 (designed to be replaceable with a full CP932 table later).
- Replacement character differences (`'_'` vs `'?'`) for unmappable characters in Windows / DOSBox-X require real-machine cross-checking (the Phase 2 internal test contract uses `'?'`).
