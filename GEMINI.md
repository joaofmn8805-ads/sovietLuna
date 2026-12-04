# sovietLuna

Loja oficial da gatinha comunista **Luna** — adesivos, impressões 3D e produtos autorais com estética construtivista minimalista.

## Stack
- **Backend:** Python 3.14 + Flask + SQLite (`sovietluna.db`)
- **Frontend:** HTML5, CSS3 editorial/construtivista minimalista, JavaScript vanilla
- **Pagamentos:** PIX estático/dinâmico embutido (BR Code EMVCo/BCB com CRC-16 + QR Code gerado via `qrcode[pil]`), configurável pelo Painel Admin (chave padrão inicial: `joaofmn8805@gmail.com`)
- **Autenticação:** Sessões Flask com senha em hash (`werkzeug.security`) para clientes e 2 administradores

## Paleta Base (em ordem de prioridade)
1. **Branco:** `#FAF9F6` / `#FFFFFF`
2. **Vermelho:** `#C81D25`
3. **Preto:** `#111111`
4. **Amarelo (olhos da Luna):** `#F4C430`

## Mapa de Arquivos
- `app.py` — Aplicação Flask, rotas da loja, API de carrinho/checkout, auth e painel admin
- `db.py` — Inicialização do SQLite, schema (`users`, `products`, `orders`, `order_items`, `settings`) e seed inicial
- `pix.py` — Gerador oficial de payload BR Code PIX (EMVCo/BCB) com CRC16-CCITT e imagem QR Code em Base64
- `templates/` — Templates Jinja2 (`base.html`, `index.html`, `product.html`, `login.html`, `register.html`, `orders.html`, `checkout.html`, `admin.html`)
- `static/css/style.css` — Design system editorial construtivista minimalista
- `static/js/app.js` — Carrinho lateral, filtros e interações da loja
- `static/images/luna/` — Fotos reais da Luna copiadas de `~/Imagens`
- `static/images/luna/arte/` — Montagens construtivistas geradas a partir das fotos reais (retrato oficial + 8 capas de produto)
- `tools/gerar_montagens.py` — Gerador das montagens em PIL (recorte da Luna, duotone, tipografia e elementos geométricos na paleta do site)

## Decisões
- Projeto criado em `~/projetos/sovietLuna` seguindo organização por subpasta.
- Chave PIX, nome do recebedor e cidade armazenados na tabela `settings` para edição futura sem alteração de código.
- Contas padrão dos 2 admins criadas no seed inicial (alteráveis no primeiro acesso).
- Capas dos produtos e retrato do herói usam as montagens de `static/images/luna/arte/`, não as fotos cruas; para regerar, rode `python3 tools/gerar_montagens.py` na raiz do projeto.

## Próximos Passos
- Subir o repositório para o GitHub via MCP/Git após validação local.
- Personalizar preços finais, descrições e fotos reais de cada produto no Painel Admin.
