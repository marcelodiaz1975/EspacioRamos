"""Vista rápida y configuración (Módulo personal y familiar) — pedido
explícito de la clienta, mismo nombre y mismo criterio que el formulario
gemelo de "Espacio Ramos Consultorios" (`app.gui.pantallas.
vista_rapida_espacio`), primer formulario de esta categoría:

- Solapa "Vista rápida": por ahora, los 9 cuadraditos en blanco (mismo
  tamaño/grilla 3x3 que el gemelo) — "por ahora dejá diseñados los 9
  cuadraditos en blanco y luego vemos que vamos poniendo ahí".
- Solapa "Configuración": vacía por ahora — "por el momento vacío
  también, luego vemos que parámetros en particular se necesitan para
  esa sección"."""
from __future__ import annotations

import sqlite3

from PySide6.QtWidgets import QHBoxLayout, QLabel, QTabWidget, QVBoxLayout, QWidget

from app.gui.pantallas.vista_rapida_espacio import _tarjeta_vacia

_FILAS, _COLUMNAS = 3, 3


class _PanelVistaRapidaPersonal(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._armar_ui()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)

    def reiniciar(self) -> None:
        """F5: todavía no hay ningún dato propio que refrescar."""

    def _armar_ui(self) -> None:
        layout = QVBoxLayout(self)
        for _fila in range(_FILAS):
            fila_columnas = QHBoxLayout()
            for _columna in range(_COLUMNAS):
                fila_columnas.addWidget(_tarjeta_vacia(), stretch=1)
            layout.addLayout(fila_columnas, stretch=1)


class _PanelConfiguracionPersonal(QWidget):
    """Vacío por ahora — ver docstring del módulo."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        QVBoxLayout(self)

    def reiniciar(self) -> None:
        """F5: todavía no hay ningún dato propio que refrescar."""


class PantallaVistaRapidaYConfiguracionPersonal(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Vista rápida y configuración".upper())
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self.panel_vista_rapida = _PanelVistaRapidaPersonal(conn)
        self.pestanas.addTab(self.panel_vista_rapida, "Vista rápida")
        self.panel_configuracion = _PanelConfiguracionPersonal(conn)
        self.pestanas.addTab(self.panel_configuracion, "Configuración")
        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)
