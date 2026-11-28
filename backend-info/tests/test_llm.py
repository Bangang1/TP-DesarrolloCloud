"""Servicio de IA del chat: respuesta de mantenimiento mientras no haya API key de Claude."""

from types import SimpleNamespace

import httpx
from anthropic import APIConnectionError

from app.core.config import settings
from app.models.analysis import Analysis
from app.services import llm


async def nuevo_analisis() -> Analysis:
    from beanie import PydanticObjectId
    analysis = Analysis(contract_id=PydanticObjectId(), user_id="user-a", summary="Resumen", raw_text="texto")
    await analysis.insert()
    return analysis


class ClaudeFalso:
    """Reemplaza AsyncAnthropic: guarda el pedido y devuelve `respuesta` (o lanza `error`)."""

    pedidos: list[dict] = []

    def __init__(self, respuesta=None, error=None):
        self.respuesta, self.error = respuesta, error
        self.messages = self

    def __call__(self, api_key):
        return self

    async def create(self, **kwargs):
        ClaudeFalso.pedidos.append(kwargs)
        if self.error:
            raise self.error
        return self.respuesta


def respuesta(texto: str, stop_reason: str = "end_turn"):
    return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=texto)])


async def test_sin_api_key_responde_mantenimiento(monkeypatch):
    analysis = await nuevo_analisis()
    for key in ("", "COMPLETAR"):
        monkeypatch.setattr(settings, "anthropic_api_key", key)
        respuesta_chat = await llm.answer_contract_question(str(analysis.contract_id), "¿Cuándo vence?", [])
        assert respuesta_chat == llm.MENSAJE_MANTENIMIENTO


async def test_si_claude_falla_responde_mantenimiento(monkeypatch):
    analysis = await nuevo_analisis()
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-de-prueba")
    error = APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    monkeypatch.setattr(llm, "AsyncAnthropic", ClaudeFalso(error=error))

    respuesta_chat = await llm.answer_contract_question(str(analysis.contract_id), "¿Cuándo vence?", [])
    assert respuesta_chat == llm.MENSAJE_MANTENIMIENTO


async def test_responde_con_claude_y_manda_el_historial_limpio(monkeypatch):
    analysis = await nuevo_analisis()
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-de-prueba")
    monkeypatch.setattr(settings, "claude_model", "claude-haiku-5-5")
    ClaudeFalso.pedidos = []
    monkeypatch.setattr(llm, "AsyncAnthropic", ClaudeFalso(respuesta=respuesta("Vence el 1/1/2027.")))

    historial = [
        {"role": "user", "content": "Hola", "timestamp": "2026-11-26T10:00:00"},
        {"role": "assistant", "content": "Hola, ¿en qué te ayudo?", "timestamp": "2026-11-26T10:00:01"},
    ]
    respuesta_chat = await llm.answer_contract_question(str(analysis.contract_id), "¿Cuándo vence?", historial)

    assert respuesta_chat == "Vence el 1/1/2027."
    pedido = ClaudeFalso.pedidos[-1]
    assert pedido["model"] == "claude-haiku-5-5"
    # La API de Claude no acepta campos extra como timestamp
    assert pedido["messages"] == [
        {"role": "user", "content": "Hola"},
        {"role": "assistant", "content": "Hola, ¿en qué te ayudo?"},
        {"role": "user", "content": "¿Cuándo vence?"},
    ]
    assert "texto" in pedido["system"][0]["text"]


async def test_si_claude_se_niega_no_devuelve_texto_vacio(monkeypatch):
    analysis = await nuevo_analisis()
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-de-prueba")
    monkeypatch.setattr(llm, "AsyncAnthropic", ClaudeFalso(respuesta=respuesta("", stop_reason="refusal")))

    respuesta_chat = await llm.answer_contract_question(str(analysis.contract_id), "¿Cuándo vence?", [])
    assert respuesta_chat == "No puedo responder esa pregunta sobre este contrato."


async def test_saltea_mensajes_vacios_de_historiales_viejos(monkeypatch):
    analysis = await nuevo_analisis()
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-de-prueba")
    ClaudeFalso.pedidos = []
    monkeypatch.setattr(llm, "AsyncAnthropic", ClaudeFalso(respuesta=respuesta("Tres meses.")))

    # Un historial guardado antes de validar la pregunta: un mensaje vacío lo rompía entero
    historial = [
        {"role": "user", "content": "", "timestamp": "2026-11-26T10:00:00"},
        {"role": "assistant", "content": llm.MENSAJE_MANTENIMIENTO, "timestamp": "2026-11-26T10:00:01"},
    ]
    respuesta_chat = await llm.answer_contract_question(str(analysis.contract_id), "¿Período de prueba?", historial)

    assert respuesta_chat == "Tres meses."
    # Se descarta la pregunta vacía junto con su respuesta: queda solo la pregunta nueva
    assert ClaudeFalso.pedidos[-1]["messages"] == [{"role": "user", "content": "¿Período de prueba?"}]
