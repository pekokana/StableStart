"""調教師・馬主の定年引退と増員（人物の世代交代）。

もともとのシミュレーション構想（docs/brain_storming の
Trainer_20260301_001 / _003、simulation/evolution_test9・10）にあった
「定年制」を、現在のDB版へ実装したもの。調教師は age / retire_age
カラムだけが先にあり未使用で、馬主には年齢自体が無かった。

仕様:
- 調教師: 初期年齢30〜62歳、定年62〜70歳（個人差）。新規参入は
  28〜42歳。技量分布は bad20/normal72/god8、性格A〜D。
- 馬主: 初期年齢35〜78歳、定年72〜86歳（個人差）。新規参入は
  35〜58歳。思想 trend/anti/spin、勝負服もランダム生成。
- 年末に全員が1歳加齢し、定年に達したら引退する。引退者1人につき
  同国へ新規参入1人（ランダムステータス）で、人数は破綻しない。
- 引退調教師の管理馬（現役・幼駒）と引退馬主の所有馬（死亡以外）は、
  同国の現役者へ引き継がれる。調教師は同性格・担当の少ない人を、
  馬主は同思想の人を優先する（国・思想・性格との整合）。
- 既存セーブで年齢・定年・状態が NULL の人物は、年末処理の冒頭で
  決定的に補完する（既存の年齢が入っている場合はそのまま使う）。
"""
import random

from app.db.schema import HistoricalEvent, Horse, Owner, Trainer
from app.idle.names import NameDictionary
from app.idle.people import generate_owner, generate_trainer

TRAINER_INITIAL_AGE = (30, 62)
TRAINER_ENTRANT_AGE = (28, 42)
TRAINER_RETIRE_AGE = (62, 70)
OWNER_INITIAL_AGE = (35, 78)
OWNER_ENTRANT_AGE = (35, 58)
OWNER_RETIRE_AGE = (72, 86)


def _randint(rng, bounds):
    return rng.randint(bounds[0], bounds[1])


def trainer_age_fields(rng, initial=False):
    age = _randint(rng, TRAINER_INITIAL_AGE if initial
                   else TRAINER_ENTRANT_AGE)
    retire = max(_randint(rng, TRAINER_RETIRE_AGE), age + 1)
    return {"age": age, "retire_age": retire}


def owner_age_fields(rng, initial=False):
    age = _randint(rng, OWNER_INITIAL_AGE if initial
                   else OWNER_ENTRANT_AGE)
    retire = max(_randint(rng, OWNER_RETIRE_AGE), age + 1)
    return {"age": age, "retire_age": retire}


def is_active(person):
    """status が NULL の既存行は現役として扱う。"""
    return getattr(person, "status", None) in (None, "active")


def active_trainers(db, country_id=None):
    rows = [t for t in db.query(Trainer).all() if is_active(t)]
    if country_id is not None:
        rows = [t for t in rows if t.country_id == country_id]
    return rows


def active_owners(db, country_id=None):
    rows = [o for o in db.query(Owner).all() if is_active(o)]
    if country_id is not None:
        rows = [o for o in rows if o.country_id == country_id]
    return rows


def ensure_people_ages(db):
    """既存セーブの NULL 年齢・定年・状態を決定的に補完する。"""
    for t in db.query(Trainer).all():
        rng = random.Random(f"trainer-age:{t.trainer_id}:{t.name}")
        if t.age is None:
            t.age = _randint(rng, TRAINER_INITIAL_AGE)
        if t.retire_age is None:
            t.retire_age = max(_randint(rng, TRAINER_RETIRE_AGE),
                               t.age + 1)
        if t.status is None:
            t.status = "active"
    for o in db.query(Owner).all():
        rng = random.Random(f"owner-age:{o.owner_id}:{o.name}")
        if o.age is None:
            o.age = _randint(rng, OWNER_INITIAL_AGE)
        if o.retire_age is None:
            o.retire_age = max(_randint(rng, OWNER_RETIRE_AGE),
                               o.age + 1)
        if o.status is None:
            o.status = "active"
    db.flush()


def _unique_name(rng, generate, taken):
    for _ in range(100):
        person = generate(rng)
        if person.name not in taken:
            taken.add(person.name)
            return person
    # 名前候補が尽きたら連番で一意化する
    base = person.name
    n = 2
    while f"{base}{n}" in taken:
        n += 1
    person.name = f"{base}{n}"
    taken.add(person.name)
    return person


def _new_trainer(db, rng, country_id, taken):
    person = _unique_name(rng, generate_trainer, taken)
    skill, personality = person.trait.split("/")
    row = Trainer(name=person.name, skill=skill,
                  personality=personality, reputation=0.5,
                  status="active", country_id=country_id,
                  silk_color=person.silk_color,
                  silk_pattern=person.silk_pattern,
                  **trainer_age_fields(rng))
    db.add(row)
    db.flush()
    return row


def _new_owner(db, rng, country_id, taken, prefixes):
    person = _unique_name(
        rng, lambda r: generate_owner(r, prefixes), taken)
    row = Owner(name=person.name, ideology=person.trait,
                ideology_strength=0.5,
                money=rng.randint(500_000, 1_500_000),
                status="active", country_id=country_id,
                silk_color=person.silk_color,
                silk_pattern=person.silk_pattern,
                **owner_age_fields(rng))
    db.add(row)
    db.flush()
    return row


def _handover_trainer(db, retiring, candidates):
    """管理馬（現役・幼駒）を同国の現役調教師へ引き継ぐ。

    同性格を優先し、その中で担当頭数の少ない人を選ぶ。
    繁殖・死亡馬の調教師は歴史としてそのまま残す。
    """
    horses = [h for h in db.query(Horse).all()
              if h.trainer_id == retiring.trainer_id
              and h.status in ("active", "young")]
    if not horses or not candidates:
        return 0
    load = {t.trainer_id: 0 for t in candidates}
    for h in db.query(Horse).all():
        if h.trainer_id in load and h.status in ("active", "young"):
            load[h.trainer_id] += 1
    for h in horses:
        same = [t for t in candidates
                if t.personality == retiring.personality]
        pool = same or candidates
        chosen = min(pool, key=lambda t: (load[t.trainer_id],
                                          t.trainer_id))
        h.trainer_id = chosen.trainer_id
        h.trainer = chosen
        load[chosen.trainer_id] += 1
    return len(horses)


def _handover_owner(db, retiring, candidates):
    """所有馬（死亡以外）を同国の現役馬主へ引き継ぐ。

    同思想を優先し、その中で所有頭数の少ない人を選ぶ。
    """
    horses = [h for h in db.query(Horse).all()
              if h.owner_id == retiring.owner_id
              and h.status != "dead"]
    if not horses or not candidates:
        return 0
    load = {o.owner_id: 0 for o in candidates}
    for h in db.query(Horse).all():
        if h.owner_id in load and h.status != "dead":
            load[h.owner_id] += 1
    for h in horses:
        same = [o for o in candidates
                if o.ideology == retiring.ideology]
        pool = same or candidates
        chosen = min(pool, key=lambda o: (load[o.owner_id],
                                          o.owner_id))
        h.owner_id = chosen.owner_id
        h.owner = chosen
        load[chosen.owner_id] += 1
    return len(horses)


def annual_people_turnover(db, year, rng=None):
    """年末の人物世代交代: 加齢 → 定年引退 → 増員 → 引き継ぎ。

    引退者1人につき同国へ新規参入1人で、調教師・馬主の現役人数は
    国ごとに一定に保たれる。引退・参入は年表へ流す。
    """
    rng = rng or random.Random(f"people:{year}")
    ensure_people_ages(db)
    events = []

    def record(text):
        events.append(text)
        db.add(HistoricalEvent(year=year, month=12, week=4,
                               category="people", description=text))

    # ---- 調教師 ----
    taken = {t.name for t in db.query(Trainer).all()}
    for t in list(active_trainers(db)):
        t.age += 1
        if t.age < t.retire_age:
            continue
        t.status = "retired"
        t.retired_year = year
        entrant = _new_trainer(db, rng, t.country_id, taken)
        candidates = [x for x in active_trainers(db, t.country_id)
                      if x.trainer_id != entrant.trainer_id] \
            or [entrant]
        moved = _handover_trainer(db, t, candidates)
        record(f"調教師 {t.name}（{t.age}歳・{t.skill}/{t.personality}）"
               f"が定年引退。管理馬{moved}頭を引き継ぎ、"
               f"新調教師 {entrant.name}（{entrant.age}歳・"
               f"{entrant.skill}/{entrant.personality}）が参入")

    # ---- 馬主 ----
    prefixes = NameDictionary.load().prefixes
    taken = {o.name for o in db.query(Owner).all()}
    for o in list(active_owners(db)):
        o.age += 1
        if o.age < o.retire_age:
            continue
        o.status = "retired"
        o.retired_year = year
        entrant = _new_owner(db, rng, o.country_id, taken, prefixes)
        candidates = [x for x in active_owners(db, o.country_id)
                      if x.owner_id != entrant.owner_id] or [entrant]
        moved = _handover_owner(db, o, candidates)
        record(f"馬主 {o.name}（{o.age}歳・{o.ideology}）が定年引退。"
               f"所有馬{moved}頭を引き継ぎ、新馬主 {entrant.name}"
               f"（{entrant.age}歳・{entrant.ideology}）が参入")

    db.flush()
    return events
