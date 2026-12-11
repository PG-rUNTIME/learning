"""WhatsApp conversation logic: menus, quizzes with picture buttons, the tutor and payments.

Each incoming message is processed in its own transaction with the user's row locked,
so two quick taps from the same person can't corrupt their quiz state.
"""

from __future__ import annotations

import re
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.channels.whatsapp.client import WhatsAppClient, get_whatsapp_client
from app.core import metrics
from app.core.config import get_settings
from app.core.errors import AppError, PaymentRequired, ServiceUnavailable
from app.db.models import Question, User
from app.db.session import session_scope
from app.services import entitlements, payments, quiz, tutor
from app.services.auth import get_or_create_user

log = structlog.get_logger(__name__)
LETTERS = "ABCD"
GREETINGS = re.compile(r"^\s*(hi|hello|hey|menu|start|help|main menu|mhoro|makadii|sawubona|0)\s*[!.]*\s*$", re.I)


async def process_message(message: dict[str, Any], contact_name: str | None = None) -> None:
    """Entry point for one inbound WhatsApp message (called by the background worker)."""
    wa = get_whatsapp_client()
    phone = message["from"]
    kind = message.get("type")
    metrics.WHATSAPP_MESSAGES.labels(direction="in", kind=kind or "unknown").inc()
    async with session_scope() as db:
        user = await get_or_create_user(db, phone)
        user = await db.get(User, user.id, with_for_update=True)
        if contact_name and not user.name:
            user.name = contact_name[:120]
        conv = Conversation(db, wa, user)
        try:
            await wa.mark_read(message["id"])
            await conv.dispatch(message)
        except PaymentRequired as exc:
            await conv.upsell(exc.message)
        except ServiceUnavailable as exc:
            await wa.send_text(phone, exc.message)
        except AppError as exc:
            await wa.send_text(phone, exc.message)
            await conv.menu(intro=None)
        # state changes are committed by session_scope


class Conversation:
    def __init__(self, db: AsyncSession, wa: WhatsAppClient, user: User):
        self.db, self.wa, self.user, self.to = db, wa, user, user.phone

    # ---------------------------------------------------------------- state helpers
    @property
    def state(self) -> dict:
        return dict(self.user.whatsapp_state or {})

    def set_state(self, **changes) -> None:
        st = self.state
        st.update(changes)
        self.user.whatsapp_state = st  # reassign so the JSON change is saved

    # ---------------------------------------------------------------- routing
    async def dispatch(self, message: dict) -> None:
        kind = message.get("type")
        if kind == "interactive":
            inter = message["interactive"]
            reply = inter.get("button_reply") or inter.get("list_reply") or {}
            return await self.on_action(reply.get("id", ""))
        if kind == "button":  # quick-reply buttons on templates
            return await self.on_action(message["button"].get("payload", ""))
        if kind == "text":
            return await self.on_text(message["text"]["body"])
        await self.wa.send_text(self.to, "I can only read text messages for now. Type *menu* to see what I can do.")

    async def on_text(self, text: str) -> None:
        text = text.strip()
        if GREETINGS.match(text):
            return await self.menu()
        st = self.state
        # During a quiz, accept typed answers like "a", "B" or "2"
        if st.get("mode") == "quiz" and st.get("qid"):
            m = re.fullmatch(r"([a-dA-D]|[1-4])[).]?", text)
            if m:
                ch = m.group(1).upper()
                idx = LETTERS.index(ch) if ch in LETTERS else int(ch) - 1
                return await self.on_action(f"ans:{st['session_id']}:{st['qid']}:{idx}")
            if text.lower() in {"next", "n"}:
                return await self.on_action(f"next:{st['session_id']}")
        # Anything else is treated as a question for the tutor
        await self.ask_tutor(text)

    async def on_action(self, action: str) -> None:
        parts = action.split(":")
        head = parts[0]
        handlers = {
            "menu": lambda: self.menu(),
            "practice": self.choose_topic,
            "topic": lambda: self.start("practice", topic=None if parts[1] == "mixed" else parts[1]),
            "mock": lambda: self.start("mock"),
            "review": lambda: self.start("review"),
            "tutor": self.tutor_intro,
            "progress": self.show_progress,
            "plans": self.show_plans,
            "pay": lambda: self.pay(parts[1]),
            "ans": lambda: self.answer(parts[1], parts[2], int(parts[3])),
            "next": lambda: self.send_next(parts[1]),
            "explain": lambda: self.explain(parts[1], parts[2], int(parts[3]) if len(parts) > 3 else None),
        }
        handler = handlers.get(head)
        if handler is None:
            return await self.menu()
        await handler()

    # ---------------------------------------------------------------- menus
    async def menu(self, intro: str | None = "default") -> None:
        self.set_state(mode="menu", session_id=None, qid=None)
        name = f" {self.user.name.split()[0]}" if self.user.name else ""
        body = (f"Hi{name}! 🚗 I'll help you pass your learner's licence test.\n\nWhat would you like to do?"
                if intro == "default" else "What would you like to do next?")
        await self.wa.send_list(self.to, body, "Choose", [
            ("practice", "Practice questions", "Practise by topic, with instant feedback"),
            ("mock", "Mock test", f"{get_settings().mock_test_questions} timed questions, like the real test"),
            ("review", "Review mistakes", "Retry questions you got wrong"),
            ("tutor", "Ask the tutor", "Ask any question about the road rules"),
            ("progress", "My progress", "Scores and weak topics"),
            ("plans", "Get a pass", "Unlimited practice and mock tests"),
        ], section_title="Main menu")

    async def choose_topic(self) -> None:
        rows = [("topic:mixed", "Mixed topics", "A bit of everything")]
        rows += [(f"topic:{k}", v, "") for k, v in quiz.TOPIC_LABELS.items()]
        await self.wa.send_list(self.to, "Pick a topic to practise:", "Topics", rows, section_title="Topics")

    # ---------------------------------------------------------------- quiz
    async def start(self, mode: str, topic: str | None = None) -> None:
        session = await quiz.start_session(self.db, self.user, mode=mode, topic=topic, channel="whatsapp")
        self.set_state(mode="quiz", session_id=session.id, qid=None)
        if mode == "mock":
            s = get_settings()
            await self.wa.send_text(self.to, f"📝 Mock test: {session.total} questions, {s.mock_test_minutes} "
                                             f"minutes. You need {s.mock_test_pass_mark} correct to pass. Good luck!")
        await self.send_next(session.id)

    async def send_next(self, session_id: str) -> None:
        session = await quiz.get_session(self.db, self.user, session_id)
        if session.finished_at is not None:
            return await self.send_results(session)
        qid = quiz.next_question_id(session)
        if qid is None:
            await quiz.finish(self.db, session)
            return await self.send_results(session)
        q = await self.db.get(Question, qid)
        self.set_state(mode="quiz", session_id=session.id, qid=qid)
        number = len(session.answers) + 1
        options = "\n".join(f"*{LETTERS[i]}.* {o}" for i, o in enumerate(q.options))
        body = f"*Question {number} of {session.total}*\n\n{q.text}\n\n{options}"
        img = quiz.image_url(q.image_path)
        if len(q.options) <= 3:
            await self.wa.send_buttons(self.to, body,
                                       [(f"ans:{session.id}:{qid}:{i}", LETTERS[i]) for i in range(len(q.options))],
                                       image_url=img)
        else:  # lists can't carry pictures, so send the picture first
            if img:
                await self.wa.send_image(self.to, img)
            await self.wa.send_list(self.to, body, "Answer",
                                    [(f"ans:{session.id}:{qid}:{i}", LETTERS[i], o[:72])
                                     for i, o in enumerate(q.options)], section_title="Options")

    async def answer(self, session_id: str, qid: str, idx: int) -> None:
        session = await quiz.get_session(self.db, self.user, session_id)
        if session.finished_at is not None:
            return await self.send_results(session)
        if any(a.question_id == qid for a in session.answers):
            return  # double tap on an old button: ignore quietly
        outcome = await quiz.answer(self.db, self.user, session, qid, idx)
        if session.mode == "mock":
            return await (self.send_results(session) if outcome.finished else self.send_next(session.id))
        q = await self.db.get(Question, qid)
        right = f"*{LETTERS[q.answer_index]}. {q.options[q.answer_index]}*"
        text = "✅ Correct!" if outcome.correct else f"❌ Not quite. The answer is {right}."
        if outcome.explanation:
            text += f"\n\n{outcome.explanation}"
        buttons = [(f"next:{session.id}", "Results" if outcome.finished else "Next question")]
        if not outcome.explanation:
            buttons.append((f"explain:{session.id}:{qid}:{idx}", "Explain"))
        buttons.append(("menu", "Menu"))
        await self.wa.send_buttons(self.to, text, buttons)

    async def explain(self, session_id: str, qid: str, chosen: int | None) -> None:
        await entitlements.require_tutor_quota(self.db, self.user)
        q = await self.db.get(Question, qid)
        res = await tutor.explain(self.db, self.user, q, chosen, channel="whatsapp")
        await self.wa.send_buttons(self.to, f"💡 {res.answer}", [(f"next:{session_id}", "Next question"),
                                                                ("menu", "Menu")])

    async def send_results(self, session) -> None:
        r = await quiz.results(self.db, session)
        self.set_state(mode="menu", session_id=None, qid=None)
        lines = [f"🏁 You scored *{r['score']}/{r['total']}*."]
        if session.mode == "mock":
            lines.append("🎉 That's a PASS!" if r["passed"] else f"Not a pass yet (you need {r['pass_mark']}).")
        weak = sorted(r["by_topic"], key=lambda t: t["correct"] / t["total"])
        if weak and weak[0]["correct"] < weak[0]["total"]:
            lines.append(f"Work on: {weak[0]['label']}.")
        if session.mode == "mock":
            missed = [q for q in r["questions"] if not q["correct"]][:5]
            for q in missed:
                lines.append(f"\n• {q['text']}\n  Answer: {q['options'][q['correct_index']]}")
        await self.wa.send_buttons(self.to, "\n".join(lines)[:1000],
                                   [("review", "Review mistakes"), ("practice", "Practice more"), ("menu", "Menu")])

    # ---------------------------------------------------------------- tutor
    async def tutor_intro(self) -> None:
        self.set_state(mode="tutor", session_id=None, qid=None)
        await self.wa.send_text(self.to, "Ask me anything about the road rules, e.g. \"Who goes first at a "
                                         "four-way stop?\" Type *menu* to go back.")

    async def ask_tutor(self, text: str) -> None:
        await entitlements.require_tutor_quota(self.db, self.user)
        history = [tuple(h) for h in self.state.get("history", [])][-3:]
        res = await tutor.ask(self.db, self.user, text, channel="whatsapp", history=history)
        if res.status == "answered":
            self.set_state(mode="tutor", history=(history + [(text[:300], res.answer[:600])])[-3:])
        await self.wa.send_buttons(self.to, res.answer, [("practice", "Practice"), ("menu", "Menu")])

    # ---------------------------------------------------------------- progress & payments
    async def show_progress(self) -> None:
        p = await quiz.progress(self.db, self.user)
        if not p["answered"]:
            return await self.wa.send_buttons(self.to, "You haven't answered any questions yet. Let's start!",
                                              [("practice", "Practice"), ("mock", "Mock test")])
        lines = [f"📊 You've answered {p['answered']} questions ({round((p['accuracy'] or 0) * 100)}% correct).",
                 f"Seen {p['questions_seen']} of {p['questions_available']} questions."]
        for t in p["by_topic"]:
            lines.append(f"• {t['label']}: {round((t['accuracy'] or 0) * 100)}%")
        if p["mock_tests"]:
            last = p["mock_tests"][0]
            lines.append(f"Last mock test: {last['score']}/{last['total']} {'✅' if last['passed'] else '❌'}")
        if p["ready_for_test"]:
            lines.append("\n🎯 You've passed your last 3 mock tests. You look ready for the real thing!")
        await self.wa.send_buttons(self.to, "\n".join(lines), [("practice", "Practice"), ("menu", "Menu")])

    async def upsell(self, reason: str) -> None:
        await self.wa.send_buttons(self.to, reason, [("plans", "Get a pass"), ("menu", "Menu")])

    async def show_plans(self) -> None:
        u = await entitlements.usage(self.db, self.user)
        if u.has_pass:
            return await self.wa.send_buttons(self.to, f"You have a pass until {u.plan_expires_at:%d %b %Y}. "
                                                        "Enjoy unlimited practice!", [("menu", "Menu")])
        plans = get_settings().plans
        rows = [(f"pay:{k}", f"{p['label']}", f"{p.get('currency', 'USD')} {p['amount']} via EcoCash")
                for k, p in plans.items()]
        await self.wa.send_list(self.to, "Choose a pass. You'll get an EcoCash prompt on this number.",
                                "Passes", rows, section_title="Passes")

    async def pay(self, plan: str) -> None:
        payment = await payments.create_payment(self.db, self.user, plan, "ecocash")
        info = payments.instructions(payment)
        await self.wa.send_text(self.to, info.get("instructions") or
                                "📲 Check your phone and approve the EcoCash payment. "
                                "Your pass starts as soon as it's paid.")


async def find_user_by_phone(db: AsyncSession, phone: str) -> User | None:
    return (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
