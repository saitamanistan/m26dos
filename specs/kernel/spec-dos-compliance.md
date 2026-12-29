# SPEC-0021: DOS-Native `INT 21h` Compliance Test Runner (`DOSCHK.COM`)

- Status: Implemented (Phase 4.10)
- Unit: `kernel/dos-compliance`
- Paired test: `tests/boot/run_doschk_unicorn.py` (source: `tests/compliance/doschk.asm`)

## 1. Identity

Table-driven `INT 21h` specification checker `DOSCHK.COM` that runs directly on `m26dos` (as well as any MS-DOS 3.30+ / DOSBox-X / FreeDOS(98)). Executes many normal, error, and boundary test cases in a single boot and records results both to screen output and to fixed memory (`PSP:0200h`).

## 2. Result Layout (`PSP:0200h`)

- `[0x0200]` word: `pass_cnt`
- `[0x0202]` word: `fail_cnt`
- `[0x0204]` word: `total_cnt`
- `[0x0206]` word: `magic` (`0xC0DE` on completion)
- `[0x0208..]` bytes: Failed case numbers (1 byte each, max 64 entries)

## 3. Coverage (v1: 30 cases)

1. **System / DBCS / Code Page**: `30h`, `3306h`, `3700h`, `6300h`, `6601h`
2. **Drive / Directory / PSP**: `19h`, `0Eh`, `1Bh`, `1Ch`, `36h`, `51h/62h`, `47h`, `39h/3Bh/3Ah` (including error for nonexistent `3Ah`)
3. **File Handles / Errors / Cluster Boundaries**: `3Dh` not found (`AX=02h`), `3Eh/3Fh` invalid handle (`AX=06h`), `3Ch` create, `5Bh` already exists collision (`AX=50h`), `40h` 0B write, `40h` **1025B cluster-boundary-crossing write**, `4202h` END, `4200h` SET `1023`, `3Fh` boundary-crossing 2B read (`5Ah, A5h`), `3Fh` full 1025B read, `3Fh` EOF 0B read, `56h` rename, `41h` delete nonexistent error, `41h` delete
4. **Memory / Date & Time / IOCTL / DUP / FFLUSH**: `48h (FFFFh)` overflow guard (`CF=1, AX=08h, BX>0`), `48h/49h`, `5801h/5800h`, `2Bh` invalid month, `2Dh` invalid hour, `4400h` CON device bit, `45h` valid & invalid handle, `68h`
