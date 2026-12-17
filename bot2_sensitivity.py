"""Offline only. python bot2_sensitivity.py run42.zip > results.csv"""
import csv, json, sys, zipfile
from statistics import median
from itertools import product
import bot2_forward as f

def load(path):
    with zipfile.ZipFile(path) as z:
        result=json.loads(z.read("bot2_forward.json"))
    assert result["orders_submitted"]==0 and result["mode"]=="PAPER_DRY_RUN"
    return sorted([d for k,d in result["days"].items() if k.endswith(" SIP") and d["status"]=="closed"],key=lambda d:d["through"])

def grid(days,context):
    axes=dict(relative=(0,.005,.01),breadth=(.50,.60,.70),cost_share=(1,.25,.15),
              advancing=(3,4),max_spy_vol=(.003,.002,.0015),exit_minutes=(0,20,10),
              payoff=(1,1.15,1.3))
    if context:
        axes.update(volume=(0,1,1.5),move_multiple=(0,1,1.25))
    def sweep(keys):
        if not keys:
            yield ()
            return
        tail=list(sweep(keys[1:]))
        for i,x in enumerate(axes[keys[0]]):
            for suffix in (tail[::-1] if i%2 else tail):
                yield (x,)+suffix
    sessions=[]
    for d in days:
        events=[]
        for c in d["rows"]+d["trials"]:
            if c["signal"]!="qualified" or c.get("trial") not in (None,*f.PATTERNS):
                continue
            x=c.get("context_test")
            if context and not x:
                continue
            m=c["market"]
            risk=c["entry"]-c["stop"]
            cost=c["cost"]+.01
            events.append((c,m["relative"],m["breadth"],c["cost"]/risk,m["advancing"],m["volatility"],
                           (c["target"]-c["entry"]-cost)/(risk+cost),
                           x["volume_ratio"] if x else 0,x["move"]/x["noise"] if x and x["noise"] else 0))
        sessions.append(events)
    memo={}
    for key in sweep(list(axes)):
        rel,breadth,fee,adv,vol,cap,pay=key[:7]
        activity,move=key[7:] if context else (0,0)
        results=[]
        for events in sessions:
            pool=[c for c,r,b,k,a,v,p,u,t in events if r>=rel and b>=breadth and k<=fee+1e-9 and a>=adv and v<=vol and p+1e-9>=pay and (not activity or u>activity) and (not move or t>move)]
            idx=(cap,tuple(map(id,pool)))
            if idx not in memo:
                ledger=f.portfolio(dict(rows=[dict(c,**c.get(f"cap_{cap}",{})) for c in pool]))
                rows=ledger["closed"]
                net=sum(round(c["net"]*100) for c in rows)
                memo[idx]=(len(rows),net,net-2*sum(c["qty"] for c in rows),ledger["counts"].get("unknown",0),
                           tuple((c["symbol"],c["decision"],c["exit_minute"]) for c in rows))
            results.append(memo[idx])
        yield dict(zip(axes,key)),results

def stats(seq):
    n,net,stress,unknown=[sum(x[i] for x in seq) for i in range(4)]
    return n,net,stress,unknown

def study(days,context):
    out=csv.writer(sys.stdout)
    split=len(days)-50
    assert split>=150
    masks=set()
    trials=[]
    last=None
    for key,seq in grid(days,context):
        if last is None:
            out.writerow([*key,"closed","net_cents","stress_cents","unknown","train_n","train_net","train_stress","train_unknown","final_n","final_net","final_stress","final_unknown"])
        else:
            assert sum(key[k]!=last[k] for k in key)==1
        last=key
        masks.add(tuple(x[4] for x in seq))
        out.writerow([*key.values(),*stats(seq),*stats(seq[:split]),*stats(seq[split:])])
        trials.append((key,seq))
    def log(*args): print(*args,file=sys.stderr)
    log(len(days),len(trials),len(masks),"distinct closed paths",days[split]["through"])
    for end in (75,110,split):
        stop={75:110,110:split,split:len(days)}[end]
        def rank(item):
            a=item[1][:end]
            n,net,stress,u=stats(a)
            return (stress-max(0,max(x[2] for x in a)),stress,n)
        eligible=[t for t in trials if stats(t[1][:end])[0]>=30]
        if not eligible:
            log("insufficient",end)
            continue
        key,seq=max(eligible,key=rank)
        log("train",end,key,stats(seq[:end]),"next",stats(seq[end:stop]))
    ok=[s for _,s in trials if stats(s[:split])[0]>=30]
    log("eligible",len(ok),"train stress positive",sum(stats(s[:split])[2]>0 for s in ok),
        "both positive with >=10 final",sum(stats(s[:split])[2]>0 and stats(s[split:])[2]>0 and stats(s[split:])[0]>=10 for s in ok))

if __name__=="__main__":
    days=load(sys.argv[1])
    assert len(days)==220
    context="activity_rank" in days[-1]
    study(days[14:] if context else days,context)
