# SPEC-0031: PC-98 RTC 連携（`INT 1Ch AH=00h` → `INT 21h AH=2Ah/2Ch`）

- Status: Implemented
- Unit: `kernel/int21-rtc`
- Paired test: `tests/boot/run_rtc_unicorn.py`

## 1. Identity

NEC PC-98 のカレンダクロック BIOS（**`INT 1Ch AH=00h`**、uPD4990A RTC。IBM PC の `INT 1Ah` ではない）から現在日時・時刻を読み取り、`INT 21h AH=2Ah`（日付取得）および `AH=2Ch`（時刻取得）でバイナリ値として返す仕様。

## 2. Reference evidence

- `pc98-clean-bios` `bios/src/bios/int1a.c`（`cal_read` / `int1c_dispatch`）:
  - 入力: `AH = 00h`, `ES:BX` = 6 バイトバッファ（コンベンショナルメモリ、ここでは `SS:SP` スタック上に確保）
  - 出力 6 バイト:
    - `[0]`: 年（BCD `00..99`。`>= 80` → `19xx`, `< 80` → `20xx`）
    - `[1]`: 上位ニブル = 月（`1..12`）、下位ニブル = 曜日（`0`=日 .. `6`=土）
    - `[2]`: 日（BCD `01..31`）
    - `[3]`: 時（BCD `00..23`）
    - `[4]`: 分（BCD `00..59`）
    - `[5]`: 秒（BCD `00..59`）

## 3. Outputs / Fallback

- `AH=2Ah`: `CX = year (1980..2079)`, `DH = month (1..12)`, `DL = day (1..31)`, `AL = weekday (0..6)`。
  - RTC が未初期化（月 == 0 または 日 == 0）の場合はフォールバック値（`2026-12-26`, Sat `6`）を返す。
- `AH=2Ch`: `CH = hour (0..23)`, `CL = min (0..59)`, `DH = sec (0..59)`, `DL = 0`（1/100 秒）。
  - RTC が未初期化（月 == 0 かつ 日 == 0）の場合はフォールバック値（`12:00:00.00`）を返す。

## 4. `UNVERIFIED`

- `INT 1Ch AH=01h`（RTC 時刻設定、`AH=2Bh` / `2Dh` からの書き戻し）は別タスク（`pc98-clean-bios` 側も未実装）。
- `DL`（1/100 秒）は uPD4990A がサブ秒を保持しないため固定 `0`。
