# SPEC-0050: `INT 21h AX=4B01h`（ロードのみ） / `AX=4B03h`（オーバーレイロード）

- Status: Implemented
- Unit: `kernel/int21-exec-overlay`
- Paired test: `tests/boot/run_exec_overlay_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=4Bh` サブ機能 `AL=01h`（ロードのみ・実行なし）および `AL=03h`（オーバーレイロード）の契約。

## 2. Contracts

- **`AX=4B03h` (Load Overlay)**:
  - 入力: `DS:DX` = ASCIIZ ファイル名（ドライブプレフィックス・サブディレクトリ解決対応）、`ES:BX` = パラメータブロック（`+0`: load segment, `+2`: relocation factor）
  - 動作: ファイルの全クラスタを `load_seg:0000` へ順次ロードし `CF=0` で返す。
  - 不在時: `CF=1, AX=0002h`。
- **`AX=4B01h` (Load without executing)**:
  - 入力: `DS:DX` = ASCIIZ ファイル名、`ES:BX` = パラメータブロック（`+0Eh`: 出力 `SP:SS`, `+12h`: 出力 `IP:CS`）
  - 動作: `.COM` イメージを `mcb_next_seg:0100` へロードし、PSP（`CD 20`）を初期化。実行せずに `[ES:BX + 0Eh] = FFFEh`, `[+10h] = mcb_next_seg`, `[+12h] = 0100h`, `[+14h] = mcb_next_seg` を書いて `CF=0` で返す。
  - 不在時: `CF=1, AX=0002h`。

## 3. `UNVERIFIED`

- `4B03h` での MZ `.EXE` 再配置テーブル適用および `4B01h` での MZ `.EXE` ヘッダ解析は今後の拡張対象。
