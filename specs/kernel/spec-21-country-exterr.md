# SPEC-0042: `INT 21h AH=38h`（日本国別情報） / `AH=59h`（拡張エラー詳細）

- Status: Implemented
- Unit: `kernel/int21-country-exterr`
- Paired test: `tests/boot/run_country_exterr_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=38h`（国別情報取得・日本 `81`）および `AH=59h`（拡張エラー情報の `BH`/`BL`/`CH` クラス分類）。

## 2. Contracts

- **`INT 21h AX=3800h`**（`DS:DX` = 34B バッファ）:
  - 出力: `AX=81, BX=81, CF=0`
  - テーブル主要項目:
    - `+0x00` (`word`): 日付形式 = `2`（YY/MM/DD）
    - `+0x02` (`5B`): 通貨記号 = `'\'` (`0x5C`) + NUL 埋め
    - `+0x07` (`2B`): 桁区切り = `','`, `0`
    - `+0x09` (`2B`): 小数点 = `'.'`, `0`
    - `+0x0B` (`2B`): 日付区切り = `'/'`, `0`
    - `+0x0D` (`2B`): 時刻区切り = `':'`, `0`
    - `+0x0F` (`byte`): 通貨形式 = `0`
    - `+0x10` (`byte`): 通貨小数桁 = `0`
    - `+0x11` (`byte`): 時刻形式 = `1`（24 時間）
    - `+0x16` (`2B`): データリスト区切り = `','`, `0`
- **`INT 21h AH=59h`**（`BX = 0`）:
  - `AX = last_err_ax`
  - エラーコードに応じた `BH`（Error Class）/ `BL`（Suggested Action）/ `CH`（Locus）を返す（例: `0002h`/`0003h` → `BH=08h, BL=03h, CH=02h`）。

## 3. `UNVERIFIED`

- PC-98 実機 MS-DOS 3.3C における `AH=30h` の `BH`（OEM バイト）値および `38h` の `case-map` 関数ポインタ（`+0x12..+0x15`）は未確認。
