# 馬の交換コードとWindows EXE配布【StableStart連載7】

（未投稿の下書きです）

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
形を選びました。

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
