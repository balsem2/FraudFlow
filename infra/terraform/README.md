# FraudFlow AWS Terraform

## Groq tool agent deployment

Deployment checkpoint (2026-11-30): Terraform applied the secret container,
scoped IAM permission and Groq Lambda update (2 created, 1 updated, no deletions),
then enabled the investigation SQS mapping (1 created, no deletions). After
replacement of an invalid key, a direct Lambda smoke test succeeded. A SECOND
transaction sent only to the input SQS queue completed the automatic path:
SQS -> detection Lambda -> SageMaker -> DynamoDB -> alert SQS -> investigation
Lambda -> Groq -> DynamoDB. It scored 0.8364992737770081 against threshold
0.34040260314941406, with `status=completed`, `backend=groq`,
`stop_reason=final_answer` and all five tools consulted. This validates one
automatic alert scenario, not load, quota resilience or all possible conclusions.
The local ignored tfvars now preserve `enable_investigation = true`.
The ECS dashboard is deployed on Fargate and currently restricted to its
configured client IPv4 `/32`. Invite-only Cognito login and CloudFront HTTPS are
implemented in Terraform but are not enabled in AWS yet.
The running task and SageMaker endpoint incur ongoing charges.

The investigation Lambda now supports `investigation_llm_mode = "groq"` as
well as `bedrock` and `bedrock_agent`. Groq runs remotely via HTTPS; the bounded
tool loop runs inside Lambda and reads customer history from DynamoDB. No LLM
weights or Groq SDK are packaged. Local tests and live AWS checks are separate.

Terraform creates a Secrets Manager container and grants only this Lambda
`GetSecretValue` on that ARN. It does not manage the secret value. Secrets Manager
and AWS runtime usage may incur charges independently of Groq's account quota.
When `investigation_llm_mode = "groq"`, the ECS execution role also receives
`GetSecretValue` on the same secret so the dashboard can use Groq for alert chat.
ECS injects the key at task startup; the key is not stored in Terraform state.

Deployment sequence (preserve other existing settings):

1. Authenticate the AWS profile and select it with `$env:AWS_PROFILE = "fraudflow"`.
2. Keep the existing SageMaker endpoint and SQS detection enabled. Set
   `investigation_llm_mode = "groq"`, `groq_model = "qwen/qwen3.8-27b"`,
   `enable_bedrock_investigation = false`, and `enable_investigation = false`.
3. Run `terraform plan -out=.terraform/groq.tfplan` in this directory. Inspect
   the plan for unrelated replacements/deletions before applying that saved plan.
4. From the repository root, populate the container using masked input:

   ```powershell
   .\.venv\Scripts\python.exe scripts/set_groq_secret.py --profile fraudflow --secret-id fraudflow/groq-api-key
   ```

   Paste the key only at the hidden prompt. Never put it in tfvars, a command
   argument, Lambda environment variables, source files or Terraform state.
   The upload helper checks authentication against Groq before replacing the
   secret. A successful authentication check does not guarantee model/tool access.
5. Test ONE existing pending alert before activating consumption:

   ```powershell
   .\.venv\Scripts\python.exe scripts/check_aws_investigation.py --profile fraudflow --transaction-id '<pending-alert-id>'
   ```

   This performs a real Lambda invocation, a Groq request, and writes the
   investigation to that existing alert in DynamoDB. It verifies score, threshold,
   and decision are unchanged. Already completed alerts are skipped deliberately.
6. After success, set `enable_investigation = true`, plan and apply. This enables
   processing of pending alert messages, including any backlog. Monitor Lambda
   logs and the investigation DLQ. Roll back consumption by setting it false
   (keep the legacy flag false too); this does not delete transactions or secrets.

The legacy `enable_bedrock_investigation` flag still enables the same mapping
for compatibility. The backend is selected exclusively by `investigation_llm_mode`.
The current AWS detection contract stores transaction history, not the linked
local synthetic device/IP context or global model importances. Those tools return
missing indicators/empty factors in AWS; the agent must not invent them. Do not
expect the local scenario 66's unknown-device conclusion without transporting
that context separately. AWS timestamps currently describe replay event times.

This configuration describes the target AWS path:

```text
aws_producer -> transaction SQS -> detection Lambda -> SageMaker -> DynamoDB
                                      |                         |
                                      +-> SQS FIFO -> Groq investigation Lambda
Streamlit on ECS/Fargate -------------------------------> DynamoDB/SageMaker/SQS
```

The SQS transaction queue, detection Lambda, event-source mapping, DynamoDB table,
and SageMaker endpoint are deployed. The endpoint is `InService` and incurs ongoing
charges. The inference image is `v2`; the SageMaker endpoint, SQS trigger, and
dashboard flags must be preserved in local Terraform variables on future plans.

An earlier Kinesis attempt was denied by AWS Organizations. An unmanaged stream
may remain, but the current configuration does not use or manage it. The AWS
identity could not list/describe Kinesis streams. Bedrock invocation currently
returns `Operation not allowed`, so the Bedrock consumer stays disabled. ECS
dashboard access is enabled only for the configured `/32`; the application
still has no TLS or authentication.

## Enabling invite-only dashboard login

The dashboard uses Streamlit OIDC with an admin-created-only Cognito user pool.
CloudFront supplies the stable HTTPS URL required by Cognito. During setup, the
ALB accepts only the configured client IPv4 `/32`; after login is enabled, it
accepts traffic only from CloudFront. The distribution is published separately
so the app is not exposed before the authenticated task is ready.

1. Keep `enable_dashboard_service = true`, set your own public IPv4 `/32` in
   `dashboard_allowed_cidr`, and apply a reviewed plan with
   `enable_dashboard_auth = false` and `publish_dashboard = false`. This creates
   the ALB, disabled CloudFront distribution, Cognito pool/client and empty
   Secrets Manager containers. It does not publish an open link.
2. Read `dashboard_cognito_user_pool_id`, `dashboard_cognito_client_id`,
   `dashboard_auth_client_secret_arn`, and `dashboard_auth_cookie_secret_arn`
   from Terraform outputs. From the repository root, store the OIDC and random
   cookie secrets without printing their values:

   ```powershell
   .\.venv\Scripts\python.exe scripts\configure_dashboard_auth.py `
     --profile fraudflow `
     --user-pool-id "<user-pool-id>" `
     --client-id "<client-id>" `
     --client-secret-arn "<client-secret-arn>" `
     --cookie-secret-arn "<cookie-secret-arn>"
   ```

3. Build and deploy the dashboard image containing the OIDC login code using the
   `Deploy dashboard to ECS` GitHub Actions workflow. Keep CloudFront publishing
   disabled during this rollout.
4. Set `enable_dashboard_auth = true` while keeping `publish_dashboard = false`.
   Review and apply the plan, then confirm the ECS task is healthy. This switches
   the ALB origin to CloudFront-only access and enables login, while the public
   distribution remains disabled.
5. Invite only intended users with Cognito's **Create user** action in the
   console or `aws cognito-idp admin-create-user`. Self-registration is disabled;
   the invited user receives a temporary password by email.
6. Only after the login code and invited user are ready, set
   `publish_dashboard = true`, review and apply the plan, then share
   `terraform output -raw dashboard_url`. Share the CloudFront HTTPS URL, not
   task public IPs or port 8501.

To close public access, set `publish_dashboard = false` and apply. To remove
authentication, close CloudFront first, then disable `enable_dashboard_auth`.
The ALB, CloudFront distribution, Cognito, Secrets Manager and data transfer can
incur additional AWS charges. Academy policies may deny some resources; do not
apply an unreviewed full-stack plan to work around a denial.
The Cognito app-client secret is a computed Terraform value; keep the local state
private and encrypted, and never commit or share the state or plan files.

## One-time alert investigation and email

Each newly stored alert starts one investigation. When the LLM investigation
completes, the investigation Lambda sends the score, explanation, probable cause,
and recommended action through the confirmed fraud-alert SNS email subscription.
DynamoDB keeps a dispatch marker per transaction, so an SQS retry or another
simulation pass cannot send the same transaction's email again. The EC2 demo is
configured for a single pass of 1,000 rows and then stops. Transaction IDs stay
stable across passes. Older queue messages without an explicit notification
request are acknowledged without starting an investigation.

For an older alert that has not been investigated, the dashboard's
**Alerts center** also offers **Lancer l’analyse et m’envoyer le résultat**.

```text
EC2 producer -> transaction SQS -> detection Lambda -> SageMaker -> DynamoDB
                                                   |-> investigation SQS FIFO -> investigation Lambda -> Groq
                                                                                     |-> DynamoDB
                                                                                     |-> SNS -> email
```

The investigation consumer, SNS publish permission, and dashboard queue access
must be enabled in Terraform. GitHub Actions deploys dashboard task revisions;
Terraform ignores the service's task-definition field so applying permissions
does not roll the service back to an older image.

## What Terraform manages

- Private ECR repositories for inference and dashboard images.
- A private encrypted/versioned S3 bucket and upload of
  `artifacts/sagemaker/model.tar.gz`.
- A standard SQS transaction queue and DLQ, DynamoDB table and indexes, and a
  separate SQS alert FIFO queue with its FIFO DLQ.
- An optional SSM-managed EC2 producer that reads BankSim from encrypted S3 and
  sends transactions to SQS.
- Zipped Lambda code, event-source mappings, scoped IAM roles/policies, log
  groups, Lambda error alarms, and CloudWatch alarms for both SQS DLQs.
- A shared SNS topic receives an alarm when either DLQ has a visible message.
  Email subscriptions require a separate confirmation and are not managed in
  Terraform because AWS email subscriptions remain pending until confirmed.
- SageMaker model/endpoint and ECS/Fargate service behind explicit opt-in flags.
- Optional ALB, CloudFront HTTPS distribution, invite-only Cognito user pool and
  app client, and Secrets Manager containers for dashboard OIDC credentials.
- A GitHub OIDC provider and a repository/branch-scoped role for dashboard deploys.

Terraform uploads the model archive and packages Lambda source. When the EC2
producer is enabled, it also uploads the local BankSim CSV to encrypted S3. It
does not build or push Docker images as part of `terraform apply`. The manual
GitHub Actions workflow builds and pushes an immutable image, registers a task
definition revision and updates ECS using short-lived OIDC credentials.
CloudFront provides viewer HTTPS when explicitly published; ALB-to-task origin
traffic uses HTTP inside the VPC. The SageMaker
endpoint and running Fargate task are billable; DynamoDB point-in-time recovery,
network resources, SQS, logs, image storage and data transfer may also incur
charges.

## Local checks

From `infra/terraform` in PowerShell:

```powershell
terraform init
terraform fmt -check -recursive
terraform validate
```

`init` downloads and locks the AWS and archive providers. These commands do not
create AWS resources. `terraform plan` uses the selected AWS credentials because
the configuration reads the account identity; it may fail if Academy verification
or permissions are incomplete. Review every plan before any apply.

Generate the S3 model artifact before planning:

```powershell
Set-Location ..\..
.\.venv\Scripts\python.exe .\scripts\package_sagemaker_model.py
Set-Location .\infra\terraform
```

Terraform reads `..\..\artifacts\sagemaker\model.tar.gz` from the workstation
during planning/applying and uploads it to the private S3 bucket. Keep the
generated archive and Terraform state out of public locations.

## Safe follow-up operations

1. Preserve the active pipeline in the ignored local `terraform.tfvars`:

   ```hcl
   enable_sagemaker_endpoint    = true
   enable_sqs_processing        = true
   enable_bedrock_investigation = false
   enable_investigation         = true
   investigation_llm_mode       = "groq"
   enable_dashboard_service     = true
   dashboard_allowed_cidr       = "<trusted-public-ip>/32"
   inference_image_tag         = "v2"
   ```

   If using CLI variables instead, include both `enable_sagemaker_endpoint=true`
   and `enable_sqs_processing=true` in every plan/apply; their defaults are
   intentionally `false` to avoid unexpected charges.
2. Bedrock model metadata is active, but a real `Converse` request returned
   `Operation not allowed`. Keep `enable_bedrock_investigation = false` until
   account/model permissions are resolved and a real invocation succeeds.
3. Dashboard ECS is active. Keep `dashboard_allowed_cidr` set to the current
   trusted public IPv4 `/32`; update it if that address changes. The dashboard is
   unauthenticated HTTP on port 8501; never expose it to `0.0.0.0/0`.
4. The possible unmanaged Kinesis stream is not tracked by Terraform and will
   not be removed by this configuration. It is not part of the SQS pipeline.
5. Remote encrypted Terraform state remains future work.

## DLQ monitoring and SNS email alerts

CloudWatch checks the visible-message count for both the transaction and
investigation DLQs once per minute. One or more visible messages triggers an
alarm notification to the shared SNS topic; an OK notification is sent when
the DLQ clears. The topic ARN is available as
`terraform output -raw dlq_alerts_topic_arn`.

Subscribe an email address from PowerShell after applying Terraform:

```powershell
$topicArn = terraform output -raw dlq_alerts_topic_arn
aws sns subscribe --profile fraudflow --region eu-north-1 `
  --topic-arn $topicArn --protocol email `
  --notification-endpoint "<your-email>"
```

Confirm the subscription using the AWS confirmation email. Terraform manages
the topic, its CloudWatch publish policy and both alarms; email subscriptions
are confirmed outside Terraform because AWS does not provide a manageable
subscription ARN until the recipient confirms.

## EC2 BankSim replay

The optional EC2 producer runs the Python simulation independently from the
workstation. Terraform uploads `data/banksim.csv` and a small source archive to
the private encrypted S3 bucket. The instance downloads the source at each
service start and the dataset at boot. By default it sends 100 transactions at
one-second intervals, then exits. It has no inbound ports; use AWS Systems
Manager Session Manager to inspect it. Its IAM role can only read the producer
S3 objects, send to the transaction queue, and use SSM.

After reauthenticating the AWS CLI and confirming the current account and region,
keep the active SQS/SageMaker/investigation flags in the local ignored
`terraform.tfvars` and set:

```hcl
enable_ec2_producer = true
producer_limit      = 100
producer_repeat     = false
```

For continuous replay, use `producer_limit = 0` and `producer_repeat = true`.
The deployed producer is currently configured this way and runs at one
transaction per second.
This has no automatic stopping condition and incurs ongoing AWS usage; stop the
systemd service when finished. Run a plan first and make sure it does not replace
or destroy existing resources. User-data changes update the instance in place to
preserve its encrypted root disk and local checkpoint. Then apply the reviewed
plan. The EC2 instance uses `t3.micro`, a 12 GiB encrypted gp3 root disk, and a
public IPv4 address for outbound HTTPS to AWS APIs and Amazon Linux package
repositories. These resources can consume account credits. The source dataset
is approximately 49 MB and is uploaded to S3 by Terraform.

Read progress and completion in Systems Manager Session Manager:

```bash
sudo systemctl status fraudflow-producer
sudo journalctl -u fraudflow-producer --no-pager
```

The checkpoint is stored on the instance's encrypted root disk. If the process
or instance restarts, the same pending ID/payload is retried and the producer
resumes at its last saved row. In repeat mode, a persisted cycle number makes
each new replay pass use distinct transaction IDs while retries within a pass
retain the same ID. Stop or resume the producer with:

```bash
sudo systemctl stop fraudflow-producer
sudo systemctl start fraudflow-producer
sudo systemctl status fraudflow-producer
sudo journalctl -u fraudflow-producer --no-pager
```

Stopping the service pauses replay but leaves EC2 running; stop the instance to
stop compute charges. Its EBS disk remains billable until terminated. Keep
`enable_ec2_producer = true` in Terraform variables while the instance should
remain managed—setting it false and applying will destroy the instance and its
local checkpoint.

## Synthetic investigation scenarios in AWS

The local `data/investigation_synthetic.indicators.csv` includes expected cause
labels for offline evaluation. Never send those labels to Groq. Package the
transaction features and indicator evidence into a sanitized artifact instead:

```powershell
.\.venv\Scripts\python.exe -m scripts.package_investigation_scenarios
```

Set `enable_synthetic_investigation_scenarios = true` in the ignored
`terraform.tfvars`, then review and apply the Terraform plan. Terraform uploads
`artifacts/aws/investigation_scenarios.jsonl` to the private, AES256-encrypted
S3 bucket. The detection Lambda stores only the validated indicators with a
synthetic scenario that it scores and flags; the investigation Lambda uses
those indicators as evidence, without seeing the expected-cause labels.

To send one zero-based scenario without running anything on the workstation,
start an AWS Systems Manager Session Manager session to the EC2 producer from
the AWS Console. Replace `<index>` with the zero-based scenario number, then
run these commands in that EC2 session:

```bash
sudo mkdir -p /opt/fraudflow/scenario
sudo aws s3 cp s3://fraudflow-model-042916801339-eu-north-1/producer/code.zip /tmp/fraudflow-producer-code.zip --region eu-north-1
sudo unzip -o /tmp/fraudflow-producer-code.zip -d /opt/fraudflow/scenario
cd /opt/fraudflow/scenario
sudo -u fraudflow env PYTHONPATH=/opt/fraudflow/scenario \
  /opt/fraudflow/.venv/bin/python -m fraudflow.aws_scenario_producer \
  --scenario-index <index> \
  --bucket fraudflow-model-042916801339-eu-north-1 \
  --queue-url https://sqs.eu-north-1.amazonaws.com/042916801339/fraudflow-transactions \
  --region eu-north-1
```

The test transaction must exceed the SageMaker alert threshold for the Groq
investigation to run. The local expected-cause labels remain available for
evaluation only; they are not uploaded or sent to AWS.

When this feature is enabled, **Start simulation** downloads the sanitized
scenario artifact to the EC2 producer and sends up to 1,000 scenario rows in one
non-repeating run. The dashboard investigation view shows the detailed LLM
analysis and the checked indicators; the notification email contains a short
cause and evidence summary. IP, device, and location changes in these scenarios
are synthetic demonstration signals, not observations from real customers.

The inference image must use a single-platform Docker manifest without BuildKit
provenance; SageMaker rejects the OCI image index produced by default attestations.
Build and push it from the repository root:

   ```powershell
   $region = "eu-north-1"
   $inferenceRepo = terraform -chdir=infra/terraform output -raw inference_ecr_repository_url
   aws ecr get-login-password --region $region |
     docker login --username AWS --password-stdin (($inferenceRepo -split '/')[0])
   docker buildx build --platform linux/amd64 --provenance=false `
     --output=type=image,oci-mediatypes=false,push=true `
     -f Dockerfile.inference -t "${inferenceRepo}:v2" .
   ```

   For an ECR push, the AWS CLI and Docker login must use the same credentials.
   Then run the SQS producer locally:

   ```powershell
   $env:FRAUDFLOW_TRANSACTION_QUEUE_URL = terraform -chdir=infra/terraform output -raw transaction_queue_url
   $env:AWS_REGION = "eu-north-1"
   .\.venv\Scripts\python.exe -m fraudflow.aws_producer --run-id demo-001 --region eu-north-1
   ```

The initial dashboard image (`v1`) is in ECR. For later updates, use the manual
`Deploy dashboard to ECS` GitHub Actions workflow on branch `test-aws`. It builds
an immutable image tagged with the commit SHA, registers a task-definition
revision and waits for ECS stability. The workflow role is scoped to this repo,
branch, ECR image repository, ECS service/task family, and two ECS task roles.
It uses OIDC; no long-lived AWS access key is stored in GitHub.
GitHub lists `workflow_dispatch` only after the workflow exists on the default
branch (`main`); merge the workflow there, then choose `test-aws` as the run ref.

To run it locally during initial setup or recovery, the equivalent image build is:

   ```powershell
   $dashboardRepo = terraform -chdir=infra/terraform output -raw dashboard_ecr_repository_url
   docker buildx build --platform linux/amd64 --provenance=false `
     --output=type=image,oci-mediatypes=false,push=true `
     -f Dockerfile.aws -t "${dashboardRepo}:v1" .
   ```

The service uses a dynamic task public IP; find the running task's ENI/public
IPv4 in the ECS console and open port 8501. The ingress still accepts only the
configured `/32`. Set `enable_dashboard_service = false` and apply a reviewed
Terraform plan to stop the Fargate task; other services, including SageMaker,
may continue to incur charges.

## Inputs and safety notes

- `enable_sagemaker_endpoint`, `enable_sqs_processing`,
  `enable_bedrock_investigation`, and `enable_dashboard_service` default to
  `false`. Preserve the desired values in local `terraform.tfvars`; otherwise
  future plans may destroy intentionally enabled resources.
- `dashboard_allowed_cidr` defaults to loopback as a fail-closed setting. Replace
  it with a single trusted public IPv4 `/32` only when intentionally launching
  the dashboard.
- `bedrock_region`, `bedrock_model_id`, and optional `bedrock_model_arn` must be
  set to an actually allowed model/profile. The default is a placeholder for
  configuration, not confirmation of Academy access.
- The AWS Academy role may prohibit creating IAM roles/policies or passing roles.
  Terraform does not silently substitute a broad LabRole.
- Terraform state is local by default. Do not commit `.terraform/`, state files,
  plans, AWS credentials, or model/customer data. No remote state is configured.
- Dashboard authentication and CloudFront are opt-in. Before enabling them,
  keep direct dashboard ingress limited to one configured IPv4 `/32`.
