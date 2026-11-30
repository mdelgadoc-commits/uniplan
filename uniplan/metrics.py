"""Capa 4a: métricas de un horario (huecos, días, entrada/salida, créditos)."""
from __future__ import annotations
from typing import Dict, Sequence
from .models import Preferencias, Seccion


def calcular_metricas(secciones: Sequence[Seccion], creditos: int,
                      prefs: Preferencias) -> Dict:
    por_dia: Dict[int, list] = {}
    for s in secciones:
        for b in s.bloques:
            por_dia.setdefault(b.dia, []).append(b)

    huecos_min = 0
    n_huecos = 0
    fuera_min = 0
    for dia, bloques in por_dia.items():
        bloques.sort(key=lambda b: b.inicio)
        for a, b in zip(bloques, bloques[1:]):
            espera = b.inicio - a.fin
            if espera > prefs.tolerancia_hueco:
                huecos_min += espera
                n_huecos += 1
        for b in bloques:
            fuera_min += max(0, prefs.hora_ini - b.inicio)
            fuera_min += max(0, b.fin - prefs.hora_fin)

    dias = sorted(por_dia)
    todos = [b for bs in por_dia.values() for b in bs]
    dias_no_pref = 0
    if prefs.dias_pref is not None:
        dias_no_pref = sum(1 for d in dias if d not in prefs.dias_pref)

    return {
        "creditos": creditos,
        "dias": dias,
        "n_dias": len(dias),
        "huecos_min": huecos_min,
        "n_huecos": n_huecos,
        "fuera_min": fuera_min,
        "dias_no_pref": dias_no_pref,
        "hora_entrada": min(b.inicio for b in todos),
        "hora_salida": max(b.fin for b in todos),
    }
