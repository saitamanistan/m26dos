# SPEC-0010 (Phase 3.9): `CONFIG.SYS` & `AUTOEXEC.BAT` 最小サポート

- Status: Implemented (Phase 3.9 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/config-autoexec`
- Paired test: `tests/boot/run_config_autoexec_unicorn.py`

## 1. Identity

起動時にルートディレクトリから `CONFIG.SYS` と `AUTOEXEC.BAT` を読み込み、システム構成（特に `XMS=OFF` / `EMS=OFF` による無効化スイッチ）および起動時自動コマンド実行を行う仕様。

## 2. Contracts

### 2.1 `CONFIG.SYS`
- 起動直後（バナー表示前）にルートディレクトリの `CONFIG.SYS` を読み込む（最大 4096 バイト、存在しなければ既定値のまま続行）。
- 行区切りは `CR/LF` または `LF`。空行・先頭空白・`REM` / `;` コメント行は無視。キー・値は大小文字無視。
- サポートする指示子（Phase 3.9）:
  | 指示子 | 既定値 | 動作 |
  |---|---|---|
  | `XMS=ON` / `XMS=OFF` | `ON`（`EXPMMSZ > 0` 時） | `OFF` 時は `INT 2Fh AX=4300h` が `AL=80h` を返さない（XMS 無効化） |
  | `EMS=ON` / `EMS=OFF` | `ON` | フラグ `cfg_ems` を保持（将来の `INT 67h` 連携用） |
  | `FILES=N` | `20` | 設定値を `cfg_files` に保持 |
  | `BUFFERS=N` | `20` | 設定値を `cfg_buffers` に保持 |

### 2.2 `AUTOEXEC.BAT`
- バナー・空きメモリ表示の直後、対話 `A:\>` ループに入る前にルートディレクトリの `AUTOEXEC.BAT` を読み込む（最大 4096 バイト、存在しなければ即 `A:\>` へ）。
- 各行を `exec_command` で順次実行する。
- `@` プレフィックス（`@ECHO OFF` 等）および `REM` コメント行は無視する。

## 3. `UNVERIFIED`

- `DOS=LOW`（リロケータ前段の制御）、`DEVICE=` / `DEVICEHIGH=`、`INSTALL=`、`PATH=` / `SET=`（環境変数テーブル）、`ECHO OFF` 状態の制御、および `IF` / `FOR` / `GOTO` バッチ構文は後続フェーズで実装する。
