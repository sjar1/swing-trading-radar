"""Offline verification of the DIA-only aggregate recovery-path receipt.

Neither this review nor the historical diagnostic creates market prices,
changes a strategy, infers executable quotes, or proves future profitability.
"""
import argparse
import json
from pathlib import Path
from datetime import timedelta
from bot2_feed_overlap import audit
from bot2_gap_retry import dia_quote_plan,DIA_REQUEST_CAP,DIA_WALL_START_SECONDS,DIA_TRADE_PAGES
from bot2_data_confidence import timestamp

CLASS={'no_reported_trade','known_price_updating_trade','condition_unknown','only_price_excluded_trades'}
BAR_PART={'identical_valid','revised_valid','lost_valid','valid_alternate_for_gap','still_missing_or_invalid'}
QUOTE_PART={'sampled','quote_pair_unavailable','quote_pair_fresh','iex_sign_agree','iex_sign_disagree',
            'sip_sign_unknown','sip_sign_agree','sip_sign_disagree','dia_only_context_headroom'}


def counts(d,allowed,limit):
    if not isinstance(d,dict) or set(d)-allowed or any(type(v) is not int or not 0<=v<=limit for v in d.values()):
        raise ValueError('Invalid DIA aggregate counts')
    return lambda key:d.get(key,0)


def review(report,frozen,published):
    base=audit(report,frozen,published)
    if base['comparison_status']!='bounded':return {'status':'unavailable','reason':'matched feed receipt required'}
    section=report.get('dia_recovery_paths',{})
    if section.get('status')!='ok':return {'status':'unavailable','reason':section.get('reason','not captured')}
    d=section['data'];cutoff=timestamp(report['through']);n,picked=dia_quote_plan(frozen,cutoff)
    keys={t for b in picked for t in (b-timedelta(minutes=15),b)}
    if (d['version']!=1 or d['feed']!='iex' or d['through']!=report['through'] or d['status']!='diagnostic'
            or d['request_cap']!=DIA_REQUEST_CAP or d['wall_start_budget_seconds']!=DIA_WALL_START_SECONDS
            or type(d['requests']) is not int or not 0<=d['requests']<=DIA_REQUEST_CAP
            or (d['eligible_decisions'],d['sampled_decisions'],d['quote_endpoints'])!=(n,len(picked),len(keys))):
        raise ValueError('Invalid DIA receipt provenance or budget')
    expected=base['minutes'];present=base['benchmarks']['individual']['DIA']['iex'];missing=expected-present
    bars=d['alternate_bars'];trades=d['trade_census']
    if bars['status']=='ok':
        b=counts(bars['counts'],BAR_PART|{'invalid_alternate'},expected)
        if (bars['expected']!=expected or sum(b(k) for k in BAR_PART)!=expected or
            b('identical_valid')+b('revised_valid')+b('lost_valid')!=present or
            bars['consistent_recovery']!=(b('valid_alternate_for_gap') if not any(b(k) for k in ('revised_valid','lost_valid','invalid_alternate')) else 0)):
            raise ValueError('Invalid alternate bar partition')
    elif bars['status']!='unavailable':raise ValueError('Unknown alternate bar status')
    if type(trades.get('pages')) is not int or not 0<=trades['pages']<=DIA_TRADE_PAGES:raise ValueError('Invalid trade page count')
    if trades['status']=='ok':
        if trades['expected']!=expected or not 1<=trades['pages']<=DIA_TRADE_PAGES:raise ValueError('Wrong census window')
        a=counts(trades['missing_bar_minutes'],CLASS,missing);b=counts(trades['valid_bar_minutes'],CLASS,present)
        if sum(a(k) for k in CLASS)!=missing or sum(b(k) for k in CLASS)!=present:raise ValueError('Trade census minute partition mismatch')
        if type(trades['trades']) is not int or not 0<=trades['trades']<=10000*trades['pages']:raise ValueError('Invalid trade count')
        c=counts(trades['trade_conditions'],{'price_updating','price_excluded','condition_unknown'},trades['trades'])
        if sum(c(k) for k in ('price_updating','price_excluded','condition_unknown'))!=trades['trades']:raise ValueError('Trade condition total mismatch')
        if a('known_price_updating_trade')+b('known_price_updating_trade')>c('price_updating'):raise ValueError('Trade update support mismatch')
    elif trades['status']!='unavailable':raise ValueError('Unknown trade status')
    statuses=d['quote_endpoint_status'];allowed={'fresh','wide_quote','invalid_quote','no_prior_quote','ambiguous_latest_quote'}
    if any(not (k in allowed or k.startswith('unavailable_')) for k in statuses):raise ValueError('Unknown quote status')
    counts(statuses,set(statuses),len(keys))
    if sum(statuses.values())!=len(keys):raise ValueError('Quote endpoint denominator mismatch')
    groups=d['quote_comparison']
    if set(groups)!={'iex_pair_present','iex_pair_missing'}:raise ValueError('Unexpected quote strata')
    sampled=fresh=0
    for label,g in groups.items():
        a=counts(g,QUOTE_PART,len(picked));s=a('sampled');f=a('quote_pair_fresh')
        if (f+a('quote_pair_unavailable')!=s or a('sip_sign_unknown')+a('sip_sign_agree')+a('sip_sign_disagree')!=f
                or a('iex_sign_agree')+a('iex_sign_disagree')!=(f if label=='iex_pair_present' else 0)
                or not 0<=a('dia_only_context_headroom')<=(f if label=='iex_pair_missing' else 0)):
            raise ValueError('Quote pair accounting mismatch')
        sampled+=s;fresh+=f
    if sampled!=len(picked) or fresh>statuses.get('fresh',0) or (fresh and statuses.get('fresh',0)<2):
        raise ValueError('Invalid quote sample total')
    entry=report['feeds']['iex']['quality'].get('entry_window_audit',{})
    if entry.get('status')=='ok':
        q=entry['data'];valid=q['proxies']['DIA']['valid_minute_direction']
        if q['entry_decisions']!=n or type(valid) is not int or not 0<=valid<=n or (
            groups['iex_pair_present'].get('sampled',0)>valid or groups['iex_pair_missing'].get('sampled',0)>n-valid):
            raise ValueError('Quote strata disagree with original entry coverage')
        if groups['iex_pair_missing'].get('dia_only_context_headroom',0)>q['benchmark_windows']['only_dia_missing']:
            raise ValueError('DIA headroom exceeds original missing context')
    return dict(status='validated',session=base['session'],minutes=expected,original_valid=present,original_missing=missing,
                alternate_bars=bars,trade_census=trades,quotes=groups,quote_endpoints=statuses,requests=d['requests'],
                caveat='Retrospective matched data only; no synthetic bar, live receipt, entry eligibility or profitability inferred.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    args=p.parse_args();print(json.dumps(review(json.loads(args.report.read_text()),json.loads(args.frozen.read_text()),args.published),indent=2,allow_nan=False))
