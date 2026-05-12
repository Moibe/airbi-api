"""
CLI para probar Vanna AI:

    python backend/ask.py "¿precio promedio en Polanco?"
    python backend/ask.py "top 5 alcaldías por inventario"

Imprime el SQL generado y la tabla resultante.
"""

from __future__ import annotations

import sys

from vanna_app import get_vanna


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print('uso: python ask.py "<pregunta en español>"', file=sys.stderr)
        return 2

    pregunta = " ".join(argv[1:])
    vn = get_vanna()

    print(f"[ask] pregunta: {pregunta}\n")
    sql = vn.generate_sql(question=pregunta)
    print(f"[ask] SQL generado:\n{sql}\n")

    df = vn.run_sql(sql)
    print("[ask] resultados:")
    print(df.to_string(index=False) if df is not None else "(sin resultados)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
