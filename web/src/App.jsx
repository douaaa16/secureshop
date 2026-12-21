import { useEffect, useState } from "react";

const price = new Intl.NumberFormat("fr-MA", { style: "currency", currency: "MAD" });

async function fetchProducts(search) {
  const url = search
    ? `/api/products/search?q=${encodeURIComponent(search)}`
    : "/api/products";
  const response = await fetch(url);
  if (!response.ok) throw new Error("Impossible de charger les produits.");
  return response.json();
}

export default function App() {
  const [products, setProducts] = useState([]);
  const [search, setSearch] = useState("");
  const [message, setMessage] = useState("");

  async function refresh(text) {
    try {
      setProducts(await fetchProducts(text));
    } catch (error) {
      setMessage(error.message);
    }
  }

  useEffect(() => {
    fetchProducts("")
      .then(setProducts)
      .catch((error) => setMessage(error.message));
  }, []);

  function submitSearch(event) {
    event.preventDefault();
    setMessage("");
    refresh(search);
  }

  async function showCheaper() {
    setMessage("");
    const response = await fetch("/api/products/cheaper?max_price=500");
    if (response.ok) setProducts(await response.json());
    else setMessage("Impossible de charger les produits.");
  }

  async function order(product) {
    const response = await fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ product_id: product.id, quantity: 1 }),
    });
    setMessage(
      response.ok ? `Commande enregistrée : ${product.name}` : "La commande a été refusée.",
    );
    refresh(search);
  }

  return (
    <main>
      <h1>SecureShop</h1>
      <form onSubmit={submitSearch}>
        <input
          aria-label="Rechercher un produit"
          placeholder="Rechercher un produit"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <button type="submit">Rechercher</button>
        <button type="button" onClick={showCheaper}>
          Moins de 500 DH
        </button>
      </form>
      <p role="status">{message}</p>
      <ul>
        {products.map((product) => (
          <li key={product.id}>
            <div>
              <strong>{product.name}</strong>
              <span>
                {price.format(product.price_cents / 100)} · stock : {product.stock}
              </span>
            </div>
            <button disabled={product.stock === 0} onClick={() => order(product)}>
              Commander
            </button>
          </li>
        ))}
      </ul>
    </main>
  );
}
