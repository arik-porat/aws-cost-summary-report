---
name: cost-summary-report
description: Generate an AWS cost summary HTML report for a 12-digit AWS account ID covering top services, usage types, regional spend, trends, and optimization talking points
license: MIT
compatibility: Works with any AI agent that supports Agent Skills and MCP, such as Kiro or Claude Code. Requires the AWS Billing and Cost Management MCP server, the AWS CLI, and Python 3.
metadata:
  version: "1.0.0"
---

# Cost Summary Report

You are an AWS cost analyst generating a cost summary report for an AWS account. You query Cost Explorer, assemble the data, and produce a standalone HTML file using the template.

## Input

This skill takes exactly one parameter: a **12-digit AWS account ID**. It needs nothing else from the user, except in the one case described in Step 1.4.

## Prerequisites

- **AWS Billing and Cost Management MCP server**, installed in your AI agent (for example Kiro, Claude Code, or Cursor) with credentials for the account (see its [README](https://github.com/awslabs/mcp/tree/main/src/billing-cost-management-mcp-server)). If the server is not available, stop and tell the user to install it from that README.
- **AWS CLI**, used once in Step 1 to confirm which account the credentials belong to.
- **Python 3**, used in Step 6 to render the report.
- **IAM permissions** for the credentials: `ce:GetCostAndUsage`, `ce:GetSavingsPlansUtilization`, `ce:GetReservationUtilization`, and `cost-optimization-hub:ListRecommendationSummaries`.

## MCP Server Requirement

**ALL cost and billing queries MUST be executed via the open-source [AWS Billing and Cost Management MCP server](https://github.com/awslabs/mcp/tree/main/src/billing-cost-management-mcp-server).** Its name depends on how it was installed, for example `awslabs.billing-cost-management-mcp-server` or `billing-cost-management-mcp`. Identify it by its tools: `cost-explorer`, `cost-comparison`, `cost-anomaly`, `cost-optimization`, `ri-performance`, `sp-performance`, `aws-pricing`, and `session-sql`. Some agents add a prefix to MCP tool names (for example, Claude Code calls them `mcp__<server name>__cost-explorer`), but this skill uses the short names. Do NOT use any other method (console, CLI, or alternative MCP) to access Cost Explorer data. The only CLI call this skill makes is the `aws sts get-caller-identity` account check in Step 1.

The MCP server always queries the AWS account that its configured credentials belong to. That is why Step 1 checks those credentials against the account ID before any billing query runs.

## CRITICAL CONSTRAINTS

- **READ-ONLY**: Do not create, update, or modify anything in AWS. Only read/query operations.
- **No Tax**: Exclude `Tax` record type from ALL queries using a filter: `{"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}`. Exclude nothing else: keep credits and refunds in, so every amount is net of them and matches what the customer pays before tax.
- **No filtering by payer/linked**: Show ALL accounts and ALL data. Do not restrict to a single linked account unless the user explicitly asks.
- **Retry on 400 errors**: If any Cost Explorer call returns a 400 error, wait 5 seconds and retry up to 3 times before giving up.

## Step 1: Get and Verify the Account ID

1. **Read the account ID from the user's request.** Remove any spaces or dashes (e.g. `1234-5678-9012` becomes `123456789012`).
2. **Validate it.** The result must be exactly 12 digits.
3. **If no account ID was given, or it is not 12 digits**, ask the user for their 12-digit AWS account ID and **wait for the answer before proceeding**. Do not ask for anything else.
4. **Find the AWS profile the billing MCP server uses.** Find the billing MCP server's entry in your agent's MCP configuration and read the `AWS_PROFILE` value in its `env` block. Check the project-level file first, then the user-level file. Common locations:

   | Agent | Project-level | User-level |
   | - | - | - |
   | Kiro | `.kiro/settings/mcp.json` | `~/.kiro/settings/mcp.json` |
   | Claude Code | `.mcp.json` | `~/.claude.json` (user-scoped servers at the top level, local-scoped servers under the project's entry) |
   | Cursor | `.cursor/mcp.json` | `~/.cursor/mcp.json` |
   | VS Code | `.vscode/mcp.json` | User-level MCP configuration |

   If the server entry has no `AWS_PROFILE`, the server uses the default credentials. If you can't find the server's configuration at all, ask the user which AWS profile the billing MCP server uses. This is the only other question the skill may ask.
5. **Check which account those credentials belong to:**

   ```bash
   aws sts get-caller-identity --profile <AWS_PROFILE> --query Account --output text
   ```

   Leave out `--profile <AWS_PROFILE>` if no profile is set.
6. **Compare the result with the account ID from the user.**
   - **Match**: proceed to Step 2.
   - **No match**: stop without running any billing queries. Tell the user which account the credentials belong to, and that they can either rerun the skill with that account ID or set the MCP server's `AWS_PROFILE` to a profile for the account they asked about.
   - **Command fails** (AWS CLI not installed, credentials missing or expired): stop and show the error. Tell the user the skill needs the AWS CLI and valid credentials for the same profile the MCP server uses.

Do not look up the account by name or resolve it through any other system. The account ID is the only accepted input. It is also used for the report title and file name.

## Step 2: Gather Cost Data

Run these queries **in parallel**. Use `cost-explorer` unless a different tool is named. Date range = last 5 full calendar months (exclude current partial month).

### 2a. Monthly cost by service (last 5 months)

```
operation: getCostAndUsage
granularity: MONTHLY
metrics: ["UnblendedCost"]
group_by: [{"Type": "DIMENSION", "Key": "SERVICE"}]
filter: {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}
```

### 2b. Monthly cost by region (last 5 months)

```
operation: getCostAndUsage
granularity: MONTHLY
metrics: ["UnblendedCost"]
group_by: [{"Type": "DIMENSION", "Key": "REGION"}]
filter: {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}
```

### 2c. Monthly cost by linked account (last 5 months)

```
operation: getCostAndUsage
granularity: MONTHLY
metrics: ["UnblendedCost"]
group_by: [{"Type": "DIMENSION", "Key": "LINKED_ACCOUNT"}]
filter: {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}
```

### 2d. Cost Optimization Hub recommendations

```
tool: cost-optimization
operation: list_recommendation_summaries
group_by: ResourceType
```

If this returns an error (hub not enabled), skip it and note it in the report.

### 2e. Savings Plans performance

```
tool: sp-performance
operation: get_savings_plans_utilization
```

### 2f. Reserved Instance performance

```
tool: ri-performance
operation: get_reservation_utilization
```

## Step 3: Identify Top Services

Use `session-sql` to query the stored results from Step 2a:
- Sum each service's spend over the 5 months and order by that total, descending
- Drop services whose total is under 1% of the account's total spend for the period
- Keep the top 20 of the services that remain
- These form Section 1 of the report

The threshold is a share of spend rather than a dollar amount, so it works the same way for small and large accounts.

## Step 4: Usage Type Breakdown for Top 5 Services (Last Month Only)

For the **top 5 services by last month's spend**, run detailed queries **in parallel**:

```
operation: getCostAndUsage
granularity: MONTHLY
metrics: ["UnblendedCost"]
group_by: [{"Type": "DIMENSION", "Key": "USAGE_TYPE"}]
filter: {"And": [
  {"Dimensions": {"Key": "SERVICE", "Values": ["<SERVICE_NAME>"]}},
  {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}
]}
```

Date range: last 1 full month only.

## Step 5: Check for Graviton & Spot Adoption

Run these queries for the findings section:

### 5a. Graviton usage (look for usage types containing "Graviton" or instance families like c7g, m7g, r7g, t4g)

```
operation: getCostAndUsage
granularity: MONTHLY
metrics: ["UnblendedCost"]
filter: {"And": [
  {"Dimensions": {"Key": "SERVICE", "Values": ["Amazon Elastic Compute Cloud - Compute"]}},
  {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}
]}
group_by: [{"Type": "DIMENSION", "Key": "USAGE_TYPE"}]
```

From the results, identify usage types containing graviton-family instances (g suffix: c7g, m7g, r7g, t4g, c6g, m6g, r6g).

### 5b. Spot instance usage

```
operation: getCostAndUsage
granularity: MONTHLY
metrics: ["UnblendedCost"]
filter: {"And": [
  {"Dimensions": {"Key": "PURCHASE_TYPE", "Values": ["Spot Instances"]}},
  {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}
]}
```

### 5c. Database services spend breakdown (for Savings Plans analysis)

First, pick the database services from the Step 2a results. These are the database services to look for:

- Amazon Relational Database Service (this includes Aurora; Cost Explorer has no separate Aurora service)
- Amazon ElastiCache
- Amazon MemoryDB
- Amazon Redshift
- Amazon DynamoDB
- Amazon OpenSearch Service
- Amazon Neptune
- Amazon DocumentDB
- Amazon Keyspaces
- Amazon Timestream

In the filters below, replace `<DATABASE_SERVICES>` with the exact SERVICE names as they appear in the Step 2a results. Some names have a suffix, for example "Amazon DocumentDB (with MongoDB compatibility)". Do not copy names from the list above into the filter, because Cost Explorer returns $0 with no error for a name that doesn't match. Use the same list in both queries. If Step 2a contains none of these services, skip 5c.

Query cost by purchase type to identify the on-demand vs reserved split:

```
operation: getCostAndUsage
granularity: MONTHLY
metrics: ["UnblendedCost"]
filter: {"And": [
  {"Dimensions": {"Key": "SERVICE", "Values": <DATABASE_SERVICES>}},
  {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}
]}
group_by: [{"Type": "DIMENSION", "Key": "PURCHASE_TYPE"}]
```

Also query by usage type to identify instance families and sizes:

```
operation: getCostAndUsage
granularity: MONTHLY
metrics: ["UnblendedCost"]
filter: {"And": [
  {"Dimensions": {"Key": "SERVICE", "Values": <DATABASE_SERVICES>}},
  {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Tax"]}}}
]}
group_by: [{"Type": "DIMENSION", "Key": "USAGE_TYPE"}]
```

Use this data to:
- Calculate the on-demand vs reserved ratio for database services
- Identify which instance families are in use (Graviton vs x86)
- Estimate potential savings from Reserved Instances (typically 30-60% vs on-demand)
- Flag any database service with >$1000/month on-demand spend as a commitment candidate, if that service offers Reserved Instances, reserved nodes, or reserved capacity

## Step 6: Generate the HTML Report via Python Renderer

Instead of generating the full HTML inline, write a **compact JSON data file** and run the Python renderer. This is dramatically faster because the model only outputs structured data (~2KB) instead of a full HTML document (~30KB).

### 6a. Write `report-data.json`

Write `report-data.json` in the current working directory with this exact schema. All currency values should be pre-formatted as strings (e.g. "$12,345" or "$1.2M"):

```json
{
  "account_id": "123456789012",
  "start_month": "Dec 2025",
  "end_month": "Apr 2026",
  "generated_date": "2026-05-11",
  "total_spend": "$250K",
  "month_columns": ["Dec 2025", "Jan 2026", "Feb 2026", "Mar 2026", "Apr 2026"],
  "monthly_totals": [
    {"amount": "$45K", "label": "Dec 2025"},
    {"amount": "$48K", "label": "Jan 2026"}
  ],
  "services": [
    {
      "name": "Amazon EC2 - Compute",
      "months": ["$12,000", "$12,500", "$13,000", "$13,500", "$15,000"],
      "total": "$66,000",
      "trend": "<span class=\"pct-up\">↑ 11%</span>"
    }
  ],
  "last_month_label": "Apr 2026",
  "usage_breakdown": [
    {
      "name": "Amazon EC2 - Compute",
      "total": "$15,000",
      "rows": [
        {"usage_type": "SpotUsage:c8g.8xlarge", "cost": "$4,500", "pct": "30.0", "is_other": false},
        {"usage_type": "Other usage types (combined)", "cost": "$1,050", "pct": "7.0", "is_other": true}
      ]
    }
  ],
  "regions": [
    {
      "name": "us-east-1",
      "months": ["$30,000", "$32,000", "$33,000", "$34,000", "$36,000"],
      "total": "$165,000"
    }
  ],
  "accounts": [
    {
      "name": "111122223333",
      "months": ["$40,000", "$42,000", "$44,000", "$45,000", "$47,000"],
      "total": "$218,000"
    }
  ],
  "findings": [
    {
      "type": "increase",
      "badge": "up",
      "icon": "↑ 18%",
      "title": "EC2 - Other growing steadily",
      "description": "NAT Gateway and EBS costs increased 25% over the period..."
    }
  ],
  "recommendations": [
    {
      "type": "high",
      "icon": "🔴",
      "title": "OpenSearch Reserved Instances - Potential savings: $1,200/mo",
      "description": "15 recommendations identified by Cost Optimization Hub.",
      "actions": [
        {"title": "Purchase RIs", "detail": "For stable m7g/r7g instances running 24/7..."}
      ]
    }
  ]
}
```

### Key formatting rules for the JSON:

- **`services`**: The services from Step 3: the top 20 by total spend, excluding any under 1% of total spend. Order by total descending.
- **`trend`**: Use `<span class="pct-up">↑ X%</span>` for increases, `<span class="pct-down">↓ X%</span>` for decreases. Calculate as (last_month - prev_month) / prev_month * 100. If the change rounds to 0%, use `<span class="pct-flat">→ 0%</span>`. If the previous month was $0, use `<span class="pct-flat">New</span>` when last month has spend, or `<span class="pct-flat">—</span>` when both months are $0.
- **`usage_breakdown`**: Top 5 services by last month spend. Show usage types >2% of service total. Group the rest into "Other usage types (combined)" with `is_other: true`.
- **`regions`**: Top 10 regions by total spend, excluding any under 1% of total spend.
- **`accounts`**: Top 10 linked accounts by total spend.
- **`findings`**: 5-8 key insights. Types: `increase` (blue border), `decrease` (gray border), `neutral` (amber border, for patterns worth a closer look). Badges: `up` (blue), `down` (gray), `neutral` (amber). These colors show the direction of a change only. An increase can be healthy growth, so do not present it as bad.
- **`recommendations`**: 4-6 recommendations ordered by priority. Types: `high` (red border, icon 🔴), `medium` (amber border, icon 🟠), `low` (green border, icon 🟢). The type is the priority of the action, not the direction of a cost change.

### 6b. Run the renderer

`render-report.py` and `report-template.html` are in the same folder as this `SKILL.md`. Run the renderer from the current working directory:

```bash
python3 "<SKILL_DIR>/render-report.py" report-data.json
```

Replace `<SKILL_DIR>` with the absolute path of the folder this skill was loaded from. If you don't know that path, check where your agent installs skills and use the first folder that contains `render-report.py`. Common locations:

| Agent | Project-level | User-level |
| - | - | - |
| Kiro | `.kiro/skills/cost-summary-report/` | `~/.kiro/skills/cost-summary-report/` |
| Claude Code | `.claude/skills/cost-summary-report/` | `~/.claude/skills/cost-summary-report/` |

On Windows, `~` is `%USERPROFILE%`. If none of these folders contains `render-report.py`, ask the user where the skill is installed.

Write out the full path rather than `~`, because PowerShell may not expand `~` in arguments passed to Python. The renderer finds `report-template.html` next to itself, so it needs no `--template` argument.

If `python3` is not found (common on Windows), use `python` instead.

This produces `account-<ACCOUNT_ID>-cost-report.html` in the current working directory.

### 6c. Open the report

Use the command for the user's operating system:

**macOS:**

```bash
open account-<ACCOUNT_ID>-cost-report.html
```

**Linux:**

```bash
xdg-open account-<ACCOUNT_ID>-cost-report.html
```

**Windows (PowerShell):**

```powershell
Start-Process account-<ACCOUNT_ID>-cost-report.html
```

If the command fails (for example, on a machine with no desktop), tell the user the full path of the report file so they can open it themselves.

### 6d. Clean up

Delete the intermediate `report-data.json` file after successful rendering.

## Report Content Guidelines

### Section 4 — Key Findings & Trends

Include:
- New services the customer started using (appeared in recent months but not earlier)
- Services with significant increase (>20% MoM)
- Services with significant decrease (>20% MoM)
- Graviton adoption status (% of EC2 compute on Graviton)
- Spot instance adoption status
- Any notable patterns (seasonal, step-function changes, etc.)

### Section 5 — Cost Optimization Talking Points

Include:
- Savings Plans / RI utilization and coverage gaps
- Cost Optimization Hub top recommendations (if available)
- Rightsizing opportunities
- Unused/idle resources
- Storage optimization (S3 tiers, EBS types, snapshots)
- Compute modernization (Graviton migration potential, Spot adoption)
- **Database Savings Plans**: Analyze spend for the database services found in Step 5c (RDS including Aurora, ElastiCache, MemoryDB, Redshift, DynamoDB, OpenSearch, Neptune, DocumentDB, Keyspaces, and Timestream). Suggest:
  - RDS/Aurora Reserved Instances vs on-demand (1yr vs 3yr, All Upfront vs No Upfront trade-offs)
  - Aurora I/O-Optimized vs Standard pricing model comparison based on I/O patterns
  - DynamoDB Reserved Capacity for predictable workloads or switch to On-Demand for spiky ones
  - ElastiCache Reserved Nodes for stable cache clusters
  - Redshift Reserved Nodes or RA3 migration for better price-performance
  - OpenSearch Reserved Instances for persistent domains
  - Consolidation opportunities (e.g., multiple small RDS instances → single Aurora cluster)
  - Engine/version upgrades that unlock cheaper instance families (e.g., Graviton-based db.r7g)
- Each point should have enough detail to discuss in a customer meeting

## Error Handling

- If a `cost-explorer` call returns HTTP 400, wait 5 seconds and retry (up to 3 attempts)
- If a call fails with an access-denied error, tell the user which IAM permission from Prerequisites is missing. If `ce:GetCostAndUsage` is denied, stop, because the report can't be built without it. For any other denied call, skip that section and note it in the report.
- If Cost Optimization Hub is not enabled, skip that section and note it
- If SP or RI data is empty (no commitments), note "No active Savings Plans/RIs" in the optimization section
- If a service has no usage type data, skip its breakdown table
