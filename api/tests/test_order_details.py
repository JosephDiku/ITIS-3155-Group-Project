"""HTTP endpoint tests for the order_details router using TestClient.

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
    from ..dependencies.database import get_db
    from ..main import app

# Shared test client targeting the full FastAPI application and /order_details router.
client = TestClient(app)


def make_sandwich_obj(**overrides):
    """Build a sandwich stand-in"""
    data = {
        "id": 1,
        "sandwich_name": "Club",
        "price": Decimal("8.50"),
        "calories": 520,
        "ingredients": "Turkey, bacon, lettuce, tomato, bread",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def make_order_detail(**overrides):
    """Build a lightweight order detail stand-in with sensible defaults."""
    data = {
        "id": 1,
        "order_id": 1,
        "sandwich_id": 1,
        "amount": 2,
        "sandwich": make_sandwich_obj(),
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


def test_read_all_order_details(db_session):
    """Verify `GET /orderdetails/` returns mocked order details from `.all()`."""
    db_session.query.return_value.all.return_value = [
        make_order_detail(id=1, order_id=1, sandwich_id=1, amount=2),
        make_order_detail(
            id=2,
            order_id=1,
            sandwich_id=2,
            amount=1,
            sandwich=make_sandwich_obj(id=2, sandwich_name="Veggie"),
        ),
    ]

    response = client.get("/orderdetails/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["id"] == 1
    assert response.json()[0]["amount"] == 2


def test_read_one_order_detail_returns_200(db_session):
    """Verify `GET /orderdetails/{id}` returns a single matching order detail."""
    db_session.query.return_value.filter.return_value.first.return_value = make_order_detail(
        id=1,
        order_id=1,
        sandwich_id=1,
        amount=2,
    )

    response = client.get("/orderdetails/1")

    assert response.status_code == 200
    assert response.json()["id"] == 1
    assert response.json()["order_id"] == 1
    assert response.json()["sandwich_id"] == 1
    assert response.json()["amount"] == 2


def test_update_order_detail(db_session):
    """Verify `PUT /orderdetails/{id}` updates an existing order detail and commits."""
    existing = make_order_detail(id=1, order_id=1, sandwich_id=1, amount=2)
    db_session.query.return_value.filter.return_value.first.return_value = existing

    response = client.put("/orderdetails/1", json={"amount": 4})

    assert response.status_code == 200
    db_session.commit.assert_called_once()


def test_delete_order_detail(db_session):
    """Verify `DELETE /orderdetails/{id}` removes an existing order detail and commits."""
    existing = make_order_detail(id=1)
    filtered_query = db_session.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/orderdetails/1")

    assert response.status_code in (200, 204)
    db_session.commit.assert_called_once()


@pytest.mark.parametrize("item_id", [1, 42, 100])
def test_get_order_detail_missing_returns_404(db_session, item_id):
    """Verify `GET /orderdetails/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/orderdetails/{item_id}")

    assert response.status_code == 404