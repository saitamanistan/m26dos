# SPEC-0005: FAT12/16 & VFAT ロングファイルネーム（LFN）

- Status: Implemented (Phase 2 — pure data layer, Green)
- Unit: `fs/vfat-lfn`
- Paired test: `tests/unit/test_vfat_lfn.c`（`tests/unit/run_phase2_tests.py`）

## 1. Identity

FAT12 / FAT16 ボリューム上の VFAT ロングファイルネーム（LFN）ディレクトリエントリの符号化・復号、8.3 短ファイル名（SFN）生成・衝突回避、チェックサム計算・検証の契約。

## 2. Reference evidence

- Microsoft FAT / VFAT Specification および DOSBox-X / FreeDOS の観測可能な互換規約（クリーンルーム参照）:
  - LFN エントリは 32 バイトで、属性バイト（offset `0x0B`）は **`0x0F`**（`READ_ONLY | HIDDEN | SYSTEM | VOLUME_ID`）。
  - 1 つの LFN エントリは UTF-16LE（UCS-2）文字を **13 文字** 格納する:
    - offset `0x01..0x0A`: 5 文字（10 bytes）
    - offset `0x0E..0x19`: 6 文字（12 bytes）
    - offset `0x1C..0x1F`: 2 文字（4 bytes）
  - offset `0x00`（sequence number）: 1-based（`0x01..0x14`）、先頭（物理的に最初、論理的に末尾）のエントリは bit 6（`0x40`）を立てる。
  - offset `0x0C`（type）= `0x00`、offset `0x1A..0x1B`（firstClusterLO）= `0x0000`。
  - offset `0x0D`（checksum）: 紐づく 11 バイト SFN から計算する 8 ビット回転加算チェックサム:
    - `sum = 0` から 11 バイトを順に `sum = (((sum & 1) ? 0x80 : 0) + (sum >> 1) + name[i]) & 0xFF`。
  - 最後の LFN エントリで 13 文字未満の残りは、直後の 1 文字を `0x0000`（NUL 終端）、さらに残りを `0xFFFF` で埋める。13 のちょうど倍数の場合は `0x0000` / `0xFFFF` パディングなし。
  - LFN 最大長は **255 文字**（最大 20 エントリ = `0x14`）。
  - ディレクトリ上は逆順（最高 seq + `0x40` → ... → seq `0x01` → 直後に SFN エントリ）に並ぶ。

## 3. Inputs / Outputs / API Contract (`src/fs/vfat_lfn.h`)

### 3.1 定数
- `VFAT_ATTR_LFN = 0x0F`
- `VFAT_LAST_LONG_ENTRY = 0x40`
- `VFAT_CHARS_PER_ENTRY = 13`
- `VFAT_MAX_LFN_CHARS = 255`
- `VFAT_MAX_LFN_ENTRIES = 20`

### 3.2 チェックサム
- `uint8_t vfat_sfn_checksum(const uint8_t sfn11[11])`:
  - 11 バイト（空白埋め大文字 8.3）から 8 ビット LFN チェックサムを返す。

### 3.3 LFN エントリ符号化・復号
- `int vfat_encode_lfn(const uint16_t *name, size_t name_len, uint8_t checksum, uint8_t *out_entries, size_t out_cap_entries, size_t *out_count)`:
  - `name_len == 0` または `name_len > 255` なら `-1`。
  - 必要エントリ数 `n = (name_len + 12) / 13`。`out_cap_entries < n` なら `-1`。
  - `out_entries` に **ディスク上の並び順**（`seq = n | 0x40` から `seq = 1` まで）で 32 バイト × `n` を書き込む。
  - 各エントリで `attr = 0x0F`, `type = 0`, `checksum = checksum`, `firstClusterLO = 0`。
  - 末尾文字の直後が余る場合、1 文字を `0x0000`、残りを `0xFFFF` で埋める。
- `int vfat_decode_lfn_sequence(const uint8_t *entries, size_t entry_count, uint8_t expected_checksum, uint16_t *out_name, size_t out_cap, size_t *out_len)`:
  - ディスク上の並び順で渡された連続 LFN エントリ列を検証・復号する。
  - 検証条件:
    - `entry_count >= 1 && entry_count <= 20`
    - 各エントリの `attr == 0x0F`
    - 先頭エントリに `0x40` フラグが立っており、番号 `(seq & 0x3F) == entry_count`
    - 番号が `entry_count, entry_count-1, ..., 1` と連続
    - すべてのエントリの `checksum == expected_checksum`
  - どれか違反していれば `-1`（呼び出し側は破損/孤立 LFN として安全にスキップし、SFN にフォールバックする）。
  - `0x0000` で終端し、出力 UTF-16LE 文字数を `*out_len` に格納して `0` を返す。

### 3.4 8.3 短ファイル名（SFN）生成・衝突回避
- `int vfat_generate_sfn(const char *lfn_cp932, uint8_t out_sfn11[11], int numeric_tail)`:
  - `numeric_tail <= 0`: 通常の 8.3 形式（空白埋め大文字）。収まりきらない場合や不正文字/複数ドット/スペースを含む場合は `~1` 付与を許容する。
  - `numeric_tail >= 1`（例: `1`〜`999999`）: ベース名末尾を `~<N>` に置換して必ず 8 バイト以内に収める（例: `~1`, `~2`, ..., `~10`）。
  - DBCS 文字の途中で 8 バイト/3 バイト境界を分断しない（**2 バイト文字がはみ出す場合は丸ごと落とす**）。
  - 拡張子は最後の `.`（`cp932_last_dot` を使用、`0x5C` や DBCS を誤認しない）以降から最大 3 バイト取得する。
  - SFN 禁止文字（スペース、`.`, `"`, `*`, `+`, `,`, `/`, `:`, `;`, `<`, `=`, `>`, `?`, `[`, `\`, `]`, `|`）は `_` に置換（スペース・先頭ドットは除去）。
  - 戻り値: `0` = 成功、`-1` = 無効な入力（空名等）。
- `int vfat_make_unique_sfn(const char *lfn_cp932, int (*exists_fn)(const uint8_t sfn11[11], void *ctx), void *ctx, uint8_t out_sfn11[11])`:
  - まず短縮なしの素直な 8.3（収まり、変換・重複なし）を試し、既存と衝突する場合は `numeric_tail = 1, 2, ...` で未使用の SFN を返す。

## 4. Side effects

- なし（本モジュールは純粋なデータ構造・アルゴリズム層）。ディスク I/O 層との結合は Phase 3 で行う。

## 5. Caller expectations

- 生成した LFN エントリとチェックサムを DOSBox-X / Windows / `pc98-disk` 等から検査しても破損していないこと。
- 2 バイト目に `0x5C` を含む日本語名でも、`cp932_last_dot` / DBCS 境界保護により SFN バイト列が壊れないこと。

## 6. Status

- Status: **Implemented (Phase 2)** — `tests/unit/run_phase2_tests.py` (`test_vfat_lfn`) で全アサーション通過（Red → Green）。ディスク I/O 層・`INT 21h AX=71xxh` 結合は Phase 3 で実施。

## 7. `UNVERIFIED`

- `numeric_tail` が 4 桁以上になったときのハッシュ付き短縮（Windows 互換の 16bit ハッシュ挿入）は Phase 2 では未規定（M1 では単純連番 `~1`..`~9999` を採用）。
- 1 バイト ASCII 以外の全角文字を含む SFN 名の Windows/PC-98 実機間における細部正規化規則は `UNVERIFIED`（Phase 2 では DBCS 境界を壊さない保持方針とし、後続で実機検証する）。
