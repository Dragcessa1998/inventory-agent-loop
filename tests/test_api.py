from pathlib import Path

from fastapi.testclient import TestClient

from api import app as app_module


def test_inventory_crud_alerts_and_persistence(tmp_path: Path, monkeypatch) -> None:
    store = app_module.InventoryStore(tmp_path / "products.csv")
    monkeypatch.setattr(app_module, "store", store)
    client = TestClient(app_module.app)

    created = client.post("/inventory", json={"name": "Vanilla syrup", "quantity": 5, "unit": "liters"})
    assert created.status_code == 201
    product_id = created.json()["id"]
    assert client.patch(f"/inventory/{product_id}", json={"delta": 7}).json()["quantity"] == 12
    assert all(item["id"] != product_id for item in client.get("/inventory/alerts?threshold=10").json())

    restarted = app_module.InventoryStore(tmp_path / "products.csv")
    assert next(item for item in restarted.list() if item.id == product_id).quantity == 12


def test_errors_have_meaningful_status_codes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(app_module, "store", app_module.InventoryStore(tmp_path / "products.csv"))
    client = TestClient(app_module.app)
    assert client.patch("/inventory/999", json={"delta": 1}).status_code == 404
    assert client.patch("/inventory/1", json={"delta": -1000}).status_code == 409
    assert client.post("/inventory", json={"name": "Oat milk", "quantity": 1, "unit": "liters"}).status_code == 409
