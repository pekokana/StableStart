from app.db.connection import SessionLocal
from app.db.init_db import init_db
from app.db.seeder.world_seeder import WorldSeeder
from app.db.seeder.race_seeder import RaceSeeder
from app.world.generator import create_seeds, WorldGenerator
from app.db.models import Country

def init_world(seed_text="myworld"):

    init_db()

    db = SessionLocal()

    # ワールド生成（シード/キーワードから決定的に）
    seeds = create_seeds(seed_text or "myworld", "2026-05-06")
    wg = WorldGenerator(seeds)
    world = wg.generate()

    # DB投入
    WorldSeeder(db).seed(world)

    # レース生成
    countries = db.query(Country).all()
    RaceSeeder(db).seed(countries)

    db.close()

    return {"status": "initialized"}

def reset_world(seed_text="myworld"):
    """既存データを全て消して、指定シードで世界を再作成する。

    呼び出し側で確認を挟むこと。馬・人物・レース・生産者・履歴など
    DB内の全テーブルを落として作り直す。
    """
    from app.db.connection import engine
    from app.db.schema import Base
    Base.metadata.drop_all(bind=engine)
    return init_world(seed_text)
