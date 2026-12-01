"""HTTP endpoint tests for the promotions router using TestClient.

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
    from ..controllers import promotions as promotion_controller
    from ..dependencies.database import get_db
    from ..main import app

# Shared test client targeting the full FastAPI application and /promotions router.
client = TestClient(app)


def make_promotion(**overrides):
    """Build a lightweight promotion stand-in with sensible defaults."""
    data = {
        "id": 1,
        "promo_code": "SAVE10",
        "expiration_date": "2026-12-31",
        "discount": 10.0,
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


def test_read_all_promotions(db_session):
    """Verify `GET /promotions/` returns mocked promotions from `.all()`."""
    db_session.query.return_value.all.return_value = [
        make_promotion(id=1, promo_code="SAVE10", expiration_date="2026-12-31", discount=10.0),
        make_promotion(id=2, promo_code="HALFOFF", expiration_date="2026-11-30", discount=50.0),
    ]

    response = client.get("/promotions/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0] == {
        "id": 1,
        "promo_code": "SAVE10",
        "expiration_date": "2026-12-31",
        "discount": 10.0,
    }


def test_read_one_promotion_returns_200(db_session):
    """Verify `GET /promotions/{id}` returns a single matching promotion."""
    db_session.query.return_value.filter.return_value.first.return_value = make_promotion(
        id=1,
        promo_code="SAVE10",
        expiration_date="2026-12-31",
        discount=10.0,
    )

    response = client.get("/promotions/1")

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "promo_code": "SAVE10",
        "expiration_date": "2026-12-31",
        "discount": 10.0,
    }


def test_create_promotion(db_session, monkeypatch):
    """Verify `POST /promotions/` creates a promotion and persists via `db_session`."""
    created = make_promotion(
        id=10,
        promo_code="LUNCH20",
        expiration_date="2026-12-15",
        discount=20.0,
    )

    # Patch model construction so attributes set by the controller land on `created`.
    def fake_promotion(**kwargs):
        for key, value in kwargs.items():
            setattr(created, key, value)
        return created

    if hasattr(promotion_controller.model, "Promotion"):
        monkeypatch.setattr(promotion_controller.model, "Promotion", fake_promotion)

    payload = {
        "promo_code": "LUNCH20",
        "expiration_date": "2026-12-15",
        "discount": 20.0,
    }
    response = client.post("/promotions/", json=payload)

    assert response.status_code == 200
    assert response.json() == {
        "id": 10,
        "promo_code": "LUNCH20",
        "expiration_date": "2026-12-15",
        "discount": 20.0,
    }
    db_session.add.assert_called_once()
    db_session.commit.assert_called_once()
    db_session.refresh.assert_called_once()


def test_update_promotion(db_session):
    """Verify `PUT /promotions/{id}` updates an existing promotion and commits."""
    existing = make_promotion(id=1, promo_code="SAVE10", expiration_date="2026-12-31", discount=10.0)
    db_session.query.return_value.filter.return_value.first.return_value = existing

    response = client.put("/promotions/1", json={"discount": 15.0})

    assert response.status_code == 200
    db_session.commit.assert_called_once()


def test_delete_promotion(db_session):
    """Verify `DELETE /promotions/{id}` removes an existing promotion and commits."""
    existing = make_promotion(id=1)
    filtered_query = db_session.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/promotions/1")

    assert response.status_code in (200, 204)
    db_session.commit.assert_called_once()


@pytest.mark.parametrize("promo_id", [1, 42, 100])
def test_get_promotion_missing_returns_404(db_session, promo_id):
    """Verify `GET /promotions/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/promotions/{promo_id}")

    assert response.status_code == 404


def test_update_promotion_missing_returns_404(db_session):
    """Verify `PUT /promotions/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.put("/promotions/999", json={"discount": 15.0})

    assert response.status_code == 404


def test_delete_promotion_missing_returns_404(db_session):
    """Verify `DELETE /promotions/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.delete("/promotions/999")

    assert response.status_code == 404
