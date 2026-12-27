# SPEC-0014: `INT 21h` 書込・作成・削除・リネーム (`3Ch/40h/41h/56h`)

- Status: Implemented (Phase 4.3 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/int21-write-ops`
- Paired test: `tests/boot/run_write_ops_unicorn.py`

## 1. Identity

NEC PC-9800 MS-DOS 3.3C 基準のハンドル書込・作成・削除・リネーム（`3Ch`, `40h`, `41h`, `56h`）および PC-98 `INT 1Bh` セクタ書込（`AH=55h`: MFM + Seek + WRITE）を提供する仕様。

## 2. Contracts

| AH | 機能 | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|---|
| `3Ch` | ファイル作成 (`CREAT`) | `DS:DX` = ASCIIZ 名, `CX` = 属性 | 既存ならサイズ 0 に切詰＆クラスタ解放、新規なら空きスロット確保。`AX` = ハンドル (`5..8`) | `AX=0004h` (ハンドル上限) / `0050h` / `0005h` |
| `40h` | ハンドル書込 (`WRITE`) | `BX` = ハンドル, `CX` = バイト数, `DS:DX` = データ | `BX=1/2`: コンソール出力。`BX=5..`: FAT12/16 書込（必要時クラスタ割当・FAT1/2 & Dir 同期）。**`CX=0`**: 現在位置 `pos_lo` でファイルを切り詰める（`pos_lo=0` なら全クラスタ解放、`pos_lo>0` なら現在クラスタ以降を解放し EOC 化）。`AX` = 書込バイト数 | `AX=0006h` (無効ハンドル) / `0005h` (書込エラー・`flush_dirty_meta` の `CF=1` 伝搬) |
| `41h` | ファイル削除 (`UNLINK`) | `DS:DX` = ASCIIZ 名 | Dir エントリを `0xE5` にし FAT12 チェーン解放・ディスク同期 | `AX=0002h` (未検出) |
| `56h` | ファイル名変更 (`RENAME`) | `DS:DX` = 旧名, `ES:DI` = 新名 | Dir エントリの 11 バイト名を置換・ディスク同期 | `AX=0002h` (未検出) |

## 3. Side effects

- `fd_write_sectors` は PC-98 `INT 1Bh AH=55h`（MFM `0x40` | Seek `0x10` | WRITE `0x05`）で 2HD 1024B セクタを書き戻す。
- 作成・書込・削除時は **FAT1（LBA 1..2）・FAT2（LBA 3..4）・ROOT（LBA 5..10）** を同期する。

## 4. `UNVERIFIED`

- サブディレクトリ内の作成・削除・リネームおよび `39h/3Ah/3Bh` の完全階層対応は次段で拡張する。
- ディスク満杯時の厳密な部分書込戻り値、および `40h` の `CX=0`（現在位置でファイル切詰）は後続テストで確定する。
