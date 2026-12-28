import random
import hashlib

from app.idle.coat import CoatGenotype
from app.idle.names import NameDictionary
from app.idle.people import generate_owner, generate_trainer
from app.core.training import generate_growth
from app.core.people import owner_age_fields, trainer_age_fields
from app.game_calendar import START_YEAR


def _growth_fields(rng, speed, stamina):
    t = generate_growth(rng, speed, stamina)
    return {"growth_kind": t.kind,
            "ceiling_speed": t.ceiling_speed,
            "ceiling_stamina": t.ceiling_stamina,
            "growth_rate": t.growth_rate}


def _stable_seed(base, part):
    """hash() はプロセスごとに変わるため、決定的なシード導出にする。"""
    h = hashlib.sha256(f"{base}:{part}".encode()).hexdigest()
    return int(h[:16], 16)


# ==========================
# Seed生成
# ==========================
def make_seed(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest(), 16) % (10**8)


def create_seeds(user_key: str, date: str):
    global_seed = make_seed(f"{user_key}_{date}")

    return {
        "global": global_seed,
        "country": make_seed(f"{global_seed}_country"),
        "owner": make_seed(f"{global_seed}_owner"),
        "trainer": make_seed(f"{global_seed}_trainer"),
        "horse": make_seed(f"{global_seed}_horse"),
    }


# ==========================
# WorldGenerator
# ==========================
class WorldGenerator:

    def __init__(self, seeds):
        self.seeds = seeds

    # ==========================
    # メイン生成
    # ==========================
    def generate(self):

        countries = self.generate_countries()

        for c in countries:
            c["horses"] = self.generate_horses(c)

        return {"countries": countries}

    # ==========================
    # 国
    # ==========================
    def generate_countries(self):

        # 国は6つで、世界地図の地域6つと1対1で対応する
        from app.world.templates import COUNTRY_TEMPLATES
        templates = COUNTRY_TEMPLATES

        countries = []

        for t in templates:
            country = {
                "name": t["name"],
                "traits": t,
                "owners": self.generate_owners(t["name"]),
                "trainers": self.generate_trainers(t["name"]),
                "horses": []
            }
            countries.append(country)

        return countries

    # ==========================
    # オーナー
    # ==========================
    def generate_owners(self, country_name):

        rng = random.Random(_stable_seed(self.seeds["owner"], country_name))

        names = NameDictionary.load()
        owners = []
        seen = set()
        for i in range(6):
            person = generate_owner(rng, names.prefixes)
            while person.name in seen:
                person = generate_owner(rng, names.prefixes)
            seen.add(person.name)
            owners.append({
                "name": person.name,
                "prefix": person.prefix,
                "ideology": person.trait,
                "money": rng.randint(500_000, 1_500_000),
                # 定年制: 初期年齢にばらつきを持たせ、引退が
                # 一斉に来ないようにする
                **owner_age_fields(rng, initial=True),
                "silk_color": person.silk_color,
                "silk_pattern": person.silk_pattern,
            })

        return owners

    # ==========================
    # 調教師
    # ==========================
    def generate_trainers(self, country_name):

        rng = random.Random(_stable_seed(self.seeds["trainer"], country_name))

        trainers = []
        seen = set()
        for i in range(4):
            person = generate_trainer(rng)
            while person.name in seen:
                person = generate_trainer(rng)
            seen.add(person.name)
            skill, personality = person.trait.split("/")
            trainers.append({
                "name": person.name,
                "skill": skill,
                "personality": personality,
                **trainer_age_fields(rng, initial=True),
                "silk_color": person.silk_color,
                "silk_pattern": person.silk_pattern,
            })

        return trainers

    # ==========================
    # 馬（最重要）
    # ==========================
    def generate_horses(self, country):

        rng = random.Random(_stable_seed(self.seeds["horse"], country["name"]))

        names = NameDictionary.load()
        horses = []
        seen_names = set()

        for i in range(18):

            owner = rng.choice(country["owners"])
            trainer = rng.choice(country["trainers"])

            # --------------------------
            # 能力（simulation思想を反映）
            # 創設世代: 正規分布中心で、上限100に張り付かない範囲に収める
            # --------------------------
            def ability(bias):
                v = rng.gauss(0.52, 0.07) + bias
                return max(0.32, min(0.78, v))

            speed = ability(country["traits"]["speed_bias"])
            stamina = ability(country["traits"]["stamina_bias"])

            # 年齢分布: 競走馬として自然な2〜6歳（若い馬を多めに）
            age = rng.choices([2, 3, 4, 5, 6],
                              weights=[3, 4, 3, 2, 1])[0]

            # --------------------------
            # 追加パラメータ（Simulation用）
            # --------------------------
            name = names.generate(rng, owner_prefix=owner.get("prefix"))
            while name in seen_names:
                name = names.generate(rng, owner_prefix=owner.get("prefix"))
            seen_names.add(name)
            horse = {
                "name": name,
                "color": CoatGenotype.random(rng).phenotype,
                # 創設世代: 親はいない。血統はここから始まる
                "age": age,
                "birth_year": START_YEAR - age,
                "founding": True,

                "speed": speed,
                "stamina": stamina,
                # 成長特性: 個体ごとの到達上限と早熟/晩成
                **_growth_fields(rng, speed, stamina),

                # SimulationEngineで使う要素
                "fatigue": rng.uniform(0, 0.1),
                "health": rng.uniform(0.75, 0.95),
                "mental": rng.uniform(0.45, 0.95),

                "temper": rng.choice(["normal", "aggressive", "fragile"]),

                "running_style": rng.choice(
                    ["escape", "front", "stalk", "close", "versatile"]
                ),

                "front_affinity": rng.uniform(0.85, 1.15),
                "back_affinity": rng.uniform(0.85, 1.15),
                # 得意距離はスタミナ寄りほど長く、スピード寄りほど短い
                "preferred_distance": int(max(1000, min(3200,
                    1400 + stamina * 1600 - speed * 500
                    + rng.gauss(0, 150))) // 100 * 100),
                "surface_preference": rng.choices(
                    ["turf", "dirt", "both"], weights=[6, 2, 2])[0],

                # 紐付け
                "owner": owner["name"],
                "trainer": trainer["name"],

                "sex": rng.choice(["male", "female"]),
            }

            horses.append(horse)

        return horses