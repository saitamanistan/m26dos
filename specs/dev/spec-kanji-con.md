# SPEC-0006 (漢字表示サブセット): Shift_JIS → PC-98 テキスト VRAM 2 セル出力

- Status: Implemented (Phase 4 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `dev/kanji-con`
- Paired test: `tests/boot/run_exe_kanji_unicorn.py`

## 1. Identity

`con_putc`（`INT 21h AH=02h/09h`、`INT 29h`、`ECHO`、`TYPE` 共通）で **Shift_JIS（CP932）の 2 バイト文字** を PC-98 テキスト VRAM（`A000:0000`）の 2 セル漢字コードへ変換して出力する仕様。

## 2. 変換規約（標準 Shift_JIS → JIS X 0208）

- リードバイト: `0x81..0x9F` または `0xE0..0xFC`
- トレイルバイト: `0x40..0x7E` または `0x80..0xFC`
- 変換式:
  1. `hi = (lead <= 0x9F) ? (lead - 0x71) * 2 + 1 : (lead - 0xB1) * 2 + 1`
  2. `if trail >= 0x9F`: `hi += 1; lo = trail - 0x7E`
  3. `else if trail >= 0x80`: `lo = trail - 0x20`
  4. `else`: `lo = trail - 0x1F`
- PC-98 テキスト VRAM 格納値（`A000:di`、リトルエンディアン 16bit）:
  - 左半分セル（`di`）: `low = (hi - 0x20)`, `high = lo`
  - 右半分セル（`di + 2`）: `low = (hi - 0x20) | 0x80`, `high = lo`
- 行末保護: `cur_col >= 79` のときは先に改行して行頭から 2 セル書き込む。

### 検証ベクトル: `表` (`0x95 0x5C`)
- `hi = (0x95 - 0x71) * 2 + 1 = 0x49`
- `lo = 0x5C - 0x1F = 0x3D`
- `hi - 0x20 = 0x29`
- 左セルワード = `0x3D29`、右セルワード = `0x3DA9`

## 3. エスケープシーケンス処理（CON）

`con_putc` は以下の PC-98 / VT52 制御シーケンスを画面に印字せず処理する：
- `ESC [ ... <final>`（CSI、終端バイト `0x40..0x7E`）: シーケンスを消費して通常モードに戻る（例: `ESC[>3l`, `ESC[>1h`）。
- `ESC = <row> <col>`（カーソル移動）: `row - 0x20` が `0..24`、`col - 0x20` が `0..79` の範囲内であれば `cur_row` / `cur_col` を更新しカーソルを同期する。
- その他の `ESC <x>`（例: `ESC!`, `ESC"`）: 2 バイト目を消費して通常モードに戻る。

## 4. `UNVERIFIED`

- 半角カタカナ（`0xA1..0xDF`）は PC-98 TVRAM へそのまま 1 バイト格納（`0x00A1..0x00DF`）。
- NEC 選定漢字・IBM 拡張漢字の特殊変換は後続で `cp932.c` 統合時に拡張する。
