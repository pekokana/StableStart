"""DB-facing breeding/observation service.

All list/ranking data is derived from existing tables (horses,
race_results, owners, trainers) plus the new breeder tables.
Nothing is fabricated: e.g. graded-race wins use races.grade when
present, otherwise the field is simply 0.
"""
import random
from collections import defaultdict

from app.db.models import (Breeder, BreederFundHistory, Country, GameState,
                           HistoricalEvent, Horse, MatingRecord, Owner,
                           Race, RaceResult, Trainer)
from app.idle.names import NameDictionary
from .breeders import (PERSONALITIES, BreederState, apply_annual_costs,
                       apply_prize_share, choose_mating, generate_breeder,
                       settle_year, stud_fee)
from .pedigree import (ancestor_tree, descendants, index_horses,
                       sire_line_root)
from .theory import evaluate_mating, lineage_activity, nick_table


def _horse_dict(h, stats=None):
    d = {"id": h.horse_id, "name": h.name, "sex": h.sex,
         "birth_year": h.birth_year, "status": h.status, "color": h.color,
         "speed": h.speed, "stamina": h.stamina, "style": h.running_style,
         "temper": h.temper, "father_id": h.father_id,
         "mother_id": h.mother_id,
         "father": h.father.name if h.father else None,
         "mother": h.mother.name if h.mother else None,
         "owner": h.owner.name if h.owner else None,
         "trainer": h.trainer.name if h.trainer else None,
         "breeder": h.breeder.name if getattr(h, "breeder", None) else None}
    if stats is not None:
        d.update(stats)
    return d


def _result_stats(db, year=None):
    """Per-horse starts/wins/prize/graded wins, optionally one year."""
    q = db.query(RaceResult)
    if year is not None:
        q = q.filter(RaceResult.year == year)
    grades = {r.race_id: r.grade for r in db.query(Race).all()}
    stats = defaultdict(lambda: {"starts": 0, "wins": 0, "prize": 0.0,
                                 "graded_wins": 0})
    for r in q.all():
        s = stats[r.horse_id]
        s["starts"] += 1
        s["prize"] += r.prize or 0
        if r.rank == 1:
            s["wins"] += 1
            if grades.get(r.race_id) in ("G1", "G2", "G3"):
                s["graded_wins"] += 1
    return stats


def current_year(db):
    state = db.query(GameState).first()
    return state.year if state else 1


def ensure_breeders(db, count=12, seed="breeders"):
    """Create breeder characters if none exist (existing DBs included)."""
    if db.query(Breeder).count() > 0:
        return db.query(Breeder).all()
    rng = random.Random(seed)
    countries = db.query(Country).all()
    breeders = []
    names = set()
    for i in range(count):
        b = generate_breeder(rng, names)
        names.add(b.name)
        row = Breeder(name=b.name, personality=b.personality, money=b.money,
                      status="active", foals_bred=0, wins=0,
                      prize_income=0.0, expenses=0.0,
                      country_id=countries[i % len(countries)].country_id
                      if countries else None,
                      founded_year=current_year(db))
        db.add(row)
        breeders.append(row)
    db.flush()
    return breeders


# ---------------- observation lists ----------------

def list_horses(db, q="", sex=None, status=None, limit=500):
    stats = _result_stats(db)
    horses = db.query(Horse).all()
    out = []
    for h in horses:
        if q and q not in (h.name or ""):
            continue
        if sex and h.sex != sex:
            continue
        if status and h.status != status:
            continue
        out.append(_horse_dict(h, stats.get(h.horse_id,
                                            {"starts": 0, "wins": 0,
                                             "prize": 0.0, "graded_wins": 0})))
    out.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return out[:limit]


def active_horse_ranking(db, year=None, limit=50):
    """現役競走馬の成績ランキング（勝ち数・獲得賞金）。"""
    stats = _result_stats(db, year)
    rows = []
    for h in db.query(Horse).all():
        if h.status in ("dead", "retired"):
            continue
        s = stats.get(h.horse_id)
        if not s or s["starts"] == 0:
            continue
        rows.append(_horse_dict(h, s))
    rows.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return rows[:limit]


def list_trainers(db, q=""):
    stats = _result_stats(db)
    agg = defaultdict(lambda: {"horses": 0, "starts": 0, "wins": 0, "prize": 0.0})
    for h in db.query(Horse).all():
        if not h.trainer_id:
            continue
        a = agg[h.trainer_id]
        a["horses"] += 1
        s = stats.get(h.horse_id, {})
        a["starts"] += s.get("starts", 0)
        a["wins"] += s.get("wins", 0)
        a["prize"] += s.get("prize", 0.0)
    out = []
    for t in db.query(Trainer).all():
        if q and q not in (t.name or ""):
            continue
        out.append({"id": t.trainer_id, "name": t.name, "skill": t.skill,
                    "personality": t.personality, "reputation": t.reputation,
                    "age": t.age, **agg.get(t.trainer_id,
                                            {"horses": 0, "starts": 0,
                                             "wins": 0, "prize": 0.0})})
    out.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return out


def list_owners(db, q=""):
    stats = _result_stats(db)
    agg = defaultdict(lambda: {"horses": 0, "wins": 0, "prize": 0.0})
    for h in db.query(Horse).all():
        if not h.owner_id:
            continue
        a = agg[h.owner_id]
        a["horses"] += 1
        s = stats.get(h.horse_id, {})
        a["wins"] += s.get("wins", 0)
        a["prize"] += s.get("prize", 0.0)
    out = []
    for o in db.query(Owner).all():
        if q and q not in (o.name or ""):
            continue
        out.append({"id": o.owner_id, "name": o.name, "ideology": o.ideology,
                    "money": o.money,
                    **agg.get(o.owner_id, {"horses": 0, "wins": 0, "prize": 0.0})})
    out.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return out


def _parent_ranking(db, parent_attr, year=None, limit=50):
    """種牡馬/繁殖牝馬ランキング: 産駒数・勝ち上がり率・産駒賞金。
    year 指定時はその年の産駒成績（種牡馬のその年の成績）。"""
    stats = _result_stats(db, year)
    horses = db.query(Horse).all()
    by_id = {h.horse_id: h for h in horses}
    agg = {}
    for h in horses:
        pid = getattr(h, parent_attr)
        if not pid or pid not in by_id:
            continue
        a = agg.setdefault(pid, {"foals": 0, "winners": 0, "starts": 0,
                                 "wins": 0, "prize": 0.0, "graded_wins": 0,
                                 "best_foal": None, "best_prize": -1})
        s = stats.get(h.horse_id, {"starts": 0, "wins": 0, "prize": 0.0,
                                   "graded_wins": 0})
        if year is None or s["starts"] > 0:
            a["foals"] += 1
        a["starts"] += s["starts"]
        a["wins"] += s["wins"]
        a["prize"] += s["prize"]
        a["graded_wins"] += s["graded_wins"]
        if s["wins"] > 0:
            a["winners"] += 1
        if s["prize"] > a["best_prize"]:
            a["best_prize"] = s["prize"]
            a["best_foal"] = h.name
    out = []
    for pid, a in agg.items():
        p = by_id[pid]
        out.append({"id": pid, "name": p.name, "birth_year": p.birth_year,
                    "status": p.status,
                    "father": p.father.name if p.father else None,
                    **a,
                    "winner_rate": round(a["winners"] / a["foals"], 4)
                    if a["foals"] else 0.0})
    out.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return out[:limit]


def sire_ranking(db, year=None, limit=50):
    return _parent_ranking(db, "father_id", year, limit)


def broodmare_ranking(db, year=None, limit=50):
    return _parent_ranking(db, "mother_id", year, limit)


def foals_of(db, horse_id, limit=200):
    """繁殖牝馬（または種牡馬）の子供一覧とその成績。"""
    stats = _result_stats(db)
    rows = []
    for h in db.query(Horse).all():
        if horse_id in (h.father_id, h.mother_id):
            rows.append(_horse_dict(h, stats.get(
                h.horse_id, {"starts": 0, "wins": 0, "prize": 0.0,
                             "graded_wins": 0})))
    rows.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return rows[:limit]


def lineage_overview(db):
    """系統情報: 父系ごとの頭数・産駒成績・系統活性。"""
    horses = db.query(Horse).all()
    by_id = index_horses(horses)
    results = db.query(RaceResult).all()
    activity = lineage_activity(by_id, results, current_year(db))
    stats = _result_stats(db)
    agg = {}
    for h in horses:
        root = sire_line_root(by_id, h.horse_id)
        a = agg.setdefault(root, {"horses": 0, "wins": 0, "prize": 0.0})
        a["horses"] += 1
        s = stats.get(h.horse_id, {})
        a["wins"] += s.get("wins", 0)
        a["prize"] += s.get("prize", 0.0)
    out = []
    for root, a in agg.items():
        founder = by_id.get(root)
        out.append({"root_id": root,
                    "name": founder.name if founder else str(root),
                    **a, **activity.get(root, {"activity": 0.0, "wins": 0,
                                                "foals": 0})})
    out.sort(key=lambda d: (-d["activity"], -d["prize"]))
    return out


def breeder_ranking(db):
    ensure_breeders(db)
    out = []
    for b in db.query(Breeder).all():
        history = [{"year": r.year, "money": r.money}
                   for r in db.query(BreederFundHistory)
                   .filter(BreederFundHistory.breeder_id == b.breeder_id)
                   .order_by(BreederFundHistory.year).all()]
        out.append({"id": b.breeder_id, "name": b.name,
                    "personality": b.personality,
                    "personality_label": PERSONALITIES.get(
                        b.personality, {}).get("label", b.personality),
                    "money": b.money, "status": b.status,
                    "foals_bred": b.foals_bred, "wins": b.wins,
                    "prize_income": b.prize_income, "expenses": b.expenses,
                    "founded_year": b.founded_year,
                    "bankrupt_year": b.bankrupt_year, "history": history})
    out.sort(key=lambda d: (-(d["prize_income"] or 0), -(d["wins"] or 0)))
    return out


def pedigree_view(db, horse_id, depth=5):
    by_id = index_horses(db.query(Horse).all())
    return ancestor_tree(by_id, horse_id, max_depth=depth)


def descendants_view(db, horse_id, offset=0, limit=100):
    by_id = index_horses(db.query(Horse).all())
    page, total = descendants(by_id, horse_id, offset=offset, limit=limit)
    return {"descendants": page, "total": total, "offset": offset}


def mating_evaluation(db, sire_id, dam_id):
    by_id = index_horses(db.query(Horse).all())
    results = db.query(RaceResult).all()
    ev = evaluate_mating(by_id, results, sire_id, dam_id, current_year(db))
    if ev is None:
        return None
    sire_stats = {r["id"]: r for r in sire_ranking(db, limit=10000)}
    s = sire_stats.get(sire_id, {})
    ev["stud_fee"] = stud_fee(s.get("wins", 0), s.get("prize", 0),
                              ev["lineage_activity"])
    ev["sire_name"] = by_id[sire_id].name
    ev["dam_name"] = by_id[dam_id].name
    return ev


# ---------------- breeder economy / annual breeding ----------------

def pay_breeder_prize_share(db, horse, prize):
    """生産馬が勝ったら生産者賞を支払う（レース処理から呼ぶ）。"""
    if not getattr(horse, "breeder_id", None) or not prize:
        return 0.0
    b = db.query(Breeder).get(horse.breeder_id)
    if b is None or b.status != "active":
        return 0.0
    state = BreederState(b.name, b.personality, b.money, b.status,
                         b.foals_bred or 0, b.wins or 0,
                         b.prize_income or 0.0, b.expenses or 0.0)
    share = apply_prize_share(state, prize)
    b.money, b.wins, b.prize_income = state.money, state.wins, state.prize_income
    return share


def annual_breeding(db, year, rng=None):
    """年末の配合フェーズ: 生産者が性格に応じて配合を決め、仔が生まれ、
    維持費を払い、資金が尽きた生産者は破産して新規参入が起きる。"""
    rng = rng or random.Random(year)
    breeders = [b for b in ensure_breeders(db) if b.status == "active"]
    horses = db.query(Horse).all()
    by_id = index_horses(horses)
    results = db.query(RaceResult).all()
    sires = [h for h in horses if h.sex == "male" and h.status != "dead"]
    mares = [h for h in horses if h.sex == "female" and h.status != "dead"]
    owners = db.query(Owner).all()
    trainers = db.query(Trainer).all()
    names = NameDictionary.load()
    sire_stats = {r["id"]: r for r in sire_ranking(db, limit=10000)}
    events = []
    if not sires or not mares:
        return events
    for b in breeders:
        state = BreederState(b.name, b.personality, b.money, b.status,
                             b.foals_bred or 0, b.wins or 0,
                             b.prize_income or 0.0, b.expenses or 0.0)
        candidates = []
        for _ in range(12):
            sire, dam = rng.choice(sires), rng.choice(mares)
            if sire.horse_id == dam.horse_id:
                continue
            ev = evaluate_mating(by_id, results, sire.horse_id,
                                 dam.horse_id, year)
            if ev is None:
                continue
            s = sire_stats.get(sire.horse_id, {})
            fee = stud_fee(s.get("wins", 0), s.get("prize", 0),
                           ev["lineage_activity"])
            candidates.append({"sire_id": sire.horse_id,
                               "dam_id": dam.horse_id,
                               "evaluation": ev, "stud_fee": fee})
        chosen = choose_mating(state, candidates, rng)
        foals_this_year = 0
        if chosen:
            ev = chosen["evaluation"]
            sire, dam = by_id[chosen["sire_id"]], by_id[chosen["dam_id"]]
            state.money -= chosen["stud_fee"]
            state.expenses += chosen["stud_fee"]
            ability = ev["expected_ability"]
            foal = Horse(
                name=names.generate(rng), birth_year=year + 1,
                sex=rng.choice(["male", "female"]), color=dam.color,
                speed=max(0.0, min(1.0, ability + rng.gauss(0, 0.03))),
                stamina=max(0.0, min(1.0, ability + rng.gauss(0, 0.03))),
                father_id=sire.horse_id, mother_id=dam.horse_id,
                owner_id=rng.choice(owners).owner_id if owners else None,
                trainer_id=rng.choice(trainers).trainer_id if trainers else None,
                breeder_id=b.breeder_id, status="active",
                fatigue=0.0, health=1.0, mental=rng.uniform(0.5, 1.0),
                temper=rng.choice(["normal", "aggressive", "fragile"]),
                running_style=rng.choice(
                    ["escape", "front", "stalk", "close", "versatile"]),
                front_affinity=rng.uniform(0.8, 1.2),
                back_affinity=rng.uniform(0.8, 1.2))
            db.add(foal)
            db.flush()
            db.add(MatingRecord(
                year=year, breeder_id=b.breeder_id, sire_id=sire.horse_id,
                dam_id=dam.horse_id, foal_id=foal.horse_id,
                stud_fee=chosen["stud_fee"], score=ev["score"],
                inbreeding_coefficient=ev["inbreeding_coefficient"],
                nick_score=ev["nick"]["score"],
                lineage_activity=ev["lineage_activity"]))
            state.foals_bred += 1
            foals_this_year = 1
            events.append(f"{b.name}（{state.label}）が {sire.name} × "
                          f"{dam.name} を配合し {foal.name} が誕生"
                          f"（評価{ev['score']}）")
        apply_annual_costs(state, mares=3, foals=foals_this_year)
        bankrupt = settle_year(state, year)
        b.money, b.foals_bred = state.money, state.foals_bred
        b.expenses, b.status = state.expenses, state.status
        db.add(BreederFundHistory(breeder_id=b.breeder_id, year=year,
                                  money=round(state.money),
                                  prize_income=state.prize_income,
                                  expenses=state.expenses))
        if bankrupt:
            b.bankrupt_year = year
            events.append(f"{b.name}（{state.label}）が破産し退場")
            newcomer = generate_breeder(
                rng, {x.name for x in db.query(Breeder).all()})
            db.add(Breeder(name=newcomer.name,
                           personality=newcomer.personality,
                           money=newcomer.money, status="active",
                           foals_bred=0, wins=0, prize_income=0.0,
                           expenses=0.0, country_id=b.country_id,
                           founded_year=year + 1))
            events.append(f"新規生産者 {newcomer.name}"
                          f"（{newcomer.label}）が参入")
    for text in events:
        db.add(HistoricalEvent(year=year, month=12, week=4,
                               category="breeding", description=text))
    db.flush()
    return events
