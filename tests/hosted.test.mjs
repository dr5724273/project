import test from "node:test";
import assert from "node:assert/strict";
import {DatabaseSync} from "node:sqlite";
import {readFileSync} from "node:fs";
import app from "../dist/server/index.js";

function sqliteBinding(){
  const db=new DatabaseSync(":memory:");
  db.exec(readFileSync("drizzle/0000_hosted_workloads.sql","utf8"));
  return {db,prepare(sql){
    const s=db.prepare(sql);return {bind(...args){return {first:()=>s.get(...args),run:()=>s.run(...args)};}};
  },async batch(stmts){db.exec("BEGIN");try{for(const s of stmts)await s.run();db.exec("COMMIT");}catch(e){db.exec("ROLLBACK");throw e;}}};
}
function client(db,token){
  return (path,method="GET",id,extra={})=>app.fetch(new Request("https://demo.test/api/lab/"+path,{method,headers:{Authorization:"Bearer "+token,...(id?{"X-Run-ID":id}:{}),...extra}}),{DB:db});
}
test("server outage, snapshot recovery and cross-request retention",async()=>{
  const db=sqliteBinding(),call=client(db,"a".repeat(64)),id=crypto.randomUUID();
  assert.equal((await (await call("session")).json()).run,null);
  const created=await (await call("start","POST",id)).json();assert.equal(created.run.active_revision,2);
  assert.equal((await call("restore","POST",id)).status,409);
  assert.equal((await call("fault","POST",id)).status,200);
  const down=await call("health","GET",id);assert.equal(down.status,503);
  assert.equal((await down.json()).status,"unavailable");
  assert.equal((await call("restore","POST",id)).status,200);
  const up=await (await call("health","GET",id)).json();assert.equal(up.data.revision,1);
  const fresh=client(db,"a".repeat(64));const incident=(await (await fresh("session")).json()).run;
  assert.equal(incident.phase,"restored");assert.equal(incident.lost_revisions,1);assert.equal(incident.snapshot_sha256.length,64);
  assert.equal((await call("restore","POST",id)).status,200);
  assert.equal((await call("start","POST",crypto.randomUUID())).status,429);
  assert.equal((await call("fault","POST",id)).status,409);
  db.db.close();
});
test("sessions are isolated and corrupt backups fail closed",async()=>{
  const db=sqliteBinding(),a=client(db,"a".repeat(64)),b=client(db,"b".repeat(64)),id=crypto.randomUUID();
  assert.equal((await a("start","POST",id,{Origin:"https://other.test"})).status,403);
  await a("start","POST",id);assert.equal((await b("health","GET",id)).status,404);
  assert.equal((await a("fault","POST",crypto.randomUUID())).status,409);
  await a("fault","POST",id);await a("health","GET",id);
  db.db.exec("UPDATE hosted_workloads SET snapshot='corrupt'");
  assert.equal((await a("restore","POST",id)).status,422);
  assert.equal((await a("health","GET",id)).status,503);
  db.db.exec("UPDATE hosted_workloads SET expires_ms=0");
  assert.equal((await (await a("session")).json()).run,null);db.db.close();
});
