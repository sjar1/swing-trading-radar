"""Offline sensitivity checks on the Bot 2 dry-run archives. No promotion."""
from bot2_sensitivity import load, grid, stats
from collections import Counter
import sys

def test_windows(early,dec):
    # Choose using only training outcomes. Recheck on two later blocks.
    for label in ("all","before_1130","after_1130","one_per_symbol"):
        def subset(days):
            out=[]
            for d in days:
                seen=set()
                events=[]
                for c in sorted(d["rows"]+d["trials"],key=lambda x:(x["decision"],"trial" in x)):
                    if c.get("trial") not in (None,"higher_low","opening_range","tight_range","failed_breakdown","vwap_reclaim"):
                        continue
                    if c["signal"]!="qualified" or not c.get("context_test"):
                        continue
                    if label=="one_per_symbol" and c["symbol"] in seen:
                        continue
                    if label=="before_1130" and c["decision"][11:16]>="11:30":
                        continue
                    if label=="after_1130" and c["decision"][11:16]<"11:30":
                        continue
                    events.append(c)
                    seen.add(c["symbol"])
                out.append(dict(rows=events,trials=[]))
            return out
        data=subset(early+dec)
        split=len(early)-50
        eligible=positive=resilient=replicated=0
        best=None
        distinct=set()
        lookup={(c["symbol"],c["decision"]):c for d in data for c in d["rows"]}
        for key,s in grid(data,True):
            train=s[:split]
            n,net,stress,u=stats(train)
            if n<30:
                continue
            eligible+=1
            if stress<=0:
                continue
            positive+=1
            by=Counter()
            for day in train:
                for name,ts,exit_time in day[4]:
                    c=lookup[name,ts]
                    by[name]+=round(100*c.get("cap_"+str(key["exit_minutes"]),c)["net"])-2*c["qty"]
            assert sum(by.values())==stress
            score=stress-max(max(by.values()),max(x[2] for x in train))
            if score<=0:
                continue
            resilient+=1
            distinct.add(tuple(x[4] for x in train))
            val=stats(s[split:len(early)])
            if val[0]>=10 and val[2]>0:
                replicated+=1
            if best is None or score>best[0]:
                best=(score,key,stats(train),val,stats(s[len(early):]))
        print(label,eligible,positive,resilient,len(distinct),replicated,best,flush=True)

if __name__=="__main__":
    early,dec=map(load,sys.argv[1:])
    assert len(early)==220 and len(dec)==12 and early[-1]["through"]<dec[0]["through"]
    test_windows(early[14:],dec)
