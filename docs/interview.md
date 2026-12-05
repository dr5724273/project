# CloudRescue interview practice

| # | Interview question | Answer grounded in this project |
|---|---|---|
| 1 | What problem does CloudRescue solve? | It connects health signals to incident evidence and verifies that a recovery restored usable application state. |
| 2 | What can an interviewer try live? | Measure endpoint latency, interrupt a browser worker, restore a snapshot and inspect the sequence of events. |
| 3 | What does the public availability counter measure? | Successful requests among the latest 60 observations from this browser session. It cannot establish monthly uptime. |
| 4 | Why use a monotonic clock? | Wall time can change during an experiment. The elapsed-time clock gives consistent intervals for detection and recovery. |
| 5 | How do detection and recovery differ? | Detection ends at the failed health check. Recovery continues until the expected application revision is readable. |
| 6 | How do RTO and RPO differ? | RTO is the target restoration time. RPO is the tolerated amount of data loss expressed as time. Measurements are compared with those targets. |
| 7 | How did you prove data loss? | The drill commits revision 2 after backing up revision 1. A restore recovers revision 1 and reports the missing write. |
| 8 | How did you avoid hardcoded telemetry? | The browser times actual fetches and the Python lab starts actual HTTP children. Saved evidence links to its CI run. |
| 9 | Why validate the snapshot hash? | It catches corrupt bytes before replacing the destination. It is an integrity check, not an independent proof of authenticity. |
| 10 | Why use atomic replacement? | A reader sees either the old or restored file. It never observes a partially copied file. |
| 11 | What makes drill requests idempotent? | SQLite reserves the unique request ID inside a write transaction and verifies the original parameters on retries. |
| 12 | Why apply cooldowns? | They limit repeated recovery operations when a caller generates new IDs for the same ongoing problem. |
| 13 | What happens after a host crash mid-drill? | A reservation can remain running. The runbook requires inspection before retry and retains that evidence. |
| 14 | Why are ECS and EC2 healed differently? | ECS reconciles desired task count. EC2 automatic recovery addresses supported host-level system-status failures. |
| 15 | Why avoid restarting whenever CPU rises? | Healthy demand can raise CPU. Target tracking can add capacity while a separate alarm records the signal. |
| 16 | What role does EventBridge play? | It routes matching CloudWatch transitions and ECS stopped-task events into the incident Lambda. |
| 17 | Can a notification be delivered twice? | Yes. A failure after SNS accepts a message but before its confirmation is persisted can produce duplicates. The event ID identifies them. |
| 18 | Why store cloud incidents in DynamoDB? | Conditional writes reserve event IDs and TTL bounds retention without maintaining a database server. |
| 19 | What do two availability zones protect? | Tasks and load-balancer nodes can span failure domains. A single shared NAT still leaves a dependency for outbound traffic. |
| 20 | Why keep the EC2 instance private? | The demo requires AWS control-plane access and encrypted storage without exposing an inbound administration port. |
| 21 | How does least privilege affect restore? | The API requires an admin decision, checks the vault and recovery point, and uses a scoped backup service role to create a new volume. |
| 22 | How do backup requests differ from verified recovery? | Acceptance yields a job ID. Verification requires a completed job, restored data and an application-level check. |
| 23 | How does the application handle missing memory metrics? | It returns the CloudWatch points actually available. Guest memory requires a configured agent with matching dimensions. |
| 24 | What makes billing recommendations uncertain? | Cost data can lag and future savings depend on rates, traffic and operational constraints. Recommendations make no deletion. |
| 25 | How do you protect role tokens? | Named tokens have high entropy, are returned once, and persist as digests. The private UI keeps the entered token in memory. |
| 26 | Why use GitHub OIDC? | A trusted workflow obtains temporary role credentials tied to its repository and environment. Long-lived cloud keys are unnecessary. |
| 27 | How is a production plan approved? | A plan is reviewed first. The apply job uses a production GitHub environment configured with required reviewers. |
| 28 | Which rollback can ECS automate? | Its circuit breaker can roll an unsuccessful service deployment back to a previous completed deployment. Data and infrastructure have separate recovery paths. |
| 29 | What does a green CI run prove? | The tested code paths passed for that revision and runner. Live AWS permissions, email, restores and regional behavior need account-backed verification. |
| 30 | Which result would you put on a résumé? | Three reproducible Linux failure-and-recovery experiments plus a published live console. Quote the environment and avoid converting single-run latency into an SLA. |
