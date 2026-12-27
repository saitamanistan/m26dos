# SPEC-0044: `INT 21h AH=67h`（最大ハンドル数設定）

- Status: Implemented
- Unit: `kernel/int21-set-handles`
- Paired test: `tests/boot/run_set_handles_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=67h`（Set Handle Count）の最小契約。

## 2. Contracts

- 入力: `BX` = 要求ハンドル数
- 動作:
  - `BX <= FTAB_MAX_HDL`（`20`）: `CF = 0`（成功）
  - `BX > FTAB_MAX_HDL`: `CF = 1, AX = 0004h`（上限超過）

## 3. `UNVERIFIED`

- `20` を超える動的 JFT 再配置（呼び出し側 PSP の拡張）は今後の課題とする。
