"""Tareas en segundo plano por la cola de Azure Storage (modo Azure Functions)."""

import json

import pytest

from app.core.config import settings
from app.models.contrato import Contrato
from app.routes import contratos as rutas_contratos
from app.services import cola
from tests.conftest import como, url_blob


@pytest.fixture
def con_cola(monkeypatch):
    """Activa la cola y registra lo que se encola en lugar de mandarlo a Azure."""
    monkeypatch.setattr(settings, "cola_tareas", "tareas-contratos")
    encoladas = []
    monkeypatch.setattr(rutas_contratos, "encolar", lambda tipo, **datos: encoladas.append({"tipo": tipo, **datos}))
    return encoladas


async def test_analizar_encola_y_no_usa_background_tasks(client, con_cola, llamadas_n8n):
    r = await client.post("/api/contratos/analizar", json={"contrato_url": url_blob("u1")}, headers=como("u1"))

    assert r.status_code == 200
    assert con_cola == [{
        "tipo": "analizar",
        "contrato_id": r.json()["id"],
        "contrato_url": url_blob("u1"),
        "usuario_id": "u1",
    }]
    assert llamadas_n8n == []


async def test_si_falla_la_cola_el_contrato_queda_en_error(client, monkeypatch):
    monkeypatch.setattr(settings, "cola_tareas", "tareas-contratos")

    def cola_caida(tipo, **datos):
        raise ConnectionError("Azure no responde")

    monkeypatch.setattr(rutas_contratos, "encolar", cola_caida)

    r = await client.post("/api/contratos/analizar", json={"contrato_url": url_blob("u1")}, headers=como("u1"))

    assert r.status_code == 503
    contratos = await Contrato.find_all().to_list()
    assert [c.estado for c in contratos] == ["error"]


async def test_borrar_encola_el_borrado_del_archivo(client, con_cola):
    r = await client.post("/api/contratos/analizar", json={"contrato_url": url_blob("u1")}, headers=como("u1"))
    con_cola.clear()

    r = await client.delete(f"/api/contratos/{r.json()['id']}", headers=como("u1"))

    assert r.status_code == 204
    assert con_cola == [{"tipo": "eliminar_blob", "url": url_blob("u1")}]


async def test_procesar_tarea_analizar_dispara_n8n_con_url_firmada(monkeypatch):
    llamadas = []

    async def falso_trigger(contrato_id, contrato_url, usuario_id):
        llamadas.append((contrato_id, contrato_url, usuario_id))
        return True

    monkeypatch.setattr(cola, "trigger_contract_analysis", falso_trigger)

    await cola.procesar_tarea(json.dumps({
        "tipo": "analizar", "contrato_id": "c1", "contrato_url": url_blob("u1"), "usuario_id": "u1",
    }))

    [(contrato_id, url, usuario_id)] = llamadas
    assert (contrato_id, usuario_id) == ("c1", "u1")
    assert url.startswith(url_blob("u1") + "?") and "sig=" in url


async def test_procesar_tarea_falla_si_n8n_no_acepta(monkeypatch):
    async def n8n_caido(*args):
        return False

    monkeypatch.setattr(cola, "trigger_contract_analysis", n8n_caido)

    with pytest.raises(RuntimeError):
        await cola.procesar_tarea(json.dumps({
            "tipo": "analizar", "contrato_id": "c1", "contrato_url": url_blob("u1"), "usuario_id": "u1",
        }))


async def test_procesar_tarea_eliminar_blob(monkeypatch):
    borrados = []
    monkeypatch.setattr(cola, "eliminar_blob", borrados.append)

    await cola.procesar_tarea(json.dumps({"tipo": "eliminar_blob", "url": url_blob("u1")}))

    assert borrados == [url_blob("u1")]
