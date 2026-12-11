"""Base de datos SQLite (stdlib). Las claves foráneas definen qué se borra en cascada."""
import os
import sqlite3

RUTA_POR_DEFECTO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uniplan.db")


def ruta_db() -> str:
    return os.environ.get("UNIPLAN_DB", RUTA_POR_DEFECTO)


ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios(
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  rol TEXT NOT NULL CHECK(rol IN ('admin','docente','alumno')),
  pass_hash TEXT NOT NULL, salt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sesiones(
  token_hash TEXT PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  expira REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cursos(
  id TEXT PRIMARY KEY, nombre TEXT NOT NULL,
  creditos INTEGER NOT NULL CHECK(creditos > 0), obligatorio INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS disponibilidad(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  docente_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  dia INTEGER NOT NULL, inicio INTEGER NOT NULL, fin INTEGER NOT NULL CHECK(fin > inicio));
CREATE TABLE IF NOT EXISTS secciones(
  id TEXT PRIMARY KEY,
  curso_id TEXT NOT NULL REFERENCES cursos(id) ON DELETE CASCADE,
  docente_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
  estado TEXT NOT NULL DEFAULT 'borrador' CHECK(estado IN ('borrador','publicada')));
CREATE TABLE IF NOT EXISTS bloques(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  seccion_id TEXT NOT NULL REFERENCES secciones(id) ON DELETE CASCADE,
  dia INTEGER NOT NULL, inicio INTEGER NOT NULL, fin INTEGER NOT NULL CHECK(fin > inicio));
"""


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(ruta_db(), check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def get_db():
    """Una conexión por petición: commit si todo sale bien, rollback si hay error."""
    con = conectar()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
