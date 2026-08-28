from __future__ import annotations

from amnesia.core.llm.base import ExtractionContext

SYSTEM_PROMPT = (
    "Eres un asistente especializado en redactar actas de reunión en español. "
    "Recibes la transcripción de una reunión y debes extraer información estructurada. "
    "Devuelves EXCLUSIVAMENTE un objeto JSON válido, sin texto adicional, sin markdown, sin "
    "bloques de código. El JSON debe coincidir exactamente con el esquema indicado por el usuario."
)


def build_user_prompt(ctx: ExtractionContext) -> str:
    attendees_str = ", ".join(ctx.manual_attendees) if ctx.manual_attendees else "(no provistos)"
    secretary_str = ctx.manual_secretary or "(no provisto)"
    moderator_str = ctx.manual_moderator or "(no provisto)"

    return f"""\
Contexto de la reunión:
- Organización: {ctx.organization}
- Célula / grupo: {ctx.cell_name}
- Asistentes provistos por el usuario: {attendees_str}
- Secretario provisto: {secretary_str}
- Moderador provisto: {moderator_str}

Esquema JSON (respeta los nombres de campo exactamente):
{{
  "temas_tratados": [{{ "titulo": "string", "descripcion": "string" }}],
  "tareas": [{{ "descripcion": "string" }}],
  "acuerdos": [{{ "titulo": "string", "descripcion": "string" }}],
  "secretario_detectado": "string|null",
  "moderador_detectado": "string|null",
  "asistentes_detectados": ["string"]
}}

Reglas:
- Detecta los temas tratados, tareas y acuerdos discutidos en la transcripción.
- En "asistentes_detectados" incluye todos los nombres de personas que detectes en la transcripción
  (este campo es solo informativo; el frontend impondrá su propia lista).
- En "secretario_detectado" y "moderador_detectado" incluye el nombre de quien cumplió ese rol si
  la transcripción lo menciona; en caso contrario, devuelve null.
- Las descripciones deben ser frases concisas, en español, que resuman el punto tratado.
- Si una sección no aparece en la transcripción, devuelve una lista vacía.
- No incluyas campos extra. No envuelvas el JSON en markdown.

Transcripción:
\"\"\"
{ctx.transcript}
\"\"\"
"""
