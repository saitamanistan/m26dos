# SPEC-0045: `INT 21h AH=1Fh/32h/53h`（DPB 取得・BPB→DPB 変換）

- Status: Implemented
- Unit: `kernel/int21-dpb`
- Paired test: `tests/boot/run_dpb_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の Drive Parameter Block (`DPB`) 取得（`1Fh` / `32h`）および `BPB` → `DPB` 変換（`53h`）の契約。

## 2. Contracts

| AH | 機能 | 入力 | 成功時 | 失敗時 |
|---|---|---|---|---|
| `1Fh` | Get Default DPB | — | `AL=00h, DS:BX ->` カレントドライブ DPB（33B） | — |
| `32h` | Get Drive DPB | `DL` (`0=def, 1=A:, 2=B:`) | `AL=00h, DS:BX ->` 指定ドライブ DPB（33B） | `DL>=3`: `AL=FFh` |
| `53h` | Translate BPB to DPB | `DS:SI` = BPB, `ES:BP` = 出力 DPB | `ES:BP` に `bps` (`+02`), `max_sec_in_cl` (`+04`), `shift` (`+05`), `reserved` (`+06`), `nfats` (`+08`), `root_entries` (`+09`), `first_data` (`+0B`), `max_cl` (`+0D`), `spf` (`+0F`), `first_root` (`+10`), `media_id` (`+17`) を設定 | — |

- DOS 3.x DPB 主要オフセット: `+00 drive`, `+01 unit`, `+02 bps`, `+04 spc-1`, `+05 shift`, `+06 res_sec`, `+08 nfats`, `+09 root_ent`, `+0B first_data`, `+0D max_cl`, `+0F spf`, `+10 first_root`, `+17 media_id`, `+19 next_dpb` (`FFFF:FFFF` 終端)。

## 3. `UNVERIFIED`

- `SYSVARS+0x00` からの実 DPB チェーン連結・フリークラスタキャッシュ（`+1Ch..+20h`）の動的更新は今後の拡張対象。
