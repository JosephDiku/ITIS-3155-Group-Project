"""HTTP endpoint tests for the customers router using TestClient.

Uses TestClient(app) and overrides get_db with a mocker.Mock() session
while guarding model_loader.index and database.engine at import time so
tests run without a live MySQL connection.
"""

from datetime import datetime, timezone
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
    from ..controllers import customers as customer_controller
    from ..dependencies.database import get_db
    from ..main import app

# Shared test client targeting the full FastAPI application and /customers router.
client = TestClient(app)


def make_order_obj(**overrides):
    """Build a lightweight order stand-in with sensible defaults."""
    data = {
        "id": 1,
        "customer_id": 1,
        "customer_name": "Alex Morgan",
        "payment_type": "card",
        "total_price": 16.49,
        "status": "completed",
        "order_date": datetime(2026, 12, 1, tzinfo=timezone.utc),
        "order_details": [],
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def make_customer(**overrides):
    """Build a lightweight customer stand-in with sensible defaults."""
    data = {
        "id": 1,
        "account_type": "user",
        "customer_name": "Alex Morgan",
        "customer_email": "alex@example.com",
        "customer_phone": "704-555-0199",
        "customer_address": "9201 University City Blvd, Charlotte, NC",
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


def test_read_all_customers(db_session):
    """Verify `GET /customers/` returns mocked customers from `.all()`."""
    db_session.query.return_value.all.return_value = [
        make_customer(id=1, customer_name="Alex Morgan", account_type="user"),
        make_customer(
            id=2,
            customer_name="Jordan Lee",
            customer_email="jordan@example.com",
            account_type="guest",
        ),
    ]

    response = client.get("/customers/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["id"] == 1
    assert response.json()[0]["customer_name"] == "Alex Morgan"
    assert response.json()[0]["account_type"] == "user"


def test_read_one_customer_returns_200(db_session):
    """Verify `GET /customers/{id}` returns a single matching customer."""
    db_session.query.return_value.filter.return_value.first.return_value = make_customer(
        id=1,
        customer_name="Alex Morgan",
        account_type="user",
    )

    response = client.get("/customers/1")

    assert response.status_code == 200
    assert response.json()["id"] == 1
    assert response.json()["customer_name"] == "Alex Morgan"
    assert response.json()["account_type"] == "user"


def test_read_customer_orders(db_session):
    """Verify `GET /customers/{id}/orders` returns orders for the customer."""
    sample_orders = [
        make_order_obj(id=10, customer_id=1, customer_name="Alex Morgan"),
        make_order_obj(id=11, customer_id=1, customer_name="Alex Morgan"),
    ]
    db_session.query.return_value.filter.return_value.all.return_value = sample_orders
    db_session.query.return_value.filter.return_value.first.return_value = make_customer(
        id=1,
        customer_name="Alex Morgan",
        orders=sample_orders,
    )

    response = client.get("/customers/1/orders")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["id"] == 10
    assert response.json()[0]["customer_name"] == "Alex Morgan"
    assert response.json()[0]["payment_type"] == "card"


def test_create_customer(db_session, monkeypatch):
    """Verify `POST /customers/` creates a customer and persists via `db_session`."""
    created = make_customer(
        id=10,
        account_type="user",
        customer_name="Taylor Brooks",
        customer_email="taylor@example.com",
        customer_phone="704-555-0144",
        customer_address="120 N Tryon St, Charlotte, NC",
    )

    # Patch model construction so attributes set by the controller land on `created`.
    def fake_customer(**kwargs):
        for key, value in kwargs.items():
            setattr(created, key, value)
        return created

    if hasattr(customer_controller.model, "Customer"):
        monkeypatch.setattr(customer_controller.model, "Customer", fake_customer)

    payload = {
        "account_type": "user",
        "customer_name": "Taylor Brooks",
        "customer_email": "taylor@example.com",
        "customer_phone": "704-555-0144",
        "customer_address": "120 N Tryon St, Charlotte, NC",
    }
    response = client.post("/customers/", json=payload)

    assert response.status_code == 200
    assert response.json()["id"] == 10
    assert response.json()["account_type"] == "user"
    assert response.json()["customer_name"] == "Taylor Brooks"
    db_session.add.assert_called_once()
    db_session.commit.assert_called_once()
    db_session.refresh.assert_called_once()


def test_update_customer(db_session):
    """Verify `PUT /customers/{id}` updates an existing customer and commits."""
    existing = make_customer(id=1, customer_name="Alex Morgan", account_type="user")
    db_session.query.return_value.filter.return_value.first.return_value = existing

    response = client.put("/customers/1", json={"customer_name": "Alex R. Morgan"})

    assert response.status_code == 200
    db_session.commit.assert_called_once()


def test_delete_customer(db_session):
    """Verify `DELETE /customers/{id}` removes an existing customer and commits."""
    existing = make_customer(id=1)
    filtered_query = db_session.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/customers/1")

    assert response.status_code in (200, 204)
    db_session.commit.assert_called_once()


@pytest.mark.parametrize("customer_id", [1, 42, 100])
def test_get_customer_missing_returns_404(db_session, customer_id):
    """Verify `GET /customers/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/customers/{customer_id}")

    assert response.status_code == 404