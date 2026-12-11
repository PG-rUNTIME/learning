import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="llb-test-"))
os.environ.update({
    "ENVIRONMENT": "test",
    # Set TEST_DATABASE_URL to run the suite against PostgreSQL (e.g. in CI).
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite+aiosqlite:///{_TMP / 'test.db'}"),
    "MEDIA_DIR": str(_TMP / "media"),
    "LOG_JSON": "false",
    "LOG_LEVEL": "WARNING",
    "JWT_SECRET": "test-secret-test-secret-test-secret-123",
    "ADMIN_API_KEY": "admin-test-key",
    "PUBLIC_BASE_URL": "https://api.example.test",
    "WHATSAPP_ENABLED": "true",
    "WHATSAPP_APP_SECRET": "wa-secret",
    "WHATSAPP_VERIFY_TOKEN": "wa-verify",
    "WHATSAPP_ACCESS_TOKEN": "wa-token",
    "WHATSAPP_PHONE_NUMBER_ID": "123",
    "PAYNOW_INTEGRATION_ID": "1201",
    "PAYNOW_INTEGRATION_KEY": "paynow-key",
    "PAYNOW_AUTH_EMAIL": "merchant@example.test",
    "RATE_LIMIT_PER_MINUTE": "10000",
    "PHONE_LOGIN_ENABLED": "true",
    "GOOGLE_CLIENT_IDS": "test-client.apps.googleusercontent.com",
    "ADMIN_EMAILS": "boss@gmail.com",
    "FREE_QUESTIONS_PER_DAY": "1000",
    "FREE_TUTOR_QUESTIONS_PER_DAY": "1000",
    "FREE_MOCK_TESTS_TOTAL": "100",
    "MOCK_TEST_QUESTIONS": "5",
    "MOCK_TEST_PASS_MARK": "4",
    **{f"LLM_ROLE_{r}": "fake" for r in ("TUTOR", "EXPLAIN", "QUERY_REWRITE", "GUARD", "EMBEDDING", "OCR")},
})
# Settings from the developer's shell (e.g. a local demo's MEDIA_BASE_URL) must not leak into tests.
for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "NVIDIA_API_KEY",
          "OLLAMA_BASE_URL", "REDIS_URL", "MEDIA_BASE_URL", "WEB_PROXY_SECRET",
          "TRUST_PROXY_HEADERS", "FREE_COURSE_MODULES", "PASSWORD_LOGIN_ENABLED"):
    os.environ.pop(k, None)

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.channels.whatsapp import client as wa_client  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, session_scope  # noqa: E402
from app.main import create_app  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


class FakeWhatsApp(wa_client.WhatsAppClient):
    """Records outgoing messages instead of calling Meta."""

    def __init__(self):
        self.sent: list[tuple[str, dict]] = []

    async def _message(self, to, body, kind):
        self.sent.append((kind, {"to": to, **body}))
        return {"messages": [{"id": "wamid.out"}]}

    async def mark_read(self, message_id):
        return None

    def last(self, kind=None):
        items = [b for k, b in self.sent if kind is None or k == kind]
        return items[-1] if items else None


@pytest.fixture(scope="session")
async def app():
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    from app.services.content import import_questions
    from app.services.knowledge import ingest

    async with session_scope() as db:
        await import_questions(db, FIXTURES / "questions.json")
        await ingest(db, FIXTURES / "highway_code_sample.md", source_name="highway_code")
    application = create_app()
    yield application


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def fake_wa():
    fake = FakeWhatsApp()
    wa_client.set_whatsapp_client(fake)
    yield fake
    wa_client.set_whatsapp_client(None)


_counter = iter(range(1000, 9999))


@pytest.fixture
async def auth(client, monkeypatch):
    """Sign in a fresh user; returns (headers, phone, tokens)."""
    codes = {}

    async def capture(phone, code):
        codes[phone] = code

    monkeypatch.setattr("app.services.auth.send_otp", capture)
    # Every test signs in from the same test client IP; start each one with a fresh per-IP budget.
    from app.core.ratelimit import reset_limiter

    reset_limiter()
    phone = f"07712{next(_counter):05d}"
    r = await client.post("/v1/auth/request-code", json={"phone": phone})
    assert r.status_code == 200, r.text
    norm = r.json()["phone"]
    r = await client.post("/v1/auth/verify-code", json={"phone": phone, "code": codes[norm]})
    assert r.status_code == 200, r.text
    tokens = r.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}, norm, tokens
