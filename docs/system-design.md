# System Design Document — Agentic QA Platform

## Overview

The Agentic QA Platform is an event-driven, serverless system that automates QA operations by integrating test management, bug tracking, and team communication. It follows an **Observe → Decide → Act** pattern, making intelligent decisions about test failures rather than simply moving data between systems.

---

## Design Goals

1. **Zero human effort for routine QA ops** — bug filing, reporting, regression detection
2. **Real-time visibility** — any stakeholder gets answers in seconds, not hours
3. **Intelligent, not just automated** — deduplication, regression detection, trend analysis
4. **Pluggable** — works with any test management + bug tracker + chat tool
5. **Low cost, zero ops** — serverless, no servers to maintain, < $5/month
6. **Non-noisy** — only surfaces information when it's actionable

---

## Core Architecture

### Component Diagram

```
┌────────────────────────────────────────────────────────────────────┐
│                         EVENT SOURCES                                │
│                                                                      │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────────┐  │
│  │  Scheduler   │  │  Chat        │  │  API Gateway             │  │
│  │  (cron/      │  │  (slash      │  │  (HTTP endpoints         │  │
│  │  EventBridge)│  │  commands)   │  │  for webhooks)           │  │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬───────────────┘  │
│         │                  │                      │                   │
└─────────┼──────────────────┼──────────────────────┼──────────────────┘
          │                  │                      │
          ▼                  ▼                      ▼
┌────────────────────────────────────────────────────────────────────┐
│                         AGENT CORE                                   │
│                                                                      │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │                     Router / Dispatcher                       │    │
│  │  - Identifies event type (scheduled, command, webhook)       │    │
│  │  - Routes to appropriate agent                               │    │
│  └──────────┬──────────────────┬───────────────────┬────────────┘    │
│             │                  │                   │                  │
│  ┌──────────▼──────┐ ┌────────▼────────┐ ┌───────▼──────────┐      │
│  │  AUTO-FILER     │ │  REPORTER       │ │  QUERY ENGINE    │      │
│  │  AGENT          │ │  AGENT          │ │  AGENT           │      │
│  │                 │ │                 │ │                  │      │
│  │ • Poll failures │ │ • Daily summary │ │ • Parse query    │      │
│  │ • Read context  │ │ • Weekly report │ │ • Build search   │      │
│  │ • Dedup check   │ │ • Health check  │ │ • Format results │      │
│  │ • File bug      │ │ • Trends        │ │ • Return to user │      │
│  │ • Detect regr.  │ │ • Coverage map  │ │                  │      │
│  │ • Attach files  │ │ • Build scores  │ │                  │      │
│  └──────────┬──────┘ └────────┬────────┘ └───────┬──────────┘      │
│             │                  │                   │                  │
│  ┌──────────▼──────────────────▼───────────────────▼──────────┐      │
│  │                     ADAPTER LAYER                           │      │
│  │                                                             │      │
│  │  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐       │      │
│  │  │TestManagement│ │  BugTracker  │ │ Notification │       │      │
│  │  │   Adapter    │ │   Adapter    │ │   Adapter    │       │      │
│  │  └──────┬───────┘ └──────┬───────┘ └──────┬───────┘       │      │
│  └─────────┼────────────────┼────────────────┼────────────────┘      │
│            │                │                │                        │
└────────────┼────────────────┼────────────────┼────────────────────────┘
             │                │                │
             ▼                ▼                ▼
┌────────────────────────────────────────────────────────────────────┐
│                      EXTERNAL SYSTEMS                                │
│                                                                      │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────┐  │
│  │  TestRail /  │ │  JIRA /      │ │  Slack /     │ │ DynamoDB │  │
│  │  Zephyr /    │ │  GitHub /    │ │  Teams /     │ │ / Redis  │  │
│  │  qTest       │ │  Linear      │ │  Discord     │ │ (state)  │  │
│  └──────────────┘ └──────────────┘ └──────────────┘ └──────────┘  │
│                                                                      │
└────────────────────────────────────────────────────────────────────┘
```

---

## Data Flow

### Flow 1: Auto Bug Filing

```
Timer fires (every 15 min)
    │
    ▼
Agent polls Test Management for new FAIL results
    │
    ▼
For each failure:
    ├── Read test case (steps, expected result)
    ├── Read test result (actual result, attachments, comments)
    ├── Parse environment metadata from run name
    │
    ▼
Dedup check (State Store):
    ├── Key: test_case_id + build_version
    ├── EXISTS? → Add comment to existing bug, update repro rate
    └── NOT EXISTS? → Continue to create
    │
    ▼
Regression check:
    ├── Same test passed on previous build?
    ├── YES → Label as regression
    └── NO → Normal new bug
    │
    ▼
Create bug in Bug Tracker:
    ├── Structured title, steps, expected/actual
    ├── Attach screenshots
    ├── Set labels, priority, assignee
    ├── Store dedup key in State Store
    │
    ▼
Notify team via Chat Platform
```

### Flow 2: Slash Command (Async Pattern)

```
User types /qa-weekly in Slack
    │
    ▼
API Gateway → Lambda (< 3 seconds)
    ├── Return immediate ack: "⏳ Generating..."
    └── Invoke self async with response_url
    │
    ▼
Async Lambda invocation:
    ├── Query Test Management (runs, results)
    ├── Query Bug Tracker (filed bugs, closed bugs)
    ├── Calculate trends, scores, coverage
    ├── Format report
    │
    ▼
POST result to Slack response_url
    (appears as update to original message)
```

### Flow 3: Scheduled Report

```
EventBridge fires at configured time
    │
    ▼
Lambda invoked with rule ARN
    ├── Identify which report (health, execution, weekly, regression)
    ├── Run appropriate agent
    ├── Generate report
    │
    ▼
Post to configured Slack channel via webhook
```

---

## Intelligence Layer

### Deduplication

**Problem:** Multiple testers hit the same bug. Without dedup, you get N duplicate tickets.

**Solution:** 
- Dedup key = `hash(test_case_id + build_version)`
- Stored in DynamoDB with TTL (auto-expire after 30 days)
- On match: add comment with new occurrence, update repro rate
- On no match: create new bug

**Edge cases:**
- Same test, different build → new bug (potentially a regression)
- Same test, same build, different site → comment (additional data point)
- Same test, same build, same tester → update repro rate only

### Regression Detection

**Algorithm:**
1. Test case fails on current build
2. Query: does this test_case_id have a CLOSED bug on a previous build?
3. If yes → this is a regression (was fixed, now broken again)
4. Action: create bug with `regression` label, link to previous bug

**Why this works:** It catches regressions at the test execution level, not the code level. If a test that was previously working now fails, something regressed — regardless of what code change caused it.

### Build Quality Score

**Formula:**
```
score = pass_rate - (failures × 3) - (blocked × 2)
clamped to [0, 100]
```

**Rationale:**
- Pass rate is the base (0-100)
- Each failure subtracts 3 points (failures have high signal)
- Each blocked test subtracts 2 points (indicates environment/dependency issues)
- Clamped so it never goes negative

**Grades:**
- 80-100: 🟢 Good to ship
- 60-79: 🟡 Needs attention
- 40-59: 🟠 Significant issues
- 0-39: 🔴 Not ready

### Week-over-Week Trend

Compares current week (Monday to now) against same period last week:
- Pass rate delta (improving ↑ / declining ↓ / stable →)
- Execution volume delta (more/fewer tests run)
- Bug velocity (new bugs this week vs last)

### Coverage Heatmap

Maps test suite sections to execution status:
- For each top-level section: count total tests vs. executed tests
- Coverage % = executed / total
- Visual bar chart in text: `████████░░ 80%`
- Highlights gaps: sections with < 30% coverage

---

## Async Pattern (Slack Timeout Bypass)

**Problem:** Slack requires a response within 3 seconds. Complex queries (TestRail + JIRA + calculations) take 5-30 seconds.

**Solution:** Lambda self-invocation pattern
1. Receive command from Slack
2. Immediately return `{"text": "⏳ Generating..."}` (< 1 second)
3. Asynchronously invoke same Lambda with `InvocationType='Event'`
4. Async invocation runs the full query
5. Posts result to Slack's `response_url` (valid for 30 minutes)

**Why self-invocation vs. SQS/Step Functions:**
- No additional infrastructure
- Same code, same deployment
- Event payload distinguishes sync vs. async invocation
- Simpler debugging (one Lambda, one log group)

---

## Adapter Interface Design

### Why Adapters?

Different teams use different tools. The core logic (dedup, regression, scoring) doesn't change — only the API calls do.

### Interface Contract

```python
class TestManagementAdapter(ABC):
    """Read test execution data."""
    
    @abstractmethod
    def get_active_runs(self) -> List[Run]:
        """Get all non-completed test runs."""
        
    @abstractmethod
    def get_run_stats(self, run_id: str) -> RunStats:
        """Get pass/fail/blocked counts for a run."""
        
    @abstractmethod
    def get_failed_results(self, run_id: str, since: int) -> List[Result]:
        """Get failed test results since timestamp."""
        
    @abstractmethod
    def get_test_case(self, case_id: str) -> TestCase:
        """Get test case details (steps, expected result)."""
        
    @abstractmethod
    def get_attachments(self, result_id: str) -> List[Attachment]:
        """Get screenshots/files from a test result."""
        
    @abstractmethod
    def get_sections(self) -> List[Section]:
        """Get test suite section hierarchy."""


class BugTrackerAdapter(ABC):
    """Create and query bugs."""
    
    @abstractmethod
    def create_issue(self, issue: IssueCreate) -> str:
        """Create bug, return issue key/ID."""
        
    @abstractmethod
    def add_comment(self, issue_id: str, body: str) -> None:
        """Add comment to existing issue."""
        
    @abstractmethod
    def add_attachment(self, issue_id: str, data: bytes, filename: str) -> None:
        """Attach file to issue."""
        
    @abstractmethod
    def search(self, query: str, max_results: int) -> List[Issue]:
        """Search issues by query string."""


class NotificationAdapter(ABC):
    """Send messages to team."""
    
    @abstractmethod
    def post(self, channel: str, message: str) -> None:
        """Post message to a channel."""
        
    @abstractmethod
    def respond(self, response_url: str, message: str) -> None:
        """Post delayed response (for async commands)."""


class StateStoreAdapter(ABC):
    """Track dedup state."""
    
    @abstractmethod
    def get(self, key: str) -> Optional[dict]:
        """Get item by key."""
        
    @abstractmethod
    def put(self, key: str, data: dict, ttl_days: int = 30) -> None:
        """Store item with optional TTL."""
```

---

## Deployment Architecture

### AWS (Primary)

```
┌─────────────────────────────────────────┐
│  AWS Account                             │
│                                          │
│  ┌──────────────────────────────────┐   │
│  │  API Gateway (HTTP API)           │   │
│  │  Routes: POST /qa-*              │   │
│  └────────────────┬─────────────────┘   │
│                   │                      │
│  ┌────────────────▼─────────────────┐   │
│  │  Lambda Function                  │   │
│  │  Runtime: Python 3.12             │   │
│  │  Memory: 256MB                    │   │
│  │  Timeout: 120s                    │   │
│  └────────────────┬─────────────────┘   │
│                   │                      │
│  ┌────────────────▼─────────────────┐   │
│  │  EventBridge Rules                │   │
│  │  • auto-filer (every 15 min)      │   │
│  │  • daily-health (9 AM)            │   │
│  │  • daily-execution (5 PM)         │   │
│  │  • regression-check (10AM, 4PM)   │   │
│  │  • weekly-summary (Fri 10AM)      │   │
│  └──────────────────────────────────┘   │
│                                          │
│  ┌──────────────────────────────────┐   │
│  │  DynamoDB Table                   │   │
│  │  Key: dedup_key (String)          │   │
│  │  TTL: expires_at                  │   │
│  └──────────────────────────────────┘   │
│                                          │
│  ┌──────────────────────────────────┐   │
│  │  Secrets Manager                  │   │
│  │  • test-mgmt-api-key             │   │
│  │  • bug-tracker-credentials        │   │
│  └──────────────────────────────────┘   │
│                                          │
└──────────────────────────────────────────┘
```

### Alternative: Docker / Self-Hosted

For teams not on AWS, the system can run as a Docker container with cron:

```dockerfile
FROM python:3.12-slim
COPY . /app
WORKDIR /app
# Cron schedules replace EventBridge
COPY crontab /etc/cron.d/qa-agent
CMD ["cron", "-f"]
```

---

## Guardrails & Safety

![Guardrails Decision Tree](images/guardrails-decision-tree.png)

An agentic system that acts autonomously needs boundaries. Without them, you get noise, false actions, and lost trust.

### Operational Guardrails

| Guardrail | Implementation | What It Prevents |
|---|---|---|
| Human-in-the-loop | `untriage` label on all auto-filed bugs | Bugs bypass review |
| No auto-close | Never closes bugs on pass — humans verify | Premature closure of real issues |
| Dedup-first | Check state store before creating | Duplicate ticket spam |
| Alert suppression | Only post regressions when found, skip "all clear" | Channel noise fatigue |
| Bounded scope | Create + comment only; no modify/close/reassign | Overwriting human decisions |
| Rate limiting | 15-min poll intervals, batch processing | API throttling / overwhelm |
| Graceful degradation | Fallback to run-level stats when per-test fails | Broken reports on API errors |
| Provenance marking | Footer: "Auto-filed by QA Bot" | Ambiguity about bug source |

### Independence from Notification Layer

The core autonomous loop (observe → decide → act) does not depend on Slack or any notification platform:

```
Without Slack:
  EventBridge → Lambda → TestRail (read failures)
                       → DynamoDB (dedup check)
                       → JIRA (create bug)
                       → Done.

With Slack:
  Same as above + post notification to channel
  + slash commands for on-demand queries
```

Slack adds visibility and interactivity but is not load-bearing. The system files bugs, deduplicates, and detects regressions regardless of whether anyone is watching.

---

## Security

| Concern | Mitigation |
|---|---|
| API credentials | Secrets Manager / environment variables (never in code) |
| Network access | VPC + PrivateLink for internal tools, NAT for external |
| Least privilege | Read-only for test mgmt, write-only for bug creation |
| Slack commands | No message reading — slash commands only |
| State store | Encrypted at rest (DynamoDB default) |
| Attachments | Streamed, not stored — passed directly from test tool to bug tracker |

---

## Scalability

| Dimension | How It Scales |
|---|---|
| More test runs | Lambda auto-scales per invocation |
| More commands | API Gateway handles thousands of concurrent requests |
| More teams | Deploy separate stack per team (isolated config) |
| More tools | Add adapter, no core changes |
| History growth | DynamoDB TTL auto-expires old dedup records |

---

## Error Handling

| Failure Mode | Behavior |
|---|---|
| Test mgmt API down | Log error, skip this poll cycle, retry next cycle |
| Bug tracker API down | Log error, retry with backoff, notify on repeated failure |
| Dedup store unavailable | Create bug anyway (better duplicate than missed) |
| Slack timeout | Async pattern handles this (immediate ack + delayed response) |
| Lambda timeout | Increase timeout, split into smaller operations |
| Rate limiting | Respect rate limits, add delays between API calls |

---

## Metrics & Observability

Track in CloudWatch / your monitoring tool:
- Bugs auto-filed per day
- Dedup hits (duplicates avoided)
- Regressions detected
- Command usage (which commands, how often)
- API latencies (TestRail, JIRA response times)
- Error rates per adapter

---

## Future Roadmap

| Feature | Description | Complexity |
|---|---|---|
| AI auto-triage | Classify bugs by component, suggest owner | Medium |
| Predictive quality | "This area is degrading" based on trends | Medium |
| Flaky test detection | Tests that flip pass/fail across runs | Low |
| Interactive Slack buttons | Triage from Slack (assign, close, dup) | Medium |
| Dashboard UI | Web interface for visual reports | High |
| Multi-project | Single deployment, multiple team configs | Medium |
| Webhook mode | React to test tool webhooks instead of polling | Low |
