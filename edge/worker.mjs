/** Public read-only edge service. The build embeds only the public asset allowlist. */
export async function monitor(fetcher=fetch){
  const start=Date.now();
  async function read(url){
    const response=await fetcher(url,{headers:{"User-Agent":"CloudRescue-portfolio","Accept":"application/json"},signal:AbortSignal.timeout(4500)});
    if(!response.ok)throw Error("Upstream HTTP "+response.status);
    return response.json();
  }
  const [provider,ci]=await Promise.allSettled([
    read("https://www.githubstatus.com/api/v2/status.json"),
    read("https://api.github.com/repos/dr5724273/project/actions/runs?branch=cloudrescue&per_page=5")
  ]);
  return {observed_at:new Date().toISOString(),duration_ms:Date.now()-start,
    github_status:provider.status==="fulfilled"?provider.value.status?.description:null,
    workflow_runs:ci.status==="fulfilled"?ci.value.workflow_runs.map(r=>({name:r.name,status:r.status,
      conclusion:r.conclusion,created_at:r.created_at,url:r.html_url})):null,
    available:{provider:provider.status==="fulfilled",actions:ci.status==="fulfilled"}};
}

export default {
  async fetch(request,env){
    const path=new URL(request.url).pathname;
    if(path.startsWith("/api/lab/")) return hostedLab(request,env);
    const headers={"X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
        "Content-Security-Policy":"default-src 'self'; connect-src 'self' https://www.githubstatus.com https://api.github.com; worker-src 'self' blob:; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'",
        "Cache-Control":"no-store"};
    if(!["GET","HEAD"].includes(request.method))return new Response("Method not allowed",{status:405,headers:{...headers,Allow:"GET, HEAD"}});
    if(path==="/api/monitor"){
      const data=await monitor();
      return new Response(request.method==="HEAD"?null:JSON.stringify(data),{headers:{...headers,"Content-Type":"application/json","Cache-Control":"public, max-age=30"}});
    }
    if(path==="/heartbeat.json"){
      return new Response(request.method==="HEAD"?null:JSON.stringify({service:"cloudrescue",status:"ok",source:"edge handler",at:new Date().toISOString()}),{headers:{...headers,"Content-Type":"application/json"}});
    }
    const asset=ASSETS[path==="/"?"/index.html":path];
    if(!asset||typeof asset.body!=="string")return new Response("Unknown route",{status:404,headers});
    return new Response(request.method==="HEAD"?null:asset.body,{headers:{...headers,"Content-Type":asset.type}});
  }
};
