# stacksets

AWS CDK Python app that provides two organization-wide automations and a GitHub Actions OIDC role.

## Stacks

| Stack | Region | Purpose |
|---|---|---|
| `StackSetsBucketUse1` | us-east-1 | S3 bucket `packages-use1-lukach-io` readable by all org accounts |
| `StackSetsBucketUse2` | us-east-2 | S3 bucket `packages-use2-lukach-io` readable by all org accounts |
| `StackSetsBucketUsw2` | us-west-2 | S3 bucket `packages-usw2-lukach-io` readable by all org accounts |
| `StacksetsOrganization` | us-east-2 | Lambda that generates a CloudFormation template with org/account SSM parameters and uploads it to `stacksets-deployment-lukach-io` |
| `StacksetsPackages` | us-east-2 | Lambda that builds Python Lambda layers and uploads them to the three regional buckets |
| `StacksetsLayers` | us-east-2 | Publishes seven package layers from the regional bucket |
| `StacksetsInspector` | us-east-2 | Eight minimal Lambda functions, each using one package layer for Inspector scanning |
| `StacksetsNotifications` | us-east-2 | Routes all Inspector finding events to an SNS topic |
| `StacksetsStack` | us-east-2 | GitHub Actions CodeBuild runner, OIDC provider, and IAM role for CI/CD deployments |

The app's tags are also applied to each CloudFormation stack, so CloudFormation can propagate them to supported resources, including CDK-generated custom-resource handlers. The inspector stack omits the `InspectorExclusion` stack tag so its eight Lambda functions can be scanned; its execution role retains the tag.

## Lambda Schedules

Both Lambdas run every **Sunday at 10:00 UTC**.

## Published Packages

The packages Lambda runs on Python 3.15 ARM64 and uploads a Lambda layer zip for each of the following libraries to all three regional buckets:

- `dnspython` (installed with the `[doh]` extra)
- `duckdb`
- `fastmcp`
- `mangum`
- `maxminddb`
- `PyJWT` (installed with the `[crypto]` extra)
- `uv`
- `whoisit`

Choose the S3 key matching the consuming Lambda's Python runtime; for example:

| Runtime | S3 key |
|---|---|
| Python 3.13 ARM64 | `python3.13/duckdb.zip` |
| Python 3.14 ARM64 | `python3.14/duckdb.zip` |
| Python 3.15 ARM64 | `python3.15/duckdb.zip` |

Python 3.13 keys previously at the bucket root have moved under `python3.13/`. Other accounts using the old keys must update their deployments. For each Python version, the builder downloads the matching interpreter and uses pip to resolve the newest releases permitted by package metadata and ARM64 wheel availability, including older releases when necessary. It then uses uv to install those exact versions. If no compatible release is available, the build fails and any previously uploaded object remains unchanged. This compatibility check is not a vulnerability assessment. The packages are not pinned between builds, so their versions can differ between runtimes and builds. The builder needs network access to download the interpreters as well as packages. Other accounts must create or update a layer from the appropriate regional bucket and key; uploading a ZIP does not update an existing layer.

To add or remove packages, edit `packages/packages.py`.

`StacksetsLayers` publishes the seven non-`uv` Python 3.13 layers from `packages-use2-lukach-io`. `StacksetsPackages` publishes separate Python 3.13 and 3.15 `uv` layers for Inspector and the packages Lambda, respectively. Each Python 3.13 inspector function is named for its package and attaches the corresponding layer. These functions do not scan the Python 3.14 or 3.15 archives. Layer and inspector function descriptions change daily, so a deployment on a later day publishes new versions from the current S3 objects and updates the functions; uploading an object alone does not update a layer. Ensure all eight `python3.13/` package zips and `python3.15/uv.zip` exist in the bucket before deploying.

The GitHub Actions workflow deploys CDK changes on pushes to `main` and every Sunday at 11:00 UTC (`0 11 * * 0`).

`StacksetsStack` uses the existing GitHub CodeConnections connection in us-east-2. Create and authorize a GitHub connection named `stacksets` for the repository in AWS CodeConnections before deploying this stack. The CodeBuild runner is named `stacksets` and listens for GitHub Actions `WORKFLOW_JOB_QUEUED` webhooks; the workflow already targets it using the `codebuild-stacksets-...` runner label. Its service role receives connection access in an inline policy so CodeBuild can validate the connection during project creation.

## Inspector Finding Notifications

`StacksetsNotifications` creates a standard SNS topic and an EventBridge rule in us-east-2. The rule forwards all Amazon Inspector finding events, including finding updates, without filtering by severity or status. After deployment, add the `InspectorFindingsTopicArn` stack output to your Amazon Q Developer in chat applications channel notification settings. This stack receives events from this account in us-east-2 only.

## Organization Template

The organization Lambda calls AWS Organizations, then writes a CloudFormation template (`organization.yaml`) to `stacksets-deployment-lukach-io`. The template creates SSM parameters:

- `/organization/id` — organization ID
- `/account/<name>` — account ID for each member account

After uploading the template, the Lambda starts an update of the existing service-managed `organizations` StackSet as a delegated administrator. It targets the root in the us-east-2 `/organization/ou` parameter across us-east-1, us-east-2, and us-west-2. The update runs asynchronously; check the logged operation ID in CloudFormation for its outcome.

The Lambda role requires:

- `organizations:DescribeOrganization` and `organizations:ListAccounts` to generate the template.
- `organizations:ListDelegatedAdministrators` so CloudFormation can validate delegated-administrator access.
- `s3:PutObject` and `s3:GetObject` for the template bucket.
- `ssm:GetParameter` for `/organization/ou` in us-east-2.
- `cloudformation:UpdateStackSet` on all three resource categories:
  - The regional `organizations` StackSet ARN.
  - Its regionless `stackset-target` ARNs.
  - The public `AWS::SSM::Parameter` type ARN in each target region: `arn:aws:cloudformation:REGION::type/resource/AWS-SSM-Parameter`.

After changing these permissions, redeploy the Lambda's stack before rerunning it:

```bash
cdk deploy StacksetsOrganization --profile stack
```

## Prerequisites

- Python 3.x
- AWS CLI configured with a profile named `stack`
- AWS CDK v2 (`npm install -g aws-cdk`)
- IAM permissions for CloudFormation, Lambda, IAM, S3, and Organizations

## Quick Start

1. Clone and install dependencies.

```bash
git clone https://github.com/jblukach/stacksets.git
cd stacksets
pip install -r requirements.txt
```

2. Bootstrap CDK in each target region using the `lukach` qualifier.

```bash
cdk bootstrap --qualifier lukach --profile stack aws://ACCOUNT_ID/us-east-1
cdk bootstrap --qualifier lukach --profile stack aws://ACCOUNT_ID/us-east-2
cdk bootstrap --qualifier lukach --profile stack aws://ACCOUNT_ID/us-west-2
```

3. Deploy the runner stack with the ARN of the available GitHub connection, then deploy all stacks.

```bash
cdk deploy StacksetsStack --profile stack \
  --parameters "StacksetsStack:GitHubConnectionArn=$(aws codeconnections list-connections \
    --profile stack \
    --region us-east-2 \
    --query "Connections[?ConnectionName=='stacksets' && ProviderType=='GitHub' && ConnectionStatus=='AVAILABLE'].ConnectionArn | [0]" \
    --output text)"
cdk deploy --profile stack --all
```

The connection must be available and its GitHub App must have access to this repository and permission to manage webhooks. The stack parameter is retained for later updates.

## Common Commands

```bash
cdk list
cdk diff --profile stack
cdk synth --profile stack
cdk deploy --profile stack --all
cdk destroy --profile stack --all
```

## Project Layout

```text
app.py                              CDK app entry point
cdk.json                            CDK configuration
requirements.txt                    Python dependencies
organization/
  organization.py                   Organization Lambda handler
packages/
  packages.py                       Packages Lambda handler
stacksets/
  stacksets_bucketuse1.py           S3 bucket stack — us-east-1
  stacksets_bucketuse2.py           S3 bucket stack — us-east-2
  stacksets_bucketusw2.py           S3 bucket stack — us-west-2
  stacksets_inspector.py            Inspector Lambda stack
  stacksets_notifications.py       Inspector findings SNS notifications
  stacksets_layers.py               Package layers stack
  stacksets_organization.py         Organization Lambda stack
  stacksets_packages.py             Packages Lambda stack
  stacksets_stack.py                GitHub OIDC role stack
```

## Architecture

```mermaid
flowchart LR
  EV[Sunday 10:00 UTC]

  EV --> LP[Packages Lambda\nPython 3.15 ARM64]
  EV --> LO[Organization Lambda\nPython 3.15 ARM64]

  LP -->|layer zips| B1[packages-use1-lukach-io\nus-east-1]
  LP -->|layer zips| B2[packages-use2-lukach-io\nus-east-2]
  LP -->|layer zips| B3[packages-usw2-lukach-io\nus-west-2]
  B2 --> L[Package layers]
  L --> I[Inspector Lambda functions]
  AF[Inspector finding events\nus-east-2] --> EB[EventBridge rule]
  EB --> SNS[Inspector findings SNS topic]
  SNS --> CHAT[Chat channel\nmanual setup]

  LO -->|organization.yaml| DS[stacksets-deployment-lukach-io]
  DS --> SS[CloudFormation StackSets]
  SS --> SSM[SSM Parameters\nin member accounts]
```

## License

See LICENSE.
