# Agentic QA Platform

An intelligent, event-driven QA automation system that **observes** test results, **decides** what action to take, and **acts** autonomously — filing bugs, detecting regressions, generating reports, and providing real-time visibility to stakeholders.

## What It Does

| Capability | Description |
|---|---|
| **Auto Bug Filing** | Test fails → structured bug created in seconds with steps, screenshots, repro rate |
| **Deduplication** | Same failure on same build? Adds a comment, not a duplicate ticket |
| **Regression Detection** | Test passed last build, fails this build? Labeled as regression automatically |
| **Real-Time Queries** | Slack commands for instant bug status, triage reports, health checks |
| **Daily Summaries** | Auto-posted execution progress — who tested, what passed/failed |
| **Weekly Reports** | Full rollup — per-tester, per-site, trends, regressions, repeated failures |
| **Coverage Heatmap** | Which test areas are well-covered vs. untested gaps |
| **Build Quality Score** | Single number per build combining pass rate, failures, blockers |

## How It Works

![Hero Flow](docs/images/hero-flow.png)

## Architecture

![Architecture](docs/images/architecture.png)

## Key Design Decisions

| Decision | Why |
|---|---|
| **Serverless (Lambda)** | Zero maintenance, pay-per-use, auto-scaling |
| **Event-driven polling** | No webhook dependencies on test management tools |
| **Async Slack responses** | Bypasses 3-second timeout for complex queries |
| **Pluggable adapters** | Swap TestRail for Zephyr, JIRA for GitHub Issues |
| **DynamoDB for state** | Fast dedup lookups, serverless, zero ops |
| **Observe → Decide → Act** | Not just data movement — intelligent judgment calls |

## Quick Start

### Prerequisites
- AWS Account (or any cloud with serverless functions)
- Test management tool (TestRail, Zephyr, qTest)
- Bug tracker (JIRA, GitHub Issues, Linear)
- Chat platform (Slack, Teams)

### Deploy

```bash
# Clone
git clone https://github.com/yourusername/agentic-qa-platform.git
cd agentic-qa-platform

# Configure
cp examples/config.example.json config.json
# Edit config.json with your API keys and project IDs

# Deploy (Terraform)
cd infra/terraform
terraform init
terraform apply

# Or deploy manually
zip -r function.zip agents/ adapters/
aws lambda update-function-code --function-name qa-agent --zip-file fileb://function.zip
```

### Configuration

```json
{
  "test_management": {
    "provider": "testrail",
    "url": "https://your-instance.testrail.net",
    "project_id": "1",
    "suite_id": "1"
  },
  "bug_tracker": {
    "provider": "jira",
    "url": "https://your-instance.atlassian.net",
    "project_key": "PROJ"
  },
  "notifications": {
    "provider": "slack",
    "channels": {
      "bugs": "https://hooks.slack.com/services/...",
      "reports": "https://hooks.slack.com/services/..."
    }
  },
  "schedules": {
    "auto_filer_minutes": 15,
    "daily_health_utc": "16:00",
    "daily_execution_utc": "00:00",
    "weekly_report_day": "friday",
    "weekly_report_utc": "17:00"
  }
}
```

## Works Without Slack

The notification layer (Slack/Teams) is **optional**. The core system — auto-filing, deduplication, regression detection, reporting — runs autonomously on a schedule. It doesn't depend on a chat platform.

| Mode | What You Get |
|---|---|
| **Full (with Slack)** | Auto-filing + slash commands + scheduled reports to channel |
| **Headless (no Slack)** | Auto-filing + dedup + regression detection + logs only |
| **Reports only** | Disable auto-filing, keep scheduled reports to channel or email |

To run without Slack, simply omit the `notifications` section in your config. The auto-filer polls, files bugs, tracks dedup — all without notifying anyone. Add notifications later when you're ready.

## Slash Commands (Optional — requires Slack/Teams)

| Command | What It Does |
|---|---|
| `/qa-bugs [filter]` | Query bugs by component, priority, assignee, time |
| `/qa-health` | Daily health snapshot — priorities, trends, alerts |
| `/qa-triage` | Full triage report — meeting-ready |
| `/qa-execution` | Real-time test execution status |
| `/qa-weekly` | Weekly summary with trends |
| `/qa-coverage` | Coverage heatmap — gaps and areas needing attention |
| `/qa-regressions` | Regression detection report |

## Agents

### Auto-Filer Agent
Polls test management tool for new failures. For each failure:
1. Reads test case (steps, expected result)
2. Reads test result (actual result, attachments)
3. Checks dedup store (same test + same build = already filed?)
4. Detects regression (passed last build, fails this build?)
5. Creates structured bug with full context
6. Notifies team

### Reporter Agent
Generates summaries at configurable intervals:
- **Daily execution**: pass/fail counts, per-tester, bugs filed
- **Weekly rollup**: trends, per-site, build quality scores, coverage
- **Regression alerts**: only when regressions detected (not noisy)

### Coverage Agent
Analyzes test suite sections vs. execution data:
- Which areas have high execution coverage?
- Which areas are untested or under-tested?
- Visual heatmap with progress bars

## Adapters

Adapters are pluggable. Implement the interface for your tools:

```python
# adapters/test_management.py
class TestManagementAdapter:
    def get_active_runs(self) -> list: ...
    def get_failed_results(self, run_id, since_timestamp) -> list: ...
    def get_test_case(self, case_id) -> dict: ...
    def get_sections(self) -> list: ...

# adapters/bug_tracker.py
class BugTrackerAdapter:
    def create_issue(self, title, description, labels, priority) -> str: ...
    def add_comment(self, issue_id, comment) -> None: ...
    def search_issues(self, query) -> list: ...
    def add_attachment(self, issue_id, file_data, filename) -> None: ...

# adapters/notifications.py
class NotificationAdapter:
    def post_message(self, channel, message) -> None: ...
    def post_to_response_url(self, url, message) -> None: ...
```

### Available Adapters

| System | Adapter | Status |
|---|---|---|
| TestRail | `adapters/testrail.py` | ✅ Complete |
| JIRA | `adapters/jira.py` | ✅ Complete |
| Slack | `adapters/slack.py` | ✅ Complete |
| GitHub Issues | `adapters/github_issues.py` | 📝 Planned |
| Zephyr | `adapters/zephyr.py` | 📝 Planned |
| Linear | `adapters/linear.py` | 📝 Planned |
| Microsoft Teams | `adapters/teams.py` | 📝 Planned |

## Guardrails

Autonomous systems need boundaries. Here's what keeps this from going wrong:

| Guardrail | What It Prevents |
|---|---|
| **Untriaged label on all auto-filed bugs** | System files, humans validate. No bug bypasses triage. |
| **No auto-close on pass** | A single pass after failures could be a fluke. Humans decide when fixed. |
| **Deduplication** | Same failure × 5 testers = 1 bug with 5 data points, not 5 tickets. |
| **Regression-only alerts** | Only posts when regressions found. Silence = everything is fine. |
| **Bounded write access** | Can only create bugs and add comments. Cannot modify, close, or reassign. |
| **Rate limiting** | Polls every 15 min in batches. Won't overwhelm the bug tracker. |
| **Graceful degradation** | API down? Falls back to available data. Never a broken report. |
| **Transparency** | Every auto-filed bug marked as bot-created. Clear provenance. |

**Principle:** Automate the routine, guard against edge cases, keep humans in control of judgment calls.

## Intelligence — What Makes It "Agentic"

![Observe Decide Act](docs/images/observe-decide-act.png)

| Simple Automation | Agentic QA Platform |
|---|---|
| "If fail → create ticket" | Analyzes failure context, deduplicates, detects regressions, calculates repro rate |
| Fixed rules only | Natural language queries translated to structured searches |
| Single output | Context-aware outputs (daily, weekly, triage, coverage) |
| Manual trigger | Proactive monitoring + on-demand queries |
| Reactive | Predictive (repeated failures, trend detection) |
| Single system | Cross-system integration with intelligent routing |

## Cost

Running on AWS serverless:

| Component | Monthly Cost |
|---|---|
| Lambda | < $1 |
| API Gateway | < $1 |
| DynamoDB | < $1 |
| EventBridge | < $1 |
| Secrets Manager | < $1 |
| **Total** | **< $5/month** |

*Note: VPC endpoints add ~$28/month if your bug tracker requires private network access.*

## Results (Production Use)

| Metric | Before | After |
|---|---|---|
| Bug filing time | 10-15 min per failure | 0 (automatic) |
| Missed failures | Common | Zero |
| Status interruptions | 10-15/week | 0 (self-service) |
| Weekly report compilation | 1-2 hours | Automatic |
| Regression detection | Days/weeks | Minutes |
| Duplicate bugs | Common | Eliminated |

**ROI: < $5/month cost → 8-10 hours/week saved**

## Contributing

PRs welcome! See [CONTRIBUTING.md](docs/CONTRIBUTING.md) for guidelines.

Key areas for contribution:
- New adapters (Zephyr, GitHub Issues, Linear, Teams)
- AI-powered classification (auto-triage, severity prediction)
- Additional report types
- Dashboard UI

## License

MIT License — see [LICENSE](LICENSE)
