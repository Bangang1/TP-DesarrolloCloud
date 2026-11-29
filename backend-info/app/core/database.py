import asyncio

from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
from app.core.config import settings
from app.models.contrato import Contrato
from app.models.analysis import Analysis
from app.models.chat_session import ChatSession

_conectado = False
_lock = asyncio.Lock()


async def connect_db():
    """
    Inicializa la conexion a MongoDB con Beanie ORM.

    Es idempotente: en Azure Functions se llama en cada request (no hay un
    arranque garantizado como el lifespan de uvicorn) y solo conecta la primera vez.
    """
    global _conectado
    if _conectado:
        return
    async with _lock:
        if _conectado:
            return
        client = AsyncIOMotorClient(settings.mongodb_url)
        await init_beanie(
            database=client[settings.mongodb_db_name],
            document_models=[Contrato, Analysis, ChatSession],
        )
        _conectado = True
        print(f"[DB] Conectado a MongoDB: {settings.mongodb_db_name}")


async def disconnect_db():
    """Cierra la conexion a MongoDB."""
    pass
