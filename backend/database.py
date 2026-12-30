from urllib.parse import urlparse

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base
from backend.config import settings

_db_url = settings.DATABASE_URL.strip()
if _db_url.startswith("postgres://"):
    _db_url = _db_url.replace("postgres://", "postgresql://", 1)

is_sqlite = _db_url.startswith("sqlite")
is_postgres = _db_url.startswith("postgresql")

connect_args = {}
if is_sqlite:
    connect_args = {"check_same_thread": False}
elif is_postgres:
    # Enforce TLS/SSL for external PostgreSQL hosts (e.g. *.render.com, *.neon.tech, *.supabase.co);
    # use sslmode=prefer for Render internal private VPC hostnames (e.g. dpg-xxxx-a) so internal connections succeed cleanly.
    parsed = urlparse(_db_url)
    host = (parsed.hostname or "").lower()
    if host not in ("localhost", "127.0.0.1", "::1") and "sslmode=" not in _db_url:
        connect_args = {"sslmode": "require" if "." in host else "prefer"}

engine = create_engine(
    _db_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_recycle=300 if is_postgres else -1,
)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_lightweight_migrations():
    """Safely adds new columns on existing SQLite AND PostgreSQL databases without losing data."""
    migrations = [
        ("users", "is_admin", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
        ("users", "must_change_password", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
        ("users", "requested_role", "VARCHAR(40)", "VARCHAR(40)"),
        ("users", "account_status", "VARCHAR(20) NOT NULL DEFAULT 'active'", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("users", "validator_approved", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
        ("users", "can_validate_licenses", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
        ("users", "can_validate_member_cards", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
        ("users", "validator_approved_by", "INTEGER", "INTEGER"),
        ("users", "validator_approved_at", "TIMESTAMP", "DATETIME"),
        ("member_profiles", "athlete_nickname", "VARCHAR(100)", "VARCHAR(100)"),
        ("member_profiles", "official_matricule", "VARCHAR(40)", "VARCHAR(40)"),
        ("member_profiles", "league_name", "VARCHAR(120)", "VARCHAR(120)"),
        ("member_profiles", "card_validation_status", "VARCHAR(30) NOT NULL DEFAULT 'none'", "VARCHAR(30) NOT NULL DEFAULT 'none'"),
        ("member_profiles", "card_step1_by", "INTEGER", "INTEGER"),
        ("member_profiles", "card_step1_at", "TIMESTAMP", "DATETIME"),
        ("member_profiles", "card_step1_comment", "TEXT", "TEXT"),
        ("member_profiles", "card_step2_by", "INTEGER", "INTEGER"),
        ("member_profiles", "card_step2_at", "TIMESTAMP", "DATETIME"),
        ("member_profiles", "card_step2_comment", "TEXT", "TEXT"),
        ("member_profiles", "card_presidency_validated_by", "INTEGER", "INTEGER"),
        ("member_profiles", "card_presidency_validated_at", "TIMESTAMP", "DATETIME"),
        ("member_profiles", "request_national_license", "BOOLEAN NOT NULL DEFAULT TRUE", "BOOLEAN NOT NULL DEFAULT 1"),
        ("member_profiles", "request_international_license", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
        ("license_applications", "request_national_license", "BOOLEAN NOT NULL DEFAULT TRUE", "BOOLEAN NOT NULL DEFAULT 1"),
        ("license_applications", "request_international_license", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
        ("license_applications", "response_channel", "VARCHAR(20) NOT NULL DEFAULT 'both'", "VARCHAR(20) NOT NULL DEFAULT 'both'"),
        ("license_applications", "coach_action_token", "TEXT", "TEXT"),
        ("license_applications", "payment_id", "INTEGER", "INTEGER"),
        ("license_applications", "payment_confirmed_at", "TIMESTAMP", "DATETIME"),
        ("license_applications", "payment_confirmed_by", "INTEGER", "INTEGER"),
    ]
    with engine.begin() as conn:
        if is_sqlite:
            for table_name, col_name, _pg_def, sqlite_def in migrations:
                existing = {
                    row[1]
                    for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
                }
                if existing and col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {sqlite_def}"))
        elif is_postgres:
            for table_name, col_name, pg_def, _sqlite_def in migrations:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {col_name} {pg_def}"))

