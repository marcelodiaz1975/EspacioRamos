import pytest
from PySide6.QtWidgets import QLabel, QMessageBox, QTabWidget

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.base_datos_personal import PantallaBaseDatosPersonal


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


@pytest.fixture(autouse=True)
def _sin_dialogos_modales(monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))


def test_titulo_de_pantalla_es_jerarquia_1(qtbot, conn):
    pantalla = PantallaBaseDatosPersonal(conn)
    qtbot.addWidget(pantalla)
    titulo = pantalla.findChild(QLabel, "tituloPantalla")
    assert titulo is not None
    assert titulo.text() == "BASE DE DATOS"


def test_tiene_formato_solapa_con_las_tres_pestanas_en_orden(qtbot, conn):
    """Reestructuración de formularios (ver CLAUDE.md): los tres
    catálogos livianos de Afectación que antes vivían como solapas de
    "Control de pagos" se mudan acá, debajo de "Vista rápida y
    configuración" dentro de "Módulo personal y familiar"."""
    pantalla = PantallaBaseDatosPersonal(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas is not None
    assert [solapas.tabText(i) for i in range(solapas.count())] == [
        "Inmuebles personales", "Rodados", "Personas",
    ]


def test_catalogos_anidados_de_afectacion_funcionan(qtbot, conn):
    pantalla = PantallaBaseDatosPersonal(conn)
    qtbot.addWidget(pantalla)
    for panel in (pantalla.panel_inmuebles_personales, pantalla.panel_rodados, pantalla.panel_personas):
        assert panel.objectName() == "panelSolapa"
        assert panel.anidado is True
        assert panel.findChild(QLabel, "tituloPantalla") is None
        assert panel.campo_buscar is not None
