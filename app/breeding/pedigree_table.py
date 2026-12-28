"""ダビスタ／ウイニングポスト風の血統表データを作る。

表示は「マス（セル）」の格子で、左に本馬、その右に父母、祖父母…
と世代が進み、父系が上半分・母系が下半分に広がる。各マスの中身は
表示項目（フィールド）のリストで、項目定義はデータ駆動になっている。

拡張方法:
    新しい表示項目を足すときは ``register_cell_field`` で
    key / kind / label / extractor を登録するだけでよい。
    kind は "title"（馬名）/ "text"（文字）/ "badge"（バッジ）/
    "icon"（SVG等のアイコン）で、観賞画面は kind ごとに描画する。
    extractor は cell context（horse, lineage, cross 等）を受け取り、
    表示する値（文字列、または {"value":..., "icon_svg":...}）か
    None（表示しない）を返す。
"""
from .pedigree import sire_line_root

MAX_TABLE_GENERATIONS = 6
GENERATION_LABELS = ["本馬", "父母", "祖父母", "曾祖父母", "四代前",
                     "五代前", "六代前"]


def _get(h, key):
    if h is None:
        return None
    return h.get(key) if isinstance(h, dict) else getattr(h, key, None)


# ---------------- 表示項目の定義（データ駆動） ----------------

def _field_name(ctx):
    return ctx["name"]


def _field_lineage(ctx):
    return ctx.get("lineage")


def _field_sex_birth(ctx):
    parts = []
    if ctx.get("sex_label"):
        parts.append(ctx["sex_label"])
    if ctx.get("birth_year"):
        parts.append(f"{ctx['birth_year']}年生")
    return "・".join(parts) or None


def _field_coat(ctx):
    coat = ctx.get("coat") or {}
    if not coat.get("coat_label"):
        return None
    return {"value": coat["coat_label"], "icon_svg": coat.get("coat_svg")}


def _field_status(ctx):
    return ctx.get("status_label")


def _field_origin(ctx):
    return ctx.get("origin_world_name")


def _field_founding(ctx):
    return "創設世代" if ctx.get("founding") else None


def _field_imported(ctx):
    return "持ち込み血統" if ctx.get("imported") else None


def _field_cross(ctx):
    return f"クロス {ctx['cross']}" if ctx.get("cross") else None


def _field_cycle(ctx):
    return "循環" if ctx.get("cycle") else None



def _field_aptitude(ctx):
    horse = ctx.get("horse")
    if not horse:
        return None
    dist = getattr(horse, "preferred_distance", None)
    surface = getattr(horse, "surface_preference", None)
    if not dist and not surface:
        return None
    parts = []
    if dist:
        parts.append(f"得意{dist}m")
    if surface:
        parts.append({"turf": "芝", "dirt": "ダート",
                      "both": "芝ダート"}.get(surface, surface))
    return "・".join(parts)

CELL_FIELDS = [
    {"key": "name", "kind": "title", "label": "馬名",
     "extractor": _field_name},
    {"key": "lineage", "kind": "badge", "label": "系統",
     "extractor": _field_lineage},
    {"key": "coat", "kind": "icon", "label": "毛色",
     "extractor": _field_coat},
    {"key": "aptitude", "kind": "text", "label": "得意",
     "extractor": _field_aptitude},
    {"key": "sex_birth", "kind": "text", "label": "性別・生年",
     "extractor": _field_sex_birth},
    {"key": "status", "kind": "text", "label": "状態",
     "extractor": _field_status},
    {"key": "origin", "kind": "badge", "label": "出身世界",
     "extractor": _field_origin},
    {"key": "founding", "kind": "badge", "label": "創設世代",
     "extractor": _field_founding},
    {"key": "imported", "kind": "badge", "label": "持ち込み",
     "extractor": _field_imported},
    {"key": "cross", "kind": "badge", "label": "インブリード",
     "extractor": _field_cross},
    {"key": "cycle", "kind": "badge", "label": "循環",
     "extractor": _field_cycle},
]



def register_cell_field(key, kind, label, extractor):
    """血統表マスの表示項目を追加する（後からの機能拡張用）。

    kind: "title" / "text" / "badge" / "icon"。
    extractor(ctx) が None を返した項目はそのマスに表示されない。
    """
    field = {"key": key, "kind": kind, "label": label,
             "extractor": extractor}
    CELL_FIELDS.append(field)
    return field


def unregister_cell_field(key):
    CELL_FIELDS[:] = [f for f in CELL_FIELDS if f["key"] != key]


STATUS_LABELS = {"active": "現役", "retired": "引退", "breeding": "繁殖",
                 "dead": "死亡", "foal": "幼駒"}


def _cell_items(ctx):
    items = []
    for field in CELL_FIELDS:
        value = field["extractor"](ctx)
        if value is None or value == "":
            continue
        item = {"key": field["key"], "kind": field["kind"],
                "label": field["label"]}
        if isinstance(value, dict):
            item.update(value)
        else:
            item["value"] = value
        items.append(item)
    return items


def _imported_node(imported, path):
    """持ち込み血統ツリー {father:{...}, mother:{...}} を path で辿る。"""
    node = imported
    for step in path:
        if not isinstance(node, dict):
            return None
        node = node.get("father" if step == 0 else "mother")
    return node if isinstance(node, dict) and node.get("name") else None


def build_pedigree_table(by_id, horse_id, generations=5, imported=None,
                         coat_view=None):
    """格子状の血統表データを返す。対象馬がいなければ None。

    generations は祖先の世代数（既定5、最大6＝64行）。
    それより深く遡るときは、最深世代のマスからその馬を起点に
    表を作り直す（無制限遡上との接続）。
    """
    subject = by_id.get(horse_id)
    if subject is None:
        return None
    generations = max(1, min(int(generations or 5),
                             MAX_TABLE_GENERATIONS))
    rows = 2 ** generations

    # 各位置（世代, 位置番号）の馬を path（0=父,1=母の列）で引く
    positions = {}
    for gen in range(generations + 1):
        for index in range(2 ** gen):
            path = tuple((index >> (gen - 1 - i)) & 1
                         for i in range(gen))
            horse, imported_node, cycle = subject, None, False
            seen = {horse_id}
            for step in path:
                if horse is None:
                    break
                pid = _get(horse, "father_id" if step == 0
                           else "mother_id")
                horse = by_id.get(pid) if pid else None
                if horse is not None:
                    hid = _get(horse, "horse_id") or _get(horse, "id")
                    if hid in seen:
                        cycle = True
                    seen.add(hid)
            if horse is None and imported and gen > 0:
                imported_node = _imported_node(imported, path)
            positions[(gen, index)] = (horse, imported_node, cycle, path)

    # クロス検出: 同じ馬（または持ち込み同名）が複数マスに出る場合
    occurrences = {}
    for (gen, index), (horse, node, _c, path) in positions.items():
        if gen == 0:
            continue
        if horse is not None:
            key = ("id", _get(horse, "horse_id") or _get(horse, "id"))
        elif node is not None:
            key = ("name", node.get("name"))
        else:
            continue
        occurrences.setdefault(key, []).append((gen, path[0]))

    def cross_notation(key):
        occ = occurrences.get(key, [])
        if len(occ) < 2:
            return None
        sire = [g for g, side in occ if side == 0]
        dam = [g for g, side in occ if side == 1]
        if sire and dam:
            return f"{min(sire)}x{min(dam)}"
        return f"{len(occ)}回出現"

    cells = []
    for (gen, index), (horse, node, cycle, path) in sorted(
            positions.items()):
        rowspan = 2 ** (generations - gen)
        row = index * rowspan
        side = None if gen == 0 else ("sire" if path[0] == 0 else "dam")
        if horse is not None:
            hid = _get(horse, "horse_id") or _get(horse, "id")
            root = sire_line_root(by_id, hid)
            founder = by_id.get(root)
            lineage = None
            if founder is not None:
                lineage = (f"{_get(founder, 'name')}系"
                           if root != hid else "創設系統")
            founding = (not _get(horse, "father_id")
                        and not _get(horse, "mother_id")
                        and not _get(horse, "origin_world_name"))
            ctx = {
                "name": _get(horse, "name"),
                "lineage": lineage,
                "sex_label": {"male": "牡", "female": "牝"}.get(
                    _get(horse, "sex")),
                "birth_year": _get(horse, "birth_year"),
                "coat": coat_view(_get(horse, "color"))
                        if coat_view else None,
                "status_label": STATUS_LABELS.get(
                    _get(horse, "status"), _get(horse, "status")),
                "origin_world_name": _get(horse, "origin_world_name"),
                "founding": founding,
                "imported": False,
                "cross": cross_notation(("id", hid)),
                "cycle": cycle,
                "horse": horse,
            }
            has_more = bool(_get(horse, "father_id")
                            or _get(horse, "mother_id")
                            or (gen == 0 and imported))
            cell = {"id": hid, "unknown": False}
        elif node is not None:
            ctx = {
                "name": node.get("name"),
                "lineage": None,
                "sex_label": {"male": "牡", "female": "牝"}.get(
                    node.get("sex")),
                "birth_year": node.get("birth_year"),
                "coat": None, "status_label": None,
                "origin_world_name": None, "founding": False,
                "imported": True,
                "cross": cross_notation(("name", node.get("name"))),
                "cycle": False, "horse": None,
            }
            has_more = bool(node.get("father") or node.get("mother"))
            cell = {"id": None, "unknown": False}
        else:
            ctx = {"name": "不明", "lineage": None, "sex_label": None,
                   "birth_year": None, "coat": None, "status_label": None,
                   "origin_world_name": None, "founding": False,
                   "imported": False, "cross": None, "cycle": False,
                   "horse": None}
            has_more = False
            cell = {"id": None, "unknown": True}
        cell.update({
            "generation": gen, "index": index, "row": row,
            "rowspan": rowspan, "side": side, "name": ctx["name"],
            "lineage": ctx["lineage"], "cross": ctx["cross"],
            "founding": ctx["founding"], "imported": ctx["imported"],
            "cycle": cycle, "has_more": has_more,
            "items": _cell_items(ctx),
        })
        cells.append(cell)

    return {
        "subject_id": horse_id,
        "generations": generations,
        "row_count": rows,
        "columns": [{"generation": g,
                     "label": GENERATION_LABELS[g]
                     if g < len(GENERATION_LABELS) else f"{g}代前"}
                    for g in range(generations + 1)],
        "field_defs": [{"key": f["key"], "kind": f["kind"],
                        "label": f["label"]} for f in CELL_FIELDS],
        "cells": cells,
    }
