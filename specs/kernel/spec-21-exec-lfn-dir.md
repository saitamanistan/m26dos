# SPEC-0003 (Phase 3.6): VFAT/LFN `DIR`・`TYPE`・外部 `.COM` 実行 (`PSP` / `EXEC`)

- Status: Implemented (Phase 3.6 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/exec-lfn-dir`
- Paired test: `tests/boot/run_exec_lfn_unicorn.py`

## 1. Identity

HMA（`FFFF:0010`）または TOP（`9C00:0010`）で常駐する `m26dos` カーネルから、以下を実行する仕様。

1. FAT12 ルートディレクトリの **VFAT LFN エントリを検証・復号して `DIR` に表示** する。
2. `TYPE <8.3名>` でルートディレクトリ上のファイル内容をコンソールへ表示する。
3. 最小の **PSP（`0060:0000`）構築と外部 `.COM` プログラム実行**（`0060:0100` ロード、`INT 20h` / `INT 21h AH=4Ch` / `RET` でカーネルの `A:\>` へ復帰）を提供する。

## 2. Reference evidence

- `specs/fs/spec-vfat-lfn.md`（`SPEC-0005`）:
  - LFN エントリ属性 `0x0F`、順序 `0x40|N .. 0x01`、13 UTF-16LE 文字/エントリ、`0x0000` 終端、SFN チェックサム検証。
- `specs/memory-map.md`:
  - `0060:0000` 以降が空きコンベンショナルメモリ（HMA 時 634 KB / TOP 時 618 KB）。
- MS-DOS `.COM` 実行規約:
  - `0060:0000..00FF`: 256 バイト PSP（`+0x00`: `CD 20` (`INT 20h`)、`+0x02`: 空きメモリ終端セグメント `kern_ss`、`+0x80`: コマンドライン長＋引数文字列＋`0x0D`）。
  - `0060:0100`: `.COM` イメージ開始位置、`CS=DS=ES=SS=PSP`, `SP=0xFFFE`（先頭に `0x0000` を push し、`RET` 終了時も `PSP:0000` の `INT 20h` へ飛ぶ）。

## 3. Contracts

### 3.1 `DIR`（VFAT / LFN 対応）
- LBA 5..10 のルートディレクトリを `1100:0000` に読み込む。
- 連続する `attr == 0x0F` の LFN エントリ列を保持し、直後の通常 SFN エントリとチェックサムが一致した場合のみ復号名を表示する。
- チェックサム不一致・順序異常の LFN エントリは安全に破棄し、SFN のみ表示する。
- ASCII 範囲（`0x0001..0x007F`）はそのまま出力し、非 ASCII 文字は Phase 3.6 では `'?'` に置換する（CP932 フルテーブル連携は後続）。

### 3.2 `TYPE <filename>`
- ルートディレクトリから大文字小文字無視の 8.3 名でファイルを検索（`FAT1` を `1000:0000` に読込）。
- クラスタチェーンを辿り、ファイルサイズバイト分だけコンソール出力する。
- 未検出時は `File not found` を表示する。

### 3.3 外部 `.COM` 実行（プロンプト & `EXEC`）
- 内部コマンド（`VER`, `CLS`, `ECHO`, `DIR`, `HELP`, `TYPE`）に一致しない場合、`<TOKEN>.COM`（または拡張子付き指定）をルートディレクトリから検索する。
- 見つかった場合:
  - `0060:0000` に最小 PSP を作成（`CD 20`、`kern_ss`、コマンドライン tail）。
  - FAT12 クラスタチェーンを辿って `0060:0100` へロード。
  - `CS=DS=ES=SS=0060h`, `SP=0xFFFE`, `[SS:SP]=0x0000` として `0060:0100` へ far jump。
  - `INT 20h` / `INT 21h AH=4Ch` 終了後、`last_rc` を保存し、カーネル `CS`/`DS`/`ES`/`SS:SP` を復元して `A:\>` へ復帰する。
- 見つからない場合は `Bad command or file name` を表示する。

## 4. `UNVERIFIED`

- 非 ASCII（日本語）LFN の画面表示は Phase 3.6 では `'?'` プレースホルダ（PC-98 漢字 VRAM 2 バイト JIS 変換＋`cp932.c` 統合を Phase 4 で実施）。
- `.EXE` ロード（MZ ヘッダ・リロケーション）およびサブディレクトリ検索は Phase 4 で実施。
- 256 バイト未満以外の大きなコマンドライン引数や環境変数ブロック（PSP `+0x2C`）は Phase 4 で規定。
