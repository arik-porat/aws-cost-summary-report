# AWS Cost Summary Report

An [Agent Skill](https://agentskills.io) that generates a standalone HTML cost report for one AWS account. You give your AI agent a 12-digit account ID. The agent queries Cost Explorer through the AWS Billing and Cost Management MCP server, then renders the results into a single HTML file you can open in a browser or share.

The skill is read-only. It never creates or changes anything in AWS.

This is a personal project. It is not affiliated with, endorsed by, or supported by Amazon or Amazon Web Services.

## What the report contains

The report covers the last 5 full calendar months. All amounts are UnblendedCost in USD, exclude tax, and are net of credits and refunds.

1. **Monthly cost by service**: the top 20 services by total spend, with a month-over-month trend. Services under 1% of total spend are left out.
2. **Usage type breakdown**: for the top 5 services in the last month, the usage types that make up each service's cost.
3. **Spend by region and linked account**: the top 10 of each.
4. **Key findings**: new services, large month-over-month changes, Graviton and Spot adoption, and other patterns.
5. **Cost optimization recommendations**: prioritized talking points based on Savings Plans and RI utilization, Cost Optimization Hub, and database commitment analysis.

## Sample report

These screenshots show a report rendered from made-up data, with the account IDs hidden.

![Report header, executive summary, and monthly cost by service](docs/images/report-overview.png)

<details>
<summary>More sections</summary>

![Usage type breakdown for the top services](docs/images/report-usage-breakdown.png)

![Spend by region and linked account](docs/images/report-regions-accounts.png)

![Key findings and cost optimization recommendations](docs/images/report-findings-recommendations.png)

</details>

## Requirements

- An AI agent that supports Agent Skills and MCP, such as Kiro or Claude Code.
- The [AWS Billing and Cost Management MCP server](https://github.com/awslabs/mcp/tree/main/src/billing-cost-management-mcp-server), configured with credentials for the account you want to report on.
- The [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html). The skill calls `aws sts get-caller-identity` once to confirm the credentials belong to the requested account.
- Python 3. The renderer uses only the standard library, so there is nothing to `pip install`.
- IAM permissions for the credentials:
  - `ce:GetCostAndUsage`
  - `ce:GetSavingsPlansUtilization`
  - `ce:GetReservationUtilization`
  - `cost-optimization-hub:ListRecommendationSummaries`

  Only `ce:GetCostAndUsage` is required. If one of the others is denied, the skill skips that part of the report and notes it in the report.

## Installation

### 1. Install the skill

Clone this repository, then copy the `skills/cost-summary-report` folder into your agent's skills folder. Keep the folder name `cost-summary-report`, because the [Agent Skills spec](https://agentskills.io/specification) requires it to match the `name` field in `SKILL.md`.

```bash
git clone https://github.com/arik-porat/aws-cost-summary-report.git
```

Kiro, available in every workspace:

```bash
mkdir -p ~/.kiro/skills
cp -R aws-cost-summary-report/skills/cost-summary-report ~/.kiro/skills/
```

Claude Code, available in every project:

```bash
mkdir -p ~/.claude/skills
cp -R aws-cost-summary-report/skills/cost-summary-report ~/.claude/skills/
```

To install the skill for one project only, copy the folder into `.kiro/skills/` or `.claude/skills/` inside that project. In Windows PowerShell, use `Copy-Item -Recurse` instead of `cp -R`, and `$HOME` instead of `~`.

To update the skill later, run `git pull` in your clone of this repository and copy the folder again.

### 2. Configure the billing MCP server

Add the server to your agent's MCP configuration. For Kiro, edit `~/.kiro/settings/mcp.json`:

```json
{
  "mcpServers": {
    "awslabs.billing-cost-management-mcp-server": {
      "command": "uvx",
      "args": ["awslabs.billing-cost-management-mcp-server@latest"],
      "env": {
        "FASTMCP_LOG_LEVEL": "ERROR",
        "AWS_PROFILE": "your-aws-profile",
        "AWS_REGION": "us-east-1"
      }
    }
  }
}
```

Set `AWS_PROFILE` to a profile with access to the account you want to report on. The skill reads this value to check that the credentials belong to the account ID you ask about. The [server README](https://github.com/awslabs/mcp/tree/main/src/billing-cost-management-mcp-server) covers Windows, Docker, and other agents.

## Usage

Ask your agent for a report and include the account ID:

> Generate a cost summary report for AWS account 123456789012

The agent then:

1. Checks that the MCP server's credentials belong to that account. If they don't, it stops before running any billing query.
2. Runs the Cost Explorer, Savings Plans, Reserved Instance, and Cost Optimization Hub queries.
3. Writes the results to `report-data.json` and runs `render-report.py`, which produces `account-<ACCOUNT_ID>-cost-report.html` in the current working directory.
4. Opens the report and deletes `report-data.json`.

## Rendering a report manually

You can run the renderer on any data file that follows the schema in Step 6a of [SKILL.md](skills/cost-summary-report/SKILL.md). From the repository root:

```bash
python3 skills/cost-summary-report/render-report.py report-data.json
python3 skills/cost-summary-report/render-report.py report-data.json --output my-report.html
python3 skills/cost-summary-report/render-report.py report-data.json --template my-template.html
```

By default, the renderer uses `report-template.html` from its own folder and writes `account-<account_id>-cost-report.html` to the current directory.

## Repository layout

```
.
├── README.md
├── LICENSE                          # MIT
├── .gitignore                       # Keeps generated reports and report data out of git
├── docs/
│   └── images/                      # Screenshots of a sample report, used in this README
└── skills/
    └── cost-summary-report/         # The skill. Copy this folder into your agent's skills folder.
        ├── SKILL.md                 # Skill definition: frontmatter and the agent's step-by-step instructions
        ├── render-report.py         # Renders the report data (JSON) into HTML. Python 3 standard library only.
        └── report-template.html     # HTML and CSS template for the report
```

Keep `render-report.py` and `report-template.html` in the same folder as `SKILL.md`. The skill runs the renderer from there, and the renderer looks for the template next to itself.

## Customizing

All files are in `skills/cost-summary-report/`.

- **Report appearance**: edit `report-template.html`. The renderer supports `{{ variable }}`, `{% for x in list %}...{% endfor %}`, and `{% if value %}...{% endif %}`. It does not support `{% else %}`, filters, or expressions. Values are inserted without HTML escaping, which is how the `trend` field carries its colored `<span>`.
- **Queries and report content**: edit `SKILL.md`. If you add a field to the report data, add it to the schema in Step 6a and to the template.

## Data handling

Generated reports and `report-data.json` contain the account's billing data. The `.gitignore` excludes both, but check `git status` before you commit if you ran the skill from inside this repository.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
