"""
FastAPI server for Air Business Intelligence.

Endpoints:
  GET  /            ping + info
  GET  /health      liveness
  GET  /stats       KPIs para el frontend (total propiedades, mediano, top colonias)
  POST /ask         { question } -> { sql, columns, rows, row_count } | error 400/500
"""

from __future__ import annotations

import math
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from vanna_app import DB_PATH, get_vanna

ROOT = Path(__file__).resolve().parent

# Singleton de Vanna (se inicializa una vez al arrancar el servidor).
_vanna = None


def vanna_instance():
    global _vanna
    if _vanna is None:
        _vanna = get_vanna()
    return _vanna


@asynccontextmanager
async def lifespan(_app: FastAPI):
    print("[startup] preparando Vanna…")
    try:
        vanna_instance()
        print("[startup] Vanna lista.")
    except Exception as exc:  # noqa: BLE001
        print(f"[startup] WARN: Vanna no se pudo inicializar: {exc}")
    yield


app = FastAPI(
    title="Air Business Intelligence · API",
    version="0.1.0",
    description="Text-to-SQL sobre propiedades de la CDMX (Vanna AI + SQLite).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # demo local; en prod limitar a dominios conocidos
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ---------- Models ----------

class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, description="Pregunta en español sobre las propiedades.")


class AskResponse(BaseModel):
    question: str
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    elapsed_ms: int


class StatsResponse(BaseModel):
    total_propiedades: int
    alcaldias: int
    colonias_clave: int
    precio_mediano_mxn: float
    top_colonias: list[dict[str, Any]]
    fuente: str


# ---------- Helpers ----------

def sanitize(value: Any) -> Any:
    """JSON-safe: NaN / inf -> None."""
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def df_to_payload(df) -> tuple[list[str], list[dict[str, Any]]]:
    if df is None or df.empty:
        return [], []
    columns = [str(c) for c in df.columns]
    rows = [{c: sanitize(row[c]) for c in columns} for _, row in df.iterrows()]
    return columns, rows


# ---------- Endpoints ----------

@app.get("/")
def root() -> dict[str, Any]:
    return {
        "name": "Air Business Intelligence · API",
        "version": "0.1.0",
        "endpoints": ["/health", "/stats", "/ask"],
        "db": str(DB_PATH.relative_to(ROOT)),
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/stats", response_model=StatsResponse)
def stats() -> StatsResponse:
    if not DB_PATH.exists():
        raise HTTPException(status_code=500, detail=f"DB no encontrada: {DB_PATH}")
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        total = conn.execute("SELECT COUNT(*) FROM propiedades").fetchone()[0]
        alcaldias = conn.execute("SELECT COUNT(DISTINCT alcaldia) FROM propiedades").fetchone()[0]
        colonias = conn.execute(
            "SELECT COUNT(DISTINCT colonia_aprox) FROM propiedades WHERE colonia_aprox IS NOT NULL"
        ).fetchone()[0]
        mediano = conn.execute(
            "SELECT precio_mxn FROM propiedades "
            "ORDER BY precio_mxn LIMIT 1 OFFSET (SELECT COUNT(*)/2 FROM propiedades)"
        ).fetchone()[0]
        top = conn.execute(
            "SELECT colonia_aprox AS colonia, COUNT(*) AS n, "
            "       ROUND(AVG(precio_mxn), 0) AS precio_prom "
            "FROM propiedades WHERE colonia_aprox IS NOT NULL "
            "GROUP BY colonia_aprox ORDER BY n DESC LIMIT 5"
        ).fetchall()
    return StatsResponse(
        total_propiedades=total,
        alcaldias=alcaldias,
        colonias_clave=colonias,
        precio_mediano_mxn=mediano,
        top_colonias=[dict(r) for r in top],
        fuente="Inside Airbnb · CDMX · 2025-09-27",
    )


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    started = time.perf_counter()
    vn = vanna_instance()

    try:
        sql = vn.generate_sql(question=req.question)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Vanna LLM error: {exc}") from exc

    if not sql or not sql.strip().lower().startswith(("select", "with")):
        raise HTTPException(
            status_code=422,
            detail=f"No se pudo generar un SELECT a partir de la pregunta. SQL recibido: {sql!r}",
        )

    try:
        df = vn.run_sql(sql)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Error ejecutando SQL: {exc}") from exc

    columns, rows = df_to_payload(df)
    return AskResponse(
        question=req.question,
        sql=sql,
        columns=columns,
        rows=rows,
        row_count=len(rows),
        elapsed_ms=int((time.perf_counter() - started) * 1000),
    )
