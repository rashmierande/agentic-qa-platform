"""TestRail adapter implementation."""
import urllib.request
import json
import base64
from typing import List, Optional
from .base import TestManagementAdapter, Run, TestCase, TestResult, Section


class TestRailAdapter(TestManagementAdapter):
    def __init__(self, url: str, user: str, api_key: str, project_id: str, suite_id: str):
        self.url = url.rstrip("/")
        self.project_id = project_id
        self.suite_id = suite_id
        self._auth = base64.b64encode(f"{user}:{api_key}".encode()).decode()

    def _request(self, endpoint: str) -> dict:
        url = f"{self.url}/index.php?/api/v2/{endpoint}"
        req = urllib.request.Request(url)
        req.add_header("Authorization", f"Basic {self._auth}")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())

    def get_active_runs(self) -> List[Run]:
        data = self._request(f"get_runs/{self.project_id}&suite_id={self.suite_id}&is_completed=0")
        runs = data.get("runs", []) if isinstance(data, dict) else data
        return [
            Run(
                id=str(r["id"]),
                name=r.get("name", ""),
                passed_count=r.get("passed_count", 0),
                failed_count=r.get("failed_count", 0),
                blocked_count=r.get("blocked_count", 0),
                untested_count=r.get("untested_count", 0),
                skipped_count=sum(r.get(f"custom_status{i}_count", 0) for i in range(1, 8)),
                created_on=r.get("created_on", 0),
                is_completed=r.get("is_completed", False),
            )
            for r in runs
        ]

    def get_completed_runs(self, since_timestamp: int) -> List[Run]:
        data = self._request(
            f"get_runs/{self.project_id}&suite_id={self.suite_id}&is_completed=1&created_after={since_timestamp}"
        )
        runs = data.get("runs", []) if isinstance(data, dict) else data
        return [
            Run(
                id=str(r["id"]),
                name=r.get("name", ""),
                passed_count=r.get("passed_count", 0),
                failed_count=r.get("failed_count", 0),
                blocked_count=r.get("blocked_count", 0),
                untested_count=r.get("untested_count", 0),
                created_on=r.get("created_on", 0),
                is_completed=True,
            )
            for r in runs
        ]

    def get_failed_results(self, run_id: str, since_timestamp: int) -> List[TestResult]:
        data = self._request(f"get_results_for_run/{run_id}&status_id=5&created_after={since_timestamp}&limit=250")
        results = data.get("results", []) if isinstance(data, dict) else data
        return [
            TestResult(
                id=str(r["id"]),
                test_id=str(r.get("test_id", "")),
                status_id=r.get("status_id", 5),
                comment=r.get("comment", ""),
                created_on=r.get("created_on", 0),
            )
            for r in results
        ]

    def get_test_case(self, case_id: str) -> TestCase:
        data = self._request(f"get_case/{case_id}")
        steps = ""
        if data.get("custom_steps_separated"):
            for i, step in enumerate(data["custom_steps_separated"], 1):
                steps += f"{i}. {step.get('content', '')}\n"
        elif data.get("custom_steps"):
            steps = data["custom_steps"]
        return TestCase(
            id=str(data["id"]),
            title=data.get("title", ""),
            steps=steps,
            expected_result=data.get("custom_expected", ""),
            section_id=str(data.get("section_id", "")),
        )

    def get_test(self, test_id: str) -> dict:
        return self._request(f"get_test/{test_id}")

    def get_attachments(self, result_id: str) -> List[dict]:
        data = self._request(f"get_attachments_for_result/{result_id}")
        return data if isinstance(data, list) else data.get("attachments", [])

    def get_sections(self) -> List[Section]:
        data = self._request(f"get_sections/{self.project_id}&suite_id={self.suite_id}")
        sections = data.get("sections", []) if isinstance(data, dict) else data
        return [
            Section(
                id=str(s["id"]),
                name=s.get("name", ""),
                parent_id=str(s["parent_id"]) if s.get("parent_id") else None,
                depth=s.get("depth", 0),
            )
            for s in sections
        ]

    def get_tests_for_run(self, run_id: str) -> List[dict]:
        data = self._request(f"get_tests/{run_id}")
        return data.get("tests", []) if isinstance(data, dict) else data
