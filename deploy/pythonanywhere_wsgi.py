"""Exemplo de WSGI para PythonAnywhere (plano free).

Copie o conteúdo para o arquivo WSGI indicado na aba Web e troque USUARIO
e os valores abaixo. NÃO comite segredos reais.
"""

import os
import sys

USUARIO = "USUARIO"
PROJETO = f"/home/{USUARIO}/sovietLuna"

if PROJETO not in sys.path:
    sys.path.insert(0, PROJETO)

os.environ.setdefault("SOVIETLUNA_SECRET", "TROQUE-POR-UMA-CHAVE-FORTE")
os.environ.setdefault(
    "SOVIETLUNA_ADMIN_EMAILS", "email1@exemplo.com,email2@exemplo.com"
)
os.environ.setdefault("SOVIETLUNA_ADMIN_PASSWORD", "TROQUE-POR-UMA-SENHA-FORTE")

from app import app as application  # noqa: E402
