# 血統表を眺めるのが好きな人へ【StableStart】

（未投稿の下書きです）

カテゴリ: 血統・繁殖／推奨タグ: #StableStart #競馬 #血統 #個人開発

血統はどこまでも遡れます。ダビスタ風の血統表で、系統やインブリードのクロスが見えます。生産者が配合を決め、受胎率の個体差や破産のドラマも起きます。

## 遊んでみる

StableStartはGitHubで公開しています。Windows版はReleaseから
`StableStart-windows.zip` をダウンロードして展開し、`StableStart.exe` を
ダブルクリックするだけです。開発版はPython 3.13以上とuvを用意して
`uv sync && uv run uvicorn app.main:app --reload` で起動し、
http://localhost:8000/observe を開きます。詳しい遊び方は
リポジトリの `docs/manual.md` にまとめています。
