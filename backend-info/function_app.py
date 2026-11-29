"""
Punto de entrada en Azure Functions (Flex Consumption, modelo v2 de Python).

- `http_app`: toda la API de FastAPI (app/main.py) corre dentro de una sola
  Function con HTTP trigger gracias a AsgiFunctionApp. Las rutas no cambian:
  host.json deja el prefijo de rutas vacío, así /api/contratos sigue siendo /api/contratos.
- `procesar_cola`: Function con Queue trigger que ejecuta las tareas en segundo
  plano (disparar el análisis en n8n y borrar archivos), ver app/services/cola.py.

Local se sigue usando uvicorn (app.main:app); este archivo solo lo usa Azure.
"""

import azure.functions as func

from app.core.database import connect_db
from app.main import app as fastapi_app
from app.services.cola import procesar_tarea

# Debe coincidir con la app setting COLA_TAREAS (la crea infra/desplegar-azure.sh)
COLA_TAREAS = "tareas-contratos"


async def _api_con_db(scope, receive, send):
    """Conecta a MongoDB antes del primer request (no hay lifespan garantizado en Functions)."""
    if scope["type"] == "http":
        await connect_db()
    await fastapi_app(scope, receive, send)


app = func.AsgiFunctionApp(app=_api_con_db, http_auth_level=func.AuthLevel.ANONYMOUS)


@app.queue_trigger(arg_name="msg", queue_name=COLA_TAREAS, connection="COLA_CONEXION")
async def procesar_cola(msg: func.QueueMessage) -> None:
    await procesar_tarea(msg.get_body().decode("utf-8"))
