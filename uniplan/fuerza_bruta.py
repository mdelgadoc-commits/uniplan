"""Algoritmo de REFERENCIA: fuerza bruta (sin podas).

Prueba TODAS las combinaciones del producto cartesiano
(secciones de cada curso, más "no tomarlo" en los electivos) y se queda con las
válidas. Sirve como línea base: el DFS con podas debe dar exactamente el mismo
conjunto de soluciones, solo que explorando mucho menos.

Complejidad: O( Π (s_i + [electivo]) · n² ) -> exponencial en n.
"""
from __future__ import annotations
import heapq
import itertools
import time
from typing import Optional, Sequence

from .graph import GrafoCompatibilidad
from .metrics import calcular_metricas
from .models import Curso, Horario, Preferencias
from .scoring import calcular_puntaje
from .search import Resultado


def fuerza_bruta(cursos: Sequence[Curso], prefs: Preferencias,
                 grafo: Optional[GrafoCompatibilidad] = None,
                 max_combos: Optional[int] = None) -> Resultado:
    grafo = grafo or GrafoCompatibilidad(cursos)
    opciones = []
    for c in cursos:
        obligatorio = c.obligatorio or c.id in prefs.cursos_fijados
        opciones.append(([] if obligatorio else [None]) + list(c.secciones))

    heap: list = []
    contador = itertools.count()
    validas = combos = 0
    truncado = False
    t0 = time.perf_counter()
    for combo in itertools.product(*opciones):
        combos += 1
        if max_combos is not None and combos > max_combos:
            truncado = True
            break
        elegidas = [s for s in combo if s is not None]
        if not elegidas:
            continue
        cred = sum(c.creditos for c, s in zip(cursos, combo) if s is not None)
        if not prefs.cred_min <= cred <= prefs.cred_max:
            continue
        if any(not grafo.compatibles(a.id, b.id)
               for a, b in itertools.combinations(elegidas, 2)):
            continue
        validas += 1
        m = calcular_metricas(elegidas, cred, prefs)
        puntaje = calcular_puntaje(m, prefs)
        item = (puntaje, -next(contador), Horario(tuple(elegidas), cred, m, puntaje))
        if len(heap) < prefs.k:
            heapq.heappush(heap, item)
        else:
            heapq.heappushpop(heap, item)
    top = [h for _, _, h in sorted(heap, key=lambda x: (-x[0], -x[1]))]
    return Resultado(top, validas, combos, 0, 0, time.perf_counter() - t0, truncado)
