# SPEC-0027: LFN ファイル情報取得 (`71A6h`) / 時刻変換 (`71A7h`)

- Status: Implemented (Phase 4.16)
- Unit: `kernel/int-21-lfn-info`
- Paired test: `tests/boot/run_doschk5_unicorn.py` (ソース: `tests/compliance/doschk5.asm`)

## 1. Identity

`INT 21h AX=71A6h`（ハンドルからファイル情報取得）および `AX=71A7h`（DOS 日時 ⇔ Win32 FILETIME 変換スタブ）の最小契約。

## 2. Contracts

- **`AX=71A6h`**:
  - 入力: `BX`=ハンドル（`0..8`）、`DS:DX`=52 バイト出力バッファ
  - 無効/未オープンハンドル: `CF=1, AX=0006h`
  - 正常時: 52 バイトをゼロクリアし、`[+00h]`=属性 (`20h`/`80h`), `[+20h]`=シリアル (`12345678h`), `[+24h]`=サイズ下位 (`ftab.size_lo`), `[+2Ch]`=リンク数 (`1`) を設定、`CF=0`
- **`AX=71A7h`**:
  - `BL=00h`: `DS:SI`=FILETIME(8B) → `CX`=DOS time, `DX`=DOS date（最小スタブ `0000h`/`0021h`）、`CF=0`
  - `BL=01h`: `CX`=DOS time, `DX`=DOS date → `ES:DI`=FILETIME(8B ゼロ初期化最小スタブ)、`CF=0`
  - その他 `BL`: `CF=1, AX=7100h`

## 3. `UNVERIFIED`

- `71A7h` の厳密な 100ns FILETIME ⇔ DOS 日時（1980 エポック・うるう年・タイムゾーン）算術は Phase 5 で実装する。
