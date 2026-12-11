"""Demo de UniPlan: genera los mejores horarios sin cruces.

Uso:
    python main.py                                 # DFS + backtracking (exhaustivo)
    python main.py --algoritmo bfs                 # BFS por niveles
    python main.py --algoritmo voraz-puro          # voraz sin retroceso (1 horario)
    python main.py --algoritmo fuerza-bruta        # referencia sin podas
    python main.py --voraz 50                      # DFS con corte tras 50 válidas
    python main.py --catalogo mis_cursos.json --prefs mis_prefs.json
    python main.py --png salidas/mejor.png
"""
import argparse
import os
from uniplan.fuerza_bruta import fuerza_bruta
from uniplan.graph import GrafoCompatibilidad
from uniplan.loader import cargar_catalogo, cargar_preferencias
from uniplan.search import MotorBusqueda
from uniplan.visualize import guardar_png, resumen, texto_cuadricula
from uniplan.voraz import voraz_puro

AQUI = os.path.dirname(os.path.abspath(__file__))
ALGORITMOS = ("dfs", "bfs", "voraz-puro", "fuerza-bruta")


def main():
    ap = argparse.ArgumentParser(description="UniPlan - horarios sin cruces")
    ap.add_argument("--catalogo", default=os.path.join(AQUI, "data", "catalogo_demo.json"))
    ap.add_argument("--prefs", default=os.path.join(AQUI, "data", "preferencias_demo.json"))
    ap.add_argument("--algoritmo", choices=ALGORITMOS, default="dfs")
    ap.add_argument("--voraz", type=int, default=None,
                    help="solo con dfs: detener la búsqueda tras N combinaciones válidas")
    ap.add_argument("--png", default=None, help="guardar el mejor horario como PNG")
    a = ap.parse_args()

    cursos = cargar_catalogo(a.catalogo)
    prefs = cargar_preferencias(a.prefs)
    catalogo = {c.id: c for c in cursos}

    grafo = GrafoCompatibilidad(cursos)
    print(f"Catálogo: {len(cursos)} cursos, {len(grafo.secciones)} secciones")
    print(f"Grafo de compatibilidad: {grafo.num_aristas} aristas "
          f"de {grafo.pares_evaluados} pares evaluados\n")

    if a.algoritmo == "dfs":
        r = MotorBusqueda(cursos, prefs, grafo).buscar(limite_validas=a.voraz)
        modo = "DFS + backtracking" + (f" con corte tras {a.voraz} válidas" if a.voraz else " (exhaustivo)")
    elif a.algoritmo == "bfs":
        r = MotorBusqueda(cursos, prefs, grafo).buscar_bfs()
        modo = "BFS por niveles"
    elif a.algoritmo == "voraz-puro":
        r = voraz_puro(cursos, prefs, grafo)
        modo = "Voraz puro (sin retroceso)"
    else:
        r = fuerza_bruta(cursos, prefs, grafo)
        modo = "Fuerza bruta (sin podas)"

    print(f"Algoritmo: {modo}")
    extra = f" | memoria máx. (estados): {r.memoria_max}" if r.memoria_max else ""
    print(f"Combinaciones válidas: {r.total_validas} | nodos/evaluaciones: {r.nodos} | "
          f"podas por cruce: {r.podas_cruce} | podas por créditos: {r.podas_creditos} | "
          f"tiempo: {r.tiempo_s*1000:.1f} ms{extra}\n")
    if not r.horarios:
        print("No se encontró ningún horario con estas preferencias.")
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
