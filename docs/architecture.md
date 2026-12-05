# Architecture and security

## Free portfolio

```mermaid
flowchart TD
  Browser[Visitor browser] --> Edge[Public console]
  Edge --> GH[GitHub Actions API]
  Edge --> Status[GitHub status API]
  Browser --> Worker[Disposable worker and snapshot]
  CI[GitHub Linux runner] --> Lab[Python supervisor]
  Lab --> Child[Loopback HTTP workload]
  Lab --> DB[SQLite incident ledger]
  CI --> Proof[JSON evidence and screenshot]
  Proof --> Edge
```

Only an allowlist of public files enters the edge build. The separate Git-backed CDN build can read GitHub directly. Public requests cannot select upstream destinations, launch cloud actions, or submit AWS credentials. The chart retains 60 samples in memory. A manual probe shows the round trip to this endpoint, including any CDN cache. Browser drill history ends when the tab closes.

## Optional AWS network

```mermaid
flowchart TD
  Ops[Allowed operator network] --> ALB[HTTPS ALB]
  ALB --> A[Private Fargate tasks in AZ A]
  ALB --> B[Private Fargate tasks in AZ B]
  A --> NAT[NAT egress in public subnet]
  B --> NAT
  NAT --> IGW[Internet gateway]
  Alarm[CloudWatch system alarm] --> EC2[Private demo EC2]
  EC2 --> Backup[AWS Backup for encrypted EBS]
```

The VPC uses 10.74.0.0/16. Public subnets occupy the first two /24s. App subnets use /24s 10 and 11. The ALB admits the configured IPv4 CIDR on 443. Tasks accept 8080 only from its security group. The EC2 demo has no inbound rule and requires IMDSv2. Private tasks obtain their container image through NAT. Single NAT trades AZ-independent egress for lower fixed cost. Per-AZ NAT places an egress gateway in each AZ. Two desired Fargate tasks, target tracking at 60% CPU and a maximum of four bound capacity. The ECS circuit breaker requests rollback on a failed service deployment.

CloudWatch alarms track EC2 CPU, system status checks, target health and load balancer 5xx errors. StatusCheckFailed_System uses AWS's supported EC2 recover action. ECS restores desired count when tasks exit. High CPU alerts and scale-out are separate from host replacement. EventBridge routes alarm transitions and matching stopped tasks to Lambda. Conditional DynamoDB writes reserve the event ID. SNS notification is at least once. A repeated message can be correlated by that ID. Account variables and monitored tags define the scope.

The private operator API uses boto3's normal credential chain. It reads CloudWatch metric samples and logs, EC2 inventory and volume state, ECS deployments, ALB target health, budgets, Cost Explorer and configured bucket policy status. Expensive cost views are loaded on demand. Empty datapoints remain empty. Memory metrics require CloudWatch Agent and matching dimensions. Security findings are point-in-time checks with a limited scope, including publicly exposed administration ports, bucket policies and unencrypted demo EBS volumes.

## Access and storage

| Actor | Access |
|---|---|
| Public visitor | Read public telemetry and interrupt a browser worker created for that visitor |
| Viewer | Private read-only operational views |
| Engineer | Viewer access plus local drills and backup requests |
| Admin | Engineer access plus named-token management, operator audit and explicitly approved new-volume restores |

Named tokens are random, displayed once, and stored as SHA-256 digests. Bootstrap role secrets come from deployment configuration. Keep the operator console on loopback or an authenticated, TLS-protected private gateway. Restrict AWS credentials separately from application roles. The API rate limit covers one process. Independent replicas need a shared limiter and identity provider before multi-tenant use. SQLite suits the single operator process. The cloud incident ledger lives in DynamoDB and can enable point-in-time recovery.

The S3 bucket blocks public access, requires TLS, uses server-side encryption, retains object versions and expires old noncurrent versions. Backups use a dedicated vault and target EBS volumes carrying the demonstration tag. Cross-region copy requires a compatible vault, permissions and keys. Named operator revocation takes effect on the next request. Audit entries contain the actor, method, path and result. Token values and request bodies do not enter the audit record.

For incident response compare the event ID, the source timestamp, the alarm transition and the resource state. Budget alerts notify an operator. They do not terminate resources or impose a spending cap.
