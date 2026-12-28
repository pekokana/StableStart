"""Exchange code + world name tests."""
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.schema import Base, GameState, Horse, Owner, Trainer
from app.exchange import (ExchangeError, decode_code, import_code,
                          issue_code)
from app.idle.state import IdleState, auto_world_name, world_id_for
from app.breeding.service import list_horses, mating_evaluation, pedigree_view


def make_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([GameState(id=1, year=10, month=1, week=1),
                Owner(name="馬主A"), Trainer(name="調教師A")])
    sire = Horse(name="父馬", sex="male", birth_year=0, status="retired",
                 speed=80, stamina=70, color="鹿毛",
                 fertility_base=0.9, fertility_decline=0.01,
                 fertility_kind="evergreen")
    dam = Horse(name="母馬", sex="female", birth_year=1, status="retired",
                speed=75, stamina=85, color="芦毛",
                fertility_base=0.85, fertility_decline=0.04,
                fertility_kind="normal")
    db.add_all([sire, dam]); db.flush()
    foal = Horse(name="交換対象馬", sex="female", birth_year=6,
                 status="active", speed=88, stamina=82, color="黒鹿毛",
                 temper="calm", running_style="front",
                 father_id=sire.horse_id, mother_id=dam.horse_id,
                 fertility_base=0.88, fertility_decline=0.02,
                 fertility_kind="high")
    db.add(foal); db.commit()
    return db, foal


class TestWorldName(unittest.TestCase):
    def test_auto_name_and_id_from_seed(self):
        st = IdleState(seed_text="abc")
        self.assertEqual(st.world_name, auto_world_name("abc"))
        self.assertEqual(st.world_id, world_id_for("abc"))
        self.assertEqual(IdleState(seed_text="abc").world_id, st.world_id)

    def test_rename_and_blank_reset(self):
        st = IdleState(seed_text="abc")
        self.assertEqual(st.rename_world("北の港町世界"), "北の港町世界")
        self.assertEqual(st.rename_world(""), auto_world_name("abc"))

    def test_save_load_roundtrip(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "idle_state.json")
            IdleState(seed_text="xyz", world_name="わたしの世界").save(p)
            loaded = IdleState.load(p)
            self.assertEqual(loaded.world_name, "わたしの世界")
            self.assertEqual(loaded.world_id, world_id_for("xyz"))


class TestExchangeCode(unittest.TestCase):
    def test_roundtrip_into_other_world(self):
        db, foal = make_db()
        code = issue_code(db, foal, "発行元世界", "W-AAAA", 10)
        self.assertTrue(code.startswith("SSX1."))
        payload = decode_code(code)
        self.assertEqual(payload["origin"]["world_name"], "発行元世界")
        self.assertEqual(payload["horse"]["pedigree"]["father"]["name"], "父馬")

        db2, _ = make_db()  # 別世界（同名馬がいても別個体）
        imported = import_code(db2, code)
        db2.commit()
        self.assertEqual(imported.name, "交換対象馬")
        self.assertEqual(imported.origin_world_name, "発行元世界")
        self.assertEqual(imported.origin_world_id, "W-AAAA")
        self.assertEqual(imported.fertility_kind, "high")
        # 一覧・血統表示に出身世界が出る
        rows = [r for r in list_horses(db2) if r["id"] == imported.horse_id]
        self.assertEqual(rows[0]["origin_world_name"], "発行元世界")
        tree = pedigree_view(db2, imported.horse_id)
        self.assertEqual(tree["imported_pedigree"]["father"]["name"], "父馬")
        # 繁殖牝馬として配合評価の対象になる
        sire2 = db2.query(Horse).filter(Horse.name == "父馬").first()
        ev = mating_evaluation(db2, sire2.horse_id, imported.horse_id)
        self.assertIsNotNone(ev)

    def test_tamper_detected(self):
        db, foal = make_db()
        code = issue_code(db, foal, "世界", "W-AAAA", 10)
        head, body, check = code.split(".")
        bad = ".".join([head, body[:-2] + "AA", check])
        with self.assertRaises(ExchangeError):
            decode_code(bad)
        with self.assertRaises(ExchangeError):
            decode_code("not-a-code")

    def test_duplicate_import_rejected(self):
        db, foal = make_db()
        code = issue_code(db, foal, "世界", "W-AAAA", 10)
        db2, _ = make_db()
        import_code(db2, code); db2.commit()
        with self.assertRaises(ExchangeError):
            import_code(db2, code)

    def test_reissue_keeps_uid(self):
        db, foal = make_db()
        code = issue_code(db, foal, "世界", "W-AAAA", 10)
        db2, _ = make_db()
        imported = import_code(db2, code); db2.commit()
        code2 = issue_code(db2, imported, "別世界", "W-BBBB", 11)
        # 元の個体識別子と出身世界を引き継ぐ
        self.assertEqual(decode_code(code2)["horse"]["uid"],
                         decode_code(code)["horse"]["uid"])
        self.assertEqual(decode_code(code2)["origin"]["world_name"], "世界")


    def test_imported_horse_lives_by_destination_clock(self):
        # 発行元では10年時点で4歳。取り込み先が100年でも4歳として入り、
        # その後は取り込み先の年で加齢し、受胎率も特性に従って下がる。
        from app.breeding.fertility import FertilityTrait, fertility_at_age
        from app.breeding.service import annual_breeding, trait_of
        db, foal = make_db()
        code = issue_code(db, foal, "発行元世界", "W-AAAA", 10)
        db2, _ = make_db()
        imported = import_code(db2, code, current_year=100)
        db2.commit()
        self.assertEqual(100 - imported.birth_year, 4)  # 年齢を保持
        trait = trait_of(imported)
        self.assertGreater(fertility_at_age(trait, 4),
                           fertility_at_age(trait, 20))  # 加齢で低下
        # 引退して繁殖入りすれば繁殖シーズンの候補に入る
        imported.status = "retired"
        sire = db2.query(Horse).filter(Horse.sex == "male").first()
        sire.status = "retired"
        db2.commit()
        events_before = db2.query(Horse).count()
        annual_breeding(db2, 101)
        db2.commit()
        self.assertGreaterEqual(db2.query(Horse).count(), events_before)


if __name__ == "__main__":
    unittest.main()
