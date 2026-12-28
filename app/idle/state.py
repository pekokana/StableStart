"""JSON state for the idle layer (settings + last-seen timestamp).
Kept beside the existing SQLite DB; the simulation data itself stays
in the DB via the existing GameState table.
"""
import json, os, tempfile, time
from dataclasses import dataclass, asdict
from pathlib import Path

@dataclass
class IdleState:
    seed_text: str = "myworld"
    speed_preset: str = "normal"
    offline_progress: bool = False
    running: bool = True
    last_seen_epoch: float = 0.0
    total_years_advanced: int = 0

    @classmethod
    def load(cls, path):
        p = Path(path)
        if p.exists():
            return cls(**json.loads(p.read_text(encoding="utf-8")))
        return cls(last_seen_epoch=time.time())

    def save(self, path):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(p.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)  # atomic
