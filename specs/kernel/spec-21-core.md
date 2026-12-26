# SPEC-0003 (Phase 3): 最小 `INT 21h` / コンソール / `A:\>` プロンプト

- Status: Implemented (Phase 3 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/int21-core`
- Paired test: `tests/boot/run_shell_smoke_unicorn.py`

## 1. Identity

`KERNEL.SYS` が最小の DOS システムコール（`INT 20h`, `INT 21h`, `INT 29h`）と PC-98 コンソール入出力（`INT 18h` / TVRAM `A000:0000`）を初期化し、対話プロンプト `A:\>`（`VER`, `CLS`, `ECHO`, `DIR`, `HELP`、最小 `↑`/`↓` ヒストリ）を起動する仕様。

## 2. Reference evidence

- `specs/kernel/INDEX.md`（MS-DOS 3.30 基準の `P0` システムコール）
- `pc98-clean-bios`:
  - `INT 18h AH=00h`: ブロッキングキー入力（`AL` = ASCII、`AH` = PC-98 スキャンコード）
  - `INT 18h AH=01h`: キーバッファ確認（`BH != 0` = キーあり、`AX` = キーコード）
  - `INT 1Bh AH=56h`: 2HD FD セクタ読込（`SPEC-0002` で実証済み）
  - PC-98 TVRAM: `A000:0000`（文字）、`A200:0000`（属性 `0xE1` 白）
- PC-98 キーボードスキャンコード（`INT 18h`）:
  - `↑` = `0x3A`, `↓` = `0x3D`, `BS` = `0x08` (ASCII), `Enter` = `0x0D` (ASCII)

## 3. Inputs / Outputs / Contracts

### 3.1 登録割り込みベクタ
| INT | 契約 |
|---|---|
| `20h` | `AL=00h` 終了（Phase 3 では終了コード記録後、カーネルプロンプトへ復帰） |
| `29h` | 高速コンソール出力（`AL` の 1 文字を出力） |
| `21h` | 以下の関数を提供。未実装関数は `CF=1, AX=0001h`（Invalid function）を返す |

### 3.2 `INT 21h` Phase 3 サポート関数
| AH / AX | 入力 | 出力 / 副作用 |
|---|---|---|
| `AH=01h` | — | キー入力待ち → エコー出力 → `AL` = 文字 |
| `AH=02h` | `DL` = 文字 | コンソールへ 1 文字出力（`AL=DL`） |
| `AH=06h` | `DL=FFh` 入力 / 他出力 | `DL=FFh`: キーあり `ZF=0, AL=char`、なし `ZF=1, AL=0`。他: 出力して `AL=DL` |
| `AH=07h` / `08h` | — | エコーなしキー入力待ち → `AL` = 文字 |
| `AH=09h` | `DS:DX` = `$` 終端文字列 | `$` 直前までコンソール出力 |
| `AH=0Bh` | — | キーあり `AL=FFh`、なし `AL=00h` |
| `AH=19h` | — | `AL` = カレントドライブ（0=`A:`） |
| `AH=25h` | `AL` = INT 番号, `DS:DX` = ハンドラ | IVT `[0000:AL*4]` を更新 |
| `AH=30h` | — | `AL=3, AH=30, BX=0, CX=0`（MS-DOS 3.30 基準） |
| `AH=35h` | `AL` = INT 番号 | `ES:BX` = IVT `[0000:AL*4]` |
| `AH=4Ch` | `AL` = 終了コード | 終了コードを保存（Phase 3 ではプロンプトへ復帰） |
| `AH=4Dh` | — | `AX` = 直近終了コード（`AH=00h`） |
| `AX=6300h` | — | `DS:SI` → `{ 0x81, 0x9F, 0xE0, 0xFC, 0x00, 0x00 }`（CP932 DBCS テーブル）、`AL=00h, CF=0` |

### 3.3 組み込み最小シェル（Phase 3、`COMMAND.COM` 分離前のプロトタイプ）
- プロンプト: `A:\>`
- 行編集: `BS`（1 文字削除・表示消去）、`Enter`（確定）
- コマンドヒストリ: 直近 8 件リング、`↑` / `↓` で呼び出し
- コマンド（大文字・小文字無視）:
  - `VER`: `m26dos 0.1.0 (MS-DOS 3.30 compatible core)`
  - `CLS`: 画面クリア・カーソル `(0, 0)`
  - `ECHO [text]`: `text` を出力
  - `DIR`: FAT12 ルートディレクトリを `INT 1Bh AH=56h` で読み、ファイル名・サイズを一覧表示
  - `HELP`: 利用可能コマンド一覧

## 4. Side effects

- IVT の `INT 20h`, `INT 21h`, `INT 29h` エントリを上書き。
- `DIR` はルートディレクトリ読込に一時バッファ（`1100:0000`）を使用。

## 5. Caller expectations

- `pc98-clean-bios` 上で起動後、数百万命令以内に `A:\>` が表示されること。
- キーボード入力で `VER`, `DIR`, `ECHO` が期待通り出力し、再度 `A:\>` に戻ること。

## 6. Status

- Status: **Implemented (Phase 3)** — `tests/boot/run_shell_smoke_unicorn.py`（`A:\>` + `VER` + `DIR` + `ECHO`）および `tests/boot/run_boot_unicorn.py` で全検証通過（Red → Green）。

## 7. `UNVERIFIED`

- `INT 18h AH=13h` のカーソル更新の細部（実機と `pc98-clean-bios` の一致）は要確認（Phase 3 のスモークテストでは TVRAM テキスト内容のみを assert する）。
- `INT 21h AH=25h/35h` で `INT 21h` 自身をフックするアプリ（VZ 等）のスタック要件・再入性は Phase 5 で検証する。
