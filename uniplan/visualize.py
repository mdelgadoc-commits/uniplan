"""Capa 5: visualización (texto en consola y PNG con matplotlib)."""
from __future__ import annotations
from typing import Dict
from .models import DIAS, Curso, Horario, a_texto


def texto_cuadricula(h: Horario, catalogo: Dict[str, Curso],
                     h_ini: int = 8, h_fin: int = 19) -> str:
    """Cuadrícula semanal en texto: una fila por hora, una columna por día."""
    ancho = 8
    celdas = {}
    for s in h.secciones:
        for b in s.bloques:
            for hora in range(b.inicio // 60, (b.fin + 59) // 60):
                celdas[(b.dia, hora)] = s.curso_id[:6]
    dias_usados = [d for d in range(len(DIAS))
                   if any(k[0] == d for k in celdas)] or [0]
    linea = "      " + "".join(DIAS[d].center(ancho) for d in dias_usados)
    filas = [linea, "      " + "-" * (ancho * len(dias_usados))]
    for hora in range(h_ini, h_fin):
        fila = f"{hora:02d}:00 " + "".join(
            celdas.get((d, hora), ".").center(ancho) for d in dias_usados)
        filas.append(fila)
    return "\n".join(filas)


def resumen(h: Horario, catalogo: Dict[str, Curso]) -> str:
    m = h.metricas
    cursos = ", ".join(f"{s.id}" for s in sorted(h.secciones, key=lambda s: s.curso_id))
    dias = "/".join(DIAS[d] for d in m["dias"])
    return (f"Secciones : {cursos}\n"
            f"Créditos  : {m['creditos']}   Días: {dias} ({m['n_dias']})   "
            f"Huecos: {m['huecos_min']/60:.1f} h ({m['n_huecos']})   "
            f"Entrada/Salida: {a_texto(m['hora_entrada'])}-{a_texto(m['hora_salida'])}\n"
            f"Puntaje   : {h.puntaje:.2f}")


def guardar_png(h: Horario, catalogo: Dict[str, Curso], ruta: str,
                titulo: str = "") -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    colores = ["#9ecae1", "#fdd0a2", "#c7e9c0", "#dadaeb", "#fcbba1",
               "#fee391", "#d9d9d9", "#b2df8a"]
    ids = sorted({s.curso_id for s in h.secciones})
    color = {cid: colores[i % len(colores)] for i, cid in enumerate(ids)}
    dias = list(range(5))
    fig, ax = plt.subplots(figsize=(8.2, 5.4))
    for s in h.secciones:
        for b in s.bloques:
            ax.add_patch(Rectangle((b.dia, b.inicio / 60), 0.94, (b.fin - b.inicio) / 60,
                                   facecolor=color[s.curso_id], edgecolor="#444"))
            ax.text(b.dia + 0.47, (b.inicio + b.fin) / 120,
                    f"{catalogo[s.curso_id].nombre}\n{s.id.split('-')[-1]}  "
                    f"{a_texto(b.inicio)}-{a_texto(b.fin)}",
                    ha="center", va="center", fontsize=7)
    ax.set_xlim(0, len(dias)); ax.set_ylim(19, 7.5)
    ax.set_xticks([d + 0.47 for d in dias]); ax.set_xticklabels([DIAS[d] for d in dias])
    ax.xaxis.tick_top()
    ax.set_yticks(range(8, 19)); ax.set_yticklabels([f"{x:02d}:00" for x in range(8, 19)])
    ax.grid(axis="y", color="#ddd", linewidth=0.6)
    m = h.metricas
    ax.set_title((titulo + "\n" if titulo else "") +
                 f"Créditos: {m['creditos']} | Días ocupados: {m['n_dias']} | "
                 f"Huecos: {m['huecos_min']/60:.1f} h | Puntaje: {h.puntaje:.2f}",
                 fontsize=9, pad=28)
    for sp in ax.spines.values():
        sp.set_visible(False)
    fig.tight_layout()
    fig.savefig(ruta, dpi=150)
    plt.close(fig)
