"""Reporter Agent — generates daily/weekly summaries, build scores, trends."""
import re
from datetime import datetime, timezone, timedelta
from typing import List
from adapters.base import TestManagementAdapter, BugTrackerAdapter


class ReporterAgent:
    def __init__(self, test_mgmt: TestManagementAdapter, bug_tracker: BugTrackerAdapter, config: dict):
        self.test_mgmt = test_mgmt
        self.bug_tracker = bug_tracker
        self.config = config

    def daily_execution(self) -> str:
        """Daily execution summary — current run status + bugs filed today."""
        now = datetime.now(timezone.utc)
        msg = f"*🧪 TEST EXECUTION SUMMARY — {now.strftime('%B %d, %Y')}*\n\n"

        runs = self.test_mgmt.get_active_runs()
        if not runs:
            return msg + "No active test runs found."

        total_passed = total_failed = total_blocked = total_skipped = total_untested = 0
        run_details = []

        for run in runs:
            total_passed += run.passed_count
            total_failed += run.failed_count
            total_blocked += run.blocked_count
            total_untested += run.untested_count
            total_skipped += run.skipped_count
            total = run.passed_count + run.failed_count + run.blocked_count + run.untested_count + run.skipped_count

            if total > 0:
                rate = round(run.passed_count / max(run.passed_count + run.failed_count + run.blocked_count, 1) * 100)
                metadata = self._parse_run_name(run.name)
                emoji = "🟢" if rate >= 90 else "🟡" if rate >= 70 else "🔴"
                run_details.append({
                    "tester": metadata.get("tester", "Unknown"),
                    "site": metadata.get("site", "Unknown"),
                    "build": metadata.get("build", "N/A"),
                    "passed": run.passed_count,
                    "failed": run.failed_count,
                    "blocked": run.blocked_count,
                    "rate": rate,
                    "emoji": emoji,
                    "run_id": run.id,
                })

        total_executed = total_passed + total_failed + total_blocked
        overall_rate = round(total_passed / max(total_executed, 1) * 100)

        builds = set(r["build"] for r in run_details if r["build"] != "N/A")
        msg += f"*Build(s):* {', '.join(builds) if builds else 'N/A'}\n"
        msg += f"*Active Runs:* {len(runs)}\n\n"
        msg += f"*Overall:*\n"
        msg += f"  ✅ Passed: {total_passed}\n"
        msg += f"  ❌ Failed: {total_failed}\n"
        msg += f"  🚫 Blocked: {total_blocked}\n"
        if total_skipped > 0:
            msg += f"  ⏭️ Skipped: {total_skipped}\n"
        msg += f"  ⬜ Untested: {total_untested}\n"
        msg += f"  *Pass Rate: {overall_rate}%*\n\n"

        if run_details:
            msg += "*By Run:*\n"
            for r in sorted(run_details, key=lambda x: x["passed"] + x["failed"], reverse=True):
                msg += f"  {r['emoji']} *{r['tester']} @ {r['site']}*\n"
                msg += f"     Pass: {r['passed']} Fail: {r['failed']} Blocked: {r['blocked']} | Rate: {r['rate']}%\n"
            msg += "\n"

        if total_untested > 0:
            msg += f"*⚠️ {total_untested} tests still untested across all runs*\n"

        # Bugs filed today
        bugs = self.bug_tracker.search(
            f'project={self.config["project_key"]} AND type=Bug AND labels={self.config["label"]} AND created>="-1d"',
            max_results=20,
        )
        if bugs:
            msg += f"\n*🐛 Bugs Filed ({len(bugs)}):*\n"
            for issue in bugs:
                summary = issue.summary[:55]
                if len(issue.summary) > 55:
                    summary = summary.rsplit(" ", 1)[0] + "…"
                msg += f"  • {issue.key} — {summary} [{issue.priority}, {issue.status}]\n"

        return msg

    def weekly_summary(self) -> str:
        """Weekly summary with trends, build scores, per-site/tester breakdown."""
        now = datetime.now(timezone.utc)
        days_since_monday = now.weekday()
        week_start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days_since_monday)
        week_start_ts = int(week_start.timestamp())
        week_start_str = week_start.strftime("%Y-%m-%d")

        msg = f"*📊 WEEKLY QA REPORT — {week_start.strftime('%B %d')} to {now.strftime('%B %d, %Y')}*\n\n"

        runs = self.test_mgmt.get_active_runs()
        total_passed = total_failed = total_blocked = total_skipped = total_untested = 0
        by_tester = {}
        by_site = {}
        by_build = {}
        builds_seen = set()
        run_count = 0

        for run in runs:
            if run.created_on < week_start_ts:
                continue
            run_count += 1
            metadata = self._parse_run_name(run.name)
            build = metadata.get("build", "N/A")
            tester = metadata.get("tester", "Unknown")
            site = metadata.get("site", "Unknown")
            if build != "N/A":
                builds_seen.add(build)

            total_passed += run.passed_count
            total_failed += run.failed_count
            total_blocked += run.blocked_count
            total_skipped += run.skipped_count
            total_untested += run.untested_count

            # Per tester
            if tester not in by_tester:
                by_tester[tester] = {"passed": 0, "failed": 0, "blocked": 0, "runs": 0}
            by_tester[tester]["passed"] += run.passed_count
            by_tester[tester]["failed"] += run.failed_count
            by_tester[tester]["blocked"] += run.blocked_count
            by_tester[tester]["runs"] += 1

            # Per site
            if site not in by_site:
                by_site[site] = {"passed": 0, "failed": 0, "blocked": 0}
            by_site[site]["passed"] += run.passed_count
            by_site[site]["failed"] += run.failed_count
            by_site[site]["blocked"] += run.blocked_count

            # Per build
            if build != "N/A":
                if build not in by_build:
                    by_build[build] = {"passed": 0, "failed": 0, "blocked": 0}
                by_build[build]["passed"] += run.passed_count
                by_build[build]["failed"] += run.failed_count
                by_build[build]["blocked"] += run.blocked_count

        total_executed = total_passed + total_failed + total_blocked
        overall_rate = round(total_passed / max(total_executed, 1) * 100)

        # Header
        msg += f"*Builds Tested:* {', '.join(sorted(builds_seen)) if builds_seen else 'N/A'}\n"
        msg += f"*Sites:* {len(by_site)} | *Testers:* {len(by_tester)}\n"
        msg += f"*Test Runs:* {run_count}\n"
        msg += f"*Total Tests Executed:* {total_executed}\n\n"

        # Overall
        msg += f"*Overall Results:*\n"
        msg += f"  ✅ Passed: {total_passed}\n"
        msg += f"  ❌ Failed: {total_failed}\n"
        msg += f"  🚫 Blocked: {total_blocked}\n"
        if total_skipped > 0:
            msg += f"  ⏭️ Skipped: {total_skipped}\n"
        msg += f"  ⬜ Untested: {total_untested}\n"
        msg += f"  *Pass Rate: {overall_rate}%*\n\n"

        # Build quality scores
        if by_build:
            msg += "*🏗️ Build Quality Score:*\n"
            for build, stats in sorted(by_build.items()):
                score = self._calculate_build_score(stats)
                grade = "🟢" if score >= 80 else "🟡" if score >= 60 else "🟠" if score >= 40 else "🔴"
                b_rate = round(stats["passed"] / max(stats["passed"] + stats["failed"] + stats["blocked"], 1) * 100)
                msg += f"  {grade} *{build}* — Score: {score}/100 (Pass: {b_rate}%, Fails: {stats['failed']})\n"
            msg += "\n"

        # Per tester
        if by_tester:
            msg += "*By Tester:*\n"
            for tester, stats in sorted(by_tester.items(), key=lambda x: x[1]["passed"] + x[1]["failed"], reverse=True):
                t_total = stats["passed"] + stats["failed"] + stats["blocked"]
                t_rate = round(stats["passed"] / max(t_total, 1) * 100)
                run_word = "run" if stats["runs"] == 1 else "runs"
                msg += f"  • *{tester}* — {stats['runs']} {run_word}, {t_total} tests, {t_rate}% pass rate\n"
            msg += "\n"

        # Per site
        if by_site:
            msg += f"*By Site ({len(by_site)}):*\n"
            for site, stats in sorted(by_site.items(), key=lambda x: x[1]["passed"] + x[1]["failed"], reverse=True):
                s_total = stats["passed"] + stats["failed"] + stats["blocked"]
                s_rate = round(stats["passed"] / max(s_total, 1) * 100)
                emoji = "🟢" if s_rate >= 90 else "🟡" if s_rate >= 70 else "🔴"
                msg += f"  {emoji} *{site}* — {s_total} tests, {s_rate}% pass rate\n"
            msg += "\n"

        return msg

    def build_quality_score(self, build: str) -> dict:
        """Calculate quality score for a specific build."""
        runs = self.test_mgmt.get_active_runs()
        stats = {"passed": 0, "failed": 0, "blocked": 0}
        for run in runs:
            metadata = self._parse_run_name(run.name)
            if metadata.get("build") == build:
                stats["passed"] += run.passed_count
                stats["failed"] += run.failed_count
                stats["blocked"] += run.blocked_count
        score = self._calculate_build_score(stats)
        return {"build": build, "score": score, **stats}

    @staticmethod
    def _calculate_build_score(stats: dict) -> int:
        total = stats["passed"] + stats["failed"] + stats["blocked"]
        if total == 0:
            return 0
        pass_rate = round(stats["passed"] / total * 100)
        fail_penalty = min(stats["failed"] * 3, 30)
        block_penalty = min(stats["blocked"] * 2, 20)
        return max(0, min(100, pass_rate - fail_penalty - block_penalty))

    @staticmethod
    def _parse_run_name(name: str) -> dict:
        fields = {}
        matches = re.findall(r'\[(\w+):([^\]]+)\]', name)
        for key, value in matches:
            fields[key.lower()] = value.strip()
        return fields
