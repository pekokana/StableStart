"""DB-facing breeding/observation service.

All list/ranking data is derived from existing tables (horses,
race_results, owners, trainers) plus the new breeder tables.
Nothing is fabricated: e.g. graded-race wins use races.grade when
present, otherwise the field is simply 0.
"""
import random
from collections import defaultdict

from sqlalchemy import case, func
from sqlalchemy.orm import joinedload

from app.db.models import (Breeder, BreederFundHistory, Country, GameState,
                           GenerationStat,
                           HistoricalEvent, Horse, MatingRecord, Owner,
                           HallOfFameEntry, Race, RaceCalendar,
                           RaceResult, Trainer)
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

# 生産者1人あたりの年間配合数。人口バランス調整の要
MATINGS_PER_BREEDER = 2
TWIN_PROBABILITY = 0.03  # 双子の発生確率


COUNTRY_TRAIT_LABELS = {"A": "スピード寄り", "B": "スタミナ寄り",
                        "C": "バランス型", "D": "スピード・スタミナ両立",
                        "E": "持久寄り", "F": "短距離寄り"}


def country_of_horse(h):
    """馬の所属国。馬自体に国カラムはなく、馬主→調教師→生産者の
    所属国で決まる。セリで馬主が変われば所属国も変わる。"""
    for person in (getattr(h, "owner", None), getattr(h, "trainer", None),
                   getattr(h, "breeder", None)):
        country = getattr(person, "country", None) if person else None
        if country is not None:
            return country
        if person is not None and getattr(person, "country_id", None):
            return type("C", (), {"country_id": person.country_id,
                                  "name": None})()
    return None


def _horses_eager(db):
    """馬一覧用に父母・馬主・調教師・生産者と所属国を一括取得する。

    遅延読み込みのままだと馬の頭数分だけ追加クエリが走り
    （N+1）、経年で頭数が増えるほど一覧取得が遅くなる。
    """
    return (db.query(Horse)
            .options(joinedload(Horse.father), joinedload(Horse.mother),
                     joinedload(Horse.owner).joinedload(Owner.country),
                     joinedload(Horse.trainer).joinedload(Trainer.country),
                     joinedload(Horse.breeder))
            .all())


def _horses_by_ids(db, horse_ids):
    """指定した馬だけを、所属国まで一括取得して返す。"""
    if not horse_ids:
        return []
    return (db.query(Horse)
            .options(joinedload(Horse.father), joinedload(Horse.mother),
                     joinedload(Horse.owner).joinedload(Owner.country),
                     joinedload(Horse.trainer).joinedload(Trainer.country),
                     joinedload(Horse.breeder))
            .filter(Horse.horse_id.in_(list(horse_ids))).all())


def _country_id_maps(db):
    """馬主/調教師/生産者ID -> 国ID の対応表（軽量カラム取得）。"""
    return (
        dict(db.query(Owner.owner_id, Owner.country_id).all()),
        dict(db.query(Trainer.trainer_id, Trainer.country_id).all()),
        dict(db.query(Breeder.breeder_id, Breeder.country_id).all()),
    )


def _horse_country_id(owner_id, trainer_id, breeder_id, maps):
    owners, trainers, breeders = maps
    for person_id, table in ((owner_id, owners), (trainer_id, trainers),
                             (breeder_id, breeders)):
        if person_id and table.get(person_id):
            return table[person_id]
    return None


def _result_rows(db, rank=None):
    """race_results の必要カラムだけを dict のリストで返す。

    血統理論（ニックス・系統活性）は horse_id/year/rank/prize
    しか使わないため、全カラムのORMオブジェクト化を避ける。
    """
    q = db.query(RaceResult.horse_id, RaceResult.year,
                 RaceResult.rank, RaceResult.prize)
    if rank is not None:
        q = q.filter(RaceResult.rank == rank)
    return [{"horse_id": hid, "year": year, "rank": r, "prize": prize}
            for hid, year, r, prize in q.all()]


def _country_fields(country):
    if country is None:
        return {"country_id": None, "country": None, "country_label": None}
    name = getattr(country, "name", None)
    trait = COUNTRY_TRAIT_LABELS.get(name)
    return {"country_id": getattr(country, "country_id", None),
            "country": name,
            "country_label": f"{name}国（{trait}）" if name and trait
            else (f"{name}国" if name else None)}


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
         **_country_fields(country_of_horse(h)),
         "origin_world_name": getattr(h, "origin_world_name", None),
         "origin_world_id": getattr(h, "origin_world_id", None),
         # 創設世代: 父母がおらず、血統はこの馬から始まる
         "founding": not h.father_id and not h.mother_id
                     and not getattr(h, "origin_world_name", None)}
    if stats is not None:
        d.update(stats)
    return d


def _result_stats(db, year=None, horse_ids=None):
    """Per-horse starts/wins/prize/graded wins, optionally one year.

    経年で race_results が増えても重くならないよう、全行を
    ORMオブジェクト化せず SQL の GROUP BY で集計する。
    horse_ids 指定時はその馬だけに絞る（馬詳細・産駒一覧用）。
    """
    graded = case((Race.grade.in_(("G1", "G2", "G3")), 1), else_=0)
    q = (db.query(
            RaceResult.horse_id,
            func.count().label("starts"),
            func.sum(case((RaceResult.rank == 1, 1), else_=0))
            .label("wins"),
            func.coalesce(func.sum(RaceResult.prize), 0.0).label("prize"),
            func.sum(case((RaceResult.rank == 1, graded), else_=0))
            .label("graded_wins"))
         .outerjoin(Race, Race.race_id == RaceResult.race_id)
         .group_by(RaceResult.horse_id))
    if year is not None:
        q = q.filter(RaceResult.year == year)
    if horse_ids is not None:
        if not horse_ids:
            return {}
        q = q.filter(RaceResult.horse_id.in_(list(horse_ids)))
    return {hid: {"starts": starts or 0, "wins": wins or 0,
                  "prize": float(prize or 0.0),
                  "graded_wins": graded_wins or 0}
            for hid, starts, wins, prize, graded_wins in q.all()}


def current_year(db):
    state = db.query(GameState).first()
    return state.year if state else START_YEAR


def ensure_breeders(db, count=None, seed="breeders"):
    """Create breeder characters if none exist (existing DBs included)."""
    if db.query(Breeder).count() > 0:
        return db.query(Breeder).all()
    rng = random.Random(seed)
    countries = db.query(Country).all()
    if count is None:
        # 国が増えれば生産者も増える（1国あたり3人）
        count = 3 * len(countries) if countries else 12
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
    years = [y for (y,) in db.query(RaceResult.year).distinct()
             .filter(RaceResult.year.isnot(None))
             .order_by(RaceResult.year.desc()).all()]
    selected = year if year is not None else (
        years[0] if years else current_year(db))
    races = {r.race_id: r for r in db.query(Race).all()}
    countries = {c.country_id: c for c in db.query(Country).all()}
    podium_rows = db.query(RaceResult).filter(
        RaceResult.year == selected, RaceResult.rank <= 3).all()
    horses = {h.horse_id: h for h in _horses_by_ids(
        db, {r.horse_id for r in podium_rows})}
    podium = {}
    for r in podium_rows:
        horse = horses.get(r.horse_id)
        podium.setdefault(r.race_id, []).append({
            "rank": r.rank, "horse_id": r.horse_id,
            "horse_name": horse.name if horse else None,
            **(_country_fields(country_of_horse(horse)) if horse else {}),
            "prize": r.prize, "time": r.time})
    for rows in podium.values():
        rows.sort(key=lambda d: d["rank"])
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
            **(_country_fields(countries.get(race.country_id))
               if race else {}),
            "year": r.year, "month": r.month, "week": r.week,
            "horse_id": r.horse_id,
            "horse_name": horse.name if horse else None,
            "prize": r.prize, "time": r.time,
            "podium": podium.get(r.race_id, []),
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
    """Per-horse mating record: 種付け回数・受胎回数・実績率。

    種牡馬側・繁殖牝馬側をそれぞれ SQL で集計して合算する。
    """
    stats = defaultdict(lambda: {"matings": 0, "conceptions": 0})
    for column in (MatingRecord.sire_id, MatingRecord.dam_id):
        rows = (db.query(
                    column,
                    func.count().label("matings"),
                    func.sum(case((MatingRecord.conceived == 1, 1),
                                  else_=0)).label("conceptions"))
                .filter(column.isnot(None))
                .group_by(column).all())
        for hid, matings, conceptions in rows:
            stats[hid]["matings"] += matings or 0
            stats[hid]["conceptions"] += conceptions or 0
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

_EMPTY_STATS = {"starts": 0, "wins": 0, "prize": 0.0, "graded_wins": 0}


def _horse_rows(db, stats, limit, q="", sex=None, status=None,
                country_id=None, require_starts=False):
    """候補を軽量カラムで絞って並べ、表示分だけ詳細取得する。"""
    maps = _country_id_maps(db) if country_id else None
    candidates = []
    rows = db.query(Horse.horse_id, Horse.name, Horse.sex, Horse.status,
                    Horse.owner_id, Horse.trainer_id,
                    Horse.breeder_id).all()
    for hid, name, h_sex, h_status, owner_id, trainer_id, breeder_id in rows:
        if q and q not in (name or ""):
            continue
        if sex and h_sex != sex:
            continue
        if status and h_status != status:
            continue
        if country_id and _horse_country_id(
                owner_id, trainer_id, breeder_id, maps) != country_id:
            continue
        s = stats.get(hid, _EMPTY_STATS)
        if require_starts and not s["starts"]:
            continue
        candidates.append((hid, s))
    candidates.sort(key=lambda x: (-x[1]["prize"], -x[1]["wins"]))
    selected = candidates[:limit]
    horses = {h.horse_id: h for h in _horses_by_ids(
        db, [hid for hid, _s in selected])}
    return [_horse_dict(horses[hid], s) for hid, s in selected
            if hid in horses]


def list_horses(db, q="", sex=None, status=None, limit=500, country_id=None):
    return _horse_rows(db, _result_stats(db), limit, q=q, sex=sex,
                       status=status, country_id=country_id)


def active_horse_ranking(db, year=None, limit=50, country_id=None):
    """現役競走馬の成績ランキング（勝ち数・獲得賞金）。"""
    return _horse_rows(db, _result_stats(db, year), limit,
                       status="active", country_id=country_id,
                       require_starts=True)


def list_trainers(db, q="", country_id=None, include_retired=False):
    stats = _result_stats(db)
    agg = defaultdict(lambda: {"horses": 0, "starts": 0, "wins": 0, "prize": 0.0})
    for horse_id, trainer_id in db.query(
            Horse.horse_id, Horse.trainer_id).all():
        if not trainer_id:
            continue
        a = agg[trainer_id]
        a["horses"] += 1
        s = stats.get(horse_id, {})
        a["starts"] += s.get("starts", 0)
        a["wins"] += s.get("wins", 0)
        a["prize"] += s.get("prize", 0.0)
    countries = {c.country_id: c for c in db.query(Country).all()}
    out = []
    for t in db.query(Trainer).all():
        if q and q not in (t.name or ""):
            continue
        if country_id and t.country_id != country_id:
            continue
        retired = getattr(t, "status", None) == "retired"
        if retired and not include_retired:
            continue
        out.append({"id": t.trainer_id, "name": t.name, "skill": t.skill,
                    **_country_fields(countries.get(t.country_id)),
                    "personality": t.personality, "reputation": t.reputation,
                    "age": t.age, "retire_age": t.retire_age,
                    "status": "retired" if retired else "active",
                    "status_label": "引退" if retired else "現役",
                    "retired_year": getattr(t, "retired_year", None),
                    **agg.get(t.trainer_id,
                                            {"horses": 0, "starts": 0,
                                             "wins": 0, "prize": 0.0})})
    out.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return out


def list_owners(db, q="", country_id=None, include_retired=False):
    stats = _result_stats(db)
    agg = defaultdict(lambda: {"horses": 0, "wins": 0, "prize": 0.0})
    for horse_id, owner_id in db.query(
            Horse.horse_id, Horse.owner_id).all():
        if not owner_id:
            continue
        a = agg[owner_id]
        a["horses"] += 1
        s = stats.get(horse_id, {})
        a["wins"] += s.get("wins", 0)
        a["prize"] += s.get("prize", 0.0)
    countries = {c.country_id: c for c in db.query(Country).all()}
    out = []
    for o in db.query(Owner).all():
        if q and q not in (o.name or ""):
            continue
        if country_id and o.country_id != country_id:
            continue
        retired = getattr(o, "status", None) == "retired"
        if retired and not include_retired:
            continue
        out.append({"id": o.owner_id, "name": o.name, "ideology": o.ideology,
                    **_country_fields(countries.get(o.country_id)),
                    "money": o.money, "age": getattr(o, "age", None),
                    "retire_age": getattr(o, "retire_age", None),
                    "status": "retired" if retired else "active",
                    "status_label": "引退" if retired else "現役",
                    "retired_year": getattr(o, "retired_year", None),
                    **agg.get(o.owner_id, {"horses": 0, "wins": 0, "prize": 0.0})})
    out.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return out


def _parent_ranking(db, parent_attr, year=None, limit=50, country_id=None, include_dead=False):
    """種牡馬/繁殖牝馬ランキング: 産駒数・勝ち上がり率・産駒賞金。
    year 指定時はその年の産駒成績（種牡馬のその年の成績）。"""
    stats = _result_stats(db, year)
    # 全馬をORM化せず、集計に必要なカラムだけ読む
    horse_rows = db.query(
        Horse.horse_id, Horse.name, Horse.sex, Horse.status,
        Horse.birth_year, Horse.father_id, Horse.mother_id,
        Horse.owner_id, Horse.trainer_id, Horse.breeder_id).all()
    by_id = {r.horse_id: r for r in horse_rows}
    fstats = _fertility_stats(db)
    rank_year = year if year is not None else current_year(db)
    agg = {}
    for h in horse_rows:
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
    maps = _country_id_maps(db) if country_id else None
    candidates = []
    for pid, a in agg.items():
        p = by_id[pid]
        # 基本表示は生存馬のみ。死亡馬は殿堂・歴史として
        # include_dead=True のときだけ載せる。
        if p.status == "dead" and not include_dead:
            continue
        if country_id and _horse_country_id(
                p.owner_id, p.trainer_id, p.breeder_id,
                maps) != country_id:
            continue
        candidates.append((pid, a))
    candidates.sort(key=lambda x: (-x[1]["prize"], -x[1]["wins"]))
    selected = candidates[:limit]
    parents = {h.horse_id: h for h in _horses_by_ids(
        db, [pid for pid, _a in selected])}
    out = []
    for pid, a in selected:
        p = parents.get(pid)
        if p is None:
            continue
        out.append({"id": pid, "name": p.name, "birth_year": p.birth_year,
                    "status": p.status,
                    **_country_fields(country_of_horse(p)),
                    "father": p.father.name if p.father else None,
                    **a,
                    "winner_rate": round(a["winners"] / a["foals"], 4)
                    if a["foals"] else 0.0,
                    **_fertility_fields(db, p, rank_year, fstats)})
    return out


def sire_ranking(db, year=None, limit=50, country_id=None, include_dead=False):
    return _parent_ranking(db, "father_id", year, limit, country_id, include_dead)


def broodmare_ranking(db, year=None, limit=50, country_id=None, include_dead=False):
    return _parent_ranking(db, "mother_id", year, limit, country_id, include_dead)


def foals_of(db, horse_id, limit=200):
    """繁殖牝馬（または種牡馬）の子供一覧とその成績。"""
    foals = (db.query(Horse)
             .options(joinedload(Horse.father), joinedload(Horse.mother),
                      joinedload(Horse.owner).joinedload(Owner.country),
                      joinedload(Horse.trainer).joinedload(Trainer.country),
                      joinedload(Horse.breeder))
             .filter((Horse.father_id == horse_id)
                     | (Horse.mother_id == horse_id)).all())
    stats = _result_stats(db, horse_ids=[h.horse_id for h in foals])
    rows = []
    for h in foals:
        if True:
            rows.append(_horse_dict(h, stats.get(
                h.horse_id, {"starts": 0, "wins": 0, "prize": 0.0,
                             "graded_wins": 0})))
    rows.sort(key=lambda d: (-d["prize"], -d["wins"]))
    return rows[:limit]


def lineage_overview(db):
    """系統情報: 父系ごとの頭数・産駒成績・系統活性。"""
    horses = _horses_eager(db)
    by_id = index_horses(horses)
    results = _result_rows(db, rank=1)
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
                    **(_country_fields(country_of_horse(founder))
                       if founder else {}),
                    **a, **activity.get(root, {"activity": 0.0, "wins": 0,
                                                "foals": 0})})
    out.sort(key=lambda d: (-d["activity"], -d["prize"]))
    return out


# 系統・牝系の確立条件（マニュアル第22章と対応）
SIRE_LINE_ESTABLISHED = {"descendants": 20, "active": 5, "graded_wins": 3}
FEMALE_FAMILY_ESTABLISHED = {"descendants": 15, "broodmares": 5,
                             "graded_wins": 3}


def _wins_by_grade(db, grades):
    rows = (db.query(RaceResult.horse_id, func.count())
            .join(Race, Race.race_id == RaceResult.race_id)
            .filter(RaceResult.rank == 1, Race.grade.in_(grades))
            .group_by(RaceResult.horse_id).all())
    return defaultdict(int, {hid: count for hid, count in rows})


def _graded_wins(db):
    return _wins_by_grade(db, ("G1", "G2", "G3"))


def lineage_establishment(db):
    """種牡馬の系統確立判定。

    条件: 父系子孫20頭以上、現役子孫5頭以上、系統内の重賞勝利
    合計3勝以上をすべて満たしたら「系統確立」とする。
    """
    horses = _horses_eager(db)
    by_id = index_horses(horses)
    graded = _graded_wins(db)
    agg = {}
    for h in horses:
        root = sire_line_root(by_id, h.horse_id)
        a = agg.setdefault(root, {"descendants": 0, "active": 0,
                                  "graded_wins": 0})
        a["descendants"] += 1
        if h.status == "active":
            a["active"] += 1
        a["graded_wins"] += graded.get(h.horse_id, 0)
    out = []
    for root, a in agg.items():
        founder = by_id.get(root)
        established = (
            a["descendants"] >= SIRE_LINE_ESTABLISHED["descendants"]
            and a["active"] >= SIRE_LINE_ESTABLISHED["active"]
            and a["graded_wins"] >= SIRE_LINE_ESTABLISHED["graded_wins"])
        out.append({"root_id": root,
                    "name": founder.name if founder else str(root),
                    **(_country_fields(country_of_horse(founder))
                       if founder else {}),
                    **a, "established": established,
                    "established_label": "系統確立" if established else ""})
    out.sort(key=lambda d: (-d["established"], -d["graded_wins"],
                            -d["descendants"]))
    return out


def _female_family_root(by_id, horse_id, max_steps=10000):
    """母系を遡った牝系の始祖（母の母の母…の最上位）。"""
    cur, steps = horse_id, 0
    while steps < max_steps:
        h = by_id.get(cur)
        if h is None or not h.mother_id or h.mother_id not in by_id:
            return cur
        cur = h.mother_id
        steps += 1
    return cur


def female_family_overview(db):
    """繁殖牝馬の牝系確立判定。

    条件: 母系子孫15頭以上、牝系内の繁殖牝馬5頭以上、牝系内の
    重賞勝利合計3勝以上をすべて満たしたら「牝系確立」とする。
    """
    horses = _horses_eager(db)
    by_id = index_horses(horses)
    graded = _graded_wins(db)
    stats = _result_stats(db)
    agg = {}
    for h in horses:
        root = _female_family_root(by_id, h.horse_id)
        a = agg.setdefault(root, {"descendants": 0, "broodmares": 0,
                                  "active": 0, "wins": 0, "prize": 0.0,
                                  "graded_wins": 0})
        a["descendants"] += 1
        if h.sex == "female" and h.status == "retired":
            a["broodmares"] += 1
        if h.status == "active":
            a["active"] += 1
        s = stats.get(h.horse_id, {})
        a["wins"] += s.get("wins", 0)
        a["prize"] += s.get("prize", 0.0)
        a["graded_wins"] += graded.get(h.horse_id, 0)
    out = []
    for root, a in agg.items():
        founder = by_id.get(root)
        established = (
            a["descendants"] >= FEMALE_FAMILY_ESTABLISHED["descendants"]
            and a["broodmares"] >= FEMALE_FAMILY_ESTABLISHED["broodmares"]
            and a["graded_wins"]
            >= FEMALE_FAMILY_ESTABLISHED["graded_wins"])
        out.append({"root_id": root,
                    "name": founder.name if founder else str(root),
                    **(_country_fields(country_of_horse(founder))
                       if founder else {}),
                    **a, "established": established,
                    "established_label": "牝系確立" if established else ""})
    out.sort(key=lambda d: (-d["established"], -d["graded_wins"],
                            -d["descendants"]))
    return out


def inbreeding_patterns(db, include_inactive=False):
    """インブリード一覧: 人気のクロスパターン。

    既に存在しないパターン（現役・幼駒の該当馬がいない）は
    初期表示では出さず、include_inactive で表示できる。
    """
    from .pedigree import inbreeding_coefficient
    horses = _horses_eager(db)
    by_id = index_horses(horses)
    stats = _result_stats(db)
    agg = {}
    for h in horses:
        if not h.father_id or not h.mother_id:
            continue
        _f, crosses = inbreeding_coefficient(by_id, h.father_id,
                                             h.mother_id)
        for cross in crosses:
            key = (cross.get("ancestor_id"), cross.get("notation"))
            a = agg.setdefault(key, {"foals": 0, "active_foals": 0,
                                     "wins": 0, "prize": 0.0})
            a["foals"] += 1
            if h.status in ("active", "young"):
                a["active_foals"] += 1
            s = stats.get(h.horse_id, {})
            a["wins"] += s.get("wins", 0)
            a["prize"] += s.get("prize", 0.0)
    out = []
    for (ancestor_id, notation), a in agg.items():
        if not include_inactive and a["active_foals"] == 0:
            continue
        ancestor = by_id.get(ancestor_id)
        out.append({"ancestor_id": ancestor_id,
                    "name": ancestor.name if ancestor else str(ancestor_id),
                    "notation": notation,
                    **(_country_fields(country_of_horse(ancestor))
                       if ancestor else {}),
                    **a})
    out.sort(key=lambda d: (-d["foals"], -d["wins"]))
    return out


def nick_patterns(db, include_inactive=False):
    """ニックス一覧: 父系×母父系の人気・好相性の組み合わせ。

    既に存在しないパターン（現役・幼駒の該当馬がいない）は
    初期表示では出さず、include_inactive で表示できる。
    """
    from .theory import nick_table
    horses = db.query(Horse).all()
    by_id = index_horses(horses)
    table = nick_table(by_id, _result_rows(db),
                       current_year=current_year(db))
    active_counts = defaultdict(int)
    for h in horses:
        if h.status not in ("active", "young"):
            continue
        if not h.father_id or not h.mother_id:
            continue
        dam = by_id.get(h.mother_id)
        if not dam or not dam.father_id:
            continue
        key = (sire_line_root(by_id, h.father_id),
               sire_line_root(by_id, dam.father_id))
        active_counts[key] += 1
    out = []
    for (sire_root, bms_root), entry in table.items():
        active_foals = active_counts.get((sire_root, bms_root), 0)
        if not include_inactive and active_foals == 0:
            continue
        sire_founder = by_id.get(sire_root)
        bms_founder = by_id.get(bms_root)
        out.append({
            "sire_line_id": sire_root,
            "sire_line": sire_founder.name if sire_founder else str(sire_root),
            "broodmare_sire_line_id": bms_root,
            "broodmare_sire_line": (bms_founder.name if bms_founder
                                    else str(bms_root)),
            "name": f"{sire_founder.name if sire_founder else sire_root}系"
                    f" × {bms_founder.name if bms_founder else bms_root}系",
            "active_foals": active_foals,
            **entry,
        })
    out.sort(key=lambda d: (-d["foals"], -d["score"]))
    return out


def breeder_ranking(db, country_id=None):
    ensure_breeders(db)
    out = []
    countries = {c.country_id: c for c in db.query(Country).all()}
    histories = defaultdict(list)
    for breeder_id, hist_year, money in (
            db.query(BreederFundHistory.breeder_id,
                     BreederFundHistory.year,
                     BreederFundHistory.money)
            .order_by(BreederFundHistory.year).all()):
        histories[breeder_id].append({"year": hist_year, "money": money})
    for b in db.query(Breeder).all():
        if country_id and b.country_id != country_id:
            continue
        history = histories.get(b.breeder_id, [])
        out.append({"id": b.breeder_id, "name": b.name,
                    **_country_fields(countries.get(b.country_id)),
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
            stats = _result_stats(db, y,
                                  horse_ids=[f["id"] for f in foals])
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
        "preferred_distance": getattr(horse, "preferred_distance", None),
        "surface_preference": getattr(horse, "surface_preference", None),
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
    by_id = index_horses(_horses_eager(db))
    results = _result_rows(db)
    ev = evaluate_mating(by_id, results, sire_id, dam_id, current_year(db))
    if ev is None:
        return None
    sire_stats = {r["id"]: r for r in sire_ranking(db, limit=10000)}
    s = sire_stats.get(sire_id, {})
    ev["stud_fee"] = stud_fee(s.get("wins", 0), s.get("prize", 0),
                              ev["lineage_activity"])
    ev["sire_name"] = by_id[sire_id].name
    ev["dam_name"] = by_id[dam_id].name
    sire_country = _country_fields(country_of_horse(by_id[sire_id]))
    dam_country = _country_fields(country_of_horse(by_id[dam_id]))
    ev["sire_country"] = sire_country["country_label"]
    ev["dam_country"] = dam_country["country_label"]
    ev["cross_border"] = bool(sire_country["country_id"]
                              and dam_country["country_id"]
                              and sire_country["country_id"]
                              != dam_country["country_id"])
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
    from app.core.people import active_owners, active_trainers
    owners = active_owners(db)
    trainers = active_trainers(db)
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
    used_dam_ids = set()
    for b in breeders:
        state = BreederState(b.name, b.personality, b.money, b.status,
                             b.foals_bred or 0, b.wins or 0,
                             b.prize_income or 0.0, b.expenses or 0.0)
        # 人口バランス: 生産者×年1配合では仔が少なく
        # 生まれず、現役寿命3〜4年では現役数が初期72頭から
        # 20頭台へ減ってしまう。生産者ごとに年3配合とし、
        # 同じ繁殖牝馬はその年1回だけ種付けされる。
        foals_this_year = 0
        for _mating in range(MATINGS_PER_BREEDER):
            candidates = []
            available_mares = [m for m in mares
                               if m.horse_id not in used_dam_ids]
            if not available_mares:
                break
            for _ in range(12):
                dam = rng.choice(available_mares)
                dam_cid = _country_fields(country_of_horse(dam))["country_id"]
                same_country = [x for x in sires
                                if _country_fields(country_of_horse(x))["country_id"] == dam_cid]
                if same_country and rng.random() < 0.7:
                    sire = rng.choice(same_country)
                else:
                    sire = rng.choice(sires)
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
                # 国を越える配合: 種牡馬・繁殖牝馬・生産者の国が
                # 異なれば遠征費がかかるが、勝負師・直観派・理論派は
                # 新しい血の導入を好み、安定志向は慎重になる。
                sire_c = _country_fields(country_of_horse(sire))["country_id"]
                dam_c = _country_fields(country_of_horse(dam))["country_id"]
                cross = bool(sire_c and dam_c and sire_c != dam_c)
                travel = round(fee * 0.15) if cross else 0
                cross_bonus = {"gambler": 0.03, "intuition": 0.02,
                               "theory": 0.015, "stable": -0.02}.get(
                                   b.personality, 0.0) if cross else 0.0
                candidates.append({"sire_id": sire.horse_id,
                                   "dam_id": dam.horse_id,
                                   "evaluation": ev, "stud_fee": fee + travel,
                                   "travel_fee": travel, "cross_border": cross,
                                   "cross_border_bonus": cross_bonus,
                                   "conception_probability": prob})
            chosen = choose_mating(state, candidates, rng)
            if chosen:
                used_dam_ids.add(chosen["dam_id"])
                ev = chosen["evaluation"]
                sire, dam = by_id[chosen["sire_id"]], by_id[chosen["dam_id"]]
                s_trait, d_trait = trait_of(sire, rng), trait_of(dam, rng)
                s_fert = fertility_at_age(s_trait, _age(sire, year))
                d_fert = fertility_at_age(d_trait, _age(dam, year))
                # --- 種付けイベント ---
                state.money -= chosen["stud_fee"]
                state.expenses += chosen["stud_fee"]
                cross_note = ""
                if chosen.get("cross_border"):
                    cross_note = (f"【国越え配合】"
                                  f"{_country_fields(country_of_horse(sire))['country_label']}"
                                  f"の種牡馬×"
                                  f"{_country_fields(country_of_horse(dam))['country_label']}"
                                  f"の繁殖牝馬（遠征費{chosen.get('travel_fee', 0):,.0f}）")
                events.append((year, 3, 2,
                               f"{cross_note}{b.name}（{state.label}）が {sire.name}"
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
                    # 得意不得意の継承: 両親の平均を基本に、インブリード
                    # 対象馬の特性が濃いクロスほど強く上書きする
                    _inh = ev.get("inherited_traits") or {}
                    _parent_dists = [d for d in (
                        getattr(sire, "preferred_distance", None),
                        getattr(dam, "preferred_distance", None)) if d]
                    foal_distance = int(round(
                        (sum(_parent_dists) / len(_parent_dists)
                         if _parent_dists else 1800)
                        + rng.gauss(0, 120)) // 100 * 100)
                    if _inh.get("preferred_distance"):
                        foal_distance = int(round(
                            (foal_distance + _inh["preferred_distance"]) / 2
                            // 100) * 100)
                    foal_surface = (_inh.get("surface_preference")
                                    or rng.choice([
                                        getattr(sire, "surface_preference", None),
                                        getattr(dam, "surface_preference", None),
                                        "turf"]))
                    foal_temper = rng.choice(
                        ["normal", "aggressive", "fragile"])
                    if _inh.get("temper_risk", 0) > 0.2 and rng.random() < 0.5:
                        foal_temper = "fragile"
                    foal_health = rng.uniform(0.85, 0.98) \
                        - _inh.get("health_risk", 0) * 0.3
                    foal = Horse(
                        name=names.generate(rng), birth_year=year + 1,
                        sex=rng.choice(["male", "female"]), color=dam.color,
                        speed=foal_speed,
                        stamina=foal_stamina,
                        father_id=sire.horse_id, mother_id=dam.horse_id,
                        owner_id=(rng.choice([o for o in owners
                                              if o.country_id == b.country_id]
                                             or owners).owner_id
                                  if owners else None),
                        trainer_id=(rng.choice([t for t in trainers
                                                if t.country_id == b.country_id]
                                               or trainers).trainer_id
                                    if trainers else None),
                        breeder_id=b.breeder_id, status="young",
                        fatigue=0.0, health=max(0.5, foal_health),
                        mental=rng.uniform(0.45, 0.95),
                        temper=foal_temper,
                        running_style=(_inh.get("running_style")
                                       or rng.choice(
                                           ["escape", "front", "stalk",
                                            "close", "versatile"])),
                        preferred_distance=max(1000, min(3200, foal_distance)),
                        surface_preference=foal_surface,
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
                    foals_this_year += 1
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


# ---------------- world trends / power / auction ----------------

def _lineage_trends(db, year):
    """新しい系統の発生と衰退。系統活性を5年前と比較する。"""
    horses = _horses_eager(db)
    by_id = index_horses(horses)
    results = _result_rows(db, rank=1)
    now = lineage_activity(by_id, results, year)
    past_results = [r for r in results
                    if (r["year"] or year) <= year - 5]
    past = lineage_activity(by_id, past_results, year - 5)
    first_foal_year = {}
    for h in horses:
        if h.father_id:
            root = sire_line_root(by_id, h.horse_id)
            if h.birth_year:
                first_foal_year[root] = min(
                    first_foal_year.get(root, h.birth_year), h.birth_year)
    emerging, declining = [], []
    for root, a in now.items():
        founder = by_id.get(root)
        entry = {"root_id": root,
                 "name": founder.name if founder else str(root),
                 **(_country_fields(country_of_horse(founder))
                    if founder else {}),
                 "activity": a["activity"], "wins": a["wins"],
                 "foals": a["foals"],
                 "first_foal_year": first_foal_year.get(root)}
        if (first_foal_year.get(root, year) >= year - 4
                and a["foals"] >= 2):
            emerging.append(entry)
        before = past.get(root, {}).get("activity", 0.0)
        if before >= 0.8 and a["activity"] < before * 0.6:
            declining.append({**entry, "activity_5y_ago": before})
    emerging.sort(key=lambda d: -d["activity"])
    declining.sort(key=lambda d: d["activity"])
    return emerging[:5], declining[:5]


def world_trends(db, year=None):
    """世界観・勢力・国ごとのトレンド。

    もともとのシミュレーションで見ていた国の特性（スピード/
    スタミナ寄り）、馬主思想、世代統計、系統活性を、国ごとの
    勢力（その年の勝ち数・賞金・現役能力）とあわせて返す。"""
    if year is None:
        year = current_year(db)
        # 年末処理後は現在年が翌年に進んでいるため、結果のある
        # 最新年を「今年」として勢力を測る
        if not db.query(RaceResult).filter(RaceResult.year == year).first():
            latest = (db.query(RaceResult.year)
                      .order_by(RaceResult.year.desc()).first())
            if latest:
                year = latest[0]
    horses = _horses_eager(db)
    by_id = index_horses(horses)
    stats_year = _result_stats(db, year)
    activity = lineage_activity(by_id, _result_rows(db, rank=1), year)
    owners_by_country = defaultdict(list)
    for o in db.query(Owner).all():
        owners_by_country[o.country_id].append(o)
    trainers_by_country = defaultdict(list)
    for t in db.query(Trainer).all():
        trainers_by_country[t.country_id].append(t)
    breeders_by_country = defaultdict(list)
    for b in db.query(Breeder).all():
        breeders_by_country[b.country_id].append(b)
    countries = []
    for c in db.query(Country).order_by(Country.country_id).all():
        mine = [h for h in horses
                if _country_fields(country_of_horse(h))["country_id"]
                == c.country_id]
        active = [h for h in mine if h.status == "active"]
        retired = [h for h in mine if h.status == "retired"]
        wins = sum(stats_year.get(h.horse_id, {}).get("wins", 0)
                   for h in mine)
        prize = sum(stats_year.get(h.horse_id, {}).get("prize", 0.0)
                    for h in mine)
        graded = sum(stats_year.get(h.horse_id, {}).get("graded_wins", 0)
                     for h in mine)
        from app.core.people import is_active
        all_owners = owners_by_country.get(c.country_id, [])
        all_trainers = trainers_by_country.get(c.country_id, [])
        owners = [o for o in all_owners if is_active(o)]
        trainers = [t for t in all_trainers if is_active(t)]
        breeders = breeders_by_country.get(c.country_id, [])
        ideology = {}
        for o in owners:
            ideology[o.ideology] = ideology.get(o.ideology, 0) + 1
        skills = {}
        for t in trainers:
            skills[t.skill] = skills.get(t.skill, 0) + 1
        # その国で最も活性の高い系統
        roots = {}
        for h in active:
            root = sire_line_root(by_id, h.horse_id)
            roots[root] = roots.get(root, 0) + 1
        top_root = max(roots, key=lambda r: activity.get(r, {})
                       .get("activity", 0)) if roots else None
        founder = by_id.get(top_root) if top_root else None
        avg_speed = (sum(h.speed or 0 for h in active) / len(active)
                     if active else 0.0)
        avg_stamina = (sum(h.stamina or 0 for h in active) / len(active)
                       if active else 0.0)
        countries.append({
            **_country_fields(c),
            "trait_label": COUNTRY_TRAIT_LABELS.get(c.name),
            "active_horses": len(active), "retired_horses": len(retired),
            "avg_speed": round(avg_speed, 3),
            "avg_stamina": round(avg_stamina, 3),
            "wins_this_year": wins, "graded_wins_this_year": graded,
            "prize_this_year": prize,
            "owner_money": sum(o.money or 0 for o in owners),
            "ideology": ideology, "trainer_skills": skills,
            "owners_active": len(owners),
            "owners_retired": len(all_owners) - len(owners),
            "trainers_active": len(trainers),
            "trainers_retired": len(all_trainers) - len(trainers),
            "breeders_active": sum(1 for b in breeders
                                   if b.status == "active"),
            "breeders_bankrupt": sum(1 for b in breeders
                                     if b.status == "bankrupt"),
            "top_lineage": ({"root_id": top_root,
                             "name": founder.name if founder else None,
                             "activity": activity.get(top_root, {})
                             .get("activity", 0.0),
                             "active_horses": roots[top_root]}
                            if top_root else None),
            "power_score": round(wins * 10 + graded * 25
                                 + prize / 10000
                                 + len(active) * 0.5
                                 + (avg_speed + avg_stamina) * 10, 2),
        })
    total_power = sum(c["power_score"] for c in countries) or 1.0
    for c in countries:
        c["power_share"] = round(c["power_score"] / total_power, 4)
    countries.sort(key=lambda d: -d["power_score"])
    emerging, declining = _lineage_trends(db, year)
    stat = (db.query(GenerationStat)
            .order_by(GenerationStat.year.desc()).first())
    era_years = max(0, year - START_YEAR)
    if era_years < 5:
        era = "創設期（創設世代が走り、引退と繁殖が始まる年代）"
    elif era_years < 20:
        era = "系統形成期（父系が分かれ、国の色が出てくる年代）"
    elif era_years < 50:
        era = "覇権争いの時代（強い系統と国の勢力が入れ替わる年代）"
    else:
        era = "歴史の積み重なった世界（殿堂馬と衰退した系統が残る年代）"
    dominant = countries[0] if countries else None
    return {
        "year": year, "era": era, "years_since_start": era_years,
        "dominant_country": dominant["country_label"] if dominant else None,
        "countries": countries,
        "emerging_lineages": emerging,
        "declining_lineages": declining,
        "generation": ({"year": stat.year, "avg_speed": stat.avg_speed,
                        "avg_stamina": stat.avg_stamina}
                       if stat else None),
    }


def record_annual_trends(db, year):
    """年末トレンドを年表へ流す（同じ年は一度だけ）。"""
    marker = f"{year}年 年末トレンド"
    exists = (db.query(HistoricalEvent)
              .filter(HistoricalEvent.category == "trend",
                      HistoricalEvent.description.like(marker + "%"))
              .first())
    if exists:
        return []
    trends = world_trends(db, year)
    parts = [f"{c['country_label']} 勢力{c['power_share']:.0%}"
             f"（{c['wins_this_year']}勝・重賞{c['graded_wins_this_year']}勝）"
             for c in trends["countries"]]
    text = f"{marker}: {trends['era']}。最強勢力は" \
           f"{trends['dominant_country']}。" + " / ".join(parts)
    events = [text]
    for e in trends["emerging_lineages"][:3]:
        events.append(f"新しい系統「{e['name']}系」が台頭"
                      f"（{e.get('country_label') or ''}・活性{e['activity']:.2f}）")
    for d in trends["declining_lineages"][:3]:
        events.append(f"系統「{d['name']}系」が衰退"
                      f"（活性{d['activity_5y_ago']:.2f}→{d['activity']:.2f}）")
    for text in events:
        db.add(HistoricalEvent(year=year, month=12, week=4,
                               category="trend", description=text))
    db.flush()
    return events


def annual_auction(db, year, rng=None):
    """国ごとのセリ。別国の馬主が落札すれば馬が国を越える。

    出品は2〜5歳の現役・幼駒から国ごとに数頭。入札額は能力と
    馬主思想（trendは流行馬に強気、antiは割安狙い、spinは気分）
    と資金で決まり、落札額は売り手馬主へ渡る。所属国は馬主の
    国で決まるため、落札と同時に一覧・ランキングへ反映される。"""
    rng = rng or random.Random(f"auction:{year}")
    from app.core.people import active_owners, active_trainers
    owners = active_owners(db)
    trainers = active_trainers(db)
    if not owners:
        return []
    horses = [h for h in db.query(Horse).all()
              if h.status in ("active", "young")
              and 2 <= _age(h, year) <= 5 and h.owner_id]
    by_country = defaultdict(list)
    for h in horses:
        cid = _country_fields(country_of_horse(h))["country_id"]
        if cid:
            by_country[cid].append(h)
    events = []
    for cid, pool in sorted(by_country.items()):
        rng.shuffle(pool)
        for horse in pool[:3]:
            ability = ((horse.speed or 0.5) + (horse.stamina or 0.5)) / 2
            base_price = 30000 + ability * 220000
            bids = []
            for owner in owners:
                if owner.owner_id == horse.owner_id:
                    continue
                factor = {"trend": 1.25, "anti": 0.8,
                          "spin": rng.uniform(0.7, 1.5)}.get(
                              owner.ideology, 1.0)
                if owner.country_id == cid:
                    factor *= 1.2   # 地元馬主が競り落としやすい
                elif owner.ideology == "trend":
                    factor *= 1.1   # 他国の流行血統を欲しがる
                else:
                    factor *= 0.85  # 輸送・検疫の分だけ慎重
                bid = base_price * factor * rng.uniform(0.75, 1.2)
                if (owner.money or 0) >= bid:
                    bids.append((bid, owner))
            if not bids:
                continue
            price, buyer = max(bids, key=lambda x: x[0])
            # 売り手が納得する下限を下回れば不成立
            if price < base_price * 0.8:
                continue
            seller = horse.owner
            from_country = _country_fields(country_of_horse(horse))
            buyer.money -= price
            if seller:
                seller.money = (seller.money or 0) + price
            horse.owner_id = buyer.owner_id
            horse.owner = buyer
            local_trainers = [t for t in trainers
                              if t.country_id == buyer.country_id]
            if local_trainers:
                chosen_trainer = rng.choice(local_trainers)
                horse.trainer_id = chosen_trainer.trainer_id
                horse.trainer = chosen_trainer
            db.flush()
            to_country = _country_fields(country_of_horse(horse))
            cross = from_country["country_id"] != to_country["country_id"]
            text = (f"セリ: {horse.name} が {seller.name if seller else '?'}"
                    f"（{from_country['country_label']}）から {buyer.name}"
                    f"（{to_country['country_label']}）へ {price:,.0f} で落札"
                    + ("【国を越える移籍】" if cross else ""))
            events.append(text)
            db.add(HistoricalEvent(year=year, month=11, week=2,
                                   category="auction", description=text))
    db.flush()
    return events


# ---------------- hall of fame / race history ----------------

HALL_OF_FAME_CRITERIA = {
    "active": ("現役G1 5勝以上", 5),
    "sire": ("種牡馬として直子のG1勝20勝以上", 20),
    "broodmare": ("繁殖牝馬として直子のG1勝7勝以上", 7),
    "trainer": ("調教師として管理馬のG1勝利15勝以上", 15),
    "owner": ("馬主として所有馬のG1勝利15勝以上", 15),
}


def _g1_wins_by_horse(db):
    return _wins_by_grade(db, ("G1",))


def evaluate_hall_of_fame(db, year):
    """年度末に国ごとの表彰馬を評価する。

    基準: 現役時にG1 5勝以上 / 種牡馬として直子のG1勝20勝以上 /
    繁殖牝馬として直子のG1勝7勝以上。国は表彰時点の所属国
    （馬主の国）で記録する。国を越えて移籍した馬は、基準を
    満たした年度末に所属していた国の表彰馬になる。一度表彰
    された馬は同じ基準では重複表彰しない。"""
    horses = db.query(Horse).all()
    by_id = index_horses(horses)
    g1 = _g1_wins_by_horse(db)
    offspring_g1 = defaultdict(int)
    for h in horses:
        if g1.get(h.horse_id):
            if h.father_id:
                offspring_g1[("sire", h.father_id)] += g1[h.horse_id]
            if h.mother_id:
                offspring_g1[("broodmare", h.mother_id)] += g1[h.horse_id]
    existing = {(e.horse_id, e.category)
                for e in db.query(HallOfFameEntry).all()}
    events = []
    checks = []
    for h in horses:
        if g1.get(h.horse_id, 0) >= HALL_OF_FAME_CRITERIA["active"][1]:
            checks.append((h, "active", g1[h.horse_id]))
    for (category, pid), total in offspring_g1.items():
        if total >= HALL_OF_FAME_CRITERIA[category][1] and pid in by_id:
            checks.append((by_id[pid], category, total))
    for horse, category, total in checks:
        if (horse.horse_id, category) in existing:
            continue
        country = country_of_horse(horse)
        label, _threshold = HALL_OF_FAME_CRITERIA[category]
        db.add(HallOfFameEntry(
            horse_id=horse.horse_id,
            country_id=getattr(country, "country_id", None),
            category=category, achieved_year=year, g1_wins=total,
            criteria=label))
        existing.add((horse.horse_id, category))
        country_label = _country_fields(country)["country_label"]
        text = (f"表彰馬: {horse.name} が{country_label}の殿堂入り"
                f"（{label}・G1 {total}勝・{year}年）")
        events.append(text)
        db.add(HistoricalEvent(year=year, month=12, week=4,
                               category="hall_of_fame", description=text))

    # ---- 人物の表彰: 調教師・馬主のG1勝利15勝以上 ----
    # 集計はレース結果に記録された当時の馬主・調教師で行い、
    # 旧結果（スナップショット無し）は馬の現在の所属で代替する。
    # 国は表彰時点の所属国。一度表彰された人物は重複表彰しない。
    trainer_g1 = defaultdict(int)
    owner_g1 = defaultdict(int)
    g1_rows = (db.query(RaceResult.horse_id, RaceResult.trainer_id,
                        RaceResult.owner_id)
               .join(Race, Race.race_id == RaceResult.race_id)
               .filter(RaceResult.rank == 1, Race.grade == "G1").all())
    for horse_id, result_trainer_id, result_owner_id in g1_rows:
        horse = by_id.get(horse_id)
        tid = result_trainer_id or (horse.trainer_id if horse else None)
        oid = result_owner_id or (horse.owner_id if horse else None)
        if tid:
            trainer_g1[tid] += 1
        if oid:
            owner_g1[oid] += 1
    existing_people = {(e.category, e.trainer_id, e.owner_id)
                       for e in db.query(HallOfFameEntry).all()}
    countries = {c.country_id: c for c in db.query(Country).all()}
    people_checks = []
    for t in db.query(Trainer).all():
        total = trainer_g1.get(t.trainer_id, 0)
        if total >= HALL_OF_FAME_CRITERIA["trainer"][1]:
            people_checks.append(("trainer", t, total))
    for o in db.query(Owner).all():
        total = owner_g1.get(o.owner_id, 0)
        if total >= HALL_OF_FAME_CRITERIA["owner"][1]:
            people_checks.append(("owner", o, total))
    for category, person, total in people_checks:
        key = (category,
               person.trainer_id if category == "trainer" else None,
               person.owner_id if category == "owner" else None)
        if key in existing_people:
            continue
        label = HALL_OF_FAME_CRITERIA[category][0]
        country = countries.get(person.country_id)
        db.add(HallOfFameEntry(
            horse_id=None,
            trainer_id=key[1], owner_id=key[2],
            country_id=person.country_id,
            category=category, achieved_year=year, g1_wins=total,
            criteria=label))
        existing_people.add(key)
        country_label = _country_fields(country)["country_label"]
        role = "調教師" if category == "trainer" else "馬主"
        text = (f"表彰{role}: {person.name} が{country_label}の殿堂入り"
                f"（{label}・G1 {total}勝・{year}年）")
        events.append(text)
        db.add(HistoricalEvent(year=year, month=12, week=4,
                               category="hall_of_fame", description=text))
    db.flush()
    return events


def hall_of_fame(db, country_id=None, year=None, category=None):
    """国別・年別・基準別の表彰馬一覧（歴史として眺める）。"""
    countries = {c.country_id: c for c in db.query(Country).all()}
    horses = {h.horse_id: h for h in db.query(Horse).all()}
    trainers = {t.trainer_id: t for t in db.query(Trainer).all()}
    owners = {o.owner_id: o for o in db.query(Owner).all()}
    out = []
    for e in db.query(HallOfFameEntry).all():
        if country_id and e.country_id != country_id:
            continue
        if year and e.achieved_year != year:
            continue
        if category and e.category != category:
            continue
        horse = horses.get(e.horse_id) if e.horse_id else None
        person = None
        if getattr(e, "trainer_id", None):
            person = trainers.get(e.trainer_id)
        elif getattr(e, "owner_id", None):
            person = owners.get(e.owner_id)
        subject = horse or person
        out.append({
            # id は馬詳細への導線用。人物の表彰では None
            "id": e.horse_id, "entry_id": e.entry_id,
            "person_id": getattr(e, "trainer_id", None)
                         or getattr(e, "owner_id", None),
            "name": subject.name if subject else None,
            "status": getattr(subject, "status", None),
            "sex": horse.sex if horse else None,
            "birth_year": horse.birth_year if horse else None,
            "age": getattr(person, "age", None) if person else None,
            **_country_fields(countries.get(e.country_id)),
            "category": e.category,
            "category_label": {"active": "現役", "sire": "種牡馬",
                               "broodmare": "繁殖牝馬",
                               "trainer": "調教師",
                               "owner": "馬主"}.get(e.category),
            "achieved_year": e.achieved_year,
            "g1_wins": e.g1_wins, "criteria": e.criteria,
        })
    out.sort(key=lambda d: (d["achieved_year"] or 0, d["country"] or "",
                            d["category"] or ""))
    return out


def race_history(db, race_id):
    """レースごとの各年度勝ち馬一覧（年順、1〜3位付き）。"""
    race = db.query(Race).get(race_id)
    if race is None:
        return None
    countries = {c.country_id: c for c in db.query(Country).all()}
    result_rows = db.query(RaceResult).filter(
        RaceResult.race_id == race_id, RaceResult.rank <= 3).all()
    horses = {h.horse_id: h for h in _horses_by_ids(
        db, {r.horse_id for r in result_rows})}
    by_year = {}
    for r in result_rows:
        horse = horses.get(r.horse_id)
        by_year.setdefault(r.year, []).append({
            "rank": r.rank, "horse_id": r.horse_id,
            "horse_name": horse.name if horse else None,
            **(_country_fields(country_of_horse(horse)) if horse else {}),
            "prize": r.prize, "time": r.time,
            "month": r.month, "week": r.week})
    years = []
    for year in sorted(by_year):
        podium = sorted(by_year[year], key=lambda d: d["rank"])
        winner = podium[0] if podium else {}
        years.append({"year": year, "podium": podium,
                      "horse_id": winner.get("horse_id"),
                      "horse_name": winner.get("horse_name"),
                      "country_label": winner.get("country_label")})
    return {
        "race_id": race.race_id, "race_name": race.name,
        "grade": race.grade, "distance": race.distance,
        "surface": race.surface, "prize": race.prize,
        **_country_fields(countries.get(race.country_id)),
        "years": years,
    }
