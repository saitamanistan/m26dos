# SPEC-0045: `INT 21h AH=1Fh/32h/53h` (Get DPB / Translate BPB to DPB)

- Status: Implemented
- Unit: `kernel/int21-dpb`
- Paired test: `tests/boot/run_dpb_unicorn.py`

## 1. Identity

MS-DOS 3.30-based contracts for retrieving the Drive Parameter Block (`DPB`) (`1Fh` / `32h`) and translating `BPB` → `DPB` (`53h`).

## 2. Contracts

| AH | Function | Inputs | On Success | On Failure |
|---|---|---|---|---|
| `1Fh` | Get Default DPB | — | `AL=00h, DS:BX ->` current drive DPB (33B) | — |
| `32h` | Get Drive DPB | `DL` (`0=def, 1=A:, 2=B:`) | `AL=00h, DS:BX ->` specified drive DPB (33B) | `DL>=3`: `AL=FFh` |
| `53h` | Translate BPB to DPB | `DS:SI` = BPB, `ES:BP` = output DPB | Sets `bps` (`+02`), `max_sec_in_cl` (`+04`), `shift` (`+05`), `reserved` (`+06`), `nfats` (`+08`), `root_entries` (`+09`), `first_data` (`+0B`), `max_cl` (`+0D`), `spf` (`+0F`), `first_root` (`+10`), and `media_id` (`+17`) in `ES:BP` | — |

- Key DOS 3.x DPB offsets: `+00 drive`, `+01 unit`, `+02 bps`, `+04 spc-1`, `+05 shift`, `+06 res_sec`, `+08 nfats`, `+09 root_ent`, `+0B first_data`, `+0D max_cl`, `+0F spf`, `+10 first_root`, `+12 device_hdr` (far ptr to block device driver `blk_dev_hdr`: supports `MEDIA CHECK (cmd=1)`, `BUILD BPB (cmd=2)`, `INPUT/READ (cmd=4)`, `OUTPUT/WRITE (cmd=8,9)`), `+17 media_id`, `+19 next_dpb` (`dpb_a` → `dpb_b` → `FFFF:FFFF` terminator).
- Sets a far ptr to the first DPB (`CS:dpb_a`) at `SYSVARS+0x00`.

## 3. `UNVERIFIED`

- Dynamic updating of the free cluster cache (`+1Ch..+20h`) is a target for future extension.
