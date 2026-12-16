# TripMind — The Self-Learning Travel Intelligence Platform

**Tagline:** *Don't just plan journeys. Make them work in the real world.*

TripMind is a full-stack, multi-agent travel intelligence platform built with **Next.js (TypeScript, Tailwind CSS)** and **FastAPI (Python, SQLAlchemy, Pydantic)**, powered by **Hindsight by Vectorize** (`RETAIN`, `RECALL`, `REFLECT`) and a deterministic **Travel Reality Checker**.

---

## Core Architecture

- **Frontend (`frontend/`)**: Next.js 15 App Router, React, TypeScript, Tailwind CSS, Lucide icons, responsive 15-page application shell.
- **Backend (`backend/`)**: FastAPI REST API, SQLAlchemy ORM (PostgreSQL primary with automatic SQLite development fallback), JWT auth + bcrypt hashing.
- **11 Modular Agents + Central Orchestrator (`backend/app/agents/`)**:
  1. `RailwayAgent` — Railway corridor discovery and transfer-friction ranking.
  2. `DestinationAgent` — Curated attractions, hidden gems, dining, and Hindsight interest alignment.
  3. `AccommodationAgent` — Tiered stay matching with proximity-to-attractions scoring.
  4. `ItineraryAgent` — Day-wise schedule builder across Budget, Balanced, and Comfort tiers.
  5. `BudgetAgent` — Deterministic expense allocation, variance tracking, and What-If simulation.
  6. `RealityCheckerAgent` — Deterministic feasibility validator (haversine distances, transit times, opening hours, overlaps, pace limits, rail buffers, and budgets).
  7. `GroupIntelligenceAgent` — Multi-traveller conflict detection, shared budget solver, and compromise voting.
  8. `DisruptionAgent` — Incident classification and severity estimation.
  9. `ImpactAnalysisAgent` — Cascading impact mapping on rail legs, check-ins, activities, and budgets.
  10. `RecoveryAgent` — Multi-strategy recovery generator scored against Hindsight memory.
  11. `HindsightMemoryAgent` — Extracts behavioral signals from recalled Hindsight memories.

---

## External Integrations & Fallback Modes

TripMind never fakes live integrations. Every external service runs in a clearly labeled mode:

| Integration | Live Mode (when env var set) | Fallback / Demo Mode (when unset) |
|---|---|---|
| **Hindsight Memory** | `hindsight_client.Hindsight` (`HINDSIGHT_API_KEY`) | Explicit Local Demo Memory Adapter (`demo_memory`) backed by DB |
| **LLM Provider** | Azure OpenAI or OpenAI (`AZURE_OPENAI_*` / `OPENAI_API_KEY`) | Deterministic structured explanation fallback |
| **Database** | PostgreSQL (`DATABASE_URL`) | SQLite (`sqlite:///./tripmind.db`) |
| **Maps** | Azure Maps (`AZURE_MAPS_KEY`) | Interactive SVG/Coordinate Route Canvas + OpenStreetMap links |
| **Weather** | OpenWeatherMap (`OPENWEATHER_API_KEY`) / Open-Meteo | Seasonal destination baseline fallback |
| **Railways** | Authorized Rail API (`RAILWAY_API_KEY`) | Simulated IRCTC-inspired demo dataset (`simulated_irctc_demo`) |

---

## Quick Start

### 1. Environment Configuration
Copy `.env.example` to `backend/.env` (optional for local demo mode, required if adding live API keys) and verify `frontend/.env.local` has:
```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### 2. Start the Backend (FastAPI)
```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```
API docs will be available at `http://localhost:8000/docs`.

### 3. Start the Frontend (Next.js)
```bash
cd frontend
npm run dev
```
Open `http://localhost:3000` in your browser.

### 4. Demo Credentials & Verification
- **Demo Account:** `demo@tripmind.ai` / `DemoPass123!` (or click **One-Click Demo Traveller** on `/auth`, or register a brand-new user).
- **Before-and-After Hindsight Demo:** Go to **My Travel Intelligence** (`/intelligence`) and click **Run Before/After Demo** to execute the Hyderabad → Ooty learning cycle (`Plan #1 -> RETAIN 4 experiences -> RECALL + Plan #2 -> REFLECT`).

---

## Running Automated Tests

```bash
cd backend
./.venv/bin/pytest -v
```
