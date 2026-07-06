"""Auto-Filer Agent — observes test failures, decides new/dup/regression, files bugs."""
import re
import hashlib
from typing import Optional
from adapters.base import TestManagementAdapter, BugTrackerAdapter, NotificationAdapter, StateStoreAdapter, IssueCreate


class AutoFilerAgent:
    def __init__(
        self,
        test_mgmt: TestManagementAdapter,
        bug_tracker: BugTrackerAdapter,
        notifier: NotificationAdapter,
        state_store: StateStoreAdapter,
        config: dict,
    ):
        self.test_mgmt = test_mgmt
        self.bug_tracker = bug_tracker
        self.notifier = notifier
        self.state_store = state_store
        self.config = config

    def run(self, since_timestamp: int) -> dict:
        """Main execution loop. Returns summary of actions taken."""
        stats = {"new_bugs": 0, "duplicates": 0, "regressions": 0, "errors": 0}

        runs = self.test_mgmt.get_active_runs()
        for run in runs:
            failures = self.test_mgmt.get_failed_results(run.id, since_timestamp)
            run_metadata = self._parse_run_name(run.name)

            for result in failures:
                try:
                    action = self._process_failure(result, run, run_metadata)
                    stats[action] += 1
                except Exception as e:
                    print(f"Error processing failure {result.id}: {e}")
                    stats["errors"] += 1

        return stats

    def _process_failure(self, result, run, run_metadata: dict) -> str:
        """Process a single failure. Returns action taken."""
        test = self.test_mgmt.get_test(result.test_id)
        case_id = str(test.get("case_id", ""))
        build = run_metadata.get("build", "unknown")

        # Dedup check
        dedup_key = self._make_dedup_key(case_id, build)
        existing = self.state_store.get(dedup_key)

        if existing:
            self._handle_duplicate(existing, result, run_metadata)
            return "duplicates"

        # Regression check
        is_regression = self._check_regression(case_id, build)

        # Create bug
        issue_key = self._create_bug(result, test, run, run_metadata, is_regression)

        # Store dedup
        self.state_store.put(dedup_key, {
            "jira_key": issue_key,
            "case_id": case_id,
            "build": build,
            "occurrences": 1,
        })

        # Notify
        label = "REGRESSION" if is_regression else "New bug"
        self.notifier.post(
            "reports",
            f"{'🔄' if is_regression else '🐛'} {label}: {issue_key} — {test.get('title', '')} ({run_metadata.get('site', '')})"
        )

        return "regressions" if is_regression else "new_bugs"

    def _handle_duplicate(self, existing: dict, result, run_metadata: dict) -> None:
        """Add comment to existing bug for duplicate occurrence."""
        issue_key = existing["jira_key"]
        occurrences = existing.get("occurrences", 1) + 1
        comment = (
            f"Additional occurrence #{occurrences}\n"
            f"Tester: {run_metadata.get('tester', 'Unknown')}\n"
            f"Site: {run_metadata.get('site', 'Unknown')}\n"
            f"Comment: {result.comment[:200] if result.comment else 'No details'}"
        )
        self.bug_tracker.add_comment(issue_key, comment)
        self.state_store.update(existing["dedup_key"] if "dedup_key" in existing else self._make_dedup_key(existing["case_id"], existing["build"]), {
            "occurrences": occurrences,
        })

    def _check_regression(self, case_id: str, current_build: str) -> bool:
        """Check if this test passed on previous builds but fails now."""
        query = (
            f'project={self.config["project_key"]} AND type=Bug '
            f'AND labels={self.config["label"]} AND status IN (Done,Closed) '
            f'AND summary ~ "C{case_id}"'
        )
        closed_bugs = self.bug_tracker.search(query, max_results=5)
        return len(closed_bugs) > 0

    def _create_bug(self, result, test: dict, run, run_metadata: dict, is_regression: bool) -> str:
        """Create structured bug in bug tracker."""
        case = self.test_mgmt.get_test_case(str(test.get("case_id", "")))
        prefix = self.config.get("bug_title_prefix", "[Bug]")
        title = f"{prefix} {case.title}"
        labels = [self.config["label"], f"{self.config['label']}-untriage"]
        if is_regression:
            labels.append(f"{self.config['label']}-regression")

        description = self._build_description(case, result, run, run_metadata)

        issue = IssueCreate(
            title=title,
            description=description,
            project=self.config["project_key"],
            priority="Major",
            labels=labels,
            assignee=self.config.get("default_assignee", ""),
            fix_version=run_metadata.get("build", ""),
        )
        issue_key = self.bug_tracker.create_issue(issue)

        # Attach screenshots
        try:
            attachments = self.test_mgmt.get_attachments(result.id)
            for att in attachments:
                if att.get("data"):
                    self.bug_tracker.add_attachment(issue_key, att["data"], att.get("filename", "screenshot.png"))
        except Exception:
            pass

        return issue_key

    def _build_description(self, case, result, run, run_metadata: dict) -> str:
        """Build structured bug description."""
        desc = f"*Build:* {run_metadata.get('build', 'N/A')}\n"
        desc += f"*Site:* {run_metadata.get('site', 'N/A')}\n"
        desc += f"*Tester:* {run_metadata.get('tester', 'N/A')}\n\n"
        desc += "---\n\n"
        if case.steps:
            desc += f"*Steps to Reproduce:*\n{case.steps}\n\n"
        if case.expected_result:
            desc += f"*Expected Result:*\n{case.expected_result}\n\n"
        if result.comment:
            desc += f"*Actual Result:*\n{self._strip_html(result.comment)}\n\n"
        desc += "---\n_Auto-filed by Agentic QA Platform_"
        return desc

    @staticmethod
    def _parse_run_name(name: str) -> dict:
        """Extract metadata from run name like [Build:1.0.26][Tester:Alice][Site:NYC]."""
        fields = {}
        matches = re.findall(r'\[(\w+):([^\]]+)\]', name)
        for key, value in matches:
            fields[key.lower()] = value.strip()
        return fields

    @staticmethod
    def _make_dedup_key(case_id: str, build: str) -> str:
        return hashlib.md5(f"{case_id}:{build}".encode()).hexdigest()

    @staticmethod
    def _strip_html(text: str) -> str:
        return re.sub(r'<[^>]+>', '', text).strip()
