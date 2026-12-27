# SPEC-0037: `INT 21h AH=60h` (`TRUENAME` パス正規化)

- Status: Implemented
- Unit: `kernel/int21-truename`
- Paired test: `tests/boot/run_truename_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=60h`（`TRUENAME` / パス正規化）契約。

## 2. Contracts

| AH | 機能 | 入力 | 成功時 (`CF=0`) | 失敗時 (`CF=1`) |
|---|---|---|---|---|
| `60h` | `TRUENAME` | `DS:SI` = ASCIIZ パス, `ES:DI` = 出力バッファ（128B） | ドライブ大文字化（未指定時は `cur_drive`）、`/`→`\`、ASCII 小文字→大文字（CP932 DBCS 2バイト目保護）、相対パスへの CWD 補完、`.` 除去、`..` による親戻り（ルートより上には戻らない）、末尾 `\` 除去（ルート `"X:\"` のみ維持） | 無効ドライブ（`C:` 以降）: `AX=000Fh` |

## 3. `UNVERIFIED`

- `SUBST` / `JOIN` / ネットワークパス（`\\SERVER\SHARE`）展開は未対応。
- ワイルドカードや長大パス（128B 超）の厳密エラーコードは未確認。
