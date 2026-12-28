"""Fertility (受胎率) traits for sires and broodmares.

Real-world shape, simplified for the game:

- A horse's fertility is highest when young (peak around age 4-9)
  and declines gradually with age.
- Individuals differ a lot.  Some horses stay abnormally fertile
  until retirement/death (``evergreen`` 常緑型), some are strikingly
  low even when young (``low`` 低受胎型), some decline fast
  (``fragile`` 早衰型), and a few are simply outstanding (``high``
  高受胎型).  Most are ``normal``.
- The trait is partly heritable: a foal's base/decline are drawn
  around the parents' values, so a fertile family can be bred on --
  and a low-fertility line can haunt a pedigree.

A mating's conception probability combines both parents:
``p = sire_fertility(age) * dam_fertility(age)`` clamped to
[0.02, 0.95].  Two prime-age normal horses (~0.85 each) give
p ~= 0.72 per breeding season; an evergreen veteran can still beat
a young low-fertility horse.
"""
import math
import random
from dataclasses import dataclass

KINDS = {
    "normal":    {"label": "通常",     "weight": 0.72},
    "evergreen": {"label": "常緑型",   "weight": 0.06},  # 高いまま衰えない
    "high":      {"label": "高受胎型", "weight": 0.07},
    "low":       {"label": "低受胎型", "weight": 0.08},  # 若くても著しく低い
    "fragile":   {"label": "早衰型",   "weight": 0.07},  # 加齢で急落
}

PEAK_START = 4    # 受胎率がピークに入る年齢
PEAK_END = 9      # ピークが終わり低下が始まる年齢


@dataclass
class FertilityTrait:
    base: float = 0.85        # ピーク時の基礎受胎率 (0..1)
    decline: float = 0.045    # ピーク後の年あたり低下率（指数減衰）
    kind: str = "normal"

    @property
    def label(self):
        return KINDS.get(self.kind, KINDS["normal"])["label"]


def _draw_kind(rng):
    r = rng.random()
    acc = 0.0
    for kind, spec in KINDS.items():
        acc += spec["weight"]
        if r < acc:
            return kind
    return "normal"


def _draw_for_kind(rng, kind):
    if kind == "evergreen":
        # 異常に高いまま、引退・死亡までほぼ衰えない
        return FertilityTrait(base=rng.uniform(0.90, 0.98),
                              decline=rng.uniform(0.0, 0.004),
                              kind=kind)
    if kind == "high":
        return FertilityTrait(base=rng.uniform(0.92, 0.98),
                              decline=rng.uniform(0.02, 0.04), kind=kind)
    if kind == "low":
        # 若くても著しく低い
        return FertilityTrait(base=rng.uniform(0.15, 0.45),
                              decline=rng.uniform(0.02, 0.06), kind=kind)
    if kind == "fragile":
        return FertilityTrait(base=rng.uniform(0.80, 0.92),
                              decline=rng.uniform(0.10, 0.18), kind=kind)
    return FertilityTrait(base=min(0.97, max(0.55, rng.gauss(0.85, 0.07))),
                          decline=rng.uniform(0.03, 0.06), kind="normal")


def generate_fertility(rng: random.Random, sire=None, dam=None):
    """Draw a fertility trait, inheriting from parents when given.

    sire/dam: FertilityTrait or None.  With both parents, base and
    decline are centred on the parental mean with mutation; the
    special kinds (evergreen/low/...) are inherited with elevated
    probability so fertile (or infertile) families emerge.
    """
    parents = [p for p in (sire, dam) if p is not None]
    if not parents:
        return _draw_for_kind(rng, _draw_kind(rng))
    # 種類の遺伝: 親の特殊型は受け継がれやすい
    special = [p.kind for p in parents if p.kind != "normal"]
    if special and rng.random() < 0.45:
        kind = rng.choice(special)
        trait = _draw_for_kind(rng, kind)
        # 基礎値は親平均へ寄せて「家系らしさ」を残す
        mean_base = sum(p.base for p in parents) / len(parents)
        trait.base = min(0.99, max(0.05, 0.5 * trait.base + 0.5 * mean_base
                                   + rng.gauss(0, 0.03)))
        return trait
    if rng.random() < 0.08:   # 突然変異的な新規の特殊型
        return _draw_for_kind(rng, _draw_kind(rng))
    mean_base = sum(p.base for p in parents) / len(parents)
    mean_decline = sum(p.decline for p in parents) / len(parents)
    return FertilityTrait(
        base=min(0.98, max(0.10, mean_base + rng.gauss(0, 0.05))),
        decline=min(0.20, max(0.0, mean_decline + rng.gauss(0, 0.012))),
        kind="normal")


def fertility_at_age(trait: FertilityTrait, age):
    """Estimated fertility of one horse at a given age (0..1)."""
    if age is None:
        age = 8
    if age < 3:
        return 0.0                      # 繁殖年齢前
    if age < PEAK_START:
        factor = 0.75 + 0.25 * (age - 3) / (PEAK_START - 3)
        return min(0.99, trait.base * factor)
    if age <= PEAK_END:
        return min(0.99, trait.base)
    years_past = age - PEAK_END
    return max(0.01, trait.base * math.exp(-trait.decline * years_past))


def conception_probability(sire_trait, sire_age, dam_trait, dam_age):
    """Combined probability that one mating (one season) conceives."""
    p = (fertility_at_age(sire_trait, sire_age)
         * fertility_at_age(dam_trait, dam_age))
    return min(0.95, max(0.02, p)) if p > 0 else 0.0


def attempt_conception(rng: random.Random, sire_trait, sire_age,
                       dam_trait, dam_age):
    """One conception roll. Returns (conceived, probability).

    Deterministic for a seeded rng, so seasons are reproducible.
    """
    p = conception_probability(sire_trait, sire_age, dam_trait, dam_age)
    return (rng.random() < p), p
