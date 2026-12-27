# SPEC-0043: `INT 21h AH=65h`（拡張国別情報） / `AX=6602h`（コードページ設定）

- Status: Implemented
- Unit: `kernel/int21-ext-country`
- Paired test: `tests/boot/run_ext_country_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AX=6501h`（拡張国別情報一般テーブル取得）および `AX=6601h`/`6602h`（グローバルコードページ取得/設定）の契約。

## 2. Contracts

- **`INT 21h AX=6601h`**: `BX = DX = cur_cp`（既定 `932`）、`CF = 0`。
- **`INT 21h AX=6602h`**（`BX` = code page）:
  - `932`（CP932）または `437`（US）なら `cur_cp = BX, CF = 0`。
  - 未対応コードページは `CF = 1, AX = 0001h`（`cur_cp` は変更しない）。
- **`INT 21h AX=6501h`**（`ES:DI` = 出力バッファ, `CX` = バッファ長）:
  - `[0]=01h`, `[1..2]=38`, `[3..4]=81`（日本）, `[5..6]=cur_cp`, `[7..40]=country_info_jp`（34B）を最大 `min(CX, 41)` バイト書き出し、`CX` に書込バイト数を返却、`CF = 0`。
  - 未対応 `AL` は `CF = 1, AX = 0001h`。

## 3. `UNVERIFIED`

- `65h` の `AL=02h/04h/05h/06h/07h`（大文字化/照合/DBCS サブテーブル）は今後の拡張対象。
