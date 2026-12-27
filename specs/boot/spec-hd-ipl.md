# SPEC-0030: PC-98 IDE HDD (`.hdi`) IPL & カーネル起動

- Status: Implemented (Stage 2 — full FAT16 single-sector cache in `FAT_SEG`, `<= 32 MB`)
- Unit: `boot/hd-ipl`
- Paired test: `tests/boot/run_hdd_boot_unicorn.py`

## 1. Identity

NEC PC-98 互換環境（`pc98-clean-bios`）の IDE HDD イメージ（`.hdi`, 512 B/sector, PC-98 パーティションテーブル, FAT12/FAT16）からブートし、`KERNEL.SYS` を `0060:0000` へロードして起動する仕様。

## 2. Reference evidence

- `pc98-clean-bios` `bios/src/ide/ide.c` (`ide_boot_body` / `ide_transfer`):
  - LBA 0 と LBA 1（計 1024 B）を `1FC0:0000` へロードし、先頭セクタ `+4..+7` の `"IPL1"` シグネチャを確認する。
  - `[0000:0584h] = 0x80` を設定し、`DS=0, ES=0, BP=0, IF=1` で `1FC0:0000` へ far jump する。
  - `INT 1Bh` IDE LBA 形式（`AL = 00h`, `AH = 06h` READ / `05h` WRITE）: `CX = LBA[15:0]`, `DL = LBA[23:16]`, `BX = バイト数（512 の倍数）`, `ES:BP = バッファ`。
  - ジオメトリキャッシュ: `[0000:05F0h]` = cylinders, `[0000:05F2h]` = heads, `[0000:05F4h]` = sectors/track（いずれも word）。

## 3. IPL 契約 (`src/boot/hd_ipl.asm`)

- ロード先: `1FC0:0000`（LBA 0 のみ置き換え、LBA 1 = `0x200..0x3FF` の PC-98 パーティションテーブルは保持）。
- 先頭 8 バイト: `EB xx 90 00 'I' 'P' 'L' '1'`。
- 先頭アクティブパーティション（`1FC0:0200` から 32 B エントリ、`mid != 0`）の開始 CHS（`+0x08` sec, `+0x09` head, `+0x0A..0x0B` cyl）を `[0000:05F0h..05F5h]` の H/S で `part_lba` へ変換する。
- `part_lba` の BPB（512 B）を読み、FAT1・ルートディレクトリから `"KERNEL  SYS"` を検索し、FAT12 または FAT16 チェーンをたどって `0060:0000` へロードする。
- カーネル遷移時のレジスタ:
  - `AL = 0x80` (`boot_dev`)
  - `BX = 0x4844` (`"HD"` マジック)
  - `DX = part_lba[15:0]`, `CX = part_lba[31:16]`

## 4. カーネル側契約 (`src/kernel/entry.asm`)

- 起動時に `boot_dev == 0x80` かつ `BX == 0x4844` の場合、HDD モード（`disk_is_hdd = 1`, `disk_part_lba = CX:DX`）を有効化する。
- BPB から `disk_bps`（512）、`disk_spc`、`disk_fat_lba`、`disk_fat_secs`、`disk_root_lba`、`disk_root_secs`、`disk_data_lba`、`disk_is_fat16`、`disk_max_cl` を初期化し、`INT 1Bh AL=00h AH=06h/05h`（LBA 形式）でセクタ I/O を行う。
- FAT16 時は `FAT_SEG`（`9800:0000`）を **512 B 単一セクタ FAT16 キャッシュ**として使用し（`hdd_fat_cached_sec` / `hdd_fat_sec_dirty`）、1,024 クラスタ（1 MB）を超えるクラスタ番号（最大 32 MB / 16-bit LBA 範囲）へアクセス可能にする。
- FDD 2HD ブート（`boot_dev != 0x80`）時も、カーネル初期化時に BIOS ワークエリア `0000:05F2h`（heads）/ `0000:05F4h`（spt）が非 0 であれば LBA 1 の PC-98 パーティションテーブルを `INT 1Bh AL=00h AH=06h` で読み取り、先頭アクティブパーティションが見つかれば **`C:`（`hdd_drv_num = 2`, `num_drives = 3`）** としてマウントする。
- HDD ブート時は従来通り **`A:`（`hdd_drv_num = 0`, `num_drives = 2`）** としてマウントする。
- HDD が検出されない FDD 2HD ブート時は `disk_is_hdd = 0`, `num_drives = 2` のままで既存動作を変更しない。

## 5. `UNVERIFIED`

- SASI 256 B/sector HDD イメージ（`.hdi` `sasi10`/`sasi20`/`sasi40`）での起動は対象外。
- 複数パーティション切替（2 番目以降のパーティションのマウント）は後続タスク。
- `pc98-gui` 上での実測起動時間・BM-DMA 経路は実装後に確認する。
