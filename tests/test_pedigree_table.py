import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.breeding.pedigree_table import (build_pedigree_table,
                                         register_cell_field,
                                         unregister_cell_field)


def horse(hid, name, sex="male", father=None, mother=None, **kw):
    d = {"horse_id": hid, "name": name, "sex": sex,
         "birth_year": 990 + hid, "father_id": father,
         "mother_id": mother, "color": "bay", "status": "active",
         "origin_world_name": None}
    d.update(kw)
    return d


def family():
    # 1=本馬, 2=父, 3=母, 4=父父(創設), 5=父母, 6=母父=4(クロス), 7=母母
    horses = [horse(1, "本馬", father=2, mother=3),
              horse(2, "父馬", father=4, mother=5),
              horse(3, "母馬", sex="female", father=4, mother=7),
              horse(4, "始祖"),
              horse(5, "父の母", sex="female"),
              horse(7, "母の母", sex="female")]
    return {h["horse_id"]: h for h in horses}


class TestPedigreeTable(unittest.TestCase):
    def test_grid_layout_sire_top_dam_bottom(self):
        table = build_pedigree_table(family(), 1, generations=2)
        self.assertEqual(table["row_count"], 4)
        cells = {(c["generation"], c["index"]): c for c in table["cells"]}
        self.assertEqual(cells[(0, 0)]["rowspan"], 4)
        self.assertEqual(cells[(1, 0)]["name"], "父馬")
        self.assertEqual(cells[(1, 0)]["side"], "sire")
        self.assertEqual(cells[(1, 1)]["name"], "母馬")
        self.assertEqual(cells[(1, 1)]["side"], "dam")
        self.assertEqual(cells[(1, 1)]["row"], 2)
        self.assertEqual(cells[(2, 0)]["name"], "始祖")
        self.assertEqual(cells[(2, 2)]["name"], "始祖")

    def test_lineage_founding_and_cross(self):
        table = build_pedigree_table(family(), 1, generations=2)
        cells = {(c["generation"], c["index"]): c for c in table["cells"]}
        # 父の系統は始祖系、始祖自身は創設系統＋創設世代
        self.assertEqual(cells[(1, 0)]["lineage"], "始祖系")
        self.assertEqual(cells[(2, 0)]["lineage"], "創設系統")
        self.assertTrue(cells[(2, 0)]["founding"])
        # 始祖は父方2代・母方2代に出るのでクロス 2x2
        self.assertEqual(cells[(2, 0)]["cross"], "2x2")
        self.assertEqual(cells[(2, 2)]["cross"], "2x2")
        keys = [i["key"] for i in cells[(2, 0)]["items"]]
        self.assertIn("lineage", keys)
        self.assertIn("cross", keys)
        self.assertIn("founding", keys)

    def test_unknown_and_imported_cells(self):
        by_id = {1: horse(1, "持ち込み馬",
                          origin_world_name="モリヒカリ世界")}
        imported = {"father": {"name": "外の父", "sex": "male",
                               "birth_year": 980,
                               "father": {"name": "外の祖父",
                                          "sex": "male"},
                               "mother": None},
                    "mother": None}
        table = build_pedigree_table(by_id, 1, generations=2,
                                     imported=imported)
        cells = {(c["generation"], c["index"]): c for c in table["cells"]}
        self.assertEqual(cells[(1, 0)]["name"], "外の父")
        self.assertTrue(cells[(1, 0)]["imported"])
        self.assertIsNone(cells[(1, 0)]["id"])
        self.assertEqual(cells[(2, 0)]["name"], "外の祖父")
        self.assertTrue(cells[(1, 1)]["unknown"])
        self.assertEqual(cells[(1, 1)]["name"], "不明")
        # 本馬マスには出身世界バッジ
        origin = [i for i in cells[(0, 0)]["items"]
                  if i["key"] == "origin"]
        self.assertEqual(origin[0]["value"], "モリヒカリ世界")

    def test_generations_capped_and_has_more(self):
        table = build_pedigree_table(family(), 1, generations=99)
        self.assertEqual(table["generations"], 6)
        self.assertEqual(table["row_count"], 64)
        table2 = build_pedigree_table(family(), 1, generations=1)
        father = [c for c in table2["cells"]
                  if c["generation"] == 1 and c["index"] == 0][0]
        self.assertTrue(father["has_more"])

    def test_register_custom_field(self):
        register_cell_field("temper", "badge", "気性",
                            lambda ctx: "気性: 穏やか"
                            if ctx["name"] == "本馬" else None)
        try:
            table = build_pedigree_table(family(), 1, generations=1)
            subject = table["cells"][0]
            self.assertIn("temper",
                          [i["key"] for i in subject["items"]])
            self.assertIn("temper",
                          [f["key"] for f in table["field_defs"]])
        finally:
            unregister_cell_field("temper")

    def test_service_pedigree_view_has_table(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from app.db.schema import Base, Horse
        from app.breeding import service
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine)()
        sire = Horse(name="父馬", sex="male", birth_year=990,
                     status="breeding", color="bay")
        dam = Horse(name="母馬", sex="female", birth_year=991,
                    status="breeding", color="black")
        db.add_all([sire, dam]); db.flush()
        foal = Horse(name="仔馬", sex="male", birth_year=1000,
                     status="active", color="chestnut",
                     father_id=sire.horse_id, mother_id=dam.horse_id)
        db.add(foal); db.commit()
        tree = service.pedigree_view(db, foal.horse_id, depth=5)
        self.assertIn("table", tree)
        self.assertEqual(tree["table"]["generations"], 5)
        self.assertEqual(tree["table"]["row_count"], 32)
        names = [c["name"] for c in tree["table"]["cells"]]
        self.assertIn("父馬", names)
        self.assertIn("母馬", names)
        # 毛色アイコン項目が入る
        coat = [i for c in tree["table"]["cells"] for i in c["items"]
                if i["key"] == "coat"]
        self.assertTrue(coat and coat[0].get("icon_svg"))
        db.close()


if __name__ == "__main__":
    unittest.main()
