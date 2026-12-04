# sovietLuna

Loja oficial da gatinha comunista **Luna** — adesivos, impressões 3D e produtos autorais com estética construtivista minimalista.

## Stack
- **Backend:** Python 3.14 + Flask + SQLite (`sovietluna.db`)
- **Frontend:** HTML5, CSS3 editorial/construtivista minimalista, JavaScript vanilla
- **Pagamentos:** PIX estático/dinâmico embutido (BR Code EMVCo/BCB com CRC-16 + QR Code gerado via `qrcode[pil]`), configurável pelo Painel Admin (chave padrão inicial: `joaofmn8805@gmail.com`); opção de cartão de débito/crédito com link de pagamento configurável no admin
- **Assinatura:** club de kits mensais com planos (mensal/trimestral/semestral) editáveis no admin, cadastro de assinantes e confirmação com PIX ou link de cartão
- **Autenticação:** Sessões Flask com senha em hash (`werkzeug.security`) para clientes e 2 administradores

## Paleta Base (em ordem de prioridade)
1. **Branco:** `#FAF9F6` / `#FFFFFF`
2. **Vermelho:** `#C81D25`
3. **Preto:** `#111111`
4. **Amarelo (olhos da Luna):** `#F4C430`

## Mapa de Arquivos
- `app.py` — Aplicação Flask, rotas da loja, API de carrinho/checkout, auth e painel admin
- `db.py` — Inicialização do SQLite, schema (`users`, `addresses`, `products`, `orders`, `order_items`, `subscription_plans`, `subscriptions`, `posts`, `settings`) e seed inicial
- `pix.py` — Gerador oficial de payload BR Code PIX (EMVCo/BCB) com CRC16-CCITT e imagem QR Code em Base64
- `templates/` — Templates Jinja2 (`base.html`, `index.html`, `product.html`, `login.html`, `register.html`, `account.html`, `orders.html`, `checkout.html`, `diario.html`, `post.html`, `admin.html`, `assinatura.html`, `assinatura_confirmacao.html`)
- `static/css/style.css` — Design system editorial construtivista minimalista
- `static/js/app.js` — Carrinho lateral, filtros e interações da loja
- `static/images/luna/` — Fotos reais da Luna copiadas de `~/Imagens`
- `static/images/luna/arte/` — Montagens construtivistas (usadas apenas como opção visual, não como foto de produto)
- `static/images/placeholders/` — Placeholders SVG "Foto em breve" por categoria, usados até o admin enviar a foto real
- `static/images/uploads/` — Fotos enviadas pelo Painel Admin
- `tools/gerar_montagens.py` — Gerador das montagens em PIL (recorte da Luna, duotone, tipografia e elementos geométricos na paleta do site)

## Decisões
- Projeto criado em `~/projetos/sovietLuna` seguindo organização por subpasta.
- Chave PIX, nome do recebedor e cidade armazenados na tabela `settings` para edição futura sem alteração de código.
- Contas padrão dos 2 admins criadas no seed inicial (alteráveis no primeiro acesso).
- Produtos novos entram com placeholder da categoria até o admin enviar a foto real; a troca é feita direto no produto (URL ou upload).
- Painel Admin permite editar todos os campos de cada produto (nome, categoria, preço, estoque, frase, descrição, foto, selo e visibilidade) e personalizar o site (hero, aviso, manifesto, rodapé e foto principal).
- Formas de pagamento: PIX gera QR na hora; débito/crédito registram o pedido como `aguardando_pagamento` e usam links de pagamento configuráveis no admin. Crédito aceita 1x a 12x.
- Login testado para admin e cliente (cadastro com confirmação de senha, entrada e saída). Admins iniciais vêm de `SOVIETLUNA_ADMIN_EMAILS` e `SOVIETLUNA_ADMIN_PASSWORD` (nunca do código); novos admins podem ser adicionados pelo Painel Admin por e-mail.
- Compra exige conta: o checkout usa os endereços salvos do cliente; o cadastro leva direto para `/conta` para cadastrar endereço. Endereço tem busca automática de CEP (ViaCEP) e suporta vários endereços por cliente.
- Diário da Luna (`/diario`): feed de fotos e artigos publicados pelo admin, com upload de imagem e vínculo de posts do Instagram; o link do Instagram aparece no rodapé e no feed.
- Admin pode repor estoque rapidamente em cada produto e publicar novas fotos/artigos da Luna sem tocar em código.
- Frete fixo dos Correios (Butantã, São Paulo) configurável no admin e somado automaticamente a cada pedido de produto; exibido como "já incluído" no carrinho e no checkout. Planos de assinatura já incluem frete.
- Área do cliente (`/conta`) permite salvar formas de pagamento: cartão (apenas bandeira, 4 últimos dígitos, titular e validade — nunca número completo/CVV) e dados bancários para débito automático.
- Tipografia ampliada, menu simplificado (Catálogo, Assinatura, Diário, A Camarada) e rodapé em colunas com Instagram e aviso de envio pelos Correios.
- Confirmação de e-mail obrigatória para clientes: cadastro cria usuário `email_verified=0` com token, envia link via SMTP configurado no admin (`/admin` → E-mail de Confirmação) e só libera login/compra após `/confirmar/<token>`. Admins podem confirmar ou excluir cadastros pendentes manualmente. Contas antigas e admins foram migrados como verificados.
- Envio de e-mail usa `smtplib` puro (sem dependência nova). Sem SMTP configurado, o link é gravado no log do servidor e, em modo debug local, exibido na tela de confirmação.

## Próximos Passos
- Subir o repositório para o GitHub via MCP/Git após validação local.
- Enviar fotos reais dos produtos e ajustar preços/descrições finais pelo Painel Admin.
- Configurar SMTP no painel (ex.: Gmail com senha de app) para ativar o envio real dos links de confirmação.

## Deploy (Render)
- `render.yaml` cria o serviço web Python, o disco persistente `/var/data` (SQLite em `SOVIETLUNA_DB_PATH`) e os uploads persistentes via `start.sh`.
- Variáveis obrigatórias: `SOVIETLUNA_SECRET`, `SOVIETLUNA_ADMIN_EMAILS`, `SOVIETLUNA_ADMIN_PASSWORD`. O SMTP é configurado depois no painel admin.
- Localmente, para simular produção: `.venv/bin/gunicorn app:app --bind 127.0.0.1:5050`.
