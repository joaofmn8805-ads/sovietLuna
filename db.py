"""Camada de banco de dados SQLite e dados iniciais da loja sovietLuna."""

import os
import sqlite3
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("SOVIETLUNA_DB_PATH") or os.path.join(
    BASE_DIR, "sovietluna.db"
)

PLACEHOLDERS = {
    "adesivos": "/static/images/placeholders/adesivos.svg",
    "impressao-3d": "/static/images/placeholders/impressao-3d.svg",
    "colecionaveis": "/static/images/placeholders/colecionaveis.svg",
}
PLACEHOLDER_PADRAO = "/static/images/placeholders/produto.svg"


def placeholder_for(category: str) -> str:
    """Retorna a imagem provisória de um produto conforme a categoria."""
    return PLACEHOLDERS.get(category, PLACEHOLDER_PADRAO)


def get_db() -> sqlite3.Connection:
    """Abre uma conexão SQLite com Row factory habilitado."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Cria as tabelas se não existirem e popula dados iniciais."""
    diretorio = os.path.dirname(DB_PATH)
    if diretorio:
        os.makedirs(diretorio, exist_ok=True)
    conn = get_db()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'client' CHECK (role IN ('client', 'admin')),
            email_verified INTEGER NOT NULL DEFAULT 0,
            verify_token TEXT,
            verify_sent_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL DEFAULT 10,
            phrase TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL,
            image_url TEXT NOT NULL,
            badge TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_code TEXT NOT NULL UNIQUE,
            user_id INTEGER,
            customer_name TEXT NOT NULL,
            customer_email TEXT NOT NULL,
            shipping_address TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'aguardando_pix',
            payment_method TEXT NOT NULL DEFAULT 'pix',
            installments INTEGER NOT NULL DEFAULT 1,
            pix_key_used TEXT NOT NULL,
            pix_payload TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS subscription_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            months INTEGER NOT NULL DEFAULT 1,
            description TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            plan_id INTEGER,
            customer_name TEXT NOT NULL,
            customer_email TEXT NOT NULL,
            phone TEXT NOT NULL DEFAULT '',
            shipping_address TEXT NOT NULL,
            plan_name TEXT NOT NULL,
            price REAL NOT NULL,
            payment_method TEXT NOT NULL DEFAULT 'pix',
            installments INTEGER NOT NULL DEFAULT 1,
            pix_payload TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pendente',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (plan_id) REFERENCES subscription_plans(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            unit_price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS addresses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            label TEXT NOT NULL DEFAULT 'Casa',
            cep TEXT NOT NULL,
            street TEXT NOT NULL,
            number TEXT NOT NULL,
            complement TEXT NOT NULL DEFAULT '',
            district TEXT NOT NULL DEFAULT '',
            city TEXT NOT NULL,
            state TEXT NOT NULL,
            is_default INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS payment_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('card', 'bank')),
            label TEXT NOT NULL DEFAULT '',
            card_brand TEXT NOT NULL DEFAULT '',
            card_last4 TEXT NOT NULL DEFAULT '',
            card_holder TEXT NOT NULL DEFAULT '',
            card_expiry TEXT NOT NULL DEFAULT '',
            bank_name TEXT NOT NULL DEFAULT '',
            bank_agency TEXT NOT NULL DEFAULT '',
            bank_account TEXT NOT NULL DEFAULT '',
            bank_account_type TEXT NOT NULL DEFAULT '',
            bank_holder TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            image_url TEXT NOT NULL DEFAULT '',
            instagram_url TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );
        """
    )

    # Configurações padrão (editáveis pelo painel admin)
    default_settings = {
        "pix_key": "joaofmn8805@gmail.com",
        "pix_name": "JOAO SOVIET LUNA",
        "pix_city": "BRASIL",
        "store_notice": "Achadinhos e produtinhos comunistas da gatinha Luna",
        "shipping_fee": "19.90",
        "shipping_note": "Frete Correios (Butantã) já incluído no valor.",
        "hero_eyebrow": "Edição Independente • Comitê Central Felino",
        "hero_title": "Todo poder aos *miados* sociáveis.",
        "hero_lead": "Adesivos vinílicos com frases revolucionárias, impressões 3D autorais e colecionáveis inspirados na Luna — a gatinha preta de olhos amarelos que exige sachê coletivo.",
        "hero_image": "/static/images/luna/arte/luna-soviet-hero.png",
        "hero_caption": "Camarada Luna • Retrato Oficial",
        "manifesto": "OS MEIOS DE SACHÊ PERTENCEM AOS GATOS ★ PROLETÁRIOS DO SOFÁ, UNI-VOS ★ ABAIXO A DITADURA DA PORTA FECHADA ★ SOVIETLUNA",
        "footer_text": "Produtos autorais da gatinha preta mais sociável do bairro.",
        "debit_payment_link": "",
        "credit_payment_link": "",
        "subscription_notice": "Assine o Kit Luna e receba um kit completo todos os meses, direto na sua casa.",
        "instagram_url": "https://www.instagram.com/",
        "instagram_handle": "@sovietluna",
        "feed_title": "Diário da Luna",
        "feed_intro": "Fotos, novidades e artigos do Comitê Central Felino.",
        "site_url": "",
        "smtp_host": "",
        "smtp_port": "587",
        "smtp_user": "",
        "smtp_password": "",
        "smtp_from": "",
        "smtp_tls": "1",
    }
    for key, value in default_settings.items():
        cur.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            (key, value),
        )

    # Migração: novo título da faixa superior (troca só se ainda for o antigo padrão)
    cur.execute(
        "UPDATE settings SET value = ? WHERE key = 'store_notice' AND value = ?",
        (
            "Achadinhos e produtinhos comunistas da gatinha Luna",
            "Produção artesanal do Comitê Central da Luna • Envio para todo o Brasil",
        ),
    )

    # Admins iniciais vêm de variáveis de ambiente — nunca do código.
    admin_count = cur.execute(
        "SELECT COUNT(*) FROM users WHERE role = 'admin'"
    ).fetchone()[0]
    admin_emails = [
        email.strip().lower()
        for email in os.environ.get("SOVIETLUNA_ADMIN_EMAILS", "").split(",")
        if email.strip()
    ]
    admin_password = os.environ.get("SOVIETLUNA_ADMIN_PASSWORD", "")
    if admin_count == 0 and admin_emails and admin_password:
        for email in admin_emails:
            cur.execute(
                "INSERT OR IGNORE INTO users (name, email, password_hash, role, email_verified) "
                "VALUES (?, ?, ?, 'admin', 1)",
                ("Comitê Central", email, generate_password_hash(admin_password)),
            )
    elif admin_count == 0:
        print(
            "[sovietLuna] Nenhum admin criado. Defina SOVIETLUNA_ADMIN_EMAILS e "
            "SOVIETLUNA_ADMIN_PASSWORD antes do primeiro start."
        )

    # Migração: a segunda conta admin deixou de ser o e-mail genérico "esposa"
    tem_nova = cur.execute(
        "SELECT 1 FROM users WHERE LOWER(email) = 'sg.dayane@gmail.com'"
    ).fetchone()
    if not tem_nova:
        cur.execute(
            """
            UPDATE users SET email = 'sg.dayane@gmail.com', name = 'Dayane (Comitê Central)'
            WHERE LOWER(email) = 'esposa@sovietluna.com'
            """
        )

    # Catálogo inicial da sovietLuna (adesivos, impressões 3D e extras)
    product_count = cur.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    if product_count == 0:
        produtos = [
            (
                "adesivo-meios-de-sache",
                "Adesivo — Meios de Sachê",
                "adesivos",
                12.90,
                50,
                "Os meios de sachê pertencem aos gatos.",
                "Adesivo vinílico fosco à prova d'água (8x8 cm) com a Luna em alto contraste e olhos amarelos vibrantes.",
                "/static/images/placeholders/adesivos.svg",
                "BEST-SELLER",
            ),
            (
                "adesivo-proletarios-sofa",
                "Adesivo — Proletários do Sofá",
                "adesivos",
                12.90,
                45,
                "Proletários do sofá, uni-vos!",
                "Vinil resistente para notebook, garrafa ou caderno. Corte especial com acabamento minimalista branco, vermelho e preto.",
                "/static/images/placeholders/adesivos.svg",
                "NOVO",
            ),
            (
                "adesivo-porta-fechada",
                "Adesivo — Abaixo a Porta Fechada",
                "adesivos",
                11.90,
                60,
                "Abaixo a ditadura da porta fechada!",
                "Retrato da Camarada Luna exigindo acesso imediato a todos os cômodos da casa. Impressão UV de longa duração.",
                "/static/images/placeholders/adesivos.svg",
                "",
            ),
            (
                "3d-busto-luna-boina",
                "Impressão 3D — Busto Camarada Luna",
                "impressao-3d",
                64.90,
                12,
                "Vigilância revolucionária na sua estante.",
                "Escultura impressa em 3D (PLA premium preto fosco com estrela vermelha e detalhes pintados à mão nos olhos amarelos). Altura: 12 cm.",
                "/static/images/placeholders/impressao-3d.svg",
                "EDIÇÃO LIMITADA",
            ),
            (
                "3d-chaveiro-foice-patinha",
                "Impressão 3D — Chaveiro Patinha & Estrela",
                "impressao-3d",
                24.90,
                30,
                "Pequeno no bolso, gigante na luta.",
                "Chaveiro bicolor em impressão 3D de alta definição com argola metálica reforçada. Leve e super resistente.",
                "/static/images/placeholders/impressao-3d.svg",
                "",
            ),
            (
                "3d-marcador-manifesto",
                "Impressão 3D — Marcador de Livro Luna",
                "impressao-3d",
                22.00,
                25,
                "Leia teoria, dê sachê.",
                "Marcador ultrafino em PLA vermelho e preto com silhueta das orelhas da Luna espiando no topo do livro.",
                "/static/images/placeholders/impressao-3d.svg",
                "IDEIA NOVA",
            ),
            (
                "ecobag-manifesto-sache",
                "Ecobag — Manifesto do Sachê",
                "colecionaveis",
                49.90,
                18,
                "Carregue compras, não exploração.",
                "Algodão cru 100% gramatura grossa com estampa construtivista em vermelho e preto da Camarada Luna.",
                "/static/images/placeholders/colecionaveis.svg",
                "IDEIA NOVA",
            ),
            (
                "poster-construtivista-luna",
                "Pôster A3 — Comitê Central Luna",
                "colecionaveis",
                34.90,
                20,
                "Todo poder aos miados sociáveis.",
                "Pôster impresso em papel couchê fosco 250g, estética construtivista limpa para emoldurar.",
                "/static/images/placeholders/colecionaveis.svg",
                "EDITORIAL",
            ),
        ]
        cur.executemany(
            """
            INSERT INTO products (slug, name, category, price, stock, phrase, description, image_url, badge)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            produtos,
        )

    # Migração: produtos antigos usavam ilustrações inventadas em /luna/arte/.
    # Como os produtos reais ainda não têm fotos, troca por placeholders
    # preenchíveis pelo Painel Admin.
    for row in cur.execute(
        "SELECT id, category, image_url FROM products"
    ).fetchall():
        if row["image_url"].startswith("/static/images/luna/arte/"):
            cur.execute(
                "UPDATE products SET image_url = ? WHERE id = ?",
                (placeholder_for(row["category"]), row["id"]),
            )

    # Migração: colunas de forma de pagamento em pedidos já existentes.
    order_cols = {row["name"] for row in cur.execute("PRAGMA table_info(orders)")}
    if "payment_method" not in order_cols:
        cur.execute(
            "ALTER TABLE orders ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'pix'"
        )
    if "installments" not in order_cols:
        cur.execute(
            "ALTER TABLE orders ADD COLUMN installments INTEGER NOT NULL DEFAULT 1"
        )

    # Migração: confirmação de e-mail. Contas antigas já eram usadas, então
    # são marcadas como verificadas para não bloquear o acesso.
    user_cols = {row["name"] for row in cur.execute("PRAGMA table_info(users)")}
    if "email_verified" not in user_cols:
        cur.execute(
            "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0"
        )
        cur.execute("ALTER TABLE users ADD COLUMN verify_token TEXT")
        cur.execute("ALTER TABLE users ADD COLUMN verify_sent_at TEXT")
        cur.execute("UPDATE users SET email_verified = 1")
    cur.execute("UPDATE users SET email_verified = 1 WHERE role = 'admin'")

    # Planos de assinatura de kits mensais
    plan_count = cur.execute("SELECT COUNT(*) FROM subscription_plans").fetchone()[0]
    if plan_count == 0:
        planos = [
            (
                "kit-mensal",
                "Kit Luna Mensal",
                79.90,
                1,
                "Um kit completo por mês: adesivos, uma impressão 3D e brindes exclusivos do Comitê.",
            ),
            (
                "kit-trimestral",
                "Kit Luna Trimestral",
                219.90,
                3,
                "Três kits completos, um por mês, com desconto em relação ao plano mensal.",
            ),
            (
                "kit-semestral",
                "Kit Luna Semestral",
                399.90,
                6,
                "Seis kits completos, um por mês, com o maior desconto da loja.",
            ),
        ]
        cur.executemany(
            """
            INSERT INTO subscription_plans (slug, name, price, months, description)
            VALUES (?, ?, ?, ?, ?)
            """,
            planos,
        )

    conn.commit()
    conn.close()
