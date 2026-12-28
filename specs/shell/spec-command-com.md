# SPEC-0032: スタンドアロン `COMMAND.COM`（純 `INT 21h` シェル分離 Stage 1）

- Status: Implemented
- Unit: `shell/command-com`
- Paired test: `tests/boot/run_command_com_unicorn.py`

## 1. Identity

`KERNEL.SYS` から分離した独立実行ファイル `COMMAND.COM`（`.COM` 形式、`org 0x0100`）。カーネル固有シンボルを一切使わず、標準 `INT 21h` API のみで動作する。

## 2. Entry / Boot Integration

- `tools/build_boot.py` / `tools/build_hdd.py` は `src/shell/command.asm` を `build/COMMAND.COM` へアセンブルし、イメージルートへ `/COMMAND.COM` として配置する。
- **直接起動**: `A:\>command`（`EXIT` で親シェルへ復帰）。
- **ブートシェル指定**: `CONFIG.SYS` に `SHELL=COMMAND.COM` を記載すると、カーネル初期化後に `INT 21h AX=4B00h` で `COMMAND.COM` を起動する。
- **既存互換**: `SHELL=` 未指定時は既存のカーネル内蔵シェルを使用するため、`PSP_SEG=0080h` 固定を前提とする既存テスト群と完全互換を維持する。

## 3. Built-in Commands (pure `INT 21h`)

| コマンド | 使用 API | 動作 |
|---|---|---|
| `VER` | `AH=30h`, `09h` | `m26dos COMMAND.COM 0.1.1` を表示 |
| `ECHO <text>` | `AH=02h`/`09h` | 引数をそのまま出力＋改行 |
| `DIR` | `AH=4Eh`/`4Fh`, `19h` | カレントドライブのルート一覧（ファイル名・サイズ）表示 |
| `TYPE <file>` | `AH=3Dh`/`3Fh`/`3Eh` | ファイル内容を標準出力へ表示 |
| `DATE` | `AH=2Ah` | `YYYY-MM-DD` を表示（PC-98 `INT 1Ch` RTC 連携値） |
| `TIME` | `AH=2Ch` | `HH:MM:SS` を表示（PC-98 `INT 1Ch` RTC 連携値） |
| `A:` / `B:` | `AH=0Eh` | カレントドライブ切替 |
| `EXIT` | `AH=4Ch` | `AL=00h` で終了・親へ復帰 |
| `<外部コマンド>` | `AX=4B00h` | `.COM` / `.EXE` 実行（未検出時は `Bad command or file name`） |

## 4. `UNVERIFIED`

- `COMMAND.COM` からのバッチファイル（`.BAT`）実行、リダイレクト（`>` / `<`）、パイプ（`|`）、環境変数展開（`%VAR%`）、ヒストリ/Tab 補完は Stage 2 以降。
- `COMMAND.COM` をデフォルトのブートシェルへ切り替える作業は、全テストの `PSP_SEG` 非依存化後に実施する。
