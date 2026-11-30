"""Capa 1: modelos de dominio.

El tiempo se representa como enteros (minutos desde las 00:00) y el día como
un número (0 = Lun ... 5 = Sáb). Comparar enteros evita errores de formato.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Tuple

DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"]


def a_minutos(hhmm: str) -> int:
    """'08:30' -> 510"""
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def a_texto(minutos: int) -> str:
    """510 -> '08:30'"""
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


@dataclass(frozen=True)
class Bloque:
    """Un tramo de clase: (día, inicio, fin) en minutos."""
    dia: int
    inicio: int
    fin: int

    def __post_init__(self):
        if not 0 <= self.dia < len(DIAS):
            raise ValueError(f"Día inválido: {self.dia}")
        if self.inicio >= self.fin:
            raise ValueError("El bloque debe terminar después de empezar")


@dataclass(frozen=True)
class Seccion:
    """Una sección de un curso. Puede tener varios bloques (varios días)."""
    id: str
    curso_id: str
    bloques: Tuple[Bloque, ...]
    docente: str = ""

    @property
    def hora_fin_max(self) -> int:
        return max(b.fin for b in self.bloques)

    @property
    def hora_inicio_min(self) -> int:
        return min(b.inicio for b in self.bloques)


@dataclass
class Curso:
    id: str
    nombre: str
    creditos: int
    secciones: List[Seccion]
    obligatorio: bool = False


@dataclass
class Preferencias:
    cred_min: int = 0
    cred_max: int = 24
    k: int = 5                                   # cuántas alternativas devolver
    cursos_fijados: FrozenSet[str] = frozenset() # cursos que SÍ o SÍ se llevan
    hora_ini: int = 8 * 60                       # hora de entrada deseada
    hora_fin: int = 18 * 60                      # hora de salida deseada
    dias_pref: Optional[FrozenSet[int]] = None   # None = cualquier día
    tolerancia_hueco: int = 15                   # minutos de espera "gratis"
    # pesos de la función de puntaje
    peso_creditos: float = 1.0
    peso_huecos: float = 1.5      # por hora muerta
    peso_dias: float = 1.0        # por día ocupado
    peso_fuera: float = 1.0       # por hora fuera de la ventana horaria
    peso_dia_no_pref: float = 2.0 # por día ocupado que no es preferido


@dataclass
class Horario:
    """Una combinación válida de secciones, con sus métricas y puntaje."""
    secciones: Tuple[Seccion, ...]
    creditos: int
    metricas: Dict = field(default_factory=dict)
    puntaje: float = 0.0
