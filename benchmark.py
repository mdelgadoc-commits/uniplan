"""Análisis experimental de UniPlan.

Compara 4 algoritmos sobre catálogos sintéticos reproducibles (semillas fijas):
  * fuerza bruta (referencia, sin podas)
  * DFS + backtracking con orden voraz
  * BFS por niveles
  * voraz puro (sin retroceso)

Cada tiempo es la MEDIANA de varias repeticiones; cada punto del gráfico es la
mediana (o promedio, según se indica) sobre varias semillas.

Uso:  python benchmark.py            # completo (tarda unos minutos)
      python benchmark.py --rapido   # versión corta para probar
Salidas: salidas/benchmark_resultados.json y salidas/graficas/*.png
"""
import argparse
import json
import os
import random
import statistics as st
import time

from uniplan.fuerza_bruta import fuerza_bruta
from uniplan.graph import GrafoCompatibilidad
from uniplan.models import Bloque, Curso, Preferencias, Seccion
from uniplan.search import MotorBusqueda
from uniplan.voraz import voraz_puro

AQUI = os.path.dirname(os.path.abspath(__file__))
S = 4  # secciones por curso


def catalogo_sintetico(n, s, semilla, n_oblig=None):
    rnd = random.Random(semilla)
    cursos = []
    for i in range(n):
        secs = []
        for j in range(s):
            d1, d2 = rnd.sample(range(5), 2)
            ini = rnd.choice(range(8, 17)) * 60
            secs.append(Seccion(f"C{i:02d}-{j}", f"C{i:02d}",
                                (Bloque(d1, ini, ini + 120), Bloque(d2, ini, ini + 120))))
        cursos.append(Curso(f"C{i:02d}", f"Curso {i}", 3, secs,
                            obligatorio=(i < (n // 3 if n_oblig is None else n_oblig))))
    return cursos


def cfg_A(n):
    """Escenario A «carga proporcional»: 1/3 de los cursos son obligatorios y los
    créditos pedidos crecen con n. Las restricciones se endurecen al crecer n."""
    return n // 3, Preferencias(cred_min=3 * (n // 2), cred_max=3 * n, k=5,
                                hora_ini=8 * 60, hora_fin=16 * 60)


def cfg_B(n):
    """Escenario B «matrícula realista»: 3 obligatorios, carga de 12 a 18 créditos
    y una oferta de electivos que crece con n."""
    return 3, Preferencias(cred_min=12, cred_max=18, k=5, hora_ini=8 * 60, hora_fin=16 * 60)


ESCENARIOS = {
    "A": {"nombre": "carga proporcional", "cfg": cfg_A, "tamanos": [4, 6, 8, 10, 12, 14, 16],
          "semillas": [1, 2, 3, 4, 5], "reps": 3, "bf_max": 8},
    "B": {"nombre": "matrícula realista", "cfg": cfg_B, "tamanos": [6, 8, 10, 14, 18, 22, 26, 30],
          "semillas": [1, 2, 3], "reps": 2, "bf_max": 8},
}


def espacio(cursos):
    e = 1
    for c in cursos:
        e *= len(c.secciones) if c.obligatorio else len(c.secciones) + 1
    return e


def entorno():
    """Datos de la máquina donde se midió (se imprimen en el informe)."""
    import platform
    cpu = platform.processor()
    try:
        for linea in open("/proc/cpuinfo", encoding="utf-8"):
            if linea.startswith("model name"):
                cpu = linea.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {"python": platform.python_version(), "sistema": platform.platform(),
            "cpu": cpu or platform.machine(), "nucleos": os.cpu_count()}


def medir(fn, reps):
    """Devuelve (mediana de tiempos en ms, último resultado)."""
    tiempos, ultimo = [], None
    for _ in range(reps):
        t0 = time.perf_counter()
        ultimo = fn()
        tiempos.append((time.perf_counter() - t0) * 1000)
    return st.median(tiempos), ultimo


# ---------------------------------------------------------------- experimentos
def exp_escalabilidad(cfg, tamanos, semillas, reps, bf_max):
    filas = []
    for n in tamanos:
        for sem in semillas:
            n_oblig, prefs = cfg(n)
            cursos = catalogo_sintetico(n, S, sem, n_oblig)
            t_graf, g = medir(lambda: GrafoCompatibilidad(cursos), reps)
            f = {"n": n, "semilla": sem, "espacio": espacio(cursos), "grafo_ms": t_graf}
            f["dfs_ms"], dfs = medir(lambda: MotorBusqueda(cursos, prefs, g).buscar(), reps)
            f["bfs_ms"], bfs = medir(lambda: MotorBusqueda(cursos, prefs, g).buscar_bfs(), reps)
            f["vor_ms"], vor = medir(lambda: voraz_puro(cursos, prefs, g), reps)
            f.update(validas=dfs.total_validas, dfs_nodos=dfs.nodos, bfs_frontera=bfs.memoria_max,
                     vor_evals=vor.nodos, factible=dfs.total_validas > 0)
            ok = dfs.total_validas == bfs.total_validas and \
                [round(h.puntaje, 6) for h in dfs.horarios] == [round(h.puntaje, 6) for h in bfs.horarios]
            if n <= bf_max:
                f["bf_ms"], bf = medir(lambda: fuerza_bruta(cursos, prefs, g), 1)
                f["bf_combos"] = bf.nodos
                ok = ok and bf.total_validas == dfs.total_validas and \
                    [round(h.puntaje, 6) for h in bf.horarios] == [round(h.puntaje, 6) for h in dfs.horarios]
            f["exactos_coinciden"] = ok
            f["vor_exito"] = bool(vor.horarios)
            opt = dfs.horarios[0].puntaje if dfs.horarios else None
            f["vor_ratio"] = (vor.horarios[0].puntaje / opt) if (vor.horarios and opt and opt > 0) else None
            filas.append(f)
            print(f"  n={n:>2} semilla={sem}: válidas={dfs.total_validas:>6} dfs={f['dfs_ms']:8.1f} ms "
                  f"bfs={f['bfs_ms']:8.1f} ms voraz={f['vor_ms']:6.2f} ms "
                  f"{'bf=%.0f ms' % f['bf_ms'] if 'bf_ms' in f else ''}", flush=True)
    return filas


def exp_corte(n, semillas, limites, reps):
    """Calidad del DFS con corte temprano, con y sin orden voraz."""
    res = []
    for sem in semillas:
        n_oblig, prefs = cfg_A(n)
        cursos = catalogo_sintetico(n, S, sem, n_oblig)
        g = GrafoCompatibilidad(cursos)
        opt = MotorBusqueda(cursos, prefs, g).buscar()
        if not opt.horarios or opt.horarios[0].puntaje <= 0:
            continue
        for orden in (True, False):
            for lim in limites:
                ms, r = medir(lambda: MotorBusqueda(cursos, prefs, g, orden_voraz=orden)
                              .buscar(limite_validas=lim), reps)
                res.append({"n": n, "semilla": sem, "orden_voraz": orden, "limite": lim, "ms": ms,
                            "ratio": r.horarios[0].puntaje / opt.horarios[0].puntaje if r.horarios else 0.0})
    return res


# -------------------------------------------------------------------- reportes
def med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def tabla(filas, tamanos):
    print(f"\n{'n':>3} {'inst.':>5} {'espacio':>13} {'FB (ms)':>9} {'DFS (ms)':>9} {'BFS (ms)':>9} "
          f"{'Voraz (ms)':>10} {'nodos DFS':>10} {'frontera BFS':>12} {'éxito voraz':>11} {'% óptimo':>9}")
    resumen = []
    for n in tamanos:
        fs = [f for f in filas if f["n"] == n]
        fact = [f for f in fs if f["factible"]]
        exito = sum(f["vor_exito"] for f in fact) / len(fact) if fact else None
        ratios = [f["vor_ratio"] for f in fs if f["vor_ratio"] is not None]
        r = {"n": n, "instancias": len(fs), "factibles": len(fact), "espacio": med([f["espacio"] for f in fs]),
             "bf_ms": med([f.get("bf_ms") for f in fs]), "dfs_ms": med([f["dfs_ms"] for f in fs]),
             "bfs_ms": med([f["bfs_ms"] for f in fs]), "vor_ms": med([f["vor_ms"] for f in fs]),
             "dfs_nodos": med([f["dfs_nodos"] for f in fs]), "bfs_frontera": med([f["bfs_frontera"] for f in fs]),
             "vor_exito": exito, "vor_ratio": (sum(ratios) / len(ratios)) if ratios else None,
             "validas": med([f["validas"] for f in fs]), "grafo_ms": med([f["grafo_ms"] for f in fs])}
        resumen.append(r)
        fb = f"{r['bf_ms']:9.1f}" if r["bf_ms"] is not None else f"{'-':>9}"
        print(f"{n:>3} {len(fs):>5} {int(r['espacio']):>13,} {fb} {r['dfs_ms']:>9.1f} {r['bfs_ms']:>9.1f} "
              f"{r['vor_ms']:>10.2f} {r['dfs_nodos']:>10,.0f} {r['bfs_frontera']:>12,.0f} "
              f"{(str(round(100*exito))+'%') if exito is not None else '-':>11} "
              f"{(format(100*r['vor_ratio'],'.1f')+'%') if r['vor_ratio'] else '-':>9}")
    return resumen


def ajustes(resumen):
    """Compara dos modelos para los nodos del DFS: potencia (a·n^k) y exponencial (a·b^n)."""
    import numpy as np
    ns = np.array([r["n"] for r in resumen], float)
    y = np.log(np.array([r["dfs_nodos"] for r in resumen], float))
    def r2(x):
        c = np.polyfit(x, y, 1)
        res = y - np.polyval(c, x)
        return c, 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum()
    (kp, _), r2p = r2(np.log(ns))
    (kb, _), r2e = r2(ns)
    return {"exponente_potencia": float(kp), "r2_potencia": float(r2p),
            "base_exponencial": float(np.exp(kb)), "r2_exponencial": float(r2e)}


def graficas(datos, corte, carpeta):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    os.makedirs(carpeta, exist_ok=True)
    est = {"bf": ("Fuerza bruta", "#d62728", "o"), "dfs": ("DFS + backtracking", "#1f77b4", "s"),
           "bfs": ("BFS por niveles", "#2ca02c", "^"), "vor": ("Voraz puro", "#ff7f0e", "D")}
    esc = [k for k in ("A", "B") if k in datos]

    def paneles(titulo, archivo, dibujar, ylabel, logy=True):
        fig, axs = plt.subplots(1, len(esc), figsize=(6.2 * len(esc), 4.4), squeeze=False)
        for ax, k in zip(axs[0], esc):
            dibujar(ax, datos[k]["resumen"])
            ax.set_title(f"Escenario {k}: {ESCENARIOS[k]['nombre']}", fontsize=10)
            ax.set_xlabel("Cursos ofertados (n)"); ax.set_ylabel(ylabel); ax.grid(alpha=.3)
            if logy:
                ax.set_yscale("log")
            ax.legend(fontsize=8)
        fig.suptitle(titulo, fontsize=12)
        fig.tight_layout(); fig.savefig(os.path.join(carpeta, archivo), dpi=150); plt.close(fig)

    def tiempo(ax, res):
        for k, (nom, col, mk) in est.items():
            pts = [(r["n"], r[k + "_ms"]) for r in res if r.get(k + "_ms") is not None]
            if pts:
                ax.plot(*zip(*pts), marker=mk, color=col, label=nom)
    paneles("Tiempo de ejecución según el tamaño de entrada", "1_tiempo_vs_n.png", tiempo, "Tiempo (ms, escala log)")

    def poda(ax, res):
        ns = [r["n"] for r in res]
        ax.plot(ns, [r["espacio"] for r in res], marker="o", color="#d62728", label="Espacio total (fuerza bruta)")
        ax.plot(ns, [r["dfs_nodos"] for r in res], marker="s", color="#1f77b4", label="Nodos explorados (DFS con poda)")
    paneles("Efecto de la poda", "2_poda_nodos.png", poda, "Combinaciones / nodos (escala log)")

    def memoria(ax, res):
        ns = [r["n"] for r in res]
        ax.plot(ns, [r["bfs_frontera"] for r in res], marker="^", color="#2ca02c", label="BFS: estados guardados a la vez")
        ax.plot(ns, ns, linestyle="--", color="#1f77b4", label="DFS: profundidad máxima (≈ n)")
    paneles("Memoria: BFS vs DFS", "5_memoria_bfs.png", memoria, "Estados en memoria (escala log)")

    def calidad(ax, res):
        pts = [(r["n"], 100 * r["vor_exito"]) for r in res if r["vor_exito"] is not None]
        ax.bar([p[0] for p in pts], [p[1] for p in pts], color="#ffbb78", width=1.2, label="% de instancias con solución")
        pts = [(r["n"], 100 * r["vor_ratio"]) for r in res if r["vor_ratio"]]
        if pts:
            ax.plot(*zip(*pts), marker="D", color="#ff7f0e", label="% del puntaje óptimo")
        ax.set_ylim(0, 110)
    paneles("Calidad del voraz puro", "3_calidad_voraz_puro.png", calidad, "%", logy=False)

    if "B" in datos:                                        # ajuste potencia vs exponencial
        res = datos["B"]["resumen"]; aj = datos["B"]["ajuste"]
        ns = np.array([r["n"] for r in res], float); y = np.array([r["dfs_nodos"] for r in res], float)
        fig, ax = plt.subplots(figsize=(6.6, 4.4))
        ax.loglog(ns, y, "s", color="#1f77b4", label="Nodos medidos (DFS)")
        xs = np.linspace(ns.min(), ns.max(), 100)
        c = np.polyfit(np.log(ns), np.log(y), 1)
        ax.loglog(xs, np.exp(np.polyval(c, np.log(xs))), "-", color="#1f77b4", alpha=.6,
                  label=f"Ajuste potencia: n^{aj['exponente_potencia']:.1f}  (R²={aj['r2_potencia']:.3f})")
        ax.set_xlabel("Cursos ofertados (n, escala log)"); ax.set_ylabel("Nodos (escala log)")
        ax.set_title("Escenario B: el costo crece como potencia de n, no exponencialmente\n"
                     f"(ajuste exponencial: R²={aj['r2_exponencial']:.3f})", fontsize=10)
        ax.grid(alpha=.3, which="both"); ax.legend(fontsize=8)
        fig.tight_layout(); fig.savefig(os.path.join(carpeta, "6_ajuste_complejidad_B.png"), dpi=150); plt.close(fig)

    if corte:
        fig, ax = plt.subplots(figsize=(7, 4.4))
        lims = sorted({c["limite"] for c in corte})
        for orden, col, nom in ((True, "#1f77b4", "Con orden voraz"), (False, "#7f7f7f", "Sin orden (orden original)")):
            ys = [100 * st.mean(c["ratio"] for c in corte if c["orden_voraz"] == orden and c["limite"] == l) for l in lims]
            ax.plot(lims, ys, marker="o", color=col, label=nom)
        ax.axhline(0, color="k", linewidth=.6)
        ax.set_xscale("log"); ax.set_xlabel("Límite de combinaciones válidas antes de cortar (escala log)")
        ax.set_ylabel("% del puntaje óptimo"); ax.set_title("DFS con corte temprano: ¿ayuda el orden voraz?")
        ax.grid(alpha=.3); ax.legend()
        fig.tight_layout(); fig.savefig(os.path.join(carpeta, "4_corte_temprano.png"), dpi=150); plt.close(fig)


def correr_escenario(k, rapido):
    e = ESCENARIOS[k]
    tam, sem, reps, bf = e["tamanos"], e["semillas"], e["reps"], e["bf_max"]
    if rapido:
        tam, sem, reps, bf = tam[:4], sem[:2], 1, 6
    print(f"== Escenario {k} ({e['nombre']}): n={tam}, {len(sem)} semillas, {reps} repeticiones ==")
    filas = exp_escalabilidad(e["cfg"], tam, sem, reps, bf)
    assert all(f["exactos_coinciden"] for f in filas), "¡Los algoritmos exactos NO coinciden!"
    print("\nVerificación: DFS, BFS y fuerza bruta (donde se corrió) devolvieron las mismas soluciones en todas las instancias.")
    resumen = tabla(filas, tam)
    aj = ajustes(resumen)
    print(f"\nAjuste de los nodos del DFS: potencia n^{aj['exponente_potencia']:.2f} (R²={aj['r2_potencia']:.3f}) "
          f"vs exponencial {aj['base_exponencial']:.2f}^n (R²={aj['r2_exponencial']:.3f})")
    return {"entorno": entorno(), "filas": filas, "resumen": resumen, "ajuste": aj}


def correr_corte(rapido):
    n = 10 if rapido else 12
    sem = [1, 2] if rapido else [1, 2, 3, 4, 5]
    print(f"== Corte temprano (escenario A, n={n}, {len(sem)} semillas) ==")
    corte = exp_corte(n, sem, [10, 100, 1000, 10000], 1 if rapido else 3)
    print(f"{'orden voraz':<12} {'límite':>7} {'% óptimo (prom.)':>17} {'ms (mediana)':>13}")
    for orden in (True, False):
        for lim in sorted({c['limite'] for c in corte}):
            xs = [c for c in corte if c["orden_voraz"] == orden and c["limite"] == lim]
            print(f"{'sí' if orden else 'no':<12} {lim:>7} {100*st.mean(c['ratio'] for c in xs):>16.1f}% {st.median(c['ms'] for c in xs):>13.2f}")
    return corte


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapido", action="store_true", help="versión corta para probar")
    ap.add_argument("--solo", choices=["A", "B", "corte", "graficas"],
                    help="correr una sola parte (cada parte guarda su JSON)")
    a = ap.parse_args()
    sal = os.path.join(AQUI, "salidas")
    os.makedirs(sal, exist_ok=True)
    ruta = lambda k: os.path.join(sal, f"bench_{k}.json")
    partes = [a.solo] if a.solo else ["A", "B", "corte", "graficas"]
    for p in partes:
        if p in ("A", "B"):
            json.dump(correr_escenario(p, a.rapido), open(ruta(p), "w", encoding="utf-8"), indent=1)
        elif p == "corte":
            json.dump(correr_corte(a.rapido), open(ruta(p), "w", encoding="utf-8"), indent=1)
        else:
            datos = {k: json.load(open(ruta(k), encoding="utf-8")) for k in ("A", "B") if os.path.exists(ruta(k))}
            corte = json.load(open(ruta("corte"), encoding="utf-8")) if os.path.exists(ruta("corte")) else []
            graficas(datos, corte, os.path.join(sal, "graficas"))
            print("Gráficas guardadas en salidas/graficas/")
        print()


if __name__ == "__main__":
    main()
