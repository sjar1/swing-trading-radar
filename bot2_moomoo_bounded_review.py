"""Offline incremental quote-push evidence reducer. No socket, auth or orders.

The caller must supply chronological actual receive times and independently
attest uninterrupted transport. Never store raw frames, MPIDs or credentials.
The proposed larger finite traffic budget is research-only, not a live pin.
"""
from collections import Counter
from datetime import timedelta
from bot2_data_confidence import timestamp
from bot2_moomoo_readonly import _ms, code, BENCHMARKS
from bot2_moomoo_stream_review import _bar, _book, _rosters
from bot2_ranked_data_challenger import digest

M = timedelta(minutes=1)
SEC = timedelta(seconds=1)
MESSAGE_LIMIT = 2 * 1024**2
WIRE_LIMIT = 1024**3
FRAME_LIMIT = 500_000
# Includes alignment warmup and 15-second tail; cleanup has its own budget.
TAIL = 15 * SEC
STOP_REASONS = ('transport_lost', 'clock_regression', 'hard_timeout',
                'wire_budget', 'frame_budget', 'message_budget',
                'invalid_size', 'provider_error', 'caller_stopped')
PUSH_TYPES = ('KLINE','ORDER_BOOK','MARKET_STATE','QUOTE','TICKER','BROKER_QUEUE')


def benchmark_book_plan(proposal):
    """Research proposal: same 30 minute streams, only four benchmark books.
    It sacrifices 26 stock books; never substitutes for the earlier pilot.
    No requests; explicit future owner approval required.
    """
    bars,books=_rosters(proposal)
    if len(bars)!=30 or len(books)!=30 or proposal['allocated']!=60:
        raise ValueError('require exact original 60-unit proposal')
    p=dict(proposal,stock_book_count=0,allocated=34,remaining=proposal['remaining']+26,
        order_book=[code(s) for s in BENCHMARKS],book_roster_sha256=digest(BENCHMARKS))
    _rosters(p)
    return p


class BoundedReview:
    """Latest-value state bounded by 30*(5+1) bars + 30*2 books.

    Checkpoints freeze before processing a receipt at the exact boundary.
    A later revision cannot rewrite a recorded earlier checkpoint. Silence
    is not proof of market activity; caller must attest continuity separately.
    """
    def __init__(self, proposal, opening, closing, start, *,
                 wire_limit=WIRE_LIMIT, frame_limit=FRAME_LIMIT):
        bars, books = _rosters(proposal)
        self.o, self.c, self.s = map(timestamp, (opening, closing, start))
        self.end = self.s + 5*M
        self.tail = self.end + TAIL
        if (len(bars)!=30 or len(books) not in (4,30) or proposal['allocated']!=len(bars)+len(books)
            or self.c-self.o!=390*M or not self.o<=self.s<self.tail<=self.c
            or self.s.second or self.s.microsecond
            or type(wire_limit) is not int or not 0<wire_limit<=WIRE_LIMIT
            or type(frame_limit) is not int or not 0<frame_limit<=FRAME_LIMIT):
            raise ValueError('invalid bounded 30-symbol regular window')
        self.bars=tuple(bars); self.books=tuple(books)
        self.bar_codes={code(s):s for s in bars}
        self.book_codes={code(s):s for s in books}
        self.bar_state={}; self.book_state={}; self.at_close={}
        self.counts=Counter(); self.schema=Counter()
        self.wire=0; self.frames=0; self.warmup=0; self.in_window=0
        self.wire_limit=wire_limit; self.frame_limit=frame_limit
        self.cursor=self.s-M; self.stop_reason=None
        self.checkpoints=[]; self.max_states=0
        self.finish_at=None; self.continuity=False

    def _halt(self, reason):
        if self.stop_reason is None:self.stop_reason=reason
        return False

    def _advance(self, a):
        if self.stop_reason or self.finish_at is not None:return False
        if a<self.cursor:return self._halt('clock_regression')
        if a>self.tail:a=self.tail
        while len(self.checkpoints)<5:
            t=self.s+(len(self.checkpoints)+1)*M
            if a<t:break
            # Archive only the latest compact candidate at the *actual*
            # boundary, for the later retrospective stability comparison.
            for sym in BENCHMARKS:
                for mode,label in (('open_label',t-M),('close_label',t)):
                    row=self.bar_state.get((sym,label))
                    if row is not None and row[2]<t:
                        self.at_close[(mode,sym,t)]=row
            self.checkpoints.append(self._receipt(t, len(self.checkpoints)+1))
        self.cursor=a
        return True

    def tick(self, at):
        """Caller-observed clock advance while transport is healthy."""
        return self._advance(timestamp(at))

    def _latest(self, state, key, sent, item, kind, received):
        old=state.get(key)
        if old is not None:
            if sent<old[0]:
                self.counts[kind+'_older_ignored']+=1;return
            if sent==old[0]:
                if old[1]!=item:
                    state[key]=(sent,None,received)
                    self.counts[kind+'_same_send_conflict']+=1
                else:self.counts[kind+'_latest_repeat']+=1
                return
            self.counts[kind+'_newer_revision']+=1
        state[key]=(sent,item,received)
        self.max_states=max(self.max_states,len(self.bar_state)+len(self.book_state))

    def ingest(self, received_at, frame, wire_bytes):
        """True means within local budget, not a usable market observation."""
        a=timestamp(received_at)
        if self.stop_reason or self.finish_at is not None:return False
        # The supplied actual clock is recorded before handling a new frame.
        if not self._advance(a):return False
        if a>=self.tail:return False
        if type(wire_bytes) is not int or wire_bytes<=0:
            return self._halt('invalid_size')
        self.frames+=1;self.wire+=wire_bytes
        if wire_bytes>MESSAGE_LIMIT:return self._halt('message_budget')
        if self.wire>self.wire_limit:return self._halt('wire_budget')
        if self.frames>self.frame_limit:return self._halt('frame_budget')
        if isinstance(frame,dict) and 'ret_code' in frame and (type(frame['ret_code']) is not int or frame['ret_code']!=0):
            return self._halt('provider_error')
        if a<self.s:
            self.warmup+=1;return True
        self.in_window+=1
        if not isinstance(frame,dict):
            self.counts['malformed_frame']+=1;return True
        sent=_ms(frame.get('timestamp'))
        if sent is None or not self.o<=sent<=a:
            self.counts['invalid_send_time']+=1;return True
        kind=frame.get('type');raw=frame.get('symbol');data=frame.get('data')
        if kind not in ('KLINE','ORDER_BOOK'):
            self.counts['other_frame']+=1;return True
        roster=self.bar_codes if kind=='KLINE' else self.book_codes
        if not isinstance(raw,str) or raw not in roster or not isinstance(data,dict):
            self.counts['unrequested_or_malformed']+=1;return True
        sym=roster[raw]
        if kind=='KLINE':
            rows=data.get('kl_list')
            if data.get('period')!='1m' or data.get('adjust')!='none' or not isinstance(rows,list) or len(rows)>390:
                self.counts['wrong_dimension']+=1;return True
            for r in rows:
                try:val=_bar(r)
                except (ValueError,OverflowError,TypeError):val=None
                label=val[0] if val else _ms(r.get('time_ms')) if isinstance(r,dict) else None
                if not val:self.counts['invalid_bar']+=1
                if label is None or label.second or label.microsecond or not self.s<=label<=self.end:
                    self.counts['bar_outside_labels']+=1;continue
                self._latest(self.bar_state,(sym,label),sent,val[1] if val else None,'bar',a)
        else:
            # Census only of a fixed whitelist, no arbitrary values or MPIDs.
            for field in ('exchange','data_time_ms','bid_list','ask_list'):
                if field in data:self.schema['book_has_'+field]+=1
            v=data.get('exchange')
            self.schema['book_venue_'+(v if v in ('NASDAQ','ARCA') else 'unknown')]+=1
            for field in ('bid_list','ask_list'):
                side=data.get(field)
                if isinstance(side,list) and side and isinstance(side[0],dict) and 'mpid' in side[0]:
                    self.schema['book_top_'+field+'_has_mpid']+=1
            try:venue,item=_book(data)
            except (ValueError,OverflowError,TypeError):
                venue,item=(v,None) if v in ('NASDAQ','ARCA') else (None,None)
            if venue is None:self.counts['unknown_venue_book']+=1;return True
            if not isinstance(item,tuple) or not self.o<=item[0]<=sent:item=None
            self._latest(self.book_state,(sym,venue),sent,item,'book',a)
        return True

    def _receipt(self, cutoff, n):
        labels={}
        for name,offset in [('open_label',0),('close_label',1)]:
            planned=30*n;eligible=seen=candidate=invalid=0
            per=Counter()
            for j in range(n):
                end=self.s+(j+1)*M
                if end>=cutoff:continue
                eligible+=30
                label=self.s+(j+offset)*M
                for sym in self.bars:
                    old=self.bar_state.get((sym,label))
                    if old is None or old[2]>=cutoff:continue
                    seen+=1
                    if old[1] is None:invalid+=1
                    elif old[0]>=end:candidate+=1;per[sym]+=1
            labels[name]=dict(planned_slots=planned,eligible_completed_windows=eligible,
                structural_or_unobserved=planned-eligible,observed_eligible_labels=seen,
                candidate_post_close=candidate,eligible_missing_or_unfinalized=eligible-candidate,
                invalid_latest=invalid,benchmarks={s:per[s] for s in BENCHMARKS})
        fresh={s for (s,v),(_,item,received) in self.book_state.items()
               if received<cutoff and item is not None and 0<(cutoff-item[0]).total_seconds()<=5}
        return dict(cutoff=cutoff.isoformat(),labels=labels,fresh_explicit_venue_symbols=len(fresh),expected_explicit_venue_symbols=len(self.books),
                    national_bbo=0,bar_finality_verified=False)

    def finish(self, at, *, transport_continuity_attested=False, reason=None):
        a=timestamp(at)
        if self.finish_at is not None:raise ValueError('already finished')
        if reason is not None and reason not in STOP_REASONS:raise ValueError('unrecognized stop reason')
        if self.stop_reason is None:
            if a<self.cursor:self._halt('clock_regression')
            elif reason is not None or transport_continuity_attested is not True:
                # On loss, do not extend evidence to a later detection time.
                self._halt(reason or 'caller_stopped')
            else:self._advance(a)
        self.finish_at=self.cursor
        self.continuity=(transport_continuity_attested is True and self.stop_reason is None
                         and self.cursor==self.tail)
        if not self.continuity and self.stop_reason is None:self._halt('caller_stopped')
        r=self._receipt(self.cursor,5)
        return dict(status='completed_diagnostic_only' if self.continuity else 'incomplete',
            stop_reason=self.stop_reason,planned_start=self.s.isoformat(),
            planned_end=self.end.isoformat(),planned_tail=self.tail.isoformat(),
            last_observed_through=self.cursor.isoformat(),transport_continuity=self.continuity,
            reached_minute_boundaries=len(self.checkpoints),checkpoints=self.checkpoints,
            actual_receipt=r,checkpoints_finalized_as_market_evidence=False,frames=self.frames,warmup_frames=self.warmup,
            observed_frames=self.in_window,wire_bytes=self.wire,
            state_high_water=self.max_states,benchmark_boundary_states=len(self.at_close),retained_raw_frames=0,
            frame_counts=dict(self.counts),schema_presence_counts=dict(self.schema),
            final_bar_semantics_verified=False,admitted_for_execution=False)
