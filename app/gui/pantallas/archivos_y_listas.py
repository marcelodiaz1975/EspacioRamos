"""Archivos y listas (reordenamiento de formularios, Excel de la clienta):
formulario que agrupa dos pantallas antes independientes del menú:

- "Gestor de archivos {Nombre espacio}" (`_PanelGestorArchivos`, antes la
  pantalla propia "Gestor de archivos" — ver `imagenes.py`; el nombre de
  la solapa sigue al de `Configuracion.NombreEspacio`, ver `_titulo_
  gestor_archivos`).
- "Listas editables del sistema" (catálogo genérico de `catalogos.py`,
  construido acá con `anidado=True` — ver `crud_generico.py` — en vez de
  como pantalla de catálogo independiente).

Reestructuración de formularios (pedido explícito de la clienta, ver
CLAUDE.md "Rediseño/reubicación de algunos formularios y solapas"): las
otras tres solapas que tenía este formulario ("Condiciones y normas",
"Detalles complementarios de la propuesta", "Textos del sistema") se
mudaron al final de "Base de datos" (Espacio Ramos Consultorios) — y las
dos que quedan se renombran, "Gestor de archivos del espacio" ->
"Gestor de archivos {Nombre espacio}", "Listas editables" -> "Listas
editables del sistema".

Mismo patrón que Usuarios y permisos/Estadísticas: título Nivel 1 fijo +
`QTabWidget` con las dos solapas, cada una responsable de su propio
`showEvent`/foco (el catálogo genérico ya lo trae incorporado por
`PantallaCRUD`; Gestor de archivos nunca tuvo cadena de foco propia — no
formó parte de la revisión "uno por uno" — y no se le agregó acá, fuera del
alcance de esta reorganización).

Recibe `secciones` (la lista de `Seccion` del menú, mismo dato que ya
recibía la vieja pantalla "Archivos varios") y se la reenvía a
`_PanelGestorArchivos`, que la necesita para el botón "Manual del
usuario" reubicado ahí (ver `imagenes.py`)."""
from __future__ import annotations

import sqlite3

from PySide6.QtWidgets import QLabel, QTabWidget, QVBoxLayout, QWidget

from app.gui.main_window import Seccion
from app.gui.pantallas.catalogos import pantalla_listas_editables
from app.gui.pantallas.imagenes import _PanelGestorArchivos
from app.negocio.archivos_generados import nombre_carpeta_espacio


def _titulo_gestor_archivos(conn: sqlite3.Connection) -> str:
    """"Gestor de archivos {Nombre espacio}" — pedido explícito de la
    clienta. Usa el mismo nombre (ya saneado/con el mismo fallback,
    "Sistema DF") que ya resuelve el resto del sistema para esta
    carpeta (`nombre_carpeta_espacio`), no `Configuracion.NombreEspacio`
    tal cual: así el texto de la solapa coincide siempre con la carpeta
    real a la que apunta "Gestor de archivos"."""
    return f"Gestor de archivos {nombre_carpeta_espacio(conn)}"


class PantallaArchivosYListas(QWidget):
    def __init__(self, conn: sqlite3.Connection, secciones: list[Seccion] | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Archivos y listas".upper())
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self.panel_gestor_archivos = _PanelGestorArchivos(conn, secciones)
        self.pestanas.addTab(self.panel_gestor_archivos, _titulo_gestor_archivos(conn))
        self.panel_listas_editables = pantalla_listas_editables(conn, anidado=True)
        self.pestanas.addTab(self.panel_listas_editables, "Listas editables del sistema")
        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)
