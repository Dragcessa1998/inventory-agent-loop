"""CSV-backed FastAPI inventory for Carla's two coffee-supply shops."""

from __future__ import annotations

import csv
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import RLock
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator


ROOT = Path(__file__).resolve().parents[1]
PRODUCTS_FILE = Path(os.getenv("PRODUCTS_FILE", ROOT / "products.csv"))
DEFAULT_THRESHOLD = float(os.getenv("LOW_STOCK_THRESHOLD", "10"))


@dataclass(frozen=True)
class Product:
    id: int
    name: str
    quantity: float
    unit: str


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    quantity: float = Field(ge=0)
    unit: str = Field(min_length=1, max_length=30)

    @field_validator("name", "unit")
    @classmethod
    def strip_text(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("must not be blank")
        return clean


class StockUpdate(BaseModel):
    delta: float


class InventoryStore:
    fieldnames = ("id", "name", "quantity", "unit")

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = RLock()
        self._ensure_file()

    def _ensure_file(self) -> None:
        if self.path.exists():
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._write([
            Product(1, "Oat milk", 24, "liters"),
            Product(2, "Arabica coffee", 8, "kg"),
            Product(3, "Paper cups", 120, "units"),
        ])

    def _read(self) -> list[Product]:
        with self.path.open(newline="", encoding="utf-8") as source:
            return [
                Product(int(row["id"]), row["name"], float(row["quantity"]), row["unit"])
                for row in csv.DictReader(source)
            ]

    def _write(self, products: list[Product]) -> None:
        temporary = self.path.with_suffix(".tmp")
        with temporary.open("w", newline="", encoding="utf-8") as destination:
            writer = csv.DictWriter(destination, fieldnames=self.fieldnames)
            writer.writeheader()
            writer.writerows(asdict(product) for product in products)
        temporary.replace(self.path)

    def list(self) -> list[Product]:
        with self._lock:
            return self._read()

    def add(self, payload: ProductCreate) -> Product:
        with self._lock:
            products = self._read()
            if any(product.name.casefold() == payload.name.casefold() for product in products):
                raise ValueError("A product with that name already exists.")
            product = Product(
                max((item.id for item in products), default=0) + 1,
                payload.name,
                payload.quantity,
                payload.unit,
            )
            self._write([*products, product])
            return product

    def update(self, product_id: int, delta: float) -> Product:
        with self._lock:
            products = self._read()
            for index, product in enumerate(products):
                if product.id != product_id:
                    continue
                new_quantity = product.quantity + delta
                if new_quantity < 0:
                    raise ValueError(
                        f"Insufficient stock: {product.quantity:g} {product.unit} available."
                    )
                updated = Product(product.id, product.name, new_quantity, product.unit)
                products[index] = updated
                self._write(products)
                return updated
            raise LookupError("Product not found.")


store = InventoryStore(PRODUCTS_FILE)
app = FastAPI(title="Carla's Inventory API", version="1.0.0")


@app.get("/inventory", response_model=list[Product])
def list_inventory() -> list[Product]:
    return store.list()


@app.get("/inventory/alerts", response_model=list[Product])
def low_stock_alerts(
    threshold: Annotated[float, Query(gt=0)] = DEFAULT_THRESHOLD,
) -> list[Product]:
    return [product for product in store.list() if product.quantity < threshold]


@app.post("/inventory", response_model=Product, status_code=status.HTTP_201_CREATED)
def add_product(payload: ProductCreate) -> Product:
    try:
        return store.add(payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.patch("/inventory/{product_id}", response_model=Product)
def update_stock(product_id: int, payload: StockUpdate) -> Product:
    try:
        return store.update(product_id, payload.delta)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
