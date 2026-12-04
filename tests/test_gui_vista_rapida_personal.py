import pytest
from PySide6.QtWidgets import QFrame, QLabel, QTabWidget

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.vista_rapida_personal import PantallaVistaRapidaYConfiguracionPersonal


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def test_titulo_de_pantalla_es_jerarquia_1(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionPersonal(conn)
    qtbot.addWidget(pantalla)
    titulo = pantalla.findChild(QLabel, "tituloPantalla")
    assert titulo is not None
    assert titulo.text() == "VISTA RÁPIDA Y CONFIGURACIÓN"


def test_tiene_las_dos_solapas_en_orden(qtbot, conn):
    """Pedido explícito de la clienta: "por ahora dejá diseñados los 9
    cuadraditos en blanco... crea una segunda solapa que diga
    'Configuración', por el momento vacío también"."""
    pantalla = PantallaVistaRapidaYConfiguracionPersonal(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas is not None
    assert [solapas.tabText(i) for i in range(solapas.count())] == ["Vista rápida", "Configuración"]
    assert pantalla.panel_vista_rapida.objectName() == "panelSolapa"
    assert pantalla.panel_configuracion.objectName() == "panelSolapa"


def test_solapa_vista_rapida_tiene_nueve_cuadraditos_vacios(qtbot, conn):
    """Mismo tamaño/grilla 3x3 que el formulario gemelo de "Espacio
    Ramos Consultorios" — todos vacíos, sin contenido asignado todavía."""
    pantalla = PantallaVistaRapidaYConfiguracionPersonal(conn)
    qtbot.addWidget(pantalla)
    cuadritos = pantalla.panel_vista_rapida.findChildren(QFrame, "cuadritoInfo")
    assert len(cuadritos) == 9
    for cuadrito in cuadritos:
        assert cuadrito.layout().count() == 0


def test_solapa_configuracion_esta_vacia(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionPersonal(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_configuracion.layout().count() == 0


def test_reiniciar_no_rompe_en_ninguna_de_las_dos_solapas(qtbot, conn):
    """F5: todavía no hay ningún dato propio que refrescar en ninguna de
    las dos — alcanza con que no rompan."""
    pantalla = PantallaVistaRapidaYConfiguracionPersonal(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_vista_rapida.reiniciar()
    pantalla.panel_configuracion.reiniciar()
