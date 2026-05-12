"""
Configuración de Vanna AI (text-to-SQL) para Air Business Intelligence.

Combina ChromaDB (vector store local) + OpenAI (LLM) y conecta a la SQLite
`airbnb_cdmx_demo.db`. El vector store persiste en `data/chroma/`.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from vanna.chromadb import ChromaDB_VectorStore
from vanna.openai import OpenAI_Chat

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "airbnb_cdmx_demo.db"
CHROMA_PATH = ROOT / "data" / "chroma"

load_dotenv(ROOT / ".env")


class AirBI_Vanna(ChromaDB_VectorStore, OpenAI_Chat):
    def __init__(self, config: dict | None = None) -> None:
        config = config or {}
        config.setdefault("path", str(CHROMA_PATH))
        config.setdefault("model", os.getenv("VANNA_MODEL", "gpt-4o-mini"))
        # GPT-5 sólo acepta temperature=1; modelos anteriores ignoran este valor sin problema.
        config.setdefault("temperature", 1)
        if "api_key" not in config:
            key = os.getenv("OPENAI_API_KEY")
            if not key:
                raise RuntimeError(
                    "OPENAI_API_KEY no está definido. Copia .env.example a "
                    ".env y agrega tu API key."
                )
            config["api_key"] = key
        ChromaDB_VectorStore.__init__(self, config=config)
        OpenAI_Chat.__init__(self, config=config)


def get_vanna() -> AirBI_Vanna:
    """Instancia conectada al SQLite del demo."""
    vn = AirBI_Vanna()
    vn.connect_to_sqlite(str(DB_PATH))
    return vn
