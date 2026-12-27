# SPEC-0039: `INT 21h AH=49h`（MCB メモリ解放・巻き戻し回収）

- Status: Implemented
- Unit: `kernel/int21-mcb-free`
- Paired test: `tests/boot/run_mcb_free_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=49h`（メモリブロック解放）における、確保済みブロックの記録・解放・末尾連続解放領域の回収契約。

## 2. Contracts

- `AH=48h` で確保した `(seg, paras)` をカーネル内テーブル（`MCB_SLOTS = 16`）に記録する。
- `AH=49h`（`ES` = 解放対象セグメント）:
  - 記録済みブロックが一致した場合、解放済み（`used = 0`）とする。
  - `seg + paras == mcb_next_seg` となる解放済みブロックが末尾に存在する限り、`mcb_next_seg` を巻き戻して再利用可能にする（逆順解放や `alloc`/`free` 反復でのメモリ枯渇を防止）。
  - 互換性のため、`ES` が既記録テーブルにない場合でも既存の最小契約通り `AX=0, CF=0` で返す。

- `AH=4Ah`（`ES` = 対象セグメント、`BX` = 新サイズ段落数）:
  - `ES == cur_psp`（またはトップレベル `PSP_SEG`）の場合、`ES + BX` が 16bit オーバーフローせず `mcb_limit_seg` 以下なら `mcb_next_seg = ES + BX` とし、MCB ヘッダ `[ES-1:0003h]` を `BX` に更新して `CF=0` で返す。超過時は `CF=1, AX=0008h, BX=max(0, mcb_limit_seg - ES)` で返す。
  - `ES` が `mcb_alloc_tab` の使用中エントリに一致する場合:
    - 末尾ブロック（`seg + old_paras == mcb_next_seg`）であれば、`mcb_limit_seg` 検査の上で `paras` と `mcb_next_seg` を更新する。超過時は `CF=1, AX=0008h, BX=max(0, mcb_limit_seg - seg)`。
    - 非末尾ブロックで `BX > old_paras` の場合は `CF=1, AX=0008h, BX=old_paras` を返す（`BX <= old_paras` は `CF=0`）。
  - 未知のセグメントで `ES + BX` がオーバーフローまたは `mcb_limit_seg` を超過する場合は `CF=1, AX=0008h, BX=max(0, mcb_limit_seg - ES)` を返す。
- トップレベルプロセス起動時（`reset_proc_state`）に `mcb_alloc_tab` をクリアし、前プロセスの残骸スロットが `AH=49h` 巻き戻しに干渉しないようにする。
- MZ `.EXE` ロード後（`try_exec_exe` / `AX=4B00h`）の初期 `mcb_next_seg` は、`exec_seg`、`exec_seg + e_minalloc`、`exe_ss + ceil(exe_sp / 16)` の最大値（上限 `mcb_limit_seg`）とする（Issue #71）。

## 3. `UNVERIFIED`

- 中間空きブロックの分割・任意順フリーリスト（標準 MCB チェーン `'M'`/`'Z'` 走査）は `INT 21h AH=52h`（SYSVARS 先頭 MCB）とあわせて次段で拡張する。
