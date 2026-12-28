import random, statistics, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.schema import Base
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class FakeTrainer:
    def __init__(self, skill="normal", personality="D"):
        self.skill = skill
        self.personality = personality


class FakeHorse:
    def __init__(self, speed=0.55, stamina=0.55):
        self.speed = speed
        self.stamina = stamina
        self.fatigue = 0.0
        self.health = 0.9
        self.growth_kind = None
        self.ceiling_speed = None
        self.ceiling_stamina = None
        self.growth_rate = None


class TestTrainingGrowth(unittest.TestCase):
    def test_ceiling_is_individual_and_rarely_98(self):
        from app.core.training import generate_growth, ABILITY_CAP
        rng = random.Random(1)
        ceilings = [generate_growth(rng, 0.55, 0.55).ceiling_speed
                    for _ in range(2000)]
        self.assertGreater(statistics.pstdev(ceilings), 0.05)
        self.assertLess(
            sum(1 for c in ceilings if c >= ABILITY_CAP) / len(ceilings),
            0.02)  # 98に届く素質は稀
        self.assertTrue(all(c <= ABILITY_CAP for c in ceilings))

    def test_growth_kinds_and_age_curve(self):
        from app.core.training import age_factor, generate_growth
        # 早熟は若いうち、晩成は遅れて伸びる
        self.assertGreater(age_factor("early", 3), age_factor("early", 7))
        self.assertGreater(age_factor("late", 6), age_factor("late", 3))
        rng = random.Random(2)
        kinds = {generate_growth(rng).kind for _ in range(200)}
        self.assertEqual(kinds, {"early", "normal", "late"})

    def test_foal_inherits_ceiling_tendency(self):
        from app.core.training import GrowthTrait, generate_growth
        sire = GrowthTrait("late", 0.9, 0.9, 1.0)
        dam = GrowthTrait("late", 0.88, 0.88, 1.0)
        rng = random.Random(3)
        foals = [generate_growth(rng, sire=sire, dam=dam)
                 for _ in range(500)]
        self.assertGreater(
            statistics.mean(f.ceiling_speed for f in foals), 0.82)
        self.assertGreater(
            sum(1 for f in foals if f.kind == "late") / len(foals), 0.4)

    def test_trainer_skill_and_personality_change_outcome(self):
        from app.core.training import train_horse

        def run(skill, personality, seed=4):
            rng = random.Random(seed)
            gains, injuries = [], 0
            for _ in range(60):
                h = FakeHorse()
                start = h.speed
                for week in range(48 * 4):
                    age = 2 + week // 48
                    if train_horse(rng, h, FakeTrainer(skill, personality),
                                   age):
                        injuries += 1
                gains.append(h.speed - start)
            return statistics.mean(gains), injuries

        god, _ = run("god", "D")
        bad, _ = run("bad", "D")
        self.assertGreater(god, bad)  # 技量で伸びが変わる

        attack, attack_inj = run("normal", "B")
        safe, safe_inj = run("normal", "A")
        self.assertGreater(attack, safe)        # 攻めは伸びる
        self.assertGreater(attack_inj, safe_inj)  # 代わりに故障が多い

    def test_no_convergence_over_long_training(self):
        # 30年調教しても全馬が同じステータスに収束しない
        from app.core.training import train_horse
        rng = random.Random(5)
        finals = []
        for _ in range(80):
            h = FakeHorse(speed=rng.gauss(0.52, 0.07),
                          stamina=rng.gauss(0.52, 0.07))
            trainer = FakeTrainer(rng.choice(["bad", "normal", "god"]),
                                  rng.choice("ABCD"))
            for week in range(48 * 30):
                age = 2 + week // 48
                train_horse(rng, h, trainer, age)
            finals.append(h.speed)
        self.assertGreater(statistics.pstdev(finals), 0.04)
        self.assertLess(max(finals), 1.0)
        self.assertLess(
            sum(1 for v in finals if v >= 0.98) / len(finals), 0.05)

    def test_engine_training_phase_uses_growth(self):
        from app.core.simulation_engine import SimulationEngine
        from app.db.schema import Horse, Trainer
        db = make_db()
        db.add(Trainer(name="調教師", skill="god", personality="B"))
        for i in range(10):
            db.add(Horse(name=f"馬{i}", sex="male", birth_year=-2,
                         speed=0.55, stamina=0.55, health=0.9,
                         fatigue=0.0, status="active", trainer_id=1))
        db.commit()
        eng = SimulationEngine(db)
        rng = random.Random(6)
        for _ in range(48 * 5):
            eng.training_phase(rng=rng)
        horses = db.query(Horse).all()
        # 成長特性が埋まり、能力にばらつきが出る
        self.assertTrue(all(h.growth_kind for h in horses))
        self.assertGreater(
            statistics.pstdev([h.speed for h in horses]), 0.005)
        self.assertTrue(all(h.speed <= h.ceiling_speed + 1e-9
                            for h in horses))
        db.close()

    def test_growth_view_hides_ceiling(self):
        from app.core.training import growth_view, trait_of
        h = FakeHorse()
        trait_of(h, random.Random(7))
        view = growth_view(h, FakeTrainer("normal", "A"), age=3)
        self.assertIn(view["label"], ("早熟", "普通", "晩成"))
        self.assertNotIn("ceiling_speed", view)
        self.assertIn("room_label", view)


if __name__ == "__main__":
    unittest.main()
