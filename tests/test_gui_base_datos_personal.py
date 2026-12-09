import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QMessageBox, QTabWidget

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


def test_tiene_formato_solapa_con_las_siete_pestanas_en_orden(qtbot, conn):
    """Reestructuración de formularios (ver CLAUDE.md): los catálogos
    livianos de Afectación que antes vivían como solapas de "Control de
    pagos" se mudan acá, debajo de "Vista rápida y configuración"
    dentro de "Módulo personal y familiar". "Personas" se dividió
    después en varias solapas (pedido explícito de la clienta, ver
    CLAUDE.md "Nuevos catálogos de Facturación mensual") — "Inquilinos"
    sumada en una ronda posterior, al final."""
    pantalla = PantallaBaseDatosPersonal(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas is not None
    assert [solapas.tabText(i) for i in range(solapas.count())] == [
        "Inmuebles personales", "Rodados", "Familia y personas relacionadas", "Pacientes de Celeste",
        "Empresas y comercios", "Obras sociales, prepagas y equipos terapéuticos", "Inquilinos",
    ]


def test_catalogos_anidados_de_afectacion_funcionan(qtbot, conn):
    pantalla = PantallaBaseDatosPersonal(conn)
    qtbot.addWidget(pantalla)
    paneles = (
        pantalla.panel_inmuebles_personales, pantalla.panel_rodados, pantalla.panel_personas_de_la_familia,
        pantalla.panel_pacientes_de_celeste, pantalla.panel_empresas_y_comercios,
        pantalla.panel_obras_sociales_y_prepagas, pantalla.panel_inquilinos,
    )
    for panel in paneles:
        assert panel.objectName() == "panelSolapa"
        assert panel.anidado is True
        assert panel.findChild(QLabel, "tituloPantalla") is None
        assert panel.campo_buscar is not None


def test_cada_catalogo_de_persona_familia_solo_ve_y_crea_su_propia_categoria(qtbot, conn, monkeypatch):
    """Las solapas comparten la MISMA tabla (`PersonaFamilia`,
    discriminada por `Categoria`, ver `PantallaCRUD.filtro_fijo`) —
    cada una tiene que ver y crear solo lo suyo, sin que la clienta
    tenga que elegir la categoría a mano."""
    from app.repositorio.registro import obtener_repositorio

    pantalla = PantallaBaseDatosPersonal(conn)
    qtbot.addWidget(pantalla)
    paneles_y_categorias = (
        (pantalla.panel_personas_de_la_familia, "Personas de la familia"),
        (pantalla.panel_pacientes_de_celeste, "Pacientes de Celeste"),
        (pantalla.panel_empresas_y_comercios, "Empresas y comercios"),
        (pantalla.panel_obras_sociales_y_prepagas, "Obras sociales y prepagas"),
        (pantalla.panel_inquilinos, "Inquilinos"),
    )

    for panel, categoria in paneles_y_categorias:
        def _cargar_nombre(self, *a, **k):
            self._entradas["Nombre"].setText(f"Alguien de {categoria}")
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _cargar_nombre)
        panel._nuevo()

    repo = obtener_repositorio(conn, "PersonaFamilia")
    assert len(repo.listar()) == 5  # las cinco, sin mezclarse entre pantallas
    for panel, categoria in paneles_y_categorias:
        panel.actualizar()
        assert panel.tabla_widget.rowCount() == 1
        id_fila = panel.tabla_widget.item(0, 0).data(Qt.ItemDataRole.UserRole)
        assert repo.obtener(id_fila)["Categoria"] == categoria
