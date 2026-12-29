# SPEC-0030: PC-98 IDE HDD (`.hdi`) IPL & Kernel Boot

- Status: Implemented (Stage 2 — full FAT16 single-sector cache in `FAT_SEG`, `<= 32 MB`)
- Unit: `boot/hd-ipl`
- Paired test: `tests/boot/run_hdd_boot_unicorn.py`

## 1. Identity

Specification for booting from an IDE HDD image (`.hdi`, 512 B/sector, PC-98 partition table, FAT12/FAT16) in a NEC PC-98 compatible environment (`pc98-clean-bios`), loading `KERNEL.SYS` to `0060:0000`, and starting the kernel.

## 2. Reference evidence

- `pc98-clean-bios` `bios/src/ide/ide.c` (`ide_boot_body` / `ide_transfer`):
  - Loads LBA 0 and LBA 1 (1024 B total) to `1FC0:0000` and checks the `"IPL1"` signature at `+4..+7` of the first sector.
  - Sets `[0000:0584h] = 0x80` and far jumps to `1FC0:0000` with `DS=0, ES=0, BP=0, IF=1`.
  - `INT 1Bh` IDE LBA format (`AL = 00h`, `AH = 06h` READ / `05h` WRITE): `CX = LBA[15:0]`, `DL = LBA[23:16]`, `BX = byte count (multiple of 512)`, `ES:BP = buffer`.
  - Geometry cache: `[0000:05F0h]` = cylinders, `[0000:05F2h]` = heads, `[0000:05F4h]` = sectors/track (all 16-bit words).

## 3. IPL Contract (`src/boot/hd_ipl.asm`)

- Load address: `1FC0:0000` (replaces only LBA 0; preserves the PC-98 partition table in LBA 1 = `0x200..0x3FF`).
- First 8 bytes: `EB xx 90 00 'I' 'P' 'L' '1'`.
- Converts the starting CHS (`+0x08` sec, `+0x09` head, `+0x0A..0x0B` cyl) of the first active partition (32 B entries starting at `1FC0:0200`, `mid != 0`) to `part_lba` using H/S from `[0000:05F0h..05F5h]`.
- Reads the BPB (512 B) at `part_lba`, searches FAT1 and the root directory for `"KERNEL  SYS"`, and follows the FAT12 or FAT16 cluster chain to load it at `0060:0000`.
- Registers on transition to kernel:
  - `AL = 0x80` (`boot_dev`)
  - `BX = 0x4844` (`"HD"` magic)
  - `DX = part_lba[15:0]`, `CX = part_lba[31:16]`

## 4. Kernel Contract (`src/kernel/entry.asm`)

- At startup, if `boot_dev == 0x80` and `BX == 0x4844`, enables HDD mode (`disk_is_hdd = 1`, `disk_part_lba = CX:DX`).
- Initializes `disk_bps` (512), `disk_spc`, `disk_fat_lba`, `disk_fat_secs`, `disk_root_lba`, `disk_root_secs`, `disk_data_lba`, `disk_is_fat16`, and `disk_max_cl` from the BPB, and performs sector I/O via `INT 1Bh AL=00h AH=06h/05h` (LBA mode).
- Under FAT16, uses `FAT_SEG` (`9800:0000`) as a **512 B single-sector FAT16 cache** (`hdd_fat_cached_sec` / `hdd_fat_sec_dirty`), enabling access to cluster numbers exceeding 1,024 clusters (1 MB) up to 32 MB (16-bit LBA range).
- Even when booting from FDD 2HD (`boot_dev != 0x80`), if BIOS work area `0000:05F2h` (heads) / `0000:05F4h` (spt) are non-zero during kernel initialization, reads LBA 1's PC-98 partition table via `INT 1Bh AL=00h AH=06h` and, if a first active partition is found, mounts it as **`C:` (`hdd_drv_num = 2`, `num_drives = 3`)**.
- When booting from HDD, mounts it as **`A:` (`hdd_drv_num = 0`, `num_drives = 2`)** as before.
- When booting from FDD 2HD with no HDD detected, leaves `disk_is_hdd = 0` and `num_drives = 2`, preserving existing behavior.

## 5. `UNVERIFIED`

- Booting from SASI 256 B/sector HDD images (`.hdi` `sasi10`/`sasi20`/`sasi40`) is out of scope.
- Multi-partition switching (mounting the second and subsequent partitions) is a follow-up task.
- Actual boot time and BM-DMA path on `pc98-gui` will be verified after implementation.
