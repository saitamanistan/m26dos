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
| `fd_read_sectors` / `fd_write_sectors` | — | `cur_drive=0` → `boot_dev`（`0x90`）、`cur_drive=1` → `0x91`（FD1） |
| シェル `A:` / `B:` | 大文字・小文字可 | `cur_drive` を切り替え、プロンプトを `A:\>` / `B:\>` に変更 |

## 3. `UNVERIFIED`

- `INT 21h` パス指定（例: `B:\FOO.TXT`）でのドライブ一時切替（`cur_drive` を変えずに別ドライブを開く動作）は Phase 5 で対応する。
- FD 未挿入時 / 非存在ドライブ指定時のエラーハンドリング（`INT 24h` 含む）は Phase 5 で対応する。
