"""Horse exchange codes: share a horse with another player as text.

A code is `SSX1.<base64url(zlib(json))>.<checksum>` where the
checksum is the first 16 hex chars of sha256 over the payload bytes.
It detects tampering/corruption (it is not a secret-key signature:
anyone can mint a code for their own horse, which is the point).
The payload carries the horse, its pedigree tree (names/sex/birth
year, up to 5 generations), race record summary, breeder name, and
the origin world (name + id) so imported horses stay identifiable.
Market/trading is intentionally out of scope for now.
"""
import base64, hashlib, json, zlib

PREFIX = "SSX1"
PEDIGREE_DEPTH = 5


class ExchangeError(ValueError):
    pass


def encode_payload(payload):
    raw = json.dumps(payload, ensure_ascii=False,
                     separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(zlib.compress(raw)).decode().rstrip("=")
    check = hashlib.sha256(raw).hexdigest()[:16]
    return f"{PREFIX}.{body}.{check}"


def decode_code(code):
    """Verify checksum and return payload dict. Raises ExchangeError."""
    text = "".join((code or "").split())  # 改行・空白は無視
    parts = text.split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        raise ExchangeError("交換コードの形式が違います")
    body, check = parts[1], parts[2]
    try:
        raw = zlib.decompress(base64.urlsafe_b64decode(
            body + "=" * (-len(body) % 4)))
    except Exception:
        raise ExchangeError("交換コードを読み取れませんでした")
    if hashlib.sha256(raw).hexdigest()[:16] != check:
        raise ExchangeError("チェックサム不一致: コードが改ざん/破損しています")
    try:
        payload = json.loads(raw.decode())
    except Exception:
        raise ExchangeError("交換コードの中身が壊れています")
    if payload.get("format") != 1 or "horse" not in payload:
        raise ExchangeError("未対応の交換コードです")
    return payload


def _pedigree_node(by_id, horse, depth):
    if horse is None or depth > PEDIGREE_DEPTH:
        return None
    return {"name": horse.name, "sex": horse.sex,
            "birth_year": horse.birth_year,
            "father": _pedigree_node(by_id, by_id.get(horse.father_id),
                                     depth + 1),
            "mother": _pedigree_node(by_id, by_id.get(horse.mother_id),
                                     depth + 1)}


def build_payload(db, horse, world_name, world_id, current_year):
    from app.db.models import Horse, RaceResult
    by_id = {h.horse_id: h for h in db.query(Horse).all()}
    results = db.query(RaceResult).filter(
        RaceResult.horse_id == horse.horse_id).all()
    # 個体識別子: 出身世界ID + 元の個体ID。取り込み済み馬を再発行
    # した場合は元の external_uid を引き継ぎ、二重取り込みを防ぐ。
    uid = horse.external_uid or f"{world_id}:{horse.horse_id}"
    origin = {"world_name": horse.origin_world_name or world_name,
              "world_id": horse.origin_world_id or world_id}
    return {
        "format": 1,
        "origin": origin,
        "exported_year": current_year,
        "horse": {
            "uid": uid, "name": horse.name, "sex": horse.sex,
            "birth_year": horse.birth_year,
            "age": (current_year - horse.birth_year)
                   if horse.birth_year else None,
            "color": horse.color, "status": horse.status,
            "speed": horse.speed, "stamina": horse.stamina,
            "temper": horse.temper, "mental": horse.mental,
            "running_style": horse.running_style,
            "start_skill": horse.start_skill, "control": horse.control,
            "front_affinity": horse.front_affinity,
            "back_affinity": horse.back_affinity,
            "health": horse.health, "fatigue": horse.fatigue,
            "fertility_base": horse.fertility_base,
            "fertility_decline": horse.fertility_decline,
            "fertility_kind": horse.fertility_kind,
            "growth_kind": getattr(horse, "growth_kind", None),
            "ceiling_speed": getattr(horse, "ceiling_speed", None),
            "ceiling_stamina": getattr(horse, "ceiling_stamina", None),
            "growth_rate": getattr(horse, "growth_rate", None),
            "preferred_distance": getattr(horse, "preferred_distance", None),
            "surface_preference": getattr(horse, "surface_preference", None),
            "breeder": horse.breeder.name
                       if getattr(horse, "breeder", None) else None,
            "record": {"starts": len(results),
                       "wins": sum(1 for r in results if r.rank == 1),
                       "prize": sum(r.prize or 0 for r in results)},
            "pedigree": {"father": _pedigree_node(
                             by_id, by_id.get(horse.father_id), 1),
                         "mother": _pedigree_node(
                             by_id, by_id.get(horse.mother_id), 1)},
        },
    }


def issue_code(db, horse, world_name, world_id, current_year):
    return encode_payload(build_payload(db, horse, world_name,
                                        world_id, current_year))


def import_code(db, code, current_year=None):
    """Import a horse from an exchange code. Returns the new Horse row.
    Raises ExchangeError on tampering or duplicate import.

    Lifecycle design: the horse keeps the age it had at export, and
    birth_year is rebased onto the destination world's current year
    (birth_year = current_year - age_at_export).  From then on it
    ages, races, breeds and dies by the destination world's clock
    and its own traits (fertility kind, health, temper) exactly like
    a locally born horse -- no special-casing after import."""
    from app.db.models import Horse, Owner, Trainer
    payload = decode_code(code)
    h = payload["horse"]
    origin = payload.get("origin") or {}
    uid = h.get("uid")
    if not uid or not h.get("name"):
        raise ExchangeError("交換コードに馬の情報が不足しています")
    if db.query(Horse).filter(Horse.external_uid == uid).first():
        raise ExchangeError("この馬は既に取り込み済みです（二重取り込み防止）")
    from app.core.people import active_owners, active_trainers
    _owners = active_owners(db)
    _trainers = active_trainers(db)
    owner = _owners[0] if _owners else db.query(Owner).first()
    trainer = _trainers[0] if _trainers else db.query(Trainer).first()
    status = h.get("status") or "active"
    if status == "dead":
        status = "retired"  # 持ち込み馬は繁殖・観賞に使える形で入れる
    birth_year = h.get("birth_year")
    if current_year is not None and h.get("age") is not None:
        birth_year = current_year - h["age"]
    horse = Horse(
        name=h["name"], sex=h.get("sex"), birth_year=birth_year,
        color=h.get("color"), status=status,
        speed=h.get("speed"), stamina=h.get("stamina"),
        temper=h.get("temper"), mental=h.get("mental"),
        running_style=h.get("running_style"),
        start_skill=h.get("start_skill"), control=h.get("control"),
        front_affinity=h.get("front_affinity"),
        back_affinity=h.get("back_affinity"),
        health=h.get("health") if h.get("health") is not None else 1.0,
        fatigue=h.get("fatigue") or 0.0,
        fertility_base=h.get("fertility_base"),
        fertility_decline=h.get("fertility_decline"),
        fertility_kind=h.get("fertility_kind"),
        growth_kind=h.get("growth_kind"),
        ceiling_speed=h.get("ceiling_speed"),
        ceiling_stamina=h.get("ceiling_stamina"),
        growth_rate=h.get("growth_rate"),
        preferred_distance=h.get("preferred_distance"),
        surface_preference=h.get("surface_preference"),
        owner_id=owner.owner_id if owner else None,
        trainer_id=trainer.trainer_id if trainer else None,
        origin_world_name=origin.get("world_name"),
        origin_world_id=origin.get("world_id"),
        external_uid=uid,
        imported_pedigree=json.dumps(h.get("pedigree") or {},
                                     ensure_ascii=False),
    )
    db.add(horse)
    db.flush()
    return horse
