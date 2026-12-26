# SPEC-0028: `INT 21h AX=4B00h` MZ `.EXE` 子プロセス起動

- Status: Implemented (Phase 4.17)
- Unit: `kernel/int-21-exec-exe`
- Paired test: `tests/boot/run_exec_exe_unicorn.py`

## 1. Identity

`SPEC-0024`（`INT 21h AX=4B00h`）を拡張し、子プログラムが MZ `.EXE`（先頭 `5A4Dh`/`4D5Ah`）の場合にも再配置ロードして起動・親復帰できるようにする。

## 2. Contracts

- `AX=4B00h` でロードした先頭 2 バイトが `MZ` (`5A4Dh`) または `ZM` (`4D5Ah`) の場合:
  - `image_seg = child_psp + 0x10 + e_cparhdr`
  - リロケーションテーブル（`e_crlc` 件、`e_lfarlc` から）を適用し、`word [(image_seg + rel_seg):rel_off] += image_seg`
  - 子 `PSP:[0x16] = exec_parent_psp`、子 `PSP:[0x80]` = コマンドライン
  - `DS=ES=child_psp`, `SS:SP=(image_seg+e_ss):e_sp`, `CS:IP=(image_seg+e_cs):e_ip` で起動
  - 子の `INT 21h AH=4Ch` で親の `SS:SP`, `CS:IP`, `DS`, `ES`, `BP`, `SI`, `DI`, `cur_psp`, `mcb_next_seg` を復元して `CF=0` 復帰し、`AH=4Dh` で子の終了コードを返す。
