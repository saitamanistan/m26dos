# SPEC-0048: `INT 21h AH=5Dh/5Eh/5Fh/64h`（ローカル単一タスク最小契約）

- Status: Implemented
- Unit: `kernel/int21-net-stub`
- Paired test: `tests/boot/run_net_stub_unicorn.py`

## 1. Identity

ネットワーク非接続・単一タスクローカル環境における MS-DOS 3.30 `INT 21h AH=5Dh/5Eh/5Fh/64h` の最小契約。

## 2. Contracts

| AX / AH | 機能 | 成功 / 期待動作 |
|---|---|---|
| `5D06h` | Get Address of DOS Swappable Data Area | `DS:SI = CS:indos_flag`, `CX=0, DX=0, CF=0` |
| `5Dh`（他 `AL`） | Server Function Call | `CF=1, AX=0001h`（未対応） |
| `5E00h` | Get Machine Name | `DS:DX` に 15 バイト空白埋め `"M26DOS         "` + NUL 終端を書き込み、`CH=1, CL=0, CF=0` |
| `5Eh`（他 `AL`） | Network | `CF=1, AX=0001h` |
| `5Fh` | Network Redirection | `CF=1, AX=0001h`（リダイレクタ非搭載） |
| `64h` | Set Wait for External Event | `CF=1, AX=0001h`（非対応） |

## 3. `UNVERIFIED`

- `5D06h` の完全な Swappable Data Area (SDA) 内部レイアウト（`indos_flag` 以降のフィールド）は今後の課題とする。
