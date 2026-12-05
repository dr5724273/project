const lifetime = 7 * 24 * 60 * 60 * 1000;

async function digest(value) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, "0")).join("");
}

function reply(data, status = 200) {
  return Response.json(data, {status, headers: {"Cache-Control": "no-store", "Vary": "Authorization", "X-Content-Type-Options":"nosniff"}});
}

function describe(row) {
  return {
    run_id: row.run_id, phase: row.phase, started_ms: row.started_ms, fault_ms: row.fault_ms,
    detected_ms: row.detected_ms, restored_ms: row.restored_ms, expires_ms: row.expires_ms,
    snapshot_sha256: row.checksum, snapshot_revision: 1,
    active_revision: row.active_data ? JSON.parse(row.active_data).revision : null,
    downtime_ms: row.restored_ms === null ? null : row.restored_ms - row.fault_ms,
    lost_revisions: row.phase === "restored" ? 1 : null
  };
}

export async function hostedLab(request, env) {
  const path = new URL(request.url).pathname;
  if (path === "/api/lab/status" && request.method === "GET") {
    return reply({service:"cloudrescue-hosted-lab", configured:Boolean(env?.DB)}, env?.DB ? 200 : 503);
  }
  const routes = {"/api/lab/session":"GET", "/api/lab/start":"POST", "/api/lab/fault":"POST", "/api/lab/health":"GET", "/api/lab/restore":"POST"};
  if (!Object.hasOwn(routes,path)) return reply({error:"Unknown lab route"},404);
  if (routes[path] !== request.method) return reply({error:"Unsupported method"},405);
  const token = /^Bearer ([a-f0-9]{64})$/.exec(request.headers.get("Authorization") || "");
  if (!token) return reply({error:"A private lab session is required"},401);
  if (!env?.DB) return reply({error:"Hosted storage unavailable"},503);
  if (request.method==="POST" && request.headers.has("Origin") && request.headers.get("Origin")!==new URL(request.url).origin) {
    return reply({error:"Origin mismatch"},403);
  }
  const owner = await digest(token[1]), now = Date.now();
  const db = env.DB.withSession ? env.DB.withSession("first-primary") : env.DB;
  const find = () => db.prepare("SELECT * FROM hosted_workloads WHERE owner_key=? AND expires_ms>?").bind(owner,Date.now()).first();
  const current = await find();
  if (path === "/api/lab/session") return reply({run:current ? describe(current) : null});
  if (path === "/api/lab/start") {
    if (current && current.phase !== "restored") return reply({run:describe(current)});
    const id = request.headers.get("X-Run-ID") || "";
    if (!/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id)) return reply({error:"A valid run ID is required"},400);
    if (current?.run_id === id) return reply({run:describe(current)});
    if (current && now-current.started_ms < 5000) return reply({error:"Wait five seconds before starting the next drill"},429);
    const snapshot=JSON.stringify({workload:id,revision:1}), active=JSON.stringify({workload:id,revision:2});
    const insert=db.prepare(`INSERT INTO hosted_workloads(owner_key,run_id,phase,snapshot,checksum,active_data,started_ms,expires_ms)
      VALUES(?,?,'ready',?,?,?,?,?)
      ON CONFLICT(owner_key) DO UPDATE SET run_id=excluded.run_id,phase='ready',snapshot=excluded.snapshot,
      checksum=excluded.checksum,active_data=excluded.active_data,started_ms=excluded.started_ms,expires_ms=excluded.expires_ms,
      fault_ms=NULL,detected_ms=NULL,restored_ms=NULL WHERE hosted_workloads.expires_ms<=? OR
      (hosted_workloads.phase='restored' AND hosted_workloads.started_ms<=? AND hosted_workloads.run_id<>excluded.run_id)`)
      .bind(owner,id,snapshot,await digest(snapshot),active,now,now+lifetime,now,now-5000);
    await db.batch([db.prepare("DELETE FROM hosted_workloads WHERE owner_key IN (SELECT owner_key FROM hosted_workloads WHERE expires_ms<=? LIMIT 32)").bind(now),insert]);
    return reply({run:describe(await find())},201);
  }
  if (!current) return reply({error:"Start a workload first"},404);
  if (request.headers.get("X-Run-ID") !== current.run_id) return reply({error:"Session has changed. Reload the current workload."},409);
  if (path === "/api/lab/health") {
    if (current.phase === "interrupted") {
      await db.prepare("UPDATE hosted_workloads SET detected_ms=COALESCE(detected_ms,?) WHERE owner_key=? AND run_id=? AND phase='interrupted'").bind(now,owner,current.run_id).run();
      return reply({service:"isolated-workload",status:"unavailable",run_id:current.run_id},503);
    }
    return reply({service:"isolated-workload",status:"ok",data:JSON.parse(current.active_data)});
  }
  if (path === "/api/lab/fault") {
    if (current.phase==="restored") return reply({error:"This incident is already closed"},409);
    await db.prepare("UPDATE hosted_workloads SET phase='interrupted',active_data=NULL,fault_ms=? WHERE owner_key=? AND run_id=? AND phase='ready'").bind(now,owner,current.run_id).run();
  } else if (current.phase!=="restored") {
    if (current.phase!=="interrupted" || current.detected_ms===null) return reply({error:"Confirm the failed workload health check first"},409);
    if (await digest(current.snapshot)!==current.checksum) return reply({error:"Snapshot failed checksum verification"},422);
    await db.prepare("UPDATE hosted_workloads SET phase='restored',active_data=snapshot,restored_ms=? WHERE owner_key=? AND run_id=? AND phase='interrupted'").bind(Date.now(),owner,current.run_id).run();
  }
  const final=await find();
  if(!final || final.run_id!==current.run_id) return reply({error:"Session changed during this operation"},409);
  return reply({run:describe(final)});
}
