"""Offline Moomoo quote-data receipt checks for Bot 2 only.

No network, tokens, orders, account queries, workflow hooks or feed substitution.
Input receipts must be obtained through separately authorized quote-only access.
Provider snapshot update_time is NOT an independently timed bid/ask; point time
label convention is not established for US equities. Both open/end-label
hypotheses are reported separately; neither is an executable signal.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from math import isfinite
import re
from zoneinfo import ZoneInfo

BENCHMARKS = ('DIA', 'SPY', 'QQQ', 'IWM')
MINUTE = timedelta(minutes=1)
NY = ZoneInfo('America/New_York')


def code(symbol):
    if not isinstance(symbol, str) or not re.fullmatch(r'[A-Z]{1,5}', symbol):
        raise ValueError('unsupported Bot 2 symbol')
    return 'US.' + symbol


def _symbols(symbols):
    names = list(symbols)
    if not names or len(names) != len(set(names)) or len(names) > 504:
        raise ValueError('invalid frozen roster')
    for symbol in names:
        code(symbol)
    return names


def snapshot_requests(symbols):
    """Bound the 504-symbol frozen snapshot plan; no execution/subscriptions."""
    names = _symbols(symbols)
    return [{'method': 'POST', 'path': '/api/v1.0/quote/snapshot',
             'body': {'code_list': [code(s) for s in names[i:i+400]]}}
            for i in range(0, len(names), 400)]


def minute_request(symbol):
    return {'method': 'GET', 'path': '/api/v1.0/quote/' + code(symbol) + '/rt-data',
            'query': {'request_section': 'NORMAL'}}


def _dt(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('aware timestamps required')
    return value.astimezone(timezone.utc)


def _ms(value):
    if type(value) is not int or not 0 < value < 10**14:
        return None
    try:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _positive(x):
    return type(x) in (int, float) and isfinite(x) and x > 0


def _nonneg_int(x):
    return type(x) is int and x >= 0


def _data(payload):
    if not isinstance(payload, dict):
        return None
    if type(payload.get('ret_code')) is not int or payload['ret_code'] != 0:
        return None
    return payload['data'] if isinstance(payload.get('data'), dict) else None


def permission_receipt(payload):
    """Return only safe entitlement facts; never copy UID or token material."""
    d = _data(payload)
    if d is None or d.get('open_api_granted') is not True:
        return {'status': 'unavailable_or_not_granted'}
    q = d.get('quotas')
    if not isinstance(q, dict) or not all(_nonneg_int(q.get(k)) for k in ('sub_limit', 'history_kline_limit')):
        return {'status': 'malformed_quota'}
    books = d.get('us_lv2_books') if isinstance(d.get('us_lv2_books'), dict) else {}
    # Only explicit US stock levels; never infer entitlement from depth flags.
    markets = d.get('markets') if isinstance(d.get('markets'), list) else []
    us = [i['level'] for m in markets if isinstance(m, dict) and m.get('market') == 'US'
          and isinstance(m.get('items'), list) for i in m['items'] if isinstance(i, dict)
          and i.get('key') == 'us_stock' and i.get('category') == 'stock'
          and i.get('level') in ('NONE', 'LV1', 'LV2', 'LV3', 'SF')]
    return {'status': 'granted', 'sub_limit_total': q['sub_limit'],
            'history_limit_total': q['history_kline_limit'],
            'remaining_quota': 'not_verified', 'nasdaq_totalview': books.get('nasdaq_totalview') is True,
            'arca': books.get('arca') is True, 'us_stock_level': us[0] if len(us) == 1 else 'unverified'}


def _window(opening, closing, observed, through):
    o, c, a, t = map(_dt, (opening, closing, observed, through))
    if not o < c <= o + timedelta(hours=7) or not o <= t <= min(c, a):
        raise ValueError('invalid matched session cutoff')
    if any(x.second or x.microsecond for x in (o, c, t)):
        raise ValueError('session boundaries must be minute aligned')
    if o.astimezone(NY).date() != c.astimezone(NY).date():
        raise ValueError('different regular-session dates')
    return o, c, a, t


def snapshot_receipt(payload, symbols, opening, closing, observed, *, recent_seconds=30, internal_symbol_statuses=False):
    """Safe counts/benchmark statuses; a current-looking snapshot is not NBBO.

    Use actual observation time, never simulated or later quote at an earlier
    decision. The provider update_time spans sessions and fields, so even an
    in-window present spread cannot certify independent bid/ask freshness.
    """
    names = _symbols(symbols)
    o, c, a = map(_dt, (opening, closing, observed))
    if not o < c <= o + timedelta(hours=7) or type(recent_seconds) is not int or recent_seconds <= 0:
        raise ValueError('invalid snapshot context')
    d = _data(payload)
    rows = d.get('snapshot_list') if d is not None else None
    if not isinstance(rows, list):
        return {'status': 'unavailable', 'expected': len(names), 'snapshot_recent': 0,
                'independently_timed_bbo': 0, 'counts': {'unavailable': len(names)}}
    requested = {code(s) for s in names}
    by = defaultdict(list)
    bad = 0
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('code'), str) or row['code'] not in requested:
            bad += 1
            continue
        by[row['code']].append(row)
    skipped = defaultdict(list)
    skip = payload.get('skipped', [])
    if not isinstance(skip, list):
        return {'status': 'malformed_skipped', 'expected': len(names), 'snapshot_recent': 0,
                'independently_timed_bbo': 0, 'counts': {'unavailable': len(names)}}
    for row in skip:
        if not isinstance(row, dict) or not isinstance(row.get('code'), str) or row['code'] not in requested:
            bad += 1
            continue
        reason = row.get('reason')
        skipped[row['code']].append(reason if reason in ('permission_denied','unsupported','invalid_symbol') else 'other_skip')
    statuses = {}
    for s in names:
        k = code(s); rr = by[k]; ss = skipped[k]
        if len(rr) > 1 or len(ss) > 1 or rr and ss:
            status = 'ambiguous'
        elif not rr:
            status = ss[0] if ss else 'missing'
        else:
            row = rr[0]; stamp = _ms(row.get('update_time'))
            bp, ap = row.get('bid_price'), row.get('ask_price')
            if stamp is None or stamp > a:
                status = 'invalid_or_future_timestamp'
            elif row.get('data_date') != stamp.astimezone(NY).date().isoformat():
                status = 'date_mismatch'
            elif not o <= a < c or not o <= stamp < c:
                status = 'outside_regular_session'
            elif a - stamp > timedelta(seconds=recent_seconds):
                status = 'stale_snapshot'
            elif row.get('suspension') is not False or row.get('sec_status') != 'NORMAL':
                status = 'security_status_unverified'
            elif not _positive(row.get('last_price')):
                status = 'invalid_last_price'
            elif not _positive(bp) or not _positive(ap) or bp > ap:
                status = 'invalid_spread'
            elif not _positive(row.get('bid_vol')) or not _positive(row.get('ask_vol')):
                status = 'invalid_size'
            else:
                status = 'recent_snapshot_unverified_bbo_age'
        statuses[s] = status
    counts = dict(Counter(statuses.values()))
    return {'status': 'diagnostic_only', 'expected': len(names), 'returned': sum(bool(by[code(s)]) for s in names),
            'snapshot_recent': counts.get('recent_snapshot_unverified_bbo_age', 0),
            'independently_timed_bbo': 0, 'unexpected_rows': bad, 'counts': counts,
            'benchmarks': {s: statuses[s] for s in BENCHMARKS if s in statuses},
            **({'_symbol_statuses': statuses} if internal_symbol_statuses is True else {})}


def minute_receipt(payload, symbol, opening, closing, observed, through):
    """Report two explicit timestamp-label hypotheses, prices never imputed.

    A timestamp-only record is not a price. Exclude after-hours, premarket,
    wrong symbol, current/uncompleted and duplicated buckets. Never silently
    equate provider time labels with IEX bars; admission remains blocked until
    matched historical/live evidence confirms the convention.
    """
    key = code(symbol); o,c,a,t = _window(opening,closing,observed,through)
    n = (t - o) // MINUTE
    d = _data(payload)
    raw = d.get('section_list') if d is not None else None
    precision = d.get('volume_precision') if d is not None else None
    rows = defaultdict(list); unexpected = 0
    if isinstance(raw, list):
        for sec in raw:
            if not isinstance(sec, dict) or sec.get('code') != key or sec.get('trade_section') != 'US_REGULAR' or not isinstance(sec.get('point_list'), list):
                unexpected += 1
                continue
            for p in sec['point_list']:
                stamp = _ms(p.get('time')) if isinstance(p,dict) else None
                if stamp is None or stamp.second or stamp.microsecond:
                    unexpected += 1; continue
                rows[stamp].append(p)
    def audit(offset):
        counts = Counter()
        valid_indices = set()
        for i in range(n):
            stamp = o + (i + offset)*MINUTE
            rr = rows[stamp]
            if len(rr) > 1:
                counts['ambiguous'] += 1; continue
            if not rr:
                counts['missing'] += 1; continue
            row = rr[0]
            prices = [row.get(k) for k in ('open','high','low','cur_price')]
            if all(v is None for v in prices):
                counts['unpriced_placeholder'] += 1; continue
            if not all(_positive(v) for v in prices):
                counts['invalid_price'] += 1; continue
            op,hi,lo,cl = prices
            if not lo <= min(op,cl) <= max(op,cl) <= hi:
                counts['invalid_ohlc'] += 1; continue
            if type(precision) is not int or not 0 <= precision <= 6 or not _nonneg_int(row.get('volume')) or row['volume'] == 0:
                counts['invalid_or_missing_volume'] += 1; continue
            counts['valid'] += 1
            valid_indices.add(i)
        return {'expected': n, 'valid': counts.get('valid',0), 'counts': dict(counts),
                'expected_five_minute_blocks': n//5,
                'complete_five_minute_blocks': sum(all(i in valid_indices for i in range(j,j+5)) for j in range(0,n-n%5,5))}
    return {'status': 'unavailable' if not isinstance(raw,list) else 'diagnostic_only',
            'symbol': symbol, 'matched_through': t.isoformat(), 'observed_at': a.isoformat(),
            'timestamp_convention': 'unverified', 'unexpected_sections_or_points': unexpected,
            'open_label': audit(0), 'close_label': audit(1), 'admitted_for_execution': False}
