"""JIRA adapter implementation."""
import urllib.request
import urllib.parse
import json
import base64
from typing import List, Optional
from .base import BugTrackerAdapter, Issue, IssueCreate


class JiraAdapter(BugTrackerAdapter):
    def __init__(self, url: str, username: str, token: str, project_key: str):
        self.url = url.rstrip("/")
        self.project_key = project_key
        self._auth = base64.b64encode(f"{username}:{token}".encode()).decode()

    def _request(self, endpoint: str, method: str = "GET", data: dict = None) -> dict:
        url = f"{self.url}/rest/api/2/{endpoint}"
        body = json.dumps(data).encode() if data else None
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Authorization", f"Basic {self._auth}")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())

    def create_issue(self, issue: IssueCreate) -> str:
        fields = {
            "project": {"key": issue.project or self.project_key},
            "summary": issue.title,
            "description": issue.description,
            "issuetype": {"name": issue.issue_type},
            "labels": issue.labels or [],
        }
        if issue.priority:
            fields["priority"] = {"name": issue.priority}
        if issue.assignee:
            fields["assignee"] = {"name": issue.assignee}
        if issue.fix_version:
            fields["fixVersions"] = [{"name": issue.fix_version}]

        result = self._request("issue", method="POST", data={"fields": fields})
        return result["key"]

    def add_comment(self, issue_id: str, body: str) -> None:
        self._request(f"issue/{issue_id}/comment", method="POST", data={"body": body})

    def add_attachment(self, issue_id: str, data: bytes, filename: str) -> None:
        url = f"{self.url}/rest/api/2/issue/{issue_id}/attachments"
        boundary = "----FormBoundary7MA4YWxkTrZu0gW"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode() + data + f"\r\n--{boundary}--\r\n".encode()

        req = urllib.request.Request(url, data=body, method="POST")
        req.add_header("Authorization", f"Basic {self._auth}")
        req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
        req.add_header("X-Atlassian-Token", "no-check")
        urllib.request.urlopen(req, timeout=30)

    def search(self, query: str, max_results: int = 50) -> List[Issue]:
        params = urllib.parse.urlencode({
            "jql": query,
            "maxResults": max_results,
            "fields": "summary,status,priority,assignee,created,labels"
        })
        data = self._request(f"search?{params}")
        return [
            Issue(
                key=i["key"],
                summary=i["fields"]["summary"],
                status=i["fields"]["status"]["name"],
                priority=i["fields"].get("priority", {}).get("name", ""),
                assignee=i["fields"].get("assignee", {}).get("displayName", "") if i["fields"].get("assignee") else "",
                labels=i["fields"].get("labels", []),
                created=i["fields"].get("created", ""),
            )
            for i in data.get("issues", [])
        ]

    def get_issue(self, issue_id: str) -> Issue:
        data = self._request(f"issue/{issue_id}")
        fields = data["fields"]
        return Issue(
            key=data["key"],
            summary=fields["summary"],
            status=fields["status"]["name"],
            priority=fields.get("priority", {}).get("name", ""),
            assignee=fields.get("assignee", {}).get("displayName", "") if fields.get("assignee") else "",
            labels=fields.get("labels", []),
            created=fields.get("created", ""),
        )
