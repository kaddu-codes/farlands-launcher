import io
import logging

import pytest

from farlands.utils import logging as flog
from farlands.utils.logging import REDACTED, RedactingFormatter, redact, register_secret

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJl"


@pytest.fixture(autouse=True)
def _clear_secrets():
    flog._secrets.clear()
    yield
    flog._secrets.clear()


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Authorization: Bearer abc.def-ghi_123", "abc.def-ghi_123"),
        ('identityToken: "XBL3.0 x=1234567;secretxsts"', "secretxsts"),
        ("java -cp x net.minecraft.client.Main --accessToken TOKEN123 --version 1.21", "TOKEN123"),
        ('{"access_token": "AT-secret", "expires_in": 3600}', "AT-secret"),
        ('{"refresh_token":"M.C123_BAY.-RT"}', "M.C123_BAY.-RT"),
        ("{'accessToken': 'pyrepr-secret'}", "pyrepr-secret"),
        ("GET http://localhost:51234/?code=M.C507_authcode&state=xyz", "M.C507_authcode"),
        ("grant_type=refresh_token&refresh_token=RT-form-secret&client_id=abc", "RT-form-secret"),
        ("code_verifier=verifier-secret-value", "verifier-secret-value"),
        (f"token is {JWT} ok", JWT),
    ],
)
def test_patterns_redact(text, leaked):
    out = redact(text)
    assert leaked not in out
    assert REDACTED in out


def test_harmless_text_unchanged():
    text = "Downloaded 1.21.10 (42 files) from https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
    assert redact(text) == text


def test_grant_type_value_is_not_treated_as_secret_key():
    out = redact("grant_type=refresh_token&client_id=abc")
    assert "grant_type=refresh_token" in out
    assert "client_id=abc" in out


def test_registered_secret_redacted_anywhere():
    register_secret("opaque-secret-without-any-shape")
    assert "opaque" not in redact("value: opaque-secret-without-any-shape!")


def test_short_secret_not_registered():
    register_secret("abc")
    assert redact("abc abc") == "abc abc"


def _logger_with_buffer():
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(RedactingFormatter("%(message)s"))
    logger = logging.getLogger("farlands.test")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    return logger, buf


def test_formatter_redacts_args():
    logger, buf = _logger_with_buffer()
    logger.info("response: %s", {"access_token": "args-secret-value"})
    assert "args-secret-value" not in buf.getvalue()


def test_formatter_redacts_tracebacks():
    logger, buf = _logger_with_buffer()
    register_secret("traceback-secret-value")
    try:
        raise RuntimeError("failed with traceback-secret-value")
    except RuntimeError:
        logger.exception("boom")
    out = buf.getvalue()
    assert "Traceback" in out
    assert "traceback-secret-value" not in out


def test_setup_logging_file_redacts_and_is_idempotent(tmp_path):
    log_file = tmp_path / "logs" / "launcher.log"
    flog.setup_logging(log_file, console=False)
    flog.setup_logging(log_file, console=False)
    root = logging.getLogger()
    ours = [h for h in root.handlers if getattr(h, "_farlands", False)]
    assert len(ours) == 1
    logging.getLogger("farlands.x").warning("Bearer file-secret-value")
    for h in ours:
        h.flush()
    text = log_file.read_text()
    assert "file-secret-value" not in text
    assert REDACTED in text
    for h in ours:
        root.removeHandler(h)
        h.close()
