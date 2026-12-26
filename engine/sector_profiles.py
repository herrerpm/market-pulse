"""
MarketPulse — Sector-Specific Analysis Profiles
================================================

The baseline scoring model (engine.scoring_model) uses a single formula
regardless of business type:

    score = w1·(1-ISC) + w2·IAD + w3·Income

This is a reasonable default, but the *right* features and weights differ
sharply by sector. A restaurant cares about foot traffic and complementary
nightlife; a hardware store cares about nearby construction and low-income
residential density; a medical clinic cares about insured population and
parking availability.

This module defines **sector profiles** — declarative configs that override
the baseline with features, weights and complementary SCIAN codes tuned for
a specific economic activity. It also exposes convenience helpers to augment
zone-level feature tables with sector-specific signals.

Each profile specifies:

    key                 : stable identifier
    label               : human-readable label (Spanish)
    description         : one-liner
    scian_targets       : SCIAN 6-digit codes that define the "competitor" set
    complementary       : SCIAN codes whose DENSITY is GOOD for this sector
    anti_complementary  : SCIAN codes whose density is BAD (noisy/repulsive)
    weights             : {w_isc, w_iad, w_income, w_sector}
    sector_features     : list of named signals used by compute_sector_score()

Add new sectors by extending PROFILES below.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Declarative profile registry
# ---------------------------------------------------------------------------


@dataclass
class SectorProfile:
    key: str
    label: str
    description: str
    scian_targets: list[str]
    complementary: list[str]
    anti_complementary: list[str] = field(default_factory=list)
    weights: dict[str, float] = field(default_factory=lambda: {
        "w_isc": 0.30, "w_iad": 0.25, "w_income": 0.20, "w_sector": 0.25,
    })
    sector_features: list[str] = field(default_factory=list)
    target_income_tier: str = "any"   # low | medium | medium-high | high | any
    walkability_bonus: bool = False
    parking_bonus: bool = False


PROFILES: dict[str, SectorProfile] = {

    # -----------------------------------------------------------------------
    # FOOD & BEVERAGE
    # -----------------------------------------------------------------------
    "restaurant_casual": SectorProfile(
        key="restaurant_casual",
        label="Restaurante Casual / Fonda",
        description="Comida corrida, antojitos, taquerías — alto volumen, ticket bajo-medio.",
        scian_targets=["722511", "722513", "722514"],
        complementary=["461110", "461130", "722515", "611122", "541211"],
        anti_complementary=[],
        weights={"w_isc": 0.35, "w_iad": 0.25, "w_income": 0.10, "w_sector": 0.30},
        sector_features=["office_density", "school_density", "foot_traffic_proxy"],
        target_income_tier="low-medium",
        walkability_bonus=True,
    ),
    "restaurant_premium": SectorProfile(
        key="restaurant_premium",
        label="Restaurante Premium",
        description="Restaurantes con servicio completo, ticket promedio alto.",
        scian_targets=["722511"],
        complementary=["722412", "713112", "561510", "541211", "531212"],
        anti_complementary=["722514"],   # too many cheap taquerías dilute demand
        weights={"w_isc": 0.25, "w_iad": 0.30, "w_income": 0.30, "w_sector": 0.15},
        sector_features=["high_income_density", "hotel_proximity", "parking_availability"],
        target_income_tier="high",
        parking_bonus=True,
    ),
    "cafe_specialty": SectorProfile(
        key="cafe_specialty",
        label="Cafetería de Especialidad",
        description="Cafés de terceraola, brunch, coworking-friendly.",
        scian_targets=["722515"],
        complementary=["611122", "541211", "511210", "812110"],
        anti_complementary=["722514"],
        weights={"w_isc": 0.30, "w_iad": 0.30, "w_income": 0.25, "w_sector": 0.15},
        sector_features=["young_professional_density", "walkability_proxy"],
        target_income_tier="medium-high",
        walkability_bonus=True,
    ),
    "bar_cantina": SectorProfile(
        key="bar_cantina",
        label="Bar / Cantina / Antro",
        description="Bebidas alcohólicas, alto nocturnidad.",
        scian_targets=["722412"],
        complementary=["722511", "713112", "721111"],
        anti_complementary=["611111", "622311"],    # schools/hospitals reduce licensing viability
        weights={"w_isc": 0.30, "w_iad": 0.25, "w_income": 0.20, "w_sector": 0.25},
        sector_features=["entertainment_cluster_score", "young_adult_density"],
        target_income_tier="medium-high",
    ),

    # -----------------------------------------------------------------------
    # RETAIL
    # -----------------------------------------------------------------------
    "abarrotes": SectorProfile(
        key="abarrotes",
        label="Abarrotes / Miscelánea",
        description="Tienda de conveniencia de barrio, ticket bajo, alta frecuencia.",
        scian_targets=["461110"],
        complementary=["461130", "722514", "812110"],
        anti_complementary=["462112"],   # OXXO/minisúper cannibaliza
        weights={"w_isc": 0.40, "w_iad": 0.30, "w_income": 0.05, "w_sector": 0.25},
        sector_features=["residential_density", "population_density"],
        target_income_tier="low-medium",
        walkability_bonus=True,
    ),
    "farmacia": SectorProfile(
        key="farmacia",
        label="Farmacia",
        description="Farmacia independiente o con consultorio adyacente.",
        scian_targets=["464111", "464112"],
        complementary=["621111", "621211", "622311"],
        anti_complementary=[],
        weights={"w_isc": 0.30, "w_iad": 0.30, "w_income": 0.20, "w_sector": 0.20},
        sector_features=["elder_population_proxy", "medical_cluster_score"],
        target_income_tier="any",
    ),
    "ropa_boutique": SectorProfile(
        key="ropa_boutique",
        label="Boutique de Ropa",
        description="Tienda de moda independiente, ticket medio-alto.",
        scian_targets=["463211", "463212", "463213"],
        complementary=["722515", "722511", "812110", "812210"],
        anti_complementary=["461110"],
        weights={"w_isc": 0.25, "w_iad": 0.30, "w_income": 0.30, "w_sector": 0.15},
        sector_features=["retail_cluster_score", "high_income_density"],
        target_income_tier="medium-high",
    ),

    # -----------------------------------------------------------------------
    # HEALTH & WELLNESS
    # -----------------------------------------------------------------------
    "consultorio_medico": SectorProfile(
        key="consultorio_medico",
        label="Consultorio Médico",
        description="Consultorios privados de medicina general y especialidades.",
        scian_targets=["621111", "621112"],
        complementary=["464111", "464112", "621511", "621610"],
        anti_complementary=[],
        weights={"w_isc": 0.25, "w_iad": 0.35, "w_income": 0.25, "w_sector": 0.15},
        sector_features=["insured_population_proxy", "parking_availability"],
        target_income_tier="medium-high",
        parking_bonus=True,
    ),
    "gimnasio": SectorProfile(
        key="gimnasio",
        label="Gimnasio / Centro Fitness",
        description="Gimnasios, estudios de yoga, crossfit.",
        scian_targets=["713943"],
        complementary=["722515", "446110", "713944"],
        anti_complementary=[],
        weights={"w_isc": 0.30, "w_iad": 0.30, "w_income": 0.25, "w_sector": 0.15},
        sector_features=["young_adult_density", "high_income_density", "parking_availability"],
        target_income_tier="medium-high",
    ),

    # -----------------------------------------------------------------------
    # SERVICES
    # -----------------------------------------------------------------------
    "estetica": SectorProfile(
        key="estetica",
        label="Estética / Salón de Belleza",
        description="Salones de belleza, barberías, spa express.",
        scian_targets=["812110"],
        complementary=["812210", "446110", "453220"],
        anti_complementary=[],
        weights={"w_isc": 0.40, "w_iad": 0.25, "w_income": 0.15, "w_sector": 0.20},
        sector_features=["residential_density", "female_working_age_proxy"],
        target_income_tier="any",
        walkability_bonus=True,
    ),
    "lavanderia": SectorProfile(
        key="lavanderia",
        label="Lavandería",
        description="Lavandería autoservicio o con planchado.",
        scian_targets=["812210"],
        complementary=["531110", "531212"],
        anti_complementary=[],
        weights={"w_isc": 0.35, "w_iad": 0.35, "w_income": 0.10, "w_sector": 0.20},
        sector_features=["rental_density_proxy", "young_professional_density"],
        target_income_tier="medium",
    ),

    # -----------------------------------------------------------------------
    # REAL ESTATE — placeholder; requires external dataset
    # -----------------------------------------------------------------------
    "vivienda_renta": SectorProfile(
        key="vivienda_renta",
        label="Inversión en Vivienda (renta)",
        description="Departamentos o casas para renta — evalúa demanda rentista.",
        scian_targets=[],                             # no SCIAN equivalent
        complementary=["611122", "541211", "722515"], # universities, pro services, specialty cafés attract renters
        anti_complementary=[],
        weights={"w_isc": 0.10, "w_iad": 0.30, "w_income": 0.30, "w_sector": 0.30},
        sector_features=["rental_density_proxy", "education_cluster_score", "transit_accessibility"],
        target_income_tier="medium",
    ),
}


def list_profiles() -> list[dict]:
    """Return lightweight list of profiles for UI consumption."""
    return [{
        "key": p.key,
        "label": p.label,
        "description": p.description,
        "target_income_tier": p.target_income_tier,
        "num_scian_targets": len(p.scian_targets),
    } for p in PROFILES.values()]


def get(key: str) -> SectorProfile:
    if key not in PROFILES:
        raise KeyError(f"Unknown sector profile: {key}. Available: {list(PROFILES)}")
    return PROFILES[key]


# ---------------------------------------------------------------------------
# Sector-specific feature engineering
# ---------------------------------------------------------------------------

# SCIAN buckets used to derive higher-level signals.
# Each entry is a list of 6-digit codes (can be prefixes with '*').

FEATURE_SCIAN_BUCKETS = {
    # Where white-collar workers spend their day
    "office_density":           ["541*", "551*", "561*", "522*"],
    # Schools (proxy for captive student clientele)
    "school_density":           ["611111", "611112", "611121", "611122"],
    # Medical cluster — hospitals, clinics, labs
    "medical_cluster_score":    ["621*", "622*"],
    # Entertainment: cinemas, theatres, live venues
    "entertainment_cluster_score": ["512130", "711*", "713*"],
    # Retail anchors: department stores, shopping malls
    "retail_cluster_score":     ["462*", "463*", "464*", "465*", "466*"],
    # Hotels
    "hotel_proximity":          ["721111", "721112", "721190"],
    # Residential proxy: abarrotes + tortillerías + papelerías density
    "residential_density":      ["461110", "311811", "465311"],
    # Professional / young-pro proxy: coworking, specialty cafés, gyms, boutique
    "young_professional_density": ["722515", "713943", "531212", "541*"],
}


def _expand(codes: Iterable[str], all_scian: pd.Series) -> list[str]:
    """Expand prefixes with '*' into matching 6-digit codes present in the data."""
    out = []
    s = all_scian.astype(str)
    for c in codes:
        if c.endswith("*"):
            pref = c[:-1]
            out.extend(s[s.str.startswith(pref)].unique().tolist())
        else:
            out.append(c)
    return list(dict.fromkeys(out))  # dedupe, preserve order


def augment_zone_features(
    zone_features: pd.DataFrame,
    denue: pd.DataFrame,
    zone_key: str = "cve_ageb",
) -> pd.DataFrame:
    """
    Add sector signal columns to the zone-level feature table.

    Each column counts (log-scaled) the number of businesses from a given
    SCIAN bucket located in that zone. These are consumed by
    `compute_sector_score()` to produce the w_sector component.
    """
    zf = zone_features.copy()
    denue = denue.copy()
    denue["codigo_act"] = denue["codigo_act"].astype(str)

    for feat_name, codes in FEATURE_SCIAN_BUCKETS.items():
        expanded = set(_expand(codes, denue["codigo_act"]))
        mask = denue["codigo_act"].isin(expanded)
        counts = denue[mask].groupby(zone_key).size().rename(feat_name)
        zf = zf.merge(counts, left_on=zone_key, right_index=True, how="left")
        zf[feat_name] = zf[feat_name].fillna(0)
        zf[feat_name + "_log"] = np.log1p(zf[feat_name])

    return zf


def compute_sector_score(
    zone_features: pd.DataFrame,
    profile: SectorProfile,
) -> pd.Series:
    """
    Build the w_sector component: a z-score average across the sector's
    named features, in [0,1] via a MinMax-ish squash.

    Assumes `augment_zone_features` has already run.
    """
    feats = [f + "_log" for f in profile.sector_features if f + "_log" in zone_features.columns]
    if not feats:
        return pd.Series(np.full(len(zone_features), 0.5), index=zone_features.index)

    mat = zone_features[feats].to_numpy(dtype=np.float32)
    # Per-column min-max
    lo = mat.min(axis=0, keepdims=True)
    hi = mat.max(axis=0, keepdims=True)
    rng = np.where(hi - lo < 1e-9, 1.0, hi - lo)
    norm = (mat - lo) / rng
    score = norm.mean(axis=1)
    return pd.Series(score, index=zone_features.index, name="sector_score")


def compute_composite(
    zone_features: pd.DataFrame,
    profile: SectorProfile,
    isc: pd.Series,
    iad: pd.Series,
    income: pd.Series,
) -> pd.Series:
    """
    Composite score with sector term:

        score = w_isc·(1-ISC) + w_iad·IAD + w_income·Income + w_sector·SectorScore

    All inputs are assumed to be on [0,1].
    """
    sector = compute_sector_score(zone_features, profile)
    w = profile.weights
    total = w["w_isc"] + w["w_iad"] + w["w_income"] + w["w_sector"]
    w = {k: v / total for k, v in w.items()}
    return (
        w["w_isc"]     * (1 - isc.clip(0, 1))
        + w["w_iad"]   * iad.clip(0, 1)
        + w["w_income"]* income.clip(0, 1)
        + w["w_sector"]* sector.clip(0, 1)
    )


# ---------------------------------------------------------------------------
# Sector-aware recommendations (human-readable)
# ---------------------------------------------------------------------------


def explain_zone_for_sector(
    zone_row: pd.Series,
    profile: SectorProfile,
    top_n: int = 3,
) -> list[str]:
    """
    Produce short bullet explanations of why a zone scored as it did,
    tailored to the sector profile.
    """
    notes: list[str] = []
    if "office_density" in profile.sector_features and zone_row.get("office_density", 0) > 20:
        notes.append(f"Alta densidad de oficinas ({int(zone_row['office_density'])}): captive lunch crowd.")
    if "school_density" in profile.sector_features and zone_row.get("school_density", 0) >= 3:
        notes.append(f"{int(zone_row['school_density'])} escuelas cercanas: tráfico familiar.")
    if "medical_cluster_score" in profile.sector_features and zone_row.get("medical_cluster_score", 0) > 10:
        notes.append("Cluster médico consolidado — demanda recurrente.")
    if "hotel_proximity" in profile.sector_features and zone_row.get("hotel_proximity", 0) >= 1:
        notes.append("Hoteles en la zona — demanda turística/corporativa.")
    if "high_income_density" in profile.sector_features and zone_row.get("income_index", 0) > 0.75:
        notes.append("Índice de ingreso alto — ticket promedio elevado factible.")
    if zone_row.get("isc", 0) < 0.2:
        notes.append("Baja saturación competitiva para esta actividad.")
    elif zone_row.get("isc", 0) > 0.7:
        notes.append("Zona saturada — diferenciación obligatoria.")
    return notes[:top_n] if notes else ["Zona con señales balanceadas; validar con visita de campo."]
