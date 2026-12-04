// This module runs only in the visitor's disposable browser laboratory.
const program = "let state; self.onmessage=e=>{if(e.data.put)state=e.data.put;self.postMessage(state??null)}";
function request(worker,message,timeout=1500){
  return new Promise((resolve,reject)=>{
    const done=value=>{clearTimeout(timer);worker.removeEventListener("message",receive);resolve(value);};
    const receive=e=>done(e.data);
    const timer=setTimeout(()=>{worker.removeEventListener("message",receive);reject(Error("Heartbeat timed out"));},timeout);
    worker.addEventListener("message",receive);worker.postMessage(message);
  });
}
const hash=async data=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(data))),b=>b.toString(16).padStart(2,"0")).join("");
export async function browserDrill(){
  const src=URL.createObjectURL(new Blob([program],{type:"text/javascript"}));
  let worker;const events=[],begin=performance.now(),started=new Date().toISOString();
  const mark=message=>events.push({ms:+(performance.now()-begin).toFixed(2),message});
  try{
    worker=new Worker(src);
    const first=await request(worker,{put:{revision:1}});
    const snapshot=JSON.stringify(first),digest=await hash(snapshot),backup=performance.now();
    mark("Saved revision 1 and calculated SHA-256");
    if((await request(worker,{put:{revision:2}})).revision!==2)throw Error("Baseline check failed");
    const latest=performance.now(),fault=performance.now();
    worker.terminate();mark("Terminated the owned Web Worker");
    try{await request(worker,{},120);throw Error("Unexpected heartbeat");}catch(e){if(e.message!=="Heartbeat timed out")throw e;}
    const detected=performance.now();mark("Detected the missed heartbeat");
    worker=new Worker(src);
    if(await hash(snapshot)!==digest)throw Error("Backup verification failed");
    const recovered=await request(worker,{put:JSON.parse(snapshot)});
    if(recovered.revision!==1)throw Error("Recovered data mismatch");
    const finish=performance.now();mark("Verified revision 1 from replacement worker");
    return {kind:"worker restore",mode:"Browser lab",status:"recovered",started,events,
      downtime_ms:finish-fault,detection_ms:detected-fault,recovery_ms:finish-detected,
      rpo_ms:latest-backup,lost_revisions:1,snapshot_sha256:digest};
  }finally{worker?.terminate();URL.revokeObjectURL(src);}
}