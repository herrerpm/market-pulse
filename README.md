# MarketPulse

**Commercial Location Intelligence Platform — Guadalajara Metropolitan Area (ZMG)**

MarketPulse analyzes ~225,000 active businesses from Mexico's official **INEGI DENUE** directory across ~1,900 census zones (AGEBs) in the Guadalajara Metropolitan Area to identify high-opportunity business locations. It combines geospatial competition & demographic scoring, multilingual semantic search over business activity records, and a two-step grounded Gemini AI market-research agent.

---

## Key Capabilities

- **Forward & Reverse Location Scoring (`engine/scoring_model.py`):**
  - *Forward mode:* Given a target business type and municipality filters, ranks AGEB zones on a `0–100` composite opportunity score combining competitive saturation (ISC), demographic/income affinity (IAD), `KMeans` zone clustering, and `GradientBoostingRegressor` scoring.
  - *Reverse mode:* Given a specific zone or neighborhood, ranks the strongest candidate business types for that location.
  - Optional enrichment with **INEGI ENIGH** household income, population, and employment tables (`engine/enigh_loader.py`).
- **Multilingual Semantic Search (`engine/embeddings.py`):**
  - Encodes business names and SCIAN 6-digit activity descriptions with `paraphrase-multilingual-MiniLM-L12-v2` (384-dim) to locate true competitors even when official SCIAN codes are overly broad or mislabeled, with Parquet/NumPy caching.
- **Two-Step Grounded AI Market Researcher (`engine/market_agent.py`):**
  - **Step 1 (Grounding):** Queries Gemini with live **Google Search grounding** for current local competitors, rent ranges, regulations, and demographics, requiring inline source citations.
  - **Step 2 (Structured Extraction):** Feeds the grounded findings into a second JSON-mode call (`response_mime_type="application/json"`) to emit a validated `MarketStudyBrief` payload, streamed over Server-Sent Events (`/api/research-stream`, `/api/quick-brief-stream`).
- **Web Application & Streamlit Dashboard (`webapp/`, `app.py`):**
  - Flask REST API (`webapp/api.py`) with SQLite + `PyJWT` user authentication (`webapp/auth.py`) and an interactive frontend (`webapp/index.html`).
  - Alternative interactive Streamlit + Folium heatmap dashboard (`app.py`, `app_reverse.py`).

---

## Architecture & Project Structure

```text
market-pulse/
├── engine/
│   ├── data_loader.py       # DENUE loading, cleaning & AGEB feature aggregation
│   ├── enigh_loader.py      # Optional ENIGH household/income enrichment
│   ├── scoring_model.py     # ISC/IAD indices, KMeans clustering & GBDT scoring
│   ├── embeddings.py        # Multilingual sentence embeddings & semantic search
│   ├── market_agent.py      # Two-step Gemini grounded research + JSON extraction
│   ├── sector_profiles.py   # Sector definitions & SCIAN-6D mappings
│   └── data_catalog.py      # External dataset catalog metadata
├── webapp/
│   ├── api.py               # Flask REST API & SSE streaming endpoints
│   ├── auth.py              # SQLite + PyJWT authentication blueprint
│   ├── index.html           # Main dashboard UI
│   ├── login.html           # Auth UI
│   ├── css/                 # Stylesheets
│   └── js/                  # Frontend modules (wizard, dashboard, search, agent)
├── docs/
│   ├── MODEL_DOCUMENTATION.md
│   ├── DATA_SOURCES.md
│   └── ENHANCEMENTS.md
├── app.py                   # Streamlit dashboard (forward mode)
├── app_reverse.py           # Streamlit reverse-analysis flow
├── render.yaml              # Render deployment blueprint
└── requirements.txt
```

---

## Quick Start

### 1. Prerequisites & Installation

Requires **Python 3.10+**.

```bash
git clone https://github.com/herrerpm/market-pulse.git
cd market-pulse

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 2. Download Required Open Data (INEGI)

Raw government CSV datasets are not committed to this repository. Place the downloaded files in the repository root:

| File | Source | Required |
| --- | --- | --- |
| `denue_inegi_14_.csv` | [INEGI DENUE](https://www.inegi.org.mx/app/descarga/) — State: **Jalisco (14)** | Yes |
| `concentradohogar.csv` | [INEGI ENIGH](https://www.inegi.org.mx/programas/enigh/) — Household income | Optional |
| `poblacion.csv` | [INEGI ENIGH](https://www.inegi.org.mx/programas/enigh/) — Population | Optional |
| `trabajos.csv` | [INEGI ENIGH](https://www.inegi.org.mx/programas/enigh/) — Employment | Optional |

> Without the optional ENIGH files, the scoring engine falls back to DENUE-derived economic proxies automatically.

### 3. Configure AI Agent Mode (Optional)

To enable the Gemini grounded market-research agent, set `GOOGLE_API_KEY` (or `VERTEX_API_KEY`) in your environment or in a root `.env` file:

```bash
export GOOGLE_API_KEY="your_api_key_here"
```

Without an API key, the scoring engine, heatmaps, and semantic search continue to work normally while AI research endpoints remain disabled.

### 4. Run

**Flask web app (recommended):**

```bash
python webapp/api.py
```

Open `http://localhost:5000`. The initial startup builds and caches the DENUE index and semantic embeddings (~30–60s on first run; cached on subsequent launches).

**Streamlit dashboard:**

```bash
streamlit run app.py
```

---

## Documentation

Detailed technical methodology (in Spanish) is available in [`docs/`](docs/):
- [`docs/MODEL_DOCUMENTATION.md`](docs/MODEL_DOCUMENTATION.md) — Scoring methodology, ISC/IAD formulation, and AGEB aggregation
- [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) — INEGI DENUE & ENIGH data dictionary
- [`docs/ENHANCEMENTS.md`](docs/ENHANCEMENTS.md) — Semantic embeddings, reverse mode, and agent architecture notes

---

## Context

Built as a Data Science & Machine Learning postgraduate capstone project (Universidad Panamericana, 2026).
