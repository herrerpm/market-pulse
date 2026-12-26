# MarketPulse — Enhancement Suite

This document describes the v3 enhancement layer that turns MarketPulse from a
quantitative scoring demo into a production-grade market-study platform for
Mexico.

The enhancement is **additive**: the baseline ISC/IAD/Income model and the
existing Flask API remain untouched. New capability lives in:

```
engine/
  embeddings.py        # semantic search, mismatch detection, archetypes
  sector_profiles.py   # sector-specific scoring overrides
  data_catalog.py      # catalog of complementary Mexican datasets
  market_agent.py      # Claude agent with web search
webapp/
  enhanced_api.py      # new Flask blueprint  (URL prefix: /enhanced)
  enhanced.html        # new UI page
ENHANCEMENTS.md
DATA_SOURCES.md
```

---

## 1. Semantic embeddings on DENUE

### Problem solved

DENUE business names and activity codes do not always agree. A stall called
"TACOS DOÑA LUPE" can end up classified as a café (SCIAN 722515) because the
enumerator mis-keyed it. Keyword matching on `nom_estab` catches some of these
cases, but it fails on synonyms ("antojitos", "dorados", "suadero"), on
descriptive names ("EL RINCÓN DEL PASTOR"), and on true ambiguity
("SAZÓN MEXICANO").

### Approach

Each DENUE row is encoded into a 384-dim L2-normalised vector by
`paraphrase-multilingual-MiniLM-L12-v2`. The encoded string is:

```
[nom_estab] | [nombre_act]
```

Optionally the vialidad is appended for stronger address-aware context.

Vectors are cached as float16 in `.cache/denue_embeddings.npz` so subsequent
loads are instantaneous.

### Capabilities exposed

| Capability | Endpoint | What it does |
|---|---|---|
| Semantic search | `POST /enhanced/semantic-search` | "cafetería para trabajar" → real coworking-style cafés regardless of SCIAN |
| Mismatch detection | `POST /enhanced/detect-mismatches` | Names that look like X but are SCIAN-coded as Y → data-quality bug or hidden competitor |
| Similar-to | `emb.similar_to_row(id)` | Nearest neighbours to a seed business — true competitor discovery |
| Archetype discovery | `GET /enhanced/archetypes?k=32` | K-means on embeddings reveals latent segments (e.g. "dark kitchens", "cafés de brunch", "taquerías al pastor") |

### Install

```
pip install sentence-transformers
```

First build takes ~2-3 min on CPU for ~225K GDL rows; subsequent runs load
the cache in < 2 s.

---

## 2. Sector-specific analysis profiles

### Problem solved

A single scoring formula is wrong for every business. A taquería cares about
foot traffic and offices; a premium restaurant cares about parking and hotels;
a lavandería cares about young-renter density. The baseline model treats all
of them the same.

### Approach

`engine/sector_profiles.py` declares a registry of **sector profiles**. Each
profile specifies:

- SCIAN targets and complementary/anti-complementary codes
- Weights for `{w_isc, w_iad, w_income, w_sector}` — note the new **w_sector**
  component
- A list of **sector features** that are computed by aggregating DENUE
  businesses in curated SCIAN buckets (office density, school density, medical
  cluster, entertainment cluster, residential density, …)

`compute_composite()` evaluates:

```
score = w_isc·(1-ISC) + w_iad·IAD + w_income·Income + w_sector·SectorScore
```

Profiles currently shipped: restaurant_casual, restaurant_premium,
cafe_specialty, bar_cantina, abarrotes, farmacia, ropa_boutique,
consultorio_medico, gimnasio, estetica, lavanderia, vivienda_renta.

Adding a new one is a ~10-line declarative config.

---

## 3. Data catalog of complementary Mexican sources

`engine/data_catalog.py` lists every open and semi-open Mexican dataset that
can enrich MarketPulse, with metadata per entry:

```
key, name, provider, url, granularity, update_freq,
unlocks[],              # capabilities this dataset enables
applies_to_sectors[],   # profile keys that benefit
access,                 # open-csv | open-api | scrape | paywall | manual-request
licence, notes
```

### Currently catalogued

- **SCINCE 2020** — AGEB-level census (age, income proxy, vivienda, escolaridad)
- **CONEVAL** — poverty and social-gap indicators
- **IMSS Cubos** — monthly formal employment by municipality
- **ENIGH** — household income & expenditure patterns
- **Inmuebles24** — real-estate listings (sale & rent, per-colonia)
- **Sociedad Hipotecaria Federal** — official housing price index
- **OpenStreetMap** — POIs, transit, cycling, parking
- **SITREN / Mi Macro** — public-transit ridership in GDL
- **SESNSP** — monthly crime incidence
- **ENVIPE** — perceived safety
- **Google Places** — reviews, foot traffic, price tier
- **Google Trends** — search interest by category/region
- **ANTAD** — modern retail same-store sales
- **SAT padrón** — registered economic activity
- **NASA VIIRS** — nighttime lights
- **Meta building footprints** — new development detection

See `DATA_SOURCES.md` for recommended integration order and engineering notes.

---

## 4. Agentic market research (Gemini · Google AI Studio)

`engine/market_agent.py` wraps the **google-genai** SDK with Gemini 2.5 and
the built-in **Grounding with Google Search** tool, plus a system instruction
that forces:

1. Cited claims (URL + date)
2. Local grounding (Jalisco / GDL / the specific zone)
3. Honesty about uncertainty
4. Strict JSON envelope for programmatic consumption

### Use cases

- *"What's the restaurant scene in Providencia in 2026?"* → summary,
  opportunities, risks, trends, key competitors, regulations, sources.
- *"Recent residential developments announced in Tlajomulco"* → list with
  dates and URLs.
- *"Alcohol licence rules in Zapopan"* → current regulations + links.

### Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/enhanced/research` | Full research brief (sync, ~20-40 s) |
| POST | `/enhanced/research-stream` | Same but streamed via SSE for live UI |
| POST | `/enhanced/ask` | Free-form Q&A with optional MarketPulse context |
| GET  | `/enhanced/agent-status` | Whether the agent is configured |

### Configuration

```
pip install google-genai
export GEMINI_API_KEY=...          # from https://aistudio.google.com/app/apikey
# or GOOGLE_API_KEY — both are accepted
```

If the key is missing, the agent endpoints return 500 with a clear message
and the UI badge turns red. The rest of the platform keeps working.

### Why Gemini (not another model)

- **Native Grounding with Google Search** — Google's search index is the
  world's largest and freshest, and it's integrated directly into Gemini's
  inference path with first-class `grounding_metadata`.
- **AI Studio pricing** — lives in the same project as the rest of the
  deployment's Google Cloud usage, simplifying ops and billing.
- **Free tier for dev** — generous quota on `gemini-2.5-flash` for
  prototyping without a credit-card wall.

---

## 5. New UI page

`webapp/enhanced.html` is a standalone page served at
`/enhanced/`. It provides six tabs:

1. **Búsqueda Semántica** — describe a business in natural language, find it.
2. **Detectar Mal Clasificados** — data-quality / hidden-competitor discovery.
3. **Perfiles Sectoriales** — browse and run sector-specific rankings.
4. **Agente de Investigación** — ask Claude about a zone+sector, get a
   cited brief.
5. **Catálogo de Datasets** — explore the recommended external sources with
   filters by sector and access type.
6. **Arquetipos (Clusters)** — explore latent business segments.

It matches the existing dark-theme design tokens so it feels native.

---

## 6. Wiring the blueprint

The enhancements live on their own blueprint to avoid touching the existing
`webapp/api.py`. To mount them on the current app:

```python
# In the file that builds your Flask app
from webapp.enhanced_api import enhanced_bp, init as init_enhanced

app = Flask(...)
# ... existing routes ...

# Share the DENUE frame already loaded at startup:
init_enhanced(denue=denue_df, zone_features=zone_features_df)
app.register_blueprint(enhanced_bp)
```

Or run it standalone on port 5050 for side-by-side testing:

```
python -m webapp.enhanced_api
```

---

## 7. Roadmap beyond this suite

The three highest-leverage next steps:

1. **Foot traffic** — integrate Google Places `popular_times` as a direct
   demand signal (replaces `foot_traffic_proxy` heuristic).
2. **Real-estate join** — scrape / license Inmuebles24 and join per-colonia
   median rent onto `zone_features`. Unlocks real income estimates and the
   `vivienda_renta` profile.
3. **Nightlife / nighttime activity** — VIIRS nightlight monthly series
   gives a continuous proxy that discriminates commercial vs. dormant zones
   without needing paid APIs.

Each of these is a clean addition to the catalog → embeddings / scoring
pipeline already shipped.
