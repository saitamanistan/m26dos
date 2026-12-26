# SPEC-0009 (Phase 3.8): 最小 XMS ドライバ (`INT 2Fh AX=4300h/4310h`)

- Status: Implemented (Phase 3.8 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/xms-min`
- Paired test: `tests/boot/run_xms_smoke_unicorn.py`

## 1. Identity

386+ 拡張メモリ環境（`EXPMMSZ > 0`）で、最小の **XMS 3.00** インターフェース（`INT 2Fh AX=4300h/4310h` および `AH=00h/01h/02h/08h`）を提供する仕様。
カーネルが HMA（`FFFF:0010`）に常駐している場合は、その事実を正確に通知する（`AH=01h` → `BL=91h` HMA 使用中）。

## 2. Reference evidence

- XMS 2.0 / 3.0 仕様および `pc98-clean-bios` の XMS テスト規約（`ext_mib = 15` 時に `15 * 1024 - 64 = 15296 KB`）。
- PC-98 BIOS ワークエリア `0000:0401h`（`EXPMMSZ`: 1 MiB 超の拡張メモリ量、128 KiB 単位）。

## 3. Contracts

### 3.1 `INT 2Fh`
- `EXPMMSZ == 0` の場合: 未インストールとして入力レジスタを変更せず `IRET`。
- `EXPMMSZ > 0` の場合:
  - `AX = 4300h`: `AL = 80h`（XMS インストール済み）で `IRET`。
  - `AX = 4310h`: `ES:BX` = `xms_entry` の far ポインタで `IRET`。

### 3.2 `xms_entry`（`far call`）
| AH | 機能 | 戻り値 |
|---|---|---|
| `00h` | Get XMS Version | `AX = 0300h` (XMS 3.00), `BX = 0100h`, `DX = 0001h` (HMA 存在) |
| `01h` | Request HMA | `AX = 0000h`, `BL = 91h`（カーネル常駐のため HMA 使用中） |
| `02h` | Release HMA | `AX = 0000h`, `BL = 93h`（呼び出し元未割当） |
| `08h` | Query Free Extended Memory | `AX = DX = (EXPMMSZ * 128) - 64`（KB 単位）, `BL = 00h` |
| 他 | 未実装 | `AX = 0000h`, `BL = 80h`（not implemented） |

## 4. `UNVERIFIED`

- EMB 確保・解放・転送（`AH=09h/0Ah/0Bh/0Ch/0Dh/0Eh/0Fh`）および UMB 要求（`AH=10h/11h`）は次段で追加する。
- `CONFIG.SYS` の `XMS=OFF` による無効化スイッチは `CONFIG.SYS` パーサ導入時に接続する。
