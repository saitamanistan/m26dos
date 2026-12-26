# SPEC-0012: `DTA` (`1Ah/2Fh`)・属性 (`4300h`)・検索 (`4Eh/4Fh`)・コードページ (`6601h`)

- Status: Implemented (Phase 4.1 — `MC98.EXE` 2-pane UI verified on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/find-dta-cp`
- Target app: `MC98.EXE`（Open Watcom 2 画面ファイルマネージャー）

## Contracts

| AH / AX | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|
| `1Ah` | `DS:DX` = DTA アドレス | `dta_seg:dta_off` を保存 | — |
| `2Fh` | — | `ES:BX` = `dta_seg:dta_off` | — |
| `4300h` | `DS:DX` = ASCIIZ パス | `CX` = 属性（ルート `"A:\"` / `""` / `"."` は `0x0010`） | `AX=0002h` |
| `4Eh` | `DS:DX` = ワイルドカードパターン, `CX` = 属性 | DTA に 43B FindData 書込（`+15h` attr, `+16h` time, `+18h` date, `+1Ah` size, `+1Eh` `"NAME.EXT\0"`） | `AX=0012h` |
| `4Fh` | — | 次のエントリを DTA に書込 | `AX=0012h` |
| `6601h` | — | `BX = DX = 932`（CP932） | — |

## `UNVERIFIED`

- サブディレクトリ検索・属性設定（`4301h`）・`FindFirst` 属性マスクの厳密な H/S/D/V 規則は Phase 4 次段で精査する。
