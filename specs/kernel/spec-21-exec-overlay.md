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
  - 入力: `DS:DX` = ASCIIZ ファイル名、`ES:BX` = パラメータブロック（`+02h/+04h`: cmdline far ptr, `+0Eh`: 出力 `SP:SS`, `+12h`: 出力 `IP:CS`）
  - 動作: `child_psp = mcb_next_seg`（1 パラグラフ MCB ヘッダを確保する場合は `mcb_next_seg + 1`）に PSP（`CD 20`, `memtop`, `parent_psp`, `cmdline`）を初期化し、ファイルを `child_psp + 0x10` へロードする。
    - `.COM` の場合: `[ES:BX + 0Eh] = FFFEh`, `[+10h] = child_psp`, `[+12h] = 0100h`, `[+14h] = child_psp` を書いて `CF=0` で返す。
    - MZ/ZM `.EXE` の場合: MS-DOS 規約に従い MZ ヘッダ（`e_cparhdr` パラグラフ）をメモリ上から取り除き、ロードモジュール本体を `image_seg = child_psp + 0x10` に配置する。再配置テーブル（`e_crlc` 件）は `image_seg` を基準に適用し、`[ES:BX + 0Eh] = e_sp`, `[+10h] = e_ss + image_seg`, `[+12h] = e_ip`, `[+14h] = e_cs + image_seg` を書いて `CF=0` で返す。
    - 実行せずに呼び出し元へ戻り、`cur_psp = child_psp` とする（`TC.EXE` 等の内蔵デバッガからの `Run` 対応）。
  - 不在時: `CF=1, AX=0002h`。

## 3. `UNVERIFIED`

- `4B03h` での MZ `.EXE` 再配置テーブル適用は今後の拡張対象。
