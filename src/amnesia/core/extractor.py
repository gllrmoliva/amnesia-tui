from __future__ import annotations

from amnesia.core.llm.base import ExtractionContext, LLMProvider
from amnesia.core.schemas import ActaConfig, ActaData


def build_context(transcript: str, config: ActaConfig) -> ExtractionContext:
    return ExtractionContext(
        transcript=transcript,
        organization=config.organizacion,
        cell_name=config.titulo,
        manual_attendees=list(config.asistentes),
        manual_secretary=config.secretario,
        manual_moderator=config.moderador,
    )


def merge_with_manual(extracted: ActaData, config: ActaConfig) -> dict:
    secretary = config.secretario.strip() or (extracted.secretario_detectado or "")
    moderator = config.moderador.strip() or (extracted.moderador_detectado or "")
    return {
        "titulo": config.titulo,
        "organizacion": config.organizacion,
        "fecha": config.fecha,
        "asistentes": config.asistentes,
        "secretario": secretary,
        "moderador": moderator,
        "department": config.department,
        "page_size": config.page_size,
        "temas_tratados": extracted.temas_tratados,
        "tareas": extracted.tareas,
        "acuerdos": extracted.acuerdos,
    }


def extract_with_provider(transcript: str, config: ActaConfig, provider: LLMProvider) -> dict:
    ctx = build_context(transcript, config)
    extracted = provider.extract_acta_data(ctx)
    return merge_with_manual(extracted, config)
