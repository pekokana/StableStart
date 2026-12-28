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


def seed_two_countries(db):
    from app.db.schema import (Country, GameState, Horse, Owner, Race,
                               RaceResult, Trainer)
    from app.game_calendar import START_YEAR
    db.add(GameState(id=1, year=START_YEAR + 10, month=1, week=1))
    a, b = Country(name="A"), Country(name="B")
    db.add_all([a, b]); db.flush()
    oa = Owner(name="A馬主", ideology="trend", money=2_000_000, country_id=a.country_id)
    ob = Owner(name="B馬主", ideology="trend", money=2_000_000, country_id=b.country_id)
    ta = Trainer(name="A調教師", skill="normal", personality="D", country_id=a.country_id)
    tb = Trainer(name="B調教師", skill="normal", personality="D", country_id=b.country_id)
    db.add_all([oa, ob, ta, tb]); db.flush()
    race = Race(name="疾風クラシック", grade="G1", distance=2400,
                prize=100000, country_id=a.country_id)
    db.add(race); db.flush()
    horses = []
    for i in range(6):
        owner, trainer = (oa, ta) if i % 2 == 0 else (ob, tb)
        h = Horse(name=f"馬{i}", sex="male" if i % 2 == 0 else "female",
                  birth_year=START_YEAR + 7, speed=0.6, stamina=0.6,
                  status="active", owner_id=owner.owner_id,
                  trainer_id=trainer.trainer_id, health=0.9, fatigue=0.0,
                  mental=0.8, temper="normal", running_style="front")
        db.add(h); horses.append(h)
    db.flush()
    for rank, h in enumerate(horses[:4], start=1):
        db.add(RaceResult(race_id=race.race_id, horse_id=h.horse_id,
                          year=START_YEAR + 10, month=5, week=4,
                          rank=rank, prize=100000 if rank == 1 else 0))
    # dead sire + living sire with foals
    dead = Horse(name="故種牡馬", sex="male", birth_year=START_YEAR - 20,
                 speed=0.7, stamina=0.6, status="dead",
                 owner_id=oa.owner_id, trainer_id=ta.trainer_id)
    alive = Horse(name="現種牡馬", sex="male", birth_year=START_YEAR,
                  speed=0.7, stamina=0.6, status="retired",
                  owner_id=ob.owner_id, trainer_id=tb.trainer_id)
    db.add_all([dead, alive]); db.flush()
    for parent in (dead, alive):
        db.add(Horse(name=f"{parent.name}の仔", sex="male",
                     birth_year=START_YEAR + 5, speed=0.6, stamina=0.6,
                     status="active", father_id=parent.horse_id,
                     owner_id=oa.owner_id, trainer_id=ta.trainer_id))
    db.commit()
    return a, b, oa, ob, horses


class TestWorldTrendsTrade(unittest.TestCase):
    def test_trainer_god_is_rare(self):
        from app.idle.people import generate_trainer, TRAINER_SKILL_WEIGHTS
        self.assertLessEqual(TRAINER_SKILL_WEIGHTS["god"], 0.1)
        rng = random.Random(1)
        skills = [generate_trainer(rng).trait.split("/")[0]
                  for _ in range(3000)]
        self.assertLess(skills.count("god") / len(skills), 0.15)

    def test_country_labels_filters_and_dead_excluded(self):
        from app.breeding import service
        db = make_db()
        a, b, *_ = seed_two_countries(db)
        horses = service.list_horses(db)
        self.assertTrue(all(h["country_label"] for h in horses))
        only_a = service.list_horses(db, country_id=a.country_id)
        self.assertTrue(only_a)
        self.assertTrue(all(h["country_id"] == a.country_id for h in only_a))
        sires = service.sire_ranking(db)
        names = [r["name"] for r in sires]
        self.assertIn("現種牡馬", names)
        self.assertNotIn("故種牡馬", names)
        with_dead = [r["name"] for r in
                     service.sire_ranking(db, include_dead=True)]
        self.assertIn("故種牡馬", with_dead)
        self.assertTrue(all(r["country_label"] for r in sires))
        db.close()

    def test_race_podium_top3_with_country(self):
        from app.breeding import service
        from app.game_calendar import START_YEAR
        db = make_db()
        seed_two_countries(db)
        d = service.race_winners(db, year=START_YEAR + 10)
        w = d["winners"][0]
        self.assertEqual(w["country_label"], "A国（スピード寄り）")
        self.assertEqual(w["distance"], 2400)
        self.assertEqual([p["rank"] for p in w["podium"]], [1, 2, 3])
        db.close()

    def test_world_trends_and_annual_record(self):
        from app.breeding import service
        from app.db.schema import HistoricalEvent
        from app.game_calendar import START_YEAR
        db = make_db()
        seed_two_countries(db)
        t = service.world_trends(db)
        self.assertEqual(len(t["countries"]), 2)
        self.assertTrue(t["era"])
        self.assertTrue(t["dominant_country"])
        self.assertAlmostEqual(
            sum(c["power_share"] for c in t["countries"]), 1.0, places=3)
        events = service.record_annual_trends(db, START_YEAR + 10)
        db.commit()
        self.assertTrue(events)
        # second call does not duplicate
        self.assertEqual(service.record_annual_trends(db, START_YEAR + 10), [])
        self.assertTrue(db.query(HistoricalEvent)
                        .filter_by(category="trend").count() >= 1)
        db.close()

    def test_auction_can_move_horse_across_countries(self):
        from app.breeding import service
        from app.game_calendar import START_YEAR
        moved = 0
        for seed in range(20):
            db = make_db()
            seed_two_countries(db)
            before = {h["id"]: h["country_id"]
                      for h in service.list_horses(db)}
            events = service.annual_auction(
                db, START_YEAR + 10, rng=random.Random(seed))
            db.commit()
            after = {h["id"]: h["country_id"]
                     for h in service.list_horses(db)}
            moved += sum(1 for hid in before
                         if before[hid] != after.get(hid))
            if events:
                self.assertTrue(any("セリ" in e for e in events))
            db.close()
        self.assertGreater(moved, 0)

    def test_cross_border_breeding_occurs(self):
        from app.breeding import service
        from app.db.schema import Horse, MatingRecord
        from app.game_calendar import START_YEAR
        found = False
        for seed in range(10):
            db = make_db()
            a, b, oa, ob, _ = seed_two_countries(db)
            # retired sires/mares in both countries
            from app.db.schema import Trainer
            ta = db.query(Trainer).filter_by(country_id=a.country_id).first()
            tb = db.query(Trainer).filter_by(country_id=b.country_id).first()
            for i in range(4):
                db.add(Horse(name=f"A種{i}", sex="male",
                             birth_year=START_YEAR + 2, speed=0.7,
                             stamina=0.6, status="retired",
                             owner_id=oa.owner_id, trainer_id=ta.trainer_id))
                db.add(Horse(name=f"B牝{i}", sex="female",
                             birth_year=START_YEAR + 2, speed=0.6,
                             stamina=0.7, status="retired",
                             owner_id=ob.owner_id, trainer_id=tb.trainer_id))
            db.commit()
            events = service.annual_breeding(
                db, START_YEAR + 10, rng=random.Random(seed))
            db.commit()
            if any("国越え配合" in e for e in events):
                found = True
            db.close()
            if found:
                break
        self.assertTrue(found)


if __name__ == "__main__":
    unittest.main()


class TestHallOfFameAndRaceHistory(unittest.TestCase):
    def test_hall_of_fame_criteria_and_no_duplicates(self):
        from app.breeding import service
        from app.db.schema import Horse, Race, RaceResult
        from app.game_calendar import START_YEAR
        db = make_db()
        a, b, oa, ob, horses = seed_two_countries(db)
        race = db.query(Race).first()
        # active horse: 5 G1 wins (already 1) -> add 4 more years
        star = horses[0]
        for i in range(4):
            db.add(RaceResult(race_id=race.race_id, horse_id=star.horse_id,
                              year=START_YEAR + 11 + i, month=5, week=4,
                              rank=1, prize=100000))
        # sire with offspring G1 20 wins, broodmare with 7
        sire = Horse(name="大種牡馬", sex="male", birth_year=START_YEAR - 5,
                     speed=0.8, stamina=0.7, status="retired",
                     owner_id=oa.owner_id)
        dam = Horse(name="大繁殖牝馬", sex="female",
                    birth_year=START_YEAR - 5, speed=0.7, stamina=0.8,
                    status="retired", owner_id=ob.owner_id)
        db.add_all([sire, dam]); db.flush()
        foal = Horse(name="名産駒", sex="male", birth_year=START_YEAR + 5,
                     speed=0.9, stamina=0.8, status="active",
                     father_id=sire.horse_id, mother_id=dam.horse_id,
                     owner_id=oa.owner_id)
        db.add(foal); db.flush()
        for i in range(20):
            db.add(RaceResult(race_id=race.race_id, horse_id=foal.horse_id,
                              year=START_YEAR + 20 + i, month=5, week=4,
                              rank=1, prize=100000))
        db.commit()
        events = service.evaluate_hall_of_fame(db, START_YEAR + 40)
        db.commit()
        self.assertTrue(events)
        hall = service.hall_of_fame(db)
        by_cat = {(h["name"], h["category"]) for h in hall}
        self.assertIn((star.name, "active"), by_cat)
        self.assertIn(("大種牡馬", "sire"), by_cat)
        self.assertIn(("大繁殖牝馬", "broodmare"), by_cat)
        # country recorded at evaluation time
        sire_entry = [h for h in hall if h["name"] == "大種牡馬"][0]
        self.assertEqual(sire_entry["country_id"], a.country_id)
        dam_entry = [h for h in hall if h["name"] == "大繁殖牝馬"][0]
        self.assertEqual(dam_entry["country_id"], b.country_id)
        # no duplicates on re-evaluation
        self.assertEqual(service.evaluate_hall_of_fame(db, START_YEAR + 41), [])
        # filters
        self.assertTrue(service.hall_of_fame(db, country_id=a.country_id))
        self.assertTrue(all(h["category"] == "sire" for h in
                            service.hall_of_fame(db, category="sire")))
        db.close()

    def test_race_history_yearly_winners(self):
        from app.breeding import service
        from app.db.schema import Race, RaceResult
        from app.game_calendar import START_YEAR
        db = make_db()
        seed_two_countries(db)
        race = db.query(Race).first()
        hist = service.race_history(db, race.race_id)
        self.assertEqual(hist["race_name"], race.name)
        self.assertEqual(hist["country_label"], "A国（スピード寄り）")
        self.assertEqual([y["year"] for y in hist["years"]],
                         [START_YEAR + 10])
        self.assertEqual([p["rank"] for p in hist["years"][0]["podium"]],
                         [1, 2, 3])
        self.assertIsNone(service.race_history(db, 99999))
        db.close()


class TestNickAndInbreedingTraits(unittest.TestCase):
    def test_nick_changes_over_time(self):
        from app.breeding.pedigree import index_horses
        from app.breeding.theory import evaluate_mating, nick_table, nick_score
        def H(i, father=None, mother=None, sex="male"):
            return {"horse_id": i, "name": f"H{i}", "father_id": father,
                    "mother_id": mother, "sex": sex, "speed": 0.6,
                    "stamina": 0.6, "birth_year": 1000}
        horses = [H(1), H(2), H(3, father=1), H(4, father=2),
                  H(5, father=4, sex="female"), H(6, father=3, mother=5),
                  H(7, father=3, mother=5), H(8, father=4, mother=5)]
        by_id = index_horses(horses)
        # old wins only: nick looks good in the past, fades by now
        old = ([{"horse_id": 6, "rank": 1, "prize": 1, "year": 1010}] * 8
               + [{"horse_id": 7, "rank": 5, "prize": 0, "year": 1030}] * 8
               + [{"horse_id": 8, "rank": 1, "prize": 1, "year": 1030}] * 8
               + [{"horse_id": 8, "rank": 5, "prize": 0, "year": 1010}] * 8)
        past = nick_score(nick_table(by_id, old, current_year=1012), by_id, 3, 5)
        now = nick_score(nick_table(by_id, old, current_year=1032), by_id, 3, 5)
        self.assertGreater(past["score"], now["score"])
        ev = evaluate_mating(by_id, old, 3, 5, current_year=1032)
        self.assertIn("trend_8y", ev["nick"])

    def test_inbreeding_ancestor_traits_inherited(self):
        from app.breeding.pedigree import index_horses
        from app.breeding.theory import evaluate_mating
        def H(i, father=None, mother=None, sex="male", **kw):
            d = {"horse_id": i, "name": f"H{i}", "father_id": father,
                 "mother_id": mother, "sex": sex, "speed": 0.6,
                 "stamina": 0.6, "birth_year": 1000, "health": 0.9,
                 "temper": "normal", "preferred_distance": 1800,
                 "surface_preference": "turf", "running_style": "front"}
            d.update(kw)
            return d
        # strong long-distance dirt ancestor, fragile health
        ancestor = H(1, speed=0.9, stamina=0.9, preferred_distance=3000,
                     surface_preference="dirt", running_style="close",
                     temper="fragile", health=0.4)
        horses = [ancestor, H(2, sex="female"),
                  H(3, father=1, mother=2), H(4, father=1, mother=2, sex="female")]
        ev = evaluate_mating(index_horses(horses), [], 3, 4, current_year=1030)
        self.assertGreater(ev["inbreeding_coefficient"], 0)
        inh = ev["inherited_traits"]
        self.assertGreaterEqual(inh["preferred_distance"], 2400)
        self.assertEqual(inh["surface_preference"], "dirt")
        self.assertEqual(inh["running_style"], "close")
        self.assertGreater(inh["health_risk"], 0)
        self.assertGreater(inh["temper_risk"], 0)
        self.assertGreater(inh["ability_bonus"], 0)
        self.assertTrue(ev["inbreeding_ancestors"])

    def test_aptitude_params_in_detail_and_exchange(self):
        from app.breeding import service
        from app.exchange import build_payload, import_code, issue_code
        db = make_db()
        a, b, oa, ob, horses = seed_two_countries(db)
        h = horses[0]
        h.preferred_distance = 2400
        h.surface_preference = "dirt"
        db.commit()
        detail = service.horse_detail(db, h.horse_id)
        self.assertEqual(detail["preferred_distance"], 2400)
        self.assertEqual(detail["surface_preference"], "dirt")
        self.assertTrue(detail["country_label"])
        code = issue_code(db, h, "テスト世界", "W-TEST", 1010)
        db2 = make_db()
        seed_two_countries(db2)
        imported = import_code(db2, code, 1010)
        self.assertEqual(imported.preferred_distance, 2400)
        self.assertEqual(imported.surface_preference, "dirt")
        db.close(); db2.close()


class TestMareRetirement(unittest.TestCase):
    def test_retired_mare_becomes_broodmare_unless_dead(self):
        # 引退した牝馬は、予後不良（死亡）でなければ基本的に
        # 繁殖牝馬（status=retired）として繁殖候補になる。
        # 牡馬も同様に種牡馬入りする（条件は同じ引退判定）。
        from app.core.simulation_engine import SimulationEngine
        from app.db.schema import Horse
        from app.game_calendar import START_YEAR
        db = make_db()
        mare = Horse(name="引退牝馬", sex="female",
                     birth_year=START_YEAR - 7, speed=0.6, stamina=0.6,
                     status="active", health=0.9)
        stallion = Horse(name="引退牡馬", sex="male",
                         birth_year=START_YEAR - 7, speed=0.6, stamina=0.6,
                         status="active", health=0.9)
        dead_mare = Horse(name="予後不良牝馬", sex="female",
                          birth_year=START_YEAR - 7, speed=0.6, stamina=0.6,
                          status="dead", health=0.0)
        db.add_all([mare, stallion, dead_mare]); db.commit()
        eng = SimulationEngine(db)
        eng.year = START_YEAR
        eng.lifecycle_phase()
        db.commit()
        # 8歳到達で引退確率1.0 -> 両性とも繁殖入り、死亡馬はそのまま
        self.assertEqual(mare.status, "retired")
        self.assertEqual(stallion.status, "retired")
        self.assertEqual(dead_mare.status, "dead")
        db.close()
