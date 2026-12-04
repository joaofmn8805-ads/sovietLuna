"""Aplicação principal Flask da loja sovietLuna."""

import os
import secrets
import re
from functools import wraps
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from db import BASE_DIR, get_db, init_db
from pix import gerar_payload_pix, gerar_qrcode_base64

UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "images", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app = Flask(__name__)
app.secret_key = os.environ.get("SOVIETLUNA_SECRET") or "sovietluna-comite-central-1917"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
init_db()


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _get_settings() -> dict[str, str]:
    conn = get_db()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    return {row["key"]: row["value"] for row in rows}


def _current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    user = conn.execute(
        "SELECT id, name, email, role FROM users WHERE id = ?", (uid,)
    ).fetchone()
    conn.close()
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not _current_user():
            flash("Faça login para acessar esta página.", "info")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = _current_user()
        if not user or user["role"] != "admin":
            flash("Acesso restrito aos administradores do Comitê Central.", "error")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)

    return wrapper


@app.context_processor
def inject_globals():
    return {
        "current_user": _current_user(),
        "site_settings": _get_settings(),
    }


@app.route("/")
def index():
    categoria = request.args.get("categoria", "todos").strip()
    conn = get_db()
    if categoria and categoria != "todos":
        produtos = conn.execute(
            "SELECT * FROM products WHERE active = 1 AND category = ? ORDER BY id DESC",
            (categoria,),
        ).fetchall()
    else:
        produtos = conn.execute(
            "SELECT * FROM products WHERE active = 1 ORDER BY id DESC"
        ).fetchall()
    conn.close()

    fotos_luna = [
        "/static/images/luna/1000226003.jpg",
        "/static/images/luna/1000282392.jpg",
        "/static/images/luna/1000282382.jpg",
        "/static/images/luna/1000300845.jpg",
        "/static/images/luna/1000282398.jpg",
        "/static/images/luna/1000300923.jpg",
    ]
    return render_template(
        "index.html",
        produtos=produtos,
        categoria_atual=categoria,
        fotos_luna=fotos_luna,
    )


@app.route("/produto/<slug>")
def product_detail(slug: str):
    conn = get_db()
    produto = conn.execute(
        "SELECT * FROM products WHERE slug = ? AND active = 1", (slug,)
    ).fetchone()
    relacionados = conn.execute(
        "SELECT * FROM products WHERE active = 1 AND slug != ? ORDER BY RANDOM() LIMIT 3",
        (slug,),
    ).fetchall()
    conn.close()
    if not produto:
        flash("Produto não encontrado.", "error")
        return redirect(url_for("index"))
    return render_template(
        "product.html", produto=produto, relacionados=relacionados
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE LOWER(email) = ?", (email,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            flash(f"Bem-vindo(a), {user['name']}!", "success")
            next_url = request.args.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("index"))

        flash("E-mail ou senha inválidos.", "error")
    return render_template("login.html")


@app.route("/cadastro", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if len(name) < 2 or "@" not in email or len(password) < 6:
            flash("Preencha nome, e-mail válido e senha com pelo menos 6 caracteres.", "error")
            return render_template("register.html")

        conn = get_db()
        existing = conn.execute(
            "SELECT id FROM users WHERE LOWER(email) = ?", (email,)
        ).fetchone()
        if existing:
            conn.close()
            flash("Já existe uma conta com esse e-mail.", "error")
            return render_template("register.html")

        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'client')",
            (name, email, generate_password_hash(password)),
        )
        user_id = cur.lastrowid
        conn.commit()
        conn.close()

        session["user_id"] = user_id
        flash("Cadastro realizado! Agora você pode acompanhar seus pedidos.", "success")
        return redirect(url_for("index"))
    return render_template("register.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Sessão encerrada.", "info")
    return redirect(url_for("index"))


@app.route("/meus-pedidos")
@login_required
def my_orders():
    user = _current_user()
    conn = get_db()
    pedidos = conn.execute(
        """
        SELECT * FROM orders
        WHERE user_id = ? OR LOWER(customer_email) = LOWER(?)
        ORDER BY id DESC
        """,
        (user["id"], user["email"]),
    ).fetchall()
    conn.close()
    return render_template("orders.html", pedidos=pedidos)


@app.route("/api/checkout", methods=["POST"])
def api_checkout():
    """Cria um pedido e gera o código PIX oficial com o valor exato."""
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    customer_name = (data.get("customer_name") or "").strip()
    customer_email = (data.get("customer_email") or "").strip().lower()
    shipping_address = (data.get("shipping_address") or "").strip()
    notes = (data.get("notes") or "").strip()

    if not items:
        return jsonify({"error": "Seu carrinho está vazio."}), 400
    if len(customer_name) < 2 or "@" not in customer_email or len(shipping_address) < 8:
        return jsonify({"error": "Preencha nome, e-mail válido e endereço completo para entrega."}), 400

    conn = get_db()
    total = 0.0
    resolved_items = []

    for entry in items:
        pid = int(entry.get("id", 0))
        qty = max(1, int(entry.get("qty", 1)))
        prod = conn.execute(
            "SELECT * FROM products WHERE id = ? AND active = 1", (pid,)
        ).fetchone()
        if not prod:
            conn.close()
            return jsonify({"error": "Um dos produtos não está mais disponível."}), 400
        if prod["stock"] < qty:
            conn.close()
            return jsonify({"error": f"Estoque insuficiente para {prod['name']}."}), 400

        subtotal = float(prod["price"]) * qty
        total += subtotal
        resolved_items.append((prod, qty))

    settings = _get_settings()
    pix_key = settings.get("pix_key", "joaofmn8805@gmail.com")
    pix_name = settings.get("pix_name", "JOAO SOVIET LUNA")
    pix_city = settings.get("pix_city", "BRASIL")

    order_code = f"SL-{secrets.token_hex(3).upper()}"
    txid = re.sub(r"[^A-Za-z0-9]", "", order_code)
    pix_payload = gerar_payload_pix(
        chave_pix=pix_key,
        nome_recebedor=pix_name,
        cidade=pix_city,
        valor=total,
        txid=txid,
    )

    user = _current_user()
    user_id = user["id"] if user else None

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO orders (
            order_code, user_id, customer_name, customer_email,
            shipping_address, notes, total, status, pix_key_used, pix_payload
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 'aguardando_pix', ?, ?)
        """,
        (
            order_code,
            user_id,
            customer_name,
            customer_email,
            shipping_address,
            notes,
            round(total, 2),
            pix_key,
            pix_payload,
        ),
    )
    order_id = cur.lastrowid

    for prod, qty in resolved_items:
        cur.execute(
            """
            INSERT INTO order_items (order_id, product_id, product_name, unit_price, quantity)
            VALUES (?, ?, ?, ?, ?)
            """,
            (order_id, prod["id"], prod["name"], prod["price"], qty),
        )
        cur.execute(
            "UPDATE products SET stock = stock - ? WHERE id = ?",
            (qty, prod["id"]),
        )

    conn.commit()
    conn.close()
    return jsonify({"order_code": order_code, "redirect_url": url_for("order_checkout", order_code=order_code)})


@app.route("/pedido/<order_code>")
def order_checkout(order_code: str):
    conn = get_db()
    pedido = conn.execute(
        "SELECT * FROM orders WHERE order_code = ?", (order_code,)
    ).fetchone()
    if not pedido:
        conn.close()
        flash("Pedido não encontrado.", "error")
        return redirect(url_for("index"))

    itens = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ?", (pedido["id"],)
    ).fetchall()
    conn.close()

    qr_data_uri = gerar_qrcode_base64(pedido["pix_payload"])
    return render_template(
        "checkout.html",
        pedido=pedido,
        itens=itens,
        qr_data_uri=qr_data_uri,
    )


# ----------------- PAINEL ADMIN (JOÃO & ESPOSA) -----------------


@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = get_db()
    produtos = conn.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    pedidos = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    admins = conn.execute(
        "SELECT id, name, email, created_at FROM users WHERE role = 'admin' ORDER BY id ASC"
    ).fetchall()

    # Mapeia itens de cada pedido para exibição rápida no painel
    itens_por_pedido = {}
    for p in pedidos:
        itens_por_pedido[p["id"]] = conn.execute(
            "SELECT * FROM order_items WHERE order_id = ?", (p["id"],)
        ).fetchall()

    resumo = {
        "total_pedidos": len(pedidos),
        "aguardando_pix": sum(1 for p in pedidos if p["status"] == "aguardando_pix"),
        "faturamento_confirmado": sum(
            float(p["total"]) for p in pedidos if p["status"] in ("pago", "em_producao", "enviado")
        ),
        "produtos_ativos": sum(1 for pr in produtos if pr["active"] == 1),
    }
    conn.close()
    return render_template(
        "admin.html",
        produtos=produtos,
        pedidos=pedidos,
        itens_por_pedido=itens_por_pedido,
        admins=admins,
        resumo=resumo,
    )


@app.route("/admin/settings", methods=["POST"])
@admin_required
def admin_update_settings():
    pix_key = request.form.get("pix_key", "").strip()
    pix_name = request.form.get("pix_name", "").strip()
    pix_city = request.form.get("pix_city", "").strip()
    store_notice = request.form.get("store_notice", "").strip()

    if not pix_key:
        flash("A chave PIX não pode ficar vazia.", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    updates = {
        "pix_key": pix_key,
        "pix_name": pix_name or "SOVIET LUNA",
        "pix_city": pix_city or "BRASIL",
        "store_notice": store_notice,
    }
    for k, v in updates.items():
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (k, v),
        )
    conn.commit()
    conn.close()
    flash("Configurações de PIX e da loja atualizadas!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/products/add", methods=["POST"])
@admin_required
def admin_add_product():
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "adesivos").strip()
    price = float(request.form.get("price", "0").replace(",", ".") or 0)
    stock = int(request.form.get("stock", "10") or 10)
    phrase = request.form.get("phrase", "").strip()
    description = request.form.get("description", "").strip()
    badge = request.form.get("badge", "").strip().upper()
    image_url = request.form.get("image_preset", "/static/images/luna/arte/luna-soviet-hero.png").strip()

    file = request.files.get("image_file")
    if file and file.filename and _allowed_file(file.filename):
        filename = f"{secrets.token_hex(4)}_{secure_filename(file.filename)}"
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
        image_url = f"/static/images/uploads/{filename}"

    slug_base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "produto"
    slug = f"{slug_base}-{secrets.token_hex(2)}"

    conn = get_db()
    conn.execute(
        """
        INSERT INTO products (slug, name, category, price, stock, phrase, description, image_url, badge)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (slug, name, category, price, stock, phrase, description, image_url, badge),
    )
    conn.commit()
    conn.close()
    flash(f"Produto '{name}' adicionado ao catálogo!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/products/<int:product_id>/update", methods=["POST"])
@admin_required
def admin_update_product(product_id: int):
    price = float(request.form.get("price", "0").replace(",", ".") or 0)
    stock = int(request.form.get("stock", "0") or 0)
    active = 1 if request.form.get("active") == "1" else 0
    conn = get_db()
    conn.execute(
        "UPDATE products SET price = ?, stock = ?, active = ? WHERE id = ?",
        (price, stock, active, product_id),
    )
    conn.commit()
    conn.close()
    flash("Produto atualizado!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def admin_update_order_status(order_id: int):
    status = request.form.get("status", "aguardando_pix")
    if status not in ("aguardando_pix", "pago", "em_producao", "enviado", "cancelado"):
        flash("Status inválido.", "error")
        return redirect(url_for("admin_dashboard"))
    conn = get_db()
    conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    conn.commit()
    conn.close()
    flash("Status do pedido atualizado!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/password", methods=["POST"])
@admin_required
def admin_change_password():
    new_pwd = request.form.get("new_password", "")
    if len(new_pwd) < 6:
        flash("A nova senha precisa ter pelo menos 6 caracteres.", "error")
        return redirect(url_for("admin_dashboard"))
    user = _current_user()
    conn = get_db()
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_pwd), user["id"]),
    )
    conn.commit()
    conn.close()
    flash("Sua senha de administrador foi atualizada!", "success")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=True)
