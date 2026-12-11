"""Request and response models (these also document the API in /docs)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RequestCodeIn(BaseModel):
    phone: str = Field(examples=["0771234567", "+263771234567"])


class RequestCodeOut(BaseModel):
    phone: str
    expires_in: int


class VerifyCodeIn(BaseModel):
    phone: str
    code: str = Field(min_length=4, max_length=10)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    name: str | None = Field(default=None, max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str | None = Field(default=None, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class GoogleSignInIn(BaseModel):
    id_token: str = Field(min_length=20, max_length=4096, description="The credential from Sign in with Google")


class RefreshIn(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    phone: str | None
    email: str | None
    avatar_url: str | None
    name: str | None
    language: str
    plan_expires_at: datetime | None
    is_admin: bool
    has_password: bool = False
    has_google: bool = False
    email_verified: bool = False


class TokensOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UpdateMeIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    language: str | None = Field(default=None, max_length=8)


class UsageOut(BaseModel):
    has_pass: bool
    plan_expires_at: datetime | None
    questions_today: int
    questions_limit: int | None
    tutor_today: int
    tutor_limit: int | None
    mock_tests_used: int
    mock_tests_limit: int | None


class TopicOut(BaseModel):
    id: str
    label: str
    questions: int


class StartQuizIn(BaseModel):
    mode: Literal["practice", "mock", "review", "section", "final"] = "practice"
    topic: str | None = None
    format: Literal["sign", "scenario", "text"] | None = None  # practice by question type
    lesson_id: str | None = Field(default=None, max_length=16)  # section quiz for one lesson...
    module_id: str | None = Field(default=None, max_length=16)  # ...or a whole module
    count: int | None = Field(default=None, ge=1, le=50)
    channel: Literal["app", "web"] = "app"


class QuestionOut(BaseModel):
    id: str
    text: str
    image_url: str | None
    options: list[str]
    topic: str
    format: str | None = None


class SessionOut(BaseModel):
    id: str
    mode: str
    topic: str | None
    scope: str | None = None
    total: int
    answered: int
    score: int | None  # hidden during mock tests
    started_at: datetime
    expires_at: datetime | None
    finished_at: datetime | None
    passed: bool | None
    current_question: QuestionOut | None


class AnswerIn(BaseModel):
    question_id: str
    chosen_index: int = Field(ge=0, le=5)
    time_ms: int | None = Field(default=None, ge=0, le=3_600_000)


class RuleOut(BaseModel):
    quote: str
    section: str | None


class AnswerOut(BaseModel):
    correct: bool | None
    correct_index: int | None
    explanation: str | None
    rule: RuleOut | None = None
    finished: bool
    next_question: QuestionOut | None


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[tuple[str, str]] = Field(default_factory=list, max_length=6)


class SourceOut(BaseModel):
    section: str | None
    page: int | None
    source: str
    excerpt: str
    score: float


class TutorOut(BaseModel):
    answer: str
    status: str
    sources: list[SourceOut]
    message_id: str | None


class ExplainIn(BaseModel):
    question_id: str
    chosen_index: int | None = None


class CreatePaymentIn(BaseModel):
    plan: str
    method: Literal["ecocash", "onemoney", "web"] = "ecocash"
    phone: str | None = None


class PaymentOut(BaseModel):
    id: str
    reference: str
    plan: str
    amount: str
    currency: str
    status: str
    redirect_url: str | None = None
    instructions: str | None = None


class QuestionAdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    test_number: int | None
    topic: str
    text: str
    image_path: str | None
    options: list[str]
    answer_index: int | None
    explanation: str | None
    status: str
    needs_review: bool
    review_notes: list
    duplicate_of: str | None
    image_url: str | None = None
    format: str | None = None
    lesson_id: str | None = None
    grounded_explanation: str | None = None
    grounded_quote: str | None = None
    grounded_section: str | None = None


class QuestionUpdateIn(BaseModel):
    text: str | None = None
    options: list[str] | None = Field(default=None, min_length=2, max_length=4)
    answer_index: int | None = Field(default=None, ge=0, le=3)
    topic: str | None = None
    explanation: str | None = None
    status: Literal["active", "draft", "retired"] | None = None
    needs_review: bool | None = None


class LessonDoneIn(BaseModel):
    check_score: int | None = Field(default=None, ge=0, le=20)
    check_total: int | None = Field(default=None, ge=0, le=20)


class PlanIn(BaseModel):
    test_date: date | None
    daily_minutes: int | None = Field(default=None, ge=5, le=240)
