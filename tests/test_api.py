"""Pruebas de la API: permisos por rol, reglas de negocio y borrado.
Ejecutar:  python -m unittest tests.test_api -v
"""
import os
import tempfile
import unittest

_TMP = tempfile.mkdtemp()
os.environ["UNIPLAN_DB"] = os.path.join(_TMP, "test.db")
os.environ["UNIPLAN_PBKDF2_ITER"] = "1000"          # rápido solo para pruebas
os.environ["UNIPLAN_ADMIN_EMAIL"] = "admin@t.test"
os.environ["UNIPLAN_ADMIN_PASSWORD"] = "admin12345"

from fastapi.testclient import TestClient            # noqa: E402
from api import app as appmod                         # noqa: E402
from api.seed import sembrar                          # noqa: E402

client = TestClient(appmod.app)


def reiniciar(con_admin=True):
    ruta = os.environ["UNIPLAN_DB"]
    if os.path.exists(ruta):
        os.remove(ruta)
    if con_admin:
        appmod.iniciar_db()


def entrar(email, pw):
    r = client.post("/api/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


class Base(unittest.TestCase):
    def setUp(self):
        reiniciar()
        self.admin = entrar("admin@t.test", "admin12345")
        self.docente_id = self.crear("docente", "doc@t.test")
        self.crear("alumno", "alu@t.test")
        self.doc = entrar("doc@t.test", "clave12345")
        self.alu = entrar("alu@t.test", "clave12345")
        r = client.post("/api/cursos", headers=self.admin,
                        json={"id": "MAT101", "nombre": "Cálculo I", "creditos": 4, "obligatorio": True})
        self.assertEqual(r.status_code, 201)

    def crear(self, rol, email):
        r = client.post("/api/usuarios", headers=self.admin,
                        json={"nombre": rol, "email": email, "password": "clave12345", "rol": rol})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def disp(self, dia="Lun", ini="08:00", fin="12:00", headers=None):
        return client.post("/api/disponibilidad", headers=headers or self.doc,
                           json={"dia": dia, "inicio": ini, "fin": fin})

    def seccion(self, codigo="A", bloques=(("Lun", "08:00", "10:00"),), headers=None):
        return client.post("/api/secciones", headers=headers or self.doc,
                           json={"curso_id": "MAT101", "codigo": codigo, "bloques": [list(b) for b in bloques]})


class TestAutenticacion(Base):
    def test_sin_token_401(self):
        self.assertEqual(client.get("/api/catalogo").status_code, 401)
        self.assertEqual(client.post("/api/horarios", json={"preferencias": {}}).status_code, 401)

    def test_token_falso_401(self):
        r = client.get("/api/yo", headers={"Authorization": "Bearer inventado"})
        self.assertEqual(r.status_code, 401)

    def test_login_incorrecto_401(self):
        r = client.post("/api/login", json={"email": "doc@t.test", "password": "mala"})
        self.assertEqual(r.status_code, 401)
        r = client.post("/api/login", json={"email": "nadie@t.test", "password": "x"})
        self.assertEqual(r.status_code, 401)

    def test_logout_invalida_token(self):
        self.assertEqual(client.post("/api/logout", headers=self.alu).status_code, 204)
        self.assertEqual(client.get("/api/yo", headers=self.alu).status_code, 401)


class TestPermisosPorRol(Base):
    def test_alumno_no_gestiona(self):
        h = self.alu
        self.assertEqual(client.get("/api/usuarios", headers=h).status_code, 403)
        self.assertEqual(client.post("/api/cursos", headers=h, json={"id": "X1X", "nombre": "x", "creditos": 1}).status_code, 403)
        self.assertEqual(self.disp(headers=h).status_code, 403)
        self.assertEqual(self.seccion(headers=h).status_code, 403)
        self.assertEqual(client.get("/api/secciones", headers=h).status_code, 403)

    def test_docente_no_es_admin(self):
        h = self.doc
        self.assertEqual(client.get("/api/usuarios", headers=h).status_code, 403)
        self.assertEqual(client.delete("/api/cursos/MAT101", headers=h).status_code, 403)
        self.assertEqual(client.post("/api/secciones/MAT101-A/publicar", headers=h).status_code, 403)

    def test_docente_no_toca_lo_ajeno(self):
        otro = self.crear("docente", "otro@t.test")
        otro_h = entrar("otro@t.test", "clave12345")
        d = self.disp().json()
        # otro docente no puede borrar mi disponibilidad ni crear la suya a nombre mío
        self.assertEqual(client.delete(f"/api/disponibilidad/{d['id']}", headers=otro_h).status_code, 403)
        r = client.post("/api/disponibilidad", headers=otro_h,
                        json={"docente_id": self.docente_id, "dia": "Mar", "inicio": "08:00", "fin": "10:00"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(client.get(f"/api/disponibilidad?docente_id={self.docente_id}", headers=otro_h).status_code, 403)
        # ni borrar mis secciones
        self.seccion()
        self.assertEqual(client.delete("/api/secciones/MAT101-A", headers=otro_h).status_code, 403)


class TestReglasDeNegocio(Base):
    def test_seccion_fuera_de_disponibilidad(self):
        self.disp("Lun", "08:00", "10:00")
        self.assertEqual(self.seccion(bloques=[("Lun", "09:00", "11:00")]).status_code, 422)
        self.assertEqual(self.seccion(bloques=[("Mar", "08:00", "09:00")]).status_code, 422)
        self.assertEqual(self.seccion(bloques=[("Lun", "08:00", "10:00")]).status_code, 201)

    def test_disponibilidad_contigua_se_une(self):
        self.disp("Lun", "08:00", "10:00")
        self.disp("Lun", "10:00", "12:00")
        self.assertEqual(self.seccion(bloques=[("Lun", "09:00", "11:00")]).status_code, 201)

    def test_docente_no_se_cruza_consigo_mismo(self):
        self.disp("Lun", "08:00", "14:00")
        self.assertEqual(self.seccion("A", [("Lun", "08:00", "10:00")]).status_code, 201)
        self.assertEqual(self.seccion("B", [("Lun", "09:00", "11:00")]).status_code, 409)
        self.assertEqual(self.seccion("B", [("Lun", "10:00", "12:00")]).status_code, 201)  # borde exacto

    def test_validaciones_de_entrada(self):
        self.assertEqual(self.disp("Lun", "10:00", "08:00").status_code, 422)
        r = client.post("/api/disponibilidad", headers=self.doc, json={"dia": "Dom", "inicio": "08:00", "fin": "09:00"})
        self.assertEqual(r.status_code, 422)
        r = client.post("/api/usuarios", headers=self.admin,
                        json={"nombre": "x", "email": "mal", "password": "corta", "rol": "alumno"})
        self.assertEqual(r.status_code, 422)

    def test_flujo_publicacion_y_catalogo(self):
        self.disp()
        self.seccion()
        self.assertEqual(client.get("/api/catalogo", headers=self.alu).json()["cursos"], [])   # borrador: invisible
        self.assertEqual(client.post("/api/secciones/MAT101-A/publicar", headers=self.admin).status_code, 200)
        cat = client.get("/api/catalogo", headers=self.alu).json()["cursos"]
        self.assertEqual(cat[0]["secciones"][0]["bloques"], [["Lun", "08:00", "10:00"]])


class TestBorrado(Base):
    def test_no_borrar_disponibilidad_que_sostiene_una_seccion(self):
        d = self.disp("Lun", "08:00", "12:00").json()
        self.seccion()
        self.assertEqual(client.delete(f"/api/disponibilidad/{d['id']}", headers=self.doc).status_code, 409)
        client.delete("/api/secciones/MAT101-A", headers=self.doc)
        self.assertEqual(client.delete(f"/api/disponibilidad/{d['id']}", headers=self.doc).status_code, 204)

    def test_docente_no_borra_publicada(self):
        self.disp()
        self.seccion()
        client.post("/api/secciones/MAT101-A/publicar", headers=self.admin)
        self.assertEqual(client.delete("/api/secciones/MAT101-A", headers=self.doc).status_code, 403)
        self.assertEqual(client.delete("/api/secciones/MAT101-A", headers=self.admin).status_code, 204)

    def test_borrar_curso_requiere_forzar(self):
        self.disp()
        self.seccion()
        self.assertEqual(client.delete("/api/cursos/MAT101", headers=self.admin).status_code, 409)
        self.assertEqual(client.delete("/api/cursos/MAT101?forzar=true", headers=self.admin).status_code, 204)
        self.assertEqual(client.get("/api/secciones", headers=self.admin).json(), [])   # cascada

    def test_borrar_docente_con_secciones_409(self):
        self.disp()
        self.seccion()
        self.assertEqual(client.delete(f"/api/usuarios/{self.docente_id}", headers=self.admin).status_code, 409)

    def test_alumno_borra_su_cuenta_y_sus_datos(self):
        self.assertEqual(client.delete("/api/yo", headers=self.alu).status_code, 204)
        self.assertEqual(client.get("/api/yo", headers=self.alu).status_code, 401)        # sesión eliminada
        r = client.post("/api/login", json={"email": "alu@t.test", "password": "clave12345"})
        self.assertEqual(r.status_code, 401)

    def test_docente_sin_secciones_borra_cuenta_y_su_disponibilidad(self):
        self.disp()
        self.assertEqual(client.delete("/api/yo", headers=self.doc).status_code, 204)
        self.assertEqual(client.get("/api/disponibilidad", headers=self.admin).json(), [])

    def test_no_se_borra_al_ultimo_admin(self):
        yo = client.get("/api/yo", headers=self.admin).json()
        self.assertEqual(client.delete("/api/yo", headers=self.admin).status_code, 409)
        self.assertEqual(client.delete(f"/api/usuarios/{yo['id']}", headers=self.admin).status_code, 409)


class TestIntegracionConElMotor(unittest.TestCase):
    """La API debe dar EXACTAMENTE lo mismo que el back de la Prueba 2 del informe."""

    def test_misma_cuenta_que_la_prueba_2(self):
        reiniciar(con_admin=False)   # la siembra de demo exige una base vacía
        sembrar()
        h = entrar("alumno@uniplan.test", "alumno12345")
        cuerpo = {"preferencias": {"cred_min": 14, "cred_max": 18, "k": 5, "hora_ini": "08:00", "hora_fin": "16:00",
                                   "dias_pref": ["Lun", "Mar", "Mié", "Jue"], "tolerancia_hueco": 15},
                  "modo": "exhaustivo"}
        r = client.post("/api/horarios", headers=h, json=cuerpo)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual(d["stats"]["total_validas"], 2070)
        self.assertEqual(len(d["horarios"]), 5)
        self.assertAlmostEqual(d["horarios"][0]["puntaje"], 14.0)
        m = d["horarios"][0]["metricas"]
        self.assertEqual((m["hora_entrada"], m["hora_salida"], m["dias"]), ("08:00", "16:00", ["Lun", "Mar", "Mié", "Jue"]))
        # modo voraz con límite
        cuerpo.update(modo="voraz", limite_validas=50)
        d2 = client.post("/api/horarios", headers=h, json=cuerpo).json()
        self.assertEqual(d2["stats"]["total_validas"], 50)
        self.assertTrue(d2["stats"]["truncado"])

    def test_preferencias_invalidas_422(self):
        reiniciar(con_admin=False)   # la siembra de demo exige una base vacía
        sembrar()
        h = entrar("alumno@uniplan.test", "alumno12345")
        r = client.post("/api/horarios", headers=h, json={"preferencias": {"cred_min": 20, "cred_max": 10}})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
