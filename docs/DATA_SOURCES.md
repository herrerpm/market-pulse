# MarketPulse — Complementary Data Sources for Mexico

A practical, engineering-oriented guide to the datasets that take MarketPulse
beyond DENUE. Each entry covers what it unlocks, how to access it, format
quirks, licence notes, and how to join it to the AGEB-level feature table.

> Machine-readable version: `engine/data_catalog.py` (and the
> `/enhanced/data-sources` endpoint).

---

## Tier 0 — Already integrated

### DENUE (baseline)
- **Provider:** INEGI · **Granularity:** point (lat/lon) + AGEB
- **Fields used:** `nom_estab`, `nombre_act`, `codigo_act` (SCIAN 6-digit),
  `latitud`, `longitud`, `per_ocu`, `cve_mun`, `cve_ageb`, `cod_postal`
- **Caveat:** activity classification is noisy; see embeddings module for the fix.
- **Refresh:** semester

---

## Tier 1 — Drop-in AGEB enrichment (do this next)

### SCINCE 2020 (Censo de Población y Vivienda)
- **Provider:** INEGI · **URL:** https://www.inegi.org.mx/app/scince/
- **Granularity:** AGEB / manzana
- **Format:** ZIP per state → CSVs + shapefiles. Jalisco code is `14`.
- **High-value columns**
  - `POBTOT`, `POBFEM`, `POBMAS` — population, sex split
  - `POB0_14`, `POB15_64`, `POB65MAS` — age brackets
  - `GRAPROES` — avg years of schooling (strong income proxy)
  - `P18YM_PB` — % with completed higher ed
  - `VIVTOT`, `VPH_*` — housing stock and amenities
  - `TVIVHAB` — total inhabited; `VPH_DESOCUP` — vacant (oferta de renta)
  - `PEA` — economically active population
- **Join key to MarketPulse:** `cve_ent + cve_mun + cve_loc + cve_ageb`
- **What it unlocks:** replace the noisy income proxy derived from `per_ocu`
  with real demographics; segment zones by age, education, household type.

### CONEVAL multidimensional poverty
- **URL:** https://www.coneval.org.mx/
- **Granularity:** municipio (can be fused with AGEB via population-weighted mapping)
- **Key indicator:** `% pob_pobreza`, `% pob_pobreza_extrema`, `idx_rezago_social`
- **Use in model:** anti-complementary for premium sectors; complementary for
  abarrotes and low-ticket F&B.

### OpenStreetMap POIs (Overpass API or GeoFabrik export)
- **URL:** https://download.geofabrik.de/north-america/mexico.html
- **Granularity:** point
- **Use `pyrosm` or `osmnx`** to load Jalisco PBF; filter `amenity=bus_station`,
  `highway=bus_stop`, `amenity=school`, `amenity=parking`, `leisure=park`,
  `shop=*`, `amenity=hospital`.
- **Unlocks:** transit accessibility, parking availability, green space,
  civic infrastructure — all things DENUE does not index.
- **Licence:** ODbL (attribution mandatory).

---

## Tier 2 — High-leverage signals

### IMSS — Cubos dinámicos
- **URL:** http://www.imss.gob.mx/conoce-al-imss/cubos
- **Granularity:** municipio (some dimensions reach delegación / subdelegación)
- **What it unlocks:** monthly formal-employment count by municipality and
  NAICS-like sector; average wage. This is a **much** better income proxy
  than DENUE's `per_ocu`.
- **Access:** OLAP cubes — use the official REST endpoints or export to CSV
  via the web UI and ingest.

### SESNSP — Incidencia delictiva
- **URL:** https://www.gob.mx/sesnsp/acciones-y-programas/incidencia-delictiva
- **Granularity:** municipio, monthly
- **Key columns:** robo a comercio, robo a transeúnte, violencia familiar
- **Use:** risk penalty for retail / bar / housing; surface in sector brief.

### Google Places API
- **URL:** https://developers.google.com/maps/documentation/places
- **Price:** $17 / 1000 requests (free tier credits available)
- **Unlocks:** rating, #reviews, price_level ($-$$$$), popular_times (real
  foot-traffic proxy), opening hours.
- **Suggested ingest pattern:** for each ranked zone, fetch nearby places
  within 800 m for the target SCIAN family; persist to `.cache/places/`.

### Google Trends
- **URL:** https://trends.google.com/trends
- **Access:** `pytrends` (unofficial) or the new official API
- **Unlocks:** trend curves for search terms per DMA (Guadalajara is a DMA).
  Useful for leading-indicator signals ("¿quiere abrir un sushi? ¿está
  cayendo el interés?").

---

## Tier 3 — Specialized by sector

### Real estate
- **Inmuebles24:** scrape or use existing Kaggle/Databricks dumps (100K+ listings).
  Fields: price MXN, type (sale/rent), m² total/build, bedrooms, bathrooms,
  amenities, coords. Join via nearest-AGEB.
- **Vivanuncios / Lamudi:** secondary sources for cross-checking.
- **SHF housing-price index:** official quarterly index, good for trend.

### Health / wellness
- **DGIS — Cubos de salud** (https://www.dgis.salud.gob.mx/): hospital
  utilization.
- **IMSS afiliación** (part of the same cubos): insured population per muni,
  proxies "who can pay for a consultorio privado".

### Nightlife & premium F&B
- **VIIRS nighttime lights** (https://eogdata.mines.edu/products/vnl/): monthly
  luminosity raster. Aggregate to AGEB to discriminate commercial vs.
  residential vs. dormant zones.
- **SECTUR** — tourist arrivals by region; combine with hotel density for
  areas like Centro Histórico, Chapultepec.

### Retail
- **ANTAD** (membership) — SSS trends for modern retail format.
- **AC Nielsen / Kantar** (paid) — reserved for enterprise deployments.

---

## Tier 4 — Exotic but fun

### Meta High Resolution Building Footprints
- **URL:** https://github.com/facebookresearch/data_for_good_at_meta
- **Granularity:** manzana / ~building
- **Unlocks:** detect *new* developments that DENUE / census haven't captured
  yet — a leading indicator of neighbourhood change.

### Twitter / X geo-tagged posts
- **Access:** filtered API (paid tier) or third-party providers
- **Unlocks:** real-time event and sentiment signals, especially for
  gentrification analysis, openings, safety perception shifts.

### Mobile-phone mobility data (INEGI MovI, Cuebiq, Veraset)
- **Price:** enterprise
- **Unlocks:** genuine footfall, catchment polygons, daytime vs. nighttime
  population — the holy grail for retail siting.

---

## Suggested integration order (ROI-ranked)

| # | Source | Effort | Unlock |
|---|---|---|---|
| 1 | SCINCE 2020 AGEB | Low (CSV join) | Real demographics for IAD |
| 2 | OSM POIs via Overpass | Medium | Transit / parking / green space |
| 3 | Google Places | Medium (API key + budget) | Direct demand signals |
| 4 | IMSS cubos | Medium | Real wages replace `per_ocu` |
| 5 | Inmuebles24 | High (scrape + clean) | Unlocks housing sector entirely |
| 6 | SESNSP crime | Low | Risk-adjusted scoring |
| 7 | VIIRS nightlights | Medium | Commercial activity proxy |
| 8 | CONEVAL poverty | Low | Contextual socioeconomic layer |

---

## Ingestion pattern used throughout

```python
# Every external source lands in .cache/ as Parquet, joined on cve_ageb (or
# nearest-AGEB for point data), then merged into zone_features once per
# refresh. See engine/data_catalog.py for metadata-driven loaders.

zone_features = (
    zone_features
    .merge(scince_2020, on="cve_ageb", how="left")
    .merge(imss_muni,   on="cve_mun",  how="left")
    .merge(osm_counts,  on="cve_ageb", how="left")
    .merge(places_agg,  on="cve_ageb", how="left")
)
```

This keeps every new source additive: the baseline model keeps running even
when a source is down or not yet ingested.
