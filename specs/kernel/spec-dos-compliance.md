# SPEC-0021: DOS ネイティブ `INT 21h` コンプライアンステストランナー (`DOSCHK.COM`)

- Status: Implemented (Phase 4.10)
- Unit: `kernel/dos-compliance`
- Paired test: `tests/boot/run_doschk_unicorn.py` (ソース: `tests/compliance/doschk.asm`)

## 1. Identity

`m26dos` 上（および任意の MS-DOS 3.30+ / DOSBox-X / FreeDOS(98) 上）で直接動作するテーブル駆動の `INT 21h` 仕様チェックプログラム `DOSCHK.COM`。1 回のブートで多数の正常系・異常系・境界値テストを実行し、結果を画面出力および固定メモリ（`PSP:0200h`）へ記録する。

## 2. Result Layout (`PSP:0200h`)

- `[0x0200]` word: `pass_cnt`
- `[0x0202]` word: `fail_cnt`
- `[0x0204]` word: `total_cnt`
- `[0x0206]` word: `magic` (`0xC0DE` 完了時)
- `[0x0208..]` bytes: 失敗ケース番号（1 バイトずつ、最大 64 件）

## 3. カバー範囲（v1: 30 ケース）

1. **システム / DBCS / コードページ**: `30h`, `3306h`, `3700h`, `6300h`, `6601h`
2. **ドライブ / ディレクトリ / PSP**: `19h`, `0Eh`, `1Bh`, `1Ch`, `36h`, `51h/62h`, `47h`, `39h/3Bh/3Ah`（存在しない `3Ah` のエラー含む）
3. **ファイルハンドル / エラー / クラスタ境界**: `3Dh` 不在 (`AX=02h`), `3Eh/3Fh` 無効ハンドル (`AX=06h`), `3Ch` 作成, `5Bh` 既存衝突 (`AX=50h`), `40h` 0B 書込, `40h` **1025B クラスタ境界跨ぎ書込**, `4202h` END, `4200h` SET `1023`, `3Fh` 境界跨ぎ 2B 読込 (`5Ah, A5h`), `3Fh` 1025B 全量読込, `3Fh` EOF 0B 読込, `56h` リネーム, `41h` 不在削除エラー, `41h` 削除
4. **メモリ / 日付時刻 / IOCTL / DUP / FFLUSH**: `48h (FFFFh)` オーバーフロー防止 (`CF=1, AX=08h, BX>0`), `48h/49h`, `5801h/5800h`, `2Bh` 無効月, `2Dh` 無効時, `4400h` CON デバイスビット, `45h` 正常・無効ハンドル, `68h`
