# Deployment, cost estimate and cleanup

## Public portfolio

The public release and its tests operate without an AWS account, billing method or custom domain. Code and automation live on the dedicated `cloudrescue` branch of `dr5724273/project`. This branch is independently deployable. The Git-backed version uses the files under `public/`. The server-backed build uses `node scripts/build-edge.mjs` to produce an ES module at `dist/server/index.js`. GitHub Actions runs the actual local-process laboratory and browser tests on branch pushes. It fetches the published HTML and heartbeat to verify the release. Screenshots and JSON from each verified run are attached as CI artifacts.

## Estimate before provisioning

| Profile | What incurs charges | Estimate basis |
|---|---|---|
| Public portfolio | No AWS infrastructure | AWS spend from this release is $0 |
| Minimal | Lambda requests and duration, DynamoDB, S3 versions, backups, logs, alarms, notifications and billing API requests | Usage-dependent. Existing tagged volumes can generate backup charges even if this profile creates no EC2 instance |
| Production | Minimal plus ALB, NAT, IPv4 addresses, EC2, at least two running Fargate tasks, EBS and data processing | Illustrative monthly subtotal below, plus variable items |

For **us-east-1**, 730 hours, Linux/x86, one NAT, two tasks at 0.25 vCPU and 0.5 GB each, and three public IPv4 addresses, an illustrative fixed subtotal is **about $78/month before the EC2 instance, EBS, LCU-hours, data transfer, logs, snapshots, tax or credits**. Fargate is about $18.02, the ALB hourly portion $16.43, the NAT hourly portion $32.85 and three IPv4 addresses $10.95. Per-AZ NAT adds another gateway and address. One hour of this selected subset is roughly $0.11. Minimum increments and other resources still apply. These assumptions are a planning example, not a quote or a ceiling. Verify the exact region, account plan, chosen term and credits before authorizing anything. New-account credits are temporary and eligibility varies. Cross-region copies add storage and data transfer.

[Official AWS cost example](https://docs.aws.amazon.com/solutions/latest/prebid-server-deployment-on-aws/cost1.html) · [VPC and IPv4](https://aws.amazon.com/vpc/pricing/) · [EBS](https://aws.amazon.com/ebs/pricing/) · [Free Tier terms](https://aws.amazon.com/free/) · [AWS Pricing Calculator](https://calculator.aws/)

## Optional account setup

1. Use a dedicated AWS sandbox account. Choose a region with the services, compatible T3 instance recovery and at least two available zones. Use an existing private versioned S3 state bucket, restrict bucket access and enable state locking. Bootstrap state storage separately. It may incur charges.
2. Supply a monitored email and a budget in USD. The minimal stack configures account-wide 80% and 100% actual-spend alerts. Confirm the SNS subscription before relying on email. Configure a budget independently before enabling the production profile.
3. Use Terraform 1.10 or newer. Initialize with `terraform -chdir=infra init -backend-config="bucket=YOUR_STATE_BUCKET" -backend-config="region=us-east-1" -backend-config="key=cloudrescue/terraform.tfstate" -backend-config="use_lockfile=true"`. For CI schema validation use `terraform -chdir=infra init -backend=false` and `terraform -chdir=infra validate`.
4. Supply `TF_VAR_profile=minimal`, `TF_VAR_region`, `TF_VAR_email` and `TF_VAR_budget_usd`. Run `terraform -chdir=infra plan -out=review.tfplan`. Review the exact creates, changes, destroys and localized cost estimate. Leave the profile off for the free release.
5. Only after approval, apply the reviewed plan with `terraform -chdir=infra apply review.tfplan`. Production also requires `TF_VAR_certificate_arn` for your own hostname and a restricted `TF_VAR_allowed_cidr`. Configure that hostname as an alias to the ALB, then test HTTPS using the hostname covered by the certificate. The ALB DNS name alone normally fails certificate hostname validation.
6. Set the operator API environment from `terraform -chdir=infra output -json`, including the vault, backup service role, incident table and cluster. Set `DEMO_SERVICE=cloudrescue-demo`, `DEMO_TARGET_GROUP` to the target group ARN, `AWS_DEFAULT_REGION`, and `CLOUDRESCUE_AWS=enabled`. Authenticate through AWS SSO or an IAM workload role. Use separate read and backup-capable sessions as appropriate. The local Docker configuration starts with AWS integration disabled.
7. Verify `/health`, an EC2 CPU time series, the incident-notification flow, an actual backup reaching COMPLETED and a restore to a new encrypted volume. Record account measurements before making claims about AWS recovery speed.

## GitHub OIDC and approvals

Create the GitHub OIDC identity provider for `token.actions.githubusercontent.com` with audience `sts.amazonaws.com`. Trust only your repository and environment using subjects `repo:dr5724273/project:environment:aws-plan` and `repo:dr5724273/project:environment:production`. Restrict both GitHub environments to trusted branch revisions and put required reviewers on production. Configure IAM deployment roles with the permissions needed for the reviewed Terraform resources, including restricted PassRole permissions. The planning role needs state-lock and plan-prefix writes as well as read permissions. Neither runtime nor build workflows store permanent AWS keys.

Set repository/environment variables `REGION`, `STATE_BUCKET`, `AWS_PLAN_ROLE`, `AWS_APPLY_ROLE`, and production network inputs. Put `BUDGET_EMAIL` in environment secrets. Saved plan and Lambda bundle travel through the private state bucket. Use a short lifecycle on the plans prefix. The manual AWS workflow must be present on the repository's default branch for GitHub to expose the dispatch button. For an isolated portfolio branch, run the local plan or move this project into a dedicated repository before enabling production CI. This release leaves the existing default branch alone.

## Cleanup

Run a destroy **plan** against the correct account, region, state key and original profile settings. Inspect all resource addresses. Stop backup scheduling first if you intend to remove the vault. An AWS Backup vault with retained recovery points and a versioned bucket with objects/markers can block destruction. Decide separately which recovery points and object versions to retain or expire. Backups, copied recovery points and manually restored volumes can outlive the stack.

After approval, apply the saved destroy plan. Verify that load balancers, NAT gateways, Elastic IPs, Fargate services and EC2 instances have disappeared. Check backup vaults and copied data in both regions, manually created volumes, log retention, and the state bucket. Review the next available billing export for residual charges. Local cleanup is `docker compose down`; removing the named volume erases operator history and tokens.


The controller’s AWS write permission is absent by default. A production plan with repair_enabled enabled adds a scoped ECS UpdateService permission for the tagged demo service. It can create additional task runtime cost. Keep that parameter false for observation-only exercises. Terraform's offline test uses a mocked provider to verify that the off profile plans no control or workload modules. Account-backed deployment remains an explicit operator action.
