# SPEC-0022: `INT 21h` / PC-98 BIOS Extended Compliance Test (`DOSCHK2.COM`)

- Status: Implemented (Phase 4.11)
- Unit: `kernel/dos-compliance-2`
- Paired test: `tests/boot/run_doschk2_unicorn.py` (source: `tests/compliance/doschk2.asm`)

## 1. Identity

Complements `DOSCHK.COM` (`SPEC-0021`), verifying 3-cluster-spanning I/O, `LSEEK CUR`, truncation, overwrite, `FindFirst/Next` wildcards, `CHMOD`/`MKDIR`/`CHDIR`/`RMDIR` error cases, `SETVEC/GETVEC`, `SETPSP/GETPSP`, `4Ah` resize, `2Eh/54h`, `33h`, and PC-98 `INT 18h` / `INT 2Fh` / `INT 67h` / `INT 28h` / `INT DCh` in a single boot.

## 2. Result Layout (`PSP:0200h`)

- `[0x0200]` word: `pass_cnt`
- `[0x0202]` word: `fail_cnt`
- `[0x0204]` word: `total_cnt`
- `[0x0206]` word: `magic` (`0xC0D2`)
- `[0x0208..]` bytes: Failed case numbers (max 64 entries)
