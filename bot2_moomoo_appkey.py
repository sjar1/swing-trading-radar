"""Research-only Moomoo signed quote pilot; no configured credentials or runner.

The base pilot allows only the eight documented reads below. A separately
authorized research subclass may define a finite, verified roster. The private
key is supplied by a future approved restricted credential store, not generated,
loaded from disk, printed, written to artifacts, or deployed by this module.
Provider-side quote-only authorization must be independently verified first;
that precondition is NOT proved by the permissions endpoint or by this code.
https://open.moomoo.com/api/overview/getting-started
"""
import base64
import hashlib
import http.client
import json
import re
import secrets
import ssl
import time
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from bot2_moomoo_readonly import BENCHMARKS, minute_request, snapshot_requests

HOST = 'webapi.moomoo.com'
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MIN_REQUEST_INTERVAL_SECONDS = 1.0


@dataclass(frozen=True)
class _QuoteRequest:
    method: str
    path: str
    query: str = ''
    body: bytes = b''


# Finite named pilot, not a general-purpose API proxy. Snapshot POST is a query.
_REQUESTS = {
    'permissions': _QuoteRequest('GET', '/api/v1.0/quote/permissions'),
    'history_quota': _QuoteRequest('GET', '/api/v1.0/quote/quotas/history-kline',
                                  'pool=standard&offset=0&limit=1'),
    'subscription_quota': _QuoteRequest('GET', '/api/v1.0/quote/quotas/subscription'),
    'benchmarks': _QuoteRequest('POST', snapshot_requests(BENCHMARKS)[0]['path'],
                                body=json.dumps(snapshot_requests(BENCHMARKS)[0]['body'],
                                                separators=(',', ':')).encode('utf-8')),
    **{s: _QuoteRequest('GET', minute_request(s)['path'], 'request_section=NORMAL')
       for s in BENCHMARKS},
}


class PilotError(RuntimeError):
    """Fixed, sanitized error; never include response bodies, URLs or headers."""


def _signing_bytes(request, timestamp_ms):
    body_part = hashlib.sha256(request.body).hexdigest() if request.body else ''
    return '\n'.join((str(timestamp_ms), request.method, request.path,
                      request.query, body_part)).encode('utf-8')


def _headers(request, appkey, key, timestamp_ms, nonce):
    signature = key.sign(_signing_bytes(request, timestamp_ms))
    headers = {'Accept': 'application/json', 'X-Api-Key': appkey,
               'X-Timestamp': str(timestamp_ms), 'X-Nonce': nonce,
               'Authorization': base64.b64encode(signature).decode('ascii')}
    if request.body:
        headers['Content-Type'] = 'application/json'
    return headers


class QuotePilot:
    """Independent, sequential base eight-request pilot. No retry or redirection.

    `provider_quote_only_verified` is a gate for an independently reviewed
    dashboard permission, NOT a credential introspection mechanism. Never set
    it based solely on successful quote responses. A successful response is
    only an in-memory API receipt; callers must publish aggregate diagnostics
    only, if permitted by the provider's data terms.
    """

    _minimum_interval_seconds = MIN_REQUEST_INTERVAL_SECONDS

    def __init__(self, appkey, private_key, *, provider_quote_only_verified=False):
        if provider_quote_only_verified is not True:
            raise PilotError('provider_quote_only_scope_not_verified')
        if not isinstance(appkey, str) or not re.fullmatch(r'[!-~]{1,256}', appkey):
            raise PilotError('invalid_credential')
        if not isinstance(private_key, Ed25519PrivateKey):
            raise PilotError('invalid_signing_key')
        self._appkey = appkey
        self._key = private_key
        self._requests = dict(_REQUESTS)
        self._attempted = set()
        self._last_started = None
        self._blocked = False

    def read(self, name):
        """Send a single allowlisted request; reject duplicates, fail closed.

        Authentication, throttling, HTTP/transport/protocol errors stop the
        remaining batch. API business errors also stop rather than retrying.
        No public-facing response detail or headers are included in errors.
        """
        if not isinstance(name, str) or name not in self._requests:
            raise PilotError('request_not_allowlisted')
        if self._blocked:
            raise PilotError('pilot_stopped')
        if name in self._attempted:
            raise PilotError('duplicate_request_blocked')
        self._attempted.add(name)
        if self._last_started is not None:
            delay = self._minimum_interval_seconds - (time.monotonic() - self._last_started)
            if delay > 0:
                time.sleep(delay)
        self._last_started = time.monotonic()
        r = self._requests[name]
        target = r.path + ('?' + r.query if r.query else '')
        conn = None
        try:
            headers = _headers(r, self._appkey, self._key, time.time_ns()//1_000_000,
                               secrets.token_hex(16))
            # Direct HTTPS to the documented fixed hostname, with normal certificate
            # and hostname validation; http.client never forwards redirects.
            conn = http.client.HTTPSConnection(HOST, timeout=15, context=ssl.create_default_context())
            conn.request(r.method, target, body=r.body or None, headers=headers)
            response = conn.getresponse()
            if response.status != 200:
                raise PilotError('http_' + str(response.status))
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise PilotError('response_too_large')
            payload = json.loads(raw)
            if not isinstance(payload, dict) or type(payload.get('ret_code')) is not int:
                raise PilotError('malformed_business_response')
            if payload['ret_code'] != 0:
                raise PilotError('provider_business_error')
            if not isinstance(payload.get('data'), dict):
                raise PilotError('malformed_business_response')
            return payload
        except PilotError:
            self._blocked = True
            raise
        except Exception:
            self._blocked = True
            raise PilotError('transport_or_protocol_error') from None
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
