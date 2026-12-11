"""Capa 3: motor de búsqueda (DFS + backtracking) con orden voraz.

* Un nivel del árbol = un curso  ->  garantiza UNA sección por curso.
* Poda por cruce: se descarta la rama en cuanto una sección se cruza con
  alguna ya elegida (consulta O(1) al grafo).
* Poda por créditos: si ya no se puede llegar a cred_min o ya se pasó de
  cred_max, se corta la rama.
* Orden voraz: las secciones candidatas de cada curso se ordenan antes de
  explorarlas (menos penalización por preferencias, termina más temprano).
  Así las mejores soluciones aparecen primero.
"""
from __future__ import annotations
import heapq
import itertools
import time
from dataclasses import dataclass
from typing import List, Optional, Sequence

from .graph import GrafoCompatibilidad
from .metrics import calcular_metricas
from .models import Curso, Horario, Preferencias, Seccion
from .scoring import calcular_puntaje


@dataclass
class Resultado:
    horarios: List[Horario]      # top-K ordenados por puntaje (desc)
    total_validas: int           # combinaciones válidas encontradas
    nodos: int                   # llamadas al DFS
    podas_cruce: int
    podas_creditos: int
    tiempo_s: float
    truncado: bool               # True si se cortó por límite
    memoria_max: int = 0         # BFS: máximo de estados parciales guardados a la vez


def clave_voraz(s: Seccion, p: Preferencias):
    """Criterio voraz (decisión local): qué sección probar primero.

    1) la que menos se sale de la ventana horaria / días preferidos,
    2) la que termina más temprano,
    3) la que empieza más temprano.
    """
    fuera = 0
    for b in s.bloques:
        fuera += max(0, p.hora_ini - b.inicio) + max(0, b.fin - p.hora_fin)
    no_pref = 0
    if p.dias_pref is not None:
        no_pref = len({b.dia for b in s.bloques if b.dia not in p.dias_pref})
    return (no_pref, fuera, s.hora_fin_max, s.hora_inicio_min, s.id)


class MotorBusqueda:
    def __init__(self, cursos: Sequence[Curso], prefs: Preferencias,
                 grafo: Optional[GrafoCompatibilidad] = None,
                 orden_voraz: bool = True, max_nodos: Optional[int] = None):
        self.prefs = prefs
        self.grafo = grafo or GrafoCompatibilidad(cursos)
        self.max_nodos = max_nodos

        def obligatorio(c: Curso) -> bool:
            return c.obligatorio or c.id in prefs.cursos_fijados

        # Obligatorios primero; luego los de menos secciones (falla antes).
        self.cursos = sorted(
            cursos, key=lambda c: (not obligatorio(c), len(c.secciones), c.id))
        self.oblig = [obligatorio(c) for c in self.cursos]
        self.candidatas: List[List[Seccion]] = []
        for c in self.cursos:
            secs = list(c.secciones)
            if orden_voraz:
                secs.sort(key=lambda s: clave_voraz(s, prefs))
            self.candidatas.append(secs)

        n = len(self.cursos)
        self.suf_total = [0] * (n + 1)   # créditos máximos aún alcanzables
        self.suf_oblig = [0] * (n + 1)   # créditos obligatorios pendientes
        for i in range(n - 1, -1, -1):
            cr = self.cursos[i].creditos
            self.suf_total[i] = self.suf_total[i + 1] + cr
            self.suf_oblig[i] = self.suf_oblig[i + 1] + (cr if self.oblig[i] else 0)

    # ------------------------------------------------------------------
    def _iniciar(self, limite_validas: Optional[int]) -> None:
        self._heap: list = []
        self._contador = itertools.count()
        self._validas = 0
        self._nodos = 0
        self._p_cruce = 0
        self._p_cred = 0
        self._detener = False
        self._truncado = False
        self._limite = limite_validas

    def _cerrar(self, dt: float, memoria: int = 0) -> Resultado:
        top = [h for _, _, h in sorted(self._heap, key=lambda x: (-x[0], -x[1]))]
        return Resultado(top, self._validas, self._nodos, self._p_cruce,
                         self._p_cred, dt, self._truncado, memoria)

    def buscar(self, limite_validas: Optional[int] = None) -> Resultado:
        """DFS con backtracking (profundidad primero).

        limite_validas=None  -> exhaustivo: encuentra TODAS las válidas.
        limite_validas=N     -> modo voraz: se detiene al hallar N válidas
                                (heurística: las primeras suelen ser las mejores).
        """
        self._iniciar(limite_validas)
        t0 = time.perf_counter()
        self._dfs(0, [], 0)
        return self._cerrar(time.perf_counter() - t0)

    def buscar_bfs(self) -> Resultado:
        """BFS por niveles: expande TODOS los estados parciales de un curso antes
        de pasar al siguiente. Mismas podas y mismo resultado que el DFS, pero
        guarda toda la frontera en memoria (por eso se mide memoria_max)."""
        self._iniciar(None)
        p, n = self.prefs, len(self.cursos)
        t0 = time.perf_counter()
        frontera = [((), 0)]                 # (secciones elegidas, créditos)
        memoria = 1
        for nivel in range(n + 1):
            siguiente = []
            for elegidas, cred in frontera:
                self._nodos += 1
                if self.max_nodos is not None and self._nodos > self.max_nodos:
                    self._truncado = True
                    return self._cerrar(time.perf_counter() - t0, memoria)
                if cred + self.suf_oblig[nivel] > p.cred_max or \
                   cred + self.suf_total[nivel] < p.cred_min:
                    self._p_cred += 1
                    continue
                if nivel == n:               # estado completo
                    if elegidas:
                        self._registrar(list(elegidas), cred)
                    continue
                curso = self.cursos[nivel]
                for sec in self.candidatas[nivel]:
                    if not all(self.grafo.compatibles(sec.id, e.id) for e in elegidas):
                        self._p_cruce += 1
                        continue
                    siguiente.append((elegidas + (sec,), cred + curso.creditos))
                if not self.oblig[nivel]:
                    siguiente.append((elegidas, cred))
            memoria = max(memoria, len(siguiente))
            frontera = siguiente
        return self._cerrar(time.perf_counter() - t0, memoria)

    def _dfs(self, nivel: int, elegidas: List[Seccion], creditos: int) -> None:
        if self._detener:
            return
        self._nodos += 1
        if self.max_nodos is not None and self._nodos > self.max_nodos:
            self._truncado = self._detener = True
            return
        p = self.prefs

        # PODA por créditos
        if creditos + self.suf_oblig[nivel] > p.cred_max or \
           creditos + self.suf_total[nivel] < p.cred_min:
            self._p_cred += 1
            return

        # CASO BASE: todos los cursos decididos
        if nivel == len(self.cursos):
            if elegidas:
                self._registrar(elegidas, creditos)
            return

        curso = self.cursos[nivel]
        for sec in self.candidatas[nivel]:
            # PODA por cruce: consulta O(1) contra cada sección ya elegida
            if not all(self.grafo.compatibles(sec.id, e.id) for e in elegidas):
                self._p_cruce += 1
                continue
            elegidas.append(sec)                            # ELEGIR
            self._dfs(nivel + 1, elegidas, creditos + curso.creditos)  # EXPLORAR
            elegidas.pop()                                  # DESHACER
            if self._detener:
                return
        if not self.oblig[nivel]:                           # electivo: no tomarlo
            self._dfs(nivel + 1, elegidas, creditos)

    def _registrar(self, elegidas: List[Seccion], creditos: int) -> None:
        self._validas += 1
        m = calcular_metricas(elegidas, creditos, self.prefs)
        puntaje = calcular_puntaje(m, self.prefs)
        h = Horario(tuple(elegidas), creditos, m, puntaje)
        item = (puntaje, -next(self._contador), h)   # desempate: llegó antes
        if len(self._heap) < self.prefs.k:
            heapq.heappush(self._heap, item)         # top-K con min-heap
        else:
            heapq.heappushpop(self._heap, item)
        if self._limite is not None and self._validas >= self._limite:
            self._truncado = self._detener = True
