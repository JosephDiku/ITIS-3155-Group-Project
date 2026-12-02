"""HTTP endpoint tests for the sandwiches router using TestClient.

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
    from ..controllers import sandwiches as sandwich_controller
    from ..dependencies.database import get_db
    from ..main import app

# Shared test client targeting the full FastAPI application and /sandwiches router.
client = TestClient(app)


def make_sandwich(**overrides):
    """Build a lightweight sandwich stand-in with sensible defaults."""
    data = {
        "id": 1,
        "sandwich_name": "BLT",
        "price": Decimal("7.99"),
        "calories": 450,
        "ingredients": "Bacon, lettuce, tomato, bread",
        "recipes": [],
        "order_details": [],
        "ratings": [],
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


def test_read_all_sandwiches(db_session):
    """Verify `GET /sandwiches/` returns mocked sandwiches from `.all()`."""
    db_session.query.return_value.all.return_value = [
        make_sandwich(id=1, sandwich_name="BLT", price=Decimal("7.99"), calories=450),
        make_sandwich(id=2, sandwich_name="Veggie", price=Decimal("6.50"), calories=380),
    ]

    response = client.get("/sandwiches/")

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_read_one_sandwich_returns_200(db_session):
    """Verify `GET /sandwiches/{id}` returns a single matching sandwich."""
    db_session.query.return_value.filter.return_value.first.return_value = make_sandwich(
        id=1,
        sandwich_name="BLT",
        price=Decimal("7.99"),
        calories=450,
    )

    response = client.get("/sandwiches/1")

    assert response.status_code == 200
    assert response.json()["sandwich_name"] == "BLT"


def test_create_sandwich(db_session, monkeypatch):
    """Verify `POST /sandwiches/` creates a sandwich and persists via `db_session`."""
    created = make_sandwich(id=10)

    # Patch model construction so attributes set by the controller land on `created`.
    def fake_sandwich(**kwargs):
        for key, value in kwargs.items():
            setattr(created, key, value)
        return created

    monkeypatch.setattr(sandwich_controller.model, "Sandwich", fake_sandwich)

    payload = {
        "sandwich_name": "Club",
        "price": "8.99",
        "calories": 540,
        "ingredients": "Turkey, ham, bacon, mayo, bread",
    }
    response = client.post("/sandwiches/", json=payload)

    assert response.status_code == 200
    assert response.json()["id"] == 10
    assert response.json()["sandwich_name"] == "Club"
    db_session.add.assert_called_once_with(created)
    db_session.commit.assert_called_once()
    db_session.refresh.assert_called_once_with(created)


def test_update_sandwich(db_session):
    """Verify `PUT /sandwiches/{id}` updates an existing sandwich and commits."""
    existing = make_sandwich(id=1, price=Decimal("7.99"))
    db_session.query.return_value.filter.return_value.first.return_value = existing

    # Apply any deferred price update when commit runs.
    def fake_commit():
        if getattr(existing, "_pending_price", None) is not None:
            existing.price = existing._pending_price

    db_session.commit.side_effect = fake_commit

    response = client.put("/sandwiches/1", json={"price": "8.49"})

    assert response.status_code == 200
    db_session.commit.assert_called_once()


def test_delete_sandwich(db_session):
    """Verify `DELETE /sandwiches/{id}` deletes an existing sandwich and commits."""
    existing = make_sandwich(id=1)
    filtered_query = db_session.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/sandwiches/1")

    assert response.status_code == 204
    filtered_query.delete.assert_called_once()
    db_session.commit.assert_called_once()


@pytest.mark.parametrize("sandwich_id", [1, 42, 100])
def test_get_sandwich_missing_returns_404(db_session, sandwich_id):
    """Verify `GET /sandwiches/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/sandwiches/{sandwich_id}")

    assert response.status_code == 404

def test_read_all_sandwiches_low_calorie(db_session):
    """Verify `GET /sandwiches/?calorie_type= low calorie` filters via `.filter().all()`."""
    db_session.query.return_value.filter.return_value.all.return_value = [
        make_sandwich(id=2, sandwich_name="Veggie", price=Decimal("6.50"), calories=380),
    ]

    response = client.get("/sandwiches/", params={"calorie_type": "low calorie"})

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["sandwich_name"] == "Veggie"
    db_session.query.return_value.filter.assert_called_once()


def test_read_all_sandwiches_non_low_calorie_including_boundary(db_session):
    """Verify `GET /sandwiches/?calorie_type= non low calorie` includes items at or above threshold."""
    db_session.query.return_value.filter.return_value.all.return_value = [
        make_sandwich(id=1, sandwich_name="BLT", price=Decimal("7.99"), calories=500),
        make_sandwich(id=3, sandwich_name="Club", price=Decimal("8.99"), calories=650),
    ]

    response = client.get("/sandwiches/", params={"calorie_type": "non low calorie"})

    assert response.status_code == 200
    assert [item["sandwich_name"] for item in response.json()] == ["BLT", "Club"]
    db_session.query.return_value.filter.assert_called_once()