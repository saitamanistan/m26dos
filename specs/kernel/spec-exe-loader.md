# SPEC-0011: MZ `.EXE` ローダ（最小）

- Status: Implemented (Phase 4 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/exe-loader`
- Paired test: `tests/boot/run_exe_kanji_unicorn.py`

## 1. Identity

`A:\>` プロンプトから外部 `.EXE` ファイル（MZ 形式、`MC98.EXE` 等）を検索・ロード・リロケーションして実行し、`INT 20h` / `INT 21h AH=4Ch` でプロンプトへ復帰する仕様。

## 2. MZ ヘッダ規約

| Offset | Size | 内容 |
|---|---|---|
| `00h` | 2 | シグネチャ `'MZ'` (`4D 5A`) または `'ZM'` (`5A 4D`) |
| `06h` | 2 | リロケーションエントリ数 (`e_crlc`) |
| `08h` | 2 | ヘッダサイズ（16 バイト段落単位、`e_cparhdr`） |
| `0Eh` | 2 | 初期 `SS`（ロードセグメント相対） |
| `10h` | 2 | 初期 `SP` |
| `14h` | 2 | 初期 `IP` |
| `16h` | 2 | 初期 `CS`（ロードセグメント相対） |
| `18h` | 2 | リロケーションテーブル先頭オフセット (`e_lfarlc`) |

## 3. ロード・実行手順

1. コマンド実行時、`<NAME>.COM` が見つからなければ `<NAME>.EXE` をルートディレクトリから検索する（拡張子 `.EXE` 明示時は直接 `.EXE` として検索）。
2. ファイル全体を `EXE_RAW_SEG`（一時領域）ではなく、**ヘッダ（先頭クラスタ）を `TMP_SEG` に読み込み**、イメージ本体（`e_cparhdr * 16` 以降）を `load_seg = PSP_SEG + 0x10`（`0070:0000`）へ連続配置する。
   - シンプルかつ 64KB 超 `.EXE` 対応のため、まず全クラスタを `load_seg` にロードしてからリロケーション処理後、**イメージ本体のみ `0070:0000` へ前詰めコピー**（またはヘッダサイズ分の段落を `load_seg` 基準に加算して直接実行する！ → **超スマート！**）
   - Wait: `image_seg = PSP_SEG + 0x10 + e_cparhdr` とすれば、**ファイルを `PSP_SEG + 0x10` にそのまま 1 パスで読み込むだけでコピーゼロ**で `image_seg` 上に配置される！
3. 各リロケーションエントリ `(off, seg)` を読み、`word [(image_seg + seg) : off] += image_seg` を実行する。
4. `PSP_SEG`（`0060:0000`）に最小 PSP を構築する（`CD 20`, `kern_ss`, コマンドライン tail）。
5. `DS = ES = PSP_SEG`, `SS = image_seg + e_ss`, `SP = e_sp` とし、`far jump (image_seg + e_cs):e_ip` で起動する。
6. 終了（`INT 20h` / `INT 21h AH=4Ch`）後は `last_rc` を保存し、カーネル `DS=ES=CS`・`SS:SP` を復元して `A:\>` へ復帰する。

## 4. `UNVERIFIED`

- `e_minalloc` / `e_maxalloc` による厳密な MCB ブロック境界設定は後続で精査する。
- サブディレクトリ内の `.EXE` 検索・`PATH` 検索は Phase 4 次段で実装する。
