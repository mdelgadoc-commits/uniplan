"""Pruebas de UniPlan.  Ejecutar:  python -m unittest -v"""
import itertools
import os
import unittest

from uniplan.conflicts import secciones_compatibles, se_cruzan
from uniplan.graph import GrafoCompatibilidad
from uniplan.loader import cargar_catalogo, cargar_preferencias
from uniplan.models import Bloque, Curso, Preferencias, Seccion, a_minutos as t
from uniplan.search import MotorBusqueda

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def B(dia, ini, fin):
    return Bloque(dia, t(ini), t(fin))


def fuerza_bruta(cursos, prefs):
    """Referencia ingenua: prueba TODAS las combinaciones (sin podas)."""
    obl = [c.obligatorio or c.id in prefs.cursos_fijados for c in cursos]
    opciones = [([None] if not o else []) + c.secciones for c, o in zip(cursos, obl)]
    validas = set()
    for combo in itertools.product(*opciones):
        elegidas = [s for s in combo if s is not None]
        if not elegidas:
            continue
        cred = sum(c.creditos for c, s in zip(cursos, combo) if s is not None)
        if not prefs.cred_min <= cred <= prefs.cred_max:
            continue
        if all(secciones_compatibles(a, b) for a, b in itertools.combinations(elegidas, 2)):
            validas.add(frozenset(s.id for s in elegidas))
    return validas


class TestConflictos(unittest.TestCase):
    def test_solapamiento(self):
        self.assertTrue(se_cruzan(B(0, "08:00", "10:00"), B(0, "09:00", "11:00")))

    def test_borde_exacto_no_cruza(self):
        self.assertFalse(se_cruzan(B(0, "08:00", "10:00"), B(0, "10:00", "12:00")))

    def test_distinto_dia_no_cruza(self):
        self.assertFalse(se_cruzan(B(0, "08:00", "10:00"), B(1, "08:00", "10:00")))

    def test_bloque_contenido(self):
        self.assertTrue(se_cruzan(B(2, "08:00", "12:00"), B(2, "09:00", "10:00")))

    def test_secciones_multiples_bloques(self):
        a = Seccion("A", "X", (B(0, "08:00", "10:00"), B(2, "08:00", "10:00")))
        b = Seccion("B", "Y", (B(1, "08:00", "10:00"), B(2, "09:00", "11:00")))
        self.assertFalse(secciones_compatibles(a, b))   # cruzan el miércoles
        c = Seccion("C", "Z", (B(1, "08:00", "10:00"), B(3, "08:00", "10:00")))
        self.assertTrue(secciones_compatibles(a, c))


def mini():
    A = Curso("A", "A", 3, [Seccion("A1", "A", (B(0, "08:00", "10:00"),)),
                            Seccion("A2", "A", (B(0, "10:00", "12:00"),))], True)
    Bc = Curso("B", "B", 3, [Seccion("B1", "B", (B(0, "09:00", "11:00"),)),
                             Seccion("B2", "B", (B(0, "12:00", "14:00"),))], True)
    C = Curso("C", "C", 2, [Seccion("C1", "C", (B(0, "08:00", "09:00"),))])
    return [A, Bc, C], Preferencias(cred_min=6, cred_max=8, k=5)


class TestCasoMini(unittest.TestCase):
    """Caso pequeño resuelto a mano (ver informe, Prueba 1)."""

    def test_combinaciones_y_orden(self):
        cursos, prefs = mini()
        r = MotorBusqueda(cursos, prefs).buscar()
        self.assertEqual(r.total_validas, 3)
        ids = [frozenset(s.id for s in h.secciones) for h in r.horarios]
        self.assertEqual(ids, [frozenset({"A2", "B2", "C1"}),
                               frozenset({"A2", "B2"}),
                               frozenset({"A1", "B2"})])
        self.assertEqual([round(h.puntaje, 2) for h in r.horarios], [5.5, 5.0, 2.0])

    def test_imposible(self):
        A = Curso("A", "A", 3, [Seccion("A1", "A", (B(0, "08:00", "10:00"),))], True)
        Bc = Curso("B", "B", 3, [Seccion("B1", "B", (B(0, "09:00", "11:00"),))], True)
        r = MotorBusqueda([A, Bc], Preferencias(cred_min=6, cred_max=6)).buscar()
        self.assertEqual(r.total_validas, 0)
        self.assertEqual(r.horarios, [])


class TestCatalogoDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cursos = cargar_catalogo(os.path.join(DATA, "catalogo_demo.json"))
        cls.prefs = cargar_preferencias(os.path.join(DATA, "preferencias_demo.json"))

    def test_igual_que_fuerza_bruta(self):
        r = MotorBusqueda(self.cursos, self.prefs).buscar()
        self.assertEqual(r.total_validas, len(fuerza_bruta(self.cursos, self.prefs)))

    def test_resultados_validos(self):
        r = MotorBusqueda(self.cursos, self.prefs).buscar()
        for h in r.horarios:
            cursos_usados = [s.curso_id for s in h.secciones]
            self.assertEqual(len(cursos_usados), len(set(cursos_usados)))  # 1 sección/curso
            for a, b in itertools.combinations(h.secciones, 2):
                self.assertTrue(secciones_compatibles(a, b))               # sin cruces
            self.assertTrue(self.prefs.cred_min <= h.creditos <= self.prefs.cred_max)
        punt = [h.puntaje for h in r.horarios]
        self.assertEqual(punt, sorted(punt, reverse=True))                 # ordenados

    def test_obligatorios_siempre_presentes(self):
        r = MotorBusqueda(self.cursos, self.prefs).buscar()
        for h in r.horarios:
            usados = {s.curso_id for s in h.secciones}
            self.assertTrue({"MAT101", "PRG101", "FIS101"} <= usados)

    def test_curso_fijado(self):
        p = Preferencias(**{**self.prefs.__dict__, "cursos_fijados": frozenset({"COM101"})})
        r = MotorBusqueda(self.cursos, p).buscar()
        self.assertGreater(r.total_validas, 0)
        for h in r.horarios:
            self.assertIn("COM101", {s.curso_id for s in h.secciones})
        self.assertEqual(r.total_validas, len(fuerza_bruta(self.cursos, p)))

    def test_orden_voraz_no_cambia_el_conjunto(self):
        a = MotorBusqueda(self.cursos, self.prefs, orden_voraz=True).buscar()
        b = MotorBusqueda(self.cursos, self.prefs, orden_voraz=False).buscar()
        self.assertEqual(a.total_validas, b.total_validas)
        self.assertEqual(round(a.horarios[0].puntaje, 6), round(b.horarios[0].puntaje, 6))

    def test_modo_voraz_corta(self):
        r = MotorBusqueda(self.cursos, self.prefs).buscar(limite_validas=10)
        self.assertEqual(r.total_validas, 10)
        self.assertTrue(r.truncado)

    def test_grafo_simetrico(self):
        g = GrafoCompatibilidad(self.cursos)
        for a, vecinos in g.adj.items():
            for b in vecinos:
                self.assertIn(a, g.adj[b])


if __name__ == "__main__":
    unittest.main()
