# SPEC-0033: VFAT LFN Multi-Entry Create, Search, and Delete (`INT 21h AX=716Ch / 7141h`)

- Status: Implemented
- Unit: `kernel/vfat-lfn-write`
- Paired test: `tests/boot/run_lfn_vfat_unicorn.py`

## 1. Identity

Specification for contiguously creating, searching, and deleting standard VFAT `0x0F` entry sequences (13 characters per entry, stored in reverse order, with checksum, `0x0000` terminator + `0xFFFF` padding) and `~1..~9` short name (SFN) entries on the FAT12/16 root directory for long file names (LFNs) exceeding 8.3.

## 2. Reference Evidence

- Microsoft FAT / VFAT Long File Name public specification (aligned with the `src/fs/vfat_lfn.c` contract):
  - Checksum: `sum = ((sum & 1) ? 0x80 : 0) + (sum >> 1) + sfn[i]` (across 11 bytes)
  - Attribute `0x0F`, type `0x00`, first cluster `0x0000`
  - Sequence byte: first stored entry (last chunk) is `n_lfn | 0x40`, followed by `n_lfn - 1 .. 1`
  - Character layout (UTF-16LE): offsets `1..10` (5 chars), `14..25` (6 chars), `28..31` (2 chars)
  - Termination: `0x0000` immediately after the string, `0xFFFF` in remaining unused slots

## 3. Contracts

| `AX` | Operation | Verified Behavior |
|---|---|---|
| `716Ch` (`DX=10h/11h/12h`) | LFN Create | Writes `0x0F` sequence + SFN (`XXXXXX~1.EXT`) into `n_lfn + 1` contiguous free slots and returns a writable handle |
| `716Ch` (`DX=01h`) | LFN Open | Matches the `0x0F` sequence (with matching checksum) in the root directory case-insensitively and opens the corresponding SFN |
| `714Eh` / `714Fh` | LFN Search | Returns the original long file name in `cFileName` (handled automatically by existing implementation) |
| `7141h` | LFN Delete | After freeing the FAT chain, marks the SFN and all immediately preceding `0x0F` entries as `0xE5`, leaving no orphaned entries |

## 4. `UNVERIFIED`

- Shift_JIS / non-ASCII character UTF-16LE table conversion (currently ASCII zero-extension).
- LFN entry creation and deletion inside subdirectories.
- Hash-style short name generation beyond `~1..~9` (multi-entry support for `7156h` LFN rename is deferred to the next phase).
