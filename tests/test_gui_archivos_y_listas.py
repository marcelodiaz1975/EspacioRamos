import pytest
from PySide6.QtWidgets import QLabel, QMessageBox, QTabWidget

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.main_window import Seccion
from app.gui.pantallas.archivos_y_listas import PantallaArchivosYListas
from app.gui.pantallas.imagenes import _PanelGestorArchivos
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    connection.execute(
        "UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),)
    )
    connection.commit()
    yield connection
    connection.close()


@pytest.fixture(autouse=True)
def _sin_dialogos_modales(monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))


def test_titulo_de_pantalla_es_jerarquia_1(qtbot, conn):
    pantalla = PantallaArchivosYListas(conn)
    qtbot.addWidget(pantalla)
    titulo = pantalla.findChild(QLabel, "tituloPantalla")
    assert titulo is not None
    assert titulo.text() == "ARCHIVOS Y LISTAS"


def test_tiene_formato_solapa_con_las_dos_pestanas(qtbot, conn):
    """Reestructuración de formularios (ver CLAUDE.md): las otras tres
    solapas ("Condiciones y normas"/"Detalles complementarios de la
    propuesta"/"Textos del sistema") se mudaron al final de "Base de
    datos" (Espacio Ramos Consultorios, ver `test_gui_base_datos_
    espacio.py`) — acá quedan solo "Gestor de archivos {Nombre
    espacio}" y "Listas editables del sistema", renombradas."""
    pantalla = PantallaArchivosYListas(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas is not None
    assert [solapas.tabText(i) for i in range(solapas.count())] == [
        "Gestor de archivos Sistema DF",
        "Listas editables del sistema",
    ]


def test_nombre_de_la_solapa_gestor_de_archivos_sigue_al_nombre_del_espacio(qtbot, conn):
    obtener_repositorio(conn, "Configuracion").actualizar(1, NombreEspacio="Mi Espacio")
    pantalla = PantallaArchivosYListas(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas.tabText(0) == "Gestor de archivos Mi Espacio"


def test_solapa_gestor_de_archivos_es_un_panel_funcional(qtbot, conn):
    pantalla = PantallaArchivosYListas(conn)
    qtbot.addWidget(pantalla)
    assert isinstance(pantalla.panel_gestor_archivos, _PanelGestorArchivos)
    assert pantalla.panel_gestor_archivos.objectName() == "panelSolapa"
    assert pantalla.panel_gestor_archivos.combo_alcance.currentText() == "Todos los archivos"


def test_solapa_listas_editables_es_una_pantallacrud_anidada(qtbot, conn):
    pantalla = PantallaArchivosYListas(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listas_editables
    assert panel.objectName() == "panelSolapa"
    assert panel.anidado is True
    assert panel.findChild(QLabel, "tituloPantalla") is None
    assert panel.campo_buscar is not None


def test_listas_editables_carga_los_valores_sembrados(qtbot, conn):
    pantalla = PantallaArchivosYListas(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_listas_editables.tabla_widget.rowCount() > 0


def test_secciones_se_reenvian_al_panel_de_gestor_de_archivos(qtbot, conn):
    """`secciones` (lista de `Seccion` del menú) llega hasta el botón
    "Manual del usuario" reubicado en Gestor de archivos del espacio —
    ver imagenes.py."""
    secciones = [Seccion("Alguna pantalla", lambda c: None, categoria="Principal", ayuda="Texto de ayuda.")]
    pantalla = PantallaArchivosYListas(conn, secciones)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_gestor_archivos._secciones == secciones
