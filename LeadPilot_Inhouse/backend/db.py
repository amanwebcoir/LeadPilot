import os
from datetime import datetime
from pathlib import Path
from sqlalchemy import (
    create_engine,
    event,
    inspect,
    text,
    String,
    Text,
    Integer,
    Float,
    ForeignKey,
    DateTime,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, relationship

BASE_DIR = Path(__file__).resolve().parent.parent
DB_DIR = BASE_DIR / "data"
DB_DIR.mkdir(parents=True, exist_ok=True)


def _resolve_db_url() -> str:
    raw = os.getenv("DATABASE_URL", "").strip()
    if not raw:
        return f"sqlite:///{(DB_DIR / 'leadpilot.db').as_posix()}"
    if raw.startswith("sqlite:///"):
        db_path = raw[len("sqlite:///"):]
        if db_path and db_path != ":memory:" and not Path(db_path).is_absolute():
            resolved = (BASE_DIR / db_path).resolve()
            resolved.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{resolved.as_posix()}"
    return raw


URL = _resolve_db_url()

engine = create_engine(
    URL,
    connect_args={"check_same_thread": False, "timeout": 30} if URL.startswith("sqlite") else {},
)

if URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()

Session = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180), unique=True)
    category: Mapped[str] = mapped_column(String(120), default="")
    location: Mapped[str] = mapped_column(String(180), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    leads = relationship("Lead", back_populates="campaign", cascade="all, delete-orphan")
    jobs = relationship("ScrapeJob", back_populates="campaign", cascade="all, delete-orphan")


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    business_name: Mapped[str] = mapped_column(String(220))
    category: Mapped[str] = mapped_column(String(120), default="")
    email: Mapped[str] = mapped_column(String(220), default="")
    phone: Mapped[str] = mapped_column(String(80), default="")
    website: Mapped[str] = mapped_column(String(500), default="")
    address: Mapped[str] = mapped_column(String(500), default="")
    rating: Mapped[float] = mapped_column(Float, default=0.0)
    reviews: Mapped[int] = mapped_column(Integer, default=0)
    place_id: Mapped[str] = mapped_column(String(200), default="")
    source: Mapped[str] = mapped_column(String(80), default="google_maps")
    status: Mapped[str] = mapped_column(String(40), default="NEW")
    score: Mapped[int] = mapped_column(Integer, default=0)
    pain_points: Mapped[str] = mapped_column(Text, default="")
    recommendations: Mapped[str] = mapped_column(Text, default="")
    subject: Mapped[str] = mapped_column(String(500), default="")
    email_body: Mapped[str] = mapped_column(Text, default="")

    campaign = relationship("Campaign", back_populates="leads")


class ScrapeJob(Base):
    __tablename__ = "scrape_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    query: Mapped[str] = mapped_column(String(300))
    target_count: Mapped[int] = mapped_column(Integer, default=20)
    status: Mapped[str] = mapped_column(String(30), default="queued")
    found_count: Mapped[int] = mapped_column(Integer, default=0)
    saved_count: Mapped[int] = mapped_column(Integer, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    campaign = relationship("Campaign", back_populates="jobs")


class PipelineJob(Base):
    __tablename__ = "pipeline_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=True)
    mode: Mapped[str] = mapped_column(String(40), default="full")
    status: Mapped[str] = mapped_column(String(30), default="queued")
    total_count: Mapped[int] = mapped_column(Integer, default=0)
    done_count: Mapped[int] = mapped_column(Integer, default=0)
    success_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    current_lead: Mapped[str] = mapped_column(String(220), default="")
    lead_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    completed_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    campaign = relationship("Campaign")


class IntelligenceReport(Base):
    __tablename__ = "intelligence_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), unique=True)
    score: Mapped[int] = mapped_column(Integer, default=0)
    checks_json: Mapped[str] = mapped_column(Text, default="{}")
    pain_points: Mapped[str] = mapped_column(Text, default="")
    insights: Mapped[str] = mapped_column(Text, default="")
    recommendations: Mapped[str] = mapped_column(Text, default="")
    outreach_suggestions: Mapped[str] = mapped_column(Text, default="")
    raw_report: Mapped[str] = mapped_column(Text, default="")
    model_used: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    lead = relationship("Lead")


def _migrate_sqlite() -> None:
    """Safely add newly introduced columns to existing SQLite tables."""
    if not URL.startswith("sqlite"):
        return
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    migrations: list[tuple[str, str, str]] = [
        ("leads", "rating", "ALTER TABLE leads ADD COLUMN rating FLOAT DEFAULT 0.0"),
        ("leads", "reviews", "ALTER TABLE leads ADD COLUMN reviews INTEGER DEFAULT 0"),
        ("leads", "place_id", "ALTER TABLE leads ADD COLUMN place_id VARCHAR(200) DEFAULT ''"),
        ("pipeline_jobs", "lead_ids_json", "ALTER TABLE pipeline_jobs ADD COLUMN lead_ids_json TEXT DEFAULT '[]'"),
        ("pipeline_jobs", "completed_ids_json", "ALTER TABLE pipeline_jobs ADD COLUMN completed_ids_json TEXT DEFAULT '[]'"),
    ]
    existing_by_table = {t: {c["name"] for c in insp.get_columns(t)} for t in ("leads", "pipeline_jobs") if t in tables}
    with engine.begin() as conn:
        for table, col, ddl in migrations:
            if table in existing_by_table and col not in existing_by_table[table]:
                conn.execute(text(ddl))


Base.metadata.create_all(engine)
_migrate_sqlite()
