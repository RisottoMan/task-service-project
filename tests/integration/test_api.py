import pytest
from httpx import AsyncClient

from app.core.enums import TaskPriority, TaskStatus


class TestCreateTaskEndpoint:
    @pytest.mark.asyncio
    async def test_create_task_returns_201(self, async_client: AsyncClient):
        response = await async_client.post(
            "/api/v1/tasks",
            json={"title": "Integration Test Task", "priority": "HIGH"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Integration Test Task"
        assert data["priority"] == "HIGH"
        assert data["status"] == "PENDING"
        assert "id" in data
        assert "created_at" in data

    @pytest.mark.asyncio
    async def test_create_task_default_priority(self, async_client: AsyncClient):
        response = await async_client.post(
            "/api/v1/tasks",
            json={"title": "Default Priority Task"},
        )
        assert response.status_code == 201
        assert response.json()["priority"] == "MEDIUM"

    @pytest.mark.asyncio
    async def test_create_task_empty_title_returns_422(self, async_client: AsyncClient):
        response = await async_client.post(
            "/api/v1/tasks",
            json={"title": ""},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_task_invalid_priority_returns_422(
        self, async_client: AsyncClient
    ):
        response = await async_client.post(
            "/api/v1/tasks",
            json={"title": "Bad Priority", "priority": "CRITICAL"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_task_missing_title_returns_422(
        self, async_client: AsyncClient
    ):
        response = await async_client.post("/api/v1/tasks", json={})
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_task_publishes_to_queue(
        self, async_client: AsyncClient, mock_publisher
    ):
        await async_client.post(
            "/api/v1/tasks",
            json={"title": "Queue Test", "priority": "LOW"},
        )
        mock_publisher.publish.assert_awaited_once()
        msg = mock_publisher.publish.call_args[0][0]
        assert msg.priority == TaskPriority.LOW


class TestGetTaskEndpoint:
    @pytest.mark.asyncio
    async def test_get_existing_task(self, async_client: AsyncClient):
        create_resp = await async_client.post(
            "/api/v1/tasks", json={"title": "Findable Task"}
        )
        task_id = create_resp.json()["id"]

        get_resp = await async_client.get(f"/api/v1/tasks/{task_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["id"] == task_id

    @pytest.mark.asyncio
    async def test_get_nonexistent_task_returns_404(self, async_client: AsyncClient):
        response = await async_client.get(
            "/api/v1/tasks/00000000-0000-0000-0000-000000000000"
        )
        assert response.status_code == 404
        assert response.json()["error_code"] == "TASK_NOT_FOUND"


class TestListTasksEndpoint:
    @pytest.mark.asyncio
    async def test_list_tasks_empty(self, async_client: AsyncClient):
        response = await async_client.get("/api/v1/tasks")
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["pagination"]["total"] == 0

    @pytest.mark.asyncio
    async def test_list_tasks_returns_created(self, async_client: AsyncClient):
        await async_client.post("/api/v1/tasks", json={"title": "Task A"})
        await async_client.post("/api/v1/tasks", json={"title": "Task B"})

        response = await async_client.get("/api/v1/tasks")
        assert response.status_code == 200
        data = response.json()
        assert data["pagination"]["total"] == 2
        assert len(data["items"]) == 2

    @pytest.mark.asyncio
    async def test_list_tasks_filter_by_priority(self, async_client: AsyncClient):
        await async_client.post(
            "/api/v1/tasks", json={"title": "High", "priority": "HIGH"}
        )
        await async_client.post(
            "/api/v1/tasks", json={"title": "Low", "priority": "LOW"}
        )

        response = await async_client.get("/api/v1/tasks?priority=HIGH")
        assert response.status_code == 200
        data = response.json()
        assert data["pagination"]["total"] == 1
        assert data["items"][0]["priority"] == "HIGH"

    @pytest.mark.asyncio
    async def test_list_tasks_pagination(self, async_client: AsyncClient):
        for i in range(5):
            await async_client.post("/api/v1/tasks", json={"title": f"Task {i}"})

        response = await async_client.get("/api/v1/tasks?pageSize=2&page=1")
        data = response.json()
        assert len(data["items"]) == 2
        assert data["pagination"]["total"] == 5
        assert data["pagination"]["total_pages"] == 3


class TestCancelTaskEndpoint:
    @pytest.mark.asyncio
    async def test_cancel_new_task(self, async_client: AsyncClient):
        create_resp = await async_client.post(
            "/api/v1/tasks", json={"title": "To Cancel"}
        )
        task_id = create_resp.json()["id"]

        cancel_resp = await async_client.delete(f"/api/v1/tasks/{task_id}")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "CANCELLED"

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_task_returns_404(self, async_client: AsyncClient):
        response = await async_client.delete(
            "/api/v1/tasks/00000000-0000-0000-0000-000000000000"
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_cancel_twice_returns_409(self, async_client: AsyncClient):
        create_resp = await async_client.post(
            "/api/v1/tasks", json={"title": "Cancel Twice"}
        )
        task_id = create_resp.json()["id"]

        await async_client.delete(f"/api/v1/tasks/{task_id}")
        second_cancel = await async_client.delete(f"/api/v1/tasks/{task_id}")
        assert second_cancel.status_code == 409


class TestGetTaskStatusEndpoint:
    @pytest.mark.asyncio
    async def test_get_status(self, async_client: AsyncClient):
        create_resp = await async_client.post(
            "/api/v1/tasks", json={"title": "Status Test"}
        )
        task_id = create_resp.json()["id"]

        status_resp = await async_client.get(f"/api/v1/tasks/{task_id}/status")
        assert status_resp.status_code == 200
        data = status_resp.json()
        assert data["id"] == task_id
        assert "status" in data

    @pytest.mark.asyncio
    async def test_get_status_nonexistent_returns_404(self, async_client: AsyncClient):
        response = await async_client.get(
            "/api/v1/tasks/00000000-0000-0000-0000-000000000000/status"
        )
        assert response.status_code == 404


class TestHealthEndpoint:
    @pytest.mark.asyncio
    async def test_health_check(self, async_client: AsyncClient):
        response = await async_client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"