import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.estilos import COLOR_AMARILLO
from app.gui.pantallas import aumentos as aumentos_modulo
from app.gui.pantallas.aumentos import (
    _COL_AISLADA_NUEVO,
    _COL_CONSULTORIO,
    _COL_DIF_REGULAR,
    _COL_EDIFICIO,
    _COL_LOCALIDAD,
    _COL_PORCENTAJE_DIFERENCIAL,
    _COL_PORCENTAJE_GENERAL,
    _COL_REGULAR_ACTUAL,
    _COL_REGULAR_NUEVO,
    _COL_RESTABLECER,
    _COL_UNIDAD,
    _COLUMNAS_FIJAS_AUMENTOS,
    _GUION,
    _PanelAumentos,
    _PanelEsquemaDescuentos,
)
from app.negocio.aumentos import actualizar_esquema_descuentos, generar_tramos_esquema
from app.negocio.dias import periodo_actual
from app.repositorio.registro import obtener_repositorio


class _DialogoValorFalso:
    """Reemplaza a `_DialogoValorFila` en los tests: `exec()` devuelve el
    resultado ya decidido sin abrir ningún diálogo real — mismo criterio
    que `_DialogoFalso` de `test_gui_pagos.py`."""

    def __init__(self, texto: str, *, aceptar: bool = True) -> None:
        self._texto = texto
        self._aceptar = aceptar

    def exec(self) -> QDialog.DialogCode:
        return QDialog.DialogCode.Accepted if self._aceptar else QDialog.DialogCode.Rejected

    def texto(self) -> str:
        return self._texto


def _mockear_dialogo_valor(monkeypatch, texto: str, *, aceptar: bool = True) -> None:
    monkeypatch.setattr(
        aumentos_modulo, "_DialogoValorFila",
        lambda *args, **kwargs: _DialogoValorFalso(texto, aceptar=aceptar),
    )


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
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))


def _id_localidad(conn, nombre: str) -> int:
    fila = conn.execute("SELECT IdLocalidad FROM Localidad WHERE Localidad = ?", (nombre,)).fetchone()
    return fila["IdLocalidad"] if fila else obtener_repositorio(conn, "Localidad").crear(Localidad=nombre)


def _crear_edificio_con_consultorio(
    conn, valor_regular=1000, valor_aislada=1500, localidad="Ramos Mejía", nombre_edificio="Torre Norte",
):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre=nombre_edificio, IdLocalidad=_id_localidad(conn, localidad)
    )
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1,
        ValorHoraRegularActual=valor_regular, ValorHoraAisladaActual=valor_aislada,
    )


def test_filtros_y_acciones_vuelven_a_una_sola_columna(qtbot, conn):
    """Pedido explícito de la clienta, ronda posterior a la que había
    armado dos columnas lado a lado: "Volveme a poner en la primer
    columna los filtros y todos los elementos, hasta la leyenda que
    está abajo de los botones... Desarmamos esas dos columnas, no
    corren más." Todo (filtros + acciones + leyenda) vuelve a compartir
    el mismo contenedor, a la izquierda de la tabla."""
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1600, 800)
    qtbot.waitExposed(pantalla)

    columna_filtros = pantalla.campo_periodo.parentWidget()
    columna_acciones = pantalla.spin_porcentaje.parentWidget()
    columna_leyenda = pantalla.etiqueta_ayuda_edicion.parentWidget()
    assert columna_filtros is columna_acciones is columna_leyenda
    assert columna_filtros.x() < pantalla.tabla.x()  # columna a la izquierda de la tabla


def test_foco_se_mantiene_igual_tras_volver_a_una_columna(qtbot, conn):
    """Pedido explícito de la clienta, misma ronda: el reacomodo visual
    de vuelta a una sola columna no cambia el orden de la cadena de
    Enter/Tab."""
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)
    assert pantalla._foco._orden == [
        pantalla.combo_localidad, pantalla.combo_edificio, pantalla.combo_unidad,
        pantalla.spin_porcentaje, pantalla.check_redondear, *pantalla._radios_multiplo.values(),
        pantalla.boton_simular, pantalla.boton_confirmar,
    ]


def test_tabla_queda_a_la_derecha_de_la_columna_y_escrolea_en_horizontal(qtbot, conn):
    """Pedido explícito de la clienta: "la tabla la ponemos a la derecha
    de la columna, arranca arriba como antes. Que sea escroleble en
    horizontal, no hay manera que entre todo en la misma pantalla" — al
    revés del pedido de la ronda anterior (sin scroll, todo a la
    vista): ahora la suma de columnas puede superar el ancho
    disponible sin problema, la tabla escrolea en vez de forzar que
    todo entre."""
    _crear_edificio_con_consultorio(conn)
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1600, 800)
    qtbot.waitExposed(pantalla)

    columna = pantalla.campo_periodo.parentWidget()
    assert pantalla.tabla.x() > columna.x()  # tabla a la derecha de la columna
    assert abs(pantalla.tabla.y() - columna.y()) <= 2  # "arranca arriba", misma altura que la columna


def test_columnas_fijas_muestran_las_mismas_cuatro_columnas_que_la_tabla_real(qtbot, conn):
    """Pedido explícito de la clienta, corrigiendo la ronda anterior
    (que llegaba hasta "% diferencial"): "que quede inmovilizada luego
    de la columna de 'Consul', hasta ahi quieto, lo demás se mueve con
    el escroleo" — `_tabla_fija` (el overlay que queda fijo al
    escrolear) muestra solo Localidad/Edificio/Unidad/Consul, en ese
    orden, con el mismo contenido que `self.tabla` para cada fila; "%
    general"/"% diferencial" ya NO quedan fijas, escrolean con el
    resto."""
    _crear_edificio_con_consultorio(conn)
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)

    assert _COLUMNAS_FIJAS_AUMENTOS == (0, 1, 2, 3)
    assert pantalla._tabla_fija.columnCount() == 4
    assert [
        pantalla._tabla_fija.horizontalHeaderItem(i).text() for i in range(4)
    ] == ["Localidad", "Edificio", "Unidad", "Consul"]
    assert pantalla._tabla_fija.rowCount() == pantalla.tabla.rowCount() == 1
    for columna_real in _COLUMNAS_FIJAS_AUMENTOS:
        assert pantalla._tabla_fija.item(0, columna_real).text() == pantalla.tabla.item(0, columna_real).text()


def test_columnas_fijas_siguen_el_filtro_visual_y_el_scroll_vertical(qtbot, conn):
    """La fila oculta por el filtro de Localidad/Edificio/Unidad (ver
    `_aplicar_filtro_visual`) tiene que quedar oculta también en la
    tabla fija de encima, o quedaría una fila "fantasma" ahí mientras
    la tabla real ya la sacó — y el scroll vertical de las dos tiene
    que quedar sincronizado, para que las filas no se desalineen."""
    _crear_edificio_con_consultorio(conn, nombre_edificio="Torre Norte")
    _crear_edificio_con_consultorio(conn, nombre_edificio="Torre Sur")
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)

    indice_norte = pantalla.combo_edificio.findText("Torre Norte")
    pantalla.combo_edificio.setCurrentIndex(indice_norte)

    for fila in range(pantalla.tabla.rowCount()):
        assert pantalla._tabla_fija.isRowHidden(fila) == pantalla.tabla.isRowHidden(fila)
    assert any(not pantalla.tabla.isRowHidden(f) for f in range(pantalla.tabla.rowCount()))
    assert any(pantalla.tabla.isRowHidden(f) for f in range(pantalla.tabla.rowCount()))

    pantalla.tabla.verticalScrollBar().setValue(pantalla.tabla.verticalScrollBar().maximum())
    assert pantalla._tabla_fija.verticalScrollBar().value() == pantalla.tabla.verticalScrollBar().value()


def test_unidad_y_consul_quedan_centralizados(qtbot, conn):
    """Pedido explícito de la clienta: "Contenido de la tabla: Consul
    en lugar de Consultorio, centralizado; Unidad, centralizado"."""
    _crear_edificio_con_consultorio(conn)
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)

    assert pantalla.tabla.horizontalHeaderItem(_COL_CONSULTORIO).text() == "Consul"
    assert pantalla.tabla.item(0, _COL_UNIDAD).textAlignment() == Qt.AlignmentFlag.AlignCenter
    assert pantalla.tabla.item(0, _COL_CONSULTORIO).textAlignment() == Qt.AlignmentFlag.AlignCenter


def test_columnas_desde_general_en_adelante_al_piso_de_general_salvo_que_necesiten_mas(qtbot, conn):
    """Pedido explícito de la clienta, aclarado al preguntarle sobre el
    riesgo de recortar importes: "Ancho de las columnas desde %general
    incluído en adelante iguales a %general a como está ahora" — el
    ancho de %general es un PISO común, no un tope: una columna cuyo
    contenido real necesite más (un importe largo) crece por encima de
    ese piso en vez de truncarse."""
    _crear_edificio_con_consultorio(conn, valor_regular=123456.78, valor_aislada=700)
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1600, 800)
    qtbot.waitExposed(pantalla)

    tabla = pantalla.tabla
    piso = tabla.columnWidth(_COL_PORCENTAJE_GENERAL)
    for columna in range(_COL_PORCENTAJE_GENERAL, tabla.columnCount()):
        assert tabla.columnWidth(columna) >= piso
    # "Regular actual" (importe largo, "$ 123.456,78") necesita más que
    # el piso de %general (un texto corto, "0,00%") y no se trunca.
    assert tabla.columnWidth(_COL_REGULAR_ACTUAL) > piso


def test_aumentos_reiniciar_vuelve_filtros_y_porcentaje_al_estado_inicial(qtbot, conn):
    """F5: `_PanelAumentos` no tenía ningún `reiniciar()` propio."""
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)
    pantalla.campo_periodo.setText("2020-01")
    pantalla.spin_porcentaje.setValue(15)
    pantalla.check_redondear.setChecked(False)
    pantalla.combo_localidad.setCurrentIndex(0)

    pantalla.reiniciar()

    assert pantalla.campo_periodo.text() == periodo_actual(conn)
    assert pantalla.spin_porcentaje.value() == 0
    assert pantalla.check_redondear.isChecked() is True


def test_campo_periodo_no_es_editable(qtbot, conn):
    """Pedido explícito de la clienta: "no se pueden modificar valores de
    períodos anteriores o posteriores, solo del mes en el cual estoy
    parado" — antes era texto libre, se podía tipear cualquier período."""
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.campo_periodo.isReadOnly()
    assert pantalla.campo_periodo.text() == periodo_actual(conn)


def test_mostrar_de_nuevo_la_solapa_refresca_el_periodo_sin_perder_lo_demas(qtbot, conn):
    """Bug real reportado por la clienta: aplicó un aumento apenas
    avanzó de mes y el período ofrecido seguía siendo el anterior hasta
    reiniciar la app — `campo_periodo` ya no es un filtro editable (test
    de arriba), así que `showEvent` lo puede refrescar sin pisarle al
    operador ninguna elección real (a diferencia de Localidad/Edificio/
    Unidad, que si tiene algo elegido lo conserva)."""
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)
    pantalla.combo_localidad.setCurrentIndex(0)
    seleccion_localidad = pantalla.combo_localidad.currentData()

    conn.execute("UPDATE Configuracion SET PeriodoOperativoActual = '2099-01' WHERE IdConfiguracion = 1")
    conn.commit()
    pantalla.showEvent(None)

    assert pantalla.campo_periodo.text() == periodo_actual(conn) == "2099-01"
    assert pantalla.combo_localidad.currentData() == seleccion_localidad


def test_confirmar_aumento_muestra_alerta_si_confirmar_aumento_falla(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "me aplicó los aumentos sin el
    cartel de alerta de proceso completado" — antes una excepción de
    `confirmar_aumento` (ej. un período que `emitir_liquidacion` rechaza
    por no ser el actual/siguiente) cortaba el método sin ningún aviso."""
    _crear_edificio_con_consultorio(conn)
    pantalla = _PanelAumentos(conn)
    qtbot.addWidget(pantalla)

    def _confirmar_aumento_que_falla(*a, **k):
        raise ValueError("no se puede reemitir ese período")

    monkeypatch.setattr(aumentos_modulo, "confirmar_aumento", _confirmar_aumento_que_falla)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda self, titulo, texto: avisos.append(texto)))

    pantalla._confirmar()

    assert len(avisos) == 1
    assert "no se puede reemitir ese período" in avisos[0]


def test_esquema_descuentos_reiniciar_vuelve_al_esquema_vigente(qtbot, conn):
    """F5: `_PanelEsquemaDescuentos` no tenía ningún `reiniciar()`
    propio — después de tocar los spines sin confirmar, F5 tiene que
    volver a lo que de verdad está vigente, no a un valor fijo."""
    pantalla = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(pantalla)
    valores_vigentes = (
        pantalla.spin_horas.value(), pantalla.spin_porcentaje_descuento.value(), pantalla.spin_porcentaje_tope.value(),
    )
    pantalla.spin_horas.setValue(pantalla.spin_horas.value() + 1)

    pantalla.reiniciar()

    assert (
        pantalla.spin_horas.value(), pantalla.spin_porcentaje_descuento.value(), pantalla.spin_porcentaje_tope.value(),
    ) == valores_vigentes
    assert pantalla.boton_confirmar.isEnabled() is False


def test_tabla_arranca_poblada_con_todos_los_consultorios(qtbot, conn):
    _crear_edificio_con_consultorio(conn)
    _crear_edificio_con_consultorio(conn, nombre_edificio="Torre Sur")
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    assert panel.tabla.rowCount() == 2


def test_columnas_localidad_edificio_unidad_consultorio_separadas(qtbot, conn):
    id_consultorio = _crear_edificio_con_consultorio(conn)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    tabla = panel.tabla
    assert tabla.item(0, _COL_LOCALIDAD).text() == "Ramos Mejía"
    assert tabla.item(0, _COL_EDIFICIO).text() == "Torre Norte"
    assert tabla.item(0, _COL_UNIDAD).text() == "1A"
    assert tabla.item(0, _COL_CONSULTORIO).text() == "1"
    assert id_consultorio is not None


def test_simular_calcula_regular_nuevo(qtbot, conn):
    _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()
    assert panel.tabla.item(0, _COL_REGULAR_ACTUAL).text() == "$ 1.000,00"
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).text() == "$ 1.100,00"
    assert panel.tabla.item(0, _COL_DIF_REGULAR).text() == "$ 100,00"


def test_porcentaje_general_se_muestra_en_la_columna(qtbot, conn):
    _crear_edificio_con_consultorio(conn)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(15)
    panel._simular()
    assert panel.tabla.item(0, _COL_PORCENTAJE_GENERAL).text() == "15,00%"
    assert panel.tabla.item(0, _COL_PORCENTAJE_DIFERENCIAL).text() == _GUION


def test_diferencial_pisa_al_general_y_muestra_rayita_cruzada(qtbot, conn):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._diferenciales[id_consultorio] = 50
    panel._simular()

    assert panel.tabla.item(0, _COL_PORCENTAJE_GENERAL).text() == _GUION
    assert panel.tabla.item(0, _COL_PORCENTAJE_DIFERENCIAL).text() == "50,00%"
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).text() == "$ 1.500,00"


def test_redondear_valores_activado_por_defecto_en_multiplos_de_1(qtbot, conn):
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    assert panel.check_redondear.isChecked() is True
    assert panel._radios_multiplo[1].isChecked() is True
    assert panel.panel_multiplo.isEnabled() is True


def test_destildar_redondear_deshabilita_selector_de_multiplo(qtbot, conn):
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.check_redondear.setChecked(False)
    assert panel.panel_multiplo.isEnabled() is False
    assert panel._redondear_a() is None


def test_redondear_a_multiplo_de_100_redondea_los_valores_nuevos(qtbot, conn):
    _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(13.37)
    panel._radios_multiplo[100].setChecked(True)
    panel._simular()
    valor = panel.tabla.item(0, _COL_REGULAR_NUEVO).text()
    # 1000 * 1.1337 = 1133.70 -> redondeado para arriba a múltiplo de 100 -> 1200
    assert valor == "$ 1.200,00"


def test_sin_redondear_conserva_los_centavos(qtbot, conn):
    _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.check_redondear.setChecked(False)
    panel.spin_porcentaje.setValue(13.37)
    panel._simular()
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).text() == "$ 1.133,70"


def test_columna_diferencial_nunca_editable_in_place(qtbot, conn):
    _crear_edificio_con_consultorio(conn)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    from PySide6.QtCore import Qt
    item = panel.tabla.item(0, _COL_PORCENTAJE_DIFERENCIAL)
    assert not bool(item.flags() & Qt.ItemFlag.ItemIsEditable)


def test_click_en_celda_diferencial_abre_el_dialogo_y_actualiza_simulacion(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()

    _mockear_dialogo_valor(monkeypatch, "30")
    panel._al_click_celda(0, _COL_PORCENTAJE_DIFERENCIAL)
    assert panel._diferenciales[id_consultorio] == 30
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).text() == "$ 1.300,00"

    _mockear_dialogo_valor(monkeypatch, "")
    panel._al_click_celda(0, _COL_PORCENTAJE_DIFERENCIAL)
    assert id_consultorio not in panel._diferenciales
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).text() == "$ 1.100,00"


def test_cancelar_el_dialogo_de_diferencial_no_cambia_nada(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel._simular()

    _mockear_dialogo_valor(monkeypatch, "30", aceptar=False)
    panel._al_click_celda(0, _COL_PORCENTAJE_DIFERENCIAL)
    assert id_consultorio not in panel._diferenciales


def test_click_en_otra_columna_no_abre_ningun_dialogo(qtbot, conn, monkeypatch):
    _crear_edificio_con_consultorio(conn)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    llamado = []
    monkeypatch.setattr(aumentos_modulo, "_DialogoValorFila", lambda *a, **k: llamado.append(1))
    panel._al_click_celda(0, _COL_CONSULTORIO)
    assert llamado == []


# ----------------------------------------- DC-10 §1.2: valores a mano, resaltado, Restablecer

def test_columnas_nuevo_nunca_editables_in_place(qtbot, conn):
    _crear_edificio_con_consultorio(conn)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    from PySide6.QtCore import Qt
    assert not bool(panel.tabla.item(0, _COL_REGULAR_NUEVO).flags() & Qt.ItemFlag.ItemIsEditable)
    assert not bool(panel.tabla.item(0, _COL_AISLADA_NUEVO).flags() & Qt.ItemFlag.ItemIsEditable)


def test_click_en_regular_nuevo_fija_el_valor_a_mano(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000, valor_aislada=1500)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()

    _mockear_dialogo_valor(monkeypatch, "$ 1.234,00")
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)
    assert panel._valores_manuales[id_consultorio]["regular"] == pytest.approx(1234.0)
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).text() == "$ 1.234,00"
    # El redondeo/% general no le vuelven a pegar a un valor fijado a mano
    # — Aislada sigue calculada con el % general (10% de 1500, con el
    # redondeo "siempre para arriba" ya existente de _redondear_a_multiplo).
    assert panel.tabla.item(0, _COL_AISLADA_NUEVO).text() == "$ 1.651,00"


def test_click_en_celda_vacia_quita_solo_ese_override(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000, valor_aislada=1500)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel._simular()

    _mockear_dialogo_valor(monkeypatch, "1234")
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)
    _mockear_dialogo_valor(monkeypatch, "1900")
    panel._al_click_celda(0, _COL_AISLADA_NUEVO)
    assert panel._valores_manuales[id_consultorio] == {"regular": 1234.0, "aislada": 1900.0}

    _mockear_dialogo_valor(monkeypatch, "")
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)
    assert panel._valores_manuales[id_consultorio] == {"aislada": 1900.0}


def test_valor_manual_invalido_avisa_y_no_rompe(qtbot, conn, monkeypatch):
    _crear_edificio_con_consultorio(conn)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel._simular()
    _mockear_dialogo_valor(monkeypatch, "no es un número")
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)  # no debe lanzar


def test_cancelar_el_dialogo_de_valor_manual_no_cambia_nada(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel._simular()
    _mockear_dialogo_valor(monkeypatch, "1234", aceptar=False)
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)
    assert id_consultorio not in panel._valores_manuales


def test_valor_manual_resalta_la_celda_calculo_con_porcentaje_no(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000, valor_aislada=1500)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).background().color().name() != QColor(COLOR_AMARILLO).name()

    _mockear_dialogo_valor(monkeypatch, "1234")
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).background().color().name() == QColor(COLOR_AMARILLO).name()
    # Aislada sigue calculada por %, sin resaltar
    assert panel.tabla.item(0, _COL_AISLADA_NUEVO).background().color().name() != QColor(COLOR_AMARILLO).name()
    assert id_consultorio in panel._valores_manuales


def test_valor_manual_y_porcentaje_diferencial_son_mutuamente_excluyentes(qtbot, conn, monkeypatch):
    """Mismo criterio que % general/diferencial: nunca los dos juntos
    para la misma fila — fijar un valor a mano limpia el diferencial y
    viceversa."""
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel._simular()

    _mockear_dialogo_valor(monkeypatch, "30")
    panel._al_click_celda(0, _COL_PORCENTAJE_DIFERENCIAL)
    assert id_consultorio in panel._diferenciales

    _mockear_dialogo_valor(monkeypatch, "1234")
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)
    assert id_consultorio not in panel._diferenciales
    assert panel._valores_manuales[id_consultorio]["regular"] == pytest.approx(1234.0)

    _mockear_dialogo_valor(monkeypatch, "30")
    panel._al_click_celda(0, _COL_PORCENTAJE_DIFERENCIAL)
    assert id_consultorio not in panel._valores_manuales


def test_boton_restablecer_deshabilitado_sin_override(qtbot, conn):
    _crear_edificio_con_consultorio(conn)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    boton = panel.tabla.cellWidget(0, _COL_RESTABLECER)
    assert boton.isEnabled() is False


def test_boton_restablecer_limpia_diferencial_y_valor_manual(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()
    _mockear_dialogo_valor(monkeypatch, "1234")
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)
    assert id_consultorio in panel._valores_manuales

    boton = panel.tabla.cellWidget(0, _COL_RESTABLECER)
    assert boton.isEnabled() is True
    boton.click()

    assert id_consultorio not in panel._valores_manuales
    assert id_consultorio not in panel._diferenciales
    assert panel.tabla.item(0, _COL_REGULAR_NUEVO).text() == "$ 1.100,00"  # vuelve al % general


def test_rerenderizar_la_tabla_no_deja_botones_restablecer_huerfanos(qtbot, conn, monkeypatch):
    """Bug real encontrado al armar "Restablecer" (no pedido, destapado
    midiendo geometría contra una captura): `setCellWidget` no borra solo
    el widget que reemplaza, a diferencia de `setItem` — cada re-render
    (un `_simular`/un click que confirma un override) creaba un botón
    "Restablecer" nuevo y dejaba el anterior huérfano, colgado del
    viewport sin posición asignada por la tabla — Qt lo terminaba
    pintando superpuesto contra las primeras columnas de la primera
    fila. Se resolvió reusando un solo botón por consultorio
    (`self._botones_restablecer`) en vez de crear uno nuevo en cada
    render."""
    from PySide6.QtWidgets import QPushButton
    _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()  # un render más
    _mockear_dialogo_valor(monkeypatch, "30")
    panel._al_click_celda(0, _COL_PORCENTAJE_DIFERENCIAL)  # otro render más

    botones = [b for b in panel.findChildren(QPushButton) if b.text() == "Restablecer"]
    assert len(botones) == 1  # uno solo, el que vive en la tabla — nada huérfano colgando


def test_confirmar_avisa_la_cantidad_de_liquidaciones_antes_de_confirmar(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000)
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Lo Veci")
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2020-01-01",
    )
    from app.negocio.dias import periodo_actual
    from app.negocio.liquidaciones import emitir_liquidacion
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=periodo_actual(conn), fecha_emision="2026-08-01")

    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()

    textos_pregunta = []

    def _question(*args, **kwargs):
        textos_pregunta.append(args[2])
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", staticmethod(_question))
    panel._confirmar()

    assert len(textos_pregunta) == 1
    assert "1 liquidación" in textos_pregunta[0]


def test_confirmar_sin_liquidaciones_emitidas_lo_dice_en_el_aviso(qtbot, conn, monkeypatch):
    _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()

    textos_pregunta = []

    def _question(*args, **kwargs):
        textos_pregunta.append(args[2])
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", staticmethod(_question))
    panel._confirmar()

    assert "Todavía no hay ninguna liquidación emitida" in textos_pregunta[0]


def test_confirmar_aplica_el_valor_manual(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel._simular()
    _mockear_dialogo_valor(monkeypatch, "1234")
    panel._al_click_celda(0, _COL_REGULAR_NUEVO)
    panel._confirmar()

    fila = conn.execute(
        "SELECT ValorHoraRegularActual FROM Consultorio WHERE IdConsultorio = ?", (id_consultorio,),
    ).fetchone()
    assert fila["ValorHoraRegularActual"] == pytest.approx(1234.0)


def test_filtro_localidad_solo_oculta_filas_no_cambia_el_conjunto_confirmado(qtbot, conn):
    _crear_edificio_con_consultorio(conn, localidad="Ramos Mejía", nombre_edificio="Torre Norte")
    _crear_edificio_con_consultorio(conn, localidad="Haedo", nombre_edificio="Torre Sur")
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)

    indice = panel.combo_localidad.findText("Haedo")
    panel.combo_localidad.setCurrentIndex(indice)

    assert panel.tabla.rowCount() == 2  # las filas siguen ahí
    ocultas = [panel.tabla.isRowHidden(f) for f in range(panel.tabla.rowCount())]
    assert ocultas.count(True) == 1
    assert len(panel._filas) == 2  # el filtro no recorta lo que se simuló/confirmaría


def test_confirmar_sin_simular_no_falla(qtbot, conn):
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel._confirmar()


def test_confirmar_actualiza_valores_de_consultorio(qtbot, conn):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000, valor_aislada=1500)
    panel = _PanelAumentos(conn)
    qtbot.addWidget(panel)
    panel.spin_porcentaje.setValue(10)
    panel._simular()
    panel._confirmar()

    fila = conn.execute(
        "SELECT ValorHoraRegularActual FROM Consultorio WHERE IdConsultorio = ?", (id_consultorio,),
    ).fetchone()
    assert fila["ValorHoraRegularActual"] == pytest.approx(1100)


def test_esquema_arranca_con_valores_por_defecto(qtbot, conn):
    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)
    assert panel.spin_horas.value() == 2.0
    assert panel.spin_porcentaje_descuento.value() == 1.0
    assert panel.spin_porcentaje_tope.value() == 25.0
    assert panel.boton_confirmar.isEnabled() is False


def test_esquema_preview_refleja_los_parametros(qtbot, conn):
    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)
    assert panel.tabla_preview.item(0, 2).text() == "0,00%"
    assert panel.tabla_preview.item(1, 2).text() == "1,00%"


def test_esquema_cambiar_parametro_habilita_confirmar(qtbot, conn):
    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)
    panel.spin_horas.setValue(4)
    assert panel.boton_confirmar.isEnabled() is True


def test_esquema_detecta_parametros_no_default_del_vigente(qtbot, conn):
    actualizar_esquema_descuentos(conn, generar_tramos_esquema(cantidad_horas=5, porcentaje_descuento=2, porcentaje_tope=10))
    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)
    assert panel.spin_horas.value() == 5.0
    assert panel.spin_porcentaje_descuento.value() == 2.0
    assert panel.spin_porcentaje_tope.value() == 10.0
    assert panel.boton_confirmar.isEnabled() is False
    assert panel.etiqueta_aviso.isHidden() is True


def test_esquema_no_reconocido_muestra_aviso_y_tramos_vigentes_en_preview(qtbot, conn):
    actualizar_esquema_descuentos(conn, [(0, 10, 2), (10, 999, 5)])
    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)

    assert panel.etiqueta_aviso.isHidden() is False
    assert panel.spin_horas.value() == 2.0  # default, no se pudo reconocer
    assert panel.tabla_preview.rowCount() == 2
    assert panel.tabla_preview.item(0, 1).text() == "10hs"
    assert panel.tabla_preview.item(1, 0).text() == "Más de 10hs"  # última fila: fusionada
    assert panel.tabla_preview.item(1, 2).text() == "5,00%"


def test_esquema_editar_un_campo_oculta_el_aviso_y_pasa_a_vista_generada(qtbot, conn):
    actualizar_esquema_descuentos(conn, [(0, 10, 2), (10, 999, 5)])
    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)

    panel.spin_horas.setValue(3)
    assert panel.etiqueta_aviso.isHidden() is True
    assert panel.tabla_preview.item(0, 1).text() == "3hs"  # ahora es la vista previa generada, no la vigente


def test_esquema_confirmar_cambios_reemplaza_el_vigente(qtbot, conn):
    activos_antes = obtener_repositorio(conn, "EsquemaDescuentos").listar(Activo=1)
    assert len(activos_antes) > 0

    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)
    panel.spin_horas.setValue(5)
    panel.spin_porcentaje_descuento.setValue(2)
    panel.spin_porcentaje_tope.setValue(10)
    panel._confirmar_cambios()

    activos_despues = obtener_repositorio(conn, "EsquemaDescuentos").listar(Activo=1)
    assert {a["PorcentajeDescuento"] for a in activos_despues} == {0, 2, 4, 6, 8, 10}
    assert panel.boton_confirmar.isEnabled() is False
    inactivos = obtener_repositorio(conn, "EsquemaDescuentos").listar(Activo=0)
    assert len(inactivos) == len(activos_antes)


def test_esquema_confirmar_avisa_la_cantidad_de_liquidaciones_antes_de_confirmar(qtbot, conn, monkeypatch):
    id_consultorio = _crear_edificio_con_consultorio(conn, valor_regular=1000)
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Lo Veci")
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2020-01-01",
    )
    from app.negocio.dias import periodo_actual
    from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=periodo_actual(conn), fecha_emision="2026-08-01")
    marcar_estado_envio(conn, id_profesional=id_prof, periodo=periodo_actual(conn), enviada=True)

    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)
    panel.spin_horas.setValue(5)

    textos_pregunta = []

    def _question(*args, **kwargs):
        textos_pregunta.append(args[2])
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", staticmethod(_question))
    panel._confirmar_cambios()

    assert len(textos_pregunta) == 1
    assert "1 liquidación" in textos_pregunta[0]
    liquidaciones = obtener_repositorio(conn, "LiquidacionEmitida").listar(
        IdProfesional=id_prof, Periodo=periodo_actual(conn),
    )
    assert any(l["EstadoEnvio"] == "Regenerada no enviada" for l in liquidaciones)


def test_esquema_confirmar_sin_liquidaciones_emitidas_lo_dice_en_el_aviso(qtbot, conn, monkeypatch):
    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)
    panel.spin_horas.setValue(5)

    textos_pregunta = []

    def _question(*args, **kwargs):
        textos_pregunta.append(args[2])
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", staticmethod(_question))
    panel._confirmar_cambios()

    assert "Todavía no hay ninguna liquidación emitida" in textos_pregunta[0]


def test_esquema_cancelar_confirmacion_no_cambia_nada(qtbot, conn, monkeypatch):
    activos_antes = {a["IdEsquemaDescuento"] for a in obtener_repositorio(conn, "EsquemaDescuentos").listar(Activo=1)}
    panel = _PanelEsquemaDescuentos(conn)
    qtbot.addWidget(panel)
    panel.spin_horas.setValue(5)

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    panel._confirmar_cambios()

    activos_despues = {a["IdEsquemaDescuento"] for a in obtener_repositorio(conn, "EsquemaDescuentos").listar(Activo=1)}
    assert activos_despues == activos_antes
