"""HTTP endpoint tests for the payments router using TestClient.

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
    from ..controllers import payment_info as payment_controller
    from ..dependencies.database import get_db
    from ..main import app

# Shared test client targeting the full FastAPI application and /payments router.
client = TestClient(app)


def make_payment(**overrides):
    """Build a lightweight payment stand-in with sensible defaults."""
    data = {
        "id": 1,
        "customer_id": 1,
        "card_last4": "4242",
        "transaction_status": "approved",
        "payment_type": "card",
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


def test_read_all_payments(db_session):
    """Verify `GET /payments/` returns mocked payment records from `.all()`."""
    db_session.query.return_value.all.return_value = [
        make_payment(
            id=1,
            customer_id=1,
            card_last4="4242",
            transaction_status="approved",
            payment_type="card",
        ),
        make_payment(
            id=2,
            customer_id=2,
            card_last4="8888",
            transaction_status="pending",
            payment_type="debit",
        ),
    ]

    response = client.get("/payments/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0] == {
        "id": 1,
        "customer_id": 1,
        "card_last4": "4242",
        "transaction_status": "approved",
        "payment_type": "card",
    }


def test_read_one_payment_returns_200(db_session):
    """Verify `GET /payments/{id}` returns a single matching payment record."""
    db_session.query.return_value.filter.return_value.first.return_value = make_payment(
        id=1,
        customer_id=1,
        card_last4="4242",
        transaction_status="approved",
        payment_type="card",
    )

    response = client.get("/payments/1")

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "customer_id": 1,
        "card_last4": "4242",
        "transaction_status": "approved",
        "payment_type": "card",
    }


def test_create_payment(db_session, monkeypatch):
    """Verify `POST /payments/` creates a payment record and commits via `db_session`."""
    created = make_payment(
        id=10,
        customer_id=3,
        card_last4="1234",
        transaction_status="approved",
        payment_type="card",
    )

    # Patch model construction so attributes set by the controller land on `created`.
    def fake_payment(**kwargs):
        for key, value in kwargs.items():
            setattr(created, key, value)
        return created

    for attr_name in ("Payment", "PaymentInfo"):
        if hasattr(payment_controller.model, attr_name):
            monkeypatch.setattr(payment_controller.model, attr_name, fake_payment)

    payload = {
        "customer_id": 3,
        "card_last4": "1234",
        "transaction_status": "approved",
        "payment_type": "card",
    }
    response = client.post("/payments/", json=payload)

    assert response.status_code == 200
    assert response.json() == {
        "id": 10,
        "customer_id": 3,
        "card_last4": "1234",
        "transaction_status": "approved",
        "payment_type": "card",
    }
    db_session.add.assert_called_once()
    db_session.commit.assert_called_once()
    db_session.refresh.assert_called_once()


def test_update_payment(db_session):
    """Verify `PUT /payments/{id}` updates an existing payment and commits."""
    existing = make_payment(
        id=1,
        customer_id=1,
        card_last4="4242",
        transaction_status="pending",
        payment_type="card",
    )
    db_session.query.return_value.filter.return_value.first.return_value = existing

    response = client.put("/payments/1", json={"transaction_status": "approved"})

    assert response.status_code == 200
    db_session.commit.assert_called_once()


def test_delete_payment(db_session):
    """Verify `DELETE /payments/{id}` removes an existing payment and commits."""
    existing = make_payment(id=1)
    filtered_query = db_session.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/payments/1")

    assert response.status_code in (200, 204)
    db_session.commit.assert_called_once()


@pytest.mark.parametrize("payment_id", [1, 42, 100])
def test_get_payment_missing_returns_404(db_session, payment_id):
    """Verify `GET /payments/{id}` returns 404 when no matching record exists."""
    db_session.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/payments/{payment_id}")

    assert response.status_code == 404