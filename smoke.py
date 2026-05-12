"""Smoke test SQL puro sobre `propiedades` — verifica que la ingesta dejó datos consultables."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "airbnb_cdmx_demo.db"

QUERIES = {
    "Total propiedades": "SELECT COUNT(*) FROM propiedades",
    "Alcaldías distintas": "SELECT COUNT(DISTINCT alcaldia) FROM propiedades",
    "Colonias clave identificadas": "SELECT COUNT(DISTINCT colonia_aprox) FROM propiedades WHERE colonia_aprox IS NOT NULL",
    "Precio mediano global (MXN)": (
        "SELECT precio_mxn FROM propiedades ORDER BY precio_mxn "
        "LIMIT 1 OFFSET (SELECT COUNT(*)/2 FROM propiedades)"
    ),
    "Top 5 alcaldías por inventario": (
        "SELECT alcaldia, COUNT(*) AS n, ROUND(AVG(precio_mxn), 0) AS precio_prom "
        "FROM propiedades GROUP BY alcaldia ORDER BY n DESC LIMIT 5"
    ),
    "Precio promedio · Roma Norte / Condesa / Polanco": (
        "SELECT colonia_aprox AS colonia, COUNT(*) AS n, ROUND(AVG(precio_mxn), 0) AS precio_prom_mxn, "
        "       ROUND(MIN(precio_mxn), 0) AS min, ROUND(MAX(precio_mxn), 0) AS max "
        "FROM propiedades "
        "WHERE colonia_aprox IN ('Roma Norte', 'Condesa', 'Polanco') "
        "GROUP BY colonia_aprox ORDER BY precio_prom_mxn DESC"
    ),
    "Propiedades con 2+ recámaras en Roma Norte (precio mediano)": (
        "SELECT precio_mxn FROM propiedades "
        "WHERE colonia_aprox = 'Roma Norte' AND recamaras >= 2 "
        "ORDER BY precio_mxn LIMIT 1 OFFSET ("
        "  SELECT COUNT(*)/2 FROM propiedades WHERE colonia_aprox='Roma Norte' AND recamaras>=2"
        ")"
    ),
    "Superhosts en Polanco": (
        "SELECT COUNT(*) AS superhosts, ROUND(AVG(precio_mxn),0) AS precio_prom "
        "FROM propiedades WHERE colonia_aprox='Polanco' AND anfitrion_superhost=1"
    ),
}


def main() -> int:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        for title, sql in QUERIES.items():
            print(f"\n── {title}")
            print(f"   SQL: {sql}")
            rows = conn.execute(sql).fetchall()
            if not rows:
                print("   (sin resultados)")
                continue
            for row in rows:
                print("   →", dict(row) if len(row.keys()) > 1 else row[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
