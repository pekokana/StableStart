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
def horses(q: str = "", sex: str = None, status: str = None):
    return _run(service.list_horses, q, sex, status)


@router.get("/rankings/active-horses")
def active_horses(year: int = None):
    return _run(service.active_horse_ranking, year)


@router.get("/trainers")
def trainers(q: str = ""):
    return _run(service.list_trainers, q)


@router.get("/owners")
def owners(q: str = ""):
    return _run(service.list_owners, q)


@router.get("/rankings/sires")
def sires(year: int = None):
    """種牡馬ランキング。year指定でその年の成績。"""
    return _run(service.sire_ranking, year)


@router.get("/rankings/broodmares")
def broodmares(year: int = None):
    return _run(service.broodmare_ranking, year)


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
def breeders():
    return _run(service.breeder_ranking)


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
