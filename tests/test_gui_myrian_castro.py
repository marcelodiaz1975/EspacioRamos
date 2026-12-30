import pytest
from PySide6.QtWidgets import QLabel, QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.facturacion_mensual import PantallaFacturacionMensual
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


def _armar_consultorio_myrian(conn):
    id_localidad = obtener_repositorio(conn, "Localidad").crear(Localidad="CABA")
    id_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Imperio", Domicilio="Av. Siempreviva 123", IdLocalidad=id_localidad,
    )
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='EP "K"')
    # ValorHoraRegularActual igual a Anterior (no hay ningún aumento
    # registrado en este fixture): mismo criterio que `test_facturacion_
    # myrian_castro.py::_armar_consultorio_myrian` — sin esto, el
    # cuadro informativo (que usa el valor VIGENTE, `Actual` cuando no
    # hay un aumento más nuevo de por medio) leería 0 del default de
    # esquema en vez del valor real del consultorio.
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=4, ValorHoraRegularAnterior=4184.0, ValorHoraRegularActual=4184.0,
    )


def _armar_profesional_myrian(conn):
    return obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Tratamiento="Lic.", NombrePila="Myrian", Apellido="Castro",
        CUIT="27-23594045-6", CondicionFiscal="Responsable Inscripto",
    )


def _reservar_horas_semanales(conn, id_profesional, id_consultorio, *, horas_semanales, periodo="2026-11"):
    """Mismo helper que `tests/test_facturacion_myrian_castro.py` — un
    solo bloque alcanza para que `obtener_porcentaje_descuento` dé el
    tramo esperado del esquema sembrado por defecto."""
    anio, mes = (int(p) for p in periodo.split("-"))
    vigencia_inicio = f"{anio:04d}-{mes:02d}-01"
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, DiaSemana="Viernes",
        HoraInicio=8, HoraFin=8 + horas_semanales, VigenciaInicio=vigencia_inicio, FechaCarga=vigencia_inicio,
    )


def test_pantalla_tiene_a_myrian_castro_como_tercer_solapa(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    assert [pantalla.pestanas.tabText(i) for i in range(pantalla.pestanas.count())][:3] == [
        "Facturas para emitir", "Transferencias recibidas", "Myrian Castro",
    ]


def test_profesional_por_defecto_es_r54_myrian_castro(qtbot, conn):
    """Pedido explícito de la clienta: "Por defecto queda R54 Myrian
    Castro como profesional seleccionada"."""
    id_r54 = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", IdCodigo="R54", Tratamiento="Lic.", NombrePila="Myrian", Apellido="Castro",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    assert panel.combo_profesional.currentData() == id_r54


def test_etiqueta_multiplicador_concepto1_es_cantidad_de_horas_por_dia(qtbot, conn):
    """Pedido explícito de la clienta: "Agregame otro cuadro que diga
    cantidad de horas por día a facturar... por defecto 12" — ya existía
    como "Multiplicador del primer concepto" (mismo campo, mismo
    default), solo cambia la etiqueta visible."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    assert panel.spin_multiplicador_concepto1.value() == 12
    etiquetas = {label.text() for label in panel.findChildren(QLabel)}
    assert "Cantidad de horas por día a facturar" in etiquetas
    assert "Multiplicador del primer concepto" not in etiquetas
    assert not any("% de descuento" in texto for texto in etiquetas)


def test_periodo_por_defecto_es_el_anterior(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    assert panel.combo_periodo.currentData() == periodo_anterior(periodo_actual(conn))


def test_configuracion_guardada_se_recarga_al_reconstruir_la_pantalla(qtbot, conn):
    """Pedido explícito de la clienta: las variables de la fórmula
    ("checks") tienen que poder setearse y quedar guardadas."""
    id_profesional = _armar_profesional_myrian(conn)
    id_consultorio = _armar_consultorio_myrian(conn)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_consultorio.setCurrentIndex(panel.combo_consultorio.findData(id_consultorio))
    panel.combo_dia_semana.setCurrentText("Martes")
    panel.spin_valor_hora_factura.setValue(1500)
    panel.combo_cuenta_receptora.setCurrentText("Marcelo - CA Banco Hipotecario")
    panel._guardar_configuracion()

    pantalla2 = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla2)
    panel2 = pantalla2.panel_myrian_castro
    assert panel2.combo_profesional.currentData() == id_profesional
    assert panel2.combo_consultorio.currentData() == id_consultorio
    assert panel2.combo_dia_semana.currentText() == "Martes"
    assert panel2.spin_valor_hora_factura.value() == 1500
    assert panel2.combo_cuenta_receptora.currentText() == "Marcelo - CA Banco Hipotecario"


def test_calcular_completa_los_campos_de_concepto_e_importe(qtbot, conn):
    """Caso testigo real (ver CLAUDE.md): R54 Myrian Castro, 38hs
    semanales reservadas (18% de descuento, mismo tramo del esquema del
    PDF real de la clienta) — `monto_liquidado_periodo` ya no lee
    `LiquidacionEmitida.MontoGenerado` directo, se arma a partir de
    `Profesional.SaldoCuentaAnterior`."""
    id_profesional = _armar_profesional_myrian(conn)
    id_consultorio = _armar_consultorio_myrian(conn)
    _reservar_horas_semanales(conn, id_profesional, id_consultorio, horas_semanales=38)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaAnterior=642688.56)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_consultorio.setCurrentIndex(panel.combo_consultorio.findData(id_consultorio))
    panel.spin_valor_hora_factura.setValue(1000)
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))

    panel._calcular()

    assert panel.spin_importe_concepto1.value() == 60000
    assert "Av. Siempreviva 123" in panel.texto_concepto1.toPlainText()
    assert panel.spin_importe_concepto2.value() == pytest.approx(642688.56 - 60000)
    assert "saldo restante" in panel.texto_concepto2.toPlainText()
    assert "68617.60" in panel.texto_cuadro_informativo.toPlainText()


def test_cambiar_periodo_no_pisa_lo_ya_editado(qtbot, conn):
    """Pedido explícito de la clienta: "Quiero tener la opción de
    cambiar de período manteniendo lo editado en esta solapa"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    panel.texto_concepto1.setPlainText("Un texto editado a mano")
    panel.spin_importe_concepto1.setValue(99999)

    panel.combo_periodo.setCurrentIndex(0)  # cambia a "Período actual"

    assert panel.texto_concepto1.toPlainText() == "Un texto editado a mano"
    assert panel.spin_importe_concepto1.value() == 99999


def test_generar_facturas_crea_los_dos_registros_en_facturas_para_emitir(qtbot, conn):
    id_profesional = _armar_profesional_myrian(conn)
    guardar_cuenta = "Marcelo - CA Banco Hipotecario"
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_cuenta_receptora.setCurrentText(guardar_cuenta)
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))
    panel.spin_importe_concepto1.setValue(60000)
    panel.spin_importe_concepto2.setValue(582688.56)

    panel._generar_facturas()

    filas = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(filas) == 2
    importes = sorted(f["Importe"] for f in filas)
    assert importes == [60000, 582688.56]
    assert all(f["TitularCuentaReceptora"] == guardar_cuenta for f in filas)

    # Reflejado en "Facturas para emitir" con el mismo tratamiento que
    # cualquier otro ítem manual.
    panel_facturas = pantalla.panel_listado_periodo
    # "Facturas para emitir" ya arranca en "Período anterior" por
    # defecto (mismo pedido de la clienta que esta misma solapa) — si
    # "2026-11" ya es ese default, `setCurrentIndex` al mismo índice no
    # dispara `currentIndexChanged`, así que se refresca explícito.
    panel_facturas.combo_periodo.setCurrentIndex(panel_facturas.combo_periodo.findData("2026-11"))
    panel_facturas.actualizar()
    nombres = {f.nombre_completo for f in panel_facturas._filas}
    assert nombres == {"Lic. Myrian Castro"}


def test_generar_facturas_sin_profesional_avisa_sin_romper(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro

    panel._generar_facturas()  # no debe lanzar ninguna excepción

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").listar() == []


def test_generar_facturas_error_inesperado_muestra_cartel_critico(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "Toco el botón y no hace nada,
    ni cartel alerta ni pasa los dos conceptos a la otra solapa" — un
    error que no sea `ValueError` (los únicos que ya avisaban con
    "warning") tiene que mostrarse igual, nunca quedar en silencio."""
    import app.gui.pantallas.facturacion_mensual as modulo

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    monkeypatch.setattr(modulo, "generar_facturas", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    llamadas = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: llamadas.append(a)))

    panel._generar_facturas()

    assert len(llamadas) == 1
    assert "boom" in llamadas[0][-1]


def test_boton_copiar_concepto1_copia_al_portapapeles(qtbot, conn, monkeypatch):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    panel.texto_concepto1.setPlainText("Texto de prueba del concepto 1")

    copiado = {}
    from PySide6.QtGui import QGuiApplication
    monkeypatch.setattr(QGuiApplication.clipboard(), "setText", lambda texto: copiado.setdefault("texto", texto))
    panel.boton_copiar_concepto1.click()

    assert copiado["texto"] == "Texto de prueba del concepto 1"


def test_combo_profesional_se_refresca_al_reingresar_a_la_solapa(qtbot, conn):
    """Mismo bug/fix ya establecido en el resto del sistema (Placas,
    Facturación mensual "Transferencias recibidas"): un Profesional
    nuevo cargado desde otra pantalla tiene que aparecer acá sin
    reiniciar el sistema entero."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_myrian_castro
    cantidad_inicial = panel.combo_profesional.count()

    id_nuevo = _armar_profesional_myrian(conn)
    panel.showEvent(None)

    assert panel.combo_profesional.count() == cantidad_inicial + 1
    assert panel.combo_profesional.findData(id_nuevo) >= 0
