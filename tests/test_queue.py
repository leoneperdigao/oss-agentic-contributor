"""Tests for queue module."""

import tempfile
from pathlib import Path

import pytest

from oss_orchestrator.queue import (
    IssueStatus,
    QueueError,
    QueueItem,
    WorkQueue,
    create_queue_item,
    load_queue,
    save_queue,
)


class TestIssueStatus:
    """Tests for IssueStatus enum."""

    def test_status_values(self):
        """Test status enum values."""
        assert str(IssueStatus.PINNED) == "pinned"
        assert str(IssueStatus.IN_PROGRESS) == "in_progress"
        assert str(IssueStatus.PR_READY) == "pr_ready"
        assert str(IssueStatus.SUBMITTED) == "submitted"
        assert str(IssueStatus.ABANDONED) == "abandoned"


class TestQueueItem:
    """Tests for QueueItem."""

    def test_from_dict(self):
        """Test creating QueueItem from dict."""
        data = {
            "repo_key": "lc",
            "issue_number": 123,
            "title": "Fix bug",
            "url": "https://github.com/owner/repo/issues/123",
            "labels": ["bug", "good first issue"],
            "branch_name": "lc/123-fix-bug",
            "status": "in_progress",
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-02T00:00:00Z",
            "notes": "Working on this",
        }
        item = QueueItem.from_dict(data)

        assert item.repo_key == "lc"
        assert item.issue_number == 123
        assert item.title == "Fix bug"
        assert item.status == IssueStatus.IN_PROGRESS
        assert len(item.labels) == 2
        assert item.notes == "Working on this"

    def test_to_dict(self):
        """Test converting QueueItem to dict."""
        item = QueueItem(
            repo_key="lc",
            issue_number=123,
            title="Fix bug",
            url="https://github.com/owner/repo/issues/123",
            labels=["bug"],
            branch_name="lc/123-fix-bug",
            status=IssueStatus.PINNED,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        data = item.to_dict()

        assert data["repo_key"] == "lc"
        assert data["issue_number"] == 123
        assert data["status"] == "pinned"  # String, not enum

    def test_key_property(self):
        """Test the key property."""
        item = QueueItem(
            repo_key="garak",
            issue_number=456,
            title="Add feature",
            url="",
            labels=[],
            branch_name="",
            status=IssueStatus.PINNED,
            created_at="",
            updated_at="",
        )
        assert item.key == "garak:456"


class TestWorkQueue:
    """Tests for WorkQueue."""

    def test_empty_queue(self):
        """Test empty queue."""
        queue = WorkQueue()
        assert len(queue.items) == 0

    def test_add_item(self):
        """Test adding an item to queue."""
        queue = WorkQueue()
        item = create_queue_item(
            repo_key="lc",
            issue_number=123,
            title="Test",
            url="",
            labels=[],
            branch_name="lc/123-test",
        )
        queue.add(item)

        assert len(queue.items) == 1
        assert queue.get("lc", 123) is not None

    def test_add_duplicate_item(self):
        """Test error when adding duplicate item."""
        queue = WorkQueue()
        item = create_queue_item(
            repo_key="lc",
            issue_number=123,
            title="Test",
            url="",
            labels=[],
            branch_name="lc/123-test",
        )
        queue.add(item)

        with pytest.raises(QueueError, match="already in queue"):
            queue.add(item)

    def test_remove_item(self):
        """Test removing an item from queue."""
        queue = WorkQueue()
        item = create_queue_item(
            repo_key="lc",
            issue_number=123,
            title="Test",
            url="",
            labels=[],
            branch_name="lc/123-test",
        )
        queue.add(item)

        removed = queue.remove("lc", 123)
        assert removed.issue_number == 123
        assert len(queue.items) == 0

    def test_remove_nonexistent_item(self):
        """Test error when removing nonexistent item."""
        queue = WorkQueue()

        with pytest.raises(QueueError, match="not found"):
            queue.remove("lc", 999)

    def test_update_status(self):
        """Test updating item status."""
        queue = WorkQueue()
        item = create_queue_item(
            repo_key="lc",
            issue_number=123,
            title="Test",
            url="",
            labels=[],
            branch_name="lc/123-test",
        )
        queue.add(item)

        updated = queue.update_status("lc", 123, IssueStatus.IN_PROGRESS, "Started work")
        assert updated.status == IssueStatus.IN_PROGRESS
        assert updated.notes == "Started work"

    def test_filter_by_repo(self):
        """Test filtering items by repo."""
        queue = WorkQueue()
        for i in range(3):
            queue.add(
                create_queue_item(
                    repo_key="lc",
                    issue_number=i,
                    title=f"LC Issue {i}",
                    url="",
                    labels=[],
                    branch_name=f"lc/{i}",
                )
            )
        for i in range(2):
            queue.add(
                create_queue_item(
                    repo_key="garak",
                    issue_number=i + 100,
                    title=f"Garak Issue {i}",
                    url="",
                    labels=[],
                    branch_name=f"garak/{i + 100}",
                )
            )

        lc_items = queue.filter_by_repo("lc")
        garak_items = queue.filter_by_repo("garak")

        assert len(lc_items) == 3
        assert len(garak_items) == 2

    def test_filter_by_status(self):
        """Test filtering items by status."""
        queue = WorkQueue()

        item1 = create_queue_item("lc", 1, "Test 1", "", [], "lc/1")
        item2 = create_queue_item("lc", 2, "Test 2", "", [], "lc/2")
        item3 = create_queue_item("lc", 3, "Test 3", "", [], "lc/3")

        queue.add(item1)
        queue.add(item2)
        queue.add(item3)

        queue.update_status("lc", 2, IssueStatus.IN_PROGRESS)
        queue.update_status("lc", 3, IssueStatus.PR_READY)

        pinned = queue.filter_by_status(IssueStatus.PINNED)
        in_progress = queue.filter_by_status(IssueStatus.IN_PROGRESS)

        assert len(pinned) == 1
        assert len(in_progress) == 1

    def test_get_active(self):
        """Test getting active (non-abandoned, non-submitted) items."""
        queue = WorkQueue()

        for i in range(4):
            queue.add(create_queue_item("lc", i, f"Test {i}", "", [], f"lc/{i}"))

        queue.update_status("lc", 1, IssueStatus.ABANDONED)
        queue.update_status("lc", 2, IssueStatus.SUBMITTED)

        active = queue.get_active()
        assert len(active) == 2

    def test_from_dict_and_to_dict(self):
        """Test round-trip serialization."""
        queue = WorkQueue()
        queue.add(create_queue_item("lc", 123, "Test", "url", ["label"], "lc/123"))
        queue.metadata["version"] = "1.0"

        data = queue.to_dict()
        restored = WorkQueue.from_dict(data)

        assert len(restored.items) == 1
        assert restored.items[0].issue_number == 123
        assert restored.metadata.get("version") == "1.0"


class TestQueuePersistence:
    """Tests for queue file persistence."""

    def test_save_and_load_queue(self):
        """Test saving and loading queue from file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            queue_path = Path(tmpdir) / "queue.yaml"

            # Create and save queue
            queue = WorkQueue()
            queue.add(
                create_queue_item(
                    repo_key="lc",
                    issue_number=123,
                    title="Test Issue",
                    url="https://github.com/owner/repo/issues/123",
                    labels=["bug", "help wanted"],
                    branch_name="lc/123-test-issue",
                )
            )
            queue.update_status("lc", 123, IssueStatus.IN_PROGRESS)
            save_queue(queue, queue_path)

            # Load queue
            loaded = load_queue(queue_path)

            assert len(loaded.items) == 1
            item = loaded.items[0]
            assert item.repo_key == "lc"
            assert item.issue_number == 123
            assert item.status == IssueStatus.IN_PROGRESS

    def test_load_nonexistent_queue(self):
        """Test loading from nonexistent file returns empty queue."""
        queue = load_queue(Path("/nonexistent/queue.yaml"))
        assert len(queue.items) == 0

    def test_save_creates_directory(self):
        """Test that save creates parent directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            queue_path = Path(tmpdir) / "nested" / "dir" / "queue.yaml"

            queue = WorkQueue()
            save_queue(queue, queue_path)

            assert queue_path.exists()


class TestCreateQueueItem:
    """Tests for create_queue_item helper function."""

    def test_creates_item_with_timestamps(self):
        """Test that timestamps are set."""
        item = create_queue_item(
            repo_key="lc",
            issue_number=123,
            title="Test",
            url="",
            labels=[],
            branch_name="lc/123",
        )

        assert item.created_at != ""
        assert item.updated_at != ""
        assert item.status == IssueStatus.PINNED

    def test_creates_item_with_all_fields(self):
        """Test creating item with all fields."""
        item = create_queue_item(
            repo_key="garak",
            issue_number=456,
            title="Add new probe",
            url="https://github.com/NVIDIA/garak/issues/456",
            labels=["enhancement", "good first issue"],
            branch_name="garak/456-add-new-probe",
        )

        assert item.repo_key == "garak"
        assert item.issue_number == 456
        assert item.title == "Add new probe"
        assert "enhancement" in item.labels
        assert item.branch_name == "garak/456-add-new-probe"
