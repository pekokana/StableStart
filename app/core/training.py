"""調教による能力成長（確率的・個体差あり）。

旧仕様は全馬が同じ理論上限98へ決定的に漸近していたため、
長く回すと全馬のステータスが揃って代わり映えしなかった。

新仕様:
- 馬ごとに素質（到達上限 ceiling_speed / ceiling_stamina）と
  成長タイプ（早熟 early / 普通 normal / 晩成 late）を持つ。
  到達上限は個体ごとに違い、理論上限98に届く馬は稀。
- 毎週の調教で能力が上がるかどうか・どれだけ上がるかは確率で決まる。
  調教師の技量（bad/normal/god）と性格（A安全派/B攻め/Cランダム/D）
  で、上がる確率・振れ幅・故障リスクが変わる。
- 攻めの調教（B）は伸びやすい代わりに疲労・健康悪化・故障の
  リスクが高い。安全派（A）は伸びが穏やかだが壊れにくい。
  ランダム（C）は振れ幅が大きく、たまに大きく伸び、たまに後退する。
- 成長タイプで年齢カーブが変わる。早熟は若いうちに伸びて早く頭打ち、
  晩成は遅れて伸び続ける。
"""
import random
from dataclasses import dataclass

ABILITY_CAP = 0.98  # 理論上限。実際に届く馬は稀

GROWTH_KINDS = {
    "early": {"label": "早熟", "peak_age": 3.5, "weights": 0.25},
    "normal": {"label": "普通", "peak_age": 4.5, "weights": 0.50},
    "late": {"label": "晩成", "peak_age": 6.0, "weights": 0.25},
}

# 調教師の技量: 上がる確率と伸び幅の倍率
SKILL_FACTOR = {"bad": 0.65, "normal": 1.0, "god": 1.45}

# 調教師の性格: 確率・振れ幅・疲労・故障リスク
PERSONALITY = {
    # A 安全派: 穏やかに伸ばし、壊さない
    "A": {"prob": 0.85, "gain": 0.8, "variance": 0.5,
          "fatigue": 0.035, "health": -0.0005, "injury": 0.0002,
          "label": "安全派"},
    # B 攻め: よく伸びるが疲労と故障リスクが高い
    "B": {"prob": 1.25, "gain": 1.35, "variance": 1.0,
          "fatigue": 0.075, "health": -0.004, "injury": 0.0025,
          "label": "攻め"},
    # C ランダム: 振れ幅が大きく、後退することもある
    "C": {"prob": 1.0, "gain": 1.0, "variance": 2.2,
          "fatigue": 0.055, "health": -0.002, "injury": 0.0012,
          "label": "ランダム"},
    # D その他: 標準的
    "D": {"prob": 1.0, "gain": 1.0, "variance": 0.8,
          "fatigue": 0.05, "health": -0.002, "injury": 0.0008,
          "label": "標準"},
}


@dataclass
class GrowthTrait:
    kind: str
    ceiling_speed: float
    ceiling_stamina: float
    growth_rate: float  # 素質としての伸びやすさ（個体差）

    @property
    def label(self):
        return GROWTH_KINDS[self.kind]["label"]


def _ceiling(rng, current=None, parent_ceiling=None):
    """個体ごとの到達上限。98に届くのは稀な分布にする。"""
    if parent_ceiling is not None:
        v = rng.gauss(parent_ceiling, 0.055)
    else:
        v = rng.gauss(0.72, 0.095)
    v = max(0.42, min(ABILITY_CAP, v))
    if current is not None and v < current + 0.01:
        # 現在値より下の上限にはしない（少しだけ伸びしろを残す）
        v = min(ABILITY_CAP, current + rng.uniform(0.01, 0.07))
    return round(v, 4)


def generate_growth(rng, speed=None, stamina=None,
                    sire=None, dam=None, broodmare_sire=None):
    """成長特性を生成する。父母がいれば上限とタイプを部分的に継承。

    母の父（母父）の影響も加味する: 到達上限は父40%・母40%・
    母父20%の重みで混ざり、成長タイプも母父から引くことがある。
    現実でも母父は能力・適性に影響すると言われる部分の反映。
    """
    parents = [p for p in (sire, dam) if p is not None]
    weighted = [(p, 0.4) for p in parents]
    if broodmare_sire is not None:
        weighted.append((broodmare_sire, 0.2))
    if weighted and rng.random() < 0.55:
        kind = rng.choices([p.kind for p, _ in weighted],
                           weights=[w for _, w in weighted])[0]
    else:
        kinds = list(GROWTH_KINDS)
        kind = rng.choices(
            kinds, weights=[GROWTH_KINDS[k]["weights"] for k in kinds])[0]
    def _weighted(attr):
        if not weighted:
            return None
        total_w = sum(w for _, w in weighted)
        return sum(getattr(p, attr) * w for p, w in weighted) / total_w
    parent_speed = _weighted("ceiling_speed")
    parent_stamina = _weighted("ceiling_stamina")
    return GrowthTrait(
        kind=kind,
        ceiling_speed=_ceiling(rng, speed, parent_speed),
        ceiling_stamina=_ceiling(rng, stamina, parent_stamina),
        growth_rate=round(max(0.45, min(1.8, rng.gauss(1.0, 0.28))), 4),
    )


def trait_of(horse, rng=None):
    """DB行から成長特性を取り出す。未設定なら生成して埋める。"""
    if getattr(horse, "growth_kind", None):
        return GrowthTrait(
            kind=horse.growth_kind,
            ceiling_speed=horse.ceiling_speed or ABILITY_CAP,
            ceiling_stamina=horse.ceiling_stamina or ABILITY_CAP,
            growth_rate=horse.growth_rate or 1.0)
    rng = rng or random
    trait = generate_growth(rng, horse.speed, horse.stamina)
    apply_trait(horse, trait)
    return trait


def apply_trait(horse, trait):
    horse.growth_kind = trait.kind
    horse.ceiling_speed = trait.ceiling_speed
    horse.ceiling_stamina = trait.ceiling_stamina
    horse.growth_rate = trait.growth_rate


def age_factor(kind, age):
    """成長タイプごとの年齢カーブ（ピークで1.0、離れるほど低下）。"""
    peak = GROWTH_KINDS.get(kind, GROWTH_KINDS["normal"])["peak_age"]
    if age <= peak:
        # 若いうちは伸びしろが大きい（2歳で約0.75〜1.0）
        return max(0.55, 1.0 - 0.16 * (peak - age))
    # ピーク後は徐々に伸びなくなる
    return max(0.04, 1.0 - 0.28 * (age - peak))


def _train_ability(rng, current, ceiling, trait, age, skill, pers):
    """1能力分の週次調教。上がるかどうかも含め確率で決まる。"""
    headroom = ceiling - current
    if headroom <= 0:
        return current
    prob = 0.42 * SKILL_FACTOR.get(skill, 1.0) * pers["prob"]
    prob *= trait.growth_rate * age_factor(trait.kind, age)
    prob = max(0.01, min(0.92, prob))
    if rng.random() >= prob:
        # 上がらない週。ランダム性格では稀に少し後退する
        if pers["variance"] > 1.5 and rng.random() < 0.06:
            return max(0.2, current - rng.uniform(0.0005, 0.0025))
        return current
    # 伸び幅: 上限までの距離に比例しつつ、振れ幅を持つ
    base = 0.011 * pers["gain"] * SKILL_FACTOR.get(skill, 1.0)
    swing = rng.gauss(1.0, 0.45 * pers["variance"])
    gain = headroom * base * max(0.05, swing)
    return min(ceiling, current + gain)


def train_horse(rng, horse, trainer, age):
    """1頭分の週次調教を適用する。

    戻り値: 故障したかどうか（Trueなら健康が大きく下がる）。
    """
    trait = trait_of(horse, rng)
    skill = getattr(trainer, "skill", None) or "normal"
    pers = PERSONALITY.get(getattr(trainer, "personality", None) or "D",
                           PERSONALITY["D"])
    horse.speed = _train_ability(rng, horse.speed or 0.5,
                                 trait.ceiling_speed, trait, age,
                                 skill, pers)
    horse.stamina = _train_ability(rng, horse.stamina or 0.5,
                                   trait.ceiling_stamina, trait, age,
                                   skill, pers)
    horse.fatigue = min(1.0, (horse.fatigue or 0) + pers["fatigue"])
    horse.health = max(0.0, min(1.0, (horse.health or 1.0) + pers["health"]))
    # 攻めの調教の代償: 稀に故障して健康が大きく下がる
    injured = rng.random() < pers["injury"] * (1.0 + (horse.fatigue or 0))
    if injured:
        horse.health = max(0.0, horse.health - rng.uniform(0.15, 0.4))
        horse.fatigue = min(1.0, horse.fatigue + 0.2)
    return injured


def growth_view(horse, trainer=None, age=None):
    """馬詳細向けの表示情報。素質の完全開示ではなく傾向だけ出す。"""
    if not getattr(horse, "growth_kind", None):
        return None
    trait = GrowthTrait(horse.growth_kind, horse.ceiling_speed or 0,
                        horse.ceiling_stamina or 0, horse.growth_rate or 1.0)
    # 到達上限そのものは伏せ、残りの伸びしろの傾向だけ示す
    room = max(trait.ceiling_speed - (horse.speed or 0),
               trait.ceiling_stamina - (horse.stamina or 0))
    if room > 0.14:
        room_label = "まだ大きく伸びそう"
    elif room > 0.06:
        room_label = "もう少し伸びそう"
    elif room > 0.02:
        room_label = "伸びは落ち着いてきた"
    else:
        room_label = "ほぼ仕上がっている"
    view = {"kind": trait.kind, "label": trait.label,
            "room_label": room_label}
    if trainer is not None:
        pers = PERSONALITY.get(getattr(trainer, "personality", None) or "D",
                               PERSONALITY["D"])
        view["trainer_personality"] = pers["label"]
        view["trainer_skill"] = getattr(trainer, "skill", None)
        # 相性: 晩成×安全派はじっくり、早熟×攻めは一気に、等
        combo = (trait.kind, getattr(trainer, "personality", None))
        notes = {
            ("late", "A"): "晩成をじっくり育てる組み合わせ",
            ("late", "B"): "晩成に攻めの調教。化けるか壊れるか",
            ("early", "B"): "早熟を一気に仕上げる組み合わせ",
            ("early", "A"): "早熟を大事に使う組み合わせ",
        }
        view["compatibility"] = notes.get(combo, "標準的な組み合わせ")
    return view
