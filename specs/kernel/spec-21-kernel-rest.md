# SPEC-0035: Remaining Kernel Interrupts & `INT 21h` APIs (`INT 22h..26h`, `AH=05h`, `AH=5Ch`)

- Status: Implemented
- Unit: `kernel/rest-vectors`
- Paired test: `tests/boot/run_kernel_rest_unicorn.py`

## 1. Identity

Minimal contracts for the MS-DOS 3.30/3.3C-compatible interrupt vectors (`INT 22h`, `23h`, `24h`, `25h`, `26h`) and remaining `INT 21h` services (`AH=05h` printer output, `AH=5Ch` record locking) in `m26dos`.

## 2. Interrupt Vectors

| INT | Role | Behavior |
|---|---|---|
| `22h` | Terminate Address | Registers `int20_handler` as the default handler |
| `23h` | `Ctrl+C` / `Ctrl+Break` | Registers default handler (`iret`; replaceable by applications via `AH=25h`) |
| `24h` | Critical Error Handler | Registers default handler (`AL=03h` Fail, `iret`) |
| `25h` | Absolute Disk Read | `AL=drive (0=A:, 1=B:)`, `CX=sector count`, `DX=start LBA`, `DS:BX=buf`. **Leaves original flags on the stack** (`retf`; caller executes `popf` / `add sp, 2`). Success `CF=0` / Failure `CF=1, AX=0207h` |
| `26h` | Absolute Disk Write | Same arguments and stack contract as `INT 25h` |

## 3. `INT 21h` Services

| `AH` | Function | Input | Output |
|---|---|---|---|
| `05h` | Printer Output | `DL` = character | Dispatches to PC-98 Printer BIOS `INT 1Ah AH=01h` |
| `5Ch` | Record Lock/Unlock | `AL=00h`/`01h`, `BX`=handle | `CF=0` for valid handle (`0..8`); `AX=0006h, CF=1` for invalid handle |

## 4. `UNVERIFIED`

- The `CX=FFFFh` packet extension format of `INT 25h/26h` for partitions exceeding 32 MB is not yet implemented.
- Automatic `INT 23h` dispatch triggers on keyboard `Ctrl+C` / `Ctrl+Break` are deferred to a follow-up task.
- Hardware printer busy/error retry contract for `INT 21h AH=05h`.
