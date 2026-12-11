import itertools
import time

import jwt

from app.services import google_auth
from app.services.passwords import hash_password, verify_password

_n = itertools.count(1)
GOOD = "green robot 42"


def _email(prefix="learner"):
    return f"{prefix}{next(_n)}@example.com"


async def _register(client, email, password=GOOD, name="Rudo Chari"):
    return await client.post("/v1/auth/register", json={"email": email, "password": password, "name": name})


async def _login(client, email, password=GOOD):
    return await client.post("/v1/auth/login", json={"email": email, "password": password})


def test_hashes_are_argon2id_and_verify():
    h = hash_password(GOOD)
    assert h.startswith("$argon2id$")
    assert verify_password(GOOD, h) == (True, False)
    assert verify_password("wrong", h)[0] is False
    assert verify_password(GOOD, None)[0] is False  # unknown account: still runs a hash for equal timing


async def test_register_then_sign_in(client):
    email = _email()
    r = await _register(client, email.upper())
    assert r.status_code == 201, r.text
    user = r.json()["user"]
    assert user["email"] == email and user["has_password"] is True and user["name"] == "Rudo Chari"
    assert user["is_admin"] is False
    r = await _login(client, f"  {email.upper()} ")
    assert r.status_code == 200
    tok = r.json()["access_token"]
    me = await client.get("/v1/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.json()["email"] == email
    q = await client.post("/v1/quizzes", json={"mode": "practice", "count": 2}, headers={"Authorization": f"Bearer {tok}"})
    assert q.status_code == 201


async def test_duplicate_email_is_refused(client):
    email = _email()
    assert (await _register(client, email)).status_code == 201
    r = await _register(client, email, password="another good one")
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"


async def test_wrong_password_and_unknown_email_look_the_same(client):
    email = _email()
    await _register(client, email)
    a = await _login(client, email, "not my password")
    b = await _login(client, _email("nobody"), "not my password")
    assert a.status_code == b.status_code == 401
    assert a.json()["error"]["message"] == b.json()["error"]["message"] == "Wrong email or password."


async def test_password_rules(client):
    for pw, why in [("short", "at least"), ("password123", "too easy"), ("aaaaaaaaaa", "too easy")]:
        r = await _register(client, _email(), pw)
        assert r.status_code == 422 and why in r.json()["error"]["message"], pw
    email = _email("samepass")
    r = await _register(client, email, email.split("@")[0])
    assert r.status_code == 422
    r = await client.post("/v1/auth/register", json={"email": "not-an-email", "password": GOOD})
    assert r.status_code == 422


async def test_login_is_rate_limited_per_account(client):
    email = _email()
    await _register(client, email)
    codes = [(await _login(client, email, "wrong guess")).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    # even the right password is blocked until the window passes
    assert (await _login(client, email)).status_code == 429


async def test_change_password_signs_out_other_sessions(client):
    email = _email()
    first = (await _register(client, email)).json()
    other_device = (await _login(client, email)).json()
    h = {"Authorization": f"Bearer {first['access_token']}"}
    r = await client.post("/v1/auth/password", json={"current_password": "wrong", "new_password": "new phrase 77"},
                          headers=h)
    assert r.status_code == 401
    r = await client.post("/v1/auth/password", json={"current_password": GOOD, "new_password": "new phrase 77"},
                          headers=h)
    assert r.status_code == 200
    # the other device's session is ended; old password no longer works; new one does
    assert (await client.post("/v1/auth/refresh", json={"refresh_token": other_device["refresh_token"]})).status_code == 401
    assert (await _login(client, email)).status_code == 401
    assert (await _login(client, email, "new phrase 77")).status_code == 200


async def test_sign_in_methods_and_switch_off(client, monkeypatch):
    r = await client.get("/v1/auth/methods")
    assert r.json()["password"] is True
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "password_login_enabled", False)
    assert (await _login(client, "x@example.com")).status_code == 404


async def test_admin_emails_do_not_apply_to_password_accounts(client, monkeypatch):
    # Without email verification anyone could register an admin's address, so ADMIN_EMAILS only
    # applies to Google sign-ins. Password accounts are made admin with `llb make-admin`.
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "admin_emails", ["owner@example.com"])
    r = await _register(client, "owner@example.com")
    assert r.status_code == 201 and r.json()["user"]["is_admin"] is False


async def test_google_owner_takes_back_an_email_someone_else_registered(client, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class Jwks:
        def get_signing_key_from_jwt(self, token):
            class K:
                pass

            k = K()
            k.key = key.public_key()
            return k

    monkeypatch.setattr(google_auth, "_jwks_client", lambda: Jwks())
    email = "victim@gmail.com"
    squatter = (await _register(client, email)).json()  # registered by someone who doesn't own the inbox
    now = int(time.time())
    token = jwt.encode({"iss": "accounts.google.com", "aud": "test-client.apps.googleusercontent.com", "sub": "real-owner",
                        "email": email, "email_verified": True, "iat": now, "exp": now + 600}, key, algorithm="RS256")
    r = await client.post("/v1/auth/google", json={"id_token": token})
    assert r.status_code == 200 and r.json()["user"]["email_verified"] is True
    assert r.json()["user"]["has_password"] is False  # the squatter's password was removed
    assert r.json()["user"]["has_google"] is True
    assert (await _login(client, email)).status_code == 401
    assert (await client.post("/v1/auth/refresh", json={"refresh_token": squatter["refresh_token"]})).status_code == 401


async def test_web_app_can_pass_the_learners_ip_only_with_the_secret(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "web_proxy_secret", "s3cret-value")
    seen = []
    from app.services import auth as auth_service

    real = auth_service.get_limiter

    class Spy:
        async def enforce(self, key, *a, **k):
            seen.append(key)

    monkeypatch.setattr(auth_service, "get_limiter", lambda: Spy())
    await client.post("/v1/auth/login", json={"email": "a@example.com", "password": "x"},
                      headers={"x-web-proxy-secret": "s3cret-value", "x-client-ip": "41.1.2.3"})
    await client.post("/v1/auth/login", json={"email": "a@example.com", "password": "x"},
                      headers={"x-web-proxy-secret": "wrong", "x-client-ip": "9.9.9.9"})
    assert "login:ip:41.1.2.3" in seen and "login:ip:9.9.9.9" not in seen
    assert real is not None
