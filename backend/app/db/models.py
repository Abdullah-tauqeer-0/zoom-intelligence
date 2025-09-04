"""
SQLAlchemy ORM models for the Zoom Intelligence service.

Tables:
  tenants, users, integrations, meetings, recording_files,
  transcripts, llm_outputs, task_sync, audit_log

Uses JSON type for cross-database compatibility (Postgres JSONB / SQLite JSON).
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


def _uuid():
    return str(uuid.uuid4())


# ─────────────────────────────────────────────
# Tenant
# ─────────────────────────────────────────────
class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    users = relationship("User", back_populates="tenant", cascade="all, delete-orphan")
    integrations = relationship("Integration", back_populates="tenant", cascade="all, delete-orphan")
    meetings = relationship("Meeting", back_populates="tenant", cascade="all, delete-orphan")


# ─────────────────────────────────────────────
# User
# ─────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False)
    email = Column(String(320), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_utcnow)

    tenant = relationship("Tenant", back_populates="users")


# ─────────────────────────────────────────────
# Integration (Zoom OAuth tokens, etc.)
# ─────────────────────────────────────────────
class Integration(Base):
    __tablename__ = "integrations"

    id = Column(String(36), primary_key=True, default=_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False)
    provider = Column(String(50), nullable=False)
    access_token = Column(Text, nullable=True)
    refresh_token = Column(Text, nullable=True)
    token_expires_at = Column(DateTime, nullable=True)
    scopes = Column(Text, nullable=True)
    status = Column(String(20), default="active")
    extra_data = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    tenant = relationship("Tenant", back_populates="integrations")


# ─────────────────────────────────────────────
# Meeting
# ─────────────────────────────────────────────
class Meeting(Base):
    __tablename__ = "meetings"

    id = Column(String(36), primary_key=True, default=_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False)
    zoom_meeting_id = Column(String(50), nullable=True, index=True)
    zoom_uuid = Column(String(100), nullable=True, unique=True, index=True)
    topic = Column(String(500), nullable=True)
    host_email = Column(String(320), nullable=True)
    start_time = Column(DateTime, nullable=True)
    end_time = Column(DateTime, nullable=True)
    duration_minutes = Column(Integer, nullable=True)
    participants = Column(JSON, nullable=True)
    status = Column(String(30), default="recording_pending", index=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    tenant = relationship("Tenant", back_populates="meetings")
    recording_files = relationship("RecordingFile", back_populates="meeting", cascade="all, delete-orphan")
    transcripts = relationship("Transcript", back_populates="meeting", cascade="all, delete-orphan")
    llm_outputs = relationship("LLMOutput", back_populates="meeting", cascade="all, delete-orphan")
    task_syncs = relationship("TaskSync", back_populates="meeting", cascade="all, delete-orphan")


# ─────────────────────────────────────────────
# Recording File
# ─────────────────────────────────────────────
class RecordingFile(Base):
    __tablename__ = "recording_files"

    id = Column(String(36), primary_key=True, default=_uuid)
    meeting_id = Column(String(36), ForeignKey("meetings.id"), nullable=False)
    file_type = Column(String(30), nullable=False)
    download_url = Column(Text, nullable=True)
    storage_key = Column(String(500), nullable=True)
    file_size_bytes = Column(Integer, nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    meeting = relationship("Meeting", back_populates="recording_files")


# ─────────────────────────────────────────────
# Transcript
# ─────────────────────────────────────────────
class Transcript(Base):
    __tablename__ = "transcripts"

    id = Column(String(36), primary_key=True, default=_uuid)
    meeting_id = Column(String(36), ForeignKey("meetings.id"), nullable=False)
    source = Column(String(30), nullable=False)
    language = Column(String(10), default="en")
    confidence = Column(String(10), nullable=True)
    segments = Column(JSON, nullable=False)
    full_text = Column(Text, nullable=True)
    metadata_ = Column("metadata", JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    meeting = relationship("Meeting", back_populates="transcripts")


# ─────────────────────────────────────────────
# LLM Output (versioned)
# ─────────────────────────────────────────────
class LLMOutput(Base):
    __tablename__ = "llm_outputs"

    id = Column(String(36), primary_key=True, default=_uuid)
    meeting_id = Column(String(36), ForeignKey("meetings.id"), nullable=False)
    version = Column(Integer, default=1)
    model_name = Column(String(100), nullable=True)
    output = Column(JSON, nullable=False)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    meeting = relationship("Meeting", back_populates="llm_outputs")


# ─────────────────────────────────────────────
# Task Sync
# ─────────────────────────────────────────────
class TaskSync(Base):
    __tablename__ = "task_sync"

    id = Column(String(36), primary_key=True, default=_uuid)
    meeting_id = Column(String(36), ForeignKey("meetings.id"), nullable=False)
    provider = Column(String(50), nullable=False)
    external_id = Column(String(255), nullable=True)
    action_item_index = Column(Integer, nullable=True)
    status = Column(String(30), default="pending")
    last_error = Column(Text, nullable=True)
    synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    meeting = relationship("Meeting", back_populates="task_syncs")


# ─────────────────────────────────────────────
# Audit Log
# ─────────────────────────────────────────────
class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(String(36), primary_key=True, default=_uuid)
    tenant_id = Column(String(36), nullable=True)
    user_id = Column(String(36), nullable=True)
    action = Column(String(100), nullable=False)
    resource_type = Column(String(50), nullable=True)
    resource_id = Column(String(100), nullable=True)
    details = Column(JSON, nullable=True)
    ip_address = Column(String(45), nullable=True)
    created_at = Column(DateTime, default=_utcnow)
