# SPEC-0041: `INT 21h AH=52h`（List of Lists / `SYSVARS` 取得）

- Status: Implemented
- Unit: `kernel/int21-sysvars`
- Paired test: `tests/boot/run_sysvars_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=52h`（List of Lists / `SYSVARS`）の最小互換レイアウト契約。

## 2. Contracts

- 入力: `AH = 52h`
- 出力: `ES:BX` = `sysvars_tbl` の先頭アドレス（`CF` 不変 / 変更なし）
- 最小レイアウト:
  - `[ES:BX - 2]` (`word`): 先頭 MCB セグメント（`PSP_SEG - 2` = `007Eh`、システム `'M'` MCB: owner `0008h`, size `0` → 次の MCB が `PSP_SEG - 1` = `007Fh`）
  - `[ES:BX + 0x20]` (`byte`): ブロックデバイス数（`2` = `A:`/`B:`）
  - `[ES:BX + 0x21]` (`byte`): `LASTDRIVE`（`2`）
  - `[ES:BX + 0x22]` (`18B`): `NUL` デバイスヘッダ（next=`FFFF:FFFF`, attr=`8004h`, name=`"NUL     "`）

## 3. `UNVERIFIED`

- DPB チェーン（`+0x00`）、SFT（`+0x04`）、CDS（`+0x16`）の実テーブル接続は Issue #19 等とあわせて拡張する。
