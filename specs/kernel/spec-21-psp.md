# SPEC-0046: `INT 21h AH=26h/55h`（新規 PSP / 子 PSP 作成）

- Status: Implemented
- Unit: `kernel/int21-psp`
- Paired test: `tests/boot/run_psp_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=26h`（Create New PSP）および `AH=55h`（Create Child PSP）の契約。

## 2. Contracts

- **`INT 21h AH=26h`**（`DX` = 新規 PSP セグメント）:
  - `cur_psp:0000` から 256B を `DX:0000` にコピー。
  - `[DX:0000h]` に `CD 20`（`INT 20h`）を設定。
  - IVT の `INT 22h` (`0000:0088`) / `INT 23h` (`0000:008C`) / `INT 24h` (`0000:0090`) を `[DX:000Ah..0015h]` に保存。
- **`INT 21h AH=55h`**（`DX` = 子 PSP セグメント, `SI` = メモリ上限パラグラフ）:
  - `26h` と同様の初期化に加え、`[DX:0002h] = SI`、`[DX:0016h] = cur_psp`（親 PSP）を設定。
  - `cur_psp` は呼び出し側（`AH=50h`）の明示切替なしでは変更しない（テスト・既存シェル安全性優先）。

## 3. `UNVERIFIED`

- `55h` 呼出時の `cur_psp` 自動切替および `JFT` 継承カウント更新は今後の課題とする。
