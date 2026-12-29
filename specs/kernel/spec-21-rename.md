# SPEC-0051: `INT 21h AH=56h` (`RENAME` Within Subdirectories & Across Directories)

- Status: Implemented
- Unit: `kernel/int21-rename-subdir`
- Paired test: `tests/boot/run_rename_subdir_unicorn.py`

## 1. Identity

Contract for `INT 21h AH=56h` (`RENAME`) based on MS-DOS 3.30, supporting renaming within the same subdirectory and moving files across directories.

## 2. Contracts

- Inputs: `DS:DX` = old path ASCIIZ, `ES:DI` = new path ASCIIZ (supports drive prefixes and subdirectory hierarchies)
- Within the same directory: replaces the old entry's 11B SFN with the new name, syncs, and returns `CF=0`.
- Across different directories: allocates a free slot in the destination directory, writes the 32B entry (with the new SFN), marks the old entry `0xE5` (deleted), syncs, and returns `CF=0`.
- When missing: `CF=1, AX=0002h` (old file not found / parent directory not found).

## 3. `UNVERIFIED`

- Checking `AX=0050h`/`0005h` when a file with the same name already exists in the destination, and moving directories themselves, are deferred to future work.
