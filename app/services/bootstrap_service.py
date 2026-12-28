"""Startup bootstrap: fresh-create friendly.

Policy (2026-12-28): existing DBs are not migrated; users delete
stablestart.db and start fresh with the current version.  So startup
simply creates the full current schema (breeders / mating_records /
fertility columns included) via create_all, and seeds the world if
no horses exist yet.  Alembic is no longer invoked at startup --
the old init revision predates the breeder/fertility tables and
would leave a fresh DB missing columns.
"""
from app.db.connection import SessionLocal
from app.db.init_db import init_db
from app.db.models import Horse
from app.services.init_service import init_world


def bootstrap():
    init_db()  # 現在の全テーブル・全カラムを作成（既存分はそのまま）
    db = SessionLocal()
    try:
        has_data = db.query(Horse).count() > 0
    finally:
        db.close()
    if not has_data:
        init_world()
