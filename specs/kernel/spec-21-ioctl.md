# SPEC-0040: `INT 21h AH=44h` (Core `IOCTL` Subfunctions)

- Status: Implemented
- Unit: `kernel/int21-ioctl`
- Paired test: `tests/boot/run_ioctl_unicorn.py`

## 1. Identity

Contracts for `AL=00h/06h/07h/08h/09h` (and related subfunctions) of `INT 21h AH=44h` (Device `IOCTL`) based on MS-DOS 3.30, focusing on subfunctions frequently used by real applications.

## 2. Contracts

| AX | Function | Input | On Success (`CF=0`) | On Failure (`CF=1`) |
|---|---|---|---|---|
| `4400h` | Get Device Info | `BX` = handle | `BX<=4`: stored `con_dev_info` (default `0083h`); `BX>=5`: `DX=0000h` (Disk) | — |
| `4401h` | Set Device Info | `BX` = handle, `DX` = device info (`DH=0`) | `BX<=4`: stores `DL` (low byte, e.g., raw/cooked `0x20`) in `con_dev_info`, `CF=0`. `BX>=5`: `AX=0001h, CF=1` | `BX>=5`: `AX=0001h` |
| `4406h` | Get Input Status | `BX` = handle | `BX<=4`: `AL=0FFh/00h` via `kbd_poll`; `BX>=5`: `AL=0FFh` | — |
| `4407h` | Get Output Status | `BX` = handle | `AL=0FFh` (ready) | — |
| `4408h` | Check Block Device Removable | `BL` = drive (`0=def, 1=A:, 2=B:`) | HDD `A:`: `AX=0001h` (fixed) / FDD: `AX=0000h` (removable) | `BL>=3`: `AX=000Fh` |
| `4409h` | Check Block Device Remote | `BL` = drive (`0=def, 1=A:, 2=B:`) | Local: `DX=0000h` | `BL>=3`: `AX=000Fh` |
| `440Ah` | Check Handle Remote | `BX` = handle | `BX<=FTAB_MAX_HDL`: `DX=0000h` (local) | Invalid handle: `AX=0006h` |
| `440Bh` | Set Sharing Retry Count | `CX` = delay, `DX` = retries | Accepted, returns `CF=0` (single-task) | — |
| `440Dh` | Generic Block Device IOCTL (`CL=60h`) | `BL` = drive, `CH=08h`, `CL=60h`, `DS:DX` = param block | Stores BPB (`bps`/`spc`/`res`/`nfats`/`root_ent`/`media`/`spf`) at `DS:DX+07h` and returns `CF=0` | `BL>=3`: `AX=000Fh` / unknown `CL`: `AX=0001h` |

## 3. `UNVERIFIED`

- `4402h`–`4405h` (driver-specific string IOCTL), `440Ch` (generic character device IOCTL), and `440Eh`/`440Fh` (logical drive map) are deferred for future expansion.
