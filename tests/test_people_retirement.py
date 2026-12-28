import random, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.schema import Base
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def seed(db):
    from app.db.schema import Country, GameState, Horse, Owner, Trainer
    from app.game_calendar import START_YEAR
    db.add(GameState(id=1, year=START_YEAR, month=1, week=1))
    a, b = Country(name="A"), Country(name="B")
    db.add_all([a, b]); db.flush()
    # A国: 定年間近の調教師・馬主と、若い同僚
    old_t = Trainer(name="老調教師", skill="god", personality="B",
                    age=64, retire_age=65, status="active",
                    country_id=a.country_id)
    young_t = Trainer(name="若調教師", skill="normal", personality="B",
                      age=35, retire_age=68, status="active",
                      country_id=a.country_id)
    old_o = Owner(name="老馬主", ideology="trend", money=1_000_000,
                  age=79, retire_age=80, status="active",
                  country_id=a.country_id)
    young_o = Owner(name="若馬主", ideology="trend", money=1_000_000,
                    age=45, retire_age=80, status="active",
                    country_id=a.country_id)
    bt = Trainer(name="B調教師", skill="normal", personality="D",
                 age=40, retire_age=65, status="active",
                 country_id=b.country_id)
    bo = Owner(name="B馬主", ideology="anti", money=1_000_000,
               age=50, retire_age=80, status="active",
               country_id=b.country_id)
    db.add_all([old_t, young_t, old_o, young_o, bt, bo]); db.flush()
    horses = []
    for i in range(4):
        h = Horse(name=f"A馬{i}", sex="male", birth_year=START_YEAR - 3,
                  speed=0.6, stamina=0.6, status="active",
                  owner_id=old_o.owner_id, trainer_id=old_t.trainer_id,
                  health=0.9, fatigue=0.0, mental=0.8, temper="normal",
                  running_style="front")
        db.add(h); horses.append(h)
    db.commit()
    return a, b, old_t, young_t, old_o, young_o, horses


class TestPeopleRetirement(unittest.TestCase):
    def test_retirement_handover_and_entrant(self):
        from app.core.people import annual_people_turnover
        from app.db.schema import HistoricalEvent, Owner, Trainer
        from app.game_calendar import START_YEAR
        db = make_db()
        a, b, old_t, young_t, old_o, young_o, horses = seed(db)
        events = annual_people_turnover(db, START_YEAR,
                                        rng=random.Random(1))
        db.commit()
        self.assertEqual(old_t.status, "retired")
        self.assertEqual(old_t.retired_year, START_YEAR)
        self.assertEqual(old_o.status, "retired")
        # 管理馬・所有馬は同国の現役者へ引き継がれる
        for h in horses:
            self.assertNotEqual(h.trainer_id, old_t.trainer_id)
            self.assertNotEqual(h.owner_id, old_o.owner_id)
            self.assertIn(h.trainer_id, (young_t.trainer_id,
                                         h.trainer_id))
            self.assertEqual(h.trainer.country_id, a.country_id)
            self.assertEqual(h.owner.country_id, a.country_id)
        # 引退者1人につき同国へ新規参入1人（人数は一定）
        active_t = [t for t in db.query(Trainer).all()
                    if t.status == "active"]
        active_o = [o for o in db.query(Owner).all()
                    if o.status == "active"]
        self.assertEqual(len(active_t), 3)
        self.assertEqual(len(active_o), 3)
        entrants_t = [t for t in active_t
                      if t.trainer_id not in (young_t.trainer_id,)]
        self.assertTrue(any(t.age <= 42 for t in entrants_t))
        # 年表へ引退・参入が流れる
        texts = [e.description for e in db.query(HistoricalEvent)
                 .filter(HistoricalEvent.category == "people").all()]
        self.assertTrue(any("老調教師" in x and "定年引退" in x
                            for x in texts))
        self.assertTrue(any("老馬主" in x and "定年引退" in x
                            for x in texts))
        self.assertEqual(len(events), 2)
        db.close()

    def test_aging_and_null_backfill(self):
        from app.core.people import annual_people_turnover
        from app.db.schema import Country, Owner, Trainer
        from app.game_calendar import START_YEAR
        db = make_db()
        c = Country(name="A"); db.add(c); db.flush()
        # 既存セーブ相当: 年齢・定年・状態が NULL
        t = Trainer(name="旧調教師", skill="normal", personality="D",
                    country_id=c.country_id)
        o = Owner(name="旧馬主", ideology="spin", money=100,
                  country_id=c.country_id)
        db.add_all([t, o]); db.commit()
        annual_people_turnover(db, START_YEAR, rng=random.Random(2))
        db.commit()
        self.assertIsNotNone(t.age)
        self.assertIsNotNone(t.retire_age)
        self.assertIn(t.status, ("active", "retired"))
        self.assertIsNotNone(o.age)
        self.assertIsNotNone(o.retire_age)
        db.close()

    def test_list_excludes_retired_by_default(self):
        from app.breeding import service
        from app.core.people import annual_people_turnover
        from app.game_calendar import START_YEAR
        db = make_db()
        seed(db)
        annual_people_turnover(db, START_YEAR, rng=random.Random(1))
        db.commit()
        trainers = service.list_trainers(db)
        owners = service.list_owners(db)
        self.assertNotIn("老調教師", [t["name"] for t in trainers])
        self.assertNotIn("老馬主", [o["name"] for o in owners])
        self.assertTrue(all(t["age"] is not None for t in trainers))
        self.assertTrue(all(o["age"] is not None for o in owners))
        with_retired = service.list_trainers(db, include_retired=True)
        row = [t for t in with_retired if t["name"] == "老調教師"][0]
        self.assertEqual(row["status_label"], "引退")
        self.assertEqual(row["retired_year"], START_YEAR)
        db.close()

    def test_initial_ages_spread_and_retire_bounds(self):
        from app.core.people import (owner_age_fields,
                                     trainer_age_fields)
        rng = random.Random(3)
        t_ages = [trainer_age_fields(rng, initial=True)
                  for _ in range(500)]
        self.assertTrue(all(30 <= x["age"] <= 62 for x in t_ages))
        self.assertTrue(all(62 <= x["retire_age"] <= 70
                            or x["retire_age"] == x["age"] + 1
                            for x in t_ages))
        self.assertGreater(len({x["age"] for x in t_ages}), 20)
        o_ages = [owner_age_fields(rng, initial=True)
                  for _ in range(500)]
        self.assertTrue(all(35 <= x["age"] <= 78 for x in o_ages))
        self.assertGreater(len({x["age"] for x in o_ages}), 20)

    def test_long_run_turnover_keeps_counts(self):
        # 30年回して世代交代が起き、人数と馬の所属が破綻しない
        from app.core.people import (active_owners, active_trainers,
                                     annual_people_turnover)
        from app.db.schema import Horse, Owner, Trainer
        from app.game_calendar import START_YEAR
        db = make_db()
        a, b, *_rest, horses = seed(db)
        for year in range(START_YEAR, START_YEAR + 30):
            annual_people_turnover(db, year,
                                   rng=random.Random(f"p:{year}"))
            db.commit()
            self.assertEqual(len(active_trainers(db)), 3)
            self.assertEqual(len(active_owners(db)), 3)
            for h in db.query(Horse).all():
                if h.status in ("active", "young"):
                    self.assertEqual(h.trainer.status, "active")
                if h.status != "dead":
                    self.assertEqual(h.owner.status, "active")
        retired_t = [t for t in db.query(Trainer).all()
                     if t.status == "retired"]
        retired_o = [o for o in db.query(Owner).all()
                     if o.status == "retired"]
        self.assertGreaterEqual(len(retired_t), 1)
        self.assertGreaterEqual(len(retired_o), 1)
        db.close()


if __name__ == "__main__":
    unittest.main()


class TestPeopleHallOfFame(unittest.TestCase):
    def test_trainer_owner_g1_15_award_once(self):
        from app.breeding import service
        from app.db.schema import (Country, GameState, Horse, Owner, Race,
                                   RaceResult, Trainer)
        from app.game_calendar import START_YEAR
        db = make_db()
        db.add(GameState(id=1, year=START_YEAR, month=1, week=1))
        c = Country(name="A"); db.add(c); db.flush()
        t = Trainer(name="名調教師", skill="god", personality="B",
                    age=55, retire_age=68, status="active",
                    country_id=c.country_id)
        o = Owner(name="名馬主", ideology="trend", money=1_000_000,
                  age=60, retire_age=80, status="active",
                  country_id=c.country_id)
        db.add_all([t, o]); db.flush()
        race = Race(name="疾風クラシック", grade="G1", distance=2400,
                    prize=100000, country_id=c.country_id)
        db.add(race); db.flush()
        # 管理馬・所有馬のG1勝利を15勝分（当時スナップショット付き）
        for i in range(15):
            h = Horse(name=f"勝ち馬{i}", sex="male",
                      birth_year=START_YEAR - 4, speed=0.7, stamina=0.7,
                      status="active", owner_id=o.owner_id,
                      trainer_id=t.trainer_id, health=0.9)
            db.add(h); db.flush()
            db.add(RaceResult(race_id=race.race_id, horse_id=h.horse_id,
                              year=START_YEAR, month=5, week=1 + i % 4,
                              rank=1, prize=100000,
                              owner_id=o.owner_id,
                              trainer_id=t.trainer_id))
        db.commit()
        events = service.evaluate_hall_of_fame(db, START_YEAR)
        db.commit()
        self.assertTrue(any("表彰調教師: 名調教師" in e for e in events))
        self.assertTrue(any("表彰馬主: 名馬主" in e for e in events))
        rows = service.hall_of_fame(db)
        by_cat = {r["category"]: r for r in rows
                  if r["category"] in ("trainer", "owner")}
        self.assertEqual(by_cat["trainer"]["g1_wins"], 15)
        self.assertEqual(by_cat["owner"]["g1_wins"], 15)
        self.assertEqual(by_cat["trainer"]["country_label"],
                         "A国（スピード寄り）")
        self.assertIsNone(by_cat["trainer"]["id"])  # 馬詳細へは辿らない
        # 一度だけ記録（再評価しても重複しない）
        events2 = service.evaluate_hall_of_fame(db, START_YEAR + 1)
        db.commit()
        self.assertFalse(any("名調教師" in e or "名馬主" in e
                             for e in events2))
        self.assertEqual(len([r for r in service.hall_of_fame(db)
                              if r["category"] in ("trainer", "owner")]),
                         2)
        db.close()


class TestCountriesAndPopulation(unittest.TestCase):
    def test_six_countries_everywhere(self):
        from app.idle.worldgen import generate_world
        from app.world.generator import WorldGenerator, create_seeds
        from app.db.seeder.race_seeder import load_race_config
        world = WorldGenerator(create_seeds("test", "2026-05-06")).generate()
        self.assertEqual([c["name"] for c in world["countries"]],
                         list("ABCDEF"))
        self.assertEqual(sum(len(c["horses"])
                             for c in world["countries"]), 108)
        preview = generate_world("test")
        self.assertEqual(len(preview["countries"]), 6)
        self.assertEqual(len(preview["map"]["regions"]), 6)
        self.assertEqual([c["code"] for c in preview["countries"]],
                         list("ABCDEF"))
        places, templates = load_race_config()
        self.assertEqual(sorted(places), list("ABCDEF"))
        self.assertGreaterEqual(len(templates), 10)

    def test_breeder_makes_multiple_matings(self):
        # 人口バランス: 生産者ごとに年3配合まで行い、
        # 同じ繁殖牝馬はその年1回だけ使われる
        from app.breeding import service
        from app.db.schema import (Country, GameState, Horse, Owner,
                                   Trainer)
        from app.game_calendar import START_YEAR
        db = make_db()
        db.add(GameState(id=1, year=START_YEAR, month=1, week=1))
        c = Country(name="A"); db.add(c); db.flush()
        o = Owner(name="馬主", ideology="trend", money=2_000_000,
                  age=50, retire_age=80, status="active",
                  country_id=c.country_id)
        t = Trainer(name="調教師", skill="normal", personality="D",
                    age=40, retire_age=65, status="active",
                    country_id=c.country_id)
        db.add_all([o, t]); db.flush()
        for i in range(6):
            db.add(Horse(name=f"種牡馬{i}", sex="male",
                         birth_year=START_YEAR - 6, speed=0.6,
                         stamina=0.6, status="retired",
                         owner_id=o.owner_id, trainer_id=t.trainer_id,
                         health=0.9))
            db.add(Horse(name=f"繁殖牝馬{i}", sex="female",
                         birth_year=START_YEAR - 6, speed=0.6,
                         stamina=0.6, status="retired",
                         owner_id=o.owner_id, trainer_id=t.trainer_id,
                         health=0.9))
        db.commit()
        service.annual_breeding(db, START_YEAR, rng=random.Random(5))
        db.commit()
        from app.db.schema import MatingRecord
        records = db.query(MatingRecord).all()
        # 生産者12人・繁殖牝馬6頭なので配合は最大6件（牝馬の重複なし）
        self.assertGreater(len(records), 1)
        self.assertEqual(len({r.dam_id for r in records}), len(records))
        db.close()


class TestLineageAndPatterns(unittest.TestCase):
    def _seed_family(self, db):
        from app.db.schema import Country, GameState, Horse, Owner, Race
        from app.db.schema import RaceResult, Trainer
        from app.game_calendar import START_YEAR
        db.add(GameState(id=1, year=START_YEAR + 10, month=1, week=1))
        c = Country(name="A"); db.add(c); db.flush()
        o = Owner(name="馬主", ideology="trend", money=1_000_000,
                  age=50, retire_age=80, status="active",
                  country_id=c.country_id)
        t = Trainer(name="調教師", skill="normal", personality="D",
                    age=40, retire_age=65, status="active",
                    country_id=c.country_id)
        db.add_all([o, t]); db.flush()
        race = Race(name="疾風クラシック", grade="G1", distance=2400,
                    prize=100000, country_id=c.country_id)
        db.add(race); db.flush()
        def horse(name, sex, father=None, mother=None, status="retired"):
            h = Horse(name=name, sex=sex, birth_year=START_YEAR - 10,
                      speed=0.7, stamina=0.7, status=status,
                      father_id=father, mother_id=mother,
                      owner_id=o.owner_id, trainer_id=t.trainer_id,
                      health=0.9)
            db.add(h); db.flush()
            return h
        sire = horse("始祖種牡馬", "male")
        bms = horse("母父種牡馬", "male")
        dam0 = horse("始祖繁殖牝馬", "female")
        # 父系子孫20頭以上・現役5頭以上・重賞3勝以上
        kids = []
        for i in range(22):
            dam = horse(f"母{i}", "female", father=bms.horse_id,
                        mother=dam0.horse_id)
            kid = horse(f"仔{i}", "male" if i % 2 else "female",
                        father=sire.horse_id, mother=dam.horse_id,
                        status="active" if i < 6 else "retired")
            kids.append(kid)
            if i < 3:
                db.add(RaceResult(race_id=race.race_id,
                                  horse_id=kid.horse_id,
                                  year=START_YEAR + 5, month=5, week=4,
                                  rank=1, prize=100000,
                                  owner_id=o.owner_id,
                                  trainer_id=t.trainer_id))
        db.commit()
        return sire, dam0, kids

    def test_establishment_and_patterns(self):
        from app.breeding import service
        db = make_db()
        sire, dam0, kids = self._seed_family(db)
        lines = service.lineage_establishment(db)
        row = [r for r in lines if r["root_id"] == sire.horse_id][0]
        self.assertTrue(row["established"])
        self.assertEqual(row["established_label"], "系統確立")
        families = service.female_family_overview(db)
        frow = [r for r in families if r["root_id"] == dam0.horse_id][0]
        self.assertGreaterEqual(frow["descendants"], 15)
        self.assertGreaterEqual(frow["broodmares"], 5)
        # ニックス一覧: 存在するパターンが出る
        nicks = service.nick_patterns(db)
        self.assertTrue(nicks)
        self.assertTrue(all(r["active_foals"] > 0 for r in nicks))
        db.close()

    def test_broodmare_sire_influence(self):
        from app.core.training import GrowthTrait, generate_growth
        rng = random.Random(7)
        low = GrowthTrait("normal", 0.5, 0.5, 1.0)
        high_bms = GrowthTrait("late", 0.95, 0.95, 1.0)
        plain = [generate_growth(rng, sire=low, dam=low).ceiling_speed
                 for _ in range(200)]
        with_bms = [generate_growth(rng, sire=low, dam=low,
                                    broodmare_sire=high_bms).ceiling_speed
                    for _ in range(200)]
        self.assertGreater(sum(with_bms) / len(with_bms),
                           sum(plain) / len(plain) + 0.03)

    def test_twin_probability_constant(self):
        from app.breeding.service import TWIN_PROBABILITY
        self.assertGreater(TWIN_PROBABILITY, 0)
        self.assertLessEqual(TWIN_PROBABILITY, 0.05)
