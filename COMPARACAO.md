# Comparação — Node (`moto-manutencao`) vs Flask (`motomanutencao`)

Comparação feita a partir dos dois repositórios originais em
`origem/` e dos dois deploys no Render. A versão unificada está em
`motomanutencao-unificada/`.

## Lado a lado

| Aspecto | Node — `moto-manutencao` | Flask — `motomanutencao` | Unificada |
|---|---|---|---|
| Stack | Node + Express + Postgres | Flask + SQLAlchemy | Flask + SQLAlchemy (Python 3.11) |
| Entrada | `server.js` / `backend/` | Três concorrentes: `backend/main.py`, `backend/app/init.py`, `start_server.py` | Uma só: `app.py` + `create_app()` |
| Auth | JWT + bcrypt, segredo fixo no código | Mock em `main.py`; senha em texto puro em `start_server.py` | JWT (30 dias) + hash werkzeug, segredos por env |
| Banco | Postgres via `init_db.sql` | SQLite (`instance/*.db`) / SQLAlchemy | Postgres (prod/Docker) ou SQLite (local/testes) |
| Modelos | Veículo/serviço via SQL cru | User, Vehicle, Service, MaintenanceConfig | User, Vehicle, Service, MaintenanceConfig |
| Rotas | `/api/auth`, `/api/vehicles`, `/api/services`, `/api/users`, `/api/health`, `/api/test` | `/api/auth`, `/api/vehicles`, `/api/services`, `/api/stats`, `/api/alerts` (em `routes.py`, quebrado) | Todas as de cima, unificadas (ver README) |
| Frontend | `public/index.html` (UI real) + `public/src/App.js` (placeholder) | `static/` com `api.js` 100% mock (localStorage) | `static/index.html` + `static/js/app.js` (fetch real) |
| Deploy | Dockerfile quebrado + `railway.json` | `render.yaml` com `gunicorn app:app` (não existe) | Dockerfile + `docker-compose.yml` + `render.yaml` funcionais |
| Persistência | Real (quando as rotas funcionavam) | Nenhuma no deploy (mock localStorage) | Real (Postgres/SQLite) |

## Bugs encontrados em cada versão

### Node (`moto-manutencao`)

- `routes/vehicles.js` insere colunas `name`/`mileage`, que não
  existem em `init_db.sql` (que tem `brand` e não tem `mileage`).
- `routes/services.js` insere `mileage`/`notes`, que também não
  existem no schema.
- `middleware/auth.js` define `req.user = decoded` (`{userId}`), mas
  as rotas usam `req.user.id` — sempre `undefined`.
- `routes/users.js` sem autenticação: lista e apaga qualquer usuário.
- Dockerfile copia `frontend/` (não existe) e roda
  `node server.js` do diretório errado.
- Segredo JWT fixo no código.
- `public/src/App.js` é só um placeholder; a UI real está em
  `public/index.html`.

### Flask (`motomanutencao`)

- Três pontos de entrada concorrentes; `backend/main.py` é um mock
  com o banco desativado.
- `backend/app/init.py` deveria ser `__init__.py`, e `routes.py`
  referencia um `bp` indefinido e um diretório `frontend/` inexistente.
- `start_server.py` guarda senhas em **texto puro**, em dicionários
  em memória — dados perdidos a cada restart.
- `requirements.txt` sem `flask-jwt-extended`, `flask-migrate`,
  `bcrypt` e `gunicorn`.
- `render.yaml` roda `gunicorn app:app`, que não existe.
- `static/js/api.js` é 100% mock (localStorage, login demo falso);
  `stats.js` desativado; `vehicles.js` só usa localStorage. O site
  no ar parece funcionar, mas não persiste nada.

## O que a versão unificada manteve

- Do **Node**: JWT com expiração de 30 dias, rotas REST
  (`/api/auth`, `/api/vehicles`, `/api/services`, `/api/health`),
  Postgres em produção, alias `GET /api/services/<vehicle_id>`,
  identidade visual verde e o título “MotoManutenção — Controle
  de manutenção para motoboys”.
- Do **Flask**: modelos completos (User, Vehicle, Service,
  MaintenanceConfig), validação de placa (Mercosul e antiga) e de
  e-mail, formatação em BRL, cálculo de próxima manutenção, status
  `due`/`soon`/`ok`, estatísticas por tipo e média mensal, e os
  intervalos padrão (óleo 3000, pneu 10000, freios 5000,
  correia 15000, revisão 6000 km).

## O que foi descartado / corrigido

- **Descartado**: mocks de `api.js`/`vehicles.js`/`stats.js`,
  login demo, senhas em texto puro, dicionários em memória,
  `init.py` mal nomeado, entry points duplicados, Dockerfile que
  copia `frontend/`, `render.yaml` com `gunicorn app:app` inexistente.
- **Corrigido**: colunas do banco agora batem com as rotas; o
  usuário do JWT é usado de forma consistente (`int(identity)`);
  rotas de usuário abertas foram removidas (só `/users/me`);
  segredos saíram do código e foram para variáveis de ambiente;
  `db.create_all()` na inicialização; placa única **por usuário**;
  serviço criado atualiza a km do veículo e a última km da
  manutenção correspondente.
