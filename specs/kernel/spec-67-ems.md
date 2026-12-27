# SPEC-0018: 組み込み EMS 4.0 ドライバ（`INT 67h`）

- Status: Implemented (Phase 4.7)
- Unit: `kernel/int-67-ems`
- Paired test: `tests/boot/run_ems_smoke_unicorn.py`

## 1. Identity

`m26dos` の組み込み LIM EMS 4.0 互換ドライバ（`INT 67h`）。386+ 環境（`pc98-clean-bios` Unicorn コア）の拡張メモリ（`200000h` 以降）を 16 KiB ページプールとして利用し、ページフレーム **`C000:0000..CFFF:000F`**（物理ページ 0..3、計 64 KiB。PC-98 IDE ROM `D800:0000` との衝突を回避）へ退避・復元（swapping）することでマッピングを提供する。

## 2. Device Identification & Config

- `CONFIG.SYS` の `EMS=ON`（既定）かつ `ext_mib >= 3`（`EXPMMSZ` から算出）の場合に有効化。`EMS=OFF` の場合は `INT 67h` ベクタを `0000:0000` のままにし、外部 EMS ドライバ（`EMM386` 等）と差し替え可能。
- `INT 67h` ベクタはスタブセグメント `9E00:0000` を指す。
- `9E00:000A` に ASCII 8 バイト `"EMMXXXX0"` を配置する（アプリによる `AX=3567h` + `[ES:000Ah]` 判定規約）。
- ページフレームセグメント: **`D000h`**（物理ページ `0..3` = `D000h, D400h, D800h, DC00h`）。
- ページプール開始物理アドレス: **`0x00200000`**（2 MiB 以降、最大 64 ページ = 1024 KiB、`EXPMMSZ` から安全に算出）。

## 3. Contracts（`INT 67h`）

| `AH` | 機能 | 入力 | 出力 |
|---|---|---|---|
| `40h` | Get Status | — | `AH=00h`（正常） |
| `41h` | Get Page Frame Segment | — | `AH=00h, BX=D000h` |
| `42h` | Get Unallocated Page Count | — | `AH=00h, BX=free, DX=total` |
| `43h` | Allocate Pages | `BX=count`（1..total） | `AH=00h, DX=handle`（`1..8`）、不足時 `AH=87h/88h`、0 時 `AH=89h` |
| `44h` | Map/Unmap Handle Page | `AL=phys (0..3)`, `BX=log_page (FFFFh=unmap)`, `DX=handle` | `AH=00h`（現在マップ中のページをプールへ書き戻し、新ページを読み込む） |
| `45h` | Deallocate Pages | `DX=handle` | `AH=00h`（該当ハンドルのページを解放しマップ解除） |
| `46h` | Get Version | — | `AH=00h, AL=40h`（LIM EMS 4.0） |
| `47h` / `48h` | Save / Restore Page Map | `DX=handle` | `AH=00h`（最小スタブ） |
| `4Bh` | Get Handle Count | — | `AH=00h, BX=active_handles` |
| `4Ch` | Get Handle Pages | `DX=handle` | `AH=00h, BX=pages` |
| `4Dh` | Get All Handle Pages | `ES:DI=buf` | `AH=00h, BX=active_handles` + `(handle, pages)` 配列 |
| `53h` | Get/Set Handle Name | `AL=00h/01h, DX=handle, ES:DI/DS:SI=8B` | `AH=00h` |
| その他 | 未サポート | — | `AH=84h`（undefined function） |

## 4. `UNVERIFIED`

- `VZ.COM` / `EMM386` 互換アプリが要求する `50h`..`5Dh` 等の EMS 4.0 拡張サブファンクションは、実アプリ動作検証で必要性が判明した時点で追加する。
- 実機 PC-98 での `D000h` ページフレームと拡張 ROM ボードの衝突回避（自動スキャン / `FRAME=` 指定）は未実装。
