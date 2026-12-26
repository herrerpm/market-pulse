# MarketPulse — Documentación Técnica del Modelo

## 1. Visión General

MarketPulse es una plataforma de inteligencia de ubicación que ayuda a empresas a identificar las mejores zonas geográficas para establecer un negocio dentro del Área Metropolitana de Guadalajara (AMG). Mediante el análisis de datos del DENUE (Directorio Estadístico Nacional de Unidades Económicas) del INEGI, el sistema evalúa cada zona en función de la competencia existente, el perfil demográfico-económico y la capacidad de ingreso, generando un ranking de oportunidad accionable.

### 1.1 Problema que resuelve

Abrir un negocio en una ubicación subóptima es una de las principales causas de fracaso comercial. MarketPulse aborda tres preguntas críticas:

1. **¿Dónde hay poca competencia?** — Identificar zonas con baja saturación de negocios similares.
2. **¿Dónde está mi cliente ideal?** — Encontrar zonas cuyo perfil demográfico se alinea con el negocio objetivo.
3. **¿Dónde hay capacidad de gasto?** — Detectar zonas con actividad económica suficiente para sostener el negocio.

### 1.2 Alcance del PoC

| Dimensión | Detalle |
|-----------|---------|
| **Geografía** | Área Metropolitana de Guadalajara (8 municipios) |
| **Fuente de datos** | INEGI DENUE 2024 (Jalisco) |
| **Unidad de análisis** | Zona AGEB (Área Geoestadística Básica) |
| **Negocios analizados** | ~225,000 unidades económicas |
| **Zonas evaluadas** | ~1,900 AGEBs |
| **Tipos de negocio** | 12 predefinidos + personalizado |

---

## 2. Datos

### 2.1 Fuente: DENUE (INEGI)

El Directorio Estadístico Nacional de Unidades Económicas contiene el registro de todos los establecimientos económicos activos en México. Para este proyecto se utiliza el archivo correspondiente al estado de Jalisco (clave 14), que contiene **~399,000 registros** de los cuales **~225,000** pertenecen al AMG.

### 2.2 Variables utilizadas

| Variable | Tipo | Descripción | Uso en el modelo |
|----------|------|-------------|------------------|
| `id` | Identificador | Clave única del establecimiento | Conteo de negocios |
| `codigo_act` | Categórica | Código SCIAN de 6 dígitos | Clasificación sectorial, detección de competidores |
| `nombre_act` | Texto | Descripción de la actividad económica | Búsqueda por keywords |
| `nom_estab` | Texto | Nombre comercial del establecimiento | Búsqueda por keywords |
| `per_ocu` | Ordinal | Rango de personal ocupado (7 categorías) | Proxy de tamaño económico |
| `cve_mun` | Categórica | Clave del municipio | Filtrado geográfico |
| `ageb` | Categórica | Clave del AGEB | Definición de zonas |
| `nomb_asent` | Texto | Nombre de la colonia/asentamiento | Identificación de zona |
| `cod_postal` | Categórica | Código postal | Referencia geográfica |
| `latitud` | Numérica | Coordenada de latitud | Análisis espacial |
| `longitud` | Numérica | Coordenada de longitud | Análisis espacial |
| `tipoUniEco` | Categórica | Tipo de unidad (Fijo/Semifijo) | Filtrado |

### 2.3 Municipios del AMG

| Clave | Municipio | Negocios |
|-------|-----------|----------|
| 039 | Guadalajara | ~96,000 |
| 120 | Zapopan | ~53,000 |
| 098 | Tlaquepaque | ~27,000 |
| 101 | Tonalá | ~20,000 |
| 097 | Tlajomulco de Zúñiga | ~19,000 |
| 070 | El Salto | ~9,000 |
| 044 | Ixtlahuacán de los Membrillos | ~1,300 |
| 051 | Juanacatlán | ~750 |

### 2.4 Clasificación sectorial (SCIAN)

Se utiliza el Sistema de Clasificación Industrial de América del Norte a nivel de 2 dígitos para agrupar los negocios en sectores:

| Código | Sector |
|--------|--------|
| 46 | Comercio al por menor |
| 72 | Alojamiento y Alimentos |
| 81 | Otros servicios |
| 31-33 | Manufactura |
| 62 | Salud |
| 54 | Servicios profesionales |
| 61 | Educación |
| 71 | Entretenimiento |
| 52 | Servicios financieros |
| 56 | Servicios de apoyo |

---

## 3. Ingeniería de Features

### 3.1 Definición de zona

Cada zona corresponde a un **AGEB** (Área Geoestadística Básica), la unidad mínima del Marco Geoestadístico Nacional del INEGI. Se identifica mediante la concatenación `cve_mun + ageb`, generando un `zone_id` único.

### 3.2 Features por zona

Se calculan **18 features** para cada una de las ~1,900 zonas AGEB:

#### Densidad y tamaño
| Feature | Fórmula | Interpretación |
|---------|---------|----------------|
| `total_businesses` | `COUNT(id)` por zona | Densidad de negocios (proxy de población) |
| `total_employees_est` | `SUM(midpoint(per_ocu))` | Empleados estimados totales |
| `avg_employees` | `MEAN(midpoint(per_ocu))` | Tamaño promedio de negocio |

> **Nota:** `per_ocu` se convierte a punto medio numérico: "0 a 5 personas" → 3, "6 a 10" → 8, ..., "251 y más" → 350.

#### Diversidad sectorial
| Feature | Fórmula | Interpretación |
|---------|---------|----------------|
| `n_unique_sectors_2d` | Sectores SCIAN-2D únicos | Diversidad amplia |
| `n_unique_sectors_4d` | Sectores SCIAN-4D únicos | Diversidad granular |
| `n_unique_activities` | Códigos SCIAN-6D únicos | Diversidad máxima |
| `business_diversity_index` | Entropía de Shannon | Equilibrio entre sectores |

#### Composición sectorial
| Feature | Descripción |
|---------|-------------|
| `n_retail` | Negocios de comercio al por menor (SCIAN 46) |
| `n_food` | Negocios de alimentos y alojamiento (SCIAN 72) |
| `n_services` | Servicios profesionales, apoyo y otros (SCIAN 54, 56, 81) |
| `n_health` | Servicios de salud (SCIAN 62) |
| `n_education` | Servicios educativos (SCIAN 61) |
| `n_entertainment` | Entretenimiento y recreación (SCIAN 71) |
| `n_finance` | Servicios financieros (SCIAN 52) |
| `n_manufacturing` | Manufactura (SCIAN 31-33) |

#### Indicadores derivados
| Feature | Fórmula | Interpretación |
|---------|---------|----------------|
| `food_ratio` | `n_food / total_businesses` | Proporción de negocios de alimentos |
| `economic_activity_score` | `total_employees / P95(total_employees)`, capped a 1.0 | Proxy normalizado de actividad económica |
| `business_diversity_index` | $H = -\sum_{i} p_i \ln(p_i)$ | Entropía de Shannon sobre distribución sectorial |

### 3.3 Índice de Diversidad (Shannon)

El índice de diversidad de negocios se calcula como la entropía de Shannon sobre la distribución de 8 sectores principales:

$$H = -\sum_{i=1}^{8} p_i \ln(p_i)$$

Donde $p_i$ es la proporción de negocios del sector $i$ en la zona. Un valor alto indica una zona con mezcla equilibrada de sectores (típicamente zonas urbanas consolidadas con alto tráfico peatonal).

---

## 4. Modelo de Scoring

El sistema utiliza tres índices independientes que se combinan en un score compuesto de oportunidad.

### 4.1 ISC — Índice de Saturación Comercial

#### Objetivo
Medir qué tan saturada está una zona con negocios competidores directos. **A menor ISC, mayor oportunidad.**

#### Detección de competidores

Los competidores se identifican mediante dos mecanismos combinados (OR lógico):

1. **Por código SCIAN:** Se define una lista de prefijos SCIAN para cada tipo de negocio. Ejemplo para "Restaurante de Sushi": `722511, 722512, 722513, 722514, 722515, 72251`.
2. **Por keywords:** Se busca en `nombre_act` y `nom_estab` palabras clave relevantes. Ejemplo: `sushi, japonés, japones, japanese`.

#### Cálculo

```
1. Contar competidores en cada zona (n_competitors_zone)
2. Para cada zona, sumar competidores de zonas vecinas dentro de radio R:
   - Convertir coordenadas a km (lat × 111, lon × 111 × cos(20.67°))
   - Calcular matriz de distancias entre centroides de zonas
   - nearby_competitors = SUM(n_competitors) WHERE distance ≤ R
3. ISC_raw = nearby_competitors / (total_businesses + 1)
4. ISC = MinMaxScale(ISC_raw) → [0, 1]
```

| Parámetro | Valor default | Descripción |
|-----------|---------------|-------------|
| `radius_km` | 1.5 km | Radio de búsqueda de competidores cercanos |

#### Interpretación
| ISC | Significado |
|-----|-------------|
| 0.0 - 0.2 | Baja saturación — alta oportunidad |
| 0.2 - 0.5 | Saturación moderada |
| 0.5 - 0.8 | Alta saturación — riesgo competitivo |
| 0.8 - 1.0 | Saturación extrema — evitar |

---

### 4.2 IAD — Índice de Afinidad Demográfica

#### Objetivo
Estimar qué tan bien se ajusta el perfil de una zona al tipo de negocio objetivo. **A mayor IAD, mejor fit demográfico.**

#### Componentes

Dado que el DENUE no contiene datos demográficos directos, se utilizan **proxies** derivados de la actividad económica de cada zona:

| Componente | Peso | Proxy de... | Cálculo |
|------------|------|-------------|---------|
| `income_fit` | 0.25 | Nivel de ingreso | Distancia al target de actividad económica |
| `population_density` | 0.30 | Densidad poblacional | `total_businesses / max(total_businesses)` |
| `diversity_score` | 0.20 | Urbanización | `diversity_index / max(diversity_index)` |
| `complementary_score` | 0.25 | Tráfico afín | Presencia de negocios complementarios |

#### Income Fit

Cada tipo de negocio tiene un nivel de ingreso objetivo (`low-medium`, `medium`, `medium-high`, `high`, `all`). El fit se calcula como:

```
income_fit = 1 - |economic_activity_score - target|
```

Donde `target` varía según el nivel:
- `low-medium` → 0.3
- `medium` → 0.5
- `medium-high` → 0.7
- `high` → economic_activity_score directo
- `all` → 0.5 (neutral)

#### Negocios Complementarios

Cada tipo de negocio define sectores SCIAN que generan tráfico complementario. Por ejemplo:
- **Sushi** → Entretenimiento (71) + Comercio (46): zonas con cines, tiendas y plazas atraen clientes de sushi
- **Gimnasio** → Salud (62) + Comercio (46): zonas con consultorios y tiendas deportivas
- **Cafetería** → Profesional (54) + Educación (61) + Medios (51): zonas con oficinas y universidades

#### Fórmula final

```
IAD = 0.25 × income_fit + 0.30 × population_density + 0.20 × diversity_score + 0.25 × complementary_score
IAD_normalized = MinMaxScale(IAD) → [0, 1]
```

---

### 4.3 Índice de Ingreso

#### Objetivo
Estimar la capacidad económica de la zona independientemente del tipo de negocio.

#### Cálculo

```
income_index = 0.35 × avg_employees_norm
             + 0.25 × n_finance_norm
             + 0.20 × n_services_norm
             + 0.20 × diversity_index_norm
```

Donde cada componente se normaliza con MinMaxScaler a [0, 1].

#### Justificación de los proxies
- **Promedio de empleados:** Zonas con negocios más grandes (más empleados) tienden a tener mayor actividad económica
- **Servicios financieros:** Bancos, casas de cambio y aseguradoras se ubican en zonas de mayor ingreso
- **Servicios profesionales:** Consultorías, despachos legales y contables indican zonas de clase media-alta
- **Diversidad comercial:** Zonas con mayor variedad de negocios tienen ecosistemas económicos más robustos

---

### 4.4 Score de Oportunidad (Variable Objetivo)

#### Fórmula

$$\text{Opportunity Score} = w_1 \times (1 - \text{ISC}) + w_2 \times \text{IAD} + w_3 \times \text{Income Index}$$

| Peso | Default | Descripción |
|------|---------|-------------|
| $w_1$ (ISC) | 0.35 | Importancia de baja competencia |
| $w_2$ (IAD) | 0.35 | Importancia de afinidad demográfica |
| $w_3$ (Income) | 0.30 | Importancia de capacidad de ingreso |

Los pesos son **ajustables por el usuario** desde el sidebar del dashboard. Se normalizan automáticamente para que sumen 1.0.

El score final se escala a **[0, 100]** mediante MinMaxScaler.

#### Interpretación
| Score | Clasificación | Recomendación |
|-------|---------------|---------------|
| 80 - 100 | Excelente | Zona de alta oportunidad — explorar activamente |
| 60 - 80 | Bueno | Zona prometedora — evaluar en campo |
| 40 - 60 | Moderado | Zona con potencial limitado |
| 20 - 40 | Bajo | Zona poco favorable |
| 0 - 20 | Muy bajo | No recomendada |

---

## 5. Modelos de Machine Learning

### 5.1 Gradient Boosting Regressor

Además del scoring por fórmula, se entrena un **Gradient Boosting Regressor** sobre las features de zona para:

1. **Capturar relaciones no lineales** entre features y oportunidad
2. **Proporcionar importancia de features** (feature importance) que informa al usuario qué factores pesan más
3. **Servir como base para predicción** en futuras versiones con datos de éxito real

#### Configuración

| Parámetro | Valor |
|-----------|-------|
| `n_estimators` | 100 |
| `max_depth` | 4 |
| `learning_rate` | 0.1 |
| Features de entrada | 15 (todas las features de zona) |
| Variable objetivo | Opportunity Score compuesto |

#### Features utilizadas

```
total_businesses, avg_employees, n_unique_sectors_2d,
n_unique_activities, n_retail, n_food, n_services,
n_health, n_education, n_entertainment, n_finance,
n_manufacturing, business_diversity_index, food_ratio,
economic_activity_score
```

### 5.2 K-Means Clustering

Se aplica **K-Means (k=5)** para identificar arquetipos de zonas:

| Cluster | Arquetipo típico | Características |
|---------|------------------|-----------------|
| 0 | Zonas residenciales | Baja densidad comercial, pocos sectores |
| 1 | Corredores comerciales | Alta densidad de retail y servicios |
| 2 | Zonas de alimentos | Alta proporción de restaurantes y tiendas |
| 3 | Centros urbanos | Alta diversidad, todos los sectores presentes |
| 4 | Zonas industriales/periféricas | Manufactura dominante, baja diversidad |

> **Nota:** Los clusters se asignan dinámicamente y su interpretación puede variar por ejecución.

---

## 6. Tipos de Negocio Soportados

Cada tipo de negocio se define por un perfil que incluye códigos SCIAN, keywords de búsqueda, demografía objetivo y sectores complementarios:

| Tipo de Negocio | SCIAN | Ingreso Objetivo | Sectores Complementarios |
|-----------------|-------|------------------|--------------------------|
| Restaurante de Sushi | 72251x | Medio-alto | Entretenimiento, Retail |
| Cafetería | 72251x | Medio | Profesional, Educación, Medios |
| Gimnasio | 7139x | Medio-alto | Salud, Retail |
| Farmacia | 46411 | Todos | Salud, Retail |
| Tienda de Abarrotes | 46111 | Bajo-medio | Retail, Alimentos |
| Barbería / Salón | 8121x | Medio | Retail, Alimentos |
| Consultorio Dental | 62121 | Medio-alto | Salud, Financiero |
| Papelería | 46512 | Bajo-medio | Educación, Retail |
| Taquería / Comida Mexicana | 72251 | Bajo-medio | Retail, Entretenimiento |
| Lavandería | 81231 | Medio | Retail, Servicios |
| Veterinaria | 54194 | Medio-alto | Retail, Servicios |
| **Negocio Personalizado** | *Configurable* | *Configurable* | *Configurable* |

---

## 7. Arquitectura de la Aplicación

```
MarketPulse/
├── app.py                          # Dashboard Streamlit (UI principal)
├── engine/
│   ├── __init__.py
│   ├── data_loader.py              # Pipeline de carga y feature engineering
│   └── scoring_model.py            # Modelos ML y scoring
├── denue_inegi_14_.csv             # Datos DENUE Jalisco (~400K registros)
└── denue_diccionario_de_datos.csv  # Diccionario de datos DENUE
```

### 7.1 Pipeline de datos (`data_loader.py`)

```
CSV DENUE (400K registros)
    │
    ▼
load_denue()
    ├── Filtrar al AMG (8 municipios) → 225K registros
    ├── Limpieza: coordenadas, NaN
    ├── Derivar: sector_2d, sector_4d, sector_name, emp_midpoint
    └── Asignar: zone_id = cve_mun + ageb
    │
    ▼
build_zone_features()
    ├── Agregar por zone_id
    ├── Calcular conteos sectoriales
    ├── Calcular entropía de Shannon
    └── Calcular score de actividad económica
    │
    ▼
Zone Features DataFrame (1,900 zonas × 18 features)
```

### 7.2 Pipeline de scoring (`scoring_model.py`)

```
Zone Features + Business Type
    │
    ├── find_competitors() → Competidores (SCIAN + keywords)
    │
    ├── compute_isc() → ISC [0,1] (saturación comercial)
    │   └── Análisis de radio espacial (1.5km)
    │
    ├── compute_iad() → IAD [0,1] (afinidad demográfica)
    │   └── Income fit + Population + Diversity + Complementary
    │
    ├── compute_income_index() → Income [0,1]
    │
    ├── compute_opportunity_score() → Score [0,100]
    │   └── w1×(1-ISC) + w2×IAD + w3×Income
    │
    ├── cluster_zones() → Clusters (K-Means, k=5)
    │
    └── train_opportunity_model() → GBR + Feature Importance
    │
    ▼
Ranked Zones DataFrame (Top N zonas ordenadas por score)
```

### 7.3 Dashboard (`app.py`)

| Tab | Funcionalidad | Componentes |
|-----|---------------|-------------|
| Mapa de Calor | Visualización geográfica de oportunidad | Folium heatmap + markers de competidores + Top 5 sidebar |
| Ranking de Zonas | Tabla ordenada por score | Dataframe con gradient coloring + histograma de distribución |
| Análisis de Competencia (ISC) | Detalle de saturación comercial | Histograma ISC + bar chart por municipio + scatter mapbox + tabla de competidores |
| Análisis Demográfico (IAD) | Detalle de afinidad demográfica | Histogramas IAD e ingreso + scatter mapbox + distribución sectorial por municipio |
| Modelo ML | Transparencia del modelo | Feature importance + clustering map + weights pie chart + ISC vs IAD scatter |

---

## 8. Limitaciones y Trabajo Futuro

### 8.1 Limitaciones actuales

| Limitación | Impacto | Mitigación posible |
|-----------|---------|---------------------|
| **Sin datos demográficos directos** | IAD basado en proxies, no en datos censales reales | Integrar Censo INEGI 2020 por AGEB (población, edad, NSE) |
| **Sin datos de ingresos reales** | Índice de ingreso es una estimación | Integrar CONEVAL, ENIGH, o Banxico por zona |
| **Sin datos de éxito/fracaso** | No hay variable objetivo "real" para entrenar | Recopilar datos de supervivencia de negocios en el tiempo |
| **SCIAN limitado para algunos giros** | La búsqueda por keywords compensa parcialmente | Ampliar catálogo de keywords y usar NLP |
| **Datos estáticos** | No captura estacionalidad ni tendencias | Integrar series de tiempo de DENUE histoórico |
| **Radio fijo para ISC** | 1.5km puede no ser óptimo para todos los giros | Parametrizar radio por tipo de negocio |

### 8.2 Roadmap propuesto

#### Fase 2 — Enriquecimiento de datos
- [ ] Integrar **Censo INEGI 2020** (población, edad, sexo, NSE por AGEB)
- [ ] Integrar **CONEVAL** (índices de marginación y pobreza por municipio/AGEB)
- [ ] Integrar **Banxico SIE** (indicadores económicos regionales)
- [ ] Integrar **DataMéxico** (actividad económica sectorial)

#### Fase 3 — Modelo supervisado
- [ ] Recopilar datos de éxito/fracaso de negocios (supervivencia a 1, 3, 5 años)
- [ ] Entrenar modelo supervisado (XGBoost/LightGBM) con variable objetivo real
- [ ] Validación cruzada espacial (evitar data leakage geográfico)
- [ ] Calibración de probabilidades

#### Fase 4 — Funcionalidades avanzadas (items 10-11)
- [ ] Competencia indirecta con IA (análisis semántico de actividades)
- [ ] Análisis demográfico con agentes (consultas en lenguaje natural)
- [ ] Recomendaciones de horario y formato de negocio
- [ ] Estimación de demanda potencial

---

## 9. Cómo Ejecutar

### Requisitos

```
Python 3.12+
pandas >= 2.0
numpy >= 2.0
scikit-learn >= 1.5
plotly >= 6.0
streamlit >= 1.50
folium >= 0.20
streamlit-folium >= 0.27
geopandas >= 1.0
scipy
```

### Instalación

```bash
pip install pandas numpy scikit-learn plotly streamlit folium streamlit-folium geopandas scipy
```

### Ejecución

```bash
cd C:\MarketPulse
python -m streamlit run app.py
```

El dashboard estará disponible en `http://localhost:8501`.

### Uso

1. Seleccionar el **tipo de negocio** en el sidebar izquierdo
2. Ajustar los **pesos del modelo** (ISC, IAD, Ingreso) según prioridades
3. Filtrar por **municipios** de interés
4. Explorar los resultados en las 5 pestañas del dashboard
5. Para un giro no listado, seleccionar "Negocio Personalizado" e ingresar keywords y/o código SCIAN

---

## 10. Glosario

| Término | Definición |
|---------|------------|
| **AGEB** | Área Geoestadística Básica — unidad mínima del marco geoestadístico del INEGI |
| **AMG** | Área Metropolitana de Guadalajara |
| **DENUE** | Directorio Estadístico Nacional de Unidades Económicas (INEGI) |
| **IAD** | Índice de Afinidad Demográfica — qué tan bien se ajusta el perfil de la zona al negocio |
| **ISC** | Índice de Saturación Comercial — nivel de competencia en la zona |
| **SCIAN** | Sistema de Clasificación Industrial de América del Norte |
| **GBR** | Gradient Boosting Regressor — modelo de ML para capturar relaciones no lineales |
| **Entropía de Shannon** | Medida de diversidad/equilibrio en la distribución de sectores |
| **NSE** | Nivel Socioeconómico |
| **CONEVAL** | Consejo Nacional de Evaluación de la Política de Desarrollo Social |
