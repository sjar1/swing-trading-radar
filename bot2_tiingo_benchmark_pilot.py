"""One bounded Tiingo free-plan benchmark diagnostic v3; research only.

No executable quotes or SIP equivalence, orders, subscriptions, raw retention,
arbitrary redirects, retries, token in URL, or other providers' credentials.
A single exact HTTPS same-host trailing-slash normalization per route is allowed.
"""
import json
import math
import os
import ssl
import time
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler, ProxyHandler
from zoneinfo import ZoneInfo

SYMBOLS = ('DIA', 'SPY', 'QQQ', 'IWM')
DAY = '2026-12-29'
NY = ZoneInfo('America/New_York')
UTC = timezone.utc
MIN = timedelta(minutes=1)
ROOT = 'https://api.tiingo.com'
LIMIT = 2 * 1024 * 1024
START = datetime.fromisoformat(DAY + 'T09:30:00').replace(tzinfo=NY)
CLOSE = datetime.fromisoformat(DAY + 'T16:00:00').replace(tzinfo=NY)


class Stop(Exception):
    """Fixed, non-sensitive error classifications only."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise Stop('duplicate_json_key')
        result[k] = v
    return result


def bad_constant(_):
    raise Stop('nonfinite_json')


def parse_date(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt.astimezone(UTC) if dt.utcoffset() is not None else None
    except (ValueError, TypeError, OverflowError):
        return None


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def window(now):
    if now.utcoffset() is None or not START <= now < CLOSE:
        raise Stop('outside_authorized_regular_session')
    # All benchmark minute queries use one anchor; completed only, label
    # convention unknown until verified independently on a later test.
    return now.replace(second=0, microsecond=0)


def routes():
    base = '/tiingo/equity/intraday'
    params = urlencode({'startDate': DAY, 'resampleFreq': '1min',
                        'afterHours': 'false', 'forceFill': 'false',
                        'columns': 'open,high,low,close,volume'})
    return [('snapshot', base + '/?' + urlencode({'tickers': ','.join(SYMBOLS)}))] + [
        (symbol, base + '/' + symbol + '/prices?' + params) for symbol in SYMBOLS]


class Transport:
    def __init__(self, token, clock=lambda: datetime.now(UTC), sleeper=time.sleep, opener=None):
        if not isinstance(token, str) or not token.strip() or token != token.strip() or any(c.isspace() for c in token):
            raise Stop('token_missing_or_invalid')
        self._token = token
        self.clock = clock
        self.sleep = sleeper
        self.opener = opener or build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))
        self.events = []
        self.total_bytes = 0
        self.route_index = 0

    def get(self, name, path):
        next_route = routes()[self.route_index] if self.route_index < 5 else None
        if (name, path) != next_route:
            raise Stop('request_scope_or_budget')
        # Explicitly construct the only acceptable alternative, not an
        # arbitrary Location URL. Query bytes must remain exactly identical.
        route, sep, query = path.partition('?')
        alternate = (route[:-1] if route.endswith('/') else route+'/') + sep + query
        result, redirected = self._request(name, path, alternate)
        if redirected:
            result, redirected = self._request(name, alternate, None)
        self.route_index += 1
        return result

    def _request(self, name, path, allowed_alternate):
        if len(self.events) >= 10:
            raise Stop('request_scope_or_budget')
        if self.events:
            self.sleep(2)
        started = self.clock()
        window(started)
        event = {'request': name, 'started_at': started.isoformat(), 'http_status': None,
                 'decoded_bytes': 0, 'result': 'unavailable'}
        self.events.append(event)
        try:
            req = Request(ROOT + path, method='GET', headers={
                'Authorization': 'Token ' + self._token, 'Accept': 'application/json',
                'Accept-Encoding': 'identity', 'User-Agent': 'Bot2-readonly-data-quality/1'})
            with self.opener.open(req, timeout=15) as response:
                event['http_status'] = response.status
                if response.status != 200:
                    raise Stop('http_unexpected_status')
                if response.geturl() != ROOT + path:
                    raise Stop('redirect_rejected')
                body = response.read(LIMIT + 1)
                event['decoded_bytes'] = len(body)
                self.total_bytes += len(body)
                if len(body) > LIMIT or self.total_bytes > 5 * LIMIT:
                    raise Stop('response_size_limit')
                result = json.loads(body, object_pairs_hook=unique, parse_constant=bad_constant)
            event['result'] = 'json_received'
            return result, False
        except HTTPError as exc:
            event['http_status'] = exc.code
            # Never log Location, headers, URL, token or body; read only to
            # validate its exact same-host path and unchanged query.
            if exc.code in (301, 308) and allowed_alternate is not None:
                location = exc.headers.get('Location') if exc.headers is not None else None
                if location in (allowed_alternate, ROOT + allowed_alternate):
                    event['result'] = 'verified_slash_normalization'
                    return None, True
                event['result'] = 'redirect_not_allowed'
            elif exc.code in (301, 308):
                event['result'] = 'redirect_limit_reached'
            raise Stop('http_' + str(exc.code) if type(exc.code) is int and 100 <= exc.code <= 599 else 'http_failure') from None
        except Stop:
            raise
        except Exception:
            raise Stop('transport_or_json_failure') from None
        finally:
            event['finished_at'] = self.clock().isoformat()


def snapshot_counts(payload, before, received):
    if not isinstance(payload, list) or len(payload) > len(SYMBOLS):
        raise Stop('snapshot_unexpected_shape_or_scope')
    observed = {}
    for row in payload:
        if not isinstance(row, dict) or not isinstance(row.get('ticker'), str):
            raise Stop('snapshot_unexpected_shape_or_scope')
        sym = row['ticker'].upper()
        if sym not in SYMBOLS or sym in observed:
            raise Stop('snapshot_unexpected_shape_or_scope')
        observed[sym] = row
    out = {'expected': len(SYMBOLS), 'received': len(observed), 'missing': len(SYMBOLS)-len(observed),
           'positive_reference_count': 0, 'valid_derived_liquidity_count': 0,
           'prior_timestamp_count': 0, 'during_request_timestamp_count': 0,
           'reference_with_valid_session_timestamp_count': 0,
           'future_timestamp_count': 0, 'invalid_or_old_session_timestamp_count': 0,
           'derived_reference_fresh_at_request_start': {str(k): 0 for k in (5, 15, 30)},
           'derived_reference_fresh_at_receipt': {str(k): 0 for k in (5, 15, 30)}}
    for row in observed.values():
        ref = positive(row.get('tngoLast'))
        if ref:
            out['positive_reference_count'] += 1
        bid, ask = row.get('lqBidPrice'), row.get('lqAskPrice')
        if positive(bid) and positive(ask) and bid <= ask:
            out['valid_derived_liquidity_count'] += 1
        dt = parse_date(row.get('timestamp'))
        if dt is None or dt < START:
            out['invalid_or_old_session_timestamp_count'] += 1
            continue
        if dt > received:
            out['future_timestamp_count'] += 1
            continue
        if ref:
            out['reference_with_valid_session_timestamp_count'] += 1
        if dt < before:
            out['prior_timestamp_count'] += 1
            if ref:
                for k in (5, 15, 30):
                    if 0 < (before-dt).total_seconds() <= k:
                        out['derived_reference_fresh_at_request_start'][str(k)] += 1
        else:
            out['during_request_timestamp_count'] += 1
        if ref:
            for k in (5, 15, 30):
                if 0 <= (received-dt).total_seconds() <= k:
                    out['derived_reference_fresh_at_receipt'][str(k)] += 1
    return out


def valid_prices(row):
    o,h,l,c = (row.get(k) for k in ('open','high','low','close'))
    return all(positive(x) for x in (o,h,l,c)) and l <= min(o,c) <= max(o,c) <= h


def last_contiguous(expected, valid):
    n = 0
    for dt in reversed(expected):
        if dt not in valid:
            break
        n += 1
    return n


def bars_counts(payload, anchor):
    if not isinstance(payload, list) or len(payload) > 1600:
        raise Stop('bars_unexpected_shape_or_scope')
    seen, duplicates = {}, set()
    invalid_timestamp = outside = 0
    for row in payload:
        if not isinstance(row, dict):
            raise Stop('bars_unexpected_shape_or_scope')
        dt = parse_date(row.get('date'))
        if dt is None or dt.second or dt.microsecond:
            invalid_timestamp += 1
            continue
        if not START <= dt <= CLOSE:
            outside += 1
            continue
        if dt in seen:
            duplicates.add(dt)
        seen[dt] = row
    count = int((anchor-START)/MIN)
    base = [START+i*MIN for i in range(count)]
    result, support = {}, {}
    for name, shift in [('start_label', timedelta(0)), ('end_label', MIN)]:
        expected = [x + shift for x in base]
        unique_rows = {dt for dt in expected if dt in seen and dt not in duplicates}
        prices = {dt for dt in unique_rows if valid_prices(seen[dt])}
        strict = {dt for dt in prices if positive(seen[dt].get('volume'))}
        missing_volume = sum(seen[dt].get('volume') is None for dt in prices)
        result[name] = {'expected_completed': count, 'unique_present': len(unique_rows),
                        'valid_ohlc': len(prices), 'valid_positive_volume_ohlcv': len(strict),
                        'missing_prices_or_bars': count-len(prices),
                        'missing_or_nonpositive_volume': len(prices)-len(strict),
                        'null_or_absent_volume': missing_volume,
                        'duplicate_slots_excluded': len(duplicates.intersection(expected)),
                        'strict_completed_tail': last_contiguous(expected, strict),
                        'strict_last_completed': bool(expected and expected[-1] in strict)}
        support[name] = {dt-shift for dt in strict}
    return {'returned_rows': len(payload), 'invalid_timestamp_rows': invalid_timestamp,
            'outside_regular_rows': outside, 'hypotheses': result}, support


def run(token, clock=lambda: datetime.now(UTC), sleeper=time.sleep, opener=None):
    summary = {'schema': 3, 'status': 'unavailable', 'provider': 'Tiingo', 'session_date': DAY,
               'mode': 'read_only_operational_quality', 'orders_submitted': 0,
               'raw_data_retained': False, 'execution_eligible': False, 'full_sip_equivalent': False,
               'snapshot_metrics_are_derived_not_nbbo': True, 'archive_scope': 'operational_counts_only',
               'quota_max_requests': 10, 'request_count': 0, 'request_events': [],
               'protected_market_data_verified': False,
               'snapshot': None, 'bars': {}, 'all_four_joint': {}, 'failure': None}
    transport = None
    try:
        window(clock())
        transport = Transport(token, clock, sleeper, opener)
        # The documented generic /api/test message differed in the first
        # actual receipt. Only protected structured market-data evidence can
        # verify access; HTTP 200 or an empty list alone cannot.
        payload = transport.get(*routes()[0])
        event = transport.events[-1]
        before, received = (parse_date(event[k]) for k in ('started_at','finished_at'))
        anchor = window(before)
        summary['completed_bar_anchor'] = anchor.isoformat()
        summary['snapshot'] = snapshot_counts(payload, before, received)
        summary['protected_market_data_verified'] = (
            summary['snapshot']['reference_with_valid_session_timestamp_count'] > 0)
        del payload
        supports = []
        for symbol, path in routes()[1:]:
            payload = transport.get(symbol, path)
            metrics, support = bars_counts(payload, anchor)
            summary['bars'][symbol] = metrics
            if any(x['valid_ohlc'] > 0 for x in metrics['hypotheses'].values()):
                summary['protected_market_data_verified'] = True
            supports.append(support)
            del payload
        for name in ('start_label','end_label'):
            expected = int((anchor-START)/MIN)
            count = len(set.intersection(*(x[name] for x in supports)))
            summary['all_four_joint'][name] = {'expected_completed': expected, 'strict_joint_valid': count,
                                               'missing_one_or_more': expected-count}
        summary['status'] = 'completed_diagnostic'
    except Stop as exc:
        summary['failure'] = str(exc)
    except Exception:
        summary['failure'] = 'unexpected_pilot_failure'
    finally:
        if transport is not None:
            summary['request_events'] = transport.events
            summary['request_count'] = len(transport.events)
    return summary


if __name__ == '__main__':
    # No token or raw payload printed even on unexpected failure.
    if os.getenv('BOT2_TIINGO_PILOT_AUTHORIZED') != '1' or os.getenv('INTRADAY_PAPER_ORDERS') != '0':
        print(json.dumps({'status': 'unavailable', 'failure': 'authorization_gate_closed', 'orders_submitted': 0}))
    else:
        print(json.dumps(run(os.getenv('TIINGO_API_TOKEN')), allow_nan=False, sort_keys=True))
