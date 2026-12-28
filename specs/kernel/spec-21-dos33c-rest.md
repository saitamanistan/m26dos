# SPEC-0016: MS-DOS 3.3C 残コア機能バッチ (`39h..3Bh/45h/46h/1Bh/1Ch/2Bh/2Dh/5Bh`)

- Status: Implemented (Phase 4.5 — 13/13 checks + Japanese 0x5C filename test Green)
- Unit: `kernel/int21-dos33c-rest`
- Paired test: `tests/boot/run_dos33c_rest_unicorn.py`

## 1. Identity

PC-9800 MS-DOS 3.3C 基準の残り主要システムコール（ディレクトリ作成/削除/変更、割当情報、日時設定バリデーション、排他新規作成、ハンドル複製最小）を実装する仕様。

## 2. Contracts

| AH | 機能 | 入力 | 成功時 | 失敗時 |
|---|---|---|---|---|
| `1Bh` / `1Ch` | 割当情報取得 | (`1Ch`: `DL`=0:既定, 1:`A:`, 2:`B:`, >=3:無効) | 2HD FDD: `AL=1, CX=1024, DX=1221, DS:BX -> 0xFE`。HDD (`A:`): `AL=disk_spc, CX=512, DX=disk_max_cl-2, DS:BX -> 0xF8` | 無効ドライブ (`DL>=3`): `AL=0FFh` |
| `2Bh` | 日付設定 | `CX`=年, `DH`=月, `DL`=日 | `1980<=CX<=2099 && 1<=DH<=12 && 1<=DL<=31` → `AL=00h` | `AL=FFh` |
| `2Dh` | 時刻設定 | `CH`=時, `CL`=分, `DH`=秒, `DL`=1/100秒 | `CH<24 && CL<60 && DH<60` → `AL=00h` | `AL=FFh` |
| `39h` | `MKDIR` | `DS:DX` = ASCIIZ 名 | クラスタ割当・`.`/`..` 初期化・`attr=0x10` エントリ書込・同期、`CF=0` | `AX=0005h` |
| `3Ah` | `RMDIR` | `DS:DX` = ASCIIZ 名 | `attr=0x10` かつ空ディレクトリ（`.`/`..` のみ）なら `0xE5`・クラスタ解放・同期、`CF=0` | `AX=0003h` / `0005h` |
| `3Bh` | `CHDIR` | `DS:DX` = ASCIIZ パス | `"\\"`, `"/"`, `"."`, `"A:\\"` または存在する dir → `CF=0` | `AX=0003h` |
| `45h` | `DUP` | `BX` = handle | `BX=0..4`: `CF=0, AX=BX`。`BX>=5`（使用中）: 空き `ftab` スロットへ 12B 複製し新ハンドル `AX`（`!= BX`）を返す、`CF=0` | 無効: `AX=0006h` / 空きなし: `AX=0004h`, `CF=1` |
| `46h` | `DUP2` | `BX` = handle, `CX` = target | `BX==CX` なら `CF=0`。`BX>=5 && CX>=5`: `ftab[BX-5]` を `ftab[CX-5]` へ複製。**`CX=1/2` かつ `BX>=5`**: 標準出力/エラー出力を `BX` へリダイレクト（`AH=40h` が `BX` へ書き込む）。`CX=1/2` かつ `BX=CX` ならコンソールへ復帰 | 無効: `AX=0006h, CF=1` |
| `5Bh` | 新規ファイル作成 | `DS:DX` = ASCIIZ 名, `CX` = attr | 既存なし → 作成しハンドル返却 (`CF=0`) | 既存あり → `AX=0050h, CF=1` |

## 3. `UNVERIFIED`

- サブディレクトリ内の相対パス解決、`DUP`/`DUP2` の実リダイレクト（独立ハンドルテーブル参照カウント）、`4B00h`/`4B03h` の `INT 21h` 経由再入実行、`31h`（TSR）、および `INT 22h/23h/24h/28h` フックは次フェーズで拡張する。
