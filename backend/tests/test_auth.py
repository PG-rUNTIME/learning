from app.core.security import normalize_phone


def test_phone_normalisation():
    assert normalize_phone("0771 234 567") == "263771234567"
    assert normalize_phone("+263 77 123 4567") == "263771234567"
    assert normalize_phone("00263771234567") == "263771234567"


async def test_sign_in_and_me(client, auth):
    headers, phone, tokens = auth
    r = await client.get("/v1/me", headers=headers)
    assert r.status_code == 200 and r.json()["phone"] == phone
    assert (await client.get("/v1/me")).status_code == 401


async def test_wrong_code_is_rejected_and_locks_after_max_attempts(client, monkeypatch):
    codes = {}

    async def capture(phone, code):
        codes[phone] = code

    monkeypatch.setattr("app.services.auth.send_otp", capture)
    r = await client.post("/v1/auth/request-code", json={"phone": "0779000001"})
    phone = r.json()["phone"]
    wrong = "000000" if codes[phone] != "000000" else "111111"
    for _ in range(5):
        r = await client.post("/v1/auth/verify-code", json={"phone": phone, "code": wrong})
        assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_code"
    # even the right code no longer works after too many attempts
    r = await client.post("/v1/auth/verify-code", json={"phone": phone, "code": codes[phone]})
    assert r.status_code == 401


async def test_refresh_rotates_and_detects_reuse(client, auth, monkeypatch):
    _, _, tokens = auth
    r = await client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200
    new = r.json()
    # a parallel request reusing the old token within seconds still works (browser race)
    r = await client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200
    # ...but reuse after the grace window is treated as theft
    monkeypatch.setattr("app.services.auth.REUSE_GRACE_SECONDS", -1)
    # using the old refresh token again is treated as theft: all sessions end
    r = await client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401 and r.json()["error"]["code"] == "token_reused"
    r = await client.post("/v1/auth/refresh", json={"refresh_token": new["refresh_token"]})
    assert r.status_code == 401


async def test_otp_rate_limit(client, monkeypatch):
    async def noop(phone, code):
        return None

    monkeypatch.setattr("app.services.auth.send_otp", noop)
    statuses = [(await client.post("/v1/auth/request-code", json={"phone": "0779000099"})).status_code
                for _ in range(6)]
    assert statuses[:5] == [200] * 5 and statuses[5] == 429
