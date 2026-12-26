# SPEC-0019: デュアル FDD（`A:` / `B:`）ドライブ切替

- Status: Implemented (Phase 4.8)
- Unit: `kernel/multi-drive`
- Paired test: `tests/boot/run_int21_batch_unicorn.py` (`drives(0Eh) == 2`)

## 1. Identity

PC-98 2HD FDD 2 台構成（`A:` = FD0 / `0x90`、`B:` = FD1 / `0x91`）の最小ドライブ選択・`INT 1Bh` ユニット切替・シェルプロンプト連携。

## 2. Contracts

| 機能 | 入力 | 期待結果 |
|---|---|---|
| `INT 21h AH=0Eh` | `DL=drive`（`0=A:`, `1=B:`） | `DL < 2` なら `cur_drive = DL`・クラスタキャッシュ無効化・`msg_prompt` 更新。戻り値 **`AL=2`** |
| `INT 21h AH=19h` | — | `AL=cur_drive`（`0=A:`, `1=B:`） |
| `INT 21h AH=4Eh` / `4Fh` | `DS:DX` = パス（例: `"B:\*.*"`, `"b:\*.*"`） | 先頭 `"X:"` があれば `cur_drive` と `msg_prompt` を変えずに一時的に対象ドライブ（`0=A:`, `1=B:`）を検索し、`ff_drive` を `4Fh` に引き継ぐ。`X:` が `C:` 以降または対象ドライブ読込失敗時は `CF=1, AX=0012h` |
| `INT 21h AX=714Eh` / `714Fh` | `DS:DX` = パス（例: `"B:\*.*"`, `"b:\*.*"`） | 先頭 `"X:"` があれば `cur_drive` と `msg_prompt` を変えずに一時的に対象ドライブを検索し、`lfn_ff_drive` を `714Fh` に引き継ぐ。`X:` が `C:` 以降または対象ドライブ読込失敗時は `CF=1, AX=0012h` |
| `INT 21h AH=43h` | `DS:DX` = パス（例: `"B:\"`） | 先頭 `"X:"` があれば一時的に対象ドライブを参照して属性を判定する（`cur_drive` は変更しない）。`X:` が `C:` 以降または読込失敗時は `CF=1` |
| `INT 21h AH=3Ch`/`3Dh`/`5Bh`/`5Ah` | `DS:DX` = パス, ハンドル操作 (`3Fh`/`40h`/`42h`/`3Eh`/`68h`) | 作成/オープン時のドライブ番号をハンドルに保持し、後続の `3Fh`/`40h`/`42h`/`3Eh`/`68h` は `cur_drive` が別ドライブへ切り替わっていても**そのハンドルのドライブ**に対して実行する（完了後に `cur_drive` を復元する） |
| `alloc_free_cluster` | `cur_drive=1`（2HD FDD `B:`） | HDD ブート時でも 2HD 既定の上限クラスタ数（`1223`）を超えない範囲で FAT12 空きクラスタを探索する |
| `fd_read_sectors` / `fd_write_sectors` | — | `cur_drive=0` → `boot_dev`（`0x90`）、`cur_drive=1` → `0x91`（FD1、ただし HDD ブート時は `0x90`/FD0） |
| シェル `A:` / `B:` | 大文字・小文字可 | `cur_drive` を切り替え、プロンプトを `A:\>` / `B:\>` に変更 |

## 3. `UNVERIFIED`

- FD 未挿入時 / 非存在ドライブ指定時の詳細な DOS 拡張エラーコード（`INT 24h` / `AX=000Fh` vs `0012h` / `0003h`）は今後の課題とする。
- `INT 21h AH=3Ch`/`3Dh`/`5Bh`/`5Ah` でのサブディレクトリ階層解決は今後の課題とする。
