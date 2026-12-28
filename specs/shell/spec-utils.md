# SPEC-0034: 外部ユーティリティ（`MEM.COM` / `CHKDSK.COM` / `SYS.COM` / `FORMAT.COM`）

- Status: Implemented (Stage 1)
- Unit: `shell/utils`
- Paired test: `tests/boot/run_utils_unicorn.py`

## 1. Identity

`src/utils/` に配置する独立 `.COM` ユーティリティ群（`org 0x0100`）。`tools/build_boot.py` / `tools/build_hdd.py` でビルドし、イメージルートへ配置する。

## 2. Commands

| コマンド | 使用 API | 動作 |
|---|---|---|
| `MEM.COM` | `INT 21h 48h`, `INT 2Fh 4300h/4310h` + XMS `08h`, `INT 67h 42h` | コンベンショナル / XMS / EMS の空き容量（KB）を表示 |
| `CHKDSK.COM` | `INT 21h 19h`, `36h`, `1Ah`, `4Eh`/`4Fh` | カレントドライブの総容量・空き容量（KB）とファイル数を表示 |
| `SYS.COM <drv:>` | `INT 21h 3Dh/3Fh/3Ch/40h/3Eh` | 引数なし時は `Usage: SYS <drive:>`。対象ドライブへ `KERNEL.SYS` / `COMMAND.COM` をコピー |
| `FORMAT.COM <drv:>` | `INT 21h 19h`, PC-98 `INT 1Bh` | 引数なし時は `Usage: FORMAT <drive:>`。カレントドライブ指定時は `Cannot format current drive` で保護 |

## 3. `UNVERIFIED`

- `SYS.COM` によるターゲットドライブ LBA 0 ブートセクタ（IPL）書き込みは Stage 2。
- `FORMAT.COM` の物理トラックフォーマット（`INT 1Bh AH=0Dh`）および全セクタ不良チェックは Stage 2。
- `CHKDSK.COM` の FAT クロスリンク検査・孤立クラスタ修復は Stage 2。
