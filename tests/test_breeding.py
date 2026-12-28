import random, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.breeding.pedigree import (ancestor_tree, descendants,
                                   inbreeding_coefficient, index_horses)
from app.breeding.theory import evaluate_mating, lineage_activity, nick_table
from app.breeding.breeders import (BreederState, apply_annual_costs,
                                   apply_prize_share, choose_mating,
                                   settle_year, stud_fee)


def H(i, father=None, mother=None, sex="male", speed=0.5, stamina=0.5):
    return {"horse_id": i, "name": f"H{i}", "father_id": father,
            "mother_id": mother, "sex": sex, "speed": speed,
            "stamina": stamina, "birth_year": 2000 + i}


class TestPedigree(unittest.TestCase):
    def test_unlimited_depth_and_lazy_window(self):
        horses = [H(1)]
        for i in range(2, 32):  # 30 generations of sire line
            horses.append(H(i, father=i - 1))
        by_id = index_horses(horses)
        tree = ancestor_tree(by_id, 31, max_depth=5)
        node, depth = tree, 0
        while node["father"]:
            node, depth = node["father"], depth + 1
        self.assertEqual(depth, 5)
        self.assertTrue(node["has_more"])
        full = ancestor_tree(by_id, 31, max_depth=None)
        node, depth = full, 0
        while node["father"]:
            node, depth = node["father"], depth + 1
        self.assertEqual(depth, 30)

    def test_cycle_safe(self):
        by_id = index_horses([H(1, father=2), H(2, father=1)])
        tree = ancestor_tree(by_id, 1, max_depth=None)  # must terminate
        self.assertTrue(tree["father"]["father"]["cycle"])
        page, total = descendants(by_id, 1)
        self.assertLessEqual(total, 2)

    def test_descendants_paging(self):
        horses = [H(1)] + [H(i, father=1) for i in range(2, 12)]
        horses += [H(20, father=2)]
        by_id = index_horses(horses)
        page, total = descendants(by_id, 1, offset=0, limit=5)
        self.assertEqual(total, 11)
        self.assertEqual(len(page), 5)
        page2, _ = descendants(by_id, 1, offset=10, limit=5)
        self.assertEqual(len(page2), 1)

    def test_inbreeding_known_values(self):
        # parent x offspring mating: F = 0.25
        horses = [H(1), H(2, sex="female"), H(3, father=1, mother=2, sex="female")]
        by_id = index_horses(horses)
        f, crosses = inbreeding_coefficient(by_id, 1, 3)
        self.assertAlmostEqual(f, 0.25, places=3)
        self.assertTrue(crosses)
        # unrelated: F = 0
        f0, _ = inbreeding_coefficient(by_id, 1, 2)
        self.assertEqual(f0, 0.0)
        # half-sib mating: F = 0.125
        horses = [H(1), H(2, sex="female"), H(3, sex="female"),
                  H(4, father=1, mother=2), H(5, father=1, mother=3, sex="female")]
        f2, _ = inbreeding_coefficient(index_horses(horses), 4, 5)
        self.assertAlmostEqual(f2, 0.125, places=3)


class TestTheory(unittest.TestCase):
    def _world(self):
        # sire line A (1->3) x broodmare-sire line B (2->4->mare5):
        # foals 6,7 win a lot; other cross foal 8 loses
        horses = [H(1), H(2), H(3, father=1), H(4, father=2),
                  H(5, father=4, sex="female"), H(6, father=3, mother=5),
                  H(7, father=3, mother=5), H(8, father=3, mother=2)]
        results = ([{"horse_id": 6, "rank": 1, "prize": 10000, "year": 10}] * 5
                   + [{"horse_id": 7, "rank": 1, "prize": 10000, "year": 10}] * 5
                   + [{"horse_id": 8, "rank": 5, "prize": 0, "year": 10}] * 10)
        return index_horses(horses), results

    def test_nick_learning(self):
        by_id, results = self._world()
        table = nick_table(by_id, results)
        self.assertTrue(table)
        best = max(table.values(), key=lambda v: v["score"])
        self.assertGreater(best["score"], 1.0)

    def test_lineage_activity_recent_wins(self):
        by_id, results = self._world()
        act = lineage_activity(by_id, results, current_year=10)
        self.assertIn(1, act)
        self.assertGreater(act[1]["activity"], 0)

    def test_evaluate_mating_breakdown_and_warning(self):
        horses = [H(1), H(2, sex="female"),
                  H(3, father=1, mother=2, sex="female")]
        ev = evaluate_mating(index_horses(horses), [], 1, 3, current_year=10)
        self.assertAlmostEqual(ev["inbreeding_coefficient"], 0.25, places=3)
        self.assertIsNotNone(ev["warning"])
        self.assertIn("nick", ev)
        self.assertIn("lineage_activity", ev)


class TestBreeders(unittest.TestCase):
    def test_prize_share_and_bankruptcy(self):
        b = BreederState("テスト牧場", "gambler", money=1000)
        share = apply_prize_share(b, 10000)
        self.assertEqual(share, 1000)  # 10%
        self.assertEqual(b.wins, 1)
        apply_annual_costs(b, mares=3, foals=1)
        self.assertTrue(settle_year(b, 10))
        self.assertEqual(b.status, "bankrupt")
        self.assertEqual(b.history[-1]["year"], 10)

    def test_personality_mating_choice(self):
        rng = random.Random(1)
        cheap = {"sire_id": 1, "dam_id": 2, "stud_fee": 2000,
                 "evaluation": {"expected_ability": 0.55, "nick_bonus": 0.0,
                                "activity_bonus": 0.0, "inbreeding_risk": 0.0}}
        pricey = {"sire_id": 3, "dam_id": 2, "stud_fee": 400000,
                  "evaluation": {"expected_ability": 0.58, "nick_bonus": 0.02,
                                 "activity_bonus": 0.03, "inbreeding_risk": 0.0}}
        stable = BreederState("安定牧場", "stable", money=500000)
        self.assertEqual(choose_mating(stable, [cheap, pricey], rng)["sire_id"], 1)
        broke = BreederState("貧乏牧場", "stable", money=100)
        self.assertIsNone(choose_mating(broke, [cheap], rng))

    def test_stud_fee_grows_with_record(self):
        self.assertGreater(stud_fee(10, 100000), stud_fee(0, 0))


class TestServiceDB(unittest.TestCase):
    def test_rankings_and_annual_breeding(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from app.db.schema import Base, Country, Horse, Owner, Race, RaceResult, Trainer
        from app.breeding import service
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine)()
        db.add(Country(name="A"))
        db.add(Owner(name="馬主1", ideology="trend", money=1000000, country_id=1))
        db.add(Trainer(name="調教師1", skill="god", personality="A", country_id=1))
        db.add(Race(name="G1レース", grade="G1", distance=2000, country_id=1))
        # foundation + sire + mare + foal
        db.add_all([
            Horse(name="始祖", sex="male", birth_year=1, speed=0.6, stamina=0.6,
                  status="retired", owner_id=1, trainer_id=1),
            Horse(name="種牡馬", sex="male", birth_year=5, speed=0.7, stamina=0.6,
                  father_id=1, status="retired", owner_id=1, trainer_id=1),
            Horse(name="繁殖牝馬", sex="female", birth_year=5, speed=0.6,
                  stamina=0.7, status="retired", owner_id=1, trainer_id=1),
            Horse(name="産駒", sex="male", birth_year=9, speed=0.8, stamina=0.7,
                  father_id=2, mother_id=3, status="active",
                  owner_id=1, trainer_id=1),
        ])
        db.add(RaceResult(race_id=1, horse_id=4, year=10, month=1, week=1,
                          rank=1, prize=10000))
        db.commit()
        self.assertEqual(service.active_horse_ranking(db)[0]["name"], "産駒")
        self.assertEqual(service.sire_ranking(db, year=10)[0]["name"], "種牡馬")
        self.assertEqual(service.broodmare_ranking(db)[0]["best_foal"], "産駒")
        self.assertEqual(service.foals_of(db, 3)[0]["name"], "産駒")
        self.assertEqual(service.list_trainers(db)[0]["wins"], 1)
        self.assertTrue(service.lineage_overview(db))
        ev = service.mating_evaluation(db, 2, 3)
        self.assertIn("score", ev)
        events = service.annual_breeding(db, 10, rng=random.Random(3))
        db.commit()
        self.assertTrue(events)
        breeders = service.breeder_ranking(db)
        self.assertTrue(breeders)
        self.assertTrue(any(b["history"] for b in breeders))
        tree = service.pedigree_view(db, 4, depth=10)
        self.assertEqual(tree["father"]["father"]["name"], "始祖")
        db.close()


if __name__ == "__main__":
    unittest.main()
