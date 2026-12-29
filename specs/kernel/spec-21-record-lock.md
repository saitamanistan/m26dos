# SPEC-0047: `INT 21h AH=5Ch` (Record Lock State Management) / `AH=05h`

- Status: Implemented
- Unit: `kernel/int21-record-lock`
- Paired test: `tests/boot/run_lock_unicorn.py`

## 1. Identity

Contract for tracking file-region lock/unlock state in `INT 21h AH=5Ch` under single-task execution, based on MS-DOS 3.30.

## 2. Contracts

- **`INT 21h AX=5C00h` (Lock)** (`BX`=handle, `CX:DX`=offset, `SI:DI`=length):
  - Invalid handle (`BX > FTAB_MAX_HDL`): `CF=1, AX=0006h`
  - Region overlapping an existing lock on the same handle: `CF=1, AX=0021h` (Lock violation)
  - No overlap: registers in a free slot (16 slots) and returns `CF=0`
- **`INT 21h AX=5C01h` (Unlock)**:
  - If a matching `(BX, DX, DI)` lock exists, releases it and returns `CF=0`
  - Request to unlock an unlocked region: `CF=1, AX=0021h`
- Other `AL > 1`: `CF=1, AX=0001h`
- **`INT 21h AH=05h`**: Outputs via `INT 1Ah AH=30h` only when PC-98 port `42h` bit 2 is READY (continuation of `spec-21-kernel-rest.md`).

## 3. `UNVERIFIED`

- 32-bit range conflict detection on the upper words (`CX`/`SI`) and mandatory lock enforcement in `3Fh`/`40h` are deferred to future work.
