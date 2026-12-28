"use strict";
const {venues, diagrams, credits}=ATLAS;
const el=id=>document.getElementById(id);
const query=el("q"), season=el("season"), scope=el("scope"), detail=el("detail");
const escapeHtml=value=>String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const norm=s=>s.normalize("NFD").replace(/\p{M}/gu,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
const link=(label,url)=>`<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)} ↗</a>`;
const options=list=>list.map(([key,name])=>`<option value="${escapeHtml(key)}">${escapeHtml(name)}</option>`).join("");
const hitsYear=e=>!season.value||e[0]===Number(season.value);
const eligible=v=>v.layouts.filter(w=>w.events.some(hitsYear));
const latest=layouts=>layouts.reduce((a,b)=>{
    const [ay,ar]=a.events.filter(hitsYear).at(-1),[by,br]=b.events.filter(hitsYear).at(-1);
    return ay>by||(ay===by&&ar>br)?a:b;
});
const round=v=>Math.min(...eligible(v).flatMap(w=>w.events.filter(hitsYear).map(e=>e[1])));
const hasScope=v=>({"":true,one:v.count===1,many:v.layouts.length>1,geo:v.traces.length>0,period:!!v.audit89?.feature,new:!!v.geography&&v.traces.length>0,gap:!v.traces.length})[scope.value];
const term=w=>[w.name,w.years,...w.events.map(e=>e[2]+" GP "+e[0])].join(" ");
const searchIndex=new Map(venues.map(v=>[v.id,norm([v.id,v.name,v.place,v.alias,v.country,v.type,v.years,...v.layouts.map(term),...v.visuals.map(i=>i.title)].join(" "))]));
let [current,initial]=location.hash.slice(1).split("/");
let choice=Number(initial);
let visible=[];
function svg(id,ink="currentColor",metadata=""){
    const [d,transform]=diagrams[id];
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -4 508 508" ${metadata?'':'aria-hidden="true"'}>${metadata}<path fill="none" stroke="${ink}" stroke-width="15" stroke-linejoin="round" stroke-linecap="round" d="${escapeHtml(d)}"${transform?` transform="${escapeHtml(transform)}"`:""}/></svg>`;
}
function download(name,body,type){
    const a=document.createElement("a");
    a.download=name;
    a.href=URL.createObjectURL(new Blob([body],{type}));
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
// Local file links may navigate instead of saving when the archive is opened offline.
document.addEventListener("click",event=>{
    const a=event.target.closest('a[download][href$=".geojson"]');
    if(!a||typeof GEO_DATA==="undefined")return;
    const name=a.getAttribute("href").split("/").pop();
    const data=name==="geography.geojson"?GEO_DATA.main:
        name==="1989.geojson"?{type:"FeatureCollection",features:GEO_DATA.main.features.filter(f=>f.properties.year===1989)}:
        [...GEO_DATA.main.features,...GEO_DATA.candidates].find(f=>f.id+".geojson"===name);
    if(!data)return;
    event.preventDefault();
    download(name,JSON.stringify(data),"application/geo+json");
});
function periodCard(v){
    const set=GEO_DATA.main.features;
    const course=set.find(f=>f.id===v.audit89.feature);
    const other=set.find(f=>f.properties.venue_id===v.id&&f!==course);
    const g=course.properties;
    // Use the same north-up, local metre scale for both routes.
    const [lon,lat]=course.geometry.coordinates[0];
    const project=([x,y])=>[(x-lon)*111195*Math.cos(lat*Math.PI/180),(lat-y)*111195];
    const [route,later]=[course,other].map(f=>f.geometry.coordinates.map(project));
    const all=[...route,...later];
    const bounds=i=>[Math.min(...all.map(pt=>pt[i])),Math.max(...all.map(pt=>pt[i]))];
    const [left,right]=bounds(0),[top,bottom]=bounds(1);
    const scale=Math.min(310/(right-left),210/(bottom-top));
    const path=line=>"M"+line.map(([x,y])=>[(180+(x-(left+right)/2)*scale).toFixed(2),(123+(y-(top+bottom)/2)*scale).toFixed(2)].join(",")).join(" ");
    const bar=[1000,500,200,100,50].find(m=>m*scale<86);
    return `<div class="trace period">
      <div class="periodPlot">
        <svg viewBox="0 0 360 265" role="img" aria-label="1989 ${escapeHtml(v.name)} and the previous reference at the same scale, north up">
          <g fill="none" stroke-linecap="round" stroke-linejoin="round">
            <path class="later" d="${path(later)}" stroke="#a44c2f" stroke-width="2.8" stroke-dasharray="5 5"/>
            <path d="${path(route)}" stroke="currentColor" stroke-width="3.6"/>
          </g>
          <path d="M14 248v5h${bar*scale}v-5" fill="none" stroke="currentColor" stroke-width="2"/>
          <g font-family="monospace" font-size="14" fill="currentColor"><text x="14" y="242">${bar} m</text><text x="310" y="252">N ↑</text></g>
        </svg>
        <label><input type="checkbox" checked>Compare ${other.properties.trace_km.toFixed(3)} km reference</label>
      </div>
      <div class="periodInfo">
        <div class="label">1989 · ${escapeHtml(g.classification)}</div>
        <p><b>${g.trace_km.toFixed(3)} km</b> · ${g.difference_m>0?"+":""}${g.difference_m} m vs ${g.compare_km.toFixed(3)} km</p>
        <p class="caption">${escapeHtml(v.audit89.note)}</p>
        <div class="links"><a href="traces/${course.id}.geojson" download>Save 1989 trace ↓</a><a href="traces/1989.geojson" download>All seven ↓</a><a href="period-1989.md">Methods</a></div>
        <p class="caption">${link("Source",g.source_page||g.sourceMetadata||g.source)} · ${escapeHtml(g.credit)} · ${link(g.license,g.license_url)}</p>
      </div></div>`;
}
function geographicReferences(v,choice,links){
    const audit=v.audit89;
    const showPeriod=audit?.feature&&audit.layout===choice&&(!season.value||season.value==="1989");
    const yearNote=showPeriod?periodCard(v):!audit?.feature&&audit?.layout===choice && (!season.value||season.value==="1989")
        ? `<p class="${audit.status==="Replace"?"warn":"caption"}"><b>1989 · ${audit.status==="Replace"?"Needs a period trace":audit.status}</b> &nbsp; ${escapeHtml(audit.note)}</p>`:"";
    const cards=(v.geography||[]).map(g=>{
        const held=["Comparison","Under review"].includes(g.kind);
        const w=v.layouts[g.layout];
        const credit=g.license==="ODbL 1.0"?link("© OpenStreetMap contributors · ODbL","https://www.openstreetmap.org/copyright"):escapeHtml(g.credit)+(g.license==="CC BY 4.0"?" CC BY 4.0":"");
        return `<div class="trace">
        <svg viewBox="0 0 300 220" role="img" aria-label="North-up geographic trace for ${escapeHtml(v.name)}"><path d="${escapeHtml(g.path)}" fill="none" stroke="currentColor" stroke-width="4" stroke-linejoin="round"/><text fill="currentColor" font-family="monospace" font-size="15" x="150" y="214" text-anchor="middle">NORTH ↑</text></svg>
        <div><div class="label">${escapeHtml(g.kind)} · ${escapeHtml(g.era)}</div>
        <p><b>${g.km.toFixed(3)} km</b> · ${g.delta>0?"+":""}${g.delta} m vs ${w.km.toFixed(3)} km (${escapeHtml(w.years)})</p>
        ${held?'<p class="warn">Excluded from the main GeoJSON.</p>':g.layout!==choice?'<p class="warn">This reference covers another layout at this venue.</p>':""}
        <p class="caption">${escapeHtml(g.note)}</p>
        <div class="links"><a download href="${escapeHtml(g.file)}">Save ${held?"candidate":"trace"} ↓</a>${link("Map source",g.source)}</div>
        <p class="caption">${credit}</p></div></div>`;
    }).join("");
    const pending=v.lead?`<p class="caption">${escapeHtml(v.lead.note)} ${link(v.lead.label,v.lead.url)}</p>`:"";
    const jump=audit?.feature&&!showPeriod?`<button id="to1989">View 1989 trace</button>`:"";
    const old=links.length&&!cards?`<p class="caption">${showPeriod?"Earlier archive reference for comparison.":"Approximate site references. Source labels may span different layouts. Distances follow the plotted line."}</p><div class="links">${links.join("")}${jump}</div>`:"";
    return yearNote+cards+old+pending+(links.length?
        `<div class="links"><a href="geography.geojson" download>Save all ${GEO_DATA.main.features.length} traces ↓</a><a href="trace-notes.md">1989 review and credits</a></div><p class="caption">Filter by <code>venue_id = ${v.id}</code>.</p>`:
        '<p class="caption">No trace for this venue in the main collection. <a href="trace-notes.md">Research notes</a></p>');
}
function selectVenue(id,layoutNumber){
    const v=visible.find(x=>x.id===id);
    if(!v)return;
    const matches=eligible(v);
    const preferred=v.layouts[layoutNumber??(scope.value==="period"?v.audit89.layout:undefined)];
    const phrase=norm(query.value);
    const named=phrase?matches.filter(x=>norm(term(x)).includes(phrase)):[];
    const w=matches.includes(preferred)?preferred:latest(named.length?named:matches);
    current=id;
    choice=v.layouts.indexOf(w);
    history.replaceState(null,"","#"+id+"/"+choice);
    el("mobile").value=id;
    for(const b of el("list").children)b.setAttribute("aria-current",String(b.dataset.id===id));
    const active=el("list").querySelector('[aria-current="true"]');
    if(active)active.querySelector("svg").outerHTML=svg(w.diagram);
    const shared=v.layouts.filter(a=>diagrams[a.diagram][0]===diagrams[w.diagram][0]);
    const note=shared.length>1?`<p class="warn">This outline covers ${shared.length} records here. Check the period sources for smaller changes.</p>`:"";
    const label=matches.map(a=>[v.layouts.indexOf(a),a.years+" · "+a.km.toFixed(3)+" km"]);
    const events=w.events.filter(hitsYear);
    const visuals=v.visuals.slice().sort((a,b)=>Number(w.events.some(e=>e[0]===Number(b.title.slice(0,4))))-Number(w.events.some(e=>e[0]===Number(a.title.slice(0,4)))));
    const traceLinks=v.traces.filter(([yr])=>!v.audit89?.feature||yr!=="1989").map(([yr,km,url])=>link(`${yr.endsWith("-")?yr.slice(0,-1)+" onwards":yr} · ${km.toFixed(3)} km`,url));
    const filled=v.id==="adelaide"?`<a href="../adelaide-f1/index.html">Full Adelaide archive →</a>`:"";
    const refs=[["Circuit overview",v.overview],["Additional map",v.map],["Commons collection",v.commons]];
    if(v.history)refs.unshift(["Layout history",v.history]);
    const mapSource=credits.source+"/"+w.diagram+".svg";
    detail.innerHTML=`
      <div class="eyebrow">${escapeHtml(v.country)} &nbsp; / &nbsp; ${escapeHtml(v.type)}</div>
      <h2>${escapeHtml(v.name)}</h2>
      <p class="subtitle">${escapeHtml(v.years)} &nbsp; · &nbsp; ${v.count} ${v.count===1?"race":"races"}${v.alias?" &nbsp; · &nbsp; "+escapeHtml(v.alias):""}</p>
      <div class="hero">
        <div class="map">
          <div class="mapbar"><span>Course outline</span><span>${escapeHtml(w.years)}</span></div>
          ${svg(w.diagram)}
          <div class="mapbar">${link("Roy / F1DB",mapSource)}<button id="save">Save SVG ↓</button></div>
        </div>
        <div class="spec">
          <label class="label" for="layout">${escapeHtml(w.kind)} &nbsp; / &nbsp; ${choice+1} of ${v.layouts.length}</label>
          <select id="layout" ${matches.length===1?"disabled":""}>${options(label)}</select>
          <h3>${escapeHtml(w.name)}</h3>
          <div class="stats">
            <div class="stat"><b>${w.km.toFixed(3)}</b><small>Lap km</small></div>
            <div class="stat"><b>${w.turns??"?"}</b><small>${w.turns?"Turns":"Unverified turns"}</small></div>
            <div class="stat"><b>${w.events.length}</b><small>${w.events.length===1?"Race":"Races"}</small></div>
          </div>
          ${w.note?`<p class="subtext">${escapeHtml(w.note)}</p>`:""}
          ${note}
          <div class="links">${w.refs.map(r=>link(...r)).join("")}</div>
        </div>
      </div>
      <div class="links">${refs.map(r=>link(...r)).join("")}${filled}</div>
      <section>
        <div class="flex"><h3>Visual references</h3><span class="subtext">Across all years at this venue</span></div>
        <div class="sources">${visuals.map(item=>`<div class="source">
          <div class="label">${escapeHtml(item.source)}</div>
          <h4>${link(item.title,item.url)}</h4><p>${escapeHtml(item.note)}</p></div>`).join("")}</div>
      </section>
      <section>
        <h3>Official race results</h3>
        <p class="caption">${season.value?"Selected season and layout":"Races on the selected layout"} · Formula 1</p>
        <div class="results">${events.map(([year,r,gp,url])=>`<a class="result" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${year} · R${r} ${escapeHtml(gp)}${gp==="Indianapolis"?" 500":""} ↗</a>`).join("")}</div>
      </section>
      <section>
        <h3>Geographic references</h3>
        ${geographicReferences(v,choice,traceLinks)}
        ${v.withheld.length?`<details><summary>Excluded files (${v.withheld.length})</summary>${v.withheld.map(([yr,why,url])=>`<p class="subtext">${link(yr,url)} &nbsp; ${escapeHtml(why)}</p>`).join("")}</details>`:""}
      </section>`;
    el("layout").value=choice;
    if(el("to1989"))el("to1989").onclick=()=>{
        season.value="1989";query.value="";refresh();detail.querySelector(".period")?.scrollIntoView({block:"center"});
    };
    el("layout").onchange=e=>selectVenue(id,Number(e.target.value));
    el("save").onclick=()=>{
        const description=escapeHtml([v.name,w.years,w.name,credits.outlines,mapSource,credits.license,shared.length>1?"Shared drawing for multiple specifications.":""].join(" · "));
        download(w.diagram+".svg",svg(w.diagram,"#132b31",`<title>${escapeHtml(v.name)}</title><desc>${description}</desc>`),"image/svg+xml");
    };
}
function refresh(keep=false){
    const words=norm(query.value).split(" ");
    visible=venues.filter(v=>hasScope(v)&&eligible(v).length&&words.every(word=>searchIndex.get(v.id).includes(word)));
    if(season.value)visible.sort((a,b)=>round(a)-round(b));
    el("total").textContent=visible.length+" of "+venues.length+" venues";
    el("sort").textContent=season.value?"Race order":"A – Z";
    const mkLabel=v=>season.value?"R"+round(v)+" · "+v.country:v.country+" · "+v.count+(v.count===1?" race":" races");
    el("mobile").innerHTML=options(visible.map(v=>[v.id,v.name+" — "+mkLabel(v)]));
    el("mobile").disabled=!visible.length;
    el("list").innerHTML=visible.map(v=>`<button class="venue" data-id="${v.id}">${svg(latest(eligible(v)).diagram)}<span><b>${escapeHtml(v.name)}</b><small>${escapeHtml(mkLabel(v))}</small></span></button>`).join("");
    if(!visible.length){
        detail.innerHTML="<h2>No matching circuits</h2><p class='subtitle'>Try a different venue or reset the filters.</p>";
        return;
    }
    const id=visible.some(v=>v.id===current)?current:visible[0].id;
    selectVenue(id,keep?choice:undefined);
    const list=el("list"), active=list.querySelector('[aria-current="true"]');
    list.scrollTop=Math.max(0,active.offsetTop-list.offsetTop-list.clientHeight/3);
}
el("list").onclick=e=>{
    const b=e.target.closest("button");
    if(b){selectVenue(b.dataset.id); if(detail.getBoundingClientRect().top<0)detail.scrollIntoView();}
};
el("mobile").onchange=e=>selectVenue(e.target.value);
season.insertAdjacentHTML("beforeend",options(Array.from({length:77},(_,i)=>[2026-i,2026-i])));
query.oninput=()=>refresh();
season.onchange=scope.onchange=()=>refresh();
el("reset").onclick=()=>{season.value=scope.value=query.value="";current="adelaide";refresh();};
el("about").onclick=()=>el("notes").showModal();
el("f1db").href=credits.source;
el("json").onclick=()=>download("f1-circuit-archive.json",JSON.stringify(ATLAS,null,2),"application/json");
if(current==="1989"){
    season.value="1989";
    scope.value="period";
    current="imola";
}
refresh(true);
