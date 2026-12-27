# SPEC-0047: `INT 21h AH=5Ch`（レコードロック状態管理） / `AH=05h`

- Status: Implemented
- Unit: `kernel/int21-record-lock`
- Paired test: `tests/boot/run_lock_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準の `INT 21h AH=5Ch`（ファイル領域ロック/アンロック）における単一タスク下でのロック状態追跡契約。

## 2. Contracts

- **`INT 21h AX=5C00h` (Lock)**（`BX`=handle, `CX:DX`=offset, `SI:DI`=length）:
  - 無効ハンドル（`BX > FTAB_MAX_HDL`）: `CF=1, AX=0006h`
  - 同一ハンドル上で既存ロックと重複する領域: `CF=1, AX=0021h`（Lock violation）
  - 重複なし: 空きスロット（16 スロット）へ登録し `CF=0`
- **`INT 21h AX=5C01h` (Unlock)**:
  - 一致する `(BX, DX, DI)` ロックがあれば解除し `CF=0`
  - 未ロック領域の解除要求: `CF=1, AX=0021h`
- その他 `AL > 1`: `CF=1, AX=0001h`
- **`INT 21h AH=05h`**: PC-98 ポート `42h` bit2 READY 時のみ `INT 1Ah AH=30h` 出力（`spec-21-kernel-rest.md` 継続）。

## 3. `UNVERIFIED`

- 32-bit 範囲の上位ワード（`CX`/`SI`）衝突判定および `3Fh`/`40h` でのロック強制拒否は今後の課題とする。
