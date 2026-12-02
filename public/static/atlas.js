"use strict";
const $=id=>document.getElementById(id);
const {groups,stages,estimates}=JSON.parse($("data").textContent);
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
  populateTimes();jump();$("storm").onchange=()=>{populateTimes();jump()};$("jump").onchange=jump;
}
if(view==="presentation")$("fullscreen").onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{showError("Full screen is unavailable here. Open the downloaded presentation in a desktop browser.")}};
if(view==="analysis"){
  let latest=null;
  const form=$("analysis"),status=$("status");
  function clear(){latest=null;$("report").hidden=true;$("results").replaceChildren();status.textContent=""}
  form.onchange=clear;
  form.onsubmit=async event=>{
    event.preventDefault();clear();
    const files=Array.from($("files").files),selected=Array.from(document.querySelectorAll(".sample:checked"),x=>+x.value);
    const count=files.length||selected.length;
    if(!count||count>4){status.textContent="Choose one to four images.";return}
    if(files.reduce((sum,f)=>sum+f.size,0)>4*1024*1024){status.textContent="For hosted inference, select a batch under 4 MB.";return}
    const options={method:"POST"};
    if(files.length){const data=new FormData();files.forEach(f=>data.append("images",f));options.body=data}
    else{options.headers={"Content-Type":"application/json"};options.body=JSON.stringify({sample_indices:selected})}
    const engine=$("engine").value;
    Array.from(form.elements).forEach(el=>el.disabled=true);status.textContent="Analyzing satellite observations…";
    try{
      const res=await fetch("/api/analyze?engine="+engine,options),data=await res.json();if(!res.ok)throw Error(data.error||"Inference failed.");
      latest={engine,results:data.results.map(({preview,...r})=>r),summaries:data.summaries};
      $("results").innerHTML=data.results.map(r=>`<article class="sampleResult"><img alt="Submitted observation" src="${esc(r.preview)}"><h3>${esc(r.record?.storm||r.name)}</h3><p>${esc(r.record?.local_time||"Unmatched upload")}</p><p>Recorded · ${esc(r.record?.stage_label||"Unavailable")}<br>Model · <b>${esc(r.prediction_label||"Unavailable")}</b></p>${engine==="transition" ? "<small>"+(r.used_transition?"Previous frame used":"Image-only estimate")+"</small>" : ""}${Object.entries(r.probabilities).sort((a,b)=>b[1]-a[1]).map(([s,p])=>`<div class="bar" title="${esc(stages[s])}: model probability"><span>${esc(s)}</span><meter min="0" max="1" value="${p}"></meter><span>${(p*100).toFixed(1)}%</span></div>`).join("")}${r.record?`<p>IMD wind ${esc(r.record.wind)} kt · ${esc(r.record.lat)}°N, ${esc(r.record.lon)}°E</p><a href="${esc(r.record.source)}" target="_blank" rel="noopener">Source record</a>`:""}</article>`).join("");
      $("report").hidden=false;status.textContent=[...data.summaries,"Super cyclonic storm has no training examples. Amphan’s enhanced-colour panels differ from the infrared training imagery."].join(" ");
    }catch(e){status.textContent=e.message+" Try again with a smaller batch."}finally{Array.from(form.elements).forEach(el=>el.disabled=false)}
  };
  $("report").onclick=()=>download("cyclone-analysis.json",JSON.stringify(latest,null,2),"application/json");
}
if(view==="broadcaster"){
 const hi={D:"अवदाब",DD:"गहरा अवदाब",CS:"चक्रवाती तूफान",SCS:"प्रबल चक्रवाती तूफान",VSCS:"अति प्रबल चक्रवाती तूफान",ESCS:"अत्यंत प्रबल चक्रवाती तूफान",SuCS:"महाचक्रवात"};
 function briefing(){window.speechSynthesis?.cancel();$("status").textContent="";const r=rows()[+$("jump").value],date=ist(r.time);
  $("script").textContent=$("language").value==="hi-IN"?`भारतीय मौसम विभाग के अभिलेख के अनुसार, ${new Date(r.time).toLocaleString("hi-IN",{timeZone:"Asia/Kolkata"})} भारतीय समय पर ${r.storm} की श्रेणी ${hi[r.stage]} थी। केंद्र ${r.lat} डिग्री उत्तर और ${r.lon} डिग्री पूर्व पर था। दर्ज हवा की गति ${r.wind} नॉट और केंद्रीय दबाव ${r.pressure} हेक्टोपास्कल था।`:`At ${date}, IMD recorded ${r.storm} as a ${stages[r.stage].toLowerCase()}, centered at ${r.lat} degrees north and ${r.lon} degrees east. Sustained winds were ${r.wind} knots and central pressure was ${r.pressure} hectopascals.`;
 const prediction=estimates[r.image];if(prediction)$("script").textContent+= $("language").value==="hi-IN"?` उपग्रह चित्र के आधार पर प्रायोगिक मॉडल का अनुमान ${hi[prediction]} है।`:` Based on the matched satellite frame, the experimental image model estimates ${stages[prediction].toLowerCase()}.`;
 }
 populateTimes();briefing();$("storm").onchange=()=>{populateTimes();briefing()};$("language").onchange=$("jump").onchange=briefing;
 const speech=window.speechSynthesis;speech?.getVoices();
 $("speak").onclick=()=>{const lang=$("language").value,voice=speech?.getVoices().find(v=>v.lang.toLowerCase().startsWith(lang.slice(0,2)));if(!voice){$("status").textContent="Install a system voice for this language to enable narration. The transcript is available above.";return}speech.cancel();const u=new SpeechSynthesisUtterance($("script").textContent);u.voice=voice;u.lang=lang;u.onerror=()=>{$("status").textContent="Voice playback was interrupted."};speech.speak(u)};
 $("stop").onclick=()=>speech?.cancel();window.addEventListener("pagehide",()=>speech?.cancel());
}
if(view==="comparison"){
 function chart(field,title){const series=[$("storm").value,$("other").value].map(name=>groups[name].filter(r=>r[field]!=null).map(r=>({x:(Date.parse(r.time)-Date.parse(groups[name][0].time))/3600000,y:r[field]})));
 const pts=series.flat(),maxX=Math.max(1,...pts.map(p=>p.x)),lo=Math.min(...pts.map(p=>p.y)),hi=Math.max(lo+1,...pts.map(p=>p.y)),x=t=>55+t/maxX*600,y=v=>175-(v-lo)/(hi-lo)*145;
 const lines=series.map((s,i)=>`<polyline fill="none" stroke="${i?"#ffa970":"#66e5e0"}" stroke-width="3" points="${s.map(p=>x(p.x)+","+y(p.y)).join(" ")}"/>`).join("");
 return `<section class="card"><h2>${title}</h2><p><span style="color:#66e5e0">${esc($("storm").value)}</span> · <span style="color:#ffa970">${esc($("other").value)}</span></p><svg class="chart" role="img" aria-label="${title} by hours since first recorded position" viewBox="0 0 690 215"><g fill="#adbfce" font-size="14">${[lo,(lo+hi)/2,hi].map(v=>`<path d="M55 ${y(v)} H655" stroke="#314252"/><text x="4" y="${y(v)+4}">${v}</text>`).join("")}<text x="55" y="204">0 h</text><text x="510" y="204">${maxX} h since first record</text></g>${lines}</svg></section>`}
 function draw(){if($("storm").value===$("other").value){$("charts").textContent="Choose two different cyclones.";return}$("charts").innerHTML=chart("wind","Sustained wind (kt)")+chart("pressure","Central pressure (hPa)")}
 $("storm").onchange=$("other").onchange=draw;draw();
}
if(view==="transitions"){
 function draw(){let list=rows(),changes=[];list.slice(1).forEach((r,i)=>{let prev=list[i];if(prev.stage!==r.stage)changes.push([ist(prev.time),ist(r.time),esc(prev.stage)+" → "+esc(r.stage),String(r.wind-prev.wind)])});
 $("transitions").innerHTML=table(["From (IST)","To (IST)","IMD stages","Wind change (kt)"],changes)}
 function sim(){const wind=+$("sim").value,thresholds=[17,28,34,48,64,90,120],k=thresholds.filter(x=>wind>=x).length;const code=["D","DD","CS","SCS","VSCS","ESCS","SuCS"][k-1];$("simvalue").textContent=wind+" kt · "+(code?stages[code]:"Low pressure area")}
 $("sim").oninput=sim;$("storm").onchange=draw;draw();sim();
}
if(view==="dataset"){
 const filtered=()=>rows().filter(r=>(!$("stage").value||r.stage===$("stage").value)&&(!$("matched").checked||r.image));
 function draw(){const records=filtered();$("count").textContent=records.length+" matching observations";$("records").innerHTML=table(["Time (IST)","Stage","Wind (kt)","Pressure (hPa)","Position","Frame","Provenance"],records.map(r=>[ist(r.time),esc(r.stage)+(r.quality_note?" · "+esc(r.quality_note):""),esc(r.wind),esc(r.pressure),esc(r.lat)+"°N, "+esc(r.lon)+"°E",r.image?`<a target="_blank" href="/frame/${encodeURI(r.image)}">View image</a>`:"—",`<a href="${esc(r.source)}" target="_blank" rel="noopener">IMD</a>`]))}
 [$("storm"),$("stage"),$("matched")].forEach(el=>el.onchange=draw);draw();
 $("csv").onclick=()=>{const keys=["storm","time","stage","wind","pressure","lat","lon","image","source"];download("cyclone-observations.csv",[keys.join(","),...filtered().map(r=>keys.map(k=>'"'+String(r[k]??"").replaceAll('"','""')+'"').join(","))].join("\r\n"),"text/csv")};
}

