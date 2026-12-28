import os, random, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.schema import Base
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class TestFoundingGeneration(unittest.TestCase):
    def test_initial_world_has_no_parents_or_breeding_stock(self):
        from app.world.generator import create_seeds, WorldGenerator
        from app.db.seeder.world_seeder import WorldSeeder
        from app.db.schema import Horse
        db = make_db()
        world = WorldGenerator(create_seeds("testseed", "2026-05-06")).generate()
        WorldSeeder(db).seed(world)
        horses = db.query(Horse).all()
        self.assertEqual(len(horses), 108)
        # 1年目に親子はいない（全頭が創設世代）
        self.assertTrue(all(h.father_id is None and h.mother_id is None
                            for h in horses))
        # 最初から種牡馬・繁殖牝馬はいない。全頭が現役競走馬
        self.assertTrue(all(h.status == "active" for h in horses))
        # 年齢分布は競走馬として自然な2〜6歳
        from app.game_calendar import START_YEAR
        ages = [START_YEAR - h.birth_year for h in horses]
        # 生年がマイナス・0年にならない（暦年表示）
        self.assertTrue(all(h.birth_year > 0 for h in horses))
        self.assertTrue(all(2 <= a <= 6 for a in ages))
        self.assertGreater(len(set(ages)), 1)
        # ステータス100（1.0）に張り付く馬はいない
        for h in horses:
            self.assertLess(h.speed, 0.85)
            self.assertLess(h.stamina, 0.85)
            self.assertLess(h.health, 1.0)
            self.assertLess(h.mental, 1.0)
        db.close()

    def test_training_never_reaches_100(self):
        from app.core.simulation_engine import SimulationEngine
        from app.db.schema import Horse
        db = make_db()
        db.add(Horse(name="調教馬", sex="male", birth_year=-2, speed=0.9,
                     stamina=0.9, health=0.9, fatigue=0.0, status="active"))
        db.commit()
        eng = SimulationEngine(db)
        for _ in range(48 * 30):   # 30年分の調教
            eng.training_phase()
        h = db.query(Horse).first()
        self.assertLess(h.speed, 1.0)
        self.assertLessEqual(h.speed, SimulationEngine.ABILITY_CAP)
        self.assertLess(h.stamina, 1.0)
        db.close()

    def test_lifecycle_retirement_then_breeding(self):
        from app.core.simulation_engine import SimulationEngine
        from app.db.schema import Country, Horse, Owner, Trainer
        from app.breeding import service
        db = make_db()
        db.add(Country(name="A"))
        db.add(Owner(name="馬主1", ideology="trend", money=1000000,
                     country_id=1))
        db.add(Trainer(name="調教師1", skill="god", personality="A",
                       country_id=1))
        # 創設世代の現役馬だけ（牡牝とも7歳、翌年8歳で全員引退）
        for i in range(6):
            db.add(Horse(name=f"創設馬{i}",
                         sex="male" if i % 2 == 0 else "female",
                         birth_year=-6, speed=0.6, stamina=0.6,
                         health=0.9, status="active",
                         owner_id=1, trainer_id=1))
        db.commit()
        # 引退前は繁殖候補がいない
        events = service.annual_breeding(db, 1, rng=random.Random(1))
        db.commit()
        self.assertTrue(any("配合なし" in e for e in events))
        self.assertEqual(db.query(Horse).count(), 6)
        # 年末ライフサイクルで引退→繁殖入り
        eng = SimulationEngine(db)
        eng.year = 1
        eng.lifecycle_phase()
        db.commit()
        self.assertTrue(all(h.status == "retired"
                            for h in db.query(Horse).all()))
        # 引退後は繁殖シーズンが成立する
        events = service.annual_breeding(db, 2, rng=random.Random(2))
        db.commit()
        self.assertTrue(any("繁殖シーズン開始" in e for e in events))
        db.close()

    def test_foal_is_young_then_debuts(self):
        from app.core.simulation_engine import SimulationEngine
        from app.db.schema import Horse
        db = make_db()
        db.add(Horse(name="幼駒", sex="female", birth_year=3, speed=0.6,
                     stamina=0.6, health=0.9, status="young"))
        db.commit()
        eng = SimulationEngine(db)
        eng.year = 3          # 翌年4年時点で1歳: まだ幼駒
        eng.lifecycle_phase()
        self.assertEqual(db.query(Horse).first().status, "young")
        eng.year = 4          # 翌年5年時点で2歳: デビュー
        eng.lifecycle_phase()
        self.assertEqual(db.query(Horse).first().status, "active")
        db.close()

    def test_founding_marker_in_pedigree(self):
        from app.breeding.pedigree import ancestor_tree, index_horses
        horses = [
            {"horse_id": 1, "name": "創設父", "sex": "male",
             "birth_year": -4, "father_id": None, "mother_id": None},
            {"horse_id": 2, "name": "創設母", "sex": "female",
             "birth_year": -3, "father_id": None, "mother_id": None},
            {"horse_id": 3, "name": "二代目", "sex": "male",
             "birth_year": 3, "father_id": 1, "mother_id": 2},
        ]
        tree = ancestor_tree(index_horses(horses), 3, max_depth=10)
        self.assertFalse(tree["founding"])
        self.assertTrue(tree["father"]["founding"])
        self.assertTrue(tree["mother"]["founding"])
        self.assertIsNone(tree["father"]["father"])


class TestPortAndSpeed(unittest.TestCase):
    def test_port_resolution_order(self):
        import run_stablestart as launcher
        self.assertEqual(launcher.resolve_port(None, {}), 8000)
        self.assertEqual(
            launcher.resolve_port(None, {"STABLESTART_PORT": "9000"}), 9000)
        # 引数が環境変数より優先
        self.assertEqual(
            launcher.resolve_port(7000, {"STABLESTART_PORT": "9000"}), 7000)
        with self.assertRaises(SystemExit):
            launcher.resolve_port(None, {"STABLESTART_PORT": "abc"})
        with self.assertRaises(SystemExit):
            launcher.resolve_port(70000, {})
        self.assertEqual(launcher.resolve_host(None, {}), "127.0.0.1")
        self.assertEqual(
            launcher.resolve_host(None, {"STABLESTART_HOST": "0.0.0.0"}),
            "0.0.0.0")

    def test_speed_presets_1_5_10_minutes(self):
        from app.idle.clock import IdleClock, PRESETS, PRESET_LABELS
        # 従来の10分区切りは互換維持
        self.assertEqual(IdleClock.from_preset("normal").due_years(600), 10)
        # 5分区切り
        self.assertEqual(IdleClock.from_preset("slow5").due_years(300), 1)
        self.assertEqual(IdleClock.from_preset("normal5").due_years(300), 10)
        # 1分区切り
        self.assertEqual(IdleClock.from_preset("slow1").due_years(60), 1)
        self.assertEqual(IdleClock.from_preset("normal1").due_years(60), 5)
        self.assertEqual(IdleClock.from_preset("fast1").due_years(60), 10)
        for key in PRESETS:
            self.assertIn(key, PRESET_LABELS)


if __name__ == "__main__":
    unittest.main()


class TestRaceSystem(unittest.TestCase):
    def test_race_names_grades_and_annual_schedule(self):
        from app.db.schema import Country, Race
        from app.db.seeder.race_seeder import RaceSeeder
        from app.db.dao.RaceDAO import RaceDAO
        db = make_db()
        countries = []
        for name in ("A", "B", "C"):
            c = Country(name=name)
            db.add(c); db.flush(); countries.append(c)
        RaceSeeder(db).seed(countries)
        races = db.query(Race).all()
        self.assertTrue(races)
        for r in races:
            self.assertNotIn("_Race_", r.name)     # プレースホルダでない
            self.assertIn(r.grade, ("G1", "G2", "G3", "OP", "条件"))
            self.assertGreater(r.prize, 0)
        self.assertTrue(any(r.grade == "G1" for r in races))
        # 開催は毎年繰り返される（2年目以降もレースがある）
        dao = RaceDAO()
        may_y1 = dao.get_races_by_date(db, 1, 5, 4)
        may_y10 = dao.get_races_by_date(db, 10, 5, 4)
        self.assertTrue(may_y1)
        self.assertEqual([r.name for r in may_y1],
                         [r.name for r in may_y10])
        db.close()
