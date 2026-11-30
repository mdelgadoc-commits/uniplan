"""Pruebas de rendimiento con catálogos sintéticos (semilla fija = reproducible).

Uso: python benchmark.py
"""
import random
from uniplan.graph import GrafoCompatibilidad
from uniplan.models import Bloque, Curso, Preferencias, Seccion
from uniplan.search import MotorBusqueda


def catalogo_sintetico(n, s, semilla=7, n_oblig=None):
    rnd = random.Random(semilla)
    cursos = []
    for i in range(n):
        secs = []
        for j in range(s):
            d1, d2 = rnd.sample(range(5), 2)
            ini = rnd.choice(range(8, 17)) * 60
            secs.append(Seccion(f"C{i:02d}-{j}", f"C{i:02d}",
                                (Bloque(d1, ini, ini + 120), Bloque(d2, ini, ini + 120))))
        cursos.append(Curso(f"C{i:02d}", f"Curso {i}", 3, secs, obligatorio=(i < (n // 3 if n_oblig is None else n_oblig))))
    return cursos


def main():
    print("== Poda vs. espacio total (modo exhaustivo) ==")
    print(f"{'n':>3} {'s':>2} {'espacio':>14} {'nodos DFS':>10} {'válidas':>9} {'ms':>8}")
    for n in (6, 8, 10, 12):
        s = 4
        cursos = catalogo_sintetico(n, s)
        prefs = Preferencias(cred_min=3 * (n // 2), cred_max=3 * n, k=5)
        g = GrafoCompatibilidad(cursos)
        espacio = 1
        for c in cursos:
            espacio *= (s if c.obligatorio else s + 1)
        r = MotorBusqueda(cursos, prefs, g).buscar()
        print(f"{n:>3} {s:>2} {espacio:>14,} {r.nodos:>10,} {r.total_validas:>9,} {r.tiempo_s*1000:>8.1f}")

    print("\n== Voraz (corte temprano) vs. exhaustivo, catálogo n=12, s=4 ==")
    cursos = catalogo_sintetico(12, 4)
    prefs = Preferencias(cred_min=18, cred_max=36, k=5, hora_ini=8*60, hora_fin=16*60)
    g = GrafoCompatibilidad(cursos)
    ex = MotorBusqueda(cursos, prefs, g).buscar()
    mejor = ex.horarios[0].puntaje
    print(f"{'modo':<22} {'válidas':>9} {'nodos':>9} {'ms':>8} {'mejor puntaje':>14} {'% del óptimo':>13}")
    print(f"{'exhaustivo':<22} {ex.total_validas:>9,} {ex.nodos:>9,} {ex.tiempo_s*1000:>8.1f} {mejor:>14.2f} {'100.0':>13}")
    for lim in (10, 100, 1000):
        r = MotorBusqueda(cursos, prefs, g).buscar(limite_validas=lim)
        print(f"{'voraz, límite '+str(lim):<22} {r.total_validas:>9,} {r.nodos:>9,} {r.tiempo_s*1000:>8.1f} "
              f"{r.horarios[0].puntaje:>14.2f} {100*r.horarios[0].puntaje/mejor:>13.1f}")

    print("\n== Catálogo grande: 30 cursos x 5 secciones (150 secciones, 4 obligatorios) ==")
    cursos = catalogo_sintetico(30, 5, n_oblig=4)
    prefs = Preferencias(cred_min=30, cred_max=45, k=5, hora_ini=8*60, hora_fin=16*60)
    g = GrafoCompatibilidad(cursos)
    espacio = 1
    for c in cursos:
        espacio *= (5 if c.obligatorio else 6)
    print(f"grafo: {g.num_aristas:,} aristas de {g.pares_evaluados:,} pares")
    print(f"espacio total sin podar: {espacio:.2e} combinaciones")
    r = MotorBusqueda(cursos, prefs, g).buscar(limite_validas=1000)
    print(f"voraz, límite 1000 : {r.total_validas:,} válidas, {r.nodos:,} nodos, "
          f"{r.tiempo_s*1000:.1f} ms, mejor puntaje {r.horarios[0].puntaje:.2f}")
    r = MotorBusqueda(cursos, prefs, g, max_nodos=1_000_000).buscar()
    print(f"exhaustivo (tope 1M nodos): {r.total_validas:,} válidas, {r.nodos:,} nodos, "
          f"{r.tiempo_s:.1f} s, {'TRUNCADO (no terminó)' if r.truncado else 'terminó'}")


if __name__ == "__main__":
    main()
