# 放置ゲームが経年で重くなる問題を、indexと集計のSQL化で直した【StableStart連載8】

（未投稿の下書きです）

カテゴリ: 技術基盤（性能・DB）／推奨タグ: Python, SQLite, SQLAlchemy, 個人開発, ゲーム開発

競馬世界が勝手に進む放置観賞型ゲームを作っています。
放置が本分なので、年数が進むほど馬もレース結果も歴史ログも
増えていきます。あるとき「一覧やランキングの取得が遅い」と
気づいて調べたら、原因は思っていたのと少し違いました。

## 測ってみた

27年進んだセーブ（馬690頭、レース結果35,186件、歴史ログ
11,747件）で主要な取得処理を測ると、年ごとの勝ち馬一覧が
約498ms、馬一覧が約536ms、世界トレンドが約1,509ms。
放置画面は定期的に再取得するので、これは体感に響きます。

## 原因はindex不足だけではなかった

テーブルを確認すると、主キーは各ID、レース結果は
レース・馬・年月週の複合主キーで、外部キーも定義済みでした。
ただし外部キー側（馬の父母・馬主・調教師、結果の年・着順など）
にindexが無く、さらに大きな原因が2つありました。

1. 成績集計のたびに全レース結果をORMオブジェクトとして
   読み込んでPythonで数えていた
2. 馬一覧で馬主・調教師・所属国を1頭ずつ遅延読み込みしていた
   （いわゆるN+1）

## 直したこと

- 検索・集計で使う外部キーと条件にindexを追加。
  既存セーブには起動時に不足分だけ自動で付くようにした
  （データは変更しないので、作り直し不要）
- 成績集計・受胎実績・重賞勝ち数はSQLのGROUP BYで集計
- 血統理論（ニックス・系統活性）は必要なカラムだけ読む
- 馬一覧は父母・馬主・調教師・生産者と所属国を一括取得
  （joinedload）。勝ち馬一覧は表彰台の馬だけ取得
- SQLiteの外部キー制約は既定で無効なので、接続時に
  `PRAGMA foreign_keys=ON` を有効化

結果、年ごとの勝ち馬は約498ms→約11ms、馬一覧は
約536ms→約72ms、世界トレンドは約1,509ms→約138msに。
返すデータが高速化前と一致することも、出力JSONの比較で
確認しました。

<details><summary>集計をSQL化したコードの要点</summary>

```python
graded = case((Race.grade.in_(("G1", "G2", "G3")), 1), else_=0)
q = (db.query(
        RaceResult.horse_id,
        func.count().label("starts"),
        func.sum(case((RaceResult.rank == 1, 1), else_=0)).label("wins"),
        func.coalesce(func.sum(RaceResult.prize), 0.0).label("prize"),
        func.sum(case((RaceResult.rank == 1, graded), else_=0))
        .label("graded_wins"))
     .outerjoin(Race, Race.race_id == RaceResult.race_id)
     .group_by(RaceResult.horse_id))
```

</details>

## 画面の整理も

世界セットアップのボタンが観賞の分類タブに混ざっていたので、
動作制御パネル内のタブ（通常動作制御／世界セットアップ）へ
移しました。「遊ぶための操作」と「眺めるための分類」を
分けた形です。

```mermaid
flowchart LR
  A[動作制御パネル] --> B[通常動作制御タブ]
  A --> C[世界セットアップタブ]
  D[観賞の分類タブ] --> E[観賞]
  D --> F[一覧・ランキング]
  D --> G[レース・勝ち馬]
  D --> H[血統・馬詳細]
  D --> I[交換コード・配合評価]
```

## 遊んでみる

StableStartはGitHubで公開しています。Windows版はReleaseから
`StableStart-windows.zip` をダウンロードして展開し、`StableStart.exe` を
ダブルクリックするだけです。開発版はPython 3.13以上とuvを用意して
`uv sync && uv run uvicorn app.main:app --reload` で起動し、
http://localhost:8000/observe を開きます。詳しい遊び方は
リポジトリの `docs/manual.md` にまとめています。
