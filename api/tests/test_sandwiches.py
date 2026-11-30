from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ..routers import sandwiches
from ..dependencies.database import get_db
from ..controllers import sandwiches as sandwich_controller

test_app = FastAPI()
test_app.include_router(sandwiches.router)


def make_sandwich(**overrides):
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
def api_client():
    mock_db = MagicMock()
    test_app.dependency_overrides[get_db] = lambda: mock_db
    with TestClient(test_app) as client:
        yield client, mock_db
    test_app.dependency_overrides.clear()


def test_read_all_sandwiches(api_client):
    client, mock_db = api_client
    mock_db.query.return_value.all.return_value = [
        make_sandwich(id=1, sandwich_name="BLT", price=Decimal("7.99"), calories=450),
        make_sandwich(id=2, sandwich_name="Veggie", price=Decimal("6.50"), calories=380),
    ]

    response = client.get("/sandwiches/")

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_read_one_sandwich_returns_200(api_client):
    client, mock_db = api_client
    mock_db.query.return_value.filter.return_value.first.return_value = make_sandwich(
        id=1,
        sandwich_name="BLT",
        price=Decimal("7.99"),
        calories=450,
    )

    response = client.get("/sandwiches/1")

    assert response.status_code == 200
    assert response.json()["sandwich_name"] == "BLT"


def test_create_sandwich(api_client, monkeypatch):
    client, mock_db = api_client
    created = make_sandwich(id=10)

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
    mock_db.add.assert_called_once_with(created)
    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(created)


def test_update_sandwich(api_client):
    client, mock_db = api_client
    existing = make_sandwich(id=1, price=Decimal("7.99"))
    mock_db.query.return_value.filter.return_value.first.return_value = existing

    def fake_commit():
        if getattr(existing, "_pending_price", None) is not None:
            existing.price = existing._pending_price

    mock_db.commit.side_effect = fake_commit

    response = client.put("/sandwiches/1", json={"price": "8.49"})

    assert response.status_code == 200
    mock_db.commit.assert_called_once()


def test_delete_sandwich(api_client):
    client, mock_db = api_client
    existing = make_sandwich(id=1)
    filtered_query = mock_db.query.return_value.filter.return_value
    filtered_query.first.return_value = existing

    response = client.delete("/sandwiches/1")

    assert response.status_code == 204
    filtered_query.delete.assert_called_once()
    mock_db.commit.assert_called_once()

@pytest.mark.parametrize("sandwich_id", [1, 42, 100])
def test_get_sandwich_missing_returns_404(api_client, sandwich_id):
    client, mock_db = api_client
    mock_db.query.return_value.filter.return_value.first.return_value = None

    response = client.get(f"/sandwiches/{sandwich_id}")

    assert response.status_code == 404