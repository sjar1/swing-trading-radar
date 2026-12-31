"""Research-only near-boundary transport repair, no provider or credential I/O.

Calibrate independently paced provider leads ONLY from earlier session
aggregate receipt clocks. The next authorized evaluation keeps the original
decision cutoff, request membership, 5s age, 15m pair, and conflict veto.
This is a proposed schedule, not a market-data coverage estimate.
"""
from datetime import datetime, timedelta, date
from math import ceil
from collections import Counter
from hashlib import sha256
import json
import re

VERSION = "joint_near_boundary_v1"
WAVES = {"iex": ((0, 1, 2), (3, 4), (5,)), "moomoo": ((0,), (1,))}
SIZES = {"iex": (100, 100, 100, 100, 74, 30), "moomoo": (400, 104)}
STEP = .25
MARGIN = .25
MAX_LEAD = 4.0

def stamp(v):
    x = datetime.fromisoformat(v.replace("Z", "+00:00")) if isinstance(v, str) else v
    if not isinstance(x, datetime) or x.utcoffset() is None:
        raise ValueError("aware receipt clock required")
    return x

def _span(rows, provider, anchor_index):
    prefix = ("iex" if provider == "iex" else "mm") + f"_{anchor_index}_"
    n = len(SIZES[provider])
    # Authentic archive verification is performed by caller. Reject duplicate,
    # missing, failed, foreign-provider, out-of-order and reversed receipts.
    found = [r for r in rows if isinstance(r, dict) and str(r.get("name","")).startswith(prefix)]
    if len(found) != n or {r["name"] for r in found} != {prefix+str(i) for i in range(n)}:
        raise ValueError("incomplete anchor receipt census")
    by = {int(r["name"].rsplit("_",1)[1]): r for r in found}
    intervals = []
    prev = None
    for wave in WAVES[provider]:
        observed = []
        for i in wave:
            r = by[i]
            if r.get("provider") != ("alpaca" if provider == "iex" else "moomoo") or r.get("status") != "received":
                raise ValueError("bad source receipt")
            a,b = stamp(r["requested_at"]),stamp(r["received_at"])
            if a>b or (prev is not None and a<prev):
                raise ValueError("invalid receipt sequence")
            observed.append((a,b,i)); intervals.append((a,b,i))
        prev = max(b for a,b,i in observed)
    return intervals

def calibrate(joint, parallel, *, evaluation_session, locked_at, joint_sha256, parallel_sha256):
    """One exploratory timing plan; requires verified artifact digests outside
    this function. No fitting to the evaluation session or same-day retuning."""
    day = date.fromisoformat(evaluation_session)
    lock = stamp(locked_at)
    if not all(isinstance(s,str) and re.fullmatch("[a-f0-9]{64}",s) for s in (joint_sha256,parallel_sha256)):
        raise ValueError("archive digest required")
    if (joint.get("version")!="bot2_joint_context_pilot_v1" or
        joint.get("status")!="completed_diagnostic_only" or
        parallel.get("version")!="priority_parallel_snapshot_3_2_1_v1" or
        parallel.get("status")!="complete_transport_snapshot" or
        joint.get("session")!=parallel.get("session") or
        date.fromisoformat(joint["session"])>=day or
        lock<max(stamp(joint["finished_at"]),stamp(parallel["completed"])) or
        lock.date()>=day or joint.get("snapshot_id")!=parallel.get("snapshot_id") or
        joint.get("orders_submitted")!=0 or parallel.get("orders_submitted")!=0 or
        joint.get("admitted_for_execution") is not False or parallel.get("execution_admitted") is not False or
        joint.get("subscriptions_created")!=0 or parallel.get("retries")!=0 or
        joint.get("request_counts")!={"moomoo":8,"alpaca":26} or parallel.get("attempted_requests")!=6 or
        parallel.get("all_received_before_deadline") is not True):
        raise ValueError("ineligible earlier calibration")
    traces = {p:[] for p in WAVES}
    for i in range(2):
        for p in WAVES:
            intervals = _span(joint["requests"],p,i)
            start=min(a for a,b,k in intervals); end=max(b for a,b,k in intervals)
            traces[p].append((end-start).total_seconds())
    a,b=stamp(parallel["started"]),stamp(parallel["completed"])
    if not 0<=(b-a).total_seconds()<=MAX_LEAD:
        raise ValueError("invalid parallel snapshot clock")
    traces["iex"].append((b-a).total_seconds())
    leads={}
    for p,spans in traces.items():
        lead=ceil((max(spans)+MARGIN)/STEP)*STEP
        if not 0<lead<=MAX_LEAD:
            raise ValueError("transport not eligible for near-boundary test")
        leads[p]=lead
    body=dict(version=VERSION,source_session=joint["session"],evaluation_session=evaluation_session,
              locked_at=lock.isoformat(),archive_sha256=[joint_sha256,parallel_sha256],
              observed_spans=traces,leads_seconds=leads,age_seconds=5,
              original_lead_seconds=4,extra_requests=0,execution_admitted=False,
              evidence="transport_calibration_only")
    body["plan_digest"]=sha256(json.dumps(body,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return body

def replay(plan):
    """Pure transport counterfactual. Assumes identical future service times,
    never shifts a recorded event timestamp or estimates fresh symbols."""
    return {p:dict(lead_seconds=plan["leads_seconds"][p],tested_spans=len(v),
            before_deadline=sum(x<plan["leads_seconds"][p] for x in v),
            minimum_modeled_headroom=round(plan["leads_seconds"][p]-max(v),6),
            lead_reduction=round(4-plan["leads_seconds"][p],6),
            predicted_fresh_symbols=None) for p,v in plan["observed_spans"].items()}

def provider_window(plan, provider, decision):
    body={k:v for k,v in plan.items() if k!="plan_digest"}
    if (plan.get("version")!=VERSION or
        sha256(json.dumps(body,sort_keys=True,separators=(",",":")).encode()).hexdigest()!=plan.get("plan_digest") or
        plan.get("age_seconds")!=5 or plan.get("extra_requests")!=0):
        raise ValueError("unverified frozen timing plan")
    d=stamp(decision)
    if d.date().isoformat()!=plan["evaluation_session"] or stamp(plan["locked_at"])>=d:
        raise ValueError("wrong or unregistered evaluation clock")
    lead=plan["leads_seconds"][provider]
    if not isinstance(lead,(int,float)) or isinstance(lead,bool) or not 0<lead<=MAX_LEAD:
        raise ValueError("invalid lead")
    return d-timedelta(seconds=lead),d

def capture_provider(plan,provider,decision,*,clock,wait_until,read,run_wave):
    """Injected, bounded offline-testable provider worker. A production
    caller must separately authorize any actual market-data access. Call
    providers concurrently via their separate starts, never retry.
    A result at or after cutoff is unknown, not admitted. Payloads returned
    only to caller memory for existing strict audit, never written by module.
    """
    start,end=provider_window(plan,provider,decision)
    wait_until(start)
    receipts={}; attempted=set(); stopped=None; previous_end=start
    for wave in WAVES[provider]:
        if stopped or stamp(clock())>=end:break
        def one(i):
            a=stamp(clock())
            if not previous_end<=a<end:
                return i,False,a,a,None,"outside_window"
            try:
                payload=read(i); b=stamp(clock())
            except Exception:
                return i,True,a,stamp(clock()),None,"read_failed"
            if not a<=b<end or not isinstance(payload,dict):
                return i,True,a,b,None,"late_or_invalid"
            return i,True,a,b,payload,"received"
        rows=run_wave(wave,one)
        if not isinstance(rows,(list,tuple)) or sorted(x[0] for x in rows)!=list(wave):
            raise ValueError("wrong wave receipt census")
        for i,called,a,b,payload,status in rows:
            if called:attempted.add(i)
            if status=="received":receipts[i]=dict(requested_at=a,received_at=b,payload=payload)
            else:stopped="failed_or_late_wave"
        previous_end=max((b for i,called,a,b,payload,status in rows if called),default=previous_end)
    return dict(receipts=receipts,attempted=len(attempted),missing_batches=len(SIZES[provider])-len(receipts),
                stopped=stopped or ("cutoff" if len(receipts)<len(SIZES[provider]) else None),
                cutoff=end,execution_admitted=False)
