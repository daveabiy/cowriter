"""Mocked tests for ChatGPT plan sign-in and inference. No network, no live account."""
import io
import json
import os
import stat
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

import chatgpt_auth as ca
import server

crypto = pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
NUMS = KEY.public_key().public_numbers()


def _int_b64(n):
    return ca.b64url(n.to_bytes((n.bit_length() + 7) // 8, "big"))


JWKS = {"keys": [{"kty": "RSA", "kid": "k1", "n": _int_b64(NUMS.n), "e": _int_b64(NUMS.e)}]}


def make_jwt(claims, kid="k1", alg="RS256", key=KEY):
    h = ca.b64url(json.dumps({"alg": alg, "kid": kid}).encode())
    p = ca.b64url(json.dumps(claims).encode())
    sig = key.sign(f"{h}.{p}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{h}.{p}.{ca.b64url(sig)}"


def good_claims(**kw):
    c = {"iss": ca.ISSUER, "aud": "client-123", "exp": time.time() + 600, "nonce": "N",
         "sub": "user-1", "email": "a@b.c"}
    c.update(kw)
    return c


# ---------------------------------------------------------------- id token
def test_valid_id_token():
    claims = ca.verify_id_token(make_jwt(good_claims()), client_id="client-123", nonce="N", jwks=JWKS)
    assert claims["sub"] == "user-1"


@pytest.mark.parametrize("override,code", [
    ({"iss": "https://evil"}, "invalid_id_token"),
    ({"aud": "other"}, "invalid_id_token"),
    ({"exp": 1}, "invalid_id_token"),
    ({"nonce": "X"}, "invalid_nonce"),
])
def test_id_token_claim_failures(override, code):
    with pytest.raises(ca.ChatGPTError) as ei:
        ca.verify_id_token(make_jwt(good_claims(**override)), client_id="client-123", nonce="N", jwks=JWKS)
    assert ei.value.code == code


def test_id_token_bad_signature_and_alg():
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(ca.ChatGPTError):
        ca.verify_id_token(make_jwt(good_claims(), key=other), client_id="client-123", nonce="N", jwks=JWKS)
    with pytest.raises(ca.ChatGPTError):
        ca.verify_id_token(make_jwt(good_claims(), alg="HS256"), client_id="client-123", nonce="N", jwks=JWKS)


# ---------------------------------------------------------------- URL / PKCE
def test_authorize_url_first_signin_and_reauth():
    first = urllib.parse.parse_qs(urllib.parse.urlparse(ca.build_authorize_url(
        client_id=ca.DYNAMIC_CLIENT, redirect_uri="http://127.0.0.1:1455/auth/callback", state="s", nonce="n",
        challenge="c", host_id="urn:uuid:x", new_registration=True)).query)
    assert first["client_id"] == [ca.DYNAMIC_CLIENT] and first["agent_name_hint"] == ["Cowriter"]
    assert first["code_challenge_method"] == ["S256"] and first["resource"] == [ca.RESOURCE]
    assert ca.SHARING_SCOPE in first["scope"][0]
    re_ = urllib.parse.parse_qs(urllib.parse.urlparse(ca.build_authorize_url(
        client_id="issued", redirect_uri="http://127.0.0.1:1455/auth/callback", state="s", nonce="n",
        challenge="c", host_id="urn:uuid:x", id_token_hint="IDT", login_hint="a@b.c")).query)
    assert re_["client_id"] == ["issued"] and "agent_name_hint" not in re_ and re_["id_token_hint"] == ["IDT"]
    assert first["redirect_uri"][0].startswith("http://127.0.0.1:")


def test_pkce():
    v, c = ca.pkce_pair()
    import hashlib
    assert c == ca.b64url(hashlib.sha256(v.encode()).digest()) and len(v) >= 43


# ---------------------------------------------------------------- storage
def test_storage_permissions_and_host_id_stable(tmp_path):
    store = ca.CredentialStore(tmp_path / "c")
    h = store.host_id()
    assert h.startswith("urn:uuid:") and store.host_id() == h
    store.save_profile({"id": "p1", "refresh_token": "r", "access_token": "a", "scopes": []})
    assert stat.S_IMODE((tmp_path / "c").stat().st_mode) == 0o700
    assert stat.S_IMODE((tmp_path / "c" / "profile-p1.json").stat().st_mode) == 0o600
    os.chmod(tmp_path / "c" / "profile-p1.json", 0o644)
    with pytest.raises(ca.ChatGPTError) as ei:
        store.load_profile("p1")
    assert ei.value.code == "insecure_permissions"
    with pytest.raises(ca.ChatGPTError):
        store.load_profile("../evil")
    assert "refresh_token" not in json.dumps(ca.public_profile({"id": "x", "refresh_token": "SECRET"}))


# ---------------------------------------------------------------- login flow
@pytest.fixture()
def mgr(tmp_path):
    return ca.ChatGPTManager(ca.CredentialStore(tmp_path / "c"), open_browser=lambda u: True)


def _start(mgr, **kw):
    # These three tests require a real loopback callback listener.
    from cowriter.doctor import check_port

    available, message = check_port(0)
    if not available:
        pytest.skip(message)
    info = mgr.start_login(launch_browser=False, preferred_port=0, **kw)
    return info, mgr._pending[info["login_id"]]


def _stub_token(monkeypatch, calls, scope=ca.SCOPES, issued="client-123"):
    def fake(url, **kw):
        calls.append((url, urllib.parse.parse_qs(kw.get("data", b"").decode())))
        if url == ca.TOKEN_URL:
            return {"access_token": "AT", "refresh_token": "RT", "token_type": "Bearer", "expires_in": 3600,
                    "scope": scope, "id_token": make_jwt(good_claims(aud=issued, nonce=calls_nonce[0]))}
        return {}
    calls_nonce = [None]
    monkeypatch.setattr(ca, "_http_json", fake)
    monkeypatch.setattr(ca, "fetch_jwks", lambda: JWKS)
    return calls_nonce


def test_full_login_and_listener(mgr, monkeypatch):
    calls = []
    nonce_box = _stub_token(monkeypatch, calls)
    info, entry = _start(mgr, new_profile=True)
    nonce_box[0] = entry["nonce"]
    assert info["redirect_uri"].startswith("http://127.0.0.1:") and info["redirect_uri"].endswith("/auth/callback")
    url = f"{info['redirect_uri']}?code=CODE&state={entry['state']}&client_id=client-123"
    urllib.request.urlopen(url, timeout=5).read()
    for _ in range(50):
        if mgr.login_status(info["login_id"]) != "waiting":
            break
        time.sleep(0.1)
    st = mgr.status()
    assert st["state"] == "usage_authorized" and st["account"]["email"] == "a@b.c"
    form = calls[-1][1]
    assert form["grant_type"] == ["authorization_code"] and form["client_id"] == ["client-123"]
    assert form["code_verifier"] and form["resource"] == [ca.RESOURCE] and "client_secret" not in form
    assert ca.DYNAMIC_CLIENT not in json.dumps(mgr.store.load_profile(st["account"]["id"]))
    assert "access_token" not in json.dumps(st) and "refresh_token" not in json.dumps(st)


def test_state_mismatch_denied_and_missing_scope(mgr, monkeypatch):
    calls = []
    nonce_box = _stub_token(monkeypatch, calls)
    _, entry = _start(mgr, new_profile=True)
    lid = next(iter(mgr._pending))
    with pytest.raises(ca.ChatGPTError) as ei:
        mgr.complete_login(lid, {"code": "c", "state": "WRONG", "client_id": "client-123"})
    assert ei.value.code == "invalid_state" and not calls
    with pytest.raises(ca.ChatGPTError) as ei:
        mgr.complete_login(lid, {"error": "access_denied", "state": entry["state"]})
    assert ei.value.code == "access_denied" and not calls
    with pytest.raises(ca.ChatGPTError) as ei:
        mgr.complete_login(lid, {"code": "c", "state": entry["state"], "client_id": ca.DYNAMIC_CLIENT})
    assert ei.value.code == "registration_incomplete"
    # identity only: scope not granted -> inference refused
    nonce_box[0] = entry["nonce"]
    _stub_token(monkeypatch, calls, scope="openid email")
    nonce_box2 = _stub_token(monkeypatch, calls, scope="openid email")
    nonce_box2[0] = entry["nonce"]
    mgr.complete_login(lid, {"code": "c", "state": entry["state"], "client_id": "client-123"})
    mgr._close_pending(lid)
    assert mgr.status()["state"] == "identity_only"
    with pytest.raises(ca.ChatGPTError) as ei:
        mgr.access_token()
    assert ei.value.code == "plan_usage_disabled"


def test_reauth_rejects_different_client(mgr, monkeypatch):
    mgr.store.save_profile({"id": "p", "client_id": "client-123", "id_token": "T", "email": "a@b.c",
                            "scopes": [], "refresh_token": "", "access_token": ""})
    info, entry = _start(mgr, profile_id="p")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(info["auth_url"]).query)
    assert q["client_id"] == ["client-123"] and "agent_name_hint" not in q
    with pytest.raises(ca.ChatGPTError) as ei:
        mgr.complete_login(info["login_id"], {"code": "c", "state": entry["state"], "client_id": "different"})
    assert ei.value.code == "client_mismatch"


# ---------------------------------------------------------------- refresh / logout
def _profile(mgr, **kw):
    p = {"id": "p", "client_id": "client-123", "refresh_token": "RT0", "access_token": "AT0",
         "scopes": ca.SCOPES.split(), "expires_at": time.time() + 3600}
    p.update(kw)
    mgr.store.save_profile(p)
    mgr.store.set_active("p")


def test_refresh_rotates_and_is_used_when_expired(mgr, monkeypatch):
    _profile(mgr, expires_at=time.time() + 5)
    seen = []

    def fake(url, **kw):
        seen.append(urllib.parse.parse_qs(kw["data"].decode()))
        return {"access_token": "AT1", "refresh_token": "RT1", "expires_in": 3600}
    monkeypatch.setattr(ca, "_http_json", fake)
    assert mgr.access_token() == "AT1"
    form = seen[0]
    assert form["grant_type"] == ["refresh_token"] and "scope" not in form and form["resource"] == [ca.RESOURCE]
    assert mgr.store.load_profile("p")["refresh_token"] == "RT1"
    assert mgr.access_token() == "AT1" and len(seen) == 1  # valid token: no extra refresh


def test_refresh_is_serialized(mgr, monkeypatch):
    _profile(mgr, expires_at=0)
    count = []

    def fake(url, **kw):
        count.append(1)
        time.sleep(0.2)
        return {"access_token": "AT1", "refresh_token": "RT1", "expires_in": 3600}
    monkeypatch.setattr(ca, "_http_json", fake)
    out = []
    ts = [threading.Thread(target=lambda: out.append(mgr.access_token())) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out == ["AT1"] * 4 and len(count) == 1


@pytest.mark.parametrize("code", sorted(ca.REFRESH_DEAD_CODES))
def test_refresh_dead_codes_require_reauth(mgr, monkeypatch, code):
    _profile(mgr, expires_at=0)

    def fake(url, **kw):
        raise ca.ChatGPTError(code, "no", 400)
    monkeypatch.setattr(ca, "_http_json", fake)
    with pytest.raises(ca.ChatGPTError) as ei:
        mgr.access_token()
    assert ei.value.code == "session_expired"
    st = mgr.status()
    assert st["state"] == "session_expired" and mgr.store.load_profile("p")["client_id"] == "client-123"


def test_logout_revokes_and_keeps_registration(mgr, monkeypatch):
    _profile(mgr)
    calls = []
    monkeypatch.setattr(ca, "_http_json", lambda url, **kw: calls.append((url, kw)) or {})
    assert mgr.logout()["revoked"] is True
    assert calls[0][0] == ca.REVOKE_URL
    p = mgr.store.load_profile("p")
    assert p["client_id"] == "client-123" and p["refresh_token"] == "" and p["access_token"] == ""
    _profile(mgr)
    monkeypatch.setattr(ca, "_http_json", lambda *a, **k: (_ for _ in ()).throw(ca.ChatGPTError("network", "x")))
    assert mgr.logout()["revoked"] is False
    assert mgr.store.load_profile("p")["refresh_token"] == ""  # cleared locally anyway


# ---------------------------------------------------------------- inference
class FakeResp:
    def __init__(self, lines):
        self.lines = [(ln + "\n").encode() for ln in lines]

    def __iter__(self):
        return iter(self.lines)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def sse(*events):
    out = []
    for e in events:
        out += [f"event: {e['type']}", "data: " + json.dumps(e), ""]
    return out


def patch_urlopen(monkeypatch, lines=None, http_error=None):
    captured = {}

    def fake(req, timeout=None):
        captured["req"] = req
        if http_error:
            raise urllib.error.HTTPError(req.full_url, http_error[0], "e", {}, io.BytesIO(http_error[1].encode()))
        return FakeResp(lines)
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return captured


def test_stream_success_request_shape(monkeypatch):
    cap = patch_urlopen(monkeypatch, sse(
        {"type": "response.output_text.delta", "delta": "Hel"},
        {"type": "response.output_text.delta", "delta": "lo"},
        {"type": "response.completed", "response": {}}))
    instr, items = ca.messages_to_responses([{"role": "system", "content": "SYS"}, {"role": "user", "content": "hi"}])
    assert ca.stream_response("AT", model="m", instructions=instr, input_items=items) == "Hello"
    body = json.loads(cap["req"].data)
    assert body["store"] is False and body["stream"] is True and body["instructions"] == "SYS"
    assert all(i["role"] != "system" for i in body["input"])
    for banned in ("temperature", "max_output_tokens", "top_p", "metadata", "user", "background",
                   "conversation", "previous_response_id"):
        assert banned not in body
    assert cap["req"].full_url == "https://api.openai.com/v1/responses"
    assert cap["req"].get_header("Authorization") == "Bearer AT"


def test_stream_without_completed_is_not_success(monkeypatch):
    patch_urlopen(monkeypatch, sse({"type": "response.output_text.delta", "delta": "partial"}))
    with pytest.raises(ca.ChatGPTError) as ei:
        ca.stream_response("AT", model="m", instructions="", input_items=[{"role": "user", "content": "x"}])
    assert ei.value.code == "interrupted"


def test_stream_midstream_limit_and_errors(monkeypatch):
    patch_urlopen(monkeypatch, sse({"type": "response.failed", "response": {"error": {
        "code": "subscription_sharing_usage_limit_exceeded", "message": "m"}}}))
    with pytest.raises(ca.ChatGPTError) as ei:
        ca.stream_response("AT", model="m", instructions="", input_items=[])
    assert ei.value.code == "usage_limit"
    for status, body, code in [
        (429, json.dumps({"error": {"code": "subscription_sharing_usage_limit_exceeded", "message": "x"}}), "usage_limit"),
        (403, json.dumps({"error": {"code": "subscription_sharing_user_not_eligible"}}), "not_eligible"),
        (503, json.dumps({"error": {"code": "subscription_sharing_usage_unavailable"}}), "usage_unavailable"),
        (400, json.dumps({"error": {"code": "subscription_sharing_unsupported_capability", "message": "nope"}}), "unsupported_capability"),
        (401, json.dumps({"detail": "bad"}), "session_expired"),
    ]:
        patch_urlopen(monkeypatch, http_error=(status, body))
        with pytest.raises(ca.ChatGPTError) as ei:
            ca.stream_response("AT", model="m", instructions="", input_items=[])
        assert ei.value.code == code and ei.value.status == status


def test_cancellation(monkeypatch):
    patch_urlopen(monkeypatch, sse({"type": "response.output_text.delta", "delta": "a"},
                                   {"type": "response.completed", "response": {}}))
    ev = threading.Event()
    ev.set()
    with pytest.raises(ca.ChatGPTError) as ei:
        ca.stream_response("AT", model="m", instructions="", input_items=[], cancel=ev)
    assert ei.value.code == "cancelled"


def test_list_models_filters_visibility(monkeypatch):
    monkeypatch.setattr(ca, "_http_json", lambda url, **kw: {"models": [
        {"slug": "a", "display_name": "A", "visibility": "list"},
        {"slug": "b", "display_name": "B", "visibility": "hide"}]})
    assert [m["slug"] for m in ca.list_models("AT")] == ["a"]


def test_list_models_accepts_openai_ids(monkeypatch):
    monkeypatch.setattr(ca, "_http_json", lambda url, **kw: {"data": [
        {"id": "gpt-4o-mini"}, {"slug": "gpt-4o-mini"},
        {"id": "gpt-4.1", "display_name": "GPT-4.1"},
        {"id": "internal", "visibility": "hide"}, {"id": None}]})
    assert ca.list_models("AT") == [
        {"slug": "gpt-4o-mini", "display_name": "gpt-4o-mini"},
        {"slug": "gpt-4.1", "display_name": "GPT-4.1"}]


# ---------------------------------------------------------------- server integration
def test_provider_registered_and_no_silent_fallback(tmp_path, monkeypatch):
    assert "chatgpt" in server.LLM_PROVIDERS and "local_vllm" in server.LLM_PROVIDERS
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server, "STATE_FILE", tmp_path / "review_state.json")
    m = ca.ChatGPTManager(ca.CredentialStore(tmp_path / "c"))
    monkeypatch.setattr(ca, "MANAGER", m)
    with server.state_transaction() as s:
        s.setdefault("llm_settings", {})["provider"] = "chatgpt"
    assert server.get_effective_llm_config()["base_url"] == ca.API_BASE
    called = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: called.append(1))
    with pytest.raises(RuntimeError, match="signed_out"):
        server.call_local_llm([{"role": "user", "content": "x"}])
    assert not called  # nothing was sent to any other provider


@pytest.mark.parametrize("saved_model", ["gpt-x", "qwen2.5:1.5b"])
def test_call_local_llm_uses_chatgpt(tmp_path, monkeypatch, saved_model):
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server, "STATE_FILE", tmp_path / "review_state.json")
    m = ca.ChatGPTManager(ca.CredentialStore(tmp_path / "c"))
    monkeypatch.setattr(ca, "MANAGER", m)
    _profile(m)
    with server.state_transaction() as s:
        s.setdefault("llm_settings", {})["provider"] = "chatgpt"
        s["llm_settings"]["chatgpt_model"] = saved_model
    monkeypatch.setattr(ca, "list_models", lambda token: [{"slug": "gpt-x"}])
    m.note_inference_error(ca.ChatGPTError("http_error", "Previous model failed"))
    seen = {}

    def fake_stream(token, **kw):
        seen.update(kw, token=token)
        return "answer <think>hidden</think>"
    monkeypatch.setattr(ca, "stream_response", fake_stream)
    out = server.call_local_llm([{"role": "system", "content": "S"}, {"role": "user", "content": "U"}],
                                temperature=0.1, max_tokens=5)
    assert out == "answer" and seen["model"] == "gpt-x" and seen["instructions"] == "S" and seen["token"] == "AT0"
    assert m.status()["error"] is None


def test_usage_limit_state_visible_and_logs_redacted(tmp_path, monkeypatch):
    m = ca.ChatGPTManager(ca.CredentialStore(tmp_path / "c"))
    _profile(m)
    m.note_inference_error(ca.ChatGPTError("subscription_sharing_usage_limit_exceeded", "limit"))
    assert m.status()["state"] == "usage_limit"
    txt = ca.redact("GET /cb?code=abc123&state=s id_token_hint=eyJhbGciOi.eyJzdWIiOiJ4fQ.sig refresh_token=zzz")
    assert "abc123" not in txt and "zzz" not in txt and "eyJhbGciOi" not in txt
