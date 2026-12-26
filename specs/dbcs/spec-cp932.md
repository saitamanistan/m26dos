# SPEC-0004: 日本語（CP932 / DBCS）文字処理

- Status: Implemented (Phase 2 — seed mapping table, Green)
- Unit: `dbcs/cp932`
- Paired test: `tests/unit/test_cp932.c`（`tests/unit/run_phase2_tests.py`）

## 1. Identity

`m26dos` のパス解析・ファイル名比較・大文字変換・`INT 21h AX=6300h` および VFAT LFN 変換（UTF-16LE ⇔ CP932）で共有する日本語（CP932 / Shift_JIS）DBCS 処理契約。

## 2. Reference evidence

- Microsoft / IBM / NEC PC-98 MS-DOS 規約:
  - `INT 21h AX=6300h` が返す CP932 DBCS リードバイト範囲は `(0x81, 0x9F), (0xE0, 0xFC), (0x00, 0x00)`。
  - Shift_JIS / CP932 の 2 バイト目（トレイルバイト）有効範囲は `0x40..0x7E`, `0x80..0xFC`。
  - 半角カタカナは 1 バイト文字 `0xA1..0xDF`。
  - 2 バイト目に `0x5C`（`\`）を含む代表文字: `表` (`0x95 0x5C`), `ソ` (`0x83 0x5C`), `能` (`0x94 0x5C`), `構` (`0x8D 0x5C`), `十` (`0x8F 0x5C`), `申` (`0x90 0x5C`)。
- FreeDOS(98)（`fdkernel`）・DOSBox-X（クリーンルーム参照）: パス区切り・ワイルドカード・大文字化は必ず文字列先頭からリードバイト状態を追跡して走査する必要がある。

## 3. Inputs / Outputs / API Contract (`src/dbcs/cp932.h`)

カーネル（16bit 実モード）へそのまま組み込めるよう、動的メモリ確保なし・固定バッファ前提で定義する。

### 3.1 リードバイト・文字種判定
- `int cp932_is_lead_byte(uint8_t b)`:
  - `0x81..0x9F` または `0xE0..0xFC` なら `1`、それ以外は `0`。
- `int cp932_is_trail_byte(uint8_t b)`:
  - `0x40..0x7E` または `0x80..0xFC` なら `1`、それ以外は `0`。
- `const uint8_t *cp932_dbcs_table(void)`:
  - `{ 0x81, 0x9F, 0xE0, 0xFC, 0x00, 0x00 }` の 6 バイト静的テーブルを返す（`INT 21h AX=6300h` の `DS:SI` ソース）。

### 3.2 DBCS 安全走査・大文字化
- `size_t cp932_char_len(const uint8_t *s, size_t max_len)`:
  - `max_len == 0` なら `0`。
  - `max_len >= 2` かつ `is_lead(s[0])` かつ `is_trail(s[1])` なら `2`。
  - それ以外（ASCII、半角カナ、不正トレイルバイト、末尾孤立リードバイト）は `1`。
- `uint8_t cp932_ascii_upper(uint8_t b)`:
  - `'a'..'z'` のみ `'A'..'Z'` に変換。
- `void cp932_strupr_inplace(uint8_t *s)`:
  - DBCS 2 バイト目をスキップしつつ、1 バイト ASCII `'a'..'z'` のみを大文字化する（`0x81..` の後続バイトが `0x61..0x7A` でも破壊しない）。
- `int cp932_stricmp(const uint8_t *a, const uint8_t *b)`:
  - DBCS 境界を保った大文字・小文字無視比較（1 バイト ASCII `'a'..'z'` のみ折り畳む。一致なら `0`）。

### 3.3 パス区切り検索（`0x5C` 問題対応）
- `const char *cp932_last_sep(const char *path)`:
  - 先頭から DBCS 文字境界で走査し、1 バイト文字としての `'\'`（`0x5C`）または `'/'`（`0x2F`）の最後の位置を返す。見つからなければ `NULL`。
  - **`表` (`95 5C`) や `ソ` (`83 5C`) 等の 2 バイト目 `0x5C` を絶対にパス区切りと誤認しない。**
- `const char *cp932_last_dot(const char *name)`:
  - ベース名先頭から DBCS 文字境界で走査し、最後の 1 バイト `'.'`（`0x2E`）の位置を返す。見つからなければ `NULL`。

### 3.4 UTF-16LE (UCS-2) ⇔ CP932 変換
- `int cp932_to_utf16(const uint8_t *src, size_t src_len, uint16_t *dst, size_t dst_cap, size_t *out_len)`:
  - ASCII `0x00..0x7F` → 同値 `0x0000..0x007F`。
  - 半角カナ `0xA1..0xDF` → `0xFF61..0xFF9F`。
  - 主要漢字・かな（Phase 2 ではテーブル登録文字、将来全 CP932 へ拡張）を正確にマッピング。
  - 未登録文字・孤立リードバイトは `'_'` (`0x005F`) または `0xFFFD` ではなく **`UNVERIFIED`** な置き換え方針を固定しない（現段階は `0x003F` `'?'` 置換を明示契約とし、戻り値 `0` = 完全変換 / `1` = 置換あり / `-1` = 出力バッファ不足）。
- `int utf16_to_cp932(const uint16_t *src, size_t src_len, uint8_t *dst, size_t dst_cap, size_t *out_len)`:
  - ASCII `0x0000..0x007F` → 1 バイト同値。
  - 半角カナ `0xFF61..0xFF9F` → 1 バイト `0xA1..0xDF`。
  - テーブル登録の日本語文字 → 2 バイト CP932。
  - 未登録文字は `'_'` (`0x5F`) または `'?'` (`0x3F`) のうち **`'?'` (`0x3F`)** に置換し、戻り値 `1` を返す。バッファ不足は `-1`。

## 4. Side effects

- なし（すべて純粋関数・静的リードオンリーテーブル）。

## 5. Caller expectations

- `SPEC-0005`（VFAT/LFN）が UTF-16LE ⇔ CP932 変換・大文字化・比較を利用する。
- `SPEC-0007`（`COMMAND.COM`）の行編集・Tab 補完・パス分割が `cp932_char_len` / `cp932_last_sep` を利用する。
- `INT 21h AX=6300h` が `cp932_dbcs_table()` を返す。

## 6. Status

- Status: **Implemented (Phase 2)** — `tests/unit/run_phase2_tests.py` (`test_cp932`) で全アサーション通過（Red → Green）。全 CP932 拡張漢字テーブルは後続で差し替え予定。

## 7. `UNVERIFIED`

- NEC 特殊文字・IBM 拡張漢字・外字領域（`0x8740..0x879C`, `0xED40..0xFC4B`, `0xF040..0xF9FC`）の全件マッピング表は Phase 2 では未搭載（後続で完全 CP932 テーブルに差し替え可能にする）。
- Windows/DOSBox-X における変換不能文字の置換文字差異（`'_'` vs `'?'`）は実機クロスチェックで要確認（本 Phase 2 の内部テスト契約は `'?'`）。
