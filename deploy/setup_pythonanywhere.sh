#!/usr/bin/env bash
set -euo pipefail

PROJETO="$HOME/sovietLuna"
REPO="https://github.com/joaofmn8805-ads/sovietLuna.git"
WSGI="/var/www/${USER}_pythonanywhere_com_wsgi.py"

echo "==> Baixando o projeto..."
if [ -d "$PROJETO/.git" ]; then
  git -C "$PROJETO" pull --ff-only || true
else
  git clone "$REPO" "$PROJETO"
fi

cd "$PROJETO"
PY=python3.10
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "python3.10 não encontrado. Crie a web app com Python 3.10 e rode de novo."
  exit 1
fi

echo "==> Criando ambiente virtual e instalando dependências..."
"$PY" -m venv .venv
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -r requirements.txt

ADMIN_EMAILS=""
while [ -z "$ADMIN_EMAILS" ]; do
  read -rp "E-mails dos admins (separados por vírgula): " ADMIN_EMAILS
done
ADMIN_PASSWORD=""
while [ "${#ADMIN_PASSWORD}" -lt 6 ]; do
  read -rsp "Senha inicial dos admins (mín. 6): " ADMIN_PASSWORD; echo
done
SECRET=$("$PY" -c "import secrets; print(secrets.token_hex(32))")

if [ -w "$WSGI" ] || [ -w "$(dirname "$WSGI")" ]; then
cat > "$WSGI" <<EOF
import glob
import os
import sys

projeto = "$PROJETO"
if projeto not in sys.path:
    sys.path.insert(0, projeto)
for site in glob.glob(projeto + "/.venv/lib/python*/site-packages"):
    if site not in sys.path:
        sys.path.insert(0, site)

os.environ["SOVIETLUNA_SECRET"] = "$SECRET"
os.environ["SOVIETLUNA_ADMIN_EMAILS"] = "$ADMIN_EMAILS"
os.environ["SOVIETLUNA_ADMIN_PASSWORD"] = "$ADMIN_PASSWORD"

from app import app as application
EOF
  echo "==> WSGI atualizado."
else
  echo "AVISO: não consegui escrever $WSGI. Edite pela aba Web usando deploy/pythonanywhere_wsgi.py."
fi

echo
echo "PRONTO. Clique em Reload na aba Web."
echo "Login admin: $ADMIN_EMAILS"
echo "Senha inicial: $ADMIN_PASSWORD"
