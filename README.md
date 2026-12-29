# StableStart


> 世界の作り直し: 観賞画面上部の動作制御パネルにある「世界セットアップ」タブでシード/キーワードと世界名を決めて再作成できます（既存データは消えます）。初回起動時の自動生成世界をそのまま使うこともできます。詳しくはマニュアル第13章。
StableStart は、競馬を題材にした **進化型エコシステムシミュレーター** です。
起動しておくだけで競馬世界の歴史が進んでいく「放置観賞型ゲーム」として遊べます。
ふとした時に眺めて、血統や覇権の移り変わりにニマニマするための道具です。

> ## 📖 まずはこちら：遊び方マニュアル
>
> **[docs/manual.md（放置観賞モード マニュアル）](docs/manual.md)**
>
> 起動・初期化から、観賞の遊び方、シード／キーワードでの世界生成、馬名辞書の拡張、
> 一覧・ランキング・血統の遡上、生産者と破産、繁殖シーズンと受胎率、
> 世界名と馬の交換コードまで、使い方はすべてこちらにまとまっています。

## 公開ページ（紹介・ダウンロード）

紹介とダウンロードのページを GitHub Pages 用に `site/` へ用意しています。
公開URLの見込み: https://pekokana.github.io/StableStart/ （有効化手順は
[docs/release-procedure.md](docs/release-procedure.md) 第7節。最新リリース表示は
Releases API 取得で自動追随します）

## Windows版（ダウンロードして遊ぶ）

Python環境なしで遊べる Windows EXE 版を用意しています（Windows専用）。

1. [GitHub Releases](https://github.com/pekokana/StableStart/releases) から
   `StableStart-windows.zip` をダウンロードして展開する
2. `StableStart.exe` をダブルクリックする
3. ブラウザで観賞画面が開きます（開かない場合は http://127.0.0.1:8000/observe ）

セーブデータは EXE と同じフォルダに作られます。詳しくは
[マニュアル第12章](docs/manual.md)を参照してください。
開発者向けのビルド手順は同章に、公開用リリース手順
（GitHub設定込み）は [docs/release-procedure.md](docs/release-procedure.md)
にあります。

## 必要環境

| 必要なもの | バージョン・備考 |
|---|---|
| Python | 3.13 以上（`.python-version` は 3.13、`pyproject.toml` の `requires-python` は `>=3.13`） |
| [uv](https://docs.astral.sh/uv/) | Python のパッケージ・環境管理ツール。未導入の場合は [uv 公式のインストール手順](https://docs.astral.sh/uv/getting-started/installation/) から入れてください |
| ブラウザ | 観賞画面の表示用（普段使っているもので大丈夫です） |

依存パッケージ（FastAPI など）は `uv sync` で自動的に入ります。手作業でのインストールは不要です。

## 起動手順（新規作成・初期化込み）

```bash
# 1. 古いデータがあれば消す（新規作成のため。初回は無くても大丈夫です）
rm -f stablestart.db idle_state.json

# 2. 依存関係を入れて起動
uv sync
uv run uvicorn app.main:app --reload
```

ポートを変えたい場合は、ランチャーの引数 `--port 9000`、環境変数
`STABLESTART_PORT=9000`、または uvicorn 直接起動なら `--port 9000`
で指定できます（EXEでも引数・環境変数が使えます）。

起動したら、ブラウザで観賞画面を開きます。

**http://localhost:8000/observe**

- **DB の初期化は手作業不要**です。初回起動時に、現在の全テーブル（生産者・配合記録・受胎率カラム含む）の作成と、世界生成（国・馬主・調教師・馬・レース）が自動で走ります。alembic 移行も不要です。
- **2回目以降は前回の続きから再開**します。閉じている間の進行も設定で選べます（詳しくは[マニュアル](docs/manual.md)第2章）。
- **やり直したくなったら**、サーバーを止めて `stablestart.db` と `idle_state.json` を消して再起動するだけです。既存データの移行は行わず、新規作成でやり直すのが前提です。

## 放置観賞型ゲームとしてできること

- **時間が勝手に進む**：既定速度は実時間10分＝ゲーム内10年。10分区切りに加え、5分区切り（5分＝1年／10年／30年）と1分区切り（1分＝1年／5年／10年、爆速1分＝60年）も選べ、起動したら前回の続きが自動で再開します。
- **創設世代から始まる世界**：1年目は現役競走馬だけがいて、親子関係も種牡馬・繁殖牝馬もいません。引退して繁殖入りし、仔が生まれて世代が進む流れを眺められます。レース名も「疾風クラシック（G1）」のようなグレード付き名称で、体系は `app/data/races.json` で編集できます。
- **シード／キーワードで世界生成**：世界地図（海に囲まれた島国型／大陸続き型、地域名はランダム生成）、馬の毛色、馬主・調教師の勝負服まで、同じシードなら誰の環境でも同じ世界になります。
- **馬名辞書の拡張**：`app/data/horse_names/` に JSON を置くだけでテーマパックを追加できます。冠名＋語幹の組み合わせで名前が生成されます。
- **ランキングで眺める**：現役競走馬の成績（勝ち数・獲得賞金）、種牡馬の年次成績、繁殖牝馬の産駒成績、調教師・生産者の成績ランキング。
- **血統はどこまでも遡れる**：5世代表示からさらに何世代でも展開でき、子孫方向もたどれます。インブリード、ニックス、系統活性といった血統理論の要素も入っています。
- **生産者と破産**：安定志向／理論派／直観派／勝負師の生産者が配合を決め、生産者賞で稼ぎ、種付け料や維持費で減り、優秀でも破産・退場することがあります。
- **繁殖シーズンと受胎率**：年の流れの中に種付け→受胎判定→出産が入り、受胎率には年齢カーブと個体差（老いても衰えない常緑型、若くても低い低受胎型など）があります。
- **世界名と馬の交換コード**：自分の世界に名前を付け、どの馬でも交換コードを発行して他の人と共有できます。受け取った馬は出身世界名付きで取り込まれ、取り込み先の時間に合わせて生きていきます。

使い方は **[docs/manual.md](docs/manual.md)** を参照してください。
検討に関する情報は [docs/SUMMARY.md](docs/SUMMARY.md) の目次も参考にしてください。

---

本プロジェクトでは以下を探究します：

* 進化ダイナミクス
* 環境適応
* 競争経済システム
* AIによる育成戦略
* 将来的な Godot への統合

```
StableStart is an evolutionary horse-racing ecosystem simulator.

This project explores:

* Evolutionary dynamics
* Environmental adaptation
* Competitive economic systems
* AI-driven training strategies
* Future integration into a Godot-based game
```


# プロジェクトの目的(Project Vision)

StableStart は、次のような動的な競馬世界を構築することを目指します。

* 血統が環境圧により進化する
* 経済競争が自然淘汰を加速させる
* 戦略が台頭し、やがて崩壊する
* 覇権血統が誕生し、滅びる
* 環境ショックが世界構造を変える

最終目標は、この検証済みシミュレーションコアを Godot エンジンへ統合し、ゲームとして実装することです。


```
StableStart aims to simulate a dynamic horse-racing world where:

* Bloodlines evolve under environmental pressure
* Economic competition drives natural selection
* Strategies rise and collapse
* Dominant dynasties emerge and fall
* Shock events reshape the ecosystem

The long-term goal is to integrate this validated simulation core into a Godot game engine environment.

```

---

# 現在のフェーズ(Current Phase)

現在は「世界検証フェーズ」として、以下を実装・検証しています。

* 10エージェント競争経済モデル
* 1000世代の長期安定性検証
* 距離トレンドの周期変動＋ショックイベント
* 怪物的突然変異イベント
* 総賞金固定の分配経済
* 破産による市場退場

この段階では、ゲーム実装ではなく、
**長期的に崩壊しない人工進化世界の構築** を目的としています。

```
We are currently implementing:

* 10-agent competitive economic model
* 1000-generation stability testing
* Environmental distance cycles + shock events
* Monster mutation events
* Fixed total prize distribution
* Bankruptcy and market exit

This phase focuses on validating long-term ecosystem stability before engine integration.
```

# シミュレーション設計(Simulation Design)

## 進化モデル(Evolution Model)

* 遺伝子：Speed / Stamina
* 通常突然変異＋低確率の怪物変異
* 戦略別繁殖選択

```
* Speed / Stamina genes
* Mutation + rare monster events
* Strategy-based breeding
```


## 経済モデル(Economy Model)

* 総賞金固定の分配制
* 能力に比例する維持費
* 破産退場
* 資本の集中と淘汰

```
* Fixed total prize pool
* Maintenance costs per horse
* Bankruptcy elimination
* Competitive capital accumulation
```

## 環境モデル(Environment)

* 距離トレンドの周期変動
* ランダムショックイベント

```
* Cyclic distance trend
* Random shock events
```

# 今後のロードマップ(Roadmap)

* [ ] 1000世代安定性の統計検証
* [ ] 血統クラスタ分析
* [ ] ニューラルネット調教師の導入
* [ ] 多地域世界シミュレーション
* [ ] Godot への統合

```
* [ ] 1000 generation stability validation
* [ ] Bloodline cluster analysis
* [ ] Neural network trainer agents
* [ ] Multi-region world simulation
* [ ] Godot engine integration
```

# 今後の展望(Future Direction)

StableStart は単なるゲーム試作ではありません。

**シンプルなルールからドラマを生み出す人工進化実験場** です。

進化・経済・環境が相互作用することで、
予測不能な物語が自然発生する世界の構築を目指します。

```
StableStart is not just a game prototype.

It is an experimental artificial evolution laboratory designed to create emergent drama from simple rules.
```

---
