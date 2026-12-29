# 馬の交換コードで、あなたの世界の名馬を渡せます【StableStart】

（未投稿の下書きです）

カテゴリ: 配布・公開／推奨タグ: #StableStart #競馬 #個人開発 #ゲーム開発

世界に名前を付けて、名馬の交換コードを発行できます。受け取った人は自分の世界に取り込んで、その馬の続きの人生を眺められます。Windows版はダウンロードしてダブルクリックで起動できます。

## 遊んでみる

StableStartはGitHubで公開しています。Windows版はReleaseから
`StableStart-windows.zip` をダウンロードして展開し、`StableStart.exe` を
ダブルクリックするだけです。開発版はPython 3.13以上とuvを用意して
`uv sync && uv run uvicorn app.main:app --reload` で起動し、
http://localhost:8000/observe を開きます。詳しい遊び方は
リポジトリの `docs/manual.md` にまとめています。

## 紹介・ダウンロードページ

紹介とダウンロードのページも用意しています。
最新版のダウンロード先がいつも同じURLで済むので、
記事からはこのページへ案内できます。
https://pekokana.github.io/StableStart/
