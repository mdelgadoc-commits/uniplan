"""Demo de UniPlan: genera los mejores horarios sin cruces.

Uso:
    python main.py                       # demo con el catálogo de ejemplo
    python main.py --voraz 50            # modo voraz: parar a las 50 válidas
    python main.py --png salidas/mejor.png
"""
import argparse
import os
from uniplan.graph import GrafoCompatibilidad
from uniplan.loader import cargar_catalogo, cargar_preferencias
from uniplan.search import MotorBusqueda
from uniplan.visualize import guardar_png, resumen, texto_cuadricula

AQUI = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser(description="UniPlan - horarios sin cruces")
    ap.add_argument("--catalogo", default=os.path.join(AQUI, "data", "catalogo_demo.json"))
    ap.add_argument("--prefs", default=os.path.join(AQUI, "data", "preferencias_demo.json"))
    ap.add_argument("--voraz", type=int, default=None,
                    help="detener la búsqueda tras N combinaciones válidas")
    ap.add_argument("--png", default=None, help="guardar el mejor horario como PNG")
    a = ap.parse_args()

    cursos = cargar_catalogo(a.catalogo)
    prefs = cargar_preferencias(a.prefs)
    catalogo = {c.id: c for c in cursos}

    grafo = GrafoCompatibilidad(cursos)
    n_sec = len(grafo.secciones)
    print(f"Catálogo: {len(cursos)} cursos, {n_sec} secciones")
    print(f"Grafo de compatibilidad: {grafo.num_aristas} aristas "
          f"de {grafo.pares_evaluados} pares evaluados\n")

    motor = MotorBusqueda(cursos, prefs, grafo)
    r = motor.buscar(limite_validas=a.voraz)
    modo = "voraz (corte temprano)" if a.voraz else "exhaustivo"
    print(f"Modo: {modo}")
    print(f"Combinaciones válidas: {r.total_validas} | nodos DFS: {r.nodos} | "
          f"podas por cruce: {r.podas_cruce} | podas por créditos: {r.podas_creditos} | "
          f"tiempo: {r.tiempo_s*1000:.1f} ms\n")

    for i, h in enumerate(r.horarios, 1):
        print(f"=== Alternativa {i} ===")
        print(resumen(h, catalogo))
        if i == 1:
            print(texto_cuadricula(h, catalogo))
        print()
    if a.png and r.horarios:
        guardar_png(r.horarios[0], catalogo, a.png, "UniPlan - mejor alternativa")
        print(f"PNG guardado en {a.png}")


if __name__ == "__main__":
    main()
