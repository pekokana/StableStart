# 創設世代から始まる世界と、調教成長の確率化【StableStart連載5】

（未投稿の下書きです）

初期世界を見直しました。1年目に親子がいたり、能力100の馬がいたり
したからです。今はシード生成の現役競走馬だけがいる創設世代から
始まり、引退して繁殖入りし、仔が生まれて世代が進みます。
ゲーム内暦は1000年開始で、生年がマイナスになる問題も直しました。

## 調教成長は確率と個体差

調教で能力が無制限に上がる問題を上限で抑えたら、全馬が同じ
ステータスに収束しそうになりました。そこで馬ごとに到達上限と
成長タイプ（早熟/普通/晩成）を持たせ、上がるかどうか・どれだけ
上がるかを確率化しました。調教師の技量と性格で確率と振れ幅が
変わり、攻めの調教には故障リスクがあります。30年回しても
能力分布のばらつきが保たれることを検証しています。

レース体系はJSONに外部化し、グレード・距離・開催時期・賞金を
設定できるようにしました。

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
