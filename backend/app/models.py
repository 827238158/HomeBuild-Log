from __future__ import annotations

import datetime as dt
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.db_types import UTCDateTime

if TYPE_CHECKING:
    pass


def _utcnow() -> datetime:
    return datetime.now(tz=UTC)


def _new_id() -> str:
    return uuid.uuid4().hex


class WeeklyTodo(Base):
    __tablename__ = "weekly_todos"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    date: Mapped[dt.date] = mapped_column(index=True)
    text: Mapped[str] = mapped_column(String(500))
    done: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class SourceEntry(Base):
    __tablename__ = "source_entries"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("projects.id"), nullable=False
    )
    input_type: Mapped[str] = mapped_column(String(16), nullable=False, default="text")
    original_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=_utcnow
    )
    reported_time_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=_utcnow
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    attachments: Mapped[list[Attachment]] = relationship(
        "Attachment", back_populates="source", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<SourceEntry id={self.id} type={self.input_type}>"


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    source_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("source_entries.id"), nullable=True
    )
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=_utcnow
    )

    source: Mapped[SourceEntry | None] = relationship(
        "SourceEntry", back_populates="attachments"
    )

    def __repr__(self) -> str:
        return f"<Attachment id={self.id} file={self.original_filename}>"


class AuditEntry(Base):
    __tablename__ = "audit_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=_utcnow
    )
    actor: Mapped[str] = mapped_column(String(128), nullable=False, default="admin")
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    target_table: Mapped[str] = mapped_column(String(128), nullable=False)
    target_id: Mapped[str] = mapped_column(String(32), nullable=False)
    before_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    def __repr__(self) -> str:
        return f"<AuditEntry id={self.id} action={self.action} table={self.target_table}>"
