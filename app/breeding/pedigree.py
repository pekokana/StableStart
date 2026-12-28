"""Unlimited pedigree traversal + inbreeding coefficient.

Horses are plain mappings/objects with id, father_id, mother_id.
Traversal is iterative (no recursion limit), cycle-safe (a horse already
on the current path is reported as a cycle instead of looping), and
supports lazy expansion: callers request a depth window and expand
further on demand, so arbitrarily deep pedigrees stay cheap.
"""
from collections import deque


def _get(h, key):
    return h.get(key) if isinstance(h, dict) else getattr(h, key, None)


def index_horses(horses):
    return {_get(h, "horse_id") if _get(h, "horse_id") is not None else _get(h, "id"): h
            for h in horses}


def _hid(h):
    v = _get(h, "horse_id")
    return v if v is not None else _get(h, "id")


def ancestor_tree(by_id, horse_id, max_depth=5):
    """Nested ancestor tree up to max_depth generations (None = unlimited,
    still cycle-safe). Nodes carry `has_more` when parents exist beyond
    the window, so the UI can lazily expand."""
    def node(hid, depth, path):
        h = by_id.get(hid)
        if h is None:
            return None
        fid0, mid0 = _get(h, "father_id"), _get(h, "mother_id")
        out = {"id": hid, "name": _get(h, "name"), "sex": _get(h, "sex"),
               "birth_year": _get(h, "birth_year"), "depth": depth,
               "father": None, "mother": None, "has_more": False,
               "cycle": False,
               # 創設世代: 父母がおらず血統はここで止まる
               "founding": not fid0 and not mid0}
        if hid in path:
            out["cycle"] = True
            return out
        fid, mid = _get(h, "father_id"), _get(h, "mother_id")
        if max_depth is not None and depth >= max_depth:
            out["has_more"] = bool(fid or mid)
            return out
        path = path | {hid}
        if fid:
            out["father"] = node(fid, depth + 1, path)
        if mid:
            out["mother"] = node(mid, depth + 1, path)
        return out
    return node(horse_id, 0, frozenset())


def ancestors_flat(by_id, horse_id, max_depth=None):
    """All ancestors as {id: min_generation}, BFS, cycle-safe."""
    seen, queue = {}, deque([(horse_id, 0)])
    visited = {horse_id}
    while queue:
        hid, gen = queue.popleft()
        h = by_id.get(hid)
        if h is None:
            continue
        for pid in (_get(h, "father_id"), _get(h, "mother_id")):
            if not pid or pid in visited:
                continue
            if max_depth is not None and gen + 1 > max_depth:
                continue
            visited.add(pid)
            seen[pid] = gen + 1
            queue.append((pid, gen + 1))
    return seen


def descendants(by_id, horse_id, max_depth=None, offset=0, limit=100):
    """Descendants (children, grandchildren, ...) BFS with paging.
    Returns (page, total). Cycle-safe."""
    children = {}
    for h in by_id.values():
        for pid in (_get(h, "father_id"), _get(h, "mother_id")):
            if pid:
                children.setdefault(pid, []).append(_hid(h))
    out, queue, visited = [], deque([(horse_id, 0)]), {horse_id}
    while queue:
        hid, gen = queue.popleft()
        for cid in children.get(hid, []):
            if cid in visited:
                continue
            if max_depth is not None and gen + 1 > max_depth:
                continue
            visited.add(cid)
            c = by_id.get(cid)
            out.append({"id": cid, "name": _get(c, "name") if c else None,
                        "sex": _get(c, "sex") if c else None,
                        "birth_year": _get(c, "birth_year") if c else None,
                        "generation": gen + 1})
            queue.append((cid, gen + 1))
    return out[offset:offset + limit], len(out)


def _ancestor_paths(by_id, horse_id, max_depth=12):
    """{ancestor_id: [path_lengths]} counting every route (for Wright)."""
    paths = {}
    stack = [(horse_id, 0, frozenset())]
    while stack:
        hid, gen, path = stack.pop()
        h = by_id.get(hid)
        if h is None or gen > max_depth:
            continue
        for pid in (_get(h, "father_id"), _get(h, "mother_id")):
            if not pid or pid in path:
                continue
            paths.setdefault(pid, []).append(gen + 1)
            stack.append((pid, gen + 1, path | {hid}))
    return paths


def inbreeding_coefficient(by_id, sire_id, dam_id, max_depth=12):
    """Wright's coefficient F for a hypothetical foal of sire x dam.

    F = sum over common ancestors A of (1/2)^(n1+n2+1) * (1 + F_A),
    where n1/n2 are generations from sire/dam to A. F_A is approximated
    recursively for A's own parents (depth-limited, cycle-safe).
    Returns (F, crosses) where crosses lists common ancestors with the
    closest generation pair, e.g. "3x4" style notation data.
    """
    if not sire_id or not dam_id:
        return 0.0, []
    if sire_id == dam_id:
        return 0.5, [{"ancestor_id": sire_id, "notation": "self"}]
    sire_paths = _ancestor_paths(by_id, sire_id, max_depth)
    dam_paths = _ancestor_paths(by_id, dam_id, max_depth)
    # the parents themselves count as generation 0 ancestors of the foal
    sire_paths.setdefault(sire_id, []).append(0)
    dam_paths.setdefault(dam_id, []).append(0)
    common = set(sire_paths) & set(dam_paths)
    memo = {}

    def own_f(aid, depth):
        if aid in memo:
            return memo[aid]
        h = by_id.get(aid)
        if h is None or depth <= 0:
            return 0.0
        memo[aid] = 0.0  # cycle guard
        f, _ = inbreeding_coefficient(by_id, _get(h, "father_id"),
                                      _get(h, "mother_id"), max_depth=depth - 1)
        memo[aid] = f
        return f

    total, crosses = 0.0, []
    for aid in common:
        fa = own_f(aid, 4)
        for n1 in sire_paths[aid]:
            for n2 in dam_paths[aid]:
                total += (0.5 ** (n1 + n2 + 1)) * (1 + fa)
        crosses.append({
            "ancestor_id": aid,
            "name": _get(by_id[aid], "name") if aid in by_id else None,
            "sire_side": min(sire_paths[aid]) + 1,
            "dam_side": min(dam_paths[aid]) + 1,
            "notation": f"{min(sire_paths[aid]) + 1}x{min(dam_paths[aid]) + 1}",
        })
    crosses.sort(key=lambda c: c["sire_side"] + c["dam_side"])
    return round(min(total, 1.0), 6), crosses


def sire_line_root(by_id, horse_id, max_steps=10000):
    """Follow father_id to the foundation sire (系統の始祖). Cycle-safe."""
    seen, cur = set(), horse_id
    for _ in range(max_steps):
        h = by_id.get(cur)
        if h is None or cur in seen:
            return cur
        seen.add(cur)
        fid = _get(h, "father_id")
        if not fid or fid not in by_id:
            return cur
        cur = fid
    return cur
