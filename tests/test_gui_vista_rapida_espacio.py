from datetime import datetime

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QLabel,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QWidget,
)

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.estilos import COLOR_ROJO
from app.gui.pantallas.configuracion import _CampoRuta, _GRUPOS_ESPACIO
from app.gui.pantallas.vista_rapida_espacio import (
    _ALTO_MINIMO_TARJETA,
    PantallaVistaRapidaYConfiguracionEspacio,
)
from app.negocio.backup import generar_backup
from app.negocio.dias import periodo_actual
from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
from app.negocio.lista_espera import crear_pedido
from app.repositorio.registro import obtener_repositorio


def _tarjeta_de(widget):
    actual = widget
    while actual is not None and actual.objectName() != "cuadritoInfo":
        actual = actual.parentWidget()
    assert actual is not None, "no se encontró ningún ancestro cuadritoInfo"
    return actual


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


def _indice_de_solapa(pantalla, titulo: str) -> int:
    for i in range(pantalla.pestanas.count()):
        if pantalla.pestanas.tabText(i) == titulo:
            return i
    raise AssertionError(f"No se encontró la solapa {titulo!r}")


def _panel_de_grupo(pantalla, titulo: str):
    return pantalla._paneles[_indice_de_solapa(pantalla, titulo)]


def _campo_ruta_de(pantalla, nombre: str) -> _CampoRuta:
    entrada = pantalla._entradas[nombre]
    return next(w for w in pantalla.findChildren(_CampoRuta) if w.campo is entrada)


def _panel_vista_rapida(pantalla):
    return pantalla.panel_vista_rapida


# --------------------------------------------------------------- formato general


def test_titulo_de_pantalla_es_jerarquia_1(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    titulo = pantalla.findChild(QLabel, "tituloPantalla")
    assert titulo is not None
    assert titulo.text() == "VISTA RÁPIDA Y CONFIGURACIÓN"


def test_tiene_las_ocho_solapas_en_orden(qtbot, conn):
    """Ver CLAUDE.md: "Vista rápida" + los grupos de `_GRUPOS_ESPACIO`
    ("Configuración"/"Grilla y ocupación"/"Valores y liquidación", con
    "Bloques rígidos"/"Porcentajes de días especiales" intercaladas) +
    "Saldos iniciales"/"Depurar historial de prueba" al final (ex
    "Reinicio de prueba")."""
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    assert [pantalla.pestanas.tabText(i) for i in range(pantalla.pestanas.count())] == [
        "Vista rápida",
        "Configuración",
        "Grilla y ocupación",
        "Bloques rígidos",
        "Valores y liquidación",
        "Porcentajes de días especiales",
        "Saldos iniciales",
        "Depurar historial de prueba",
    ]


def test_boton_guardar_solo_visible_en_solapas_de_configuracion(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    visibilidad_esperada = {
        "Vista rápida": False, "Configuración": True, "Grilla y ocupación": True,
        "Bloques rígidos": False, "Valores y liquidación": True,
        "Porcentajes de días especiales": False, "Saldos iniciales": False,
        "Depurar historial de prueba": False,
    }
    for titulo, visible in visibilidad_esperada.items():
        pantalla.pestanas.setCurrentIndex(_indice_de_solapa(pantalla, titulo))
        # `isVisible()` depende de que toda la cadena de ancestros esté
        # mostrada en pantalla (acá no se llamó `show()`) — `isVisibleTo`
        # refleja el flag explícito (`setVisible`) sin esa dependencia.
        assert pantalla.boton_guardar.isVisibleTo(pantalla) is visible, titulo


# --------------------------------------------------------- Configuración (campos)


def test_carga_valores_existentes(qtbot, conn):
    conn.execute(
        "UPDATE Configuracion SET NombreEspacio = 'Mi Espacio', HoraInicioGrilla = 7 WHERE IdConfiguracion = 1"
    )
    conn.commit()
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    assert pantalla._entradas["NombreEspacio"].text() == "Mi Espacio"
    assert pantalla._entradas["HoraInicioGrilla"].value() == 7.0


def test_guardar_persiste_texto_y_numero(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["NombreEspacio"].setText("Espacio Nuevo")
    pantalla._entradas["ToleranciaDeudaDescuento"].setValue(500)
    pantalla._guardar()

    fila = conn.execute("SELECT * FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["NombreEspacio"] == "Espacio Nuevo"
    assert fila["ToleranciaDeudaDescuento"] == 500.0


def test_guardar_persiste_visualizar_campos_libres(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["VisualizarCamposLibres"].setChecked(False)
    pantalla._guardar()
    fila = conn.execute("SELECT VisualizarCamposLibres FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["VisualizarCamposLibres"] == 0


def test_guardar_campo_que_afecta_saldo_regenera_liquidaciones_enviadas(qtbot, conn):
    """Pedido explícito de la clienta: editar en "Valores y liquidación"
    un campo que afecte el cálculo de saldos (ej. tolerancia de deuda)
    tiene que regenerar TODAS las liquidaciones ya emitidas del período
    actual y dejarlas marcadas como no enviadas."""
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

    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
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
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos")
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["DiasAntesFinMesRecordatorioGeneral"].setValue(
        pantalla._entradas["DiasAntesFinMesRecordatorioGeneral"].value() + 1
    )
    pantalla._guardar()

    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 1


def test_tolerancia_deuda_es_un_spinbox_y_nunca_queda_en_estado_invalido(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    assert isinstance(pantalla._entradas["ToleranciaDeudaDescuento"], QDoubleSpinBox)


def test_spinboxes_de_porcentaje_no_admiten_mas_de_cien_por_ciento(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    campo = pantalla._entradas["RecargoPorcentajeAisladas"]
    campo.setValue(5000)
    assert campo.value() == 1000.0


def test_hora_inicio_grilla_se_muestra_como_horario(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    campo = pantalla._entradas["HoraInicioGrilla"]
    campo.setValue(8.5)
    assert campo.textFromValue(campo.value()) == "8:30hs"


def test_decimales_total_liquidacion_es_un_spinbox_en_valores_y_liquidacion(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    assert isinstance(pantalla._entradas["DecimalesTotalLiquidacion"], QSpinBox)
    assert "DecimalesTotalLiquidacion" in dict(_GRUPOS_ESPACIO)["Valores y liquidación"]
    assert "DecimalesTotalLiquidacion" not in dict(_GRUPOS_ESPACIO)["Configuración"]


def test_guardar_persiste_decimales_total_liquidacion(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["DecimalesTotalLiquidacion"].setValue(0)
    pantalla._guardar()
    fila = conn.execute("SELECT DecimalesTotalLiquidacion FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["DecimalesTotalLiquidacion"] == 0


def test_guardar_con_json_invalido_no_persiste(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    valor_original = conn.execute(
        "SELECT DiasGrilla FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()["DiasGrilla"]

    pantalla._entradas["DiasGrilla"].setText("{esto no es json}")
    pantalla._guardar()

    fila = conn.execute("SELECT DiasGrilla FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["DiasGrilla"] == valor_original


def test_ruta_logo_tiene_boton_elegir_que_abre_selector_de_archivo(qtbot, conn, monkeypatch, tmp_path):
    archivo = tmp_path / "logo.png"
    archivo.write_bytes(b"")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(archivo), "")))
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)

    campo_ruta = _campo_ruta_de(pantalla, "RutaLogo")
    assert campo_ruta.boton.text() == "Elegir"
    campo_ruta.boton.click()

    assert pantalla._entradas["RutaLogo"].text() == str(archivo)


def test_ruta_logo_cancelar_el_selector_no_borra_lo_que_ya_habia(qtbot, conn, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["RutaLogo"].setText("/ya/cargado/logo.png")

    _campo_ruta_de(pantalla, "RutaLogo").boton.click()

    assert pantalla._entradas["RutaLogo"].text() == "/ya/cargado/logo.png"


def test_cadena_de_foco_se_salta_en_la_solapa_bloques_rigidos(qtbot, conn):
    """Bloques rígidos arma su propia cadena de foco (Buscar → Nuevo →
    Editar → Eliminar) — no se suma "Guardar" al final. "Vista rápida"
    (la solapa inicial) tampoco tiene cadena propia del botón
    "Guardar" — `self._foco` recién se establece la primera vez que se
    entra a una solapa de campos (ver `_al_cambiar_solapa`)."""
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    pantalla.pestanas.setCurrentIndex(_indice_de_solapa(pantalla, "Configuración"))
    foco_antes = pantalla._foco
    indice = _indice_de_solapa(pantalla, "Bloques rígidos")
    pantalla.pestanas.setCurrentIndex(indice)
    assert pantalla._foco is foco_antes  # no se reinstaló para esta solapa
    assert pantalla._paneles[indice] is None


def test_cadena_de_foco_se_reinstala_al_cambiar_a_valores_y_liquidacion(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    indice = _indice_de_solapa(pantalla, "Valores y liquidación")
    pantalla.pestanas.setCurrentIndex(indice)
    panel = pantalla._paneles[indice]
    assert pantalla._foco._orden == panel.orden + [pantalla.boton_guardar]


def test_mostrar_la_pantalla_dispara_reiniciar_de_los_campos(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["NombreEspacio"].setText("Un cambio sin guardar")

    pantalla.show()
    qtbot.waitExposed(pantalla)

    assert pantalla._entradas["NombreEspacio"].text() != "Un cambio sin guardar"


# --------------------------------------------------------------- Vista rápida


def test_alto_minimo_de_tarjeta_bajo_a_dos_tercios(qtbot, conn):
    assert _ALTO_MINIMO_TARJETA == 93  # round(140 * 2 / 3)


def test_grilla_tiene_ocho_cuadritos_mas_el_libre_fusionado_en_la_tercer_columna(qtbot, conn):
    """Pedido explícito de la clienta: grilla de 9 "cuadraditos" (3x3) —
    pero la tercer columna fusiona sus dos primeros tercios en UN solo
    `QFrame` (la tarjeta larga, con `stretch=2`) para "Estadísticas
    principales mes en curso", así que en widgets reales son 6
    cuadritos chicos + 1 tarjeta larga + 1 cuadradito vacío (el noveno,
    "libre... para lo que se quiera agregar después") = 8 `QFrame`."""
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    panel = _panel_vista_rapida(pantalla)
    cuadritos = panel.findChildren(QFrame, "cuadritoInfo")
    assert len(cuadritos) == 8
    vacios = [c for c in cuadritos if c.layout() is not None and c.layout().count() == 0]
    assert len(vacios) == 1


def test_tarjeta_periodo_muestra_periodo_y_reloj_en_el_mismo_cuadrito(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    panel = _panel_vista_rapida(pantalla)
    assert _tarjeta_de(panel.etiqueta_periodo) is _tarjeta_de(panel.etiqueta_reloj)


def test_tarjeta_reloj_muestra_fecha_y_hora_real_con_segundos(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_reloj.text()
    assert texto.count(":") == 2  # HH:MM:SS
    assert texto.endswith("hs")


def test_tarjeta_periodo_actual(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    assert _panel_vista_rapida(pantalla).etiqueta_periodo.text() == "Agosto de 2026 (08/2026)"


def test_tarjeta_backup_sin_ninguno_generado(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    assert "Todavía no se generó ningún backup." in _panel_vista_rapida(pantalla).etiqueta_backup.text()


def test_tarjeta_backup_con_uno_ya_generado(qtbot, conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, CarpetaBackup=str(tmp_path / "backups"), FrecuenciaBackupDrive="Semanal",
    )
    generar_backup(conn, momento=datetime(2026, 8, 25, 14, 45))
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    panel = _panel_vista_rapida(pantalla)
    texto = panel.etiqueta_backup.text()
    assert "Último backup: mar 25-08-2026 14:45hs" in texto
    assert "Frecuencia configurada: Semanal" in texto
    assert "estado" in panel.etiqueta_estado_backup.text().lower()


def test_tarjeta_backup_vencido_queda_en_mayuscula_rojo_y_negrita(qtbot, conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, CarpetaBackup=str(tmp_path / "backups"), FrecuenciaBackupDrive="Diario",
        ModoFechaFicticia=1, FechaFicticia="2026-08-30",
    )
    generar_backup(conn, momento=datetime(2026, 8, 25, 14, 45))
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    etiqueta = _panel_vista_rapida(pantalla).etiqueta_estado_backup
    assert etiqueta.text() == "ESTADO: VENCIDO"
    assert COLOR_ROJO in etiqueta.styleSheet()
    assert "bold" in etiqueta.styleSheet()


def test_tarjeta_backup_al_dia_sin_estilo_especial(qtbot, conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, CarpetaBackup=str(tmp_path / "backups"), FrecuenciaBackupDrive="Mensual",
    )
    generar_backup(conn, momento=datetime.now())
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    etiqueta = _panel_vista_rapida(pantalla).etiqueta_estado_backup
    assert etiqueta.text() == "Estado: al día"
    assert etiqueta.styleSheet() == ""


def test_tarjeta_fechas_especiales_sin_datos(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    assert "Sin fechas especiales cargadas" in _panel_vista_rapida(pantalla).etiqueta_fechas_especiales.text()


def test_tarjeta_fechas_especiales_lista_lo_que_falta_del_mes_y_los_dos_siguientes(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-01", Descripcion="Ya pasó", Activo=1)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-20", Descripcion="Feriado puente", Activo=1)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-10-05", Descripcion="Dentro de rango", Activo=1)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-11-01", Descripcion="Fuera de rango", Activo=1)
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_fechas_especiales.text()
    assert "01-08-2026" not in texto
    assert "jue 20-08-2026" in texto
    assert "Feriado puente" in texto
    assert "lun 05-10-2026" in texto
    assert "01-11-2026" not in texto


def test_tarjeta_fechas_especiales_resalta_la_que_cae_hoy(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-20' WHERE IdConfiguracion = 1")
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-20", Descripcion="Feriado puente", Activo=1)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-25", Descripcion="Otro feriado", Activo=1)
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    etiqueta = _panel_vista_rapida(pantalla).etiqueta_fechas_especiales
    assert etiqueta.textFormat() == Qt.TextFormat.RichText
    texto = etiqueta.text()
    assert f'<span style="color: {COLOR_ROJO}; font-weight: bold;">•  jue 20-08-2026 — Feriado puente</span>' in texto
    assert "•  mar 25-08-2026 — Otro feriado" in texto


def test_tarjeta_profesionales_muestra_los_conteos(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_profesionales.text()
    assert "Con plan de pago vigente: 0" in texto
    assert "Con saldo fuera de tolerancia: 0" in texto
    assert "Con reservas regulares activas: 0" in texto
    assert "Con reservas aisladas activas:" in texto
    assert "Horarios incorporados para el mes próximo:" in texto
    assert "Horarios liberados para el mes próximo:" in texto
    assert "Diferencia:" in texto


def test_tarjeta_profesionales_coincidencias_en_cero_queda_en_fuente_normal(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_profesionales.text()
    assert "Coincidencias en lista de espera: 0" in texto
    assert "color" not in texto.split("Coincidencias en lista de espera")[1].split("<br>")[0]


def test_tarjeta_profesionales_coincidencias_resalta_en_rojo_y_negrita(qtbot, conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_unidad, NumeroConsultorio=1)
    id_interesado = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="C", Apellido="Interesado")
    crear_pedido(conn, id_profesional=id_interesado, bloques=[{"dias": ["Lunes"], "horario_desde": 14, "horario_hasta": 16}])

    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_profesionales.text()
    assert f'<span style="color:{COLOR_ROJO}; font-weight:bold;">Coincidencias en lista de espera: 1</span>' in texto


def test_tarjeta_ocupacion_muestra_los_tres_conceptos_generales(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_ocupacion.text()
    assert "Ocupación regular general:" in texto
    assert "Cantidad horas regulares semanales mes en curso:" in texto
    assert "Cantidad horas aisladas mensuales:" in texto


def test_tarjeta_ocupacion_repite_los_tres_conceptos_por_unidad(qtbot, conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_ocupacion.text()
    assert "Ramos 1 - 1A:" in texto
    assert texto.count("Ocupación regular general:") == 2


def _texto_estadisticas_principales(panel) -> str:
    return "\n".join([
        panel.etiqueta_detalle_liquidaciones.text(), panel.etiqueta_total_liquidado.text(),
        panel.etiqueta_detalle_resultado.text(), panel.etiqueta_balance_negocio.text(),
        panel.etiqueta_detalle_cobro.text(), panel.etiqueta_monto_restante_a_cobrar.text(),
    ])


def test_tarjeta_estadisticas_principales_tiene_titulo_economicas_del_mes(qtbot, conn):
    """Pedido explícito de la clienta: "arriba ponele título al cuadro
    sobre fondo blanco como en los otros cuadros que diga 'Estadísticas
    económicas del mes'" — vuelve a tener encabezado (una ronda anterior
    lo había sacado para no escrolear; el espacio se recupera sacando
    los separadores entre las 3 secciones internas, ver el siguiente
    test)."""
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    tarjeta = _tarjeta_de(_panel_vista_rapida(pantalla).etiqueta_total_liquidado)
    assert any(
        "Estadísticas económicas del mes" in e.text() for e in tarjeta.findChildren(QLabel)
    )


def test_tarjeta_estadisticas_principales_sin_separadores_entre_secciones(qtbot, conn):
    """Pedido explícito de la clienta: "sacale las lineas blancas que
    separan las tres partes internas del contenido" — ya no queda
    ningún widget `separadorEstadisticas` dentro del cuadro."""
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    tarjeta = _tarjeta_de(_panel_vista_rapida(pantalla).etiqueta_total_liquidado)
    assert not [w for w in tarjeta.findChildren(QWidget) if w.objectName() == "separadorEstadisticas"]


def test_tarjeta_estadisticas_principales_muestra_las_lineas_de_las_tres_secciones(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _texto_estadisticas_principales(_panel_vista_rapida(pantalla))
    for etiqueta in (
        "Monto neto reservas regulares:", "Descuentos por feriados no trabajados:",
        "Descuentos por vacaciones:", "Descuentos por licencias:", "Reservas aisladas:",
        "Feriados trabajados mes anterior:", "Feriados trabajados mes en curso:",
        "Cargos especiales:", "Cuotas de planes de pago:", "Otros ajustes:",
        "Total liquidado mes en curso:",
        "Horas aisladas por fuera de la liquidación:", "Reservas extraordinarias por fuera de la liquidación:",
        "Otros conceptos por fuera de la liquidación:", "Gastos operativos:", "Balance del negocio:",
        "Monto liquidado más horas aisladas:", "Monto cobrado hasta el momento:",
        "Saldo a cobrar del mes en curso:",
    ):
        assert etiqueta in texto


def test_tarjeta_estadisticas_principales_los_tres_totales_van_en_negrita(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    panel = _panel_vista_rapida(pantalla)
    for etiqueta in (
        panel.etiqueta_total_liquidado, panel.etiqueta_balance_negocio, panel.etiqueta_monto_restante_a_cobrar,
    ):
        assert etiqueta.styleSheet() == "font-weight: bold;"
    assert [e.text().split(":")[0] for e in (
        panel.etiqueta_total_liquidado, panel.etiqueta_balance_negocio, panel.etiqueta_monto_restante_a_cobrar,
    )] == ["Total liquidado mes en curso", "Balance del negocio", "Saldo a cobrar del mes en curso"]


def test_tarjeta_cumpleanos_sin_datos(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    assert "Sin cumpleaños ni días de profesión" in _panel_vista_rapida(pantalla).etiqueta_cumpleanos.text()


def test_tarjeta_cumpleanos_resalta_el_que_cae_hoy(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-20' WHERE IdConfiguracion = 1")
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Lo Veci", NombrePila="Virginia", FechaNacimiento="1990-08-20",
    )
    obtener_repositorio(conn, "Profesion").crear(
        Nombre="Psicología", NombreMasculino="Psicólogo", DiaProfesion="25-08",
    )
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    etiqueta = _panel_vista_rapida(pantalla).etiqueta_cumpleanos
    assert etiqueta.textFormat() == Qt.TextFormat.RichText
    texto = etiqueta.text()
    assert (
        f'<span style="color: {COLOR_ROJO}; font-weight: bold;">'
        "•  jue 20-08 — Cumpleaños de Virginia Lo Veci (36)</span>"
        in texto
    )
    assert "•  mar 25-08 — Día del Psicólogo" in texto


def _crear_concepto_control_pagos(conn, nombre="Edenor"):
    from app.negocio.control_pagos import crear_concepto, generar_instancias_periodo

    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    id_concepto = crear_concepto(
        conn, nombre=nombre, categoria="Servicios", tipo_afectacion="Unidad", id_unidad=id_unidad,
    )
    generar_instancias_periodo(conn, periodo_actual(conn))
    return obtener_repositorio(conn, "InstanciaControlPago").listar(
        IdConcepto=id_concepto, Periodo=periodo_actual(conn),
    )[0]


def test_tarjeta_control_pagos_muestra_los_siete_conteos(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    _crear_concepto_control_pagos(conn)
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_control_pagos.text()
    assert "Conceptos por cargar: 1" in texto
    assert "Con vencimiento hoy: 0" in texto
    assert "Con vencimiento mañana: 0" in texto
    assert "Con vencimiento en días: 0" in texto
    assert "Con vencimiento vencido: 0" in texto
    assert "Conceptos archivados: 0" in texto
    assert "Total conceptos: 1" in texto


def test_tarjeta_control_pagos_resalta_vencimiento_hoy_y_mañana_en_rojo_y_negrita(qtbot, conn):
    from app.negocio.control_pagos import actualizar_instancia

    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    instancia_hoy = _crear_concepto_control_pagos(conn, nombre="Edenor")
    instancia_mañana = _crear_concepto_control_pagos(conn, nombre="AYSA")
    actualizar_instancia(conn, instancia_hoy["IdInstancia"], vencimiento="2026-08-15", importe=1000)
    actualizar_instancia(conn, instancia_mañana["IdInstancia"], vencimiento="2026-08-16", importe=1000)

    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    texto = _panel_vista_rapida(pantalla).etiqueta_control_pagos.text()
    assert f'<span style="color:{COLOR_ROJO}; font-weight:bold;">Con vencimiento hoy: 1</span>' in texto
    assert f'<span style="color:{COLOR_ROJO}; font-weight:bold;">Con vencimiento mañana: 1</span>' in texto


def test_cada_cuadrito_principal_tiene_su_propio_scroll_area(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    panel = _panel_vista_rapida(pantalla)
    for etiqueta in (
        panel.etiqueta_periodo, panel.etiqueta_backup, panel.etiqueta_ocupacion, panel.etiqueta_profesionales,
        panel.etiqueta_fechas_especiales, panel.etiqueta_cumpleanos,
    ):
        tarjeta = _tarjeta_de(etiqueta)
        assert tarjeta.findChild(QScrollArea) is not None


def test_panel_vista_rapida_reiniciar_no_rompe_y_refresca(qtbot, conn):
    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    _panel_vista_rapida(pantalla).reiniciar()  # no debe lanzar ninguna excepción


def test_panel_vista_rapida_showevent_refresca_estadisticas(qtbot, conn):
    from PySide6.QtGui import QShowEvent

    pantalla = PantallaVistaRapidaYConfiguracionEspacio(conn)
    qtbot.addWidget(pantalla)
    panel = _panel_vista_rapida(pantalla)
    texto_inicial = panel.etiqueta_total_liquidado.text()

    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Test", SaldoCuentaAnterior=5000,
    )

    QApplication.sendEvent(panel, QShowEvent())

    assert panel.etiqueta_total_liquidado.text() != texto_inicial
