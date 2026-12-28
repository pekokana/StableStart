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
                           Race, RaceCalendar, RaceResult, Trainer)
from app.game_calendar import START_YEAR
from app.idle.names import NameDictionary
from .breeders import (PERSONALITIES, BreederState, apply_annual_costs,
                       apply_prize_share, choose_mating, generate_breeder,
                       settle_year, stud_fee)
from .pedigree import (ancestor_tree, descendants, index_horses,
                       sire_line_root)
from .pedigree_table import build_pedigree_table
from .fertility import (FertilityTrait, attempt_conception,
                        conception_probability, fertility_at_age,
                        generate_fertility)
from .theory import evaluate_mating, lineage_activity, nick_table

# 不受胎時の種付け料返金率。現実の「不受胎返金」慣行に寄せ、
# 半額返金・半額は生産者の損失とする（設計判断）。
NON_CONCEPTION_REFUND_RATE = 0.5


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
         "breeder": h.breeder.name if getattr(h, "breeder", None) else None,
         "origin_world_name": getattr(h, "origin_world_name", None),
         "origin_world_id": getattr(h, "origin_world_id", None),
         # 創設世代: 父母がおらず、血統はこの馬から始まる
         "founding": not h.father_id and not h.mother_id
                     and not getattr(h, "origin_world_name", None)}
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
    return state.year if state else START_YEAR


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



# ---------------- races / yearly winners ----------------

_GRADE_ORDER = {"G1": 0, "G2": 1, "G3": 2, "OP": 3, "条件": 4}


def list_races(db):
    """レース一覧（名称・グレード・距離・開催時期・賞金）。

    レース体系は app/data/races.json の初期設定で、開催は毎年
    同じ月・週に繰り返される。"""
    calendars = {c.race_id: c for c in db.query(RaceCalendar).all()}
    countries = {c.country_id: c.name for c in db.query(Country).all()}
    out = []
    for r in db.query(Race).all():
        cal = calendars.get(r.race_id)
        out.append({
            "id": r.race_id, "name": r.name, "grade": r.grade,
            "distance": r.distance, "surface": r.surface,
            "prize": r.prize, "country": countries.get(r.country_id),
            "month": cal.month if cal else None,
            "week": cal.week if cal else None,
        })
    out.sort(key=lambda d: (d["month"] or 99, d["week"] or 99,
                            _GRADE_ORDER.get(d["grade"], 9), d["name"] or ""))
    return out


def race_winners(db, year=None):
    """年ごとの勝ち馬一覧。

    結果は race_results に年付きで保存されている。year 未指定なら
    結果のある最新年（なければ現在年）を返す。勝ち馬は馬詳細へ
    辿れるよう horse_id を含める。"""
    years = sorted({r.year for r in db.query(RaceResult).all()
                    if r.year is not None}, reverse=True)
    selected = year if year is not None else (
        years[0] if years else current_year(db))
    races = {r.race_id: r for r in db.query(Race).all()}
    horses = {h.horse_id: h for h in db.query(Horse).all()}
    winners = []
    for r in db.query(RaceResult).filter(
            RaceResult.year == selected, RaceResult.rank == 1).all():
        race = races.get(r.race_id)
        horse = horses.get(r.horse_id)
        winners.append({
            "race_id": r.race_id,
            "race_name": race.name if race else None,
            "grade": race.grade if race else None,
            "distance": race.distance if race else None,
            "year": r.year, "month": r.month, "week": r.week,
            "horse_id": r.horse_id,
            "horse_name": horse.name if horse else None,
            "prize": r.prize, "time": r.time,
        })
    winners.sort(key=lambda d: (d["month"] or 99, d["week"] or 99,
                                _GRADE_ORDER.get(d["grade"], 9),
                                d["race_name"] or ""))
    return {"year": selected, "years": years, "winners": winners}


# ---------------- fertility traits ----------------

def trait_of(horse, rng=None):
    """Horse row -> FertilityTrait.  Legacy rows (NULL) get a trait
    generated deterministically from the horse id, and persisted
    when rng is given (breeding season), so old DBs keep working."""
    if getattr(horse, "fertility_base", None) is not None:
        return FertilityTrait(horse.fertility_base,
                              horse.fertility_decline or 0.045,
                              horse.fertility_kind or "normal")
    trait = generate_fertility(rng or random.Random(
        f"fertility:{horse.horse_id}:{horse.name}"))
    if rng is not None:
        horse.fertility_base = trait.base
        horse.fertility_decline = trait.decline
        horse.fertility_kind = trait.kind
    return trait


def _age(horse, year):
    return year - horse.birth_year if horse.birth_year else 8


def _fertility_stats(db):
    """Per-horse mating record: 種付け回数・受胎回数・実績率。"""
    stats = defaultdict(lambda: {"matings": 0, "conceptions": 0})
    for r in db.query(MatingRecord).all():
        for hid in (r.sire_id, r.dam_id):
            if hid:
                stats[hid]["matings"] += 1
                if r.conceived:
                    stats[hid]["conceptions"] += 1
    return stats


def _fertility_fields(db, horse, year, fstats):
    trait = trait_of(horse)
    st = fstats.get(horse.horse_id, {"matings": 0, "conceptions": 0})
    return {
        "age": _age(horse, year),
        "fertility_kind": trait.kind,
        "fertility_label": trait.label,
        "fertility_base": round(trait.base, 3),
        # 推定受胎率（その年齢での値）と実績率の差が見える形
        "estimated_fertility": round(
            fertility_at_age(trait, _age(horse, year)), 3),
        "matings": st["matings"],
        "conceptions": st["conceptions"],
        "conception_rate_actual": round(
            st["conceptions"] / st["matings"], 3) if st["matings"] else None,
    }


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
        if h.status != "active":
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
    fstats = _fertility_stats(db)
    rank_year = year if year is not None else current_year(db)
    agg = {}
    for h in horses:
        pid = getattr(h, parent_attr)
        if not pid or pid not in by_id:
            continue
        a = agg.setdefault(pid, {"foals": 0, "winners": 0, "starts": 0,
                                 "wins": 0, "prize": 0.0, "graded_wins": 0,
                                 "best_foal": None, "best_foal_id": None, "best_prize": -1})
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
            a["best_foal_id"] = h.horse_id
    # 種付け実績はあるが産駒がいない馬（低受胎で不受胎続き等）も載せる
    sex = "male" if parent_attr == "father_id" else "female"
    for hid in fstats:
        if hid in by_id and hid not in agg and by_id[hid].sex == sex:
            agg[hid] = {"foals": 0, "winners": 0, "starts": 0, "wins": 0,
                        "prize": 0.0, "graded_wins": 0, "best_foal": None, "best_foal_id": None,
                        "best_prize": -1}
    out = []
    for pid, a in agg.items():
        p = by_id[pid]
        out.append({"id": pid, "name": p.name, "birth_year": p.birth_year,
                    "status": p.status,
                    "father": p.father.name if p.father else None,
                    **a,
                    "winner_rate": round(a["winners"] / a["foals"], 4)
                    if a["foals"] else 0.0,
                    **_fertility_fields(db, p, rank_year, fstats)})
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



# ---------------- horse detail（思い入れ画面） ----------------

_COAT_GENOTYPES = {
    "black": dict(extension=("E", "E"), agouti=("a", "a")),
    "bay": dict(extension=("E", "E"), agouti=("A", "A")),
    "chestnut": dict(extension=("e", "e"), agouti=("A", "A")),
    "grey": dict(grey=("G", "g")),
    "palomino": dict(extension=("e", "e"), cream=("Cr", "n")),
    "buckskin": dict(extension=("E", "E"), agouti=("A", "A"),
                     cream=("Cr", "n")),
}
_COAT_LABELS_JA = {"鹿毛": "bay", "青毛": "black", "栗毛": "chestnut",
                   "芦毛": "grey", "月毛": "palomino", "河原毛": "buckskin",
                   "黒鹿毛": "bay"}


def _coat_view(color, size=96):
    """DBの color（phenotype名 or 日本語）から毛色ラベルとSVGを作る。"""
    from app.idle.coat import COATS, CoatGenotype, coat_svg
    key = color if color in COATS else _COAT_LABELS_JA.get(color)
    if key is None:
        return {"color": color, "coat_label": color, "coat_svg": None}
    genotype = CoatGenotype(**_COAT_GENOTYPES.get(key, {}))
    return {"color": key, "coat_label": COATS[key][0],
            "coat_svg": coat_svg(genotype, size=size)}


def _career(rows):
    return {"starts": len(rows),
            "wins": sum(1 for r in rows if r["rank"] == 1),
            "graded_wins": sum(1 for r in rows if r["rank"] == 1
                               and r["grade"] in ("G1", "G2", "G3")),
            "prize": sum(r["prize"] or 0 for r in rows)}


def _growth_view(horse, year):
    from app.core.training import growth_view
    return growth_view(horse, horse.trainer, _age(horse, year))


def horse_detail(db, horse_id):
    """1頭の詳細: ステータス・戦績・繁殖成績・物語の材料。

    現役は生涯＋今年の戦績、種牡馬・繁殖牝馬は産駒成績の
    その年分と生涯分、受胎率実績、代表産駒まで含める。
    """
    horse = db.query(Horse).get(horse_id)
    if horse is None:
        return None
    year = current_year(db)
    races = {r.race_id: r for r in db.query(Race).all()}
    rows = []
    for r in db.query(RaceResult).filter(
            RaceResult.horse_id == horse_id).all():
        race = races.get(r.race_id)
        rows.append({"year": r.year, "month": r.month, "week": r.week,
                     "rank": r.rank, "prize": r.prize or 0,
                     "race_name": race.name if race else None,
                     "grade": race.grade if race else None,
                     "distance": race.distance if race else None})
    rows.sort(key=lambda x: (x["year"], x["month"], x["week"]))
    by_year = {}
    for r in rows:
        by_year.setdefault(r["year"], []).append(r)
    major = sorted([r for r in rows if r["rank"] == 1],
                   key=lambda r: (r["grade"] not in ("G1", "G2", "G3"),
                                  -r["prize"]))[:10]

    # 繁殖成績（産駒がいる、または種付け実績がある場合）
    foals = foals_of(db, horse_id)
    fstats = _fertility_stats(db)
    breeding = None
    if foals or fstats.get(horse_id, {}).get("matings"):
        def parent_stats(y):
            stats = _result_stats(db, y)
            agg = {"foals": 0, "winners": 0, "starts": 0, "wins": 0,
                   "graded_wins": 0, "prize": 0.0}
            for f in foals:
                s = stats.get(f["id"], {"starts": 0, "wins": 0,
                                        "prize": 0.0, "graded_wins": 0})
                if y is None or s["starts"] > 0:
                    agg["foals"] += 1
                for k in ("starts", "wins", "graded_wins", "prize"):
                    agg[k] += s[k]
                if s["wins"] > 0:
                    agg["winners"] += 1
            agg["winner_rate"] = round(agg["winners"] / agg["foals"], 4) \
                if agg["foals"] else 0.0
            return agg
        breeding = {
            "role": "種牡馬" if horse.sex == "male" else "繁殖牝馬",
            "lifetime": parent_stats(None),
            "this_year": parent_stats(year),
            "this_year_label": year,
            "best_foals": foals[:5],
            **_fertility_fields(db, horse, year, fstats),
        }

    events = [e.description for e in db.query(HistoricalEvent)
              .filter(HistoricalEvent.description.contains(horse.name))
              .order_by(HistoricalEvent.year.desc(),
                        HistoricalEvent.month.desc()).limit(20).all()]

    career = _career(rows)
    highlights = []
    if major:
        top = major[0]
        highlights.append(f"主な勝ち鞍: {top['year']}年 {top['race_name']}"
                          f"（{top['grade'] or '一般'}）")
    if career["wins"]:
        highlights.append(f"通算{career['starts']}戦{career['wins']}勝、"
                          f"獲得賞金{career['prize']:,.0f}")
    if breeding and breeding["best_foals"]:
        best = breeding["best_foals"][0]
        highlights.append(f"代表産駒: {best['name']}"
                          f"（{best['wins']}勝・賞金{best['prize']:,.0f}）")
    if getattr(horse, "origin_world_name", None):
        highlights.append(f"{horse.origin_world_name}から持ち込まれた馬")

    return {
        **_horse_dict(horse),
        **_coat_view(horse.color),
        "age": _age(horse, year), "current_year": year,
        "health": horse.health, "fatigue": horse.fatigue,
        "mental": horse.mental, "start_skill": horse.start_skill,
        "control": horse.control,
        "front_affinity": horse.front_affinity,
        "back_affinity": horse.back_affinity,
        "owner_id": horse.owner_id, "trainer_id": horse.trainer_id,
        "breeder_id": getattr(horse, "breeder_id", None),
        "career": career,
        "career_this_year": _career(by_year.get(year, [])),
        "career_by_year": [{"year": y, **_career(rs)}
                           for y, rs in sorted(by_year.items())],
        "major_wins": major,
        "recent_results": rows[-10:][::-1],
        "breeding": breeding,
        "growth": _growth_view(horse, year),
        "events": events,
        "highlights": highlights,
    }


def pedigree_view(db, horse_id, depth=5):
    by_id = index_horses(db.query(Horse).all())
    tree = ancestor_tree(by_id, horse_id, max_depth=depth)
    horse = by_id.get(horse_id)
    if tree is not None and horse is not None:
        tree["origin_world_name"] = getattr(horse, "origin_world_name", None)
        tree["origin_world_id"] = getattr(horse, "origin_world_id", None)
        # 外部世界から持ち込んだ馬: 祖先が自世界にいない分は
        # 持ち込み血統データとしてそのまま表示する
        imported = None
        if getattr(horse, "imported_pedigree", None):
            import json as _json
            imported = _json.loads(horse.imported_pedigree)
            tree["imported_pedigree"] = imported
        # ダビスタ／ウイニングポスト風の血統表（格子状）。
        # depthは表の世代数として使い、最大6世代。さらに遡るときは
        # 最深世代のマスの馬を起点に表を作り直す。
        tree["table"] = build_pedigree_table(
            by_id, horse_id, generations=depth, imported=imported,
            coat_view=lambda color: _coat_view(color, size=40))
    return tree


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
    year = current_year(db)
    sire, dam = by_id[sire_id], by_id[dam_id]
    s_trait, d_trait = trait_of(sire), trait_of(dam)
    ev["sire_fertility"] = round(
        fertility_at_age(s_trait, _age(sire, year)), 3)
    ev["dam_fertility"] = round(
        fertility_at_age(d_trait, _age(dam, year)), 3)
    ev["sire_fertility_label"] = s_trait.label
    ev["dam_fertility_label"] = d_trait.label
    ev["conception_probability"] = round(conception_probability(
        s_trait, _age(sire, year), d_trait, _age(dam, year)), 3)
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
    """繁殖シーズン（年フローの明示イベント）。

    年の大きな流れの中で、年末処理から呼ばれる繁殖フェーズ。
    旧「年末配合フェーズ」を置き換えるもので、二重には走らない。

    流れ: 生産者が配合を選択（種付け）→ 受胎判定（種牡馬×繁殖牝馬
    両方の受胎率）→ 受胎すれば翌春に出産、不受胎なら種付け料の
    半額返金（不受胎返金）で残りは生産者の損失。維持費・破産・
    新規参入の精算もここで行う。各段階は出来事フィードに流れる。
    """
    rng = rng or random.Random(year)
    breeders = [b for b in ensure_breeders(db) if b.status == "active"]
    horses = db.query(Horse).all()
    by_id = index_horses(horses)
    results = db.query(RaceResult).all()
    # 繁殖候補は引退して繁殖入りした馬だけ（status=retired）。
    # 現役競走馬は配合対象にならない。常緑型は高齢でも候補に残る
    sires = [h for h in horses if h.sex == "male" and h.status == "retired"
             and 3 <= _age(h, year) <= 30]
    mares = [h for h in horses if h.sex == "female"
             and h.status == "retired" and 3 <= _age(h, year) <= 30]
    owners = db.query(Owner).all()
    trainers = db.query(Trainer).all()
    names = NameDictionary.load()
    sire_stats = {r["id"]: r for r in sire_ranking(db, limit=10000)}
    events = []          # (year, month, week, text)
    if not sires or not mares:
        # 創設世代だけの初期世界など、配合先がいない期間。
        # 生産者は種付けできず、維持費だけがかかる（破産もありうる）。
        events.append((year, 3, 1,
                       f"{year}年 繁殖シーズン: 引退馬がまだおらず"
                       f"種牡馬・繁殖牝馬がいないため配合なし"
                       f"（競走馬の引退を待つ）"))
        for b in breeders:
            state = BreederState(b.name, b.personality, b.money, b.status,
                                 b.foals_bred or 0, b.wins or 0,
                                 b.prize_income or 0.0, b.expenses or 0.0)
            apply_annual_costs(state, mares=1, foals=0)
            bankrupt = settle_year(state, year)
            b.money, b.expenses, b.status = (state.money, state.expenses,
                                             state.status)
            db.add(BreederFundHistory(
                breeder_id=b.breeder_id, year=year,
                money=round(state.money),
                prize_income=state.prize_income, expenses=state.expenses))
            if bankrupt:
                b.bankrupt_year = year
                events.append((year, 12, 4,
                               f"{b.name}（{state.label}）が配合先のない"
                               f"まま資金が尽き破産し退場"))
                newcomer = generate_breeder(
                    rng, {x.name for x in db.query(Breeder).all()})
                db.add(Breeder(name=newcomer.name,
                               personality=newcomer.personality,
                               money=newcomer.money, status="active",
                               foals_bred=0, wins=0, prize_income=0.0,
                               expenses=0.0, country_id=b.country_id,
                               founded_year=year + 1))
                events.append((year, 12, 4,
                               f"新規生産者 {newcomer.name}"
                               f"（{newcomer.label}）が参入"))
        for ev_year, month, week, text in events:
            db.add(HistoricalEvent(year=ev_year, month=month, week=week,
                                   category="breeding", description=text))
        db.flush()
        return [text for _, _, _, text in events]
    events.append((year, 3, 1,
                   f"{year}年 繁殖シーズン開始（種牡馬{len(sires)}頭・"
                   f"繁殖牝馬{len(mares)}頭）"))
    conceived_count = failed_count = 0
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
            prob = conception_probability(
                trait_of(sire, rng), _age(sire, year),
                trait_of(dam, rng), _age(dam, year))
            candidates.append({"sire_id": sire.horse_id,
                               "dam_id": dam.horse_id,
                               "evaluation": ev, "stud_fee": fee,
                               "conception_probability": prob})
        chosen = choose_mating(state, candidates, rng)
        foals_this_year = 0
        if chosen:
            ev = chosen["evaluation"]
            sire, dam = by_id[chosen["sire_id"]], by_id[chosen["dam_id"]]
            s_trait, d_trait = trait_of(sire, rng), trait_of(dam, rng)
            s_fert = fertility_at_age(s_trait, _age(sire, year))
            d_fert = fertility_at_age(d_trait, _age(dam, year))
            # --- 種付けイベント ---
            state.money -= chosen["stud_fee"]
            state.expenses += chosen["stud_fee"]
            events.append((year, 3, 2,
                           f"{b.name}（{state.label}）が {sire.name}"
                           f"（{_age(sire, year)}歳・{s_trait.label}）× "
                           f"{dam.name}（{_age(dam, year)}歳・"
                           f"{d_trait.label}）に種付け"
                           f"（推定受胎率{chosen['conception_probability']:.0%}）"))
            # --- 受胎判定イベント ---
            conceived, prob = attempt_conception(
                rng, s_trait, _age(sire, year), d_trait, _age(dam, year))
            foal = None
            refund = 0.0
            if conceived:
                conceived_count += 1
                events.append((year, 4, 2,
                               f"{dam.name} が受胎（父 {sire.name}）"))
                ability = ev["expected_ability"]
                foal_trait = generate_fertility(rng, s_trait, d_trait)
                from app.core.training import (generate_growth,
                                               trait_of as _growth_of)
                foal_growth = generate_growth(
                    rng, sire=_growth_of(sire, rng),
                    dam=_growth_of(dam, rng))
                # 仔は到達上限より下から生まれ、調教で伸びていく。
                # 早熟ほど上限に近い状態で、晩成ほど低く生まれる。
                _frac = {"early": (0.78, 0.90), "normal": (0.68, 0.82),
                         "late": (0.58, 0.72)}[foal_growth.kind]
                foal_speed = max(0.25, foal_growth.ceiling_speed
                                 * rng.uniform(*_frac))
                foal_stamina = max(0.25, foal_growth.ceiling_stamina
                                   * rng.uniform(*_frac))
                foal = Horse(
                    name=names.generate(rng), birth_year=year + 1,
                    sex=rng.choice(["male", "female"]), color=dam.color,
                    speed=foal_speed,
                    stamina=foal_stamina,
                    father_id=sire.horse_id, mother_id=dam.horse_id,
                    owner_id=rng.choice(owners).owner_id if owners else None,
                    trainer_id=(rng.choice(trainers).trainer_id
                                if trainers else None),
                    breeder_id=b.breeder_id, status="young",
                    fatigue=0.0, health=rng.uniform(0.85, 0.98),
                    mental=rng.uniform(0.45, 0.95),
                    temper=rng.choice(["normal", "aggressive", "fragile"]),
                    running_style=rng.choice(
                        ["escape", "front", "stalk", "close", "versatile"]),
                    front_affinity=rng.uniform(0.85, 1.15),
                    back_affinity=rng.uniform(0.85, 1.15),
                    fertility_base=foal_trait.base,
                    fertility_decline=foal_trait.decline,
                    fertility_kind=foal_trait.kind,
                    growth_kind=foal_growth.kind,
                    ceiling_speed=foal_growth.ceiling_speed,
                    ceiling_stamina=foal_growth.ceiling_stamina,
                    growth_rate=foal_growth.growth_rate)
                db.add(foal)
                db.flush()
                state.foals_bred += 1
                foals_this_year = 1
                # --- 出産イベント（翌春） ---
                events.append((year + 1, 2, 1,
                               f"{foal.name} が誕生（父 {sire.name}・"
                               f"母 {dam.name}・生産 {b.name}・"
                               f"配合評価{ev['score']}）"))
            else:
                failed_count += 1
                # 不受胎返金: 半額返金、残りは生産者の損失
                refund = chosen["stud_fee"] * NON_CONCEPTION_REFUND_RATE
                state.money += refund
                state.expenses -= refund
                events.append((year, 4, 2,
                               f"{dam.name} は不受胎（父 {sire.name}・"
                               f"推定受胎率{prob:.0%}）。{b.name} へ"
                               f"種付け料の半額{refund:,.0f}を返金"))
            db.add(MatingRecord(
                year=year, breeder_id=b.breeder_id, sire_id=sire.horse_id,
                dam_id=dam.horse_id,
                foal_id=foal.horse_id if foal else None,
                stud_fee=chosen["stud_fee"], score=ev["score"],
                inbreeding_coefficient=ev["inbreeding_coefficient"],
                nick_score=ev["nick"]["score"],
                lineage_activity=ev["lineage_activity"],
                conceived=1 if conceived else 0,
                conception_probability=round(prob, 4),
                sire_fertility=round(s_fert, 4),
                dam_fertility=round(d_fert, 4),
                fee_refunded=refund))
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
            events.append((year, 12, 4,
                           f"{b.name}（{state.label}）が破産し退場"))
            newcomer = generate_breeder(
                rng, {x.name for x in db.query(Breeder).all()})
            db.add(Breeder(name=newcomer.name,
                           personality=newcomer.personality,
                           money=newcomer.money, status="active",
                           foals_bred=0, wins=0, prize_income=0.0,
                           expenses=0.0, country_id=b.country_id,
                           founded_year=year + 1))
            events.append((year, 12, 4,
                           f"新規生産者 {newcomer.name}"
                           f"（{newcomer.label}）が参入"))
    events.append((year, 12, 4,
                   f"{year}年 繁殖シーズン終了（受胎{conceived_count}件・"
                   f"不受胎{failed_count}件）"))
    for ev_year, month, week, text in events:
        db.add(HistoricalEvent(year=ev_year, month=month, week=week,
                               category="breeding", description=text))
    db.flush()
    return [text for _, _, _, text in events]
