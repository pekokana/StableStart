# 世界観・勢力、国を越える繁殖とセリ、表彰馬【StableStart連載6】

（未投稿の下書きです）

進行中の年代がどういう世界観か、どの国が強いかを見られるように
しました。国はスピード寄り、スタミナ寄り、バランス型の3つで、
勢力割合、馬主思想の分布、調教師技量、注目の系統、新しい系統の
発生と衰退を年末トレンドとして年表にも流します。

## 国を越える馬

繁殖では他国の種牡馬との配合（国越え配合）が起き、遠征費が
かかります。年末のセリでは別国の馬主が落札して馬が国を越えて
移籍します。馬の所属国は馬主の国で決まるので、一覧・ランキングに
即座に反映されます。調教師のgodが多すぎた問題も、生成分布を
bad 20% / normal 72% / god 8% に見直しました。

## 表彰馬（殿堂）

年度末に、現役G1 5勝以上、種牡馬として直子のG1勝20勝以上、
繁殖牝馬として直子のG1勝7勝以上を基準に、国ごとの表彰馬を
記録します。レース結果は1・2・3位まで国・距離・グレード付きで
表示し、レースごとの歴代勝ち馬も年順に見られます。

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
