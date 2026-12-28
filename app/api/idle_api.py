"""Idle observation API. Additive router; existing endpoints untouched."""
import time
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import HTMLResponse
from app.idle.clock import IdleClock, PRESETS
from app.idle.runner import IdleRunner
from app.idle.state import IdleState
from app.idle.worldgen import generate_world
from app.services.simulation_service import run_year_service, get_status_service
from app.services.query_service import get_logs_service, get_generation_stats, get_horses_service

router = APIRouter(prefix="/idle", tags=["idle"])
from app.paths import data_path

STATE_PATH = str(data_path("idle_state.json"))
_state = IdleState.load(STATE_PATH)
_clock = IdleClock.from_preset(_state.speed_preset, _state.offline_progress)
_runner = IdleRunner(lambda: run_year_service(), _clock)

@router.post("/start")
def start():
    elapsed = time.time() - _state.last_seen_epoch if _state.last_seen_epoch else 0
    caught = _runner.catch_up_offline(elapsed)
    _runner.start()
    _state.running = True
    _state.last_seen_epoch = time.time()
    _state.save(STATE_PATH)
    return {"running": _runner.is_running, "offline_years_caught_up": caught, "status": get_status_service()}

@router.post("/pause")
def pause():
    _runner.stop()
    _state.running = False
    _state.last_seen_epoch = time.time()
    _state.total_years_advanced += _runner.years_advanced
    _state.save(STATE_PATH)
    return {"running": _runner.is_running, "status": get_status_service()}

@router.post("/speed/{preset}")
def speed(preset: str):
    _runner.set_speed(preset)
    _state.speed_preset = preset
    _state.save(STATE_PATH)
    return {"preset": preset, "years_per_minute": PRESETS[preset]}

PRESET_LABELS = {"slow": "ゆっくり（10分=1年）", "normal": "通常（10分=10年）",
                 "fast": "速い（10分=60年）", "turbo": "爆速（1分=60年）"}


def start_on_boot():
    """起動したら前回の続きが勝手に動く。停止中だった場合だけ止めたまま。"""
    if _state.running:
        start()


def stop_on_shutdown():
    """終了時はスレッドだけ止め、running フラグは次回再開用に残す。"""
    _runner.stop()
    _state.last_seen_epoch = time.time()
    _state.save(STATE_PATH)


@router.get("/status")
def status():
    return {"game": get_status_service(), "preset": _state.speed_preset,
            "preset_label": PRESET_LABELS.get(_state.speed_preset,
                                              _state.speed_preset),
            "years_per_minute": PRESETS.get(_state.speed_preset),
            "running": _runner.is_running,
            "server_time_epoch": time.time(),
            "last_tick_epoch": _runner.last_tick_epoch,
            "started_epoch": _runner.started_epoch,
            "offline_progress": _state.offline_progress, "seed": _state.seed_text,
            "world_name": _state.world_name, "world_id": _state.world_id,
            "configured": _state.configured,
            "years_advanced_this_session": _runner.years_advanced}

@router.get("/world")
def world(seed: str = "myworld"):
    return generate_world(seed)

@router.get("/feed")
def feed():
    return {"events": get_logs_service(),
            "generation": get_generation_stats(),
            "horses": get_horses_service()[:50]}


@router.post("/world-name")
def rename_world(payload: dict = Body(...)):
    """世界名の変更（空欄でシード自動生成名に戻る）。"""
    name = _state.rename_world(payload.get("world_name", ""))
    _state.save(STATE_PATH)
    return {"world_name": name, "world_id": _state.world_id}


@router.get("/exchange/{horse_id}")
def exchange_issue(horse_id: int):
    """任意の馬の交換コードを発行する（現役・繁殖牝馬・種牡馬すべて可）。"""
    from app.db.connection import SessionLocal
    from app.db.models import Horse
    from app.breeding.service import current_year
    from app.exchange import issue_code
    db = SessionLocal()
    try:
        horse = db.query(Horse).get(horse_id)
        if horse is None:
            raise HTTPException(404, "horse not found")
        code = issue_code(db, horse, _state.world_name, _state.world_id,
                          current_year(db))
        return {"horse_id": horse_id, "name": horse.name, "code": code,
                "world_name": _state.world_name, "world_id": _state.world_id}
    finally:
        db.close()


@router.post("/exchange/import")
def exchange_import(payload: dict = Body(...)):
    """交換コードを貼り付けて取り込む。改ざん・二重取り込みは弾く。"""
    from app.db.connection import SessionLocal
    from app.exchange import ExchangeError, import_code
    db = SessionLocal()
    try:
        from app.breeding.service import current_year
        horse = import_code(db, payload.get("code", ""), current_year(db))
        db.commit()
        return {"id": horse.horse_id, "name": horse.name,
                "origin_world_name": horse.origin_world_name,
                "origin_world_id": horse.origin_world_id}
    except ExchangeError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    finally:
        db.close()


@router.post("/world-setup")
def world_setup(payload: dict = Body(...)):
    """世界セットアップ。

    recreate=False: いまの世界をそのまま使う（世界名だけ確定）。
    recreate=True: 既存データを全て消し、シード/キーワードと世界名で
    世界を再作成して遊ぶ。破壊的なので confirm=True が必須。
    """
    seed = (payload.get("seed") or "").strip() or "myworld"
    name = (payload.get("world_name") or "").strip()
    if not payload.get("recreate"):
        if name:
            _state.rename_world(name)
        _state.configured = True
        _state.save(STATE_PATH)
        return {"recreated": False, "seed": _state.seed_text,
                "world_name": _state.world_name, "world_id": _state.world_id,
                "configured": True}
    if not payload.get("confirm"):
        raise HTTPException(400, "再作成には確認が必要です（既存データは消えます）")
    _runner.stop()
    from app.services.init_service import reset_world
    reset_world(seed)
    _state.apply_setup(seed, name)
    _state.running = True
    _state.last_seen_epoch = time.time()
    _state.save(STATE_PATH)
    _runner.start()
    return {"recreated": True, "seed": _state.seed_text,
            "world_name": _state.world_name, "world_id": _state.world_id,
            "configured": True, "running": _runner.is_running,
            "status": get_status_service()}
