# SPEC-0003 (Phase 3.6): VFAT/LFN `DIR`, `TYPE`, and External `.COM` Execution (`PSP` / `EXEC`)

- Status: Implemented (Phase 3.6 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/exec-lfn-dir`
- Paired test: `tests/boot/run_exec_lfn_unicorn.py`

## 1. Identity

Specification for the `m26dos` kernel resident in HMA (`FFFF:0010`) or TOP (`9C00:0010`) to perform the following:

1. Validate and decode **VFAT LFN entries** in the FAT12 root directory and display them in `DIR`.
2. Display the contents of a file in the root directory to the console via `TYPE <8.3 name>`.
3. Provide minimal **PSP (`0060:0000`) construction and external `.COM` program execution** (load at `0060:0100`, return to the kernel `A:\>` prompt on `INT 20h` / `INT 21h AH=4Ch` / `RET`).

## 2. Reference evidence

- `specs/fs/spec-vfat-lfn.md` (`SPEC-0005`):
  - LFN entry attribute `0x0F`, sequence `0x40|N .. 0x01`, 13 UTF-16LE chars/entry, `0x0000` terminator, SFN checksum verification.
- `specs/memory-map.md`:
  - Free conventional memory starts at `0060:0000` (634 KB in HMA / 618 KB in TOP).
- MS-DOS `.COM` execution convention:
  - `0060:0000..00FF`: 256-byte PSP (`+0x00`: `CD 20` (`INT 20h`), `+0x02`: free memory end segment `kern_ss`, `+0x80`: command-line length + argument string + `0x0D`).
  - `0060:0100`: `.COM` image start address, `CS=DS=ES=SS=PSP`, `SP=0xFFFE` (`0x0000` pushed at top of stack so `RET` termination also jumps to `INT 20h` at `PSP:0000`).

## 3. Contracts

### 3.1 `DIR` (VFAT / LFN Support)
- Reads the root directory at LBA 5..10 into `1100:0000`.
- Holds a contiguous sequence of `attr == 0x0F` LFN entries and displays the decoded name only if its checksum matches the immediately following regular SFN entry.
- Safely discards LFN entries with mismatched checksums or invalid sequence order and displays only the SFN.
- Outputs the ASCII range (`0x0001..0x007F`) as-is, and replaces non-ASCII characters with `'?'` in Phase 3.6 (full CP932 table integration follows later).

### 3.2 `TYPE <filename>`
- Searches the root directory for the file by case-insensitive 8.3 name (loads `FAT1` into `1000:0000`).
- Traverses the cluster chain and outputs `file_size` bytes to the console.
- Displays `File not found` if not found.

### 3.3 External `.COM` Execution (Prompt & `EXEC`)
- If the input does not match an internal command (`VER`, `CLS`, `ECHO`, `DIR`, `HELP`, `TYPE`), searches the root directory for `<TOKEN>.COM` (or the name with explicit extension).
- When found:
  - Builds a minimal PSP at `0060:0000` (`CD 20`, `kern_ss`, command-line tail).
  - Traverses the FAT12 cluster chain and loads the file at `0060:0100`.
  - Sets `CS=DS=ES=SS=0060h`, `SP=0xFFFE`, `[SS:SP]=0x0000`, and far-jumps to `0060:0100`.
  - After `INT 20h` / `INT 21h AH=4Ch` termination, saves `last_rc`, restores kernel `CS`/`DS`/`ES`/`SS:SP`, and returns to `A:\>`.
- If not found, displays `Bad command or file name`.

## 4. `UNVERIFIED`

- Screen display of non-ASCII (Japanese) LFNs uses `'?'` placeholders in Phase 3.6 (PC-98 kanji VRAM 2-byte JIS conversion + `cp932.c` integration will be implemented in Phase 4).
- `.EXE` loading (MZ header / relocation) and subdirectory search will be implemented in Phase 4.
- Command-line arguments other than < 256 bytes and the environment block (`PSP +0x2C`) will be defined in Phase 4.
