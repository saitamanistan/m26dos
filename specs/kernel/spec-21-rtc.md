# SPEC-0031: PC-98 RTC Integration (`INT 1Ch AH=00h` → `INT 21h AH=2Ah/2Ch`)

- Status: Implemented
- Unit: `kernel/int21-rtc`
- Paired test: `tests/boot/run_rtc_unicorn.py`

## 1. Identity

Specification for reading the current date and time from the NEC PC-98 calendar clock BIOS (**`INT 1Ch AH=00h`**, uPD4990A RTC; not IBM PC `INT 1Ah`) and returning binary values via `INT 21h AH=2Ah` (Get Date) and `AH=2Ch` (Get Time).

## 2. Reference evidence

- `pc98-clean-bios` `bios/src/bios/int1a.c` (`cal_read` / `int1c_dispatch`):
  - Input: `AH = 00h`, `ES:BX` = 6-byte buffer (in conventional memory; allocated here on the `SS:SP` stack)
  - Output 6 bytes:
    - `[0]`: Year (BCD `00..99`; `>= 80` → `19xx`, `< 80` → `20xx`)
    - `[1]`: High nibble = month (`1..12`), low nibble = day of week (`0`=Sun .. `6`=Sat)
    - `[2]`: Day (BCD `01..31`)
    - `[3]`: Hour (BCD `00..23`)
    - `[4]`: Minute (BCD `00..59`)
    - `[5]`: Second (BCD `00..59`)

## 3. Outputs / Fallback

- `AH=2Ah`: `CX = year (1980..2079)`, `DH = month (1..12)`, `DL = day (1..31)`, `AL = weekday (0..6)`.
  - If the RTC is uninitialized (month == 0 or day == 0), returns fallback values (`2026-12-26`, Sat `6`).
- `AH=2Ch`: `CH = hour (0..23)`, `CL = min (0..59)`, `DH = sec (0..59)`, `DL = 0` (1/100 sec).
  - If the RTC is uninitialized (month == 0 and day == 0), returns fallback values (`12:00:00.00`).

- `AH=2Bh` (Set Date): On range check success (`1980<=CX<=2099`, `1<=DH<=12`, `1<=DL<=31`), stores the software date in the kernel so subsequent `AH=2Ah` calls return it (`AL=00h`). Invalid values keep the existing date and return `AL=FFh`.
- `AH=2Dh` (Set Time): On range check success (`CH<24`, `CL<60`, `DH<60`, `DL<100`), stores the software time in the kernel so subsequent `AH=2Ch` calls return it (`AL=00h`). Invalid values keep the existing time and return `AL=FFh`.

## 4. `UNVERIFIED`

- `INT 1Ch AH=01h` (RTC hardware write-back) is a separate task (also unimplemented in `pc98-clean-bios`).
- Automatic weekday (`AL`) calculation for software-set dates and elapsed time advancement are deferred for future expansion.
- `DL` (1/100 sec) is fixed at `0` when unset because the uPD4990A does not store subseconds.
