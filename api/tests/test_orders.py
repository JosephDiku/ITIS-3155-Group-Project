"""HTTP endpoint tests for /orders using TestClient and a mocked DB session.

Patches `model_loader.index` and `database.engine` at import time to skip live
MySQL connections during collection, then overrides `get_db` with `mocker.Mock()`.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
import pytest

from ..dependencies import database
from ..models import model_loader

with (
    patch.object(model_loader, "index"),
    patch.object(database, "engine", MagicMock()),
):
    from ..dependencies.database import get_db
    from ..main import app

client = TestClient(app)


@pytest.fixture
def db_session(mocker):
    """Yield a `mocker.Mock()` DB session and override `get_db` for the test."""
    session = mocker.Mock()

    # Simulate database primary-key assignment when the controller refreshes the model.
    def _assign_id(obj):
        if getattr(obj, "id", None) is None:
            obj.id = 1

    session.refresh.side_effect = _assign_id
    app.dependency_overrides[get_db] = lambda: session
    yield session
    app.dependency_overrides.clear()


def test_create_order(db_session):
    """Verify `POST /orders/` accepts a valid payload and commits via `db_session`."""
    db_session.query.return_value.filter.return_value.first.return_value = SimpleNamespace(
        id=1,
        customer_name="John Doe",
    )

    payload = {
        "customer_id": 1,
        "customer_name": "John Doe",
        "description": "Test order",
        "payment_info_id": None,
        "payment_type": "card",
        "promo_id": None,
        "order_details": [],
    }

    response = client.post("/orders/", json=payload)

    assert response.status_code in (200, 201)
    assert response.json()["id"] == 1
    db_session.add.assert_called_once()
    db_session.commit.assert_called_once()