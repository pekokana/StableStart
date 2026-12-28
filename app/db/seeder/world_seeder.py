from app.db.models import Country, Owner, Trainer, Horse, Pedigree
from app.game_calendar import START_YEAR

class WorldSeeder:

    def __init__(self, db):
        self.db = db

    def seed(self, world):

        for c in world["countries"]:

            # --------------------------
            # 国
            # --------------------------                
            country = Country(
                name=c["name"],
                climate="temperate",
                track_bias="normal"
            )
            self.db.add(country)
            self.db.flush()

            # --------------------------
            # オーナー
            # --------------------------
            owner_map = {}
            for o in c["owners"]:
                owner = Owner(
                    name=o["name"],
                    ideology=o["ideology"],
                    ideology_strength=0.5,
                    money=o["money"],
                    age=o.get("age"),
                    retire_age=o.get("retire_age"),
                    status="active",
                    silk_color=o.get("silk_color"),
                    silk_pattern=o.get("silk_pattern"),
                    country_id=country.country_id
                )
                self.db.add(owner)
                self.db.flush()
                owner_map[o["name"]] = owner.owner_id

            # --------------------------
            # 調教師
            # --------------------------
            trainer_map = {}
            for t in c["trainers"]:
                trainer = Trainer(
                    name=t["name"],
                    skill=t["skill"],
                    personality=t["personality"],
                    reputation=0.5,
                    age=t.get("age", 35),
                    retire_age=t.get("retire_age", 65),
                    status="active",
                    silk_color=t.get("silk_color"),
                    silk_pattern=t.get("silk_pattern"),
                    country_id=country.country_id
                )
                self.db.add(trainer)
                self.db.flush()
                trainer_map[t["name"]] = trainer.trainer_id

            # --------------------------
            # 馬
            # --------------------------
            for h in c["horses"]:

                # 創設世代: 1年目の競走馬に親はいない。
                # 血統はこの世代から始まり、引退→繁殖で次世代が生まれる。
                horse = Horse(
                    name=h["name"],
                    birth_year=h.get("birth_year", START_YEAR - h.get("age", 3)),
                    sex=h["sex"],
                    color=h.get("color", "bay"),

                    speed=h["speed"],
                    stamina=h["stamina"],
                    growth_kind=h.get("growth_kind"),
                    ceiling_speed=h.get("ceiling_speed"),
                    ceiling_stamina=h.get("ceiling_stamina"),
                    growth_rate=h.get("growth_rate"),
                    health=h["health"],

                    fatigue=h["fatigue"],
                    mental=h["mental"],
                    temper=h["temper"],

                    running_style=h["running_style"],
                    front_affinity=h["front_affinity"],
                    back_affinity=h["back_affinity"],
                    preferred_distance=h.get("preferred_distance"),
                    surface_preference=h.get("surface_preference"),

                    owner_id=owner_map[h["owner"]],
                    trainer_id=trainer_map[h["trainer"]],

                    father_id=None,
                    mother_id=None,

                    status="active"
                )

                self.db.add(horse)

        self.db.commit()