"""HTTP endpoint tests for the ratings router using TestClient.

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
    from ..controllers import ratings as rating_controller
    from ..dependencies.database import get_db
    from ..main import app

# Shared test client targeting the full FastAPI application and /ratings router.
client = TestClient(app)


def make_rating(**overrides):
    """Build a lightweight rating stand-in with sensible defaults."""
    data = {
        "id": 1,
        "customer_id": 1,
        "sandwich_id": 1,
        "score": 5,
        "review_text": "Great sandwich",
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


def test_read_all_ratings(db_session):
    """Verify `GET /ratings/` returns mocked rating records from `.all()`."""
    db_session.query.return_value.all.return_value = [
        make_rating(id=1, customer_id=1, sandwich_id=1, score=5, review_text="Great sandwich"),
        make_rating(id=2, customer_id=2, sandwich_id=1, score=4, review_text=None),
    ]

    response = client.get("/ratings/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0] == {
        "id": 1,
        "customer_id": 1,
        "sandwich_id": 1,
        "score": 5,
        "review_text": "Great sandwich",
    }


def test_read_one_rating_returns_200(db_session):
    """Verify `GET /ratings/{id}` returns a single matching rating record."""
    db_session.query.return_value.filter.return_value.first.return_value = make_rating(
        id=1,
        customer_id=1,
        sandwich_id=1,
        score=5,
        review_text="Great sandwich",
    )

    response = client.get("/ratings/1")

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "customer_id": 1,
        "sandwich_id": 1,
        "score": 5,
        "review_text": "Great sandwich",
    }


def test_create_rating(db_session, monkeypatch):
    """Verify `POST /ratings/` creates a rating record and commits via `db_session`."""
    created = make_rating(
        id=10,
        customer_id=3,
        sandwich_id=2,
        score=5,
        review_text="Fresh ingredients",
    )

    # Patch model construction so attributes set by the controller land on `created`.
    def fake_rating(**kwargs):
        for key, value in kwargs.items():
            setattr(created, key, value)
        return created

    if hasattr(rating_controller.model, "Rating"):
        monkeypatch.setattr(rating_controller.model, "Rating", fake_rating)

    payload = {
        "customer_id": 3,
        "sandwich_id": 2,
        "score": 5,
        "review_text": "Fresh ingredients",
    }
    response = client.post("/ratings/", json=payload)

    assert response.status_code == 200
    assert response.json() == {
        "id": 10,
        "customer_id": 3,
        "sandwich_id": 2,
        "score": 5,
        "review_text": "Fresh ingredients",
    }
    db_session.add.assert_called_once()
    db_session.commit.assert_called_once()
    db_session.refresh.assert_called_once()


def test_update_rating(db_session):
    """Verify `PUT /ratings/{id}` updates an existing rating and commits."""
    existing = make_rating(id=1, customer_id=1, sandwich_id=1, score=5, review_text="Great sandwich")
    db_session.query.return_value.filter.return_value.first.return_value = existing

    response = client.put("/ratings/1", json={"score": 4, "review_text": "Still very good"})

    assert response.status_code == 200
    db_session.commit.assert_called_once()


def test_delete_rating(db_session):
    """Verify `DELETE /ratings/{id}` removes an existing rating and commits."""
    existing = make_rating(id=1)
    filtered_query = db_session.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/ratings/1")

    assert response.status_code in (200, 204)
    db_session.commit.assert_called_once()


@pytest.mark.parametrize("rating_id", [1, 42, 100])
def test_get_rating_missing_returns_404(db_session, rating_id):
    """Verify `GET /ratings/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/ratings/{rating_id}")

    assert response.status_code == 404