"""Observation / pedigree / breeder API (additive router)."""
from fastapi import APIRouter, HTTPException
from app.db.connection import SessionLocal
from app.breeding import service

router = APIRouter(prefix="/observe/data", tags=["observe"])


def _run(fn, *args, **kwargs):
    db = SessionLocal()
    try:
        result = fn(db, *args, **kwargs)
        db.commit()
        return result
    finally:
        db.close()


@router.get("/horses")
def horses(q: str = "", sex: str = None, status: str = None,
           country_id: int = None):
    return _run(service.list_horses, q, sex, status, 500, country_id)


@router.get("/rankings/active-horses")
def active_horses(year: int = None, country_id: int = None):
    return _run(service.active_horse_ranking, year, 50, country_id)


@router.get("/trainers")
def trainers(q: str = "", country_id: int = None,
             include_retired: bool = False):
    return _run(service.list_trainers, q, country_id, include_retired)


@router.get("/owners")
def owners(q: str = "", country_id: int = None,
           include_retired: bool = False):
    return _run(service.list_owners, q, country_id, include_retired)


@router.get("/rankings/sires")
def sires(year: int = None, country_id: int = None,
          include_dead: bool = False):
    """種牡馬ランキング。year指定でその年の成績。
    基本は生存馬のみ。include_deadで死亡馬（殿堂）も含める。"""
    return _run(service.sire_ranking, year, 50, country_id, include_dead)


@router.get("/rankings/broodmares")
def broodmares(year: int = None, country_id: int = None,
               include_dead: bool = False):
    return _run(service.broodmare_ranking, year, 50, country_id,
                include_dead)


@router.get("/races")
def races():
    """レース一覧（名称・グレード・距離・開催時期・賞金）。"""
    return _run(service.list_races)


@router.get("/races/winners")
def race_winners(year: int = None):
    """年ごとの勝ち馬一覧。year未指定なら結果のある最新年。"""
    return _run(service.race_winners, year)


@router.get("/horse/{horse_id}")
def horse_detail(horse_id: int):
    """馬の詳細（ステータス・戦績・繁殖成績・物語）。"""
    detail = _run(service.horse_detail, horse_id)
    if detail is None:
        raise HTTPException(404, "horse not found")
    return detail


@router.get("/horse/{horse_id}/foals")
def foals(horse_id: int):
    return _run(service.foals_of, horse_id)


@router.get("/lineages")
def lineages():
    return _run(service.lineage_overview)


@router.get("/breeders")
def breeders(country_id: int = None):
    return _run(service.breeder_ranking, country_id)


@router.get("/world-trends")
def world_trends(year: int = None):
    """世界観・勢力・国ごとのトレンド、新しい系統と衰退。"""
    return _run(service.world_trends, year)


@router.get("/horse/{horse_id}/pedigree")
def pedigree(horse_id: int, depth: int = 5):
    """血統ツリー。depthは上限なし（遅延展開用に既定5世代）。"""
    tree = _run(service.pedigree_view, horse_id, depth)
    if tree is None:
        raise HTTPException(404, "horse not found")
    return tree


@router.get("/horse/{horse_id}/descendants")
def descendants(horse_id: int, offset: int = 0, limit: int = 100):
    return _run(service.descendants_view, horse_id, offset, limit)


@router.get("/mating/evaluate")
def mating_evaluate(sire_id: int, dam_id: int):
    ev = _run(service.mating_evaluation, sire_id, dam_id)
    if ev is None:
        raise HTTPException(404, "sire or dam not found")
    return ev


@router.get("/hall-of-fame")
def hall_of_fame(country_id: int = None, year: int = None,
                 category: str = None):
    """国ごとの表彰馬（殿堂）。国別・年別・基準別に絞れる。"""
    return _run(service.hall_of_fame, country_id, year, category)


@router.get("/races/{race_id}/winners")
def race_history(race_id: int):
    """レースごとの各年度勝ち馬一覧（年順、1〜3位付き）。"""
    result = _run(service.race_history, race_id)
    if result is None:
        raise HTTPException(404, "race not found")
    return result


@router.get("/lineages/established")
def lineages_established():
    return _run(service.lineage_establishment)


@router.get("/female-families")
def female_families():
    return _run(service.female_family_overview)


@router.get("/inbreeding-patterns")
def inbreeding_patterns(include_inactive: bool = False):
    return _run(service.inbreeding_patterns, include_inactive)


@router.get("/nick-patterns")
def nick_patterns(include_inactive: bool = False):
    return _run(service.nick_patterns, include_inactive)
