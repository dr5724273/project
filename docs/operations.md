# Operator API and runbooks

## Five-minute walkthrough

Open the public release, run a health check, inspect the latency trace and start a restore drill. Compare the browser trace with the Python evidence. Check the GitHub Actions panel to find the code revision that ran the tests. For private operations open `http://127.0.0.1:8000/operator/`. Set an operator token in memory, select a view and choose **Load data**. Resource metrics need their actual dimension value, such as an EC2 instance ID; service-level ECS metrics additionally accept the service name.

## API

Private endpoints use `Authorization: Bearer <token>`. The OpenAPI schema is served at `/openapi.json`; `/docs` provides interactive requests. Missing authorization returns 401, insufficient role returns 403, concurrent conflicting requests can return 409 or 429, and unavailable AWS integration returns 503.

| Method and path | Purpose |
|---|---|
| GET /health | Public operator service liveness |
| GET /aws/inventory, /aws/ecs, /aws/load_balancer | Tagged EC2 inventory, configured ECS service and ALB target state |
| GET /aws/metrics/{metric}?resource=…&hours=6 | Five-minute historical measurements, optional ECS service parameter |
| GET /aws/alarms, /aws/logs, /aws/incidents, /aws/notifications | Alarms, recent application logs and sampled incident/notification records |
| GET /aws/security, /aws/cost, /aws/budgets, /aws/recommendations | Configured rules, billing, budget utilization, and utilization review |
| POST /drills, GET /incidents | Dry-run or execute a disposable local drill and read the 100 most recent records |
| GET /backup/history | Up to 100 jobs and recovery points from the configured demo vault |
| POST /backup/requests | Plan or start an AWS Backup job for a tagged, encrypted volume |
| POST /backup/restores | Plan or start restoration of a completed, tagged recovery point into a separate encrypted EBS volume |
| POST /users, GET /users, DELETE /users/{name} | Admin issues, lists and revokes named operator tokens |
| GET /audit, GET /settings | Recent operator audit and redacted runtime configuration |

Example body for a local drill is `{"kind":"process","request_id":"demo-run-001","dry_run":false}`. A repeat with the same inputs returns the original reservation/outcome. Reusing the key with different inputs fails. Ten seconds of cooldown applies per real scenario. A dry run makes no workload changes. The process monitor has a bounded retry loop and escalates a failed verification. A host crash can interrupt a running drill. Inspect its last reservation and re-run with a new ID only after the owned process is gone.

To issue a named role, send `{"name":"lab-viewer","role":"VIEWER"}` to POST /users as admin. Copy the returned token once and keep it private. Revocation targets only the named operator. Rotate bootstrap credentials in the deployment environment.

## Incident response

1. Identify the source and timestamp. Distinguish browser reachability from CloudWatch service health and application-level failures.
2. For ECS inspect desired, pending, running counts, deployment events, task exit reason and target health. Confirm a replacement task is healthy and can serve the application. During repeated crash loops inspect the deployment circuit breaker before increasing capacity.
3. For EC2 distinguish system reachability failure from an application or guest OS fault. A supported system alarm asks EC2 to recover the host. Guest-level failures require inspection. Check ECS/EC2 and application health again before declaring recovery.
4. Match duplicate notifications with the event ID. Inspect the incident ledger, log stream and SNS subscription. If recovery fails, escalate with timeline, affected workload, recent deployment, observed errors and rollback options.
5. Use a previously healthy task definition to roll back an application release. The ECS deployment circuit breaker can roll back to a prior completed deployment. Infrastructure changes require a separate reviewed Terraform plan. Reverting IaC does not by itself restore deleted data.

## Backup and restore

The local drill persists a snapshot before a second write. It validates SHA-256 before atomic replacement, reads the resulting state through HTTP and records any lost revisions. The database keeps request identity and outcomes.

For AWS, choose an encrypted `CloudRescueDemo=true` volume. As an engineer send its volume ID, request ID and `dry_run:true` to POST /backup/requests. After cost approval submit with `dry_run:false`. Check the vault until the job completes. For restore, submit a completed tagged EBS recovery point ARN, destination AZ and new request ID to POST /backup/restores as admin. Inspect the dry plan. A live request requires both `dry_run:false` and `confirm_new_volume:true`. Check the resulting AWS restore job and the new volume before attaching it to a separate validation host in the same AZ. Verify the application data or checksum. Keep the original volume intact. Record the last committed application write, restore point timestamp, start and end of verification. The request returning a job ID alone is not a successful restore.

## Controlled experiments

`python scripts/evidence.py` runs three experiments. `python scripts/scale_drill.py` compares one and two local workers on a fixed, CPU-intensive queue, checks output equivalence and records observations in `docs/cpu-scale.json`. This records local scaling behavior. It does not claim an AWS scaling test.

`python scripts/aws_drill.py ecs --account ACCOUNT --cluster CLUSTER --target SERVICE` validates identity, tags and capacity without interruption. Explicit `--execute` stops a single task in a tagged, redundant demonstration service and verifies that a different task replaces it. The EC2 form uses `ec2 --account ACCOUNT --target INSTANCE_ID`. It stops, restarts and waits for the owned EBS-backed demo instance. If interrupted mid-exercise, check the EC2 instance state and restart the demo manually if necessary. The EC2 exercise measures a controlled restart. AWS host-failure recovery requires evidence from a genuine supported system-status event.

## Testing and troubleshooting

- Run `python -m pip install -r requirements.txt httpx playwright`, then `python -m unittest discover -s tests -v` for recovery, integrity, authorization, idempotency and SDK request contracts. The ordinary probe path uses real sockets and child processes.
- Run `python scripts/evidence.py`, `python -m playwright install chromium` and `python scripts/browser_test.py` for a browser-level health check, restore drill, table filter, trace, theme switch, responsive width and screenshot.
- Run `node scripts/build-edge.mjs && node --test tests/edge.test.mjs` for HTTP method restrictions, asset routing, timestamped health and degraded external-service data.
- Infrastructure CI validates the AWS provider schema and scans the Docker image and Python dependencies. A successful scan describes the vulnerabilities detectable under the configured policy and database at run time.
- For zero CloudWatch points check region, period, dimension, agent configuration and IAM. For cost access errors verify payer/linked-account access and Cost Explorer activation. Missing figures remain unavailable.
- For an empty incident table, check the region, monitored resource names, EventBridge targets, Lambda log group and SNS subscription confirmation. For restore access failures verify the vault, KMS permissions, service role and restricted PassRole.
- A 401 on the private UI generally means a missing or revoked token. A 403 means the operation needs a higher role. A browser CORS failure on a public upstream can be checked against the provider's own status page.
- On Windows verify Docker Desktop is running Linux containers. A port conflict can be fixed by changing only the host port in Compose. Bind the private API to loopback.


## Reconciliation policy

The production profile samples the tagged ECS service every five minutes. It records the first degraded observation and the observation at which the desired count is healthy. This time includes the sampling interval. A revision guard prevents two observations from reserving the same action. The default is observation-only. Setting TF_VAR_repair_enabled=true in a reviewed AWS plan authorizes the role to restore the service floor to two tasks when it was lowered. The controller reserves at most two attempts in an incident and waits ten minutes between requests. After thirty minutes of degradation it escalates through SNS. Keep it disabled during planned maintenance. Startup and recovery notifications are at least once; compare incident IDs when correlating events.

For managed bootstrap secrets set CLOUDRESCUE_SECRET_ARN to an existing AWS Secrets Manager secret with a JSON object keyed by VIEWER, ENGINEER and ADMIN. Grant GetSecretValue only for that secret and KMS decrypt if needed. The API caches the response for at most 60 seconds. The free deployment uses local bootstrap tokens and creates no Secrets Manager secret.

## Hosted recovery drill

The public console now includes a server-backed workload at the top of the monitoring workflow. Start creates a private workload with revision 1 in a SHA-256-checked backup and revision 2 in active storage. Interrupt removes the active copy; a request to the workload health route then returns HTTP 503. Restore verifies the snapshot, writes it back, and checks for HTTP 200 with revision 1. The elapsed outage includes the visitor's decision time. The fault affects only the visitor's sandbox record.

The browser creates a 256-bit session secret and retains it in local storage. The database holds its digest, a random run ID, two small workload records and timestamps. Refresh uses the secret to reopen the latest incident. Another browser receives a different session. Clearing site data loses access to the earlier record. A new run replaces the previous completed run. Records expire after seven days and expired rows are removed in bounded batches when new workloads start.

The hosted Worker needs a D1 binding named DB. Apply the migration in drizzle/ before publishing; the hosting manifest uses the logical binding name DB. The static source mirror links visitors to the hosted console for this feature. Run node scripts/build-edge.mjs and node --test tests/*.test.mjs on Node 24. With Playwright and Chromium installed, python scripts/live_smoke.py tests the published URL end to end, including a reload during recovery and a reload after completion.
