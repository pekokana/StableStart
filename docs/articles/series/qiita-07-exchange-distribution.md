# 馬の交換コードとWindows EXE配布【StableStart連載7】

（未投稿の下書きです）

カテゴリ: 配布・公開／推奨タグ: Python, PyInstaller, GitHubActions, 個人開発, ゲーム開発

他のプレイヤーと馬を交換できるよう、交換コードを作りました。
任意のタイミングでどの馬でも `SSX1.` で始まる文字列を発行でき、
能力・毛色・受胎率特性・血統・成績と出身世界（世界名＋世界ID）が
入っています。チェックサムで改ざんを検出し、二重取り込みも防ぎます。
取り込まれた馬は取り込み先の世界の時間に合わせて、加齢・引退・
繁殖・死亡まで通常のライフサイクルで生きていきます。

## 配布

note読者向けにはダウンロードしてダブルクリックで起動できる形が
理想なので、PyInstallerでWindows EXE化する設定と、タグを打つと
GitHub ActionsがReleaseへzipを添付するワークフローを用意しました。
Go移植は配布物的には魅力的ですが、まずは今の資産をそのまま配れる
形を選びました。Goへの置き換え自体は、EXEで公開して反応を
見てから判断する方針です（単体バイナリの魅力と、約6,900行を
同じ挙動で書き直すコストを比べた検討をリポジトリに残しています）。
公開用リリースの手順（ワークフローの初回配置、GitHub設定の
確認、タグ付け、公開後の確認）は `docs/release-procedure.md`
にクリック単位でまとめました。

## 遊んでみる

StableStartはGitHubで公開しています。Windows版はReleaseから
`StableStart-windows.zip` をダウンロードして展開し、`StableStart.exe` を
ダブルクリックするだけです。開発版はPython 3.13以上とuvを用意して
`uv sync && uv run uvicorn app.main:app --reload` で起動し、
http://localhost:8000/observe を開きます。詳しい遊び方は
リポジトリの `docs/manual.md` にまとめています。

<details><summary>起動コマンド</summary>

```bash
uv sync
uv run uvicorn app.main:app --reload
# http://localhost:8000/observe
```
</details>

## GitHub Pagesで紹介・ダウンロードページ

配布の入口として、紹介ページとダウンロードページを
GitHub Pages 用に `site/` へ用意しました。
公開URLの見込みは https://pekokana.github.io/StableStart/ です。

工夫点は、最新リリースの表示をページ側のJavaScriptが
GitHub Releases APIから取得する形にしたことです。
タグを打ってReleaseが作られれば、ページを再デプロイしなくても
次に開いたときに最新版が表示されます。Release作成をきっかけに
別ワークフローを起動する方式は、`GITHUB_TOKEN` で作られた
Releaseが原則として他のワークフローを起動しないため避けました。

Pagesの公開方法はActionsデプロイを選びました。
`docs/` フォルダ公開だと、未投稿の記事下書きや
マーケティング資料まで公開されてしまうためです。
`site/` だけを公開物として切り分け、mainへのpushで
自動更新される形にしています。
