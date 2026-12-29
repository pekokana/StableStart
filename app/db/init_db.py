from sqlalchemy import inspect, text

from app.db.connection import engine
from app.db.schema import Base

# 既存セーブへ後から足したカラム。create_all は既存テーブルへ
# カラムを追加しないため、不足分だけ ALTER TABLE で補う。
# 値が NULL の人物は年末の人物世代交代で補完される。
_ADDED_COLUMNS = {
    "owners": {"age": "INTEGER", "retire_age": "INTEGER",
               "status": "VARCHAR", "retired_year": "INTEGER",
               "silk_color": "VARCHAR", "silk_pattern": "VARCHAR"},
    "trainers": {"status": "VARCHAR", "retired_year": "INTEGER",
                 "silk_color": "VARCHAR", "silk_pattern": "VARCHAR"},
    "race_results": {"owner_id": "INTEGER", "trainer_id": "INTEGER"},
    "hall_of_fame_entries": {"trainer_id": "INTEGER",
                             "owner_id": "INTEGER"},
}


def init_db():
    Base.metadata.create_all(bind=engine)
    # 既存セーブへ後から足した index を補う。create_all は既存
    # テーブルへ index を追加しないため、不足分だけ作成する。
    # 経年で遅くなる一覧・ランキング取得の高速化が目的で、
    # データ自体は変更しない（起動時に自動で付く）。
    for table in Base.metadata.tables.values():
        for index in table.indexes:
            index.create(bind=engine, checkfirst=True)
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            if table not in inspector.get_table_names():
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(
                        f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


if __name__ == "__main__":
    init_db()
    print("DB initialized.")
