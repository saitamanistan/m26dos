# SPEC-0040: `INT 21h AH=44h` (`IOCTL` 主要サブ機能)

- Status: Implemented
- Unit: `kernel/int21-ioctl`
- Paired test: `tests/boot/run_ioctl_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=44h`（デバイス `IOCTL`）のうち、実アプリで頻出する `AL=00h/06h/07h/08h/09h` の契約。

## 2. Contracts

| AX | 機能 | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|---|
| `4400h` | Get Device Info | `BX` = handle | `BX<=4`: 保持された `con_dev_info`（既定 `0083h`）、`BX>=5`: `DX=0000h` (Disk) | — |
| `4401h` | Set Device Info | `BX` = handle, `DX` = device info (`DH=0`) | `BX<=4`: `con_dev_info` に `DL`（下位バイト、raw/cooked `0x20` 等）を保持、`CF=0`。`BX>=5`: `AX=0001h, CF=1` | `BX>=5`: `AX=0001h` |
| `4406h` | Get Input Status | `BX` = handle | `BX<=4`: `kbd_poll` で `AL=0FFh/00h`, `BX>=5`: `AL=0FFh` | — |
| `4407h` | Get Output Status | `BX` = handle | `AL=0FFh` (ready) | — |
| `4408h` | Check Block Device Removable | `BL` = drive (`0=def, 1=A:, 2=B:`) | HDD `A:`: `AX=0001h` (fixed) / FDD: `AX=0000h` (removable) | `BL>=3`: `AX=000Fh` |
| `4409h` | Check Block Device Remote | `BL` = drive (`0=def, 1=A:, 2=B:`) | ローカル: `DX=0000h` | `BL>=3`: `AX=000Fh` |
| `440Ah` | Check Handle Remote | `BX` = handle | `BX<=FTAB_MAX_HDL`: `DX=0000h` (local) | 無効ハンドル: `AX=0006h` |
| `440Bh` | Set Sharing Retry Count | `CX` = delay, `DX` = retries | 受理して `CF=0`（単一タスク） | — |
| `440Dh` | Generic Block Device IOCTL (`CL=60h`) | `BL` = drive, `CH=08h`, `CL=60h`, `DS:DX` = param block | `DS:DX+07h` に BPB（`bps`/`spc`/`res`/`nfats`/`root_ent`/`media`/`spf`）を格納し `CF=0` | `BL>=3`: `AX=000Fh` / 未知 `CL`: `AX=0001h` |

## 3. `UNVERIFIED`

- `4402h`–`4405h`（ドライバ固有文字列 IOCTL）、`440Ch`（文字デバイス汎用 IOCTL）、`440Eh`/`440Fh`（論理ドライブマップ）は今後の拡張対象。
