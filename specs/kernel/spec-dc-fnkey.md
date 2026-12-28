# SPEC-0029: PC-98 拡張キーテーブル（`INT DCh CL=0Ch/0Dh`）と `CON` 入力変換

- Status: Implemented
- Unit: `kernel/intdc-fnkey`
- Paired test: `tests/boot/run_keyboard_unicorn.py`

## 1. Identity

NEC PC-9800 MS-DOS の `INT DCh` ファンクション・編集キー定義テーブル取得／設定（`CL=0Ch` / `CL=0Dh`）および、`INT 21h`（`01h/06h/07h/08h/0Bh/0Ch`）における `INT 18h AH=00h` 拡張キー（`AL=00h, AH=scancode`）のバイト列変換契約。

## 2. Reference Evidence

- PC-9801 MS-DOS `INT DCh` 機能定義（`CL=0Ch`: キー定義取得、`CL=0Dh`: キー定義設定、合計 386 バイト）
- 実アプリ観察: `VZ.COM 1.60` は起動時に `INT DCh CL=0Ch`（保存）→ `CL=0Fh` → `CL=0Dh`（386 バイト設定）を呼び出し、`F1..F10` / `Shift+F1..F10` / `ROLL UP`..`HELP` を `7Fh <code >` へ割り当てた上で `INT 21h AH=06h DL=FFh` でキーを読む。
- **IBM PC の `(00h, scancode)` 2 バイト形式は使用しない**（PC-98 `VZ.COM` は `00h` を無視し、`3Dh` を ASCII `'='` として本文に挿入してしまうため）。

## 3. Data Layout (386 bytes)

| オフセット | サイズ | 内容 | 対象スキャンコード (`INT 18h AH`) |
|---|---|---|---|
| `0..159` | `10 × 16 B` | `F1..F10` | `62h..6Bh` |
| `160..319` | `10 × 16 B` | `Shift+F1..F10` | `82h..8Bh` |
| `320..385` | `11 × 6 B` | `ROLL UP`, `ROLL DN`, `INS`, `DEL`, `↑`, `←`, `→`, `↓`, `HOME CLR`, `HELP`, `Shift+HOME` | `36h..3Fh`, `AEh` |

- `F1..F10` / `Shift+F1..F10`（16 B）: 先頭バイトが `FEh` の場合、`1..5` は表示用ラベルであり、出力シーケンスはオフセット `+6` から最初の `00h` まで（最大 10 B）。それ以外は `+0` から最初の `00h` まで（最大 16 B）。
- 編集・カーソルキー（6 B）: 出力シーケンスは `+0` から最初の `00h` まで（最大 6 B）。

## 4. Functions

| `CL` | 入力 | 動作 |
|---|---|---|
| `0Ch` | `DS:DX` = 386 B バッファ | 現在のキー定義テーブル 386 B を `DS:DX` へコピー |
| `0Dh` | `DS:DX` = 386 B バッファ | `DS:DX` の 386 B をキー定義テーブルへコピー |
| その他（`0Fh`/`11h`/`12h` 等） | — | 安全な no-op (`iret`、`DS:DX` 非破壊) |

## 5. `INT 21h` 変換規則

- `INT 18h AH=00h` が `AL != 0` を返した場合: そのまま `AL`（およびシェル互換のため `AH`）を返す。
- `INT 18h AH=00h` が `AL == 0` を返した場合: `AH` に対応するテーブルエントリのバイト列を内部 FIFO（最大 16 B）へ展開し、1 バイトずつ返す。以降 `kbd_poll`（`AH=0Bh` / `AH=06h DL=FFh`）は FIFO に残りがある間 ready（`FFh` / `ZF=0`）を返す。
- 返却時は `AH` に元のスキャンコードを残すため、シェル（`↑=3Ah`, `↓=3Dh`）のヒストリ操作も維持される。
- `AH=0Ch` は FIFO もクリアする。

## 6. `UNVERIFIED`

- `INT DCh CL=0Fh` / `11h` / `12h` の詳細な戻り値契約。
- ファンクションキー行（25 行目）への `FEh` ラベル描画（`0000:0711h` 連動）。
- 初期デフォルトの `ROLL UP`/`ROLL DN`/`F1..F10` エスケープシーケンス（現在は `↑=0Bh, ↓=0Ah, →=0Ch, ←=08h` を既定値とし、アプリは `CL=0Dh` で上書き可能）。
