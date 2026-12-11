"""Genera el DOCUMENTO TÉCNICO en PDF de UniPlan.

Todos los números (tablas, gráficas, ajustes, comparaciones) se leen de los
resultados REALES guardados por benchmark.py (salidas/bench_*.json) o se calculan
al momento ejecutando el programa. Nada está escrito a mano.

Uso:
    1) python benchmark.py                 # en SU computadora (≈ 4 min)
    2) editar informe/datos_equipo.json    # integrantes, repositorio, video
    3) python informe/generar_informe.py   # crea informe/UniPlan_informe_tecnico.pdf
"""
import argparse
import datetime
import inspect
import io
import json
import math
import os
import re
import sys
import textwrap
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import numpy as np                                                    # noqa: E402
from PIL import Image as PILImage                                     # noqa: E402
from reportlab.lib import colors                                      # noqa: E402
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT  # noqa: E402
from reportlab.lib.pagesizes import A4                                # noqa: E402
from reportlab.lib.styles import ParagraphStyle                       # noqa: E402
from reportlab.lib.units import cm                                    # noqa: E402
from reportlab.pdfbase import pdfmetrics                              # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont                          # noqa: E402
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate,  # noqa: E402
                                PageBreak, PageTemplate, Paragraph, Preformatted, Spacer, Table,
                                TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents        # noqa: E402

import benchmark as bm                                                # noqa: E402
from uniplan.conflicts import se_cruzan                               # noqa: E402
from uniplan.fuerza_bruta import fuerza_bruta                         # noqa: E402
from uniplan.loader import cargar_catalogo, cargar_preferencias       # noqa: E402
from uniplan.search import MotorBusqueda, clave_voraz                 # noqa: E402
from uniplan.visualize import resumen as resumen_horario, texto_cuadricula  # noqa: E402
from uniplan.voraz import voraz_puro                                  # noqa: E402

# ------------------------------------------------------------------ fuentes
FUENTES = os.path.join(RAIZ, "informe", "fuentes")
for nombre, archivo in (("DV", "DejaVuSans.ttf"), ("DV-B", "DejaVuSans-Bold.ttf"),
                        ("DV-I", "DejaVuSans-Oblique.ttf"), ("DV-BI", "DejaVuSans-BoldOblique.ttf"),
                        ("DVM", "DejaVuSansMono.ttf"), ("DVM-B", "DejaVuSansMono-Bold.ttf")):
    pdfmetrics.registerFont(TTFont(nombre, os.path.join(FUENTES, archivo)))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-BI")
pdfmetrics.registerFontFamily("DVM", normal="DVM", bold="DVM-B", italic="DVM", boldItalic="DVM-B")

AZUL = colors.HexColor("#1f3a68")
GRIS = colors.HexColor("#f2f4f7")
EST = {
    "body": ParagraphStyle("body", fontName="DV", fontSize=9.4, leading=13.6, alignment=TA_JUSTIFY, spaceAfter=6),
    "bul": ParagraphStyle("bul", fontName="DV", fontSize=9.4, leading=13.6, alignment=TA_JUSTIFY,
                          leftIndent=14, bulletIndent=3, spaceAfter=3),
    "H1": ParagraphStyle("H1", fontName="DV-B", fontSize=15, leading=19, textColor=AZUL, spaceBefore=14, spaceAfter=8, keepWithNext=1),
    "H2": ParagraphStyle("H2", fontName="DV-B", fontSize=11.5, leading=15, textColor=AZUL, spaceBefore=10, spaceAfter=5, keepWithNext=1),
    "H3": ParagraphStyle("H3", fontName="DV-B", fontSize=9.8, leading=13, spaceBefore=6, spaceAfter=3, keepWithNext=1),
    "cap": ParagraphStyle("cap", fontName="DV-I", fontSize=8.3, leading=11, alignment=TA_CENTER, spaceBefore=2, spaceAfter=9),
    "code": ParagraphStyle("code", fontName="DVM", fontSize=6.9, leading=8.5, backColor=GRIS,
                           borderPadding=4, spaceBefore=3, spaceAfter=8, leftIndent=4, rightIndent=4),
    "centro": ParagraphStyle("centro", fontName="DV", fontSize=10, leading=14, alignment=TA_CENTER, spaceAfter=3),
    "nota": ParagraphStyle("nota", fontName="DV-I", fontSize=8.3, leading=11, textColor=colors.HexColor("#444444"),
                           alignment=TA_JUSTIFY, spaceAfter=6),
}


# ---------------------------------------------------------------- formatos
def num(x, dec=1):
    s = f"{x:,.{dec}f}"
    return s.replace(",", "\u00a0").replace(".", ",")


def sci(x):
    if x < 1e7:
        return num(x, 0)
    m, e = f"{x:.1e}".split("e")
    return f"{m.replace('.', ',')}×10<super>{int(e)}</super>"


def pct(x, dec=1):
    return f"{num(100 * x, dec)} %"


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def P(texto, estilo="body"):
    return Paragraph(textwrap.dedent(texto).strip().replace("\n", " "), EST[estilo])


def BUL(items):
    return [Paragraph(t, EST["bul"], bulletText="•") for t in items]


def H(nivel, texto):
    return Paragraph(texto, EST[f"H{nivel}"])


def CODE(texto):
    return Preformatted(textwrap.dedent(texto).strip("\n"), EST["code"])


def FUENTE(obj):
    return CODE(textwrap.dedent(inspect.getsource(obj)))


def T(filas, anchos_cm, fs=8, align=None, header=True):
    base = ParagraphStyle("t", fontName="DV", fontSize=fs, leading=fs + 2.4)
    al = {"L": TA_LEFT, "C": TA_CENTER, "R": TA_RIGHT}
    ncol = len(filas[0])
    align = align or ["L"] * ncol
    datos = []
    for i, fila in enumerate(filas):
        r = []
        for j, c in enumerate(fila):
            st = ParagraphStyle(f"t{i}{j}", parent=base, alignment=TA_CENTER if (header and i == 0) else al[align[j]],
                                fontName="DV-B" if (header and i == 0) else "DV",
                                textColor=colors.white if (header and i == 0) else colors.black)
            r.append(Paragraph(str(c), st))
        datos.append(r)
    t = Table(datos, colWidths=[a * cm for a in anchos_cm], repeatRows=1 if header else 0)
    est = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa5b1")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
           ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
           ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2)]
    if header:
        est.append(("BACKGROUND", (0, 0), (-1, 0), AZUL))
        for i in range(2, len(filas), 2):
            est.append(("BACKGROUND", (0, i), (-1, i), GRIS))
    t.setStyle(TableStyle(est))
    return [KeepTogether(t) if len(filas) <= 12 else t, Spacer(1, 7)]


def FIG(ruta, ancho_cm, pie):
    w, h = PILImage.open(ruta).size
    return KeepTogether([Image(ruta, width=ancho_cm * cm, height=ancho_cm * cm * h / w), Paragraph(pie, EST["cap"])])


# ------------------------------------------------------------ documento/TOC
class Doc(BaseDocTemplate):
    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name in ("H1", "H2"):
            self.notify("TOCEntry", (0 if f.style.name == "H1" else 1, f.getPlainText(), self.page))


def pie_pagina(canvas, doc):
    canvas.saveState()
    canvas.setFont("DV", 7.5)
    canvas.setFillColor(colors.HexColor("#555555"))
    canvas.drawString(2 * cm, 1.2 * cm, "UniPlan · Análisis y Diseño de Algoritmos · Examen final 2026-2")
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
    canvas.setStrokeColor(colors.HexColor("#c8ced6"))
    canvas.line(2 * cm, 1.55 * cm, A4[0] - 2 * cm, 1.55 * cm)
    canvas.restoreState()


# =============================================================== DATOS REALES
def cargar_datos():
    sal = os.path.join(RAIZ, "salidas")
    try:
        A = json.load(open(os.path.join(sal, "bench_A.json"), encoding="utf-8"))
        B = json.load(open(os.path.join(sal, "bench_B.json"), encoding="utf-8"))
        C = json.load(open(os.path.join(sal, "bench_corte.json"), encoding="utf-8"))
    except FileNotFoundError:
        sys.exit("Faltan resultados. Ejecuta primero:  python benchmark.py")
    graf = os.path.join(sal, "graficas")
    for f in ("1_tiempo_vs_n", "2_poda_nodos", "3_calidad_voraz_puro", "4_corte_temprano", "5_memoria_bfs",
              "6_ajuste_complejidad_B"):
        if not os.path.exists(os.path.join(graf, f + ".png")):
            sys.exit("Faltan gráficas. Ejecuta:  python benchmark.py --solo graficas")
    return A, B, C, graf


def correr_tests():
    suite = unittest.defaultTestLoader.loadTestsFromNames(["tests.test_uniplan", "tests.test_algoritmos"])
    r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    if not r.wasSuccessful():
        sys.exit("Las pruebas unitarias fallan: no se genera el informe con código roto.")
    api = os.path.join(RAIZ, "tests", "test_api.py")
    n_api = len(re.findall(r"def test_", open(api, encoding="utf-8").read())) if os.path.exists(api) else 0
    return r.testsRun, n_api


def exponentes_locales(res):
    ns = [r["n"] for r in res]
    ys = [r["dfs_nodos"] for r in res]
    return [(ns[i], ns[i + 1], math.log(ys[i + 1] / ys[i]) / math.log(ns[i + 1] / ns[i])) for i in range(len(ns) - 1)]


def pendiente_loglog(xs, ys):
    return float(np.polyfit(np.log(xs), np.log(ys), 1)[0])


# ============================================================ CONSTRUCCIÓN
def construir(salida, equipo):
    A, B, C, GRAF = cargar_datos()
    n_tests, n_api = correr_tests()
    ent = A["entorno"]
    rA = {r["n"]: r for r in A["resumen"]}
    rB = {r["n"]: r for r in B["resumen"]}
    nsA, nsB = sorted(rA), sorted(rB)
    filas_todas = A["filas"] + B["filas"]
    total_inst = len(filas_todas)
    bf_inst = sum("bf_ms" in f for f in filas_todas)
    nmaxB, nmaxA = nsB[-1], nsA[-1]
    eB = None
    n_ob, pB = bm.cfg_B(nmaxB)
    eB = (pB.cred_max - 3 * n_ob) // 3          # electivos (3 créditos) que caben sobre los obligatorios
    n_obA, pA = bm.cfg_A(nsA[-1])

    def cor(orden, lim, campo="ratio", f=np.mean):
        xs = [c[campo] for c in C if c["orden_voraz"] == orden and c["limite"] == lim]
        return float(f(xs))
    lims = sorted({c["limite"] for c in C})

    # ---- casos de demostración (se ejecutan AHORA)
    cursos = cargar_catalogo(os.path.join(RAIZ, "data", "catalogo_demo.json"))
    prefs = cargar_preferencias(os.path.join(RAIZ, "data", "preferencias_demo.json"))
    catalogo = {c.id: c for c in cursos}
    espacio_demo = bm.espacio(cursos)
    demo = {}
    for nom, fn in (("Fuerza bruta", lambda: fuerza_bruta(cursos, prefs)),
                    ("DFS + backtracking", lambda: MotorBusqueda(cursos, prefs).buscar()),
                    ("BFS por niveles", lambda: MotorBusqueda(cursos, prefs).buscar_bfs()),
                    ("Voraz puro", lambda: voraz_puro(cursos, prefs))):
        ms, r = bm.medir(fn, 5)
        demo[nom] = (ms, r)
    opt_demo = demo["DFS + backtracking"][1].horarios[0]
    mejor = demo["DFS + backtracking"][1].horarios[0]
    from tests.test_uniplan import mini
    from tests.test_algoritmos import contraejemplo_voraz
    c_mini, p_mini = mini()
    r_mini = MotorBusqueda(c_mini, p_mini).buscar()
    c_ce, p_ce = contraejemplo_voraz()
    ce_dfs = MotorBusqueda(c_ce, p_ce).buscar().total_validas
    ce_vor = voraz_puro(c_ce, p_ce).total_validas

    # ---- cifras para el análisis
    fbB = [n for n in nsB if rB[n]["bf_ms"] is not None]
    fbA = [n for n in nsA if rA[n]["bf_ms"] is not None]
    b0, b1 = fbB[-2], fbB[-1]
    rr = rB[nmaxB]
    local = exponentes_locales(B["resumen"])
    ajB, ajA = B["ajuste"], A["ajuste"]
    pend_vor = pendiente_loglog(nsB, [rB[n]["vor_ms"] for n in nsB])
    ratios_B = [rB[n]["vor_ratio"] for n in nsB if rB[n]["vor_ratio"]]
    ratios_A = [rA[n]["vor_ratio"] for n in nsA if rA[n]["vor_ratio"]]
    exitos_A = {n: rA[n]["vor_exito"] for n in nsA if rA[n]["vor_exito"] is not None}
    peor_exito_n = min(exitos_A, key=exitos_A.get)
    memoria_ratio = rr["bfs_frontera"] / nmaxB
    n_mxA_dfs = max(nsA, key=lambda n: rA[n]["dfs_ms"])
    acel = [rB[n]["dfs_ms"] / rB[n]["vor_ms"] for n in nsB]

    S = []                       # story
    # ----------------------------------------------------------- PORTADA
    def marcado(t):
        return f'<font backColor="#fff200">{esc(t)}</font>' if t.strip().startswith("[") else esc(t)
    S += [Spacer(1, 1.2 * cm),
          Paragraph("FACULTAD DE INGENIERÍA Y ARQUITECTURA", ParagraphStyle("c1", parent=EST["centro"], fontName="DV-B", fontSize=12)),
          Paragraph("CARRERA PROFESIONAL DE INGENIERÍA DE SOFTWARE", EST["centro"]),
          Spacer(1, 1.6 * cm),
          Paragraph("EXAMEN FINAL", ParagraphStyle("c2", parent=EST["centro"], fontName="DV-B", fontSize=14, textColor=AZUL)),
          Paragraph("Análisis y Diseño de Algoritmos · Cuarto semestre · 2026-2", EST["centro"]),
          Spacer(1, 2.2 * cm),
          Paragraph("UniPlan", ParagraphStyle("c3", parent=EST["centro"], fontName="DV-B", fontSize=34, leading=40, textColor=AZUL)),
          Paragraph("Generador de horarios de matrícula sin cruces mediante<br/>algoritmos voraces y búsqueda con backtracking",
                    ParagraphStyle("c4", parent=EST["centro"], fontSize=13, leading=18)),
          Paragraph("Documento técnico", ParagraphStyle("c5", parent=EST["centro"], fontName="DV-I", spaceBefore=10)),
          Spacer(1, 2.4 * cm),
          Paragraph("Integrantes", ParagraphStyle("c6", parent=EST["centro"], fontName="DV-B", fontSize=11))]
    S += [Paragraph(marcado(n), EST["centro"]) for n in equipo["integrantes"]]
    S += [Spacer(1, 0.8 * cm),
          Paragraph(f"<b>Docente:</b> Josue Miguel Flores Parra", EST["centro"]),
          Paragraph(f"<b>Repositorio:</b> {marcado(equipo['repositorio'])}", EST["centro"]),
          Paragraph(f"<b>Video:</b> {marcado(equipo['video'])}", EST["centro"]),
          Spacer(1, 0.8 * cm),
          Paragraph(equipo.get("fecha") or datetime.date.today().strftime("%d/%m/%Y"), EST["centro"]),
          NextPageTemplate("normal"), PageBreak()]

    # ----------------------------------------------------------- ÍNDICE
    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle("t0", fontName="DV-B", fontSize=9.6, leading=14, leftIndent=0, spaceBefore=3),
                       ParagraphStyle("t1", fontName="DV", fontSize=8.8, leading=12, leftIndent=14)]
    S += [Paragraph("Contenido", ParagraphStyle("Hc", parent=EST["H1"])), toc, PageBreak()]

    # ===================================================== 1. INTRODUCCIÓN
    S += [H(1, "1. Introducción y planteamiento del problema"), H(2, "1.1 Descripción del problema")]
    S += [P("""Al matricularse, el estudiante universitario debe elegir <b>una sección</b> de cada curso que va a llevar.
              Cada sección dicta clases en uno o varios bloques de la semana (día, hora de inicio y hora de fin), y la
              oferta incluye varias secciones por curso. Armar un horario a mano obliga a probar combinaciones en una hoja
              de cálculo o en el propio sistema de matrícula, y aparecen cuatro dificultades: cruces de horario entre
              cursos obligatorios y electivos, horas muertas entre clases, dificultad para maximizar créditos sin saturar un
              solo día, y la falta de herramientas que consideren preferencias personales (salir temprano, evitar huecos,
              concentrar clases en pocos días).""")]
    S += [P("""<b>Formulación.</b> Dado un conjunto de cursos <i>C</i> = {c<sub>1</sub>, …, c<sub>n</sub>}, donde cada curso c<sub>i</sub>
              tiene w<sub>i</sub> créditos, un indicador de obligatoriedad y un conjunto de secciones S<sub>i</sub> (cada una con una lista de
              bloques), y dadas las preferencias del estudiante, se busca un subconjunto de cursos T ⊆ C (que contenga a todos los
              obligatorios) y <b>una sección por cada curso de T</b> tales que: (1) ningún par de bloques se cruce, (2) la suma de
              créditos esté entre c<sub>mín</sub> y c<sub>máx</sub>, y (3) se maximice el puntaje de preferencias:""")]
    S += [P("f = w<sub>cr</sub>·créditos − w<sub>h</sub>·horas muertas − w<sub>d</sub>·días ocupados − w<sub>f</sub>·horas fuera de la ventana "
            "horaria − w<sub>p</sub>·días no preferidos", "centro"),
          P("""Los pesos por defecto son w<sub>cr</sub>=1, w<sub>h</sub>=1,5, w<sub>d</sub>=1, w<sub>f</sub>=1 y w<sub>p</sub>=2, y son
              configurables. Una <i>hora muerta</i> es el tiempo de espera entre dos clases del mismo día que supera una tolerancia
              (15 minutos por defecto).""")]
    S += [H(2, "1.2 Justificación de la solución propuesta")]
    S += [P(f"""El problema es combinatorio: aun un catálogo pequeño genera miles de combinaciones. El catálogo de demostración (8 cursos,
               21 secciones) tiene {num(espacio_demo, 0)} combinaciones posibles, y un catálogo de {nmaxB} cursos con 4 secciones por curso
               tiene {sci(rB[nmaxB]['espacio'])}, imposible de revisar a mano e inviable de recorrer una por una. Por eso requiere
               diseño algorítmico: hay que descartar ramas inviables lo antes posible (backtracking) y ordenar las alternativas para
               encontrar primero las mejores (estrategia voraz).""")]
    S += [P("""Además, el problema es difícil en el caso general. Si cada sección tiene un solo bloque y cada curso tiene tres o más secciones,
               decidir si existe una elección sin cruces equivale al problema de selección de intervalos por trabajo (<i>Job Interval
               Selection</i>), que es NP-completo (Keil, 1992). Por eso no se espera un algoritmo polinomial exacto (salvo que P = NP): se comparan un
               método exacto con podas y un método voraz que sacrifica optimalidad a cambio de velocidad.""")]
    S += [H(2, "1.3 Datos de entrada y resultados esperados")]
    S += [P("""<b>Entrada.</b> Dos archivos JSON: el <i>catálogo</i> (cursos, créditos, obligatoriedad, secciones y bloques con día, hora de
               inicio y hora de fin) y las <i>preferencias</i> del estudiante. Además, <font name="DVM">benchmark.py</font> genera
               catálogos sintéticos reproducibles con una semilla.""")]
    S += T([["Campo de preferencias", "Significado", "Ejemplo"],
            ["cred_min, cred_max", "Rango de créditos permitido", "14 y 18"],
            ["k", "Cuántas alternativas devolver", "5"],
            ["cursos_fijados", "Cursos que el estudiante sí o sí quiere llevar", "[\"COM101\"]"],
            ["hora_ini, hora_fin", "Ventana horaria deseada", "08:00 – 16:00"],
            ["dias_pref", "Días preferidos (opcional)", "Lun, Mar, Mié, Jue"],
            ["tolerancia_hueco", "Minutos de espera que no se penalizan", "15"],
            ["pesos", "Pesos de la función de puntaje (opcional)", "huecos=1,5; días=1; …"]],
           [3.6, 9.2, 4.2], fs=8)
    S += [P("""<b>Resultados esperados.</b> Una lista de hasta <i>k</i> horarios ordenados por puntaje, donde cada uno cumple: una sola sección por curso,
               ningún cruce, créditos dentro del rango e inclusión de todos los cursos obligatorios y fijados. Cada horario se entrega con
               sus métricas (créditos, días ocupados, horas muertas, hora de entrada y salida) y una cuadrícula semanal. Los algoritmos
               <i>exactos</i> deben devolver exactamente el mismo conjunto de soluciones; el <i>voraz</i> devuelve un solo horario válido
               (o ninguno).""")]
    S += [H(2, "1.4 Alcance y limitaciones")]
    S += BUL([
        "<b>Alcance:</b> generación y ranking de horarios sin cruces a partir de una oferta de secciones con horario fijo, comparación experimental de cuatro algoritmos y análisis de su complejidad.",
        "No se modelan prerrequisitos, cupos, aulas ni tiempos de traslado; las secciones tienen horario fijo y una sola persona decide.",
        "Las pruebas de rendimiento usan catálogos <b>sintéticos</b> reproducibles (no datos reales de una universidad); los tiempos absolutos dependen del equipo y de Python, lo relevante es su crecimiento y la comparación entre algoritmos.",
        "El algoritmo voraz puro no garantiza encontrar solución ni la mejor (se demuestra con un contraejemplo en la sección 3.4).",
        "El modo exhaustivo es viable cuando el tope de créditos limita cuántos cursos entran; sin ese tope el peor caso es exponencial (sección 6).",
        "La capa de API y la interfaz web del repositorio son un complemento de uso; no forman parte del análisis algorítmico evaluado."])

    # ======================================================= 2. OBJETIVOS
    S += [H(1, "2. Objetivos"), H(2, "2.1 Objetivo general")]
    S += [P("""Diseñar e implementar una aplicación que genere automáticamente combinaciones de horarios de matrícula libres de conflictos,
               priorizando las preferencias del estudiante y los créditos matriculados, y comparar experimental y teóricamente distintos
               algoritmos para resolver el problema.""")]
    S += [H(2, "2.2 Objetivos específicos")]
    S += BUL(["Detectar y descartar automáticamente las combinaciones con cruces de horario.",
              "Implementar cuatro algoritmos comparables: DFS con backtracking, BFS por niveles, voraz puro y fuerza bruta de referencia.",
              "Evaluar las combinaciones válidas con una función de puntaje configurable y presentar las mejores alternativas.",
              "Medir el rendimiento con distintos tamaños de entrada, verificar que los métodos exactos coincidan y analizar cuál conviene en cada condición.",
              "Contrastar la complejidad teórica con el comportamiento experimental."])

    # ============================================== 3. DISEÑO DE ALGORITMOS
    S += [H(1, "3. Diseño de algoritmos"), H(2, "3.1 Algoritmos utilizados y por qué se seleccionaron")]
    S += T([["Algoritmo", "Estrategia / técnica", "Resultado", "Por qué se incluye"],
            ["DFS + backtracking con orden voraz", "Voraz (orden) + backtracking (poda)", "Todas las válidas; top-K",
             "Algoritmo principal: exacto, poda ramas inviables y encuentra primero las mejores."],
            ["BFS por niveles", "Exploración por niveles + las mismas podas", "Mismas soluciones que el DFS",
             "Alternativa exacta para comparar tiempo y, sobre todo, memoria (estaba en la propuesta de la semana 13)."],
            ["Voraz puro", "<b>Algoritmo voraz (greedy)</b>", "Un horario (puede fallar)",
             "Respuesta casi inmediata; permite medir cuánta calidad se sacrifica por velocidad."],
            ["Fuerza bruta", "Ninguna (producto cartesiano)", "Todas las válidas",
             "Línea base: valida que los métodos exactos no pierdan soluciones y mide la ganancia de las podas."]],
           [3.5, 4.0, 3.4, 6.1], fs=8)

    S += [H(2, "3.2 Funcionamiento de cada algoritmo")]
    S += [H(3, "Preparación común: grafo de compatibilidad")]
    S += [P("""Cada sección es un nodo; dos secciones de <i>cursos distintos</i> se conectan si ningún par de sus bloques se cruza. El grafo se
               construye una sola vez y luego saber si dos secciones son compatibles cuesta O(1). Las secciones del mismo curso no se
               conectan, lo que ayuda a imponer una sola sección por curso. Dos bloques se cruzan si son del mismo día y
               inicio<sub>a</sub> &lt; fin<sub>b</sub> y inicio<sub>b</sub> &lt; fin<sub>a</sub>; la desigualdad es estricta, de modo que una clase
               que termina a las 10:00 y otra que empieza a las 10:00 no se cruzan.""")]
    S += [H(3, "DFS con backtracking (algoritmo principal)")]
    S += [P("""Cada nivel del árbol de búsqueda es un curso, así que cada rama elige <i>a lo más una</i> sección por curso. En cada nivel se
               prueban las secciones candidatas en orden voraz; si alguna se cruza con las ya elegidas, esa rama se descarta de inmediato
               (poda por cruce). También se poda por créditos: si ya se pasó de c<sub>máx</sub>, o si aun tomando todos los cursos restantes no
               se llegaría a c<sub>mín</sub>, la rama se corta. Los cursos electivos tienen además la opción «no tomarlo». Al decidir el último curso
               se calcula el puntaje y se actualiza un min-heap de tamaño <i>k</i>.""")]
    S += [CODE("""
        DFS(nivel, elegidas, créditos):
            si créditos + obligatorios_pendientes[nivel] > cred_max: retornar        # poda
            si créditos + créditos_alcanzables[nivel]    < cred_min: retornar        # poda
            si nivel == n:  registrar(elegidas) en el top-K ; retornar
            para cada sección s del curso[nivel] (en orden voraz):
                si s es compatible con TODAS las elegidas:                           # poda por cruce
                    elegidas.agregar(s); DFS(nivel+1, elegidas, créditos + w[nivel]) ; elegidas.quitar_último()
            si el curso NO es obligatorio:  DFS(nivel+1, elegidas, créditos)         # no tomarlo""")]
    S += [H(3, "BFS por niveles")]
    S += [P("""Usa las mismas podas y el mismo orden, pero recorre el árbol <i>nivel por nivel</i>: guarda en una frontera todos los estados
               parciales del nivel actual (secciones elegidas y créditos) y los expande para construir la frontera del nivel siguiente. Explora
               exactamente los mismos estados que el DFS, por lo que debe devolver las mismas soluciones; la diferencia es la memoria,
               porque debe guardar toda la frontera a la vez.""")]
    S += [H(3, "Voraz puro")]
    S += [P("""Construye <b>un solo</b> horario tomando decisiones locales e irrevocables, sin retroceder. <b>Fase 1</b> (obligatorios): se atienden primero los
               cursos con menos secciones (los más restringidos) y de cada uno se elige la primera sección compatible según el criterio voraz.
               <b>Fase 2</b> (electivos): mientras quepan créditos, se agrega la sección que más mejora el puntaje en ese momento (ganancia
               marginal), y se detiene cuando ninguna mejora y ya se alcanzó el mínimo de créditos.""")]
    S += [CODE("""
        voraz_puro():
            para cada curso obligatorio (de menos a más secciones):
                s ← primera sección compatible según clave_voraz      # decisión local, irrevocable
                si no existe: FALLA                                   # no puede retroceder
            mientras haya electivos que quepan en cred_max:
                (curso, s) ← la sección compatible que MÁS aumenta el puntaje
                si no mejora y ya hay cred_min: terminar
                agregar s
            si créditos < cred_min: FALLA  ;  si no, devolver el horario""")]
    S += [H(3, "Fuerza bruta (referencia)")]
    S += [P("""Recorre el producto cartesiano completo (las secciones de cada curso más «no tomarlo» en los electivos) y conserva las combinaciones
               que cumplen créditos y no tienen cruces. No usa podas. Se incluye únicamente como línea base de corrección y de costo.""")]

    S += [H(2, "3.3 Criterio voraz")]
    S += [P("""El criterio local que ordena las secciones candidatas de un curso es lexicográfico: primero la que tiene menos días fuera de los
               preferidos, luego la que se sale menos de la ventana horaria, luego la que termina más temprano y por último la que empieza más
               temprano. Su implementación es la siguiente:""")]
    S += [FUENTE(clave_voraz)]
    S += [H(2, "3.4 Estrategia de diseño aplicada: algoritmos voraces (Greedy)")]
    S += [P("""La estrategia de diseño aplicada es la <b>voraz (greedy)</b>. Los elementos de un algoritmo voraz están presentes: un conjunto de
               <i>candidatos</i> (las secciones), una <i>función de factibilidad</i> (compatibilidad de horario y tope de créditos), una
               <i>función de selección</i> local (el criterio de la sección 3.3 o la mejora marginal del puntaje) y una decisión
               <i>irrevocable</i>. El voraz se usa de dos formas: como algoritmo completo (<i>voraz puro</i>) y como heurística que decide el orden
               de exploración del DFS, de modo que las mejores soluciones aparezcan primero y se pueda cortar la búsqueda al alcanzar un número
               de soluciones.""")]
    S += [P("""<b>Por qué no basta el voraz y por qué se complementa con backtracking.</b> El voraz clásico de selección de actividades
               (elegir la que termina primero) es óptimo para <i>un solo recurso</i>. Aquí hay varios cursos que deben cumplirse a la vez y cada
               elección restringe a las demás, por lo que no existe una propiedad de elección voraz global. Basta un contraejemplo:""")]
    S += T([["Curso", "Sección", "Horario", "Compatibilidad"],
            ["A (obligatorio)", "A1", "Lunes 08:00–10:00", "choca con B1 y con B2"],
            ["", "A2", "Martes 08:00–10:00", "compatible con B1 y B2"],
            ["B (obligatorio)", "B1", "Lunes 09:00–10:00", ""],
            ["", "B2", "Lunes 08:00–09:00", ""]],
           [3.6, 2.2, 5.0, 6.2], fs=8)
    S += [P(f"""A1 y A2 empatan en el criterio voraz (ambas terminan a las 10:00 y empiezan a las 08:00) y se desempata por identificador, así que el voraz
               toma A1 y deja a B sin ninguna sección: <b>falla</b> ({ce_vor} soluciones). Sin embargo existen {ce_dfs} soluciones (A2+B1 y A2+B2),
               que el DFS con backtracking, el BFS y la fuerza bruta sí encuentran. Esta prueba está automatizada
               (<font name="DVM">test_el_voraz_puede_fallar_aunque_haya_solucion</font>). Por eso el backtracking complementa al voraz:
               recupera exactitud cuando las decisiones locales no bastan.""")]
    S += [P("""<b>Otras estrategias estudiadas.</b> <i>Divide y vencerás</i> no encaja porque los subproblemas no son independientes: un cruce puede
               ocurrir entre cursos de cualquier mitad. <i>Programación dinámica</i> requeriría recordar qué franjas horarias están ocupadas, y ese estado
               crece exponencialmente con el número de franjas, sin subproblemas que se repitan de forma útil.""")]

    S += [H(2, "3.5 Estructuras de datos utilizadas")]
    S += T([["Estructura", "Dónde se usa", "Para qué", "Costo"],
            ["Dataclasses inmutables (Bloque, Seccion, Curso) y tiempo como enteros (minutos)", "models.py", "Representar la oferta; comparar enteros evita errores de formato", "O(1) por comparación"],
            ["Grafo con listas de adyacencia como diccionario de conjuntos (dict[str, set[str]])", "graph.py", "Saber si dos secciones son compatibles", "Consulta O(1); memoria O(aristas)"],
            ["Lista usada como pila (append / pop)", "search.py (DFS)", "Guardar las secciones elegidas y deshacerlas (backtracking)", "O(1) por operación"],
            ["Min-heap de tamaño k (heapq)", "search.py, fuerza_bruta.py", "Mantener las k mejores soluciones sin ordenar todas", "Inserción O(log k)"],
            ["Arreglos de sumas por sufijo (suf_total, suf_oblig)", "search.py", "Podar por créditos en O(1)", "Precálculo O(n)"],
            ["Listas de tuplas (frontera)", "search.py (BFS)", "Guardar los estados parciales de un nivel", "Memoria O(estados del nivel)"],
            ["Listas ordenadas por clave", "search.py, voraz.py", "Aplicar el criterio voraz", "O(s log s) por curso"],
            ["Diccionario día → bloques", "metrics.py", "Calcular huecos y días ocupados", "O(b log b) por día"],
            ["frozenset", "models.py", "Cursos fijados y días preferidos (pertenencia)", "O(1)"]],
           [5.0, 2.7, 6.0, 3.3], fs=7.6)

    # ============================================== 4. IMPLEMENTACIÓN
    S += [H(1, "4. Explicación de la implementación"), H(2, "4.1 Arquitectura por capas")]
    S += [P("""El proyecto se organiza en capas donde cada una solo conoce a la de abajo, lo que permite probar los algoritmos sin interfaz y cambiar la
               interfaz sin tocar los algoritmos. La Figura 1 resume el flujo de entrada, procesamiento y salida.""")]
    dg = os.path.join(RAIZ, "informe", "diagrama_flujo.png")
    if os.path.exists(dg):
        S += [FIG(dg, 11.5, "Figura 1. Funcionamiento general de UniPlan: entrada → procesamiento → salida.")]
    S += T([["Capa / módulo", "Responsabilidad"],
            ["models.py, loader.py", "Modelos de dominio (Bloque, Seccion, Curso, Preferencias, Horario) y lectura de JSON."],
            ["conflicts.py, graph.py", "Detección de cruces y grafo de compatibilidad."],
            ["search.py", "DFS con backtracking, BFS por niveles, orden voraz y top-K con heap."],
            ["voraz.py, fuerza_bruta.py", "Voraz puro y fuerza bruta de referencia."],
            ["metrics.py, scoring.py", "Horas muertas, días ocupados, hora de entrada y salida; función de puntaje."],
            ["visualize.py, main.py", "Cuadrícula semanal en consola y PNG; programa principal con selección de algoritmo."],
            ["benchmark.py", "Experimentos con catálogos sintéticos, verificación de coincidencia y gráficas."]],
           [4.6, 12.4], fs=8)
    S += [H(2, "4.2 Partes más importantes del código")]
    S += [P("<b>Detección de cruce</b> (<font name=\"DVM\">conflicts.py</font>):")]
    S += [FUENTE(se_cruzan)]
    S += [P("<b>DFS con backtracking</b> (<font name=\"DVM\">search.py</font>). Obsérvese el patrón elegir – explorar – deshacer y las dos podas:")]
    S += [FUENTE(MotorBusqueda._dfs)]
    S += [P("<b>BFS por niveles</b> (<font name=\"DVM\">search.py</font>): la lista <font name=\"DVM\">frontera</font> guarda todos los estados del nivel.")]
    S += [FUENTE(MotorBusqueda.buscar_bfs)]
    S += [H(2, "4.3 Cómo ejecutar el proyecto con distintos datos de entrada")]
    S += [CODE("""
        pip install -r requirements.txt
        python main.py                                  # DFS + backtracking con el catálogo de ejemplo
        python main.py --algoritmo bfs                  # BFS por niveles
        python main.py --algoritmo voraz-puro           # voraz sin retroceso
        python main.py --algoritmo fuerza-bruta         # referencia sin podas
        python main.py --voraz 50                       # DFS con corte tras 50 combinaciones válidas
        python main.py --catalogo mis_cursos.json --prefs mis_prefs.json     # datos propios
        python -m unittest discover -s tests -t .       # pruebas unitarias
        python benchmark.py                             # experimentos y gráficas""")]
    S += [P("""Los archivos de entrada están en <font name="DVM">data/</font> (catalogo_demo.json y preferencias_demo.json) y pueden reemplazarse por
               otros con el mismo formato. <font name="DVM">benchmark.py</font> genera además catálogos sintéticos con semilla fija.""")]

    # ================================================ 5. PRUEBAS
    S += [H(1, "5. Pruebas realizadas y resultados experimentales"), H(2, "5.1 Metodología")]
    S += BUL([
        f"<b>Entorno de medición:</b> Python {ent['python']}, {esc(ent['sistema'])}, procesador {esc(ent['cpu'])} ({ent['nucleos']} núcleo(s)). Los tiempos absolutos dependen del equipo; lo importante es su crecimiento y la comparación entre algoritmos.",
        "<b>Catálogos sintéticos reproducibles:</b> cada curso vale 3 créditos y tiene 4 secciones; cada sección tiene 2 bloques de 2 horas en dos días distintos de lunes a viernes, con hora de inicio aleatoria entre 08:00 y 16:00. Las semillas son fijas.",
        f"<b>Escenario A, «{bm.ESCENARIOS['A']['nombre']}»:</b> un tercio de los cursos son obligatorios y los créditos pedidos crecen con n (c<sub>mín</sub> = 3·⌊n/2⌋, c<sub>máx</sub> = 3n). Tamaños n = {', '.join(map(str, nsA))}; {len(set(f['semilla'] for f in A['filas']))} semillas por tamaño; cada tiempo es la mediana de {bm.ESCENARIOS['A']['reps']} repeticiones.",
        f"<b>Escenario B, «{bm.ESCENARIOS['B']['nombre']}»:</b> 3 cursos obligatorios, carga entre {pB.cred_min} y {pB.cred_max} créditos y una oferta de electivos que crece. Tamaños n = {', '.join(map(str, nsB))}; {len(set(f['semilla'] for f in B['filas']))} semillas por tamaño; mediana de {bm.ESCENARIOS['B']['reps']} repeticiones.",
        f"En ambos: ventana horaria 08:00–16:00, k = 5, tolerancia de hueco 15 min. La fuerza bruta se ejecutó solo hasta n = {max(fbA + fbB)} (una repetición) porque su costo es exponencial. El tiempo del grafo no se incluye en los algoritmos (se construye una vez).",
        f"<b>Verificación automática:</b> en las {total_inst} instancias, DFS y BFS devolvieron el mismo número de soluciones y el mismo top-5 de puntajes; en las {bf_inst} instancias donde corrió la fuerza bruta, también coincidió. El benchmark se detiene si alguna difiere.",
        "<b>Calidad del voraz:</b> «% del óptimo» es el puntaje del voraz dividido entre el mejor puntaje exacto (promedio entre las instancias donde el voraz encontró solución). «Éxito» es el porcentaje de instancias factibles (con al menos una solución) donde el voraz encontró una."])

    S += [H(2, "5.2 Pruebas de corrección")]
    S += [H(3, "Prueba 1: caso pequeño resuelto a mano")]
    S += [P("""Tres cursos que se dictan solo el lunes: A y B obligatorios (3 créditos cada uno) y C electivo (2 créditos); créditos entre 6 y 8. Secciones:
               A1 08:00–10:00, A2 10:00–12:00, B1 09:00–11:00, B2 12:00–14:00, C1 08:00–09:00.""")]
    S += [P("""<b>Resultado esperado (calculado a mano).</b> A1 y A2 se cruzan con B1, por lo que B debe ser B2; A1 se cruza con C1, pero A2 no. Hay exactamente tres
               combinaciones válidas: {A2, B2, C1} (8 créditos), {A2, B2} y {A1, B2} (6 créditos). Puntajes: 8 − 1,5·1 h de hueco − 1 día = 5,5; 6 − 0 − 1 = 5,0; y
               6 − 1,5·2 h − 1 = 2,0, en ese orden.""")]
    filas = [["Posición", "Secciones", "Créditos", "Horas muertas", "Puntaje obtenido"]]
    for i, h in enumerate(r_mini.horarios, 1):
        filas.append([i, ", ".join(sorted(s.id for s in h.secciones)), h.creditos, num(h.metricas["huecos_min"] / 60, 1), num(h.puntaje, 2)])
    S += T(filas, [2.0, 5.0, 2.4, 3.2, 4.4], fs=8, align=["C", "L", "C", "C", "C"])
    S += [P(f"""<b>Resultado obtenido:</b> {r_mini.total_validas} combinaciones válidas, con el mismo orden y los mismos puntajes; el motor exploró
               {r_mini.nodos} nodos y podó {r_mini.podas_cruce} ramas por cruce. Coincide con lo esperado.""")]
    S += [H(3, "Prueba 2: catálogo de demostración (8 cursos, 21 secciones)")]
    S += [P(f"""Cursos obligatorios: Cálculo I, Programación I y Física I. Electivos: Comunicación, Inglés I, Estadística, Álgebra Lineal y Deporte. Preferencias:
               créditos entre {prefs.cred_min} y {prefs.cred_max}, k = {prefs.k}, entrada 08:00, salida 16:00, días preferidos de lunes a jueves. El espacio total
               es de {num(espacio_demo, 0)} combinaciones. <b>Esperado:</b> los tres algoritmos exactos encuentran las mismas combinaciones y el mismo mejor puntaje; el voraz
               devuelve un horario válido con puntaje menor o igual al óptimo.""")]
    filas = [["Algoritmo", "Válidas", "Nodos / evaluaciones", "Tiempo (ms)", "Memoria (estados)", "Mejor puntaje"]]
    for nom, (ms, r) in demo.items():
        filas.append([nom, num(r.total_validas, 0), num(r.nodos, 0), num(ms, 2), num(r.memoria_max, 0) if r.memoria_max else "—",
                      num(r.horarios[0].puntaje, 2) if r.horarios else "—"])
    S += T(filas, [3.8, 1.9, 3.4, 2.4, 3.0, 2.5], fs=8, align=["L", "R", "R", "R", "R", "R"])
    vms, vr = demo["Voraz puro"]
    S += [P(f"""<b>Resultado obtenido:</b> los tres exactos coinciden en {num(demo['DFS + backtracking'][1].total_validas, 0)} combinaciones válidas y en el mejor puntaje
               ({num(opt_demo.puntaje, 2)}); el DFS explora {num(demo['DFS + backtracking'][1].nodos, 0)} nodos frente a {num(demo['Fuerza bruta'][1].nodos, 0)} combinaciones de la fuerza bruta.
               El voraz puro evalúa {num(vr.nodos, 0)} candidatos y obtiene {num(vr.horarios[0].puntaje, 2)} puntos
               ({pct(vr.horarios[0].puntaje / opt_demo.puntaje)} del óptimo). Mediana de 5 ejecuciones por algoritmo. Las pruebas automáticas
               (<font name="DVM">tests/</font>) suman {n_tests} casos del motor y los algoritmos, todos aprobados al generar este documento, más {n_api} de la API.""")]
    S += [P("Mejor alternativa encontrada (salida del programa):", "H3")]
    S += [CODE(resumen_horario(mejor, catalogo) + "\n" + texto_cuadricula(mejor, catalogo))]
    img = os.path.join(RAIZ, "salidas", "mejor_horario.png")
    if os.path.exists(img):
        S += [FIG(img, 10.5, "Figura 2. Cuadrícula semanal de la mejor alternativa (generada por el programa).")]

    # ------------------------------------------------ 5.3 resultados
    def tabla_escenario(res, ns):
        filas = [["n", "Fact.", "Espacio total", "Fuerza bruta (ms)", "DFS (ms)", "BFS (ms)", "Voraz (ms)", "Nodos DFS", "Frontera BFS", "Éxito voraz", "% del óptimo"]]
        for n in ns:
            r = res[n]
            filas.append([n, f"{r['factibles']}/{r['instancias']}", sci(r["espacio"]),
                          num(r["bf_ms"], 1) if r["bf_ms"] is not None else "—", num(r["dfs_ms"], 1), num(r["bfs_ms"], 1),
                          num(r["vor_ms"], 2), num(r["dfs_nodos"], 0), num(r["bfs_frontera"], 0),
                          pct(r["vor_exito"], 0) if r["vor_exito"] is not None else "—",
                          pct(r["vor_ratio"], 1) if r["vor_ratio"] else "—"])
        return T(filas, [0.8, 1.0, 2.3, 1.5, 1.4, 1.4, 1.4, 1.9, 1.7, 1.5, 1.6], fs=7.1, align=["C"] * 11)
    S += [H(2, "5.3 Resultados experimentales")]
    S += [P(f"""Las tablas muestran la <b>mediana entre semillas</b> de cada medida (excepto «% del óptimo», que es un promedio). «Fact.» indica cuántas instancias tuvieron al menos
               una solución. «Nodos DFS» es el número de llamadas recursivas; «Frontera BFS» es el máximo de estados parciales guardados a la vez.""")]
    S += [H(3, f"Escenario A: {bm.ESCENARIOS['A']['nombre']}")] + tabla_escenario(rA, nsA)
    S += [H(3, f"Escenario B: {bm.ESCENARIOS['B']['nombre']}")] + tabla_escenario(rB, nsB)
    S += [FIG(os.path.join(GRAF, "1_tiempo_vs_n.png"), 17, "Figura 3. Tiempo de ejecución según el tamaño de entrada (escala logarítmica).")]
    S += [FIG(os.path.join(GRAF, "2_poda_nodos.png"), 17, "Figura 4. Espacio total de combinaciones frente a nodos explorados por el DFS con poda.")]
    S += [FIG(os.path.join(GRAF, "5_memoria_bfs.png"), 17, "Figura 5. Memoria: estados guardados a la vez por BFS frente a la profundidad del DFS.")]
    S += [FIG(os.path.join(GRAF, "3_calidad_voraz_puro.png"), 17, "Figura 6. Calidad del voraz puro: porcentaje de instancias con solución y porcentaje del puntaje óptimo.")]

    S += [H(3, "DFS con corte temprano: efecto del orden voraz")]
    S += [P(f"""Para medir si el orden voraz realmente ayuda, se corta el DFS al encontrar un número de soluciones válidas y se compara el mejor puntaje hallado con
               el óptimo (escenario A, n = {C[0].get('n', 12)}, {len(set(c['semilla'] for c in C))} semillas), con y sin ordenar las secciones.""")]
    filas = [["Límite de soluciones", "% del óptimo con orden voraz", "% del óptimo sin orden", "Tiempo con orden (ms)", "Tiempo sin orden (ms)"]]
    for l in lims:
        filas.append([num(l, 0), pct(cor(True, l)), pct(cor(False, l)), num(cor(True, l, "ms", np.median), 2), num(cor(False, l, "ms", np.median), 2)])
    S += T(filas, [3.4, 3.9, 3.4, 3.2, 3.1], fs=8, align=["R", "C", "C", "C", "C"])
    S += [FIG(os.path.join(GRAF, "4_corte_temprano.png"), 11.5, "Figura 7. Calidad del DFS con corte temprano, con y sin orden voraz.")]

    # ------------------------------------------------ 5.4 interpretación
    S += [H(2, "5.4 Interpretación de los resultados")]
    S += BUL([
        f"<b>Los métodos exactos coinciden.</b> DFS, BFS y fuerza bruta devolvieron las mismas soluciones en todas las instancias, lo que confirma que las podas no pierden combinaciones válidas.",
        f"<b>La poda es lo que hace viable la búsqueda exacta.</b> En el escenario B con n = {nmaxB}, el espacio es de {sci(rr['espacio'])} combinaciones y el DFS explora {num(rr['dfs_nodos'], 0)} nodos "
        f"({num(rr['dfs_ms'] / 1000, 1)} s). La fuerza bruta ya cuesta {num(rB[b1]['bf_ms'], 0)} ms con n = {b1}, frente a {num(rB[b1]['dfs_ms'], 0)} ms del DFS; al pasar de n = {b0} a n = {b1} la fuerza bruta se multiplica por "
        f"{num(rB[b1]['bf_ms'] / rB[b0]['bf_ms'], 1)} mientras que el DFS solo por {num(rB[b1]['dfs_ms'] / rB[b0]['dfs_ms'], 1)}.",
        f"<b>DFS y BFS tardan casi lo mismo, pero no usan la misma memoria.</b> Con n = {nmaxB} el BFS tarda {num(rr['bfs_ms'] / rr['dfs_ms'], 2)} veces lo que el DFS, pero guarda hasta "
        f"{num(rr['bfs_frontera'], 0)} estados a la vez; el DFS guarda a lo más una rama (unos {nmaxB} estados), es decir, el BFS mantiene unas {num(memoria_ratio, 0)} veces más estados en memoria. Como el resultado es el mismo, el DFS es preferible.",
        f"<b>El voraz puro es órdenes de magnitud más rápido, pero no es exacto.</b> Con n = {nmaxB} tarda {num(rr['vor_ms'], 2)} ms frente a {num(rr['dfs_ms'], 0)} ms del DFS (unas {num(rr['dfs_ms'] / rr['vor_ms'], 0)} veces menos) y entrega "
        f"entre {pct(min(ratios_B), 0)} y {pct(max(ratios_B), 0)} del puntaje óptimo en el escenario B. Su crecimiento es suave: el tiempo escala aproximadamente como n<super>{num(pend_vor, 1)}</super>.",
        f"<b>El voraz puede fallar.</b> En el escenario A, cuando n crece y las instancias están más restringidas, el voraz solo encontró solución en {pct(exitos_A[peor_exito_n], 0)} de las instancias factibles con n = {peor_exito_n}, "
        f"y su calidad promedio baja a {pct(rA[peor_exito_n]['vor_ratio'], 0)} del óptimo. Es el costo de no retroceder (ver contraejemplo de la sección 3.4).",
        f"<b>El orden voraz sí ayuda al cortar la búsqueda.</b> Al detener el DFS tras {num(lims[0], 0)} soluciones, con orden voraz se alcanza {pct(cor(True, lims[0]), 0)} del óptimo y sin orden {pct(cor(False, lims[0]), 0)}; "
        f"a {num(lims[-1], 0)} soluciones ambos llegan a {pct(cor(True, lims[-1]), 0)}. La ventaja es mayor cuando el corte es temprano, justo el caso de uso interactivo.",
        f"<b>En el escenario A el costo no crece de forma monótona.</b> El DFS tarda más con n = {n_mxA_dfs} ({num(rA[n_mxA_dfs]['dfs_ms'], 0)} ms) que con n = {nmaxA} ({num(rA[nmaxA]['dfs_ms'], 0)} ms). "
        f"Al crecer n también crecen los cursos obligatorios (n/3) y los créditos mínimos exigidos, así que las instancias grandes están más restringidas: la mediana de soluciones válidas pasa de "
        f"{num(rA[n_mxA_dfs]['validas'], 0)} (n = {n_mxA_dfs}) a {num(rA[nmaxA]['validas'], 0)} (n = {nmaxA}) y los nodos explorados de {num(rA[n_mxA_dfs]['dfs_nodos'], 0)} a {num(rA[nmaxA]['dfs_nodos'], 0)}. "
        f"El tamaño de n no determina por sí solo el costo: importa lo restringida que esté la instancia."])

    S += [H(2, "5.5 ¿Qué alternativa conviene y bajo qué condiciones?")]
    S += T([["Alternativa", "Conviene cuando…", "Evidencia"],
            ["DFS + backtracking (exhaustivo)", "Se necesita el óptimo o todas las alternativas, y la carga de créditos está acotada.",
             f"Terminó con n = {nmaxB} en {num(rr['dfs_ms'] / 1000, 1)} s (escenario B)."],
            ["DFS con corte + orden voraz", "Se quiere una respuesta rápida y buena, aceptando no garantizar el óptimo.",
             f"Con {num(lims[-2], 0)} soluciones alcanza {pct(cor(True, lims[-2]), 0)} del óptimo en {num(cor(True, lims[-2], 'ms', np.median), 0)} ms."],
            ["Voraz puro", "La respuesta debe ser casi inmediata y basta una solución razonable; sirve como primera propuesta.",
             f"{num(rr['vor_ms'], 1)} ms con n = {nmaxB}, {pct(min(ratios_B), 0)}–{pct(max(ratios_B), 0)} del óptimo; puede fallar si la instancia es muy restringida."],
            ["BFS por niveles", "Solo si interesa explorar por niveles; no aporta ventaja de tiempo y usa mucha más memoria.",
             f"Tiempo ≈ DFS; frontera de {num(rr['bfs_frontera'], 0)} estados."],
            ["Fuerza bruta", "Únicamente para validar y para tamaños muy pequeños.",
             f"{num(rB[b1]['bf_ms'], 0)} ms con n = {b1}; crece exponencialmente."]],
           [4.1, 7.2, 5.7], fs=7.8)

    # ================================================ 6. COMPLEJIDAD
    S += [H(1, "6. Análisis de complejidad"), H(2, "6.1 Notación")]
    S += [P("""n: número de cursos; s: máximo de secciones por curso; b: máximo de bloques por sección; N = n·s: número de secciones; V: número de
               combinaciones válidas; k: tamaño del top-K; m<sub>e</sub>: máximo de cursos electivos que caben sobre los obligatorios según c<sub>máx</sub>.""")]
    S += [H(2, "6.2 Complejidad temporal de cada algoritmo")]
    S += [P("""<b>Grafo de compatibilidad.</b> Se comparan todos los pares de secciones de cursos distintos y cada comparación revisa hasta b² pares de bloques:
               O(N²·b²) = O(n²·s²·b²), tanto en el mejor como en el peor caso. La memoria es O(N²) en el peor caso.""")]
    S += [P("""<b>Fuerza bruta.</b> Recorre todo el producto cartesiano: Θ(Π(s<sub>i</sub> + e<sub>i</sub>)) combinaciones, con e<sub>i</sub> = 1 si el curso es electivo, y por cada una revisa
               O(n²) pares con consulta O(1): O((s+1)<super>n</super>·n²). Mejor y peor caso coinciden porque nunca poda.""")]
    S += [P("""<b>DFS con backtracking.</b> Cada nodo cuesta O(n) (se compara la sección candidata contra las ya elegidas). El peor caso ocurre cuando casi nada se cruza y los créditos no restringen:
               el árbol tiene O((s+1)<super>n</super>) nodos, así que O((s+1)<super>n</super>·n), más O(V·(n·b·log(n·b) + log k)) para calcular métricas y mantener el heap. El mejor caso es cuando la poda
               actúa de inmediato (por ejemplo, los créditos mínimos son inalcanzables y se poda en la raíz): O(1) tras construir el grafo. Memoria: O(n) por la pila de recursión, más O(k).""")]
    S += [P("""<b>BFS por niveles.</b> Explora los mismos estados, por lo que su tiempo es igual al del DFS. Su memoria es O(tamaño de la mayor frontera), que en el peor caso también es exponencial,
               frente al O(n) del DFS.""")]
    S += [P("""<b>Voraz puro.</b> La fase 1 recorre los obligatorios, ordena sus secciones y consulta el grafo: O(n·s·log s + n²·s). La fase 2 repite, a lo más m<sub>e</sub> veces (cada una agrega un curso y los
               créditos están acotados), una búsqueda sobre las O(n·s) secciones candidatas, cada una con O(n) consultas al grafo y O(n·b·log(n·b)) para evaluar el puntaje: O(m<sub>e</sub>·n·s·(n + n·b·log(n·b))).
               Es <b>polinomial</b> en todos los casos; el mejor caso es cuando la fase 1 falla o termina de inmediato: O(n²·s). El precio es que no explora alternativas.""")]
    S += [H(2, "6.3 Resumen y comparación con lo medido")]
    S += T([["Algoritmo", "Mejor caso", "Peor caso", "Memoria", "Observado en las pruebas"],
            ["Fuerza bruta", "Θ((s+1)<super>n</super>·n²)", "Θ((s+1)<super>n</super>·n²)", "O(k)", f"Se multiplica por {num(rB[b1]['bf_ms'] / rB[b0]['bf_ms'], 1)} al pasar de n = {b0} a {b1}"],
            ["DFS + backtracking", "O(1) (poda en la raíz)", "O((s+1)<super>n</super>·n)", "O(n + k)", f"Nodos ∝ n<super>{num(ajB['exponente_potencia'], 1)}</super> en B (R² = {num(ajB['r2_potencia'], 3)})"],
            ["BFS por niveles", "O(1)", "O((s+1)<super>n</super>·n)", "O(frontera) — exponencial", f"Mismo tiempo que el DFS; {num(rr['bfs_frontera'], 0)} estados en memoria con n = {nmaxB}"],
            ["Voraz puro", "O(n²·s)", "O(m<sub>e</sub>·n²·s·b·log(n·b))", "O(n)", f"Tiempo ∝ n<super>{num(pend_vor, 1)}</super> en B"]],
           [3.0, 3.1, 3.7, 2.6, 4.6], fs=7.6)
    S += [H(2, "6.4 Comportamiento en función del tamaño y comparación con la teoría")]
    S += [P(f"""El peor caso del DFS es exponencial, y eso es lo que predice la teoría para el espacio total (las curvas rojas de la Figura 4 crecen de forma exponencial). Pero la
               <b>poda por créditos</b> cambia el comportamiento en el caso realista. Si c<sub>máx</sub> limita a m<sub>e</sub> el número de electivos que entran, un estado parcial es
               un subconjunto de a lo más m<sub>e</sub> electivos (más los obligatorios), cada uno con una sección. Hay O(n<super>m</super>) subconjuntos posibles de electivos, con m = m<sub>e</sub>, multiplicados por
               una constante (las secciones elevadas al número de cursos que caben), y el DFS recorre n niveles: visita O(n<super>m+1</super>) nodos, es decir, <b>crece como un polinomio en n</b> de grado m<sub>e</sub> + 1.""")]
    S += [P(f"""<b>Contraste con el experimento.</b> En el escenario B hay {n_ob} obligatorios de 3 créditos y c<sub>máx</sub> = {pB.cred_max}, de modo que m<sub>e</sub> = {eB} y la teoría predice un
               crecimiento de orden n<super>{eB + 1}</super>. El ajuste de los nodos medidos da n<super>{num(ajB['exponente_potencia'], 2)}</super> con R² = {num(ajB['r2_potencia'], 3)}, claramente mejor que
               el ajuste exponencial (R² = {num(ajB['r2_exponencial'], 3)}); ver Figura 8. El exponente global es algo mayor que {eB + 1} porque en el rango n = {nsB[0]}–{nmaxB} los términos de
               menor orden todavía pesan. Eso se aprecia en los exponentes locales entre tamaños consecutivos, que descienden hacia el valor teórico:
               {', '.join(f'{a}→{b}: {num(e, 2)}' for a, b, e in local[-4:])}.""")]
    S += [FIG(os.path.join(GRAF, "6_ajuste_complejidad_B.png"), 12.5, "Figura 8. Nodos explorados por el DFS en el escenario B (escala log-log) y ajuste de potencia.")]
    S += [P(f"""<b>Escenario A.</b> Aquí c<sub>máx</sub> = 3n no limita cuántos cursos entran, así que no se aplica la cota anterior y el peor caso exponencial sigue vigente en teoría. En la práctica el costo no llega a
               ese extremo; la explicación más probable (no verificada por separado) es que al crecer n las clases se solapan cada vez más y muchas ramas se podan por cruce. El ajuste global de los nodos tiene un R² bajo
               ({num(ajA['r2_potencia'], 2)} en potencia y {num(ajA['r2_exponencial'], 2)} en exponencial), señal de que en este escenario el costo depende de la instancia más que del tamaño.""")]
    S += [P(f"""<b>Voraz puro.</b> La cota teórica es polinomial. El tiempo medido crece aproximadamente como n<super>{num(pend_vor, 1)}</super>, menor que el término cuadrático de la cota, lo cual es compatible con ella porque es una cota de peor caso. Además la fase 2 termina pronto (a lo más m<sub>e</sub> = {eB} iteraciones) y a tamaños pequeños pesan los costos constantes.""")]

    # ================================================ 7. CONCLUSIONES
    S += [H(1, "7. Conclusiones")]
    S += BUL([
        "Se implementaron cuatro algoritmos para el problema de armar horarios sin cruces. Los tres exactos (fuerza bruta, DFS con backtracking y BFS) devuelven las mismas soluciones en todas las pruebas, y el voraz puro entrega una solución aproximada.",
        f"La estrategia voraz resultó útil de dos maneras: como algoritmo completo es entre {num(min(acel), 0)} y {num(max(acel), 0)} veces más rápido que el DFS en el escenario B ({num(rr['vor_ms'], 1)} ms frente a {num(rr['dfs_ms'], 0)} ms con n = {nmaxB}) aunque no garantiza ni el óptimo ni la existencia de solución; y como criterio de orden dentro del DFS hace que las mejores soluciones aparezcan primero ({pct(cor(True, lims[0]), 0)} frente a {pct(cor(False, lims[0]), 0)} del óptimo al cortar tras {num(lims[0], 0)} soluciones).",
        "El backtracking con poda es necesario para recuperar exactitud: el contraejemplo de la sección 3.4 muestra que las decisiones locales pueden dejar sin salida a un curso aunque exista solución.",
        f"La poda reduce el espacio de búsqueda de {sci(rr['espacio'])} combinaciones a {num(rr['dfs_nodos'], 0)} nodos con n = {nmaxB}; en el caso realista (carga de créditos acotada) el costo crece como una potencia de n (≈ n<super>{num(ajB['exponente_potencia'], 1)}</super>), coherente con el análisis teórico, aunque el peor caso general sigue siendo exponencial.",
        "BFS y DFS exploran lo mismo, pero el BFS necesita mucha más memoria, por lo que DFS es la opción adecuada para este problema.",
        "Recomendación de uso: DFS con corte y orden voraz para respuestas rápidas y buenas; DFS exhaustivo cuando se necesite garantizar el óptimo con carga de créditos acotada; voraz puro como primera propuesta inmediata.",
        "Trabajo futuro: una búsqueda con cota (<i>branch and bound</i>) que use el puntaje como cota superior para podar ramas que no puedan superar a la mejor solución, y probar con datos reales de oferta de matrícula."])

    # ================================================ 8. REFERENCIAS
    S += [H(1, "8. Referencias bibliográficas")]
    for ref in ["Cormen, T. H., Leiserson, C. E., Rivest, R. L., &amp; Stein, C. (2022). <i>Introduction to Algorithms</i> (4.ª ed.). MIT Press.",
                "Kleinberg, J., &amp; Tardos, É. (2005). <i>Algorithm Design</i>. Pearson/Addison-Wesley.",
                "Skiena, S. S. (2020). <i>The Algorithm Design Manual</i> (3.ª ed.). Springer.",
                "Garey, M. R., &amp; Johnson, D. S. (1979). <i>Computers and Intractability: A Guide to the Theory of NP-Completeness</i>. W. H. Freeman.",
                "Keil, J. M. (1992). On the complexity of scheduling tasks with discrete starting times. <i>Operations Research Letters</i>, 12(5), 293–295.",
                "Russell, S., &amp; Norvig, P. (2021). <i>Artificial Intelligence: A Modern Approach</i> (4.ª ed.). Pearson. (Capítulo sobre búsqueda con backtracking en problemas de satisfacción de restricciones.)",
                "Python Software Foundation. <i>heapq — Heap queue algorithm</i>. Documentación de Python 3."]:
        S += [Paragraph(ref, EST["bul"], bulletText="•")]

    # ----------------------------------------------------------- construir
    doc = Doc(salida, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2.1 * cm,
              title="UniPlan: documento técnico", author="; ".join(equipo["integrantes"]),
              subject="Análisis y Diseño de Algoritmos · Examen final 2026-2")
    marco = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="portada", frames=[marco]),
                          PageTemplate(id="normal", frames=[marco], onPage=pie_pagina)])
    doc.multiBuild(S)
    return salida


GRAF = os.path.join(RAIZ, "salidas", "graficas")


def main():
    ap = argparse.ArgumentParser(description="Genera el documento técnico en PDF")
    ap.add_argument("--equipo", default=os.path.join(RAIZ, "informe", "datos_equipo.json"))
    ap.add_argument("--salida", default=os.path.join(RAIZ, "informe", "UniPlan_informe_tecnico.pdf"))
    a = ap.parse_args()
    equipo = json.load(open(a.equipo, encoding="utf-8"))
    ruta = construir(a.salida, equipo)
    print("PDF generado:", ruta)


if __name__ == "__main__":
    main()
