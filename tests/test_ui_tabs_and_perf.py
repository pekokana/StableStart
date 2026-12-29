"""動作制御タブ配置とDB高速化（index・集計）のテスト。"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault(
    "STABLESTART_DATA_DIR",
    tempfile.mkdtemp(prefix="stablestart-ui-perf-test-"))

from sqlalchemy import create_engine, inspect, text

from app.breeding import service
from app.db.init_db import init_db
from app.db.schema import Base, Horse, Race, RaceResult


class ControlTabTest(unittest.TestCase):
    def test_setup_tab_is_in_control_panel(self):
        html = Path("app/web/templates/observe.html").read_text(
            encoding="utf-8")
        # 通常動作制御タブ → 世界セットアップタブの並び
        control = html.index("通常動作制御")
        setup = html.index("世界セットアップ")
        self.assertLess(control, setup)
        # セットアップは観賞の分類タブ（mainTabs）には無い
        main_tabs = html[html.index('id="mainTabs"'):]
        main_tabs = main_tabs[:main_tabs.index("</nav>")]
        self.assertNotIn("世界セットアップ", main_tabs)
        # セットアップ入力は動作制御パネル内にある
        panel = html[html.index('id="controlCard"'):]
        panel = panel[:panel.index('id="mainTabs"')]
        self.assertIn('id="setupWorldName"', panel)
        self.assertIn("showControlTab('setup')", panel)
        self.assertIn("showControlTab('control')", panel)


class IndexTest(unittest.TestCase):
    def test_indexes_defined(self):
        names = {idx.name for table in Base.metadata.tables.values()
                 for idx in table.indexes}
        for expected in (
                "ix_horses_father", "ix_horses_mother", "ix_horses_owner",
                "ix_horses_trainer", "ix_horses_status",
                "ix_race_results_year_rank", "ix_race_results_horse_year",
                "ix_race_results_race_rank_year",
                "ix_mating_records_sire", "ix_mating_records_dam",
                "ix_historical_events_category_year",
                "ix_owners_country_status", "ix_trainers_country_status",
                "ix_breeders_country_status"):
            self.assertIn(expected, names)

    def test_init_db_adds_indexes_to_existing_save(self):
        init_db()
        from app.db.connection import engine
        inspector = inspect(engine)
        horse_indexes = {i["name"] for i in
                         inspector.get_indexes("horses")}
        self.assertIn("ix_horses_father", horse_indexes)
        result_indexes = {i["name"] for i in
                          inspector.get_indexes("race_results")}
        self.assertIn("ix_race_results_year_rank", result_indexes)
        # 二度呼んでも壊れない
        init_db()


class ResultStatsTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        from sqlalchemy.orm import sessionmaker
        self.db = sessionmaker(bind=self.engine)()
        self.db.add_all([
            Race(race_id=1, name="G1戦", grade="G1"),
            Race(race_id=2, name="条件戦", grade="条件"),
            Horse(horse_id=1, name="馬A", sex="male", status="active",
                  birth_year=1000),
            Horse(horse_id=2, name="馬B", sex="female", status="active",
                  birth_year=1000),
            RaceResult(race_id=1, horse_id=1, year=1002, month=1, week=1,
                       rank=1, prize=100.0),
            RaceResult(race_id=2, horse_id=1, year=1002, month=2, week=1,
                       rank=1, prize=10.0),
            RaceResult(race_id=1, horse_id=1, year=1003, month=1, week=1,
                       rank=2, prize=40.0),
            RaceResult(race_id=1, horse_id=2, year=1003, month=1, week=1,
                       rank=1, prize=100.0),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_result_stats_sql_aggregation(self):
        stats = service._result_stats(self.db)
        self.assertEqual(stats[1], {"starts": 3, "wins": 2,
                                    "prize": 150.0, "graded_wins": 1})
        self.assertEqual(stats[2]["wins"], 1)
        self.assertEqual(stats[2]["graded_wins"], 1)

    def test_result_stats_year_and_horse_filter(self):
        stats = service._result_stats(self.db, year=1003,
                                      horse_ids=[1])
        self.assertEqual(list(stats), [1])
        self.assertEqual(stats[1]["starts"], 1)
        self.assertEqual(stats[1]["wins"], 0)
        self.assertEqual(service._result_stats(self.db, horse_ids=[]), {})

    def test_race_winners_years_distinct(self):
        result = service.race_winners(self.db)
        self.assertEqual(result["years"], [1003, 1002])
        self.assertEqual(result["year"], 1003)
        self.assertEqual(result["winners"][0]["horse_name"], "馬B")
        self.assertEqual(len(result["winners"][0]["podium"]), 2)


if __name__ == "__main__":
    unittest.main()
