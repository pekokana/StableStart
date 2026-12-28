from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.paths import data_path

DB_URL = f"sqlite:///{data_path('stablestart.db').as_posix()}"

engine = create_engine(
    DB_URL,
    echo=False,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(bind=engine)