"""Capa 2a: detección de cruces."""
from __future__ import annotations
from .models import Bloque, Seccion


def se_cruzan(a: Bloque, b: Bloque) -> bool:
    """Dos bloques se cruzan si son del mismo día y sus rangos se solapan.

    Desigualdad ESTRICTA: una clase que termina a las 10:00 y otra que
    empieza a las 10:00 NO se cruzan.
    """
    return a.dia == b.dia and a.inicio < b.fin and b.inicio < a.fin


def secciones_compatibles(s1: Seccion, s2: Seccion) -> bool:
    """True si ningún bloque de s1 se cruza con algún bloque de s2."""
    for b1 in s1.bloques:
        for b2 in s2.bloques:
            if se_cruzan(b1, b2):
                return False
    return True
