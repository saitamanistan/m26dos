# SPEC-0024: `INT 21h AX=4B00h` (`EXEC` — Load and Execute)

- Status: Implemented (Phase 4.13)
- Unit: `kernel/int-21-exec-api`
- Paired test: `tests/boot/run_exec_api_unicorn.py` (`tests/compliance/parent.asm`, `tests/compliance/child.asm`)

## 1. Identity

アプリケーション（`MC98.EXE` / `VZ.COM` / `COMMAND.COM` 等）から `INT 21h AX=4B00h` で子プログラム（`.COM`）をロード・実行し、終了コード（`AH=4Dh`）付きで親プロセスへ復帰する契約。

## 2. Contracts

- **入力**: `AX=4B00h`, `DS:DX`=ASCIIZ パス（ドライブ指定 `B:\...` / `B:...`・サブディレクトリパス対応）, `ES:BX`=14 バイトパラメータブロック（`[+2]`/`[+4]`: `cmd_off:cmd_seg`）
- **クロスドライブ・パス解決**: `DS:DX` にドライブプレフィックスまたはサブディレクトリが含まれる場合、`apply_path_drive` / `resolve_sfn_parent_dir` / `find_dir_sfn_entry` で対象ドライブ・ディレクトリから実行ファイルをロードし、復帰前に `restore_path_drive` で元の `cur_drive` を復元する。
- **シェル (`COMMAND.COM` / 内蔵シェル)**: コマンド先頭トークンに拡張子が含まれない場合、`.COM` → `.EXE` の順で補完して `AX=4B00h`（またはロード実行）を試行する。`A:\>B:\MIFES` のような他ドライブ・パス付き起動に対応する。
- **子プログラム不在**: `CF=1, AX=0002h`（親は破壊されない）
- **未対応サブファンクション（`AL != 00h`）**: `CF=1, AX=0001h`
- **正常実行（`.COM`）**:
  - 親の `mcb_next_seg`（未リサイズ時・上限超過時はエラー `0008h`）へ子 PSP（256 B）+ `.COM` イメージをロードする。
  - 子 `PSP:[0x16]` に親 PSP、子 `PSP:[0x80]` にパラメータブロックのコマンドラインをコピーする。
  - 子の `INT 20h` / `INT 21h AH=4Ch` で親の `SS:SP`, `CS:IP`, `DS`, `ES`, `BP`, `SI`, `DI`, `cur_psp`, `mcb_next_seg`, `mcb_alloc_tab`, `redir_hdl_1`, `redir_hdl_2`, `dta_seg:dta_off` を復元して `CF=0` で復帰し、`last_rc = AL` を設定する（`AH=4Dh` で取得可能）。
  - 子起動時の初期 DTA は `child_psp:0080h` に設定する。
  - トップレベル `try_exec_exe` 起動時も `try_exec_com` と同様に `cur_psp = PSP_SEG` を設定する。
- **ネスト深さ**: 最小 1 段（`exec_depth <= 1`、Phase 5 で多段化）。

## 3. `UNVERIFIED`

- `4B00h` の MZ `.EXE` 子起動、`4B01h`（ロードのみ）、`4B03h`（オーバーレイ）、多段ネストは Phase 5 で拡張する。
