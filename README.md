# CloudRescue

A reliability engineering portfolio by Deepak Rajput. The public console measures its own endpoint, reads GitHub service health, shows real CI runs and lets visitors interrupt and restore an isolated worker. The Python laboratory and optional AWS control plane run independently of the visitor’s browser.

[Open the free public console](https://cloudrescue-deepak-ops.twintortoise2.chatgpt.site/#hosted) · [CI and smoke tests](https://github.com/dr5724273/project/actions?query=branch%3Acloudrescue) · [Recorded recovery results](public/evidence.json)

![CloudRescue monitoring console in Chromium](docs/dashboard.png)

## Try the demo in 60 seconds

1. In **Recover a hosted workload**, click **Start workload**, **Interrupt workload**, and **Restore backup**. The live server serves revision 2, goes down with HTTP 503, then restores revision 1 after checking the snapshot checksum. Refresh to reopen your latest incident. The browser holds the private session token and the service retains the incident for seven days.
2. Click **Run health check**. The response time includes the browser, network and hosting edge. The chart starts with the first observation.
3. Click **Run restore drill**. A Web Worker commits revision 1, takes a snapshot, accepts revision 2, and is deliberately terminated.
4. Open its trace. A missed heartbeat triggers a replacement worker. SHA-256 verification precedes restoring revision 1. The trace reports detection time, time to recovery, and the deliberately lost revision.
5. Filter **Python lab** to see three runs from a real Linux CI runner. Each started an isolated HTTP process and probed it before and after injecting a fault.

## What runs where

| Environment | What it runs | Cost scope |
|---|---|---|
| Public web | HTTPS endpoint checks, a 60-sample rolling window, provider status, CI results, interactive Web Worker drill and timestamped evidence | No AWS account or AWS resources |
| GitHub Actions | Backend and browser tests, Linux process interruption, HTTP 503 recovery, backup restore, infrastructure validation and security scans | Public repo with standard hosted runners |
| Local operator | FastAPI, SQLite incident ledger, per-role tokens, revocation, audit logging and private AWS views | Local machine. AWS API calls are opt-in |
| Optional AWS minimal | Lambda, EventBridge, SNS, DynamoDB, S3, AWS Backup and budget notifications | Usage-dependent, approval required |
| Optional AWS production | Minimal profile plus EC2, two-AZ networking, ALB, Fargate, autoscaling and system recovery alarms | Hourly and usage charges, approval required |

The deployed public console has **no AWS account connected**. EC2 recovery, real EBS restore, email delivery, account billing, and production scaling require an authorized AWS deployment. Application metrics, memory and cost figures can be missing when collection or account permissions are absent.

## Recorded measurements

| Fault on an isolated Linux runner | Detection | Interruption to verified recovery | Revisions lost |
|---|---:|---:|---:|
| Terminate the HTTP process | 3.337 ms | 65.770 ms | 0 |
| Corrupt application state and observe HTTP 503 | 0.735 ms | 1.606 ms | 1 |
| Remove state and restore a verified snapshot | 0.582 ms | 1.081 ms | 1 |

These are single-run laboratory observations. The clock begins immediately before fault injection and stops after the expected restored data is readable. A business RTO or RPO is a target agreed before a test. This project measures actual recovery and data loss for comparison with those targets. [Original CI run](https://github.com/dr5724273/project/actions/runs/47374574942)

## Start on Windows

Run these commands in PowerShell with Git and Docker Desktop running Linux containers.

```powershell
git clone --single-branch --branch cloudrescue https://github.com/dr5724273/project.git CloudRescue
cd CloudRescue
$env:CLOUDRESCUE_ADMIN_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(40))"
docker compose up --build -d
Start-Process http://localhost:8080
Start-Process http://localhost:8000/operator/
```

The API reads the token from the environment. Paste it only into the private localhost operator page. Named roles can be issued from the admin API. Stop both containers with `docker compose down`. The named SQLite volume retains history.

With Python 3.12 or 3.13, `python scripts/evidence.py` runs the three workload drills without Docker or third-party packages. `python -m http.server 8080 --bind 127.0.0.1 --directory public` serves the public console. For the private API, install `requirements.txt` in a virtual environment and run `python -m uvicorn service.api:app --host 127.0.0.1 --port 8000`.

## Implementation guide

- [Architecture, network and security](docs/architecture.md)
- [AWS deployment, estimated costs and cleanup](docs/deployment.md)
- [Operator API, testing and recovery runbooks](docs/operations.md)
- [30 technical interview questions and answers](docs/interview.md)
- [CPU load and scale experiment](docs/cpu-scale.json)

**Résumé wording** — Built CloudRescue, a Python/FastAPI reliability platform with Terraform-defined AWS infrastructure, automated health checks, checksum-verified backup restoration, and GitHub Actions tests. Demonstrated three failure-and-recovery scenarios and published a live monitoring console.
