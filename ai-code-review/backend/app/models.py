from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    paste = "paste"
    upload = "upload"
    git = "git"
    webhook = "webhook"
    workspace = "workspace"


class ReviewStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class FindingStatus(str, Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"
    edited = "edited"


class Severity(str, Enum):
    critical = "严重"
    high = "一般"
    medium = "建议"

# Shared severity ordering (lower = more severe), used across tasks
SEVERITY_ORDER: dict[str, int] = {
    Severity.critical.value: 0,
    Severity.high.value: 1,
    Severity.medium.value: 2,
}


class Category(str, Enum):
    bug = "语法错误_逻辑错误_潜在Bug"
    security = "安全风险"
    performance = "性能问题"
    style = "代码规范_命名_可读性"
    maintainability = "可维护性_可扩展性"
    best_practice = "最佳实践"


class ChangeType(str, Enum):
    added = "added"
    modified = "modified"
    deleted = "deleted"
    renamed = "renamed"


# ─── File / Diff Models ────────────────────────────────────

class FileDiff(BaseModel):
    path: str
    old_path: Optional[str] = None
    change_type: ChangeType
    language: str
    diff_text: str
    source_lines: str
    insertions: int = 0
    deletions: int = 0


class CodeDiff(BaseModel):
    files: list[FileDiff]
    total_insertions: int = 0
    total_deletions: int = 0
    source: SourceType


# ─── Review Models ─────────────────────────────────────────

class ReviewFinding(BaseModel):
    """A single review finding from LLM output."""
    file_path: str
    line_start: int
    line_end: int
    severity: Severity
    category: Category
    title: str = Field(max_length=100)
    description: str = Field(max_length=1000)
    suggested_fix: Optional[str] = Field(default=None, max_length=10000)


class ReviewSet(BaseModel):
    """Complete review output for one diff/chunk."""
    thinking: str = Field(
        default="",
        description="Internal reasoning about the diff, step by step.",
        max_length=2000,
    )
    summary: str = Field(max_length=500)
    overall_score: int = Field(ge=1, le=10)
    findings: list[ReviewFinding]
    positive_observations: list[str] = Field(default_factory=list, max_length=20)


# ─── API Request / Response Models ─────────────────────────

class ReviewRequest(BaseModel):
    source_type: SourceType
    content: str = ""
    language: Optional[str] = None
    git_url: Optional[str] = None
    git_branch: Optional[str] = None
    filename: Optional[str] = None
    repo_path: str = ""
    parent_session_id: Optional[str] = None
    incremental: bool = False
    commit_hash: str = ""
    from_ref: str = ""
    to_ref: str = ""
    description: str = ""  # #2: user's problem description / context for the review
    model_preset: str = ""  # #5: empty = use server default, otherwise preset id
    context_file_ids: list[str] = []  # file IDs from POST /context-files
    selected_paths: list[str] = []  # #1: empty = all files, non-empty = only these paths


class GitTreeRequest(BaseModel):
    """Request to list files in a git repo without starting a review."""
    git_url: str
    git_branch: Optional[str] = None


class ReviewResponse(BaseModel):
    id: str
    status: ReviewStatus
    created_at: datetime


class FindingUpdate(BaseModel):
    status: FindingStatus
    human_note: Optional[str] = None
    edited_fix: Optional[str] = None


class FindingOut(BaseModel):
    id: str
    session_id: str
    file_path: str
    line_start: int
    line_end: int
    severity: str
    category: str
    title: str
    description: str
    suggested_fix: Optional[str]
    code_snippet: Optional[str] = None
    status: str
    human_note: Optional[str]
    created_at: datetime


class ReviewDetail(BaseModel):
    id: str
    source_type: SourceType
    status: ReviewStatus
    summary: Optional[str] = None
    overall_score: Optional[int] = None
    total_files: int = 0
    file_list: list[str] = []  # complete list of file paths reviewed
    total_findings: int = 0
    accepted: int = 0
    rejected: int = 0
    edited: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
    duration_ms: int = 0
    findings: list[FindingOut] = []
    created_at: datetime
    completed_at: Optional[datetime] = None
    parent_session_id: Optional[str] = None


class FindingPreview(BaseModel):
    """Lightweight finding for history list display."""
    severity: str
    category: str
    title: str
    file_path: str


class ReviewListItem(BaseModel):
    id: str
    source_type: SourceType
    status: ReviewStatus
    filename: Optional[str] = None
    total_findings: int
    accepted: int
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float
    created_at: datetime
    top_findings: list[FindingPreview] = []


class WebhookPayload(BaseModel):
    session_id: str
    status: str
    summary: str
    accepted_findings: list[FindingOut]
    metrics: dict


# ─── Rule Models ─────────────────────────────────────

class RuleIn(BaseModel):
    language: str = Field(min_length=1, max_length=32)
    rule_type: str = Field(min_length=1, max_length=32)
    severity: str = Field(min_length=1, max_length=16)
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    enabled: bool = True


class RuleOut(BaseModel):
    id: str
    language: str
    rule_type: str
    severity: str
    title: str
    description: Optional[str] = None
    enabled: bool
    source: str = "custom"
    created_at: datetime


# ─── Auth Models ─────────────────────────────────────

class UserRegister(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=4, max_length=128)


class UserLogin(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: str
    username: str
    role: str
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
