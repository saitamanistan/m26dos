# SPEC-0036: サブディレクトリ移動・一覧取得 (`3Bh`/`47h`/`4Eh`/`4Fh`/`713Bh`・シェル `CD`/`DIR`)

- Status: Implemented
- Unit: `kernel/subdir-nav`
- Paired test: `tests/boot/run_subdir_unicorn.py`

## 1. Identity

ドライブ別カレントディレクトリ（CWD）の保持、`INT 21h` によるディレクトリ移動・取得・サブディレクトリ一覧検索（`AH=3Bh`, `AH=47h`, `AX=713Bh`, `AH=4Eh`, `AH=4Fh`）、および内蔵シェル／スタンドアロン `COMMAND.COM` の `CD` / `DIR` / プロンプト表示の仕様。

## 2. Reference evidence

- MS-DOS 3.30 / FreeDOS / DOSBox-X の標準 `INT 21h` ディレクトリ API 契約:
  - `AH=3Bh` (`CHDIR`): 相対/絶対パス、`.` / `..`、ドライブ指定付きパスを受け付け、成功時は対象ドライブの CWD を更新して `CF=0, AX=0`、失敗時は `CF=1, AX=0003h`（Path not found）。
  - `AH=47h` (`GETCWD`): `DL=0`（カレント）または `1=A:, 2=B:` の CWD パス（先頭/末尾 `\` なし、ルートは `""`）を `DS:SI` へ ASCIIZ で書き込む。無効ドライブ時は `CF=1, AX=000Fh`。
  - `AH=4Eh` / `4Fh` (`FindFirst` / `FindNext`): ディレクトリ部を持つパターン（例: `SUB\*.*`, `\SUB\*.*`, `A:\SUB\*.TXT`）や、CWD がサブディレクトリのときの相対パターン（例: `*.*`）に対して、対象ディレクトリのクラスタチェーンを走査する。
- CP932（DBCS）の 2 バイト目 `0x5C`（`\`）はパス区切りとして扱わない（`spec-cp932.md` 準拠）。

## 3. Inputs / Outputs / Return Convention

| API | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|
| `INT 21h AH=3Bh` | `DS:DX` = ASCIIZ ディレクトリパス | `AX=0000h`、対象ドライブの CWD 更新 | `AX=0003h`（存在しない / ディレクトリでない / 無効ドライブ） |
| `INT 21h AX=713Bh` | `DS:DX` = ASCIIZ ディレクトリパス | `AH=3Bh` と同一契約 | `AH=3Bh` と同一契約 |
| `INT 21h AH=47h` | `DL` = `0` (default) / `1` (`A:`) / `2` (`B:`), `DS:SI` = 64B バッファ | `AX=0000h`、`DS:SI` に CWD ASCIIZ（ルートは `""`） | `AX=000Fh`（無効ドライブ） |
| `INT 21h AH=4Eh` | `DS:DX` = パターン, `CX` = 属性 | DTA に 43B FindData を書込（対象ディレクトリ内を検索） | `AX=0012h`（該当なし / パス不正 / 無効ドライブ） |
| `INT 21h AH=4Fh` | なし | 同一ディレクトリ・同一パターンで次エントリを DTA に書込 | `AX=0012h`（終了） |

## 4. Side Effects

- カーネルはドライブ別（`A:`, `B:`）に以下を保持する:
  - `cwd_clusters[drv]` (`uint16_t`): ルート時は `0`、サブディレクトリ時は先頭クラスタ番号。
  - `cwd_paths[drv]` (`char[64]`): ルート時は `""`、サブディレクトリ時は `"DIR"` または `"DIR\SUB"`（先頭/末尾 `\` なし、大文字正規化）。
- サブディレクトリのセクタ走査は `TMP_SEG` を 1 セクタずつ一時利用し、利用時に `tmp_cache_cl` を `0` にリセットする。
- 内蔵シェルおよび `COMMAND.COM` のプロンプトは `<drv>:\<cwd>>`（例: `A:\>`, `A:\SUB>`）。
- 内蔵シェルおよび `COMMAND.COM` の `CD` / `CHDIR` コマンド:
  - 引数なし: `<drv>:\<cwd>` を表示。
  - 引数あり: `AH=3Bh` で移動（`CD..` / `CD\` のスペースなし表記も可）。失敗時は `Invalid directory` を表示。
- 内蔵シェルの `DIR` コマンド:
  - 引数なし: カレントドライブのカレントディレクトリを一覧表示。
  - 引数あり: ドライブ指定（`A:`, `B:`）およびサブディレクトリパス（例: `SUB`, `\`, `..`）を一覧表示。
  - ディレクトリエントリ（`attr & 0x10`）は `<DIR>` と表示する。

## 5. `UNVERIFIED`

- サブディレクトリ内のファイルに対する `OPEN`/`CREAT`/`UNLINK`/`RENAME`/`MKDIR`/`RMDIR` の階層パス解決は本仕様の対象外（後続タスク）。
- `FindFirst` の属性マスク（`CX` の H/S/D/V 厳密フィルタリング）および `714Eh`/`714Fh` のサブディレクトリ走査は後続タスク。
- `cwd_paths` の 64 バイト上限を超える深い階層のエラーハンドリング。
