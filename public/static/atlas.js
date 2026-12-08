"use strict";
const $=id=>document.getElementById(id);
const {groups,stages,estimates,recent}=JSON.parse($("data").textContent);
const view=document.body.dataset.view;
const ist=t=>new Intl.DateTimeFormat("en-IN",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Kolkata"}).format(new Date(t))+" IST";
const esc=s=>String(s??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
for(const control of document.querySelectorAll("button:not([title]),select:not([title]),input:not([title])")){
 const label=control.labels?.[0]?.childNodes[0]?.textContent?.trim();
 control.title=label || control.textContent.trim() || control.getAttribute("aria-label") || "Select observation";
}
function download(name,text,type){const a=document.createElement("a"),url=URL.createObjectURL(new Blob([text],{type}));a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
function showError(message){$("error").hidden=false;$("error").textContent=message}
window.addEventListener("error",()=>showError("This panel could not finish loading. Refresh the page to retry."));
function toggleNav(closed){document.body.classList.toggle("closed",closed);$("menu").setAttribute("aria-expanded",String(!closed))}
toggleNav(matchMedia("(max-width:760px)").matches);
$("menu").onclick=()=>toggleNav(!document.body.classList.contains("closed"));
const rows=()=>groups[$("storm").value];
function table(headers,body){return "<table><thead><tr>"+headers.map(h=>"<th>"+esc(h)+"</th>").join("")+"</tr></thead><tbody>"+body.map(r=>"<tr>"+r.map(c=>"<td>"+c+"</td>").join("")+"</tr>").join("")+"</tbody></table>"}
function populateTimes(){const select=$("jump");select.replaceChildren(...rows().map((r,i)=>new Option(ist(r.time),i)))}
if(view==="time"){
  function jump(){const row=rows()[+$("jump").value];$("map").src="/explorer?"+new URLSearchParams({storm:row.storm,time:row.time})}
  window.addEventListener("message",event=>{
    const message=event.data;
    if(event.origin!==location.origin||event.source!==$("map").contentWindow||message?.type!=="atlas-observation"||!groups[message.storm])return;
    if($("storm").value!==message.storm){$("storm").value=message.storm;populateTimes()}
    const index=rows().findIndex(r=>r.time===message.time);if(index>=0)$("jump").value=index;
  });
  populateTimes();jump();$("storm").onchange=()=>{populateTimes();jump()};$("jump").onchange=jump;
}
if(view==="presentation")$("deck-storm").onchange=e=>location.assign("/?view=presentation&storm="+encodeURIComponent(e.target.value));
if(view==="presentation")$("fullscreen").onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{showError("Full screen is unavailable here. Open the downloaded presentation in a desktop browser.")}};
if(view==="analysis"){
  let latest=null;
  $("collection").onchange=()=>location.assign("/?view=analysis&storm="+encodeURIComponent($("collection").value));
  const form=$("analysis"),status=$("status");
  function clear(){latest=null;$("report").hidden=true;$("results").replaceChildren();status.textContent=""}
  form.querySelector(".primary").disabled=false;
  form.onchange=clear;
  form.onsubmit=async event=>{
    event.preventDefault();clear();
    const files=Array.from($("files").files),selected=Array.from(document.querySelectorAll(".sample:checked"),x=>+x.value);
    const count=files.length||selected.length;
    if(!count||count>4){status.textContent="Choose one to four images.";return}
    if(files.reduce((sum,f)=>sum+f.size,0)>4*1024*1024){status.textContent="For hosted inference, select a batch under 4 MB.";return}
    const options={method:"POST"};
    if(files.length){const data=new FormData();files.forEach(f=>data.append("images",f));options.body=data}
    else{options.headers={"Content-Type":"application/json"};options.body=JSON.stringify({sample_indices:selected,collection:$("collection").value})}
    const engine=$("engine").value;
    Array.from(form.elements).forEach(el=>el.disabled=true);status.textContent="Analyzing satellite observations…";
    try{
      const res=await fetch("/api/analyze?engine="+engine,options),data=await res.json();if(!res.ok)throw Error(data.error||"Inference failed.");
      latest={engine,results:data.results.map(({preview,...r})=>r),summaries:data.summaries};
      $("results").innerHTML=data.results.map(r=>`<article class="sampleResult"><img alt="Submitted observation" src="${esc(r.preview)}"><h3>${esc(r.record?.storm||r.name)}</h3><p>${esc(r.record?.local_time||"Unmatched upload")}</p><p>Recorded · ${esc(r.record?.stage_label||"Unavailable")}<br>Model · <b>${esc(r.prediction_label||"Unavailable")}</b></p>${engine==="transition" ? "<small>"+(r.used_transition?"Previous frame used":"Image-only estimate")+"</small>" : ""}${Object.entries(r.probabilities).sort((a,b)=>b[1]-a[1]).map(([s,p])=>`<div class="bar" title="${esc(stages[s]||s)}: model probability"><span>${esc(stages[s]||s)}</span><meter min="0" max="1" value="${p}"></meter><span>${(p*100).toFixed(1)}%</span></div>`).join("")}${r.record?`<p>${r.record.correct==null?"Unscored":r.record.correct?"Correct classification":"Stage mismatch"} · ordinal error ${esc(r.record.ordinal_error)}<br>${r.record.scan_start?"Satellite scan · "+esc(ist(r.record.scan_start))+"<br>":""}<br>IMD wind ${r.record.wind!=null?esc(r.record.wind)+" kt":r.record.wind_range_kmh?.[0]?r.record.wind_range_kmh.join("–")+" km/h":"unavailable"} · ${esc(r.record.lat)}°N, ${esc(r.record.lon)}°E</p><a href="${esc(r.record.source)}" target="_blank" rel="noopener">Source record</a>`:""}</article>`).join("");
      $("report").hidden=false;status.textContent=[...data.summaries,"Super Cyclonic Storm has no training examples. Amphan’s enhanced-colour panels differ from the infrared training imagery."].join(" ");
    }catch(e){status.textContent=e.message+" Try again with a smaller batch."}finally{Array.from(form.elements).forEach(el=>el.disabled=false)}
  };
  $("report").onclick=()=>download("cyclone-analysis.json",JSON.stringify(latest,null,2),"application/json");
}
if(view==="broadcaster"){
 const hi={D:"अवदाब",DD:"गहरा अवदाब",CS:"चक्रवाती तूफान",SCS:"प्रबल चक्रवाती तूफान",VSCS:"अति प्रबल चक्रवाती तूफान",ESCS:"अत्यंत प्रबल चक्रवाती तूफान",SuCS:"महाचक्रवात"};
 function briefing(){window.speechSynthesis?.cancel();$("status").textContent="";const r=rows()[+$("jump").value],date=ist(r.time);
  $("script").textContent=$("language").value==="hi-IN"?`भारतीय मौसम विभाग के अभिलेख के अनुसार, ${new Date(r.time).toLocaleString("hi-IN",{timeZone:"Asia/Kolkata"})} भारतीय समय पर ${r.storm} की श्रेणी ${hi[r.stage]} थी। केंद्र ${r.lat} डिग्री उत्तर और ${r.lon} डिग्री पूर्व पर था। ${r.wind!=null?"हवा की गति "+r.wind+" नॉट थी।":r.wind_min_kmh?"हवा की गति "+r.wind_min_kmh+" से "+r.wind_max_kmh+" किमी प्रति घंटा थी।":""} ${r.pressure!=null?"केंद्रीय दबाव "+r.pressure+" हेक्टोपास्कल था।":""}`:`At ${date}, IMD recorded ${r.storm} as a ${stages[r.stage].toLowerCase()}, centered at ${r.lat} degrees north and ${r.lon} degrees east. ${r.wind!=null?"Sustained winds were "+r.wind+" knots.":r.wind_min_kmh?"Reported winds were "+r.wind_min_kmh+" to "+r.wind_max_kmh+" kilometres per hour.":"Wind speed is unavailable."} ${r.pressure!=null?"Central pressure was "+r.pressure+" hectopascals.":""}`;
 $("brief-source").href=r.source;
 const info=recent.find(item=>item.name===r.storm),prev=rows()[+$("jump").value-1],hindi=$("language").value==="hi-IN";
 if(prev){const rank=Object.keys({D:0,DD:1,CS:2,SCS:3,VSCS:4,ESCS:5,SuCS:6}),delta=rank.indexOf(r.stage)-rank.indexOf(prev.stage);
 $("script").textContent+=hindi?" पिछली दर्ज श्रेणी "+hi[prev.stage]+" थी।":" Since the previous archived observation the recorded stage "+(delta>0?"increased":delta<0?"decreased":"remained steady")+"."}
 if(r.movement_direction&&!hindi)$("script").textContent+=" IMD reported movement "+r.movement_direction+" at "+r.movement_kmh+" kilometres per hour.";
 if(info)$("script").textContent+=hindi?" भू-प्रवेश का अभिलेख: "+info.landfall+", "+info.landfall_time+"।":" The documented landfall was "+info.landfall+", "+info.landfall_time+".";
 const prediction=estimates[r.image];if(prediction)$("script").textContent+= $("language").value==="hi-IN"?` उपग्रह चित्र के आधार पर प्रायोगिक मॉडल का अनुमान ${hi[prediction]} है।`:` Based on the matched satellite frame, the experimental image model estimates ${stages[prediction].toLowerCase()}.`;
 }
 populateTimes();briefing();$("storm").onchange=()=>{populateTimes();briefing()};$("language").onchange=$("jump").onchange=briefing;
 const speech=window.speechSynthesis;speech?.getVoices();
 $("speak").onclick=()=>{const lang=$("language").value,voice=speech?.getVoices().find(v=>v.lang.toLowerCase().startsWith(lang.slice(0,2)));if(!voice){$("status").textContent="Install a system voice for this language to enable narration. The transcript is available above.";return}speech.cancel();const u=new SpeechSynthesisUtterance($("script").textContent);u.voice=voice;u.lang=lang;u.onerror=()=>{$("status").textContent="Voice playback was interrupted."};speech.speak(u)};
 $("stop").onclick=()=>speech?.cancel();window.addEventListener("pagehide",()=>speech?.cancel());
}
if(view==="comparison"){
 const hour=$("compare-hour");
 const age=(r,name)=>(Date.parse(r.scan_start)-Date.parse(groups[name][0].time))/3600000;
 function compareScans(){
   $("elapsed").textContent=hour.value+" h";
   $("scan-comparison").innerHTML=recent.map(({name})=>{
     const frames=groups[name].filter(r=>r.image && age(r,name)<=Number(hour.value)),r=frames.at(-1);
     return '<article class="card"><h3>'+esc(name)+'</h3>'+(r?'<img loading="lazy" width="96" height="96" src="/frame/'+encodeURI(r.image)+'" alt="Infrared scan"><p>Latest available scan · '+esc(ist(r.scan_start))+'</p><p>Bulletin stage · '+esc(stages[r.stage]||r.stage)+'</p>':'<p>No scan yet at this lifecycle hour.</p>')+'</article>';
   }).join("");
 }
 hour.max=Math.ceil(Math.max(...recent.flatMap(({name})=>groups[name].filter(r=>r.image).map(r=>age(r,name)))));
 hour.value=Math.round(Number(hour.max)/2);hour.oninput=compareScans;compareScans();
 function chart(field,title){const value=r=>field==="wind_upper"?(r.wind_max_kmh??(r.wind!=null?r.wind*1.852:null)):r[field];
 const series=[$("storm").value,$("other").value].map(name=>groups[name].filter(r=>value(r)!=null).map(r=>({x:(Date.parse(r.time)-Date.parse(groups[name][0].time))/3600000,y:value(r)})));
 const pts=series.flat(),maxX=Math.max(1,...pts.map(p=>p.x)),lo=Math.min(...pts.map(p=>p.y)),hi=Math.max(lo+1,...pts.map(p=>p.y)),x=t=>55+t/maxX*600,y=v=>175-(v-lo)/(hi-lo)*145;
 if(!pts.length)return "<section class=card><h2>"+title+"</h2><p>No scalar observations available.</p></section>";
 const lines=series.map((s,i)=>`<polyline fill="none" stroke="${i?"#ffa970":"#66e5e0"}" stroke-width="3" points="${s.map(p=>x(p.x)+","+y(p.y)).join(" ")}"/>`).join("");
 return `<section class="card"><h2>${title}</h2><p><span style="color:#66e5e0">${esc($("storm").value)}</span> · <span style="color:#ffa970">${esc($("other").value)}</span></p><svg class="chart" role="img" aria-label="${title} by hours since first recorded position" viewBox="0 0 690 215"><g fill="#adbfce" font-size="14">${[lo,(lo+hi)/2,hi].map(v=>`<path d="M55 ${y(v)} H655" stroke="#314252"/><text x="4" y="${y(v)+4}">${v}</text>`).join("")}<text x="55" y="204">0 h</text><text x="510" y="204">${maxX} h since first record</text></g>${lines}</svg></section>`}
 function draw(){if($("storm").value===$("other").value){$("charts").textContent="Choose two different cyclones.";return}$("charts").innerHTML=([$("storm").value,$("other").value].some(name=>recent.some(r=>r.name===name))?chart("wind_upper","Sustained wind (km/h, upper limit for ranges)"):chart("wind","Sustained wind (kt)"))+chart("pressure","Central pressure (hPa)")}
 $("storm").onchange=$("other").onchange=draw;draw();
}
if(view==="transitions"){
 function draw(){let list=rows(),changes=[];list.slice(1).forEach((r,i)=>{let prev=list[i];if(prev.stage!==r.stage)changes.push([ist(prev.time),ist(r.time),esc(stages[prev.stage]||prev.stage)+" → "+esc(stages[r.stage]||r.stage),r.wind==null||prev.wind==null?"—":String(r.wind-prev.wind)])});
 $("transitions").innerHTML=table(["From (IST)","To (IST)","IMD stages","Wind change (kt)"],changes)}
 function sim(){const wind=+$("sim").value,thresholds=[17,28,34,48,64,90,120],k=thresholds.filter(x=>wind>=x).length;const code=["D","DD","CS","SCS","VSCS","ESCS","SuCS"][k-1];$("simvalue").textContent=wind+" kt · "+(code?stages[code]:"Low pressure area")}
 $("sim").oninput=sim;$("storm").onchange=draw;draw();sim();
}
if(view==="dataset"){
 const filtered=()=>rows().filter(r=>(!$("stage").value||r.stage===$("stage").value)&&(!$("matched").checked||r.image));
 function draw(){const records=filtered();$("count").textContent=records.length+" observations · "+(records[0]?.partition||"—")+" partition · "+records.filter(r=>!r.image).length+" missing images · "+records.filter(r=>r.pressure==null).length+" missing pressures · "+Object.keys(stages).map(s=>(stages[s]||s)+" "+records.filter(r=>r.stage===s).length).join(" / ");$("records").innerHTML=table(["Time (IST)","Stage","Wind (kt unless indicated)","Pressure (hPa)","Position","Frame","Provenance"],records.map(r=>[ist(r.time),esc(stages[r.stage]||r.stage)+(r.quality_note?" · "+esc(r.quality_note):""),r.wind!=null?esc(r.wind):r.wind_min_kmh?r.wind_min_kmh+"–"+r.wind_max_kmh+" km/h":"—",esc(r.pressure),esc(r.lat)+"°N, "+esc(r.lon)+"°E",r.image?`<a target="_blank" href="/frame/${encodeURI(r.image)}"><img loading="lazy" width="66" height="66" alt="Satellite observation" src="/thumbnail/${encodeURI(r.image)}"></a>`:"—",`<a href="${esc(r.source)}" target="_blank" rel="noopener">IMD</a>`]))}
 [$("storm"),$("stage"),$("matched")].forEach(el=>el.onchange=draw);draw();
 $("csv").onclick=()=>{const keys=[...new Set(rows().flatMap(Object.keys))];const formatCsv=(k,v)=>(k==="stage"||k==="previous_stage")&&v?(stages[v]||v):v;download("cyclone-observations.csv",[keys.join(","),...filtered().map(r=>keys.map(k=>'"'+String(formatCsv(k,r[k])??"").replaceAll('"','""')+'"').join(","))].join("\r\n"),"text/csv")};
}

function seriesChart(series, labels, times){
 const width=640,height=160,all=series.flat(),lo=Math.min(...all),span=Math.max(1,Math.max(...all)-lo);
 const x=i=>35+(times[i]-times[0])*590/Math.max(1,times.at(-1)-times[0]);
 const y=v=>height-18-(v-lo)*112/span;
 return '<svg viewBox="0 0 640 160" class="chart" role="img" aria-label="'+esc(labels.join(' and '))+'">'+series.map((s,k)=>'<polyline fill="none" stroke="'+['#69e6e0','#ffa970'][k]+'" stroke-width="2" points="'+s.map((v,i)=>x(i)+','+y(v)).join(' ')+'"/>').join('')+'</svg><small>'+esc(labels[0])+' (cyan) · '+esc(labels[1])+' (orange) · horizontal axis UTC</small>';
}
if(view==="research" && $("study-data")){
 const data=JSON.parse($("study-data").textContent);
 function timeline(){
   const rows=data[$("cohort").value].rows.filter(r=>r.storm===$("study-storm").value).sort((a,b)=>a.time.localeCompare(b.time));
   const codes=["D","DD","CS","SCS","VSCS","ESCS","SuCS"];
   const m=data[$("cohort").value].per_storm[$("study-storm").value];
   $("storm-score").textContent=m.count+" images · accuracy "+(100*m.accuracy).toFixed(1)+"% · macro F1 "+m.macro_f1.toFixed(3);
   $("stage-timeline").innerHTML=seriesChart([rows.map(r=>codes.indexOf(r.stage)),rows.map(r=>codes.indexOf(r.predicted))],["IMD","Hybrid"],rows.map(r=>Date.parse(r.time)))+table(["Observation (IST)","IMD","Hybrid","Score"],rows.map(r=>[ist(r.time),esc(stages[r.stage]||r.stage),esc(stages[r.predicted]||r.predicted),r.score.toFixed(3)]));
 }
 function draw(){
   const e=data[$("cohort").value],m=e.overall,codes=m.per_class.map(r=>r.stage);
   $("study-summary").textContent='Weighted F1 '+m.weighted_f1.toFixed(3)+' · within one stage '+(100*m.within_one).toFixed(1)+'% · '+m.neighbouring+' adjacent errors · '+m.distant+' distant errors. '+['transition','stable'].map(k=>k+' window accuracy '+(e[k]?(100*e[k].accuracy).toFixed(1)+'% · macro F1 '+e[k].macro_f1.toFixed(3)+' (n='+e[k].count+')':'unavailable')).join(' · ');
   $("stage-metrics").innerHTML=table(["Stage","Precision","Recall","F1","Support"],m.per_class.map(r=>[esc(stages[r.stage]||r.stage),r.precision.toFixed(2),r.recall.toFixed(2),r.f1.toFixed(2),r.support]));
   $("matrix").innerHTML=table(["IMD / model",...codes.map(s=>stages[s]||s)],m.confusion.map((row,i)=>[esc(stages[codes[i]]||codes[i]),...row.map((n,j)=>'<button data-i="'+i+'" data-j="'+j+'" title="Inspect '+esc(stages[codes[i]]||codes[i])+' predicted as '+esc(stages[codes[j]]||codes[j])+'" '+(n?'':'disabled')+'>'+n+'</button>')]));
   $("mistakes").replaceChildren();
   $("matrix").onclick=event=>{const b=event.target.closest('button');if(!b)return;
     $("mistakes").innerHTML=e.rows.filter(r=>r.stage===codes[b.dataset.i]&&r.predicted===codes[b.dataset.j]).map(r=>'<article><img loading="lazy" src="/thumbnail/'+encodeURI(r.image)+'" alt="Matched infrared image"><p>'+esc(r.storm)+' · '+ist(r.time)+'<br>'+esc(stages[r.stage]||r.stage)+' → '+esc(stages[r.predicted]||r.predicted)+' · distance '+r.distance+' · score '+r.score.toFixed(3)+'</p></article>').join('');};
   $("study-storm").replaceChildren(...Object.keys(e.per_storm).map(n=>new Option(n,n)));timeline();
 }
 $("cohort").onchange=draw;$("study-storm").onchange=timeline;draw();
}
if(view==="forecast"){
 const data=JSON.parse($("forecast-data").textContent);
 function show(){
   const run=data[$("horizon").value],m=run.models[$("forecast-model").value],score=m.test;
   const rows=m.issued.filter(r=>r.storm===$("forecast-storm").value).sort((a,b)=>a.time.localeCompare(b.time));
   $("forecast-score").textContent='All held-out storms · MAE '+score.mae.toFixed(2)+' kt · RMSE '+score.rmse.toFixed(2)+' kt · direction '+(100*score.direction).toFixed(1)+'% · persistence MAE '+run.models.Persistence.test.mae.toFixed(2)+' kt · '+score.n+' forecasts. Validation-selected model: '+run.selected+'.';
   $("forecast-plot").innerHTML=seriesChart([rows.map(r=>r.actual),rows.map(r=>r.predicted)],["Recorded wind at valid time","Forecast wind"],rows.map(r=>Date.parse(r.valid)));
   $("forecast-rows").innerHTML=table(["Issued (IST)","Valid (IST)","Initial wind","Forecast change","Forecast wind","Actual wind"],rows.map(r=>[ist(r.time),ist(r.valid),r.wind,r.delta.toFixed(1),r.predicted.toFixed(1),r.actual]));
 }
 function horizon(){const r=data[$("horizon").value];$("forecast-model").replaceChildren(...Object.keys(r.models).map(n=>new Option(n,n)));$("forecast-model").value=r.selected;$("forecast-storm").replaceChildren(...[...new Set(r.models.Persistence.issued.map(p=>p.storm))].map(n=>new Option(n,n)));show()}
 $("horizon").onchange=horizon;$("forecast-model").onchange=$("forecast-storm").onchange=show;horizon();
}
