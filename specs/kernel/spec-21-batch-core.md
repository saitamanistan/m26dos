# SPEC-0013: MS-DOS 3.30 `INT 21h` コア機能バッチ

- Status: Implemented (Phase 4.2 — 15/15 batch checks Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/int21-batch-core`
- Paired test: `tests/boot/run_int21_batch_unicorn.py`

## 1. Identity

`specs/kernel/INDEX.md` の MS-DOS 3.30 基準で不足していた読み取り・システム情報・制御系 `INT 21h` 関数群を一括で定義する。

## 2. Contracts

| AH / AX | 機能 | 入力 | 出力 / 副作用 |
|---|---|---|---|
| `0Ah` | バッファ付き行入力 | `DS:DX` = `[max][actual][buf...]` | `Enter` まで読込、`actual` と `CR` を格納 |
| `0Ch` | バッファクリア＋入力 | `AL` = `01h/06h/07h/08h/0Ah` | キーバッファを空にして指定関数を実行 |
| `0Dh` | ディスクフラッシュ | — | `CF=0` |
| `0Eh` | カレントドライブ選択 | `DL` = drive | `cur_drive` 更新、`AL` = 論理ドライブ数（既定 `26` または `1`、Phase 4.2 は `1`） |
| `2Ah` | 日付取得 | — | `CX` = 年 (`2026`), `DH` = 月 (`12`), `DL` = 日 (`26`), `AL` = 曜日 (`6`)（実 RTC 連携は `UNVERIFIED`） |
| `2Ch` | 時刻取得 | — | `CH` = 時 (`12`), `CL` = 分 (`0`), `DH` = 秒 (`0`), `DL` = 1/100秒 (`0`)（実 RTC 連携は `UNVERIFIED`） |
| `2Eh` | ベリファイ設定 | `AL` = `0/1` | `verify_flag = AL` |
| `3300h/01h` | `Ctrl+Break` 取得/設定 | `DL` = `0/1` (set) | `DL` = 状態 |
| `3306h` | True DOS Version | — | `BL=3, BH=30, DL=0, DH=0` |
| `36h` | 空き容量取得 | `DL` = drive (`0`=既定, `1`=`A:`, `2`=`B:`, `3`=`C:`(HDDマウント時)) | 2HD FDD: `AX=1`, `CX=1024`, `DX=1221`, `BX`=FAT12空きクラスタ数。HDD (FAT16): `AX=disk_spc`, `CX=512`, `DX=disk_max_cl-2`, `BX`=FAT16空きクラスタ数。無効ドライブ: `AX=FFFFh` |
| `38h` | 国別情報取得 | `AL=0`, `DS:DX` = 34B buf | `BX=81`（日本）, `CF=0`（詳細テーブルは `UNVERIFIED`） |
| `42h` | `LSEEK` | `AL=0/1/2`, `BX` = handle, `CX:DX` = offset | `pos_lo` / `curr_cluster` 更新、`DX:AX` = 新位置、`CF=0`（不正ハンドル `AX=0006h`） |
| `4400h` | `IOCTL` デバイス情報 | `BX` = handle | `0..4`: `DX=0083h`（CON デバイス）、`5..8`: `DX=0000h`（ディスクファイル） |
| `50h` | カレント PSP 設定 | `BX` = PSP seg | `cur_psp = BX` |
| `51h`/`62h` | カレント PSP 取得 | — | `BX = cur_psp` |
| `54h` | ベリファイ取得 | — | `AL = verify_flag` |
| `5700h` | ファイル日時取得 | `BX` = handle | `CX` = time, `DX` = date, `CF=0`（未保持時は `0`） |
| `5800h/01h` | メモリ確保戦略 | `BX` = strategy (set) | `AX = alloc_strat`, `CF=0` |
| `59h` | 拡張エラー取得 | `BX=0` | `AX = last_err_ax`, `BH=1, BL=1, CH=1` |
| `60h` | `TRUENAME` | `DS:SI` = src, `ES:DI` = dst | `"A:\\<NAME>\0"` を格納、`CF=0` |
| `68h` | `FFLUSH` | `BX` = handle | 有効ハンドルなら `CF=0`、無効なら `AX=0006h, CF=1` |

## 3. `UNVERIFIED`

- `2Ah`/`2Ch` の PC-98 `INT 1Ah` リアルタイムクロック連携は未接続（Phase 4.2 は決定的な固定値を返す）。
- `38h` 国別情報テーブル（34 バイト）の通貨/日付/時刻区切り各フィールドの厳密値は `UNVERIFIED`。
- `42h` の 64 KiB 超（`DX != 0`）ファイル位置および負のシーク境界は後続で 32bit 演算へ拡張する。
- 書込系（`3Ch` CREAT, `40h` WRITE, `41h` UNLINK, `39h..3Bh` ディレクトリ操作, `56h` RENAME）および `INT 21h AX=71xxh` LFN API ディスパッチは次バッチで実装する。
