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
| `fd_read_sectors` / `fd_write_sectors` | — | `cur_drive=0` → `boot_dev`（`0x90`）、`cur_drive=1` → `0x91`（FD1） |
| シェル `A:` / `B:` | 大文字・小文字可 | `cur_drive` を切り替え、プロンプトを `A:\>` / `B:\>` に変更 |

## 3. `UNVERIFIED`

- `INT 21h AH=3Dh`（OPEN）等のハンドルベース API で `cur_drive` と異なるドライブを開き、複数ハンドルで別ドライブを同時参照する動作（`ftab` へのドライブ番号保持が必要）は今後の課題とする。
- FD 未挿入時 / 非存在ドライブ指定時の詳細な DOS 拡張エラーコード（`INT 24h` / `AX=000Fh` vs `0012h` / `0003h`）は今後の課題とする。
