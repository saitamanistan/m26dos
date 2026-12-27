# SPEC-0025: 常駐終了 (`INT 21h AH=31h` / `INT 27h`)

- Status: Implemented (Phase 4.14)
- Unit: `kernel/int-21-tsr`
- Paired test: `tests/boot/run_tsr_unicorn.py` (`tests/compliance/tsrchk.asm`, `tests/compliance/tsrcall.asm`)

## 1. Identity

`VZ.COM` の常駐モードや日本語 FEP 等で使用する `INT 21h AH=31h` (`KEEP`) および `INT 27h` の常駐終了契約。

## 2. Contracts

- **`INT 21h AH=31h`**:
  - 入力: `AL` = 終了コード、`DX` = 常駐パラグラフ数（最小 `0x0010` = 256B PSP 分）
  - 動作:
    1. `last_rc = AL` を設定する（`AH=4Dh` で取得可能）。
    2. 現在の `cur_base_psp` MCB のサイズを `DX` パラグラフ（`'M'`）に縮小する。
    3. `cur_base_psp` を `cur_base_psp + DX` へ進め、次以降の `.COM` / `.EXE` が常駐領域を上書きしないようにする。
    4. シェルループへ復帰する（`mcb_limit_seg` を超える場合は `mcb_limit_seg` でクランプ）。
- **`INT 27h`**:
  - 入力: `DX` = 常駐バイト数（`CS` 先頭から）
  - 動作: `DX = (DX + 15) >> 4`, `AL = 0` として `INT 21h AH=31h` と同様に常駐終了する。
- **`INT 21h AH=34h` (`Get InDOS Flag Address`)**:
  - 出力: `ES:BX` = `InDOS` フラグ（1 バイト、`CS:indos_flag`）へのポインタ。
  - DOS 外では常に `0`（`int21_handler` 再入時のカウンタ増減は全 `iret` 出口の統合時に拡張予定 / `UNVERIFIED`）。

## 3. `UNVERIFIED`

- `AH=31h` 後に常駐プログラムのオープンハンドルを閉じる/残す厳密な挙動は Phase 5 で整理する。
- 子プロセス（`AX=4B00h` 経由）が `AH=31h` を呼んだ場合の親復帰時の MCB 連結は Phase 5 で拡張する。
