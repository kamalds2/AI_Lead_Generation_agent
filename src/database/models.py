"""SQLAlchemy ORM models implementing Spec 1: Multi-Tenant Database Schema.
Works seamlessly across SQLite (local development) and PostgreSQL (production).
"""

from __future__ import annotations
import os
os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    ForeignKey,
    JSON,
    Text,
    Enum,
    Index
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"org_{uuid.uuid4().hex[:12]}")
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    webhook_secret: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    concurrency_limit: Mapped[int] = mapped_column(Integer, default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    # Relationships
    campaigns: Mapped[List["Campaign"]] = relationship("Campaign", back_populates="organization", cascade="all, delete-orphan")


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    goal_type: Mapped[str] = mapped_column(String(64), default="lead_qualification")
    config_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active")  # active | paused
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    # Relationships
    organization: Mapped["Organization"] = relationship("Organization", back_populates="campaigns")
    leads: Mapped[List["Lead"]] = relationship("Lead", back_populates="campaign", cascade="all, delete-orphan")
    call_logs: Mapped[List["CallLog"]] = relationship("CallLog", back_populates="campaign", cascade="all, delete-orphan")


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"lead_{uuid.uuid4().hex[:12]}")
    campaign_id: Mapped[str] = mapped_column(String(64), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    lead_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    call_status: Mapped[str] = mapped_column(String(32), default="pending")  # pending | in_progress | completed | busy | failed
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    next_call_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    # Relationships
    campaign: Mapped["Campaign"] = relationship("Campaign", back_populates="leads")
    call_logs: Mapped[List["CallLog"]] = relationship("CallLog", back_populates="lead", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_lead_campaign_status", "campaign_id", "call_status"),
        Index("idx_lead_phone", "phone_number"),
    )


class CallLog(Base):
    __tablename__ = "call_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"call_{uuid.uuid4().hex[:12]}")
    lead_id: Mapped[str] = mapped_column(String(64), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    campaign_id: Mapped[str] = mapped_column(String(64), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    telephony_sid: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    recording_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    transcript: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)  # Diarized turn-by-turn
    extracted_data: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)   # Captured fields
    qualification_result: Mapped[str] = mapped_column(String(64), default="pending")  # qualified | disqualified | voicemail | incomplete
    post_call_webhook_status: Mapped[str] = mapped_column(String(64), default="pending")  # success | failed | skipped
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    # Relationships
    lead: Mapped["Lead"] = relationship("Lead", back_populates="call_logs")
    campaign: Mapped["Campaign"] = relationship("Campaign", back_populates="call_logs")
