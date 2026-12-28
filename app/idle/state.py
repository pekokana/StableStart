"""JSON state for the idle layer (settings + last-seen timestamp).
Kept beside the existing SQLite DB; the simulation data itself stays
in the DB via the existing GameState table.

World identity: each player names their world at game start
(world_name).  If left blank, a name is generated deterministically
from the seed.  world_id is a short seed-derived identifier so
exchange codes can tell which world a horse came from even when two
players pick the same world name.
"""
import hashlib, json, os, random, tempfile, time
from dataclasses import dataclass, asdict, fields
from pathlib import Path

_SYLLABLES = ["アオ", "カゼ", "ホシ", "ウミ", "モリ", "ソラ", "ツキ",
              "ハナ", "ユキ", "アカ", "シロ", "クロ", "ミドリ", "ヒカリ"]


def world_id_for(seed_text):
    """Seed-derived world identifier (stable for the same seed)."""
    h = hashlib.sha256(f"world:{seed_text}".encode()).hexdigest()
    return "W-" + h[:10].upper()


def auto_world_name(seed_text):
    """Deterministic fallback world name from the seed."""
    rng = random.Random(int(hashlib.sha256(
        f"worldname:{seed_text}".encode()).hexdigest(), 16))
    return rng.choice(_SYLLABLES) + rng.choice(_SYLLABLES) + "世界"


@dataclass
class IdleState:
    seed_text: str = "myworld"
    speed_preset: str = "normal"
    offline_progress: bool = False
    running: bool = True
    last_seen_epoch: float = 0.0
    total_years_advanced: int = 0
    world_name: str = ""   # 空ならシードから自動生成
    world_id: str = ""     # 空ならシードから導出
    configured: bool = False  # 世界セットアップ済みか（初回は未設定）

    def __post_init__(self):
        if not self.world_id:
            self.world_id = world_id_for(self.seed_text)
        if not self.world_name:
            self.world_name = auto_world_name(self.seed_text)

    def apply_setup(self, seed_text, world_name):
        """世界セットアップ（再作成時）: シードと世界名を確定する。"""
        self.seed_text = (seed_text or "").strip() or "myworld"
        self.world_id = world_id_for(self.seed_text)
        self.world_name = (world_name or "").strip() or auto_world_name(self.seed_text)
        self.configured = True
        self.total_years_advanced = 0
        return self.world_name

    def rename_world(self, name):
        """Rename later; blank resets to the seed-generated name."""
        self.world_name = (name or "").strip() or auto_world_name(self.seed_text)
        return self.world_name

    @classmethod
    def load(cls, path):
        p = Path(path)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            known = {f.name for f in fields(cls)}
            state = cls(**{k: v for k, v in data.items() if k in known})
            if "configured" not in data:
                state.configured = True  # 既存プレイヤーは設定済み扱い
            return state
        return cls(last_seen_epoch=time.time())

    def save(self, path):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(p.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)  # atomic
