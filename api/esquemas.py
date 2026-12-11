"""Validación de los datos que entran a la API (el back nunca confía en el front)."""
from typing import Annotated, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field, model_validator

Dia = Literal["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"]
Hora = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Bloque = Tuple[Dia, Hora, Hora]


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=128)


class UsuarioIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=128)
    rol: Literal["admin", "docente", "alumno"]


class CursoIn(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9]{3,12}$")
    nombre: str = Field(min_length=1, max_length=100)
    creditos: int = Field(ge=1, le=12)
    obligatorio: bool = False


class DisponibilidadIn(BaseModel):
    docente_id: Optional[int] = None
    dia: Dia
    inicio: Hora
    fin: Hora


class SeccionIn(BaseModel):
    curso_id: str
    codigo: str = Field(pattern=r"^[A-Za-z0-9]{1,4}$")
    docente_id: Optional[int] = None
    bloques: List[Bloque] = Field(min_length=1, max_length=6)


class Pesos(BaseModel):
    creditos: float = Field(1.0, ge=0, le=100)
    huecos: float = Field(1.5, ge=0, le=100)
    dias: float = Field(1.0, ge=0, le=100)
    fuera: float = Field(1.0, ge=0, le=100)
    dia_no_pref: float = Field(2.0, ge=0, le=100)


class PrefsIn(BaseModel):
    cred_min: int = Field(0, ge=0, le=40)
    cred_max: int = Field(24, ge=0, le=40)
    k: int = Field(5, ge=1, le=50)
    cursos_fijados: List[str] = Field(default_factory=list, max_length=50)
    hora_ini: Hora = "08:00"
    hora_fin: Hora = "18:00"
    dias_pref: Optional[List[Dia]] = None
    tolerancia_hueco: int = Field(15, ge=0, le=240)
    pesos: Pesos = Field(default_factory=Pesos)

    @model_validator(mode="after")
    def _coherencia(self):
        if self.cred_min > self.cred_max:
            raise ValueError("cred_min no puede superar a cred_max")
        if self.hora_ini >= self.hora_fin:
            raise ValueError("hora_ini debe ser anterior a hora_fin")
        return self


class BusquedaIn(BaseModel):
    preferencias: PrefsIn
    modo: Literal["exhaustivo", "voraz"] = "exhaustivo"
    limite_validas: Optional[int] = Field(None, ge=1, le=100000)
