#!/usr/bin/env python3
"""Build standalone read-only BYND Fintel snapshot dashboard (no credentials)."""
import html
import json
from datetime import datetime
from pathlib import Path

ROOT=Path("research/bynd/results")
def safe(value):
    return html.escape(str(value)) if value is not None else "Unavailable"
def card(label,value,note=""):
    return f'<article><small>{safe(label)}</small><strong>{safe(value)}</strong><small>{safe(note)}</small></article>'
def main():
    snap=json.loads((ROOT/"fintel_snapshot.json").read_text())
    p=snap["price"];b=snap["borrow"];v=snap["short_volume"];f=snap["fails_to_deliver"]
    price=("$"+format(float(p["last_price"]),".4f")) if p.get("last_price") is not None else "Unavailable"
    price_time=p.get("as_of")
    cards="".join([
        card("Observed price",price,"Fintel source timestamp: "+str(price_time)),
        card("Observed price change",str(p.get("change_pct","Unavailable"))+"%","Source: Fintel"),
        card("Borrowable shares — supplied inventory",b.get("sharesAvailable"),"Observed: "+str(b.get("asOf"))+"; NOT market-wide"),
        card("Borrow fee",b.get("borrow_fee_rate_percent"),"Unavailable if not reported"),
        card("Short-sale volume — raw share counts",v.get("short_volume_shares"),"Source date: "+str(v.get("date"))+"; basis unverified if unavailable"),
        card("Fails to deliver",f.get("fail_quantity_shares"),"Settlement date: "+str(f.get("settlement_date"))),
        card("Short interest", "ACCESS RESTRICTED" if snap.get("short_interest_access_status")==403 else "Not verified","No squeeze confirmation without reliable dated short interest"),
    ])
    quality_path=ROOT/"fintel_quality.json"
    quality=json.loads(quality_path.read_text()) if quality_path.exists() else {"warnings":["Quality report not generated"],"checks":[]}
    warnings=quality.get("warnings",[])
    quality_html="<h2>Source freshness</h2><p>"+("No freshness warnings at collection time." if not warnings else "Warnings: "+safe("; ".join(warnings)))+"</p>"
    quality_html+="<p>Freshness thresholds are research heuristics, not publication guarantees.</p>"
    history_path=ROOT/"fintel_history.json"
    history=json.loads(history_path.read_text()) if history_path.exists() else []
    history=[r for r in history if isinstance(r,dict)]
    def chart(field,title,unit):
        points=[]
        for row in history:
            value=row.get(field)
            try:
                if value is not None:
                    points.append((row.get("retrieved_at_utc",""),float(value)))
            except (ValueError,TypeError):
                pass
        # Do not pretend repeated provider observations are new price movement.
        unique=[]
        for row in history:
            value=row.get(field)
            source=row.get("price_as_of") if field=="last_price" else row.get("borrow_as_of") if field=="borrow_shares" else row.get("retrieved_at_utc")
            if source and value is not None and (not unique or unique[-1][0]!=source):
                try: unique.append((source,float(value)))
                except (TypeError,ValueError): pass
        if len(unique)<2:
            return '<section><h2>'+safe(title)+'</h2><p>Insufficient distinct dated observations for a trend. History starts accumulating after publication.</p></section>'
        unique=unique[-100:]
        values=[v for _,v in unique]
        lo=min(values);hi=max(values);span=max(hi-lo,0.00001)
        coords=" ".join(f"{20+i*660/max(1,len(values)-1):.1f},{155-(v-lo)/span*120:.1f}" for i,v in enumerate(values))
        return ('<section><h2>'+safe(title)+'</h2><svg viewBox="0 0 700 185" role="img" aria-label="'+safe(title)+' historical line chart" style="width:100%;max-height:240px;background:#18263a;border-radius:10px"><polyline points="'+coords+'" fill="none" stroke="#72c9f8" stroke-width="3"/></svg><p>From '+safe(unique[0][0])+' to '+safe(unique[-1][0])+'. Range: '+safe(round(lo,4))+'–'+safe(round(hi,4))+' '+safe(unit)+'. Dated source observations; no interpolation.</p></section>')
    charts=chart("last_price","Observed price history","USD")+chart("borrow_shares","Lender-supplied borrow inventory","shares")
    charts+='<section><h2>Volume and borrow-fee trends</h2><p>Awaiting validated volume share-count units and a non-null borrow-fee field. No misleading charts are displayed.</p></section>'
    price_state=next((c["status"] for c in quality.get("checks",[]) if c.get("dataset")=="price"),"unknown")
    quality_html+='<p>Price classification: <strong>'+safe(price_state)+'</strong>. Previous-session observations are not live quotes.</p>'
    if b.get("borrow_fee_rate_percent") is None and b.get("feeRate") is None:
        quality_html+='<p>Borrow fee: the accessible API response contains no usable fee value; subscription coverage or provider availability needs further verification.</p>'
    if v.get("usable_as_raw_share_counts") is False:
        quality_html+='<p>Short-sale volume: provider returned values but marked their raw share-count basis unverified. No short-volume ratio or squeeze score is calculated.</p>'
    alerts='<section><h2>Breakout and squeeze research alerts</h2><p>Breakout: NOT EVALUABLE without validated intraday price/volume series and comparison levels. Short squeeze: UNVERIFIED without reliable dated short interest and borrow coverage. These are data-quality gates, not trade recommendations.</p></section>'
    payload=json.dumps(snap).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    page='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BYND Fintel Research Monitor</title><style>body{background:#0b1220;color:#eaf0fa;font:16px system-ui;margin:auto;max-width:1100px;padding:22px}p,small{color:#b7c5d8}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}article{background:#18263a;border:1px solid #334b65;border-radius:12px;padding:18px;display:flex;flex-direction:column;gap:12px}strong{font-size:25px}aside{background:#302b1c;border-left:4px solid #e4b95d;padding:14px;margin:18px 0}button{padding:10px;background:#284d76;border:0;border-radius:8px;color:white;cursor:pointer}pre{overflow:auto;white-space:pre-wrap}</style></head><body><h1>BYND — Fintel Research Monitor</h1><p>Read-only snapshot. This page does not auto-refresh or place orders.</p><p id="stamp"></p><aside>Short squeeze status: UNVERIFIED. Borrow availability is lender-scoped, not market-wide. Short-sale volume is not outstanding short interest. Data may be delayed.</aside><main>__CARDS__</main>__QUALITY____CHARTS____ALERTS__<h2>Data provenance</h2><button id="details">Show / hide source timestamps and coverage</button><pre id="data" hidden></pre><script id="payload" type="application/json">__PAYLOAD__</script><script>const x=JSON.parse(document.getElementById('payload').textContent);function tz(s,z){if(!s)return 'Unavailable';const d=new Date(s);return Number.isNaN(d.getTime())?s:new Intl.DateTimeFormat('en-US',{timeZone:z,dateStyle:'medium',timeStyle:'medium'}).format(d)}document.getElementById('stamp').textContent='Collected '+tz(x.retrieved_at_utc,'America/New_York')+' ET / '+tz(x.retrieved_at_utc,'America/Chicago')+' CT. Price observation: '+tz(x.price.as_of,'America/New_York')+' ET.';const data=document.getElementById('data');data.textContent=JSON.stringify(x,null,2);document.getElementById('details').onclick=()=>data.hidden=!data.hidden;</script></body></html>'''
    (ROOT/"fintel_dashboard.html").write_text(page.replace("__CARDS__",cards).replace("__QUALITY__",quality_html).replace("__CHARTS__",charts).replace("__ALERTS__",alerts).replace("__PAYLOAD__",payload))
    print("Generated static, read-only BYND Fintel dashboard.")
if __name__=="__main__":
    main()
