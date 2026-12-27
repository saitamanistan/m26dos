# カーネル / システムコール一覧 (`specs/kernel/INDEX.md`)

`m26dos` の長期目標は **MS-DOS 6.2 相当** とする。
本一覧では、NEC PC-9800 MS-DOS 3.3C（[docs/references.md](../../docs/references.md)）を基準とした **MS-DOS 3.30 互換システムコール・割り込み** を整理し、実装状況（`Implemented` / `Stub` / `Absent`）を管理する。

> **クリーンルーム規約**: Internet Archive のスキャン資料本体は未直接読取のため、一般的な MS-DOS 3.30/3.3C 公開仕様と FreeDOS(98) / DOSBox-X の観測可能な契約を記載し、PC-98 固有の未確認事項（例: `AH=30h` OEM バイト等）は **`UNVERIFIED`** と明記する。

## 優先度・ステータス凡例

- **P0 (M1 必須)** / **P1 (VZ・MC98)** / **P2 (3.3 互換)** / **M2+ (6.2 目標)**
- **Implemented**: テスト（Green）済み
- **Partial**: 基本動作するが、制約・未対応サブ機能あり（備考に詳細）
- **Stub**: 最小動作・固定値または no-op
- **Absent**: 未実装

---

## 1. 割り込みベクタ

| INT | 役割 | 優先度 | ステータス | 備考 |
|---|---|---|---|---|
| `20h` | プログラム終了 | P0 | **Implemented** | `PSP` 終了 → シェル復帰（`spec-21-core.md`） |
| `21h` | DOS システムコール | P0 | **Implemented** | メインディスパッチャ |
| `22h` | 終了アドレス | P0 | **Implemented** | `int20_handler`（`spec-21-kernel-rest.md`） |
| `23h` | `Ctrl+C` / `Ctrl+Break` ハンドラ | P1 | **Implemented** | 既定 `iret`（`spec-21-kernel-rest.md`） |
| `24h` | 致命的エラーハンドラ | P1 | **Implemented** | 既定 Fail `AL=03h`（`spec-21-kernel-rest.md`） |
| `25h` | 絶対ディスク読み取り | P2 | **Implemented** | `retf` 元フラグ保持（`spec-21-kernel-rest.md`） |
| `26h` | 絶対ディスク書き込み | P2 | **Implemented** | 同上 |
| `27h` | 常駐終了 (TSR) | P1 | **Implemented** | `spec-21-tsr.md` (`run_tsr_unicorn.py`) |
| `28h` | アイドル割り込み | P2 | **Implemented** | `iret`（VZ ファイラ待機） |
| `29h` | 高速コンソール出力 | P1 | **Implemented** | Shift_JIS 漢字 2 セル出力対応 |
| `2Fh` | マルチプレクス割り込み | P1 | **Implemented** | XMS 3.00 (`4300h/4310h`, `spec-2f-xms.md`) |
| `67h` | LIM EMS 4.0 | P1 | **Implemented** | `EMMXXXX0` / `D000h` / 1 MB (`spec-67-ems.md`, `EMS=OFF` 可) |
| `DCh` | PC-98 DOS 制御（キーテーブル） | P1 | **Implemented** | `CL=0Ch/0Dh` 386B (`spec-dc-fnkey.md`) |

---

## 2. `INT 21h` — MS-DOS 3.30 / 3.3C 基準

### 2.1 コンソール・文字入出力

| AH | 機能 | 優先度 | ステータス | 備考 |
|---|---|---|---|---|
| `00h` | プログラム終了 | P0 | **Implemented** | `INT 20h` 相当 |
| `01h` | エコー付き文字入力 | P0 | **Implemented** | |
| `02h` | 1 文字出力 | P0 | **Implemented** | Shift_JIS 漢字対応 |
| `03h` | AUX（RS-232C）1 文字入力 | P2 | Absent | |
| `04h` | AUX（RS-232C）1 文字出力 | P2 | Absent | |
| `05h` | プリンタ出力 | P2 | **Partial** | ポート `42h` bit2 READY 時のみ PC-98 `INT 1Ah AH=30h` 呼出（`spec-21-kernel-rest.md`） |
| `06h` | 直接コンソール入出力 | P0 | **Implemented** | `DL=FFh` 入力 / 他出力 |
| `07h` | 直接文字入力（エコーなし） | P0 | **Implemented** | |
| `08h` | 文字入力（エコーなし） | P0 | **Implemented** | |
| `09h` | `$` 終端文字列出力 | P0 | **Implemented** | Shift_JIS 漢字対応 |
| `0Ah` | バッファ付き行入力 | P0 | **Implemented** | `spec-21-batch-core.md` |
| `0Bh` | 標準入力状態確認 | P0 | **Implemented** | |
| `0Ch` | 入力バッファクリア＋入力 | P1 | **Implemented** | `AL=01h/06h/07h/08h/0Ah` |

### 2.2 ディスク・ドライブ・DTA・FCB

| AH | 機能 | 優先度 | ステータス | 備考 |
|---|---|---|---|---|
| `0Dh` | ディスクバッファフラッシュ | P1 | **Implemented** | |
| `0Eh` | カレントドライブ選択 | P0 | **Implemented** | |
| `19h` | カレントドライブ取得 | P0 | **Implemented** | |
| `1Ah` | DTA 設定 | P0 | **Implemented** | `spec-21-find-dta.md` |
| `1Bh` | カレントドライブ割当情報 | P2 | **Implemented** | 動的 BPB 返却（HDD/2HD、PR #30） |
| `1Ch` | 指定ドライブ割当情報 | P2 | **Implemented** | `DL`=0:既定/1:`A:`/2:`B:`/>=3:`0FFh`（PR #30） |
| `1Fh` | カレントドライブ DPB 取得 | P2 | Absent | `UNVERIFIED`: 内部構造互換範囲 |
| `2Fh` | DTA 取得 | P0 | **Implemented** | |
| `32h` | 指定ドライブ DPB 取得 | P2 | Absent | |
| `36h` | ディスク空き容量取得 | P1 | **Implemented** | FAT1 から動的計算 |
| `53h` | BPB → DPB 変換 | P2 | Absent | |
| `0Fh`〜`17h`, `21h`〜`24h`, `27h`〜`29h` | FCB ファイル操作群 | P2 | Absent | |

### 2.3 割り込みベクタ・日付・時刻・システム情報

| AH/AX | 機能 | 優先度 | ステータス | 備考 |
|---|---|---|---|---|
| `25h` | 割り込みベクタ設定 | P0 | **Implemented** | |
| `2Ah` | 日付取得 | P0 | **Implemented** | PC-98 `INT 1Ch AH=00h` RTC 連携（`spec-21-rtc.md`） |
| `2Bh` | 日付設定 | P2 | **Stub** | 範囲検証 (`AL=00h`/`FFh`) のみ（RTC/時計未更新） |
| `2Ch` | 時刻取得 | P0 | **Implemented** | PC-98 `INT 1Ch AH=00h` RTC 連携（`spec-21-rtc.md`） |
| `2Dh` | 時刻設定 | P2 | **Stub** | 範囲検証 (`AL=00h`/`FFh`) のみ（RTC/時計未更新） |
| `2Eh` | ベリファイフラグ設定 | P2 | **Implemented** | |
| `30h` | DOS バージョン取得 | P0 | **Partial** | `3.30`（PC-98 OEM `BH` 値は `UNVERIFIED`） |
| `33h` | `Ctrl+Break` / True Ver (`00h/01h/06h`) | P1 | **Implemented** | |
| `34h` | InDOS フラグ取得 | P2 | **Partial** | `ES:BX` 返却・DOS 外 `0`（PR #31、再入カウンタ増減は未拡張） |
| `35h` | 割り込みベクタ取得 | P0 | **Implemented** | |
| `3700h` | `SWITCHAR` 取得 | P1 | **Implemented** | `DL='/'` |
| `38h` | 国別情報取得 | P1 | **Stub** | 34B ゼロ埋め + `BX=81`（テーブル各項目は `UNVERIFIED`） |
| `52h` | List of Lists (`SYSVARS`) 取得 | P2 | Absent | 内部構造 |
| `54h` | ベリファイフラグ取得 | P2 | **Implemented** | |
| `59h` | 拡張エラー情報取得 | P1 | **Partial** | `last_err_ax` 返却（`BH=1, BL=1, CH=1` 固定） |
| `5Dh`〜`5Fh`, `64h` | サーバ / ネットワーク / 外部イベント待機 | P2 | Absent | |
| `6300h` | **DBCS リードバイトテーブル** | **P0** | **Implemented** | CP932: `81-9F, E0-FC` |
| `65h` | 拡張国別情報取得 | P2 | Absent | |
| `6601h` | コードページ取得 | P1 | **Implemented** | `932` (CP932) |
| `6602h` | コードページ設定 | P2 | Absent | |
| `67h` | 最大ハンドル数設定 | P2 | Absent | `FTAB_SLOTS=16`（最大ハンドル 20）固定 |

### 2.4 ディレクトリ・ハンドルファイル操作

| AH/AX | 機能 | 優先度 | ステータス | 備考 |
|---|---|---|---|---|
| `39h` | ディレクトリ作成 (`MKDIR`) | P0 | **Implemented** | `.`/`..` 初期化・`attr=10h`・同期 |
| `3Ah` | ディレクトリ削除 (`RMDIR`) | P0 | **Implemented** | `attr=10h` 確認・クラスタ解放・同期 |
| `3Bh` | カレントディレクトリ変更 (`CHDIR`) | P0 | **Implemented** | ルート/既存ディレクトリ検証 |
| `3Ch` | ファイル作成 (`CREAT`) | P0 | **Partial** | サブディレクトリ未解決（ルート扱い）・`flush_dirty_meta` は `CF` 返却対応（PR #29） |
| `3Dh` | ファイルオープン (`OPEN`) | P0 | **Partial** | サブディレクトリ未解決・アクセスモード `AL` 未検証 |
| `3Eh` | ファイルクローズ (`CLOSE`) | P0 | **Implemented** | ハンドル単位ドライブ対応済（PR #4） |
| `3Fh` | ファイル読み取り (`READ`) | P0 | **Implemented** | FAT12/16 クラスタ横断・ハンドル単位ドライブ対応済 |
| `40h` | ファイル書き込み (`WRITE`) | P0 | **Implemented** | `CX=0` 切詰・`flush_dirty_meta` `CF` 伝搬対応済（PR #29） |
| `41h` | ファイル削除 (`UNLINK`) | P0 | **Partial** | ルートのみ（サブディレクトリ未対応） |
| `42h` | ファイルポインタ移動 (`LSEEK`) | P0 | **Implemented** | 動的クラスタサイズ対応済（PR #28） |
| `43h` | ファイル属性取得/設定 (`CHMOD`) | P0 | **Implemented** | `4300h`/`4301h` (`spec-21-attr-tmp.md`, `DOSCHK4`) |
| `44h` | デバイス `IOCTL` | P1 | **Stub** | `4400h` CON/Disk 判定のみ（他サブ機能 no-op `CF=0`） |
| `45h` | ハンドル複製 (`DUP`) | P1 | **Implemented** | `ftab` 12B 実複製・新ハンドル返却（PR #34） |
| `46h` | ハンドル強制複製 (`DUP2`) | P1 | **Partial** | `ftab` 12B 実複製対応（PR #34、標準ハンドル `0..4` リダイレクト未拡張） |
| `47h` | カレントディレクトリ取得 | P0 | **Implemented** | |
| `4Eh` | ファイル検索開始 (`FindFirst`) | P0 | **Implemented** | サブディレクトリ・ドライブプレフィックス対応 |
| `4Fh` | ファイル検索継続 (`FindNext`) | P0 | **Implemented** | |
| `56h` | ファイル名変更 (`RENAME`) | P0 | **Partial** | ルート SFN 置換のみ（サブディレクトリ間移動・ディレクトリ指定非対応） |
| `57h` | ファイル日時取得/設定 | P1 | **Implemented** | `5700h`/`5701h` ディレクトリエントリ `+22/+24` 読み書き（PR #33） |
| `5Ah` | 一時ファイル作成 | P2 | **Partial** | 内部で `5Bh`→`3Ch` を呼ぶためサブディレクトリ未解決を継承 |
| `5Bh` | 新規ファイル作成（排他） | P2 | **Partial** | 既存時 `AX=0050h, CF=1`。サブディレクトリ未解決 |
| `5Ch` | レコードロック | P2 | **Stub** | 単一タスク no-op（範囲検証のみ、`spec-21-kernel-rest.md`） |
| `60h` | パス正規化 (`TRUENAME`) | P1 | **Implemented** | ドライブ/CWD/`.`/`..`/DBCS 保護（PR #32） |
| `68h` | `FFLUSH` | P1 | **Implemented** | ハンドル単位ドライブ対応済（PR #4） |

### 2.5 メモリ管理・プロセス制御

| AH/AX | 機能 | 優先度 | ステータス | 備考 |
|---|---|---|---|---|
| `26h` | 新規 PSP 作成 | P2 | Absent | |
| `31h` | 常駐終了 (`KEEP`) | P1 | **Implemented** | `spec-21-tsr.md` (`run_tsr_unicorn.py`) |
| `48h` | メモリ確保 (MCB) | P0 | **Implemented** | `jc` 16bit 桁あふれ防止済み（`DOSCHK`） |
| `49h` | メモリ解放 (MCB) | P0 | **Stub** | no-op 成功（解放されない） |
| `4Ah` | メモリサイズ変更 (MCB) | P0 | **Implemented** | `jc` 16bit 桁あふれ防止済み（`DOSCHK2`） |
| `4Bh` | プログラム実行 (`EXEC`) | P0 | **Partial** | `AX=4B00h` のみ（`AL=01h`/`03h` 未実装） |
| `4Ch` | 終了コード付き終了 (`EXIT`) | P0 | **Implemented** | |
| `4Dh` | 終了コード取得 | P0 | **Implemented** | |
| `50h` | カレント PSP 設定 | P1 | **Implemented** | |
| `51h` / `62h` | カレント PSP 取得 | P0 | **Implemented** | |
| `55h` | 子 PSP 作成 | P2 | Absent | |
| `58h` | メモリ確保戦略取得/設定 | P1 | **Implemented** | `00h`/`01h` |

---

## 3. M1 必須拡張: VFAT / LFN (`INT 21h AX=71xxh`)

データ層 `src/fs/vfat_lfn.c`・`DIR` LFN 表示・`INT 21h AX=71xxh` 基本ディスパッチ（`spec-21-lfn-api.md`, `spec-21-lfn-write.md`, `DOSCHK3.COM`）実装済み。

| AX | 機能 | 優先度 | ステータス |
|---|---|---|---|
| `7139h` | LFN ディレクトリ作成 | P0 | **Implemented** (SFN 接続) |
| `713Ah` | LFN ディレクトリ削除 | P0 | **Implemented** (SFN 接続) |
| `713Bh` | LFN カレントディレクトリ変更 | P0 | **Implemented** |
| `7141h` | LFN ファイル削除 | P0 | **Implemented** (SFN 接続) |
| `7143h` | LFN 属性取得/設定 | P0 | **Implemented** | `BL=00h/01h` (`spec-21-attr-tmp.md`, `DOSCHK4`) |
| `7147h` | LFN カレントディレクトリ取得 | P0 | **Implemented** |
| `714Eh` | LFN `FindFirst` | P0 | **Implemented** |
| `714Fh` | LFN `FindNext` | P0 | **Implemented** |
| `7156h` | LFN リネーム / 移動 | P0 | **Implemented** (SFN 接続) |
| `7160h` | LFN `Truename` / SFN・LFN 変換 | P0 | **Implemented** (SFN 接続) |
| `716Ch` | LFN 拡張オープン / 作成 | P0 | **Implemented** (`DX=01h/10h/11h/12h`) |
| `71A0h` | ボリューム情報取得 | P0 | **Implemented** |
| `71A1h` | LFN `FindClose` | P0 | **Implemented** |
| `71A6h` | ハンドルからファイル情報取得 | P1 | **Implemented** | `spec-21-lfn-info.md` (`DOSCHK5`) |
| `71A7h` | ファイル時刻変換（DOS ⇔ FILETIME） | P1 | **Stub** | `BL=00h/01h` 最小（`spec-21-lfn-info.md`, `DOSCHK5`） |

---

## 4. 未確認 (`UNVERIFIED`)

- PC-98 実機 MS-DOS 3.3C における `AH=30h` の `BH`（OEM 番号）、`AH=38h` 国別テーブル詳細、および `INT 21h AH=52h`（LoL / SFT / CDS / DPB）へのアプリ依存度は **UNVERIFIED**。
- `PC98-clean-bios` の `INT 1Ah`（RTC）仕様と `AH=2Ah`/`2Ch` の接続は別タスクで検証する。
