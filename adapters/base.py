"""Abstract base classes for all adapters."""
from abc import ABC, abstractmethod
from typing import List, Optional
from dataclasses import dataclass


@dataclass
class Run:
    id: str
    name: str
    passed_count: int = 0
    failed_count: int = 0
    blocked_count: int = 0
    untested_count: int = 0
    skipped_count: int = 0
    created_on: int = 0
    is_completed: bool = False


@dataclass
class TestCase:
    id: str
    title: str
    steps: str = ""
    expected_result: str = ""
    section_id: str = ""


@dataclass
class TestResult:
    id: str
    test_id: str
    status_id: int
    comment: str = ""
    created_on: int = 0
    attachments: list = None

    def __post_init__(self):
        if self.attachments is None:
            self.attachments = []


@dataclass
class Section:
    id: str
    name: str
    parent_id: Optional[str] = None
    depth: int = 0


@dataclass
class Issue:
    key: str
    summary: str
    status: str = ""
    priority: str = ""
    assignee: str = ""
    labels: list = None
    created: str = ""

    def __post_init__(self):
        if self.labels is None:
            self.labels = []


@dataclass
class IssueCreate:
    title: str
    description: str
    project: str
    issue_type: str = "Bug"
    priority: str = "Major"
    labels: list = None
    assignee: str = ""
    fix_version: str = ""

    def __post_init__(self):
        if self.labels is None:
            self.labels = []


class TestManagementAdapter(ABC):
    """Interface for test management tools (TestRail, Zephyr, qTest)."""

    @abstractmethod
    def get_active_runs(self) -> List[Run]:
        pass

    @abstractmethod
    def get_failed_results(self, run_id: str, since_timestamp: int) -> List[TestResult]:
        pass

    @abstractmethod
    def get_test_case(self, case_id: str) -> TestCase:
        pass

    @abstractmethod
    def get_test(self, test_id: str) -> dict:
        pass

    @abstractmethod
    def get_attachments(self, result_id: str) -> List[dict]:
        pass

    @abstractmethod
    def get_sections(self) -> List[Section]:
        pass

    @abstractmethod
    def get_tests_for_run(self, run_id: str) -> List[dict]:
        pass


class BugTrackerAdapter(ABC):
    """Interface for bug trackers (JIRA, GitHub Issues, Linear)."""

    @abstractmethod
    def create_issue(self, issue: IssueCreate) -> str:
        pass

    @abstractmethod
    def add_comment(self, issue_id: str, body: str) -> None:
        pass

    @abstractmethod
    def add_attachment(self, issue_id: str, data: bytes, filename: str) -> None:
        pass

    @abstractmethod
    def search(self, query: str, max_results: int = 50) -> List[Issue]:
        pass

    @abstractmethod
    def get_issue(self, issue_id: str) -> Issue:
        pass


class NotificationAdapter(ABC):
    """Interface for chat/notification platforms (Slack, Teams)."""

    @abstractmethod
    def post(self, channel: str, message: str) -> None:
        pass

    @abstractmethod
    def respond(self, response_url: str, message: str) -> None:
        pass


class StateStoreAdapter(ABC):
    """Interface for dedup state storage (DynamoDB, Redis)."""

    @abstractmethod
    def get(self, key: str) -> Optional[dict]:
        pass

    @abstractmethod
    def put(self, key: str, data: dict, ttl_days: int = 30) -> None:
        pass

    @abstractmethod
    def update(self, key: str, data: dict) -> None:
        pass
