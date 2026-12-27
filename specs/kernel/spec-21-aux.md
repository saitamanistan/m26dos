# SPEC-0049: `INT 21h AH=03h/04h`（AUX / RS-232C 文字入出力）

- Status: Implemented
- Unit: `kernel/int21-aux`
- Paired test: `tests/boot/run_aux_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=03h`（AUX 1 文字入力）および `AH=04h`（AUX 1 文字出力）の最小契約。

## 2. Contracts

- **`INT 21h AH=03h` (AUX Input)**:
  - 出力: `AL` = 受信バイト（PC-98 `INT 19h AH=04h` 経由、エラー時は `AL=00h`）
- **`INT 21h AH=04h` (AUX Output)**:
  - 入力: `DL` = 送信バイト
  - 動作: PC-98 `INT 19h AH=03h`（`AL = DL`）へ出力して復帰する。

## 3. `UNVERIFIED`

- 実機 RS-232C ボーレート初期化（`INT 19h AH=00h`）およびフロー制御・タイムアウト再試行は未確認。
