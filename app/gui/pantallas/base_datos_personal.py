"""Base de datos (Módulo personal y familiar) — reestructuración de
formularios (pedido explícito de la clienta, ver CLAUDE.md "Rediseño/
reubicación de algunos formularios y solapas" para la cita completa):
agrupa los catálogos livianos que antes vivían como solapas de
"Control de pagos" ("Inmuebles personales"/"Rodados"/"Personas", los
tres anidados de `catalogos.py`, sin código propio — ver el docstring
de `app.gui.pantallas.control_pagos` para qué quedó ahí: "Carga y
control" e "Historial" nomás). Vive debajo de "Vista rápida y
configuración" dentro de "Módulo personal y familiar".

"Personas" se dividió después en varias solapas (pedido explícito de
la clienta, ver CLAUDE.md "Nuevos catálogos de Facturación mensual"):
"Personas de la familia"/"Pacientes de Celeste"/"Empresas y
comercios"/"Obras sociales y prepagas"/"Inquilinos" (esta última
sumada en una ronda posterior), todas sobre la MISMA tabla
`PersonaFamilia` discriminada por `Categoria` (ver `catalogos.
_pantalla_persona_familia`).

Mismo patrón que Usuarios y permisos/Archivos y listas: título Nivel 1
fijo + `QTabWidget` con las solapas, cada `PantallaCRUD` construida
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
        self.panel_personas_de_la_familia = catalogos.pantalla_personas_de_la_familia(conn, anidado=True)
        self.pestanas.addTab(self.panel_personas_de_la_familia, "Familia y personas relacionadas")
        self.panel_pacientes_de_celeste = catalogos.pantalla_pacientes_de_celeste(conn, anidado=True)
        self.pestanas.addTab(self.panel_pacientes_de_celeste, "Pacientes de Celeste")
        self.panel_empresas_y_comercios = catalogos.pantalla_empresas_y_comercios(conn, anidado=True)
        self.pestanas.addTab(self.panel_empresas_y_comercios, "Empresas y comercios")
        self.panel_obras_sociales_y_prepagas = catalogos.pantalla_obras_sociales_y_prepagas(conn, anidado=True)
        self.pestanas.addTab(
            self.panel_obras_sociales_y_prepagas, "Obras sociales, prepagas y equipos terapéuticos",
        )
        # Pedido explícito de la clienta: "Agregame una solapa al final
        # de la BD que diga 'Inquilinos'".
        self.panel_inquilinos = catalogos.pantalla_inquilinos(conn, anidado=True)
        self.pestanas.addTab(self.panel_inquilinos, "Inquilinos")
        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)
