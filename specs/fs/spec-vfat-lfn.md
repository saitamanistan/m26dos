# SPEC-0005: FAT12/16 & VFAT Long Filenames (LFN)

- Status: Implemented (Phase 2 — pure data layer, Green)
- Unit: `fs/vfat-lfn`
- Paired test: `tests/unit/test_vfat_lfn.c` (`tests/unit/run_phase2_tests.py`)

## 1. Identity

Contract for encoding/decoding VFAT Long Filename (LFN) directory entries, generating 8.3 Short Filenames (SFN) with collision avoidance, and computing/verifying checksums on FAT12 / FAT16 volumes.

## 2. Reference evidence

- Microsoft FAT / VFAT Specification and observable compatibility rules of DOSBox-X / FreeDOS (clean-room reference):
  - An LFN entry is 32 bytes with attribute byte (offset `0x0B`) equal to **`0x0F`** (`READ_ONLY | HIDDEN | SYSTEM | VOLUME_ID`).
  - One LFN entry stores **13** UTF-16LE (UCS-2) characters:
    - offset `0x01..0x0A`: 5 chars (10 bytes)
    - offset `0x0E..0x19`: 6 chars (12 bytes)
    - offset `0x1C..0x1F`: 2 chars (4 bytes)
  - offset `0x00` (sequence number): 1-based (`0x01..0x14`), with bit 6 (`0x40`) set on the first physical (logically last) entry.
  - offset `0x0C` (type) = `0x00`, offset `0x1A..0x1B` (firstClusterLO) = `0x0000`.
  - offset `0x0D` (checksum): 8-bit rotating-sum checksum computed from the associated 11-byte SFN:
    - Starting from `sum = 0`, iterate over the 11 bytes: `sum = (((sum & 1) ? 0x80 : 0) + (sum >> 1) + name[i]) & 0xFF`.
  - If the final LFN entry has fewer than 13 characters, pad the immediately following character with `0x0000` (NUL terminator) and any remaining characters with `0xFFFF`. If the length is an exact multiple of 13, no `0x0000` / `0xFFFF` padding is added.
  - Maximum LFN length is **255 characters** (at most 20 entries = `0x14`).
  - On disk, entries are stored in reverse order (highest seq + `0x40` → ... → seq `0x01` → SFN entry immediately after).

## 3. Inputs / Outputs / API Contract (`src/fs/vfat_lfn.h`)

### 3.1 Constants
- `VFAT_ATTR_LFN = 0x0F`
- `VFAT_LAST_LONG_ENTRY = 0x40`
- `VFAT_CHARS_PER_ENTRY = 13`
- `VFAT_MAX_LFN_CHARS = 255`
- `VFAT_MAX_LFN_ENTRIES = 20`

### 3.2 Checksum
- `uint8_t vfat_sfn_checksum(const uint8_t sfn11[11])`:
  - Returns the 8-bit LFN checksum from the 11-byte (space-padded uppercase 8.3) SFN.

### 3.3 LFN Entry Encoding & Decoding
- `int vfat_encode_lfn(const uint16_t *name, size_t name_len, uint8_t checksum, uint8_t *out_entries, size_t out_cap_entries, size_t *out_count)`:
  - Returns `-1` if `name_len == 0` or `name_len > 255`.
  - Required entry count `n = (name_len + 12) / 13`. Returns `-1` if `out_cap_entries < n`.
  - Writes `32 * n` bytes into `out_entries` in **on-disk order** (`seq = n | 0x40` down to `seq = 1`).
  - Sets `attr = 0x0F`, `type = 0`, `checksum = checksum`, `firstClusterLO = 0` on each entry.
  - When trailing slots remain after the last character, sets one character to `0x0000` and fills the rest with `0xFFFF`.
- `int vfat_decode_lfn_sequence(const uint8_t *entries, size_t entry_count, uint8_t expected_checksum, uint16_t *out_name, size_t out_cap, size_t *out_len)`:
  - Validates and decodes a contiguous sequence of LFN entries passed in on-disk order.
  - Validation rules:
    - `entry_count >= 1 && entry_count <= 20`
    - Every entry has `attr == 0x0F`
    - The first entry has the `0x40` flag set and sequence number `(seq & 0x3F) == entry_count`
    - Sequence numbers run contiguously as `entry_count, entry_count-1, ..., 1`
    - Every entry has `checksum == expected_checksum`
  - Returns `-1` if any rule is violated (callers safely skip as corrupted/orphaned LFN and fall back to SFN).
  - Terminates at `0x0000`, stores the output UTF-16LE character count in `*out_len`, and returns `0`.

### 3.4 8.3 Short Filename (SFN) Generation & Collision Avoidance
- `int vfat_generate_sfn(const char *lfn_cp932, uint8_t out_sfn11[11], int numeric_tail)`:
  - `numeric_tail <= 0`: Standard 8.3 format (space-padded uppercase). If it does not fit or contains invalid characters, multiple dots, or spaces, adding `~1` is permitted.
  - `numeric_tail >= 1` (e.g., `1`–`999999`): Replaces the end of the base name with `~<N>` so it strictly fits within 8 bytes (e.g., `~1`, `~2`, ..., `~10`).
  - Never splits a DBCS character across the 8-byte / 3-byte boundary (**drop the entire 2-byte character if it would overflow**).
  - Extension takes up to 3 bytes after the last `.` (using `cp932_last_dot` so `0x5C` or DBCS is never misidentified).
  - SFN illegal characters (space, `.`, `"`, `*`, `+`, `,`, `/`, `:`, `;`, `<`, `=`, `>`, `?`, `[`, `\`, `]`, `|`) are replaced with `_` (spaces and leading dots are stripped).
  - Returns `0` on success, `-1` on invalid input (empty name, etc.).
- `int vfat_make_unique_sfn(const char *lfn_cp932, int (*exists_fn)(const uint8_t sfn11[11], void *ctx), void *ctx, uint8_t out_sfn11[11])`:
  - First tries a straightforward 8.3 name without truncation (if it fits with no conversion or collision); on collision, tries `numeric_tail = 1, 2, ...` until an unused SFN is returned.

## 4. Side effects

- None (this module is a pure data-structure and algorithm layer). Integration with the disk I/O layer takes place in Phase 3.

## 5. Caller expectations

- Generated LFN entries and checksums pass inspection in DOSBox-X / Windows / `pc98-disk` without corruption.
- Even for Japanese filenames containing `0x5C` as the second byte, `cp932_last_dot` and DBCS boundary protection ensure SFN byte sequences are never corrupted.

## 6. Status

- Status: **Implemented (Phase 2)** — All assertions pass in `tests/unit/run_phase2_tests.py` (`test_vfat_lfn`) (Red → Green). Disk I/O layer and `INT 21h AX=71xxh` integration take place in Phase 3.

## 7. `UNVERIFIED`

- Hash-based truncation when `numeric_tail` reaches 4+ digits (Windows-compatible 16-bit hash insertion) is unspecified in Phase 2 (M1 adopts simple sequential `~1`..`~9999`).
- Detailed normalization rules across Windows / physical PC-98 hardware for SFNs containing full-width characters other than single-byte ASCII are `UNVERIFIED` (Phase 2 preserves them without breaking DBCS boundaries, to be verified on real hardware later).
