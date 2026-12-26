"""
MarketPulse - Location Scoring & ML Model v2
Computes ISC, IAD, and composite opportunity scores for each zone.

Key fixes from v1:
- Business types derived from actual DENUE nombre_act (SCIAN 6-digit)
- Centro bias eliminated: log-scaled density, heavier ISC penalty
- Strict competitor matching: exact SCIAN-6D codes, not broad prefixes
"""

from __future__ import annotations

import pandas as pd
import numpy as np
from sklearn.preprocessing import MinMaxScaler
from sklearn.cluster import KMeans
from sklearn.ensemble import GradientBoostingRegressor
from scipy.spatial.distance import cdist

from engine import enigh_loader


# ---------------------------------------------------------------------------
# Business type definitions — derived from actual DENUE nombre_act data
# Uses exact SCIAN 6-digit codes (not broad prefixes)
# ---------------------------------------------------------------------------

BUSINESS_TYPES = {
    # ... (rest of BUSINESS_TYPES remains the same)
    # --- FOOD & BEVERAGE ---
    "Tacos y Tortas": {
        "scian_codes": ["722514"],
        "keywords": ["tacos", "tortas", "taquería", "taqueria"],
        "target_income": "low-medium",
        "complementary_codes": ["461110", "461130", "722515"],
        "sector_2d": "72",
    },
    "Restaurante a la carta / Comida corrida": {
        "scian_codes": ["722511"],
        "keywords": ["restaurante", "comida corrida"],
        "target_income": "medium",
        "complementary_codes": ["722412", "722515", "461211"],
        "sector_2d": "72",
    },
    "Antojitos Mexicanos": {
        "scian_codes": ["722513"],
        "keywords": ["antojitos", "gorditas", "sopes", "tamales", "pozole", "birria", "menudo"],
        "target_income": "low-medium",
        "complementary_codes": ["461110", "722514", "461130"],
        "sector_2d": "72",
    },
    "Cafetería / Nevería": {
        "scian_codes": ["722515"],
        "keywords": ["cafetería", "cafeteria", "café", "cafe", "coffee", "nevería", "neveria"],
        "target_income": "medium-high",
        "complementary_codes": ["465311", "611122", "541211"],
        "sector_2d": "72",
    },
    "Mariscos y Pescados": {
        "scian_codes": ["722512"],
        "keywords": ["mariscos", "pescados", "ceviche", "camarón", "camaron"],
        "target_income": "medium",
        "complementary_codes": ["722412", "461211", "722511"],
        "sector_2d": "72",
    },
    "Pizza / Hamburguesas / Hot Dogs / Pollo": {
        "scian_codes": ["722517"],
        "keywords": ["pizza", "hamburguesa", "hot dog", "pollo rostizado"],
        "target_income": "low-medium",
        "complementary_codes": ["461110", "722515", "722514"],
        "sector_2d": "72",
    },
    "Restaurante de Sushi / Comida Japonesa": {
        "scian_codes": [],
        "keywords": ["sushi", "japonés", "japones", "japanese", "ramen", "poke", "temaki", "nigiri", "yakitori"],
        "target_income": "medium-high",
        "complementary_codes": ["722515", "713943", "466212"],
        "sector_2d": "72",
    },
    "Bar / Cantina": {
        "scian_codes": ["722412"],
        "keywords": ["bar", "cantina", "cervecería", "cerveceria", "pub"],
        "target_income": "medium",
        "complementary_codes": ["722511", "722514", "722411"],
        "sector_2d": "72",
    },
    # --- RETAIL ---
    "Abarrotes / Miscelánea": {
        "scian_codes": ["461110"],
        "keywords": ["abarrotes", "miscelánea", "miscelanea"],
        "target_income": "low-medium",
        "complementary_codes": ["461130", "311830", "461150"],
        "sector_2d": "46",
    },
    "Minisuper": {
        "scian_codes": ["462112"],
        "keywords": ["minisuper", "mini super", "mini súper"],
        "target_income": "medium",
        "complementary_codes": ["461110", "461130", "464111"],
        "sector_2d": "46",
    },
    "Papelería": {
        "scian_codes": ["465311"],
        "keywords": ["papelería", "papeleria", "útiles escolares"],
        "target_income": "low-medium",
        "complementary_codes": ["611122", "461110", "465112"],
        "sector_2d": "46",
    },
    "Ropa y Calzado": {
        "scian_codes": ["463211", "463310"],
        "keywords": ["ropa", "calzado", "zapatos", "boutique"],
        "target_income": "medium",
        "complementary_codes": ["465111", "465112", "466111"],
        "sector_2d": "46",
    },
    "Ferretería / Tlapalería": {
        "scian_codes": ["467111"],
        "keywords": ["ferretería", "ferreteria", "tlapalería", "tlapaleria"],
        "target_income": "medium",
        "complementary_codes": ["332320", "467115", "811111"],
        "sector_2d": "46",
    },
    "Farmacia": {
        "scian_codes": ["464111", "464113"],
        "keywords": ["farmacia", "droguería"],
        "target_income": "all",
        "complementary_codes": ["621211", "621113", "462112"],
        "sector_2d": "46",
    },
    # --- SERVICES ---
    "Salón de Belleza / Peluquería": {
        "scian_codes": ["812110"],
        "keywords": ["salón de belleza", "salon de belleza", "peluquería", "peluqueria", "barbería", "barberia", "estética", "estetica"],
        "target_income": "medium",
        "complementary_codes": ["465111", "463211", "461110"],
        "sector_2d": "81",
    },
    "Consultorio Dental": {
        "scian_codes": ["621211"],
        "keywords": ["dental", "dentista", "odontología", "odontologia"],
        "target_income": "medium-high",
        "complementary_codes": ["621113", "464111", "522110"],
        "sector_2d": "62",
    },
    "Consultorio Médico": {
        "scian_codes": ["621113", "621111", "621112"],
        "keywords": ["consultorio médico", "consultorio medico", "medicina especializada"],
        "target_income": "medium-high",
        "complementary_codes": ["621211", "464111", "522110"],
        "sector_2d": "62",
    },
    "Gimnasio / Centro de Acondicionamiento": {
        "scian_codes": ["713943"],
        "keywords": ["gimnasio", "gym", "fitness", "crossfit", "acondicionamiento"],
        "target_income": "medium-high",
        "complementary_codes": ["464113", "463211", "722515"],
        "sector_2d": "71",
    },
    "Lavandería / Tintorería": {
        "scian_codes": ["812210"],
        "keywords": ["lavandería", "lavanderia", "tintorería", "tintoreria"],
        "target_income": "medium",
        "complementary_codes": ["461110", "812110", "461130"],
        "sector_2d": "81",
    },
    "Taller Mecánico": {
        "scian_codes": ["811111"],
        "keywords": ["taller mecánico", "taller mecanico", "reparación de autos"],
        "target_income": "medium",
        "complementary_codes": ["468211", "811121", "467111"],
        "sector_2d": "81",
    },
    "Veterinaria": {
        "scian_codes": ["541941"],
        "keywords": ["veterinaria", "veterinario", "mascotas", "pet shop"],
        "target_income": "medium-high",
        "complementary_codes": ["465912", "461110", "713943"],
        "sector_2d": "54",
    },
    # --- Custom ---
    "Negocio Personalizado": {
        "scian_codes": [],
        "keywords": [],
        "target_income": "medium",
        "complementary_codes": [],
        "sector_2d": "46",
    },
}


def find_competitors(
    df: pd.DataFrame,
    business_type: str,
    custom_keywords: list[str] | None = None,
    custom_scian: str | list[str] | None = None,
) -> pd.DataFrame:
    """
    Find competitor businesses using EXACT SCIAN 6-digit codes + keyword matching.
    Keywords only match nom_estab (business name), NOT nombre_act (to avoid
    false positives like a taco stand being classified as coffee).
    ``custom_scian`` may be a single code or a list of codes.
    """
    if business_type == "Negocio Personalizado" and (custom_keywords or custom_scian):
        mask = pd.Series(False, index=df.index)
        for kw in custom_keywords or []:
            kw_lower = kw.lower()
            mask |= df["nom_estab"].str.lower().str.contains(kw_lower, na=False)
        if custom_scian:
            codes = custom_scian if isinstance(custom_scian, list) else [custom_scian]
            mask |= df["codigo_act"].astype(str).isin([str(c) for c in codes])
        return df[mask]

    btype = BUSINESS_TYPES.get(business_type, BUSINESS_TYPES["Negocio Personalizado"])

    # Start with exact SCIAN 6-digit code match
    mask = df["codigo_act"].isin(btype["scian_codes"])

    # Add keyword matches on business NAME only (not activity description)
    # This avoids "Tacos Doña Lupe" with SCIAN 722515 being called a taquería
    for kw in btype["keywords"]:
        kw_lower = kw.lower()
        mask |= df["nom_estab"].str.lower().str.contains(kw_lower, na=False)

    return df[mask]


def compute_isc(
    zone_features: pd.DataFrame,
    competitors: pd.DataFrame,
    radius_km: float = 1.0,
) -> pd.Series:
    """
    ISC - Índice de Saturación Comercial (v3)

    Uses actual competitor coordinates (lat/lon) instead of zone_id aggregation.
    This correctly captures cross-municipality competition: a competitor in Zapopan
    1 block from a Guadalajara zone boundary is counted, not silently dropped.

    ISC = 0 means no competitors nearby. ISC = 1 means maximum saturation.
    """
    if len(competitors) == 0:
        return pd.Series(0.0, index=zone_features.index, name="isc")

    km_per_deg_lat = 111.0
    km_per_deg_lon = 111.0 * np.cos(np.radians(20.67))

    # Zone centroids in km
    zone_coords = zone_features[["lat_center", "lon_center"]].values.copy()
    zone_coords[:, 0] *= km_per_deg_lat
    zone_coords[:, 1] *= km_per_deg_lon

    # Competitor actual coordinates in km (drop any without coords)
    comp_coords = competitors[["latitud", "longitud"]].dropna().values.copy()
    if len(comp_coords) == 0:
        return pd.Series(0.0, index=zone_features.index, name="isc")
    comp_coords[:, 0] *= km_per_deg_lat
    comp_coords[:, 1] *= km_per_deg_lon

    # Distance from each zone centroid to each individual competitor: shape (n_zones, n_competitors)
    dist_matrix = cdist(zone_coords, comp_coords)

    # Inverse distance weighting within radius: weight = 1 - dist/radius (clamped ≥ 0)
    dist_weights = np.maximum(0, 1 - dist_matrix / radius_km)

    # Weighted sum of nearby competitors per zone
    nearby_competitors = dist_weights.sum(axis=1)

    # Log-scale to prevent high-density zones from dominating
    log_nearby = np.log1p(nearby_competitors)

    if log_nearby.max() == 0:
        return pd.Series(0.0, index=zone_features.index, name="isc")

    # Normalize to [0, 1]
    scaler = MinMaxScaler()
    isc = scaler.fit_transform(log_nearby.reshape(-1, 1)).flatten()

    return pd.Series(isc, index=zone_features.index, name="isc")


def compute_iad(
    zone_features: pd.DataFrame,
    business_type: str,
    all_businesses: pd.DataFrame,
    enigh_stats: pd.DataFrame | None = None,
) -> pd.Series:
    """
    IAD - Índice de Afinidad Demográfica (v3)

    Key changes from v2:
    - Optionally uses real ENIGH demand data per municipality for income/sector fit.
    """
    btype = BUSINESS_TYPES.get(business_type, BUSINESS_TYPES["Negocio Personalizado"])
    income_level = btype["target_income"]
    complementary_codes = btype["complementary_codes"]

    scores = pd.DataFrame(index=zone_features.index)

    # 1. Real Demand Fit (ENIGH)
    if enigh_stats is not None and not enigh_stats.empty:
        # Get sector demand per muni
        sector_demand = enigh_loader.demand_by_muni(enigh_stats, business_type)
        if not sector_demand.empty:
            # Map muni names in zone_features to codes
            from engine.data_loader import GDL_METRO_MUNIS
            name_to_code = {v: k for k, v in GDL_METRO_MUNIS.items()}
            muni_codes = zone_features["muni"].map(name_to_code)
            demand_val = muni_codes.map(sector_demand)
            # Normalize
            scores["income_fit"] = demand_val.fillna(demand_val.median()).rank(pct=True)
        else:
            enigh_stats = None # fallback to proxy if sector not found

    if enigh_stats is None:
        # Proxy income fit (based on economic activity proxy)
        econ = zone_features["economic_activity_score"].values
        if income_level == "low-medium":
            scores["income_fit"] = 1 - np.abs(econ - 0.3)
        elif income_level == "medium":
            scores["income_fit"] = 1 - np.abs(econ - 0.5)
        elif income_level == "medium-high":
            scores["income_fit"] = 1 - np.abs(econ - 0.7)
        elif income_level == "high":
            scores["income_fit"] = econ
        else:  # "all"
            scores["income_fit"] = 0.5

    # 2. Population density proxy — LOG SCALED to prevent Centro bias
    biz_count = zone_features["total_businesses"].values.astype(float)
    log_biz = np.log1p(biz_count)
    log_biz_norm = log_biz / (log_biz.max() if log_biz.max() > 0 else 1)
    scores["population_density"] = np.clip(log_biz_norm, 0, 1)

    # 3. Business diversity
    div = zone_features["business_diversity_index"].values
    div_norm = div / (div.max() if div.max() > 0 else 1)
    scores["diversity_score"] = div_norm

    # 4. Complementary business presence (exact SCIAN-6D codes)
    if complementary_codes:
        comp_biz = all_businesses[all_businesses["codigo_act"].isin(complementary_codes)]
        comp_per_zone = comp_biz.groupby("zone_id").size().rename("n_complementary")
        comp_merged = zone_features[["zone_id"]].merge(
            comp_per_zone, on="zone_id", how="left"
        )
        comp_merged["n_complementary"] = comp_merged["n_complementary"].fillna(0)
        # Log-scaled
        log_comp = np.log1p(comp_merged["n_complementary"].values)
        comp_norm = log_comp / (log_comp.max() if log_comp.max() > 0 else 1)
        scores["complementary_score"] = comp_norm
    else:
        scores["complementary_score"] = 0.5

    # Weighted composite IAD
    iad = (
        0.30 * scores["income_fit"]
        + 0.20 * scores["population_density"]
        + 0.20 * scores["diversity_score"]
        + 0.30 * scores["complementary_score"]
    )

    scaler = MinMaxScaler()
    iad_normalized = scaler.fit_transform(iad.values.reshape(-1, 1)).flatten()

    return pd.Series(iad_normalized, index=zone_features.index, name="iad")


def compute_income_index(
    zone_features: pd.DataFrame,
    enigh_stats: pd.DataFrame | None = None
) -> pd.Series:
    """
    Proxy income index for the zone (v3).
    Optionally incorporates real ENIGH income data if muni mapping exists.
    """
    # Base density-derived features
    features = [
        np.log1p(zone_features["avg_employees"].values),
        np.log1p(zone_features["n_finance"].values),
        np.log1p(zone_features["n_services"].values),
        zone_features["business_diversity_index"].values,
    ]
    weights = [0.35, 0.25, 0.20, 0.20]

    # Add real ENIGH income if available
    if enigh_stats is not None and not enigh_stats.empty:
        from engine.data_loader import GDL_METRO_MUNIS
        name_to_code = {v: k for k, v in GDL_METRO_MUNIS.items()}
        muni_codes = zone_features["muni"].map(name_to_code)
        
        # Use median current income (quarterly)
        muni_income = muni_codes.map(enigh_stats["ing_cor_median"]).fillna(enigh_stats["ing_cor_median"].median())
        features.append(np.log1p(muni_income.values))
        weights = [0.25, 0.20, 0.15, 0.15, 0.25] # Shift weight to real data

    X = np.column_stack(features)
    scaler = MinMaxScaler()
    scaled = scaler.fit_transform(X)
    income_idx = scaled @ weights

    return pd.Series(income_idx, index=zone_features.index, name="income_index")


def compute_opportunity_score(
    zone_features: pd.DataFrame,
    isc: pd.Series,
    iad: pd.Series,
    income_index: pd.Series,
    w_isc: float = 0.40,
    w_iad: float = 0.35,
    w_income: float = 0.25,
) -> pd.Series:
    """
    Composite Opportunity Score (v2).

    Key change: ISC default weight increased to 0.40 (was 0.35).
    Zones with high competition are penalized more heavily.
    Score in [0, 100].
    """
    opportunity = (
        w_isc * (1 - isc.values)
        + w_iad * iad.values
        + w_income * income_index.values
    )

    scaler = MinMaxScaler(feature_range=(0, 100))
    score = scaler.fit_transform(opportunity.reshape(-1, 1)).flatten()

    return pd.Series(score, index=zone_features.index, name="opportunity_score")


def cluster_zones(zone_features: pd.DataFrame, n_clusters: int = 5) -> pd.Series:
    """K-Means clustering of zones based on business characteristics."""
    feature_cols = [
        "total_businesses", "avg_employees", "n_unique_sectors_2d",
        "n_retail", "n_food", "n_services", "n_health",
        "n_education", "n_entertainment", "business_diversity_index",
    ]
    X = zone_features[feature_cols].fillna(0).values

    scaler = MinMaxScaler()
    X_scaled = scaler.fit_transform(X)

    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    labels = kmeans.fit_predict(X_scaled)

    return pd.Series(labels, index=zone_features.index, name="cluster")


def train_opportunity_model(
    zone_features: pd.DataFrame,
    opportunity_scores: pd.Series,
) -> GradientBoostingRegressor:
    """Train a GBR to learn the scoring function for feature importance analysis."""
    feature_cols = [
        "total_businesses", "avg_employees", "n_unique_sectors_2d",
        "n_unique_activities", "n_retail", "n_food", "n_services",
        "n_health", "n_education", "n_entertainment", "n_finance",
        "n_manufacturing", "business_diversity_index", "food_ratio",
        "economic_activity_score",
    ]

    X = zone_features[feature_cols].fillna(0).values
    y = opportunity_scores.values

    model = GradientBoostingRegressor(
        n_estimators=100, max_depth=4, learning_rate=0.1, random_state=42,
    )
    model.fit(X, y)
    model.feature_names_ = feature_cols

    return model


def get_feature_importance(model: GradientBoostingRegressor) -> pd.DataFrame:
    """Extract feature importance from the trained model."""
    return pd.DataFrame({
        "feature": model.feature_names_,
        "importance": model.feature_importances_,
    }).sort_values("importance", ascending=False)


def get_activity_categories(df: pd.DataFrame, min_count: int = 50) -> pd.DataFrame:
    """
    Extract actual business categories from the data.
    Returns DataFrame with codigo_act, nombre_act, count.
    """
    cats = df.groupby(["codigo_act", "nombre_act"]).size().reset_index(name="count")
    cats = cats[cats["count"] >= min_count].sort_values("count", ascending=False)
    return cats


def rank_zones(
    zone_features: pd.DataFrame,
    df_all: pd.DataFrame,
    business_type: str,
    custom_keywords: list[str] | None = None,
    custom_scian: str | list[str] | None = None,
    w_isc: float = 0.40,
    w_iad: float = 0.35,
    w_income: float = 0.25,
    top_n: int = 20,
    enigh_stats: pd.DataFrame | None = None,
    df_competitors: pd.DataFrame | None = None,
) -> dict:
    """
    Main ranking pipeline: compute all indices and return ranked zones.

    df_all      — businesses filtered to selected municipalities (used for IAD, income, sector stats)
    df_competitors — full business dataset across all municipalities, used exclusively for ISC.
                     Pass DF_ALL (unfiltered) so cross-boundary competition near zone edges is counted.
                     Falls back to df_all if not provided.
    """
    # Find competitors from the full metro dataset so zones at municipality borders
    # are not incorrectly scored as competition-free due to nearby out-of-boundary rivals.
    comp_source = df_competitors if df_competitors is not None else df_all
    competitors = find_competitors(comp_source, business_type, custom_keywords, custom_scian)

    # Compute indices (v3 — incorporates real ENIGH signals if provided)
    isc = compute_isc(zone_features, competitors)
    iad = compute_iad(zone_features, business_type, df_all, enigh_stats=enigh_stats)
    income_index = compute_income_index(zone_features, enigh_stats=enigh_stats)
    opportunity = compute_opportunity_score(
        zone_features, isc, iad, income_index, w_isc, w_iad, w_income
    )

    # Cluster zones
    clusters = cluster_zones(zone_features)

    # Train ML model for feature importance
    model = train_opportunity_model(zone_features, opportunity)
    feat_imp = get_feature_importance(model)

    # Build results DataFrame
    results = zone_features[[
        "zone_id", "lat_center", "lon_center", "muni",
        "colonia", "cod_postal", "total_businesses",
    ]].copy()
    results["isc"] = isc.values
    results["iad"] = iad.values
    results["income_index"] = income_index.values
    results["opportunity_score"] = opportunity.values
    results["cluster"] = clusters.values
    results["n_competitors"] = (
        competitors.groupby("zone_id").size()
        .reindex(zone_features["zone_id"])
        .fillna(0)
        .astype(int)
        .values
    )

    # Rank by opportunity score
    results = results.sort_values("opportunity_score", ascending=False)
    top_zones = results.head(top_n)

    return {
        "ranked_zones": top_zones,
        "all_zones": results,
        "competitors": competitors,
        "isc": isc,
        "iad": iad,
        "income_index": income_index,
        "opportunity_score": opportunity,
        "model": model,
        "feature_importance": feat_imp,
    }


# ---------------------------------------------------------------------------
# Reverse Analysis: Best Business for a Given Location
# ---------------------------------------------------------------------------

def list_zones(
    zone_features: pd.DataFrame,
    muni: str | None = None,
    search: str | None = None,
    limit: int = 500,
) -> pd.DataFrame:
    """Return a compact zone list for UI selectors, optionally filtered."""
    zf = zone_features.copy()
    if muni:
        zf = zf[zf["muni"] == muni]
    if search:
        mask = zf["colonia"].str.lower().str.contains(search.lower(), na=False)
        zf = zf[mask]
    cols = [
        "zone_id", "colonia", "muni", "cod_postal",
        "lat_center", "lon_center", "total_businesses",
    ]
    return (
        zf[cols]
        .sort_values(["muni", "colonia"])
        .drop_duplicates(subset=["colonia", "muni"])
        .head(limit)
    )


def rank_businesses_for_zone(
    zone_features: pd.DataFrame,
    df_all: pd.DataFrame,
    zone_id: str | None = None,
    zone_colonia: str | None = None,
    zone_muni: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    w_isc: float = 0.40,
    w_iad: float = 0.35,
    w_income: float = 0.25,
    radius_km: float = 1.5,
    enigh_stats: pd.DataFrame | None = None,
) -> dict:
    """
    Reverse analysis: given a location, rank all business types by opportunity.

    This is the inverse of rank_zones(): instead of "where should I open a
    taquería?", it answers "what should I open in Colonia Americana?"

    The scoring evaluates each business type against the zone using:
      - ISC (Saturación): fewer nearby competitors of that type → higher score
      - IAD (Afinidad): complementary businesses, demand gap, zone profile
      - Income Fit: how well the zone's economic level matches the type's target

    Parameters
    ----------
    zone_features : zone-level feature table (from build_zone_features)
    df_all        : full DENUE business DataFrame
    zone_id       : exact zone_id (cve_mun + ageb)
    zone_colonia  : colonia name to search
    zone_muni     : municipality name (to disambiguate colonia)
    lat, lon      : coordinates to find the nearest zone
    w_isc/w_iad/w_income : scoring weights (same semantics as forward mode)
    radius_km     : search radius for nearby businesses
    enigh_stats   : ENIGH muni stats for real demand signals

    Returns
    -------
    dict with keys:
      zone_info          : dict with zone details
      ranked_businesses  : pd.DataFrame of business types ranked by opportunity
      all_nearby_count   : total businesses within the radius
    """
    # ── 1. Resolve target zone ──────────────────────────────────────────
    if zone_id is not None:
        zone_mask = zone_features["zone_id"] == zone_id
    elif zone_colonia is not None:
        mask = zone_features["colonia"].str.lower() == zone_colonia.strip().lower()
        if zone_muni:
            mask &= zone_features["muni"] == zone_muni
        zone_mask = mask
    elif lat is not None and lon is not None:
        dists = np.sqrt(
            (zone_features["lat_center"] - lat) ** 2
            + (zone_features["lon_center"] - lon) ** 2
        )
        zone_mask = zone_features.index == dists.idxmin()
    else:
        raise ValueError("Provide zone_id, zone_colonia, or (lat, lon)")

    target = zone_features[zone_mask]
    if target.empty:
        raise ValueError("Zone not found")

    # Pick the AGEB with the most businesses if multiple match
    target_row = target.sort_values("total_businesses", ascending=False).iloc[0]
    z_lat = float(target_row["lat_center"])
    z_lon = float(target_row["lon_center"])
    z_zone_id = target_row["zone_id"]
    z_muni = target_row["muni"]

    # ── 2. Pre-compute nearby businesses within radius ──────────────────
    km_per_deg_lat = 111.0
    km_per_deg_lon = 111.0 * np.cos(np.radians(20.67))

    biz_valid = df_all.dropna(subset=["latitud", "longitud"])
    dx = (biz_valid["longitud"].values - z_lon) * km_per_deg_lon
    dy = (biz_valid["latitud"].values - z_lat) * km_per_deg_lat
    dists_km = np.sqrt(dx ** 2 + dy ** 2)
    nearby_mask = dists_km <= radius_km
    nearby_biz = biz_valid.iloc[np.where(nearby_mask)[0]]

    # ── 3. Zone characteristics (shared across all business types) ──────
    econ_score = float(target_row.get("economic_activity_score", 0.5))
    div = float(target_row.get("business_diversity_index", 0))
    div_max = zone_features["business_diversity_index"].max()
    div_norm = div / div_max if div_max > 0 else 0.5
    log_biz = np.log1p(float(target_row["total_businesses"]))
    log_biz_max = np.log1p(zone_features["total_businesses"].max())
    pop_density_proxy = log_biz / log_biz_max if log_biz_max > 0 else 0.5

    # ── 4. Score each business type ─────────────────────────────────────
    rows = []
    for btype_name, btype_config in BUSINESS_TYPES.items():
        if btype_name == "Negocio Personalizado":
            continue

        # 4a. Count nearby competitors of this type
        comp_mask = pd.Series(False, index=nearby_biz.index)
        for code in btype_config["scian_codes"]:
            comp_mask |= nearby_biz["codigo_act"] == code
        for kw in btype_config["keywords"]:
            comp_mask |= nearby_biz["nom_estab"].str.lower().str.contains(
                kw.lower(), na=False
            )
        nearby_competitors = int(comp_mask.sum())

        # 4b. Count nearby complementary businesses
        comp_codes = btype_config["complementary_codes"]
        if comp_codes:
            nearby_complementary = int(
                nearby_biz["codigo_act"].isin(comp_codes).sum()
            )
        else:
            nearby_complementary = 0

        # 4c. Income fit
        income_level = btype_config["target_income"]
        if income_level == "low-medium":
            income_fit = 1.0 - abs(econ_score - 0.3)
        elif income_level == "medium":
            income_fit = 1.0 - abs(econ_score - 0.5)
        elif income_level == "medium-high":
            income_fit = 1.0 - abs(econ_score - 0.7)
        elif income_level == "high":
            income_fit = econ_score
        else:  # "all"
            income_fit = 0.7

        rows.append({
            "business_type": btype_name,
            "sector_2d": btype_config["sector_2d"],
            "target_income": income_level,
            "nearby_competitors": nearby_competitors,
            "nearby_complementary": nearby_complementary,
            "income_fit": float(np.clip(income_fit, 0, 1)),
        })

    result_df = pd.DataFrame(rows)

    # ── 5. Normalize and compute composite scores ───────────────────────
    # ISC: log-scale nearby competitors, normalize across business types
    log_comp = np.log1p(result_df["nearby_competitors"].values.astype(float))
    max_log = log_comp.max()
    isc_vals = log_comp / max_log if max_log > 0 else np.zeros_like(log_comp)
    result_df["isc"] = isc_vals

    # Complementary: log-scale, normalize
    log_compl = np.log1p(result_df["nearby_complementary"].values.astype(float))
    max_compl = log_compl.max()
    compl_norm = log_compl / max_compl if max_compl > 0 else np.full_like(log_compl, 0.5)
    result_df["complementary_score"] = compl_norm

    # Demand gap: high complementary + low competition = unmet demand
    result_df["demand_gap"] = compl_norm * (1 - isc_vals)

    # IAD composite per business type
    result_df["iad"] = (
        0.30 * result_df["income_fit"].values
        + 0.30 * compl_norm
        + 0.20 * result_df["demand_gap"].values
        + 0.10 * pop_density_proxy
        + 0.10 * div_norm
    )

    # ── 5b. ENIGH real demand integration ───────────────────────────────
    if enigh_stats is not None and not enigh_stats.empty:
        from engine.data_loader import GDL_METRO_MUNIS
        name_to_code = {v: k for k, v in GDL_METRO_MUNIS.items()}
        muni_code = name_to_code.get(z_muni)
        if muni_code:
            # Pre-compute demand for each unique sector_2d
            sector_demands = {}
            unique_sectors = result_df["sector_2d"].unique()
            for s2d in unique_sectors:
                demand_series = enigh_loader.demand_by_muni(enigh_stats, s2d)
                if not demand_series.empty and muni_code in demand_series.index:
                    sector_demands[s2d] = float(demand_series[muni_code])

            if sector_demands:
                # Normalize demands across sectors
                d_values = np.array(list(sector_demands.values()))
                d_min, d_max = d_values.min(), d_values.max()
                d_range = d_max - d_min if d_max > d_min else 1.0

                for i, row in result_df.iterrows():
                    s2d = row["sector_2d"]
                    if s2d in sector_demands:
                        d_norm = (sector_demands[s2d] - d_min) / d_range
                        # Blend ENIGH demand into IAD (30% weight)
                        result_df.at[i, "iad"] = (
                            0.70 * result_df.at[i, "iad"] + 0.30 * d_norm
                        )
                        result_df.at[i, "enigh_demand"] = sector_demands[s2d]

    if "enigh_demand" not in result_df.columns:
        result_df["enigh_demand"] = np.nan

    # ── 6. Final opportunity score ──────────────────────────────────────
    opportunity = (
        w_isc * (1 - result_df["isc"].values)
        + w_iad * result_df["iad"].values
        + w_income * result_df["income_fit"].values
    )

    scaler = MinMaxScaler(feature_range=(0, 100))
    result_df["opportunity_score"] = scaler.fit_transform(
        opportunity.reshape(-1, 1)
    ).flatten()

    result_df = result_df.sort_values(
        "opportunity_score", ascending=False
    ).reset_index(drop=True)

    # ── 7. Zone context ─────────────────────────────────────────────────
    zone_biz = df_all[df_all["zone_id"] == z_zone_id]
    existing_activities = zone_biz["nombre_act"].value_counts().head(15).to_dict()
    existing_sectors = zone_biz.get("sector_name", pd.Series(dtype=str))
    existing_sector_dist = existing_sectors.value_counts().to_dict()

    # Nearby business summary
    nearby_sector_dist = {}
    if "sector_name" in nearby_biz.columns:
        nearby_sector_dist = nearby_biz["sector_name"].value_counts().to_dict()

    return {
        "zone_info": {
            "zone_id": z_zone_id,
            "colonia": target_row["colonia"],
            "muni": z_muni,
            "cod_postal": target_row["cod_postal"],
            "lat": z_lat,
            "lon": z_lon,
            "total_businesses": int(target_row["total_businesses"]),
            "avg_employees": float(target_row["avg_employees"]),
            "economic_activity_score": econ_score,
            "business_diversity_index": div,
            "existing_activities": existing_activities,
            "existing_sectors": existing_sector_dist,
        },
        "ranked_businesses": result_df,
        "all_nearby_count": len(nearby_biz),
        "nearby_sector_distribution": nearby_sector_dist,
    }
