"""Trainer / owner generation reusing existing trait vocabularies:
owner ideology trend/anti/spin, trainer skill bad/normal/god,
personality A(safe)/B(attacking)/C(random)/D.
Silks (勝負服) are generated as SVG icons.
"""
import random
from dataclasses import dataclass

SURNAMES = ["佐藤","鈴木","高橋","田中","渡辺","山本","中村","小林","加藤","吉田","山田","佐々木"]
GIVEN = ["健","翔","葵","凛","大輔","美咲","拓也","結衣","直樹","彩","和也","千尋"]
SILK_COLORS = ["#c0392b","#2471a3","#229954","#b7950b","#7d3c98","#ca6f1e","#117a65","#922b21"]
SILK_PATTERNS = ["plain","stripe","diamond","circle","cross","sash"]

@dataclass
class Person:
    name: str
    role: str
    trait: str
    silk_color: str
    silk_pattern: str
    prefix: str = ""   # owner house prefix (冠名)

def _silk(rng):
    return rng.choice(SILK_COLORS), rng.choice(SILK_PATTERNS)

# 調教師の技量分布。god は「神調教師」として稀であるべきで、
# 等確率（約33%）では多すぎたため重み付けする。
TRAINER_SKILL_WEIGHTS = {"bad": 0.20, "normal": 0.72, "god": 0.08}

def generate_trainer(rng):
    c, p = _silk(rng)
    skill = rng.choices(list(TRAINER_SKILL_WEIGHTS),
                        weights=list(TRAINER_SKILL_WEIGHTS.values()))[0]
    return Person(f"{rng.choice(SURNAMES)}{rng.choice(GIVEN)}", "trainer",
                  f"{skill}/{rng.choice('ABCD')}", c, p)

def generate_owner(rng, prefixes):
    c, p = _silk(rng)
    return Person(f"{rng.choice(SURNAMES)}{rng.choice(GIVEN)}", "owner",
                  rng.choice(["trend","anti","spin"]), c, p,
                  prefix=rng.choice(prefixes) if prefixes else "")

def silks_svg(person: Person, size=48) -> str:
    c = person.silk_color
    pat = {
        "plain": "",
        "stripe": '<rect x="20" y="8" width="8" height="32" fill="#ffffff" opacity="0.85"/>',
        "diamond": '<path d="M24 12 L34 24 L24 36 L14 24 Z" fill="#ffffff" opacity="0.85"/>',
        "circle": '<circle cx="24" cy="24" r="8" fill="#ffffff" opacity="0.85"/>',
        "cross": '<path d="M21 8 h6 v10 h10 v6 H27 v10 h-6 V24 H11 v-6 h10 Z" fill="#ffffff" opacity="0.85"/>',
        "sash": '<path d="M10 34 L34 10 L38 14 L14 38 Z" fill="#ffffff" opacity="0.85"/>',
    }[person.silk_pattern]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
            f'viewBox="0 0 48 48"><path d="M16 8 L8 16 L14 22 L14 40 L34 40 L34 22 L40 16 L32 8 '
            f'Q24 14 16 8 Z" fill="{c}"/>{pat}</svg>')
