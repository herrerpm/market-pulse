"""
MarketPulse — ENIGH (INEGI) household income & spending loader
==============================================================

Loads the ENIGH 2022 ``concentradohogar.csv`` — one row per surveyed
household, with the expansion factor ``factor`` needed to inflate the
sample to the full population.

From this we compute, **per municipality**:
  * weighted mean + weighted median of current income (``ing_cor``)
  * weighted mean + weighted median of spending in every relevant bucket
    (food at home, food away, clothing, health, housing, education,
     entertainment, personal care, transport, communications, etc.)

Those per-muni numbers replace the crude DENUE-derived proxies used
previously for ``income_index`` / IAD and let the scoring model size
real demand for a given business sector in each municipality of
Jalisco's ZMG.

ubica_geo encoding
------------------
ENIGH stores geography in ``ubica_geo`` as a zero-padded string:
  * characters 0-1 → entidad federativa (state code)       — "14" = Jalisco
  * characters 2-4 → municipio code (3 digits, INEGI)

Only the first 5 chars are used; anything longer is a locality suffix.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Spending buckets that map to the sectors we model
# ---------------------------------------------------------------------------

SPENDING_BUCKETS: dict[str, str] = {
    # food
    "alimentos":   "Alimentos (total)",
    "ali_dentro":  "Alimentos en el hogar (despensa)",
    "ali_fuera":   "Alimentos fuera del hogar (restaurantes)",
    "bebidas":     "Bebidas",
    "tabaco":      "Tabaco",
    # clothing
    "vesti_calz":  "Vestido y calzado",
    "vestido":     "Vestido",
    "calzado":     "Calzado",
    # housing / utilities
    "vivienda":    "Vivienda",
    "alquiler":    "Alquiler",
    "energia":     "Energía eléctrica / gas",
    "agua":        "Agua",
    "limpieza":    "Limpieza del hogar",
    "enseres":     "Enseres domésticos",
    # health
    "salud":       "Salud (total)",
    "atenc_ambu":  "Atención ambulatoria",
    "hospital":    "Hospital",
    "medicinas":   "Medicinas",
    # transport & comms
    "transporte":  "Transporte",
    "publico":     "Transporte público",
    "combus":      "Combustibles",
    "comunica":    "Comunicaciones",
    # education / leisure
    "educa_espa":  "Educación + esparcimiento",
    "educacion":   "Educación",
    "esparci":     "Esparcimiento / recreación",
    "paq_turist":  "Paquetes turísticos",
    # personal
    "personales":  "Cuidados personales (total)",
    "cuida_pers":  "Cuidados personales (salones, etc.)",
    "acces_pers":  "Accesorios personales",
}

INCOME_COLS = [
    "ing_cor",    # current income (headline)
    "ingtrab",    # labour income
    "sueldos",    # wages
    "negocio",    # self-employment
    "remesas",    # remittances
    "jubilacion", # pensions
]

DEMOGRAPHIC_COLS = [
    "tot_integ", "hombres", "mujeres", "mayores", "menores",
    "p12_64", "p65mas", "ocupados", "edad_jefe", "educa_jefe",
]

NUMERIC_COLS = (
    list(SPENDING_BUCKETS.keys())
    + INCOME_COLS
    + DEMOGRAPHIC_COLS
    + ["gasto_mon", "factor"]
)


# ---------------------------------------------------------------------------
# Sector → ENIGH bucket mapping
# ---------------------------------------------------------------------------

SECTOR_TO_BUCKETS: dict[str, list[str]] = {
    # SCIAN 72 — food service
    "72": ["ali_fuera", "bebidas"],
    "gastronomia": ["ali_fuera", "bebidas"],
    "restaurante": ["ali_fuera"],
    # SCIAN 46 — retail
    "46": ["ali_dentro", "vesti_calz"],
    "comercio": ["vesti_calz", "ali_dentro"],
    "abarrotes": ["ali_dentro"],
    "ropa": ["vesti_calz"],
    # SCIAN 62 — health
    "62": ["salud", "atenc_ambu", "medicinas"],
    "salud": ["salud", "atenc_ambu", "medicinas"],
    # SCIAN 71 — entertainment
    "71": ["esparci", "paq_turist"],
    "entretenimiento": ["esparci"],
    "gimnasio": ["esparci", "personales"],
    # SCIAN 81 — other services (salons, laundry, repair)
    "81": ["cuida_pers", "personales"],
    "servicios": ["cuida_pers", "personales"],
    "salon": ["cuida_pers"],
    # SCIAN 61 — education
    "61": ["educacion", "educa_espa"],
    "educacion": ["educacion", "educa_espa"],
    # SCIAN 54 — professional services: no direct bucket, use income
    "54": [],
    "profesional": [],
}


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def load_concentrado(
    csv_path: str | Path,
    state_filter: str | None = "14",
) -> pd.DataFrame:
    """Load ENIGH ``concentradohogar.csv`` filtered to one state.

    Only columns actually used are read, to keep memory reasonable
    (43 MB file with 126 columns, but we only need ~40).
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"ENIGH concentrado not found: {path}")

    header = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
    available = set(header.columns)
    wanted = ["ubica_geo"] + [c for c in NUMERIC_COLS if c in available]

    df = pd.read_csv(
        path,
        usecols=wanted,
        dtype={"ubica_geo": str},
        encoding="utf-8-sig",
        low_memory=False,
    )

    df["ubica_geo"] = df["ubica_geo"].astype(str).str.zfill(5)
    df["state_code"] = df["ubica_geo"].str[:2]
    df["muni_code"] = df["ubica_geo"].str[2:5]

    if state_filter:
        df = df[df["state_code"] == state_filter].copy()

    for c in NUMERIC_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)

    return df.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Weighted aggregation per municipality
# ---------------------------------------------------------------------------


def _weighted_mean(values: np.ndarray, weights: np.ndarray) -> float:
    w = weights.sum()
    if w <= 0:
        return 0.0
    return float(np.sum(values * weights) / w)


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    if len(values) == 0:
        return 0.0
    order = np.argsort(values)
    v = values[order]
    w = weights[order]
    total = w.sum()
    if total <= 0:
        return 0.0
    cumw = np.cumsum(w)
    idx = int(np.searchsorted(cumw, total / 2.0))
    idx = min(idx, len(v) - 1)
    return float(v[idx])


def muni_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate per-household ENIGH data into per-muni weighted stats.

    Returns a DataFrame indexed by ``muni_code`` with ``<col>_mean`` and
    ``<col>_median`` for every income + spending + demographic column.
    """
    if df.empty:
        return pd.DataFrame()

    cols = [c for c in NUMERIC_COLS if c in df.columns and c != "factor"]
    rows: list[dict] = []

    for muni, sub in df.groupby("muni_code"):
        w = sub["factor"].values.astype(float)
        wsum = float(w.sum())
        if wsum <= 0:
            continue
        row: dict = {
            "muni_code": muni,
            "n_households_sample": int(len(sub)),
            "n_households_weighted": int(round(wsum)),
        }
        for c in cols:
            vals = sub[c].values.astype(float)
            row[f"{c}_mean"] = _weighted_mean(vals, w)
            row[f"{c}_median"] = _weighted_median(vals, w)
        rows.append(row)

    return pd.DataFrame(rows).set_index("muni_code").sort_index()


# ---------------------------------------------------------------------------
# Sector-specific demand
# ---------------------------------------------------------------------------


def _normalize_sector_key(sector: str) -> str:
    s = (sector or "").strip().lower()
    # Strip accents (ascii approximation)
    repl = str.maketrans("áéíóúñ", "aeioun")
    return s.translate(repl)


def demand_by_muni(stats: pd.DataFrame, sector: str) -> pd.Series:
    """Return per-household *monthly* demand (MXN) for a sector, per muni.

    The ENIGH `gasto_*` fields are *quarterly* monetary values, so we divide
    by 3 to get a monthly figure that's easier to reason about in UIs.
    Falls back to income if the sector has no mapped bucket.
    """
    if stats.empty:
        return pd.Series(dtype=float)

    key = _normalize_sector_key(sector)
    # Direct match
    buckets = SECTOR_TO_BUCKETS.get(key)
    # Substring match (handles "cafetería", "restaurante a la carta", etc.)
    if buckets is None:
        for alias, b in SECTOR_TO_BUCKETS.items():
            if alias and alias in key:
                buckets = b
                break
    if not buckets:
        col = "ing_cor_median"
        if col in stats.columns:
            return (stats[col] / 3.0).rename("demand_mxn_monthly")
        return pd.Series(dtype=float)

    usable = [b + "_median" for b in buckets if b + "_median" in stats.columns]
    if not usable:
        return pd.Series(dtype=float)
    total_quarterly = stats[usable].sum(axis=1)
    return (total_quarterly / 3.0).rename("demand_mxn_monthly")


# ---------------------------------------------------------------------------
# Convenience top-level
# ---------------------------------------------------------------------------


def build_stats(
    csv_path: str | Path,
    state_filter: str | None = "14",
    poblacion_path: str | Path | None = None,
) -> pd.DataFrame:
    """Load ENIGH + aggregate per muni in one call.
    Optionally includes person-level demographics if poblacion_path is provided.
    """
    df = load_concentrado(csv_path, state_filter=state_filter)
    stats = muni_stats(df)

    if poblacion_path:
        p_path = Path(poblacion_path)
        if p_path.exists():
            try:
                # Load poblacion (only what we need)
                p_wanted = ["folioviv", "foliohog", "edad", "nivel", "factor"]
                p_df = pd.read_csv(p_path, usecols=p_wanted, low_memory=False)
                # Link to muni via concentrado
                mapping = df[["folioviv", "foliohog", "muni_code"]].drop_duplicates()
                p_df = p_df.merge(mapping, on=["folioviv", "foliohog"])
                
                # Aggregate some basics (mean age, % with higher ed)
                p_df["is_higher_ed"] = p_df["nivel"].astype(float).fillna(0) >= 7 # 7+ is usually professional/postgrad
                
                p_rows = []
                for muni, sub in p_df.groupby("muni_code"):
                    w = sub["factor"].values.astype(float)
                    p_rows.append({
                        "muni_code": muni,
                        "avg_age": _weighted_mean(sub["edad"].values.astype(float), w),
                        "pct_higher_ed": _weighted_mean(sub["is_higher_ed"].values.astype(float), w),
                    })
                p_stats = pd.DataFrame(p_rows).set_index("muni_code")
                stats = stats.join(p_stats)
            except Exception as e:
                print(f"[warn] Population stats load failed: {e}")

    return stats


def load_trabajos(
    stats: pd.DataFrame,
    trabajos_path: str | Path,
    concentrado_df: pd.DataFrame,
) -> pd.DataFrame:
    """Add employment mix (top SCIAN sectors) to the muni stats.
    Each muni gets a 'top_employment_sectors' JSON-like list.
    """
    path = Path(trabajos_path)
    if not path.exists():
        return stats

    try:
        # Load trabajos (SCIAN of the job + factor)
        t_wanted = ["folioviv", "foliohog", "scian", "factor"]
        t_df = pd.read_csv(path, usecols=t_wanted, low_memory=False)
        t_df["scian_2d"] = t_df["scian"].astype(str).str[:2]
        
        # Link to muni
        mapping = concentrado_df[["folioviv", "foliohog", "muni_code"]].drop_duplicates()
        t_df = t_df.merge(mapping, on=["folioviv", "foliohog"])

        # Aggregate per muni
        muni_sectors = []
        for muni, sub in t_df.groupby("muni_code"):
            # Weighted count per sector
            counts = sub.groupby("scian_2d")["factor"].sum().sort_values(ascending=False)
            total = counts.sum()
            top = counts.head(5)
            
            # Map SCIAN 2d to names (re-use from data_loader if possible or local dict)
            from engine.data_loader import SCIAN_SECTORS
            sector_list = [
                {"code": c, "name": SCIAN_SECTORS.get(c, "Otro"), "pct": float(v/total)}
                for c, v in top.items() if total > 0
            ]
            muni_sectors.append({"muni_code": muni, "employment_mix": sector_list})
        
        t_stats = pd.DataFrame(muni_sectors).set_index("muni_code")
        return stats.join(t_stats)
    except Exception as e:
        print(f"[warn] Trabajos load failed: {e}")
        return stats


def attach_muni_name(
    stats: pd.DataFrame,
    muni_code_to_name: dict[str, str],
) -> pd.DataFrame:
    """Add a ``muni_name`` column using the provided code→name mapping.
    Rows whose ``muni_code`` isn't in the mapping are kept as-is (name=NaN).
    """
    if stats.empty:
        return stats
    out = stats.reset_index().copy()
    out["muni_name"] = out["muni_code"].map(muni_code_to_name)
    return out.set_index("muni_code")
