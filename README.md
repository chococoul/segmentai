# SegmentAI — AI-Powered Customer Segmentation & Retention Platform

**Transform customer data into actionable retention strategies.**

SegmentAI is a customer analytics platform designed to help organizations understand customer behavior, identify inactive clients, prioritize reactivation opportunities, and support data-driven business decisions.

By combining customer segmentation, behavioral analytics, predictive scoring, and actionable insights, SegmentAI aims to help businesses strengthen customer relationships, optimize sales efforts, and improve customer retention.

> **Démonstration publique** — données entièrement synthétiques, instance en
> lecture seule (les écritures sont refusées par l'API).
>
> Front : <https://segmentai-wine.vercel.app> · API : <https://segmentai-api.onrender.com/docs>
>
> L'API du plan gratuit s'endort après 15 minutes d'inactivité : le premier
> appel suivant peut prendre 30 à 60 secondes.
>
> Guide de déploiement : [`docs/deploiement-vercel-render.md`](docs/deploiement-vercel-render.md).

## Overview

Customer inactivity and churn can lead to missed revenue opportunities and inefficient sales processes. SegmentAI addresses these challenges by bringing customer activity indicators, segmentation insights, and reactivation priorities into a unified analytics platform.

The platform is designed to support teams in answering three key questions:

- **Who are our most valuable customers?**
- **Which customers require immediate attention?**
- **What actions can help reactivate inactive customers?**

## Key Features

### 1. Customer Segmentation

- Activity-based customer classification
- Behavioral analysis and customer profiling
- Customer prioritization
- Segmentation insights to support business decisions

### 2. Customer Reactivation Engine

- Customer inactivity monitoring
- Reactivation scoring and prioritization
- Identification of reactivation opportunities
- Recommended follow-up actions

### 3. Analytics Dashboard

- Customer activity monitoring
- Customer segmentation indicators
- Historical interaction tracking
- Jobs and tenders analytics
- Business performance visualizations

### 4. AI-Powered Insights

- Customer activity summaries
- Retention recommendations
- Potential business opportunity identification
- Customer risk indicators

## Screenshots

### Analytics Dashboard

![SegmentAI Analytics Dashboard](screenshots/dashboard.png)

### Customer Details

Customer profiles and behavioral information to support customer analysis and informed decision-making.

A centralized view of customer activity, segmentation indicators, retention metrics, and business insights.
![SegmentAI Customer Details](screenshots/client-details.png)

<img width="3152" height="2268" alt="image" src="https://github.com/user-attachments/assets/d1005117-9a08-48b0-9b31-f5206fcc902d" />

### Reactivation Engine

A dedicated interface for monitoring inactive customers and prioritizing reactivation opportunities.

![SegmentAI Reactivation Engine](screenshots/reactivation-clients.png)

### Contract Monitoring

Contract deadlines, consumption, and renewal assessment (heuristic + Kaplan-Meier survival baseline), with human confirmation.

![SegmentAI Contracts](screenshots/contrats.png)


## Technology Stack

| Layer            | Technologies                                         |
| ---------------- | ---------------------------------------------------- |
| Frontend         | React, TypeScript, Tailwind CSS                      |
| Backend          | Python, FastAPI, REST APIs                           |
| Database         | PostgreSQL                                           |
| Data Processing  | Pandas, SQL Views                                    |
| Machine Learning | Scikit-learn                                         |
| Analytics        | Customer segmentation, scoring, predictive analytics |

## Business Value

SegmentAI is designed to help organizations:

- Identify customers who may be at risk of disengagement.
- Prioritize customer follow-up and reactivation efforts.
- Improve sales team productivity.
- Discover actionable customer and business insights.
- Support evidence-based retention strategies.

## Example Use Cases

- Customer retention and churn-risk analysis
- CRM optimization
- Sales opportunity prioritization
- Customer reactivation campaigns
- Business intelligence and reporting
- Customer behavior analysis

## Project Architecture

SegmentAI follows a frontend–backend architecture:

- **Frontend:** React and TypeScript provide the user interface and analytics experience.
- **Backend:** FastAPI exposes REST endpoints for application logic and data access.
- **Database:** PostgreSQL stores structured application data.
- **Analytics layer:** Pandas, SQL Views, and Scikit-learn support data processing and analytical capabilities.

*The exact architecture and implemented capabilities should be verified against the current source code.*

## Getting Started

**Prerequisites:** Python 3.13, Node.js 20+, PostgreSQL 15+.

### 1. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install fastapi "uvicorn[standard]" sqlalchemy psycopg2-binary pandas numpy scikit-learn joblib requests playwright
cp .env.example .env              # then fill in DATABASE_URL and N8N_API_KEY
uvicorn app.main:app --reload     # http://127.0.0.1:8000
```

The API reads `backend/.env` (git-ignored). On Linux/macOS use `source .venv/bin/activate`.
Run the backend **from the `backend/` directory**: `client_score.py` and `predict_churn.py`
are imported as top-level modules.

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local        # then set VITE_API_URL
npm run dev                       # http://127.0.0.1:5180
npm run build                     # type-check + production bundle in dist/
```

### 3. Configuration

| Variable | Where | Purpose |
|---|---|---|
| `DATABASE_URL` | `backend/.env` | PostgreSQL connection string |
| `N8N_API_KEY` | `backend/.env` | n8n public API key (optional; `/api/automation-workflows` returns 503 without it) |
| `N8N_BASE_URL` | `backend/.env` | n8n instance URL, default `http://localhost:5678` |
| `CORS_ORIGINS` | `backend/.env` | Comma-separated allowed browser origins |
| `WRITE_API_KEY` | `backend/.env` | Required as `X-API-Key` on every write; empty disables writes |
| `VITE_API_URL` | `frontend/.env.local` | Backend base URL used by the frontend |
| `VITE_WRITE_API_KEY` | `frontend/.env.local` | Must match `WRITE_API_KEY`, otherwise every save returns 401 |

Writes (`POST`, `PUT`, `PATCH`, `DELETE` under `/api`) are refused without the
`X-API-Key` header. The key is compiled into the frontend bundle, so it keeps
anonymous callers out but is not per-user authentication.

## Roadmap

Potential areas for further development include:

- Customer churn prediction with validated machine learning models
- Explainable customer scoring
- Advanced customer segmentation
- Automated retention campaign workflows
- Model evaluation and performance monitoring
- Cloud deployment and production monitoring

*Roadmap items represent potential enhancements and should not be interpreted as existing features.*

## Automation Workflows

### Daily Reactivation Report
- Top opportunities
- Reactivation scoring
- Automated Gmail notifications

### Weekly Executive Report
- Organizations analyzed
- Churn overview
- Top opportunities
- AI-generated insights
- Automated Monday email delivery

## Author

**Sayon Coulibaly**

Frontend Developer | Technical Analyst | Data & AI Enthusiast

GitHub: [@chococoul](https://github.com/chococoul)

---

*SegmentAI — Turning customer data into actionable business insights.*
