# Audit Service

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge&logo=pydantic&logoColor=white)
![OpenAPI](https://img.shields.io/badge/OpenAPI-6BA539?style=for-the-badge&logo=openapiinitiative&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)

**Serviço Reutilizável de Auditoria de Eventos**

O Audit Service é um serviço desenvolvido com Python e FastAPI, seguindo os princípios da Arquitetura Orientada a Serviços (SOA).

A solução centraliza o registro, a consulta, a análise e a exportação de eventos de auditoria para diferentes aplicações, disponibilizando uma API REST padronizada e independente dos sistemas consumidores.

O projeto é desenvolvido como parte da disciplina de Reuso de Software da Universidade Federal do Ceará (UFC) - Campus Quixadá.

---

### Pré-requisitos

[![Git](https://img.shields.io/badge/Git-F05032?style=flat&logo=git&logoColor=white)](https://git-scm.com/downloads)
[![Python 3.12+](https://img.shields.io/badge/Python%203.12+-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white)](https://docs.docker.com/get-docker/)

### Instalação e execução

**1. Clone o repositório**

```bash
git clone https://github.com/ifelipelima/audit-service.git
cd audit-service
```

**2. Crie o ambiente virtual**

```bash
py -m venv .venv
```

**3. Instale as dependências**

```bash
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

**4. Configure as variáveis de ambiente**

Copie o arquivo de exemplo:

```bash
cp .env.example .env
```

Gere uma chave administrativa segura:

```bash
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

Adicione a chave gerada à variável `ADMIN_API_KEY` no arquivo `.env`.

**5. Inicie o PostgreSQL**

```bash
docker compose up -d db
```

**6. Aplique as migrações do banco de dados**

```bash
.\.venv\Scripts\python.exe -m alembic upgrade head
```

**7. Inicie a aplicação**

```bash
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

A API estará disponível em `http://localhost:8000`.

### Documentação da API

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

### Autenticação

O Audit Service utiliza dois mecanismos de autenticação, cada um com uma responsabilidade específica:

- **X-Admin-Key:** chave administrativa utilizada exclusivamente para cadastrar novas aplicações por meio de `POST /api/v1/applications/`. É configurada na variável `ADMIN_API_KEY` do arquivo `.env`.
- **X-API-Key:** chave individual gerada no cadastro de cada aplicação, utilizada para autenticar as operações de registro, consulta, estatísticas e exportação de eventos.

### Testes

Execução dos testes automatizados com pytest:

```bash
.\.venv\Scripts\python.exe -m pytest -v
```

### Eventos de auditoria

| Método | Endpoint                | Resposta                                                                                 |
| ------ | ----------------------- | ---------------------------------------------------------------------------------------- |
| POST   | `/api/v1/events`        | `201` evento criado · `200` reenvio idêntico · `409` mesmo `event_id` com outro conteúdo |
| GET    | `/api/v1/events`        | Lista paginada, do mais recente para o mais antigo                                       |
| GET    | `/api/v1/events/{id}`   | `200` evento · `404` inexistente ou de outra aplicação                                   |
| GET    | `/api/v1/events/stats`  | Estatísticas de eventos, atores distintos, ações e tipos de recurso                      |
| GET    | `/api/v1/events/export` | Arquivo CSV com os eventos filtrados                                                     |

Filtros de `GET /api/v1/events`: `actor_id`, `action`, `resource_type`, `resource_id`, `occurred_from` e `occurred_to` (com fuso horário). Paginação: `limit` (padrão 20, máximo 100) e `offset` (padrão 0).

Se o banco estiver indisponível, a API responde `503`.

### Exportação em CSV

`GET /api/v1/events/export` devolve os eventos da aplicação em um arquivo `audit-events.csv`, do mais recente para o mais antigo. Aceita os mesmos filtros de `GET /api/v1/events`, sem paginação.

- Colunas: `id`, `event_id`, `actor_id`, `action`, `resource_type`, `resource_id`, `occurred_at`, `details` (em JSON) e `created_at`.
- O arquivo é UTF-8 com BOM, para o Excel exibir os acentos corretamente.
- Valores iniciados por `=`, `+`, `-` ou `@` recebem um apóstrofo na frente, para a planilha não executá-los como fórmula.
- Cada exportação tem limite de 10.000 eventos. Acima disso, a API responde `422` e pede filtros mais restritos.

```bash
curl -H "X-API-Key: aud_..." "http://localhost:8000/api/v1/events/export?actor_id=user-25" -o audit-events.csv
```

### Cliente reutilizável

O módulo `client/audit_client.py` encapsula as chamadas à API com HTTPX e repete automaticamente falhas transitórias (erros de rede e respostas `429`, `502`, `503` e `504`) com backoff exponencial. O reenvio usa o mesmo `event_id`, então o serviço não duplica o registro. Erros de validação e autenticação não são repetidos.

```python
from client.audit_client import AuditClient

with AuditClient("http://localhost:8000", api_key="aud_...") as audit:
    audit.send_event({
        "event_id": "evt-001",
        "actor_id": "user-25",
        "action": "occupation.ended",
        "resource_id": "occ-90",
        "resource_type": "occupation",
        "occurred_at": "2026-11-20T14:00:00Z",
    })
    audit.list_events(actor_id="user-25", limit=10)
    csv_content = audit.export_events(actor_id="user-25")
```

#### Instalação em projetos externos

O AuditClient pode ser instalado diretamente do GitHub como uma biblioteca Python, sem exigir a instalação das dependências do servidor Audit Service.

```bash
python -m pip install "git+https://github.com/ifelipelima/audit-service.git@main"
```

Após a instalação, basta importar a biblioteca:

```python
from client import AuditClient
```
