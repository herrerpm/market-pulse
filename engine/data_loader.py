"""
MarketPulse - Data Loading & Preprocessing Pipeline
Loads DENUE data for the Guadalajara Metropolitan Area and prepares zone-level features.
"""

from __future__ import annotations

import pandas as pd
import numpy as np
from pathlib import Path


def ensure_denue_csv(root: Path) -> Path:
    """Return path to denue_inegi_14_.csv, assembling it from data/ parts if absent."""
    csv_path = root / "denue_inegi_14_.csv"
    if csv_path.exists():
        return csv_path

    parts_dir = root / "data"
    parts = sorted(parts_dir.glob("denue_part_*.csv"))
    if not parts:
        raise FileNotFoundError(
            f"denue_inegi_14_.csv not found and no parts in {parts_dir}"
        )

    print(f"Assembling denue_inegi_14_.csv from {len(parts)} parts...")
    frames = []
    for i, part in enumerate(parts):
        df = pd.read_csv(part, dtype=str, encoding="latin-1", low_memory=False)
        frames.append(df)
        print(f"  [{i+1}/{len(parts)}] {part.name} — {len(df):,} rows")

    combined = pd.concat(frames, ignore_index=True)
    combined.to_csv(csv_path, index=False, encoding="latin-1")
    print(f"Assembled {len(combined):,} rows → {csv_path}")
    return csv_path

# Guadalajara Metropolitan Area municipality codes (cve_mun)
GDL_METRO_MUNIS = {
    "039": "Guadalajara",
    "120": "Zapopan",
    "098": "Tlaquepaque",
    "101": "Tonalá",
    "097": "Tlajomulco de Zúñiga",
    "070": "El Salto",
    "044": "Ixtlahuacán de los Membrillos",
    "051": "Juanacatlán",
}

# SCIAN 2-digit sector mapping
SCIAN_SECTORS = {
    "11": "Agricultura/Ganadería",
    "21": "Minería",
    "22": "Energía/Agua",
    "23": "Construcción",
    "31": "Manufactura",
    "32": "Manufactura",
    "33": "Manufactura",
    "43": "Comercio al por mayor",
    "46": "Comercio al por menor",
    "48": "Transporte",
    "49": "Transporte/Almacenamiento",
    "51": "Información/Medios",
    "52": "Servicios financieros",
    "53": "Servicios inmobiliarios",
    "54": "Servicios profesionales",
    "55": "Corporativos",
    "56": "Servicios de apoyo",
    "61": "Educación",
    "62": "Salud",
    "71": "Entretenimiento",
    "72": "Alojamiento/Alimentos",
    "81": "Otros servicios",
    "93": "Gobierno",
}

# Employee range mapping to numeric midpoint
PER_OCU_MAP = {
    "0 a 5 personas": 3,
    "6 a 10 personas": 8,
    "11 a 30 personas": 20,
    "31 a 50 personas": 40,
    "51 a 100 personas": 75,
    "101 a 250 personas": 175,
    "251 y más personas": 350,
}


def load_denue(csv_path, metro_only: bool = True) -> pd.DataFrame:
    """Load the DENUE CSV and filter to Guadalajara metro area."""
    dtypes = {
        "id": str,
        "codigo_act": str,
        "per_ocu": str,
        "cod_postal": str,
        "cve_ent": str,
        "cve_mun": str,
        "cve_loc": str,
        "ageb": str,
        "manzana": str,
    }

    df = pd.read_csv(
        csv_path,
        dtype=dtypes,
        usecols=[
            "id", "nom_estab", "codigo_act", "nombre_act", "per_ocu",
            "nomb_asent", "cod_postal", "cve_mun", "municipio",
            "ageb", "manzana", "latitud", "longitud", "fecha_alta",
            "tipoUniEco",
        ],
        low_memory=False,
        encoding="latin-1",
    )

    # Convert coordinates
    df["latitud"] = pd.to_numeric(df["latitud"], errors="coerce")
    df["longitud"] = pd.to_numeric(df["longitud"], errors="coerce")

    # Filter to metro area
    if metro_only:
        df = df[df["cve_mun"].isin(GDL_METRO_MUNIS.keys())].copy()

    # Drop rows without coordinates
    df = df.dropna(subset=["latitud", "longitud"])

    # Add derived columns
    df["sector_2d"] = df["codigo_act"].str[:2]
    df["sector_4d"] = df["codigo_act"].str[:4]
    df["sector_name"] = df["sector_2d"].map(SCIAN_SECTORS).fillna("Otro")
    df["emp_midpoint"] = df["per_ocu"].map(PER_OCU_MAP).fillna(3)
    df["muni_name"] = df["cve_mun"].map(GDL_METRO_MUNIS).fillna(df["municipio"])

    # Zone ID = municipality + AGEB (unique geographic zone)
    df["zone_id"] = df["cve_mun"] + "_" + df["ageb"].fillna("0000")

    return df


def build_zone_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Build feature matrix at the zone (AGEB) level.
    Each row = one zone with aggregated business & demographic proxy features.
    """
    zones = df.groupby("zone_id").agg(
        # Location
        lat_center=("latitud", "mean"),
        lon_center=("longitud", "mean"),
        muni=("muni_name", "first"),
        colonia=("nomb_asent", lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else ""),
        cod_postal=("cod_postal", lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else ""),

        # Business density
        total_businesses=("id", "count"),
        total_employees_est=("emp_midpoint", "sum"),
        avg_employees=("emp_midpoint", "mean"),

        # Sector diversity
        n_unique_sectors_2d=("sector_2d", "nunique"),
        n_unique_sectors_4d=("sector_4d", "nunique"),
        n_unique_activities=("codigo_act", "nunique"),

        # Business type counts (for sector distribution)
        n_retail=("sector_2d", lambda x: (x == "46").sum()),
        n_food=("sector_2d", lambda x: (x == "72").sum()),
        n_services=("sector_2d", lambda x: x.isin(["54", "56", "81"]).sum()),
        n_health=("sector_2d", lambda x: (x == "62").sum()),
        n_education=("sector_2d", lambda x: (x == "61").sum()),
        n_entertainment=("sector_2d", lambda x: (x == "71").sum()),
        n_finance=("sector_2d", lambda x: (x == "52").sum()),
        n_manufacturing=("sector_2d", lambda x: x.isin(["31", "32", "33"]).sum()),
    ).reset_index()

    # Business diversity index (Shannon entropy of sector distribution)
    sector_cols = [
        "n_retail", "n_food", "n_services", "n_health",
        "n_education", "n_entertainment", "n_finance", "n_manufacturing",
    ]
    sector_counts = zones[sector_cols].values.astype(float)
    totals = sector_counts.sum(axis=1, keepdims=True)
    totals = np.where(totals == 0, 1, totals)
    probs = sector_counts / totals
    probs = np.where(probs == 0, 1e-10, probs)
    zones["business_diversity_index"] = -np.sum(probs * np.log(probs), axis=1)

    # Food ratio (useful for restaurant-type businesses)
    zones["food_ratio"] = zones["n_food"] / zones["total_businesses"].clip(lower=1)

    # Economic activity proxy (higher employees = more economic activity)
    zones["economic_activity_score"] = (
        zones["total_employees_est"] / zones["total_employees_est"].quantile(0.95)
    ).clip(upper=1.0)

    return zones


def get_sector_businesses(df: pd.DataFrame, scian_prefix: str) -> pd.DataFrame:
    """Get all businesses matching a SCIAN code prefix."""
    return df[df["codigo_act"].str.startswith(scian_prefix)]


def get_activity_keywords(df: pd.DataFrame, keyword: str) -> pd.DataFrame:
    """Search businesses by keyword in activity name or establishment name."""
    keyword_lower = keyword.lower()
    mask = (
        df["nombre_act"].str.lower().str.contains(keyword_lower, na=False)
        | df["nom_estab"].str.lower().str.contains(keyword_lower, na=False)
    )
    return df[mask]
