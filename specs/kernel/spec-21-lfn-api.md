# SPEC-0015: `INT 21h AX=71xxh` VFAT / LFN API（コア）

- Status: Implemented (Phase 4.4 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/int21-lfn-api`
- Paired test: `tests/boot/run_lfn_api_unicorn.py`

## 1. Identity

`m26dos` M1 必須要件の **VFAT / ロングファイルネーム API（`INT 21h AX=71xxh`）** のうち、ボリューム情報照会・LFN 検索（`FindFirst`/`FindNext`/`FindClose`）・カレントディレクトリ取得/変更を実装する仕様。

## 2. Contracts

| AX | 機能 | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|---|
| `71A0h` | ボリューム情報取得 | `DS:DX` = root, `ES:DI` = fsname buf, `CX` = buf size | `BX = 0x4006` (LFN サポートフラグ), `CX = 255` (max name), `DX = 260` (max path), `ES:DI` = `"FAT12\0"` | — |
| `714Eh` | LFN `FindFirst` | `DS:DX` = pattern, `CX` = attr, `SI` = fmt (`1`=DOS), `ES:DI` = 318B FindData | `AX = 1` (search handle), `CX = 0`, FindData 書込（`+2Ch` `cFileName`, `+130h` `cAlternateFileName`） | `AX = 0012h` |
| `714Fh` | LFN `FindNext` | `BX` = handle (`1`), `SI` = fmt, `ES:DI` = FindData | 次の FindData 書込 | `AX = 0012h` |
| `71A1h` | LFN `FindClose` | `BX` = handle (`1`) | ハンドル解放 | `AX = 0006h` |
| `7147h` | LFN `GetCurDir` | `DL` = drive, `DS:SI` = 260B buf | `""` (`0x00`) | — |
| `713Bh` | LFN `CHDIR` | `DS:DX` = path | `CF=0` | `AX = 0003h` |
| 他 `71xxh` | 未実装 | — | — | `AX = 7100h` |

## 3. `UNVERIFIED`

- `716Ch`（拡張オープン/作成）、`7141h`（LFN 削除）、`7156h`（LFN リネーム）、`7160h`（LFN/SFN `Truename`）、`7139h/713Ah`（LFN `MKDIR`/`RMDIR`）は次段で `src/fs/vfat_lfn.c` のチェックサム・SFN 生成アルゴリズムと同規約で追加する。
- `SI=0`（64bit Windows FILETIME 形式）変換は `UNVERIFIED`（Phase 4.4 は `SI=1` の DOS 日時格納をサポート）。
