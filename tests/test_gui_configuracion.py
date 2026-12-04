import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QLabel,
    QMessageBox,
    QSpinBox,
    QTabWidget,
    QWidget,
)

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.estilos import hoja_estilos
from app.gui.main_window import Seccion, VentanaPrincipal
from app.gui.pantallas.configuracion import (
    _CAMPOS_BOOLEANOS,
    _CAMPOS_ESPECIALES,
    _CAMPOS_FECHA,
    _CAMPOS_NUMERICOS,
    _CAMPOS_TEXTO,
    _GRUPOS,
    _CampoRuta,
    ConfiguracionGeneral,
)
from app.negocio.dias import periodo_actual
from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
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


def _indice_de_solapa(pantalla, titulo: str) -> int:
    """La solapa "Bloques rígidos" (reordenamiento de formularios) se
    intercala entre las de `_GRUPOS`, así que el índice de una solapa por
    título ya no coincide 1 a 1 con su posición en `_GRUPOS` — se busca
    por el texto real de la pestaña."""
    for i in range(pantalla.pestanas.count()):
        if pantalla.pestanas.tabText(i) == titulo:
            return i
    raise AssertionError(f"No se encontró la solapa {titulo!r}")


def _panel_de_grupo(pantalla, titulo: str):
    return pantalla._paneles[_indice_de_solapa(pantalla, titulo)]


def test_carga_valores_existentes(qtbot, conn):
    conn.execute("UPDATE Configuracion SET NombreEspacio = 'Mi Espacio', HoraInicioGrilla = 7 WHERE IdConfiguracion = 1")
    conn.commit()
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert pantalla._entradas["NombreEspacio"].text() == "Mi Espacio"
    assert pantalla._entradas["HoraInicioGrilla"].value() == 7.0


def test_guardar_persiste_texto_y_numero(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["NombreEspacio"].setText("Espacio Nuevo")
    pantalla._entradas["ToleranciaDeudaDescuento"].setValue(500)
    pantalla._guardar()

    fila = conn.execute("SELECT * FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["NombreEspacio"] == "Espacio Nuevo"
    assert fila["ToleranciaDeudaDescuento"] == 500.0


def test_guardar_campo_que_afecta_saldo_regenera_liquidaciones_enviadas(qtbot, conn):
    """Pedido explícito de la clienta: editar en "Valores y liquidación"
    un campo que afecte el cálculo de saldos (ej. tolerancia de deuda)
    tiene que regenerar TODAS las liquidaciones ya emitidas del período
    actual y dejarlas marcadas como no enviadas — mismo criterio que
    Fechas especiales para su propio disparador equivalente."""
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,))
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraRegularActual) VALUES (?, 1, 1000)",
        (id_unidad,),
    )
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos")
    conn.execute(
        "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, VigenciaInicio) "
        "VALUES (?, ?, 'Lunes', 9, 12, '2020-01-01')",
        (id_profesional, id_consultorio),
    )
    conn.commit()

    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["ToleranciaDeudaDescuento"].setValue(
        pantalla._entradas["ToleranciaDeudaDescuento"].value() + 500
    )
    pantalla._guardar()

    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 2
    ultima = max(emisiones, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"


def test_guardar_campo_que_no_afecta_saldo_no_regenera_liquidaciones(qtbot, conn):
    """Contraparte del test anterior: un campo de "Valores y liquidación"
    que NO entra en el cálculo de ningún saldo (ej. la cadencia de un
    recordatorio) no tiene que disparar ninguna regeneración."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos")
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["DiasAntesFinMesRecordatorioGeneral"].setValue(
        pantalla._entradas["DiasAntesFinMesRecordatorioGeneral"].value() + 1
    )
    pantalla._guardar()

    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 1


def test_guardar_persiste_booleano(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["ModoFechaFicticia"].setChecked(True)
    pantalla._guardar()
    fila = conn.execute("SELECT ModoFechaFicticia FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["ModoFechaFicticia"] == 1


def test_guardar_ruta_logo_y_decimales(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["RutaLogo"].setText("/tmp/logo.png")
    pantalla._entradas["CantidadDecimales"].setValue(0)
    pantalla._guardar()

    fila = conn.execute("SELECT RutaLogo, CantidadDecimales FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["RutaLogo"] == "/tmp/logo.png"
    assert fila["CantidadDecimales"] == 0.0


def test_guardar_persiste_modo_oscuro(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["ModoOscuro"].setChecked(True)
    pantalla._guardar()
    fila = conn.execute("SELECT ModoOscuro FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["ModoOscuro"] == 1


def test_guardar_persiste_visualizar_campos_libres(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["VisualizarCamposLibres"].setChecked(False)
    pantalla._guardar()
    fila = conn.execute("SELECT VisualizarCamposLibres FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["VisualizarCamposLibres"] == 0


def test_guardar_modo_oscuro_aplica_el_tema_sin_reiniciar(qtbot, conn):
    """Al guardar desde la pantalla embebida en la ventana principal, el
    cambio se ve enseguida (mismo criterio que la barra de fecha
    ficticia) — no hace falta cambiar de sección para que se note."""
    ventana = VentanaPrincipal(conn, [Seccion("Configuración", lambda c: ConfiguracionGeneral(c), categoria="Principal")])
    qtbot.addWidget(ventana)
    assert ventana.styleSheet() == hoja_estilos(False)

    pantalla = ventana._pila.widget(1)  # 0 es `_pantalla_inicial`
    pantalla._entradas["ModoOscuro"].setChecked(True)
    pantalla._guardar()

    assert ventana.styleSheet() == hoja_estilos(True)


def test_tolerancia_deuda_es_un_spinbox_y_nunca_queda_en_estado_invalido(qtbot, conn):
    """Antes era un QLineEdit de texto libre que había que parsear a
    mano; ahora es un QDoubleSpinBox, así que ya no existe la posibilidad
    de tipear "no es un número" — Qt ni siquiera lo deja escribir."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert isinstance(pantalla._entradas["ToleranciaDeudaDescuento"], QDoubleSpinBox)


def test_spinboxes_de_porcentaje_no_admiten_mas_de_cien_por_ciento(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    campo = pantalla._entradas["RecargoPorcentajeAisladas"]
    campo.setValue(5000)
    assert campo.value() == 1000.0


def test_hora_inicio_grilla_se_muestra_como_horario(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    campo = pantalla._entradas["HoraInicioGrilla"]
    campo.setValue(8.5)
    assert campo.textFromValue(campo.value()) == "8:30hs"


def test_cantidad_decimales_es_un_spinbox_entero(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert isinstance(pantalla._entradas["CantidadDecimales"], QSpinBox)


def test_decimales_total_liquidacion_es_un_spinbox_en_valores_y_liquidacion(qtbot, conn):
    """Distinto de CantidadDecimales (en la solapa "General"): el
    redondeo del total de la liquidación vive en "Valores y liquidación",
    junto al resto de los parámetros que afectan ese cálculo."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert isinstance(pantalla._entradas["DecimalesTotalLiquidacion"], QSpinBox)
    assert "DecimalesTotalLiquidacion" in dict(_GRUPOS)["Valores y liquidación"]
    assert "DecimalesTotalLiquidacion" not in dict(_GRUPOS)["General"]


def test_guardar_persiste_decimales_total_liquidacion(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["DecimalesTotalLiquidacion"].setValue(0)
    pantalla._guardar()
    fila = conn.execute("SELECT DecimalesTotalLiquidacion FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["DecimalesTotalLiquidacion"] == 0


def test_fecha_ficticia_es_un_selector_de_calendario(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    campo = pantalla._entradas["FechaFicticia"]
    assert isinstance(campo, QDateEdit)
    assert campo.calendarPopup()


def test_fecha_ficticia_null_en_la_base_carga_la_fecha_de_hoy(qtbot, conn):
    conn.execute("UPDATE Configuracion SET FechaFicticia = NULL WHERE IdConfiguracion = 1")
    conn.commit()
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert pantalla._entradas["FechaFicticia"].date() == QDate.currentDate()


def test_guardar_con_fecha_ficticia_persiste_en_formato_iso(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["FechaFicticia"].setDate(QDate(2026, 9, 15))
    pantalla._guardar()
    fila = conn.execute("SELECT FechaFicticia FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["FechaFicticia"] == "2026-09-15"


def _campo_ruta_de(pantalla: ConfiguracionGeneral, nombre: str) -> _CampoRuta:
    entrada = pantalla._entradas[nombre]
    return next(w for w in pantalla.findChildren(_CampoRuta) if w.campo is entrada)


def test_ruta_logo_tiene_boton_elegir_que_abre_selector_de_archivo(qtbot, conn, monkeypatch, tmp_path):
    archivo = tmp_path / "logo.png"
    archivo.write_bytes(b"")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(archivo), "")))
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)

    campo_ruta = _campo_ruta_de(pantalla, "RutaLogo")
    assert campo_ruta.boton.text() == "Elegir"
    campo_ruta.boton.click()

    assert pantalla._entradas["RutaLogo"].text() == str(archivo)


def test_ruta_logo_cancelar_el_selector_no_borra_lo_que_ya_habia(qtbot, conn, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["RutaLogo"].setText("/ya/cargado/logo.png")

    _campo_ruta_de(pantalla, "RutaLogo").boton.click()

    assert pantalla._entradas["RutaLogo"].text() == "/ya/cargado/logo.png"


def test_carpeta_base_archivos_tiene_boton_elegir_que_abre_selector_de_carpeta(qtbot, conn, monkeypatch, tmp_path):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path)))
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)

    _campo_ruta_de(pantalla, "CarpetaBaseArchivos").boton.click()

    assert pantalla._entradas["CarpetaBaseArchivos"].text() == str(tmp_path)


def test_sonido_error_tiene_boton_elegir_que_abre_selector_de_archivo(qtbot, conn, monkeypatch, tmp_path):
    """Pedido explícito de la clienta: "si se puede el sonido de alerta
    por proceso exitoso, por error, etc... subirlo desde el mismo
    sistema" — mismo mecanismo de "Elegir" que RutaLogo, uno por tipo
    de alerta (Éxito/Error/Advertencia/Confirmación)."""
    archivo = tmp_path / "error.wav"
    archivo.write_bytes(b"")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(archivo), "")))
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)

    campo_ruta = _campo_ruta_de(pantalla, "SonidoError")
    assert campo_ruta.boton.text() == "Elegir"
    campo_ruta.boton.click()

    assert pantalla._entradas["SonidoError"].text() == str(archivo)


def test_guardar_persiste_los_cuatro_sonidos_de_alerta(qtbot, conn, tmp_path):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    campos = {
        "SonidoExito": tmp_path / "exito.wav", "SonidoError": tmp_path / "error.wav",
        "SonidoAdvertencia": tmp_path / "advertencia.wav", "SonidoConfirmacion": tmp_path / "confirmacion.wav",
    }
    for nombre, archivo in campos.items():
        pantalla._entradas[nombre].setText(str(archivo))
    pantalla._guardar()

    fila = conn.execute(
        "SELECT SonidoExito, SonidoError, SonidoAdvertencia, SonidoConfirmacion FROM Configuracion "
        "WHERE IdConfiguracion = 1"
    ).fetchone()
    for nombre, archivo in campos.items():
        assert fila[nombre] == str(archivo)


def test_guardar_persiste_el_check_de_mantener_sonido_por_defecto(qtbot, conn):
    """Pedido explícito de la clienta ("Sonido de sistema"): un check por
    tipo para elegir si, además del sonido propio, se mantiene también
    el sonido por defecto — mismo mecanismo genérico de `_CAMPOS_
    BOOLEANOS`, sin lógica propia de esta pantalla."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["SonidoExitoMantenerDefault"].setChecked(True)
    pantalla._guardar()

    fila = conn.execute(
        "SELECT SonidoExitoMantenerDefault, SonidoErrorMantenerDefault FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    assert fila["SonidoExitoMantenerDefault"] == 1
    assert fila["SonidoErrorMantenerDefault"] == 0


def test_guardar_con_sonidos_vacios_persiste_null(qtbot, conn):
    """Volver a dejar un campo de sonido vacío vuelve a ese tipo al
    default (ver `app.gui.widgets.sonidos`), mismo criterio que
    cualquier otro campo de texto opcional de esta pantalla."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, SonidoError="/algo/viejo.wav")
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["SonidoError"].setText("")
    pantalla._guardar()

    fila = conn.execute("SELECT SonidoError FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["SonidoError"] is None


def test_guardar_con_json_invalido_no_persiste(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    valor_original = conn.execute(
        "SELECT DiasGrilla FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()["DiasGrilla"]

    pantalla._entradas["DiasGrilla"].setText("{esto no es json}")
    pantalla._guardar()

    fila = conn.execute("SELECT DiasGrilla FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["DiasGrilla"] == valor_original


# --------------------------------------------------------- formato solapa


def test_titulo_de_pantalla_es_jerarquia_1(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    titulo = pantalla.findChild(QLabel, "tituloPantalla")
    assert titulo is not None
    assert titulo.text() == "CONFIGURACIÓN GENERAL"


def test_tiene_formato_solapa_con_las_nueve_pestanas(qtbot, conn):
    """Siete solapas de campos simples (`_GRUPOS`, incluye "Sonidos de
    alerta") + "Bloques rígidos" (reordenamiento de formularios),
    intercalada entre "Grilla y ocupación" y "Valores y liquidación", +
    "Porcentajes de días especiales" (ronda de "Días especiales"),
    intercalada entre "Valores y liquidación" y "Archivos y backup"."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas is not None
    titulos_esperados = []
    for titulo, _campos in _GRUPOS:
        titulos_esperados.append(titulo)
        if titulo == "Grilla y ocupación":
            titulos_esperados.append("Bloques rígidos")
        if titulo == "Valores y liquidación":
            titulos_esperados.append("Porcentajes de días especiales")
    assert [solapas.tabText(i) for i in range(solapas.count())] == titulos_esperados
    assert len(pantalla.findChildren(QWidget, "panelSolapa")) == len(_GRUPOS) + 2


def test_todos_los_campos_estan_agrupados_una_sola_vez(qtbot, conn):
    """Ningún campo se pierde ni queda duplicado al pasar del formulario
    plano a los grupos temáticos — incluye los "campos especiales"
    (ej. Contraseña maestra), que no se guardan como el resto pero
    también tienen que aparecer agrupados una sola vez."""
    todos = {
        nombre
        for nombre, _ in _CAMPOS_TEXTO + _CAMPOS_NUMERICOS + _CAMPOS_BOOLEANOS + _CAMPOS_FECHA + _CAMPOS_ESPECIALES
    }
    agrupados: list[str] = [nombre for _titulo, campos in _GRUPOS for nombre in campos]
    assert sorted(agrupados) == sorted(todos)
    assert len(agrupados) == len(set(agrupados))


def test_cada_solapa_carga_todos_sus_campos(qtbot, conn):
    """Los campos "ruta" suman un control más a la cadena de foco (el
    botón "Elegir"), así que la comprobación es "está en algún lado de
    `orden`", no una correspondencia 1 a 1 por posición. Los "campos
    especiales" (ej. Contraseña maestra) no están en `_entradas` —
    alcanza con que su botón esté en `orden`."""
    nombres_especiales = {nombre for nombre, _ in _CAMPOS_ESPECIALES}
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    for titulo, nombres in _GRUPOS:
        panel = _panel_de_grupo(pantalla, titulo)
        for nombre in nombres:
            if nombre in nombres_especiales:
                continue
            assert pantalla._entradas[nombre] in panel.orden


def test_foco_inicial_queda_en_el_primer_campo_de_la_primera_solapa(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    primer_campo = pantalla._paneles[0].orden[0]
    qtbot.waitUntil(lambda: primer_campo.hasFocus())


def test_cambiar_de_solapa_enfoca_el_primer_campo_de_la_nueva(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    pantalla.pestanas.setCurrentIndex(1)
    primer_campo_grilla = pantalla._paneles[1].orden[0]
    qtbot.waitUntil(lambda: primer_campo_grilla.hasFocus())


def test_cadena_de_foco_de_una_solapa_termina_en_guardar_y_vuelve_al_principio(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    panel = pantalla._paneles[0]
    assert pantalla._foco._orden == panel.orden + [pantalla.boton_guardar]

    pantalla.boton_guardar.setFocus()
    qtbot.waitUntil(lambda: pantalla.boton_guardar.hasFocus())
    pantalla._foco._mover(pantalla.boton_guardar, retroceder=False, seleccionar_todo=False)
    qtbot.waitUntil(lambda: panel.orden[0].hasFocus())


def test_cadena_de_foco_se_reinstala_al_cambiar_de_solapa(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    indice = _indice_de_solapa(pantalla, "Valores y liquidación")
    pantalla.pestanas.setCurrentIndex(indice)
    panel = pantalla._paneles[indice]
    assert pantalla._foco._orden == panel.orden + [pantalla.boton_guardar]


def test_cadena_de_foco_se_salta_en_la_solapa_bloques_rigidos(qtbot, conn):
    """Bloques rígidos arma su propia cadena de foco (Buscar → Nuevo →
    Editar → Eliminar) — no se suma "Guardar" al final, no tiene nada
    que ver con los campos simples que guarda ese botón."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    foco_antes = pantalla._foco
    indice = _indice_de_solapa(pantalla, "Bloques rígidos")
    pantalla.pestanas.setCurrentIndex(indice)
    assert pantalla._foco is foco_antes  # no se reinstaló para esta solapa
    assert pantalla._paneles[indice] is None


# --------------------------------------------------------------- Seguridad


def test_minutos_inactividad_persiste(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["MinutosInactividadBloqueo"].setValue(30)
    pantalla._guardar()
    fila = conn.execute("SELECT MinutosInactividadBloqueo FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["MinutosInactividadBloqueo"] == 30


def test_contrasena_maestra_no_tiene_campo_de_texto_en_entradas(qtbot, conn):
    """No debe poder leerse/editarse como un campo de texto común — solo
    se cambia a través de su propio diálogo."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert "ContrasenaMaestra" not in pantalla._entradas


def test_contrasena_maestra_primera_vez_no_pide_la_anterior_y_persiste(qtbot, conn, monkeypatch):
    from app.gui.pantallas.configuracion import _DialogoContrasenaMaestra
    from app.negocio.seguridad import verificar_contrasena_maestra

    def _fake_exec(self):
        assert not hasattr(self, "campo_actual")  # todavía no hay ninguna, no debería pedirla
        self.campo_nueva.setText("maestra123")
        self.campo_confirmar.setText("maestra123")
        self._validar_y_aceptar()
        return self.result()

    monkeypatch.setattr(_DialogoContrasenaMaestra, "exec", _fake_exec)

    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    panel_seguridad = _panel_de_grupo(pantalla, "Seguridad")
    boton = next(w for w in panel_seguridad.orden if w.text() == "Establecer/cambiar contraseña maestra")
    boton.click()

    assert verificar_contrasena_maestra(conn, "maestra123") is True


def test_contrasena_maestra_ya_establecida_exige_la_anterior(qtbot, conn, monkeypatch):
    from app.gui.pantallas.configuracion import _DialogoContrasenaMaestra
    from app.negocio.seguridad import establecer_contrasena_maestra, verificar_contrasena_maestra

    establecer_contrasena_maestra(conn, "maestra123")

    def _fake_exec_incorrecta(self):
        assert hasattr(self, "campo_actual")
        self.campo_actual.setText("incorrecta")
        self.campo_nueva.setText("nueva456")
        self.campo_confirmar.setText("nueva456")
        self._validar_y_aceptar()
        return self.result()

    monkeypatch.setattr(_DialogoContrasenaMaestra, "exec", _fake_exec_incorrecta)
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    panel_seguridad = _panel_de_grupo(pantalla, "Seguridad")
    boton = next(w for w in panel_seguridad.orden if w.text() == "Establecer/cambiar contraseña maestra")
    boton.click()

    assert verificar_contrasena_maestra(conn, "maestra123") is True  # no cambió

    def _fake_exec_correcta(self):
        self.campo_actual.setText("maestra123")
        self.campo_nueva.setText("nueva456")
        self.campo_confirmar.setText("nueva456")
        self._validar_y_aceptar()
        return self.result()

    monkeypatch.setattr(_DialogoContrasenaMaestra, "exec", _fake_exec_correcta)
    boton.click()

    assert verificar_contrasena_maestra(conn, "nueva456") is True


def test_contrasena_maestra_cancelar_no_cambia_nada(qtbot, conn, monkeypatch):
    from app.gui.pantallas.configuracion import _DialogoContrasenaMaestra
    from app.negocio.seguridad import verificar_contrasena_maestra

    monkeypatch.setattr(_DialogoContrasenaMaestra, "exec", lambda self: QDialog.DialogCode.Rejected)

    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    panel_seguridad = _panel_de_grupo(pantalla, "Seguridad")
    boton = next(w for w in panel_seguridad.orden if w.text() == "Establecer/cambiar contraseña maestra")
    boton.click()

    assert verificar_contrasena_maestra(conn, "cualquiera") is False


def test_dialogo_contrasena_maestra_rechaza_vacia_y_no_coincidente(qtbot, conn):
    from app.gui.pantallas.configuracion import _DialogoContrasenaMaestra
    from app.negocio.seguridad import verificar_contrasena_maestra

    dialogo = _DialogoContrasenaMaestra(conn)
    qtbot.addWidget(dialogo)
    dialogo.campo_nueva.setText("")
    dialogo.campo_confirmar.setText("")
    dialogo._validar_y_aceptar()
    assert dialogo.result() != QDialog.DialogCode.Accepted

    dialogo.campo_nueva.setText("clave1")
    dialogo.campo_confirmar.setText("clave2")
    dialogo._validar_y_aceptar()
    assert dialogo.result() != QDialog.DialogCode.Accepted

    dialogo.campo_nueva.setText("clave1")
    dialogo.campo_confirmar.setText("clave1")
    dialogo._validar_y_aceptar()
    assert dialogo.result() == QDialog.DialogCode.Accepted
    assert verificar_contrasena_maestra(conn, "clave1") is True


def test_spin_moneda_selecciona_todo_el_texto_al_recibir_foco(qtbot):
    """Pedido de la clienta ("en todos los cuadros de texto similares
    del sistema"): mismo mecanismo que `_SpinMonto` de Pagos."""
    from app.gui.pantallas.configuracion import _SpinMoneda

    spin = _SpinMoneda()
    spin.setMaximum(1_000_000)
    spin.setValue(999.5)
    qtbot.addWidget(spin)
    spin.show()
    qtbot.waitExposed(spin)
    spin.setFocus()
    qtbot.waitUntil(lambda: spin.hasFocus())
    qtbot.wait(10)
    assert spin.lineEdit().selectedText() == spin.lineEdit().text()
    assert spin.lineEdit().selectedText() != ""


def test_reiniciar_descarta_cambios_sin_guardar(qtbot, conn):
    """Punto 1.4 (SistemaDF v0.11.2026.10): al volver a entrar a la
    pantalla (o F3) se descarta cualquier campo tocado sin guardar,
    volviendo a leer los valores reales de `Configuracion`."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["NombreEspacio"].setText("Un cambio sin guardar")

    pantalla.reiniciar()

    fila = conn.execute("SELECT NombreEspacio FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert pantalla._entradas["NombreEspacio"].text() == (fila["NombreEspacio"] or "")
    assert pantalla._entradas["NombreEspacio"].text() != "Un cambio sin guardar"


def test_mostrar_la_pantalla_dispara_reiniciar(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["NombreEspacio"].setText("Un cambio sin guardar")

    pantalla.show()
    qtbot.waitExposed(pantalla)

    assert pantalla._entradas["NombreEspacio"].text() != "Un cambio sin guardar"
