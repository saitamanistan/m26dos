# SPEC-0003 (Phase 3): Minimal `INT 21h` / Console / `A:\>` Prompt

- Status: Implemented (Phase 3 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/int21-core`
- Paired test: `tests/boot/run_shell_smoke_unicorn.py`

## 1. Identity

Specification for `KERNEL.SYS` to initialize minimal DOS system calls (`INT 20h`, `INT 21h`, `INT 29h`) and PC-98 console I/O (`INT 18h` / TVRAM `A000:0000`), and launch the interactive `A:\>` prompt (`VER`, `CLS`, `ECHO`, `DIR`, `HELP`, and minimal `↑`/`↓` history).

## 2. Reference evidence

- `specs/kernel/INDEX.md` (`P0` system calls under the MS-DOS 3.30 baseline)
- `pc98-clean-bios`:
  - `INT 18h AH=00h`: Blocking key input (`AL` = ASCII, `AH` = PC-98 scan code)
  - `INT 18h AH=01h`: Key buffer check (`BH != 0` = key available, `AX` = key code)
  - `INT 1Bh AH=56h`: 2HD FD sector read (proven in `SPEC-0002`)
  - PC-98 TVRAM: `A000:0000` (character), `A200:0000` (attribute `0xE1` white)
- PC-98 keyboard scan codes (`INT 18h`):
  - `↑` = `0x3A`, `↓` = `0x3D`, `BS` = `0x08` (ASCII), `Enter` = `0x0D` (ASCII)

## 3. Inputs / Outputs / Contracts

### 3.1 Registered Interrupt Vectors
| INT | Contract |
|---|---|
| `20h` | `AL=00h` termination (in Phase 3, records exit code and returns to the kernel prompt) |
| `29h` | Fast console output (outputs the 1 character in `AL`) |
| `21h` | Provides the functions below. Unimplemented functions return `CF=1, AX=0001h` (Invalid function) |

### 3.2 `INT 21h` Phase 3 Supported Functions
| AH / AX | Inputs | Outputs / Side Effects |
|---|---|---|
| `AH=01h` | — | Wait for key input → echo output → `AL` = character |
| `AH=02h` | `DL` = character | Output 1 character to console (`AL=DL`) |
| `AH=06h` | `DL=FFh` input / other output | `DL=FFh`: if key available `ZF=0, AL=char`; if none `ZF=1, AL=0`. Other: output and `AL=DL` |
| `AH=07h` / `08h` | — | Wait for key input without echo → `AL` = character |
| `AH=09h` | `DS:DX` = `$`-terminated string | Output to console up to just before `$` |
| `AH=0Bh` | — | `AL=FFh` if key available, `AL=00h` if none |
| `AH=19h` | — | `AL` = current drive (`0=A:`) |
| `AH=25h` | `AL` = INT number, `DS:DX` = handler | Updates IVT `[0000:AL*4]` |
| `AH=30h` | — | `AL=3, AH=30, BX=0, CX=0` (MS-DOS 3.30 baseline) |
| `AH=35h` | `AL` = INT number | `ES:BX` = IVT `[0000:AL*4]` |
| `AH=4Ch` | `AL` = exit code | Saves exit code (in Phase 3, returns to the prompt) |
| `AH=4Dh` | — | `AX` = most recent exit code (`AH=00h`) |
| `AX=6300h` | — | `DS:SI` → `{ 0x81, 0x9F, 0xE0, 0xFC, 0x00, 0x00 }` (CP932 DBCS table), `AL=00h, CF=0` |

### 3.3 Built-in Minimal Shell (Phase 3, prototype prior to `COMMAND.COM` separation)
- Prompt: `A:\>`
- Line editing: `BS` (deletes 1 character and erases display), `Enter` (confirms)
- Command history: 8-entry ring buffer of recent commands, recalled via `↑` / `↓`
- Commands (case-insensitive):
  - `VER`: `m26dos 0.1.1 (MS-DOS 3.30 compatible core)`
  - `CLS`: Clears screen and moves cursor to `(0, 0)`
  - `ECHO [text]`: Outputs `text`
  - `DIR`: Reads FAT12 root directory via `INT 1Bh AH=56h` and lists filenames and sizes
  - `HELP`: Lists available commands

## 4. Side effects

- Overwrites the IVT entries for `INT 20h`, `INT 21h`, and `INT 29h`.
- `DIR` uses a temporary buffer (`1100:0000`) to read the root directory.

## 5. Caller expectations

- After booting on `pc98-clean-bios`, `A:\>` is displayed within a few million instructions.
- Keyboard input of `VER`, `DIR`, and `ECHO` produces expected output and returns to `A:\>`.

## 6. Status

- Status: **Implemented (Phase 3)** — All checks passed on `tests/boot/run_shell_smoke_unicorn.py` (`A:\>` + `VER` + `DIR` + `ECHO`) and `tests/boot/run_boot_unicorn.py` (Red → Green).

## 7. `UNVERIFIED`

- Exact cursor update details for `INT 18h AH=13h` (match between real hardware and `pc98-clean-bios`) require confirmation (Phase 3 smoke tests assert only TVRAM text content).
- Stack requirements and reentrancy for applications (such as VZ) that hook `INT 21h` itself via `INT 21h AH=25h/35h` will be verified in Phase 5.
