import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.main_window import Seccion
from app.gui.pantallas.textos_sistema import TEXTOS_FACTURACION_MENSUAL, _PanelTextosDelSistema
from app.negocio.plantillas_texto import MENSAJES_EDITABLES, guardar_texto_personalizado
from app.repositorio.registro import obtener_repositorio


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


_SECCIONES = [
    Seccion("Panel de control", lambda c: None, categoria="Sistema", ayuda="Ayuda del panel de control."),
    Seccion("Reservas", lambda c: None, categoria="Operativa diaria", ayuda=""),
]


def test_es_un_panel_solapa(qtbot, conn):
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    assert pantalla.objectName() == "panelSolapa"


def test_lista_ocupa_dos_tercios_y_editor_un_tercio(qtbot, conn):
    """Pedido explícito de la clienta: "dos tercios del ancho la
    primera columna [la lista] y un tercio del ancho de la pantalla el
    cuadro de la vista del contenido" — proporción (no un ancho fijo en
    píxeles, que antes dejaba la lista angosta en una ventana ancha)."""
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1500, 800)
    qtbot.waitExposed(pantalla)

    ancho_lista = pantalla.lista.parentWidget().width()
    ancho_editor = pantalla.editor.parentWidget().width()
    proporcion = ancho_lista / (ancho_lista + ancho_editor)
    assert 0.60 <= proporcion <= 0.70


def test_lista_incluye_los_7_mensajes_y_las_secciones(qtbot, conn):
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    textos = [pantalla.lista.item(i).text() for i in range(pantalla.lista.count())]
    for mensaje in MENSAJES_EDITABLES:
        assert mensaje.nombre in textos
    assert "Panel de control" in textos
    assert "Reservas" in textos


def test_lista_incluye_los_7_textos_de_facturacion_mensual(qtbot, conn):
    """Pedido explícito de la clienta: "Todos los textos prefijados que
    estamos trabajando en estas solapas si se puede incluílos dentro de
    los textos de sistema" — los tres de Myrian Castro, el de
    Inquilinos, y los tres modelos de IT Expert."""
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    textos = [pantalla.lista.item(i).text() for i in range(pantalla.lista.count())]
    assert len(TEXTOS_FACTURACION_MENSUAL) == 7
    for plantilla in TEXTOS_FACTURACION_MENSUAL:
        assert plantilla.nombre in textos
    assert any("FACTURACIÓN MENSUAL" in t for t in textos)


def test_guardar_y_restablecer_un_texto_de_facturacion_mensual(qtbot, conn, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    item = _seleccionar_por_nombre(pantalla, "Myrian Castro — Concepto 2 (saldo restante)")
    assert pantalla.editor.toPlainText() == TEXTOS_FACTURACION_MENSUAL[1].default

    pantalla.editor.setPlainText("Texto personalizado con {mes_anio}.")
    pantalla.boton_guardar.click()
    assert "(personalizado)" in item.text()
    filas = obtener_repositorio(conn, "PlantillaTexto").listar(Clave="myrian_castro_concepto2")
    assert filas[0]["TextoPersonalizado"] == "Texto personalizado con {mes_anio}."

    pantalla.boton_restablecer.click()
    assert pantalla.editor.toPlainText() == TEXTOS_FACTURACION_MENSUAL[1].default
    assert "(personalizado)" not in item.text()


def test_separadores_no_son_seleccionables(qtbot, conn):
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    separador = pantalla.lista.item(0)
    assert "MENSAJES AUTOMÁTICOS" in separador.text()
    assert not (separador.flags() & Qt.ItemFlag.ItemIsSelectable)


def test_sin_seleccion_el_editor_queda_deshabilitado(qtbot, conn):
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    assert not pantalla.editor.isEnabled()
    assert not pantalla.boton_guardar.isEnabled()
    assert not pantalla.boton_restablecer.isEnabled()


def test_separadores_en_negrita_y_color_negro(qtbot, conn):
    """Punto 41: mismo tamaño que el resto de la lista, pero negra y en
    negrita, para distinguirse de los textos editables."""
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    separador = pantalla.lista.item(0)
    assert separador.font().bold() is True
    assert separador.foreground().color().name() == "#000000"


def test_titulo_textos_editables_mismo_estilo_que_etiqueta_nombre(qtbot, conn):
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    assert pantalla.titulo_lista.objectName() == pantalla.etiqueta_nombre.objectName() == "subtituloSeccion"


def test_reiniciar_descarta_seleccion_y_edicion_sin_guardar(qtbot, conn):
    """Punto 1.4: al volver a entrar (o F3) se pierde cualquier edición
    sin guardar y vuelve al estado inicial, sin selección."""
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    _seleccionar_por_nombre(pantalla, "Mensaje que acompaña el PDF de liquidación")
    pantalla.editor.setPlainText("Un cambio que no se guardó.")

    pantalla.reiniciar()

    assert pantalla.lista.currentItem() is None
    assert pantalla.editor.toPlainText() == ""
    assert not pantalla.editor.isEnabled()


def test_guardar_exitoso_muestra_alerta_de_exito(qtbot, conn, monkeypatch):
    mensajes = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda self, titulo, texto: mensajes.append(texto)))
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    _seleccionar_por_nombre(pantalla, "Mensaje que acompaña el PDF de liquidación")
    pantalla.editor.setPlainText("Texto nuevo con {mes}.")

    pantalla.boton_guardar.click()

    assert any("éxito" in m for m in mensajes)


def test_restablecer_cancelado_muestra_alerta_de_cancelado(qtbot, conn, monkeypatch):
    mensajes = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda self, titulo, texto: mensajes.append(texto)))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    guardar_texto_personalizado(conn, "mensaje_envio_liquidacion", "Personalizado")
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    _seleccionar_por_nombre(pantalla, "Mensaje que acompaña el PDF de liquidación")

    pantalla.boton_restablecer.click()

    assert any("cancelado" in m for m in mensajes)
    assert pantalla.editor.toPlainText() == "Personalizado"  # no se tocó


def _seleccionar_por_nombre(pantalla, nombre):
    for i in range(pantalla.lista.count()):
        item = pantalla.lista.item(i)
        if item.text() == nombre or item.text().startswith(f"{nombre} ("):
            pantalla.lista.setCurrentItem(item)
            return item
    raise AssertionError(f"no se encontró el ítem {nombre!r}")


def test_seleccionar_un_mensaje_carga_el_default_y_las_variables(qtbot, conn):
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    _seleccionar_por_nombre(pantalla, "Mensaje que acompaña el PDF de liquidación")
    assert pantalla.editor.toPlainText() == MENSAJES_EDITABLES[4].default
    assert "{mes}" in pantalla.etiqueta_variables.text()
    assert pantalla.editor.isEnabled()
    assert pantalla.boton_guardar.isEnabled()
    assert not pantalla.boton_restablecer.isEnabled()


def test_seleccionar_ayuda_sin_variables(qtbot, conn):
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    _seleccionar_por_nombre(pantalla, "Panel de control")
    assert pantalla.editor.toPlainText() == "Ayuda del panel de control."
    assert "no tiene variables" in pantalla.etiqueta_variables.text()


def test_guardar_persiste_el_override_y_marca_el_item(qtbot, conn):
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    item = _seleccionar_por_nombre(pantalla, "Mensaje que acompaña el PDF de liquidación")
    pantalla.editor.setPlainText("Texto nuevo con {mes}.")
    pantalla.boton_guardar.click()

    filas = obtener_repositorio(conn, "PlantillaTexto").listar(Clave="mensaje_envio_liquidacion")
    assert filas[0]["TextoPersonalizado"] == "Texto nuevo con {mes}."
    assert "(personalizado)" in item.text()
    assert pantalla.boton_restablecer.isEnabled()


def test_guardar_con_variable_desconocida_pide_confirmacion(qtbot, conn, monkeypatch):
    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: preguntas.append(a) or QMessageBox.StandardButton.No),
    )
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    _seleccionar_por_nombre(pantalla, "Mensaje que acompaña el PDF de liquidación")
    pantalla.editor.setPlainText("Texto con {variable_inventada}.")
    pantalla.boton_guardar.click()

    assert len(preguntas) == 1
    assert obtener_repositorio(conn, "PlantillaTexto").listar(Clave="mensaje_envio_liquidacion") == []


def test_restablecer_borra_el_override_y_vuelve_al_default(qtbot, conn, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    guardar_texto_personalizado(conn, "mensaje_envio_liquidacion", "Personalizado")
    pantalla = _PanelTextosDelSistema(conn, _SECCIONES)
    qtbot.addWidget(pantalla)
    item = _seleccionar_por_nombre(pantalla, "Mensaje que acompaña el PDF de liquidación")
    assert pantalla.editor.toPlainText() == "Personalizado"

    pantalla.boton_restablecer.click()

    assert pantalla.editor.toPlainText() == MENSAJES_EDITABLES[4].default
    assert "(personalizado)" not in item.text()
    assert not pantalla.boton_restablecer.isEnabled()
    assert obtener_repositorio(conn, "PlantillaTexto").listar(Clave="mensaje_envio_liquidacion") == []
