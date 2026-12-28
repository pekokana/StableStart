import random, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.breeding.fertility import (FertilityTrait, attempt_conception,
                                    conception_probability,
                                    fertility_at_age, generate_fertility)
from app.breeding.breeders import BreederState, choose_mating


class TestAgeCurve(unittest.TestCase):
    def test_young_high_old_low(self):
        t = FertilityTrait(base=0.85, decline=0.045, kind="normal")
        self.assertEqual(fertility_at_age(t, 2), 0.0)      # 繁殖年齢前
        self.assertAlmostEqual(fertility_at_age(t, 6), 0.85)  # ピーク
        self.assertLess(fertility_at_age(t, 15), fertility_at_age(t, 10))
        self.assertLess(fertility_at_age(t, 25), 0.45)

    def test_evergreen_stays_high_until_death(self):
        rng = random.Random(7)
        traits = [generate_fertility(rng) for _ in range(2000)]
        evergreen = [t for t in traits if t.kind == "evergreen"]
        self.assertTrue(evergreen)  # 一定割合で生まれる
        for t in evergreen:
            # 25歳でも異常に高いまま
            self.assertGreater(fertility_at_age(t, 25), 0.85)

    def test_low_fertility_even_when_young(self):
        rng = random.Random(11)
        traits = [generate_fertility(rng) for _ in range(2000)]
        low = [t for t in traits if t.kind == "low"]
        self.assertTrue(low)
        for t in low:
            self.assertLess(fertility_at_age(t, 5), 0.5)  # 若くても低い

    def test_fragile_declines_fast(self):
        fragile = FertilityTrait(base=0.88, decline=0.14, kind="fragile")
        normal = FertilityTrait(base=0.88, decline=0.045, kind="normal")
        self.assertLess(fertility_at_age(fragile, 18),
                        fertility_at_age(normal, 18) * 0.6)


class TestInheritance(unittest.TestCase):
    def test_evergreen_family_emerges(self):
        rng = random.Random(3)
        evergreen = FertilityTrait(0.95, 0.002, "evergreen")
        normal = FertilityTrait(0.85, 0.045, "normal")
        kids = [generate_fertility(rng, evergreen, normal)
                for _ in range(500)]
        rate = sum(1 for k in kids if k.kind == "evergreen") / len(kids)
        # 無関係な生成（約6%）より明確に受け継がれる
        self.assertGreater(rate, 0.15)

    def test_low_family_and_base_inheritance(self):
        rng = random.Random(5)
        low_a = FertilityTrait(0.30, 0.04, "low")
        low_b = FertilityTrait(0.35, 0.04, "low")
        kids = [generate_fertility(rng, low_a, low_b) for _ in range(500)]
        self.assertLess(sum(k.base for k in kids) / len(kids), 0.55)
        high_a = FertilityTrait(0.95, 0.03, "high")
        high_b = FertilityTrait(0.94, 0.03, "high")
        kids2 = [generate_fertility(rng, high_a, high_b) for _ in range(500)]
        self.assertGreater(sum(k.base for k in kids2) / len(kids2), 0.8)


class TestConception(unittest.TestCase):
    def test_probability_combines_both_parents(self):
        prime = FertilityTrait(0.85, 0.045, "normal")
        p = conception_probability(prime, 6, prime, 6)
        self.assertAlmostEqual(p, 0.85 * 0.85, places=3)
        low = FertilityTrait(0.30, 0.04, "low")
        self.assertLess(conception_probability(low, 5, prime, 6), 0.3)
        # 常緑型の老馬は、若い低受胎型より受胎しやすい
        evergreen = FertilityTrait(0.95, 0.002, "evergreen")
        self.assertGreater(
            conception_probability(evergreen, 24, prime, 6),
            conception_probability(low, 5, prime, 6))

    def test_seeded_roll_reproducible_and_calibrated(self):
        prime = FertilityTrait(0.85, 0.045, "normal")
        rng1, rng2 = random.Random(42), random.Random(42)
        seq1 = [attempt_conception(rng1, prime, 6, prime, 6)[0]
                for _ in range(50)]
        seq2 = [attempt_conception(rng2, prime, 6, prime, 6)[0]
                for _ in range(50)]
        self.assertEqual(seq1, seq2)  # シード固定で再現可能
        rng = random.Random(99)
        hits = sum(attempt_conception(rng, prime, 6, prime, 6)[0]
                   for _ in range(4000))
        self.assertAlmostEqual(hits / 4000, 0.7225, delta=0.03)


class TestBreederFertilityPreference(unittest.TestCase):
    def test_stable_prefers_high_conception(self):
        base = {"dam_id": 2, "stud_fee": 5000,
                "evaluation": {"expected_ability": 0.60, "nick_bonus": 0.0,
                               "activity_bonus": 0.0,
                               "inbreeding_risk": 0.0}}
        risky = {**base, "sire_id": 1, "conception_probability": 0.25}
        safe = {**base, "sire_id": 3, "conception_probability": 0.85}
        stable = BreederState("安定牧場", "stable", money=500000)
        chosen = choose_mating(stable, [risky, safe], random.Random(1))
        self.assertEqual(chosen["sire_id"], 3)


class TestBreedingSeasonDB(unittest.TestCase):
    def _db(self, sire_kind="low", dam_kind="low"):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from app.db.schema import (Base, Country, Horse, Owner, Trainer)
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine)()
        db.add(Country(name="A"))
        db.add(Owner(name="馬主1", ideology="trend", money=1000000,
                     country_id=1))
        db.add(Trainer(name="調教師1", skill="god", personality="A",
                       country_id=1))
        db.add_all([
            Horse(name="低受胎種牡馬", sex="male", birth_year=5, speed=0.7,
                  stamina=0.6, status="retired", owner_id=1, trainer_id=1,
                  fertility_base=0.20, fertility_decline=0.04,
                  fertility_kind=sire_kind),
            Horse(name="低受胎牝馬", sex="female", birth_year=5, speed=0.6,
                  stamina=0.7, status="retired", owner_id=1, trainer_id=1,
                  fertility_base=0.20, fertility_decline=0.04,
                  fertility_kind=dam_kind),
        ])
        db.commit()
        return db

    def test_season_events_and_non_conception_economy(self):
        from app.breeding import service
        from app.db.schema import HistoricalEvent, MatingRecord
        db = self._db()
        # 低受胎同士（推定4%）はほぼ不受胎。複数年回して記録を確認
        all_events = []
        for year in range(10, 16):
            all_events += service.annual_breeding(
                db, year, rng=random.Random(year))
            db.commit()
        text = "\n".join(all_events)
        self.assertIn("繁殖シーズン開始", text)
        self.assertIn("種付け", text)
        self.assertIn("不受胎", text)
        self.assertIn("繁殖シーズン終了", text)
        records = db.query(MatingRecord).all()
        self.assertTrue(records)
        failed = [r for r in records if not r.conceived]
        self.assertTrue(failed)
        for r in failed:
            self.assertIsNone(r.foal_id)
            # 不受胎返金は種付け料の半額
            self.assertAlmostEqual(r.fee_refunded, r.stud_fee * 0.5)
            self.assertLess(r.conception_probability, 0.1)
        # 出来事フィード（historical_events）に繁殖イベントが残る
        feed = db.query(HistoricalEvent).filter(
            HistoricalEvent.category == "breeding").all()
        self.assertTrue(any("不受胎" in e.description for e in feed))
        # ランキングに推定受胎率と実績が載る（産駒なしでも表示）
        sires = service.sire_ranking(db)
        row = [r for r in sires if r["name"] == "低受胎種牡馬"]
        self.assertTrue(row)
        self.assertEqual(row[0]["fertility_label"], "低受胎型")
        self.assertGreater(row[0]["matings"], 0)
        self.assertIsNotNone(row[0]["conception_rate_actual"])
        self.assertLess(row[0]["estimated_fertility"], 0.25)
        mares = service.broodmare_ranking(db)
        self.assertTrue(any(r["name"] == "低受胎牝馬" for r in mares))
        db.close()

    def test_conception_birth_and_foal_inherits_trait(self):
        from app.breeding import service
        from app.db.schema import GameState, Horse, MatingRecord
        db = self._db()
        # 常緑型×高受胎型に差し替えるとほぼ受胎する
        sire = db.query(Horse).filter(Horse.sex == "male").first()
        dam = db.query(Horse).filter(Horse.sex == "female").first()
        sire.fertility_base, sire.fertility_decline = 0.97, 0.001
        sire.fertility_kind = "evergreen"
        sire.birth_year = -10          # 20歳でも常緑型は衰えない
        dam.fertility_base, dam.fertility_kind = 0.96, "high"
        db.commit()
        events = service.annual_breeding(db, 10, rng=random.Random(2))
        db.commit()
        text = "\n".join(events)
        self.assertIn("受胎", text)
        self.assertIn("誕生", text)
        rec = db.query(MatingRecord).filter(
            MatingRecord.conceived == 1).first()
        self.assertIsNotNone(rec)
        foal = db.query(Horse).get(rec.foal_id)
        self.assertIsNotNone(foal.fertility_base)   # 特性が遺伝して付与
        self.assertIsNotNone(foal.fertility_kind)
        db.add(GameState(year=10, month=1, week=1)); db.commit()
        ev = service.mating_evaluation(db, sire.horse_id, dam.horse_id)
        self.assertGreater(ev["conception_probability"], 0.8)
        self.assertEqual(ev["sire_fertility_label"], "常緑型")
        db.close()


if __name__ == "__main__":
    unittest.main()
