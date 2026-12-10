import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDialog, QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.facturacion_mensual import (
    PantallaFacturacionMensual,
    _DialogoFacturaPropiaITExpert,
    _DialogoFacturaTerceroITExpert,
)
from app.negocio.dias import periodo_actual, periodo_anterior


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    # "Marcelo Díaz" como "Miembro de la familia" — opción default de
    # `combo_emisor` en `_DialogoFacturaPropiaITExpert`.
    connection.execute(
        "INSERT INTO PersonaFamilia (Nombre, Categoria, Relacion) VALUES ('Marcelo Díaz', "
        "'Personas de la familia', 'Miembro de la familia')"
    )
    connection.commit()
    yield connection
    connection.close()


@pytest.fixture(autouse=True)
def _sin_dialogos_modales(monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))


def test_pantalla_tiene_cinco_solapas_rendicion_it_expert_al_final(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    assert [pantalla.pestanas.tabText(i) for i in range(pantalla.pestanas.count())] == [
        "Facturas para emitir", "Transferencias recibidas", "Myrian Castro", "Inquilinos",
        "Rendición IT Expert SRL",
    ]


def test_periodo_por_defecto_es_el_anterior(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    assert panel.combo_periodo.currentData() == periodo_anterior(periodo_actual(conn))


def test_tablas_vacias_deshabilitan_editar_y_eliminar(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    assert not panel.boton_editar_propia.isEnabled()
    assert not panel.boton_eliminar_propia.isEnabled()
    assert not panel.boton_editar_tercero.isEnabled()
    assert not panel.boton_eliminar_tercero.isEnabled()
    assert not panel.boton_subir_comprobante.isEnabled()


def test_agregar_factura_propia_la_suma_a_la_tabla(qtbot, conn, monkeypatch):
    def _exec_falso(self):
        self.campo_fecha.setDate(QDate.fromString("2026-11-30", "yyyy-MM-dd"))
        self.campo_comprobante.setText("00005-00000534")
        self.combo_emisor.setCurrentText("Marcelo Díaz")
        self.spin_importe.setValue(2900000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaPropiaITExpert, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))

    panel._agregar_propia()

    assert panel.tabla_propias.rowCount() == 1
    assert panel.tabla_propias.item(0, panel._COL_P_COMPROBANTE).text() == "00005-00000534"
    assert panel.tabla_propias.item(0, panel._COL_P_IMPORTE).text() == "$ 2.900.000,00"


def test_editar_factura_propia_actualiza_la_fila(qtbot, conn, monkeypatch):
    def _exec_crear(self):
        self.campo_comprobante.setText("x")
        self.spin_importe.setValue(1000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaPropiaITExpert, "exec", _exec_crear)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel._agregar_propia()
    panel.tabla_propias.selectRow(0)

    def _exec_editar(self):
        self.spin_importe.setValue(5000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaPropiaITExpert, "exec", _exec_editar)
    panel._editar_propia()

    assert panel.tabla_propias.item(0, panel._COL_P_IMPORTE).text() == "$ 5.000,00"


def test_eliminar_factura_propia_la_saca_de_la_tabla(qtbot, conn, monkeypatch):
    def _exec_falso(self):
        self.spin_importe.setValue(1000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaPropiaITExpert, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel._agregar_propia()
    panel.tabla_propias.selectRow(0)

    panel._eliminar_propia()

    assert panel.tabla_propias.rowCount() == 0


def test_agregar_factura_tercero_la_suma_a_la_tabla(qtbot, conn, monkeypatch):
    def _exec_falso(self):
        self.campo_fecha.setDate(QDate.fromString("2026-10-31", "yyyy-MM-dd"))
        self.campo_comprobante.setText("00020-00071053")
        self.campo_emisor.setText("DisByte")
        self.spin_total_facturado.setValue(120979.65)
        self.spin_iva.setValue(20538.18)
        self.spin_perc_ib_pcia.setValue(2445.02)
        self.spin_perc_ib_caba.setValue(195.60)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaTerceroITExpert, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))

    panel._agregar_tercero()

    assert panel.tabla_terceros.rowCount() == 1
    assert panel.tabla_terceros.item(0, panel._COL_T_EMISOR).text() == "DisByte"
    assert panel.tabla_terceros.item(0, panel._COL_T_IVA).text() == "$ 20.538,18"
    assert panel.tabla_terceros.item(0, panel._COL_T_COMPROBANTE_SUBIDO).text() == "No"


def test_eliminar_factura_tercero_la_saca_de_la_tabla(qtbot, conn, monkeypatch):
    def _exec_falso(self):
        self.spin_total_facturado.setValue(100)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaTerceroITExpert, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel._agregar_tercero()
    panel.tabla_terceros.selectRow(0)

    panel._eliminar_tercero()

    assert panel.tabla_terceros.rowCount() == 0


def test_resumen_general_se_recalcula_contra_el_modelo_adjuntado(qtbot, conn, monkeypatch):
    """Mismo caso real verificado en `tests/test_rendicion_it_expert.py`
    — acá solo se confirma que la pantalla muestra esos mismos montos."""
    def _exec_propia(self):
        self.spin_importe.setValue(4050000.00)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaPropiaITExpert, "exec", _exec_propia)

    def _exec_tercero(self):
        self.spin_iva.setValue(704820.59)
        self.spin_perc_ib_pcia.setValue(95299.38)
        self.spin_perc_ib_caba.setValue(7900.28)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaTerceroITExpert, "exec", _exec_tercero)

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel._agregar_propia()
    panel._agregar_tercero()

    assert panel._resumen.monto_reintegro_propias == pytest.approx(141750.00)
    assert "949.770,25" in panel.etiqueta_resumen.text()


def test_cambiar_porcentaje_se_persiste_y_recalcula(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert

    panel.spin_porcentaje.setValue(10.0)

    pantalla2 = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla2)
    assert pantalla2.panel_rendicion_it_expert.spin_porcentaje.value() == 10.0


def test_subir_comprobante_marca_la_fila_y_reselecciona(qtbot, conn, monkeypatch, tmp_path):
    def _exec_falso(self):
        self.spin_total_facturado.setValue(100)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaTerceroITExpert, "exec", _exec_falso)
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel._agregar_tercero()
    panel.tabla_terceros.selectRow(0)

    archivo_origen = tmp_path / "comprobante.pdf"
    archivo_origen.write_bytes(b"%PDF-1.4 fake")
    monkeypatch.setattr(
        "app.gui.pantallas.facturacion_mensual.QFileDialog.getOpenFileName",
        staticmethod(lambda *a, **k: (str(archivo_origen), "")),
    )

    panel._subir_comprobante()

    assert panel.tabla_terceros.item(0, panel._COL_T_COMPROBANTE_SUBIDO).text() == "Sí"
    assert len(panel.tabla_terceros.selectionModel().selectedRows()) == 1


def test_exportar_pdf_sin_carpeta_base_avisa_sin_romper(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert

    panel._exportar_pdf()  # no debe lanzar ninguna excepción


def test_exportar_pdf_genera_el_archivo(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))

    panel._exportar_pdf()

    archivos = list(tmp_path.rglob("*.pdf"))
    assert len(archivos) == 1
    assert archivos[0].name == "2026-11 - Rendición IT Expert SRL.pdf"


def test_cambiar_periodo_recarga_las_tablas_de_ese_periodo(qtbot, conn, monkeypatch):
    """El combo solo ofrece Actual/Anterior (no un período arbitrario) —
    se agrega una factura al período anterior (índice 1, el default) y
    se confirma que al pasar al período actual (índice 0, un período
    distinto por definición) la tabla recarga vacía."""
    def _exec_falso(self):
        self.spin_importe.setValue(1000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaPropiaITExpert, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    assert panel.combo_periodo.currentIndex() == 1  # "Período anterior", default
    panel._agregar_propia()
    assert panel.tabla_propias.rowCount() == 1

    panel.combo_periodo.setCurrentIndex(0)  # "Período actual" — siempre distinto del anterior

    assert panel.tabla_propias.rowCount() == 0


def test_showevent_refresca_sin_tocar_el_periodo(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))

    panel.showEvent(None)

    assert panel.combo_periodo.currentData() == "2026-11"


def test_dialogo_factura_propia_nueva_default_emisor_marcelo_y_fecha_fin_de_mes(qtbot, conn):
    dialogo = _DialogoFacturaPropiaITExpert(conn, "2026-11")
    qtbot.addWidget(dialogo)
    assert dialogo.combo_emisor.currentText() == "Marcelo Díaz"
    assert dialogo.campo_fecha.date().toString("yyyy-MM-dd") == "2026-11-30"


def test_dialogo_factura_propia_elegir_modelo_precarga_el_texto_resuelto(qtbot, conn):
    dialogo = _DialogoFacturaPropiaITExpert(conn, "2026-11")
    qtbot.addWidget(dialogo)

    dialogo.combo_modelo_concepto.setCurrentText("Modelo 1: adelanto a cuenta (CABA)")

    assert dialogo.texto_concepto.toPlainText() == (
        "Servicios informáticos prestados por período 11-2026, adelanto a cuenta liquidación final ( CABA )."
    )


def test_dialogo_factura_propia_modelo_usa_el_texto_personalizado_desde_textos_del_sistema(qtbot, conn):
    """Pedido explícito de la clienta: "Todos los textos prefijados que
    estamos trabajando en estas solapas... que el operador los pueda
    editar"."""
    from app.negocio.plantillas_texto import guardar_texto_personalizado

    guardar_texto_personalizado(
        conn, "it_expert_concepto_modelo_1", "Modelo personalizado para el período {mm-yyyy}."
    )
    dialogo = _DialogoFacturaPropiaITExpert(conn, "2026-11")
    qtbot.addWidget(dialogo)

    dialogo.combo_modelo_concepto.setCurrentText("Modelo 1: adelanto a cuenta (CABA)")

    assert dialogo.texto_concepto.toPlainText() == "Modelo personalizado para el período 11-2026."


def test_dialogo_factura_tercero_nueva_default_fecha_primer_dia_del_periodo(qtbot, conn):
    dialogo = _DialogoFacturaTerceroITExpert(conn, "2026-11")
    qtbot.addWidget(dialogo)
    assert dialogo.campo_fecha.date().toString("yyyy-MM-dd") == "2026-11-01"


def test_dialogo_factura_tercero_editar_precarga_el_detalle(qtbot, conn):
    conn.execute(
        "INSERT INTO FacturaTerceroITExpert (Periodo, Fecha, Comprobante, Emisor, Detalle) "
        "VALUES ('2026-11', '2026-11-05', 'x', 'DisByte', 'Insumos de oficina')"
    )
    conn.commit()
    factura = conn.execute("SELECT * FROM FacturaTerceroITExpert").fetchone()

    dialogo = _DialogoFacturaTerceroITExpert(conn, "2026-11", factura=factura)
    qtbot.addWidget(dialogo)

    assert dialogo.campo_detalle.text() == "Insumos de oficina"


def test_agregar_factura_tercero_guarda_el_detalle_y_lo_muestra_en_la_tabla(qtbot, conn, monkeypatch):
    def _exec_falso(self):
        self.campo_emisor.setText("DisByte")
        self.campo_detalle.setText("Insumos de oficina")
        self.spin_total_facturado.setValue(100)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaTerceroITExpert, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert

    panel._agregar_tercero()

    assert panel.tabla_terceros.item(0, panel._COL_T_DETALLE).text() == "Insumos de oficina"


def test_subir_comprobante_tercero_usa_periodo_detalle_y_emisor_en_el_nombre(qtbot, conn, monkeypatch, tmp_path):
    def _exec_falso(self):
        self.campo_emisor.setText("DisByte")
        self.campo_detalle.setText("Insumos de oficina")
        self.spin_total_facturado.setValue(100)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaTerceroITExpert, "exec", _exec_falso)
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))
    panel._agregar_tercero()
    panel.tabla_terceros.selectRow(0)

    archivo_origen = tmp_path / "comprobante.pdf"
    archivo_origen.write_bytes(b"%PDF-1.4 fake")
    monkeypatch.setattr(
        "app.gui.pantallas.facturacion_mensual.QFileDialog.getOpenFileName",
        staticmethod(lambda *a, **k: (str(archivo_origen), "")),
    )

    panel._subir_comprobante()

    archivos = list(tmp_path.rglob("*.pdf"))
    assert [a.name for a in archivos] == ["2026-11 - Insumos de oficina - DisByte.pdf"]


def test_preview_muestra_miniatura_de_un_pdf_subido(qtbot, conn, monkeypatch, tmp_path):
    """Pedido explícito de la clienta: "En el cuadro de previsualización
    no estoy pudiendo ver el contenido de un PDF que subí a modo
    prueba, chequear." — reproduce el bug con un PDF REAL (no un stub
    de bytes inválidos, que nunca hubiera ejercitado la rama de PyMuPDF)
    y confirma que ahora sí carga una miniatura."""
    from reportlab.pdfgen import canvas

    def _exec_falso(self):
        self.campo_emisor.setText("DisByte")
        self.spin_total_facturado.setValue(100)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoFacturaTerceroITExpert, "exec", _exec_falso)
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.commit()

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_rendicion_it_expert
    panel._agregar_tercero()
    panel.tabla_terceros.selectRow(0)

    archivo_origen = tmp_path / "comprobante_real.pdf"
    lienzo = canvas.Canvas(str(archivo_origen))
    lienzo.drawString(100, 100, "comprobante de prueba")
    lienzo.save()
    monkeypatch.setattr(
        "app.gui.pantallas.facturacion_mensual.QFileDialog.getOpenFileName",
        staticmethod(lambda *a, **k: (str(archivo_origen), "")),
    )

    panel._subir_comprobante()

    assert not panel.etiqueta_preview.pixmap().isNull()
