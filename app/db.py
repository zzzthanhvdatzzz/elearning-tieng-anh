"""Tầng dữ liệu — một engine duy nhất cho cả dev (SQLite) và production (PostgreSQL).

Chỉ có một chỗ tạo engine: nếu sau này đổi DATABASE_URL sang PostgreSQL thì không
phải sửa ở đâu khác.
"""
import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
if not DATABASE_URL:
    if os.getenv("VERCEL"):
        raise RuntimeError("DATABASE_URL or POSTGRES_URL is required on Vercel")
    DATA_DIR.mkdir(exist_ok=True)
    DATABASE_URL = f"sqlite:///{DATA_DIR / 'app.db'}"
if DATABASE_URL.startswith(("postgres://", "postgresql://")):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.split("://", 1)[1]

# check_same_thread=False: FastAPI chạy endpoint `def` trong threadpool nên
# connection có thể bị dùng ở thread khác thread tạo ra nó.
connect_args = {"check_same_thread": False, "timeout": 30} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True,
                       pool_pre_ping=not DATABASE_URL.startswith("sqlite"))
if DATABASE_URL.startswith("sqlite") and ":memory:" not in DATABASE_URL:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.close()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    """Base cho toàn bộ model ở models/."""


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
