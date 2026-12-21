"""
SQLAlchemy models for the Multi-Key + Multi-Model AI Provider Manager.

These tables are registered against the shared Base from backend.db.
backend/db.py does NOT import this module — the import is done at
app startup (app.py) so that Base.metadata.create_all() picks them up
without creating a circular import.
"""

import json
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base  # reuses the existing declarative Base


# ---------------------------------------------------------------------------
# AIProvider — one row per AI service (Groq, OpenRouter, Gemini, HuggingFace…)
# ---------------------------------------------------------------------------

class AIProvider(Base):
    __tablename__ = "ai_providers"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), default="")
    base_url: Mapped[str] = mapped_column(String(300), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    keys = relationship("AIProviderKey", back_populates="provider", cascade="all, delete-orphan")
    models = relationship("AIModel", back_populates="provider", cascade="all, delete-orphan")


# ---------------------------------------------------------------------------
# AIProviderKey — one or more encrypted API keys per provider
# ---------------------------------------------------------------------------

class AIProviderKey(Base):
    __tablename__ = "ai_provider_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("ai_providers.id", ondelete="CASCADE")
    )
    friendly_name: Mapped[str] = mapped_column(String(120), default="")
    encrypted_api_key: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    # health_status: unknown / healthy / degraded / failed
    health_status: Mapped[str] = mapped_column(String(30), default="unknown")
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error_category: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    provider = relationship("AIProvider", back_populates="keys")

    __table_args__ = (
        Index("ix_ai_provider_keys_provider_priority", "provider_id", "priority"),
    )


# ---------------------------------------------------------------------------
# AIModel — one or more model strings per provider
# ---------------------------------------------------------------------------

class AIModel(Base):
    __tablename__ = "ai_models"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("ai_providers.id", ondelete="CASCADE")
    )
    model_id: Mapped[str] = mapped_column(String(200), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    # capabilities is a JSON list, e.g. ["chat"] or ["chat", "json_output"]
    capabilities: Mapped[str] = mapped_column(Text, default='["chat"]')
    max_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    # health_status: unknown / healthy / degraded / failed
    health_status: Mapped[str] = mapped_column(String(30), default="unknown")
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error_category: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    provider = relationship("AIProvider", back_populates="models")

    __table_args__ = (
        UniqueConstraint("provider_id", "model_id", name="uq_ai_model_provider_model"),
        Index("ix_ai_models_provider_priority", "provider_id", "priority"),
    )

    def get_capabilities(self) -> list[str]:
        try:
            result = json.loads(self.capabilities or '["chat"]')
            return result if isinstance(result, list) else ["chat"]
        except Exception:
            return ["chat"]


# ---------------------------------------------------------------------------
# AIRequestLog — append-only audit trail (no prompt data stored)
# ---------------------------------------------------------------------------

class AIRequestLog(Base):
    __tablename__ = "ai_request_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_name: Mapped[str] = mapped_column(String(80), default="")
    provider_key_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model_id: Mapped[str] = mapped_column(String(200), default="")
    task_type: Mapped[str] = mapped_column(String(80), default="")
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    execution_time_ms: Mapped[int] = mapped_column(Integer, default=0)
    error_category: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("ix_ai_request_logs_created", "created_at"),
    )
