"""API de SecureShop, la boutique de démonstration."""

from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.db import get_connection

app = FastAPI(title="SecureShop API")

Connection = Annotated[psycopg.Connection, Depends(get_connection)]


class OrderIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=100)


@app.get("/health")
def health(conn: Connection) -> dict:
    conn.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/products")
def list_products(conn: Connection) -> list[dict]:
    return conn.execute(
        "SELECT id, name, price_cents, stock FROM products WHERE published ORDER BY id"
    ).fetchall()


@app.get("/products/search")
def search_products(q: str, conn: Connection) -> list[dict]:
    # Requête paramétrée : le texte de l'utilisateur (%s) est envoyé à part.
    # PostgreSQL le traite comme un simple mot, jamais comme un ordre.
    return conn.execute(
        "SELECT id, name, price_cents, stock FROM products WHERE published AND name ILIKE %s",
        (f"%{q}%",),
    ).fetchall()


@app.get("/products/cheaper")
def cheaper_products(max_price: int, conn: Connection) -> list[dict]:
    # max_price est forcément un nombre, et il est envoyé à part (%s).
    return conn.execute(
        "SELECT id, name, price_cents, stock FROM products "
        "WHERE published AND price_cents <= 100 * %s ORDER BY price_cents",
        (max_price,),
    ).fetchall()


@app.post("/orders", status_code=201)
def create_order(order: OrderIn, conn: Connection) -> dict:
    updated = conn.execute(
        "UPDATE products SET stock = stock - %s "
        "WHERE id = %s AND published AND stock >= %s RETURNING id",
        (order.quantity, order.product_id, order.quantity),
    ).fetchone()
    if updated is None:
        raise HTTPException(409, "Produit introuvable ou stock insuffisant")
    return conn.execute(
        "INSERT INTO orders (product_id, quantity) VALUES (%s, %s) "
        "RETURNING id, product_id, quantity",
        (order.product_id, order.quantity),
    ).fetchone()
