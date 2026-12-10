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

## API (integración con el front)

```
pip install -r requirements.txt
python -m api.seed                      # datos de demo (una sola vez)
uvicorn api.app:app --reload            # http://localhost:8000/docs
```
Cuentas de demo: `admin@uniplan.test` / `admin12345`, `alumno@uniplan.test` /
`alumno12345`, `doc.mat101@uniplan.test` / `docente12345` (un docente por curso).
**Solo para desarrollo.** En producción define `UNIPLAN_ADMIN_EMAIL` y
`UNIPLAN_ADMIN_PASSWORD` antes de iniciar y no uses `api.seed`.
Variables: `UNIPLAN_DB` (ruta de la BD), `UNIPLAN_CORS` (orígenes permitidos, separados por coma).

### Flujo de negocio
1. El **docente** declara su disponibilidad (`/api/disponibilidad`).
2. El docente crea **secciones** dentro de esa disponibilidad y sin cruzarse con sus otras secciones (quedan en *borrador*).
3. El **admin** las publica. El **alumno** solo ve las publicadas y genera horarios con ellas.

### Permisos
| Acción | admin | docente | alumno |
|---|:-:|:-:|:-:|
| Ver catálogo publicado y generar horarios | ✓ | ✓ | ✓ |
| Usuarios y cursos (crear/borrar) | ✓ | ✗ | ✗ |
| Disponibilidad (crear/borrar) | cualquiera | solo la suya | ✗ |
| Crear sección | cualquiera | solo propias | ✗ |
| Publicar sección | ✓ | ✗ | ✗ |
| Borrar sección | cualquiera | propias en borrador | ✗ |
| Borrar su propia cuenta (`DELETE /api/yo`) | ✓* | ✓** | ✓ |

\* no el último admin. \** si no tiene secciones asignadas.

### Reglas de borrado
- Borrar un curso con secciones exige `?forzar=true` (borra también sus secciones y bloques).
- No se puede borrar una disponibilidad de la que dependa una sección.
- No se puede borrar a un docente con secciones asignadas, ni al último admin.
- Al borrar una cuenta se eliminan sus sesiones y su disponibilidad.

### Pruebas
`python -m unittest discover -s tests -t .` (35 pruebas: 14 del motor + 21 de la API).
