import random, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.idle.clock import IdleClock, PRESETS
from app.idle.names import NameDictionary
from app.idle.coat import CoatGenotype, coat_svg
from app.idle.worldmap import generate_map, map_svg
from app.idle.worldgen import generate_world
from app.idle.runner import IdleRunner
from app.idle.state import IdleState

class TestClock(unittest.TestCase):
    def test_headline_preset(self):
        c = IdleClock.from_preset("normal")
        self.assertEqual(c.due_years(600), 10.0)  # 10 min = 10 years
    def test_offline_cap_and_disabled(self):
        self.assertEqual(IdleClock.from_preset("turbo").offline_years(3600), 0)
        c = IdleClock.from_preset("turbo", offline_progress=True, offline_cap_years=5)
        self.assertEqual(c.offline_years(3600), 5)

class TestNames(unittest.TestCase):
    def test_packs_and_prefix(self):
        d = NameDictionary.load()
        rng = random.Random(1)
        names = d.unique_names(rng, 20, owner_prefix="サクラ")
        self.assertEqual(len(set(names)), 20)
        self.assertTrue(all(n.startswith("サクラ") for n in names))

class TestCoat(unittest.TestCase):
    def test_phenotypes(self):
        self.assertEqual(CoatGenotype(("e","e"),("A","A")).phenotype, "chestnut")
        self.assertEqual(CoatGenotype(("E","e"),("a","a")).phenotype, "black")
        self.assertEqual(CoatGenotype(("E","E"),("A","a"),("G","g")).phenotype, "grey")
    def test_inherit_and_svg(self):
        rng = random.Random(2)
        foal = CoatGenotype.random(rng).inherit(CoatGenotype.random(rng), rng)
        self.assertIn("<svg", coat_svg(foal))

class TestMap(unittest.TestCase):
    def test_deterministic_and_kinds(self):
        a, b = generate_map("abc"), generate_map("abc")
        self.assertEqual(a["cells"], b["cells"])
        self.assertIn(generate_map("x", kind="island")["kind"], ["island"])
        self.assertTrue(generate_map("x")["regions"])
        self.assertIn("<svg", map_svg(a))

class TestWorldgen(unittest.TestCase):
    def test_deterministic_world(self):
        w1, w2 = generate_world("北の港町"), generate_world("北の港町")
        self.assertEqual([c["name"] for c in w1["countries"]],
                         [c["name"] for c in w2["countries"]])
        self.assertEqual(w1["countries"][0]["horses"][0]["name"],
                         w2["countries"][0]["horses"][0]["name"])
        self.assertEqual(len(w1["countries"]), 3)

class TestRunnerState(unittest.TestCase):
    def test_step_carry(self):
        years = []
        r = IdleRunner(lambda: years.append(1), IdleClock.from_preset("normal"))
        self.assertEqual(r.step(30), 0)   # 0.5 year carried
        self.assertEqual(r.step(30), 1)
        self.assertEqual(len(years), 1)
    def test_state_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            IdleState(seed_text="abc", speed_preset="fast").save(p)
            self.assertEqual(IdleState.load(p).seed_text, "abc")

if __name__ == "__main__":
    unittest.main()
