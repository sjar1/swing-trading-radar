"""Research-only in-memory input normalization for the cross-feed audit.

REST: request-start is the conservative *lower bound* for a post-close
observation, not an exchange publish time. Actual receive time is separate.
Push: top-level server-send time is a revision proxy, not finality. Both
timestamp label hypotheses remain unresolved. No network or persisted payload.
"""
from collections import defaultdict
from math import isfinite

from bot2_crossfeed_asof import _dt, M
from bot2_moomoo_readonly import _data, _ms, code

DOC_RT='https://open.moomoo.com/api/quote/realtime/rt-data'
DOC_PUSH='https://open.moomoo.com/api/quote/push/data-format'
MAX_POINTS=390+2  # regular labels incl boundaries; do not parse arbitrary history


def _bounds(opening,closing,first,received):
    o,c,s,a=map(_dt,(opening,closing,first,received))
    if not o<c or c-o!=390*M or not o<=s<=a<=c+24*60*M:
        raise ValueError('invalid receipt window')
    return o,c,s,a


def _row(source,symbol,label,revision,receipt,raw,keys,v):
    return dict(source=source,symbol=symbol,label=label,revision_at=revision,
                received_at=receipt,**dict(zip(('o','h','l','c'),(raw.get(k) for k in keys))),
                v=v,volume_unit='shares_per_minute' if v is not None else None)


def _rt_volume(v,precision):
    # Provider specifies scaled per-minute volume (volume / 10**precision).
    # Limit to verified numeric shape; never treat missing or zero as a trade.
    if type(v) is not int or not 0<v<=10**16 or type(precision) is not int or not 0<=precision<=6:
        return None
    return v/(10**precision) if precision else v


def _kline_volume(v):
    # Whole-unit US equity/ETF contract; no guessed cumulative normalization.
    if type(v) not in (int,float) or not 0<v<=10**16 or not isfinite(v) or int(v)!=v:
        return None
    return int(v)


def rt_observations(payload,symbol,opening,closing,requested_at,received_at):
    o,c,s,a=_bounds(opening,closing,requested_at,received_at)
    d=_data(payload); rows=d.get('section_list') if d is not None else None
    if not isinstance(rows,list) or len(rows)>8:
        raise ValueError('unavailable RT receipt')
    k=code(symbol); by=defaultdict(list)
    regular=0
    for section in rows:
        if not isinstance(section,dict) or section.get('code')!=k:
            raise ValueError('foreign RT section')
        if section.get('trade_section')!='US_REGULAR':
            continue
        regular+=1
        points=section.get('point_list')
        if not isinstance(points,list) or len(points)>MAX_POINTS:
            raise ValueError('malformed regular RT section')
        for p in points:
            t=_ms(p.get('time')) if isinstance(p,dict) else None
            if t is None or t.second or t.microsecond:
                raise ValueError('malformed RT label')
            if not o<=t<=c:
                raise ValueError('regular RT label outside session')
            by[t].append(p)
    if regular>1:
        raise ValueError('ambiguous regular RT sections')
    # Duplicated labels in one REST response are ambiguous even if identical.
    # Emit an invalid latest observation for the specific label, not a fill.
    return [_row('moomoo_rt',symbol,t,s,a,p[0] if len(p)==1 else {},
                 ('open','high','low','cur_price'),
                 _rt_volume(p[0].get('volume'),d.get('volume_precision')) if len(p)==1 else None)
            for t,p in sorted(by.items())]


def kline_observations(frame,symbol,opening,closing,received_at):
    if not isinstance(frame,dict) or frame.get('type')!='KLINE' or frame.get('symbol')!=code(symbol):
        raise ValueError('unexpected push scope')
    sent=_ms(frame.get('timestamp'))
    if sent is None:raise ValueError('missing push send time')
    o,c,s,a=_bounds(opening,closing,sent,received_at)
    d=frame.get('data')
    if (not isinstance(d,dict) or d.get('period')!='1m' or d.get('adjust')!='none'
            or not isinstance(d.get('kl_list'),list) or len(d['kl_list'])>MAX_POINTS):
        raise ValueError('wrong K-line dimension')
    result=[]
    for p in d['kl_list']:
        t=_ms(p.get('time_ms')) if isinstance(p,dict) else None
        if t is None or t.second or t.microsecond:
            raise ValueError('malformed K-line label')
        if not o<=t<=c:
            continue  # extended-session stream labels do not enter regular test
        result.append(_row('moomoo_kline',symbol,t,s,a,p,
            ('open_price','high_price','low_price','close_price'),_kline_volume(p.get('volume'))))
    return result
