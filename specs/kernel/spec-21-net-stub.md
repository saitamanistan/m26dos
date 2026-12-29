# SPEC-0048: `INT 21h AH=5Dh/5Eh/5Fh/64h` (Local Single-Task Minimal Contract)

- Status: Implemented
- Unit: `kernel/int21-net-stub`
- Paired test: `tests/boot/run_net_stub_unicorn.py`

## 1. Identity

Minimal contract for MS-DOS 3.30 `INT 21h AH=5Dh/5Eh/5Fh/64h` in a disconnected, single-task local environment.

## 2. Contracts

| AX / AH | Function | Success / Expected Behavior |
|---|---|---|
| `5D06h` | Get Address of DOS Swappable Data Area | `DS:SI = CS:indos_flag`, `CX=0, DX=0, CF=0` |
| `5Dh` (other `AL`) | Server Function Call | `CF=1, AX=0001h` (unsupported) |
| `5E00h` | Get Machine Name | Writes 15-byte space-padded `"M26DOS         "` + NUL terminator to `DS:DX`, `CH=1, CL=0, CF=0` |
| `5Eh` (other `AL`) | Network | `CF=1, AX=0001h` |
| `5Fh` | Network Redirection | `CF=1, AX=0001h` (no redirector installed) |
| `64h` | Set Wait for External Event | `CF=1, AX=0001h` (unsupported) |

## 3. `UNVERIFIED`

- Complete internal layout of the Swappable Data Area (SDA) for `5D06h` (fields following `indos_flag`) is deferred to future work.
