# SPEC-0040: `INT 21h AH=44h` (`IOCTL` 主要サブ機能)

- Status: Implemented
- Unit: `kernel/int21-ioctl`
- Paired test: `tests/boot/run_ioctl_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=44h`（デバイス `IOCTL`）のうち、実アプリで頻出する `AL=00h/06h/07h/08h/09h` の契約。

## 2. Contracts

| AX | 機能 | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|---|
| `4400h` | Get Device Info | `BX` = handle | `BX<=4`: `DX=0083h` (CON), `BX>=5`: `DX=0000h` (Disk) | — |
| `4406h` | Get Input Status | `BX` = handle | `BX<=4`: `kbd_poll` で `AL=0FFh/00h`, `BX>=5`: `AL=0FFh` | — |
| `4407h` | Get Output Status | `BX` = handle | `AL=0FFh` (ready) | — |
| `4408h` | Check Block Device Removable | `BL` = drive (`0=def, 1=A:, 2=B:`) | HDD `A:`: `AX=0001h` (fixed) / FDD: `AX=0000h` (removable) | `BL>=3`: `AX=000Fh` |
| `4409h` | Check Block Device Remote | `BL` = drive (`0=def, 1=A:, 2=B:`) | ローカル: `DX=0000h` | `BL>=3`: `AX=000Fh` |

## 3. `UNVERIFIED`

- `4401h`–`4405h`, `440Ah`–`440Fh`（汎用 IOCTL 等）は今後の拡張対象。
