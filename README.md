# MotoManutenção — API unificada

Sistema de controle de manutenção de motos para motoboys, em uma única
aplicação Flask com API real (nada de mock), autenticação JWT, Postgres
em produção / SQLite local, frontend estático servido pela própria app,
Docker e deploy no Render.

## O que foi unificado e por que Flask

Existiam duas versões do mesmo app, cada uma quebrada de um jeito
diferente (detalhes em [COMPARACAO.md](COMPARACAO.md)):

- **Node/Express (`moto-manutencao`)**: tinha backend real com JWT e
  Postgres, mas as rotas inseriam colunas que não existem no banco,
  o middleware de auth não batia com as rotas e o Dockerfile estava
  quebrado.
- **Flask (`motomanutencao`)**: tinha o domínio mais rico (modelos,
  intervalos de manutenção, alertas, estatísticas), mas o backend
  tinha três pontos de entrada concorrentes, senha em texto puro em
  dicionário em memória, e o frontend era 100% mock (localStorage) —
  o site parecia funcionar, mas não persistia nada.

A versão unificada ficou em **Flask** porque é nela que está o domínio
completo (manutenção, alertas, estatísticas) e porque um único ponto
de entrada (`app.py` + factory `create_app()`) resolve a confusão de
entry points da versão Flask. O que era bom no Node — JWT, rotas
REST, Postgres — foi trazido para o Flask, corrigido.

## Como rodar localmente

### Opção 1 — venv (SQLite, sem Docker)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # opcional; sem .env usa SQLite + chaves de dev
python app.py               # http://localhost:5000
```

### Opção 2 — Docker Compose (API + Postgres)

```bash
docker compose up --build
# API em http://localhost:5000
```

Testes:

```bash
pytest -q
```

## Variáveis de ambiente

| Variável | Obrigatória | Padrão / exemplo |
|---|---|---|
| `PORT` | Não | `5000` |
| `DATABASE_URL` | Não (SQLite se vazio) | `postgresql://moto:moto@db:5432/motomanutencao` |
| `SECRET_KEY` | Sim em produção | chave longa e aleatória |
| `JWT_SECRET_KEY` | Sim em produção | outra chave longa e aleatória |

`DATABASE_URL` aceita `postgres://` (Render) e converte para
`postgresql://` automaticamente.

## Endpoints

Base: `/api`. Todas as rotas exceto `/api/health` exigem
`Authorization: Bearer <token>`. O login/cadastro devolvem o token
nos dois campos `access_token` e `token` (compatibilidade com os dois
frontends antigos). Validade: 30 dias.

| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/health` | Saúde da API (público) |
| POST | `/api/auth/register` | `{name, email, password}` → 201 `{access_token, token, user}` |
| POST | `/api/auth/login` | `{email, password}` → `{access_token, token, user}` |
| GET | `/api/auth/me` | Usuário do token |
| GET | `/api/vehicles` | Lista os veículos do usuário |
| POST | `/api/vehicles` | Cria veículo (semeia as configs de manutenção padrão) |
| GET | `/api/vehicles/<id>` | Detalhe do veículo |
| PUT | `/api/vehicles/<id>` | Atualiza o veículo |
| DELETE | `/api/vehicles/<id>` | Remove o veículo (e serviços/configs) |
| GET | `/api/vehicles/<id>/services` | Lista serviços do veículo |
| POST | `/api/vehicles/<id>/services` | Cria serviço (atualiza km e última manutenção) |
| PUT | `/api/services/<id>` | Atualiza um serviço |
| DELETE | `/api/services/<id>` | Remove um serviço |
| GET | `/api/services/<vehicle_id>` | Alias estilo Node: lista serviços do veículo |
| GET | `/api/vehicles/<id>/maintenance-config` | Configs de manutenção do veículo |
| POST | `/api/vehicles/<id>/maintenance-config` | Cria/atualiza uma config (`service_type`, `interval_km`, `last_service_km`) |
| GET | `/api/vehicles/<id>/stats` | Estatísticas do veículo |
| GET | `/api/stats` | Estatísticas de todos os veículos do usuário |
| GET | `/api/vehicles/<id>/alerts` | Alertas por tipo (`due`/`soon`/`ok`) |
| GET | `/api/users/me` | Perfil do usuário |
| DELETE | `/api/users/me` | Remove a própria conta |

### Exemplos com curl

```bash
# Saúde
curl http://localhost:5000/api/health

# Cadastro
curl -X POST http://localhost:5000/api/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"name":"Cleiton","email":"cleiton@teste.com","password":"senha123"}'

# Login
TOKEN=$(curl -s -X POST http://localhost:5000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"cleiton@teste.com","password":"senha123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# Criar veículo (placa Mercosul ou antiga)
curl -X POST http://localhost:5000/api/vehicles \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Honda CG 160","model":"CG 160 Fan","year":2023,"plate":"ABC1D23","current_mileage":10000}'

# Criar serviço
curl -X POST http://localhost:5000/api/vehicles/1/services \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"service_type":"Troca de óleo","date":"2026-05-01","mileage":12000,"cost":80,"notes":"Óleo 10W30"}'

# Alertas e estatísticas
curl http://localhost:5000/api/vehicles/1/alerts -H "Authorization: Bearer $TOKEN"
curl http://localhost:5000/api/stats -H "Authorization: Bearer $TOKEN"
```

## Campos e aliases

Para não quebrar os frontends antigos, a API aceita aliases:

- Veículo: `brand`/`marca`/`name` (marca), `model`/`modelo`,
  `year`/`ano`, `plate`/`placa`, `current_mileage`/`mileage`/`quilometragem`.
  `name` é preenchido como `brand + model` quando não informado.
- Serviço: `service_type`/`type`/`description`; `description` usa o
  `service_type` quando não informada.

Intervalos padrão de manutenção (km), semeados ao criar o veículo:
Troca de óleo 3000 · Pneus 10000 · Freios 5000 · Correia 15000 ·
Revisão geral 6000. Status do alerta: `due` (vencida), `soon`
(faltam ≤ 500 km) ou `ok`.

## Deploy no Render

1. Suba este diretório para um repositório Git.
2. No Render, crie a partir do `render.yaml` (Blueprint) ou crie um
   Web Service Python manualmente com:
   - Build: `pip install -r requirements.txt`
   - Start: `gunicorn app:app`
3. Crie um banco Postgres (o `render.yaml` já inclui um `free`) e
   ligue o `DATABASE_URL` ao serviço. `SECRET_KEY` e
   `JWT_SECRET_KEY` são gerados pelo Render (`generateValue`).
4. O primeiro acesso pode demorar ~1 minuto (plano free dorme).

## Decisões conhecidas

- **Token em dois campos**: `access_token` e `token` com o mesmo
  valor, para compatibilidade com os dois frontends antigos.
- **Placa única por usuário**, não global: dois motoboys podem ter
  placas diferentes sem conflito, e a mesma placa não se repete para
  o mesmo usuário.
- **Sem listagem de usuários**: a versão Node tinha `GET /api/users`
  e `DELETE /api/users/:id` sem autenticação — não foi reproduzida.
  Só existem `GET /users/me` e `DELETE /users/me`.
- **Senha com hash** (werkzeug), nunca em texto puro.
- **Sem flask-migrate**: o banco é criado com `db.create_all()` na
  inicialização; suficiente para este app de um único deploy.
- **Frontend**: página única em `static/`, JavaScript vanilla, que
  fala com a API real via `fetch`. O JWT fica em `localStorage`;
  nenhum dado de veículo/serviço é mockado.
