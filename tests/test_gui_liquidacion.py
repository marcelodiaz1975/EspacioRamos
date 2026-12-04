import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHeaderView, QLabel, QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.estilos import COLOR_ROJO
from app.gui.pantallas.liquidacion import ProcesoLiquidacion
from app.gui.widgets.selector_profesional import _ProxyBusquedaSinAcentos
from app.negocio.dias import periodo_actual
from app.negocio.formato import formatear_moneda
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
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))


def _crear_profesional(conn, apellido="Gómez", id_codigo=None, saldo_anterior=0.0):
    conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido, IdCodigo, SaldoCuentaAnterior) "
        "VALUES ('R', ?, ?, ?)",
        (apellido, id_codigo, saldo_anterior),
    )
    conn.commit()
    return conn.execute("SELECT IdProfesional FROM Profesional WHERE Apellido = ?", (apellido,)).fetchone()[
        "IdProfesional"
    ]


def test_periodo_por_defecto_es_el_actual(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_emision.campo_periodo.periodo() == periodo_actual(conn)


def test_lista_solo_profesionales_categoria_r(qtbot, conn):
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Gómez')")
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('A', 'Pérez')")
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_emision.tabla.rowCount() == 1
    assert "Gómez" in pantalla.panel_emision.tabla.item(0, 1).text()


def test_paneles_de_liquidacion_usan_el_fondo_claro_de_la_solapa(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_emision.objectName() == "panelSolapa"
    assert pantalla.panel_estado_cuenta.objectName() == "panelSolapa"
    assert pantalla.panel_fechas_especiales.objectName() == "panelSolapa"
    assert pantalla.panel_liquidaciones_simuladas.objectName() == "panelSolapa"


def test_titulo_es_liquidaciones(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    titulo = pantalla.findChild(QLabel, "tituloPantalla")
    assert titulo is not None
    assert titulo.text() == "LIQUIDACIONES"


def test_tiene_cuatro_solapas_en_el_orden_esperado(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.pestanas.count() == 4
    assert pantalla.pestanas.tabText(0) == "Emisión de archivos"
    assert pantalla.pestanas.tabText(1) == "Estado de cuenta"
    assert pantalla.pestanas.tabText(2) == "Feriados y fechas especiales"
    assert pantalla.pestanas.tabText(3) == "Liquidaciones simuladas"


def test_solapa_fechas_especiales_es_un_catalogo_anidado_sin_titulo_propio(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_fechas_especiales
    assert panel.anidado is True
    assert panel.findChild(QLabel, "tituloPantalla") is None
    assert panel.campo_buscar is not None


def test_nombre_profesional_usa_formato_canonico(qtbot, conn):
    _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_emision.tabla.item(0, 1).text() == "R1 - Lo Veci"


def test_calcula_monto_a_generar_sin_reservas(qtbot, conn):
    _crear_profesional(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_emision.tabla.item(0, 4).text() == "$ 0,00"
    assert pantalla.panel_emision.tabla.item(0, 5).text() == "Sin emitir"
    assert [
        pantalla.panel_emision.tabla.horizontalHeaderItem(i).text()
        for i in range(pantalla.panel_emision.tabla.columnCount())
    ] == ["Incluir", "Profesional", "Horas semanales", "Saldo anterior", "Monto a generar", "Estado"]


def test_monto_a_generar_incluye_el_saldo_anterior(qtbot, conn):
    """Pedido explícito de la clienta: "Monto a generar" tiene que
    coincidir con el importe en letras del PDF (`liquidacion.total` =
    saldo anterior + lo generado este período), no con `monto_generado`
    a secas (que excluye el saldo anterior)."""
    _crear_profesional(conn, saldo_anterior=-1500)  # a favor del profesional
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    # sin reservas, monto_generado = 0 -> total = -1500 + 0 = -1500
    assert pantalla.panel_emision.tabla.item(0, 4).text() == formatear_moneda(-1500)


def test_boton_emitir_seleccionadas_deshabilitado_sin_tildar_ningun_check(qtbot, conn):
    """Pedido explícito de la clienta: "Emitir liquidaciones
    seleccionadas" queda deshabilitado mientras no haya ningún check
    tildado en la tabla."""
    _crear_profesional(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision
    assert not panel.boton_emitir_seleccionadas.isEnabled()

    panel.tabla.item(0, 0).setCheckState(Qt.CheckState.Checked)
    assert panel.boton_emitir_seleccionadas.isEnabled()

    panel.tabla.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    assert not panel.boton_emitir_seleccionadas.isEnabled()


def test_columna_horas_semanales_suma_las_reservas_regulares_vigentes(qtbot, conn):
    id_prof = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000,
    )
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=9, HoraFin=11, VigenciaInicio="2026-01-01",
    )
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    item = pantalla.panel_emision.tabla.item(0, 2)
    assert item.text() == "2"
    assert item.textAlignment() == int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)


def test_saldo_anterior_negativo_se_colorea_en_rojo(qtbot, conn):
    _crear_profesional(conn, saldo_anterior=-500)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    item = pantalla.panel_emision.tabla.item(0, 3)
    assert item.text() == formatear_moneda(-500)
    assert item.foreground().color() == QColor(COLOR_ROJO)


def test_hay_tres_botones_de_emision(qtbot, conn):
    from PySide6.QtWidgets import QPushButton

    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    textos = {b.text() for b in pantalla.panel_emision.findChildren(QPushButton)}
    assert "Emitir liquidaciones seleccionadas" in textos
    assert "Emitir liquidaciones pendientes" in textos
    assert "Emitir todas las liquidaciones" in textos


def test_ningun_boton_de_emision_queda_resaltado_y_son_del_mismo_tamano(qtbot, conn):
    from PySide6.QtWidgets import QPushButton

    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    botones = [
        b for b in pantalla.panel_emision.findChildren(QPushButton)
        if b.text().startswith("Emitir ")
    ]
    assert len(botones) == 3
    assert all(b.objectName() == "botonSecundario" for b in botones)


def test_boton_calcular_es_el_principal(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_emision.boton_calcular.objectName() == "botonPrimario"


def test_orden_de_los_botones_es_pendientes_seleccionadas_todas(qtbot, conn):
    from PySide6.QtWidgets import QPushButton

    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    botones = [
        b for b in pantalla.panel_emision.findChildren(QPushButton)
        if b.text().startswith("Emitir ")
    ]
    assert [b.text() for b in botones] == [
        "Emitir liquidaciones pendientes", "Emitir liquidaciones seleccionadas", "Emitir todas las liquidaciones",
    ]


def test_check_incluir_queda_centrado_en_la_celda(qtbot, conn):
    _crear_profesional(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    item = pantalla.panel_emision.tabla.item(0, 0)
    assert item.textAlignment() == int(Qt.AlignmentFlag.AlignCenter)


def test_tabla_se_puede_ordenar_haciendo_clic_en_los_titulos(qtbot, conn):
    _crear_profesional(conn, apellido="Zeta", id_codigo="R9")
    _crear_profesional(conn, apellido="Alfa", id_codigo="R1")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    tabla = pantalla.panel_emision.tabla

    assert tabla.isSortingEnabled()
    tabla.sortItems(1, Qt.SortOrder.AscendingOrder)  # clic en "Profesional"

    assert tabla.item(0, 1).text() == "R1 - Alfa"
    assert tabla.item(1, 1).text() == "R9 - Zeta"


def test_ningun_profesional_seleccionado_por_defecto(qtbot, conn):
    _crear_profesional(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    tabla = pantalla.panel_emision.tabla
    assert all(tabla.item(fila, 0).checkState() == Qt.CheckState.Unchecked for fila in range(tabla.rowCount()))


def test_orden_no_enviadas_arriba_y_luego_por_codigo(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    _crear_profesional(conn, apellido="Diez", id_codigo="R10")
    _crear_profesional(conn, apellido="Dos", id_codigo="R2")
    id_r5 = _crear_profesional(conn, apellido="Cinco", id_codigo="R5")
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)

    # emite y marca como enviada la de R5 -> tiene que quedar al final pese al código
    from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio

    periodo = pantalla.panel_emision._periodo()
    emitir_liquidacion(conn, id_profesional=id_r5, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_r5, periodo=periodo, enviada=True)
    conn.commit()
    pantalla.panel_emision.actualizar()

    codigos = [pantalla.panel_emision.tabla.item(i, 1).text().split(" - ")[0] for i in range(3)]
    assert codigos == ["R2", "R10", "R5"]


def test_filtro_profesional_por_defecto_muestra_todos(qtbot, conn):
    _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    _crear_profesional(conn, apellido="Quito", id_codigo="R3")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision

    assert panel.combo_profesional_filtro.currentText() == "Todos los profesionales"
    assert panel.tabla.rowCount() == 2


def test_filtro_profesional_deja_solo_el_seleccionado(qtbot, conn):
    _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    id_r3 = _crear_profesional(conn, apellido="Quito", id_codigo="R3")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision

    indice = panel.combo_profesional_filtro.findData(id_r3)
    panel.combo_profesional_filtro.setCurrentIndex(indice)

    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, 1).text() == "R3 - Quito"


def test_filtro_profesional_es_buscable_por_codigo_o_nombre(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    completador = pantalla.panel_emision.combo_profesional_filtro.completer()
    assert isinstance(completador.model(), _ProxyBusquedaSinAcentos)


def test_filtro_estado_por_defecto_es_cualquier_estado(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_emision.combo_estado_filtro.currentText() == "Cualquier estado"


def test_filtro_estado_deja_solo_las_del_estado_elegido(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    id_r1 = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    _crear_profesional(conn, apellido="Quito", id_codigo="R3")
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision

    from app.negocio.liquidaciones import emitir_liquidacion

    emitir_liquidacion(conn, id_profesional=id_r1, periodo=panel._periodo())  # queda "No enviada"
    conn.commit()
    panel.actualizar()

    indice = panel.combo_estado_filtro.findText("Sin emitir")
    panel.combo_estado_filtro.setCurrentIndex(indice)

    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, 1).text() == "R3 - Quito"


def test_foco_inicial_queda_en_periodo(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    qtbot.waitUntil(lambda: pantalla.panel_emision.campo_periodo.spin_anio.hasFocus())


def test_cadena_de_foco_de_emision_incluye_los_tres_botones_de_emitir(qtbot, conn):
    from PySide6.QtWidgets import QPushButton

    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision
    botones_emitir = [
        b for b in panel.findChildren(QPushButton) if b.text().startswith("Emitir ")
    ]
    assert len(botones_emitir) == 3
    orden = panel._foco._orden
    assert orden == [
        panel.campo_periodo.spin_anio, panel.campo_periodo.combo_mes,
        panel.combo_profesional_filtro, panel.combo_estado_filtro, panel.boton_calcular,
        *botones_emitir,
    ]


def test_foco_inicial_de_estado_de_cuenta_queda_en_profesional(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    pantalla.pestanas.setCurrentWidget(pantalla.panel_estado_cuenta)
    qtbot.waitUntil(lambda: pantalla.panel_estado_cuenta.combo_profesional.hasFocus())


def test_emitir_sin_carpeta_base_no_falla_ni_emite(qtbot, conn):
    _crear_profesional(conn, id_codigo="R1")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_emision._emitir_seleccionadas()
    assert conn.execute("SELECT COUNT(*) c FROM LiquidacionEmitida").fetchone()["c"] == 0


def test_emitir_seleccionadas_persiste_liquidacion_y_genera_pdf(qtbot, conn, tmp_path):
    _crear_profesional(conn, id_codigo="R1")
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_emision.tabla.item(0, 0).setCheckState(Qt.CheckState.Checked)

    pantalla.panel_emision._emitir_seleccionadas()

    fila = conn.execute("SELECT * FROM LiquidacionEmitida").fetchone()
    assert fila is not None
    assert fila["Periodo"] == periodo_actual(conn)
    assert fila["NombreArchivo"] is not None
    # Carpeta "{código} - {apellido}" (sin Tratamiento/NombrePila cargados
    # para este profesional de prueba, default "Gómez") — ver
    # `app.negocio.archivos_generados.nombre_carpeta_profesional`.
    assert (tmp_path / "Sistema DF" / "Profesionales" / "R1 - Gómez" / fila["NombreArchivo"]).exists()


def test_emitir_sin_seleccionados_no_emite(qtbot, conn, tmp_path):
    _crear_profesional(conn, id_codigo="R1")
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)

    pantalla.panel_emision._emitir_seleccionadas()
    assert conn.execute("SELECT COUNT(*) c FROM LiquidacionEmitida").fetchone()["c"] == 0


def test_emitir_pendientes_no_reemite_las_que_ya_estaban_emitidas(qtbot, conn, tmp_path):
    """"Emitir liquidaciones pendientes" es solo para las "Sin emitir" —
    a diferencia del viejo botón único, no debe tocar una que ya se
    generó (aunque todavía no se haya enviado)."""
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    id_r1 = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    id_r3 = _crear_profesional(conn, apellido="Quito", id_codigo="R3")
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision

    from app.negocio.liquidaciones import emitir_liquidacion

    periodo = panel._periodo()
    emitir_liquidacion(conn, id_profesional=id_r1, periodo=periodo)  # queda "No enviada"
    conn.commit()
    panel.actualizar()

    panel._emitir_pendientes()

    repo_liq = obtener_repositorio(conn, "LiquidacionEmitida")
    assert len(repo_liq.listar(IdProfesional=id_r1)) == 1  # no se reemitió: ya no está "Sin emitir"
    assert len(repo_liq.listar(IdProfesional=id_r3)) == 1  # esta sí, estaba pendiente


def test_emitir_todas_reemite_incluso_las_ya_enviadas(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    id_r1 = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision

    from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio

    periodo = panel._periodo()
    emitir_liquidacion(conn, id_profesional=id_r1, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_r1, periodo=periodo, enviada=True)
    conn.commit()
    panel.actualizar()

    panel._emitir_todas()

    filas = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_r1)
    assert len(filas) == 2  # se reemitió aunque ya estaba enviada
    ultima = max(filas, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"


def test_solapa_estado_cuenta_lista_liquidaciones_del_profesional(qtbot, conn):
    id_prof = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=id_prof, Periodo="2026-07", FechaEmision="2026-07-05", MontoGenerado=1000,
        EstadoEnvio="Enviada", NombreArchivo="julio.pdf",
    )
    obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=id_prof, Periodo="2026-08", FechaEmision="2026-08-05", MontoGenerado=1100,
        EstadoEnvio="No enviada", NombreArchivo="agosto.pdf",
    )
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_estado_cuenta

    assert panel.tabla.rowCount() == 2
    assert panel.tabla.item(0, 0).text() == "2026-08"  # más reciente primero
    assert panel.tabla.item(0, 2).text() == formatear_moneda(1100)


def test_solapa_estado_cuenta_columna_archivo_se_estira_al_ancho_de_pantalla(qtbot, conn):
    """Pedido explícito de la clienta: "ajustar el ancho de las columnas
    para aprovechar el ancho de pantalla" — "Archivo" (la única columna
    de texto realmente variable) pasa a modo Stretch."""
    from PySide6.QtWidgets import QHeaderView

    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    header = pantalla.panel_estado_cuenta.tabla.horizontalHeader()
    assert header.sectionResizeMode(5) == QHeaderView.ResizeMode.Stretch


def test_solapa_estado_cuenta_combo_es_buscable_por_codigo_o_nombre(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    completador = pantalla.panel_estado_cuenta.combo_profesional.completer()
    assert isinstance(completador.model(), _ProxyBusquedaSinAcentos)


def test_solapa_estado_cuenta_tiene_columna_de_fecha_y_hora_de_generacion(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    id_prof = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel_emision = pantalla.panel_emision

    panel_emision.tabla.item(0, 0).setCheckState(Qt.CheckState.Checked)
    panel_emision._emitir_seleccionadas()

    panel = pantalla.panel_estado_cuenta
    panel.actualizar()
    indice = panel.combo_profesional.findData(id_prof)
    panel.combo_profesional.setCurrentIndex(indice)

    assert panel.tabla.horizontalHeaderItem(6).text() == "Fecha y hora generación del archivo"
    texto = panel.tabla.item(0, 6).text()
    assert texto != ""
    assert texto.endswith("hs")
    assert "/" in texto


def test_solapa_estado_cuenta_muestra_saldo_anterior_y_actual_en_cuadros_de_solo_lectura(qtbot, conn):
    """Pedido explícito de la clienta (dos saldos nada más, ver CLAUDE.md):
    "Saldo actual" ya viene combinado (anterior + lo propio del período en
    curso, ver `saldo_actual_mostrado`) y "Saldo anterior" se agrega al
    lado, con el mismo campo propio (`SaldoCuentaAnterior`)."""
    id_prof = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, SaldoCuentaActual=1500, SaldoCuentaAnterior=-300,
    )
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_estado_cuenta
    indice = panel.combo_profesional.findData(id_prof)
    panel.combo_profesional.setCurrentIndex(indice)

    assert panel.campo_saldo_actual.isReadOnly()
    assert panel.campo_saldo_actual.text() == f"Saldo actual: {formatear_moneda(1500 - 300)}"
    assert panel.campo_saldo_anterior.isReadOnly()
    assert panel.campo_saldo_anterior.text() == f"Saldo anterior: {formatear_moneda(-300)}"


def test_solapa_estado_cuenta_saldo_actual_negativo_se_colorea_en_rojo(qtbot, conn):
    id_prof = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaActual=-500)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_estado_cuenta
    indice = panel.combo_profesional.findData(id_prof)
    panel.combo_profesional.setCurrentIndex(indice)

    assert COLOR_ROJO in panel.campo_saldo_actual.styleSheet()


def test_solapa_estado_cuenta_conserva_el_profesional_elegido_al_refrescar(qtbot, conn):
    """Simula salir y volver a entrar al formulario: `actualizar()` es lo
    que se dispara al reconstruir/repoblar la pantalla, y no debe
    resetear la selección hecha por el operador."""
    id_prof = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    _crear_profesional(conn, apellido="Quito", id_codigo="R3")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_estado_cuenta
    indice = panel.combo_profesional.findData(id_prof)
    panel.combo_profesional.setCurrentIndex(indice)

    panel.actualizar()

    assert panel.combo_profesional.currentData() == id_prof


def _crear_consultorio(conn, valor_hora=1000):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="7mo L")
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=valor_hora,
    )


def _elegir_consultorio(panel, id_consultorio):
    """Recorre la cascada Localidad→Edificio→Unidad→Consultorio (que se
    dispara sola en cadena, ver `_al_cambiar_*`) hasta dejar seleccionado
    el consultorio pedido."""
    indice = panel.combo_consultorio.findData(id_consultorio)
    assert indice >= 0, "el consultorio no aparece en la cascada"
    panel.combo_consultorio.setCurrentIndex(indice)


def test_liquidaciones_simuladas_periodo_por_defecto_es_el_mes_siguiente_al_actual(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    from app.negocio.dias import sumar_meses
    assert pantalla.panel_liquidaciones_simuladas.campo_periodo.periodo() == sumar_meses(periodo_actual(conn), 1)


def test_liquidaciones_simuladas_lista_todas_las_categorias(qtbot, conn):
    """Pedido explícito de la clienta: abierto a cualquier categoría
    (antes solo R) — sirve también para mostrarle a un profesional
    categoría C (todavía no activo) cuánto le saldría."""
    _crear_profesional(conn, apellido="Gómez", id_codigo="R1")
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('A', 'Pérez')")
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('C', 'Suárez')")
    conn.commit()
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    etiquetas = [panel.combo_profesional.itemText(i) for i in range(panel.combo_profesional.count())]
    assert any("Gómez" in e for e in etiquetas)
    assert any("Pérez" in e for e in etiquetas)
    assert any("Suárez" in e for e in etiquetas)


def test_liquidaciones_simuladas_una_sola_localidad_deshabilita_el_combo(qtbot, conn):
    """Pedido explícito de la clienta: los filtros de Localidad y
    Edificio no son seleccionables si hay una sola opción — mismo
    criterio que la cascada de `_DialogoPlaca` en `placas.py`.
    `_crear_consultorio` arma un único Edificio sin Localidad, así que
    `_opciones_localidad` devuelve una sola opción ("(Sin localidad)")."""
    _crear_consultorio(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas

    assert panel.combo_localidad.count() == 1
    assert panel.combo_localidad.isEnabled() is False


def test_liquidaciones_simuladas_un_solo_edificio_deshabilita_el_combo(qtbot, conn):
    _crear_consultorio(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas

    assert panel.combo_edificio.count() == 1
    assert panel.combo_edificio.isEnabled() is False


def test_liquidaciones_simuladas_varias_localidades_habilita_el_combo(qtbot, conn):
    id_localidad_1 = obtener_repositorio(conn, "Localidad").crear(Localidad="Ramos Mejía")
    id_localidad_2 = obtener_repositorio(conn, "Localidad").crear(Localidad="Haedo")
    id_edificio_1 = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre 1", IdLocalidad=id_localidad_1)
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_1, Departamento="1A")
    id_edificio_2 = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre 2", IdLocalidad=id_localidad_2)
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_2, Departamento="2A")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas

    assert panel.combo_localidad.count() == 2
    assert panel.combo_localidad.isEnabled() is True


def test_liquidaciones_simuladas_un_solo_edificio_en_la_localidad_elegida_deshabilita_edificio(qtbot, conn):
    """Aunque haya más de una localidad en total, el combo Edificio se
    deshabilita si la localidad elegida en ese momento solo tiene un
    edificio — se evalúa por localidad, no por el total del sistema."""
    id_localidad_1 = obtener_repositorio(conn, "Localidad").crear(Localidad="Ramos Mejía")
    id_localidad_2 = obtener_repositorio(conn, "Localidad").crear(Localidad="Haedo")
    id_edificio_1 = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre 1", IdLocalidad=id_localidad_1)
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_1, Departamento="1A")
    id_edificio_2 = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre 2", IdLocalidad=id_localidad_2)
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_2, Departamento="2A")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas

    assert panel.combo_edificio.count() == 1
    assert panel.combo_edificio.isEnabled() is False


def test_liquidaciones_simuladas_dos_edificios_en_la_misma_localidad_habilita_el_combo(qtbot, conn):
    id_localidad = obtener_repositorio(conn, "Localidad").crear(Localidad="Ramos Mejía")
    id_edificio_1 = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre 1", IdLocalidad=id_localidad)
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_1, Departamento="1A")
    id_edificio_2 = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre 2", IdLocalidad=id_localidad)
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_2, Departamento="2A")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas

    assert panel.combo_edificio.count() == 2
    assert panel.combo_edificio.isEnabled() is True


def test_liquidaciones_simuladas_boton_quitar_bloque_arranca_deshabilitado(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_liquidaciones_simuladas.boton_quitar_bloque.isEnabled() is False


def test_liquidaciones_simuladas_agregar_bloque_sin_consultorio_no_agrega_nada(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas

    panel._agregar_bloque()

    assert panel.tabla_bloques.rowCount() == 0


def test_liquidaciones_simuladas_agregar_bloque_lo_suma_a_la_tabla(qtbot, conn):
    id_consultorio = _crear_consultorio(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    _elegir_consultorio(panel, id_consultorio)
    indice_lunes = panel.combo_dia.findText("Lunes")
    panel.combo_dia.setCurrentIndex(indice_lunes)
    panel.spin_desde.setValue(9)
    panel.spin_hasta.setValue(11)

    panel._agregar_bloque()

    assert panel.tabla_bloques.rowCount() == 1
    assert panel.tabla_bloques.item(0, 0).text() == "1"
    assert panel.tabla_bloques.item(0, 1).text() == "Lunes"
    assert panel.tabla_bloques.item(0, 2).text() == "9:00hs"
    assert panel.tabla_bloques.item(0, 3).text() == "11:00hs"
    assert panel.tabla_bloques.item(0, 5).text() == "Ramos 1"
    assert panel.tabla_bloques.item(0, 6).text() == "7mo L"
    assert panel.tabla_bloques.item(0, 7).text() == "Consultorio 1"
    assert len(panel._bloques) == 1


def test_liquidaciones_simuladas_horario_invalido_no_agrega_el_bloque(qtbot, conn):
    id_consultorio = _crear_consultorio(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    _elegir_consultorio(panel, id_consultorio)
    panel.spin_desde.setValue(11)
    panel.spin_hasta.setValue(9)

    panel._agregar_bloque()

    assert panel.tabla_bloques.rowCount() == 0


def test_liquidaciones_simuladas_quitar_bloque_elimina_el_seleccionado(qtbot, conn):
    id_consultorio = _crear_consultorio(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    _elegir_consultorio(panel, id_consultorio)
    panel._agregar_bloque()
    panel._agregar_bloque()
    assert panel.tabla_bloques.rowCount() == 2
    panel.tabla_bloques.setCurrentCell(0, 0)
    assert panel.boton_quitar_bloque.isEnabled() is True

    panel._quitar_bloque()

    assert panel.tabla_bloques.rowCount() == 1
    assert len(panel._bloques) == 1


def test_liquidaciones_simuladas_generar_sin_bloques_no_rompe(qtbot, conn):
    _crear_profesional(conn, apellido="Gómez", id_codigo="R1")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    panel.combo_profesional.setCurrentIndex(0)

    panel._generar()  # no debe lanzar ninguna excepción

    assert panel.tabla_subtotales.rowCount() == 0


def test_liquidaciones_simuladas_generar_crea_el_pdf_y_muestra_el_resultado(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()
    id_prof = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    id_consultorio = _crear_consultorio(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    indice_prof = panel.combo_profesional.findData(id_prof)
    panel.combo_profesional.setCurrentIndex(indice_prof)
    _elegir_consultorio(panel, id_consultorio)
    indice_lunes = panel.combo_dia.findText("Lunes")
    panel.combo_dia.setCurrentIndex(indice_lunes)
    panel._agregar_bloque()

    panel._generar()

    carpeta = tmp_path / "Sistema DF" / "Archivos varios" / "Liquidaciones simuladas"
    archivos = list(carpeta.glob("*.pdf"))
    assert len(archivos) == 1
    assert "Liquidación simulada" in archivos[0].name
    # Un solo bloque cargado: una fila de subtotal más la fila de Total resaltada.
    assert panel.tabla_subtotales.rowCount() == 2
    assert panel.tabla_subtotales.item(0, 0).text() == "1"
    fila_total = panel.tabla_subtotales.rowCount() - 1
    assert panel.tabla_subtotales.item(fila_total, 0).text() == "Total"
    assert panel.tabla_subtotales.item(fila_total, 0).background().color().name() == "#f2c4a0"


def test_foco_inicial_liquidaciones_simuladas_queda_en_profesional(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    pantalla.pestanas.setCurrentIndex(3)
    qtbot.waitUntil(lambda: pantalla.panel_liquidaciones_simuladas.combo_profesional.hasFocus())


def test_liquidaciones_simuladas_bloques_cargados_muestra_sin_localidad(qtbot, conn):
    id_consultorio = _crear_consultorio(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    _elegir_consultorio(panel, id_consultorio)

    panel._agregar_bloque()

    assert panel.tabla_bloques.item(0, 4).text() == "(Sin localidad)"


def test_liquidaciones_simuladas_categoria_r_muestra_unidad_real(qtbot, conn):
    id_consultorio = _crear_consultorio(conn)
    id_prof = _crear_profesional(conn, apellido="Gómez")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_prof))
    _elegir_consultorio(panel, id_consultorio)

    panel._agregar_bloque()

    assert panel.tabla_bloques.item(0, 6).text() == "7mo L"


def test_liquidaciones_simuladas_categoria_c_anonimiza_la_unidad(qtbot, conn):
    """Mismo criterio que Oferta de consultorios/Disponibilidad: un
    profesional categoría C (todavía no activo) ve "Unidad N" en vez
    del Departamento real, tanto en la tabla como en el PDF."""
    id_consultorio = _crear_consultorio(conn)
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="C", Apellido="Suárez")
    id_unidad = obtener_repositorio(conn, "Consultorio").obtener(id_consultorio)["IdUnidad"]
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_prof))
    _elegir_consultorio(panel, id_consultorio)

    panel._agregar_bloque()

    assert panel.tabla_bloques.item(0, 6).text() == f"Unidad {id_unidad}"


def test_liquidaciones_simuladas_cambiar_profesional_limpia_bloques_y_resultado(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()
    id_consultorio = _crear_consultorio(conn)
    id_prof_1 = _crear_profesional(conn, apellido="Gómez", id_codigo="R1")
    id_prof_2 = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Pérez")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_prof_1))
    _elegir_consultorio(panel, id_consultorio)
    panel._agregar_bloque()
    panel._generar()
    assert panel.tabla_bloques.rowCount() == 1
    assert panel.tabla_subtotales.rowCount() == 2

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_prof_2))

    assert panel.tabla_bloques.rowCount() == 0
    assert panel._bloques == []
    assert panel.tabla_subtotales.rowCount() == 0


def test_liquidaciones_simuladas_reiniciar_vuelve_al_estado_inicial(qtbot, conn, tmp_path):
    """Punto #1.4: `reiniciar()` (disparado también desde `showEvent` y
    desde F3) vuelve el período al mes siguiente del actual y limpia los
    bloques cargados y el resultado de la última simulación — el combo
    Profesional no tiene una opción en blanco (siempre hace falta uno
    elegido para poder generar), así que `reiniciar()` no lo toca."""
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()
    id_consultorio = _crear_consultorio(conn)
    id_prof = _crear_profesional(conn, apellido="Gómez", id_codigo="R1")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_prof))
    _elegir_consultorio(panel, id_consultorio)
    panel._agregar_bloque()
    panel._generar()
    panel.campo_periodo.set_periodo("2020-01")

    panel.reiniciar()

    from app.negocio.dias import sumar_meses
    assert panel.combo_profesional.currentData() == id_prof
    assert panel.campo_periodo.periodo() == sumar_meses(periodo_actual(conn), 1)
    assert panel.tabla_bloques.rowCount() == 0
    assert panel._bloques == []
    assert panel.tabla_subtotales.rowCount() == 0


def test_liquidaciones_simuladas_subtotal_por_bloque_con_varios_bloques(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()
    id_prof = _crear_profesional(conn, apellido="Lo Veci", id_codigo="R1")
    id_consultorio = _crear_consultorio(conn)
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_prof))
    _elegir_consultorio(panel, id_consultorio)
    panel.combo_dia.setCurrentIndex(panel.combo_dia.findText("Lunes"))
    panel._agregar_bloque()
    panel.combo_dia.setCurrentIndex(panel.combo_dia.findText("Miércoles"))
    panel._agregar_bloque()

    panel._generar()

    # 2 bloques + 1 fila de Total.
    assert panel.tabla_subtotales.rowCount() == 3
    assert panel.tabla_subtotales.item(0, 0).text() == "1"
    assert panel.tabla_subtotales.item(1, 0).text() == "2"
    fila_total = 2
    assert panel.tabla_subtotales.item(fila_total, 0).text() == "Total"
    for columna in range(panel.tabla_subtotales.columnCount()):
        assert panel.tabla_subtotales.item(fila_total, columna).background().color().name() == "#f2c4a0"


def test_liquidaciones_simuladas_titulo_totales_por_bloques_y_general(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    etiquetas = [e.text() for e in panel.findChildren(QLabel)]
    assert "Totales por bloques y general:" in etiquetas
    assert "Total general:" not in etiquetas


def test_liquidaciones_simuladas_no_tiene_tabla_de_total_general(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    assert not hasattr(panel, "tabla_total_general")


def test_liquidaciones_simuladas_tablas_tienen_un_piso_de_alto(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    assert panel.tabla_bloques.minimumHeight() > 0
    assert panel.tabla_subtotales.minimumHeight() > 0


def test_liquidaciones_simuladas_columnas_de_ubicacion_en_modo_stretch(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    header = panel.tabla_bloques.horizontalHeader()
    for columna in (4, 5, 6, 7):
        assert header.sectionResizeMode(columna) == QHeaderView.ResizeMode.Stretch
    for columna in (0, 1, 2, 3):
        assert header.sectionResizeMode(columna) != QHeaderView.ResizeMode.Stretch


def test_liquidaciones_simuladas_titulos_horas_cortos(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    assert panel.tabla_subtotales.horizontalHeaderItem(1).text() == "Horas semanales"
    assert panel.tabla_subtotales.horizontalHeaderItem(2).text() == "Horas mensuales"


def test_liquidaciones_simuladas_columnas_de_importes_en_modo_stretch(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    header = panel.tabla_subtotales.horizontalHeader()
    for columna in (3, 5, 6):
        assert header.sectionResizeMode(columna) == QHeaderView.ResizeMode.Stretch
    for columna in (0, 1, 2, 4):
        assert header.sectionResizeMode(columna) != QHeaderView.ResizeMode.Stretch


def test_liquidaciones_simuladas_botones_tienen_el_mismo_ancho_fijo(qtbot, conn):
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas
    anchos = {panel.boton_agregar_bloque.width(), panel.boton_quitar_bloque.width(), panel.boton_generar.width()}
    assert len(anchos) == 1


def test_reiniciar_emision_archivos_vuelve_filtros_al_estado_inicial(qtbot, conn):
    """F3 ("Reiniciar solapa"): antes esta solapa no tenía reiniciar()."""
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision

    panel.campo_periodo.set_periodo("2020-01")
    panel.combo_profesional_filtro.setCurrentIndex(1 if panel.combo_profesional_filtro.count() > 1 else 0)
    panel.combo_estado_filtro.setCurrentIndex(1 if panel.combo_estado_filtro.count() > 1 else 0)

    panel.reiniciar()

    assert panel.campo_periodo.periodo() == periodo_actual(conn)
    assert panel.combo_profesional_filtro.currentIndex() == 0
    assert panel.combo_estado_filtro.currentIndex() == 0


def test_reiniciar_estado_cuenta_liquidaciones_no_rompe(qtbot, conn):
    """F3 acá no tiene ningún filtro que resetear (Profesional se
    conserva a propósito) — solo confirma que el método existe y no
    rompe."""
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_estado_cuenta.reiniciar()


def _crear_profesional_r(conn, apellido="Nuevo") -> int:
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', ?)", (apellido,))
    conn.commit()
    return conn.execute(
        "SELECT IdProfesional FROM Profesional WHERE Apellido = ?", (apellido,)
    ).fetchone()["IdProfesional"]


def test_emision_archivos_combo_profesional_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: un profesional R recién creado
    no aparecía acá hasta reiniciar TODO el sistema — el combo se
    poblaba una sola vez, al construirse la pantalla."""
    from PySide6.QtGui import QShowEvent

    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision

    id_nuevo = _crear_profesional_r(conn)
    panel.showEvent(QShowEvent())

    assert panel.combo_profesional_filtro.findData(id_nuevo) >= 0


def test_emision_archivos_combo_profesional_preserva_la_seleccion_al_volver_a_la_solapa(qtbot, conn):
    from PySide6.QtGui import QShowEvent

    id_profesional = _crear_profesional_r(conn, apellido="Gómez")
    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_emision
    panel.combo_profesional_filtro.setCurrentIndex(panel.combo_profesional_filtro.findData(id_profesional))

    panel.showEvent(QShowEvent())

    assert panel.combo_profesional_filtro.currentData() == id_profesional


def test_estado_cuenta_liquidaciones_combo_profesional_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: esta solapa no tenía
    `showEvent` propio que llamara a `actualizar()` (que ya repuebla el
    combo preservando la selección)."""
    from PySide6.QtGui import QShowEvent

    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_estado_cuenta

    id_nuevo = _crear_profesional_r(conn)
    panel.showEvent(QShowEvent())

    assert panel.combo_profesional.findData(id_nuevo) >= 0


def test_liquidaciones_simuladas_combo_profesional_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: acá `reiniciar()` (llamado
    desde `showEvent`) no tiene un ítem "Todos" para resetear — se
    queda en el profesional vigente, pero el combo nunca se repoblaba."""
    from PySide6.QtGui import QShowEvent

    pantalla = ProcesoLiquidacion(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_liquidaciones_simuladas

    id_nuevo = _crear_profesional_r(conn)
    panel.showEvent(QShowEvent())

    assert panel.combo_profesional.findData(id_nuevo) >= 0
