"""HTTP endpoint tests for the recipes router using TestClient.

Uses TestClient(app) and overrides get_db with a mocker.Mock() session
while guarding model_loader.index and database.engine at import time so
tests run without a live MySQL connection.
"""

from decimal import Decimal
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
    from ..controllers import recipes as recipe_controller
    from ..dependencies.database import get_db
    from ..main import app

# Shared test client targeting the full FastAPI application and /recipes router.
client = TestClient(app)


def make_sandwich_obj(**overrides):
    """Build a lightweight sandwich stand-in with sensible defaults."""
    data = {
        "id": 1,
        "sandwich_name": "BLT",
        "price": Decimal("7.99"),
        "calories": 450,
        "ingredients": "Bacon, lettuce, tomato, bread",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def make_resource_obj(**overrides):
    """Build a lightweight resource stand-in with sensible defaults."""
    data = {
        "id": 1,
        "item": "Bacon",
        "amount": 50,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def make_recipe(**overrides):
    """Build a lightweight recipe stand-in with sensible defaults."""
    data = {
        "id": 1,
        "sandwich_id": 1,
        "resource_id": 1,
        "amount": 2,
        "sandwich": make_sandwich_obj(),
        "resource": make_resource_obj(),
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


def test_read_all_recipes(db_session):
    """Verify `GET /recipes/` returns mocked recipe records from `.all()`."""
    db_session.query.return_value.all.return_value = [
        make_recipe(id=1, sandwich_id=1, resource_id=1, amount=2),
        make_recipe(
            id=2,
            sandwich_id=1,
            resource_id=2,
            amount=4,
            resource=make_resource_obj(id=2, item="Lettuce", amount=30),
        ),
    ]

    response = client.get("/recipes/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["id"] == 1
    assert response.json()[0]["amount"] == 2


def test_read_one_recipe_returns_200(db_session):
    """Verify `GET /recipes/{id}` returns a single matching recipe record."""
    db_session.query.return_value.filter.return_value.first.return_value = make_recipe(
        id=1,
        sandwich_id=1,
        resource_id=1,
        amount=2,
    )

    response = client.get("/recipes/1")

    assert response.status_code == 200
    assert response.json()["id"] == 1
    assert response.json()["sandwich_id"] == 1
    assert response.json()["resource_id"] == 1
    assert response.json()["amount"] == 2


def test_create_recipe(db_session, monkeypatch):
    """Verify `POST /recipes/` creates a recipe record and persists via `db_session`."""
    created = make_recipe(id=10, sandwich_id=1, resource_id=1, amount=3)

    # Patch model construction so attributes set by the controller land on `created`.
    def fake_recipe(**kwargs):
        for key, value in kwargs.items():
            setattr(created, key, value)
        return created

    monkeypatch.setattr(recipe_controller.model, "Recipe", fake_recipe)

    payload = {
        "sandwich_id": 1,
        "resource_id": 1,
        "amount": 3,
    }
    response = client.post("/recipes/", json=payload)

    assert response.status_code == 200
    assert response.json()["id"] == 10
    assert response.json()["amount"] == 3
    db_session.add.assert_called_once()
    db_session.commit.assert_called_once()
    db_session.refresh.assert_called_once()


def test_update_recipe(db_session):
    """Verify `PUT /recipes/{id}` updates an existing recipe and commits."""
    existing = make_recipe(id=1, sandwich_id=1, resource_id=1, amount=2)
    db_session.query.return_value.filter.return_value.first.return_value = existing

    response = client.put("/recipes/1", json={"amount": 5})

    assert response.status_code == 200
    db_session.commit.assert_called_once()


def test_delete_recipe(db_session):
    """Verify `DELETE /recipes/{id}` removes an existing recipe and commits."""
    existing = make_recipe(id=1)
    filtered_query = db_session.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/recipes/1")

    assert response.status_code in (200, 204)
    db_session.commit.assert_called_once()


@pytest.mark.parametrize("recipe_id", [1, 42, 100])
def test_get_recipe_missing_returns_404(db_session, recipe_id):
    """Verify `GET /recipes/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/recipes/{recipe_id}")

    assert response.status_code == 404