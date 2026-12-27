# SPEC-0003 (Phase 3.7): ハンドルファイル読込 (`3Dh/3Eh/3Fh`) & `Tab` 補完

- Status: Implemented (Phase 3.7 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/file-io-tab`
- Paired test: `tests/boot/run_file_tab_unicorn.py`

## 1. Identity

`INT 21h` の最小ハンドルベースファイル読込 API（`3Dh` OPEN, `3Eh` CLOSE, `3Fh` READ）と、対話プロンプト `A:\>` での **Tab 補完（コマンド名・ルートディレクトリ 8.3 名）** を追加する仕様。

## 2. Contracts

### 2.1 `INT 21h` ハンドル API（最小 4 スロット、ハンドル `5..8`）
| AH | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|
| `3Dh` | `AL` = アクセスモード（Phase 3.7 は読込 `00h` のみ）、`DS:DX` = ASCIIZ ファイル名 | `AX` = ハンドル（`5..8`） | `AX=0002h`（未検出）または `AX=0004h`（ハンドル上限） |
| `3Eh` | `BX` = ハンドル（`5..8`） | クローズ完了 | `AX=0006h`（無効ハンドル） |
| `3Fh` | `BX` = ハンドル、`CX` = 読込バイト数、`DS:DX` = バッファ | `AX` = 実読込バイト数（EOF 時は `0`） | `AX=0006h`（無効ハンドル） |

#### FAT16 / クラスタ境界・32-bit ファイルサイズ契約（Issue #62）
- **EOC 判定**: FAT12 はクラスタ番号 `>= 0x0FF8`、FAT16 は `>= 0xFFF8` のみを EOC とみなす。FAT16 の有効クラスタ `0x0FF8..0xFFF7` を途中で EOC と誤認しない。
- **クラスタサイズ**: `AH=3Fh` / `AH=40h` / `AH=42h`（`LSEEK` のクラスタ再計算）のクラスタ内オフセット計算・境界判定は `1024B` 固定ではなく、2HD FDD 時は `1024B`、HDD 時は `512 * disk_spc` バイトを使用する。
- **32-bit サイズ・シーク**: `ftab` 並列配列 `ftab_size_hi` / `ftab_pos_hi` により、`size` と `pos` を 32-bit で保持する。
  - `AH=3Dh` OPEN はディレクトリエントリの `size_hi` (`+30`) と `size_lo` (`+28`) を読み込む。
  - `AH=3Ch` / `5Bh` CREAT は `size_hi = 0`、`pos_hi = 0` で初期化する。
  - `AH=3Fh` READ は 32-bit の残量 `size - pos` にクランプし、`pos` を 32-bit 加算する。
  - `AH=40h` WRITE は `pos` / `size` を 32-bit 更新し、`CX=0` の切り詰めは `pos_hi:pos_lo` が両方 `0` のときのみクラスタチェーンを全解放する。
  - `ftab_sync_dir_entry` はディレクトリエントリの `+30` (`size_hi`) を `ftab_size_hi` の値で保存し、`0` で潰さない。
  - `AH=42h` LSEEK は `CX:DX` 32-bit オフセットを処理し、`DX:AX` で新しい 32-bit 位置を返す。
  - `AH=45h` / `46h` (DUP/DUP2) は並列配列（`ftab_dir_cl`, `ftab_size_hi`, `ftab_pos_hi`）も複製する。

### 2.2 `Tab` 補完（`A:\>` プロンプト）
- 入力行（`cmd_buf`）で `Tab`（`0x09`）が押されたとき:
  - 現在のトークン（末尾スペース以降、または先頭）をプレフィックスとして大文字・小文字無視で検索する。
  - 内部コマンド一覧（`VER`, `DIR`, `TYPE`, `ECHO`, `CLS`, `HELP`）またはルートディレクトリのファイル名に前方一致する最初の候補で残りの文字を補完し、コンソールにも出力する。
- 一致候補がなければ何もしない（ビープなし）。

## 3. `UNVERIFIED`

- 書込（`3Ch` CREAT / `40h` WRITE）・シーク（`42h` LSEEK）・`41h` UNLINK・ハンドル継承・標準ハンドル `0..4` への `3Fh` 透過は Phase 4 で規定する。
- 複数候補の巡回・日本語 LFN 名の自動クォート補完は Phase 4（`SPEC-0007`）で拡張する。
