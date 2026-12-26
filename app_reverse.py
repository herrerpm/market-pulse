"""
MarketPulse — Reverse Analysis Mode
====================================

"Given a location, what's the best business to open there?"

This module implements the second core product flow of MarketPulse.
It is imported by app.py and renders inside the same Streamlit page
when the user selects the reverse analysis mode.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import folium
from folium.plugins import HeatMap
from streamlit_folium import st_folium

from engine.data_loader import GDL_METRO_MUNIS
from engine.scoring_model import (
    BUSINESS_TYPES,
    rank_businesses_for_zone,
)


# ---------------------------------------------------------------------------
# Sector label mapping (SCIAN 2-digit → human-readable)
# ---------------------------------------------------------------------------
_SECTOR_LABELS = {
    "72": "🍽️ Gastronomía",
    "46": "🛒 Comercio",
    "81": "✂️ Servicios",
    "62": "🏥 Salud",
    "71": "🎭 Entretenimiento",
    "54": "💼 Profesional",
}

_SECTOR_COLORS = {
    "72": "#f97316",
    "46": "#3b82f6",
    "81": "#8b5cf6",
    "62": "#ef4444",
    "71": "#ec4899",
    "54": "#14b8a6",
}


def render_best_business_mode(df_all: pd.DataFrame, zone_features: pd.DataFrame):
    """Render the complete 'Best Business for a Location' analysis mode."""

    # -------------------------------------------------------------------
    # Sidebar: Location selector
    # -------------------------------------------------------------------
    st.sidebar.markdown("## 📍 Selecciona una Ubicación")

    # Municipality selector
    muni_list = sorted(zone_features["muni"].unique())
    selected_muni = st.sidebar.selectbox(
        "Municipio",
        muni_list,
        index=muni_list.index("Guadalajara") if "Guadalajara" in muni_list else 0,
    )

    # Colonia selector (filtered by municipality)
    muni_zones = zone_features[zone_features["muni"] == selected_muni]
    colonias = sorted(muni_zones["colonia"].dropna().unique())
    if not colonias:
        st.error("No hay colonias disponibles para este municipio.")
        return

    selected_colonia = st.sidebar.selectbox(
        "Colonia / Zona",
        colonias,
        index=0,
        help="Selecciona la colonia donde quieres evaluar oportunidades de negocio",
    )

    # Show zone info preview
    zone_preview = muni_zones[muni_zones["colonia"] == selected_colonia].iloc[0]
    st.sidebar.caption(
        f"C.P. {zone_preview['cod_postal']} · "
        f"{int(zone_preview['total_businesses'])} negocios registrados"
    )

    st.sidebar.markdown("---")
    st.sidebar.markdown("## ⚖️ Ponderación del Modelo")

    w_isc = st.sidebar.slider(
        "Peso: Baja Competencia (ISC)",
        min_value=0.0, max_value=1.0, value=0.40, step=0.05,
        help="Mayor peso = prioriza giros con menos competencia en la zona",
    )
    w_iad = st.sidebar.slider(
        "Peso: Afinidad Demográfica (IAD)",
        min_value=0.0, max_value=1.0, value=0.35, step=0.05,
        help="Mayor peso = prioriza giros cuyo perfil demográfico coincide con la zona",
    )
    w_income = st.sidebar.slider(
        "Peso: Nivel de Ingresos",
        min_value=0.0, max_value=1.0, value=0.25, step=0.05,
        help="Mayor peso = prioriza giros que coinciden con el poder adquisitivo de la zona",
    )

    # Normalize
    w_total = w_isc + w_iad + w_income
    if w_total > 0:
        w_isc /= w_total
        w_iad /= w_total
        w_income /= w_total

    st.sidebar.markdown("---")
    st.sidebar.markdown("## 🔧 Configuración")

    radius_km = st.sidebar.slider(
        "Radio de análisis (km)",
        min_value=0.5, max_value=5.0, value=1.5, step=0.5,
        help="Radio en kilómetros para buscar competidores y negocios complementarios",
    )

    # -------------------------------------------------------------------
    # Run reverse analysis
    # -------------------------------------------------------------------
    @st.cache_data(show_spinner="Evaluando oportunidades de negocio...")
    def run_reverse(_zones_hash, _df_hash, colonia, muni, wi, wa, winc, radius):
        return rank_businesses_for_zone(
            zone_features, df_all,
            zone_colonia=colonia,
            zone_muni=muni,
            w_isc=wi, w_iad=wa, w_income=winc,
            radius_km=radius,
        )

    results = run_reverse(
        len(zone_features), len(df_all),
        selected_colonia, selected_muni,
        w_isc, w_iad, w_income, radius_km,
    )

    zone_info = results["zone_info"]
    ranked_biz = results["ranked_businesses"]
    nearby_sector_dist = results["nearby_sector_distribution"]

    # -------------------------------------------------------------------
    # Header
    # -------------------------------------------------------------------
    st.markdown('<div class="main-header">MarketPulse</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-header">'
        f'Análisis de oportunidad de negocio · <b>{selected_colonia}</b>, {selected_muni}'
        '</div>',
        unsafe_allow_html=True,
    )

    # -------------------------------------------------------------------
    # KPI Row
    # -------------------------------------------------------------------
    col1, col2, col3, col4 = st.columns(4)

    best_biz = ranked_biz.iloc[0]
    with col1:
        st.markdown(f"""
        <div class="metric-card">
            <h3>{zone_info['total_businesses']:,}</h3>
            <p>Negocios en la zona</p>
        </div>""", unsafe_allow_html=True)

    with col2:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);">
            <h3>{results['all_nearby_count']:,}</h3>
            <p>Negocios en radio de {radius_km} km</p>
        </div>""", unsafe_allow_html=True)

    with col3:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);">
            <h3>{best_biz['opportunity_score']:.1f}</h3>
            <p>Mejor score de oportunidad</p>
        </div>""", unsafe_allow_html=True)

    with col4:
        st.markdown(f"""
        <div class="metric-card" style="background: linear-gradient(135deg, #43e97b 0%, #38f9d7 100%);">
            <h3>{len(ranked_biz)}</h3>
            <p>Giros evaluados</p>
        </div>""", unsafe_allow_html=True)

    st.markdown("---")

    # -------------------------------------------------------------------
    # Tabs
    # -------------------------------------------------------------------
    tab_ranking, tab_map, tab_analysis, tab_zone, tab_model = st.tabs([
        "🏆 Ranking de Negocios",
        "🗺️ Mapa de la Zona",
        "📊 Análisis de Oportunidad",
        "🏢 Perfil de la Zona",
        "🤖 Modelo ML",
    ])

    # -------------------------------------------------------------------
    # TAB 1: Business Ranking
    # -------------------------------------------------------------------
    with tab_ranking:
        st.subheader(f"Mejores Negocios para: {selected_colonia}, {selected_muni}")
        st.caption(
            "Ranking de giros comerciales ordenados por oportunidad. "
            "Un score alto indica baja competencia, buena afinidad demográfica y "
            "presencia de negocios complementarios."
        )

        # Top 3 highlight cards
        top3_cols = st.columns(3)
        medals = ["🥇", "🥈", "🥉"]
        for i, col in enumerate(top3_cols):
            if i < len(ranked_biz):
                biz = ranked_biz.iloc[i]
                sector_label = _SECTOR_LABELS.get(biz["sector_2d"], "Otro")
                with col:
                    st.markdown(f"""
                    <div style="
                        background: white;
                        border: 2px solid {'#FFD700' if i == 0 else '#C0C0C0' if i == 1 else '#CD7F32'};
                        border-radius: 12px;
                        padding: 1.2rem;
                        text-align: center;
                        min-height: 200px;
                    ">
                        <div style="font-size: 2rem;">{medals[i]}</div>
                        <h4 style="margin: 0.5rem 0; color: #1B2A4A; font-size: 1rem;">
                            {biz['business_type']}
                        </h4>
                        <div style="font-size: 1.8rem; font-weight: 700; color: #667eea;">
                            {biz['opportunity_score']:.1f}
                        </div>
                        <div style="font-size: 0.85rem; color: #6B7280; margin-top: 0.3rem;">
                            {sector_label}
                        </div>
                        <div style="font-size: 0.75rem; color: #9CA3AF; margin-top: 0.3rem;">
                            {biz['nearby_competitors']} comp. · {biz['nearby_complementary']} compl.
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

        st.markdown("")

        # Full ranking table
        display_df = ranked_biz[[
            "business_type", "opportunity_score", "isc", "iad",
            "income_fit", "nearby_competitors", "nearby_complementary",
            "demand_gap", "sector_2d",
        ]].copy()
        display_df["sector_label"] = display_df["sector_2d"].map(_SECTOR_LABELS).fillna("Otro")
        display_df = display_df.drop(columns=["sector_2d"])
        display_df.columns = [
            "Giro de Negocio", "Score Oportunidad", "ISC (Saturación)",
            "IAD (Afinidad)", "Ajuste Ingreso", "Competidores Cercanos",
            "Negocios Complementarios", "Brecha de Demanda", "Sector",
        ]
        display_df = display_df.reset_index(drop=True)
        display_df.index = display_df.index + 1

        st.dataframe(
            display_df.style.format({
                "Score Oportunidad": "{:.1f}",
                "ISC (Saturación)": "{:.3f}",
                "IAD (Afinidad)": "{:.3f}",
                "Ajuste Ingreso": "{:.3f}",
                "Brecha de Demanda": "{:.3f}",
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

        # Score distribution bar chart
        st.subheader("Score de Oportunidad por Giro")
        fig_scores = px.bar(
            ranked_biz.head(15),
            x="opportunity_score",
            y="business_type",
            orientation="h",
            color="sector_2d",
            color_discrete_map=_SECTOR_COLORS,
            labels={
                "opportunity_score": "Score de Oportunidad",
                "business_type": "Tipo de Negocio",
                "sector_2d": "Sector",
            },
        )
        fig_scores.update_layout(
            yaxis=dict(autorange="reversed", categoryorder="total ascending"),
            showlegend=False,
            height=500,
        )
        st.plotly_chart(fig_scores, use_container_width=True)

    # -------------------------------------------------------------------
    # TAB 2: Zone Map
    # -------------------------------------------------------------------
    with tab_map:
        st.subheader("Mapa de la Zona")
        st.caption(
            f"Zona seleccionada: {selected_colonia}, {selected_muni} · "
            f"Radio de análisis: {radius_km} km"
        )

        map_col1, map_col2 = st.columns([3, 1])

        with map_col1:
            z_lat = zone_info["lat"]
            z_lon = zone_info["lon"]

            m = folium.Map(
                location=[z_lat, z_lon],
                zoom_start=15,
                tiles="CartoDB positron",
            )

            # Target zone marker
            folium.Marker(
                location=[z_lat, z_lon],
                icon=folium.Icon(color="red", icon="star", prefix="fa"),
                popup=folium.Popup(
                    f"<b>{selected_colonia}</b><br>"
                    f"Municipio: {selected_muni}<br>"
                    f"Negocios: {zone_info['total_businesses']}",
                    max_width=250,
                ),
            ).add_to(m)

            # Radius circle
            folium.Circle(
                location=[z_lat, z_lon],
                radius=radius_km * 1000,
                color="#667eea",
                fill=True,
                fill_opacity=0.08,
                weight=2,
                dash_array="5 5",
            ).add_to(m)

            # Nearby businesses (sample to avoid overload)
            nearby_df = df_all.dropna(subset=["latitud", "longitud"])
            km_per_deg_lat = 111.0
            km_per_deg_lon = 111.0 * np.cos(np.radians(20.67))
            dx = (nearby_df["longitud"].values - z_lon) * km_per_deg_lon
            dy = (nearby_df["latitud"].values - z_lat) * km_per_deg_lat
            dists = np.sqrt(dx ** 2 + dy ** 2)
            nearby_df = nearby_df.iloc[np.where(dists <= radius_km)[0]]

            sample_n = min(300, len(nearby_df))
            if sample_n > 0:
                for _, row in nearby_df.sample(sample_n, random_state=42).iterrows():
                    folium.CircleMarker(
                        location=[row["latitud"], row["longitud"]],
                        radius=3,
                        color="#3B82F6",
                        fill=True,
                        fill_opacity=0.4,
                        popup=f"{row['nom_estab']}<br><small>{row.get('nombre_act', '')}</small>",
                    ).add_to(m)

            st_folium(m, width=900, height=550, returned_objects=[])

        with map_col2:
            st.markdown("### Top 5 Giros")
            for i, (_, biz) in enumerate(ranked_biz.head(5).iterrows()):
                score = biz["opportunity_score"]
                cls = "score-high" if score >= 70 else "score-med" if score >= 50 else "score-low"
                st.markdown(f"""
                **{i+1}. {biz['business_type']}**
                <span class="score-badge {cls}">{score:.1f}</span>
                <br><small>{biz['nearby_competitors']} comp. · {biz['nearby_complementary']} compl.</small>
                """, unsafe_allow_html=True)
                st.markdown("")

    # -------------------------------------------------------------------
    # TAB 3: Opportunity Analysis
    # -------------------------------------------------------------------
    with tab_analysis:
        st.subheader("📊 Análisis de Oportunidad")
        st.markdown("""
        Desglose de los tres componentes del score de oportunidad por giro:
        - **ISC (Saturación)**: Cuánta competencia hay de ese giro en la zona (menor = mejor)
        - **IAD (Afinidad)**: Qué tan afín es la zona al perfil del negocio
        - **Ajuste de Ingreso**: Si el poder adquisitivo de la zona coincide con el target del negocio
        """)

        # Radar chart for top 5 business types
        st.subheader("Comparativa de los 5 Mejores Giros")
        top5 = ranked_biz.head(5)

        fig_radar = go.Figure()
        for _, biz in top5.iterrows():
            fig_radar.add_trace(go.Scatterpolar(
                r=[
                    1 - biz["isc"],
                    biz["iad"],
                    biz["income_fit"],
                    biz["complementary_score"],
                    biz["demand_gap"],
                ],
                theta=[
                    "Baja Competencia",
                    "Afinidad Demográfica",
                    "Ajuste de Ingreso",
                    "Negocios Complementarios",
                    "Brecha de Demanda",
                ],
                fill="toself",
                name=biz["business_type"],
            ))
        fig_radar.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
            showlegend=True,
            height=500,
        )
        st.plotly_chart(fig_radar, use_container_width=True)

        # ISC comparison
        col_a, col_b = st.columns(2)

        with col_a:
            st.subheader("Competidores por Giro")
            fig_comp = px.bar(
                ranked_biz.sort_values("nearby_competitors", ascending=True).tail(15),
                x="nearby_competitors",
                y="business_type",
                orientation="h",
                color="isc",
                color_continuous_scale="RdYlGn_r",
                labels={
                    "nearby_competitors": f"Competidores en {radius_km} km",
                    "business_type": "Giro",
                    "isc": "ISC",
                },
            )
            fig_comp.update_layout(yaxis=dict(autorange="reversed"), height=500)
            st.plotly_chart(fig_comp, use_container_width=True)

        with col_b:
            st.subheader("Negocios Complementarios por Giro")
            fig_compl = px.bar(
                ranked_biz.sort_values("nearby_complementary", ascending=True).tail(15),
                x="nearby_complementary",
                y="business_type",
                orientation="h",
                color="complementary_score",
                color_continuous_scale="Viridis",
                labels={
                    "nearby_complementary": f"Complementarios en {radius_km} km",
                    "business_type": "Giro",
                    "complementary_score": "Score",
                },
            )
            fig_compl.update_layout(yaxis=dict(autorange="reversed"), height=500)
            st.plotly_chart(fig_compl, use_container_width=True)

        # ISC vs IAD scatter
        st.subheader("ISC vs IAD por Giro")
        fig_scatter = px.scatter(
            ranked_biz,
            x="isc",
            y="iad",
            size="opportunity_score",
            color="sector_2d",
            color_discrete_map=_SECTOR_COLORS,
            text="business_type",
            hover_data={
                "opportunity_score": ":.1f",
                "nearby_competitors": True,
                "nearby_complementary": True,
            },
            labels={
                "isc": "ISC (Saturación) →",
                "iad": "← IAD (Afinidad Demográfica)",
                "sector_2d": "Sector",
            },
        )
        fig_scatter.update_traces(textposition="top center", textfont_size=9)
        fig_scatter.update_layout(height=600)
        fig_scatter.add_annotation(
            x=0.1, y=0.9,
            text="✅ Oportunidad Alta<br>(Baja competencia, Alta afinidad)",
            showarrow=False, font=dict(size=11, color="green"),
            xref="paper", yref="paper",
        )
        fig_scatter.add_annotation(
            x=0.9, y=0.1,
            text="⚠️ Oportunidad Baja<br>(Alta competencia, Baja afinidad)",
            showarrow=False, font=dict(size=11, color="red"),
            xref="paper", yref="paper",
        )
        st.plotly_chart(fig_scatter, use_container_width=True)

    # -------------------------------------------------------------------
    # TAB 4: Zone Profile
    # -------------------------------------------------------------------
    with tab_zone:
        st.subheader(f"🏢 Perfil de la Zona: {selected_colonia}")

        # Zone stats
        prof_col1, prof_col2, prof_col3 = st.columns(3)
        with prof_col1:
            st.metric("Total de Negocios", f"{zone_info['total_businesses']:,}")
            st.metric("Empleados Promedio", f"{zone_info['avg_employees']:.1f}")
        with prof_col2:
            st.metric(
                "Actividad Económica",
                f"{zone_info['economic_activity_score']:.2f}",
            )
            st.metric(
                "Diversidad Comercial",
                f"{zone_info['business_diversity_index']:.2f}",
            )
        with prof_col3:
            st.metric("C.P.", zone_info["cod_postal"])
            st.metric("Negocios Cercanos", f"{results['all_nearby_count']:,}")

        st.markdown("---")

        # Existing sector distribution
        if nearby_sector_dist:
            st.subheader("Distribución de Sectores en la Zona")
            sector_df = pd.DataFrame(
                list(nearby_sector_dist.items()),
                columns=["Sector", "Cantidad"],
            ).sort_values("Cantidad", ascending=False)

            fig_sector = px.pie(
                sector_df,
                values="Cantidad",
                names="Sector",
                color_discrete_sequence=px.colors.qualitative.Set2,
                hole=0.4,
            )
            fig_sector.update_layout(height=400)
            st.plotly_chart(fig_sector, use_container_width=True)

        # Existing activities
        if zone_info["existing_activities"]:
            st.subheader("Actividades Comerciales Existentes")
            act_df = pd.DataFrame(
                list(zone_info["existing_activities"].items()),
                columns=["Actividad", "Cantidad"],
            ).sort_values("Cantidad", ascending=False)

            fig_act = px.bar(
                act_df.head(15),
                x="Cantidad",
                y="Actividad",
                orientation="h",
                color_discrete_sequence=["#667eea"],
            )
            fig_act.update_layout(
                yaxis=dict(autorange="reversed"),
                height=500,
                showlegend=False,
            )
            st.plotly_chart(fig_act, use_container_width=True)

    # -------------------------------------------------------------------
    # TAB 5: Model Info
    # -------------------------------------------------------------------
    with tab_model:
        st.subheader("🤖 Modelo de Análisis Inverso")
        st.markdown(f"""
        **Análisis Inverso: ¿Qué negocio conviene en esta ubicación?**

        MarketPulse evalúa **{len(ranked_biz)} tipos de negocio** para la zona
        seleccionada usando el siguiente pipeline:

        1. **Detección de Competidores**: Para cada giro, identifica negocios del mismo
           tipo dentro de un radio de {radius_km} km usando códigos SCIAN y búsqueda
           por palabras clave en nombres de establecimientos.

        2. **ISC Inverso (Saturación por Giro)**: Calcula cuánta competencia directa
           tiene cada giro en la zona. Los giros con menos competencia obtienen mayor
           score de oportunidad.

        3. **IAD por Giro (Afinidad)**: Evalúa qué tan bien el perfil de la zona
           coincide con cada tipo de negocio, considerando:
           - Ajuste de nivel de ingreso (30%)
           - Presencia de negocios complementarios (30%)
           - Brecha de demanda no cubierta (20%)
           - Densidad poblacional y diversidad comercial (20%)

        4. **Ajuste de Ingreso**: Compara el nivel económico de la zona con el
           target de ingreso de cada tipo de negocio (bajo, medio, medio-alto, alto).

        5. **Score Compuesto**: Combinación ponderada ajustable:
        """)

        # Model weights visualization
        st.subheader("Ponderación actual del modelo")
        fig_weights = go.Figure(go.Pie(
            labels=[
                "Baja Competencia (1-ISC)",
                "Afinidad Demográfica (IAD)",
                "Ajuste de Ingreso",
            ],
            values=[w_isc, w_iad, w_income],
            marker=dict(colors=["#f5576c", "#43e97b", "#f093fb"]),
            hole=0.4,
        ))
        fig_weights.update_layout(height=300, margin=dict(t=20, b=20))
        st.plotly_chart(fig_weights, use_container_width=True)

        # Formula
        st.latex(
            r"\text{Score}_b = w_{ISC} \cdot (1 - ISC_b) "
            r"+ w_{IAD} \cdot IAD_b "
            r"+ w_{Income} \cdot \text{IncomeFit}_b"
        )

        st.markdown("""
        Donde:
        - $ISC_b$ = Índice de saturación del giro $b$ en la zona (log-normalizado)
        - $IAD_b$ = Afinidad demográfica de la zona para el giro $b$
        - $\\text{IncomeFit}_b$ = Qué tan bien el ingreso de la zona coincide con el target del giro

        El score final se normaliza a escala 0-100 usando Min-Max Scaling.
        """)

        # Demand gap explanation
        st.subheader("Brecha de Demanda (Demand Gap)")
        st.markdown("""
        La **brecha de demanda** es un indicador que detecta oportunidades no cubiertas:

        $$\\text{DemandGap}_b = \\text{ComplementaryScore}_b \\times (1 - ISC_b)$$

        Un valor alto indica que hay negocios complementarios que generarían tráfico
        para el giro $b$, pero ese giro aún no tiene presencia significativa en la zona.
        Esto señala una demanda potencial insatisfecha.
        """)

    # -------------------------------------------------------------------
    # Footer
    # -------------------------------------------------------------------
    st.markdown("---")
    st.markdown(
        "<center><small>MarketPulse v1.0 PoC · Datos: INEGI DENUE 2024 · "
        "Área Metropolitana de Guadalajara, Jalisco</small></center>",
        unsafe_allow_html=True,
    )
