const el = id => document.getElementById(id);
let token, run, busy = false;
const panel = el("hosted"), start=el("host-start"), fault=el("host-fault"), restore=el("host-restore");
const message=el("host-message");
function render() {
  start.disabled = busy || Boolean(run && run.phase!=="restored");
  fault.disabled = busy || run?.phase!=="ready";
  restore.disabled = busy || run?.phase!=="interrupted";
  const label=run ? ({ready:"Healthy · revision 2",interrupted:"Interrupted",restored:"Restored · revision 1"})[run.phase] : "No workload yet";
  el("host-phase").textContent=label;
  el("host-trace").replaceChildren();
  if(!run)return;
  const details=[
    ["Backup saved",run.started_ms,"Revision 1. Workload then advanced to revision 2."],
    ["Fault injected",run.fault_ms,"Active data removed from your isolated workload."],
    ["Failure detected",run.detected_ms,"The workload's health endpoint returned HTTP 503."],
    ["Restored",run.restored_ms,"Snapshot checksum verified. Observed downtime: "+run.downtime_ms+" ms, including time between clicks."]
  ];
  for(const [label,at,description] of details){
    if(at===null)continue;
    const li=document.createElement("li"),b=document.createElement("strong");b.textContent=label;
    li.append(b,document.createTextNode(" · "+new Date(at).toLocaleTimeString()+" · "+description));el("host-trace").append(li);
  }
}
async function api(path,method="GET",id=run?.run_id){
  const headers={Authorization:"Bearer "+token};if(id)headers["X-Run-ID"]=id;
  const response=await fetch("./api/lab/"+path,{method,headers,cache:"no-store",signal:AbortSignal.timeout(15000)});
  const data=await response.json();
  if(!response.ok && !(path==="health" && response.status===503 && data.status==="unavailable"))throw Error(data.error||"Hosted request failed");
  return data;
}
async function sync(){run=(await api("session")).run;render();}
async function act(work){
  if(busy)return;busy=true;render();
  try{await work();await sync();}
  catch(e){message.textContent=e.message;try{await sync();}catch{}}
  finally{busy=false;render();}
}
start.onclick=()=>act(async()=>{
  run=(await api("start","POST",crypto.randomUUID())).run;
  const h=await api("health");
  if(h.data?.revision!==2)throw Error("Live revision 2 could not be confirmed.");
  message.textContent="Workload is serving revision 2. Its backup contains revision 1.";
});
fault.onclick=()=>act(async()=>{
  run=(await api("fault","POST")).run;
  const h=await api("health");
  if(h.status!=="unavailable")throw Error("The workload did not report a failure.");
  message.textContent="Health check returned HTTP 503. Restore the backup to bring this workload online.";
});
restore.onclick=()=>act(async()=>{
  if(run.detected_ms===null)await api("health");
  run=(await api("restore","POST")).run;
  const h=await api("health");
  if(h.data?.revision!==1)throw Error("Restored revision could not be verified.");
  message.textContent="Recovery verified: HTTP 200, revision 1. The latest incident is saved for seven days.";
});
async function init(){
  try{
    const response=await fetch("./api/lab/status",{cache:"no-store",signal:AbortSignal.timeout(8000)});
    if(!response.ok||!response.headers.get("content-type")?.includes("application/json")||!(await response.json()).configured)throw Error();
    token=localStorage.getItem("cr-hosted-session");
    if(!/^[a-f0-9]{64}$/.test(token||"")){
      token=Array.from(crypto.getRandomValues(new Uint8Array(32)),b=>b.toString(16).padStart(2,"0")).join("");
      localStorage.setItem("cr-hosted-session",token);
    }
    await sync();
    el("host-controls").hidden=false;el("host-fallback").hidden=true;
    message.textContent=run?"Loaded your saved incident.":"Start a workload to capture its first backup.";
  }catch{el("host-controls").hidden=true;el("host-fallback").hidden=false;message.textContent="Hosted controls need the live service and browser storage.";}
}
init();
