# Kernel / System Call Index (`specs/kernel/INDEX.md`)

The long-term target of `m26dos` is **MS-DOS 6.2 compatibility**.
This index organizes the **MS-DOS 3.30-compatible system calls and interrupts** based on NEC PC-9800 MS-DOS 3.3C ([docs/references.md](../../docs/references.md)) and tracks their implementation status (`Implemented` / `Stub` / `Absent`).

> **Clean-room policy**: Because the Internet Archive scanned source documents have not been read directly, this document records general public MS-DOS 3.30/3.3C specifications and observable contracts from FreeDOS(98) / DOSBox-X. Unconfirmed PC-98-specific details (e.g., `AH=30h` OEM byte) are explicitly marked **`UNVERIFIED`**.

## Priority & Status Legend

- **P0 (M1 Required)** / **P1 (VZ / MC98)** / **P2 (3.3 Compatibility)** / **M2+ (6.2 Target)**
- **Implemented**: Tested (Green)
- **Partial**: Basic behavior works, with limitations or unsupported subfunctions (details in Notes)
- **Stub**: Minimal behavior, fixed value, or no-op
- **Absent**: Not implemented

---

## 1. Interrupt Vectors

| INT | Role | Priority | Status | Notes |
|---|---|---|---|---|
| `20h` | Program Terminate | P0 | **Implemented** | `PSP` termination → return to shell (`spec-21-core.md`) |
| `21h` | DOS System Call | P0 | **Implemented** | Main dispatcher |
| `22h` | Terminate Address | P0 | **Implemented** | `int20_handler` (`spec-21-kernel-rest.md`) |
| `23h` | `Ctrl+C` / `Ctrl+Break` Handler | P1 | **Implemented** | Default `iret` (`spec-21-kernel-rest.md`) |
| `24h` | Critical Error Handler | P1 | **Implemented** | Default Fail `AL=03h` (`spec-21-kernel-rest.md`) |
| `25h` | Absolute Disk Read | P2 | **Implemented** | `retf` preserves original flags (`spec-21-kernel-rest.md`) |
| `26h` | Absolute Disk Write | P2 | **Implemented** | Same as above |
| `27h` | Terminate and Stay Resident (TSR) | P1 | **Implemented** | `spec-21-tsr.md` (`run_tsr_unicorn.py`) |
| `28h` | Idle Interrupt | P2 | **Implemented** | `iret` (VZ filer idle wait) |
| `29h` | Fast Console Output | P1 | **Implemented** | Supports 2-cell Shift_JIS kanji output |
| `2Fh` | Multiplex Interrupt | P1 | **Implemented** | XMS 3.00 (`4300h/4310h`, `spec-2f-xms.md`) |
| `67h` | LIM EMS 4.0 | P1 | **Implemented** | `EMMXXXX0` / `D000h` / 1 MB (`spec-67-ems.md`, `EMS=OFF` supported) |
| `DCh` | PC-98 DOS Control (Key Table) | P1 | **Implemented** | `CL=0Ch/0Dh` 386B (`spec-dc-fnkey.md`) |

---

## 2. `INT 21h` — MS-DOS 3.30 / 3.3C Baseline

### 2.1 Console / Character I/O

| AH | Function | Priority | Status | Notes |
|---|---|---|---|---|
| `00h` | Program Terminate | P0 | **Implemented** | Equivalent to `INT 20h` |
| `01h` | Character Input with Echo | P0 | **Implemented** | |
| `02h` | Single Character Output | P0 | **Implemented** | Supports Shift_JIS kanji |
| `03h` | AUX (RS-232C) Character Input | P2 | **Implemented** | Via PC-98 `INT 19h AH=04h` (PR #49, `spec-21-aux.md`) |
| `04h` | AUX (RS-232C) Character Output | P2 | **Implemented** | Via PC-98 `INT 19h AH=03h` (PR #49, `spec-21-aux.md`) |
| `05h` | Printer Output | P2 | **Partial** | Calls PC-98 `INT 1Ah AH=30h` only when port `42h` bit2 is READY (`spec-21-kernel-rest.md`) |
| `06h` | Direct Console I/O | P0 | **Implemented** | `DL=FFh` input / otherwise output |
| `07h` | Direct Character Input (No Echo) | P0 | **Implemented** | |
| `08h` | Character Input (No Echo) | P0 | **Implemented** | |
| `09h` | `$`-Terminated String Output | P0 | **Implemented** | Supports Shift_JIS kanji |
| `0Ah` | Buffered Line Input | P0 | **Implemented** | `spec-21-batch-core.md` |
| `0Bh` | Check Standard Input Status | P0 | **Implemented** | |
| `0Ch` | Clear Input Buffer and Invoke Input | P1 | **Implemented** | `AL=01h/06h/07h/08h/0Ah` |

### 2.2 Disk / Drive / DTA / FCB

| AH | Function | Priority | Status | Notes |
|---|---|---|---|---|
| `0Dh` | Flush Disk Buffers | P1 | **Implemented** | |
| `0Eh` | Select Default Drive | P0 | **Implemented** | |
| `19h` | Get Current Default Drive | P0 | **Implemented** | |
| `1Ah` | Set DTA Address | P0 | **Implemented** | `spec-21-find-dta.md` |
| `1Bh` | Get Allocation Info for Default Drive | P2 | **Implemented** | Returns dynamic BPB (HDD/2HD, PR #30) |
| `1Ch` | Get Allocation Info for Specified Drive | P2 | **Implemented** | `DL`=0:default/1:`A:`/2:`B:`/>=3:`0FFh` (PR #30) |
| `1Fh` | Get Current Drive DPB | P2 | **Implemented** | `AL=00h, DS:BX -> DPB` (33B, PR #44) |
| `2Fh` | Get DTA Address | P0 | **Implemented** | |
| `32h` | Get Specified Drive DPB | P2 | **Implemented** | `DL`=0:default/1:`A:`/2:`B:`/>=3:`FFh` (PR #44) |
| `36h` | Get Free Disk Space | P1 | **Implemented** | Dynamically computed from FAT1 |
| `53h` | Translate BPB to DPB | P2 | **Implemented** | Converts `DS:SI` → `ES:BP` (PR #44) |
| `0Fh`–`17h`, `21h`–`24h`, `27h`–`29h` | FCB File Operations | P2 | **Partial** | Core implemented (`0Fh/10h/13h/16h/17h/23h/29h`, PR #54, `spec-21-fcb.md`). Data transfer (`14h/15h/21h/22h/27h/28h`) and search (`11h/12h`) return minimal responses |

### 2.3 Interrupt Vectors / Date / Time / System Info

| AH/AX | Function | Priority | Status | Notes |
|---|---|---|---|---|
| `25h` | Set Interrupt Vector | P0 | **Implemented** | |
| `2Ah` | Get Date | P0 | **Implemented** | Linked to PC-98 `INT 1Ch AH=00h` RTC (`spec-21-rtc.md`) |
| `2Bh` | Set Date | P2 | **Partial** | Holds software date/time and reflects in `2Ah` (PR #39; RTC write-back not supported) |
| `2Ch` | Get Time | P0 | **Implemented** | Linked to PC-98 `INT 1Ch AH=00h` RTC (`spec-21-rtc.md`) |
| `2Dh` | Set Time | P2 | **Partial** | Holds software time and reflects in `2Ch` (PR #39; RTC write-back not supported) |
| `2Eh` | Set Verify Flag | P2 | **Implemented** | |
| `30h` | Get DOS Version | P0 | **Partial** | `3.30` (PC-98 OEM `BH` value is `UNVERIFIED`) |
| `33h` | `Ctrl+Break` / True Ver (`00h/01h/06h`) | P1 | **Implemented** | |
| `34h` | Get InDOS Flag | P2 | **Partial** | Returns `ES:BX`; `0` outside DOS (PR #31; reentrancy counter increment/decrement not extended) |
| `35h` | Get Interrupt Vector | P0 | **Implemented** | |
| `3700h` | Get `SWITCHAR` | P1 | **Implemented** | `DL='/'` |
| `38h` | Get Country Info | P1 | **Implemented** | Returns Japan `81` 34B table (PR #40; `case-map` is `UNVERIFIED`) |
| `52h` | Get List of Lists (`SYSVARS`) | P2 | **Implemented** | Minimal layout (first MCB, `NUL` header, PR #38) |
| `54h` | Get Verify Flag | P2 | **Implemented** | |
| `59h` | Get Extended Error Info | P1 | **Implemented** | Returns `last_err_ax` and `BH`/`BL`/`CH` classification (PR #40) |
| `5Dh`–`5Fh`, `64h` | Server / Network / External Event Wait | P2 | **Partial** | Minimal `5D06h` SDA, `5E00h` machine name, `5Fh`/`64h` `AX=0001h` (PR #47) |
| `6300h` | **DBCS Lead Byte Table** | **P0** | **Implemented** | CP932: `81-9F, E0-FC` |
| `65h` | Get Extended Country Info | P2 | **Partial** | Returns `6501h` 41B (PR #41; other `AL` subfunctions not extended) |
| `6601h` | Get Global Code Page | P1 | **Implemented** | Returns `cur_cp` (default `932`) |
| `6602h` | Set Global Code Page | P2 | **Implemented** | Supports switching between `932` / `437` (PR #41) |
| `67h` | Set Maximum Handle Count | P2 | **Partial** | Succeeds for `BX<=20` / returns `AX=0004h` if exceeded (PR #42; dynamic JFT not extended) |

### 2.4 Directory / Handle File Operations

| AH/AX | Function | Priority | Status | Notes |
|---|---|---|---|---|
| `39h` | Create Directory (`MKDIR`) | P0 | **Implemented** | Initializes `.`/`..`, `attr=10h`, and syncs |
| `3Ah` | Remove Directory (`RMDIR`) | P0 | **Implemented** | Verifies `attr=10h`, frees clusters, and syncs |
| `3Bh` | Change Current Directory (`CHDIR`) | P0 | **Implemented** | Validates root / existing directory |
| `3Ch` | Create File (`CREAT`) | P0 | **Implemented** | Subdirectory support, missing parent `AX=0003h`, `CF` propagation (PR #29, #43) |
| `3Dh` | Open File (`OPEN`) | P0 | **Implemented** | Subdirectory support, `AL` access mode validation `AX=000Ch` (PR #43) |
| `3Eh` | Close File (`CLOSE`) | P0 | **Implemented** | Per-handle drive support implemented (PR #4) |
| `3Fh` | Read File (`READ`) | P0 | **Implemented** | FAT12/16 cross-cluster read and per-handle drive support implemented |
| `40h` | Write File (`WRITE`) | P0 | **Implemented** | `CX=0` truncation, `CF` propagation, subdirectory sync (PR #29, #43) |
| `41h` | Delete File (`UNLINK`) | P0 | **Implemented** | Drive prefix and subdirectory support (PR #43) |
| `42h` | Move File Pointer (`LSEEK`) | P0 | **Implemented** | Dynamic cluster size support implemented (PR #28) |
| `43h` | Get/Set File Attributes (`CHMOD`) | P0 | **Implemented** | `4300h`/`4301h` (`spec-21-attr-tmp.md`, `DOSCHK4`) |
| `44h` | Device `IOCTL` | P1 | **Implemented** | `00h/01h/06h/07h/08h/09h/0Ah/0Bh/0Dh(60h)` implemented (PR #37, #51, `spec-21-ioctl.md`) |
| `45h` | Duplicate Handle (`DUP`) | P1 | **Implemented** | Actual 12B `ftab` duplication returning a new handle (PR #34) |
| `46h` | Force Duplicate Handle (`DUP2`) | P1 | **Implemented** | Actual 12B `ftab` duplication; supports stdout/stderr (`1`/`2`) redirection (PR #34, #53) |
| `47h` | Get Current Directory | P0 | **Implemented** | |
| `4Eh` | Find First Matching File (`FindFirst`) | P0 | **Implemented** | Subdirectory and drive prefix support |
| `4Fh` | Find Next Matching File (`FindNext`) | P0 | **Implemented** | |
| `56h` | Rename / Move File (`RENAME`) | P0 | **Implemented** | Same-subdirectory rename and cross-directory move support (PR #52, `spec-21-rename.md`) |
| `57h` | Get/Set File Date and Time | P1 | **Implemented** | `5700h`/`5701h` reads/writes directory entry `+22/+24` (PR #33) |
| `5Ah` | Create Temporary File | P2 | **Implemented** | Subdirectory support (PR #43, `spec-21-attr-tmp.md`) |
| `5Bh` | Create New File (Exclusive) | P2 | **Implemented** | Returns `AX=0050h` if already exists; subdirectory support (PR #43) |
| `5Ch` | Record Lock | P2 | **Implemented** | 16-slot conflict detection, registration, and unlock `AX=0021h` (PR #46) |
| `60h` | Canonicalize Path (`TRUENAME`) | P1 | **Implemented** | Drive/CWD/`.`/`..`/DBCS protection (PR #32) |
| `68h` | `FFLUSH` | P1 | **Implemented** | Per-handle drive support implemented (PR #4) |

### 2.5 Memory Management / Process Control

| AH/AX | Function | Priority | Status | Notes |
|---|---|---|---|---|
| `26h` | Create New PSP | P2 | **Implemented** | 256B copy, `INT 20h`, saves IVT `22h`–`24h` (PR #45) |
| `31h` | Terminate and Stay Resident (`KEEP`) | P1 | **Implemented** | `spec-21-tsr.md` (`run_tsr_unicorn.py`) |
| `48h` | Allocate Memory (MCB) | P0 | **Implemented** | Records `mcb_alloc_tab`, 16-bit overflow guard (`DOSCHK`, PR #36) |
| `49h` | Free Memory (MCB) | P0 | **Implemented** | Marks freed, tail cascade rewind reclamation (PR #36) |
| `4Ah` | Resize Memory Block (MCB) | P0 | **Implemented** | `jc` 16-bit overflow guard implemented (`DOSCHK2`) |
| `4Bh` | Execute Program (`EXEC`) | P0 | **Implemented** | `4B00h` / `4B01h` (load only) / `4B03h` (overlay) (PR #50) |
| `4Ch` | Terminate with Return Code (`EXIT`) | P0 | **Implemented** | |
| `4Dh` | Get Return Code | P0 | **Implemented** | |
| `50h` | Set Current PSP | P1 | **Implemented** | |
| `51h` / `62h` | Get Current PSP | P0 | **Implemented** | |
| `55h` | Create Child PSP | P2 | **Implemented** | Sets `mem_top`/`parent_psp` (PR #45) |
| `58h` | Get/Set Allocation Strategy | P1 | **Implemented** | `00h`/`01h` |

---

## 3. M1 Required Extension: VFAT / LFN (`INT 21h AX=71xxh`)

Data layer `src/fs/vfat_lfn.c`, `DIR` LFN display, and `INT 21h AX=71xxh` basic dispatch (`spec-21-lfn-api.md`, `spec-21-lfn-write.md`, `DOSCHK3.COM`) are implemented.

| AX | Function | Priority | Status |
|---|---|---|---|
| `7139h` | LFN Create Directory | P0 | **Implemented** (connected to SFN) |
| `713Ah` | LFN Remove Directory | P0 | **Implemented** (connected to SFN) |
| `713Bh` | LFN Change Current Directory | P0 | **Implemented** |
| `7141h` | LFN Delete File | P0 | **Implemented** (connected to SFN) |
| `7143h` | LFN Get/Set File Attributes | P0 | **Implemented** | `BL=00h/01h` (`spec-21-attr-tmp.md`, `DOSCHK4`) |
| `7147h` | LFN Get Current Directory | P0 | **Implemented** |
| `714Eh` | LFN `FindFirst` | P0 | **Implemented** |
| `714Fh` | LFN `FindNext` | P0 | **Implemented** |
| `7156h` | LFN Rename / Move | P0 | **Implemented** (connected to SFN) |
| `7160h` | LFN `Truename` / SFN-LFN Conversion | P0 | **Implemented** (connected to SFN) |
| `716Ch` | LFN Extended Open / Create | P0 | **Implemented** (`DX=01h/10h/11h/12h`) |
| `71A0h` | Get Volume Information | P0 | **Implemented** |
| `71A1h` | LFN `FindClose` | P0 | **Implemented** |
| `71A6h` | Get File Information by Handle | P1 | **Implemented** | `spec-21-lfn-info.md` (`DOSCHK5`) |
| `71A7h` | File Time Conversion (DOS ⇔ FILETIME) | P1 | **Stub** | `BL=00h/01h` minimal (`spec-21-lfn-info.md`, `DOSCHK5`) |

---

## 4. `UNVERIFIED`

- On real PC-98 MS-DOS 3.3C hardware, the `BH` (OEM number) value of `AH=30h`, the `AH=38h` country table details, and application reliance on `INT 21h AH=52h` (LoL / SFT / CDS / DPB) are **UNVERIFIED**.
- The `PC98-clean-bios` `INT 1Ah` (RTC) specification and its connection to `AH=2Ah`/`2Ch` will be verified in a separate task.
