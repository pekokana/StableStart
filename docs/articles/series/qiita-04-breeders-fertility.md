# 生産者・繁殖シーズン・受胎率の個体差と破産【StableStart連載4】

（未投稿の下書きです）

カテゴリ: 血統・繁殖／推奨タグ: Python, 競馬, シミュレーション, 個人開発

配合を決める登場人物として生産者を追加しました。安定志向、理論派、
直観派、勝負師の性格で配合の選び方が変わります。

## 年の流れに繁殖シーズンを入れる

週次レース×48週の後に年末処理があり、その中に繁殖シーズン
（種付け→受胎判定→出産）を明示イベントとして組み込みました。

```mermaid
flowchart TD
  A[生産者が配合を選択] --> B[種付け]
  B --> C{受胎判定}
  C -->|受胎| D[翌春に出産]
  C -->|不受胎| E[種付け料半額返金]
```

## 受胎率の個体差

種牡馬・繁殖牝馬の両方が受胎率を持ちます。年齢カーブに加えて、
老いても異常に高い常緑型、若くても著しく低い低受胎型などの
個体特性があり、仔へ遺伝します。生産者は種付け料と維持費を払い、
生産馬が勝つと生産者賞（賞金の10%）が入ります。優秀でも支出が
上回れば破産し、新規参入が起きます。そのドラマが眺める楽しさです。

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
