# StableStart 公開用リリース手順（GitHub設定込み）

Windows EXE版を GitHub Releases で配るための手順です。
実際のタグ付け・Release公開は、公開してよいと判断したときに
この手順どおりに行ってください（この文書自体は手順の整備のみで、
公開はまだ行っていません）。

前提:
- リポジトリ: `pekokana/StableStart`（public）
- ワークフローの雛形: `docs/release-windows.yml.template`
- 配布物: `StableStart-windows.zip`（展開して `StableStart.exe` を
  ダブルクリック。セーブはEXEと同じフォルダに作られます）

## 1. 初回だけ: ワークフローファイルを配置する

ワークフローファイルの追加には GitHub トークンの Workflows 権限が
必要なため、自動では配置できていません。初回だけ手作業です。

1. GitHub で `pekokana/StableStart` を開く
2. 上部の **Actions** タブを開く
3. 左側の **New workflow** をクリックする
4. **set up a workflow yourself** をクリックする
5. ファイル名を `release-windows.yml` にする
   （パスは `.github/workflows/release-windows.yml` になります）
6. 編集欄の内容を全部消し、リポジトリの
   `docs/release-windows.yml.template` の中身をそのまま貼る
7. 右上の **Commit changes...** をクリックし、
   **Commit directly to the main branch** のまま
   **Commit changes** を押す

VS Code から配置しても構いません。その場合は
`.github/workflows/` フォルダを作り、雛形を
`release-windows.yml` という名前でコピーして commit/push します。
push が権限エラー（403）になる場合は、ブラウザ側の手順で
配置してください。

## 2. 動作確認（Releaseを作らずにビルドだけ試す）

1. **Actions** タブを開く
2. 左側で **Release (Windows EXE)** を選ぶ
3. **Run workflow** → Branch は `main` のまま **Run workflow**
4. 実行が緑（成功）になったら、その実行を開き、下部の
   **Artifacts** から `StableStart-windows` をダウンロードする
5. zip を展開し、`StableStart.exe` をダブルクリックして
   観賞画面が開くこと、世界が進むことを確認する

手動実行では Release は作られません。公開前の最終確認は
この artifact で行ってください。

## 3. GitHub側の設定確認（公開前チェック）

1. リポジトリの **Settings** → **Actions** → **General** を開く
2. **Workflow permissions** が
   **Read and write permissions** になっているか確認する
   （ワークフロー側でも `permissions: contents: write` を
   宣言していますが、リポジトリ設定が読み取り専用だと
   Release作成に失敗します）
3. **Settings** → **General** の **Features** で
   **Releases** が使える状態か確認する（既定で有効です）
4. リポジトリの説明（About）に、遊び方マニュアル
   `docs/manual.md` への導線があるか確認する
   （README冒頭にも導線があります）

## 4. バージョンタグを打ってReleaseを作る

タグを push すると、WindowsランナーでEXEをビルドし、
`StableStart-windows.zip` を添付した Release が自動で作られます。

VS Code のターミナル（リポジトリ直下）で:

```bash
git pull
git tag v0.2.0
git push origin v0.2.0
```

- バージョン番号は `v0.2.0` のように `v` + セマンティック
  バージョンで付けます。同じタグは再利用しません
  （直したい場合は `v0.2.1` のように新しいタグを打つ）
- push 後、**Actions** タブで **Release (Windows EXE)** の
  実行が成功すること、**Releases** に新しいReleaseができて
  `StableStart-windows.zip` が添付されていることを確認する
- リリースノートは自動生成（generate_release_notes）に
  起動手順の雛形が付きます。公開前に文面を読み、
  必要なら **Edit** で直してください

## 5. 公開後の確認

1. Releaseページから zip をダウンロードして展開し、
   `StableStart.exe` が起動すること、観賞画面
   （http://127.0.0.1:8000/observe）が開くことを確認する
2. READMEの「Windows版（ダウンロードして遊ぶ）」の
   Releasesリンクから辿れることを確認する
3. 記事（Qiita/note）を投稿する場合は、ダウンロード先として
   ReleaseページのURLを貼る

## 6. 失敗したとき

- Actionsが赤くなったら、実行を開いて失敗したステップの
  ログを読む。よくある原因:
  - ワークフロー配置直後の初回実行で権限不足
    → 手順3の Workflow permissions を確認
  - `scripts/build_windows.ps1` の失敗
    → ローカル（Windows）で同スクリプトを実行して再現する
- Releaseだけ作り直したい場合は、Releaseを削除してから
  新しいタグ（例: `v0.2.1`）で再実行する。タグ自体の
  削除・打ち直しは、既にダウンロードした人がいる場合は
  避けてください
