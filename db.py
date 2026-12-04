"""Camada de banco de dados SQLite e dados iniciais da loja sovietLuna."""

import os
import sqlite3
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "sovietluna.db")


def get_db() -> sqlite3.Connection:
    """Abre uma conexão SQLite com Row factory habilitado."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Cria as tabelas se não existirem e popula dados iniciais."""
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
            pix_key_used TEXT NOT NULL,
            pix_payload TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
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
        """
    )

    # Configurações padrão (editáveis pelo painel admin)
    default_settings = {
        "pix_key": "joaofmn8805@gmail.com",
        "pix_name": "JOAO SOVIET LUNA",
        "pix_city": "BRASIL",
        "store_notice": "Produção artesanal do Comitê Central da Luna • Envio para todo o Brasil",
    }
    for key, value in default_settings.items():
        cur.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            (key, value),
        )

    # 2 Contas de Administrador (João e Esposa) — criadas apenas se não existirem admins
    admin_count = cur.execute(
        "SELECT COUNT(*) FROM users WHERE role = 'admin'"
    ).fetchone()[0]
    if admin_count == 0:
        admins = [
            ("João (Comitê Central)", "joaofmn8805@gmail.com", "luna1917"),
            ("Camarada Co-Adm", "esposa@sovietluna.com", "luna1917"),
        ]
        for name, email, pwd in admins:
            cur.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
                (name, email, generate_password_hash(pwd)),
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
                "/static/images/luna/arte/adesivo-meios-de-sache.png",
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
                "/static/images/luna/arte/adesivo-proletarios-sofa.png",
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
                "/static/images/luna/arte/adesivo-porta-fechada.png",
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
                "/static/images/luna/arte/3d-busto-luna-boina.png",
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
                "/static/images/luna/arte/3d-chaveiro-foice-patinha.png",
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
                "/static/images/luna/arte/3d-marcador-manifesto.png",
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
                "/static/images/luna/arte/ecobag-manifesto-sache.png",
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
                "/static/images/luna/arte/poster-construtivista-luna.png",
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

    conn.commit()
    conn.close()
