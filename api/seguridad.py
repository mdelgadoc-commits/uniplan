"""Contraseñas, sesiones y control de permisos por rol."""
import hashlib
import hmac
import os
import secrets
import time

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .db import get_db

ITERACIONES = int(os.environ.get("UNIPLAN_PBKDF2_ITER", "200000"))
HORAS_SESION = 8
bearer = HTTPBearer(auto_error=False)


def hashear(password: str, salt: str = None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERACIONES)
    return h.hex(), salt


def verificar(password: str, pass_hash: str, salt: str) -> bool:
    return hmac.compare_digest(hashear(password, salt)[0], pass_hash)


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def insertar_usuario(con, nombre, email, password, rol) -> int:
    h, salt = hashear(password)
    cur = con.execute(
        "INSERT INTO usuarios(nombre,email,rol,pass_hash,salt) VALUES (?,?,?,?,?)",
        (nombre, email.lower(), rol, h, salt))
    return cur.lastrowid


def crear_sesion(con, usuario_id: int) -> str:
    token = secrets.token_urlsafe(32)
    # En la BD se guarda solo el hash del token: si se filtra la BD, no sirven.
    con.execute("INSERT INTO sesiones VALUES (?,?,?)",
                (_sha(token), usuario_id, time.time() + HORAS_SESION * 3600))
    return token


def usuario_actual(cred: HTTPAuthorizationCredentials = Depends(bearer), con=Depends(get_db)):
    if cred is None:
        raise HTTPException(401, "Falta iniciar sesión", headers={"WWW-Authenticate": "Bearer"})
    fila = con.execute(
        "SELECT u.id,u.nombre,u.email,u.rol,s.expira,s.token_hash FROM sesiones s "
        "JOIN usuarios u ON u.id = s.usuario_id WHERE s.token_hash = ?",
        (_sha(cred.credentials),)).fetchone()
    if fila is None or fila["expira"] < time.time():
        raise HTTPException(401, "Sesión inválida o expirada", headers={"WWW-Authenticate": "Bearer"})
    return dict(fila)


def requiere(*roles):
    """Dependencia: deja pasar solo a los roles indicados (403 si no)."""
    def dep(u=Depends(usuario_actual)):
        if u["rol"] not in roles:
            raise HTTPException(403, "No tienes permiso para esta acción")
        return u
    return dep
