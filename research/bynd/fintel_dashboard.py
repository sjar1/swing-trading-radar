#!/usr/bin/env python3
"""Build standalone read-only BYND Fintel snapshot dashboard (no credentials)."""
import html
import json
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
    payload=json.dumps(snap).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    page='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BYND Fintel Research Monitor</title><style>body{background:#0b1220;color:#eaf0fa;font:16px system-ui;margin:auto;max-width:1100px;padding:22px}p,small{color:#b7c5d8}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}article{background:#18263a;border:1px solid #334b65;border-radius:12px;padding:18px;display:flex;flex-direction:column;gap:12px}strong{font-size:25px}aside{background:#302b1c;border-left:4px solid #e4b95d;padding:14px;margin:18px 0}button{padding:10px;background:#284d76;border:0;border-radius:8px;color:white;cursor:pointer}pre{overflow:auto;white-space:pre-wrap}</style></head><body><h1>BYND — Fintel Research Monitor</h1><p>Read-only snapshot. This page does not auto-refresh or place orders.</p><p id="stamp"></p><aside>Short squeeze status: UNVERIFIED. Borrow availability is lender-scoped, not market-wide. Short-sale volume is not outstanding short interest. Data may be delayed.</aside><main>__CARDS__</main>__QUALITY__<h2>Data provenance</h2><button id="details">Show / hide source timestamps and coverage</button><pre id="data" hidden></pre><script id="payload" type="application/json">__PAYLOAD__</script><script>const x=JSON.parse(document.getElementById('payload').textContent);function tz(s,z){if(!s)return 'Unavailable';const d=new Date(s);return Number.isNaN(d.getTime())?s:new Intl.DateTimeFormat('en-US',{timeZone:z,dateStyle:'medium',timeStyle:'medium'}).format(d)}document.getElementById('stamp').textContent='Collected '+tz(x.retrieved_at_utc,'America/New_York')+' ET / '+tz(x.retrieved_at_utc,'America/Chicago')+' CT. Price observation: '+tz(x.price.as_of,'America/New_York')+' ET.';const data=document.getElementById('data');data.textContent=JSON.stringify(x,null,2);document.getElementById('details').onclick=()=>data.hidden=!data.hidden;</script></body></html>'''
    (ROOT/"fintel_dashboard.html").write_text(page.replace("__CARDS__",cards).replace("__QUALITY__",quality_html).replace("__PAYLOAD__",payload))
    print("Generated static, read-only BYND Fintel dashboard.")
if __name__=="__main__":
    main()
