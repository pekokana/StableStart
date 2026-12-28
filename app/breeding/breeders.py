"""Breeder characters (生産者): the role that decides matings.

Personalities align with existing vocabularies (owner ideology
trend/anti/spin, trainer personality A/B/C/D):
- stable  安定志向: proven sires, avoids close inbreeding, keeps cash,
  strongly prefers high conception probability (不受胎を嫌う)
- theory  理論派:   follows nick / inbreeding / activity / fertility numbers
- intuition 直観派: gut feeling, variance-loving, sometimes brilliant
- gambler 勝負師:   chases fashionable lines, spends big, bankruptcy-prone

Economy: breeders pay stud fees + mare upkeep, and receive a breeder's
prize share (生産者賞) when a horse they bred wins. Cash can run out
even for a good breeder if fees outrun prize income -> bankruptcy,
exit, and a newcomer enters. That churn is intentional drama.
"""
import random
from dataclasses import dataclass, field

PERSONALITIES = {
    "stable":    {"label": "安定志向", "nick_w": 0.6, "inbreed_aversion": 2.0,
                  "activity_w": 0.3, "fee_w": 1.5, "noise": 0.01, "reserve": 0.4,
                  "fertility_w": 0.35},
    "theory":    {"label": "理論派",   "nick_w": 1.5, "inbreed_aversion": 1.0,
                  "activity_w": 1.0, "fee_w": 0.8, "noise": 0.005, "reserve": 0.25,
                  "fertility_w": 0.25},
    "intuition": {"label": "直観派",   "nick_w": 0.2, "inbreed_aversion": 0.3,
                  "activity_w": 0.2, "fee_w": 0.4, "noise": 0.06, "reserve": 0.1,
                  "fertility_w": 0.02},
    "gambler":   {"label": "勝負師",   "nick_w": 0.5, "inbreed_aversion": 0.1,
                  "activity_w": 2.0, "fee_w": 0.1, "noise": 0.03, "reserve": 0.0,
                  "fertility_w": 0.05},
}
BREEDER_PRIZE_SHARE = 0.10   # 生産者賞: 10% of prize money
MARE_UPKEEP_PER_YEAR = 3000
FOAL_UPKEEP_PER_YEAR = 2000


@dataclass
class BreederState:
    name: str
    personality: str = "stable"
    money: float = 500_000
    status: str = "active"          # active / bankrupt
    foals_bred: int = 0
    wins: int = 0
    prize_income: float = 0.0
    expenses: float = 0.0
    history: list = field(default_factory=list)  # [{year, money}]

    @property
    def label(self):
        return PERSONALITIES[self.personality]["label"]


def stud_fee(sire_wins, sire_prize, activity=1.0):
    """Stud fee from sire record and fashion (lineage activity)."""
    return round((2000 + sire_wins * 1500 + (sire_prize or 0) * 0.02)
                 * (0.7 + 0.3 * min(activity, 2.5)))


def choose_mating(breeder: BreederState, candidates, rng: random.Random):
    """Pick one mating from evaluated candidates.

    candidates: [{sire_id, dam_id, evaluation (evaluate_mating dict),
                  stud_fee, conception_probability (optional)}]
    -> chosen candidate or None if the breeder
    cannot afford any mating while keeping their cash reserve."""
    p = PERSONALITIES[breeder.personality]
    affordable = [c for c in candidates
                  if breeder.money - c["stud_fee"] >= breeder.money * p["reserve"]
                  or breeder.money - c["stud_fee"] >= 0 and p["reserve"] == 0]
    if not affordable:
        return None

    def score(c):
        ev = c["evaluation"]
        return (ev["expected_ability"]
                + p["nick_w"] * ev["nick_bonus"]
                + p["activity_w"] * ev["activity_bonus"]
                - p["inbreed_aversion"] * ev["inbreeding_risk"]
                + p.get("fertility_w", 0.0)
                * c.get("conception_probability", 0.7)
                + c.get("cross_border_bonus", 0.0)
                - p["fee_w"] * c["stud_fee"] / 1_000_000
                + rng.gauss(0, p["noise"]))
    return max(affordable, key=score)


def apply_prize_share(breeder: BreederState, prize):
    share = (prize or 0) * BREEDER_PRIZE_SHARE
    breeder.money += share
    breeder.prize_income += share
    breeder.wins += 1
    return share


def apply_annual_costs(breeder: BreederState, mares, foals):
    cost = mares * MARE_UPKEEP_PER_YEAR + foals * FOAL_UPKEEP_PER_YEAR
    breeder.money -= cost
    breeder.expenses += cost
    return cost


def settle_year(breeder: BreederState, year):
    """Record fund history; bankrupt if cash is exhausted."""
    breeder.history.append({"year": year, "money": round(breeder.money)})
    if breeder.money < 0 and breeder.status == "active":
        breeder.status = "bankrupt"
        return True
    return False


_FARM = ["牧場", "ファーム", "スタッド", "育成場"]
_PLACE = ["北", "南", "青", "白", "緑", "星", "月", "風", "海", "山",
          "桜", "雪", "朝", "夕", "虹", "泉", "森", "空", "大地", "港"]


def generate_breeder(rng: random.Random, existing_names=()):
    for _ in range(100):
        name = f"{rng.choice(_PLACE)}{rng.choice(_PLACE)}{rng.choice(_FARM)}"
        if name not in existing_names:
            break
    return BreederState(
        name=name,
        personality=rng.choice(list(PERSONALITIES)),
        money=rng.randint(300_000, 900_000),
    )
