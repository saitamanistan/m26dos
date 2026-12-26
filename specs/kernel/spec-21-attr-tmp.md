# SPEC-0026: ファイル属性設定 (`4301h`) / 一時ファイル (`5Ah`) / LFN 属性 (`7143h`)

- Status: Implemented (Phase 4.15)
- Unit: `kernel/int-21-attr-tmp`
- Paired test: `tests/boot/run_doschk4_unicorn.py` (ソース: `tests/compliance/doschk4.asm`)

## 1. Identity

`INT 21h AX=4301h`（属性設定）、`AH=5Ah`（一時ファイル作成）、`AX=7143h`（LFN 属性取得/設定、`BL=00h/01h`）の契約。

## 2. Contracts

| `AH/AX` | 機能 | 入力 | 出力 |
|---|---|---|---|
| `4301h` | Set File Attributes | `DS:DX`=ASCIIZ, `CX`=new attr | 既存ディレクトリエントリの `attr` バイトを更新（`0x10`/`0x08` 保護ビット維持）し `ROOT` 同期、`CF=0`（不在時 `CF=1, AX=02h`） |
| `5Ah` | Create Temporary File | `DS:DX`=ASCIIZ ディレクトリ/プレフィックスバッファ（書き込み可）, `CX`=attr | バッファが空でなく末尾が `\` / `/` / `:` 以外なら `\` を補完し、一意な 8.3 名（`T0000XX0.TMP` 等）を末尾へ追記して `AH=5Bh` で作成、`AX`=handle, `CF=0`。衝突リトライは最大 256 回とし、解決不能時は `CF=1` で返す（無限ループしない）。 |
| `5Bh` | Create New File (exclusive) | `DS:DX`=ASCIIZ, `CX`=attr | 先頭 `"X:"` があれば `cur_drive` を一時切替して処理後に復元する。無効ドライブやディスク読込失敗時は `AX=0050h`（既存衝突）ではなくエラー（`AX=000Fh` / `0005h` 等）で `CF=1` を返す。既存ファイルがある場合は `CF=1, AX=0050h`。 |
| `3Ch` | Create / Truncate File | `DS:DX`=ASCIIZ, `CX`=attr | 先頭 `"X:"` があれば `cur_drive` を一時切替して処理後に復元する。無効ドライブは `CF=1, AX=000Fh`。 |
| `7143h` | LFN Get/Set File Attributes | `BL=00h` (get) / `01h` (set), `DS:DX`=ASCIIZ, `CX`=attr | `4300h`/`4301h` と同等の結果（`CF=0`/`1`） |

## 3. `UNVERIFIED`

- `7143h` の `BL=02h..08h`（圧縮サイズ取得・作成/最終アクセス日時）は Phase 5 で拡張する。
- `71A6h`（Get File Info by Handle）と `71A7h`（FileTime 変換）は次バッチで追加する。
