"""Datos de DEMO:  python -m api.seed   (no usar estas contraseñas en producción)."""
import json
import os

from uniplan.models import DIAS, a_minutos
from .db import conectar, ESQUEMA
from .seguridad import insertar_usuario

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "catalogo_demo.json")


def sembrar():
    con = conectar()
    con.executescript(ESQUEMA)
    if con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]:
        print("La base ya tiene datos; no se siembra nada.")
        return
    insertar_usuario(con, "Admin Demo", "admin@uniplan.test", "admin12345", "admin")
    insertar_usuario(con, "Alumno Demo", "alumno@uniplan.test", "alumno12345", "alumno")
    for c in json.load(open(DATA, encoding="utf-8"))["cursos"]:
        con.execute("INSERT INTO cursos VALUES (?,?,?,?)",
                    (c["id"], c["nombre"], c["creditos"], int(c.get("obligatorio", False))))
        # un docente por curso, disponible de lunes a sábado de 07:00 a 21:00
        did = insertar_usuario(con, f"Docente {c['nombre']}", f"doc.{c['id'].lower()}@uniplan.test",
                               "docente12345", "docente")
        for d in range(len(DIAS)):
            con.execute("INSERT INTO disponibilidad(docente_id,dia,inicio,fin) VALUES (?,?,?,?)",
                        (did, d, 7 * 60, 21 * 60))
        for s in c["secciones"]:
            con.execute("INSERT INTO secciones(id,curso_id,docente_id,estado) VALUES (?,?,?,'publicada')",
                        (s["id"], c["id"], did))
            for dia, ini, fin in s["bloques"]:
                con.execute("INSERT INTO bloques(seccion_id,dia,inicio,fin) VALUES (?,?,?,?)",
                            (s["id"], DIAS.index(dia), a_minutos(ini), a_minutos(fin)))
    con.commit()
    print("Demo lista: admin@uniplan.test / alumno@uniplan.test / doc.mat101@uniplan.test (etc.)")


if __name__ == "__main__":
    sembrar()
