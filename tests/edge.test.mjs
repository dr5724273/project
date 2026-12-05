import test from "node:test";
import assert from "node:assert/strict";
import worker,{monitor} from "../dist/server/index.js";
const query=(path,method="GET")=>worker.fetch(new Request("https://console.test"+path,{method}));
test("dynamic health timestamp and asset allowlist",async()=>{
  const h=await (await query("/heartbeat.json")).json();assert.equal(h.source,"edge handler");assert.ok(Date.parse(h.at));
  assert.equal((await query("/")).status,200);assert.equal((await query("/private")).status,404);
  assert.equal((await query("/","POST")).status,405);assert.equal(await (await query("/","HEAD")).text(),"");
});
test("provider failure leaves workflow result available",async()=>{
  const m=await monitor(async url=>url.includes("githubstatus")?new Response("",{status:503}):Response.json({workflow_runs:[]}));
  assert.equal(m.github_status,null);assert.deepEqual(m.workflow_runs,[]);assert.equal(m.available.actions,true);
});
