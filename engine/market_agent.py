"""
MarketPulse — Agentic Market Researcher (Gemini · Vertex AI)
=============================================================

Two-step pipeline per research request:

  Step 1 — GROUNDING  (Gemini + Google Search)
      Fetches live web intelligence: competitors, rents, trends, regulations,
      demographics. Returns raw text + grounding URLs.

  Step 2 — STRUCTURED EXTRACTION  (Gemini, JSON mode, no search tools)
      Feeds step-1 text into a second call that emits guaranteed-valid JSON
      matching the MarketStudyBrief schema. ``response_mime_type="application/json"``
      enforces this at the API level, so _extract_json is only a fallback.

Why two steps? Google Search grounding and response_schema/response_mime_type
are mutually exclusive in the Gemini API. Splitting them gives us both
fresh web data and a reliable structured output contract.

Environment
-----------
Set GOOGLE_API_KEY (or VERTEX_API_KEY) and optionally GOOGLE_CLOUD_PROJECT.
Run ``gcloud auth application-default login`` for Vertex ADC.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Iterator


DEFAULT_MODEL = "gemini-2.5-pro"
FAST_MODEL    = "gemini-2.5-flash"

# ---------------------------------------------------------------------------
# System instructions
# ---------------------------------------------------------------------------

# Step 1 — grounding researcher
SYSTEM_INSTRUCTION = """\
Eres un consultor senior de estudios de mercado y ubicación comercial en México,
con especialidad en la Zona Metropolitana de Guadalajara (ZMG).

Trabajas para MarketPulse, una plataforma de inteligencia de ubicación que ayuda
a emprendedores e inversionistas a elegir el mejor sitio para abrir un negocio.

REGLAS INVIOLABLES:

1. CITA SIEMPRE TUS FUENTES. Cada cifra o hecho específico lleva URL y fecha.
2. LOCALIZA. Busca primero datos de Jalisco, ZMG, y la colonia exacta mencionada.
   Solo sube a nivel nacional si no hay datos locales.
3. DIFERENCIA hechos de opinión. Notas de opinión o blogs: marca "[opinión]".
4. CUANTIFICA: ticket promedio MXN, renta por m², número de competidores,
   tasa de crecimiento, inversión inicial estimada. Rangos aceptables si no
   hay cifra exacta.
5. SÉ HONESTO con la incertidumbre. Escribe "sin datos públicos disponibles"
   antes que inventar cifras.
6. IDIOMA: español neutro de México.
7. PROFUNDIDAD: cubre competidores, precios, regulaciones, perfil de cliente,
   tendencias, riesgos y oportunidades. No te quedes en generalidades.
"""

# Step 2 — JSON extractor (no search, pure extraction)
_EXTRACTION_SYSTEM = """\
Eres un extractor de información estructurada. Recibirás un texto de investigación
de mercado ya redactado. Tu única tarea es leerlo y emitir un JSON estricto con
el esquema indicado. No busques en la web, no inventes datos que no estén en el
texto fuente. Si un campo no tiene información suficiente escribe null o una lista
vacía. Responde EXCLUSIVAMENTE con el JSON — sin texto previo, sin bloques markdown.
"""


# ---------------------------------------------------------------------------
# Output dataclass
# ---------------------------------------------------------------------------

@dataclass
class ResearchBrief:
    """Structured output of a zone+sector market study."""
    # Core findings
    summary: str                              # 2-4 sentence executive summary
    opportunities: list[str]                  # concrete addressable opportunities
    risks: list[str]                          # business/location risks
    trends: list[str]                         # current market trends
    # Competitive landscape
    key_competitors: list[dict[str, Any]]     # {name, type, address, note, monthly_revenue_est}
    # Regulatory
    regulations: list[str]                    # permits, licences, zoning, restrictions
    # Financial estimates
    customer_profile: str                     # who is the target buyer
    avg_ticket_mxn: str                       # e.g. "$80–$150 MXN por visita"
    investment_range_mxn: str                 # e.g. "$300,000–$600,000 MXN"
    monthly_revenue_potential_mxn: str        # e.g. "$80,000–$150,000 MXN/mes"
    payback_months: str                       # e.g. "12–24 meses"
    # Actionability
    recommended_actions: list[str]            # 3-5 concrete next steps
    seasonality: str                          # peak/off-peak patterns
    location_criteria: list[str]              # what to look for in the physical space
    # Meta
    confidence: str                           # "alta" | "media" | "baja"
    sources: list[dict[str, str]]             # {title, url, date}
    raw_text: str                             # raw grounding response (for debugging)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

def _api_key() -> str | None:
    return os.environ.get("GOOGLE_API_KEY") or os.environ.get("VERTEX_API_KEY")


def _get_client():
    try:
        from google import genai  # noqa: F401
    except ImportError as exc:
        raise ImportError(
            "Install the google-genai package:  pip install google-genai"
        ) from exc

    key = _api_key()
    if not key:
        raise RuntimeError(
            "GOOGLE_API_KEY no configurada. Exporta: export GOOGLE_API_KEY=tu_clave"
        )

    from google import genai as _genai
    return _genai.Client(vertexai=True, api_key=key)


def _build_search_config(system_instruction: str, max_output_tokens: int = 8192):
    """Step-1 config: Google Search grounding enabled, free-form text output."""
    from google.genai.types import GenerateContentConfig, GoogleSearch, Tool
    return GenerateContentConfig(
        system_instruction=system_instruction,
        tools=[Tool(google_search=GoogleSearch())],
        max_output_tokens=max_output_tokens,
        temperature=0.2,
    )


def _build_extraction_config(max_output_tokens: int = 4096):
    """Step-2 config: NO search tools, JSON mode enforced at API level."""
    from google.genai.types import GenerateContentConfig
    return GenerateContentConfig(
        system_instruction=_EXTRACTION_SYSTEM,
        response_mime_type="application/json",
        max_output_tokens=max_output_tokens,
        temperature=0.1,
    )


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def _build_research_prompt(
    zone_name: str,
    municipio: str,
    sector_label: str,
    business_type: str | None,
) -> str:
    bt_line = f"Tipo específico de negocio: **{business_type}**\n" if business_type else ""
    return f"""\
Realiza un estudio de mercado completo para:

  Sector / giro: **{sector_label}**
  {bt_line}\
  Zona / colonia: **{zone_name}**, municipio de **{municipio}**, Jalisco, México.

Investiga activamente con Google Search y cubre TODOS los puntos siguientes.
Para cada punto, cita la fuente (URL + mes/año):

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. PANORAMA GENERAL DE LA ZONA
   - Descripción socioeconómica: nivel de ingreso predominante, densidad
     poblacional estimada, tipo de uso de suelo.
   - Noticias recientes (últimos 18 meses) que afecten el comercio en la zona.
   - Proyectos de desarrollo urbano, nuevas vialidades o centros comerciales
     anunciados o en construcción.

2. ANÁLISIS COMPETITIVO
   - Nombra los principales competidores directos presentes en la colonia y
     colonias adyacentes (máximo 2 km). Incluye cadenas, franquicias y
     negocios independientes destacados.
   - Para cada competidor: nombre, dirección aproximada, formato (tamaño,
     propuesta de valor) y estimación de afluencia o ticket promedio si
     hay datos.
   - Identifica si el mercado está saturado, en crecimiento o con nichos
     sin cubrir.

3. PERFIL DEL CLIENTE OBJETIVO
   - Segmento demográfico predominante en la zona (edad, ocupación, ingreso).
   - Hábitos de consumo locales relevantes para el giro.
   - Ticket promedio esperado en MXN para este tipo de negocio en la zona.

4. ESTIMACIONES FINANCIERAS (rangos orientativos)
   - Inversión inicial estimada (remodelación, equipo, permisos, capital de
     trabajo primer mes).
   - Renta comercial por m² en la zona (o rango).
   - Ingreso mensual potencial para un negocio de este giro en la zona.
   - Tiempo estimado de recuperación de inversión (payback).

5. MARCO REGULATORIO
   - Licencias y permisos requeridos en el municipio de {municipio}.
   - Restricciones de uso de suelo aplicables.
   - Horarios de operación permitidos, si aplica.
   - Requisitos sanitarios o especiales para el giro.

6. TENDENCIAS DE MERCADO
   - Tendencias nacionales y locales que impulsen u obstaculicen el giro.
   - Nuevos conceptos o formatos que estén ganando tracción en Guadalajara.
   - Cambios en hábitos de consumo post-pandemia relevantes.

7. OPORTUNIDADES Y RIESGOS
   - Las 3 principales oportunidades concretas para este negocio en esta zona.
   - Los 3 principales riesgos (competencia, regulación, demografía, economía).

8. CRITERIOS DE UBICACIÓN IDEAL
   - Qué características debe tener el local físico (m², visibilidad,
     estacionamiento, cercanía a anclas comerciales, tráfico peatonal).

9. ACCIONES RECOMENDADAS
   - 5 pasos concretos y accionables que debería dar el emprendedor antes de
     tomar la decisión de abrir en esta zona.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Sé específico, cuantifica siempre que puedas y cita cada fuente utilizada.
"""


def _build_extraction_prompt(raw_text: str, zone_name: str, municipio: str, sector_label: str) -> str:
    schema = """{
  "summary": "2-4 oraciones con el hallazgo ejecutivo principal",
  "opportunities": ["oportunidad concreta 1", "..."],
  "risks": ["riesgo 1", "..."],
  "trends": ["tendencia 1", "..."],
  "key_competitors": [
    {
      "name": "Nombre del negocio",
      "type": "cadena|franquicia|independiente|emergente",
      "address": "dirección aproximada o colonia",
      "note": "propuesta de valor o dato relevante",
      "monthly_revenue_est": "estimación MXN/mes o null"
    }
  ],
  "regulations": ["permiso o restricción 1", "..."],
  "customer_profile": "descripción del cliente objetivo: edad, ingreso, hábitos",
  "avg_ticket_mxn": "rango estimado, ej: $80–$150 MXN por visita",
  "investment_range_mxn": "rango estimado, ej: $300,000–$600,000 MXN",
  "monthly_revenue_potential_mxn": "rango estimado, ej: $80,000–$150,000 MXN/mes",
  "payback_months": "estimación, ej: 18–30 meses",
  "recommended_actions": ["acción concreta 1", "acción concreta 2", "..."],
  "seasonality": "descripción de temporalidad alta/baja, si aplica",
  "location_criteria": ["criterio físico 1 para el local", "..."],
  "confidence": "alta|media|baja",
  "sources": [
    {"title": "Título de la fuente", "url": "https://...", "date": "YYYY-MM"}
  ]
}"""

    return f"""\
A continuación se incluye el texto de investigación de mercado para el giro
"{sector_label}" en la zona "{zone_name}", {municipio}, Jalisco.

=== TEXTO FUENTE ===
{raw_text}
=== FIN DEL TEXTO ===

Extrae toda la información del texto anterior y rellena el siguiente esquema JSON.
No agregues datos que no estén en el texto. Si falta información para un campo,
usa null (strings) o [] (listas). Devuelve SOLO el JSON, sin texto adicional.

Esquema esperado:
{schema}
"""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def research_zone_sector(
    zone_name: str,
    municipio: str,
    sector_label: str,
    business_type: str | None = None,
    model: str = DEFAULT_MODEL,
) -> ResearchBrief:
    """
    Two-step market study:
      1. Gemini + Google Search → rich grounded research text
      2. Gemini JSON mode → parse that text into a strict ResearchBrief schema
    """
    client = _get_client()

    # ── Step 1: grounded research ──────────────────────────────────────────
    research_prompt = _build_research_prompt(zone_name, municipio, sector_label, business_type)
    raw_resp = client.models.generate_content(
        model=model,
        contents=research_prompt,
        config=_build_search_config(SYSTEM_INSTRUCTION, max_output_tokens=8192),
    )
    raw_text = _concat_text(raw_resp)
    grounded_urls = _extract_grounding_urls(raw_resp)

    # ── Step 2: structured extraction ─────────────────────────────────────
    extraction_prompt = _build_extraction_prompt(raw_text, zone_name, municipio, sector_label)
    struct_resp = client.models.generate_content(
        model=FAST_MODEL,
        contents=extraction_prompt,
        config=_build_extraction_config(max_output_tokens=4096),
    )
    payload = _extract_json(_concat_text(struct_resp))

    # Merge grounding URLs into sources if model didn't emit them
    if grounded_urls and not payload.get("sources"):
        payload["sources"] = grounded_urls
    elif grounded_urls:
        existing_urls = {s.get("url") for s in payload.get("sources", [])}
        for src in grounded_urls:
            if src["url"] not in existing_urls:
                payload["sources"].append(src)

    return ResearchBrief(
        summary=payload.get("summary", ""),
        opportunities=payload.get("opportunities", []),
        risks=payload.get("risks", []),
        trends=payload.get("trends", []),
        key_competitors=payload.get("key_competitors", []),
        regulations=payload.get("regulations", []),
        customer_profile=payload.get("customer_profile", ""),
        avg_ticket_mxn=payload.get("avg_ticket_mxn", ""),
        investment_range_mxn=payload.get("investment_range_mxn", ""),
        monthly_revenue_potential_mxn=payload.get("monthly_revenue_potential_mxn", ""),
        payback_months=payload.get("payback_months", ""),
        recommended_actions=payload.get("recommended_actions", []),
        seasonality=payload.get("seasonality", ""),
        location_criteria=payload.get("location_criteria", []),
        confidence=payload.get("confidence", "media"),
        sources=payload.get("sources", []),
        raw_text=raw_text,
    )


def ask_free_form(
    question: str,
    context: dict[str, Any] | None = None,
    model: str = FAST_MODEL,
) -> dict[str, Any]:
    """Free-form Q&A with optional MarketPulse context baked in."""
    client = _get_client()

    prompt = question
    if context:
        prompt = (
            f"Contexto actual de MarketPulse (úsalo como referencia, no lo inventes):\n"
            f"{json.dumps(context, ensure_ascii=False, indent=2)}\n\n"
            f"Pregunta: {question}"
        )

    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=_build_search_config(SYSTEM_INSTRUCTION, max_output_tokens=2048),
    )

    usage = getattr(resp, "usage_metadata", None)
    return {
        "answer": _concat_text(resp),
        "grounded_sources": _extract_grounding_urls(resp),
        "usage": {
            "prompt_tokens": getattr(usage, "prompt_token_count", None) if usage else None,
            "output_tokens": getattr(usage, "candidates_token_count", None) if usage else None,
            "total_tokens": getattr(usage, "total_token_count", None) if usage else None,
        },
    }


_QUICK_EXTRACTION_SCHEMA = """{
  "summary": "2 oraciones ejecutivas sobre si conviene abrir aquí",
  "opportunities": ["oportunidad concreta 1", "oportunidad 2", "oportunidad 3"],
  "risks": ["riesgo 1", "riesgo 2"],
  "key_competitors": [{"name": "Nombre", "note": "cadena/independiente · dato clave"}],
  "avg_ticket_mxn": "rango MXN o null",
  "confidence": "alta|media|baja"
}"""


def quick_brief_sync(
    zone_name: str,
    municipio: str,
    sector_label: str,
    business_type: str | None = None,
    model: str = FAST_MODEL,
) -> dict[str, Any]:
    """
    Non-streaming two-step brief for the dashboard card.
    Step 1: Flash + Google Search → natural language prose (caller never sees it).
    Step 2: Flash + JSON mode → compact structured dict.
    Avoids SSE connection instability and model JSON-format confusion.
    """
    client = _get_client()

    bt_line = f" de tipo **{business_type}**" if business_type else ""
    research_prompt = f"""\
Investiga el mercado para abrir **{sector_label}**{bt_line}
en la colonia **{zone_name}**, {municipio}, Jalisco, México.

Responde en prosa directa. NO uses JSON ni bloques de código. Cubre:
1. Competidores directos principales (nombre, tipo, relevancia).
2. Cliente típico y ticket promedio en MXN.
3. Las 2-3 oportunidades más concretas para este negocio en esta zona.
4. Los 2 principales riesgos.
5. Veredicto en 2 oraciones: ¿conviene abrir aquí?

Máximo 350 palabras. Cita fuentes cuando puedas.
"""

    raw_resp = client.models.generate_content(
        model=model,
        contents=research_prompt,
        config=_build_search_config(SYSTEM_INSTRUCTION, max_output_tokens=2048),
    )
    raw_text = _concat_text(raw_resp)
    grounded_urls = _extract_grounding_urls(raw_resp)

    # Step 1 often outputs valid JSON directly (Flash + grounding behavior).
    # Try to use it immediately and skip step 2.
    payload = _extract_json(raw_text)
    if not payload.get("summary"):
        # Step 1 gave prose — run step 2 extraction with a safe token budget.
        extraction_prompt = f"""\
Lee el siguiente texto de investigación de mercado y extrae la información en JSON.
No inventes datos que no estén en el texto. Usa null o [] si falta información.
Devuelve SOLO el JSON sin texto adicional.

Texto:
{raw_text}

Esquema esperado:
{_QUICK_EXTRACTION_SCHEMA}
"""
        struct_resp = client.models.generate_content(
            model=model,
            contents=extraction_prompt,
            config=_build_extraction_config(max_output_tokens=2048),
        )
        payload = _extract_json(_concat_text(struct_resp))

    if grounded_urls:
        existing = {s.get("url") for s in payload.get("sources", [])}
        for src in grounded_urls:
            if src["url"] not in existing:
                payload.setdefault("sources", []).append(src)

    return payload


def stream_quick_brief(
    zone_name: str,
    municipio: str,
    sector_label: str,
    business_type: str | None = None,
    model: str = FAST_MODEL,
) -> Iterator[dict[str, Any]]:
    """
    Two-step fast brief for the dashboard card.
    Step 1: Flash + Google Search → natural language streams to thinking panel.
    Step 2: Flash + JSON mode (no search) → compact structured extraction.
    Yields {type:"extracted", data:{...}} before {type:"done"}.
    """
    client = _get_client()

    bt_line = f" de tipo **{business_type}**" if business_type else ""
    research_prompt = f"""\
Investiga el mercado para abrir **{sector_label}**{bt_line}
en la colonia **{zone_name}**, {municipio}, Jalisco, México.

Responde de forma breve y directa. Cubre:
1. Saturación: ¿Cuántos competidores directos hay? ¿Quiénes son los principales (nombre y tipo)?
2. Cliente típico y ticket promedio en MXN.
3. Las 2-3 oportunidades más concretas para este negocio en esta zona.
4. Los 2 principales riesgos.
5. Veredicto en 2 oraciones: ¿conviene abrir aquí?

Sé específico. Cita fuentes cuando puedas. Máximo 350 palabras.
"""

    # Step 1: Flash + Search → stream natural language to thinking panel
    raw_text = ""
    final_resp = None
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=research_prompt,
        config=_build_search_config(SYSTEM_INSTRUCTION, max_output_tokens=2048),
    ):
        final_resp = chunk
        txt = getattr(chunk, "text", None)
        if txt:
            raw_text += txt
            yield {"type": "text", "text": txt}

    if final_resp is not None:
        urls = _extract_grounding_urls(final_resp)
        if urls:
            yield {"type": "grounding", "sources": urls}

    # Keep connection alive while step 2 runs (no data flowing during blocking call)
    yield {"type": "extracting"}

    # Step 2: Flash + JSON mode (no search) → compact extraction
    extraction_prompt = f"""\
Lee el siguiente texto de investigación de mercado y extrae la información en JSON.
No inventes datos que no estén en el texto. Usa null o [] si falta información.
Devuelve SOLO el JSON sin texto adicional.

Texto:
{raw_text}

Esquema esperado:
{_QUICK_EXTRACTION_SCHEMA}
"""
    try:
        struct_resp = client.models.generate_content(
            model=model,
            contents=extraction_prompt,
            config=_build_extraction_config(max_output_tokens=1024),
        )
        payload = _extract_json(_concat_text(struct_resp))
        if payload:
            yield {"type": "extracted", "data": payload}
    except Exception:
        pass  # frontend falls back to rendering accumulated text

    yield {"type": "done"}


def stream_research(
    zone_name: str,
    municipio: str,
    sector_label: str,
    business_type: str | None = None,
    model: str = DEFAULT_MODEL,
) -> Iterator[dict[str, Any]]:
    """
    Streaming generator for the UI 'live thinking' panel. Yields incremental
    text chunks and a final grounding event. Each event: {type, ...}.
    """
    client = _get_client()

    bt_line = f" de tipo **{business_type}**" if business_type else ""
    user_prompt = f"""\
Investiga el mercado para abrir un negocio de **{sector_label}**{bt_line}
en la colonia **{zone_name}**, {municipio}, Jalisco.

Responde de forma directa y accionable. Para cada hallazgo cita la fuente.
Cubre en orden:
1. ¿Está saturado el mercado? ¿Cuántos competidores directos hay y quiénes son?
2. ¿Quién es el cliente típico de esta zona y cuánto gasta?
3. ¿Cuánto cuesta arrancar y cuánto se puede ganar al mes?
4. ¿Qué permisos necesito en {municipio}?
5. ¿Cuáles son los 3 hallazgos más importantes para decidir si abrir aquí?
"""

    final_resp = None
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=user_prompt,
        config=_build_search_config(SYSTEM_INSTRUCTION, max_output_tokens=4096),
    ):
        final_resp = chunk
        txt = getattr(chunk, "text", None)
        if txt:
            yield {"type": "text", "text": txt}

    if final_resp is not None:
        urls = _extract_grounding_urls(final_resp)
        if urls:
            yield {"type": "grounding", "sources": urls}

    yield {"type": "done"}


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------

def _concat_text(resp) -> str:
    t = getattr(resp, "text", None)
    if t:
        return t
    parts = []
    for cand in getattr(resp, "candidates", []) or []:
        content = getattr(cand, "content", None)
        if not content:
            continue
        for part in getattr(content, "parts", []) or []:
            pt = getattr(part, "text", None)
            if pt:
                parts.append(pt)
    return "".join(parts)


def _extract_grounding_urls(resp) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for cand in getattr(resp, "candidates", []) or []:
        gm = getattr(cand, "grounding_metadata", None)
        if not gm:
            continue
        for ch in (getattr(gm, "grounding_chunks", None) or []):
            web = getattr(ch, "web", None)
            if not web:
                continue
            out.append({
                "title": getattr(web, "title", "") or "",
                "url":   getattr(web, "uri",   "") or "",
                "date":  "",
            })
    seen: set[str] = set()
    uniq: list[dict[str, str]] = []
    for s in out:
        if s["url"] and s["url"] not in seen:
            uniq.append(s)
            seen.add(s["url"])
    return uniq


def _extract_json(raw: str) -> dict[str, Any]:
    """Tolerant JSON extractor — handles fences and partial output."""
    s = raw.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[-1] if "\n" in s else s
        if s.endswith("```"):
            s = s[:-3]
        s = s.strip()
        if s.startswith("json"):
            s = s[4:].lstrip()

    start = s.find("{")
    end   = s.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {"summary": raw.strip()}
    candidate = s[start:end + 1]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        for i in range(end, start, -1):
            try:
                return json.loads(s[start:i + 1])
            except json.JSONDecodeError:
                continue
        return {"summary": raw.strip()}


def agent_available() -> bool:
    try:
        from google import genai  # noqa: F401
    except ImportError:
        return False
    return bool(_api_key())
