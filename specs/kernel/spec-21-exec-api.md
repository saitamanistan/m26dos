# SPEC-0024: `INT 21h AX=4B00h` (`EXEC` — Load and Execute)

- Status: Implemented (Phase 4.13)
- Unit: `kernel/int-21-exec-api`
- Paired test: `tests/boot/run_exec_api_unicorn.py` (`tests/compliance/parent.asm`, `tests/compliance/child.asm`)

## 1. Identity

アプリケーション（`MC98.EXE` / `VZ.COM` / `COMMAND.COM` 等）から `INT 21h AX=4B00h` で子プログラム（`.COM`）をロード・実行し、終了コード（`AH=4Dh`）付きで親プロセスへ復帰する契約。

## 2. Contracts

- **入力**: `AX=4B00h`, `DS:DX`=ASCIIZ パス（ドライブ/パスプレフィックス除去対応）, `ES:BX`=14 バイトパラメータブロック（`[+2]`/`[+4]`: `cmd_off:cmd_seg`）
- **子プログラム不在**: `CF=1, AX=0002h`（親は破壊されない）
- **未対応サブファンクション（`AL != 00h`）**: `CF=1, AX=0001h`
- **正常実行（`.COM`）**:
  - 親の `mcb_next_seg`（未リサイズ時・上限超過時はエラー `0008h`）へ子 PSP（256 B）+ `.COM` イメージをロードする。
  - 子 `PSP:[0x16]` に親 PSP、子 `PSP:[0x80]` にパラメータブロックのコマンドラインをコピーする。
  - 子の `INT 20h` / `INT 21h AH=4Ch` で親の `SS:SP`, `CS:IP`, `DS`, `ES`, `BP`, `SI`, `DI`, `cur_psp` を復元して `CF=0` で復帰し、`last_rc = AL` を設定する（`AH=4Dh` で取得可能）。
- **ネスト深さ**: 最小 1 段（`exec_depth <= 1`、Phase 5 で多段化）。

## 3. `UNVERIFIED`

- `4B00h` の MZ `.EXE` 子起動、`4B01h`（ロードのみ）、`4B03h`（オーバーレイ）、多段ネストは Phase 5 で拡張する。
