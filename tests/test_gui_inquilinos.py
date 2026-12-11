import pytest
from PySide6.QtWidgets import QDialog, QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.facturacion_mensual import PantallaFacturacionMensual, _DialogoConfiguracionInquilino
from app.negocio.dias import periodo_actual, periodo_anterior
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


def _armar_inmueble_venezuela(conn):
    id_localidad = obtener_repositorio(conn, "Localidad").crear(Localidad="CABA")
    return obtener_repositorio(conn, "InmueblePersonal").crear(
        TipoInmueble="Local comercial", Direccion="Venezuela 2796", IdLocalidad=id_localidad,
    )


def _armar_inquilino_guanco(conn):
    return obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Guanco Leonardo Nicolás", Categoria="Inquilinos", CUIT="20-33607864-5",
        CondicionFiscal="Responsable Inscripto", Relacion="Inquilino",
    )


def test_pantalla_tiene_a_inquilinos_como_cuarta_solapa(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    assert [pantalla.pestanas.tabText(i) for i in range(pantalla.pestanas.count())][:4] == [
        "Facturas para emitir", "Transferencias recibidas", "Myrian Castro", "Inquilinos",
    ]


def test_periodo_por_defecto_es_el_anterior(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    assert panel.combo_periodo.currentData() == periodo_anterior(periodo_actual(conn))


def test_tabla_vacia_deshabilita_editar_y_dar_de_baja(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    assert panel.tabla.rowCount() == 0
    assert not panel.boton_editar.isEnabled()
    assert not panel.boton_dar_de_baja.isEnabled()


def test_botones_y_columna_dicen_inmueble_no_local(qtbot, conn):
    """Pedido explícito de la clienta: "Donde dice en los botones 'local'
    poner 'inmueble', ya que el día de mañana podría llegar a alquilar
    otra cosa que no sea un local, como por ejemplo una vivienda"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    assert panel.boton_agregar.text() == "Agregar inmueble"
    assert panel.boton_editar.text() == "Editar inmueble"
    assert panel.boton_dar_de_baja.text() == "Dar de baja inmueble"
    etiquetas = [
        panel.tabla.horizontalHeaderItem(i).text() for i in range(panel.tabla.columnCount())
    ]
    assert etiquetas[0] == "Inmueble"
    assert "Local" not in etiquetas


def test_agregar_local_precarga_el_concepto_por_defecto_en_el_dialogo(qtbot, conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoConfiguracionInquilino(conn)
    dialogo.combo_inmueble.setCurrentIndex(dialogo.combo_inmueble.findData(id_inmueble))
    assert dialogo.texto_concepto.toPlainText() == (
        "Locación de inmueble de la calle Venezuela 2796, CABA, período {mm-yyyy}"
    )


def test_agregar_local_crea_la_fila_en_la_tabla(qtbot, conn, monkeypatch):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_inquilino = _armar_inquilino_guanco(conn)

    def _exec_falso(self):
        self.combo_inmueble.setCurrentIndex(self.combo_inmueble.findData(id_inmueble))
        self.combo_inquilino.setCurrentIndex(self.combo_inquilino.findData(id_inquilino))
        self.spin_importe.setValue(150000)
        self.combo_cuenta_receptora.setCurrentText("Marcelo")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoConfiguracionInquilino, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos

    panel._agregar_local()

    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, panel._COL_LOCAL).text() == "Venezuela 2796"
    assert panel.tabla.item(0, panel._COL_INQUILINO).text() == "Guanco Leonardo Nicolás"
    assert panel.tabla.item(0, panel._COL_CUENTA).text() == "Marcelo"
    assert panel.tabla.item(0, panel._COL_ACTIVO).text() == "Sí"


def test_editar_local_actualiza_la_fila_existente(qtbot, conn, monkeypatch):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_inquilino = _armar_inquilino_guanco(conn)

    def _exec_crear(self):
        self.combo_inmueble.setCurrentIndex(self.combo_inmueble.findData(id_inmueble))
        self.combo_inquilino.setCurrentIndex(self.combo_inquilino.findData(id_inquilino))
        self.spin_importe.setValue(150000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoConfiguracionInquilino, "exec", _exec_crear)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    panel._agregar_local()
    panel.tabla.selectRow(0)

    def _exec_editar(self):
        self.spin_importe.setValue(175000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoConfiguracionInquilino, "exec", _exec_editar)
    panel._editar_local()

    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, panel._COL_IMPORTE).text() == "$ 175.000,00"


def test_dar_de_baja_local_lo_deja_inactivo_pero_sigue_en_la_tabla(qtbot, conn, monkeypatch):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_inquilino = _armar_inquilino_guanco(conn)

    def _exec_crear(self):
        self.combo_inmueble.setCurrentIndex(self.combo_inmueble.findData(id_inmueble))
        self.combo_inquilino.setCurrentIndex(self.combo_inquilino.findData(id_inquilino))
        self.spin_importe.setValue(150000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoConfiguracionInquilino, "exec", _exec_crear)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    panel._agregar_local()
    panel.tabla.selectRow(0)

    panel._dar_de_baja_local()

    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, panel._COL_ACTIVO).text() == "No"
    assert not panel.boton_dar_de_baja.isEnabled()


def test_generar_facturas_crea_un_registro_por_local_en_facturas_para_emitir(qtbot, conn, monkeypatch):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_inquilino = _armar_inquilino_guanco(conn)

    def _exec_falso(self):
        self.combo_inmueble.setCurrentIndex(self.combo_inmueble.findData(id_inmueble))
        self.combo_inquilino.setCurrentIndex(self.combo_inquilino.findData(id_inquilino))
        self.spin_importe.setValue(150000)
        self.combo_cuenta_receptora.setCurrentText("Marcelo")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoConfiguracionInquilino, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    panel._agregar_local()
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))

    panel._generar_facturas()

    filas = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(filas) == 1
    assert filas[0]["NombreCompleto"] == "Guanco Leonardo Nicolás"
    assert filas[0]["Importe"] == 150000

    panel_facturas = pantalla.panel_listado_periodo
    # "Facturas para emitir" ya arranca en "Período anterior" por
    # defecto — si "2026-11" ya es ese default, `setCurrentIndex` al
    # mismo índice no dispara `currentIndexChanged`, así que se
    # refresca explícito.
    panel_facturas.combo_periodo.setCurrentIndex(panel_facturas.combo_periodo.findData("2026-11"))
    panel_facturas.actualizar()
    nombres = {f.nombre_completo for f in panel_facturas._filas}
    assert nombres == {"Guanco Leonardo Nicolás"}


def test_generar_facturas_sin_inquilino_vinculado_avisa_sin_romper(qtbot, conn, monkeypatch):
    id_inmueble = _armar_inmueble_venezuela(conn)

    def _exec_sin_inquilino(self):
        self.combo_inmueble.setCurrentIndex(self.combo_inmueble.findData(id_inmueble))
        self.spin_importe.setValue(100000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoConfiguracionInquilino, "exec", _exec_sin_inquilino)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    panel._agregar_local()

    panel._generar_facturas()  # no debe lanzar ninguna excepción

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").listar() == []


def test_generar_facturas_error_inesperado_muestra_cartel_critico(qtbot, conn, monkeypatch):
    """Mismo criterio que "Myrian Castro" — ver ahí la cita de la
    clienta sobre el botón que "no hace nada, ni cartel alerta"."""
    import app.gui.pantallas.facturacion_mensual as modulo

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    monkeypatch.setattr(
        modulo, "generar_facturas_inquilinos", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    llamadas = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: llamadas.append(a)))

    panel._generar_facturas()

    assert len(llamadas) == 1
    assert "boom" in llamadas[0][-1]


def test_cambiar_periodo_actualiza_el_concepto_resuelto_en_la_tabla(qtbot, conn, monkeypatch):
    id_inmueble = _armar_inmueble_venezuela(conn)

    def _exec_falso(self):
        self.combo_inmueble.setCurrentIndex(self.combo_inmueble.findData(id_inmueble))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoConfiguracionInquilino, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    panel._agregar_local()

    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))
    assert "período 11-2026" in panel.tabla.item(0, panel._COL_CONCEPTO).text()

    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-12"))
    assert "período 12-2026" in panel.tabla.item(0, panel._COL_CONCEPTO).text()


def test_showevent_refresca_la_tabla_sin_tocar_el_periodo(qtbot, conn, monkeypatch):
    """Mismo criterio ya establecido en el resto del sistema (Myrian
    Castro, Placas, Transferencias recibidas): reingresar a la solapa
    refresca lo que pudo haber cambiado desde otra pantalla, sin
    resetear ningún filtro/selección propio."""
    id_inmueble = _armar_inmueble_venezuela(conn)

    def _exec_falso(self):
        self.combo_inmueble.setCurrentIndex(self.combo_inmueble.findData(id_inmueble))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoConfiguracionInquilino, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_inquilinos
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))

    panel._agregar_local()  # agregado directo en la base, la tabla en memoria todavía no lo sabe
    panel.showEvent(None)

    assert panel.tabla.rowCount() == 1
    assert panel.combo_periodo.currentData() == "2026-11"


def test_tabla_tiene_alto_fijo_de_cinco_filas_sin_tapar_generar_facturas(qtbot, conn):
    """Pedido explícito de la clienta en esta ronda: "Reducí el alto de
    la tabla de manera que el botón 'Generar facturas' se vea dentro de
    la pantalla sin necesidad de escrolear" — reemplaza al triplicado
    literal de una ronda anterior (que dejaba el botón fuera de
    pantalla) por un alto fijo de 5 filas (`_alto_para_filas`, mismo
    mecanismo que Llaves/Reservas/IT Expert)."""
    from app.gui.pantallas.llaves import _alto_para_filas

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    tabla = pantalla.panel_inquilinos.tabla
    assert tabla.height() == _alto_para_filas(tabla, 5)
