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

## 3. `UNVERIFIED`

- 中間空きブロックの分割・任意順フリーリスト（標準 MCB チェーン `'M'`/`'Z'` 走査）は `INT 21h AH=52h`（SYSVARS 先頭 MCB）とあわせて次段で拡張する。
