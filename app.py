"""
MarketPulse - Interactive Location Intelligence Dashboard
Streamlit app for finding optimal business locations in Guadalajara Metropolitan Area.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import folium
from folium.plugins import HeatMap
from streamlit_folium import st_folium
from pathlib import Path
import time

from engine.data_loader import load_denue, build_zone_features, GDL_METRO_MUNIS, ensure_denue_csv
from engine.scoring_model import (
    BUSINESS_TYPES,
    rank_zones,
    find_competitors,
    list_zones,
    rank_businesses_for_zone,
)

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="MarketPulse - Guadalajara",
    page_icon="📍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1B2A4A;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #6B7280;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1.2rem;
        border-radius: 12px;
        color: white;
        text-align: center;
    }
    .metric-card h3 {
        margin: 0;
        font-size: 2rem;
        font-weight: 700;
    }
    .metric-card p {
        margin: 0.3rem 0 0 0;
        font-size: 0.85rem;
        opacity: 0.9;
    }
    .score-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: 600;
        font-size: 0.9rem;
    }
    .score-high { background: #D1FAE5; color: #065F46; }
    .score-med  { background: #FEF3C7; color: #92400E; }
    .score-low  { background: #FEE2E2; color: #991B1B; }
    div[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1B2A4A 0%, #2D3E5F 100%);
    }
    div[data-testid="stSidebar"] * {
        color: white !important;
    }
    div[data-testid="stSidebar"] .stSelectbox label,
    div[data-testid="stSidebar"] .stSlider label,
    div[data-testid="stSidebar"] .stTextInput label {
        color: #CBD5E1 !important;
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Data loading (cached)
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Cargando datos DENUE de Jalisco...")
def load_data():
    csv_path = ensure_denue_csv(Path(__file__).parent)
    df = load_denue(csv_path, metro_only=True)
    zones = build_zone_features(df)
    return df, zones


df_all, zone_features = load_data()


# ---------------------------------------------------------------------------
# Sidebar - Analysis Mode Selection
# ---------------------------------------------------------------------------
st.sidebar.markdown("## 🎯 Modo de Análisis")

analysis_mode = st.sidebar.radio(
    "¿Qué quieres descubrir?",
    ["🔍 Mejor ubicación para un negocio", "📍 Mejor negocio para una ubicación"],
    index=0,
    help="Elige si quieres encontrar la mejor zona para tu negocio, o qué negocio conviene abrir en una zona.",
)

st.sidebar.markdown("---")

# ===========================================================================
# MODE 2: Best Business for a Location
# ===========================================================================
if analysis_mode == "📍 Mejor negocio para una ubicación":
    from app_reverse import render_best_business_mode
    render_best_business_mode(df_all, zone_features)
    st.stop()

# ===========================================================================
# MODE 1: Best Location for a Business (original — unchanged below)
# ===========================================================================
st.sidebar.markdown("## 🏢 Perfil del Negocio")

# Group business types by category for better UX
_food_types = [k for k in BUSINESS_TYPES if BUSINESS_TYPES[k]["sector_2d"] == "72"]
_retail_types = [k for k in BUSINESS_TYPES if BUSINESS_TYPES[k]["sector_2d"] == "46"]
_service_types = [k for k in BUSINESS_TYPES if BUSINESS_TYPES[k]["sector_2d"] not in ("72", "46") and k != "Negocio Personalizado"]
_bt_ordered = _food_types + _retail_types + _service_types + ["Negocio Personalizado"]

business_type = st.sidebar.selectbox(
    "Tipo de negocio",
    _bt_ordered,
    index=0,
    help="Categorías basadas en códigos SCIAN 6-dígitos del DENUE",
)

# Show the SCIAN codes being used
_btype_info = BUSINESS_TYPES[business_type]
if _btype_info["scian_codes"]:
    st.sidebar.caption(f"SCIAN: {', '.join(_btype_info['scian_codes'])}")

# Custom business fields
custom_keywords = []
custom_scian = None
if business_type == "Negocio Personalizado":
    st.sidebar.markdown("---")
    st.sidebar.markdown("### Configuración personalizada")
    kw_input = st.sidebar.text_input(
        "Palabras clave (separadas por coma)",
        placeholder="ej: sushi, japonés, ramen",
    )
    if kw_input:
        custom_keywords = [k.strip() for k in kw_input.split(",") if k.strip()]
    custom_scian = st.sidebar.text_input(
        "Código SCIAN (opcional)",
        placeholder="ej: 722511",
    )

st.sidebar.markdown("---")
st.sidebar.markdown("## ⚖️ Ponderación del Modelo")

w_isc = st.sidebar.slider(
    "Peso: Baja Competencia (ISC)",
    min_value=0.0, max_value=1.0, value=0.40, step=0.05,
    help="Mayor peso = prioriza zonas con menos competencia",
)
w_iad = st.sidebar.slider(
    "Peso: Afinidad Demográfica (IAD)",
    min_value=0.0, max_value=1.0, value=0.35, step=0.05,
    help="Mayor peso = prioriza zonas con mejor perfil demográfico",
)
w_income = st.sidebar.slider(
    "Peso: Nivel de Ingresos",
    min_value=0.0, max_value=1.0, value=0.25, step=0.05,
    help="Mayor peso = prioriza zonas con mayor actividad económica",
)

# Normalize weights
w_total = w_isc + w_iad + w_income
if w_total > 0:
    w_isc /= w_total
    w_iad /= w_total
    w_income /= w_total

st.sidebar.markdown("---")
st.sidebar.markdown("## 🔍 Filtros")

selected_munis = st.sidebar.multiselect(
    "Municipios",
    list(GDL_METRO_MUNIS.values()),
    default=["Guadalajara", "Zapopan", "Tlaquepaque"],
)

top_n = st.sidebar.slider("Top N zonas a mostrar", 5, 50, 20)

# Filter zones by selected municipalities
if selected_munis:
    zone_mask = zone_features["muni"].isin(selected_munis)
    filtered_zones = zone_features[zone_mask].copy().reset_index(drop=True)
    filtered_df = df_all[df_all["muni_name"].isin(selected_munis)].copy()
else:
    filtered_zones = zone_features.copy()
    filtered_df = df_all.copy()


# ---------------------------------------------------------------------------
# Run scoring
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Calculando oportunidades...")
def run_analysis(_zones, _df, btype, kws, scian, wi, wa, winc, tn):
    return rank_zones(
        _zones, _df, btype,
        custom_keywords=kws,
        custom_scian=scian,
        w_isc=wi, w_iad=wa, w_income=winc,
        top_n=tn,
    )


results = run_analysis(
    filtered_zones, filtered_df, business_type,
    custom_keywords or None,
    custom_scian or None,
    w_isc, w_iad, w_income, top_n,
)

ranked = results["ranked_zones"]
all_zones = results["all_zones"]
competitors = results["competitors"]
feat_imp = results["feature_importance"]


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.markdown('<div class="main-header">MarketPulse</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-header">Inteligencia de ubicación para negocios en el Área Metropolitana de Guadalajara</div>',
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# KPI Row
# ---------------------------------------------------------------------------
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown(f"""
    <div class="metric-card">
        <h3>{len(filtered_df):,}</h3>
        <p>Negocios en la zona</p>
    </div>""", unsafe_allow_html=True)

with col2:
    st.markdown(f"""
    <div class="metric-card" style="background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);">
        <h3>{len(competitors):,}</h3>
        <p>Competidores identificados</p>
    </div>""", unsafe_allow_html=True)

with col3:
    avg_score = ranked["opportunity_score"].mean()
    st.markdown(f"""
    <div class="metric-card" style="background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);">
        <h3>{avg_score:.1f}</h3>
        <p>Score promedio (Top {top_n})</p>
    </div>""", unsafe_allow_html=True)

with col4:
    st.markdown(f"""
    <div class="metric-card" style="background: linear-gradient(135deg, #43e97b 0%, #38f9d7 100%);">
        <h3>{len(filtered_zones):,}</h3>
        <p>Zonas analizadas (AGEB)</p>
    </div>""", unsafe_allow_html=True)

st.markdown("---")

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
tab_map, tab_ranking, tab_analysis, tab_demo, tab_model = st.tabs([
    "🗺️ Mapa de Calor",
    "🏆 Ranking de Zonas",
    "📊 Análisis de Competencia (ISC)",
    "👥 Análisis Demográfico (IAD)",
    "🤖 Modelo ML",
])

# ---------------------------------------------------------------------------
# TAB 1: Heatmap
# ---------------------------------------------------------------------------
with tab_map:
    st.subheader("Mapa de Oportunidad")
    st.caption("Las zonas en rojo tienen mayor oportunidad. Los marcadores azules son competidores existentes.")

    map_col1, map_col2 = st.columns([3, 1])

    with map_col1:
        # Create folium map centered on Guadalajara
        m = folium.Map(
            location=[20.6736, -103.3444],
            zoom_start=12,
            tiles="CartoDB positron",
        )

        # Heatmap layer from opportunity scores
        heat_data = list(zip(
            all_zones["lat_center"].values,
            all_zones["lon_center"].values,
            all_zones["opportunity_score"].values,
        ))
        HeatMap(
            heat_data,
            radius=18,
            blur=22,
            max_zoom=15,
            gradient={0.2: "blue", 0.4: "cyan", 0.6: "lime", 0.8: "yellow", 1.0: "red"},
        ).add_to(m)

        # Add top zones as markers
        for _, row in ranked.head(10).iterrows():
            score = row["opportunity_score"]
            color = "green" if score >= 70 else "orange" if score >= 50 else "red"
            folium.CircleMarker(
                location=[row["lat_center"], row["lon_center"]],
                radius=8,
                color=color,
                fill=True,
                fill_opacity=0.8,
                popup=folium.Popup(
                    f"<b>{row['colonia']}</b><br>"
                    f"Municipio: {row['muni']}<br>"
                    f"Score: {score:.1f}<br>"
                    f"ISC: {row['isc']:.2f}<br>"
                    f"IAD: {row['iad']:.2f}<br>"
                    f"Competidores: {int(row['n_competitors'])}",
                    max_width=250,
                ),
            ).add_to(m)

        # Add competitor markers (sample to avoid overload)
        comp_sample = competitors.sample(min(500, len(competitors)), random_state=42) if len(competitors) > 0 else competitors
        for _, row in comp_sample.iterrows():
            folium.CircleMarker(
                location=[row["latitud"], row["longitud"]],
                radius=3,
                color="#3B82F6",
                fill=True,
                fill_opacity=0.4,
                popup=f"{row['nom_estab']}",
            ).add_to(m)

        st_folium(m, width=900, height=550, returned_objects=[])

    with map_col2:
        st.markdown("### Top 5 Zonas")
        for i, (_, row) in enumerate(ranked.head(5).iterrows()):
            score = row["opportunity_score"]
            cls = "score-high" if score >= 70 else "score-med" if score >= 50 else "score-low"
            st.markdown(f"""
            **{i+1}. {row['colonia']}**
            <span class="score-badge {cls}">{score:.1f}</span>
            <br><small>{row['muni']} · CP {row['cod_postal']} · {int(row['n_competitors'])} comp.</small>
            """, unsafe_allow_html=True)
            st.markdown("")

# ---------------------------------------------------------------------------
# TAB 2: Ranking Table
# ---------------------------------------------------------------------------
with tab_ranking:
    st.subheader(f"🏆 Top {top_n} Zonas para: {business_type}")

    display_df = ranked[[
        "colonia", "muni", "cod_postal", "opportunity_score",
        "isc", "iad", "income_index", "n_competitors", "total_businesses",
    ]].copy()
    display_df.columns = [
        "Colonia", "Municipio", "C.P.", "Score Oportunidad",
        "ISC (Saturación)", "IAD (Afinidad)", "Índice Ingreso",
        "Competidores", "Total Negocios",
    ]
    display_df = display_df.reset_index(drop=True)
    display_df.index = display_df.index + 1

    # Color the score column
    st.dataframe(
        display_df.style.format({
            "Score Oportunidad": "{:.1f}",
            "ISC (Saturación)": "{:.3f}",
            "IAD (Afinidad)": "{:.3f}",
            "Índice Ingreso": "{:.3f}",
        }).background_gradient(
            subset=["Score Oportunidad"],
            cmap="RdYlGn",
            vmin=0, vmax=100,
        ).background_gradient(
            subset=["ISC (Saturación)"],
            cmap="RdYlGn_r",
            vmin=0, vmax=1,
        ),
        width="stretch",
        height=600,
    )

    # Score distribution
    st.subheader("Distribución de Scores")
    fig_hist = px.histogram(
        all_zones,
        x="opportunity_score",
        nbins=40,
        color_discrete_sequence=["#667eea"],
        labels={"opportunity_score": "Score de Oportunidad"},
    )
    fig_hist.update_layout(
        xaxis_title="Score de Oportunidad",
        yaxis_title="Número de Zonas",
        showlegend=False,
    )
    st.plotly_chart(fig_hist, use_container_width=True)

# ---------------------------------------------------------------------------
# TAB 3: Competition Analysis (ISC)
# ---------------------------------------------------------------------------
with tab_analysis:
    st.subheader("📊 Índice de Saturación Comercial (ISC)")
    st.markdown("""
    El ISC mide qué tan saturada está una zona con negocios similares al tuyo.
    - **ISC cercano a 0** = Poca competencia (oportunidad)
    - **ISC cercano a 1** = Alta competencia (saturación)
    """)

    col_a, col_b = st.columns(2)

    with col_a:
        # ISC distribution
        fig_isc = px.histogram(
            all_zones, x="isc", nbins=30,
            color_discrete_sequence=["#f5576c"],
            labels={"isc": "ISC"},
            title="Distribución del ISC",
        )
        st.plotly_chart(fig_isc, use_container_width=True)

    with col_b:
        # Competitors by municipality
        if len(competitors) > 0:
            comp_by_muni = competitors.groupby("muni_name").size().reset_index(name="count")
            comp_by_muni = comp_by_muni.sort_values("count", ascending=True)
            fig_comp = px.bar(
                comp_by_muni, x="count", y="muni_name",
                orientation="h",
                color_discrete_sequence=["#4facfe"],
                labels={"count": "Competidores", "muni_name": "Municipio"},
                title="Competidores por Municipio",
            )
            st.plotly_chart(fig_comp, use_container_width=True)
        else:
            st.info("No se encontraron competidores para este tipo de negocio.")

    # ISC scatter on map
    st.subheader("ISC por Zona (Scatter geográfico)")
    fig_scatter = px.scatter_mapbox(
        all_zones,
        lat="lat_center",
        lon="lon_center",
        color="isc",
        size="n_competitors",
        size_max=15,
        color_continuous_scale="RdYlGn_r",
        hover_name="colonia",
        hover_data={"muni": True, "isc": ":.3f", "n_competitors": True, "total_businesses": True},
        mapbox_style="carto-positron",
        zoom=11,
        center={"lat": 20.6736, "lon": -103.3444},
        title="Saturación Comercial por Zona",
        height=500,
    )
    st.plotly_chart(fig_scatter, use_container_width=True)

    # Top competitors table
    if len(competitors) > 0:
        st.subheader("Muestra de Competidores Identificados")
        comp_display = competitors[["nom_estab", "nombre_act", "muni_name", "nomb_asent", "per_ocu"]].head(50)
        comp_display.columns = ["Nombre", "Actividad", "Municipio", "Colonia", "Personal"]
        st.dataframe(comp_display, width="stretch")


# ---------------------------------------------------------------------------
# TAB 4: Demographic Analysis (IAD)
# ---------------------------------------------------------------------------
with tab_demo:
    st.subheader("👥 Índice de Afinidad Demográfica (IAD)")
    st.markdown("""
    El IAD estima qué tan bien se ajusta el perfil de una zona al tipo de negocio seleccionado.
    Utiliza proxies derivados de los datos DENUE:
    - **Actividad económica** como proxy de nivel de ingresos
    - **Densidad de negocios** como proxy de densidad poblacional
    - **Diversidad comercial** como indicador de urbanización
    - **Negocios complementarios** que generan tráfico afín
    """)

    col_d1, col_d2 = st.columns(2)

    with col_d1:
        # IAD distribution
        fig_iad = px.histogram(
            all_zones, x="iad", nbins=30,
            color_discrete_sequence=["#43e97b"],
            labels={"iad": "IAD"},
            title="Distribución del IAD",
        )
        st.plotly_chart(fig_iad, use_container_width=True)

    with col_d2:
        # Income index distribution
        fig_inc = px.histogram(
            all_zones, x="income_index", nbins=30,
            color_discrete_sequence=["#f093fb"],
            labels={"income_index": "Índice de Ingreso"},
            title="Distribución del Índice de Ingreso",
        )
        st.plotly_chart(fig_inc, use_container_width=True)

    # IAD scatter map
    st.subheader("Afinidad Demográfica por Zona")
    fig_iad_map = px.scatter_mapbox(
        all_zones,
        lat="lat_center",
        lon="lon_center",
        color="iad",
        size="total_businesses",
        size_max=15,
        color_continuous_scale="Viridis",
        hover_name="colonia",
        hover_data={"muni": True, "iad": ":.3f", "income_index": ":.3f", "total_businesses": True},
        mapbox_style="carto-positron",
        zoom=11,
        center={"lat": 20.6736, "lon": -103.3444},
        title="Afinidad Demográfica (IAD) por Zona",
        height=500,
    )
    st.plotly_chart(fig_iad_map, use_container_width=True)

    # Sector distribution per municipality
    st.subheader("Distribución de Sectores por Municipio")
    sector_muni = filtered_df.groupby(["muni_name", "sector_name"]).size().reset_index(name="count")
    top_sectors = sector_muni.groupby("sector_name")["count"].sum().nlargest(8).index
    sector_muni_filtered = sector_muni[sector_muni["sector_name"].isin(top_sectors)]

    fig_sector = px.bar(
        sector_muni_filtered,
        x="muni_name", y="count", color="sector_name",
        barmode="group",
        labels={"count": "Negocios", "muni_name": "Municipio", "sector_name": "Sector"},
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig_sector.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02))
    st.plotly_chart(fig_sector, use_container_width=True)


# ---------------------------------------------------------------------------
# TAB 5: ML Model Info
# ---------------------------------------------------------------------------
with tab_model:
    st.subheader("🤖 Modelo de Machine Learning")
    st.markdown("""
    MarketPulse utiliza un pipeline de ML para calcular el score de oportunidad:

    1. **Feature Engineering**: Extracción de características por zona AGEB a partir de datos DENUE
    2. **ISC (Saturación Comercial)**: Densidad de competidores con análisis de radio espacial
    3. **IAD (Afinidad Demográfica)**: Score compuesto de proxies demográficos
    4. **Índice de Ingreso**: Proxy de capacidad económica de la zona
    5. **Score Compuesto**: Combinación ponderada ajustable por el usuario
    6. **Gradient Boosting Regressor**: Modelo entrenado para capturar relaciones no lineales
    """)

    col_m1, col_m2 = st.columns(2)

    with col_m1:
        st.markdown("### Importancia de Features")
        fig_feat = px.bar(
            feat_imp.head(10),
            x="importance", y="feature",
            orientation="h",
            color="importance",
            color_continuous_scale="Viridis",
            labels={"importance": "Importancia", "feature": "Feature"},
        )
        fig_feat.update_layout(showlegend=False, yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig_feat, use_container_width=True)

    with col_m2:
        st.markdown("### Clustering de Zonas (K-Means)")
        fig_cluster = px.scatter_mapbox(
            all_zones,
            lat="lat_center",
            lon="lon_center",
            color="cluster",
            color_continuous_scale="Viridis",
            hover_name="colonia",
            hover_data={"muni": True, "opportunity_score": ":.1f"},
            mapbox_style="carto-positron",
            zoom=11,
            center={"lat": 20.6736, "lon": -103.3444},
            height=400,
        )
        st.plotly_chart(fig_cluster, use_container_width=True)

    # Model weights visualization
    st.subheader("Ponderación actual del modelo")
    fig_weights = go.Figure(go.Pie(
        labels=["Baja Competencia (1-ISC)", "Afinidad Demográfica (IAD)", "Nivel de Ingreso"],
        values=[w_isc, w_iad, w_income],
        marker=dict(colors=["#f5576c", "#43e97b", "#f093fb"]),
        hole=0.4,
    ))
    fig_weights.update_layout(height=300, margin=dict(t=20, b=20))
    st.plotly_chart(fig_weights, use_container_width=True)

    # ISC vs IAD scatter
    st.subheader("ISC vs IAD por Zona")
    fig_isc_iad = px.scatter(
        all_zones,
        x="isc", y="iad",
        color="opportunity_score",
        size="total_businesses",
        size_max=12,
        color_continuous_scale="RdYlGn",
        hover_name="colonia",
        hover_data={"muni": True, "opportunity_score": ":.1f"},
        labels={
            "isc": "ISC (Saturación) →",
            "iad": "← IAD (Afinidad Demográfica)",
            "opportunity_score": "Score",
        },
    )
    fig_isc_iad.add_annotation(
        x=0.1, y=0.9, text="✅ Zona Ideal<br>(Baja competencia, Alta afinidad)",
        showarrow=False, font=dict(size=12, color="green"),
        xref="paper", yref="paper",
    )
    fig_isc_iad.add_annotation(
        x=0.9, y=0.1, text="⚠️ Zona Riesgosa<br>(Alta competencia, Baja afinidad)",
        showarrow=False, font=dict(size=12, color="red"),
        xref="paper", yref="paper",
    )
    st.plotly_chart(fig_isc_iad, use_container_width=True)


# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.markdown("---")
st.markdown(
    "<center><small>MarketPulse v1.0 PoC · Datos: INEGI DENUE 2024 · "
    "Área Metropolitana de Guadalajara, Jalisco</small></center>",
    unsafe_allow_html=True,
)
