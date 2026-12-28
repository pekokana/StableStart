import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.schema import Base
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class TestBirthYearAndRaces(unittest.TestCase):
    def test_world_generation_birth_year_positive(self):
        from app.game_calendar import START_YEAR
        from app.world.generator import create_seeds, WorldGenerator
        from app.db.seeder.world_seeder import WorldSeeder
        from app.db.schema import Horse
        db = make_db()
        world = WorldGenerator(create_seeds("testseed", "2026-05-06")).generate()
        WorldSeeder(db).seed(world)
        horses = db.query(Horse).all()
        self.assertTrue(horses)
        for h in horses:
            self.assertGreater(h.birth_year, 0)
            self.assertTrue(2 <= START_YEAR - h.birth_year <= 6)
        db.close()

    def test_engine_starts_at_start_year(self):
        from app.game_calendar import START_YEAR
        from app.core.simulation_engine import SimulationEngine
        db = make_db()
        eng = SimulationEngine(db)
        self.assertEqual(START_YEAR, 1000)
        self.assertEqual(eng.year, START_YEAR)
        db.close()

    def test_race_list_and_yearly_winners(self):
        from app.breeding import service
        from app.db.schema import (Country, GameState, Horse, Race,
                                   RaceCalendar, RaceResult)
        from app.game_calendar import START_YEAR
        db = make_db()
        db.add(GameState(id=1, year=START_YEAR + 1, month=1, week=1))
        country = Country(name="A")
        db.add(country); db.flush()
        race = Race(name="疾風クラシック", grade="G1", distance=2400,
                    prize=100000, country_id=country.country_id)
        db.add(race); db.flush()
        db.add(RaceCalendar(race_id=race.race_id, year=START_YEAR,
                            month=5, week=4))
        winner = Horse(name="勝ち馬", sex="male",
                       birth_year=START_YEAR - 3, status="active")
        loser = Horse(name="負け馬", sex="female",
                      birth_year=START_YEAR - 3, status="active")
        db.add_all([winner, loser]); db.flush()
        db.add_all([
            RaceResult(race_id=race.race_id, horse_id=winner.horse_id,
                       year=START_YEAR, month=5, week=4, rank=1,
                       prize=100000),
            RaceResult(race_id=race.race_id, horse_id=loser.horse_id,
                       year=START_YEAR, month=5, week=4, rank=2, prize=0),
        ])
        db.commit()

        races = service.list_races(db)
        self.assertEqual(len(races), 1)
        self.assertEqual(races[0]["name"], "疾風クラシック")
        self.assertEqual(races[0]["grade"], "G1")
        self.assertEqual((races[0]["month"], races[0]["week"]), (5, 4))

        d = service.race_winners(db)
        self.assertEqual(d["year"], START_YEAR)
        self.assertEqual(d["years"], [START_YEAR])
        self.assertEqual(len(d["winners"]), 1)
        self.assertEqual(d["winners"][0]["horse_id"], winner.horse_id)
        self.assertEqual(d["winners"][0]["horse_name"], "勝ち馬")

        empty = service.race_winners(db, year=START_YEAR + 1)
        self.assertEqual(empty["winners"], [])
        db.close()


if __name__ == "__main__":
    unittest.main()
