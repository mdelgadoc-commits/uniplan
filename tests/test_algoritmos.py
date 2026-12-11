"""Pruebas de los 4 algoritmos: DFS+backtracking, BFS, voraz puro y fuerza bruta."""
import itertools
import os
import unittest

from uniplan.conflicts import secciones_compatibles
from uniplan.fuerza_bruta import fuerza_bruta
from uniplan.loader import cargar_catalogo, cargar_preferencias
from uniplan.models import Bloque, Curso, Preferencias, Seccion, a_minutos as t
from uniplan.search import MotorBusqueda
from uniplan.voraz import voraz_puro

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def B(dia, ini, fin):
    return Bloque(dia, t(ini), t(fin))


def contraejemplo_voraz():
    """El voraz elige A1 (empata con A2 y gana por id) y deja a B sin opciones;
    A2 sí era compatible con B. Solo con retroceso se encuentra la solución."""
    A = Curso("A", "A", 3, [Seccion("A1", "A", (B(0, "08:00", "10:00"),)),
                            Seccion("A2", "A", (B(1, "08:00", "10:00"),))], True)
    Bc = Curso("B", "B", 3, [Seccion("B1", "B", (B(0, "09:00", "10:00"),)),
                             Seccion("B2", "B", (B(0, "08:00", "09:00"),))], True)
    return [A, Bc], Preferencias(cred_min=6, cred_max=6)


class TestAlgoritmosCoinciden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cursos = cargar_catalogo(os.path.join(DATA, "catalogo_demo.json"))
        cls.prefs = cargar_preferencias(os.path.join(DATA, "preferencias_demo.json"))
        cls.dfs = MotorBusqueda(cls.cursos, cls.prefs).buscar()

    def test_bfs_igual_que_dfs(self):
        r = MotorBusqueda(self.cursos, self.prefs).buscar_bfs()
        self.assertEqual(r.total_validas, self.dfs.total_validas)
        self.assertEqual(r.nodos, self.dfs.nodos)            # mismos estados explorados
        self.assertEqual([round(h.puntaje, 6) for h in r.horarios],
                         [round(h.puntaje, 6) for h in self.dfs.horarios])
        self.assertGreater(r.memoria_max, 1)                  # BFS guarda la frontera

    def test_fuerza_bruta_igual_que_dfs(self):
        r = fuerza_bruta(self.cursos, self.prefs)
        self.assertEqual(r.total_validas, self.dfs.total_validas)
        self.assertEqual([round(h.puntaje, 6) for h in r.horarios],
                         [round(h.puntaje, 6) for h in self.dfs.horarios])
        self.assertGreater(r.nodos, self.dfs.nodos)           # sin podas explora más

    def test_fuerza_bruta_con_fijados(self):
        p = Preferencias(**{**self.prefs.__dict__, "cursos_fijados": frozenset({"COM101"})})
        a = fuerza_bruta(self.cursos, p)
        b = MotorBusqueda(self.cursos, p).buscar()
        self.assertEqual(a.total_validas, b.total_validas)


class TestVorazPuro(unittest.TestCase):
    def test_horario_valido_y_no_mejor_que_el_optimo(self):
        cursos = cargar_catalogo(os.path.join(DATA, "catalogo_demo.json"))
        prefs = cargar_preferencias(os.path.join(DATA, "preferencias_demo.json"))
        opt = MotorBusqueda(cursos, prefs).buscar().horarios[0].puntaje
        r = voraz_puro(cursos, prefs)
        self.assertEqual(r.total_validas, 1)
        h = r.horarios[0]
        ids = [s.curso_id for s in h.secciones]
        self.assertEqual(len(ids), len(set(ids)))
        for a, b in itertools.combinations(h.secciones, 2):
            self.assertTrue(secciones_compatibles(a, b))
        self.assertTrue(prefs.cred_min <= h.creditos <= prefs.cred_max)
        self.assertTrue({"MAT101", "PRG101", "FIS101"} <= set(ids))
        self.assertLessEqual(h.puntaje, opt + 1e-9)           # un voraz nunca supera al óptimo

    def test_el_voraz_puede_fallar_aunque_haya_solucion(self):
        cursos, prefs = contraejemplo_voraz()
        self.assertEqual(voraz_puro(cursos, prefs).total_validas, 0)       # falla
        self.assertEqual(MotorBusqueda(cursos, prefs).buscar().total_validas, 2)   # DFS sí encuentra
        self.assertEqual(MotorBusqueda(cursos, prefs).buscar_bfs().total_validas, 2)
        self.assertEqual(fuerza_bruta(cursos, prefs).total_validas, 2)

    def test_sin_solucion_real(self):
        A = Curso("A", "A", 3, [Seccion("A1", "A", (B(0, "08:00", "10:00"),))], True)
        Bc = Curso("B", "B", 3, [Seccion("B1", "B", (B(0, "09:00", "11:00"),))], True)
        p = Preferencias(cred_min=6, cred_max=6)
        self.assertEqual(voraz_puro([A, Bc], p).total_validas, 0)

    def test_respeta_credito_maximo_y_minimo(self):
        cursos = cargar_catalogo(os.path.join(DATA, "catalogo_demo.json"))
        for cmin, cmax in ((11, 11), (11, 12), (14, 15)):
            prefs = Preferencias(cred_min=cmin, cred_max=cmax, hora_fin=16 * 60)
            r = voraz_puro(cursos, prefs)
            if r.horarios:
                self.assertTrue(cmin <= r.horarios[0].creditos <= cmax)


if __name__ == "__main__":
    unittest.main()
