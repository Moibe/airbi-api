"""
Entrenamiento de Vanna sobre `propiedades`:
1. DDL de la tabla.
2. Documentación de negocio (qué es alcaldía vs colonia_aprox, qué columnas usar para precios).
3. Pares pregunta→SQL como ejemplos (few-shot via RAG).

Corre una sola vez (o cada vez que cambien DDL/documentación).
"""

from __future__ import annotations

from vanna_app import get_vanna

DDL = """
CREATE TABLE propiedades (
    id                    INTEGER PRIMARY KEY,    -- ID de la propiedad (listing)
    titulo                TEXT,                   -- nombre/título del listing
    descripcion           TEXT,                   -- descripción larga
    descripcion_zona      TEXT,                   -- 'neighborhood_overview' original
    ubicacion_host_texto  TEXT,                   -- texto libre del host (sucio)
    alcaldia              TEXT,                   -- ALCALDÍA limpia (16 valores: Cuauhtémoc, Miguel Hidalgo, Benito Juárez, Coyoacán, Álvaro Obregón, etc.)
    colonia_aprox         TEXT,                   -- COLONIA derivada por regex sobre texto: Roma Norte, Roma Sur, Roma, Condesa, Polanco, Hipódromo, Juárez, Centro Histórico, Centro, Coyoacán, Del Valle, Narvarte, Doctores, Nápoles, Anzures, San Rafael, Escandón, Santa María la Ribera, Tabacalera, Reforma. NULL si no se detectó.
    latitud               REAL,
    longitud              REAL,
    tipo_propiedad        TEXT,                   -- ej. 'Entire rental unit', 'Private room in home'
    tipo_cuarto           TEXT,                   -- 'Entire home/apt', 'Private room', 'Shared room', 'Hotel room'
    huespedes             INTEGER,                -- capacidad
    banos                 REAL,                   -- número de baños (puede ser 1.5)
    recamaras             REAL,
    camas                 REAL,
    amenidades            TEXT,                   -- JSON-string con array de amenities
    precio_mxn            REAL NOT NULL,          -- precio por noche en MXN, normalizado a float
    noches_minimo         INTEGER,
    noches_maximo         INTEGER,
    has_availability      INTEGER,                -- 0/1
    disponibilidad_365    INTEGER,                -- noches disponibles próximos 365 días
    num_resenas           INTEGER,
    score_general         REAL,                   -- review_scores_rating (0-5)
    score_ubicacion       REAL,                   -- review_scores_location (0-5)
    reserva_instantanea   INTEGER,                -- 0/1
    anfitrion_superhost   INTEGER,                -- 0/1
    license               TEXT
);
"""

DOCS = [
    # Contexto general
    "Esta base de datos contiene propiedades inmobiliarias de la Ciudad de México (CDMX). "
    "La fuente es Inside Airbnb (corte 2025-09-27) pero se usa como proxy para análisis de Real Estate. "
    "La unidad de análisis es la propiedad/listing.",

    # Geografía
    "IMPORTANTE: la columna `alcaldia` contiene las 16 alcaldías oficiales de CDMX (división administrativa) — "
    "ej. Cuauhtémoc, Miguel Hidalgo, Benito Juárez, Coyoacán, Álvaro Obregón, Tlalpan. "
    "La columna `colonia_aprox` es una colonia/barrio derivada por regex sobre los campos textuales — "
    "valores como 'Roma Norte', 'Condesa', 'Polanco', 'Hipódromo', 'Juárez', 'Del Valle'. "
    "Puede ser NULL si no se detectó. Polanco vive en la alcaldía Miguel Hidalgo. "
    "Roma Norte, Roma Sur, Condesa, Hipódromo, Juárez y Centro viven en Cuauhtémoc.",

    # Precios
    "`precio_mxn` es el precio por noche en pesos mexicanos (MXN), ya normalizado a float. "
    "Para preguntas sobre 'precio promedio' usar AVG(precio_mxn). "
    "Para 'precio mediano' usar percentil 50 (en SQLite: ORDER BY precio_mxn LIMIT 1 OFFSET (COUNT/2)). "
    "Hay outliers extremos (un valor llegó a $734,464); para análisis robustos considerar filtrar precio_mxn < 50000.",

    # Booleanos
    "Las columnas `anfitrion_superhost`, `reserva_instantanea` y `has_availability` son enteros 0/1 (no boolean nativo de SQLite).",

    # Amenidades
    "`amenidades` es un string con formato JSON (lista). Para buscar una amenidad específica usar LIKE: "
    "ej. amenidades LIKE '%Pool%' para encontrar propiedades con alberca.",
]

EJEMPLOS: list[tuple[str, str]] = [
    (
        "¿Cuántas propiedades hay en total?",
        "SELECT COUNT(*) AS total FROM propiedades;",
    ),
    (
        "¿Cuál es el precio promedio por noche en Polanco?",
        "SELECT ROUND(AVG(precio_mxn), 2) AS precio_promedio_mxn FROM propiedades WHERE colonia_aprox = 'Polanco';",
    ),
    (
        "¿Cuál es el precio mediano en la Roma Norte?",
        "SELECT precio_mxn FROM propiedades WHERE colonia_aprox = 'Roma Norte' "
        "ORDER BY precio_mxn LIMIT 1 OFFSET (SELECT COUNT(*)/2 FROM propiedades WHERE colonia_aprox = 'Roma Norte');",
    ),
    (
        "Top 5 alcaldías por número de propiedades",
        "SELECT alcaldia, COUNT(*) AS total, ROUND(AVG(precio_mxn), 0) AS precio_promedio "
        "FROM propiedades GROUP BY alcaldia ORDER BY total DESC LIMIT 5;",
    ),
    (
        "Comparar precio promedio entre Roma Norte, Condesa y Polanco",
        "SELECT colonia_aprox, COUNT(*) AS n, ROUND(AVG(precio_mxn), 0) AS precio_promedio "
        "FROM propiedades WHERE colonia_aprox IN ('Roma Norte', 'Condesa', 'Polanco') "
        "GROUP BY colonia_aprox ORDER BY precio_promedio DESC;",
    ),
    (
        "Propiedades con alberca en Condesa",
        "SELECT COUNT(*) AS total, ROUND(AVG(precio_mxn), 0) AS precio_promedio "
        "FROM propiedades WHERE colonia_aprox = 'Condesa' AND amenidades LIKE '%Pool%';",
    ),
    (
        "¿Cuántos superhosts hay en Polanco y a qué precio promedio?",
        "SELECT COUNT(*) AS superhosts, ROUND(AVG(precio_mxn), 0) AS precio_promedio "
        "FROM propiedades WHERE colonia_aprox = 'Polanco' AND anfitrion_superhost = 1;",
    ),
    (
        "Distribución de tipos de propiedad en la Roma Norte",
        "SELECT tipo_propiedad, COUNT(*) AS n FROM propiedades "
        "WHERE colonia_aprox = 'Roma Norte' GROUP BY tipo_propiedad ORDER BY n DESC;",
    ),
    (
        "Propiedades con 2 o más recámaras en Polanco más baratas que $2000",
        "SELECT id, titulo, recamaras, precio_mxn FROM propiedades "
        "WHERE colonia_aprox = 'Polanco' AND recamaras >= 2 AND precio_mxn < 2000 "
        "ORDER BY precio_mxn ASC LIMIT 50;",
    ),
]


def main() -> int:
    vn = get_vanna()

    print("[train] entrenando DDL …")
    vn.train(ddl=DDL)

    print(f"[train] entrenando {len(DOCS)} bloques de documentación …")
    for doc in DOCS:
        vn.train(documentation=doc)

    print(f"[train] entrenando {len(EJEMPLOS)} pares pregunta→SQL …")
    for question, sql in EJEMPLOS:
        vn.train(question=question, sql=sql)

    print("[train] OK. Items en el vector store:")
    df = vn.get_training_data()
    if df is not None and not df.empty:
        print(df["training_data_type"].value_counts().to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
