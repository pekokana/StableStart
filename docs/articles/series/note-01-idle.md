# 競馬の世界を眺めてニマニマする放置ゲームを作っています【StableStart】

（未投稿の下書きです）

カテゴリ: 遊び方・入口／推奨タグ: #StableStart #競馬 #放置ゲーム #個人開発

起動しておくだけで競馬の歴史が進んでいく、放置観賞型のゲームです。10分で10年が過ぎ、名馬が生まれ、系統が栄えて衰えます。ふとした時に画面を開いて、年表とランキングを眺めるのが楽しみ方です。

## 遊んでみる

StableStartはGitHubで公開しています。Windows版はReleaseから
`StableStart-windows.zip` をダウンロードして展開し、`StableStart.exe` を
ダブルクリックするだけです。開発版はPython 3.13以上とuvを用意して
`uv sync && uv run uvicorn app.main:app --reload` で起動し、
http://localhost:8000/observe を開きます。詳しい遊び方は
リポジトリの `docs/manual.md` にまとめています。
