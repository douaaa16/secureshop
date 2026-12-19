-- Base de données de SecureShop. Le script peut être rejoué sans erreur.
CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock       INTEGER NOT NULL CHECK (stock >= 0),
    published   BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS orders (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products (id),
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO products (id, name, price_cents, stock, published) VALUES
    (1, 'Clavier mécanique', 59900, 10, TRUE),
    (2, 'Souris sans fil', 19900, 25, TRUE),
    (3, 'Casque audio', 44900, 8, TRUE),
    (4, 'Produit secret (non publié)', 99900, 1, FALSE)
ON CONFLICT (id) DO NOTHING;
