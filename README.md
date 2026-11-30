# Pulse CRM — WooCommerce Integration

![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6?logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-5.x-646CFF?logo=vite&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)

Pulse CRM is a customer relationship management application designed to bring WooCommerce customer and order information into one workspace. It provides customer and order views, dashboard insights, and tools for managing follow-ups and workflow automation.

The project includes a React frontend, a FastAPI backend, WooCommerce integration code, workflow automation, and an AI assistant. **The repository contains integration code, but a successful connection to a live WooCommerce store has not been verified.**



---

## Table of contents

- [Overview](#overview)
- [Features and implementation status](#features-and-implementation-status)
- [Technology stack](#technology-stack)
- [System architecture](#system-architecture)
- [WooCommerce integration](#woocommerce-integration)
- [Workflow automation](#workflow-automation)
- [Database](#database)
- [Screenshots](#screenshots)
- [Installation and setup](#installation-and-setup)
- [Environment variables](#environment-variables)
- [Testing](#testing)
- [Limitations and future improvements](#limitations-and-future-improvements)
- [Project structure](#project-structure)

## Overview

WooCommerce remains the source of truth for store-owned customer and order records. Pulse CRM reads and stores a local copy of relevant customer and order information, while maintaining its own CRM data such as tags, notes, communication drafts, and workflows.

The goal is to give store teams a central place to review customer activity, understand purchase history, and manage follow-ups.

## Features and implementation status

| Feature | Status | Description |
|---|---|---|
| Customer management | Implemented | View, search, filter, sort, and paginate customer records. |
| Order management | Implemented | View and filter orders, order status, dates, and customer details. |
| Customer purchase history | Implemented | View customer orders, spending summaries, tags, notes, and activity. |
| Dashboard | Implemented | View revenue, orders, customer metrics, segments, recent activity, and sync status. |
| Customer tags and notes | Implemented | Add internal tags and follow-up notes to customer records. |
| Communication drafts | Implemented | Create and manage drafts and approval status. No email is sent. |
| Workflow automation | Implemented with limitations | Configure triggers, conditions, and actions. Inactive-customer checks are manually triggered. |
| WooCommerce synchronization | Implemented in code; live use unverified | REST API client, customer/order sync, and webhook handling are present. |
| AI assistant | Implemented in code; live provider use unverified | Groq-compatible assistant with registered CRM tools; requires a provider API key. |
| Demo data | Optional | A seed command can create fictional customer and order records. |
| Authentication and roles | Not implemented | No login or role-based access is currently available. |

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React 18, TypeScript, Vite 5, React Router, TanStack Query |
| UI | Tailwind CSS, Framer Motion, Recharts, Lucide React, Sonner |
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic Settings |
| Database | SQLModel, SQLAlchemy, Alembic, SQLite; PostgreSQL is available through Docker Compose |
| Integrations | WooCommerce REST API v3, HTTPX, Groq-compatible chat API |
| Testing | pytest, Vitest, Testing Library, Playwright |

## System architecture

```mermaid
flowchart LR
    User["Store operator"] --> Frontend["React + TypeScript frontend"]
    Frontend --> API["FastAPI backend"]
    API --> CRM["CRM and analytics services"]
    API --> Workflow["Workflow engine"]
    API --> Sync["WooCommerce integration"]
    API --> Assistant["AI assistant"]
    CRM --> DB[("SQLite / PostgreSQL")]
    Workflow --> DB
    Sync --> DB
    Assistant --> DB
    Sync <--> Woo["WooCommerce REST API"]
    Woo -. "Webhooks" .-> API
    Assistant <--> AI["Groq-compatible API"]
```

The frontend communicates with the backend API. The backend handles CRM operations, database access, WooCommerce synchronization, workflow execution, and assistant requests.

## WooCommerce integration

The proposed integration uses two WooCommerce capabilities:

1. **REST API:** Retrieves existing customer and order information for initial synchronization and reconciliation.
2. **Webhooks:** Notifies Pulse CRM about supported store events, such as customer creation or updates and order creation, updates, or deletion.

### Integration flow

```mermaid
flowchart TD
    A["WooCommerce store"] --> B["REST API: retrieve customers and orders"]
    B --> C["Validate and map incoming data"]
    C --> D["Save or update Pulse CRM database"]
    E["WooCommerce webhook event"] --> F["Verify webhook signature"]
    F --> G["Process event and update CRM records"]
    D --> H["Dashboard, customer insights and workflows"]
    G --> H
```

### Current integration status

- WooCommerce REST API client and synchronization code are present.
- Customer and order records can be fetched and stored through the integration code.
- Webhook registration and signature verification are implemented in code.
- A webhook callback must be publicly reachable by WooCommerce; a localhost URL alone is not sufficient.
- Automated tests use mocked WooCommerce responses. A successful live-store connection has not been established by those tests.

Use HTTPS and keep WooCommerce API credentials private. Do not commit real credentials to the repository.

## Workflow automation

Pulse CRM supports configurable workflow triggers, conditions, and actions.

| Type | Supported options |
|---|---|
| Triggers | Customer created, order created, order status changed, customer inactive |
| Conditions | Total spent, order count, days since last order |
| Operators | Greater than, greater than or equal to, less than, less than or equal to, equal to |
| Actions | Add a tag, create a communication draft, record a follow-up note |

### Workflow overview

```mermaid
flowchart TD
    A["Customer or order event"] --> B["Find enabled workflows"]
    B --> C{"Do all conditions match?"}
    C -->|No| D["Record skipped run"]
    C -->|Yes| E["Execute configured actions"]
    E --> F["Add tag / create draft / record note"]
    D --> G["Save workflow run"]
    F --> G
```

Event-based workflows are triggered when supported webhooks are processed. The inactive-customer workflow currently requires a manual sweep. Communication actions create drafts; they do not send emails.

## Database

Pulse CRM uses SQLModel/SQLAlchemy models with Alembic migrations. SQLite is used for the local setup, and PostgreSQL is also supported through the provided Docker Compose configuration.

The database includes records for customers, orders, order items and status history, tags, customer-tag relationships, notes, communication drafts, workflows, workflow runs, webhook events, synchronization state, and integration credentials.

### Simplified entity relationship diagram

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ ORDER_STATUS_HISTORY : tracks
    CUSTOMERS ||--o{ NOTES : has
    CUSTOMERS ||--o{ COMMUNICATIONS : has
    CUSTOMERS ||--o{ CUSTOMER_TAGS : assigned
    TAGS ||--o{ CUSTOMER_TAGS : links
    WORKFLOWS ||--o{ WORKFLOW_RUNS : generates
```
## Installation and setup

### Prerequisites

- Python 3.12
- Node.js and npm
- Git

### Windows PowerShell

Clone the repository:

```powershell
git clone <repository-url>
Set-Location .\pulse-crm
```

Set up and start the backend:

```powershell
Set-Location .\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

if (-not (Test-Path .env)) { Copy-Item .env.example .env }

python -m alembic upgrade head
python -m app.seed  # Optional: creates fictional demo data if no customers exist
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

In a second terminal, start the frontend:

```powershell
Set-Location .\pulse-crm\frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open:

- Frontend: http://localhost:5173
- Backend API documentation: http://localhost:8001/docs
- Backend health check: http://localhost:8001/api/health

Run database migrations and start Uvicorn from the `backend/` directory because the default SQLite database path is relative to the backend working directory.

### macOS / Linux

```bash
git clone <repository-url>
cd pulse-crm/backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
python -m alembic upgrade head
python -m app.seed  # Optional demo data
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

In another terminal:

```bash
cd pulse-crm/frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Replace `<repository-url>` with the actual repository URL before sharing these instructions.

## Environment variables

The backend configuration is provided in `backend/.env.example`. Copy it to `backend/.env` and add your own values when needed.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Database connection string; defaults to local SQLite. |
| `CORS_ORIGINS` | Allowed frontend origins. |
| `APP_ENV` | Application environment. |
| `SECRET_KEY` | Optional encryption-key source for saved integration credentials. |
| `GROQ_API_KEY` | Optional API key for the AI assistant. |
| `GROQ_MODEL` | AI model name. |
| `GROQ_BASE_URL` | OpenAI-compatible provider API base URL. |
| `WOOCOMMERCE_URL` | Optional WooCommerce store URL. |
| `WOOCOMMERCE_KEY` | Optional WooCommerce consumer key. |
| `WOOCOMMERCE_SECRET` | Optional WooCommerce consumer secret. |
| `WOOCOMMERCE_WEBHOOK_SECRET` | Optional webhook secret. |

Never commit `.env`, `.pulse_secret`, or real API credentials. Keep the encryption key stable; losing it can prevent previously saved credentials from being decrypted.


## Project structure

```text
pulse-crm/
├── backend/
│   ├── app/
│   │   ├── agent/
│   │   ├── api/routes/
│   │   ├── core/
│   │   ├── database/
│   │   ├── integrations/woocommerce/
│   │   ├── models/
│   │   ├── services/
│   │   ├── main.py
│   │   └── seed.py
│   ├── migrations/
│   ├── tests/
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── e2e/
│   ├── src/
│   │   ├── components/
│   │   ├── layouts/
│   │   ├── lib/
│   │   └── pages/
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml
└── README.md
```
