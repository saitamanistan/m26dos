# SPEC-0038: `INT 21h AH=57h`（ファイル日時取得/設定）

- Status: Implemented
- Unit: `kernel/int21-file-datetime`
- Paired test: `tests/boot/run_file_datetime_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AX=5700h`（ファイル更新日時取得）および `AX=5701h`（ファイル更新日時設定）の契約。

## 2. Contracts

| AX | 機能 | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|---|
| `5700h` | Get File Date/Time | `BX` = handle | 対象ハンドルのドライブのディレクトリエントリから `CX` = time (`+22`), `DX` = date (`+24`) を返却 | 無効ハンドル: `AX=0006h` |
| `5701h` | Set File Date/Time | `BX` = handle, `CX` = time, `DX` = date | 対象ハンドルのドライブのディレクトリエントリ `+22` / `+24` を更新し、該当ルートセクタを dirty マーク（クロスドライブ時は即時 flush） | 無効ハンドル: `AX=0006h` / 未知 `AL`: `AX=0001h` |

## 3. `UNVERIFIED`

- サブディレクトリ内ファイルの `dir_idx` 保持は `3Ch`/`3Dh` サブディレクトリ対応（Issue #5）とあわせて拡張する。
- `5701h` の日時値バリデーションおよび `CLOSE` 時の自動更新ルールは未確認。
