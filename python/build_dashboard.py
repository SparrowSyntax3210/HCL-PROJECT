"""Build and optionally serve the single-page Spotify analysis dashboard."""
from __future__ import annotations

import argparse
import json
import math
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
INPUT = PROCESSED / "final_processed_data.csv"
QUALITY = PROCESSED / "final_processed_data_quality.json"
OUT_DIR = ROOT / "web"
DATA_OUT = OUT_DIR / "dashboard_data.json"
PAGE_OUT = OUT_DIR / "index.html"

# A compact set of columns for the page. The source CSV remains untouched.
FIELDS = [
    "track_id", "track_name", "artist_name", "album_name", "release_date",
    "release_year", "genre", "spotify_streams", "spotify_streams_2023",
    "spotify_streams_2024", "streams_source", "popularity", "popularity_source",
    "danceability", "energy", "valence", "acousticness", "instrumentalness",
    "liveness", "speechiness", "tempo_bpm", "loudness_db", "musical_key",
    "mode", "explicit", "audio_feature_source", "has_2023_chart_data",
    "has_genre_data", "has_2024_platform_data",
]

PAGE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Music Streaming Trends</title>
<style>
:root{--bg:#0b1020;--panel:#121a2d;--panel2:#17223a;--line:#26334e;--text:#eef3ff;--muted:#9aa9c4;--cyan:#65e5d2;--violet:#a695ff;--pink:#ff7ba8;--yellow:#ffd166;--green:#8fe3a0}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 15% 0%,#1b2b48 0,transparent 38%),var(--bg);color:var(--text);font:14px/1.45 Inter,Segoe UI,Arial,sans-serif}main{max-width:1440px;margin:auto;padding:30px 26px 48px}.hero{display:flex;justify-content:space-between;gap:20px;align-items:flex-end;margin-bottom:24px}.eyebrow{color:var(--cyan);text-transform:uppercase;letter-spacing:.15em;font-size:11px;font-weight:700}.hero h1{font-size:clamp(30px,5vw,54px);line-height:1.03;letter-spacing:-.04em;margin:8px 0}.hero p{color:var(--muted);margin:0;max-width:730px}.badge{border:1px solid #2a4660;border-radius:999px;padding:8px 12px;color:#b8cee8;white-space:nowrap;font-size:12px}.filters,.cards,.grid{display:grid;gap:14px}.filters{grid-template-columns:1.4fr 1fr 1fr auto;align-items:end;background:var(--panel);padding:14px;border:1px solid var(--line);border-radius:16px;margin-bottom:14px}.field label{display:block;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.08em;margin:0 0 6px}.field input,.field select{width:100%;background:#0c1425;color:var(--text);border:1px solid #2b3a58;border-radius:9px;padding:10px 11px;outline:none}.field input:focus,.field select:focus{border-color:var(--cyan)}button{background:#203654;color:var(--text);border:1px solid #3a5374;border-radius:9px;padding:10px 14px;cursor:pointer}button:hover{border-color:var(--cyan)}.cards{grid-template-columns:repeat(5,minmax(0,1fr));margin-bottom:14px}.card,.panel{background:linear-gradient(155deg,rgba(23,34,58,.96),rgba(16,24,41,.97));border:1px solid var(--line);border-radius:16px}.card{padding:16px}.card small{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.08em}.card strong{display:block;font-size:25px;margin-top:7px;letter-spacing:-.03em}.card em{display:block;color:var(--muted);font-style:normal;font-size:11px;margin-top:4px}.grid{grid-template-columns:repeat(2,minmax(0,1fr));margin-bottom:14px}.panel{padding:17px;min-width:0}.wide{grid-column:1/-1}.panel-head{display:flex;justify-content:space-between;gap:14px;align-items:flex-start}.panel h2{margin:0;font-size:17px;letter-spacing:-.02em}.sub{color:var(--muted);font-size:12px;margin:4px 0 14px}.chart{width:100%;height:280px;display:block}.chart.tall{height:330px}.legend{display:flex;gap:12px;flex-wrap:wrap;color:var(--muted);font-size:11px}.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px}.note{color:#b4c2d8;background:#0f192b;border:1px solid #263752;border-radius:10px;padding:11px 13px;font-size:12px;margin:12px 0}.insights{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.insight{background:#0e1728;border:1px solid #263752;border-radius:12px;padding:13px;color:#cfdaeb}.insight b{display:block;color:var(--cyan);margin-bottom:4px}.quality-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.quality{background:#0e1728;border-radius:10px;padding:12px;border:1px solid #263752}.quality b{display:block;font-size:18px}.quality span{color:var(--muted);font-size:11px}.table-wrap{overflow:auto;max-height:540px;border:1px solid #273652;border-radius:10px}table{width:100%;border-collapse:collapse;min-width:820px;font-size:12px}th,td{text-align:left;padding:9px 10px;border-bottom:1px solid #243149}th{position:sticky;top:0;background:#17243a;color:#bbcee8;z-index:1;font-weight:600}td{color:#dce5f4}tbody tr:hover{background:#1a2942}.pager{display:flex;justify-content:space-between;align-items:center;margin-top:10px;color:var(--muted);font-size:12px}.empty{color:var(--muted);padding:28px;text-align:center}.footer{color:#7889a6;font-size:11px;margin-top:18px}.error{background:#4b1c2a;border:1px solid #85415a;color:#ffdce6;border-radius:12px;padding:16px}
@media(max-width:900px){main{padding:20px 14px}.hero{display:block}.badge{display:inline-block;margin-top:14px}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.grid{grid-template-columns:1fr}.filters{grid-template-columns:1fr 1fr}.filters .search{grid-column:1/-1}.wide{grid-column:auto}.quality-grid{grid-template-columns:repeat(2,1fr)}}@media(max-width:480px){.cards{grid-template-columns:1fr 1fr}.card strong{font-size:20px}.filters{grid-template-columns:1fr}.filters .search{grid-column:auto}.insights{grid-template-columns:1fr}}
</style></head>
<body><main>
<header class="hero"><div><div class="eyebrow">Music intelligence · single page dashboard</div><h1>What gets the streams?</h1><p>Explore artists, genres, release-year audio trends, and how track features relate to popularity. Filter the charts and browse the processed track data below.</p></div><div class="badge" id="sourceBadge">Loading data…</div></header>
<section class="filters">
 <div class="field search"><label for="search">Search track or artist</label><input id="search" placeholder="Try a track, artist, or keyword"></div>
 <div class="field"><label for="yearFilter">Release year</label><select id="yearFilter"><option value="">All years</option></select></div>
 <div class="field"><label for="genreFilter">Genre</label><select id="genreFilter"><option value="">All genres</option></select></div>
 <button id="reset">Reset filters</button>
</section>
<section class="cards" id="kpis"></section>
<section class="grid">
 <article class="panel"><div class="panel-head"><div><h2>Top artists by reported streams</h2><p class="sub">Collaborations split evenly across credited artists.</p></div></div><canvas class="chart" id="artistsChart"></canvas></article>
 <article class="panel"><div class="panel-head"><div><h2>Genre coverage</h2><p class="sub">Tracks tagged in the genre dataset; a track may carry multiple labels.</p></div></div><canvas class="chart" id="genresChart"></canvas></article>
 <article class="panel wide"><div><h2>Audio features by release year</h2><p class="sub">Average normalized feature scores (0–1) for tracks with a release year. Sparse years are omitted.</p></div><div class="legend"><span><i class="dot" style="background:#65e5d2"></i>Danceability</span><span><i class="dot" style="background:#a695ff"></i>Energy</span><span><i class="dot" style="background:#ff7ba8"></i>Valence</span></div><canvas class="chart tall" id="yearsChart"></canvas></article>
 <article class="panel"><div><h2>Feature and popularity correlation</h2><p class="sub">Pearson r across available paired values in the filtered data.</p></div><canvas class="chart" id="corrChart"></canvas><div id="corrDetails"></div><div class="note">Popularity combines Spotify popularity and a separate catalog popularity score when one source is missing. Correlations describe association, not causation.</div></article>
 <article class="panel"><div><h2>At a glance</h2><p class="sub">Automatically updated from the filtered tracks.</p></div><div class="insights" id="insights"></div></article>
 <article class="panel wide"><div><div class="panel-head"><div><h2>Data quality and coverage</h2><p class="sub">Source coverage and cleaning counts for the combined dataset.</p></div></div><div class="quality-grid" id="quality"></div><div class="note">Streams are cumulative values reported by separate source datasets, not annual totals. The 2023 and 2024 stream columns are kept separately; the displayed stream KPI uses the 2024 value when available and otherwise falls back to 2023.</div></div></article>
 <article class="panel wide"><div class="panel-head"><div><h2>Track explorer</h2><p class="sub" id="tableMeta">Search and filter the processed rows.</p></div></div><div class="table-wrap"><table><thead><tr><th>Track</th><th>Artist</th><th>Year</th><th>Genre</th><th>Streams</th><th>Popularity</th><th>Danceability</th><th>Energy</th></tr></thead><tbody id="tableBody"></tbody></table></div><div class="pager"><span id="pageInfo"></span><span><button id="prev">Previous</button> <button id="next">Next</button></span></div></article>
</section>
<div class="footer">Source fields remain traceable in the processed CSV and quality report. Stream totals should not be added across the 2023 and 2024 source columns.</div>
</main>
<script>
const I=__INDEX__, DATA=__DATA__, RAW_Q=__RAWQ__, FINAL_Q=__FINALQ__;
let allRows=[],quality={},page=0; const PAGE_SIZE=25;
const colors=['#65e5d2','#a695ff','#ff7ba8','#ffd166','#8fe3a0','#77aaff'];
const nf=new Intl.NumberFormat('en-US',{maximumFractionDigits:0});
const short=(n)=>{if(!Number.isFinite(n))return '—';let a=Math.abs(n);if(a>=1e9)return (n/1e9).toFixed(1)+'B';if(a>=1e6)return (n/1e6).toFixed(1)+'M';if(a>=1e3)return (n/1e3).toFixed(1)+'K';return nf.format(n)};
const get=(r,k)=>r[I[k]]; const val=(r,k)=>{let x=Number(get(r,k));return Number.isFinite(x)?x:null};
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function genresOf(r){return String(get(r,'genre')||'').split('|').map(x=>x.trim()).filter(Boolean)}
function filtered(){let q=document.getElementById('search').value.trim().toLowerCase(),y=document.getElementById('yearFilter').value,g=document.getElementById('genreFilter').value;return allRows.filter(r=>(!q||String(get(r,'track_name')||'').toLowerCase().includes(q)||String(get(r,'artist_name')||'').toLowerCase().includes(q))&&(!y||String(get(r,'release_year')||'')===y)&&(!g||genresOf(r).includes(g)))}
function drawBars(id,items,{color=colors[0],valueFormat=short,maxItems=10}={}){const c=document.getElementById(id),ctx=c.getContext('2d'),dpr=devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;c.width=w*dpr;c.height=h*dpr;ctx.scale(dpr,dpr);ctx.clearRect(0,0,w,h);items=items.slice(0,maxItems);if(!items.length){ctx.fillStyle='#9aa9c4';ctx.fillText('No data for these filters',16,30);return}const left=items.some(x=>x.label.length>18)?130:110,top=8,row=Math.min(24,(h-22)/items.length),chartW=w-left-60,max=Math.max(...items.map(x=>x.value),1);ctx.font='11px Segoe UI';items.forEach((it,i)=>{let y=top+i*row+4,bw=Math.max(2,chartW*it.value/max);ctx.fillStyle='#a8b6cd';ctx.textAlign='right';ctx.fillText(it.label.length>22?it.label.slice(0,20)+'…':it.label,left-8,y+11);ctx.fillStyle=color;ctx.beginPath();ctx.roundRect(left,y,bw,Math.max(6,row-6),4);ctx.fill();ctx.fillStyle='#dce5f4';ctx.textAlign='left';ctx.fillText(valueFormat(it.value),Math.min(left+bw+6,w-48),y+11)})}
function drawYears(rows){const c=document.getElementById('yearsChart'),ctx=c.getContext('2d'),dpr=devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;c.width=w*dpr;c.height=h*dpr;ctx.scale(dpr,dpr);ctx.clearRect(0,0,w,h);const groups=new Map();rows.forEach(r=>{let y=val(r,'release_year');if(!y)return;let key=Math.round(y);if(key<1950)return;if(!groups.has(key))groups.set(key,{n:0,d:0,e:0,v:0,nd:0,ne:0,nv:0});let o=groups.get(key);o.n++;for(const [k,s,n] of [['danceability','d','nd'],['energy','e','ne'],['valence','v','nv']]){let x=val(r,k);if(x!==null){o[s]+=x;o[n]++}}});let ys=[...groups.keys()].sort((a,b)=>a-b).filter(y=>groups.get(y).n>=5);if(ys.length>55)ys=ys.slice(-55);if(!ys.length){ctx.fillStyle='#9aa9c4';ctx.fillText('No release-year feature data for these filters',16,30);return}const L=40,R=16,T=14,B=32,cw=w-L-R,ch=h-T-B;ctx.strokeStyle='#26334e';ctx.fillStyle='#9aa9c4';ctx.font='10px Segoe UI';for(let j=0;j<=4;j++){let y=T+ch*j/4;ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(w-R,y);ctx.stroke();ctx.fillText((1-j/4).toFixed(2),4,y+4)}ys.forEach((yr,i)=>{if(i%Math.ceil(ys.length/8)===0||i===ys.length-1){let x=L+cw*i/Math.max(1,ys.length-1);ctx.fillText(String(yr),x-12,h-9)}});[['d','nd',colors[0]],['e','ne',colors[1]],['v','nv',colors[2]]].forEach(([s,n,col])=>{ctx.beginPath();ctx.strokeStyle=col;ctx.lineWidth=2;let started=false;ys.forEach((yr,i)=>{let o=groups.get(yr);if(!o[n])return;let x=L+cw*i/Math.max(1,ys.length-1),y=T+ch*(1-o[s]/o[n]);if(!started){ctx.moveTo(x,y);started=true}else ctx.lineTo(x,y)});ctx.stroke()})}
function corr(rows,k){let pairs=rows.map(r=>[val(r,k),val(r,'popularity')]).filter(p=>p[0]!==null&&p[1]!==null);if(pairs.length<3)return {r:0,n:pairs.length};let mx=pairs.reduce((a,p)=>a+p[0],0)/pairs.length,my=pairs.reduce((a,p)=>a+p[1],0)/pairs.length;let num=0,dx=0,dy=0;pairs.forEach(([x,y])=>{num+=(x-mx)*(y-my);dx+=(x-mx)**2;dy+=(y-my)**2});return {r:dx&&dy?num/Math.sqrt(dx*dy):0,n:pairs.length}}
function render(){let rows=filtered();page=0;let streamRows=rows.filter(r=>val(r,'spotify_streams')!==null),genres=rows.filter(r=>genresOf(r).length),featureRows=rows.filter(r=>val(r,'danceability')!==null);let sum=streamRows.reduce((a,r)=>a+val(r,'spotify_streams'),0),artists=new Map();streamRows.forEach(r=>{let names=String(get(r,'artist_name')||'Unknown').split(',').map(s=>s.trim()).filter(Boolean),share=val(r,'spotify_streams')/Math.max(1,names.length);names.forEach(n=>artists.set(n,(artists.get(n)||0)+share))});let genreCounts=new Map();genres.forEach(r=>genresOf(r).forEach(g=>genreCounts.set(g,(genreCounts.get(g)||0)+1)));let pops=rows.map(r=>val(r,'popularity')).filter(x=>x!==null);let avgPop=pops.length?pops.reduce((a,b)=>a+b,0)/pops.length:null;document.getElementById('kpis').innerHTML=[['Tracks in view',nf.format(rows.length),'Rows from all source datasets'],['Reported streams',short(sum),nf.format(streamRows.length)+' rows with stream totals'],['Genre coverage',nf.format(genres.length),nf.format(genreCounts.size)+' genre labels'],['Audio feature coverage',nf.format(featureRows.length),'Rows with danceability'],['Average popularity',avgPop===null?'—':avgPop.toFixed(1),nf.format(pops.length)+' available scores']].map(x=>`<div class="card"><small>${x[0]}</small><strong>${x[1]}</strong><em>${x[2]}</em></div>`).join('');drawBars('artistsChart',[...artists].map(([label,value])=>({label,value})).sort((a,b)=>b.value-a.value),{color:colors[0]});drawBars('genresChart',[...genreCounts].map(([label,value])=>({label,value})).sort((a,b)=>b.value-a.value),{color:colors[1],valueFormat:nf.format});drawYears(rows);let corrItems=['danceability','energy','valence','acousticness','instrumentalness','liveness','speechiness'].map(k=>{let c=corr(rows,k);return {label:k,value:Math.abs(c.r),actual:c.r,n:c.n}}).sort((a,b)=>b.value-a.value);drawBars('corrChart',corrItems,{color:colors[2],valueFormat:v=>v.toFixed(2)});document.querySelector('#corrChart').parentElement.querySelector('.sub').textContent='Absolute Pearson r; bars show magnitude. Signed r and sample size are listed below.';document.getElementById('corrDetails').innerHTML='<div class="legend">'+corrItems.map(x=>`<span>${x.label}: r=${x.actual.toFixed(2)} (n=${nf.format(x.n)})</span>`).join('')+'</div>';let topArtist=[...artists].sort((a,b)=>b[1]-a[1])[0],topGenre=[...genreCounts].sort((a,b)=>b[1]-a[1])[0],corrs=corrItems.filter(x=>x.n>2),strong=corrs[0];document.getElementById('insights').innerHTML=[[`Top artist`,topArtist?`${esc(topArtist[0])} · ${short(topArtist[1])} streams`:'No stream rows'],['Most tagged genre',topGenre?`${esc(topGenre[0])} · ${nf.format(topGenre[1])} tracks`:'No genre rows'],['Strongest feature correlation',strong?`${strong.label} · r = ${strong.actual.toFixed(2)} (n=${nf.format(strong.n)})`:'Insufficient paired data']].map(x=>`<div class="insight"><b>${x[0]}</b>${x[1]}</div>`).join('');renderTable(rows);}
function renderTable(rows){let start=page*PAGE_SIZE,sorted=[...rows].sort((a,b)=>(val(b,'spotify_streams')||-1)-(val(a,'spotify_streams')||-1)),shown=sorted.slice(start,start+PAGE_SIZE);document.getElementById('tableBody').innerHTML=shown.map(r=>`<tr><td>${esc(get(r,'track_name'))}</td><td>${esc(get(r,'artist_name'))}</td><td>${esc(get(r,'release_year'))}</td><td>${esc(genresOf(r).join(', '))}</td><td>${short(val(r,'spotify_streams'))}</td><td>${val(r,'popularity')===null?'—':val(r,'popularity').toFixed(1)}</td><td>${val(r,'danceability')===null?'—':val(r,'danceability').toFixed(2)}</td><td>${val(r,'energy')===null?'—':val(r,'energy').toFixed(2)}</td></tr>`).join('')||'<tr><td colspan="8" class="empty">No tracks match these filters.</td></tr>';document.getElementById('tableMeta').textContent=`${nf.format(rows.length)} rows match the current filters · sorted by reported streams`;document.getElementById('pageInfo').textContent=rows.length?`Showing ${start+1}–${Math.min(start+PAGE_SIZE,rows.length)} of ${nf.format(rows.length)}`:'No rows';document.getElementById('prev').disabled=page===0;document.getElementById('next').disabled=start+PAGE_SIZE>=rows.length}
function initQuality(q){let sources=q.sources||{};let data=[['2023 dataset',sources.spotify2023?.input_rows??0,`${sources.spotify2023?.duplicate_track_artist_rows??0} duplicate title/artist rows`],['Genre dataset',sources.genres?.input_rows??0,`${sources.genres?.unique_tracks??0} unique title/artist keys`],['2024 dataset',sources.spotify2024?.input_rows??0,`${sources.spotify2024?.duplicate_track_artist_rows??0} duplicate title/artist rows`],['Matched all 3',q.final?.rows_with_all_three_sources??0,'Exact normalized title + primary artist']];document.getElementById('quality').innerHTML=data.map(x=>`<div class="quality"><b>${nf.format(x[1])}</b><span>${x[0]} · ${x[2]}</span></div>`).join('');let years=[...new Set(allRows.map(r=>val(r,'release_year')).filter(x=>x!==null).map(x=>Math.round(x)))].sort((a,b)=>b-a);document.getElementById('yearFilter').innerHTML='<option value="">All years</option>'+years.map(y=>`<option>${y}</option>`).join('');let gs=[...new Set(allRows.flatMap(genresOf))].sort();document.getElementById('genreFilter').innerHTML='<option value="">All genres</option>'+gs.map(g=>`<option value="${esc(g)}">${esc(g)}</option>`).join('');document.getElementById('sourceBadge').textContent=`${nf.format(q.final?.rows??allRows.length)} tracks · ${q.final?.columns??0} fields in full file`}
function boot(){try{allRows=DATA.rows;initQuality({sources:RAW_Q,final:FINAL_Q});render();['search','yearFilter','genreFilter'].forEach(id=>document.getElementById(id).addEventListener(id==='search'?'input':'change',render));document.getElementById('reset').onclick=()=>{document.getElementById('search').value='';document.getElementById('yearFilter').value='';document.getElementById('genreFilter').value='';render()};document.getElementById('prev').onclick=()=>{page=Math.max(0,page-1);renderTable(filtered())};document.getElementById('next').onclick=()=>{page++;renderTable(filtered())};window.addEventListener('resize',render)}catch(e){document.querySelector('main').innerHTML=`<div class="error"><b>Could not load dashboard data.</b><p>${esc(e.message)}</p><p>Rebuild it with <code>python python/build_dashboard.py</code>.</p></div>`}}
boot();
</script></body></html>'''


def py_value(value):
    if pd.isna(value):
        return None
    if isinstance(value, (bool,)):
        return bool(value)
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def build() -> None:
    if not INPUT.exists():
        raise FileNotFoundError(f"Missing {INPUT}; create the final processed CSV first.")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(INPUT, encoding="utf-8-sig", low_memory=False)
    # Keep only the page's required values, in a compact positional format.
    data = df.reindex(columns=FIELDS)
    rows = [[py_value(v) for v in row] for row in data.itertuples(index=False, name=None)]
    DATA_OUT.write_text(json.dumps({"fields": FIELDS, "rows": rows}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    indexes = {field: i for i, field in enumerate(FIELDS)}
    raw_quality = json.loads((PROCESSED / "data_quality_report.json").read_text(encoding="utf-8"))
    final_quality = json.loads((PROCESSED / "final_processed_data_quality.json").read_text(encoding="utf-8"))
    embedded = PAGE.replace("__INDEX__", json.dumps(indexes))
    for placeholder, obj in (("__DATA__", {"rows": rows}), ("__RAWQ__", raw_quality), ("__FINALQ__", final_quality)):
        safe_json = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        embedded = embedded.replace(placeholder, safe_json)
    PAGE_OUT.write_text(embedded, encoding="utf-8")
    print(f"Created {PAGE_OUT.relative_to(ROOT)}")
    print(f"Created {DATA_OUT.relative_to(ROOT)} ({len(rows):,} tracks, {len(FIELDS)} fields)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="Generate the dashboard and serve it locally")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    build()
    if args.serve:
        handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
        server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
        print(f"Dashboard: http://127.0.0.1:{args.port}/web/")
        print("Press Ctrl+C to stop the local server.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    main()
