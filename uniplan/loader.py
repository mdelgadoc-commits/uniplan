"""Capa 1b: carga del catálogo y las preferencias desde JSON."""
from __future__ import annotations
import json
from typing import List
from .models import (DIAS, Bloque, Curso, Preferencias, Seccion, a_minutos)


def cargar_catalogo(ruta: str) -> List[Curso]:
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    cursos = []
    for c in datos["cursos"]:
        secciones = []
        for s in c["secciones"]:
            bloques = tuple(
                Bloque(DIAS.index(dia), a_minutos(ini), a_minutos(fin))
                for dia, ini, fin in s["bloques"])
            secciones.append(Seccion(s["id"], c["id"], bloques,
                                     s.get("docente", "")))
        cursos.append(Curso(c["id"], c["nombre"], c["creditos"], secciones,
                            c.get("obligatorio", False)))
    return cursos


def preferencias_desde_dict(d: dict) -> Preferencias:
    """Construye Preferencias desde un dict (JSON de archivo o de la API)."""
    dias = d.get("dias_pref")
    w = d.get("pesos") or {}
    return Preferencias(
        cred_min=d["cred_min"], cred_max=d["cred_max"], k=d.get("k", 5),
        cursos_fijados=frozenset(d.get("cursos_fijados", [])),
        hora_ini=a_minutos(d.get("hora_ini", "08:00")),
        hora_fin=a_minutos(d.get("hora_fin", "18:00")),
        dias_pref=None if dias is None else frozenset(DIAS.index(x) for x in dias),
        tolerancia_hueco=d.get("tolerancia_hueco", 15),
        peso_creditos=w.get("creditos", 1.0), peso_huecos=w.get("huecos", 1.5),
        peso_dias=w.get("dias", 1.0), peso_fuera=w.get("fuera", 1.0),
        peso_dia_no_pref=w.get("dia_no_pref", 2.0),
    )


def cargar_preferencias(ruta: str) -> Preferencias:
    with open(ruta, encoding="utf-8") as f:
        return preferencias_desde_dict(json.load(f))
