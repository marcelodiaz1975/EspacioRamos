"""Base de datos (Espacio Ramos Consultorios) — antes "Base datos del
espacio". Reestructuración de formularios (pedido explícito de la
clienta, ver CLAUDE.md "Rediseño/reubicación de algunos formularios y
solapas" para la cita completa): sigue agrupando los cinco catálogos de
la estructura física/de contacto del espacio, en el orden de la cadena
de referencias que ya usan entre sí (Localidad → Edificio → Unidad →
Consultorio, más Responsables) — "Localidades", "Edificios",
"Unidades", "Consultorios", "Responsables" — y se le suman al final,
movidas tal cual desde "Archivos y listas", las tres solapas que
quedaban ahí sin relación con archivos/imágenes del espacio:
"Condiciones y normas", "Detalles complementarios de la propuesta" y
"Textos del sistema". Pasa a vivir debajo de "Vista rápida y
configuración" dentro de "Espacio Ramos Consultorios" — reemplaza al
Seccion viejo "Base datos del espacio", que queda eliminado.

Mismo patrón que Usuarios y permisos/Archivos y listas: título Nivel 1
fijo + `QTabWidget` con las ocho solapas, cada `PantallaCRUD` construida
con `anidado=True` (ver `crud_generico.py`). Recibe `secciones` (la
lista de `Seccion` del menú) y se la reenvía a `_PanelTextosDelSistema`
(mismo motivo que ya tenía "Archivos y listas": la necesita para
resolver la ayuda contextual F1 de cada pantalla)."""
from __future__ import annotations

import sqlite3

from PySide6.QtWidgets import QLabel, QTabWidget, QVBoxLayout, QWidget

from app.gui.main_window import Seccion
from app.gui.pantallas import catalogos
from app.gui.pantallas.textos_sistema import _PanelTextosDelSistema


class PantallaBaseDatosEspacio(QWidget):
    def __init__(self, conn: sqlite3.Connection, secciones: list[Seccion] | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Base de datos".upper())
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self.panel_localidades = catalogos.pantalla_localidades(conn, anidado=True)
        self.pestanas.addTab(self.panel_localidades, "Localidades")
        self.panel_edificios = catalogos.pantalla_edificios(conn, anidado=True)
        self.pestanas.addTab(self.panel_edificios, "Edificios")
        self.panel_unidades = catalogos.pantalla_unidades(conn, anidado=True)
        self.pestanas.addTab(self.panel_unidades, "Unidades")
        self.panel_consultorios = catalogos.pantalla_consultorios(conn, anidado=True)
        self.pestanas.addTab(self.panel_consultorios, "Consultorios")
        self.panel_responsables = catalogos.pantalla_responsables(conn, anidado=True)
        self.pestanas.addTab(self.panel_responsables, "Responsables")
        self.panel_condiciones_normas = catalogos.pantalla_condiciones_normas(conn, anidado=True)
        self.pestanas.addTab(self.panel_condiciones_normas, "Condiciones y normas")
        self.panel_detalles_complementarios = catalogos.pantalla_detalles_complementarios_propuesta(conn, anidado=True)
        self.pestanas.addTab(self.panel_detalles_complementarios, "Detalles complementarios de la propuesta")
        self.panel_textos_sistema = _PanelTextosDelSistema(conn, secciones)
        self.pestanas.addTab(self.panel_textos_sistema, "Textos del sistema")
        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)
