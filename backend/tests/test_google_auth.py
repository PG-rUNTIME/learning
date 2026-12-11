import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.services import google_auth

CLIENT_ID = "test-client.apps.googleusercontent.com"
GOOGLE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _FakeJwks:
    """Stands in for Google's public-key endpoint."""

    def get_signing_key_from_jwt(self, token):
        class K:
            key = GOOGLE_KEY.public_key()

        return K()


@pytest.fixture(autouse=True)
def fake_google(monkeypatch):
    monkeypatch.setattr(google_auth, "_jwks_client", lambda: _FakeJwks())


def google_token(email="learner@gmail.com", sub="1001", key=GOOGLE_KEY, **overrides):
    now = int(time.time())
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": sub, "email": email,
              "email_verified": True, "name": "Tendai Moyo", "picture": "https://lh3.googleusercontent.com/a/x",
              "iat": now, "exp": now + 3600, **overrides}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})


async def _sign_in(client, token):
    return await client.post("/v1/auth/google", json={"id_token": token})


async def test_google_sign_in_creates_and_reuses_account(client):
    r = await _sign_in(client, google_token(sub="2001", email="Chipo@Gmail.com"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"]["email"] == "chipo@gmail.com"
    assert body["user"]["phone"] is None and body["user"]["name"] == "Tendai Moyo"
    me = await client.get("/v1/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == "chipo@gmail.com"
    again = (await _sign_in(client, google_token(sub="2001", email="chipo@gmail.com"))).json()
    assert again["user"]["id"] == body["user"]["id"]


async def test_google_user_can_study(client):
    tok = (await _sign_in(client, google_token(sub="2002", email="study@gmail.com"))).json()["access_token"]
    r = await client.post("/v1/quizzes", json={"mode": "practice", "count": 2},
                          headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 201, r.text


async def test_admin_emails_become_admins(client):
    body = (await _sign_in(client, google_token(sub="2003", email="boss@gmail.com"))).json()
    assert body["user"]["is_admin"] is True
    r = await client.get("/v1/admin/stats", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert r.status_code == 200


@pytest.mark.parametrize("token,code", [
    (lambda: google_token(aud="someone-elses-app"), "invalid_google_token"),
    (lambda: google_token(iss="https://evil.example.com"), "invalid_google_token"),
    (lambda: google_token(exp=int(time.time()) - 600), "google_token_expired"),
    (lambda: google_token(email_verified=False), "email_not_verified"),
    (lambda: google_token(key=OTHER_KEY), "invalid_google_token"),  # not signed by Google
])
async def test_bad_google_tokens_are_rejected(client, token, code):
    r = await _sign_in(client, token())
    assert r.status_code == 401
    assert r.json()["error"]["code"] == code


async def test_domain_restriction(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "allowed_email_domains", ["gmail.com"])
    r = await _sign_in(client, google_token(sub="2004", email="teacher@school.ac.zw"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_domain_not_allowed"
    assert (await _sign_in(client, google_token(sub="2005", email="ok@gmail.com"))).status_code == 200


async def test_phone_sign_in_is_off_unless_enabled(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "phone_login_enabled", False)
    r = await client.post("/v1/auth/request-code", json={"phone": "0771234567"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "phone_login_disabled"


async def test_ecocash_payment_needs_a_number_for_google_users(client):
    tok = (await _sign_in(client, google_token(sub="2006", email="pay@gmail.com"))).json()["access_token"]
    r = await client.post("/v1/payments", json={"plan": "week", "method": "ecocash"},
                          headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "phone_required"
