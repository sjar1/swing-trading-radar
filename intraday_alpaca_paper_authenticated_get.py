"""Opt-in authenticated Alpaca PAPER GET transport; never used by CI.

Alpaca API keys can also authorize writes. This adapter does not provide
a write method, but credential-level read-only permission is NOT guaranteed.
Do not expose these credentials to untrusted workflows.
"""
import json
import ssl
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler
from intraday_alpaca_paper_readonly import PAPER_HOST, PaperReadOnlyBlocked, ALLOWED_PATHS


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise PaperReadOnlyBlocked("redirect_forbidden")


def make_authenticated_paper_transport(key_id, secret_key, *, timeout=10):
    if not isinstance(key_id, str) or not key_id.strip() or not isinstance(secret_key, str) or not secret_key.strip():
        raise PaperReadOnlyBlocked("credentials_missing")
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 1 <= timeout <= 30:
        raise PaperReadOnlyBlocked("invalid_timeout")
    opener = build_opener(HTTPSHandler(context=ssl.create_default_context()), _NoRedirect())

    def transport(method, url):
        if method != "GET":
            raise PaperReadOnlyBlocked("method_forbidden")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != PAPER_HOST or parsed.path not in ALLOWED_PATHS or parsed.fragment or parsed.username or parsed.password:
            raise PaperReadOnlyBlocked("url_forbidden")
        request = Request(url, method="GET", headers={
            "APCA-API-KEY-ID": key_id,
            "APCA-API-SECRET-KEY": secret_key,
            "Accept": "application/json",
        })
        try:
            with opener.open(request, timeout=timeout) as response:
                if response.status != 200:
                    raise PaperReadOnlyBlocked("unexpected_http_status")
                body = response.read(4_000_001)
                if len(body) > 4_000_000:
                    raise PaperReadOnlyBlocked("response_too_large")
                parsed_body = json.loads(body)
                if not isinstance(parsed_body, (dict, list)):
                    raise PaperReadOnlyBlocked("invalid_json_shape")
                return parsed_body
        except PaperReadOnlyBlocked:
            raise
        except Exception:
            # Do not propagate URLs, headers, credential-bearing diagnostics.
            raise PaperReadOnlyBlocked("paper_read_failed") from None

    return transport
