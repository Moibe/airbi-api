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

# OPENAI_KEY_ACTIVA elige entre la clave personal (OPENAI_API_KEY, por defecto) y la de CSI
# (OPENAI_API_KEY_CSI). Si la elegida falta se falla en vez de usar la otra: hacerlo en
# silencio cobraría a la cuenta equivocada.
_VARS_CLAVE = {"personal": "OPENAI_API_KEY", "csi": "OPENAI_API_KEY_CSI"}
OPENAI_KEY_ACTIVA = os.getenv("OPENAI_KEY_ACTIVA", "personal").strip().lower()


def _clave_openai() -> str:
    if OPENAI_KEY_ACTIVA not in _VARS_CLAVE:
        raise RuntimeError(
            f"OPENAI_KEY_ACTIVA debe ser 'personal' o 'csi', no {OPENAI_KEY_ACTIVA!r}"
        )
    var = _VARS_CLAVE[OPENAI_KEY_ACTIVA]
    key = os.getenv(var)
    if not key:
        raise RuntimeError(
            f"OPENAI_KEY_ACTIVA={OPENAI_KEY_ACTIVA} pero {var} no está definido. "
            "Copia .env.example a .env y agrega la API key."
        )
    return key


class AirBI_Vanna(ChromaDB_VectorStore, OpenAI_Chat):
    def __init__(self, config: dict | None = None) -> None:
        config = config or {}
        config.setdefault("path", str(CHROMA_PATH))
        config.setdefault("model", os.getenv("VANNA_MODEL", "gpt-4o-mini"))
        # GPT-5 sólo acepta temperature=1; modelos anteriores ignoran este valor sin problema.
        config.setdefault("temperature", 1)
        if "api_key" not in config:
            config["api_key"] = _clave_openai()
        ChromaDB_VectorStore.__init__(self, config=config)
        OpenAI_Chat.__init__(self, config=config)


def get_vanna() -> AirBI_Vanna:
    """Instancia conectada al SQLite del demo."""
    print(f"[vanna] clave OpenAI: {OPENAI_KEY_ACTIVA}")
    vn = AirBI_Vanna()
    vn.connect_to_sqlite(str(DB_PATH))
    return vn
