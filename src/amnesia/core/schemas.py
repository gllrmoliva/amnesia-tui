from __future__ import annotations

from datetime import date as date_type
from typing import Literal

from pydantic import BaseModel, Field


class TemaTratado(BaseModel):
    titulo: str = Field(..., min_length=1)
    descripcion: str = Field(default="")


class Tarea(BaseModel):
    descripcion: str = Field(..., min_length=1)


class Acuerdo(BaseModel):
    titulo: str = Field(..., min_length=1)
    descripcion: str = Field(default="")


class ActaData(BaseModel):
    temas_tratados: list[TemaTratado] = Field(default_factory=list)
    tareas: list[Tarea] = Field(default_factory=list)
    acuerdos: list[Acuerdo] = Field(default_factory=list)
    secretario_detectado: str | None = None
    moderador_detectado: str | None = None
    asistentes_detectados: list[str] = Field(default_factory=list)


class ActaConfig(BaseModel):
    titulo: str = Field(default="ACTA DE REUNIÓN", min_length=1, max_length=200)
    organizacion: str = Field(default="GIIA", min_length=1, max_length=200)
    fecha: date_type
    asistentes: list[str] = Field(default_factory=list)
    secretario: str = ""
    moderador: str = ""
    department: str = Field(default="Célula de Capacitación")
    page_size: Literal["a4", "letter", "oficio"] = "letter"

    @property
    def secretario_stripped(self) -> str:
        return self.secretario.strip() if isinstance(self.secretario, str) else ""

    @property
    def moderador_stripped(self) -> str:
        return self.moderador.strip() if isinstance(self.moderador, str) else ""
