"""Base de datos (Módulo personal y familiar) — reestructuración de
formularios (pedido explícito de la clienta, ver CLAUDE.md "Rediseño/
reubicación de algunos formularios y solapas" para la cita completa):
agrupa los tres catálogos livianos que antes vivían como solapas de
"Control de pagos" ("Inmuebles personales"/"Rodados"/"Personas", los
tres anidados de `catalogos.py`, sin código propio — ver el docstring
de `app.gui.pantallas.control_pagos` para qué quedó ahí: "Carga y
control" e "Historial" nomás). Vive debajo de "Vista rápida y
configuración" dentro de "Módulo personal y familiar".

Mismo patrón que Usuarios y permisos/Archivos y listas: título Nivel 1
fijo + `QTabWidget` con las tres solapas, cada `PantallaCRUD` construida
con `anidado=True` (ver `crud_generico.py`)."""
from __future__ import annotations

import sqlite3

from PySide6.QtWidgets import QLabel, QTabWidget, QVBoxLayout, QWidget

from app.gui.pantallas import catalogos


class PantallaBaseDatosPersonal(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Base de datos".upper())
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self.panel_inmuebles_personales = catalogos.pantalla_inmuebles_personales(conn, anidado=True)
        self.pestanas.addTab(self.panel_inmuebles_personales, "Inmuebles personales")
        self.panel_rodados = catalogos.pantalla_rodados(conn, anidado=True)
        self.pestanas.addTab(self.panel_rodados, "Rodados")
        self.panel_personas = catalogos.pantalla_personas_familia(conn, anidado=True)
        self.pestanas.addTab(self.panel_personas, "Personas")
        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)
