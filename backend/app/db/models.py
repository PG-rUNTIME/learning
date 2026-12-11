"""Database tables."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, JSONType, TimestampMixin, UTCDateTime, Vector, utcnow


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    # Web users sign in with Google (email); WhatsApp users are identified by phone. Either may be empty.
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)  # digits only, 263771234567
    email: Mapped[str | None] = mapped_column(String(254), unique=True, index=True)
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)  # Google's stable user id
    avatar_url: Mapped[str | None] = mapped_column(String(512))
    # True once Google has confirmed this person owns the email address
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    password_hash: Mapped[str | None] = mapped_column(String(255))  # Argon2id; empty for Google-only accounts
    name: Mapped[str | None] = mapped_column(String(120))
    language: Mapped[str] = mapped_column(String(8), default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    plan_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Study plan: the learner's VID test date and how long they can study each day.
    test_date: Mapped[date | None] = mapped_column(Date)
    daily_minutes: Mapped[int | None] = mapped_column(Integer)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Conversation state for the WhatsApp bot (current menu, active session ...)
    whatsapp_state: Mapped[dict] = mapped_column(JSONType, default=dict)

    @property
    def has_google(self) -> bool:
        return self.google_sub is not None

    @property
    def has_password(self) -> bool:
        return bool(self.password_hash)


class OtpCode(IdMixin, Base):
    __tablename__ = "otp_codes"

    phone: Mapped[str] = mapped_column(String(20), index=True)
    code_hash: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)


class RefreshToken(IdMixin, Base):
    """Refresh tokens are single-use: each refresh revokes the old one (rotation)."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # "rotated" (normal refresh; short reuse grace allowed) or "revoked" (sign-out, password change, theft)
    revoked_reason: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    user_agent: Mapped[str | None] = mapped_column(String(255))


class Question(TimestampMixin, Base):
    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # e.g. "q001", stable across imports
    test_number: Mapped[int | None] = mapped_column(Integer, index=True)
    topic: Mapped[str] = mapped_column(String(64), index=True, default="general_rules")
    text: Mapped[str] = mapped_column(Text)
    image_path: Mapped[str | None] = mapped_column(String(255))
    options: Mapped[list] = mapped_column(JSONType)
    answer_index: Mapped[int | None] = mapped_column(Integer)
    explanation: Mapped[str | None] = mapped_column(Text)  # curated explanation; AI is used only if empty
    ai_explanation: Mapped[str | None] = mapped_column(Text)  # cached AI explanation (regenerated if cleared)
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)  # active|draft|retired
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_notes: Mapped[list] = mapped_column(JSONType, default=list)
    source: Mapped[dict] = mapped_column(JSONType, default=dict)
    duplicate_of: Mapped[str | None] = mapped_column(String(32))
    # From `llb ground-questions`: what kind of question it is and where the highway code covers it.
    format: Mapped[str | None] = mapped_column(String(16), index=True)  # sign | scenario | text
    sign_id: Mapped[str | None] = mapped_column(String(80))
    lesson_id: Mapped[str | None] = mapped_column(String(16), index=True)
    grounded_explanation: Mapped[str | None] = mapped_column(Text)
    grounded_quote: Mapped[str | None] = mapped_column(Text)
    grounded_section: Mapped[str | None] = mapped_column(String(255))


class QuizSession(IdMixin, TimestampMixin, Base):
    __tablename__ = "quiz_sessions"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(16))  # practice | mock | review | section | final
    scope: Mapped[str | None] = mapped_column(String(64))  # e.g. "lesson:l0302", "module:m03", "format:sign"
    topic: Mapped[str | None] = mapped_column(String(64))
    channel: Mapped[str] = mapped_column(String(16), default="app")  # app | web | whatsapp
    question_ids: Mapped[list] = mapped_column(JSONType)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    score: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[bool | None] = mapped_column(Boolean)

    answers: Mapped[list[QuizAnswer]] = relationship(back_populates="session", cascade="all, delete-orphan",
                                                     lazy="selectin")

    __table_args__ = (Index("ix_quiz_sessions_user_created", "user_id", "created_at"),)


class QuizAnswer(IdMixin, Base):
    __tablename__ = "quiz_answers"

    session_id: Mapped[str] = mapped_column(ForeignKey("quiz_sessions.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"), index=True)
    chosen_index: Mapped[int] = mapped_column(Integer)
    correct: Mapped[bool] = mapped_column(Boolean)
    time_ms: Mapped[int | None] = mapped_column(Integer)
    answered_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)

    session: Mapped[QuizSession] = relationship(back_populates="answers")

    __table_args__ = (UniqueConstraint("session_id", "question_id", name="uq_answer_once"),)


class KnowledgeChunk(IdMixin, Base):
    """A searchable piece of the highway code (or other study material)."""

    __tablename__ = "knowledge_chunks"

    source: Mapped[str] = mapped_column(String(255), index=True)
    section: Mapped[str | None] = mapped_column(String(255))
    page: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding = mapped_column(Vector())
    embedding_model: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class TutorMessage(IdMixin, Base):
    __tablename__ = "tutor_messages"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(16), default="app")
    kind: Mapped[str] = mapped_column(String(16), default="ask")  # ask | explain
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))  # answered | off_topic | not_found | error
    sources: Mapped[list] = mapped_column(JSONType, default=list)
    model: Mapped[str | None] = mapped_column(String(64))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)


class Payment(IdMixin, TimestampMixin, Base):
    __tablename__ = "payments"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="paynow")
    plan: Mapped[str] = mapped_column(String(32))
    amount: Mapped[str] = mapped_column(String(16))
    currency: Mapped[str] = mapped_column(String(8))
    method: Mapped[str | None] = mapped_column(String(32))  # ecocash | onemoney | web
    reference: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(32), default="created", index=True)  # created|sent|paid|failed|cancelled
    poll_url: Mapped[str | None] = mapped_column(String(512))
    provider_reference: Mapped[str | None] = mapped_column(String(128))
    applied_at: Mapped[datetime | None] = mapped_column(UTCDateTime())  # when the pass was granted
    raw: Mapped[dict] = mapped_column(JSONType, default=dict)


class ProcessedEvent(Base):
    """Webhook/message ids already handled, so retries are not processed twice."""

    __tablename__ = "processed_events"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)


class CourseModule(Base):
    __tablename__ = "course_modules"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str | None] = mapped_column(Text)


class Lesson(TimestampMixin, Base):
    __tablename__ = "lessons"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    module_id: Mapped[str] = mapped_column(ForeignKey("course_modules.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str | None] = mapped_column(Text)
    sections: Mapped[list] = mapped_column(JSONType, default=list)  # highway code sections it teaches
    scenes: Mapped[list] = mapped_column(JSONType, default=list)  # the animated, narrated lesson
    checks: Mapped[list] = mapped_column(JSONType, default=list)  # quick-check questions
    flashcards: Mapped[list] = mapped_column(JSONType, default=list)
    seconds: Mapped[int] = mapped_column(Integer, default=0)  # length of the narrated lesson


class LessonProgress(IdMixin, Base):
    __tablename__ = "lesson_progress"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[str] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    check_score: Mapped[int | None] = mapped_column(Integer)
    check_total: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (UniqueConstraint("user_id", "lesson_id", name="uq_lesson_progress_user_lesson"),)


class RoadSign(Base):
    __tablename__ = "road_signs"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    code: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(16))  # regulatory | warning | guidance | signal
    image_path: Mapped[str] = mapped_column(String(255))
    page: Mapped[int | None] = mapped_column(Integer)
