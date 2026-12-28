"""Keyword/seed -> world, reusing existing simulation vocabulary:
country speed/stamina bias templates, owner ideology, trainer
skill/personality, horse temper/running_style/affinities.
Deterministic: same seed text => same world (shareable).
"""
import hashlib, random
from dataclasses import asdict
from .names import NameDictionary
from .coat import CoatGenotype, coat_svg
from .people import generate_owner, generate_trainer, silks_svg
from .worldmap import generate_map, map_svg

def _rng(seed_text, part):
    h = hashlib.sha256(f"{seed_text}:{part}".encode()).hexdigest()
    return random.Random(int(h, 16))

COUNTRY_TEMPLATES = [  # same biases as app/world/templates.py (6 countries)
    {"speed_bias": 0.1, "stamina_bias": -0.05},
    {"speed_bias": -0.05, "stamina_bias": 0.1},
    {"speed_bias": 0.0, "stamina_bias": 0.0},
    {"speed_bias": 0.06, "stamina_bias": 0.06},
    {"speed_bias": -0.08, "stamina_bias": 0.04},
    {"speed_bias": 0.04, "stamina_bias": -0.08},
]

def generate_world(seed_text, name_dir=None):
    names = NameDictionary.load(name_dir)
    world_map = generate_map(seed_text)
    countries = []
    for ci, tmpl in enumerate(COUNTRY_TEMPLATES):
        region = world_map["regions"][ci % len(world_map["regions"])] if world_map["regions"] else {"name": f"Country{ci}"}
        rng_o, rng_t, rng_h = _rng(seed_text, f"owner{ci}"), _rng(seed_text, f"trainer{ci}"), _rng(seed_text, f"horse{ci}")
        owners = [generate_owner(rng_o, names.prefixes) for _ in range(6)]
        trainers = [generate_trainer(rng_t) for _ in range(4)]
        horses = []
        for _ in range(18):
            owner, trainer = rng_h.choice(owners), rng_h.choice(trainers)
            coat = CoatGenotype.random(rng_h)
            horses.append({
                "name": names.generate(rng_h, owner_prefix=owner.prefix),
                "coat": coat.phenotype, "coat_label": coat.label,
                "coat_svg": coat_svg(coat, blaze=rng_h.random() < 0.3),
                "speed": round(max(0, min(1, rng_h.uniform(0.4, 0.6) + tmpl["speed_bias"])), 3),
                "stamina": round(max(0, min(1, rng_h.uniform(0.4, 0.6) + tmpl["stamina_bias"])), 3),
                "temper": rng_h.choice(["normal", "aggressive", "fragile"]),
                "running_style": rng_h.choice(["escape", "front", "stalk", "close", "versatile"]),
                "owner": owner.name, "trainer": trainer.name,
                "sex": rng_h.choice(["male", "female"]),
            })
        countries.append({
            # 国はA〜Fの6つで、地図の地域6つと1対1で対応する
            "code": "ABCDEF"[ci],
            "name": region["name"], "traits": tmpl,
            "owners": [{**asdict(o), "silks_svg": silks_svg(o)} for o in owners],
            "trainers": [{**asdict(t), "silks_svg": silks_svg(t)} for t in trainers],
            "horses": horses,
        })
    return {"seed": seed_text, "map": {k: v for k, v in world_map.items() if k != "cells"},
            "map_svg": map_svg(world_map), "countries": countries}
