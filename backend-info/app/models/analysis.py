from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from typing import Optional, List


class KeyDate(BaseModel):
    type: str       # ej: "vencimiento", "inicio", "renovacion"
    date: str       # ej: "2025-06-01"
    description: Optional[str] = None


class Risk(BaseModel):
    """Una cláusula del semáforo: high = rojo (crítica), medium = amarillo (importante), low = verde (leve)."""
    clause: str
    description: str
    severity: str = "medium"   # low | medium | high
    quote: Optional[str] = None           # fragmento textual del contrato
    recommendation: Optional[str] = None  # qué negociar o hacer


class Analysis(Document):
    contract_id: PydanticObjectId            # Referencia al contrato
    user_id: str                             # Supabase user ID
    summary: str                             # Resumen ejecutivo del contrato
    parties: List[str] = []                 # Partes involucradas
    key_dates: List[dict] = []              # Fechas clave
    risks: List[dict] = []                  # Riesgos identificados
    clauses: List[dict] = []               # Clausulas relevantes
    raw_text: str = ""                      # Texto completo extraido del PDF
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "analyses"
        indexes = ["contract_id", "user_id"]
