# SPEC-0035: 残余カーネル割り込み・`INT 21h` API（`INT 22h..26h`, `AH=05h`, `AH=5Ch`）

- Status: Implemented
- Unit: `kernel/rest-vectors`
- Paired test: `tests/boot/run_kernel_rest_unicorn.py`

## 1. Identity

`m26dos` の MS-DOS 3.30/3.3C 互換割り込みベクタ群（`INT 22h`, `23h`, `24h`, `25h`, `26h`）および残余 `INT 21h` サービス（`AH=05h` プリンタ出力、`AH=5Ch` レコードロック）の最小契約。

## 2. Interrupt Vectors

| INT | 役割 | 動作 |
|---|---|---|
| `22h` | 終了アドレス | 既定ハンドラとして `int20_handler` を登録 |
| `23h` | `Ctrl+C` / `Ctrl+Break` | 既定ハンドラ（`iret`）を登録（アプリは `AH=25h` で差替可能） |
| `24h` | 致命的エラーハンドラ | 既定ハンドラ（`AL=03h` Fail、`iret`）を登録 |
| `25h` | 絶対ディスク読み取り | `AL=drive (0=A:, 1=B:)`, `CX=sector count`, `DX=start LBA`, `DS:BX=buf`。**元フラグをスタックに残す**（`retf`、呼出側は `popf` / `add sp, 2`）。成功 `CF=0` / 失敗 `CF=1, AX=0207h` |
| `26h` | 絶対ディスク書き込み | `INT 25h` と同一引数・スタック契約 |

## 3. `INT 21h` Services

| `AH` | 機能 | 入力 | 出力 |
|---|---|---|---|
| `05h` | プリンタ出力 | `DL` = 文字 | PC-98 プリンタ BIOS `INT 1Ah AH=01h` へ送出 |
| `5Ch` | レコードロック/アンロック | `AL=00h`/`01h`, `BX`=handle | 有効ハンドル（`0..8`）で `CF=0`、無効ハンドルで `AX=0006h, CF=1` |

## 4. `UNVERIFIED`

- `INT 25h/26h` の 32MB 超パーティション用 `CX=FFFFh` パケット拡張形式は未実装。
- `INT 23h` のキーボード `Ctrl+C` / `Ctrl+Break` 自動送出トリガは後続タスク。
- `INT 21h AH=05h` の実プリンタビジー／エラー再試行契約。
