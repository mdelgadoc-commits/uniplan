"""Capa 2b: grafo de compatibilidad.

Nodos = secciones. Arista = dos secciones de CURSOS DISTINTOS que no se
cruzan. Se precalcula una vez; después preguntar si dos secciones son
compatibles es una consulta O(1) (pertenencia a un conjunto).
"""
from __future__ import annotations
from typing import Dict, Iterable, Set
from .conflicts import secciones_compatibles
from .models import Curso, Seccion


class GrafoCompatibilidad:
    def __init__(self, cursos: Iterable[Curso]):
        self.secciones: Dict[str, Seccion] = {
            s.id: s for c in cursos for s in c.secciones
        }
        self.adj: Dict[str, Set[str]] = {sid: set() for sid in self.secciones}
        self.num_aristas = 0
        self.pares_evaluados = 0
        lista = list(self.secciones.values())
        for i in range(len(lista)):
            for j in range(i + 1, len(lista)):
                a, b = lista[i], lista[j]
                if a.curso_id == b.curso_id:
                    continue  # una sola sección por curso: no se conectan
                self.pares_evaluados += 1
                if secciones_compatibles(a, b):
                    self.adj[a.id].add(b.id)
                    self.adj[b.id].add(a.id)
                    self.num_aristas += 1

    def compatibles(self, id_a: str, id_b: str) -> bool:
        return id_b in self.adj[id_a]
