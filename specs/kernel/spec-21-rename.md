# SPEC-0051: `INT 21h AH=56h`（サブディレクトリ内・ディレクトリ間 `RENAME`）

- Status: Implemented
- Unit: `kernel/int21-rename-subdir`
- Paired test: `tests/boot/run_rename_subdir_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=56h`（`RENAME`）で、同一サブディレクトリ内の改名およびディレクトリ間の移動をサポートする契約。

## 2. Contracts

- 入力: `DS:DX` = 旧パス ASCIIZ、`ES:DI` = 新パス ASCIIZ（ドライブプレフィックス・サブディレクトリ階層対応）
- 同一ディレクトリ内: 旧エントリの 11B SFN を新名へ置換し同期、`CF=0`。
- 異なるディレクトリ間: 移動先ディレクトリへ空きスロットを確保して 32B エントリ（新 SFN）を書き込み、旧エントリを `0xE5`（削除済）にして同期、`CF=0`。
- 不在時: `CF=1, AX=0002h`（旧ファイル不在 / 親ディレクトリ不在）。

## 3. `UNVERIFIED`

- 移動先に同名ファイルが既に存在する場合の `AX=0050h`/`0005h` チェックおよびディレクトリ自体の移動は今後の課題とする。
