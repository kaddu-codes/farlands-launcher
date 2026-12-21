import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest
import requests

from conftest import FakeResponse, FakeSession
from farlands.auth import flow, microsoft, minecraft, token_store, xbox
from farlands.auth.errors import (
    AppNotApproved,
    GameNotOwned,
    MicrosoftError,
    NoProfile,
    SessionExpired,
    SignInCancelled,
    StateMismatch,
    XboxError,
)
from farlands.services.network import DEFAULT_TIMEOUT, NetworkError, request
from farlands.utils.logging import redact

MS_OK = FakeResponse(200, {"access_token": "ms-access-token-1", "refresh_token": "ms-refresh-token-1", "expires_in": 3600})
XBL_OK = FakeResponse(200, {"Token": "xbl-token-value", "DisplayClaims": {"xui": [{"uhs": "12345"}]}})
XSTS_OK = FakeResponse(200, {"Token": "xsts-token-value", "DisplayClaims": {"xui": [{"uhs": "12345"}]}})
MC_OK = FakeResponse(200, {"access_token": "mc-access-token-1", "expires_in": 86400})
NOT_APPROVED = FakeResponse(403, {"path": "/authentication/login_with_xbox", "errorMessage": "Invalid app registration, see https://aka.ms/AppRegInfo for more information"})
OWNED = FakeResponse(200, {"items": [{"name": "product_minecraft"}, {"name": "game_minecraft"}]})
PROFILE = FakeResponse(200, {"id": "069a79f444e94726a5befca90e38aaf5", "name": "Notch", "skins": []})


# --- PKCE / authorize URL ---------------------------------------------------------

def test_pkce_challenge_matches_openssl():
    # Expected value computed independently with:
    #   printf %s "$V" | openssl dgst -sha256 -binary | base64 | tr '+/' '-_' | tr -d '='
    verifier = "farlands-pkce-test-verifier-0123456789-abcdefghijklmnop"
    assert microsoft.pkce_challenge(verifier) == "Cx3hJxgSWgIx11tyczJP7j3J4rzs99WFOxtNfzHmyxQ"


def test_auth_request_url():
    auth = microsoft.build_auth_request("http://localhost:5000")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(auth.url).query))
    assert auth.url.startswith(microsoft.AUTHORIZE_URL)
    assert q["client_id"] == microsoft.CLIENT_ID
    assert q["redirect_uri"] == "http://localhost:5000"
    assert q["scope"] == "XboxLive.signin offline_access"
    assert q["code_challenge_method"] == "S256"
    assert q["code_challenge"] == microsoft.pkce_challenge(auth.code_verifier)
    assert q["state"] == auth.state
    assert 43 <= len(auth.code_verifier) <= 128
    assert auth.code_verifier not in auth.url
    assert auth.code_verifier not in repr(auth)
    assert auth.code_verifier not in redact(f"verifier {auth.code_verifier}")


def test_states_are_unique():
    assert microsoft.build_auth_request("x").state != microsoft.build_auth_request("x").state


# --- loopback receiver ------------------------------------------------------------

def _hit(receiver, query, host="127.0.0.1"):
    url = f"http://{host}:{receiver.port}/?{urllib.parse.urlencode(query)}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_loopback_returns_code_and_binds_loopback_only():
    r = microsoft.LoopbackReceiver("s1")
    assert all(s.server_address[0] in ("127.0.0.1", "::1") for s in r._servers)
    assert r.redirect_uri == f"http://localhost:{r.port}"
    assert _hit(r, {"code": "the-auth-code", "state": "s1"}) == 200
    assert r.wait(timeout=5) == "the-auth-code"


def test_loopback_ignores_unrelated_requests():
    r = microsoft.LoopbackReceiver("s1")
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(f"http://127.0.0.1:{r.port}/favicon.ico", timeout=5)
    _hit(r, {"code": "c", "state": "s1"})
    assert r.wait(timeout=5) == "c"


def test_loopback_state_mismatch():
    r = microsoft.LoopbackReceiver("expected")
    _hit(r, {"code": "c", "state": "forged"})
    with pytest.raises(StateMismatch):
        r.wait(timeout=5)


def test_loopback_user_cancelled():
    r = microsoft.LoopbackReceiver("s")
    _hit(r, {"error": "access_denied", "state": "s"})
    with pytest.raises(SignInCancelled):
        r.wait(timeout=5)


def test_loopback_other_error():
    r = microsoft.LoopbackReceiver("s")
    _hit(r, {"error": "server_error", "error_description": "boom", "state": "s"})
    with pytest.raises(MicrosoftError, match="boom"):
        r.wait(timeout=5)


def test_loopback_timeout_and_cancel():
    with pytest.raises(SignInCancelled, match="timed out"):
        microsoft.LoopbackReceiver("s").wait(timeout=0.3)
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(SignInCancelled, match="cancelled"):
        microsoft.LoopbackReceiver("s").wait(cancel=cancel)


def test_loopback_closes_port():
    r = microsoft.LoopbackReceiver("s")
    port = r.port
    _hit(r, {"code": "c", "state": "s"})
    r.wait(timeout=5)
    with pytest.raises(OSError):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/?code=x", timeout=2)


# --- Microsoft token endpoint -----------------------------------------------------

def test_exchange_code_sends_verifier_and_registers_secrets():
    s = FakeSession({microsoft.TOKEN_URL: MS_OK})
    auth = microsoft.build_auth_request("http://localhost:1234")
    tokens = microsoft.exchange_code(auth, "code-xyz", s)
    data = s.calls[0][2]["data"]
    assert data["grant_type"] == "authorization_code"
    assert data["code_verifier"] == auth.code_verifier
    assert data["redirect_uri"] == "http://localhost:1234"
    assert "client_secret" not in data
    assert tokens.refresh_token == "ms-refresh-token-1"
    assert "ms-refresh-token-1" not in repr(tokens)
    assert "ms-access-token-1" not in redact("x ms-access-token-1 y")


def test_refresh_invalid_grant_is_session_expired():
    s = FakeSession({microsoft.TOKEN_URL: FakeResponse(400, {"error": "invalid_grant"})})
    with pytest.raises(SessionExpired):
        microsoft.refresh("old-refresh-token", s)


def test_token_error_message():
    s = FakeSession({microsoft.TOKEN_URL: FakeResponse(400, {"error": "invalid_client", "error_description": "AADSTS700016: app not found\r\nTrace ID: x"})})
    with pytest.raises(MicrosoftError, match="invalid_client.*AADSTS700016") as e:
        microsoft.refresh("some-refresh-token", s)
    assert "Trace ID" not in str(e.value)


def test_missing_refresh_token_is_error():
    s = FakeSession({microsoft.TOKEN_URL: FakeResponse(200, {"access_token": "only-access-token"})})
    with pytest.raises(MicrosoftError, match="refresh token"):
        microsoft.refresh("some-refresh-token", s)


# --- Xbox -------------------------------------------------------------------------

def test_xbox_chain():
    s = FakeSession({xbox.XBL_URL: XBL_OK, xbox.XSTS_URL: XSTS_OK})
    xbl = xbox.authenticate("ms-access-token-1", s)
    xsts = xbox.authorize_xsts(xbl, s)
    assert s.calls[0][2]["json"]["Properties"]["RpsTicket"] == "d=ms-access-token-1"
    assert s.calls[1][2]["json"]["RelyingParty"] == "rp://api.minecraftservices.com/"
    assert s.calls[1][2]["json"]["Properties"]["UserTokens"] == ["xbl-token-value"]
    assert (xsts.token, xsts.user_hash) == ("xsts-token-value", "12345")


@pytest.mark.parametrize("xerr, text", [(2148916233, "no Xbox profile"), (2148916238, "family group"), (2148916235, "region")])
def test_xsts_known_errors(xerr, text):
    s = FakeSession({xbox.XSTS_URL: FakeResponse(401, {"XErr": xerr})})
    with pytest.raises(XboxError, match=text) as e:
        xbox.authorize_xsts(xbox.XboxToken("t", "u"), s)
    assert e.value.xerr == xerr


def test_xsts_unknown_error():
    s = FakeSession({xbox.XSTS_URL: FakeResponse(401, {"XErr": 1})})
    with pytest.raises(XboxError, match="XErr 1"):
        xbox.authorize_xsts(xbox.XboxToken("t", "u"), s)


# --- Minecraft Services -----------------------------------------------------------

XSTS = xbox.XboxToken("xsts-token-value", "12345")


def test_minecraft_login_identity_token():
    s = FakeSession({"login_with_xbox": MC_OK})
    minecraft.login(XSTS, s)
    assert s.calls[0][2]["json"] == {"identityToken": "XBL3.0 x=12345;xsts-token-value"}


def test_minecraft_not_approved():
    with pytest.raises(AppNotApproved):
        minecraft.login(XSTS, FakeSession({"login_with_xbox": NOT_APPROVED}))


def test_ownership_and_profile():
    token = minecraft.MinecraftToken("mc-access-token-1", 1)
    s = FakeSession({"mcstore": OWNED, "/minecraft/profile": PROFILE})
    minecraft.check_ownership(token, s)
    assert minecraft.get_profile(token, s).name == "Notch"
    assert s.calls[0][2]["headers"]["Authorization"] == "Bearer mc-access-token-1"
    with pytest.raises(GameNotOwned):
        minecraft.check_ownership(token, FakeSession({"mcstore": FakeResponse(200, {"items": []})}))
    with pytest.raises(NoProfile):
        minecraft.get_profile(token, FakeSession({"/minecraft/profile": FakeResponse(404, {})}))


# --- full chain -------------------------------------------------------------------

def _chain_session(mc_login):
    return FakeSession({
        microsoft.TOKEN_URL: MS_OK, xbox.XBL_URL: XBL_OK, xbox.XSTS_URL: XSTS_OK,
        "login_with_xbox": mc_login, "mcstore": OWNED, "/minecraft/profile": PROFILE,
    })


def test_resume_full_chain(monkeypatch):
    token_store.save_refresh_token("stored-refresh-token")
    s = _chain_session(MC_OK)
    monkeypatch.setattr(flow, "new_session", lambda: s)
    steps = []
    result = flow.resume(on_step=steps.append)
    assert result.profile.uuid == "069a79f444e94726a5befca90e38aaf5"
    assert result.stored_in_keyring
    # Microsoft rotates refresh tokens; the new one replaces the old.
    assert token_store.load_refresh_token() == "ms-refresh-token-1"
    assert steps and not any("token" in st.lower() and "-" in st for st in steps)


def test_resume_not_approved_keeps_xbox_result(monkeypatch):
    token_store.save_refresh_token("stored-refresh-token")
    monkeypatch.setattr(flow, "new_session", lambda: _chain_session(NOT_APPROVED))
    result = flow.resume()
    assert result.xbox_ok and result.profile is None
    assert "not been approved" in result.blocked_reason


def test_resume_without_stored_token():
    assert flow.resume() is None


def test_sign_in_via_browser(monkeypatch):
    monkeypatch.setattr(flow, "new_session", lambda: _chain_session(MC_OK))

    def fake_browser(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        port = urllib.parse.urlsplit(q["redirect_uri"]).port
        threading.Thread(target=lambda: urllib.request.urlopen(
            f"http://127.0.0.1:{port}/?code=browser-code&state={q['state']}", timeout=5).read()).start()
        return True

    result = flow.sign_in(open_url=fake_browser, timeout=5)
    assert result.profile.name == "Notch"


def test_sign_out():
    token_store.save_refresh_token("stored-refresh-token")
    flow.sign_out()
    assert token_store.load_refresh_token() is None
    flow.sign_out()  # idempotent


# --- token store / network --------------------------------------------------------

def test_no_keyring_no_plaintext(monkeypatch, tmp_path):
    import keyring
    from keyring.backends.fail import Keyring as Fail

    keyring.set_keyring(Fail())
    assert not token_store.available()
    assert token_store.save_refresh_token("refresh-token-x") is False
    assert token_store.load_refresh_token() is None


def test_request_sets_timeout_and_wraps_errors():
    class S:
        def request(self, method, url, **kw):
            self.kw = kw
            raise requests.ConnectionError("body had refresh_token=leak-secret")

    s = S()
    with pytest.raises(NetworkError) as e:
        request(s, "POST", "https://login.microsoftonline.com/x")
    assert s.kw["timeout"] == DEFAULT_TIMEOUT
    assert "leak-secret" not in str(e.value)
    assert "login.microsoftonline.com" in str(e.value)
