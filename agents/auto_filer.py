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
        title = self._build_crisp_title(case, result, run_metadata)
        labels = [self.config["label"], f"{self.config['label']}-untriage"]
        if is_regression:
            labels.append(f"{self.config['label']}-regression")
        # Add tester label for metrics
        tester = run_metadata.get("tester", "").lower().replace(" ", "-")
        if tester:
            labels.append(f"tester-{tester}")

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

    def _build_crisp_title(self, case, result, run_metadata: dict) -> str:
        """Build a crisp bug title using keyword extraction — no LLM needed."""
        prefix = self.config.get("bug_title_prefix", "[Bug]")
        case_title = self._strip_html(case.title) if hasattr(case, 'title') else str(case.get("title", ""))
        comment = self._strip_html(result.comment if hasattr(result, 'comment') else result.get("comment", ""))

        # Extract area from test case name (e.g., "Complete OOBE - Simple Env" → "Complete OOBE")
        short_case = re.sub(r'\s*\([^)]+\)\s*', ' ', case_title).strip()
        area = short_case.split(" - ")[0].strip() if " - " in short_case else ""
        area_prefix = f"{prefix} {area}: " if area else f"{prefix} "
        max_len = 100 - len(area_prefix)

        # Try to extract failure phrase from actual result
        failure = self._extract_failure_phrase(comment)
        if failure and len(failure) > 10 and failure.lower() not in ("failed", "fail", "no", "n/a"):
            return f"{area_prefix}{failure[:max_len]}"

        # Fallback: use test case name
        return f"{area_prefix}{short_case[:max_len]}"

    @staticmethod
    def _extract_failure_phrase(text: str) -> str:
        """Extract crisp failure phrase using rule-based keyword extraction.

        No LLM required. Uses pattern matching to find subject + failure verb + object,
        strips preamble/filler, and truncates at natural break points.

        Example:
            Input:  "During testing after setup, device did not show the light showing
                     charging status for setup mode to connected mode"
            Output: "Device did not show the light charging status"
        """
        if not text:
            return ""
        sentences = [s.strip() for s in re.split(r'[.\n]', text) if s.strip()]

        fail_keywords = ["error", "fail", "crash", "timeout", "timed out", "unable", "cannot",
                         "can't", "doesn't", "does not", "didn't", "did not", "not working",
                         "stuck", "hang", "freeze", "frozen", "disconnect", "drop", "missing",
                         "broken", "unexpected", "refused", "rejected", "invalid", "null",
                         "blank", "empty", "unresponsive", "no response"]

        # Preamble patterns — short context phrases to strip
        preamble_patterns = [
            r'^(during testing after \w+|during testing|during test|after testing|after setup|when testing|while testing)[,\s]+',
            r'^(i noticed that|i observed that|i found that|i see that|we see that|it seems like|basically|actually|observed that)[,\s]+',
        ]

        # Extraction patterns — ordered by specificity
        extract_patterns = [
            r'(error|Error)\s*(message)?[:\s]+(.+)',
            r'(\w[\w\s\-]*?)\s+(did not|does not|doesn\'t|didn\'t|cannot|can\'t|won\'t|unable to|failed to)\s+(.+)',
            r'(\w[\w\s\-]*?)\s+(crashed|freezes|froze|stuck|hangs|hung|disconnected|dropped|timed out)\s*(.*)',
            r'(no|No)\s+([\w\s\-]+?)(\s+after|\s+during|\s+when|$)',
        ]

        # Filler/redundant words
        filler_starts = {"the ", "a ", "an ", "basically ", "just ", "also ", "still "}
        redundant_words = {"showing", "shown", "basically", "actually", "really", "very"}

        for sentence in sentences:
            lower = sentence.lower()
            if not any(kw in lower for kw in fail_keywords):
                continue

            cleaned = sentence
            for pattern in preamble_patterns:
                cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE).strip()

            for pat in extract_patterns:
                match = re.search(pat, cleaned, re.IGNORECASE)
                if match:
                    groups = [g.strip() for g in match.groups() if g and g.strip()]
                    phrase = " ".join(groups)
                    # Remove redundant words
                    for rw in redundant_words:
                        phrase = re.sub(r'\b' + rw + r'\b', '', phrase, flags=re.IGNORECASE)
                    phrase = re.sub(r'\s+', ' ', phrase).strip()
                    # Strip filler from start
                    for fs in filler_starts:
                        if phrase.lower().startswith(fs):
                            phrase = phrase[len(fs):]
                            break
                    # Smart truncation at natural break points
                    if len(phrase) > 65:
                        stop_words = [' for ', ' or ', ' which ', ' that ', ' to connected', ' to registered']
                        for sw in stop_words:
                            cut = phrase.lower().find(sw, 25)
                            if cut > 25:
                                phrase = phrase[:cut]
                                break
                        if len(phrase) > 65:
                            phrase = phrase[:65].rsplit(" ", 1)[0]
                    if phrase and len(phrase) > 5:
                        return (phrase[0].upper() + phrase[1:]).strip()

            # Fallback: clean sentence with smart trim
            if cleaned:
                cleaned = cleaned[0].upper() + cleaned[1:]
            if len(cleaned) > 65:
                stop_words = [' for ', ' to ', ' from ', ' or ', ' which ', ' that ', ' when ']
                best_cut = len(cleaned)
                for sw in stop_words:
                    cut = cleaned.lower().find(sw, 25)
                    if 25 < cut < best_cut:
                        best_cut = cut
                if best_cut < len(cleaned):
                    cleaned = cleaned[:best_cut]
                else:
                    cleaned = cleaned[:65].rsplit(" ", 1)[0]
            return cleaned.strip()

        # No failure keyword found
        first = sentences[0] if sentences else text[:65]
        if len(first) > 65:
            first = first[:65].rsplit(" ", 1)[0]
        return first.strip()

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
