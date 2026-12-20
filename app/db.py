"""Database, paths and small shared helpers."""
import datetime
import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

APP_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(APP_DIR)
DATA_DIR = os.environ.get("STROMX_DATA_DIR", os.path.join(BASE_DIR, "data"))
MEDIA_DIR = os.path.join(DATA_DIR, "media")
os.makedirs(MEDIA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "stromx.db")


def normalize_database_url(url: str) -> str:
    """Normalize provider-style PostgreSQL URLs for SQLAlchemy."""
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


DATABASE_URL = normalize_database_url(
    os.environ.get("DATABASE_URL", f"sqlite:///{DB_PATH}")
)
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine_options = {"pool_pre_ping": True}
if IS_SQLITE:
    engine_options["connect_args"] = {"check_same_thread": False, "timeout": 30}
else:
    # Recycle idle connections before managed database proxies expire them.
    engine_options.update(pool_size=5, max_overflow=5, pool_recycle=1800)

engine = create_engine(DATABASE_URL, **engine_options)


if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def configure_sqlite(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def utcnow():
    """Naive UTC timestamp (stored the same way across supported databases)."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
