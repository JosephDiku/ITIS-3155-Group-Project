"""HTTP endpoint tests for the resources router using TestClient.

Uses TestClient(app) and overrides get_db with a mocker.Mock() session
while guarding model_loader.index and database.engine at import time so
tests run without a live MySQL connection.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
import pytest

from ..dependencies import database
from ..models import model_loader

# Guard import-time table creation so collection does not require live MySQL.
with (
    patch.object(model_loader, "index"),
    patch.object(database, "engine", MagicMock()),
):
    from ..controllers import resources as resource_controller
    from ..dependencies.database import get_db
    from ..main import app

# Shared test client targeting the full FastAPI application and /resources router.
client = TestClient(app)


def make_resource(**overrides):
    """Build a lightweight resource stand-in with sensible defaults."""
    data = {
        "id": 1,
        "item": "Flour",
        "amount": 50,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


@pytest.fixture
def db_session(mocker):
    """Provide a `mocker.Mock()` DB session and override `get_db` for each test."""
    session = mocker.Mock()
    app.dependency_overrides[get_db] = lambda: session
    yield session
    # Clear overrides after each test to keep dependency state isolated.
    app.dependency_overrides.clear()


def test_read_all_resources(db_session):
    """Verify `GET /resources/` returns mocked resource records from `.all()`."""
    db_session.query.return_value.all.return_value = [
        make_resource(id=1, item="Flour", amount=50),
        make_resource(id=2, item="Bacon", amount=25),
    ]

    response = client.get("/resources/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0] == {"id": 1, "item": "Flour", "amount": 50}


def test_read_one_resource_returns_200(db_session):
    """Verify `GET /resources/{id}` returns a single matching resource record."""
    db_session.query.return_value.filter.return_value.first.return_value = make_resource(
        id=1,
        item="Flour",
        amount=50,
    )

    response = client.get("/resources/1")

    assert response.status_code == 200
    assert response.json() == {"id": 1, "item": "Flour", "amount": 50}


def test_create_resource(db_session, monkeypatch):
    """Verify `POST /resources/` creates a resource record and persists via `db_session`."""
    created = make_resource(id=10, item="Turkey", amount=30)

    # Patch model construction so attributes set by the controller land on `created`.
    def fake_resource(**kwargs):
        for key, value in kwargs.items():
            setattr(created, key, value)
        return created

    if hasattr(resource_controller.model, "Resource"):
        monkeypatch.setattr(resource_controller.model, "Resource", fake_resource)

    payload = {
        "item": "Turkey",
        "amount": 30,
    }
    response = client.post("/resources/", json=payload)

    assert response.status_code == 200
    assert response.json() == {"id": 10, "item": "Turkey", "amount": 30}
    db_session.add.assert_called_once()
    db_session.commit.assert_called_once()
    db_session.refresh.assert_called_once()


def test_update_resource(db_session):
    """Verify `PUT /resources/{id}` updates an existing resource and commits."""
    existing = make_resource(id=1, item="Flour", amount=50)
    db_session.query.return_value.filter.return_value.first.return_value = existing

    response = client.put("/resources/1", json={"amount": 75})

    assert response.status_code == 200
    db_session.commit.assert_called_once()


def test_delete_resource(db_session):
    """Verify `DELETE /resources/{id}` removes an existing resource and commits."""
    existing = make_resource(id=1, item="Flour", amount=50)
    filtered_query = db_session.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/resources/1")

    assert response.status_code in (200, 204)
    db_session.commit.assert_called_once()


@pytest.mark.parametrize("resource_id", [1, 42, 100])
def test_get_resource_missing_returns_404(db_session, resource_id):
    """Verify `GET /resources/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/resources/{resource_id}")

    assert response.status_code == 404