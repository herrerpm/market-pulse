"""
MarketPulse — DENUE Semantic Embeddings Module
================================================

Problem addressed
-----------------
DENUE businesses are classified by SCIAN codes, but real-world names carry
information that the SCIAN label often misses or contradicts:

    nom_estab="TACOS DOÑA LUPE"       nombre_act="Cafeterías..."         ← mislabeled
    nom_estab="MARISCOS EL PULPO"      nombre_act="Otros restaurantes"    ← too broad
    nom_estab="SUSHI ROLL"             nombre_act="Restaurantes, a la carta"  ← generic

Solution
--------
Encode each business into a dense vector with a multilingual sentence encoder.
The text we encode concatenates:

    [nom_estab] + [nombre_act]  (+ optional vialidad/colonia for context)

Downstream capabilities:

1. Semantic search    — find all *real* taquerías regardless of SCIAN code.
2. Reclassification   — detect mismatches between nom_estab and nombre_act
                        (business says "TACOS" but SCIAN says café).
3. Similarity         — given a seed business, find near-duplicates or true
                        competitors semantically.
4. Cluster discovery  — reveal latent business archetypes (e.g. "dark kitchens",
                        "café con brunch", "taquerías al pastor") that SCIAN
                        does not encode.

Model choice
------------
`paraphrase-multilingual-MiniLM-L12-v2`:
  - 384-dim, ~120 MB, 50+ languages including Spanish
  - ~1500 sentences/sec on CPU
  - For ~225K DENUE rows → ~2-3 minutes first run; cached thereafter

Storage
-------
Embeddings are persisted to `.cache/denue_embeddings.npz` as float16 to keep
the artefact under ~170 MB. A FAISS index is built in-memory on load.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
CACHE_DIR.mkdir(exist_ok=True)
EMB_FILE = CACHE_DIR / "denue_embeddings.npz"
META_FILE = CACHE_DIR / "denue_embeddings_meta.parquet"

DEFAULT_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


# ---------------------------------------------------------------------------
# Text preparation
# ---------------------------------------------------------------------------

_PUNCT = re.compile(r"[^\w\sáéíóúñü]", flags=re.IGNORECASE)
_WS = re.compile(r"\s+")


def _clean(text: str | float | None) -> str:
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return ""
    s = str(text).lower().strip()
    s = _PUNCT.sub(" ", s)
    s = _WS.sub(" ", s)
    return s.strip()


def build_text(row: pd.Series, include_address: bool = False) -> str:
    """Build the string that will be encoded for a single DENUE row."""
    parts = [_clean(row.get("nom_estab")), _clean(row.get("nombre_act"))]
    if include_address:
        parts.extend([_clean(row.get("tipo_vial")), _clean(row.get("nom_vial"))])
    return " | ".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# Encoder (lazy import of heavy dependency)
# ---------------------------------------------------------------------------


def _load_model(model_name: str = DEFAULT_MODEL):
    """Lazy-import sentence-transformers so it's only required when embeddings are used."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "sentence-transformers is required for the embeddings module. "
            "Install via:  pip install sentence-transformers"
        ) from exc
    return SentenceTransformer(model_name)


def encode_corpus(
    texts: list[str],
    batch_size: int = 256,
    model_name: str = DEFAULT_MODEL,
    show_progress: bool = True,
) -> np.ndarray:
    """Encode a list of strings to L2-normalised float32 vectors."""
    model = _load_model(model_name)
    vecs = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=show_progress,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    return vecs.astype(np.float32)


# ---------------------------------------------------------------------------
# Build / load for the whole DENUE frame
# ---------------------------------------------------------------------------


@dataclass
class DenueEmbeddings:
    """In-memory container for DENUE embeddings and their alignment to the DataFrame."""

    vectors: np.ndarray          # (N, 384) float32, L2-normalised
    ids: np.ndarray              # (N,) int32, DENUE row index
    meta: pd.DataFrame           # columns: id, nom_estab, nombre_act, codigo_act, latitud, longitud

    def __len__(self) -> int:
        return len(self.ids)

    # -------- Semantic search ------------------------------------------------

    def search(self, query: str, top_k: int = 25, model_name: str = DEFAULT_MODEL) -> pd.DataFrame:
        """Return the top_k most semantically similar businesses to the query."""
        q_vec = encode_corpus([_clean(query)], model_name=model_name, show_progress=False)[0]
        sims = self.vectors @ q_vec  # cosine because both sides are normalised
        idx = np.argpartition(-sims, min(top_k, len(sims) - 1))[:top_k]
        idx = idx[np.argsort(-sims[idx])]
        out = self.meta.iloc[idx].copy()
        out["similarity"] = sims[idx].astype(float)
        return out.reset_index(drop=True)

    # -------- Similar businesses to a seed row ------------------------------

    def similar_to_row(self, row_id: int, top_k: int = 20) -> pd.DataFrame:
        row_pos = int(np.where(self.ids == row_id)[0][0])
        q_vec = self.vectors[row_pos]
        sims = self.vectors @ q_vec
        sims[row_pos] = -1
        idx = np.argpartition(-sims, top_k)[:top_k]
        idx = idx[np.argsort(-sims[idx])]
        out = self.meta.iloc[idx].copy()
        out["similarity"] = sims[idx].astype(float)
        return out.reset_index(drop=True)

    # -------- Mismatch detection --------------------------------------------

    def detect_mismatches(
        self,
        target_keywords: Iterable[str],
        min_name_score: float = 0.55,
        exclude_scian: Iterable[str] | None = None,
    ) -> pd.DataFrame:
        """
        Find businesses whose nom_estab is semantically close to the target keywords
        but whose SCIAN code is NOT in the expected set — i.e. misclassified.

        Example: target_keywords=["taquería", "tacos"], exclude_scian=["722514"]
                 returns businesses that read like taquerías but are classified
                 under another SCIAN (likely data-entry errors in DENUE).
        """
        query = " ".join(target_keywords)
        q_vec = encode_corpus([_clean(query)], show_progress=False)[0]
        sims = self.vectors @ q_vec
        mask = sims >= min_name_score
        candidates = self.meta[mask].copy()
        candidates["similarity"] = sims[mask]
        if exclude_scian:
            exclude_scian = set(exclude_scian)
            candidates = candidates[~candidates["codigo_act"].astype(str).isin(exclude_scian)]
        return candidates.sort_values("similarity", ascending=False).reset_index(drop=True)

    # -------- Persistence ---------------------------------------------------

    def save(self, path: Path = EMB_FILE) -> None:
        np.savez_compressed(
            path,
            vectors=self.vectors.astype(np.float16),
            ids=self.ids,
        )
        self.meta.to_parquet(META_FILE, index=False)

    @classmethod
    def load(cls, path: Path = EMB_FILE) -> "DenueEmbeddings":
        z = np.load(path)
        meta = pd.read_parquet(META_FILE)
        return cls(
            vectors=z["vectors"].astype(np.float32),
            ids=z["ids"].astype(np.int32),
            meta=meta,
        )


def build_or_load(
    denue_df: pd.DataFrame,
    force_rebuild: bool = False,
    sample: int | None = None,
    include_address: bool = False,
) -> DenueEmbeddings:
    """
    Build embeddings for the full DENUE frame or load a cached copy.

    Parameters
    ----------
    denue_df : the full DENUE DataFrame as loaded by engine.data_loader.load_denue
    force_rebuild : ignore cache
    sample : if set, only embed a random sample (useful for dev / demos)
    """
    if not force_rebuild and EMB_FILE.exists() and META_FILE.exists():
        return DenueEmbeddings.load()

    df = denue_df
    if sample:
        df = df.sample(n=min(sample, len(df)), random_state=42).reset_index(drop=True)

    texts = df.apply(lambda r: build_text(r, include_address=include_address), axis=1).tolist()
    vectors = encode_corpus(texts, show_progress=True)

    meta_cols = [c for c in ["nom_estab", "nombre_act", "codigo_act", "latitud", "longitud", "municipio", "cod_postal"] if c in df.columns]
    meta = df[meta_cols].copy()
    meta.insert(0, "id", np.arange(len(df), dtype=np.int32))

    emb = DenueEmbeddings(
        vectors=vectors,
        ids=meta["id"].to_numpy(dtype=np.int32),
        meta=meta.reset_index(drop=True),
    )
    emb.save()
    return emb


# ---------------------------------------------------------------------------
# Cluster discovery — find latent archetypes
# ---------------------------------------------------------------------------


def discover_archetypes(emb: DenueEmbeddings, k: int = 32, sample_n: int = 20_000) -> pd.DataFrame:
    """
    Cluster a sample of businesses to discover latent archetypes
    that go beyond SCIAN codes.

    Returns one row per cluster with:
      cluster_id, size, top_terms (most common tokens in nom_estab),
      dominant_scian, sample_names (5 random examples).
    """
    from sklearn.cluster import MiniBatchKMeans
    from collections import Counter

    rng = np.random.default_rng(42)
    n = min(sample_n, len(emb))
    idx = rng.choice(len(emb), n, replace=False)
    X = emb.vectors[idx]
    meta = emb.meta.iloc[idx].reset_index(drop=True)

    km = MiniBatchKMeans(n_clusters=k, n_init=3, random_state=42, batch_size=2048)
    labels = km.fit_predict(X)
    meta["cluster"] = labels

    rows = []
    for c in range(k):
        sub = meta[meta["cluster"] == c]
        if sub.empty:
            continue
        tokens = Counter()
        for name in sub["nom_estab"].astype(str).str.lower():
            for tok in re.findall(r"[a-záéíóúñ]{3,}", name):
                tokens[tok] += 1
        top_terms = ", ".join(t for t, _ in tokens.most_common(6))
        dom_scian = sub["codigo_act"].mode().iloc[0] if not sub["codigo_act"].mode().empty else ""
        samples = sub["nom_estab"].sample(min(5, len(sub)), random_state=42).tolist()
        rows.append({
            "cluster_id": int(c),
            "size": int(len(sub)),
            "top_terms": top_terms,
            "dominant_scian": dom_scian,
            "sample_names": samples,
        })
    return pd.DataFrame(rows).sort_values("size", ascending=False).reset_index(drop=True)
