# SPEC-0017: キーボード入力（`INT 21h` + `A:\>` 行編集・ヒストリ・補完）

- Status: Implemented (Phase 4.6)
- Unit: `dev/keyboard`
- Paired test: `tests/boot/run_keyboard_unicorn.py`

## 1. Identity

`m26dos` の `INT 21h` キーボード入力 API（`01h`, `06h`, `07h`, `08h`, `0Ah`, `0Bh`, `0Ch`）および `A:\>` シェルの行編集（`BS`）、コマンドヒストリ（`↑`/`↓`）、`Tab` 補完の契約。

## 2. Contracts

| 機能 | 入力 / 操作 | 期待結果 |
|---|---|---|
| `AH=0Bh` | キー未投入 / 投入済み | 空: `AL=00h`、あり: `AL=FFh` |
| `AH=06h DL=FFh` | キー未投入 / 投入済み | 空: `ZF=1, AL=00h`、あり: `ZF=0, AL=char` |
| `AH=07h` / `08h` | 文字キー入力 | エコーなし、`AL=char` |
| `AH=01h` | 文字キー入力 | TVRAM にエコー、`AL=char` |
| `AH=0Ah` | `"AB\x08C\r"`（max=10） | `actual=2`, `buf="AC\r"` |
| `AH=0Ch AL=07h` | 古いキー投入後にフラッシュ | バッファ内旧キー破棄（次キー待ち） |
| シェル `BS` | `"EX\x08CHO kb-ok\r"` | `kb-ok` が画面に出力される |
| シェル `↑` (`3Ah`) | 直前コマンド実行後に `↑` + `\r` | 直前コマンドが再実行される |
| シェル `↓` (`3Dh`) | `↑` 後に `↓` + `\r` | 入力行がクリアされる |

## 3. `UNVERIFIED`

- `←`/`→`/`DEL`/`Home`/`End` の DBCS 文字境界カーソル移動は `COMMAND.COM` 分離時（`SPEC-0007`）に拡張する。
- `Ctrl+C` / `Ctrl+Break` の `INT 23h` 割り込み送出は Phase 5 で実装する。
