# SPEC-0052: `INT 21h` FCB File Operations (`0Fh`–`17h`, `21h`–`24h`, `27h`–`29h`)

- Status: Implemented (core subset; `11h/12h/14h/15h/21h/22h/24h/27h/28h` minimal return)
- Unit: `kernel/int21-fcb`
- Paired test: `tests/boot/run_fcb_unicorn.py`

## 1. Identity

Core implementation of legacy FCB file operations under the MS-DOS 3.30 baseline (`29h` Parse Filename, `0Fh` Open, `10h` Close, `13h` Delete, `16h` Create, `17h` Rename, `23h` Get File Size) and safe response contracts for the remaining FCB calls.

## 2. Contracts

| AH | Function | Inputs | On Success | On Failure |
|---|---|---|---|---|
| `0Fh` | FCB Open | `DS:DX` = 37B FCB | Root dir match → sets `rec_size=128`, `file_size`, `date/time`, `AL=00h` | `AL=FFh` |
| `10h` | FCB Close | `DS:DX` = FCB | `AL=00h` | — |
| `11h`/`12h` | FCB FindFirst/FindNext | `DS:DX` = normal or extended (`FFh` prefix) FCB | Searches current directory of target drive for matching 11B wildcard pattern (`?`) and attribute mask (skipping `E5h`/LFN; `08h` volume-only or `(ent_attr & 16h) & ~mask == 0`). Writes 1-based drive + 32B raw directory entry to DTA (with 7B extended header if `FCB[0]==FFh`). Saves scan cursor in FCB reserved bytes (`+0x0C..+0x12` offset past optional 7B ext prefix) for `AH=12h`. Returns `AL=00h`. | `AL=FFh` |
| `13h` | FCB Delete | `DS:DX` = FCB | Deletes root dir entry, frees chain, syncs, `AL=00h` | `AL=FFh` |
| `16h` | FCB Create | `DS:DX` = FCB | Creates/truncates root dir entry, sets `rec_size=128`, `AL=00h` | `AL=FFh` |
| `17h` | FCB Rename | `DS:DX` = FCB (`+01`→`+11`) | Replaces 11B SFN in root dir, syncs, `AL=00h` | `AL=FFh` |
| `23h` | FCB File Size | `DS:DX` = FCB | Stores record count at `+21h..+24h`, `AL=00h` | `AL=FFh` |
| `29h` | FCB Parse Filename | `DS:SI` = string, `ES:DI` = FCB, `AL` = flags | `+00` drive / `+01..+0B` 11B uppercase SFN (`*`→`?` expansion), `AL=00h` (no wildcards) / `01h` (wildcards present) | Invalid drive: `AL=FFh` |
| `14h`/`15h`/`21h`/`22h`/`24h`/`27h`/`28h` | FCB Read/Write/Seek | `DS:DX` = FCB | Read returns `AL=01h` (EOF); Write/SetRec returns `AL=00h` | — |

## 3. `UNVERIFIED`

- FCB `11h`/`12h` (extended FCB expansion into DTA) and actual cluster data transfers for `14h`/`15h`/`21h`/`22h`/`27h`/`28h` will be extended when needed by applications.
