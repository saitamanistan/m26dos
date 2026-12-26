# 開発方針・フェーズ・TODO

`m26dos` は、自作 PC-98 互換スタック（`pc98-clean-bios` / `pc98-disk` / `mc98`）を統合するクリーンルーム MS-DOS 互換 OS です。
ここでは **M1（ブート〜`COMMAND.COM`、日本語ファイル・VFAT・LFN、VZ エディタ動作）** までの開発方針・フェーズ・TODO を整理します。

## 1. 開発方針

1. **SPEC 駆動 & テスト駆動（SDD / TDD）**
   - 必ず `specs/` に仕様と受け入れ基準を定義してから、`tests/` に失敗するテスト（Red）を書き、`src/` に最小実装（Green）を行う。
2. **クリーンルーム境界**
   - FreeDOS(98)（`fdkernel`）/ FreeDOS / DOSBox-X は挙動・ABI・エッジケースの調査専用とする。
   - `src/` へのコード転記・直訳は行わず、`specs/` のみを根拠に新規実装する（[clean-room-policy.md](./clean-room-policy.md)）。
3. **ホスト側 TDD 先行 + 実環境（`pc98-clean-bios`）E2E**
   - DBCS / UTF-16 変換、FAT12/16、VFAT/LFN などの純粋ロジックは **ホスト側単体テスト** で高速に検証する。
   - ブート・BIOS 呼び出し・コンソール・`COMMAND.COM`・VZ エディタは `pc98-disk` でディスクイメージを生成し、`pc98-clean-bios`（`pc98-cli` / `pc98-gui`）で自動/対話検証する。
4. **自作スタックとの役割分担**
   - `pc98-clean-bios`: BIOS ROM / ITF / Unicorn 実行環境（`pc98-cli`, `pc98-gui`）
   - `pc98-disk`: ディスクイメージ作成・注入・レシピビルド（`.img`, `.fdi`, `.hdi`, `.nhd`, `.d88`）
   - `mc98`: ファイルマネージャー（実アプリ検証 & VZ 連携）
   - `m26dos`: IPL / カーネル / VFAT+LFN / 最小 `COMMAND.COM`

## 2. 開発フェーズ（M1 まで）

```mermaid
flowchart LR
    P0["Phase 0: 基盤・ツール確定"] --> P1["Phase 1: ブート / IPL"]
    P0 --> P2["Phase 2: CP932 & VFAT/LFN"]
    P1 --> P3["Phase 3: カーネル / INT 21h"]
    P2 --> P3
    P3 --> P4["Phase 4: 最小 COMMAND.COM"]
    P4 --> P5["Phase 5: VZ / MC98 検証 (M1 完了)"]
```

### Phase 0: 基盤整備・ツールチェーン確定
- **ゴール**: ビルド・ディスク生成・テスト・`pc98-cli` 起動の一気通貫パイプラインを確認する。
- **主な成果物**:
  - ツールチェーン方針（Open Watcom V2 等）と `Makefile` / ビルドスクリプト骨組み
  - `pc98-disk` を使ったテスト用イメージ作成手順（`tools/`）
  - ホスト側 / `pc98-clean-bios` ユニットテストツール（Unicorn ハーネス `unicorn-harness/bios/bios_harness.py`、`tests/run_tests.py` + `cases.json` 方式）の連携構成
  - 初回 Git コミット

### Phase 1: ブート / IPL & `pc98-clean-bios` 連携（`SPEC-0002`）
- **ゴール**: `pc98-clean-bios` 上でディスクイメージから IPL が起動し、カーネルをメモリにロードして画面に文字を出せる。
- **主な成果物**:
  - `SPEC-0002`（PC-98 ブート規約、メモリマップ、使用 BIOS コール: `INT 18h`, `INT 1Bh`, `INT 1Ch`）
  - 最小 IPL（FAT12/16 ルートディレクトリからカーネルを検索・ロード）
  - `pc98-cli` で起動確認できるスモークテスト

### Phase 2: 日本語（CP932 / DBCS）& FAT12/16 + VFAT/LFN（`SPEC-0004`, `SPEC-0005`）
- **ゴール**: **ホスト側単体テストで** 日本語・VFAT・LFN のコアロジックを固める（Phase 1 と並行可能）。
- **主な成果物**:
  - `SPEC-0004`（DBCS リードバイト、`0x5C` 問題、大文字化、UTF-16LE ⇔ CP932 変換）
  - `SPEC-0005`（BPB / FAT12 / FAT16、LFN エントリ読み書き、SFN 生成とチェックサム、衝突回避 `~1`、`INT 21h AX=71xxh` 仕様）
  - ホスト単体テスト群（日本語ファイル名、`表`/`ソ` など `0x5C` 文字、長いファイル名、チェックサム検証、削除・リネーム・再オープン）

### Phase 3: カーネル基本・メモリ管理・最小 `INT 21h`・デバイス（`SPEC-0003`, `SPEC-0006`）
- **ゴール**: カーネル上でファイル操作・メモリ割り当て・プロセス起動/終了・コンソール入出力が動作する。
- **主な成果物**:
  - `SPEC-0003`（`MCB`, `PSP`, `EXEC 4Bh`, `EXIT 4Ch`, `DTA`, ハンドル管理、最小 `INT 21h` 一覧）
  - `SPEC-0006`（`CON`, `NUL`, テキスト VRAM / キーボード / 漢字出力連携）
  - `INT 21h AX=6300h`（DBCS テーブル）および `AX=71xxh`（LFN API）のカーネル組み込み
  - 最小外部 `.COM` テストプログラムの実行・終了復帰

### Phase 4: 最小 `COMMAND.COM`（`SPEC-0007`）
- **ゴール**: 対話プロンプトから日本語・LFN ファイルを快適に扱い、外部コマンドを実行できる。
- **主な成果物**:
  - `SPEC-0007`（プロンプト、行編集 `←/→/BS/DEL/Home/End`、**コマンドヒストリ `↑/↓`**、**コマンド/ファイル名 Tab 補完（日本語・LFN・スペースの自動クォート）**、環境変数 `PATH`/`COMSPEC`/`EDITOR`、内部コマンド: `DIR`, `CD`, `TYPE`, `ECHO`, `CLS`, `VER`, `EXIT`, `COPY`/`DEL`/`REN`/`MD`/`RD` の最小セット）
  - 外部 `.COM` / `.EXE` 検索・実行（カレント + `PATH`）
  - 日本語・LFN ファイル名での `DIR` / `CD` / `TYPE` 等

### Phase 5: 実アプリ検証（VZ エディタ / MC98）& M1 完了判定
- **ゴール**: デフォルトエディタとして **VZ エディタ** が起動・日本語編集・保存・終了復帰できることを確認する。
- **主な確認項目**:
  - VZ 起動に必要な `INT 21h` / `INT 18h` / `INT 29h` / 割り込みベクタ・メモリ配置の不足洗い出しと `specs/` 反映
  - VZ での日本語テキスト読込・編集・保存・終了後の `COMMAND.COM` 復帰
  - （望ましい）`MC98` 起動と F8 からの VZ 呼び出し確認
  - M1 受け入れ基準チェック（[SPEC-0001](../specs/SPEC-0001-mvp-scope.md)）

### Phase 6 以降（M2+）
- FAT32 サポート
- `CONFIG.SYS` / `AUTOEXEC.BAT` 拡張、バッチ制御構文
- `HIMEM` / `EMM386` / TSR 互換性、さらなる MS-DOS API 互換

## 3. TODO（PC-9800 MS-DOS 3.3C マニュアル Vol. 1 照合済み）

### 完了済み
- [x] 初回 Git コミット・private リポジトリ作成・クリーンルーム/テスト方針整備
- [x] `SPEC-0002`: 2HD FD IPL（<=512B）＋最小カーネル起動（`pc98-clean-bios` Unicorn + 実画面確認済み）
- [x] `SPEC-0004` / `SPEC-0005`: クリーンルーム C `CP932` & `VFAT/LFN` 単体テスト（`-Wall -Wextra -Werror` Green）
- [x] `specs/memory-map.md`: A20 開放・`EXPMMSZ` 確認付き **HMA（634 KB 空き）/ TOP（618 KB 空き）再配置**＋起動時空きメモリ表示
- [x] `SPEC-0003` / `SPEC-0011` / `SPEC-0012` / `SPEC-0013` / `SPEC-0014`:
  - `INT 20h` / `21h` / `29h` / `2Fh`（**XMS 3.00**）
  - 読込/制御系（`00h`〜`0Eh`, `19h`, `1Ah`, `25h`, `2Ah`, `2Ch`, `2Eh`, `2Fh`, `30h`, `33h`, `35h`, `36h`, `3700h`, `38h`, `3Dh`〜`3Fh`, `42h`, `4300h`, `4400h`, `47h`, `48h`〜`4Ah`, `4Ch`〜`4Fh`, `50h`, `51h`, `54h`, `5700h`, `58h`, `59h`, `60h`, `62h`, `6300h`, `6601h`, `68h`）
  - 書込系（`3Ch` CREAT, `40h` WRITE（`CON`+FAT12）, `41h` UNLINK, `56h` RENAME ＋ `INT 1Bh AH=55h` セクタ書込）
  - MZ `.EXE` リロケーションローダ（**`MC98.EXE` 2 画面 UI 起動確認済み**）
  - `CONFIG.SYS`（`XMS=OFF/ON`, `EMS=OFF/ON`, `FILES=`, `BUFFERS=`）＆ `AUTOEXEC.BAT`
  - `A:\>` 対話シェル（LFN `DIR`, `TYPE`, `VER`, `ECHO`, `CLS`, `HELP`, `↑/↓` ヒストリ, `Tab` 補完）
- [x] `SPEC-0006`: Shift_JIS → PC-98 JIS X 0208 2 セル漢字 TVRAM 出力（`表` 検証済み）

### 残 TODO（MS-DOS 3.3C `1.11` 基準）
- [ ] **ディレクトリ階層**: `39h` (`MKDIR`), `3Ah` (`RMDIR`), `3Bh` (`CHDIR`) ＋サブディレクトリ内ファイル操作
- [ ] **ハンドル・プロセス拡張**: `45h`/`46h` (`DUP`/`DUP2`), `4B00h`/`4B03h` (`INT 21h EXEC` / Overlay), `31h` (`KEEP`/TSR — VZ 常駐), `5Ah`/`5Bh`（一時/排他新規作成）
- [ ] **ディスク・システム情報拡張**: `1Bh`/`1Ch`（ドライブ割当情報）, `2Bh`/`2Dh`（日時設定）, `2Ah`/`2Ch` の PC-98 `INT 1Ah` RTC 接続, `4401h`〜`440Fh`（IOCTL 拡張）, `38h`（日本国別テーブル詳細）
- [ ] **割り込みベクタ**: `INT 22h`（終了アドレス）, `23h`（`Ctrl+C`）, `24h`（致命的エラー）, `27h`（TSR）, `28h`（アイドル）
- [ ] **M1 必須 LFN API (`SPEC-0015`)**: `INT 21h AX=71xxh`（`7139h`, `713Ah`, `713Bh`, `7141h`, `7143h`, `7147h`, `714Eh`, `714Fh`, `7156h`, `7160h`, `716Ch`, `71A0h`, `71A1h`）
- [ ] **実アプリ仕上げ**: `VZ.COM`（編集・保存・復帰）と `MC98.EXE`（閲覧・コピー・削除・F8 VZ 連携）の通し確認
- [ ] **後続（3.3C → 6.2）**: FCB 操作群（`0Fh`〜`29h`）、**EMS ドライバ（`INT 67h`）**、`.hdi` HDD ブート、独立 `COMMAND.COM`、`FORMAT`/`SYS`/`CHKDSK`/`MEM`

## 4. リスク・切り分けメモ

- **不具合時の切り分け順**:
  1. `m26dos` 側の仕様違反・実装バグ（単体テスト / `specs/` 確認）
  2. `pc98-disk` のイメージ生成差異（`analyze` で BPB / IPL / ディレクトリ確認）
  3. `pc98-clean-bios` 側の BIOS 未実装・差異（`pc98-clean-bios/spec/`・テスト確認、必要なら別タスクとして切り出し）
- **VZ エディタ対応**: VZ は画面制御・キー処理・割り込みフック・`INT 21h` の細かな挙動に依存するため、Phase 5 の前に必要な API 群を `SPEC-0003` / `SPEC-0006` に先回りして明記する。
- **VFAT / LFN と 8.3 互換**: `pc98-disk` の現状は 8.3 前提のため、LFN 入りテストイメージは `m26dos` 側のテストフィクスチャ生成スクリプトで作成するか、`pc98-disk` 拡張を検討する。

## 5. 要確認の決定事項

1. **M1 のブートメディア**: FDD（2HD 1.25MB）優先で進めるか、HDD（HDI）も最初から対象にするか
2. **`COMMAND.COM` の扱い**: クリーンルーム最小 `COMMAND.COM` 自作を主軸とするか（＋既存 FreeCOM 互換も見るか）
3. **UTF-16LE ⇔ CP932 変換**: 最初から全表を持つか、主要範囲＋ラウンドトリップテストから段階拡張するか
4. **VZ エディタの検証版・環境変数**: 使う VZ のバージョン・配置パス・`EDITOR` 等の規約
