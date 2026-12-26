# 参照リポジトリ・関連プロジェクト一覧

`m26dos` の調査・仕様化・ビルド・検証で参照／利用するリポジトリの一覧です。
外部実装の参照は [docs/clean-room-policy.md](./clean-room-policy.md) に従い、`specs/` を境界としたクリーンルーム方式で行います。

## 関連プロジェクト（GitHub）

| プロジェクト | リポジトリ URL | 役割 |
|---|---|---|
| `pc98-clean-bios` | https://github.com/saitamanistan/pc98-clean-bios | 実行ターゲット BIOS（クリーンルーム PC-98 BIOS）。`spec/`, `unicorn-harness/`, `tests/run_tests.py` 等を参照・利用。 |
| `pc98-disk` | https://github.com/saitamanistan/pc98-disk | ディスクイメージ作成・操作ツール（`.img` / `.fdi` / `.hdi` / `.nhd` / `.d88`, `FAT12`/`FAT16`, `mkfd`/`mkhd`/`sys`/`build` TOML レシピ）。 |
| `mc98` | https://github.com/saitamanistan/mc98 | PC-98 向け 2 画面ファイルマネージャー（Open Watcom ビルド）。VZ 連携・実アプリ検証対象としても活用可能。 |
| `fdkernel` (FreeDOS(98)) | https://github.com/lpproj/fdkernel | FreeDOS(98) カーネル（`nec98test_cherry-picked` ブランチ等）。調査・仕様抽出専用。 |
| `FDOS/kernel` (FreeDOS) | https://github.com/FDOS/kernel | FreeDOS カーネル。調査・仕様抽出専用。 |
| `dosbox-x` | https://github.com/joncampbell123/dosbox-x | DOSBox-X（PC-98 モード・DOS/LFN エッジケース確認、クロスチェック候補。リリース: https://github.com/joncampbell123/dosbox-x/releases）。 |

## 上流・外部参考資料

- **NEC PC-9800 MS-DOS 3.3C リファレンス資料（Vol. 1）**: https://archive.org/details/PC9800MSDOS3.3CS3.3CVol.1 （PC-98 固有の MS-DOS 3.3C 仕様確認用）

## 運用メモ

- 各リポジトリのローカルチェックアウト位置は環境変数（例: `PC98_CLEAN_BIOS_DIR`）等で指定し、開発環境の絶対パスはコミットしない。
- `pc98-clean-bios` は Open Watcom V2 を使用してビルドされている。
- VZ エディタ（`VZ.COM` 等）本体は商用/外部配布物のため本リポジトリには含めず、検証環境側（ディスクイメージ生成レシピ等）で組み込む。
