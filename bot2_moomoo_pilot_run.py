"""One-session Moomoo quote-only smoke test; aggregate receipts only.

2026-12-28 fixed pilot context from verified frozen Bot 2 report
18081146201 (IEX/SIP bar-start coverage through 13:04 Central inclusive,
275 completed minute intervals). Later Moomoo data at this cutoff are
retrospective and not as-of observations. No prices, sizes, provider/account
IDs, tokens, signatures, raw payloads, order or trade endpoints are retained.
"""
from datetime import date, datetime, time, timedelta, timezone
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from bot2_moomoo_appkey import QuotePilot, PilotError
from bot2_moomoo_readonly import BENCHMARKS, permission_receipt, snapshot_receipt, minute_receipt

NY = ZoneInfo('America/New_York')
DAY = date(2026, 12, 28)
OPEN = datetime.combine(DAY, time(9, 30), NY).astimezone(timezone.utc)
CLOSE = datetime.combine(DAY, time(16), NY).astimezone(timezone.utc)
REFERENCE = OPEN + timedelta(minutes=275)
REQUEST_NAMES = ('permissions', 'history_quota', 'subscription_quota', 'benchmarks', *BENCHMARKS)


def utcnow():
    return datetime.now(timezone.utc)


def _count(v):
    return type(v) is int and v >= 0


def quota_receipt(payload, history=False):
    if not isinstance(payload, dict) or type(payload.get('ret_code')) is not int or payload['ret_code'] != 0:
        return {'status': 'unavailable'}
    d = payload.get('data')
    keys = ('total', 'used', 'remaining', 'reserved', 'available') if history else ('total', 'used', 'remaining')
    if (not isinstance(d, dict) or not all(_count(d.get(k)) for k in keys) or
            d['remaining'] != max(d['total'] - d['used'], 0) or
            (history and (d.get('pool') != 'standard' or d['available'] != max(d['total'] - d['used'] - d['reserved'], 0)))):
        return {'status': 'unverified'}
    return {'status': 'verified', **{k: d[k] for k in keys}}


def _safe_error(exc):
    if isinstance(exc, PilotError):
        reason = str(exc)
        if reason in ('provider_business_error', 'malformed_business_response',
                      'transport_or_protocol_error', 'response_too_large', 'pilot_stopped',
                      'duplicate_request_blocked', 'request_not_allowlisted',
                      'provider_quote_only_scope_not_verified', 'invalid_credential', 'invalid_signing_key'):
            return reason
        if re.fullmatch(r'http_[1-5][0-9]{2}', reason):
            return reason
    return 'internal_or_invalid_receipt'


def _base(now):
    return {'schema': 'bot2_moomoo_quote_pilot_v1', 'mode': 'READ_ONLY_DATA_DIAGNOSTIC',
            'session': DAY.isoformat(), 'started_at': now.isoformat(),
            'orders_submitted': 0, 'admitted_for_execution': False,
            'max_requests': len(REQUEST_NAMES), 'attempted': [], 'successful': [],
            'status': 'not_started', 'reference': {'source_artifact': '18081146201',
                'cutoff_exclusive': REFERENCE.isoformat(), 'expected_minutes': 275,
                'iex_dia_valid_price_minutes': 70, 'sip_dia_valid_price_minutes': 274,
                'time_basis': 'later_capture_retrospective_not_asof'}, 'minute': {}}


def collect(client, now=utcnow):
    start = now()
    out = _base(start)
    if start.tzinfo is None or start.utcoffset() is None or start.astimezone(NY).date() != DAY or start < OPEN + timedelta(minutes=1):
        out['status'] = 'outside_fixed_pilot_session'
        return out
    cutoff = min(start.replace(second=0, microsecond=0), CLOSE)
    out['matched_cutoff_exclusive'] = cutoff.isoformat()
    out['window'] = 'closed' if cutoff == CLOSE else 'partial'
    out['expected_minutes'] = int((cutoff - OPEN).total_seconds() // 60)
    for name in REQUEST_NAMES:
        out['attempted'].append(name)
        try:
            # A later batch must never attach a response from another session.
            if now().astimezone(NY).date() != DAY:
                out['attempted'].pop()
                out['status'] = 'session_changed'
                return out
            response = client.read(name)
            observed = now()
            if observed.astimezone(NY).date() != DAY or observed < start:
                out['status'] = 'session_or_clock_changed'
                return out
            out['successful'].append(name)
            if name == 'permissions':
                out[name] = permission_receipt(response)
                if out[name]['status'] != 'granted' or out[name].get('us_stock_level') not in ('LV1', 'LV2', 'LV3', 'SF'):
                    out['status'] = 'us_stock_entitlement_unverified'
                    return out
            elif name in ('history_quota', 'subscription_quota'):
                out[name] = quota_receipt(response, history=name == 'history_quota')
                if out[name]['status'] != 'verified':
                    out['status'] = 'quota_unverified'
                    return out
            elif name == 'benchmarks':
                out[name] = snapshot_receipt(response, BENCHMARKS, OPEN, CLOSE, observed)
                out[name]['observed_at'] = observed.isoformat()
            else:
                row = {'pilot_window': minute_receipt(response, name, OPEN, CLOSE, observed, cutoff)}
                if REFERENCE <= cutoff:
                    row['retrospective_reference_window'] = minute_receipt(response, name, OPEN, CLOSE, observed, REFERENCE)
                out['minute'][name] = row
            # Never persist response or log a raw object, even on error.
            del response
        except Exception as exc:
            out['status'] = 'stopped_on_error'
            out['failed_request'] = name
            out['reason'] = _safe_error(exc)
            return out
    out['status'] = 'completed_diagnostic_only'
    out['finished_at'] = now().isoformat()
    return out


def main():
    # Credential values are injected ONLY into the separately approved runner
    # step from branch-restricted environment secrets. No secret file or argv.
    if os.getenv('BOT2_MOOMOO_PILOT_AUTHORIZED') != '1' or os.getenv('GITHUB_REF') != 'refs/heads/bot2/read-only-launch-validation' or os.getenv('GITHUB_EVENT_NAME') != 'workflow_dispatch' or os.getenv('GITHUB_RUN_ATTEMPT') != '1':
        out = _base(utcnow()); out['status'] = 'runner_gate_blocked'
    else:
        try:
            appkey = os.environ.pop('MOOMOO_APPKEY_ID')
            private_key = os.environ.pop('MOOMOO_ED25519_PRIVATE_KEY')
            if not re.fullmatch(r'[a-fA-F0-9]{32}', appkey):
                raise PilotError('invalid_credential')
            key = load_pem_private_key(private_key.encode('ascii'), password=None)
            del private_key
            # Provider dashboard verified Market Quote ONLY, Authorized Accounts None.
            client = QuotePilot(appkey, key, provider_quote_only_verified=True)
            del appkey, key
            out = collect(client)
        except Exception:
            out = _base(utcnow()); out['status'] = 'credential_or_runner_initialization_failed'
    # Output remains an aggregate diagnostic, not an execution signal. Errors
    # are returned as statuses so failed evidence survives as an artifact.
    json.dump(out, sys.stdout, separators=(',', ':'), allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
