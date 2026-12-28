"""Bloodstock theory: nicks (父系×母父系の相性, learned from past
offspring results), lineage activity (系統活性, momentum over time),
and a combined mating evaluation used by the UI and by breeders.
"""
import math
from .pedigree import _get, _hid, inbreeding_coefficient, sire_line_root


def _wins_by_horse(results, current_year=None, half_life_years=8.0):
    """勝ち数・出走数。current_year 指定時は経年で重みが減衰し、
    ニックスの相性が世代交代とともに変わっていく。"""
    wins, starts, prize = {}, {}, {}
    for r in results:
        hid = _get(r, "horse_id")
        weight = 1.0
        if current_year is not None:
            age = max(0, current_year - (_get(r, "year") or current_year))
            weight = 0.5 ** (age / half_life_years)
        starts[hid] = starts.get(hid, 0) + weight
        if _get(r, "rank") == 1:
            wins[hid] = wins.get(hid, 0) + weight
        prize[hid] = prize.get(hid, 0) + (_get(r, "prize") or 0)
    return wins, starts, prize


def nick_table(by_id, results, prior_strength=4.0, current_year=None):
    """Learn nick scores: key = (sire_line_root, broodmare_sire_line_root).

    Score is a Bayesian-smoothed win rate of offspring from that cross
    relative to the overall win rate, so a cross with few foals does not
    swing wildly. >1.0 = better than average (good nick)."""
    wins, starts, _ = _wins_by_horse(results, current_year)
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
    # 母父の影響: 母の父の能力も少し（20%）混ぜる
    bms = by_id.get(_get(dam, "father_id")) if _get(dam, "father_id") else None
    bms_ability = None
    if bms is not None:
        bms_ability = ((_get(bms, "speed") or 0.5)
                       + (_get(bms, "stamina") or 0.5)) / 2
        base = base * 0.8 + bms_ability * 0.2
    f, crosses = inbreeding_coefficient(by_id, sire_id, dam_id)
    # inbreeding effect: peak around F=3-6%, risk grows quadratically
    inbreed_bonus = 0.04 * math.exp(-((f - 0.045) ** 2) / (2 * 0.03 ** 2)) if f > 0 else 0.0
    inbreed_risk = max(0.0, f - 0.125) * 0.8
    # インブリードされる対象馬（共通祖先）のステータス依存の継承。
    # 濃いクロスほど、その馬の長所（能力・得意距離・馬場・脚質）も
    # 短所（健康の弱さ・気性）も強く子孫に出る。
    ancestor_effects = []
    inherited = {"preferred_distance": None, "surface_preference": None,
                 "running_style": None, "temper_risk": 0.0,
                 "health_risk": 0.0, "ability_bonus": 0.0}
    _dist_w = _dist_sum = 0.0
    _surface_votes = {}
    _style_votes = {}
    for cross in crosses:
        ancestor = by_id.get(cross.get("ancestor_id"))
        if ancestor is None:
            continue
        # クロスの濃さ（近いほど強い）
        strength = 0.5 ** ((cross.get("sire_side", 5) - 1)
                           + (cross.get("dam_side", 5) - 1))
        quality = ((_get(ancestor, "speed") or 0.5)
                   + (_get(ancestor, "stamina") or 0.5)) / 2
        health = _get(ancestor, "health")
        temper = _get(ancestor, "temper")
        effect = {
            "ancestor_id": cross.get("ancestor_id"),
            "name": _get(ancestor, "name"),
            "notation": cross.get("notation"),
            "strength": round(strength, 4),
            "ability": round(quality, 3),
            "preferred_distance": _get(ancestor, "preferred_distance"),
            "surface_preference": _get(ancestor, "surface_preference"),
            "running_style": _get(ancestor, "running_style"),
            "temper": temper, "health": health,
        }
        ancestor_effects.append(effect)
        inherited["ability_bonus"] += strength * (quality - 0.5) * 0.12
        if health is not None and health < 0.6:
            inherited["health_risk"] += strength * (0.6 - health)
        if temper in ("fragile", "aggressive"):
            inherited["temper_risk"] += strength * 0.5
        dist = _get(ancestor, "preferred_distance")
        if dist:
            _dist_w += strength
            _dist_sum += strength * dist
        for key, votes in (("surface_preference", _surface_votes),
                           ("running_style", _style_votes)):
            value = _get(ancestor, key)
            if value:
                votes[value] = votes.get(value, 0.0) + strength
    if _dist_w:
        inherited["preferred_distance"] = int(
            round(_dist_sum / _dist_w / 100) * 100)
    if _surface_votes:
        inherited["surface_preference"] = max(
            _surface_votes, key=_surface_votes.get)
    if _style_votes:
        inherited["running_style"] = max(_style_votes, key=_style_votes.get)
    inherited["ability_bonus"] = round(inherited["ability_bonus"], 4)
    inherited["health_risk"] = round(inherited["health_risk"], 4)
    inherited["temper_risk"] = round(inherited["temper_risk"], 4)
    inbreed_bonus += inherited["ability_bonus"]
    inbreed_risk += inherited["health_risk"] * 0.1
    table = nick_table(by_id, results, current_year=current_year)
    nick = nick_score(table, by_id, sire_id, dam_id)
    # ニックスの経年変化: 8年前時点の相性と比較し、勢いの向きを出す
    nick_trend = 0.0
    if current_year is not None:
        past = nick_score(
            nick_table(by_id, [r for r in results
                               if (_get(r, "year") or current_year)
                               <= current_year - 8],
                       current_year=current_year - 8),
            by_id, sire_id, dam_id)
        nick_trend = round(nick["score"] - past["score"], 4)
    nick = {**nick, "trend_8y": nick_trend}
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
        "broodmare_sire_id": _hid(bms) if bms else None,
        "broodmare_sire_ability": (round(bms_ability, 4)
                                   if bms_ability else None),
        "inbreeding_coefficient": f,
        "inbreeding_percent": round(f * 100, 2),
        "crosses": crosses,
        "inbreeding_bonus": round(inbreed_bonus, 4),
        "inbreeding_ancestors": ancestor_effects,
        "inherited_traits": inherited,
        "inbreeding_risk": round(inbreed_risk, 4),
        "nick": nick, "nick_bonus": round(nick_bonus, 4),
        "sire_line_root_id": root,
        "lineage_activity": act,
        "activity_bonus": round(activity_bonus, 4),
        "warning": ("近親が濃すぎます（F>12.5%）: 健康・繁殖リスク"
                    if f > 0.125 else None),
    }
