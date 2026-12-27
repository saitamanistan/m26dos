# SPEC-0020: `.COM` / `.EXE` プログラムローダ契約

- Status: Implemented (Phase 4.9)
- Unit: `kernel/exec-loader`
- Paired test: `tests/boot/run_exec_contract_unicorn.py`

## 1. Identity

シェルから起動する `.COM` および MZ `.EXE` のロード・PSP 初期化・プロセス状態リセットの契約。

## 2. Contracts

| 項目 | 契約 |
|---|---|
| `PSP:[0x80]` コマンドライン引数 | シェルの `[arg_ptr]` が空なら `len=0, [0x81]=0Dh`。非空なら先頭に `' '` を 1 文字付加して最大 125 文字コピーし、末尾に `0Dh` を付加（`len = 1 + n`, 合計最大 126）。 |
| DTA リセット | `.COM` / `.EXE` 起動ごとに `dta_seg = PSP_SEG`, `dta_off = 0x0080` に初期化する。 |
| `ftab`（ファイルハンドル表）解放 | プログラム起動前（または終了復帰時）に `ftab` 全 4 スロット（ハンドル `5..8`）を解放し、前プログラムの `CLOSE` 漏れによる枯渇を防ぐ。 |
| `mcb_next_seg` リセット | `.COM` 起動時は `mcb_next_seg = PSP_SEG + 0x1001`（子プロセス MCB ヘッダ 1 段落が親 `.COM` スタック `PSP_SEG:FFFx` と衝突しないよう確保）にリセットする。`.EXE` 起動時はロード終端 `exec_seg` にリセットする。 |
| `exec_seg` 上限チェック | クラスタ読み込みごとに実クラスタ段落数（FDD: `0x40`, HDD: `disk_spc * 32`）を用いて `exec_seg + cluster_paras > mcb_limit_seg` を検知したらロードを中止し `CF=1` を返す（`FAT_SEG` 以降の破壊を防止）。 |
| MZ ロードサイズ検証（Issue #63） | `try_exec_exe` と `INT 21h AH=4Bh` の MZ 起動では、ロード済み段落数 `loaded_paras = exec_seg - load_base` がヘッダ最小サイズ、`e_cparhdr`、`e_cp`/`e_cblp` が要求するイメージ段落数を満たすことを検証する。不足・破損時は再配置やジャンプを行わずエラー（`CF=1`, `AH=4Bh` は `AX=000Bh`）を返す。 |
| `.COM` 拡張子の `MZ` 自動判別 | `.COM` ファイル先頭 2 バイトが `MZ` (`5A4Dh`) または `ZM` (`4D5Ah`) の場合は MZ `.EXE` として再配置・起動する。 |
| `PSP:[0x02]` / `PSP:[0x16]` / MCB | `PSP:[0x02] = mcb_limit_seg`, `PSP:[0x16] = PSP_SEG`, `PSP_SEG-1` に 16B MCB（`'Z'`, owner=`PSP_SEG`, size=`mcb_limit_seg - PSP_SEG`）を設定する。 |

## 3. `UNVERIFIED`

- `PSP:[0x2C]` 環境セグメント（`COMSPEC=...` 等）の割り当ては Phase 5 で対応する。
- `INT 21h AH=4Bh`（`EXEC` API 経由での子プロセス起動・親子 MCB チェーン）は Phase 5 で対応する。
- `e_minalloc` / `e_maxalloc` の厳密なメモリ確保サイズ計算は Phase 5 で拡張する。
