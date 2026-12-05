import {browserDrill} from "./drill.js";
const $=id=>document.getElementById(id), samples=[],runs=[];
const el=(tag,value)=>{const e=document.createElement(tag);e.textContent=value;return e;};
const ms=n=>Number.isFinite(n)?n.toLocaleString(undefined,{maximumFractionDigits:2})+" ms":"—";
let pending=false,timer;
function chart(){
  const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");
  svg.setAttribute("viewBox","0 0 600 150");svg.setAttribute("preserveAspectRatio","none");
  const ceiling=Math.max(1,...samples.filter(s=>s.ok).map(s=>s.ms))*1.1;let d="";
  for(const [i,s] of samples.entries()){
    if(!s.ok)continue;
    const x=6+588*i/Math.max(1,samples.length-1),y=144-133*s.ms/ceiling;
    d+=(!i||!samples[i-1].ok?"M":"L")+x+" "+y+" ";
    const point=document.createElementNS(ns,"circle");for(const [k,v] of Object.entries({cx:x,cy:y,r:3,fill:"var(--cyan)"}))point.setAttribute(k,v);
    const title=document.createElementNS(ns,"title");title.textContent=ms(s.ms);point.append(title);svg.append(point);
  }
  const path=document.createElementNS(ns,"path");for(const [k,v] of Object.entries({d,fill:"none",stroke:"var(--cyan)","stroke-width":2}))path.setAttribute(k,v);
  svg.prepend(path);$("chart").replaceChildren(svg);$("chart").setAttribute("aria-label","Latency range zero to "+ms(ceiling));
}
async function check(){
  if(pending)return;pending=true;$("probe").disabled=true;let ok=false;
  const t=performance.now();
  try{const r=await fetch("./heartbeat.json?t="+Date.now(),{cache:"no-store",signal:AbortSignal.timeout(6000)});ok=r.ok&&(await r.json()).service==="cloudrescue";}catch{}
  const latency=performance.now()-t;samples.push({ok,ms:latency});if(samples.length>60)samples.shift();
  $("health").textContent=ok?"Healthy":"Failed";$("latency").textContent=ok?ms(latency):"—";$("success").textContent=samples.filter(s=>s.ok).length+" / "+samples.length;$("last").textContent=new Date().toLocaleTimeString();
  chart();pending=false;$("probe").disabled=false;
}
async function provider(){try{const r=await fetch("https://www.githubstatus.com/api/v2/status.json",{signal:AbortSignal.timeout(6000)});if(!r.ok)throw Error();const b=await r.json();$("provider").textContent=b.status.description+" · Updated "+new Date(b.page.updated_at).toLocaleString();}catch{$("provider").textContent="Provider feed unavailable. Use GitHub’s status page for current information.";}}
function view(run){
  const trace=$("trace"),list=el("ol","");trace.hidden=false;
  for(const e of run.events||[])list.append(el("li",ms(e.ms)+" · "+e.message));
  trace.replaceChildren(el("b",run.kind+" · "+run.mode),list,el("p","Detection "+ms(run.detection_ms)+" · Recovery "+ms(run.recovery_ms)+" · Lost revisions "+(run.lost_revisions??"—")+" · Recovery point gap "+ms(run.rpo_ms)));
}
function render(){
  $("rows").replaceChildren();$("trace").hidden=true;$("verified").textContent=runs.filter(x=>x.status==="recovered").length+" / "+runs.length;
  const visible=runs.filter(x=>!$("filter").value||x.mode===$("filter").value);
  if(!visible.length){const tr=el("tr",""),td=el("td","No recorded drills in this view.");td.colSpan=5;tr.append(td);$("rows").append(tr);}
  for(const run of visible){const tr=el("tr","");for(const v of [run.kind,run.mode,run.status,ms(run.downtime_ms)])tr.append(el("td",v));if(run.status==="recovered")tr.children[2].className="ok";const td=el("td",""),btn=el("button","View trace");btn.onclick=()=>view(run);td.append(btn);tr.append(td);$("rows").append(tr);}
}
async function history(){try{const r=await fetch("evidence.json",{cache:"no-cache"});if(!r.ok)throw Error();const data=await r.json();runs.push(...data.runs.map(x=>({...x,mode:"Python lab"})));}catch{$("notice").textContent="Saved Python drill evidence is unavailable.";}render();}
$("drill").onclick=async()=>{const b=$("drill");b.disabled=true;$("notice").textContent="Running the isolated worker drill…";try{const r=await browserDrill();runs.unshift(r);$("filter").value="";render();view(r);$("notice").textContent="Recovered and verified the backup.";}catch(e){const r={kind:"worker restore",mode:"Browser lab",status:"failed",events:[{ms:0,message:String(e.message)}]};runs.unshift(r);render();$("notice").textContent="Drill failed: "+e.message;}finally{b.disabled=false;}};
$("filter").onchange=render;$("probe").onclick=()=>{check();provider();};
function schedule(){clearInterval(timer);const seconds=Number($("period").value);if(seconds)timer=setInterval(()=>{if(!document.hidden)check();},seconds*1000);}
$("period").onchange=schedule;try{document.body.classList.toggle("light",localStorage.getItem("cr-theme")==="light");}catch{}
$("theme").onclick=()=>{const l=document.body.classList.toggle("light");try{localStorage.setItem("cr-theme",l?"light":"dark");}catch{}};
function nav(){for(const a of document.querySelectorAll("nav a"))a.classList.toggle("active",a.hash===(location.hash||"#overview"));}
addEventListener("hashchange",nav);nav();schedule();check();provider();history();

async function pipeline(){
  try{
    let runs;
    try{
      const r=await fetch("./api/monitor",{signal:AbortSignal.timeout(6500)});
      if(r.ok && r.headers.get("content-type")?.includes("application/json")){
        const report=await r.json();runs=report.workflow_runs;
        if(report.github_status)$("provider").textContent=report.github_status+" · Checked "+new Date(report.observed_at).toLocaleTimeString();
      }
    }catch{}
    if(!Array.isArray(runs)){
      const r=await fetch("https://api.github.com/repos/dr5724273/project/actions/runs?branch=cloudrescue&per_page=5",{signal:AbortSignal.timeout(6000)});
      if(!r.ok)throw Error();
      runs=(await r.json()).workflow_runs.map(r=>({...r,url:r.html_url}));
    }
    const target=$("ci-runs");target.replaceChildren();
    for(const r of runs){const row=el("div",""),link=el("a",r.name);
      if(typeof r.url==="string"&&r.url.startsWith("https://github.com/dr5724273/project/actions/runs/"))link.href=r.url;
      row.append(link,document.createTextNode(" · "+(r.conclusion||r.status)));target.append(row);}
    $("ci-status").textContent="Latest "+runs.length+" runs on the cloudrescue branch.";
  }catch{$("ci-status").textContent="Workflow data unavailable. Open the repository to check CI.";}
}
pipeline();
