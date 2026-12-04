"""Aplicação principal Flask da loja sovietLuna."""

import os
import secrets
import re
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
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
from markupsafe import Markup, escape
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from db import BASE_DIR, get_db, init_db, placeholder_for
from pix import gerar_payload_pix, gerar_qrcode_base64

UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "images", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app = Flask(__name__)
app.secret_key = os.environ.get("SOVIETLUNA_SECRET") or secrets.token_hex(32)
if not os.environ.get("SOVIETLUNA_SECRET"):
    app.logger.warning(
        "SOVIETLUNA_SECRET não definida: usando chave aleatória (sessões caem ao reiniciar). "
        "Defina a variável em produção."
    )
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
init_db()


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _salvar_upload(file) -> str | None:
    """Salva uma imagem enviada e devolve a URL pública, ou None se inválida."""
    if not file or not file.filename or not _allowed_file(file.filename):
        return None
    filename = f"{secrets.token_hex(4)}_{secure_filename(file.filename)}"
    file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
    return f"/static/images/uploads/{filename}"


def _parse_price(raw: str | None, default: float | None = 0.0) -> float | None:
    """Converte preço digitado em pt-BR ('19,90' / 'R$ 19,90') em float."""
    text = (raw or "").replace("R$", "").strip()
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return max(0.0, float(text))
    except (TypeError, ValueError):
        return default


def _parse_int(raw: str | None, default: int = 0) -> int:
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return default


def _slugify(text: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return base or secrets.token_hex(3)


def _endereco_completo(addr) -> str:
    """Monta a linha de entrega a partir de um endereço salvo."""
    if not addr:
        return ""
    partes = [f"{addr['street']}, {addr['number']}"]
    if addr["complement"]:
        partes.append(addr["complement"])
    if addr["district"]:
        partes.append(addr["district"])
    partes.append(f"{addr['city']} - {addr['state']}")
    partes.append(f"CEP {addr['cep']}")
    return " • ".join(partes)


def _enderecos_do_usuario(user_id: int):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM addresses WHERE user_id = ? ORDER BY is_default DESC, id DESC",
        (user_id,),
    ).fetchall()
    conn.close()
    return rows


def _pagamentos_do_usuario(user_id: int):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM payment_profiles WHERE user_id = ? ORDER BY id DESC",
        (user_id,),
    ).fetchall()
    conn.close()
    return rows


def _frete() -> float:
    """Valor fixo de frete (Correios · Butantã) embutido nos pedidos."""
    try:
        return max(0.0, float(_get_settings().get("shipping_fee", "0").replace(",", ".")))
    except (TypeError, ValueError):
        return 0.0


def _smtp_enviar(destino: str, assunto: str, corpo: str) -> tuple[bool, str]:
    """Envia um e-mail pelo SMTP configurado. Retorna (ok, mensagem_de_erro)."""
    cfg = _get_settings()
    host = cfg.get("smtp_host", "").strip()
    if not host:
        return False, "Servidor SMTP não configurado."

    try:
        port = int(cfg.get("smtp_port") or 587)
    except ValueError:
        port = 587
    usuario = cfg.get("smtp_user", "").strip()
    # A senha de app do Gmail é mostrada com espaços; o SMTP quer sem espaços.
    senha = re.sub(r"\s+", "", cfg.get("smtp_password", ""))
    remetente = cfg.get("smtp_from", "").strip() or usuario
    usar_tls = cfg.get("smtp_tls", "1") == "1"

    if not remetente:
        return False, "Preencha o remetente (From) ou o usuário SMTP."

    msg = EmailMessage()
    msg["Subject"] = assunto
    # Mostra "sovietLuna" como nome do remetente, a menos que o admin já
    # tenha escrito um nome no campo (ex.: "Loja <email@gmail.com>").
    msg["From"] = remetente if "<" in remetente else formataddr(("sovietLuna", remetente))
    msg["To"] = destino
    msg.set_content(corpo)

    try:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            smtp.ehlo()
            if usar_tls:
                smtp.starttls()
                smtp.ehlo()
            if usuario:
                smtp.login(usuario, senha)
            smtp.send_message(msg)
        return True, ""
    except smtplib.SMTPAuthenticationError:
        return (
            False,
            "O servidor recusou o usuário/senha. No Gmail, ative a verificação em 2 etapas "
            "e use uma senha de app de 16 caracteres (não a senha normal).",
        )
    except smtplib.SMTPServerDisconnected:
        return (
            False,
            "O servidor encerrou a conexão. Confira servidor/porta (587), TLS ligado e, "
            "no Gmail, gere uma nova senha de app.",
        )
    except smtplib.SMTPException as exc:
        return False, f"Erro de SMTP: {exc}"
    except OSError as exc:
        return False, f"Não foi possível conectar ao servidor: {exc}"


def _enviar_email_confirmacao(destino: str, nome: str, link: str) -> bool:
    """Envia o link de confirmação via SMTP configurado no painel."""
    corpo = f"""Olá, {nome}!

Para ativar sua conta na sovietLuna e poder comprar, confirme seu e-mail clicando no link abaixo:

{link}

Se este e-mail caiu no spam, marque como "Não é spam" para receber nossos avisos de pedido.

Se você não criou esta conta, ignore esta mensagem.

Comitê Central Felino — sovietLuna
"""
    ok, erro = _smtp_enviar(destino, "Confirme sua conta na sovietLuna", corpo)
    if not ok:
        if erro == "Servidor SMTP não configurado.":
            app.logger.warning(
                "SMTP não configurado. Link de confirmação para %s: %s", destino, link
            )
        else:
            app.logger.error("Falha ao enviar confirmação para %s: %s", destino, erro)
    return ok


@app.template_filter("emphasize")
def emphasize(text: str | None) -> Markup:
    """Converte *palavra* em <em>palavra</em> com escape seguro."""
    escaped = str(escape(text or ""))
    return Markup(re.sub(r"\*(.+?)\*", r"<em>\1</em>", escaped))


def _get_settings() -> dict[str, str]:
    conn = get_db()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    return {row["key"]: row["value"] for row in rows}


def _link_confirmacao(token: str) -> str:
    """Gera o link absoluto de confirmação, respeitando a URL pública configurada."""
    base = (_get_settings().get("site_url") or "").strip().rstrip("/")
    caminho = url_for("confirm_email", token=token)
    if base:
        return f"{base}{caminho}"
    return url_for("confirm_email", token=token, _external=True)


def _current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    user = conn.execute(
        "SELECT id, name, email, role, email_verified FROM users WHERE id = ?", (uid,)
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
    user = _current_user()
    return {
        "current_user": user,
        "site_settings": _get_settings(),
        "enderecos_usuario": _enderecos_do_usuario(user["id"]) if user else [],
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
    planos = conn.execute(
        "SELECT * FROM subscription_plans WHERE active = 1 ORDER BY months ASC"
    ).fetchall()
    posts_recentes = conn.execute(
        "SELECT * FROM posts WHERE active = 1 ORDER BY id DESC LIMIT 6"
    ).fetchall()
    conn.close()

    fotos_luna = [p["image_url"] for p in posts_recentes if p["image_url"]][:6] or [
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
        planos=planos,
        posts_recentes=posts_recentes,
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
            if not user["email_verified"] and user["role"] != "admin":
                flash(
                    "Confirme seu e-mail antes de entrar. Verifique a caixa de entrada "
                    "ou reenvie o link abaixo.",
                    "info",
                )
                return render_template("login.html", email=email)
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
        confirm = request.form.get("password_confirm", "")

        if len(name) < 2 or "@" not in email or len(password) < 6:
            flash("Preencha nome, e-mail válido e senha com pelo menos 6 caracteres.", "error")
            return render_template("register.html")
        if password != confirm:
            flash("As senhas não conferem. Digite a mesma senha nos dois campos.", "error")
            return render_template("register.html")

        conn = get_db()
        existing = conn.execute(
            "SELECT id, role, email_verified FROM users WHERE LOWER(email) = ?", (email,)
        ).fetchone()
        if existing and (existing["email_verified"] or existing["role"] == "admin"):
            conn.close()
            flash("Já existe uma conta com esse e-mail. Faça login.", "error")
            return render_template("register.html")

        token = secrets.token_urlsafe(32)
        if existing:
            # Cadastro pendente (link não chegou/expirou): reenvia um link novo
            # em vez de travar a pessoa. Nome e senha NÃO mudam, para que
            # terceiros não consigam assumir uma conta pendente alheia; quem
            # confirma pelo link entra direto na conta.
            conn.execute(
                """
                UPDATE users
                SET verify_token = ?, verify_sent_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (token, existing["id"]),
            )
            row = conn.execute(
                "SELECT name FROM users WHERE id = ?", (existing["id"],)
            ).fetchone()
            name = row["name"]
            flash(
                "Você já tinha um cadastro pendente com este e-mail: enviamos um novo "
                "link de confirmação. Sua senha continua a do primeiro cadastro.",
                "info",
            )
        else:
            conn.execute(
                """
                INSERT INTO users
                    (name, email, password_hash, role, email_verified, verify_token, verify_sent_at)
                VALUES (?, ?, ?, 'client', 0, ?, datetime('now', 'localtime'))
                """,
                (name, email, generate_password_hash(password), token),
            )
        conn.commit()
        conn.close()

        link = _link_confirmacao(token)
        enviado = _enviar_email_confirmacao(email, name, link)
        return render_template(
            "verificacao_enviada.html",
            email=email,
            enviado=enviado,
            dev_link=link if (app.debug and not enviado) else None,
        )
    return render_template("register.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Sessão encerrada.", "info")
    return redirect(url_for("index"))


@app.route("/confirmar/<token>")
def confirm_email(token: str):
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE verify_token = ?", (token,)
    ).fetchone()
    if not user:
        conn.close()
        flash("Link de confirmação inválido ou já utilizado.", "error")
        return redirect(url_for("login"))

    conn.execute(
        "UPDATE users SET email_verified = 1, verify_token = NULL WHERE id = ?",
        (user["id"],),
    )
    conn.commit()
    conn.close()
    session["user_id"] = user["id"]
    flash("E-mail confirmado! Bem-vindo(a) à sovietLuna.", "success")
    return redirect(url_for("account"))


@app.route("/reenviar-confirmacao", methods=["POST"])
def resend_confirmation():
    email = request.form.get("email", "").strip().lower()
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE LOWER(email) = ? AND email_verified = 0",
        (email,),
    ).fetchone()
    if user:
        token = secrets.token_urlsafe(32)
        conn.execute(
            """
            UPDATE users SET verify_token = ?, verify_sent_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (token, user["id"]),
        )
        conn.commit()
        link = _link_confirmacao(token)
        _enviar_email_confirmacao(user["email"], user["name"], link)
    conn.close()
    flash(
        "Se houver um cadastro pendente para este e-mail, enviamos um novo link de confirmação.",
        "info",
    )
    return redirect(url_for("login"))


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


# ----------------- CONTA DO CLIENTE & ENDEREÇOS -----------------


@app.route("/conta")
@login_required
def account():
    user = _current_user()
    return render_template(
        "account.html",
        enderecos=_enderecos_do_usuario(user["id"]),
        pagamentos=_pagamentos_do_usuario(user["id"]),
        pedidos_count=0,
    )


@app.route("/conta/enderecos", methods=["POST"])
@login_required
def add_address():
    user = _current_user()
    label = request.form.get("label", "").strip() or "Casa"
    cep = re.sub(r"\D", "", request.form.get("cep", ""))
    street = request.form.get("street", "").strip()
    number = request.form.get("number", "").strip()
    complement = request.form.get("complement", "").strip()
    district = request.form.get("district", "").strip()
    city = request.form.get("city", "").strip()
    state = request.form.get("state", "").strip().upper()[:2]

    if len(cep) != 8 or not street or not number or not city or len(state) != 2:
        flash(
            "Informe o CEP com 8 dígitos, rua, número, cidade e UF para salvar o endereço.",
            "error",
        )
        return redirect(url_for("account"))

    conn = get_db()
    total = conn.execute(
        "SELECT COUNT(*) FROM addresses WHERE user_id = ?", (user["id"],)
    ).fetchone()[0]
    is_default = 1 if total == 0 or request.form.get("is_default") else 0
    if is_default:
        conn.execute(
            "UPDATE addresses SET is_default = 0 WHERE user_id = ?", (user["id"],)
        )
    conn.execute(
        """
        INSERT INTO addresses
            (user_id, label, cep, street, number, complement, district, city, state, is_default)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user["id"],
            label,
            cep,
            street,
            number,
            complement,
            district,
            city,
            state,
            is_default,
        ),
    )
    conn.commit()
    conn.close()
    flash("Endereço salvo!", "success")
    return redirect(url_for("account"))


@app.route("/conta/enderecos/<int:address_id>/default", methods=["POST"])
@login_required
def set_default_address(address_id: int):
    user = _current_user()
    conn = get_db()
    dono = conn.execute(
        "SELECT id FROM addresses WHERE id = ? AND user_id = ?",
        (address_id, user["id"]),
    ).fetchone()
    if dono:
        conn.execute(
            "UPDATE addresses SET is_default = 0 WHERE user_id = ?", (user["id"],)
        )
        conn.execute(
            "UPDATE addresses SET is_default = 1 WHERE id = ?", (address_id,)
        )
        conn.commit()
        flash("Endereço principal atualizado.", "success")
    conn.close()
    return redirect(url_for("account"))


@app.route("/conta/enderecos/<int:address_id>/delete", methods=["POST"])
@login_required
def delete_address(address_id: int):
    user = _current_user()
    conn = get_db()
    conn.execute(
        "DELETE FROM addresses WHERE id = ? AND user_id = ?",
        (address_id, user["id"]),
    )
    conn.commit()
    conn.close()
    flash("Endereço removido.", "info")
    return redirect(url_for("account"))


@app.route("/conta/pagamentos", methods=["POST"])
@login_required
def add_payment_profile():
    user = _current_user()
    kind = request.form.get("kind", "").strip()
    label = request.form.get("label", "").strip()
    conn = get_db()

    if kind == "card":
        brand = request.form.get("card_brand", "").strip()
        last4 = re.sub(r"\D", "", request.form.get("card_last4", ""))
        holder = request.form.get("card_holder", "").strip()
        expiry = request.form.get("card_expiry", "").strip()
        if len(last4) != 4 or not brand or not holder or not re.match(r"^\d{2}/\d{2}$", expiry):
            conn.close()
            flash("Informe bandeira, os 4 últimos dígitos, nome impresso e validade (MM/AA).", "error")
            return redirect(url_for("account"))
        conn.execute(
            """
            INSERT INTO payment_profiles
                (user_id, kind, label, card_brand, card_last4, card_holder, card_expiry)
            VALUES (?, 'card', ?, ?, ?, ?, ?)
            """,
            (user["id"], label or "Cartão", brand, last4, holder, expiry),
        )
        flash("Cartão salvo (guardamos apenas o final do número).", "success")
    elif kind == "bank":
        bank_name = request.form.get("bank_name", "").strip()
        agency = re.sub(r"\D", "", request.form.get("bank_agency", ""))
        account = re.sub(r"[^0-9-]", "", request.form.get("bank_account", ""))
        account_type = request.form.get("bank_account_type", "").strip()
        holder = request.form.get("bank_holder", "").strip()
        if not bank_name or not agency or not account or not holder:
            conn.close()
            flash("Informe banco, agência, conta e titular para o débito automático.", "error")
            return redirect(url_for("account"))
        conn.execute(
            """
            INSERT INTO payment_profiles
                (user_id, kind, label, bank_name, bank_agency, bank_account,
                 bank_account_type, bank_holder)
            VALUES (?, 'bank', ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                label or "Débito automático",
                bank_name,
                agency,
                account,
                account_type,
                holder,
            ),
        )
        flash("Dados bancários salvos para débito automático.", "success")
    else:
        conn.close()
        flash("Tipo de pagamento inválido.", "error")
        return redirect(url_for("account"))

    conn.commit()
    conn.close()
    return redirect(url_for("account"))


@app.route("/conta/pagamentos/<int:profile_id>/delete", methods=["POST"])
@login_required
def delete_payment_profile(profile_id: int):
    user = _current_user()
    conn = get_db()
    conn.execute(
        "DELETE FROM payment_profiles WHERE id = ? AND user_id = ?",
        (profile_id, user["id"]),
    )
    conn.commit()
    conn.close()
    flash("Forma de pagamento removida.", "info")
    return redirect(url_for("account"))


# ----------------- DIÁRIO / FEED DA LUNA -----------------


@app.route("/diario")
def diario():
    conn = get_db()
    posts = conn.execute(
        "SELECT * FROM posts WHERE active = 1 ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return render_template("diario.html", posts=posts)


@app.route("/diario/<slug>")
def diario_post(slug: str):
    conn = get_db()
    post = conn.execute(
        "SELECT * FROM posts WHERE slug = ? AND active = 1", (slug,)
    ).fetchone()
    conn.close()
    if not post:
        flash("Publicação não encontrada.", "error")
        return redirect(url_for("diario"))
    return render_template("post.html", post=post)


PAYMENT_METHODS = {"pix", "debito", "credito"}


def _normalizar_pagamento(payment_method: str | None, installments) -> tuple[str, int]:
    """Valida a forma de pagamento e o número de parcelas."""
    method = (payment_method or "pix").strip().lower()
    if method not in PAYMENT_METHODS:
        method = "pix"
    parcelas = 1
    if method == "credito":
        try:
            parcelas = min(12, max(1, int(installments or 1)))
        except (TypeError, ValueError):
            parcelas = 1
    return method, parcelas


@app.route("/api/checkout", methods=["POST"])
def api_checkout():
    """Cria um pedido e gera PIX ou registra a forma de pagamento escolhida."""
    user = _current_user()
    if not user:
        return (
            jsonify(
                {
                    "error": "Entre ou crie sua conta para finalizar a compra.",
                    "login_url": url_for("login", next=url_for("index")),
                }
            ),
            401,
        )
    if user["role"] != "admin" and not user["email_verified"]:
        return (
            jsonify(
                {
                    "error": "Confirme seu e-mail antes de comprar.",
                    "login_url": url_for("login"),
                }
            ),
            403,
        )

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    address_id = _parse_int(data.get("address_id"), 0)
    notes = (data.get("notes") or "").strip()
    payment_method, installments = _normalizar_pagamento(
        data.get("payment_method"), data.get("installments")
    )

    if not items:
        return jsonify({"error": "Seu carrinho está vazio."}), 400
    if not address_id:
        return jsonify({"error": "Escolha um endereço de entrega."}), 400

    conn = get_db()
    endereco = conn.execute(
        "SELECT * FROM addresses WHERE id = ? AND user_id = ?",
        (address_id, user["id"]),
    ).fetchone()
    if not endereco:
        conn.close()
        return jsonify({"error": "Endereço inválido. Atualize seus dados e tente de novo."}), 400

    customer_name = user["name"]
    customer_email = user["email"]
    shipping_address = _endereco_completo(endereco)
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

    total += _frete()

    settings = _get_settings()
    pix_key = settings.get("pix_key", "joaofmn8805@gmail.com")
    pix_name = settings.get("pix_name", "JOAO SOVIET LUNA")
    pix_city = settings.get("pix_city", "BRASIL")

    order_code = f"SL-{secrets.token_hex(3).upper()}"
    pix_payload = ""
    if payment_method == "pix":
        txid = re.sub(r"[^A-Za-z0-9]", "", order_code)
        pix_payload = gerar_payload_pix(
            chave_pix=pix_key,
            nome_recebedor=pix_name,
            cidade=pix_city,
            valor=total,
            txid=txid,
        )

    user_id = user["id"]
    status = "aguardando_pix" if payment_method == "pix" else "aguardando_pagamento"

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO orders (
            order_code, user_id, customer_name, customer_email,
            shipping_address, notes, total, status, payment_method,
            installments, pix_key_used, pix_payload
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            order_code,
            user_id,
            customer_name,
            customer_email,
            shipping_address,
            notes,
            round(total, 2),
            status,
            payment_method,
            installments,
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

    user = _current_user()
    if not user:
        conn.close()
        flash("Entre na sua conta para ver este pedido.", "info")
        return redirect(url_for("login", next=request.path))
    if pedido["user_id"] != user["id"] and user["role"] != "admin":
        conn.close()
        flash("Pedido não encontrado.", "error")
        return redirect(url_for("index"))

    itens = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ?", (pedido["id"],)
    ).fetchall()
    conn.close()

    subtotal = sum(float(i["unit_price"]) * i["quantity"] for i in itens)
    shipping_fee = round(float(pedido["total"]) - subtotal, 2)

    settings = _get_settings()
    qr_data_uri = (
        gerar_qrcode_base64(pedido["pix_payload"])
        if pedido["pix_payload"]
        else None
    )
    card_link = ""
    if pedido["payment_method"] == "debito":
        card_link = settings.get("debit_payment_link", "")
    elif pedido["payment_method"] == "credito":
        card_link = settings.get("credit_payment_link", "")

    return render_template(
        "checkout.html",
        pedido=pedido,
        itens=itens,
        subtotal=subtotal,
        shipping_fee=shipping_fee,
        qr_data_uri=qr_data_uri,
        card_link=card_link,
    )


# ----------------- ASSINATURA DE KITS MENSAIS -----------------


@app.route("/assinatura", methods=["GET", "POST"])
def subscription():
    conn = get_db()
    if request.method == "POST":
        user = _current_user()
        if not user:
            conn.close()
            flash("Entre ou crie sua conta para assinar o Kit Luna.", "info")
            return redirect(url_for("login", next=url_for("subscription")))

        plan_id = _parse_int(request.form.get("plan_id"), 0)
        plano = conn.execute(
            "SELECT * FROM subscription_plans WHERE id = ? AND active = 1",
            (plan_id,),
        ).fetchone()
        address_id = _parse_int(request.form.get("address_id"), 0)
        endereco = conn.execute(
            "SELECT * FROM addresses WHERE id = ? AND user_id = ?",
            (address_id, user["id"]),
        ).fetchone()
        phone = request.form.get("phone", "").strip()
        notes = request.form.get("notes", "").strip()
        payment_method, installments = _normalizar_pagamento(
            request.form.get("payment_method"), request.form.get("installments")
        )

        if not plano:
            conn.close()
            flash("Escolha um plano de assinatura válido.", "error")
            return redirect(url_for("subscription"))
        if not endereco:
            conn.close()
            flash("Cadastre e escolha um endereço de entrega para assinar.", "error")
            return redirect(url_for("account"))

        customer_name = user["name"]
        customer_email = user["email"]
        shipping_address = _endereco_completo(endereco)

        settings = _get_settings()
        code = f"AS-{secrets.token_hex(3).upper()}"
        pix_payload = ""
        if payment_method == "pix":
            txid = re.sub(r"[^A-Za-z0-9]", "", code)
            pix_payload = gerar_payload_pix(
                chave_pix=settings.get("pix_key", "joaofmn8805@gmail.com"),
                nome_recebedor=settings.get("pix_name", "JOAO SOVIET LUNA"),
                cidade=settings.get("pix_city", "BRASIL"),
                valor=float(plano["price"]),
                txid=txid,
            )

        conn.execute(
            """
            INSERT INTO subscriptions (
                code, plan_id, customer_name, customer_email, phone,
                shipping_address, plan_name, price, payment_method,
                installments, pix_payload, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                plano["id"],
                customer_name,
                customer_email,
                phone,
                shipping_address,
                plano["name"],
                float(plano["price"]),
                payment_method,
                installments,
                pix_payload,
                notes,
            ),
        )
        conn.commit()
        conn.close()
        flash("Assinatura registrada! Confira as instruções de pagamento.", "success")
        return redirect(url_for("subscription_confirmation", code=code))

    planos = conn.execute(
        "SELECT * FROM subscription_plans WHERE active = 1 ORDER BY months ASC"
    ).fetchall()
    conn.close()
    return render_template("assinatura.html", planos=planos)


@app.route("/assinatura/<code>")
def subscription_confirmation(code: str):
    conn = get_db()
    assinatura = conn.execute(
        "SELECT * FROM subscriptions WHERE code = ?", (code,)
    ).fetchone()
    conn.close()
    if not assinatura:
        flash("Assinatura não encontrada.", "error")
        return redirect(url_for("subscription"))

    user = _current_user()
    if not user:
        flash("Entre na sua conta para ver esta assinatura.", "info")
        return redirect(url_for("login", next=request.path))
    if (
        assinatura["customer_email"].lower() != user["email"].lower()
        and user["role"] != "admin"
    ):
        flash("Assinatura não encontrada.", "error")
        return redirect(url_for("subscription"))

    settings = _get_settings()
    qr_data_uri = (
        gerar_qrcode_base64(assinatura["pix_payload"])
        if assinatura["pix_payload"]
        else None
    )
    card_link = ""
    if assinatura["payment_method"] == "debito":
        card_link = settings.get("debit_payment_link", "")
    elif assinatura["payment_method"] == "credito":
        card_link = settings.get("credit_payment_link", "")

    return render_template(
        "assinatura_confirmacao.html",
        assinatura=assinatura,
        qr_data_uri=qr_data_uri,
        card_link=card_link,
    )


# ----------------- PAINEL ADMIN (JOÃO & ESPOSA) -----------------


@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = get_db()
    produtos = conn.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    pedidos = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    assinaturas = conn.execute(
        "SELECT * FROM subscriptions ORDER BY id DESC"
    ).fetchall()
    planos = conn.execute(
        "SELECT * FROM subscription_plans ORDER BY months ASC"
    ).fetchall()
    admins = conn.execute(
        "SELECT id, name, email, created_at FROM users WHERE role = 'admin' ORDER BY id ASC"
    ).fetchall()
    posts = conn.execute("SELECT * FROM posts ORDER BY id DESC").fetchall()
    pendentes = conn.execute(
        """
        SELECT id, name, email, created_at FROM users
        WHERE role = 'client' AND email_verified = 0
        ORDER BY id DESC
        """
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
        "assinaturas_ativas": sum(1 for a in assinaturas if a["status"] == "ativa"),
    }
    conn.close()
    return render_template(
        "admin.html",
        produtos=produtos,
        pedidos=pedidos,
        itens_por_pedido=itens_por_pedido,
        assinaturas=assinaturas,
        planos=planos,
        admins=admins,
        posts=posts,
        pendentes=pendentes,
        resumo=resumo,
    )


@app.route("/admin/settings", methods=["POST"])
@admin_required
def admin_update_settings():
    pix_key = request.form.get("pix_key", "").strip()
    pix_name = request.form.get("pix_name", "").strip()
    pix_city = request.form.get("pix_city", "").strip()

    if not pix_key:
        flash("A chave PIX não pode ficar vazia.", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    updates = {
        "pix_key": pix_key,
        "pix_name": pix_name or "SOVIET LUNA",
        "pix_city": pix_city or "BRASIL",
        "debit_payment_link": request.form.get("debit_payment_link", "").strip(),
        "credit_payment_link": request.form.get("credit_payment_link", "").strip(),
        "subscription_notice": request.form.get("subscription_notice", "").strip(),
        "shipping_fee": f"{(_parse_price(request.form.get('shipping_fee'), default=0.0) or 0.0):.2f}",
        "shipping_note": request.form.get("shipping_note", "").strip(),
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


@app.route("/admin/site", methods=["POST"])
@admin_required
def admin_update_site():
    """Personalização simples dos textos e da imagem principal da loja."""
    keys = (
        "store_notice",
        "hero_eyebrow",
        "hero_title",
        "hero_lead",
        "hero_caption",
        "manifesto",
        "footer_text",
        "instagram_url",
        "instagram_handle",
        "feed_title",
        "feed_intro",
    )
    updates = {key: request.form.get(key, "").strip() for key in keys}

    hero_upload = _salvar_upload(request.files.get("hero_image_file"))
    hero_url = request.form.get("hero_image", "").strip()
    if hero_upload:
        updates["hero_image"] = hero_upload
    elif hero_url:
        updates["hero_image"] = hero_url

    conn = get_db()
    for key, value in updates.items():
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
    conn.commit()
    conn.close()
    flash("Personalização do site salva!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/products/add", methods=["POST"])
@admin_required
def admin_add_product():
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "adesivos").strip()
    price = _parse_price(request.form.get("price"), default=None)
    stock = _parse_int(request.form.get("stock"), 10)
    phrase = request.form.get("phrase", "").strip()
    description = request.form.get("description", "").strip()
    badge = request.form.get("badge", "").strip().upper()
    image_url = request.form.get("image_url", "").strip()

    if not name:
        flash("O nome do produto é obrigatório.", "error")
        return redirect(url_for("admin_dashboard"))
    if price is None:
        flash("Preço inválido. Use, por exemplo, 19,90.", "error")
        return redirect(url_for("admin_dashboard"))

    uploaded = _salvar_upload(request.files.get("image_file"))
    if uploaded:
        image_url = uploaded
    if not image_url:
        image_url = placeholder_for(category)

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
    conn = get_db()
    produto = conn.execute(
        "SELECT * FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    if not produto:
        conn.close()
        flash("Produto não encontrado.", "error")
        return redirect(url_for("admin_dashboard"))

    name = request.form.get("name", "").strip() or produto["name"]
    category = request.form.get("category", produto["category"]).strip() or produto["category"]
    price = _parse_price(request.form.get("price"), default=None)
    stock = _parse_int(request.form.get("stock"), produto["stock"])
    phrase = request.form.get("phrase", "").strip()
    description = request.form.get("description", "").strip() or produto["description"]
    badge = request.form.get("badge", "").strip().upper()
    active = 1 if request.form.get("active") == "1" else 0
    image_url = request.form.get("image_url", "").strip() or produto["image_url"]

    if price is None:
        conn.close()
        flash("Preço inválido. Use, por exemplo, 19,90.", "error")
        return redirect(url_for("admin_dashboard"))

    uploaded = _salvar_upload(request.files.get("image_file"))
    if uploaded:
        image_url = uploaded

    conn.execute(
        """
        UPDATE products
        SET name = ?, category = ?, price = ?, stock = ?, phrase = ?,
            description = ?, image_url = ?, badge = ?, active = ?
        WHERE id = ?
        """,
        (
            name,
            category,
            price,
            stock,
            phrase,
            description,
            image_url,
            badge,
            active,
            product_id,
        ),
    )
    conn.commit()
    conn.close()
    flash(f"Produto '{name}' atualizado!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def admin_update_order_status(order_id: int):
    status = request.form.get("status", "aguardando_pix")
    if status not in (
        "aguardando_pix",
        "aguardando_pagamento",
        "pago",
        "em_producao",
        "enviado",
        "cancelado",
    ):
        flash("Status inválido.", "error")
        return redirect(url_for("admin_dashboard"))
    conn = get_db()
    conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    conn.commit()
    conn.close()
    flash("Status do pedido atualizado!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/subscriptions/<int:subscription_id>/status", methods=["POST"])
@admin_required
def admin_update_subscription_status(subscription_id: int):
    status = request.form.get("status", "pendente")
    if status not in ("pendente", "ativa", "pausada", "cancelada"):
        flash("Status de assinatura inválido.", "error")
        return redirect(url_for("admin_dashboard"))
    conn = get_db()
    conn.execute(
        "UPDATE subscriptions SET status = ? WHERE id = ?",
        (status, subscription_id),
    )
    conn.commit()
    conn.close()
    flash("Status da assinatura atualizado!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/plans/<int:plan_id>/update", methods=["POST"])
@admin_required
def admin_update_plan(plan_id: int):
    conn = get_db()
    plano = conn.execute(
        "SELECT * FROM subscription_plans WHERE id = ?", (plan_id,)
    ).fetchone()
    if not plano:
        conn.close()
        flash("Plano não encontrado.", "error")
        return redirect(url_for("admin_dashboard"))

    name = request.form.get("name", "").strip() or plano["name"]
    price = _parse_price(request.form.get("price"), default=None)
    months = _parse_int(request.form.get("months"), plano["months"])
    description = request.form.get("description", "").strip() or plano["description"]
    active = 1 if request.form.get("active") == "1" else 0

    if price is None:
        conn.close()
        flash("Preço do plano inválido.", "error")
        return redirect(url_for("admin_dashboard"))

    conn.execute(
        """
        UPDATE subscription_plans
        SET name = ?, price = ?, months = ?, description = ?, active = ?
        WHERE id = ?
        """,
        (name, price, months, description, active, plan_id),
    )
    conn.commit()
    conn.close()
    flash(f"Plano '{name}' atualizado!", "success")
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


@app.route("/admin/admins", methods=["POST"])
@admin_required
def admin_add_admin():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if "@" not in email:
        flash("Informe um e-mail válido para o novo administrador.", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    existente = conn.execute(
        "SELECT * FROM users WHERE LOWER(email) = ?", (email,)
    ).fetchone()
    if existente:
        conn.execute(
            "UPDATE users SET role = 'admin', name = ? WHERE id = ?",
            (name or existente["name"], existente["id"]),
        )
        flash(f"{email} agora é administrador.", "success")
    else:
        if len(password) < 6:
            conn.close()
            flash("Para criar um admin novo, informe uma senha com 6+ caracteres.", "error")
            return redirect(url_for("admin_dashboard"))
        if len(name) < 2:
            name = "Administrador"
        conn.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
            (name, email, generate_password_hash(password)),
        )
        flash(f"Conta admin criada para {email}.", "success")
    conn.commit()
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/admins/<int:user_id>/remove", methods=["POST"])
@admin_required
def admin_remove_admin(user_id: int):
    user = _current_user()
    if user_id == user["id"]:
        flash("Você não pode remover a própria conta de administrador.", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    alvo = conn.execute(
        "SELECT * FROM users WHERE id = ? AND role = 'admin'", (user_id,)
    ).fetchone()
    total = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role = 'admin'"
    ).fetchone()[0]
    if alvo and total > 1:
        conn.execute("UPDATE users SET role = 'client' WHERE id = ?", (user_id,))
        conn.commit()
        flash("Acesso de administrador removido.", "info")
    elif not alvo:
        flash("Administrador não encontrado.", "error")
    else:
        flash("É preciso manter pelo menos um administrador.", "error")
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/products/<int:product_id>/stock", methods=["POST"])
@admin_required
def admin_add_stock(product_id: int):
    qty = _parse_int(request.form.get("qty"), 0)
    if qty <= 0:
        flash("Informe uma quantidade maior que zero.", "error")
        return redirect(url_for("admin_dashboard"))
    conn = get_db()
    conn.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (qty, product_id))
    conn.commit()
    conn.close()
    flash(f"Estoque reposto com +{qty} unidade(s).", "success")
    return redirect(url_for("admin_dashboard"))


def _slug_post_unico(conn, titulo: str) -> str:
    base = _slugify(titulo)
    slug = base
    contador = 2
    while conn.execute("SELECT 1 FROM posts WHERE slug = ?", (slug,)).fetchone():
        slug = f"{base}-{contador}"
        contador += 1
    return slug


@app.route("/admin/posts", methods=["POST"])
@admin_required
def admin_add_post():
    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()
    image_url = request.form.get("image_url", "").strip()
    instagram_url = request.form.get("instagram_url", "").strip()
    if not title:
        flash("Dê um título para a publicação.", "error")
        return redirect(url_for("admin_dashboard"))

    upload = _salvar_upload(request.files.get("image_file"))
    if upload:
        image_url = upload
    if not image_url and not body:
        flash("Adicione uma foto ou um texto para publicar.", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    conn.execute(
        """
        INSERT INTO posts (slug, title, body, image_url, instagram_url)
        VALUES (?, ?, ?, ?, ?)
        """,
        (_slug_post_unico(conn, title), title, body, image_url, instagram_url),
    )
    conn.commit()
    conn.close()
    flash("Publicação adicionada ao Diário da Luna!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/posts/<int:post_id>/update", methods=["POST"])
@admin_required
def admin_update_post(post_id: int):
    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()
    image_url = request.form.get("image_url", "").strip()
    instagram_url = request.form.get("instagram_url", "").strip()
    active = 1 if request.form.get("active") else 0
    if not title:
        flash("O título da publicação não pode ficar vazio.", "error")
        return redirect(url_for("admin_dashboard"))

    upload = _salvar_upload(request.files.get("image_file"))
    if upload:
        image_url = upload

    conn = get_db()
    conn.execute(
        """
        UPDATE posts SET title = ?, body = ?, image_url = ?, instagram_url = ?, active = ?
        WHERE id = ?
        """,
        (title, body, image_url, instagram_url, active, post_id),
    )
    conn.commit()
    conn.close()
    flash("Publicação atualizada.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/posts/<int:post_id>/delete", methods=["POST"])
@admin_required
def admin_delete_post(post_id: int):
    conn = get_db()
    conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    conn.commit()
    conn.close()
    flash("Publicação removida.", "info")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/email", methods=["POST"])
@admin_required
def admin_update_email():
    updates = {
        "site_url": request.form.get("site_url", "").strip().rstrip("/"),
        "smtp_host": request.form.get("smtp_host", "").strip(),
        "smtp_port": request.form.get("smtp_port", "").strip() or "587",
        "smtp_user": request.form.get("smtp_user", "").strip(),
        "smtp_from": request.form.get("smtp_from", "").strip(),
        "smtp_tls": "1" if request.form.get("smtp_tls") else "0",
    }
    senha = re.sub(r"\s+", "", request.form.get("smtp_password", ""))
    if senha:
        updates["smtp_password"] = senha

    conn = get_db()
    for k, v in updates.items():
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (k, v),
        )
    conn.commit()
    conn.close()
    flash("Configuração de e-mail atualizada.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/email/test", methods=["POST"])
@admin_required
def admin_test_email():
    user = _current_user()
    ok, erro = _smtp_enviar(
        user["email"],
        "Teste de envio — sovietLuna",
        "Se você recebeu este e-mail, o SMTP da sovietLuna está funcionando.\n\nComitê Central Felino",
    )
    if ok:
        flash(f"E-mail de teste enviado para {user['email']}. Confira a caixa de entrada e o spam.", "success")
    else:
        flash(f"Falha no envio: {erro}", "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/users/<int:user_id>/verify", methods=["POST"])
@admin_required
def admin_verify_user(user_id: int):
    conn = get_db()
    conn.execute(
        "UPDATE users SET email_verified = 1, verify_token = NULL WHERE id = ?",
        (user_id,),
    )
    conn.commit()
    conn.close()
    flash("Cadastro confirmado manualmente.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def admin_delete_user(user_id: int):
    conn = get_db()
    alvo = conn.execute(
        "SELECT id FROM users WHERE id = ? AND role = 'client'", (user_id,)
    ).fetchone()
    if alvo:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        flash("Cadastro pendente removido.", "info")
    else:
        flash("Não é possível remover esta conta.", "error")
    conn.close()
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=True)
