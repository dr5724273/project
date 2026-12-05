CREATE TABLE hosted_workloads (
  owner_key TEXT PRIMARY KEY NOT NULL,
  run_id TEXT NOT NULL,
  phase TEXT NOT NULL CHECK (phase IN ('ready','interrupted','restored')),
  snapshot TEXT NOT NULL,
  checksum TEXT NOT NULL,
  active_data TEXT,
  started_ms INTEGER NOT NULL,
  fault_ms INTEGER,
  detected_ms INTEGER,
  restored_ms INTEGER,
  expires_ms INTEGER NOT NULL
);
--> statement-breakpoint
CREATE INDEX hosted_workloads_expiry ON hosted_workloads(expires_ms);
