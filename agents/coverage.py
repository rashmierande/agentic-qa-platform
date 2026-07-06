"""Coverage Agent — generates test coverage heatmap across test areas."""
from adapters.base import TestManagementAdapter


class CoverageAgent:
    def __init__(self, test_mgmt: TestManagementAdapter):
        self.test_mgmt = test_mgmt

    def heatmap(self) -> str:
        """Generate coverage heatmap showing execution coverage by test area."""
        msg = "*🗺️ TEST COVERAGE HEATMAP*\n\n"

        sections = self.test_mgmt.get_sections()
        if not sections:
            return msg + "No test sections found."

        runs = self.test_mgmt.get_active_runs()
        if not runs:
            return msg + "No active test runs."

        # Build section hierarchy
        section_lookup = {s.id: s for s in sections}
        top_sections = {s.id: s.name for s in sections if s.parent_id is None or s.depth == 0}

        # Map tests to top-level sections
        section_stats = {}
        for run in runs[:5]:
            tests = self.test_mgmt.get_tests_for_run(run.id)
            for test in tests:
                section_id = str(test.get("section_id", ""))
                status_id = test.get("status_id", 3)

                # Find top-level parent
                top_id = section_id
                depth = 0
                while top_id and top_id not in top_sections and depth < 10:
                    parent = section_lookup.get(top_id)
                    if parent and parent.parent_id:
                        top_id = parent.parent_id
                    else:
                        break
                    depth += 1

                section_name = top_sections.get(top_id, section_lookup.get(section_id, None))
                if section_name and hasattr(section_name, "name"):
                    section_name = section_name.name
                elif not section_name:
                    section_name = "Other"

                if section_name not in section_stats:
                    section_stats[section_name] = {"total": 0, "passed": 0, "failed": 0, "blocked": 0, "untested": 0}
                section_stats[section_name]["total"] += 1
                if status_id == 1:
                    section_stats[section_name]["passed"] += 1
                elif status_id == 5:
                    section_stats[section_name]["failed"] += 1
                elif status_id == 2:
                    section_stats[section_name]["blocked"] += 1
                elif status_id == 3:
                    section_stats[section_name]["untested"] += 1

        if not section_stats:
            return msg + "No test data found in active runs."

        # Sort by coverage (lowest first)
        sorted_sections = sorted(
            section_stats.items(),
            key=lambda x: (x[1]["passed"] + x[1]["failed"] + x[1]["blocked"]) / max(x[1]["total"], 1)
        )

        total_tests = sum(s["total"] for _, s in sorted_sections)
        total_executed = sum(s["passed"] + s["failed"] + s["blocked"] for _, s in sorted_sections)
        overall_coverage = round(total_executed / max(total_tests, 1) * 100)
        msg += f"*Overall Coverage:* {total_executed}/{total_tests} tests executed ({overall_coverage}%)\n\n"

        # Visual heatmap
        msg += "*By Test Area:*\n"
        for name, stats in sorted_sections:
            executed = stats["passed"] + stats["failed"] + stats["blocked"]
            coverage = round(executed / max(stats["total"], 1) * 100)
            pass_rate = round(stats["passed"] / max(executed, 1) * 100) if executed > 0 else 0

            filled = round(coverage / 10)
            bar = "█" * filled + "░" * (10 - filled)

            if coverage >= 80:
                emoji = "🟢"
            elif coverage >= 50:
                emoji = "🟡"
            elif coverage > 0:
                emoji = "🟠"
            else:
                emoji = "🔴"

            msg += f"  {emoji} *{name}*\n"
            msg += f"     {bar} {coverage}% covered ({executed}/{stats['total']})"
            if executed > 0:
                msg += f" | Pass: {pass_rate}%"
            msg += "\n"

        # Low coverage warnings
        low_coverage = [
            name for name, stats in sorted_sections
            if (stats["passed"] + stats["failed"] + stats["blocked"]) / max(stats["total"], 1) < 0.3
            and stats["total"] >= 3
        ]
        if low_coverage:
            msg += f"\n*⚠️ Low Coverage Areas (< 30% executed):*\n"
            for name in low_coverage:
                stats = section_stats[name]
                msg += f"  • {name} — {stats['untested']} tests still untested\n"

        return msg
