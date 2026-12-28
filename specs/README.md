# 仕様書ツリー (specs)

このディレクトリは `m26dos` の仕様書を管理します。
基本方針は `pc98-clean-bios` と同様にします。

> **基本原則**: 仕様書と対になるテストこそが資産であり、実装はテストを通すための差し替え可能な部品である。
> 作業ループは **Spec → Test（Red）→ Implementation（Green）→ Refactor**。

> **クリーンルーム境界**: 外部実装（FreeDOS98 / FreeDOS / DOSBox-X 等）を参照して仕様化する際は、挙動・インターフェース・制約のみを記述し、外部ソースコードの断片をそのまま転記・言い換えしないでください（[docs/clean-room-policy.md](../docs/clean-room-policy.md) 参照）。

## 全体仕様・一覧

| ID | タイトル | ステータス |
|---|---|---|
| [SPEC-0001](./SPEC-0001-mvp-scope.md) | MVP スコープ・全体アーキテクチャ（ブート〜`COMMAND.COM`、日本語/VFAT/LFN、VZ） | Draft |
| [SPEC-0002](./boot/spec-fd-ipl.md) | ブート / IPL & `pc98-clean-bios` 前提（2HD FD + 最小カーネル） | Implemented (Phase 1) |
| [SPEC-0003](./kernel/spec-21-core.md) | カーネル基本・最小 `INT 21h`・`A:\>` プロンプト（システムコール一覧: [kernel/INDEX.md](./kernel/INDEX.md)） | Implemented (Phase 3) |
| [SPEC-0004](./dbcs/spec-cp932.md) | 日本語（CP932 / DBCS）文字処理 | Implemented (Phase 2) |
| [SPEC-0005](./fs/spec-vfat-lfn.md) | FAT12/16 & VFAT / LFN ファイルシステム | Implemented (Phase 2) |
| `SPEC-0006` | 基本デバイス・コンソール入出力 | Planned |
| `SPEC-0007` | 最小 `COMMAND.COM`（コマンド・ツール一覧: [shell/INDEX.md](./shell/INDEX.md)） | Planned |

今後、個別 API・機能単位の仕様が増えてきたら `pc98-clean-bios` と同様にコンポーネント別サブディレクトリへ分割し、各ディレクトリに `INDEX.md`（Spec / Test ペア一覧と Red/Green 状態）を置く。

```text
specs/
├── SPEC-0001-mvp-scope.md
├── memory-map.md      # （予定）OS 全体のメモリ配置
├── boot/              # （予定）IPL / ブートシーケンス
├── kernel/            # （予定）INT 21h 単位の spec-21-XX.md + INDEX.md
├── dbcs/              # （予定）CP932 / DBCS / UTF-16 変換
├── fs/                # （予定）FAT12/16 / VFAT / LFN
├── dev/               # （予定）CON / NUL / ブロックデバイス
└── shell/             # （予定）COMMAND.COM 仕様
```

## Spec / Test ペア規約（`pc98-clean-bios` 準拠）

### 1. 単位 (Unit)
- 1 つの機能単位（例: 1 つの `(INT, AH/AX)` 値、同じディスパッチ／機構を共有する小さなグループ、1 つの DBCS 規則や LFN 操作）ごとに **Spec シートと Test のペア** を作る。
- 個別 API シートの命名例: `spec-21-4c.md`, `spec-21-714e.md`（対応テストは `tests/` 側に同単位で配置）。

### 2. Spec シート必須項目（技術的事実のみ）
1. **Identity**: その機能・API が何であるか
2. **Reference evidence**: 根拠（FreeDOS98 / FreeDOS / DOSBox-X / `pc98-clean-bios` の観測可能な契約・仕様）
3. **Inputs**: 入力コントラクト（レジスタ、メモリ構造、引数）
4. **Outputs / return convention**: 出力レジスタ、CF などのフラグ、エラーコード規約
5. **Side effects**: メモリ・カーネル内部状態・DTA・ワークエリア・ディスク構造への副作用
6. **Caller expectations**: `COMMAND.COM` / VZ エディタ / `MC98` 等が依存する挙動
7. **Status**: 現在の実装状態（Absent / Stub / Divergent / Implemented など）
8. **`UNVERIFIED`**: 根拠で確定できていない仕様は **推測で埋めず `UNVERIFIED` と明記**する

### 3. `UNVERIFIED` と Red/Green 規約
- **テストは `UNVERIFIED` な事項を assert しない**（プローブで記録して後続調査に使うのは可）。
- テストは仕様契約のみをエンコードし、現在の実装の挙動に合わせて書かない。
- 未実装機能に対する新規テストは **期待どおり Red** になることを確認してから実装する。実装に合わせてテストを緩めるのではなく、仕様を見直す場合は `specs/` を更新して根拠を記録する。
- 実装完了後は **テストを無変更のまま Green** にする。
