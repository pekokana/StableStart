"""実機FB対応: 動作状態 / 初期馬名 / 馬詳細画面。"""
import re
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.breeding.service import horse_detail
from app.db.schema import (Base, GameState, HistoricalEvent, Horse,
                           MatingRecord, Owner, Race, RaceResult, Trainer)
from app.idle.clock import IdleClock
from app.idle.runner import IdleRunner
from app.world.generator import WorldGenerator, create_seeds

PLACEHOLDER = re.compile(r"^[ABC]_(Horse|Owner|Trainer)_\d+$")


class TestInitialNames(unittest.TestCase):
    def test_no_placeholder_names_in_initial_world(self):
        world = WorldGenerator(create_seeds("myworld", "2026-05-06")).generate()
        horses = [h for c in world["countries"] for h in c["horses"]]
        owners = [o for c in world["countries"] for o in c["owners"]]
        trainers = [t for c in world["countries"] for t in c["trainers"]]
        self.assertEqual(len(horses), 108)
        for row in horses + owners + trainers:
            self.assertIsNone(PLACEHOLDER.match(row["name"]), row["name"])
        # 馬名は辞書名（日本語）で、毛色も付く
        self.assertTrue(all(any("ぁ" <= ch <= "ヶ" for ch in h["name"])
                            for h in horses))
        self.assertTrue(all(h["color"] for h in horses))

    def test_initial_world_is_deterministic(self):
        a = WorldGenerator(create_seeds("myworld", "2026-05-06")).generate()
        b = WorldGenerator(create_seeds("myworld", "2026-05-06")).generate()
        names_a = [h["name"] for c in a["countries"] for h in c["horses"]]
        names_b = [h["name"] for c in b["countries"] for h in c["horses"]]
        self.assertEqual(names_a, names_b)


class TestCoatSvgFace(unittest.TestCase):
    def test_face_is_drawn_inside_viewbox(self):
        import re
        from app.idle.coat import CoatGenotype, coat_svg
        for size in (64, 96):  # 一覧と詳細画面の両サイズ
            svg = coat_svg(CoatGenotype(), size=size, blaze=True)
            for cls in ("face", "ear", "eye", "nostril"):
                self.assertIn(f'class="{cls}"', svg)
            coords = [float(v) for pair in re.findall(
                r"[MLQ] ?(\d+(?:\.\d+)?) (\d+(?:\.\d+)?)", svg)
                for v in pair]
            self.assertGreaterEqual(min(coords), 0)
            self.assertLessEqual(max(coords), 64)


class TestRunnerStatus(unittest.TestCase):
    def test_is_running_and_last_tick(self):
        runner = IdleRunner(lambda: None, IdleClock.from_preset("slow"),
                            tick_seconds=0.05)
        self.assertFalse(runner.is_running)
        runner.start()
        try:
            self.assertTrue(runner.is_running)
            self.assertIsNotNone(runner.last_tick_epoch)
        finally:
            runner.stop()


def make_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([GameState(id=1, year=10, month=1, week=1),
                Owner(name="馬主甲"), Trainer(name="調教師乙"),
                Race(name="春の大賞典", grade="G1", distance=2000),
                Race(name="通常戦", grade=None, distance=1600)])
    sire = Horse(name="父馬", sex="male", birth_year=0, status="retired",
                 speed=0.8, stamina=0.7, color="bay",
                 fertility_base=0.9, fertility_decline=0.01,
                 fertility_kind="evergreen")
    dam = Horse(name="母馬", sex="female", birth_year=1, status="retired",
                speed=0.75, stamina=0.85, color="grey",
                fertility_base=0.85, fertility_decline=0.04,
                fertility_kind="normal")
    db.add_all([sire, dam]); db.flush()
    foal = Horse(name="思い入れ馬", sex="female", birth_year=6,
                 status="active", speed=0.88, stamina=0.82, color="bay",
                 health=0.95, mental=0.7, temper="normal",
                 running_style="front", father_id=sire.horse_id,
                 mother_id=dam.horse_id, owner_id=1, trainer_id=1,
                 fertility_base=0.88, fertility_decline=0.02,
                 fertility_kind="high")
    db.add(foal); db.flush()
    db.add_all([
        RaceResult(race_id=1, horse_id=foal.horse_id, year=9, month=4,
                   week=1, rank=1, prize=100000),
        RaceResult(race_id=2, horse_id=foal.horse_id, year=10, month=3,
                   week=1, rank=2, prize=10000),
        RaceResult(race_id=2, horse_id=foal.horse_id, year=10, month=5,
                   week=1, rank=1, prize=30000),
        MatingRecord(year=9, sire_id=sire.horse_id, dam_id=dam.horse_id,
                     foal_id=foal.horse_id, conceived=1),
        MatingRecord(year=10, sire_id=sire.horse_id, dam_id=dam.horse_id,
                     conceived=0),
        HistoricalEvent(year=9, month=4, week=1, category="race",
                        description="思い入れ馬 が春の大賞典を制した"),
    ])
    db.commit()
    return db, sire, dam, foal


class TestHorseDetail(unittest.TestCase):
    def test_active_horse_detail(self):
        db, sire, dam, foal = make_db()
        d = horse_detail(db, foal.horse_id)
        self.assertEqual(d["name"], "思い入れ馬")
        self.assertEqual(d["age"], 4)
        self.assertEqual(d["coat_label"], "鹿毛")
        self.assertIn("<svg", d["coat_svg"])
        self.assertEqual(d["father"], "父馬")
        self.assertEqual(d["owner"], "馬主甲")
        self.assertEqual(d["career"],
                         {"starts": 3, "wins": 2, "graded_wins": 1,
                          "prize": 140000})
        self.assertEqual(d["career_this_year"]["wins"], 1)
        self.assertEqual(d["major_wins"][0]["race_name"], "春の大賞典")
        self.assertEqual(len(d["recent_results"]), 3)
        self.assertTrue(any("春の大賞典" in e for e in d["events"]))
        self.assertTrue(d["highlights"])

    def test_sire_detail_has_year_and_lifetime_breeding(self):
        db, sire, dam, foal = make_db()
        d = horse_detail(db, sire.horse_id)
        b = d["breeding"]
        self.assertEqual(b["role"], "種牡馬")
        self.assertEqual(b["lifetime"]["foals"], 1)
        self.assertEqual(b["lifetime"]["wins"], 2)
        self.assertEqual(b["this_year"]["wins"], 1)  # その年の産駒成績
        self.assertEqual(b["best_foals"][0]["name"], "思い入れ馬")
        self.assertEqual(b["matings"], 2)
        self.assertEqual(b["conceptions"], 1)
        self.assertEqual(b["conception_rate_actual"], 0.5)

    def test_broodmare_detail(self):
        db, sire, dam, foal = make_db()
        d = horse_detail(db, dam.horse_id)
        self.assertEqual(d["breeding"]["role"], "繁殖牝馬")
        self.assertEqual(d["breeding"]["lifetime"]["prize"], 140000)

    def test_missing_horse(self):
        db, *_ = make_db()
        self.assertIsNone(horse_detail(db, 99999))


if __name__ == "__main__":
    unittest.main()
