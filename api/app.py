"""API de UniPlan.  Ejecutar:  uvicorn api.app:app --reload

Reglas de negocio (todas se validan AQUÍ, no en el front):
  * El docente declara su disponibilidad.
  * Las secciones solo pueden crearse dentro de esa disponibilidad y sin
    cruzarse con otra sección del mismo docente.
  * Una sección nace en 'borrador'; el admin la publica.
  * El alumno solo ve secciones publicadas y genera horarios con ellas.
"""
import os
import sqlite3

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from uniplan.models import DIAS, Bloque, Curso, Seccion, a_minutos, a_texto
from uniplan.loader import preferencias_desde_dict
from uniplan.search import MotorBusqueda

from .db import ESQUEMA, conectar, get_db
from .esquemas import (BusquedaIn, CursoIn, DisponibilidadIn, LoginIn, SeccionIn, UsuarioIn)
from .seguridad import (bearer, crear_sesion, hashear, insertar_usuario, requiere,
                        usuario_actual, verificar, _sha)

MAX_NODOS = 1_000_000   # tope de seguridad: ninguna búsqueda puede colgar el servidor

app = FastAPI(title="UniPlan API", version="0.1")
app.add_middleware(CORSMiddleware,
                   allow_origins=os.environ.get("UNIPLAN_CORS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])


def iniciar_db():
    con = conectar()
    con.executescript(ESQUEMA)
    if con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0:
        mail, pw = os.environ.get("UNIPLAN_ADMIN_EMAIL"), os.environ.get("UNIPLAN_ADMIN_PASSWORD")
        if mail and pw:
            insertar_usuario(con, "Administrador", mail, pw, "admin")
    con.commit()
    con.close()


iniciar_db()


# ----------------------------------------------------------------- utilidades
def _publico(u) -> dict:
    return {"id": u["id"], "nombre": u["nombre"], "email": u["email"], "rol": u["rol"]}


def _fusionar(intervalos):
    out = []
    for a, b in sorted(intervalos):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _cubierto(con, docente_id, dia, ini, fin, excluir_disp=None) -> bool:
    """¿El bloque cabe dentro de la disponibilidad (unión de intervalos) del docente?"""
    q = "SELECT inicio,fin FROM disponibilidad WHERE docente_id=? AND dia=?"
    args = [docente_id, dia]
    if excluir_disp is not None:
        q += " AND id != ?"
        args.append(excluir_disp)
    ivs = _fusionar([(r["inicio"], r["fin"]) for r in con.execute(q, args)])
    return any(a <= ini and fin <= b for a, b in ivs)


def _docente_objetivo(con, u, docente_id):
    if u["rol"] == "docente":
        if docente_id not in (None, u["id"]):
            raise HTTPException(403, "Solo puedes gestionar tu propia disponibilidad y secciones")
        return u["id"]
    if docente_id is None:
        raise HTTPException(422, "Indica docente_id")
    f = con.execute("SELECT rol FROM usuarios WHERE id=?", (docente_id,)).fetchone()
    if f is None or f["rol"] != "docente":
        raise HTTPException(404, "Docente no encontrado")
    return docente_id


def _rango(d_ini, d_fin):
    ini, fin = a_minutos(d_ini), a_minutos(d_fin)
    if ini >= fin:
        raise HTTPException(422, "La hora de fin debe ser posterior a la de inicio")
    return ini, fin


def _borrar_usuario(con, uid: int):
    f = con.execute("SELECT rol FROM usuarios WHERE id=?", (uid,)).fetchone()
    if f is None:
        raise HTTPException(404, "Usuario no encontrado")
    if f["rol"] == "admin" and con.execute(
            "SELECT COUNT(*) FROM usuarios WHERE rol='admin'").fetchone()[0] <= 1:
        raise HTTPException(409, "No se puede borrar al último administrador")
    try:
        con.execute("DELETE FROM usuarios WHERE id=?", (uid,))   # cascada: sesiones y disponibilidad
    except sqlite3.IntegrityError:
        raise HTTPException(409, "El docente tiene secciones asignadas: bórralas o reasígnalas primero")


def _secciones_json(con, donde="", args=()):
    filas = con.execute(
        "SELECT s.id,s.curso_id,s.estado,s.docente_id,u.nombre AS docente FROM secciones s "
        "JOIN usuarios u ON u.id=s.docente_id " + donde + " ORDER BY s.id", args).fetchall()
    out = []
    for s in filas:
        bl = con.execute("SELECT dia,inicio,fin FROM bloques WHERE seccion_id=? ORDER BY dia,inicio", (s["id"],))
        out.append({"id": s["id"], "curso_id": s["curso_id"], "estado": s["estado"],
                    "docente_id": s["docente_id"], "docente": s["docente"],
                    "bloques": [[DIAS[b["dia"]], a_texto(b["inicio"]), a_texto(b["fin"])] for b in bl]})
    return out


def _catalogo_publicado(con):
    cursos = []
    for c in con.execute("SELECT * FROM cursos ORDER BY id").fetchall():
        secs = _secciones_json(con, "WHERE s.curso_id=? AND s.estado='publicada'", (c["id"],))
        if secs:
            cursos.append({"id": c["id"], "nombre": c["nombre"], "creditos": c["creditos"],
                           "obligatorio": bool(c["obligatorio"]),
                           "secciones": [{"id": s["id"], "docente": s["docente"], "bloques": s["bloques"]} for s in secs]})
    return cursos


def _a_dominio(catalogo):
    return [Curso(c["id"], c["nombre"], c["creditos"],
                  [Seccion(s["id"], c["id"],
                           tuple(Bloque(DIAS.index(d), a_minutos(i), a_minutos(f)) for d, i, f in s["bloques"]),
                           s["docente"]) for s in c["secciones"]],
                  c["obligatorio"]) for c in catalogo]


def _horario_json(h):
    m = h.metricas
    return {"puntaje": round(h.puntaje, 4), "creditos": h.creditos,
            "secciones": [{"id": s.id, "curso_id": s.curso_id, "docente": s.docente,
                           "bloques": [[DIAS[b.dia], a_texto(b.inicio), a_texto(b.fin)] for b in s.bloques]}
                          for s in h.secciones],
            "metricas": {"dias": [DIAS[d] for d in m["dias"]], "n_dias": m["n_dias"],
                         "huecos_min": m["huecos_min"], "n_huecos": m["n_huecos"],
                         "hora_entrada": a_texto(m["hora_entrada"]), "hora_salida": a_texto(m["hora_salida"])}}


# ------------------------------------------------------------ sesión y cuenta
@app.post("/api/login")
def login(d: LoginIn, con=Depends(get_db)):
    u = con.execute("SELECT * FROM usuarios WHERE email=?", (d.email.lower(),)).fetchone()
    if u is None:
        hashear(d.password)          # gasta el mismo tiempo: no revela si el correo existe
        ok = False
    else:
        ok = verificar(d.password, u["pass_hash"], u["salt"])
    if not ok:
        raise HTTPException(401, "Correo o contraseña incorrectos")
    return {"token": crear_sesion(con, u["id"]), "usuario": _publico(u)}


@app.post("/api/logout", status_code=204)
def logout(cred=Depends(bearer), u=Depends(usuario_actual), con=Depends(get_db)):
    con.execute("DELETE FROM sesiones WHERE token_hash=?", (_sha(cred.credentials),))
    return Response(status_code=204)


@app.get("/api/yo")
def yo(u=Depends(usuario_actual)):
    return _publico(u)


@app.delete("/api/yo", status_code=204)
def borrar_mi_cuenta(u=Depends(usuario_actual), con=Depends(get_db)):
    """Derecho al borrado: cada usuario puede eliminar su propia cuenta y sus datos."""
    _borrar_usuario(con, u["id"])
    return Response(status_code=204)


# ------------------------------------------------------------ usuarios (admin)
@app.post("/api/usuarios", status_code=201)
def crear_usuario(d: UsuarioIn, con=Depends(get_db), _=Depends(requiere("admin"))):
    try:
        uid = insertar_usuario(con, d.nombre, d.email, d.password, d.rol)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Ya existe un usuario con ese correo")
    return {"id": uid, "nombre": d.nombre, "email": d.email.lower(), "rol": d.rol}


@app.get("/api/usuarios")
def listar_usuarios(con=Depends(get_db), _=Depends(requiere("admin"))):
    return [_publico(u) for u in con.execute("SELECT id,nombre,email,rol FROM usuarios ORDER BY id")]


@app.delete("/api/usuarios/{uid}", status_code=204)
def borrar_usuario(uid: int, con=Depends(get_db), _=Depends(requiere("admin"))):
    _borrar_usuario(con, uid)
    return Response(status_code=204)


# ---------------------------------------------------------------- cursos
@app.post("/api/cursos", status_code=201)
def crear_curso(d: CursoIn, con=Depends(get_db), _=Depends(requiere("admin"))):
    try:
        con.execute("INSERT INTO cursos VALUES (?,?,?,?)", (d.id.upper(), d.nombre, d.creditos, int(d.obligatorio)))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Ya existe un curso con ese id")
    return {"id": d.id.upper(), "nombre": d.nombre, "creditos": d.creditos, "obligatorio": d.obligatorio}


@app.get("/api/cursos")
def listar_cursos(con=Depends(get_db), _=Depends(usuario_actual)):
    return [{"id": c["id"], "nombre": c["nombre"], "creditos": c["creditos"], "obligatorio": bool(c["obligatorio"])}
            for c in con.execute("SELECT * FROM cursos ORDER BY id")]


@app.delete("/api/cursos/{cid}", status_code=204)
def borrar_curso(cid: str, forzar: bool = False, con=Depends(get_db), _=Depends(requiere("admin"))):
    if con.execute("SELECT 1 FROM cursos WHERE id=?", (cid,)).fetchone() is None:
        raise HTTPException(404, "Curso no encontrado")
    n = con.execute("SELECT COUNT(*) FROM secciones WHERE curso_id=?", (cid,)).fetchone()[0]
    if n and not forzar:
        raise HTTPException(409, f"El curso tiene {n} secciones. Usa ?forzar=true para borrarlas también")
    con.execute("DELETE FROM cursos WHERE id=?", (cid,))     # cascada a secciones y bloques
    return Response(status_code=204)


# ---------------------------------------------------------- disponibilidad
@app.get("/api/disponibilidad")
def listar_disponibilidad(docente_id: int = None, con=Depends(get_db), u=Depends(requiere("admin", "docente"))):
    doc = u["id"] if u["rol"] == "docente" else docente_id
    if u["rol"] == "docente" and docente_id not in (None, u["id"]):
        raise HTTPException(403, "Solo puedes ver tu propia disponibilidad")
    q, args = "SELECT * FROM disponibilidad", ()
    if doc is not None:
        q, args = q + " WHERE docente_id=?", (doc,)
    return [{"id": r["id"], "docente_id": r["docente_id"], "dia": DIAS[r["dia"]],
             "inicio": a_texto(r["inicio"]), "fin": a_texto(r["fin"])}
            for r in con.execute(q + " ORDER BY docente_id,dia,inicio", args)]


@app.post("/api/disponibilidad", status_code=201)
def crear_disponibilidad(d: DisponibilidadIn, con=Depends(get_db), u=Depends(requiere("admin", "docente"))):
    doc = _docente_objetivo(con, u, d.docente_id)
    ini, fin = _rango(d.inicio, d.fin)
    cur = con.execute("INSERT INTO disponibilidad(docente_id,dia,inicio,fin) VALUES (?,?,?,?)",
                      (doc, DIAS.index(d.dia), ini, fin))
    return {"id": cur.lastrowid, "docente_id": doc, "dia": d.dia, "inicio": d.inicio, "fin": d.fin}


@app.delete("/api/disponibilidad/{did}", status_code=204)
def borrar_disponibilidad(did: int, con=Depends(get_db), u=Depends(requiere("admin", "docente"))):
    r = con.execute("SELECT * FROM disponibilidad WHERE id=?", (did,)).fetchone()
    if r is None:
        raise HTTPException(404, "Disponibilidad no encontrada")
    if u["rol"] == "docente" and r["docente_id"] != u["id"]:
        raise HTTPException(403, "Solo puedes borrar tu propia disponibilidad")
    # No dejar secciones fuera de la disponibilidad del docente
    for b in con.execute("SELECT b.*, b.seccion_id AS sid FROM bloques b JOIN secciones s ON s.id=b.seccion_id "
                         "WHERE s.docente_id=? AND b.dia=?", (r["docente_id"], r["dia"])):
        if not _cubierto(con, r["docente_id"], b["dia"], b["inicio"], b["fin"], excluir_disp=did):
            raise HTTPException(409, f"La sección {b['sid']} depende de esta disponibilidad: bórrala o muévela primero")
    con.execute("DELETE FROM disponibilidad WHERE id=?", (did,))
    return Response(status_code=204)


# ----------------------------------------------------------------- secciones
@app.post("/api/secciones", status_code=201)
def crear_seccion(d: SeccionIn, con=Depends(get_db), u=Depends(requiere("admin", "docente"))):
    doc = _docente_objetivo(con, u, d.docente_id)
    if con.execute("SELECT 1 FROM cursos WHERE id=?", (d.curso_id,)).fetchone() is None:
        raise HTTPException(404, "Curso no encontrado")
    bloques = []
    for dia, i, f in d.bloques:
        ini, fin = _rango(i, f)
        bloques.append((DIAS.index(dia), ini, fin))
    for x in range(len(bloques)):                       # bloques de la misma sección entre sí
        for y in range(x + 1, len(bloques)):
            a, b = bloques[x], bloques[y]
            if a[0] == b[0] and a[1] < b[2] and b[1] < a[2]:
                raise HTTPException(422, "Dos bloques de la misma sección se cruzan")
    for dia, ini, fin in bloques:
        if not _cubierto(con, doc, dia, ini, fin):
            raise HTTPException(422, f"El bloque {DIAS[dia]} {a_texto(ini)}-{a_texto(fin)} "
                                     "está fuera de la disponibilidad del docente")
        choque = con.execute(
            "SELECT s.id FROM bloques b JOIN secciones s ON s.id=b.seccion_id "
            "WHERE s.docente_id=? AND b.dia=? AND b.inicio < ? AND ? < b.fin", (doc, dia, fin, ini)).fetchone()
        if choque:
            raise HTTPException(409, f"El docente ya dicta la sección {choque['id']} en ese horario")
    sid = f"{d.curso_id}-{d.codigo.upper()}"
    try:
        con.execute("INSERT INTO secciones(id,curso_id,docente_id) VALUES (?,?,?)", (sid, d.curso_id, doc))
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"La sección {sid} ya existe")
    con.executemany("INSERT INTO bloques(seccion_id,dia,inicio,fin) VALUES (?,?,?,?)",
                    [(sid, *b) for b in bloques])
    return _secciones_json(con, "WHERE s.id=?", (sid,))[0]


@app.get("/api/secciones")
def listar_secciones(con=Depends(get_db), u=Depends(requiere("admin", "docente"))):
    if u["rol"] == "docente":
        return _secciones_json(con, "WHERE s.docente_id=?", (u["id"],))
    return _secciones_json(con)


@app.post("/api/secciones/{sid}/publicar")
def publicar_seccion(sid: str, con=Depends(get_db), _=Depends(requiere("admin"))):
    if con.execute("UPDATE secciones SET estado='publicada' WHERE id=?", (sid,)).rowcount == 0:
        raise HTTPException(404, "Sección no encontrada")
    return _secciones_json(con, "WHERE s.id=?", (sid,))[0]


@app.delete("/api/secciones/{sid}", status_code=204)
def borrar_seccion(sid: str, con=Depends(get_db), u=Depends(requiere("admin", "docente"))):
    s = con.execute("SELECT docente_id,estado FROM secciones WHERE id=?", (sid,)).fetchone()
    if s is None:
        raise HTTPException(404, "Sección no encontrada")
    if u["rol"] == "docente":
        if s["docente_id"] != u["id"]:
            raise HTTPException(403, "Solo puedes borrar tus propias secciones")
        if s["estado"] == "publicada":
            raise HTTPException(403, "Una sección publicada solo la puede borrar un administrador")
    con.execute("DELETE FROM secciones WHERE id=?", (sid,))   # cascada a bloques
    return Response(status_code=204)


# ------------------------------------------------- catálogo y generación (todos)
@app.get("/api/catalogo")
def catalogo(con=Depends(get_db), _=Depends(usuario_actual)):
    return {"cursos": _catalogo_publicado(con)}


@app.post("/api/horarios")
def horarios(b: BusquedaIn, con=Depends(get_db), _=Depends(usuario_actual)):
    cursos = _a_dominio(_catalogo_publicado(con))
    if not cursos:
        return {"stats": {"total_validas": 0, "nodos": 0, "podas_cruce": 0, "podas_creditos": 0,
                          "tiempo_ms": 0.0, "truncado": False}, "horarios": []}
    prefs = preferencias_desde_dict(b.preferencias.model_dump())
    limite = (b.limite_validas or 1000) if b.modo == "voraz" else None
    r = MotorBusqueda(cursos, prefs, max_nodos=MAX_NODOS).buscar(limite_validas=limite)
    return {"stats": {"total_validas": r.total_validas, "nodos": r.nodos, "podas_cruce": r.podas_cruce,
                      "podas_creditos": r.podas_creditos, "tiempo_ms": round(r.tiempo_s * 1000, 2),
                      "truncado": r.truncado},
            "horarios": [_horario_json(h) for h in r.horarios]}
