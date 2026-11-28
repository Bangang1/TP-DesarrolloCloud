from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from app.core.auth import verify_supabase_token
from app.models.contrato import Contrato
from app.models.chat_session import ChatSession
from app.models.analysis import Analysis
from app.services.llm import answer_contract_question
from beanie import PydanticObjectId
from datetime import datetime, timezone

router = APIRouter(prefix="/chat", tags=["Chat"])


def _parsear_id(contrato_id: str) -> PydanticObjectId:
    try:
        return PydanticObjectId(contrato_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Contrato no encontrado")


MAX_LARGO_PREGUNTA = 2000


class ChatRequest(BaseModel):
    # Sin espacios sobrantes: una pregunta de solo espacios cuenta como vacía.
    # Una pregunta vacía rompe el historial (Claude rechaza mensajes vacíos) y
    # una enorme se paga entera, así que se limitan las dos.
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(..., min_length=1, max_length=MAX_LARGO_PREGUNTA)


@router.post("/{contrato_id}")
async def chat_with_contract(
    contrato_id: str,
    body: ChatRequest,
    user: dict = Depends(verify_supabase_token),
):
    """
    Recibe una pregunta del usuario sobre un contrato y retorna la respuesta del LLM.
    El contrato debe estar en estado 'completado' (analisis terminado).
    """
    user_id = user["sub"]

    # Verificar que el contrato existe y pertenece al usuario
    contrato = await Contrato.get(_parsear_id(contrato_id))
    if not contrato or contrato.usuario_id != user_id:
        raise HTTPException(status_code=404, detail="Contrato no encontrado")

    if contrato.estado != "completado":
        raise HTTPException(
            status_code=409,
            detail=f"El contrato aún se está procesando (estado: {contrato.estado})"
        )

    # Buscar o crear sesion de chat para este contrato
    session = await ChatSession.find_one(
        ChatSession.contract_id == _parsear_id(contrato_id),
        ChatSession.user_id == user_id,
    )

    if not session:
        session = ChatSession(
            contract_id=contrato.id,
            user_id=user_id,
            messages=[],
        )
        await session.insert()

    # Obtener respuesta del LLM usando el analisis como contexto
    answer = await answer_contract_question(
        contract_id=contrato_id,
        question=body.question,
        chat_history=session.messages,
    )

    # Guardar el intercambio en el historial
    session.messages.append({"role": "user", "content": body.question, "timestamp": datetime.now(timezone.utc).isoformat()})
    session.messages.append({"role": "assistant", "content": answer, "timestamp": datetime.now(timezone.utc).isoformat()})
    session.updated_at = datetime.now(timezone.utc)
    await session.save()

    return {"answer": answer, "session_id": str(session.id)}


@router.get("/{contrato_id}/history")
async def get_chat_history(contrato_id: str, user: dict = Depends(verify_supabase_token)):
    """Retorna el historial completo de chat para un contrato."""
    user_id = user["sub"]

    session = await ChatSession.find_one(
        ChatSession.contract_id == _parsear_id(contrato_id),
        ChatSession.user_id == user_id,
    )

    if not session:
        return {"messages": []}

    return {"messages": session.messages, "session_id": str(session.id)}
