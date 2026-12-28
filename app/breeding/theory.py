"""Bloodstock theory: nicks (父系×母父系の相性, learned from past
offspring results), lineage activity (系統活性, momentum over time),
and a combined mating evaluation used by the UI and by breeders.
"""
import math
from .pedigree import _get, _hid, inbreeding_coefficient, sire_line_root


def _wins_by_horse(results):
    wins, starts, prize = {}, {}, {}
    for r in results:
        hid = _get(r, "horse_id")
        starts[hid] = starts.get(hid, 0) + 1
        if _get(r, "rank") == 1:
            wins[hid] = wins.get(hid, 0) + 1
        prize[hid] = prize.get(hid, 0) + (_get(r, "prize") or 0)
    return wins, starts, prize


def nick_table(by_id, results, prior_strength=4.0):
    """Learn nick scores: key = (sire_line_root, broodmare_sire_line_root).

    Score is a Bayesian-smoothed win rate of offspring from that cross
    relative to the overall win rate, so a cross with few foals does not
    swing wildly. >1.0 = better than average (good nick)."""
    wins, starts, _ = _wins_by_horse(results)
    total_starts = sum(starts.values()) or 1
    base_rate = sum(wins.values()) / total_starts
    agg = {}
    for h in by_id.values():
        fid, mid = _get(h, "father_id"), _get(h, "mother_id")
        if not fid or not mid or mid not in by_id:
            continue
        bms = _get(by_id[mid], "father_id")
        if not bms:
            continue
        key = (sire_line_root(by_id, fid), sire_line_root(by_id, bms))
        a = agg.setdefault(key, {"foals": 0, "starts": 0, "wins": 0})
        a["foals"] += 1
        a["starts"] += starts.get(_hid(h), 0)
        a["wins"] += wins.get(_hid(h), 0)
    table = {}
    for key, a in agg.items():
        smoothed = (a["wins"] + prior_strength * base_rate) / (a["starts"] + prior_strength)
        table[key] = {**a, "score": round(smoothed / base_rate, 4) if base_rate else 1.0}
    return table


def nick_score(table, by_id, sire_id, dam_id):
    dam = by_id.get(dam_id)
    if dam is None or not _get(dam, "father_id"):
        return {"score": 1.0, "foals": 0, "known": False}
    key = (sire_line_root(by_id, sire_id),
           sire_line_root(by_id, _get(dam, "father_id")))
    entry = table.get(key)
    if entry is None:
        return {"score": 1.0, "foals": 0, "known": False}
    return {**entry, "known": True}


def lineage_activity(by_id, results, current_year, half_life_years=5.0):
    """系統活性: per sire-line momentum. Recent wins count more
    (exponential decay). Returns {root_id: {activity, wins, foals}}
    with activity normalised so the average active line is ~1.0."""
    wins = {}
    for r in results:
        if _get(r, "rank") != 1:
            continue
        hid = _get(r, "horse_id")
        if hid not in by_id:
            continue
        root = sire_line_root(by_id, hid)
        age = max(0, (current_year or 0) - (_get(r, "year") or current_year or 0))
        w = wins.setdefault(root, {"weighted": 0.0, "wins": 0})
        w["weighted"] += 0.5 ** (age / half_life_years)
        w["wins"] += 1
    foals = {}
    for h in by_id.values():
        if _get(h, "father_id"):
            root = sire_line_root(by_id, _hid(h))
            foals[root] = foals.get(root, 0) + 1
    avg = (sum(w["weighted"] for w in wins.values()) / len(wins)) if wins else 1.0
    out = {}
    for root in set(wins) | set(foals):
        w = wins.get(root, {"weighted": 0.0, "wins": 0})
        out[root] = {
            "activity": round(w["weighted"] / avg, 4) if avg else 1.0,
            "wins": w["wins"], "foals": foals.get(root, 0),
        }
    return out


def evaluate_mating(by_id, results, sire_id, dam_id, current_year=None):
    """Combined mating evaluation (配合評価).

    Components: base ability of parents, inbreeding (moderate cross can
    concentrate good genes; too close is a health/fertility risk),
    nick score, and sire-line activity. Returns a 0-100 score with a
    breakdown the UI can show."""
    sire, dam = by_id.get(sire_id), by_id.get(dam_id)
    if sire is None or dam is None:
        return None
    base = ((_get(sire, "speed") or 0.5) + (_get(sire, "stamina") or 0.5)
            + (_get(dam, "speed") or 0.5) + (_get(dam, "stamina") or 0.5)) / 4
    f, crosses = inbreeding_coefficient(by_id, sire_id, dam_id)
    # inbreeding effect: peak around F=3-6%, risk grows quadratically
    inbreed_bonus = 0.04 * math.exp(-((f - 0.045) ** 2) / (2 * 0.03 ** 2)) if f > 0 else 0.0
    inbreed_risk = max(0.0, f - 0.125) * 0.8
    table = nick_table(by_id, results)
    nick = nick_score(table, by_id, sire_id, dam_id)
    nick_bonus = (nick["score"] - 1.0) * 0.05
    activity = lineage_activity(by_id, results, current_year)
    root = sire_line_root(by_id, sire_id)
    act = activity.get(root, {"activity": 1.0})["activity"]
    activity_bonus = (min(act, 2.0) - 1.0) * 0.03
    expected = base + inbreed_bonus - inbreed_risk + nick_bonus + activity_bonus
    return {
        "sire_id": sire_id, "dam_id": dam_id,
        "score": round(max(0.0, min(100.0, expected * 100)), 1),
        "expected_ability": round(expected, 4),
        "base_ability": round(base, 4),
        "inbreeding_coefficient": f,
        "inbreeding_percent": round(f * 100, 2),
        "crosses": crosses,
        "inbreeding_bonus": round(inbreed_bonus, 4),
        "inbreeding_risk": round(inbreed_risk, 4),
        "nick": nick, "nick_bonus": round(nick_bonus, 4),
        "sire_line_root_id": root,
        "lineage_activity": act,
        "activity_bonus": round(activity_bonus, 4),
        "warning": ("近親が濃すぎます（F>12.5%）: 健康・繁殖リスク"
                    if f > 0.125 else None),
    }
