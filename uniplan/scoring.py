"""Capa 4b: función de puntaje con pesos configurables (mayor = mejor)."""
from __future__ import annotations
from typing import Dict
from .models import Preferencias


def calcular_puntaje(m: Dict, p: Preferencias) -> float:
    return (
        p.peso_creditos * m["creditos"]
        - p.peso_huecos * (m["huecos_min"] / 60)
        - p.peso_dias * m["n_dias"]
        - p.peso_fuera * (m["fuera_min"] / 60)
        - p.peso_dia_no_pref * m["dias_no_pref"]
    )
