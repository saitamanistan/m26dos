# SPEC-0051: `INT 33h` マウスドライバ未導入時の既定スタブ

- Status: Implemented
- Unit: `kernel/int33-mouse-stub`
- Paired test: `tests/boot/run_int33_stub_unicorn.py`

## 1. Identity

`IVT 33h`（`0000:00CCh`）の初期化契約。

## 2. Contracts

- カーネル初期化時に `IVT 33h` を有効な `iret` スタブ（`0000:0000` ではない）へ設定する。
- マウスドライバ未導入状態でアプリケーション（例: `MPS.EXE` / Multi Paint System）が `IVT 33h` を確認せず `INT 33h`（`AX=0000h`: マウスリセット）を呼び出した場合でも、`0000:0000` へ暴走せず `AX=0000h`（マウス未検出）のまま安全に復帰する。
- 外部マウスドライバ（`MOUSE.COM` 等）が後から `INT 21h AH=25h` で `IVT 33h` を差し替える動作を妨げない。

## 3. `UNVERIFIED`

- PC-98 バスマウス実ハードウェア向けの `INT 33h` フル機能（座標・ボタン・カーソル描画等）は未実装。
