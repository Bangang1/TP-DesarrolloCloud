"""
Cola de tareas en Azure Storage Queues.

En Azure Functions no hay garantía de que una BackgroundTask de FastAPI termine
después de devolver la respuesta, así que las tareas lentas (disparar el análisis
en n8n y borrar el archivo en Azure) se encolan. La función `procesar_cola` de
function_app.py las toma y llama a `procesar_tarea`. Si una tarea falla, Functions
la reintenta (hasta 5 veces, ver host.json) y después la manda a la cola "-poison".

Corriendo local (docker compose / uvicorn) COLA_TAREAS queda vacía y las rutas
siguen usando BackgroundTasks.
"""

import json

from azure.storage.queue import QueueClient

from app.core.config import settings
from app.services.azure_storage import azure_configurado, eliminar_blob, generar_url_lectura
from app.services.n8n import trigger_contract_analysis


def cola_configurada() -> bool:
    return bool(settings.cola_tareas) and azure_configurado()


def encolar(tipo: str, **datos) -> None:
    """Manda una tarea a la cola. Es sincrónica: desde una ruta async usar run_in_threadpool."""
    cliente = QueueClient(
        account_url=f"https://{settings.azure_storage_account_name}.queue.core.windows.net",
        queue_name=settings.cola_tareas,
        credential={
            "account_name": settings.azure_storage_account_name,
            "account_key": settings.azure_storage_account_key,
        },
    )
    cliente.send_message(json.dumps({"tipo": tipo, **datos}))


async def procesar_tarea(mensaje: str) -> None:
    """Ejecuta una tarea de la cola. Lanza una excepción para que Functions la reintente."""
    datos = json.loads(mensaje)
    tipo = datos.get("tipo")

    if tipo == "analizar":
        # La URL de lectura se firma recién ahora, así dura 1 hora desde que n8n la recibe
        url_lectura = generar_url_lectura(datos["contrato_url"])
        ok = await trigger_contract_analysis(datos["contrato_id"], url_lectura, datos["usuario_id"])
        if not ok:
            raise RuntimeError(f"n8n no aceptó el análisis del contrato {datos['contrato_id']}")
    elif tipo == "eliminar_blob":
        eliminar_blob(datos["url"])
    else:
        print(f"[Cola] Tarea desconocida, se descarta: {mensaje}")
