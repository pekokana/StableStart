# 国ごとの勢力と、国を越える馬の移籍【StableStart】

（未投稿の下書きです）

スピード寄りの国、スタミナ寄りの国、バランス型の国。勢力は年ごとに移り変わり、セリで馬が国を越えて移籍し、他国の種牡馬との配合も起きます。G1を勝ち重ねた馬は国ごとの表彰馬として殿堂入りします。

## 遊んでみる

StableStartはGitHubで公開しています。Windows版はReleaseから
`StableStart-windows.zip` をダウンロードして展開し、`StableStart.exe` を
ダブルクリックするだけです。開発版はPython 3.13以上とuvを用意して
`uv sync && uv run uvicorn app.main:app --reload` で起動し、
http://localhost:8000/observe を開きます。詳しい遊び方は
リポジトリの `docs/manual.md` にまとめています。
