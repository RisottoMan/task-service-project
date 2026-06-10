import pytest
from pydantic import ValidationError

from app.core.enums import TaskPriority, TaskStatus
from app.schemas.task import TaskCreateRequest, TaskFilterParams


class TestTaskCreateRequest:
    def test_valid_request(self):
        req = TaskCreateRequest(
            title="My Task",
            description="Some description",
            priority=TaskPriority.HIGH,
        )
        assert req.title == "My Task"
        assert req.priority == TaskPriority.HIGH

    def test_default_priority_is_medium(self):
        req = TaskCreateRequest(title="Default")
        assert req.priority == TaskPriority.MEDIUM

    def test_empty_title_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskCreateRequest(title="")
        assert "title" in str(exc_info.value)

    def test_blank_title_raises(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(title="   ")

    def test_title_is_stripped(self):
        req = TaskCreateRequest(title="  trimmed  ")
        assert req.title == "trimmed"

    def test_title_too_long_raises(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(title="x" * 256)

    def test_description_too_long_raises(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(title="ok", description="x" * 5001)

    def test_invalid_priority_raises(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(title="ok", priority="CRITICAL")

    def test_optional_description(self):
        req = TaskCreateRequest(title="No desc")
        assert req.description is None


class TestTaskFilterParams:
    def test_defaults(self):
        f = TaskFilterParams()
        assert f.page == 1
        assert f.page_size == 20
        assert f.status is None
        assert f.priority is None

    def test_page_must_be_positive(self):
        with pytest.raises(ValidationError):
            TaskFilterParams(page=0)

    def test_page_size_max(self):
        with pytest.raises(ValidationError):
            TaskFilterParams(page_size=101)

    def test_page_size_min(self):
        with pytest.raises(ValidationError):
            TaskFilterParams(page_size=0)

    def test_valid_filters(self):
        f = TaskFilterParams(
            status=TaskStatus.COMPLETED,
            priority=TaskPriority.HIGH,
            page=2,
            page_size=50,
        )
        assert f.status == TaskStatus.COMPLETED
        assert f.priority == TaskPriority.HIGH


class TestTaskStatusEnum:
    @pytest.mark.parametrize(
        "status,expected",
        [
            (TaskStatus.COMPLETED, True),
            (TaskStatus.FAILED, True),
            (TaskStatus.CANCELLED, True),
            (TaskStatus.NEW, False),
            (TaskStatus.PENDING, False),
            (TaskStatus.IN_PROGRESS, False),
        ],
    )
    def test_is_terminal(self, status, expected):
        assert status.is_terminal == expected

    @pytest.mark.parametrize(
        "status,expected",
        [
            (TaskStatus.NEW, True),
            (TaskStatus.PENDING, True),
            (TaskStatus.IN_PROGRESS, False),
            (TaskStatus.COMPLETED, False),
            (TaskStatus.FAILED, False),
            (TaskStatus.CANCELLED, False),
        ],
    )
    def test_is_cancellable(self, status, expected):
        assert status.is_cancellable == expected


class TestTaskPriorityEnum:
    def test_routing_keys(self):
        assert TaskPriority.HIGH.routing_key == "task.high"
        assert TaskPriority.MEDIUM.routing_key == "task.medium"
        assert TaskPriority.LOW.routing_key == "task.low"

    def test_queue_names_are_distinct(self):
        names = {p.queue_name for p in TaskPriority}
        assert len(names) == 3
