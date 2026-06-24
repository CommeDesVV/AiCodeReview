import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String, Text, Boolean
from sqlalchemy.orm import relationship

from sqlalchemy import text

from app.database import Base


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=_new_id)
    username = Column(String(64), unique=True, nullable=False, index=True)
    hashed_password = Column(String(128), nullable=False)
    role = Column(String(16), default="user")  # admin | user
    created_at = Column(DateTime, default=_utcnow)

    reviews = relationship("ReviewSession", back_populates="user")


class ReviewSession(Base):
    __tablename__ = "review_sessions"

    id = Column(String, primary_key=True, default=_new_id)
    source_type = Column(String(16), nullable=False)
    status = Column(String(16), default="pending")
    filename = Column(String, nullable=True)
    summary = Column(Text, nullable=True)
    overall_score = Column(Integer, nullable=True)
    total_files = Column(Integer, default=0)
    file_list = Column(Text, nullable=True)  # JSON array of all file paths reviewed
    total_findings = Column(Integer, default=0)
    accepted = Column(Integer, default=0)
    rejected = Column(Integer, default=0)
    edited = Column(Integer, default=0)
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    cost = Column(Float, default=0.0)
    duration_ms = Column(Integer, default=0)
    webhook_url = Column(String, nullable=True)
    webhook_sent = Column(Boolean, default=False)
    request_payload = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    completed_at = Column(DateTime, nullable=True)
    parent_session_id = Column(String, ForeignKey("review_sessions.id"), nullable=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=True)

    __table_args__ = (Index("idx_session_status", "status"),)

    findings = relationship(
        "Finding",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="Finding.severity_order, Finding.created_at",
    )
    user = relationship("User", back_populates="reviews")


class Finding(Base):
    __tablename__ = "findings"

    id = Column(String, primary_key=True, default=_new_id)
    session_id = Column(String, ForeignKey("review_sessions.id"), nullable=False)
    file_path = Column(String, nullable=False)
    line_start = Column(Integer, default=0)
    line_end = Column(Integer, default=0)
    severity = Column(String(16), nullable=False)
    severity_order = Column(Integer, default=0)
    category = Column(String(32), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    suggested_fix = Column(Text, nullable=True)
    code_snippet = Column(Text, nullable=True)
    status = Column(String(16), default="pending")
    human_note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    session = relationship("ReviewSession", back_populates="findings")


class Rule(Base):
    __tablename__ = "rules"

    id = Column(String, primary_key=True, default=_new_id)
    language = Column(String(32), nullable=False)
    rule_type = Column(String(32), nullable=False)  # Bug / Vulnerability / Code Smell
    severity = Column(String(16), nullable=False)    # 严重 / 一般 / 建议
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    enabled = Column(Boolean, default=True, server_default=text("1"))
    source = Column(String(16), default="custom", server_default=text("'custom'"))   # "builtin" | "custom"
    created_at = Column(DateTime, default=_utcnow)


class IgnoredRule(Base):
    __tablename__ = "ignored_rules"

    id = Column(String, primary_key=True, default=_new_id)
    rule_name = Column(String(100), nullable=False)
    rule_type = Column(String(16), nullable=False)   # Bug / Vulnerability / Code Smell
    pattern = Column(String(200), nullable=False)     # regex pattern
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_utcnow)
