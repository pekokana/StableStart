# StableStart 公開ページ（GitHub Pages）

この `site/` フォルダが GitHub Pages の公開ページです。

- `index.html` … 紹介ページ（コンセプト・機能・最新リリース・記事導線）
- `download.html` … リリース取得ページ（最新版・過去リリース・起動方法）
- `assets/style.css` / `assets/releases.js` … 見た目とリリース表示

## リリースに合わせた更新の仕組み

最新リリースの表示は、ページを開いたときにブラウザが
GitHub Releases API
（`https://api.github.com/repos/pekokana/StableStart/releases`）
を取得して描画します。タグpushで新しいReleaseが作られれば、
ページを再デプロイしなくても、次に開いたときに最新版が表示されます。
APIが使えない場合（レート制限等）は、HTML内の静的な
GitHub Releasesリンクが導線になります。

ページ自体の更新（紹介文など）は、`site/` を変更して main へ
push すると、Pages用ワークフロー（`.github/workflows/pages.yml`、
雛形は `docs/pages.yml.template`）が自動でデプロイします。

## なぜ docs/ 公開や gh-pages ブランチではないのか

- `docs/` フォルダ公開: `docs/` には未投稿の記事下書きや
  マーケティング資料も入っているため、そのまま公開すると
  出したくないものまで公開されてしまいます。
- gh-pages ブランチ: 公開物だけを別ブランチで管理できますが、
  更新のたびに手作業の同期が要ります。
- Actions デプロイ（採用）: `site/` だけを公開物として切り分け、
  main への push で自動更新できます。

公開URLの見込み: https://pekokana.github.io/StableStart/
有効化手順は `docs/release-procedure.md` の Pages 節を参照してください。
