"""Algoritmo 2: VORAZ PURO (greedy) — construye UN horario sin retroceder.

Estrategia de diseño: algoritmo voraz. Cada decisión es local e irrevocable:

  Fase 1 (cursos obligatorios): se toman primero los que tienen menos secciones
         (los más restringidos) y de cada uno se elige la primera sección
         compatible según el criterio voraz (clave_voraz).
  Fase 2 (electivos): mientras quepa en cred_max, se agrega la sección que MÁS
         mejora el puntaje en ese momento (ganancia marginal). Se detiene
         cuando ninguna mejora el puntaje y ya se alcanzó cred_min.

Complejidad: polinómica, O(n^3 · s · b log b) en el peor caso (n cursos,
s secciones por curso, b bloques por sección). No explora alternativas, por
eso es rápido pero PUEDE FALLAR aunque exista solución (ver tests).
"""
from __future__ import annotations
import time
from typing import List, Optional, Sequence

from .graph import GrafoCompatibilidad
from .metrics import calcular_metricas
from .models import Curso, Horario, Preferencias, Seccion
from .scoring import calcular_puntaje
from .search import Resultado, clave_voraz


def _puntaje(secs: Sequence[Seccion], creditos: int, prefs: Preferencias) -> float:
    return calcular_puntaje(calcular_metricas(secs, creditos, prefs), prefs)


def voraz_puro(cursos: Sequence[Curso], prefs: Preferencias,
               grafo: Optional[GrafoCompatibilidad] = None) -> Resultado:
    t0 = time.perf_counter()
    grafo = grafo or GrafoCompatibilidad(cursos)
    evaluaciones = 0

    def fallo() -> Resultado:
        return Resultado([], 0, evaluaciones, 0, 0, time.perf_counter() - t0, False)

    def compatible(sec: Seccion, elegidas: List[Seccion]) -> bool:
        return all(grafo.compatibles(sec.id, e.id) for e in elegidas)

    es_oblig = lambda c: c.obligatorio or c.id in prefs.cursos_fijados
    obligatorios = sorted((c for c in cursos if es_oblig(c)),
                          key=lambda c: (len(c.secciones), c.id))
    electivos = sorted((c for c in cursos if not es_oblig(c)), key=lambda c: c.id)

    elegidas: List[Seccion] = []
    creditos = 0

    # Fase 1: obligatorios, sin retroceso
    for c in obligatorios:
        for sec in sorted(c.secciones, key=lambda s: clave_voraz(s, prefs)):
            evaluaciones += 1
            if compatible(sec, elegidas):
                elegidas.append(sec)
                creditos += c.creditos
                break
        else:
            return fallo()          # ninguna sección cabe: el voraz no puede retroceder
    if creditos > prefs.cred_max:
        return fallo()

    # Fase 2: electivos por mejora marginal del puntaje
    actual = _puntaje(elegidas, creditos, prefs) if elegidas else float("-inf")
    restantes = list(electivos)
    while restantes:
        mejor = None                                 # (puntaje, curso, sección)
        for c in restantes:
            if creditos + c.creditos > prefs.cred_max:
                continue
            for sec in sorted(c.secciones, key=lambda s: clave_voraz(s, prefs)):
                evaluaciones += 1
                if not compatible(sec, elegidas):
                    continue
                p = _puntaje(elegidas + [sec], creditos + c.creditos, prefs)
                if mejor is None or p > mejor[0]:
                    mejor = (p, c, sec)
        if mejor is None:
            break
        if mejor[0] <= actual and creditos >= prefs.cred_min:
            break                                    # ya no mejora y ya se cumple el mínimo
        actual, c, sec = mejor
        elegidas.append(sec)
        creditos += c.creditos
        restantes.remove(c)

    if not elegidas or creditos < prefs.cred_min:
        return fallo()
    m = calcular_metricas(elegidas, creditos, prefs)
    h = Horario(tuple(elegidas), creditos, m, calcular_puntaje(m, prefs))
    return Resultado([h], 1, evaluaciones, 0, 0, time.perf_counter() - t0, False)
