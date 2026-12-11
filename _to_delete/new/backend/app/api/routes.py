"""REST API used by the web app and the mobile app."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import schemas as S
from app.api.deps import client_ip, current_user, require_admin, tutor_rate_limit
from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db.models import Payment, Question, QuizSession, User
from app.db.session import get_db
from app.llm import get_router
from app.services import auth, entitlements, payments, quiz, tutor

router = APIRouter()


# =============================================================== auth
@router.post("/auth/request-code", response_model=S.RequestCodeOut, tags=["auth"])
async def request_code(body: S.RequestCodeIn, request: Request, db: AsyncSession = Depends(get_db)):
    """Send a one-time sign-in code to a phone number (WhatsApp or SMS)."""
    phone = await auth.request_code(db, body.phone, client_ip(request))
    return S.RequestCodeOut(phone=phone, expires_in=get_settings().otp_ttl_seconds)


@router.post("/auth/verify-code", response_model=S.TokensOut, tags=["auth"])
async def verify_code(body: S.VerifyCodeIn, request: Request, db: AsyncSession = Depends(get_db)):
    """Exchange the code for access + refresh tokens. Creates the account on first sign-in."""
    pair = await auth.verify_code(db, body.phone, body.code, request.headers.get("user-agent"))
    return _tokens(pair)


@router.post("/auth/refresh", response_model=S.TokensOut, tags=["auth"])
async def refresh(body: S.RefreshIn, request: Request, db: AsyncSession = Depends(get_db)):
    return _tokens(await auth.refresh(db, body.refresh_token, request.headers.get("user-agent")))


@router.post("/auth/logout", status_code=204, tags=["auth"])
async def logout(body: S.RefreshIn, db: AsyncSession = Depends(get_db)):
    await auth.logout(db, body.refresh_token)


def _tokens(pair: auth.TokenPair) -> S.TokensOut:
    return S.TokensOut(access_token=pair.access_token, refresh_token=pair.refresh_token,
                       expires_in=pair.expires_in, user=S.UserOut.model_validate(pair.user))


# =============================================================== me
@router.get("/me", response_model=S.UserOut, tags=["me"])
async def me(user: User = Depends(current_user)):
    return user


@router.patch("/me", response_model=S.UserOut, tags=["me"])
async def update_me(body: S.UpdateMeIn, user: User = Depends(current_user)):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(user, k, v)
    return user


@router.get("/me/usage", response_model=S.UsageOut, tags=["me"])
async def my_usage(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return S.UsageOut(**vars(await entitlements.usage(db, user)))


@router.get("/me/progress", tags=["me"])
async def my_progress(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await quiz.progress(db, user)


# =============================================================== quiz
@router.get("/topics", response_model=list[S.TopicOut], tags=["quiz"])
async def topics(db: AsyncSession = Depends(get_db)):
    counts = dict((await db.execute(select(Question.topic, func.count()).where(quiz.serve_filter())
                                    .group_by(Question.topic))).all())
    return [S.TopicOut(id=k, label=v, questions=counts.get(k, 0)) for k, v in quiz.TOPIC_LABELS.items()]


@router.post("/quizzes", response_model=S.SessionOut, status_code=201, tags=["quiz"])
async def start_quiz(body: S.StartQuizIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    session = await quiz.start_session(db, user, mode=body.mode, topic=body.topic, count=body.count,
                                       channel=body.channel)
    return await _session_out(db, session)


@router.get("/quizzes", tags=["quiz"])
async def list_quizzes(limit: int = 20, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(QuizSession).where(QuizSession.user_id == user.id)
                             .order_by(QuizSession.created_at.desc()).limit(min(limit, 100)))).scalars()
    return [{"id": s.id, "mode": s.mode, "topic": s.topic, "score": s.score, "total": s.total,
             "passed": s.passed, "started_at": s.created_at, "finished_at": s.finished_at} for s in rows]


@router.get("/quizzes/{session_id}", response_model=S.SessionOut, tags=["quiz"])
async def get_quiz(session_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await _session_out(db, await quiz.get_session(db, user, session_id))


@router.post("/quizzes/{session_id}/answers", response_model=S.AnswerOut, tags=["quiz"])
async def answer_question(session_id: str, body: S.AnswerIn, user: User = Depends(current_user),
                          db: AsyncSession = Depends(get_db)):
    session = await quiz.get_session(db, user, session_id)
    out = await quiz.answer(db, user, session, body.question_id, body.chosen_index, body.time_ms)
    nxt = None
    if out.next_question_id:
        nxt = S.QuestionOut(**quiz.question_public(await db.get(Question, out.next_question_id)))
    return S.AnswerOut(correct=out.correct, correct_index=out.correct_index, explanation=out.explanation,
                       finished=out.finished, next_question=nxt)


@router.post("/quizzes/{session_id}/finish", tags=["quiz"])
async def finish_quiz(session_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """End a quiz early (unanswered questions count as wrong) and get the results."""
    session = await quiz.get_session(db, user, session_id)
    await quiz.finish(db, session)
    return await quiz.results(db, session)


@router.get("/quizzes/{session_id}/results", tags=["quiz"])
async def quiz_results(session_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    session = await quiz.get_session(db, user, session_id)
    if session.finished_at is None:
        raise AppError("Finish the quiz to see the results.", code="quiz_in_progress", status_code=409)
    return await quiz.results(db, session)


async def _session_out(db: AsyncSession, session: QuizSession) -> S.SessionOut:
    nxt = quiz.next_question_id(session) if session.finished_at is None else None
    current = S.QuestionOut(**quiz.question_public(await db.get(Question, nxt))) if nxt else None
    hide_score = session.mode == "mock" and session.finished_at is None
    return S.SessionOut(id=session.id, mode=session.mode, topic=session.topic, total=session.total,
                        answered=len(session.answers), score=None if hide_score else session.score,
                        started_at=session.created_at, expires_at=session.expires_at,
                        finished_at=session.finished_at, passed=session.passed, current_question=current)


# =============================================================== tutor
@router.post("/tutor/ask", response_model=S.TutorOut, tags=["tutor"])
async def ask(body: S.AskIn, user: User = Depends(tutor_rate_limit), db: AsyncSession = Depends(get_db)):
    """Ask a question about the road rules. Answers come only from the highway code."""
    await entitlements.require_tutor_quota(db, user)
    res = await tutor.ask(db, user, body.question, channel="app", history=body.history)
    return S.TutorOut(answer=res.answer, status=res.status, sources=res.sources, message_id=res.message_id)


@router.post("/tutor/explain", response_model=S.TutorOut, tags=["tutor"])
async def explain(body: S.ExplainIn, user: User = Depends(tutor_rate_limit), db: AsyncSession = Depends(get_db)):
    """Explain the answer to a question the learner has already answered."""
    q = await db.get(Question, body.question_id)
    if q is None:
        raise NotFound("Question not found.")
    from app.db.models import QuizAnswer

    answered = await db.scalar(select(func.count()).select_from(QuizAnswer)
                               .where(QuizAnswer.user_id == user.id, QuizAnswer.question_id == q.id))
    if not answered:
        raise AppError("Answer the question first.", code="not_answered", status_code=409)
    if not (q.explanation or q.ai_explanation):
        await entitlements.require_tutor_quota(db, user)
    res = await tutor.explain(db, user, q, body.chosen_index)
    return S.TutorOut(answer=res.answer, status=res.status, sources=res.sources, message_id=res.message_id)


# =============================================================== payments
@router.get("/plans", tags=["payments"])
async def plans():
    return [{"id": k, **v} for k, v in get_settings().plans.items()]


@router.post("/payments", response_model=S.PaymentOut, status_code=201, tags=["payments"])
async def create_payment(body: S.CreatePaymentIn, user: User = Depends(current_user),
                         db: AsyncSession = Depends(get_db)):
    phone = None
    if body.phone:
        from app.core.security import normalize_phone

        phone = normalize_phone(body.phone)
    p = await payments.create_payment(db, user, body.plan, body.method, phone)
    return _payment_out(p)


@router.get("/payments/{payment_id}", response_model=S.PaymentOut, tags=["payments"])
async def get_payment(payment_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    p = await db.get(Payment, payment_id)
    if p is None or p.user_id != user.id:
        raise NotFound("Payment not found.")
    if p.status == "sent":
        await payments.refresh_status(db, p)
    return _payment_out(p)


@router.post("/payments/paynow/result", include_in_schema=False)
async def paynow_result(request: Request, db: AsyncSession = Depends(get_db)):
    """Paynow posts payment status updates here (signed with the integration key)."""
    await payments.handle_result_callback(db, (await request.body()).decode())
    return {"ok": True}


def _payment_out(p: Payment) -> S.PaymentOut:
    return S.PaymentOut(id=p.id, reference=p.reference, plan=p.plan, amount=p.amount, currency=p.currency,
                        status=p.status, **payments.instructions(p))


# =============================================================== admin
admin = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@admin.get("/questions", response_model=list[S.QuestionAdminOut])
async def admin_questions(status: str | None = None, needs_review: bool | None = None, topic: str | None = None,
                          offset: int = 0, limit: int = 50, db: AsyncSession = Depends(get_db)):
    stmt = select(Question).order_by(Question.id)
    if status:
        stmt = stmt.where(Question.status == status)
    if needs_review is not None:
        stmt = stmt.where(Question.needs_review == needs_review)
    if topic:
        stmt = stmt.where(Question.topic == topic)
    return (await db.execute(stmt.offset(offset).limit(min(limit, 200)))).scalars().all()


@admin.patch("/questions/{question_id}", response_model=S.QuestionAdminOut)
async def admin_update_question(question_id: str, body: S.QuestionUpdateIn, db: AsyncSession = Depends(get_db)):
    q = await db.get(Question, question_id)
    if q is None:
        raise NotFound("Question not found.")
    changes = body.model_dump(exclude_unset=True)
    options = changes.get("options", q.options)
    answer_index = changes.get("answer_index", q.answer_index)
    if answer_index is not None and answer_index >= len(options):
        raise AppError("answer_index is out of range for the options.", code="invalid_answer", status_code=422)
    if "topic" in changes and changes["topic"] not in quiz.TOPIC_LABELS:
        raise AppError("Unknown topic.", code="invalid_topic", status_code=422)
    for k, v in changes.items():
        setattr(q, k, v)
    if {"text", "options", "answer_index"} & changes.keys():
        q.ai_explanation = None  # the cached explanation may no longer fit
    q.source = {**(q.source or {}), "reviewed": True}  # protect admin edits from re-imports
    return q


@admin.get("/stats")
async def admin_stats(db: AsyncSession = Depends(get_db)):
    from app.db.models import KnowledgeChunk, TutorMessage

    async def count(model, *where):
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    cost = await db.scalar(select(func.coalesce(func.sum(TutorMessage.cost_usd), 0)))
    return {
        "users": await count(User),
        "users_with_pass": await count(User, User.plan_expires_at.is_not(None)),
        "questions_active": await count(Question, quiz.serve_filter()),
        "questions_draft": await count(Question, Question.status == "draft"),
        "quizzes": await count(QuizSession),
        "tutor_messages": await count(TutorMessage),
        "ai_cost_usd": float(cost or 0),
        "knowledge_chunks": await count(KnowledgeChunk),
        "payments_paid": await count(Payment, Payment.status == "paid"),
    }


@admin.get("/models")
async def admin_models():
    """Which AI models each role will use, and why any are skipped (no secrets shown)."""
    return get_router().registry.describe()
