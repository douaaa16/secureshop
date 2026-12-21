"""Tests de l'API. Ils ont besoin d'un PostgreSQL de test (DATABASE_URL)."""

import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import app

INIT_SQL = Path(__file__).parents[2] / "db" / "init.sql"


@pytest.fixture
def client():
    # Chaque test repart d'une base propre.
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("DROP TABLE IF EXISTS orders, products")
        conn.execute(INIT_SQL.read_text(encoding="utf-8"))
    return TestClient(app)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_list_hides_unpublished_products(client):
    products = client.get("/products").json()
    assert [p["id"] for p in products] == [1, 2, 3]


def test_search(client):
    products = client.get("/products/search", params={"q": "souris"}).json()
    assert [p["name"] for p in products] == ["Souris sans fil"]


def test_order_decreases_stock(client):
    response = client.post("/orders", json={"product_id": 1, "quantity": 2})
    assert response.status_code == 201
    assert client.get("/products").json()[0]["stock"] == 8


def test_order_refused_when_stock_is_too_low(client):
    response = client.post("/orders", json={"product_id": 3, "quantity": 9})
    assert response.status_code == 409


def test_order_refuses_invalid_quantity(client):
    response = client.post("/orders", json={"product_id": 1, "quantity": 0})
    assert response.status_code == 422


def test_search_blocks_sql_injection(client):
    # L'attaque de la phase 1 : elle affichait le produit non publié.
    response = client.get("/products/search", params={"q": "zzz' OR 1=1 --"})
    assert response.status_code == 200
    assert response.json() == []


def test_cheaper_products(client):
    products = client.get("/products/cheaper", params={"max_price": "500"}).json()
    assert {p["name"] for p in products} == {"Souris sans fil", "Casque audio"}


def test_cheaper_products_blocks_sql_injection(client):
    response = client.get("/products/cheaper", params={"max_price": "0 OR 1=1"})
    assert response.status_code == 422
