"""
Ingesta: listings.csv (Inside Airbnb CDMX) -> SQLite tabla `propiedades`.

Limpia precios "$1,234.56" -> float, mapea correctamente la geografía
(neighbourhood_cleansed es ALCALDÍA, no colonia) y deriva `colonia_aprox`
por regex sobre los campos textuales para capturar zonas clave del demo
(Roma, Condesa, Polanco, etc.).
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "data" / "raw" / "listings.csv"
DB_PATH = ROOT / "data" / "airbnb_cdmx_demo.db"

COLUMNS = [
    "id",
    "name",
    "description",
    "neighborhood_overview",
    "neighbourhood",  # texto libre del host (sucio pero útil para colonia)
    "neighbourhood_cleansed",  # ALCALDÍA (limpio, 16 valores)
    "latitude",
    "longitude",
    "property_type",
    "room_type",
    "accommodates",
    "bathrooms",
    "bedrooms",
    "beds",
    "amenities",
    "price",
    "minimum_nights",
    "maximum_nights",
    "has_availability",
    "availability_365",
    "number_of_reviews",
    "review_scores_rating",
    "review_scores_location",
    "instant_bookable",
    "host_is_superhost",
    "license",
]

RENAME = {
    "neighbourhood_cleansed": "alcaldia",
    "neighbourhood": "ubicacion_host_texto",
    "price": "precio_mxn",
    "accommodates": "huespedes",
    "bedrooms": "recamaras",
    "bathrooms": "banos",
    "beds": "camas",
    "property_type": "tipo_propiedad",
    "room_type": "tipo_cuarto",
    "minimum_nights": "noches_minimo",
    "maximum_nights": "noches_maximo",
    "availability_365": "disponibilidad_365",
    "number_of_reviews": "num_resenas",
    "review_scores_rating": "score_general",
    "review_scores_location": "score_ubicacion",
    "instant_bookable": "reserva_instantanea",
    "host_is_superhost": "anfitrion_superhost",
    "neighborhood_overview": "descripcion_zona",
    "description": "descripcion",
    "amenities": "amenidades",
    "name": "titulo",
    "latitude": "latitud",
    "longitude": "longitud",
}

# Diccionario de colonias clave: regex case-insensitive -> nombre canónico.
# Las búsquedas se aplican sobre titulo + descripcion + ubicacion_host_texto.
COLONIAS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Roma Norte", re.compile(r"\broma\s*n(or)?te?\b|\bcol(onia)?\s+roma\s*n(or)?te?\b", re.I)),
    ("Roma Sur", re.compile(r"\broma\s*sur\b", re.I)),
    ("Roma", re.compile(r"\b(colonia\s+)?roma\b", re.I)),
    ("Hipódromo Condesa", re.compile(r"hip[oó]dromo\s*condesa", re.I)),
    ("Hipódromo", re.compile(r"\bhip[oó]dromo\b", re.I)),
    ("Condesa", re.compile(r"\bcondesa\b", re.I)),
    ("Polanco", re.compile(r"\bpolanco\b", re.I)),
    ("Juárez", re.compile(r"\b(colonia\s+)?ju[aá]rez\b", re.I)),
    ("Centro Histórico", re.compile(r"centro\s*hist[oó]rico", re.I)),
    ("Centro", re.compile(r"\b(colonia\s+)?centro\b", re.I)),
    ("Coyoacán", re.compile(r"\bcoyoac[aá]n\b", re.I)),
    ("Del Valle", re.compile(r"\bdel\s+valle\b", re.I)),
    ("Narvarte", re.compile(r"\bnarvarte\b", re.I)),
    ("Doctores", re.compile(r"\bdoctores\b", re.I)),
    ("Nápoles", re.compile(r"\bn[aá]poles\b", re.I)),
    ("Anzures", re.compile(r"\banzures\b", re.I)),
    ("San Rafael", re.compile(r"\bsan\s+rafael\b", re.I)),
    ("Escandón", re.compile(r"\bescand[oó]n\b", re.I)),
    ("Santa María la Ribera", re.compile(r"santa\s+mar[ií]a\s+(la\s+)?ribera", re.I)),
    ("Tabacalera", re.compile(r"\btabacalera\b", re.I)),
    ("Reforma", re.compile(r"\bpaseo\s+de\s+la\s+reforma\b|\breforma\b", re.I)),
]


def clean_price(series: pd.Series) -> pd.Series:
    return (
        series.astype(str)
        .str.replace(r"[\$,]", "", regex=True)
        .str.strip()
        .replace({"": None, "nan": None, "None": None})
        .astype(float)
    )


def yesno_to_int(series: pd.Series) -> pd.Series:
    return series.map({"t": 1, "f": 0}).astype("Int64")


def derive_colonia(row: pd.Series) -> str | None:
    haystack = " ".join(
        str(row[c]) for c in ("titulo", "descripcion", "ubicacion_host_texto", "descripcion_zona")
        if pd.notna(row[c])
    )
    for nombre, patt in COLONIAS_PATTERNS:
        if patt.search(haystack):
            return nombre
    return None


def main() -> int:
    if not CSV_PATH.exists():
        print(f"[ingest] ERROR: no se encontró {CSV_PATH}", file=sys.stderr)
        return 1

    print(f"[ingest] leyendo {CSV_PATH.name} …")
    df = pd.read_csv(CSV_PATH, usecols=COLUMNS, low_memory=False)
    n_raw = len(df)
    print(f"[ingest] filas crudas: {n_raw:,}")

    df["price"] = clean_price(df["price"])
    df = df.dropna(subset=["price"])
    df = df[df["price"] > 0]

    for col in ("host_is_superhost", "instant_bookable", "has_availability"):
        df[col] = yesno_to_int(df[col])

    df["bedrooms"] = pd.to_numeric(df["bedrooms"], errors="coerce")
    df["bathrooms"] = pd.to_numeric(df["bathrooms"], errors="coerce")

    df = df.rename(columns=RENAME)

    print("[ingest] derivando colonia_aprox por regex …")
    df["colonia_aprox"] = df.apply(derive_colonia, axis=1)
    matched = df["colonia_aprox"].notna().sum()
    print(f"[ingest]   match: {matched:,} de {len(df):,} ({matched/len(df)*100:.1f}%)")
    print("[ingest]   distribución top 10:")
    for col, n in df["colonia_aprox"].value_counts().head(10).items():
        print(f"     {col:25s} {n:5d}")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    print(f"[ingest] escribiendo {DB_PATH.relative_to(ROOT)} …")
    with sqlite3.connect(DB_PATH) as conn:
        df.to_sql("propiedades", conn, index=False)
        conn.execute("CREATE INDEX idx_alcaldia ON propiedades(alcaldia)")
        conn.execute("CREATE INDEX idx_colonia ON propiedades(colonia_aprox)")
        conn.execute("CREATE INDEX idx_precio ON propiedades(precio_mxn)")
        conn.commit()

    print(f"[ingest] OK · filas insertadas: {len(df):,} (descartadas {n_raw - len(df):,})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
