# AI Equity Research Analyst

<div align="center">
  <img src="https://via.placeholder.com/1200x300?text=AI+Equity+Research+Analyst" alt="AI Equity Research Analyst Banner" />
  
  <p><strong>Institutional-Grade AI Equity Research Platform Powered by Multi-Agent Debate & Quantitative Finance</strong></p>

  [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)
  [![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/release/python-3120/)
  [![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green.svg)](https://fastapi.tiangolo.com)
  [![React](https://img.shields.io/badge/React-18-blue.svg)](https://reactjs.org/)
  [![LangGraph](https://img.shields.io/badge/LangGraph-0.2-red.svg)](https://python.langchain.com/docs/langgraph)
  [![Celery](https://img.shields.io/badge/Celery-Async-brightgreen.svg)](https://docs.celeryq.dev/)
  
</div>

## 📖 Overview

### The Problem
Traditional equity research is highly manual, requiring analysts to spend hundreds of hours parsing dense SEC filings (10-K, 10-Q), extracting hidden nuances from earnings call transcripts, and crunching thousands of rows of financial data. This latency prevents real-time investment decision-making. Standard LLMs hallucinate data and lack the mathematical rigor required for institutional finance.

### The Solution
**AI Equity Research Analyst** is an open-source, Bloomberg-terminal-level platform. It orchestrates a **LangGraph Multi-Agent Debate Framework** where specialized AI agents (Bull, Bear, Risk, Valuation) actively argue over parsed financial data. 

### Why it Matters
By combining stochastic mathematical models (Monte Carlo, Altman Z-Score) with LLM-powered semantic retrieval (Pinecone RAG) and enforcing **Verifiable Citations**, the system generates mathematically rigorous, source-grounded research reports in minutes, not weeks.

---

## ✨ Key Features

- ⚖️ **Multi-Agent Debate:** Bull, Bear, Risk and Valuation analysts run in parallel in LangGraph, then an Investment Committee decides BUY, HOLD or SELL.
- 📑 **Source-Cited Claims:** Each claim names a retrieved chunk and quotes it. Code checks the quote is really in that chunk and drops claims that fail. This proves the words are in the filing, not that they imply the claim.
- 📊 **Confidence Scoring:** Computed from the checks (share of claims verified, scaled down when few chunks are cited), never taken from the model. With nothing verified the answer is HOLD at 0.
- 🏛️ **10-K Retrieval:** Risk Factors (Item 1A) and MD&A (Item 7) are chunked into Pinecone, one namespace per ticker.
- 🎲 **Monte Carlo Valuation** and ⚠️ **Altman Z / Piotroski F** risk models, as standalone modules.

**Not built yet:** earnings transcript ingestion (the service returns placeholder text, so it is not indexed), competitor benchmarking, and the React UI, which still shows mock progress.

### Usage

`POST /reports/{ticker}?cik=...` queues a report; `GET /reports/task/{task_id}` returns it with its citations.

---

## 🏗️ Architecture

### System Architecture
```mermaid
graph TD
    UI[React + WebSockets UI] <--> API[FastAPI Gateway]
    API --> DB[(PostgreSQL)]
    API --> Redis[Redis / AMQP]
    Redis --> Celery[Celery Worker]
    Celery --> Pinecone[(Pinecone Vector DB)]
    Celery --> LangGraph[LangGraph Engine]
    Celery --> Quant[Quant Engine]
    
    subgraph Data Sources
        SEC[SEC EDGAR] --> API
        Earnings[Earnings API] --> API
    end
```

### LangGraph Workflow
```mermaid
graph TD
    Start((Start Debate)) --> Bull[Bull Analyst]
    Start --> Bear[Bear Analyst]
    Start --> Risk[Risk Officer]
    Start --> Val[Valuation Agent]
    
    Bull --> Comm[Investment Committee]
    Bear --> Comm
    Risk --> Comm
    Val --> Comm
    
    Comm -->|Confidence < 60%| Reflect((Reflection Loop))
    Reflect --> Start
    Comm -->|Confidence > 60%| Output[Final Recommendation]
```

---

## 🛠️ Tech Stack

| Domain | Technology | Purpose |
|---|---|---|
| **Backend** | Python 3.12, FastAPI | High-performance async API Gateway |
| **Frontend** | React, Tailwind CSS | Real-time dark-mode user interface |
| **Database** | PostgreSQL, Alembic | Relational data & citation auditing |
| **Vector Store**| Pinecone | High-dimensional semantic RAG search |
| **AI / Orchestration**| LangChain, LangGraph | Stateful multi-agent routing |
| **Task Queue** | Celery, Redis | Async background job processing |
| **Quant Engine**| NumPy | Vectorized Monte Carlo simulations |
| **DevOps** | Docker, GitHub Actions | Containerization and CI/CD pipelines |
| **Infra (IaC)** | Terraform | AWS EKS, RDS, ElastiCache provisioning |

---

## 🚀 Installation

### Prerequisites
- Docker & Docker Compose
- API Keys for OpenAI, Pinecone, and LangSmith.

### 1. Clone the Repository
```bash
git clone https://github.com/3447-OFFICIAL/equity-research-analyst.git
cd equity-research-analyst
```

### 2. Environment Setup
```bash
cp .env.example .env
```
Fill out the required `.env` variables (see below).

### 3. Run with Docker Compose
```bash
docker compose up --build -d
```
- UI available at `http://localhost:5173`
- API Docs available at `http://localhost:8000/docs`

---

## 🔐 Environment Variables

```env
# Database
DATABASE_URL=postgresql+psycopg://equity:equity@db:5432/equity_research

# Brokers
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0

# AI APIs
OPENAI_API_KEY=sk-...
PINECONE_API_KEY=...
PINECONE_INDEX=equity-research
PINECONE_CLOUD=aws
PINECONE_REGION=us-east-1

# Observability
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=...
LANGCHAIN_PROJECT=equity-research-analyst

# Authentication
SECRET_KEY=super-secret-key
ALGORITHM=HS256
```

---

## 📂 Folder Structure

```text
equity-research-analyst/
├── backend/                  # FastAPI Application
│   ├── agents/               # LangGraph Definitions
│   │   ├── debate/           # Multi-Agent Logic
│   │   └── citations.py      # Verifiable Citation Engine
│   ├── core/                 # Config & Auth
│   ├── models/               # SQLAlchemy DB Models
│   ├── portfolio/            # Multi-Stock Analytics
│   ├── quant/                # NumPy Risk & Monte Carlo Engines
│   ├── rag/                  # Pinecone Vector Operations
│   └── valuation/            # Financial Math Logic
├── frontend/                 # React UI
│   └── src/                  # React Components & WebSockets
├── ingestion/                # Data Pipelines
│   ├── sec/                  # EDGAR 10-K Fetching
│   └── earnings/             # Transcript Parsing
├── infrastructure/           # IaC
│   ├── terraform/            # AWS Deployment
│   └── helm/                 # K8s Manifests
└── tests/                    # Pytest Suite
```

---

## 🛣️ Roadmap

- [x] Celery/Redis Async Infrastructure
- [x] Pinecone RAG implementation
- [x] SEC 10-K Ingestion Pipeline
- [x] LangGraph Agent Orchestration
- [ ] React WebSocket UI (mock only)
- [x] Multi-Agent Debate Framework (Phase 7)
- [x] Monte Carlo DCF Engine
- [x] Verifiable Citations
- [ ] Direct SEC EDGAR XBRL Tag Parsing
- [ ] Integration with Bloomberg Terminal API
- [ ] Custom Llama 3 70B Finetune
- [ ] PDF Export Engine

---

## 🛡️ Security

This system implements enterprise-grade security features for institutional deployment:
- **Authentication**: JWT-based Role-Based Access Control (RBAC).
- **Rate Limiting**: Redis Token Bucket algorithm to prevent abuse.
- **Prompt Injection Protection**: Input sanitization prior to execution.

---

## 🤝 Contributing

We welcome contributions from quantitative analysts, software engineers, and AI researchers! 
1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the Branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.
