# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sign in with ChatGPT (ChatGPT plan usage for open-source, locally run apps).

Written from OpenAI's public protocol documentation
(https://developers.openai.com/siwc/token-sharing-open-source). No code from the
OpenAI DevKit is used. Standard library only, except RS256 ID-token signature
verification, which needs the optional ``cryptography`` package.

Security properties:
* credentials live in a per-user directory outside the project, mode 0700/0600;
* tokens are never returned by any function meant for the web page;
* identity (ID token) and plan-usage permission are tracked separately: inference
  is allowed only when the granted scopes include ``chatgpt.tokens.use.direct``.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import re
import socketserver
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ISSUER = "https://auth.openai.com"
AUTHORIZE_URL = f"{ISSUER}/api/accounts/authorize"
TOKEN_URL = f"{ISSUER}/api/accounts/oauth/token"
REVOKE_URL = f"{ISSUER}/api/accounts/oauth/revoke"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"
RESOURCE = "https://api.openai.com/v1"
API_BASE = RESOURCE
USAGE_URL = "https://chatgpt.com/settings/usage"
APP_NAME = "Cowriter"
DYNAMIC_CLIENT = "dynamic_agent_client"
SHARING_SCOPE = "chatgpt.tokens.use.direct"
SCOPES = f"openid profile email offline_access resource.invoke {SHARING_SCOPE}"
PREFERRED_PORT = 1455
LOGIN_TTL = 600
REFRESH_MARGIN = 120  # seconds before expiry at which to refresh

REFRESH_DEAD_CODES = {
    "invalid_grant", "invalid_refresh_token", "token_expired",
    "refresh_token_expired", "refresh_token_invalidated", "refresh_token_reused",
}


class ChatGPTError(Exception):
    """Typed failure; ``code`` is stable for UI/state mapping."""

    def __init__(self, code: str, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.code = code
        self.status = status


# --------------------------------------------------------------------------- storage
def default_dir() -> Path:
    override = os.environ.get("COWRITER_CHATGPT_DIR")
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "cowriter" / "chatgpt"


class CredentialStore:
    """Per-user credential files: host id, profiles, active pointer."""

    def __init__(self, directory: Optional[Path] = None):
        self.dir = Path(directory) if directory else default_dir()
        self.lock = threading.RLock()

    def _ensure(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o700)

    def _check_private(self, path: Path) -> None:
        if os.name == "posix" and path.exists():
            if path.stat().st_mode & 0o077:
                raise ChatGPTError(
                    "insecure_permissions",
                    f"{path} is readable by other users; run: chmod 600 {path}",
                )

    def _write(self, path: Path, data: Dict[str, Any]) -> None:
        self._ensure()
        tmp = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.chmod(tmp, 0o600)
        tmp.replace(path)

    def _read(self, path: Path) -> Optional[Dict[str, Any]]:
        if not path.exists():
            return None
        self._check_private(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    # host id ---------------------------------------------------------------
    def host_id(self) -> str:
        with self.lock:
            path = self.dir / "chatgpt-host.json"
            data = self._read(path)
            if data and str(data.get("ext_agent_host_id", "")).startswith("urn:uuid:"):
                return data["ext_agent_host_id"]
            value = f"urn:uuid:{uuid.uuid4()}"
            self._write(path, {"ext_agent_host_id": value})
            return value

    def set_host_id_if_missing(self, value: str) -> None:
        with self.lock:
            if not (self.dir / "chatgpt-host.json").exists():
                self._write(self.dir / "chatgpt-host.json", {"ext_agent_host_id": value})

    # profiles --------------------------------------------------------------
    def _profile_path(self, profile_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+", profile_id):
            raise ChatGPTError("bad_profile", "Invalid profile id.")
        return self.dir / f"profile-{profile_id}.json"

    def save_profile(self, profile: Dict[str, Any]) -> None:
        with self.lock:
            self._write(self._profile_path(profile["id"]), profile)

    def load_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            return self._read(self._profile_path(profile_id))

    def delete_profile(self, profile_id: str) -> None:
        with self.lock:
            self._profile_path(profile_id).unlink(missing_ok=True)
            if self.active_id() == profile_id:
                (self.dir / "chatgpt-active.json").unlink(missing_ok=True)

    def list_profiles(self) -> List[Dict[str, Any]]:
        """Display info only; no credentials."""
        out = []
        with self.lock:
            if not self.dir.exists():
                return []
            for path in sorted(self.dir.glob("profile-*.json")):
                data = self._read(path)
                if data:
                    out.append(public_profile(data))
        return out

    def active_id(self) -> Optional[str]:
        data = self._read(self.dir / "chatgpt-active.json")
        return str(data["id"]) if data and data.get("id") else None

    def set_active(self, profile_id: Optional[str]) -> None:
        with self.lock:
            if profile_id is None:
                (self.dir / "chatgpt-active.json").unlink(missing_ok=True)
            else:
                self._write(self.dir / "chatgpt-active.json", {"id": profile_id})


def public_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    scopes = set(profile.get("scopes") or [])
    return {
        "id": profile.get("id"),
        "email": profile.get("email"),
        "name": profile.get("name"),
        "label": profile.get("label") or profile.get("email") or profile.get("id"),
        "connected": bool(profile.get("refresh_token") or profile.get("access_token")),
        "sharing": SHARING_SCOPE in scopes and bool(profile.get("access_token")),
        "expires_at": profile.get("expires_at"),
    }


# --------------------------------------------------------------------------- crypto helpers
def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def pkce_pair() -> Tuple[str, str]:
    verifier = b64url(os.urandom(48))
    return verifier, b64url(hashlib.sha256(verifier.encode("ascii")).digest())


def build_authorize_url(
    *, client_id: str, redirect_uri: str, state: str, nonce: str, challenge: str,
    host_id: str, id_token_hint: str = "", login_hint: str = "", new_registration: bool = False,
) -> str:
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": SCOPES,
        "resource": RESOURCE,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "ext_agent_host_id": host_id,
    }
    if new_registration:
        params["agent_name_hint"] = APP_NAME
    else:
        if id_token_hint:
            params["id_token_hint"] = id_token_hint
        if login_hint:
            params["login_hint"] = login_hint
    return AUTHORIZE_URL + "?" + urllib.parse.urlencode(params)


def redact(text: str) -> str:
    """Strip tokens, codes and hints from a string destined for logs."""
    text = re.sub(r"(id_token_hint|code|refresh_token|access_token|id_token|code_verifier)=[^&\s\"']+",
                  r"\1=<redacted>", text)
    return re.sub(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]*", "<jwt>", text)


def _http_json(
    url: str, *, data: Optional[bytes] = None, headers: Optional[Dict[str, str]] = None,
    method: str = "GET", timeout: float = 20.0,
) -> Dict[str, Any]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as he:
        body = he.read().decode("utf-8", errors="replace")
        code, message = "http_error", body[:300]
        try:
            parsed = json.loads(body)
            err = parsed.get("error")
            if isinstance(err, dict):
                code, message = err.get("code") or code, err.get("message") or message
            elif isinstance(err, str):
                code, message = err, parsed.get("error_description") or err
        except ValueError:
            pass
        raise ChatGPTError(str(code), redact(str(message)), he.code) from None
    except (urllib.error.URLError, OSError) as e:
        raise ChatGPTError("network", f"Network error: {e}") from None
    if not raw.strip():
        return {}
    try:
        data_out = json.loads(raw)
    except ValueError:
        raise ChatGPTError("bad_response", "Unexpected non-JSON response.") from None
    return data_out if isinstance(data_out, dict) else {"data": data_out}


_JWKS_CACHE: Dict[str, Any] = {"t": 0.0, "keys": None}


def fetch_jwks() -> Dict[str, Any]:
    if _JWKS_CACHE["keys"] and time.time() - _JWKS_CACHE["t"] < 3600:
        return _JWKS_CACHE["keys"]
    keys = _http_json(JWKS_URL, timeout=15)
    _JWKS_CACHE.update(t=time.time(), keys=keys)
    return keys


def verify_id_token(
    id_token: str, *, client_id: str, nonce: str,
    jwks: Optional[Dict[str, Any]] = None, now: Optional[float] = None,
) -> Dict[str, Any]:
    """Verify RS256 signature, issuer, audience, expiry and nonce; return claims."""
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
    except ImportError:
        raise ChatGPTError(
            "crypto_missing",
            "Install the optional package to verify ChatGPT sign-in: pip install cryptography",
        ) from None
    try:
        header_b64, payload_b64, sig_b64 = id_token.split(".")
        header = json.loads(b64url_decode(header_b64))
        claims = json.loads(b64url_decode(payload_b64))
        signature = b64url_decode(sig_b64)
    except Exception:
        raise ChatGPTError("invalid_id_token", "ChatGPT returned an unreadable identity token.") from None
    if header.get("alg") != "RS256":
        raise ChatGPTError("invalid_id_token", "Unsupported identity-token algorithm.")
    keys = (jwks if jwks is not None else fetch_jwks()).get("keys") or []
    candidates = [k for k in keys if k.get("kty") == "RSA" and (not header.get("kid") or k.get("kid") == header.get("kid"))]
    if not candidates:
        raise ChatGPTError("invalid_id_token", "No matching OpenAI signing key.")
    verified = False
    for jwk in candidates:
        try:
            numbers = rsa.RSAPublicNumbers(
                int.from_bytes(b64url_decode(jwk["e"]), "big"),
                int.from_bytes(b64url_decode(jwk["n"]), "big"),
            )
            numbers.public_key().verify(
                signature, f"{header_b64}.{payload_b64}".encode("ascii"),
                padding.PKCS1v15(), hashes.SHA256(),
            )
            verified = True
            break
        except (InvalidSignature, KeyError, ValueError):
            continue
    if not verified:
        raise ChatGPTError("invalid_id_token", "Identity token signature is invalid.")
    if claims.get("iss") != ISSUER:
        raise ChatGPTError("invalid_id_token", "Identity token issuer mismatch.")
    aud = claims.get("aud")
    if client_id not in (aud if isinstance(aud, list) else [aud]):
        raise ChatGPTError("invalid_id_token", "Identity token audience mismatch.")
    if float(claims.get("exp", 0)) <= (now if now is not None else time.time()):
        raise ChatGPTError("invalid_id_token", "Identity token has expired.")
    if claims.get("nonce") != nonce:
        raise ChatGPTError("invalid_nonce", "Identity token nonce mismatch.")
    if not claims.get("sub"):
        raise ChatGPTError("invalid_id_token", "Identity token has no subject.")
    return claims


def jwt_claims_unverified(token: str) -> Dict[str, Any]:
    try:
        return json.loads(b64url_decode(token.split(".")[1]))
    except Exception:
        return {}


# --------------------------------------------------------------------------- loopback listener
class _CallbackServer(socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


class CallbackListener:
    """One-shot loopback listener on 127.0.0.1 for /auth/callback."""

    def __init__(self, preferred_port: int = PREFERRED_PORT):
        self.result: Dict[str, str] = {}
        self.done = threading.Event()
        listener = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:  # never log URLs (contain codes)
                pass

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/auth/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                qs = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
                listener.result = qs
                body = (b"<html><body style='font-family:sans-serif'><h3>Cowriter</h3>"
                        b"<p>Sign-in received. You can close this tab and return to Cowriter.</p></body></html>")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                listener.done.set()

        self.server: Optional[_CallbackServer] = None
        for port in (preferred_port, 0):
            try:
                self.server = _CallbackServer(("127.0.0.1", port), Handler)
                break
            except OSError:
                continue
        if self.server is None:
            raise ChatGPTError("listener_failed", "Could not open a loopback callback port.")
        self.port = self.server.server_address[1]
        self.redirect_uri = f"http://127.0.0.1:{self.port}/auth/callback"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None


# --------------------------------------------------------------------------- manager
class ChatGPTManager:
    """Sign-in orchestration, token lifecycle and status. Holds no tokens in memory longer than needed."""

    def __init__(self, store: Optional[CredentialStore] = None,
                 open_browser: Callable[[str], Any] = webbrowser.open):
        self.store = store or CredentialStore()
        self.open_browser = open_browser
        self._pending: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._refresh_lock = threading.Lock()
        self._last_error: Optional[Dict[str, str]] = None

    # -- sign-in ------------------------------------------------------------
    def start_login(self, *, new_profile: bool = False, profile_id: Optional[str] = None,
                    launch_browser: bool = True, preferred_port: int = PREFERRED_PORT) -> Dict[str, Any]:
        profile = None
        if profile_id:
            profile = self.store.load_profile(profile_id)
            if not profile:
                raise ChatGPTError("bad_profile", "Unknown ChatGPT account.")
        elif not new_profile and self.store.active_id():
            profile = self.store.load_profile(self.store.active_id() or "")
        host_id = self.store.host_id()
        listener = CallbackListener(preferred_port)
        verifier, challenge = pkce_pair()
        state, nonce = b64url(os.urandom(24)), b64url(os.urandom(24))
        reuse = bool(profile and profile.get("client_id"))
        url = build_authorize_url(
            client_id=profile["client_id"] if reuse else DYNAMIC_CLIENT,
            redirect_uri=listener.redirect_uri, state=state, nonce=nonce, challenge=challenge,
            host_id=host_id, new_registration=not reuse,
            id_token_hint=(profile or {}).get("id_token", "") if reuse else "",
            login_hint=(profile or {}).get("email", "") if reuse else "",
        )
        login_id = b64url(os.urandom(12))
        now = time.time()
        with self._lock:
            for key in [k for k, v in self._pending.items() if now - v["t"] > LOGIN_TTL]:
                self._close_pending(key)
            self._pending[login_id] = {
                "t": now, "listener": listener, "verifier": verifier, "state": state, "nonce": nonce,
                "redirect_uri": listener.redirect_uri, "profile_id": profile["id"] if reuse else None,
                "client_id": profile["client_id"] if reuse else None, "status": "waiting",
            }
        threading.Thread(target=self._await_callback, args=(login_id,), daemon=True).start()
        opened = False
        if launch_browser:
            try:
                opened = bool(self.open_browser(url))
            except Exception:
                opened = False
        return {"login_id": login_id, "auth_url": url, "port": listener.port,
                "redirect_uri": listener.redirect_uri, "browser_opened": opened}

    def _close_pending(self, login_id: str) -> None:
        entry = self._pending.pop(login_id, None)
        if entry:
            entry["listener"].close()

    def _await_callback(self, login_id: str) -> None:
        entry = self._pending.get(login_id)
        if not entry:
            return
        listener: CallbackListener = entry["listener"]
        if not listener.done.wait(LOGIN_TTL):
            entry["status"] = "expired"
            self._set_error("login_expired", "Sign-in timed out; start again.")
            with self._lock:
                self._close_pending(login_id)
            return
        try:
            self.complete_login(login_id, listener.result)
            entry["status"] = "done"
        except ChatGPTError as e:
            entry["status"] = "error"
            self._set_error(e.code, str(e))
        finally:
            with self._lock:
                self._close_pending(login_id)

    def login_status(self, login_id: str) -> str:
        entry = self._pending.get(login_id)
        return entry["status"] if entry else "unknown"

    def complete_login(self, login_id: str, callback: Dict[str, str]) -> Dict[str, Any]:
        with self._lock:
            entry = self._pending.get(login_id)
        if not entry or time.time() - entry["t"] > LOGIN_TTL:
            raise ChatGPTError("login_expired", "Sign-in session expired; start again.")
        if not callback.get("state") or callback.get("state") != entry["state"]:
            raise ChatGPTError("invalid_state", "Sign-in response did not match this request.")
        if callback.get("error"):
            if callback["error"] == "access_denied":
                raise ChatGPTError("access_denied", "Authorization was declined in the browser.")
            raise ChatGPTError(callback["error"], "OpenAI reported an authorization error.")
        code = callback.get("code")
        if not code:
            raise ChatGPTError("no_code", "No authorization code was returned.")
        issued = callback.get("client_id")
        if entry["client_id"]:
            if issued and issued != entry["client_id"]:
                raise ChatGPTError("client_mismatch", "OpenAI returned a different client than the selected account.")
            client_id = entry["client_id"]
        else:
            if not issued or issued == DYNAMIC_CLIENT:
                raise ChatGPTError("registration_incomplete", "Registration did not return a client id.")
            client_id = issued
        token = _http_json(
            TOKEN_URL, method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            data=urllib.parse.urlencode({
                "grant_type": "authorization_code", "client_id": client_id, "code": code,
                "code_verifier": entry["verifier"], "redirect_uri": entry["redirect_uri"], "resource": RESOURCE,
            }).encode("ascii"),
        )
        id_token = token.get("id_token")
        if not isinstance(id_token, str) or not token.get("access_token"):
            raise ChatGPTError("invalid_id_token", "ChatGPT did not return a verifiable identity. Please sign in again.")
        claims = verify_id_token(id_token, client_id=client_id, nonce=entry["nonce"])
        scopes = sorted(set(str(token.get("scope") or "").split()))
        profile_id = entry["profile_id"]
        if profile_id:
            existing = self.store.load_profile(profile_id) or {}
            if existing.get("subject") and existing["subject"] != claims["sub"]:
                raise ChatGPTError("identity_mismatch", "The signed-in account differs from the selected account.")
        else:
            profile_id = hashlib.sha256(f"{claims['sub']}|{client_id}".encode()).hexdigest()[:20]
        now = time.time()
        profile = {
            "id": profile_id, "email": claims.get("email"), "name": claims.get("name"),
            "issuer": ISSUER, "subject": claims["sub"], "client_id": client_id,
            "ext_agent_host_id": self.store.host_id(), "id_token": id_token,
            "access_token": token["access_token"], "refresh_token": token.get("refresh_token", ""),
            "token_type": token.get("token_type", "Bearer"), "expires_in": token.get("expires_in", 3600),
            "expires_at": now + float(token.get("expires_in", 3600)),
            "scopes": scopes, "saved_at": now,
            "label": claims.get("email") or profile_id,
        }
        self.store.save_profile(profile)
        self.store.set_active(profile_id)
        self._last_error = None
        return public_profile(profile)

    # -- token lifecycle -----------------------------------------------------
    def _active_profile(self) -> Optional[Dict[str, Any]]:
        pid = self.store.active_id()
        return self.store.load_profile(pid) if pid else None

    def _set_error(self, code: str, message: str) -> None:
        self._last_error = {"code": code, "message": redact(message)}

    def refresh(self, profile_id: Optional[str] = None, *, only_if_stale: bool = False) -> Dict[str, Any]:
        with self._refresh_lock:
            pid = profile_id or self.store.active_id()
            profile = self.store.load_profile(pid) if pid else None
            if not profile:
                raise ChatGPTError("signed_out", "Not signed in to ChatGPT.")
            if (only_if_stale and profile.get("access_token")
                    and float(profile.get("expires_at", 0)) - time.time() >= REFRESH_MARGIN):
                return profile  # another thread already rotated the token
            if not profile.get("refresh_token"):
                raise ChatGPTError("session_expired", "ChatGPT session expired; reconnect.")
            try:
                token = _http_json(
                    TOKEN_URL, method="POST",
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                    data=urllib.parse.urlencode({
                        "grant_type": "refresh_token", "client_id": profile["client_id"],
                        "refresh_token": profile["refresh_token"], "resource": RESOURCE,
                    }).encode("ascii"),
                )
            except ChatGPTError as e:
                if e.code in REFRESH_DEAD_CODES:
                    profile["access_token"] = ""
                    profile["refresh_token"] = ""
                    self.store.save_profile(profile)
                    raise ChatGPTError("session_expired", "ChatGPT session expired; reconnect.", e.status) from None
                raise
            if not token.get("access_token"):
                raise ChatGPTError("bad_response", "Refresh returned no access token.")
            now = time.time()
            profile.update({
                "access_token": token["access_token"],
                "refresh_token": token.get("refresh_token") or profile["refresh_token"],
                "expires_in": token.get("expires_in", 3600),
                "expires_at": now + float(token.get("expires_in", 3600)),
                "saved_at": now,
            })
            if token.get("scope"):
                profile["scopes"] = sorted(set(str(token["scope"]).split()))
            if token.get("id_token"):
                profile["id_token"] = token["id_token"]
            self.store.save_profile(profile)
            return profile

    def access_token(self) -> str:
        """Return a valid access token for inference. Requires plan-usage permission."""
        profile = self._active_profile()
        if not profile:
            raise ChatGPTError("signed_out", "Not signed in to ChatGPT.")
        if SHARING_SCOPE not in (profile.get("scopes") or []):
            raise ChatGPTError("plan_usage_disabled",
                               "ChatGPT plan usage is not enabled for this connection; reconnect and allow it.")
        if not profile.get("access_token") or float(profile.get("expires_at", 0)) - time.time() < REFRESH_MARGIN:
            profile = self.refresh(profile["id"], only_if_stale=True)
        return profile["access_token"]

    def force_refresh_token(self) -> str:
        pid = self.store.active_id()
        return self.refresh(pid)["access_token"]

    # -- accounts --------------------------------------------------------------
    def select_profile(self, profile_id: str) -> Dict[str, Any]:
        profile = self.store.load_profile(profile_id)
        if not profile:
            raise ChatGPTError("bad_profile", "Unknown ChatGPT account.")
        self.store.set_active(profile_id)
        self._last_error = None
        return public_profile(profile)

    def logout(self, profile_id: Optional[str] = None) -> Dict[str, Any]:
        """Revoke the renewable session and clear local tokens; keep the registration."""
        pid = profile_id or self.store.active_id()
        profile = self.store.load_profile(pid) if pid else None
        if not profile:
            return {"revoked": None}
        revoked: Optional[bool] = None
        if profile.get("refresh_token"):
            try:
                _http_json(
                    REVOKE_URL, method="POST",
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    data=urllib.parse.urlencode({
                        "token": profile["refresh_token"], "token_type_hint": "refresh_token",
                        "client_id": profile["client_id"],
                    }).encode("ascii"),
                )
                revoked = True
            except ChatGPTError:
                revoked = False
        for key in ("access_token", "refresh_token", "id_token"):
            profile[key] = ""
        profile["scopes"] = []
        self.store.save_profile(profile)
        if self.store.active_id() == pid:
            self.store.set_active(None)
        return {"revoked": revoked}

    # -- status ----------------------------------------------------------------
    def status(self) -> Dict[str, Any]:
        """UI-safe state; never contains credentials."""
        pending = [v["status"] for v in self._pending.values()]
        try:
            import cryptography  # noqa: F401
            crypto_ok = True
        except ImportError:
            crypto_ok = False
        profile = None
        try:
            profile = self._active_profile()
        except ChatGPTError as e:
            return {"state": "connection_error", "error": {"code": e.code, "message": str(e)},
                    "profiles": [], "crypto_available": crypto_ok, "usage_url": USAGE_URL}
        state = "signed_out"
        if "waiting" in pending:
            state = "in_progress"
        elif profile:
            has_tokens = bool(profile.get("access_token") or profile.get("refresh_token"))
            if not has_tokens:
                state = "session_expired"
            elif SHARING_SCOPE in (profile.get("scopes") or []):
                state = "usage_authorized"
            else:
                state = "identity_only"
        err = self._last_error
        if err and err["code"] == "usage_limit" and state == "usage_authorized":
            state = "usage_limit"
        elif err and state in ("signed_out", "session_expired") and err["code"] not in ("signed_out",):
            state = "connection_error" if err["code"] not in ("session_expired",) else "session_expired"
        return {
            "state": state, "account": public_profile(profile) if profile else None,
            "profiles": self.store.list_profiles(), "error": err,
            "crypto_available": crypto_ok, "usage_url": USAGE_URL,
            "host_id_present": (self.store.dir / "chatgpt-host.json").exists(),
        }

    def note_inference_error(self, e: ChatGPTError) -> None:
        mapped = {"subscription_sharing_usage_limit_exceeded": "usage_limit"}.get(e.code, e.code)
        self._set_error(mapped, str(e))

    def clear_error(self) -> None:
        self._last_error = None


# --------------------------------------------------------------------------- inference
def list_models(access_token: str) -> List[Dict[str, str]]:
    data = _http_json(f"{API_BASE}/models", headers={
        "Authorization": f"Bearer {access_token}", "Accept": "application/json", "User-Agent": "Cowriter/1.0",
    }, timeout=20)
    models = data.get("models")
    if not isinstance(models, list):
        models = data.get("data") if isinstance(data.get("data"), list) else []
    out = []
    seen = set()
    for entry in models:
        if not isinstance(entry, dict) or entry.get("visibility", "list") != "list":
            continue
        identifier = entry.get("slug") or entry.get("id")
        if not isinstance(identifier, str) or not identifier.strip() or identifier in seen:
            continue
        seen.add(identifier)
        out.append({"slug": identifier, "display_name": str(entry.get("display_name") or identifier)})
    return out


def messages_to_responses(messages: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    """System messages become ``instructions``; system-role input items are rejected by the route."""
    instructions: List[str] = []
    items: List[Dict[str, Any]] = []
    for m in messages:
        role, content = m.get("role"), m.get("content")
        text = content if isinstance(content, str) else json.dumps(content)
        if role == "system":
            instructions.append(text)
        else:
            items.append({"role": "assistant" if role == "assistant" else "user", "content": text})
    if not items:
        items.append({"role": "user", "content": "Continue."})
    return "\n\n".join(instructions), items


def map_response_error(code: str, message: str, status: Optional[int]) -> ChatGPTError:
    mapping = {
        "subscription_sharing_usage_limit_exceeded": ("usage_limit", "ChatGPT usage limit reached. Open Manage usage to review limits."),
        "subscription_sharing_user_not_eligible": ("not_eligible", "ChatGPT plan usage is unavailable for this account or workspace."),
        "subscription_sharing_usage_unavailable": ("usage_unavailable", "ChatGPT usage could not be checked right now; try again later."),
        "subscription_sharing_unsupported_capability": ("unsupported_capability", message or "This feature is not supported with ChatGPT plan usage."),
        "subscription_sharing_invalid_user": ("session_expired", "ChatGPT session is no longer valid; reconnect."),
        "subscription_sharing_route_not_supported": ("route_not_supported", "This endpoint is not supported with ChatGPT plan usage."),
        "subscription_sharing_user_unavailable": ("usage_unavailable", "ChatGPT account information is temporarily unavailable."),
    }
    if code in mapping:
        c, m = mapping[code]
        return ChatGPTError(c, m, status)
    return ChatGPTError(code or "request_failed", redact(message or "Request failed."), status)


def stream_response(
    access_token: str, *, model: str, instructions: str, input_items: List[Dict[str, Any]],
    cancel: Optional[threading.Event] = None, on_delta: Optional[Callable[[str], None]] = None,
    timeout: float = 180.0,
) -> str:
    """POST /v1/responses (store=false, stream=true); return text only after response.completed."""
    body: Dict[str, Any] = {"model": model, "input": input_items, "store": False, "stream": True}
    if instructions:
        body["instructions"] = instructions
    req = urllib.request.Request(
        f"{API_BASE}/responses", data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json",
                 "Accept": "text/event-stream", "User-Agent": "Cowriter/1.0"},
    )
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as he:
        raw = he.read().decode("utf-8", errors="replace")
        code, message = "", raw[:300]
        try:
            parsed = json.loads(raw)
            if isinstance(parsed.get("error"), dict):
                code, message = parsed["error"].get("code") or "", parsed["error"].get("message") or message
            elif parsed.get("detail"):
                message = str(parsed["detail"])
        except ValueError:
            pass
        if not code:
            code = {401: "session_expired", 403: "forbidden", 503: "usage_unavailable"}.get(he.code, "http_error")
        raise map_response_error(code, message, he.code) from None
    except (urllib.error.URLError, OSError) as e:
        raise ChatGPTError("network", f"Network error: {e}") from None

    parts: List[str] = []
    completed = False
    event_name = ""
    try:
        with resp:
            for raw_line in resp:
                if cancel is not None and cancel.is_set():
                    raise ChatGPTError("cancelled", "Request cancelled.")
                line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                if line.startswith("event:"):
                    event_name = line[6:].strip()
                    continue
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if not payload or payload == "[DONE]":
                    continue
                try:
                    event = json.loads(payload)
                except ValueError:
                    continue
                etype = event.get("type") or event_name
                if etype == "response.output_text.delta":
                    delta = str(event.get("delta") or "")
                    parts.append(delta)
                    if on_delta:
                        on_delta(delta)
                elif etype == "response.completed":
                    completed = True
                    break
                elif etype == "response.failed":
                    err = (event.get("response") or {}).get("error") or {}
                    raise map_response_error(str(err.get("code") or "response_failed"), str(err.get("message") or ""), None)
                elif etype in ("response.incomplete", "error"):
                    err = event.get("error") or (event.get("response") or {}).get("incomplete_details") or {}
                    raise map_response_error(str((err or {}).get("code") or etype), str((err or {}).get("message") or ""), None)
    except ChatGPTError:
        raise
    except (OSError, ValueError) as e:
        raise ChatGPTError("interrupted", f"The response stream was interrupted: {e}") from None
    if not completed:
        raise ChatGPTError("interrupted", "The response ended before it completed; no partial result was used.")
    return "".join(parts)


MANAGER = ChatGPTManager()
