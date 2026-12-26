"""
MarketPulse — Complementary Data Catalog for Mexico
====================================================

DENUE alone is not enough to build a world-class location intelligence
platform for Mexico. This catalog lists the complementary Mexican datasets
that MarketPulse can integrate, with URLs, granularity, licence notes and
the *specific capability* each one unlocks.

Catalog entries are typed and machine-readable so the UI can render them
and the agentic researcher can decide which to fetch on demand.

Granularity abbreviations
-------------------------
NAC  = national
EDO  = state
MUN  = municipality
LOC  = localidad
AGEB = AGEB (intra-urban census tract, ~1.5 km²)
MZA  = manzana (block)
POI  = point (lat/lon)
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Literal


Granularity = Literal["NAC", "EDO", "MUN", "LOC", "AGEB", "MZA", "POI"]


@dataclass
class DataSource:
    key: str
    name: str
    provider: str
    url: str
    granularity: Granularity
    update_freq: str
    unlocks: list[str]          # capabilities this dataset enables
    applies_to_sectors: list[str]   # sector_profile keys; [] = all
    access: str                 # "open-csv" | "open-api" | "scrape" | "paywall" | "manual-request"
    licence: str
    notes: str = ""


CATALOG: list[DataSource] = [

    # -------------------------------------------------------------------
    # CORE DEMOGRAPHIC & SOCIOECONOMIC
    # -------------------------------------------------------------------
    DataSource(
        key="scince_2020",
        name="SCINCE — Censo 2020 a nivel AGEB/MZA",
        provider="INEGI",
        url="https://www.inegi.org.mx/app/scince/",
        granularity="AGEB",
        update_freq="Decenal (2020)",
        unlocks=[
            "Distribución por edad y sexo por AGEB",
            "Nivel educativo (POBANALF, P15YM_SE, P18YM_PB)",
            "Hogares con jefatura femenina",
            "Acceso a servicios básicos (agua, luz, drenaje)",
            "Ocupantes por vivienda (proxy de ingreso)",
            "Vivienda deshabitada (oferta de renta potencial)",
        ],
        applies_to_sectors=[],
        access="open-csv",
        licence="Libre uso, atribución INEGI",
        notes="Descarga batch por entidad. Columnas POB*, VIV*, H* contienen cientos de indicadores.",
    ),
    DataSource(
        key="coneval_poverty",
        name="CONEVAL — Medición multidimensional de pobreza a nivel AGEB",
        provider="CONEVAL",
        url="https://www.coneval.org.mx/Medicion/Paginas/Medici%C3%B3n/Pobreza-municipio-2020.aspx",
        granularity="MUN",
        update_freq="Bienal",
        unlocks=[
            "% población en pobreza moderada / extrema",
            "Carencias sociales (salud, educación, alimentación)",
            "Índice de rezago social",
        ],
        applies_to_sectors=["abarrotes", "farmacia", "vivienda_renta"],
        access="open-csv",
        licence="Libre uso",
    ),

    # -------------------------------------------------------------------
    # EMPLOYMENT & INCOME
    # -------------------------------------------------------------------
    DataSource(
        key="imss_cubos",
        name="IMSS — Cubos dinámicos de empleo",
        provider="IMSS",
        url="http://www.imss.gob.mx/conoce-al-imss/cubos",
        granularity="MUN",
        update_freq="Mensual",
        unlocks=[
            "Trabajadores registrados por municipio y sector económico",
            "Salario base de cotización promedio",
            "Alta/baja de empleo formal (dinámica del mercado laboral)",
        ],
        applies_to_sectors=["restaurant_premium", "cafe_specialty", "gimnasio", "consultorio_medico"],
        access="open-api",
        licence="Libre uso",
        notes="Permite proxy de ingreso formal mucho más confiable que per_ocu de DENUE.",
    ),
    DataSource(
        key="enigh",
        name="ENIGH — Encuesta Nacional de Ingresos y Gastos de los Hogares",
        provider="INEGI",
        url="https://www.inegi.org.mx/programas/enigh/nc/2022/",
        granularity="EDO",
        update_freq="Bienal",
        unlocks=[
            "Gasto promedio en alimentos fuera del hogar (input directo para F&B)",
            "Gasto en salud, transporte, entretenimiento por decil de ingreso",
            "Composición del hogar y patrones de consumo",
        ],
        applies_to_sectors=["restaurant_casual", "restaurant_premium", "cafe_specialty", "bar_cantina"],
        access="open-csv",
        licence="Libre uso",
    ),

    # -------------------------------------------------------------------
    # REAL ESTATE & HOUSING
    # -------------------------------------------------------------------
    DataSource(
        key="inmuebles24_scrape",
        name="Inmuebles24 — Listados de venta y renta",
        provider="Navent / OLX",
        url="https://www.inmuebles24.com/",
        granularity="POI",
        update_freq="Diaria (scrape)",
        unlocks=[
            "Precio promedio m² de venta y renta por colonia",
            "Oferta actual de inventario habitacional",
            "Distribución de recámaras, baños, m² construidos",
            "Amenidades (alberca, gym, roof-garden) — proxy de segmento",
        ],
        applies_to_sectors=["vivienda_renta", "restaurant_premium", "cafe_specialty"],
        access="scrape",
        licence="ToS restrictivo — uso interno / research",
        notes="Ya existen datasets públicos en Kaggle y Databricks con ~100K listados históricos.",
    ),
    DataSource(
        key="sociedad_hipotecaria",
        name="Sociedad Hipotecaria Federal — Índice SHF de precios",
        provider="SHF",
        url="https://www.gob.mx/shf",
        granularity="MUN",
        update_freq="Trimestral",
        unlocks=[
            "Índice oficial de precios de vivienda",
            "Valor promedio de créditos hipotecarios",
        ],
        applies_to_sectors=["vivienda_renta"],
        access="open-csv",
        licence="Libre uso",
    ),

    # -------------------------------------------------------------------
    # MOBILITY & INFRASTRUCTURE
    # -------------------------------------------------------------------
    DataSource(
        key="osm_pois",
        name="OpenStreetMap — POIs y red vial",
        provider="OpenStreetMap",
        url="https://download.geofabrik.de/north-america/mexico.html",
        granularity="POI",
        update_freq="Continua",
        unlocks=[
            "Paradas de transporte público (BRT, MiMacro, Mi Tren)",
            "Parques, hospitales, escuelas privadas (útil para proximity features)",
            "Red de ciclovías y caminabilidad",
            "Estacionamientos públicos",
        ],
        applies_to_sectors=[],
        access="open-api",
        licence="ODbL — atribución requerida",
        notes="Consultar vía Overpass API o pyrosm. Complementa DENUE con servicios públicos que éste no indexa.",
    ),
    DataSource(
        key="sitren_mimacro",
        name="SITREN / Mi Macro — Flujos de transporte masivo en GDL",
        provider="Gobierno de Jalisco",
        url="https://www.jalisco.gob.mx/es/gobierno/organismos/24641",
        granularity="POI",
        update_freq="Anual",
        unlocks=[
            "Afluencia estimada por estación de Mi Macro / Mi Tren",
            "Conectividad peatón-transporte en la zona metropolitana",
        ],
        applies_to_sectors=["restaurant_casual", "abarrotes", "cafe_specialty"],
        access="manual-request",
        licence="Datos oficiales — solicitar vía INFOMEX",
    ),

    # -------------------------------------------------------------------
    # SAFETY & REGULATION
    # -------------------------------------------------------------------
    DataSource(
        key="snsp_crime",
        name="SESNSP — Incidencia delictiva municipal",
        provider="Secretaría de Seguridad / SNSP",
        url="https://www.gob.mx/sesnsp/acciones-y-programas/incidencia-delictiva",
        granularity="MUN",
        update_freq="Mensual",
        unlocks=[
            "Tasa de delitos patrimoniales / violentos por municipio",
            "Señal de riesgo para retail nocturno y horario extendido",
            "Costo implícito de seguridad en el modelo",
        ],
        applies_to_sectors=["bar_cantina", "abarrotes", "farmacia", "vivienda_renta"],
        access="open-csv",
        licence="Libre uso",
    ),
    DataSource(
        key="envipe",
        name="ENVIPE — Percepción de seguridad",
        provider="INEGI",
        url="https://www.inegi.org.mx/programas/envipe/2023/",
        granularity="MUN",
        update_freq="Anual",
        unlocks=[
            "Percepción de seguridad (no sólo incidencia oficial)",
            "Comportamientos evitativos — impacto en tráfico peatonal",
        ],
        applies_to_sectors=[],
        access="open-csv",
        licence="Libre uso",
    ),

    # -------------------------------------------------------------------
    # CONSUMER DEMAND SIGNALS
    # -------------------------------------------------------------------
    DataSource(
        key="google_places",
        name="Google Places — Reviews, rating, horarios",
        provider="Google",
        url="https://developers.google.com/maps/documentation/places",
        granularity="POI",
        update_freq="Continua",
        unlocks=[
            "Foot-traffic proxy vía 'popular times'",
            "Rating y número de reviews — calidad percibida",
            "Horarios reales (vs. declarados en DENUE)",
            "Ticket promedio estimado ($, $$, $$$, $$$$)",
            "Fotos y categorización semántica adicional",
        ],
        applies_to_sectors=["restaurant_casual", "restaurant_premium", "cafe_specialty", "bar_cantina", "gimnasio"],
        access="open-api",
        licence="API de pago — $17 / 1000 requests",
        notes="Complemento crítico — convierte estimaciones en señales directas de demanda.",
    ),
    DataSource(
        key="google_trends",
        name="Google Trends — Búsquedas geolocalizadas",
        provider="Google",
        url="https://trends.google.com/trends",
        granularity="MUN",
        update_freq="Diaria",
        unlocks=[
            "Interés relativo por categoría ('sushi', 'gym', 'renta depa')",
            "Estacionalidad de búsquedas por zona metropolitana",
            "Tendencias emergentes antes que aparezcan en DENUE",
        ],
        applies_to_sectors=[],
        access="open-api",
        licence="Libre uso con rate limit",
    ),
    DataSource(
        key="antad",
        name="ANTAD — Indicadores de ventas del retail autoservicio",
        provider="ANTAD",
        url="https://www.antad.net/",
        granularity="EDO",
        update_freq="Mensual",
        unlocks=[
            "Ventas Mismas Tiendas (SSS) por región",
            "Crecimiento del retail moderno — presión competitiva para abarrotes",
        ],
        applies_to_sectors=["abarrotes", "ropa_boutique"],
        access="paywall",
        licence="Membresía",
    ),

    # -------------------------------------------------------------------
    # REGULATORY & TAX
    # -------------------------------------------------------------------
    DataSource(
        key="sat_padron",
        name="SAT — Padrón de contribuyentes",
        provider="SAT",
        url="https://www.sat.gob.mx/",
        granularity="NAC",
        update_freq="Continua",
        unlocks=[
            "Actividad económica declarada (vs. actividad real en DENUE)",
            "Cruce para detectar negocios formales vs informales",
        ],
        applies_to_sectors=[],
        access="manual-request",
        licence="Datos agregados — solicitud vía transparencia",
    ),

    # -------------------------------------------------------------------
    # REMOTE SENSING
    # -------------------------------------------------------------------
    DataSource(
        key="ntl_viirs",
        name="NASA VIIRS — Luces nocturnas",
        provider="NOAA / NASA",
        url="https://eogdata.mines.edu/products/vnl/",
        granularity="AGEB",
        update_freq="Mensual",
        unlocks=[
            "Proxy de actividad económica nocturna",
            "Detección de zonas comerciales activas vs. durmientes",
            "Crecimiento económico año sobre año",
        ],
        applies_to_sectors=["bar_cantina", "restaurant_premium", "cafe_specialty"],
        access="open-api",
        licence="Libre uso",
    ),
    DataSource(
        key="meta_footprints",
        name="Meta — Edificaciones de alta resolución",
        provider="Meta / Humanitarian Data",
        url="https://github.com/facebookresearch/data_for_good_at_meta",
        granularity="MZA",
        update_freq="Anual",
        unlocks=[
            "Densidad de edificaciones por manzana",
            "Detección de nuevos desarrollos habitacionales / comerciales",
        ],
        applies_to_sectors=["vivienda_renta", "abarrotes"],
        access="open-csv",
        licence="CC-BY",
    ),
]


def all_sources() -> list[dict]:
    return [asdict(s) for s in CATALOG]


def sources_for_sector(sector_key: str) -> list[dict]:
    return [
        asdict(s) for s in CATALOG
        if not s.applies_to_sectors or sector_key in s.applies_to_sectors
    ]


def sources_by_access(access: str) -> list[dict]:
    return [asdict(s) for s in CATALOG if s.access == access]


def open_and_free() -> list[dict]:
    """Sources immediately usable without a paid plan."""
    return [asdict(s) for s in CATALOG if s.access in ("open-csv", "open-api")]
