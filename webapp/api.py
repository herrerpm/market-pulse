"""
MarketPulse API — Flask backend serving the ML engine.
"""

import os
import sys
from pathlib import Path

# Add parent to path so we can import engine
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Load .env from project root before any other imports read os.environ
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

import numpy as np
import pandas as pd
from flask import Flask, g, jsonify, request, send_from_directory
from flask_cors import CORS

from engine import embeddings, enigh_loader, market_agent
from engine.data_loader import (
    GDL_METRO_MUNIS,
    build_zone_features,
    ensure_denue_csv,
    load_denue,
)
from engine.scoring_model import (
    BUSINESS_TYPES,
    find_competitors,
    get_activity_categories,
    list_zones,
    rank_businesses_for_zone,
    rank_zones,
)

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

# Auth blueprint
from auth import auth_bp, decode_token  # noqa: E402

app.register_blueprint(auth_bp)

# ------------------------------------------------------------------
# Auth guard — all /api/ routes except /api/auth/ require a valid token
# ------------------------------------------------------------------
_OPEN_PREFIXES = ("/api/auth/", "/api/municipalities", "/api/business-types")


@app.before_request
def require_auth():
    """Validate Bearer token for protected API routes."""
    path = request.path
    if not path.startswith("/api/"):
        return None
    for prefix in _OPEN_PREFIXES:
        if path.startswith(prefix):
            return None
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return jsonify({"error": "Autenticación requerida"}), 401
    token = auth_header[7:]
    try:
        payload = decode_token(token)
        g.user_id = payload["sub"]
        g.user_email = payload["email"]
    except Exception:
        return jsonify({"error": "Token inválido o expirado"}), 401
    return None


# ---------------------------------------------------------------------------
# Load data once at startup
# ---------------------------------------------------------------------------
print("Loading DENUE data...")
ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ensure_denue_csv(ROOT)
DF_ALL = load_denue(DATA_PATH, metro_only=True)
ZONE_FEATURES = build_zone_features(DF_ALL)
print(f"Loaded {len(DF_ALL):,} businesses, {len(ZONE_FEATURES):,} zones")

# Embeddings loaded lazily on first search request to keep startup RAM low
EMBEDDINGS = None

# ENIGH — real household income + spending per muni (Jalisco only)
ENIGH_STATS = None
ENIGH_PATH = ROOT / "concentradohogar.csv"
POB_PATH = ROOT / "poblacion.csv"
TRAB_PATH = ROOT / "trabajos.csv"
if ENIGH_PATH.exists():
    try:
        print("Loading ENIGH concentrado + demographics...")
        # Get raw concentrado to link others
        c_df = enigh_loader.load_concentrado(ENIGH_PATH, state_filter="14")

        # Build base stats with population data
        ENIGH_STATS = enigh_loader.muni_stats(c_df)
        ENIGH_STATS = enigh_loader.build_stats(
            ENIGH_PATH, state_filter="14", poblacion_path=POB_PATH
        )

        # Add employment mix
        if TRAB_PATH.exists():
            print("Loading ENIGH employment (trabajos.csv)...")
            ENIGH_STATS = enigh_loader.load_trabajos(ENIGH_STATS, TRAB_PATH, c_df)

        ENIGH_STATS = enigh_loader.attach_muni_name(ENIGH_STATS, GDL_METRO_MUNIS)
        zmg_munis = ENIGH_STATS[ENIGH_STATS["muni_name"].notna()]
        print(f"ENIGH: {len(ENIGH_STATS)} Jalisco munis ({len(zmg_munis)} in ZMG)")
    except Exception as e:
        print(f"[warn] ENIGH load failed: {e}")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    return send_from_directory(".", "index.html")


@app.route("/login")
def login_page():
    return send_from_directory(".", "login.html")


@app.route("/api/business-types")
def get_business_types():
    """Return available business types grouped by sector."""
    types = {}
    for name, config in BUSINESS_TYPES.items():
        if name == "Negocio Personalizado":
            continue
        sector = config["sector_2d"]
        sector_label = {
            "72": "Gastronomia",
            "46": "Comercio",
            "81": "Servicios",
            "62": "Salud",
            "71": "Entretenimiento",
            "54": "Profesional",
        }.get(sector, "Otro")
        if sector_label not in types:
            types[sector_label] = []
        types[sector_label].append(
            {
                "name": name,
                "scian_codes": config["scian_codes"],
                "target_income": config["target_income"],
            }
        )
    return jsonify(types)


@app.route("/api/municipalities")
def get_municipalities():
    """Return available municipalities with business counts."""
    counts = DF_ALL["muni_name"].value_counts().to_dict()
    munis = []
    for code, name in GDL_METRO_MUNIS.items():
        munis.append(
            {
                "code": code,
                "name": name,
                "businesses": counts.get(name, 0),
            }
        )
    return jsonify(sorted(munis, key=lambda x: -x["businesses"]))


@app.route("/api/analyze", methods=["POST"])
def analyze():
    """Run the full analysis pipeline."""
    data = request.json
    business_type = data.get("business_type", "Tacos y Tortas")
    custom_keywords = data.get("custom_keywords")
    custom_scian = data.get("custom_scian")
    w_isc = float(data.get("w_isc", 0.40))
    w_iad = float(data.get("w_iad", 0.35))
    w_income = float(data.get("w_income", 0.25))
    top_n = int(data.get("top_n", 30))
    municipalities = data.get("municipalities")

    # Filter by municipality
    if municipalities:
        zone_mask = ZONE_FEATURES["muni"].isin(municipalities)
        zones = ZONE_FEATURES[zone_mask].copy().reset_index(drop=True)
        df = DF_ALL[DF_ALL["muni_name"].isin(municipalities)].copy()
    else:
        zones = ZONE_FEATURES.copy()
        df = DF_ALL.copy()

    if len(zones) == 0:
        return jsonify({"error": "No zones match the filters"}), 400

    results = rank_zones(
        zones,
        df,
        business_type,
        custom_keywords=custom_keywords,
        custom_scian=custom_scian,
        w_isc=w_isc,
        w_iad=w_iad,
        w_income=w_income,
        top_n=top_n,
        enigh_stats=ENIGH_STATS,
        df_competitors=DF_ALL,  # full metro dataset — ISC captures cross-boundary rivals
    )

    # Serialize results
    ranked = results["ranked_zones"]
    all_zones = results["all_zones"]
    feat_imp = results["feature_importance"]

    # Heatmap data: all zones with scores (already filtered to selected municipalities)
    heatmap = all_zones[
        ["lat_center", "lon_center", "opportunity_score"]
    ].values.tolist()

    # Competitors — ISC used all-metro data for accuracy, but display only
    # competitors inside the selected municipalities so the map stays bounded.
    all_competitors = results["competitors"]
    if municipalities:
        display_competitors = all_competitors[
            all_competitors["muni_name"].isin(municipalities)
        ]
    else:
        display_competitors = all_competitors

    comp_sample = (
        display_competitors.sample(min(800, len(display_competitors)), random_state=42)
        if len(display_competitors) > 0
        else display_competitors
    )
    comp_points = comp_sample[
        ["latitud", "longitud", "nom_estab", "nombre_act"]
    ].values.tolist()

    # Competitor count by municipality (scoped to selection)
    comp_by_muni = {}
    if len(display_competitors) > 0:
        comp_by_muni = display_competitors.groupby("muni_name").size().to_dict()

    # Sector distribution
    sector_dist = df.groupby("sector_name").size().to_dict()

    return jsonify(
        {
            "ranked_zones": ranked[
                [
                    "colonia",
                    "muni",
                    "cod_postal",
                    "lat_center",
                    "lon_center",
                    "opportunity_score",
                    "isc",
                    "iad",
                    "income_index",
                    "n_competitors",
                    "total_businesses",
                    "cluster",
                ]
            ].to_dict(orient="records"),
            "heatmap": heatmap,
            "competitors": comp_points,
            "total_competitors": len(display_competitors),
            "total_businesses": len(df),
            "total_zones": len(zones),
            "avg_score": float(ranked["opportunity_score"].mean()),
            "comp_by_muni": comp_by_muni,
            "sector_dist": sector_dist,
            "feature_importance": feat_imp.head(10).to_dict(orient="records"),
            "isc_distribution": all_zones["isc"].describe().to_dict(),
            "iad_distribution": all_zones["iad"].describe().to_dict(),
        }
    )


@app.route("/api/zone/<zone_colonia>")
def zone_detail(zone_colonia):
    """Get detailed info for a specific zone."""
    zone = ZONE_FEATURES[ZONE_FEATURES["colonia"] == zone_colonia]
    if len(zone) == 0:
        return jsonify({"error": "Zone not found"}), 404

    zone_row = zone.iloc[0]
    zone_id = zone_row["zone_id"]

    # Get businesses in this zone
    biz_in_zone = DF_ALL[DF_ALL["zone_id"] == zone_id]
    top_activities = biz_in_zone["nombre_act"].value_counts().head(10).to_dict()

    # Individual business coordinates for map visualization (capped at 300)
    biz_coords = biz_in_zone.dropna(subset=["latitud", "longitud"])
    biz_sample = (
        biz_coords.sample(min(300, len(biz_coords)), random_state=42)
        if len(biz_coords) > 0
        else biz_coords
    )
    nearby_businesses = [
        [
            float(r.latitud),
            float(r.longitud),
            r.nom_estab if isinstance(r.nom_estab, str) else "",
            r.nombre_act if isinstance(r.nombre_act, str) else "",
        ]
        for r in biz_sample.itertuples()
    ]

    return jsonify(
        {
            "colonia": zone_row["colonia"],
            "muni": zone_row["muni"],
            "cod_postal": zone_row["cod_postal"],
            "lat": float(zone_row["lat_center"]),
            "lon": float(zone_row["lon_center"]),
            "total_businesses": int(zone_row["total_businesses"]),
            "avg_employees": float(zone_row["avg_employees"]),
            "diversity_index": float(zone_row["business_diversity_index"]),
            "n_retail": int(zone_row["n_retail"]),
            "n_food": int(zone_row["n_food"]),
            "n_services": int(zone_row["n_services"]),
            "n_health": int(zone_row["n_health"]),
            "n_education": int(zone_row["n_education"]),
            "n_entertainment": int(zone_row["n_entertainment"]),
            "n_finance": int(zone_row["n_finance"]),
            "top_activities": top_activities,
            "nearby_businesses": nearby_businesses,
        }
    )


# ---------------------------------------------------------------------------
# Reverse Analysis: Best business for a given location
# ---------------------------------------------------------------------------


@app.route("/api/zones")
def get_zones():
    """List available zones, optionally filtered by municipality or search term."""
    muni = request.args.get("muni")
    search = request.args.get("search")
    limit = int(request.args.get("limit", 200))

    zones = list_zones(ZONE_FEATURES, muni=muni, search=search, limit=limit)
    return jsonify(zones.to_dict(orient="records"))


@app.route("/api/analyze-location", methods=["POST"])
def analyze_location():
    """
    Reverse analysis: given a location, rank all business types by opportunity.
    Body: {
        zone_id?, zone_colonia?, zone_muni?,
        lat?, lon?,
        w_isc, w_iad, w_income,
        radius_km?
    }
    """
    data = request.json
    zone_id = data.get("zone_id")
    zone_colonia = data.get("zone_colonia")
    zone_muni = data.get("zone_muni")
    lat = data.get("lat")
    lon = data.get("lon")
    w_isc = float(data.get("w_isc", 0.40))
    w_iad = float(data.get("w_iad", 0.35))
    w_income = float(data.get("w_income", 0.25))
    radius_km = float(data.get("radius_km", 1.5))

    if lat is not None:
        lat = float(lat)
    if lon is not None:
        lon = float(lon)

    if not any([zone_id, zone_colonia, lat is not None]):
        return jsonify({"error": "Provide zone_id, zone_colonia, or lat/lon"}), 400

    try:
        results = rank_businesses_for_zone(
            ZONE_FEATURES,
            DF_ALL,
            zone_id=zone_id,
            zone_colonia=zone_colonia,
            zone_muni=zone_muni,
            lat=lat,
            lon=lon,
            w_isc=w_isc,
            w_iad=w_iad,
            w_income=w_income,
            radius_km=radius_km,
            enigh_stats=ENIGH_STATS,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404

    ranked = results["ranked_businesses"]

    return jsonify(
        {
            "zone_info": results["zone_info"],
            "ranked_businesses": ranked[
                [
                    "business_type",
                    "sector_2d",
                    "target_income",
                    "opportunity_score",
                    "isc",
                    "iad",
                    "income_fit",
                    "nearby_competitors",
                    "nearby_complementary",
                    "complementary_score",
                    "demand_gap",
                ]
            ].to_dict(orient="records"),
            "all_nearby_count": results["all_nearby_count"],
            "nearby_sector_distribution": results["nearby_sector_distribution"],
        }
    )


# ---------------------------------------------------------------------------
# ENIGH — Real household demand endpoints
# ---------------------------------------------------------------------------


@app.route("/api/enigh/sector-demand", methods=["POST"])
def enigh_sector_demand():
    """Body: {"sector": "...", "muni_codes": [...]}"""
    if ENIGH_STATS is None or ENIGH_STATS.empty:
        return jsonify({"error": "ENIGH stats not loaded on server"}), 503

    body = request.json
    sector = str(body.get("sector", "")).strip()
    muni_codes = body.get("muni_codes")

    # Use the loader logic
    demand = enigh_loader.demand_by_muni(ENIGH_STATS, sector)
    if demand.empty:
        return jsonify({"sector": sector, "per_muni": [], "overall_mean": None})

    subset = ENIGH_STATS.copy()
    if muni_codes:
        subset = subset.loc[subset.index.intersection(muni_codes)]

    weights = (
        subset["n_households_weighted"].astype(float).reindex(demand.index).fillna(0.0)
    )
    demand_selected = demand.reindex(subset.index).dropna()
    w = weights.reindex(demand_selected.index).fillna(0.0)
    overall = float((demand_selected * w).sum() / w.sum()) if w.sum() > 0 else None

    per_muni = []
    for code, val in demand_selected.items():
        row = subset.loc[code]
        per_muni.append(
            {
                "muni_code": code,
                "muni_name": row.get("muni_name"),
                "demand_mxn_monthly": float(val),
                "n_households_weighted": int(row.get("n_households_weighted", 0)),
                "n_households_sample": int(row.get("n_households_sample", 0)),
                "avg_age": float(row.get("avg_age", 0)) if "avg_age" in row else None,
                "pct_higher_ed": float(row.get("pct_higher_ed", 0))
                if "pct_higher_ed" in row
                else None,
                "employment_mix": row.get("employment_mix")
                if "employment_mix" in row
                else None,
            }
        )
    per_muni.sort(key=lambda r: -r["demand_mxn_monthly"])

    # Determine matched buckets for UI labels
    from engine import enigh_loader as el

    key = el._normalize_sector_key(sector)
    buckets = el.SECTOR_TO_BUCKETS.get(key, [])
    if not buckets:
        for alias, b in el.SECTOR_TO_BUCKETS.items():
            if alias and alias in key:
                buckets = b
                break

    return jsonify(
        {
            "sector": sector,
            "matched_buckets": [
                {"key": b, "label": el.SPENDING_BUCKETS.get(b, b)}
                for b in (buckets or [])
            ],
            "per_muni": per_muni,
            "overall_mean": overall,
        }
    )


# ---------------------------------------------------------------------------
# AI Search & Agent Research
# ---------------------------------------------------------------------------


@app.route("/api/semantic-search", methods=["POST"])
def semantic_search():
    global EMBEDDINGS
    if EMBEDDINGS is None:
        print("Building embeddings on first search request...")
        EMBEDDINGS = embeddings.build_or_load(DF_ALL)
    body = request.json
    query = body.get("query", "").strip()
    top_k = int(body.get("top_k", 20))
    if not query:
        return jsonify({"error": "query is required"}), 400

    hits = EMBEDDINGS.search(query, top_k=top_k)
    import json

    return jsonify(
        {
            "query": query,
            "count": len(hits),
            "results": json.loads(hits.to_json(orient="records", force_ascii=False)),
        }
    )


_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


def _sse_response(gen_fn):
    import json
    from flask import Response

    def gen():
        yield ": keepalive\n\n"
        try:
            for event in gen_fn():
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'error': str(exc)})}\n\n"

    return Response(gen(), mimetype="text/event-stream", headers=_SSE_HEADERS)


@app.route("/api/quick-brief", methods=["POST"])
def quick_brief():
    body = request.json
    zone = body.get("zone_name", "").strip()
    muni = body.get("municipio", "Guadalajara").strip()
    sector = body.get("sector_label", "negocio local").strip()
    business_type = body.get("business_type")
    if not zone:
        return jsonify({"error": "zone_name is required"}), 400
    try:
        result = market_agent.quick_brief_sync(zone, muni, sector, business_type)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/quick-brief-stream", methods=["POST"])
def quick_brief_stream():
    body = request.json
    zone = body.get("zone_name", "").strip()
    muni = body.get("municipio", "Guadalajara").strip()
    sector = body.get("sector_label", "negocio local").strip()
    business_type = body.get("business_type")
    if not zone:
        return jsonify({"error": "zone_name is required"}), 400

    return _sse_response(
        lambda: market_agent.stream_quick_brief(zone, muni, sector, business_type)
    )


@app.route("/api/research-stream", methods=["POST"])
def research_stream():
    body = request.json
    zone = body.get("zone_name", "").strip()
    muni = body.get("municipio", "Guadalajara").strip()
    sector = body.get("sector_label", "negocio local").strip()
    business_type = body.get("business_type")
    if not zone:
        return jsonify({"error": "zone_name is required"}), 400

    return _sse_response(
        lambda: market_agent.stream_research(zone, muni, sector, business_type)
    )


@app.route("/api/research", methods=["POST"])
def research_sync():
    """
    Full two-step structured market study (grounding + JSON extraction).
    Returns a complete ResearchBrief with financial estimates, competitor
    list, regulations, and recommended actions.
    Body: {zone_name, municipio, sector_label, business_type?}
    """
    body = request.json
    zone = body.get("zone_name", "").strip()
    muni = body.get("municipio", "Guadalajara").strip()
    sector = body.get("sector_label", "negocio local").strip()
    business_type = body.get("business_type")
    if not zone:
        return jsonify({"error": "zone_name is required"}), 400

    try:
        brief = market_agent.research_zone_sector(zone, muni, sector, business_type)
        return jsonify(
            {
                "summary": brief.summary,
                "opportunities": brief.opportunities,
                "risks": brief.risks,
                "trends": brief.trends,
                "key_competitors": brief.key_competitors,
                "regulations": brief.regulations,
                "customer_profile": brief.customer_profile,
                "avg_ticket_mxn": brief.avg_ticket_mxn,
                "investment_range_mxn": brief.investment_range_mxn,
                "monthly_revenue_potential_mxn": brief.monthly_revenue_potential_mxn,
                "payback_months": brief.payback_months,
                "recommended_actions": brief.recommended_actions,
                "seasonality": brief.seasonality,
                "location_criteria": brief.location_criteria,
                "confidence": brief.confidence,
                "sources": brief.sources,
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/agent-status")
def agent_status():
    """Whether the agent is configured (Gemini API key)."""
    import os

    return jsonify(
        {
            "available": market_agent.agent_available(),
            "has_api_key": bool(
                os.environ.get("GOOGLE_API_KEY") or os.environ.get("VERTEX_API_KEY")
            ),
        }
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(debug=False, port=port, host="0.0.0.0")
