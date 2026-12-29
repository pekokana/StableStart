# シードから世界地図・毛色・勝負服・馬名を生成する【StableStart連載2】

（未投稿の下書きです）

カテゴリ: 世界生成／推奨タグ: Python, 手続き型生成, 個人開発, ゲーム開発

キーワードやシード値を入れると、同じシードでは誰の環境でも同じ世界が
生まれます。共有できるのがシード生成の良さです。

## 生成しているもの

- 世界地図: 地形生成で島国型と大陸続き型のどちらかになり、地域名は
  ランダムな音節の組み合わせで付けます
- 馬の毛色: 遺伝子座（黒色素、鹿毛/青毛、芦毛、淡色化）の組み合わせで
  決め、SVGアイコンに塗り分けます。画像を用意しなくても全頭分作れます
- 調教師・馬主: 名前、思想・性格、勝負服の色と模様をSVGで生成します
- 馬名: 冠名＋語幹の組み合わせで、辞書JSONを置くだけでテーマパックを
  追加できます。冠名は血統に残るので歴史感が出ます

決定的な乱数（シードから導出）を使うことで、再現性と共有可能性を
両立させています。`hash()` はプロセスごとに変わるので使いませんでした。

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
