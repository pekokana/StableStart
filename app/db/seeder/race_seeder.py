"""レース体系の初期設定。

レース名・グレード・距離・開催時期・賞金は外部ファイル
app/data/races.json で設定できる。名前の {place} は国ごとの
地名語（疾風/大地/星空など）に置き換わり、A_Race_0 のような
プレースホルダ名にはならない。開催は毎年同じ月・週に繰り返される。
"""
import json
import random

from app.db.models import Race, RaceCalendar
from app.paths import resource_path
from app.game_calendar import START_YEAR

DEFAULT_RACES = [
    {"name": "{place}クラシック", "grade": "G1", "distance": 2400,
     "month": 5, "week": 4, "prize": 100000},
]


def load_race_config():
    path = resource_path("app", "data", "races.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("places", {}), data.get("races") or DEFAULT_RACES
    except Exception:
        return {}, DEFAULT_RACES


class RaceSeeder:

    def __init__(self, db, seed=42):
        self.db = db
        self.rng = random.Random(seed)

    def seed(self, countries):
        places, templates = load_race_config()
        for country in countries:
            words = places.get(country.name) or [country.name]
            for i, t in enumerate(templates):
                place = words[i % len(words)]
                race = Race(
                    name=t["name"].replace("{place}", place),
                    country_id=country.country_id,
                    grade=t.get("grade", "条件"),
                    distance=t.get("distance", 1600),
                    surface=t.get("surface", "turf"),
                    turn=self.rng.choice(["left", "right"]),
                    slope=self.rng.choice(["flat", "slope"]),
                    prize=t.get("prize", 10000),
                )
                self.db.add(race)
                self.db.flush()
                # 年次開催: カレンダーの year は雛形年。毎年同じ月・週に
                # 開催される（RaceDAO は月・週で引く）
                self.db.add(RaceCalendar(
                    race_id=race.race_id, year=START_YEAR,
                    month=t.get("month", 1), week=t.get("week", 1)))
        self.db.commit()
