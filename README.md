# Air Business Intelligence · API

Backend Python/FastAPI para el demo de Real Estate Analytics sobre datos de CDMX.

**Stack:** FastAPI · Vanna AI (Text-to-SQL · ChromaDB + OpenAI GPT-5) · SQLite · pandas.
**Frontend hermano:** [`air-bussiness-intelligence/`](../air-bussiness-intelligence/) (SvelteKit).

## Estructura

```
airbi-api/
├── main.py             # FastAPI app  (/, /health, /stats, /ask)
├── vanna_app.py        # Vanna config (ChromaDB + OpenAI)
├── ingest.py           # CSV -> SQLite tabla `propiedades`
├── train.py            # Carga DDL + docs + ejemplos SQL al vector store
├── ask.py              # CLI: python ask.py "pregunta"
├── smoke.py            # Smoke test SQL puro
├── requirements.txt
├── .env.example        # Plantilla (copiar a .env)
└── data/
    ├── raw/listings.csv          # Inside Airbnb CDMX (gitignored, 61 MB)
    ├── airbnb_cdmx_demo.db       # SQLite con tabla `propiedades` (gitignored)
    └── chroma/                   # Vector store de Vanna (gitignored)
```

## Setup

```bash
# 1. Crear venv e instalar dependencias
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# .venv/bin/python -m pip install -r requirements.txt           # Linux/Mac

# 2. Configurar credenciales
cp .env.example .env
# editar .env y pegar OPENAI_API_KEY
# (para la cuenta de CSI: OPENAI_API_KEY_CSI=... y OPENAI_KEY_ACTIVA=csi)

# 3. (Sólo la 1ª vez) regenerar la DB desde el CSV y entrenar Vanna
.venv/Scripts/python.exe ingest.py
.venv/Scripts/python.exe train.py
```

Si la DB y `data/chroma/` ya existen (migrados desde el proyecto Svelte hermano), puedes saltar los pasos 3.

## Correr la API

```bash
.venv/Scripts/python.exe -m uvicorn main:app --reload --port 8000
```

Abre <http://localhost:8000/docs> para Swagger.

## Endpoints

| Método | Ruta      | Descripción |
|--------|-----------|-------------|
| GET    | `/`       | Ping + info del servicio |
| GET    | `/health` | Liveness |
| GET    | `/stats`  | KPIs (total, alcaldías, colonias, precio mediano, top 5) |
| POST   | `/ask`    | `{ "question": "..." }` → `{ sql, columns, rows, row_count, elapsed_ms }` |

### Ejemplo

```bash
curl -X POST http://localhost:8000/ask \
  -H "content-type: application/json" \
  -d '{"question":"precio promedio por noche en Polanco"}'
```

## CLI de pruebas

```bash
.venv/Scripts/python.exe ask.py "¿Cuántos superhosts hay en Roma Norte?"
.venv/Scripts/python.exe smoke.py
```

## Modelo de datos

Tabla `propiedades` (23,567 filas). Columnas clave:

- `alcaldia` — 16 alcaldías oficiales CDMX (limpias).
- `colonia_aprox` — colonia derivada por regex sobre texto (Roma Norte, Condesa, Polanco, …). NULL si no se detectó (~33%).
- `precio_mxn` — precio por noche en MXN (float, normalizado).
- `tipo_propiedad`, `huespedes`, `recamaras`, `banos`, `camas`, `amenidades` (JSON string).
- `latitud`, `longitud`, `score_general`, `score_ubicacion`, `anfitrion_superhost`, `reserva_instantanea`.

## Notas

- **Vanna 0.7.x**, no 2.x (el rewrite 2.0 es un framework de agents distinto, no Text-to-SQL clásico).
- GPT-5 sólo acepta `temperature=1`; el config lo fija así.
- El vector store de Chroma persiste local en `data/chroma/`. Para reentrenar desde cero borra esa carpeta y corre `train.py`.
