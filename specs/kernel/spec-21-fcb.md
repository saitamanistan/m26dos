# SPEC-0052: `INT 21h` FCB ファイル操作群（`0Fh`–`17h`, `21h`–`24h`, `27h`–`29h`）

- Status: Implemented (core subset; `11h/12h/14h/15h/21h/22h/24h/27h/28h` minimal return)
- Unit: `kernel/int21-fcb`
- Paired test: `tests/boot/run_fcb_unicorn.py`

## 1. Identity

MS-DOS 3.30 基準のレガシー FCB ファイル操作群のコア実装（`29h` Parse Filename, `0Fh` Open, `10h` Close, `13h` Delete, `16h` Create, `17h` Rename, `23h` Get File Size）およびその他 FCB コールの安全応答契約。

## 2. Contracts

| AH | 機能 | 入力 | 成功時 | 失敗時 |
|---|---|---|---|---|
| `0Fh` | FCB Open | `DS:DX` = 37B FCB | ルート dir 一致 → `rec_size=128`, `file_size`, `date/time` 設定、`AL=00h` | `AL=FFh` |
| `10h` | FCB Close | `DS:DX` = FCB | `AL=00h` | — |
| `11h`/`12h` | FCB FindFirst/FindNext | `DS:DX` = FCB | `AL=FFh`（`UNVERIFIED`: フルワイルドカード検索は今後の拡張） | — |
| `13h` | FCB Delete | `DS:DX` = FCB | ルート dir エントリ削除・チェーン解放・同期、`AL=00h` | `AL=FFh` |
| `16h` | FCB Create | `DS:DX` = FCB | ルート dir 新規作成/切詰・`rec_size=128` 設定、`AL=00h` | `AL=FFh` |
| `17h` | FCB Rename | `DS:DX` = FCB (`+01`→`+11`) | ルート dir 11B SFN 置換・同期、`AL=00h` | `AL=FFh` |
| `23h` | FCB File Size | `DS:DX` = FCB | `+21h..+24h` にレコード数格納、`AL=00h` | `AL=FFh` |
| `29h` | FCB Parse Filename | `DS:SI` = 文字列, `ES:DI` = FCB, `AL` = flags | `+00` drive / `+01..+0B` 11B 大文字 SFN（`*`→`?` 展開）、`AL=00h`（ワイルドなし）/ `01h`（あり） | 無効ドライブ: `AL=FFh` |
| `14h`/`15h`/`21h`/`22h`/`24h`/`27h`/`28h` | FCB 読み書き/シーク | `DS:DX` = FCB | 読込は `AL=01h` (EOF)、書込/SetRec は `AL=00h` | — |

## 3. `UNVERIFIED`

- FCB `11h`/`12h`（DTA への拡張 FCB 展開）および `14h`/`15h`/`21h`/`22h`/`27h`/`28h` の実クラスタデータ転送は、必要アプリが出た際に拡張する。
