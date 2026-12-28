import os, tempfile, unittest
os.environ.setdefault("STABLESTART_DATA_DIR", tempfile.mkdtemp())
from app.idle.state import IdleState, world_id_for, auto_world_name

class TestWorldSetupState(unittest.TestCase):
    def test_fresh_state_unconfigured(self):
        s = IdleState.load("/nonexistent/idle_state.json")
        self.assertFalse(s.configured)
    def test_apply_setup(self):
        s = IdleState(); s.apply_setup("北の港町", "テスト世界")
        self.assertTrue(s.configured); self.assertEqual(s.world_name, "テスト世界")
        self.assertEqual(s.world_id, world_id_for("北の港町"))
    def test_apply_setup_blank_name_auto(self):
        s = IdleState(); s.apply_setup("abc", "")
        self.assertEqual(s.world_name, auto_world_name("abc"))
    def test_old_state_file_configured(self):
        import json, pathlib
        d = tempfile.mkdtemp(); p = pathlib.Path(d)/"idle_state.json"
        p.write_text(json.dumps({"seed_text": "x"}))
        self.assertTrue(IdleState.load(str(p)).configured)

class TestWorldSetupApi(unittest.TestCase):
    def test_setup_flow(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with TestClient(app) as c:
            st = c.get("/idle/status").json()
            self.assertIn("configured", st)
            # 確認なし再作成は弾く
            r = c.post("/idle/world-setup", json={"seed":"s1","recreate":True})
            self.assertEqual(r.status_code, 400)
            # シード＋世界名で再作成
            r = c.post("/idle/world-setup", json={"seed":"北の港町","world_name":"港町世界","recreate":True,"confirm":True})
            self.assertEqual(r.status_code, 200, r.text)
            d = r.json(); self.assertTrue(d["recreated"]); self.assertEqual(d["world_name"], "港町世界")
            self.assertEqual(d["world_id"], world_id_for("北の港町"))
            feed = c.get("/idle/feed").json()
            self.assertTrue(feed["horses"])
            # そのまま使う（名前だけ確定）
            r = c.post("/idle/world-setup", json={"world_name":"改名世界","recreate":False})
            self.assertEqual(r.json()["world_name"], "改名世界")
            self.assertFalse(r.json()["recreated"])
if __name__ == "__main__":
    unittest.main()
