# SPEC-0037: `INT 21h AH=60h` (`TRUENAME` Path Canonicalization)

- Status: Implemented
- Unit: `kernel/int21-truename`
- Paired test: `tests/boot/run_truename_unicorn.py`

## 1. Identity

Contract for `INT 21h AH=60h` (`TRUENAME` / path canonicalization) based on MS-DOS 3.30.

## 2. Contracts

| AH | Function | Input | On Success (`CF=0`) | On Failure (`CF=1`) |
|---|---|---|---|---|
| `60h` | `TRUENAME` | `DS:SI` = ASCIIZ path, `ES:DI` = output buffer (128B) | Uppercase drive letter (defaults to `cur_drive` if omitted), `/`→`\`, ASCII lowercase→uppercase (preserving CP932 DBCS trail bytes), prepend CWD for relative paths, strip `.`, resolve `..` to parent (never above root), strip trailing `\` (preserved only for root `"X:\"`) | Invalid drive (`C:` or later): `AX=000Fh` |

## 3. `UNVERIFIED`

- `SUBST` / `JOIN` / network path (`\\SERVER\SHARE`) expansion is not supported.
- Exact error codes for wildcards and overly long paths (> 128B) are unverified.
