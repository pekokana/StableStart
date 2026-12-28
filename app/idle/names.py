"""Extensible horse-name dictionary.

Packs are JSON files: {"pack": name, "prefixes": [...], "stems": [...],
"suffixes": [...]}. Drop a new .json into app/data/horse_names/ to extend.
Names combine an optional owner prefix (冠名) with a stem, so a small
dictionary still yields many names and bloodlines keep their house name.
"""
import json, random
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data" / "horse_names"

class NameDictionary:
    def __init__(self, packs):
        self.prefixes, self.stems, self.suffixes = [], [], []
        for p in packs:
            self.prefixes += p.get("prefixes", [])
            self.stems += p.get("stems", [])
            self.suffixes += p.get("suffixes", [])
        if not self.stems:
            raise ValueError("name dictionary has no stems")

    @classmethod
    def load(cls, directory=None, pack_names=None):
        d = Path(directory) if directory else DEFAULT_DIR
        packs = []
        for f in sorted(d.glob("*.json")):
            if pack_names and f.stem not in pack_names:
                continue
            packs.append(json.loads(f.read_text(encoding="utf-8")))
        if not packs:
            raise ValueError(f"no name packs found in {d}")
        return cls(packs)

    def generate(self, rng: random.Random, owner_prefix=None) -> str:
        stem = rng.choice(self.stems)
        if owner_prefix:
            name = owner_prefix + stem
        elif self.prefixes and rng.random() < 0.5:
            name = rng.choice(self.prefixes) + stem
        else:
            name = stem
        if self.suffixes and rng.random() < 0.25:
            name += rng.choice(self.suffixes)
        return name

    def unique_names(self, rng, count, owner_prefix=None):
        seen, out = set(), []
        while len(out) < count:
            n = self.generate(rng, owner_prefix)
            if n not in seen:
                seen.add(n); out.append(n)
        return out
