# UniPlan – generador de horarios de matrícula sin cruces

Proyecto final de Análisis y Diseño de Algoritmos. Genera combinaciones de
secciones sin cruces de horario y las ordena según las preferencias del
estudiante.

**Estrategia:** voraz (ordena las secciones candidatas) + DFS con backtracking
(explora y poda).

## Estructura
```
uniplan/
  models.py      # Bloque, Seccion, Curso, Preferencias, Horario
  loader.py      # carga catálogo y preferencias desde JSON
  conflicts.py   # ¿se cruzan dos bloques / secciones?
  graph.py       # grafo de compatibilidad (consulta O(1))
  search.py      # DFS + backtracking + orden voraz + top-K con heap
  metrics.py     # huecos, días ocupados, entrada/salida
  scoring.py     # puntaje con pesos configurables
  visualize.py   # cuadrícula en texto y PNG
data/            # catálogo y preferencias de ejemplo (JSON)
tests/           # pruebas unitarias
main.py          # demo por consola
benchmark.py     # pruebas de rendimiento
```

## Uso (Python 3.9+; matplotlib solo para el PNG)
```
python main.py                        # demo exhaustivo
python main.py --voraz 50             # corte temprano tras 50 válidas
python main.py --png salidas/mejor.png
python -m unittest -v                 # pruebas
python benchmark.py                   # rendimiento
```
Para usar tus propios datos, edita `data/catalogo_demo.json` y
`data/preferencias_demo.json` (mismo formato).
