# SPEC-0023: LFN 操作・拡張オープン API (`INT 21h AX=7139h/3Ah/41h/56h/60h/6Ch`)

- Status: Implemented (Phase 4.12)
- Unit: `kernel/int-21-lfn-write`
- Paired test: `tests/boot/run_doschk3_unicorn.py` (ソース: `tests/compliance/doschk3.asm`)

## 1. Identity

`INT 21h AX=71xxh` の書き込み・ディレクトリ・正規化・拡張オープン API（Phase 4.12）。まずは既存 SFN/FAT12 層へ安全にディスパッチする最小契約を固定し、8.3 を超える VFAT 複数エントリ書き込みは Phase 5 で拡張する。

## 2. Contracts

| `AX` | 機能 | 入力 | 出力 |
|---|---|---|---|
| `7139h` | LFN `MKDIR` | `DS:DX`=ASCIIZ | `CF=0`（既存/失敗時 `CF=1`） |
| `713Ah` | LFN `RMDIR` | `DS:DX`=ASCIIZ | `CF=0`（不在/ファイル時 `CF=1`） |
| `7141h` | LFN `UNLINK` | `DS:DX`=ASCIIZ | `CF=0`（不在時 `CF=1`） |
| `7156h` | LFN `RENAME` | `DS:DX`=old, `ES:DI`=new | `CF=0`（不在時 `CF=1`） |
| `7160h` | LFN `TRUENAME` | `DS:SI`=src, `ES:DI`=dst | `"A:\..."`、`CF=0` |
| `716Ch` | LFN Extended Open/Create | `DS:SI`=ASCIIZ, `CX`=attr, `DX`=action (`01h`/`10h`/`11h`/`12h`) | `AX`=handle, `CX`=action_taken (`1`/`2`/`3`), `CF=0` |

## 3. `UNVERIFIED`

- 8.3 を超える LFN ファイル名の新規作成・削除・リネーム時の 13 文字 UTF-16LE ディレクトリエントリ列生成／チェックサム検証／残骸回収は Phase 5 で `src/fs/vfat_lfn.c` 契約と合わせて接続する。
- `716Ch` の `DX=02h`（Open existing and truncate）および `SI` 高速ヒント／共有モードは Phase 5 で拡張する。
