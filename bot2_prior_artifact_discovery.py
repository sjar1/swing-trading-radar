"""Research-only, exact-name prior regular-session SIP artifact discovery.

No networking, credentials, orders, retries, writes, or collector integration.
Read-only adapters supply independently fetched exact artifact listings, run
metadata, and archive bytes. Do not search recent successful run lists: skip
runs can crowd out real captures. Only serialized close-slot evidence is
admitted; an unavailable close is not replaced with another date or a manual
diagnostic. Published commitments are not a verification of underlying volume.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from io import BytesIO
import json
import re
from zipfile import ZipFile
from intraday_calendar import NY
from bot2_data_cohort import validate, rank
from bot2_data_confidence import timestamp
from bot2_data_fallback import valid_result, MAX_ATTEMPTS
from bot2_sip_commitment import audit_commitment

REPO = 'sjar1/swing-trading-radar'
REPO_ID = 1461639140
COLLECTOR_ID, EXPANDED_ID = 464002220, 462557323
COLLECTOR = '.github/workflows/bot2-data-quality.yml'
EXPANDED = '.github/workflows/bot2-expanded.yml'
FROZEN_SUFFIX = 'be1c39be6b8fdf8495960f451c74cd8d1a407e98'
HEX = re.compile(r'[a-f0-9]{40}')
DIGEST = re.compile(r'sha256:[a-f0-9]{64}')
ZIP_CAP = 4_000_000
MEMBER_CAP = {'bot2-attempt.json': 16_384, 'summary.json': 5_000_000,
              'session.json': 10_000_000}


class Unavailable(ValueError):
    """Unverified evidence: no candidate should be passed to the collector."""


def check(ok, reason):
    if not ok:
        raise Unavailable(reason)


def natural(x):
    return type(x) is int and x > 0


def unique(items):
    result = {}
    for k, v in items:
        check(k not in result, 'duplicate JSON key')
        result[k] = v
    return result


def nonfinite(_):
    raise Unavailable('nonfinite JSON constant')


def listing(fetch, name, cap):
    obj = fetch(name)
    check(isinstance(obj, dict), 'missing listing')
    rows = obj.get('artifacts')
    check(isinstance(rows, list) and type(obj.get('total_count')) is int
          and obj['total_count'] == len(rows) <= cap, 'incomplete or ambiguous exact-name listing')
    seen = set()
    for a in rows:
        check(isinstance(a, dict) and a.get('name') == name
              and natural(a.get('id')) and a['id'] not in seen
              and a.get('expired') is False
              and natural(a.get('size_in_bytes')) and a['size_in_bytes'] <= ZIP_CAP
              and isinstance(a.get('digest'), str) and DIGEST.fullmatch(a['digest']),
              'invalid artifact identity, expiry, size or digest')
        seen.add(a['id'])
    return rows


def trusted_run(fetch, rid, workflow_id, path, events, day, cutoff, require_success=True):
    check(natural(rid), 'invalid run identifier')
    r = fetch(rid)
    check(isinstance(r, dict) and r.get('id') == rid
          and r.get('workflow_id') == workflow_id and r.get('path') == path
          and r.get('head_branch') == 'main' and r.get('event') in events
          and r.get('status') == 'completed' and type(r.get('run_attempt')) is int
          and r['run_attempt'] == 1 and isinstance(r.get('head_sha'), str)
          and HEX.fullmatch(r['head_sha'])
          and all(r.get(k, {}).get('id') == REPO_ID and r[k].get('full_name') == REPO
                  for k in ('repository', 'head_repository')), 'untrusted run or ambiguous retry')
    start, end = timestamp(r['run_started_at']), timestamp(r['updated_at'])
    check(start.astimezone(NY).date() == day and start <= end <= cutoff,
          'run timing outside prior session or cutoff')
    if require_success:
        check(r.get('conclusion') == 'success', 'producer not successful')
    else:
        check(r.get('conclusion') in ('success', 'failure', 'cancelled', 'timed_out'),
              'unknown attempt conclusion')
    return r


def artifact_time(a, r, day, cutoff):
    m = a.get('workflow_run', {})
    at = timestamp(a['created_at'])
    check(m.get('id') == r['id'] and m.get('head_branch') == 'main'
          and m.get('head_sha') == r['head_sha']
          and m.get('repository_id') == REPO_ID == m.get('head_repository_id')
          and timestamp(r['run_started_at']) <= at <= timestamp(r['updated_at'])
          and at < cutoff and at.astimezone(NY).date() == day,
          'artifact run provenance or chronology mismatch')
    return at


def archive(read, a, member):
    raw = read(a['id'])
    check(isinstance(raw, bytes) and len(raw) == a['size_in_bytes']
          and sha256(raw).hexdigest() == a['digest'][7:], 'ZIP digest or size mismatch')
    with ZipFile(BytesIO(raw)) as z:
        files = z.infolist()
        check(len(files) == 1 and files[0].filename == member and not files[0].flag_bits & 1
              and 0 < files[0].file_size <= MEMBER_CAP[member], 'wrong or unsafe ZIP member')
        with z.open(files[0]) as f:
            data = f.read(MEMBER_CAP[member]+1)
        check(len(data) == files[0].file_size, 'ZIP member size mismatch')
    obj = json.loads(data, object_pairs_hook=unique, parse_constant=nonfinite)
    check(isinstance(obj, dict), 'archive object required')
    return obj


@dataclass(frozen=True)
class PriorEvidence:
    session: str
    marker_id: int
    closed_id: int
    frozen_id: int
    run_id: int
    published: datetime
    report: dict
    frozen: dict
    commitments: dict
    attempts: int

    def summary(self):
        return dict(status='published_metadata_valid', session=self.session,
                    marker_id=self.marker_id, closed_id=self.closed_id,
                    frozen_id=self.frozen_id, run_id=self.run_id,
                    attempts=self.attempts, published=self.published.isoformat(),
                    commitments=self.commitments, history_values_verified=False)


def discover(prior_day, as_of, fetch_listing, fetch_run, read_zip):
    """Return authenticated prior evidence or raise Unavailable.

    At most 2 exact close markers, 2 exact aggregate names and 1 exact frozen
    name; at most 2 marker+2 aggregate+1 frozen ZIPs. No general run-list query.
    Multiple successful closing receipts are ambiguous, not a selection
    opportunity. A failed first attempt consumes its marker and is not reused.
    """
    day = date.fromisoformat(prior_day)
    cutoff = timestamp(as_of)
    check(day.isoformat() == prior_day and day.weekday() < 5
          and day < cutoff.astimezone(NY).date(), 'prior completed regular date required')
    opened = datetime.combine(day, time(9, 30), NY)
    close = datetime.combine(day, time(16), NY)
    due = close + timedelta(minutes=35)
    markers = listing(fetch_listing, 'bot2-data-quality-attempt-'+prior_day+'-close', MAX_ATTEMPTS)
    check(bool(markers), 'no exact close attempt marker')
    good = []
    seen = set()
    for a in markers:
        rid = a.get('workflow_run', {}).get('id')
        check(natural(rid) and rid not in seen, 'duplicate close attempt run')
        seen.add(rid)
        r = trusted_run(fetch_run, rid, COLLECTOR_ID, COLLECTOR,
                        ('workflow_run', 'schedule'), day, cutoff, False)
        marked = artifact_time(a, r, day, cutoff)
        check(marked >= due, 'close marker before slot')
        marker = archive(read_zip, a, 'bot2-attempt.json')
        gate = marker.get('gate', {})
        trigger = r['event']
        check(marker.get('run_id') == str(rid) and marker.get('trigger') == trigger
              and gate.get('ready') is True and gate.get('session') == prior_day
              and gate.get('slot') == 'close' and timestamp(gate.get('due')) == due
              and gate.get('reason') == ('same_day_due' if trigger == 'schedule' else 'overdue_primary_fallback'),
              'marker gate does not prove exact close slot')
        if trigger == 'workflow_run':
            upstream = trusted_run(fetch_run, gate.get('upstream_run_id'), EXPANDED_ID, EXPANDED,
                                   ('workflow_run','schedule','workflow_dispatch','push'), day, cutoff)
            done = timestamp(upstream['updated_at'])
            check(due <= done <= marked and marked >= due+timedelta(minutes=15)
                  and marked-done <= timedelta(minutes=45), 'invalid trusted fallback upstream')
        rows = listing(fetch_listing, f'bot2-data-quality-{prior_day}-{rid}', 1)
        if not rows:
            continue  # consumes one bounded attempt, not a valid capture
        check(r['conclusion'] == 'success', 'aggregate from unsuccessful producer')
        aggregate = rows[0]
        published = artifact_time(aggregate, r, day, cutoff)
        report = archive(read_zip, aggregate, 'summary.json')
        check(valid_result(report, prior_day, 'close')
              and report['status'] == 'closed'
              and report.get('collection_trigger') == trigger
              and report.get('schedule_gate' if trigger == 'schedule' else 'fallback_gate') == gate
              and marked <= timestamp(report['captured_at']) <= published
              and timestamp(report['through']) == close-timedelta(minutes=1),
              'not a verified completed close receipt')
        good.append((a, aggregate, rid, published, report))
    check(len(good) == 1, 'no unique successful close receipt')
    a, aggregate, rid, published, report = good[0]
    rows = listing(fetch_listing, f'bot2-frozen-{prior_day}-{FROZEN_SUFFIX}', 1)
    check(len(rows) == 1, 'missing exact prior frozen archive')
    f = rows[0]
    fr = trusted_run(fetch_run, f.get('workflow_run', {}).get('id'), EXPANDED_ID,
                     EXPANDED, ('workflow_run','schedule','workflow_dispatch','push'), day, cutoff)
    frozen_at = artifact_time(f, fr, day, cutoff)
    frozen = archive(read_zip, f, 'session.json')
    validate(frozen)
    check(frozen['window']['date'] == prior_day
          and timestamp(frozen['window']['open']) == opened
          and timestamp(frozen['window']['close']) == close
          and timestamp(fr['run_started_at']) <= timestamp(frozen['frozen_at']) <= frozen_at < opened
          and len(frozen['volumes']) == 500 and len(rank(frozen)) == 26,
          'wrong full-session pre-open frozen roster')
    commitments = {g: audit_commitment(report, frozen, published, g)
                   for g in ('universe', 'quality_cohort')}
    check(all(v['status'] == 'published_metadata_valid' and v['regular_session_added']
              for v in commitments.values()), 'missing valid 500/26 SIP commitments')
    return PriorEvidence(prior_day, a['id'], aggregate['id'], f['id'], rid,
                         published, report, frozen, commitments, len(markers))


def next_roster(evidence, current):
    """Validate exact rollover dates and bound old-only recovery, not digest match."""
    validate(current)
    check(current['prior'][-1][:10] == evidence.session
          and timestamp(current['window']['open']) > evidence.published
          and len(current['volumes']) == 500 and len(rank(current)) == 26,
          'wrong next pre-open snapshot')
    check(all(evidence.report['feeds']['sip']['quality']['sip_prior_commitments'][g]['data']['opens']
              == current['prior'] for g in ('universe','quality_cohort')),
          'incompatible 14-session dates')
    rows = {}
    for g, old, new in (
            ('universe', set(evidence.frozen['volumes']), set(current['volumes'])),
            ('quality_cohort', set(rank(evidence.frozen)), set(rank(current)))):
        check(len(old-new) <= 26, 'removed-name recovery bound exceeded')
        rows[g] = dict(overlap=len(old & new), removed=sorted(old-new),
                       new_unverified=sorted(new-old), certified_matches=0)
    return dict(status='ready_for_separate_volume_verification', groups=rows,
                history_values_verified=False)


def discover_for_snapshot(current, as_of, fetch_listing, fetch_run, read_zip):
    """Integration boundary: require actual verified current frozen snapshot.

    Caller authenticates the current archive against its pre-open producer.
    Never guess a prior date from the wall clock or reuse yesterday's snapshot.
    """
    check(isinstance(current, dict), 'current frozen snapshot unavailable')
    validate(current)
    cutoff = timestamp(as_of)
    check(current['window']['date'] == cutoff.astimezone(NY).date().isoformat()
          and timestamp(current['frozen_at']) <= cutoff
          and len(current['volumes']) == 500 and len(rank(current)) == 26,
          'wrong current frozen snapshot or cutoff')
    a = discover(current['prior'][-1][:10], cutoff, fetch_listing, fetch_run, read_zip)
    return a, next_roster(a, current)
