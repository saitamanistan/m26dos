# SPEC-0002: PC-98 2HD FD IPL & 最小カーネル起動

- Status: Implemented (Phase 1 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `boot/fd-ipl`
- Paired test: `tests/boot/run_boot_unicorn.py`

## 1. Identity

NEC PC-98 互換環境（`pc98-clean-bios`）の 2HD フロッピーディスク（77C × 2H × 8S × 1024B/sector, FAT12）からブートし、ルートディレクトリ上の `KERNEL.SYS` をメモリへロードして制御を渡し、起動バナーを表示するステージ仕様。

## 2. Reference evidence

- `pc98-clean-bios` `spec/bios/spec-fd-ipl.md`:
  - `pc98-clean-bios` は Cylinder 0, Head 0, Sector 1 のセクタ全体（2HD N=3 では 1024 バイト）を物理アドレス `1FE00h` へロードし、`1FE0:0000` へジャンプする。
  - 契約されている初期状態: `CS = 1FE0h`, `DS = 0000h`, `BP = 0000h`, `IF = 1`, `[0000:0584h]` = ブートデバイス番号（2HD FDD0 では `90h`）。
  - ハンドオフ時のスタックは `SS:SP = 0030:00DE`（IVT ページ内）のため、IPL は `INT 1Bh` 等を呼ぶ前に必ずスタックを安全な領域へ退避する。
  - `INT 1Bh` READ（`AH = 06h`）でセクタ読み取りを行う（`AL = boot_dev`, `CH = 03h` (1024B), `CL = cylinder`, `DH = head`, `DL = sector (1-based)`, `BX = byte count`, `ES:BP = buffer`）。
- PC-98 2HD FAT12 レイアウト（`pc98-disk` `2hd` プリセット）:
  - LBA 0: ブートセクタ / IPL + BPB（1024B）
  - LBA 1..2: FAT1（2 sectors）
  - LBA 3..4: FAT2（2 sectors）
  - LBA 5..10: ルートディレクトリ（6 sectors = 192 entries）
  - LBA 11..: データ領域（Cluster 2 = LBA 11）

## 3. Inputs / Entry contract

### 3.1 IPL (`src/boot/ipl.asm`)
- ロード先: `1FE0:0000`（物理 `1FE00h..201FFh`, 1024 bytes）
- **重要制約（実機 / 互換 BIOS 共通）**: 実機 PC-98 BIOS は先頭 **512 バイト** のみ `1FE00h` へロードするため、IPL のコード・文字列・変数は **先頭 512 バイト（`0x000..0x1FF`）以内** に収める。
- 入力（`pc98-clean-bios` からの契約）:
  - `CS = 1FE0h`, `DS = 0000h`, `BP = 0000h`, `IF = 1`
  - `[0000:0584h]` = ブートデバイス番号（例: `90h`）
- BPB（offset `03h..`）は `pc98-disk` が生成する標準 2HD FAT12 BPB を保持し、先頭 3 バイトの `JMP`（`EB xx 90`）で IPL 本体へ分岐する。

### 3.2 最小カーネル (`KERNEL.SYS`, Phase 1)
- ロード先: `0060:0000`（物理 `00600h`、`0000:0000..05FF` の IVT / BIOS ワークエリア直後）
- 入力（IPL からの契約）:
  - `AL` = `[0000:0584h]` のブートデバイス番号
  - `CS:IP = 0060:0000`

## 4. Outputs / Return convention & Behavior

### 4.1 IPL の動作
1. 割り込みを一時禁止し、安全なスタック（例: `SS = 1D00h, SP = 0FFEh`）へ切り替え、`DS = 1FE0h`（または `[0000:0584h]` を先に退避）、割り込みを許可する。
2. `[0000:0584h]` からブートデバイス番号 `boot_dev` を取得する。
3. BPB の値（または 2HD 既定値）を用いてルートディレクトリを `1000:0000` へ読み込む。
4. エントリ先頭 11 バイトが `"KERNEL  SYS"` である通常ファイルエントリを検索する（削除済み `0xE5`・終端 `0x00`・ボリュームラベル・LFN 属性 `0x0F` はスキップ）。
5. 開始クラスタ番号（entry offset `1Ah`）から FAT12 チェーンをたどり、各クラスタ（1024B）を `0060:0000` から連続ロードする。
6. `AL = boot_dev` を設定して `0060:0000` へ far jump する。
7. 読み込みエラーまたは `KERNEL.SYS` 未検出時は、テキスト VRAM（`A000:0000` / 属性 `A200:0000`）へ短い ASCII エラーメッセージを表示して停止する。

### 4.2 最小カーネル（Phase 1）の動作
1. `DS = ES = CS = 0060h` とし、カーネル内の安全なスタックを設定する。
2. テキスト画面をクリアし（80×25 空白、属性 `0xE1` 白）、先頭行から起動バナーを表示する。
   - 必須文字列: **`m26dos`**（例: `m26dos 0.1.0 booted from FD`）
3. 停止ループ（`STI; HLT` または `CLI; HLT`）へ入る（Phase 1）。後続フェーズで `INT 21h` 初期化と `COMMAND.COM` 起動へ差し替える。

## 5. Side effects

- メモリ使用（Phase 1）:
  - `0060:0000`〜: `KERNEL.SYS` 本体（最大 64 KiB 未満想定）
  - `1000:0000..117FFh`: IPL が一時利用するルートディレクトリ / FAT1 バッファ
  - `1D00:0000..1DFFFh`: IPL 一時スタック
  - `A000:0000..A0F9Fh`: PC-98 テキスト VRAM（文字コード）
  - `A200:0000..A2F9Fh`: PC-98 テキスト VRAM（属性、白 `0xE1`）

## 6. Caller expectations

- `pc98-clean-bios` の POST 完了後、ROM BASIC へフォールバックせず本 OS の起動バナーが表示されること。
- BPB を破壊しないこと（`pc98-disk sys` / `analyze` で正常認識できること）。

## 7. Status

- Status: **Implemented (Phase 1)** — `tools/build_boot.py` で生成した 2HD イメージを `tests/boot/run_boot_unicorn.py` で起動し、`<= 1,000,000` 命令で TVRAM に `m26dos` バナー表示を確認（Red → Green）。

## 8. `UNVERIFIED`

- 実機 NEC PC-98 各種モデルの 2HD 以外（2DD / 1.44MB / 256B セクタ）での IPL 動作は本シート対象外（後続で検証）。
- HDD（IDE / SASI、`1FC0:0000` エントリ）ブートは別シートで扱う。
- `INT 18h` テキスト出力 API と直接 TVRAM 書き込みの互換性差異（特にカーソル同期）は Phase 3（`SPEC-0006`）で検証する。
