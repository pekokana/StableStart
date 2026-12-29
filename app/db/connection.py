from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.paths import data_path

DB_URL = f"sqlite:///{data_path('stablestart.db').as_posix()}"

engine = create_engine(
    DB_URL,
    echo=False,
    connect_args={"check_same_thread": False}
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection, _record):
    """SQLite は既定で外部キー制約が無効なため、接続ごとに有効化する。

    あわせて、放置進行スレッドと画面取得が重なったときの
    "database is locked" を避けるため busy_timeout を設定する。
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


SessionLocal = sessionmaker(bind=engine)
