# SPEC-0033: VFAT LFN 複数エントリ作成・検索・削除 (`INT 21h AX=716Ch / 7141h`)

- Status: Implemented
- Unit: `kernel/vfat-lfn-write`
- Paired test: `tests/boot/run_lfn_vfat_unicorn.py`

## 1. Identity

8.3 を超えるロングファイル名（LFN）に対して、FAT12/16 ルートディレクトリ上に標準 VFAT `0x0F` エントリ列（13 文字 / エントリ、逆順格納、チェックサム付き、末尾 `0x0000`＋`0xFFFF` パディング）と `~1..~9` 短縮名（SFN）エントリを連続作成・検索・削除する仕様。

## 2. Reference Evidence

- Microsoft FAT / VFAT Long File Name 公開仕様（`src/fs/vfat_lfn.c` 契約準拠）:
  - チェックサム: `sum = ((sum & 1) ? 0x80 : 0) + (sum >> 1) + sfn[i]`（11 バイト分）
  - 属性 `0x0F`、型 `0x00`、先頭クラスタ `0x0000`
  - 順序バイト: 先頭格納エントリ（最後尾チャンク）は `n_lfn | 0x40`、以降 `n_lfn - 1 .. 1`
  - 文字配置（UTF-16LE）: オフセット `1..10`（5 文字）、`14..25`（6 文字）、`28..31`（2 文字）
  - 終端: 文字列直後に `0x0000`、以降の未使用スロットは `0xFFFF`

## 3. Contracts

| `AX` | 動作 | 検証事項 |
|---|---|---|
| `716Ch` (`DX=10h/11h/12h`) | LFN 新規作成 | `n_lfn + 1` 個の連続空きスロットへ `0x0F` 列＋SFN（`XXXXXX~1.EXT`）を書き込み、書き込み可能なハンドルを返す |
| `716Ch` (`DX=01h`) | LFN オープン | ルート内の `0x0F` 列（チェックサム一致）を照合し、大文字小文字を区別せず該当 SFN を開く |
| `714Eh` / `714Fh` | LFN 検索 | `cFileName` に元のロングファイル名を返す（既存実装で自動対応） |
| `7141h` | LFN 削除 | FAT チェーン解放後、SFN と直前の全 `0x0F` エントリをすべて `0xE5` にし残骸を残さない |

## 4. `UNVERIFIED`

- Shift_JIS / 非 ASCII 文字の UTF-16LE テーブル変換（現状 ASCII ゼロ拡張）。
- サブディレクトリ内の LFN エントリ作成・削除。
- `~1..~9` を超えるハッシュ形式短縮名生成（`7156h` LFN リネームの複数エントリ対応は次フェーズ）。
