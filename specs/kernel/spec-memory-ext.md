# XMS / EMS ドライバ方針 (`specs/kernel/spec-memory-ext.md`)

- Status: Draft (Design decision)
- Target: 386+ 環境（`pc98-clean-bios` Unicorn コア含む）

## 方針

1. **モジュール分離・既定 ON・無効化可能**
   - XMS（`INT 2Fh AX=4300h/4310h`）および EMS（`INT 67h`, LIM 4.0 最小）はカーネルから論理的に分離したモジュールとして設計する。
   - 既定では有効化し、将来 `CONFIG.SYS`（例: `XMS=OFF` / `EMS=OFF`）またはビルドフラグで無効化して他社製 `HIMEM` / `EMM386` と差し替えられるようにする。
2. **段階導入**
   - **Step A: 最小 XMS (`INT 2Fh AX=4300h/4310h`)**:
     - `EXPMMSZ`（`0000:0401h`）から拡張メモリ量を算出し、`AH=00h` (version), `AH=01h/02h` (HMA 予約/解放), `AH=08h` (Query Free EMB), `AH=09h/0Ah/0Bh` (Alloc/Free/Move EMB) を優先実装する。
     - カーネルがすでに HMA（`FFFF:0010`）を使用中の場合は、`AH=01h` で HMA 使用中を正確に返す。
   - **Step B: 最小 EMS (`INT 67h`, LIM 4.0)**:
     - 386+ 前提でページフレーム＋V86/ページングまたは実メモリバックアップ方式を検討し、VZ エディタや日本語 FEP 等が依存する基本機能（`40h`..`4Eh`）から実装する。

## `UNVERIFIED`

- VZ エディタ / MC98 が必須とする XMS / EMS サブファンクションの正確な一覧は Phase 5 の実アプリ検証時に特定して記録する。
- PC-98 での EMS ページフレーム既定アドレス（`C000h`〜`DFFFh` 等）と VRAM / Option ROM との衝突回避条件は実装前に `pc98-clean-bios/spec/memory-map.md` で確認する。
