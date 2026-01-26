"""
Work queue management for OSS Orchestrator.

Manages a local queue of pinned issues and their status.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import yaml

from .utils import log_debug, now_iso


class QueueError(Exception):
    """Raised when a queue operation fails."""

    pass


class IssueStatus(str, Enum):
    """Status of an issue in the work queue."""

    PINNED = "pinned"  # Issue added to queue, not yet started
    IN_PROGRESS = "in_progress"  # Working on the issue
    CHECKS_PASSED = "checks_passed"  # All checks passed
    PR_READY = "pr_ready"  # PR artifacts generated
    SUBMITTED = "submitted"  # PR manually submitted
    ABANDONED = "abandoned"  # Work abandoned

    def __str__(self) -> str:
        return self.value


@dataclass
class QueueItem:
    """An item in the work queue."""

    repo_key: str
    issue_number: int
    title: str
    url: str
    labels: list[str]
    branch_name: str
    status: IssueStatus
    created_at: str
    updated_at: str
    notes: str = ""
    pr_url: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QueueItem:
        """Create QueueItem from dictionary."""
        return cls(
            repo_key=data["repo_key"],
            issue_number=data["issue_number"],
            title=data.get("title", ""),
            url=data.get("url", ""),
            labels=data.get("labels", []),
            branch_name=data.get("branch_name", ""),
            status=IssueStatus(data.get("status", "pinned")),
            created_at=data.get("created_at", now_iso()),
            updated_at=data.get("updated_at", now_iso()),
            notes=data.get("notes", ""),
            pr_url=data.get("pr_url"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for YAML serialization."""
        result = asdict(self)
        result["status"] = str(self.status)
        return result

    @property
    def key(self) -> str:
        """Unique key for this queue item."""
        return f"{self.repo_key}:{self.issue_number}"


@dataclass
class WorkQueue:
    """The work queue containing pinned issues."""

    items: list[QueueItem] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkQueue:
        """Create WorkQueue from dictionary."""
        items = [QueueItem.from_dict(item) for item in data.get("items", [])]
        metadata = data.get("metadata", {})
        return cls(items=items, metadata=metadata)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for YAML serialization."""
        return {
            "metadata": self.metadata,
            "items": [item.to_dict() for item in self.items],
        }

    def get(self, repo_key: str, issue_number: int) -> QueueItem | None:
        """Get an item from the queue by repo key and issue number."""
        for item in self.items:
            if item.repo_key == repo_key and item.issue_number == issue_number:
                return item
        return None

    def add(self, item: QueueItem) -> None:
        """Add an item to the queue."""
        existing = self.get(item.repo_key, item.issue_number)
        if existing:
            raise QueueError(
                f"Issue {item.repo_key}:{item.issue_number} already in queue "
                f"(status: {existing.status})"
            )
        self.items.append(item)

    def remove(self, repo_key: str, issue_number: int) -> QueueItem:
        """Remove an item from the queue."""
        for i, item in enumerate(self.items):
            if item.repo_key == repo_key and item.issue_number == issue_number:
                return self.items.pop(i)
        raise QueueError(f"Issue {repo_key}:{issue_number} not found in queue")

    def update_status(
        self,
        repo_key: str,
        issue_number: int,
        status: IssueStatus,
        notes: str | None = None,
    ) -> QueueItem:
        """Update the status of an item in the queue."""
        item = self.get(repo_key, issue_number)
        if not item:
            raise QueueError(f"Issue {repo_key}:{issue_number} not found in queue")

        item.status = status
        item.updated_at = now_iso()
        if notes is not None:
            item.notes = notes

        return item

    def filter_by_repo(self, repo_key: str) -> list[QueueItem]:
        """Get all items for a specific repository."""
        return [item for item in self.items if item.repo_key == repo_key]

    def filter_by_status(self, status: IssueStatus) -> list[QueueItem]:
        """Get all items with a specific status."""
        return [item for item in self.items if item.status == status]

    def get_active(self) -> list[QueueItem]:
        """Get all items that are not abandoned or submitted."""
        inactive = {IssueStatus.ABANDONED, IssueStatus.SUBMITTED}
        return [item for item in self.items if item.status not in inactive]


def load_queue(path: Path) -> WorkQueue:
    """
    Load the work queue from a YAML file.

    Args:
        path: Path to the queue file.

    Returns:
        WorkQueue object.
    """
    if not path.exists():
        log_debug("Queue file does not exist: %s", path)
        return WorkQueue()

    try:
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        return WorkQueue.from_dict(data)
    except yaml.YAMLError as e:
        raise QueueError(f"Invalid YAML in queue file: {e}")


def save_queue(queue: WorkQueue, path: Path) -> None:
    """
    Save the work queue to a YAML file.

    Args:
        queue: WorkQueue to save.
        path: Path to the queue file.
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w") as f:
        yaml.safe_dump(
            queue.to_dict(),
            f,
            default_flow_style=False,
            sort_keys=False,
            allow_unicode=True,
        )

    log_debug("Saved queue to %s", path)


def create_queue_item(
    repo_key: str,
    issue_number: int,
    title: str,
    url: str,
    labels: list[str],
    branch_name: str,
) -> QueueItem:
    """
    Create a new queue item.

    Args:
        repo_key: Repository key.
        issue_number: Issue number.
        title: Issue title.
        url: Issue URL.
        labels: Issue labels.
        branch_name: Local branch name for this issue.

    Returns:
        New QueueItem.
    """
    now = now_iso()
    return QueueItem(
        repo_key=repo_key,
        issue_number=issue_number,
        title=title,
        url=url,
        labels=labels,
        branch_name=branch_name,
        status=IssueStatus.PINNED,
        created_at=now,
        updated_at=now,
    )
