"""Coat colour genetics + SVG icon.

Simplified loci: Extension (E/e: black pigment), Agouti (A/a: bay vs
black), Grey (G/g: dominant, greys out), Cream (Cr: dilutes).
Genotype is inherited allele-by-allele from sire/dam.
"""
import random
from dataclasses import dataclass, field

COATS = {
    "black":  ("青毛", "#2b2320", "#171310"),
    "bay":    ("鹿毛", "#7a4a28", "#2b1c10"),
    "chestnut": ("栗毛", "#a05a2c", "#7a3f1c"),
    "grey":   ("芦毛", "#c9c9c9", "#8a8a8a"),
    "palomino": ("月毛", "#d9b36c", "#f2e3bb"),
    "buckskin": ("河原毛", "#c2a15c", "#2b1c10"),
}

@dataclass
class CoatGenotype:
    extension: tuple = ("E", "e")
    agouti: tuple = ("A", "a")
    grey: tuple = ("g", "g")
    cream: tuple = ("n", "n")

    @classmethod
    def random(cls, rng):
        pick = lambda a, b, p: (a if rng.random() < p else b,
                                 a if rng.random() < p else b)
        return cls(pick("E","e",0.7), pick("A","a",0.6),
                   pick("G","g",0.08), pick("Cr","n",0.06))

    def inherit(self, other, rng):
        mix = lambda x, y: (rng.choice(x), rng.choice(y))
        return CoatGenotype(mix(self.extension, other.extension),
                            mix(self.agouti, other.agouti),
                            mix(self.grey, other.grey),
                            mix(self.cream, other.cream))

    @property
    def phenotype(self):
        if "G" in self.grey:
            return "grey"
        if "E" not in self.extension:
            return "palomino" if "Cr" in self.cream else "chestnut"
        if "A" in self.agouti:
            return "buckskin" if "Cr" in self.cream else "bay"
        return "black"

    @property
    def label(self):
        return COATS[self.phenotype][0]

def coat_svg(genotype: CoatGenotype, size=64, blaze=False) -> str:
    """全身が収まる馬アイコン（顔・耳・目・鼻先まで描く）。

    全座標は viewBox 0 0 64 64 の内側（x: 4〜61, y: 4〜61）に
    余白を持って収める。旧版は首で終わり顔が無かった。
    """
    _, body, mane = COATS[genotype.phenotype]
    blaze_path = ('<path class="blaze" d="M52 12 L58 20 L55 24 L50 17 Z" '
                  'fill="#f5f0e6"/>') if blaze else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" '
        f'height="{size}" viewBox="0 0 64 64" role="img" '
        f'aria-label="{genotype.label}">'
        # 尾
        f'<path d="M13 30 Q5 36 7 50 L11 50 Q11 40 16 35 Z" fill="{mane}"/>'
        # 脚（前後）
        f'<rect x="17" y="44" width="4" height="16" rx="2" fill="{body}"/>'
        f'<rect x="38" y="44" width="4" height="16" rx="2" fill="{body}"/>'
        # 胴
        f'<ellipse cx="29" cy="38" rx="18" ry="10" fill="{body}"/>'
        # 首
        f'<path d="M40 34 L49 15 L55 18 L47 36 Z" fill="{body}"/>'
        # たてがみ（首の後ろ側）
        f'<path d="M41 33 L49 14 L52 16 L45 34 Z" fill="{mane}"/>'
        # 頭・顔（額から鼻先まで）
        f'<path class="face" d="M49 15 L54 11 L61 19 L59 24 L53 23 '
        f'L49 20 Z" fill="{body}"/>'
        # 耳
        f'<path class="ear" d="M51 12 L52 5 L55 10 Z" fill="{body}"/>'
        # 目と鼻孔
        f'<circle class="eye" cx="54" cy="16" r="1.3" fill="#14100d"/>'
        f'<circle class="nostril" cx="59" cy="21" r="1" fill="#14100d"/>'
        f'{blaze_path}</svg>')
