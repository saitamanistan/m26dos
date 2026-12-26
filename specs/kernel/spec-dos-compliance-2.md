# SPEC-0022: `INT 21h` / PC-98 BIOS 拡張コンプライアンステスト (`DOSCHK2.COM`)

- Status: Implemented (Phase 4.11)
- Unit: `kernel/dos-compliance-2`
- Paired test: `tests/boot/run_doschk2_unicorn.py` (ソース: `tests/compliance/doschk2.asm`)

## 1. Identity

`DOSCHK.COM`（`SPEC-0021`）を補完し、3 クラスタ横断 I/O・`LSEEK CUR`・切詰・上書き・`FindFirst/Next` ワイルドカード・`CHMOD`/`MKDIR`/`CHDIR`/`RMDIR` エラー系・`SETVEC/GETVEC`・`SETPSP/GETPSP`・`4Ah` リサイズ・`2Eh/54h`・`33h`・PC-98 `INT 18h` / `INT 2Fh` / `INT 67h` / `INT 28h` / `INT DCh` を 1 起動で検証する。

## 2. Result Layout (`PSP:0200h`)

- `[0x0200]` word: `pass_cnt`
- `[0x0202]` word: `fail_cnt`
- `[0x0204]` word: `total_cnt`
- `[0x0206]` word: `magic` (`0xC0D2`)
- `[0x0208..]` bytes: 失敗ケース番号（最大 64 件）
