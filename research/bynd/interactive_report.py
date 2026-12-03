#!/usr/bin/env python3
"""Build a read-only interactive BYND research dashboard from offline backtest artifacts."""
import argparse
import html
import json
from pathlib import Path

PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BYND Research | Historical Dashboard</title>
<style>
:root{font-family:system-ui,sans-serif;color:#e8edf6;background:#0b1220}body{max-width:1160px;margin:auto;padding:20px}h1{margin-bottom:4px}.muted{color:#a9b8cc}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:18px 0}.card{background:#162236;border:1px solid #30425b;border-radius:12px;padding:16px}.value{font-size:23px;font-weight:700}select,input{background:#18263b;color:white;border:1px solid #52657f;border-radius:6px;padding:9px;max-width:100%}.filters{display:flex;gap:12px;flex-wrap:wrap;align-items:end;margin:18px 0}label{display:grid;gap:5px;font-size:13px}table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:11px;text-align:left;border-bottom:1px solid #33445b}th{color:#a9b8cc}section{margin:26px 0}.scroll{overflow-x:auto}.warn{border-left:4px solid #f2b94b;padding:12px;background:#272435}button{background:#24466c;color:white;border:1px solid #607c9b;border-radius:6px;padding:9px;cursor:pointer}canvas{width:100%;height:260px}small{color:#a9b8cc}
</style></head><body><h1>BYND Research Dashboard</h1><p class="muted">Historical, read-only analysis — not a live trading signal or executable strategy.</p>
<div class="cards" id="cards"></div><div class="warn" id="warning"></div>
<section><h2>Last observed market context</h2><div class="cards" id="market"></div><p class="muted" id="freshness"></p></section>
<section><h2>Breakout &amp; squeeze early-warning monitor</h2><div class="cards" id="alerts"></div><p class="muted" id="alertnote"></p></section>
<section><h2>Transaction-cost sensitivity</h2><div class="filters"><label>Target horizon<select id="horizon"><option value="5">+1% within 5 min</option><option value="15">+2% within 15 min</option><option value="30">+3% within 30 min</option></select></label><label>Cost scenario<select id="cost"><option>0</option><option>10</option><option>25</option><option>50</option><option>100</option></select></label></div><div class="cards" id="scenario"></div><canvas id="plot" width="900" height="260" aria-label="Cost sensitivity plot"></canvas></section>
<section><h2>Historical signal observations</h2><p class="muted">All timestamps are converted from UTC to US Eastern and Central. Historical signals are not current alerts.</p><div class="filters"><label>Search timestamp<input id="search" placeholder="YYYY-MM-DD"></label><label>Rows<select id="limit"><option>25</option><option>100</option><option>500</option></select></label><button id="download">Export filtered CSV</button></div><div class="scroll"><table><thead><tr><th>Eastern</th><th>Central</th><th>Close</th><th>Volume ratio</th><th>5m high target</th><th>15m high target</th><th>30m high target</th></tr></thead><tbody id="rows"></tbody></table></div><p class="muted" id="count"></p></section>
<section><h2>Interpretation</h2><p>High-target hits are intrabar touches, not demonstrated fills. Cost-stressed close targets are sensitivity proxies, not net returns. This report does not show executable entries, stops, or validated probabilities.</p><p class="muted" id="provenance"></p></section>
<script id="payload" type="application/json">__PAYLOAD__</script>
<script>
const data=JSON.parse(document.getElementById('payload').textContent),r=data.report,events=data.events;
const $=id=>document.getElementById(id), fmt=(n,d=2)=>n==null?'—':Number(n).toFixed(d),pct=n=>n==null?'—':(100*n).toFixed(1)+'%';
function time(v,tz){if(!v)return '—';const d=new Date(v);return isNaN(d)?v:new Intl.DateTimeFormat('en-US',{timeZone:tz,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',timeZoneName:'short'}).format(d)}
function card(title,value,detail=''){return '<div class="card"><small>'+title+'</small><div class="value">'+value+'</div><small>'+detail+'</small></div>'}
$('cards').innerHTML=card('Historical bars',r.bars??'—')+card('Trading sessions',r.sessions??r.data_quality?.sessions??'—')+card('Last bar (ET)',time(r.last_bar,'America/New_York'))+card('Readiness',r.research_readiness?.status??'Unknown');
$('warning').textContent='Research readiness: '+(r.research_readiness?.status||'unverified')+'. Fewer than 30 independent holdout signals per horizon means the sample is insufficient for reliable predictions.';
const p=r.recent_price_context||{},m=r.recent_momentum_context||{};
$('market').innerHTML=card('Observed close','$'+fmt(p.last_observed_close,4))+card('Session range','$'+fmt(p.session_low,4)+' – $'+fmt(p.session_high,4))+card('Prior 20-bar resistance proxy','$'+fmt(p.prior_candle_resistance_proxy,4))+card('5-bar momentum',m.five_bar_close_change_pct==null?'—':fmt(m.five_bar_close_change_pct,2)+'%')+card('Volume ratio',fmt(m.recent_volume_ratio,2)+'×');
$('freshness').textContent='Last observed candle: '+time(p.as_of||r.last_bar,'America/New_York')+' / '+time(p.as_of||r.last_bar,'America/Chicago')+'. This static artifact does not auto-refresh; verify current quotes separately.';
function renderAlerts(){
const p=r.recent_price_context||{},m=r.recent_momentum_context||{};
const last=Date.parse(p.as_of||r.last_bar||''),age=Number.isFinite(last)?(Date.now()-last)/60000:Infinity;
const stale=!Number.isFinite(age)||age>30||age<0;
const resistance=p.prior_candle_resistance_proxy,price=p.last_observed_close,ratio=m.recent_volume_ratio;
const volumeOK=ratio!=null&&ratio>=2;
const breakout=!stale&&resistance!=null&&price!=null&&price>resistance&&volumeOK;
const approaching=!stale&&resistance!=null&&price!=null&&price>=resistance*.99&&ratio!=null&&ratio>=1.5;
const status=stale?'DATA STALE':breakout?'BREAKOUT CONDITIONS MET':approaching?'WATCH':'NO VERIFIED SETUP';
$('alerts').innerHTML=card('Breakout observation',status,'Descriptive only; not an entry recommendation')+
card('Last observed price',price==null?'—':'const h=$('horizon').value,c=$('cost').value,s=r.cost_sensitivity?.[c]?.[h+'m_test']||{};$('scenario').innerHTML=card('Cost stress',c+' bps','Round-trip proxy')+card('Holdout signals',s.signals??'—')+card('Close-confirmed hits after cost',s.close_confirmed_hits_after_cost??'—')+card('Hit rate',pct(s.hit_rate_after_cost));draw(h)}
function draw(h){const canvas=$('plot'),ctx=canvas.getContext('2d'),w=canvas.width,H=canvas.height;ctx.clearRect(0,0,w,H);ctx.strokeStyle='#566b86';ctx.beginPath();ctx.moveTo(60,18);ctx.lineTo(60,215);ctx.lineTo(w-25,215);ctx.stroke();ctx.fillStyle='#a9b8cc';ctx.font='15px system-ui';[0,.25,.5,.75,1].forEach(v=>{const y=215-v*185;ctx.fillText(Math.round(v*100)+'%',10,y+5)});const costs=[0,10,25,50,100];ctx.strokeStyle='#69b4ff';ctx.lineWidth=3;ctx.beginPath();costs.forEach((c,i)=>{const v=r.cost_sensitivity?.[String(c)]?.[h+'m_test']?.hit_rate_after_cost;const x=65+i*(w-110)/4,y=215-(v||0)*185;if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y);ctx.fillStyle='#a9b8cc';ctx.fillText(c+' bps',x-18,242)});ctx.stroke()}
function filtered(){return events.filter(e=>String(e.timestamp||'').includes($('search').value)).sort((a,b)=>String(b.timestamp).localeCompare(String(a.timestamp)))}
function renderRows(){const all=filtered(),rows=all.slice(0,Number($('limit').value));$('rows').innerHTML=rows.map(e=>'<tr><td>'+time(e.timestamp,'America/New_York')+'</td><td>'+time(e.timestamp,'America/Chicago')+'</td><td>$'+fmt(e.close,4)+'</td><td>'+fmt(e.vol_ratio,2)+'×</td><td>'+mark(e.jump_5m)+'</td><td>'+mark(e.jump_15m)+'</td><td>'+mark(e.jump_30m)+'</td></tr>').join('');$('count').textContent=all.length+' historical signals match; showing '+rows.length+'.';}
function mark(v){return v==null?'Unavailable':Number(v)===1?'Hit':'Miss'}
$('horizon').onchange=renderScenario;$('cost').onchange=renderScenario;$('search').oninput=renderRows;$('limit').onchange=renderRows;
$('download').onclick=()=>{const a=filtered(),keys=['timestamp','close','vol_ratio','jump_5m','jump_15m','jump_30m'],csv=[keys.join(','),...a.map(e=>keys.map(k=>JSON.stringify(e[k]??'')).join(','))].join('\n');const blob=new Blob([csv],{type:'text/csv'}),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='bynd-historical-signals.csv';link.click();URL.revokeObjectURL(url)};
$('provenance').textContent='Source: '+(r.feed||'unknown')+' historical feed; first bar '+time(r.first_bar,'America/New_York')+'; last bar '+time(r.last_bar,'America/New_York')+'.';
renderAlerts();renderScenario();renderRows();
</script></body></html>'''
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--results',default='research/bynd/results')
    args=parser.parse_args()
    directory=Path(args.results)
    report=json.loads((directory/'backtest.json').read_text())
    events=[]
    source=directory/'signal_events.json'
    if source.exists():
        events=json.loads(source.read_text())
    payload=json.dumps({'report':report,'events':events}).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    (directory/'interactive_report.html').write_text(PAGE.replace('__PAYLOAD__',payload),encoding='utf-8')
    print('Wrote',directory/'interactive_report.html','with',len(events),'historical signal events')
if __name__=='__main__':
    main()
+fmt(price,4))+
card('Resistance proxy',resistance==null?'—':'const h=$('horizon').value,c=$('cost').value,s=r.cost_sensitivity?.[c]?.[h+'m_test']||{};$('scenario').innerHTML=card('Cost stress',c+' bps','Round-trip proxy')+card('Holdout signals',s.signals??'—')+card('Close-confirmed hits after cost',s.close_confirmed_hits_after_cost??'—')+card('Hit rate',pct(s.hit_rate_after_cost));draw(h)}
function draw(h){const canvas=$('plot'),ctx=canvas.getContext('2d'),w=canvas.width,H=canvas.height;ctx.clearRect(0,0,w,H);ctx.strokeStyle='#566b86';ctx.beginPath();ctx.moveTo(60,18);ctx.lineTo(60,215);ctx.lineTo(w-25,215);ctx.stroke();ctx.fillStyle='#a9b8cc';ctx.font='15px system-ui';[0,.25,.5,.75,1].forEach(v=>{const y=215-v*185;ctx.fillText(Math.round(v*100)+'%',10,y+5)});const costs=[0,10,25,50,100];ctx.strokeStyle='#69b4ff';ctx.lineWidth=3;ctx.beginPath();costs.forEach((c,i)=>{const v=r.cost_sensitivity?.[String(c)]?.[h+'m_test']?.hit_rate_after_cost;const x=65+i*(w-110)/4,y=215-(v||0)*185;if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y);ctx.fillStyle='#a9b8cc';ctx.fillText(c+' bps',x-18,242)});ctx.stroke()}
function filtered(){return events.filter(e=>String(e.timestamp||'').includes($('search').value)).sort((a,b)=>String(b.timestamp).localeCompare(String(a.timestamp)))}
function renderRows(){const all=filtered(),rows=all.slice(0,Number($('limit').value));$('rows').innerHTML=rows.map(e=>'<tr><td>'+time(e.timestamp,'America/New_York')+'</td><td>'+time(e.timestamp,'America/Chicago')+'</td><td>$'+fmt(e.close,4)+'</td><td>'+fmt(e.vol_ratio,2)+'×</td><td>'+mark(e.jump_5m)+'</td><td>'+mark(e.jump_15m)+'</td><td>'+mark(e.jump_30m)+'</td></tr>').join('');$('count').textContent=all.length+' historical signals match; showing '+rows.length+'.';}
function mark(v){return v==null?'Unavailable':Number(v)===1?'Hit':'Miss'}
$('horizon').onchange=renderScenario;$('cost').onchange=renderScenario;$('search').oninput=renderRows;$('limit').onchange=renderRows;
$('download').onclick=()=>{const a=filtered(),keys=['timestamp','close','vol_ratio','jump_5m','jump_15m','jump_30m'],csv=[keys.join(','),...a.map(e=>keys.map(k=>JSON.stringify(e[k]??'')).join(','))].join('\n');const blob=new Blob([csv],{type:'text/csv'}),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='bynd-historical-signals.csv';link.click();URL.revokeObjectURL(url)};
$('provenance').textContent='Source: '+(r.feed||'unknown')+' historical feed; first bar '+time(r.first_bar,'America/New_York')+'; last bar '+time(r.last_bar,'America/New_York')+'.';
renderScenario();renderRows();
</script></body></html>'''
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--results',default='research/bynd/results')
    args=parser.parse_args()
    directory=Path(args.results)
    report=json.loads((directory/'backtest.json').read_text())
    events=[]
    source=directory/'signal_events.json'
    if source.exists():
        events=json.loads(source.read_text())
    payload=json.dumps({'report':report,'events':events}).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    (directory/'interactive_report.html').write_text(PAGE.replace('__PAYLOAD__',payload),encoding='utf-8')
    print('Wrote',directory/'interactive_report.html','with',len(events),'historical signal events')
if __name__=='__main__':
    main()
+fmt(resistance,4))+
card('Recent volume / baseline',ratio==null?'—':fmt(ratio,2)+'×')+
card('Short squeeze assessment','UNVERIFIED','Borrow fee, shares available and dated short interest not supplied');
$('alertnote').textContent='As of '+time(p.as_of||r.last_bar,'America/New_York')+' ET / '+time(p.as_of||r.last_bar,'America/Chicago')+' CT. Breakout detection here uses last observed close versus prior 20-bar high and recent volume ratio; it is NOT the full historical backtest signal. Short-squeeze conditions cannot be confirmed without separately sourced and timestamped short-interest and securities-lending data. Static reports do not auto-refresh.';
}
function renderScenario(){const h=$('horizon').value,c=$('cost').value,s=r.cost_sensitivity?.[c]?.[h+'m_test']||{};$('scenario').innerHTML=card('Cost stress',c+' bps','Round-trip proxy')+card('Holdout signals',s.signals??'—')+card('Close-confirmed hits after cost',s.close_confirmed_hits_after_cost??'—')+card('Hit rate',pct(s.hit_rate_after_cost));draw(h)}
function draw(h){const canvas=$('plot'),ctx=canvas.getContext('2d'),w=canvas.width,H=canvas.height;ctx.clearRect(0,0,w,H);ctx.strokeStyle='#566b86';ctx.beginPath();ctx.moveTo(60,18);ctx.lineTo(60,215);ctx.lineTo(w-25,215);ctx.stroke();ctx.fillStyle='#a9b8cc';ctx.font='15px system-ui';[0,.25,.5,.75,1].forEach(v=>{const y=215-v*185;ctx.fillText(Math.round(v*100)+'%',10,y+5)});const costs=[0,10,25,50,100];ctx.strokeStyle='#69b4ff';ctx.lineWidth=3;ctx.beginPath();costs.forEach((c,i)=>{const v=r.cost_sensitivity?.[String(c)]?.[h+'m_test']?.hit_rate_after_cost;const x=65+i*(w-110)/4,y=215-(v||0)*185;if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y);ctx.fillStyle='#a9b8cc';ctx.fillText(c+' bps',x-18,242)});ctx.stroke()}
function filtered(){return events.filter(e=>String(e.timestamp||'').includes($('search').value)).sort((a,b)=>String(b.timestamp).localeCompare(String(a.timestamp)))}
function renderRows(){const all=filtered(),rows=all.slice(0,Number($('limit').value));$('rows').innerHTML=rows.map(e=>'<tr><td>'+time(e.timestamp,'America/New_York')+'</td><td>'+time(e.timestamp,'America/Chicago')+'</td><td>$'+fmt(e.close,4)+'</td><td>'+fmt(e.vol_ratio,2)+'×</td><td>'+mark(e.jump_5m)+'</td><td>'+mark(e.jump_15m)+'</td><td>'+mark(e.jump_30m)+'</td></tr>').join('');$('count').textContent=all.length+' historical signals match; showing '+rows.length+'.';}
function mark(v){return v==null?'Unavailable':Number(v)===1?'Hit':'Miss'}
$('horizon').onchange=renderScenario;$('cost').onchange=renderScenario;$('search').oninput=renderRows;$('limit').onchange=renderRows;
$('download').onclick=()=>{const a=filtered(),keys=['timestamp','close','vol_ratio','jump_5m','jump_15m','jump_30m'],csv=[keys.join(','),...a.map(e=>keys.map(k=>JSON.stringify(e[k]??'')).join(','))].join('\n');const blob=new Blob([csv],{type:'text/csv'}),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='bynd-historical-signals.csv';link.click();URL.revokeObjectURL(url)};
$('provenance').textContent='Source: '+(r.feed||'unknown')+' historical feed; first bar '+time(r.first_bar,'America/New_York')+'; last bar '+time(r.last_bar,'America/New_York')+'.';
renderScenario();renderRows();
</script></body></html>'''
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--results',default='research/bynd/results')
    args=parser.parse_args()
    directory=Path(args.results)
    report=json.loads((directory/'backtest.json').read_text())
    events=[]
    source=directory/'signal_events.json'
    if source.exists():
        events=json.loads(source.read_text())
    payload=json.dumps({'report':report,'events':events}).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    (directory/'interactive_report.html').write_text(PAGE.replace('__PAYLOAD__',payload),encoding='utf-8')
    print('Wrote',directory/'interactive_report.html','with',len(events),'historical signal events')
if __name__=='__main__':
    main()
