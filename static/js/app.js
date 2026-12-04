/* Carrinho lateral e checkout PIX da sovietLuna */

const CART_KEY = "sovietluna_cart_v1";

function getCart() {
  try {
    return JSON.parse(localStorage.getItem(CART_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveCart(cart) {
  localStorage.setItem(CART_KEY, JSON.stringify(cart));
  renderCart();
}

function addToCart(product) {
  const cart = getCart();
  const existing = cart.find((item) => item.id === product.id);
  if (existing) {
    existing.qty += 1;
  } else {
    cart.push({ ...product, qty: 1 });
  }
  saveCart(cart);
  openCart();
}

function updateQty(id, delta) {
  let cart = getCart();
  cart = cart
    .map((item) => (item.id === id ? { ...item, qty: item.qty + delta } : item))
    .filter((item) => item.qty > 0);
  saveCart(cart);
}

function openCart() {
  document.getElementById("cart-backdrop")?.classList.add("open");
  document.getElementById("cart-drawer")?.classList.add("open");
}

function closeCart() {
  document.getElementById("cart-backdrop")?.classList.remove("open");
  document.getElementById("cart-drawer")?.classList.remove("open");
}

function formatBRL(value) {
  return Number(value).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });
}

function renderCart() {
  const cart = getCart();
  const countEl = document.getElementById("cart-count");
  const listEl = document.getElementById("cart-items");
  const totalEl = document.getElementById("cart-total");

  const totalQty = cart.reduce((acc, item) => acc + item.qty, 0);
  const totalPrice = cart.reduce((acc, item) => acc + item.price * item.qty, 0);

  const shippingMeta = document.querySelector('meta[name="shipping-fee"]');
  const shippingFee = parseFloat((shippingMeta?.content || "0").replace(",", ".")) || 0;
  const frete = cart.length > 0 ? shippingFee : 0;

  const subtotalEl = document.getElementById("cart-subtotal");
  const shippingRow = document.getElementById("cart-shipping-row");
  const shippingEl = document.getElementById("cart-shipping");

  if (countEl) countEl.textContent = totalQty;
  if (subtotalEl) subtotalEl.textContent = formatBRL(totalPrice);
  if (shippingRow) shippingRow.style.display = cart.length > 0 ? "flex" : "none";
  if (shippingEl) shippingEl.textContent = formatBRL(frete);
  if (totalEl) totalEl.textContent = formatBRL(totalPrice + frete);
  if (!listEl) return;

  if (cart.length === 0) {
    listEl.innerHTML =
      '<p style="color: var(--muted); font-size: 14px;">Seu carrinho ainda está vazio. Escolha adesivos ou impressões 3D da Camarada Luna.</p>';
    return;
  }

  listEl.innerHTML = cart
    .map(
      (item) => `
      <div class="cart-row">
        <img src="${item.image}" alt="${item.name}">
        <div>
          <strong style="font-size: 14px; display:block;">${item.name}</strong>
          <span style="font-family: var(--font-mono); font-size: 12px; color: var(--muted);">
            ${formatBRL(item.price)}
          </span>
          <div class="qty-controls">
            <button type="button" onclick="updateQty(${item.id}, -1)">-</button>
            <span>${item.qty}</span>
            <button type="button" onclick="updateQty(${item.id}, 1)">+</button>
          </div>
        </div>
        <strong style="font-family: var(--font-mono); font-size: 13px;">
          ${formatBRL(item.price * item.qty)}
        </strong>
      </div>
    `
    )
    .join("");
}

function updatePaymentUI() {
  const form = document.querySelector(".checkout-form");
  if (!form) return;
  const checked = form.querySelector("input[name='payment_method']:checked");
  const method = checked ? checked.value : "pix";
  const installments = document.getElementById("installments");
  if (installments) {
    installments.style.display = method === "credito" ? "block" : "none";
  }
}

async function submitCheckout(event) {
  event.preventDefault();
  const cart = getCart();
  if (cart.length === 0) {
    alert("Adicione pelo menos um produto ao carrinho.");
    return;
  }

  const form = event.target;
  const btn = form.querySelector("button[type='submit']");
  const errEl = document.getElementById("checkout-error");
  if (errEl) errEl.textContent = "";

  btn.disabled = true;
  btn.textContent = "Finalizando...";

  try {
    const res = await fetch("/api/checkout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        items: cart.map((i) => ({ id: i.id, qty: i.qty })),
        address_id: form.address_id ? form.address_id.value : null,
        notes: form.notes ? form.notes.value : "",
        payment_method: form.payment_method.value,
        installments: form.installments ? form.installments.value : 1,
      }),
    });
    const data = await res.json();
    if (res.status === 401 && data.login_url) {
      window.location.href = data.login_url;
      return;
    }
    if (!res.ok) {
      if (errEl) errEl.textContent = data.error || "Erro ao fechar pedido.";
      btn.disabled = false;
      btn.textContent = "Finalizar Pedido";
      return;
    }

    localStorage.removeItem(CART_KEY);
    window.location.href = data.redirect_url;
  } catch {
    if (errEl) errEl.textContent = "Falha de conexão. Tente novamente.";
    btn.disabled = false;
    btn.textContent = "Finalizar Pedido";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  renderCart();
  updatePaymentUI();
  document.querySelectorAll("input[name='payment_method']").forEach((input) => {
    input.addEventListener("change", updatePaymentUI);
  });
});
