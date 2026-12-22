import pytest
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas import novedades as novedades_modulo
from app.gui.pantallas.novedades import (
    PantallaRegistroAusencias,
    _fmt_fecha_dia_abrev,
    _PanelCargosEspeciales,
    _PanelEstadoCuentaCargos,
)
from app.gui.widgets.selector_profesional import _ProxyBusquedaSinAcentos
from app.negocio.ausencias import crear_ausencia
from app.negocio.dias import periodo_actual, sumar_meses
from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
from app.negocio.reservas import crear_reserva_aislada
from app.repositorio.registro import obtener_repositorio


def _fecha(iso: str) -> QDate:
    return QDate.fromString(iso, "yyyy-MM-dd")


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
    # Vacaciones/Ausencias pasan a preguntar con `confirmar_datos_antes_de_
    # crear` (QMessageBox.question) en el camino feliz de "Crear..." —
    # default a "Yes" para no bloquear ningún test existente que no se
    # ocupe de esto puntualmente; los que sí quieren probar "cancelar" lo
    # vuelven a mockear en su propio cuerpo, pisando este default.
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))


def _preparar(conn):
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,))
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraRegularActual) VALUES (?, 1, 1000)",
        (id_unidad,),
    )
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Gómez')")
    id_profesional = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    conn.execute(
        "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, VigenciaInicio) "
        "VALUES (?, ?, 'Lunes', 9, 12, '2020-01-01')",
        (id_profesional, id_consultorio),
    )
    conn.commit()
    return id_profesional


def test_registro_ausencias_tiene_cuatro_solapas_en_el_orden_esperado(qtbot, conn):
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.pestanas.count() == 4
    assert pantalla.pestanas.tabText(0) == "Vacaciones"
    assert pantalla.pestanas.tabText(1) == "Licencias"
    assert pantalla.pestanas.tabText(2) == "Tipos de licencia"
    assert pantalla.pestanas.tabText(3) == "Ausencias por motivos varios"


def test_solapa_tipos_de_licencia_es_un_catalogo_anidado_sin_titulo_propio(qtbot, conn):
    from PySide6.QtWidgets import QLabel

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_tipos_licencia
    assert panel.objectName() == "panelSolapa"
    assert panel.anidado is True
    assert panel.findChild(QLabel, "tituloPantalla") is None
    assert panel.campo_buscar is not None


def test_combos_profesional_son_buscables_por_codigo_o_nombre(qtbot, conn):
    """Confirmado por la clienta: el selector de profesional buscable
    corre en todos los formularios del sistema — Vacaciones, Licencias,
    Ausencias y Cargos especiales incluidos."""
    pantalla_ausencias = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla_ausencias)
    for panel in (
        pantalla_ausencias.panel_vacaciones, pantalla_ausencias.panel_licencias, pantalla_ausencias.panel_ausencias,
    ):
        completador = panel.combo_profesional.completer()
        assert isinstance(completador.model(), _ProxyBusquedaSinAcentos)

    panel_cargos = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel_cargos)
    completador = panel_cargos.combo_profesional.completer()
    assert isinstance(completador.model(), _ProxyBusquedaSinAcentos)


def test_botones_secundarios_de_las_tres_solapas_son_celestes(qtbot, conn):
    """Modificar/Anular quedaban con el gris por defecto del sistema
    operativo; ahora usan "botonSecundario" (celeste, jerarquía 2 de
    botones) como el resto de las pantallas (Llaves, Lista de espera,
    Placas) — mismo alto que el botón principal porque comparte su
    mismo padding en la hoja de estilos."""
    from PySide6.QtWidgets import QPushButton

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)

    textos_secundarios = {
        "Modificar vacaciones", "Anular vacaciones",
        "Modificar licencia", "Anular licencia",
        "Modificar ausencia seleccionada", "Anular ausencia seleccionada",
    }
    botones = pantalla.findChildren(QPushButton)
    encontrados = {b.text() for b in botones if b.objectName() == "botonSecundario" and b.text() in textos_secundarios}
    assert encontrados == textos_secundarios


def test_columna_anio_calendario_de_vacaciones_queda_centrada(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real

    assert panel.tabla.item(0, 1).textAlignment() == Qt.AlignmentFlag.AlignCenter


def test_vacaciones_fechas_desde_hasta_alineadas_a_la_derecha(qtbot, conn):
    """Pedido explícito de la clienta: "contenido de fecha alineado a la
    derecha" — mismo helper (`item_numero`) que ya usan los importes."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real

    assert panel.tabla.item(0, 2).textAlignment() == Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    assert panel.tabla.item(0, 3).textAlignment() == Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def test_vacaciones_orden_por_defecto_anio_desde_hasta_codigo(qtbot, conn):
    """Pedido explícito de la clienta: "que la tabla esté ordenada
    primero por 'Año calendario' de menor a mayor, luego por 'Desde',
    luego por 'Hasta', luego por Código de profesional" — sin ningún
    click en un encabezado. Se arman profesionales con código R1/R2
    (R2 primero en la base, para no confundir el orden de inserción con
    el de código) y vacaciones a propósito fuera de orden."""
    repo_prof = obtener_repositorio(conn, "Profesional")
    id_r2 = repo_prof.crear(CategoriaProfesional="R", Apellido="Dos", IdCodigo="R2")
    id_r1 = repo_prof.crear(CategoriaProfesional="R", Apellido="Uno", IdCodigo="R1")
    repo_vac = obtener_repositorio(conn, "Vacacion")
    # Mismo año/Desde (2027), R2 antes que R1 en la base — tiene que
    # quedar R1 primero en la tabla (código de profesional como último
    # desempate).
    repo_vac.crear(IdProfesional=id_r2, FechaDesde="2027-01-10", FechaHasta="2027-01-15")
    repo_vac.crear(IdProfesional=id_r1, FechaDesde="2027-01-10", FechaHasta="2027-01-20")
    # Mismo año/Desde (2027-01-10) que la de arriba, pero Hasta más
    # próximo (01-15 < 01-20): tiene que quedar antes.
    repo_vac.crear(IdProfesional=id_r1, FechaDesde="2027-01-10", FechaHasta="2027-01-12")
    # Año 2026 (anterior a 2027): tiene que quedar primero de todas,
    # aunque su Desde sea posterior en el calendario (diciembre).
    repo_vac.crear(IdProfesional=id_r1, FechaDesde="2026-12-20", FechaHasta="2026-12-27")
    # Mismo Desde Y Hasta exactos, R2 insertado antes que R1 en la base:
    # con Desde/Hasta empatados, el último desempate (Código de
    # profesional) tiene que poner a R1 antes que R2.
    repo_vac.crear(IdProfesional=id_r2, FechaDesde="2027-03-01", FechaHasta="2027-03-05")
    repo_vac.crear(IdProfesional=id_r1, FechaDesde="2027-03-01", FechaHasta="2027-03-05")

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones

    desde_hasta_codigo = [
        (r["FechaDesde"], r["FechaHasta"], repo_prof.obtener(r["IdProfesional"])["IdCodigo"])
        for r in panel._registros
    ]
    assert desde_hasta_codigo == [
        ("2026-12-20", "2026-12-27", "R1"),
        ("2027-01-10", "2027-01-12", "R1"),
        ("2027-01-10", "2027-01-15", "R2"),
        ("2027-01-10", "2027-01-20", "R1"),
        ("2027-03-01", "2027-03-05", "R1"),
        ("2027-03-01", "2027-03-05", "R2"),
    ]


def test_vacaciones_columnas_desde_hasta_en_adelante_se_estiran_al_ancho_de_la_pantalla(qtbot, conn):
    """Pedido explícito de la clienta: "amplia el ancho de las columnas
    para que se aproveche el ancho de la pantalla" — Desde/Hasta/Valor
    bonificado/Cupo utilizado/Cupo restante quedan en modo Stretch
    (mismo criterio que Registrar pagos/Liquidaciones simuladas),
    Profesional/Año calendario se quedan con su ancho natural."""
    from PySide6.QtWidgets import QHeaderView

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    header = pantalla.panel_vacaciones.tabla.horizontalHeader()
    for columna in (2, 3, 4, 5, 6):
        assert header.sectionResizeMode(columna) == QHeaderView.ResizeMode.Stretch
    for columna in (0, 1):
        assert header.sectionResizeMode(columna) != QHeaderView.ResizeMode.Stretch


def test_vacaciones_grilla_sin_titulo_de_vista_previa(qtbot, conn):
    """Pedido explícito de la clienta: "en la grilla sacar la etiqueta de
    'Grilla operativa'" — antes el `QGroupBox` que envuelve la grilla
    decía "Vista previa: grilla operativa", mismo criterio que Reservas
    regulares (que tampoco tiene título ahí)."""
    from PySide6.QtWidgets import QGroupBox

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    titulos = [g.title() for g in panel.findChildren(QGroupBox)]
    assert "Vista previa: grilla operativa" not in titulos


def test_vacaciones_tabla_queda_fuera_del_scroll_superior(qtbot, conn):
    """Pedido explícito de la clienta: "que la tabla sea escroleable" —
    antes de esta ronda, "Vacaciones tomadas" vivía DENTRO del mismo
    `QScrollArea` que el formulario/grilla, así que escroleaba la
    PÁGINA entera en vez de solo la tabla; ahora `self.tabla` cuelga de
    `panel_vacaciones` directo, sin pasar por ningún `QScrollArea`
    (mismo criterio que Reservas regulares)."""
    from PySide6.QtWidgets import QScrollArea

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    scrolls = panel.findChildren(QScrollArea)
    assert len(scrolls) == 1
    assert scrolls[0].widget() is not None
    assert panel.tabla not in scrolls[0].widget().findChildren(type(panel.tabla))


def test_vacaciones_profesional_y_filtro_de_localidad_arrancan_a_la_misma_altura(qtbot, conn):
    """Pedido explícito de la clienta: "que los elementos de las tres
    columnas arranquen en el pixel 85 como en reservas regulares" —
    "Profesional" (columna 1) y "Filtro de localidad" (columna 2, el
    primer filtro de la grilla) tienen que arrancar a la misma altura."""
    from PySide6.QtWidgets import QLabel

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.show()

    etiqueta_profesional = panel._panel_form_vacaciones.findChildren(QLabel)[0]
    etiqueta_filtro = next(lbl for lbl in panel.grilla.findChildren(QLabel) if lbl.text() == "Filtro de localidad")
    y_profesional = etiqueta_profesional.mapTo(panel, etiqueta_profesional.rect().topLeft()).y()
    y_filtro = etiqueta_filtro.mapTo(panel, etiqueta_filtro.rect().topLeft()).y()

    assert y_profesional == y_filtro


def test_vacaciones_visualizacion_de_la_grilla_queda_fija_en_regulares(qtbot, conn):
    """Pedido explícito de la clienta: "dejá la grilla en esta solapa
    con la visualización fija en 'Reservas regulares'" — mismo
    mecanismo que esa pantalla (`fijar_modo`)."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones

    assert panel.grilla.combo_modo.currentData() == "regular"
    assert panel.grilla.combo_modo.isEnabled() is False


def test_check_ver_historial_vacaciones_existe_a_la_derecha_de_visualizacion(qtbot, conn):
    """Pedido explícito de la clienta: "que haya un check para ver el
    historial completo, el check ubicalo a la derecha del cuadro de
    visualización de arriba de la grilla como está en la solapa de
    'Reservas regulares'" — mismo mecanismo (`agregar_widget_fila_
    controles`) ya usado ahí. Etiqueta unificada en una ronda posterior
    ("Ver reservas anteriores (historial completo)") en todas las
    pantallas con este check."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones

    assert panel.check_ver_historial.text() == "Ver reservas anteriores (historial completo)"
    assert panel.check_ver_historial.isChecked() is False
    assert panel.grilla._fila_controles.indexOf(panel.check_ver_historial) != -1


def test_check_ver_historial_vacaciones_oculta_por_defecto_lo_anterior_al_mes_en_curso(qtbot, conn):
    """Pedido explícito de la clienta: "que solo aparezcan las
    vacaciones que afecten en forma total o parcial al mes en curso o
    posteriores por defecto" — una vacación ya terminada antes de este
    mes queda oculta hasta tildar el check."""
    from app.negocio.vacaciones import crear_vacacion

    id_profesional = _preparar(conn)
    periodo = periodo_actual(conn)
    anio, mes = periodo.split("-")
    crear_vacacion(conn, id_profesional=id_profesional, fecha_desde=f"{anio}-{mes}-01", fecha_hasta=f"{anio}-{mes}-07")
    anio_ant, mes_ant = sumar_meses(periodo, -2).split("-")
    conn.execute(
        "INSERT INTO Vacacion (IdProfesional, FechaDesde, FechaHasta, ValorBonificado) VALUES (?, ?, ?, 0)",
        (id_profesional, f"{anio_ant}-{mes_ant}-01", f"{anio_ant}-{mes_ant}-07"),
    )
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.actualizar()

    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, 1).text() == anio

    panel.check_ver_historial.setChecked(True)
    assert panel.tabla.rowCount() == 2


def test_f3_en_vacaciones_resetea_el_check_ver_historial(qtbot, conn):
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.check_ver_historial.setChecked(True)

    panel.reiniciar()

    assert panel.check_ver_historial.isChecked() is False


def test_vacaciones_solo_azul_oscuro_sin_otros_colores(qtbot, conn):
    """Pedido explícito de la clienta: "que no aparezcan las referencias
    de colores ni los colores en la grilla, el único color que quiero
    que se vea es del azul oscuro, el que marca el profesional
    filtrado" — `activar_filtro_exclusivo_profesional` activado, y la
    leyenda nunca se muestra (no se llama `mostrar_leyenda_colores`)."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones

    assert panel.grilla._filtro_exclusivo_profesional is True
    assert panel.grilla._leyenda_colores.isVisible() is False


def test_vacaciones_sin_cuadro_de_detalle_ni_etiqueta(qtbot, conn):
    """Pedido explícito de la clienta: "el cuadro de detalle y su
    etiqueta en esta solapa eliminalo" — `extraer_detalle` los saca del
    layout de la grilla, y quedan ocultos (no reubicados en ningún otro
    lado de esta pantalla)."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones

    assert panel.grilla.etiqueta_detalle.isVisible() is False
    assert panel.grilla.texto_detalle.isVisible() is False
    assert panel.grilla._layout_grilla.indexOf(panel.grilla.etiqueta_detalle) == -1
    assert panel.grilla._layout_grilla.indexOf(panel.grilla.texto_detalle) == -1


def test_vacaciones_grilla_misma_altura_con_todos_o_un_profesional(qtbot, conn):
    """Pedido explícito de la clienta: "fija la altura de la grilla de
    entrada cuando está seleccionado 'Todos los profesionales' que sea
    lo mismo que cuando elijo a un profesional... quiero que la grilla
    aparezca así de entrada" — la cantidad de filas (horas de
    Configuración) es siempre la misma, elegido o no un profesional
    puntual."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.show()

    assert panel.combo_profesional.currentData() is None  # "Todos los profesionales", default al entrar
    alto_con_todos = panel.grilla.height()

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    assert panel.grilla.height() == alto_con_todos


def test_licencias_fechas_desde_hasta_alineadas_a_la_derecha(qtbot, conn):
    """Replicado de Vacaciones (#54): mismo helper (`item_numero`) para
    Desde/Hasta."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()

    assert panel.tabla.item(0, 2).textAlignment() == Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    assert panel.tabla.item(0, 3).textAlignment() == Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def test_licencias_columnas_tipo_en_adelante_se_estiran_al_ancho_de_la_pantalla(qtbot, conn):
    """Replicado de Vacaciones (#54): Tipo/Desde/Hasta/Bonificación/Valor
    bonificado en modo Stretch, Profesional se queda con su ancho natural."""
    from PySide6.QtWidgets import QHeaderView

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    header = pantalla.panel_licencias.tabla.horizontalHeader()
    for columna in (1, 2, 3, 4, 5):
        assert header.sectionResizeMode(columna) == QHeaderView.ResizeMode.Stretch
    assert header.sectionResizeMode(0) != QHeaderView.ResizeMode.Stretch


def test_licencias_grilla_sin_titulo_de_vista_previa(qtbot, conn):
    """Replicado de Vacaciones (#54)."""
    from PySide6.QtWidgets import QGroupBox

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    titulos = [g.title() for g in panel.findChildren(QGroupBox)]
    assert "Vista previa: grilla operativa" not in titulos


def test_licencias_tabla_queda_fuera_del_scroll_superior(qtbot, conn):
    """Replicado de Vacaciones (#54)."""
    from PySide6.QtWidgets import QScrollArea

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    scrolls = panel.findChildren(QScrollArea)
    assert len(scrolls) == 1
    assert scrolls[0].widget() is not None
    assert panel.tabla not in scrolls[0].widget().findChildren(type(panel.tabla))


def test_licencias_profesional_y_filtro_de_localidad_arrancan_a_la_misma_altura(qtbot, conn):
    """Replicado de Vacaciones (#54)."""
    from PySide6.QtWidgets import QLabel

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.show()

    etiqueta_profesional = panel._panel_form_licencias.findChildren(QLabel)[0]
    etiqueta_filtro = next(lbl for lbl in panel.grilla.findChildren(QLabel) if lbl.text() == "Filtro de localidad")
    y_profesional = etiqueta_profesional.mapTo(panel, etiqueta_profesional.rect().topLeft()).y()
    y_filtro = etiqueta_filtro.mapTo(panel, etiqueta_filtro.rect().topLeft()).y()

    assert y_profesional == y_filtro


def test_licencias_visualizacion_de_la_grilla_queda_fija_en_regulares(qtbot, conn):
    """Replicado de Vacaciones (#54)."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias

    assert panel.grilla.combo_modo.currentData() == "regular"
    assert panel.grilla.combo_modo.isEnabled() is False


def test_check_ver_historial_licencias_existe_a_la_derecha_de_visualizacion(qtbot, conn):
    """Pedido explícito de la clienta, ronda de unificación del check en
    todas las pantallas con grilla: check "Ver reservas anteriores
    (historial completo)" creado en Licencias (antes solo existía en
    Vacaciones/Reservas regulares), mismo mecanismo y misma etiqueta."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias

    assert panel.check_ver_historial.text() == "Ver reservas anteriores (historial completo)"
    assert panel.check_ver_historial.isChecked() is False
    assert panel.grilla._fila_controles.indexOf(panel.check_ver_historial) != -1


def test_check_ver_historial_licencias_oculta_por_defecto_lo_anterior_al_mes_en_curso(qtbot, conn):
    """Mismo criterio que Vacaciones: destildado por defecto, oculta
    cualquier licencia que no afecte al mes en curso o posteriores."""
    from app.negocio.licencias import crear_licencia

    id_profesional = _preparar(conn)
    id_tipo = obtener_repositorio(conn, "TipoLicencia").listar()[0]["IdTipoLicencia"]
    periodo = periodo_actual(conn)
    anio, mes = periodo.split("-")
    crear_licencia(
        conn, id_profesional=id_profesional, id_tipo_licencia=id_tipo,
        fecha_desde=f"{anio}-{mes}-01", fecha_hasta=f"{anio}-{mes}-02",
    )
    anio_ant, mes_ant = sumar_meses(periodo, -2).split("-")
    conn.execute(
        "INSERT INTO Licencia (IdProfesional, IdTipoLicencia, FechaDesde, FechaHasta, ValorBonificado) "
        "VALUES (?, ?, ?, ?, 0)",
        (id_profesional, id_tipo, f"{anio_ant}-{mes_ant}-01", f"{anio_ant}-{mes_ant}-02"),
    )
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.actualizar()

    assert panel.tabla.rowCount() == 1

    panel.check_ver_historial.setChecked(True)
    assert panel.tabla.rowCount() == 2


def test_f3_en_licencias_resetea_el_check_ver_historial(qtbot, conn):
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)

    panel.reiniciar()

    assert panel.check_ver_historial.isChecked() is False


def test_licencias_solo_azul_oscuro_sin_otros_colores(qtbot, conn):
    """Replicado de Vacaciones (#54)."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias

    assert panel.grilla._filtro_exclusivo_profesional is True
    assert panel.grilla._leyenda_colores.isVisible() is False


def test_licencias_sin_cuadro_de_detalle_ni_etiqueta(qtbot, conn):
    """Replicado de Vacaciones (#54)."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias

    assert panel.grilla.etiqueta_detalle.isVisible() is False
    assert panel.grilla.texto_detalle.isVisible() is False
    assert panel.grilla._layout_grilla.indexOf(panel.grilla.etiqueta_detalle) == -1
    assert panel.grilla._layout_grilla.indexOf(panel.grilla.texto_detalle) == -1


def test_licencias_grilla_misma_altura_con_todos_o_un_profesional(qtbot, conn):
    """Replicado de Vacaciones (#54)."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.show()

    assert panel.combo_profesional.currentData() is None
    alto_con_todos = panel.grilla.height()

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    assert panel.grilla.height() == alto_con_todos


def test_ausencias_fechas_desde_hasta_alineadas_a_la_derecha(qtbot, conn):
    """Replicado de Vacaciones (#62): mismo helper (`item_numero`) para
    Desde/Hasta."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    panel.combo_motivo.setEditText("Congreso")
    panel._crear()

    assert panel.tabla.item(0, 1).textAlignment() == Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    assert panel.tabla.item(0, 2).textAlignment() == Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def test_ausencias_columnas_desde_en_adelante_se_estiran_al_ancho_de_la_pantalla(qtbot, conn):
    """Replicado de Vacaciones (#62): Desde/Hasta/Horario/Motivo/Origen en
    modo Stretch, Profesional se queda con su ancho natural."""
    from PySide6.QtWidgets import QHeaderView

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    header = pantalla.panel_ausencias.tabla.horizontalHeader()
    for columna in (1, 2, 3, 4, 5):
        assert header.sectionResizeMode(columna) == QHeaderView.ResizeMode.Stretch
    assert header.sectionResizeMode(0) != QHeaderView.ResizeMode.Stretch


def test_ausencias_grilla_sin_titulo_de_vista_previa(qtbot, conn):
    """Replicado de Vacaciones (#62)."""
    from PySide6.QtWidgets import QGroupBox

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    titulos = [g.title() for g in panel.findChildren(QGroupBox)]
    assert "Vista previa: grilla operativa" not in titulos


def test_ausencias_tabla_queda_fuera_del_scroll_superior(qtbot, conn):
    """Replicado de Vacaciones (#62)."""
    from PySide6.QtWidgets import QScrollArea

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    scrolls = panel.findChildren(QScrollArea)
    assert len(scrolls) == 1
    assert scrolls[0].widget() is not None
    assert panel.tabla not in scrolls[0].widget().findChildren(type(panel.tabla))


def test_ausencias_profesional_y_filtro_de_localidad_arrancan_a_la_misma_altura(qtbot, conn):
    """Replicado de Vacaciones (#62)."""
    from PySide6.QtWidgets import QLabel

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.show()

    etiqueta_profesional = panel._panel_form_ausencias.findChildren(QLabel)[0]
    etiqueta_filtro = next(lbl for lbl in panel.grilla.findChildren(QLabel) if lbl.text() == "Filtro de localidad")
    y_profesional = etiqueta_profesional.mapTo(panel, etiqueta_profesional.rect().topLeft()).y()
    y_filtro = etiqueta_filtro.mapTo(panel, etiqueta_filtro.rect().topLeft()).y()

    assert y_profesional == y_filtro


def test_ausencias_visualizacion_de_la_grilla_queda_fija_en_regulares(qtbot, conn):
    """Replicado de Vacaciones (#62)."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias

    assert panel.grilla.combo_modo.currentData() == "regular"
    assert panel.grilla.combo_modo.isEnabled() is False


def test_check_ver_historial_ausencias_existe_a_la_derecha_de_visualizacion(qtbot, conn):
    """Pedido explícito de la clienta, ronda de unificación del check en
    todas las pantallas con grilla: check "Ver reservas anteriores
    (historial completo)" creado en Ausencias por motivos varios (antes
    solo existía en Vacaciones/Reservas regulares), mismo mecanismo y
    misma etiqueta."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias

    assert panel.check_ver_historial.text() == "Ver reservas anteriores (historial completo)"
    assert panel.check_ver_historial.isChecked() is False
    assert panel.grilla._fila_controles.indexOf(panel.check_ver_historial) != -1


def test_check_ver_historial_ausencias_oculta_por_defecto_lo_anterior_al_mes_en_curso(qtbot, conn):
    """Mismo criterio que Vacaciones/Licencias: destildado por defecto,
    oculta cualquier ausencia que no afecte al mes en curso o
    posteriores."""
    id_profesional = _preparar(conn)
    periodo = periodo_actual(conn)
    anio, mes = periodo.split("-")
    crear_ausencia(
        conn, id_profesional=id_profesional, fecha_desde=f"{anio}-{mes}-01", fecha_hasta=f"{anio}-{mes}-02",
    )
    anio_ant, mes_ant = sumar_meses(periodo, -2).split("-")
    conn.execute(
        "INSERT INTO Ausencia (IdProfesional, FechaDesde, FechaHasta) VALUES (?, ?, ?)",
        (id_profesional, f"{anio_ant}-{mes_ant}-01", f"{anio_ant}-{mes_ant}-02"),
    )
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.actualizar()

    assert panel.tabla.rowCount() == 1

    panel.check_ver_historial.setChecked(True)
    assert panel.tabla.rowCount() == 2


def test_f3_en_ausencias_resetea_el_check_ver_historial(qtbot, conn):
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)

    panel.reiniciar()

    assert panel.check_ver_historial.isChecked() is False


def test_tabla_ausencias_orden_por_defecto_es_por_fecha(qtbot, conn):
    """Pedido explícito de la clienta: "que la tabla de Ausencias por
    motivos varios se ordene por fecha como en reservas aisladas o
    regulares" — antes el orden por defecto era por código de
    profesional primero; ahora es por `FechaDesde` ascendente y, a
    igualdad de fecha, por código de profesional."""
    id_a = _preparar(conn)
    conn.execute("UPDATE Profesional SET IdCodigo = 'R9' WHERE IdProfesional = ?", (id_a,))
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Aaronson", IdCodigo="A1")
    conn.execute(
        "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, VigenciaInicio) "
        "VALUES (?, ?, 'Martes', 9, 12, '2020-01-01')",
        (id_b, id_consultorio),
    )
    conn.commit()
    periodo = periodo_actual(conn)
    anio, mes = periodo.split("-")
    # El profesional con fecha más próxima (código R9, pero antes) tiene
    # que quedar arriba del que tiene la fecha más lejana (código A1,
    # alfabéticamente antes pero con una fecha posterior).
    crear_ausencia(conn, id_profesional=id_a, fecha_desde=f"{anio}-{mes}-01", fecha_hasta=f"{anio}-{mes}-01")
    crear_ausencia(conn, id_profesional=id_b, fecha_desde=f"{anio}-{mes}-10", fecha_hasta=f"{anio}-{mes}-10")

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.actualizar()

    assert panel.tabla.rowCount() == 2
    assert panel.tabla.item(0, 0).text().startswith("R9")
    assert panel.tabla.item(1, 0).text().startswith("A1")


def test_ausencias_solo_azul_oscuro_sin_otros_colores(qtbot, conn):
    """Replicado de Vacaciones (#62). El resalte verde de
    `activar_resalte_ausencias` (feature propia de esta solapa, anterior
    a esta ronda) sigue activo y no es parte de esta aserción: el filtro
    exclusivo solo vacía las celdas de OTROS profesionales, nunca las del
    profesional filtrado (que es justo lo que resalte_ausencias recolorea
    de verde) — ver `test_panel_ausencias_grilla_resalta_verde_donde_hay_
    ausencia`, que sigue pasando sin cambios."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias

    assert panel.grilla._filtro_exclusivo_profesional is True
    assert panel.grilla._leyenda_colores.isVisible() is False


def test_ausencias_sin_cuadro_de_detalle_ni_etiqueta(qtbot, conn):
    """Replicado de Vacaciones (#62)."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias

    assert panel.grilla.etiqueta_detalle.isVisible() is False
    assert panel.grilla.texto_detalle.isVisible() is False
    assert panel.grilla._layout_grilla.indexOf(panel.grilla.etiqueta_detalle) == -1
    assert panel.grilla._layout_grilla.indexOf(panel.grilla.texto_detalle) == -1


def test_ausencias_grilla_misma_altura_con_todos_o_un_profesional(qtbot, conn):
    """Replicado de Vacaciones (#62)."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.show()

    assert panel.combo_profesional.currentData() is None
    alto_con_todos = panel.grilla.height()

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    assert panel.grilla.height() == alto_con_todos


def test_ajustar_columnas_agrega_padding_sobre_el_ancho_natural(qtbot):
    """La clienta pidió más aire en las columnas de las tablas de esta
    pantalla: `_ajustar_columnas` le suma `_PADDING_COLUMNA` al ancho
    que ya calcula `resizeColumnsToContents`, sin igualar las columnas
    entre sí (a diferencia de Placas)."""
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem

    from app.gui.pantallas.novedades import _PADDING_COLUMNA, _ajustar_columnas

    # Columna 1, no la 0: la 0 tiene además un ancho mínimo propio
    # (_ANCHO_COL_PROFESIONAL) que taparía el efecto del padding acá.
    tabla = QTableWidget(1, 2)
    tabla.setItem(0, 0, QTableWidgetItem("Profesional"))
    tabla.setItem(0, 1, QTableWidgetItem("Texto"))
    qtbot.addWidget(tabla)
    tabla.resizeColumnsToContents()
    ancho_natural = tabla.columnWidth(1)

    _ajustar_columnas(tabla)
    assert tabla.columnWidth(1) == ancho_natural + _PADDING_COLUMNA


def test_crear_vacacion_persiste(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 1


def test_crear_vacacion_cancelando_confirmacion_no_persiste(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "Crear vacaciones" pasa a pedir
    confirmación (mismo mecanismo que Reservas) antes de guardar."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 0


def test_crear_vacacion_regenera_liquidacion_enviada(qtbot, conn):
    """DC-08 §4.6: registrar una vacación tiene que regenerar sola la
    liquidación del período en curso si ya estaba Enviada — siempre que
    la vacación afecte de verdad ese período (ver `_rango_afecta_
    periodo_actual`, novedades.py): fechas DENTRO del período actual,
    derivadas de `periodo_actual(conn)` en vez de un literal fijo, para
    no depender de en qué mes real se corra la suite."""
    id_profesional = _preparar(conn)
    periodo = periodo_actual(conn)
    anio, mes = periodo.split("-")
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha(f"{anio}-{mes}-01"))
    panel.campo_hasta.setDate(_fecha(f"{anio}-{mes}-07"))
    panel._crear()

    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 2
    ultima = max(emisiones, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"
    assert panel.tabla.rowCount() == 1


def test_crear_vacacion_de_mes_futuro_no_regenera_liquidacion_del_periodo_actual(qtbot, conn):
    """Bug real reportado por la clienta (caso R49 Yazmin): "Parado en
    diciembre agendé unas vacaciones... para enero, me puso a la
    liquidación en el centro de mensajería como para mandar en
    amarillo. No tendría que haber tocado eso" — una vacación para un
    mes FUTURO no afecta en nada el cálculo del período en curso, así
    que no tiene que regenerar/marcar como no enviada su liquidación ya
    emitida. Mismo escenario que `test_crear_vacacion_regenera_
    liquidacion_enviada`, pero con la vacación en el mes siguiente."""
    id_profesional = _preparar(conn)
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    anio_prox, mes_prox = sumar_meses(periodo, 1).split("-")
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.spin_anio.setValue(int(anio_prox))
    panel.campo_desde.setDate(_fecha(f"{anio_prox}-{mes_prox}-01"))
    panel.campo_hasta.setDate(_fecha(f"{anio_prox}-{mes_prox}-07"))
    panel._crear()

    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 1  # la vacación sí se creó
    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 1  # pero no se regeneró ninguna liquidación nueva
    assert emisiones[0]["EstadoEnvio"] == "Enviada"  # sigue como estaba


def test_crear_licencia_sin_tipo_no_falla(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    panel._crear()  # hay tipos de licencia sembrados por defecto
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1


def test_crear_licencia_regenera_liquidacion_enviada(qtbot, conn):
    """Mismo criterio que Vacaciones (ver `test_crear_vacacion_regenera_
    liquidacion_enviada`): un hueco real detectado al revisar esta
    pantalla — `_crear` nunca llamaba a `regenerar_si_corresponde`.
    Fechas derivadas de `periodo_actual(conn)` (ver comentario de ese
    test) para que de verdad caigan dentro del período en curso."""
    id_profesional = _preparar(conn)
    periodo = periodo_actual(conn)
    anio, mes = periodo.split("-")
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha(f"{anio}-{mes}-01"))
    panel.campo_hasta.setDate(_fecha(f"{anio}-{mes}-03"))
    panel._crear()

    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 2
    ultima = max(emisiones, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"


def test_crear_licencia_de_mes_futuro_no_regenera_liquidacion_del_periodo_actual(qtbot, conn):
    """Mismo criterio que `test_crear_vacacion_de_mes_futuro_no_
    regenera_liquidacion_del_periodo_actual` — la clienta avisó que
    "puede que lo haga con licencias... también"."""
    id_profesional = _preparar(conn)
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    anio_prox, mes_prox = sumar_meses(periodo, 1).split("-")
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha(f"{anio_prox}-{mes_prox}-01"))
    panel.campo_hasta.setDate(_fecha(f"{anio_prox}-{mes_prox}-03"))
    panel._crear()

    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1  # la licencia sí se creó
    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 1
    assert emisiones[0]["EstadoEnvio"] == "Enviada"


def test_crear_ausencia_persiste(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    panel.combo_motivo.setEditText("Congreso")
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 1
    assert panel.tabla.item(0, 3).text() == "Todo el día"
    assert panel.tabla.item(0, 4).text() == "Congreso"


def test_crear_ausencia_muestra_alerta_final_de_exito(qtbot, conn, monkeypatch):
    """Punto #9.1.9, pedido explícito de la clienta al revisar esta
    solapa: faltaba la alerta final de éxito al completar el registro."""
    id_profesional = _preparar(conn)
    textos: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    panel._crear()
    assert any("Ausencia cargada con éxito" in t[2] for t in textos)


def test_crear_vacacion_muestra_alerta_final_de_exito(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: alerta de éxito al completar
    cualquier proceso de las cuatro solapas de "Registro de ausencias" —
    antes acá solo se avisaba si había advertencias de por medio."""
    id_profesional = _preparar(conn)
    textos: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    assert any("Vacación cargada con éxito" in t[2] for t in textos)


def test_anular_vacacion_muestra_alerta_final_de_exito(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.tabla.selectRow(0)

    textos: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    panel._cancelar()
    assert any("Vacación anulada con éxito" in t[2] for t in textos)


def test_crear_licencia_muestra_alerta_final_de_exito(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    textos: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    panel._crear()
    assert any("Licencia cargada con éxito" in t[2] for t in textos)


def test_anular_licencia_muestra_alerta_final_de_exito(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    panel._crear()
    panel.tabla.selectRow(0)

    textos: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    panel._cancelar()
    assert any("Licencia anulada con éxito" in t[2] for t in textos)


def test_anular_ausencia_muestra_alerta_final_de_exito(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    panel._crear()
    panel.tabla.selectRow(0)

    textos: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    panel._cancelar()
    assert any("Ausencia anulada con éxito" in t[2] for t in textos)


def test_crear_ausencia_cancelando_confirmacion_no_persiste(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 0


def test_botones_ausencias_deshabilitados_sin_seleccion(qtbot, conn):
    """Pedido explícito de la clienta: "Modificar ausencia seleccionada"/
    "Anular ausencia seleccionada" quedan deshabilitados hasta que haya
    una fila elegida en la tabla."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    assert not panel.boton_modificar.isEnabled()
    assert not panel.boton_cancelar.isEnabled()

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-03"))
    panel._crear()
    assert not panel.boton_modificar.isEnabled()
    assert not panel.boton_cancelar.isEnabled()

    panel.tabla.selectRow(0)
    assert panel.boton_modificar.isEnabled()
    assert panel.boton_cancelar.isEnabled()


def test_cancelar_vacacion_seleccionada_elimina(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 1

    panel.tabla.selectRow(0)
    panel._cancelar()
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 0


def test_panel_vacaciones_arranca_con_foco_en_profesional(qtbot, conn):
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    qtbot.waitUntil(lambda: pantalla.panel_vacaciones.combo_profesional.hasFocus())


def test_spin_anio_vacaciones_arranca_en_el_anio_actual(qtbot, conn):
    from app.negocio.dias import fecha_actual

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    assert panel.spin_anio.value() == fecha_actual(conn).year
    assert panel.boton_crear.isEnabled() is True

    panel.spin_anio.setValue(panel.spin_anio.value() - 1)
    assert panel.boton_crear.isEnabled() is False

    panel.spin_anio.setValue(panel.spin_anio.value() + 2)
    assert panel.boton_crear.isEnabled() is True


def test_fecha_default_vacaciones_arranca_en_hoy_cuando_el_anio_es_el_actual(qtbot, conn):
    from app.negocio.dias import fecha_actual

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    panel = pantalla.panel_vacaciones
    hoy = fecha_actual(conn)
    assert panel.campo_desde.date().toPython() == hoy
    assert panel.campo_hasta.date().toPython() == hoy


def test_fecha_default_vacaciones_salta_al_1_de_enero_si_se_elige_un_anio_futuro(qtbot, conn):
    """Pedido explícito de la clienta: "si yo estoy parado en diciembre,
    y tengo que cargar vacaciones para 2027, quiero que el selector de
    fecha arranque seteado en el 1/1/27"."""
    from app.negocio.dias import fecha_actual

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    panel = pantalla.panel_vacaciones
    anio_futuro = fecha_actual(conn).year + 1

    panel.spin_anio.setValue(anio_futuro)

    assert panel.campo_desde.date() == QDate(anio_futuro, 1, 1)
    assert panel.campo_hasta.date() == QDate(anio_futuro, 1, 1)


def test_fecha_default_vacaciones_vuelve_a_hoy_si_se_corrige_el_anio_al_actual(qtbot, conn):
    """"Si ya llegáramos a estar en el 2027, que ese selector arranque
    en el día de la fecha real" — simetría al corregir el año elegido
    de vuelta al año en curso."""
    from app.negocio.dias import fecha_actual

    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    panel = pantalla.panel_vacaciones
    hoy = fecha_actual(conn)

    panel.spin_anio.setValue(hoy.year + 1)
    panel.spin_anio.setValue(hoy.year)

    assert panel.campo_desde.date().toPython() == hoy
    assert panel.campo_hasta.date().toPython() == hoy


def test_crear_vacacion_anio_ya_terminado_no_persiste(qtbot, conn):
    """"Del año anterior solo consulta": ni siquiera llamando _crear a
    mano (esquivando el botón deshabilitado) se puede imputar al año
    pasado."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    anio_pasado = panel.spin_anio.value() - 1
    panel.spin_anio.setValue(anio_pasado)
    panel.campo_desde.setDate(QDate(anio_pasado, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_pasado, 9, 7))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 0


def test_tabla_vacaciones_muestra_todos_los_anios_y_filtra_por_profesional(qtbot, conn):
    id_profesional = _preparar(conn)
    # Categoría R con una reserva regular vigente, para seguir apareciendo
    # en el combo ya acotado (hallazgo #20 F19) aunque no tenga ninguna
    # vacación cargada todavía.
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Otro")
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    conn.execute(
        "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, VigenciaInicio) "
        "VALUES (?, ?, 'Martes', 9, 12, '2020-01-01')",
        (otro_profesional, id_consultorio),
    )
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    anio_actual = panel.spin_anio.value()

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))
    panel._crear()
    # el año se elige PRIMERO (dispara el default al 1/1 de ese año, ver
    # `_actualizar_fecha_default_por_anio`) y las fechas puntuales se
    # pisan DESPUÉS, como haría el operador en la pantalla real.
    panel.spin_anio.setValue(anio_actual + 1)
    panel.campo_desde.setDate(QDate(anio_actual + 1, 1, 5))
    panel.campo_hasta.setDate(QDate(anio_actual + 1, 1, 10))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 2
    # Una de las dos puede caer en un año/mes ya pasado respecto a la
    # fecha real del sandbox — "Ver historial completo" tildado para
    # seguir probando las dos juntas, que es el propósito de este test.
    panel.check_ver_historial.setChecked(True)

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(otro_profesional))
    assert panel.tabla.rowCount() == 0  # sin nada del otro profesional, en ningún año

    # La lista es el historial completo: sin filtrar por profesional
    # aparecen las vacaciones de ambos años juntas, distinguidas por la
    # columna "Año calendario".
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    assert panel.tabla.rowCount() == 2
    assert panel.tabla.horizontalHeaderItem(1).text() == "Año calendario"
    assert panel.tabla.item(0, 1).text() == str(anio_actual)
    assert panel.tabla.item(0, 2).text() == _fmt_fecha_dia_abrev(f"{anio_actual}-09-01")
    assert panel.tabla.item(1, 1).text() == str(anio_actual + 1)
    assert panel.tabla.item(1, 2).text() == _fmt_fecha_dia_abrev(f"{anio_actual + 1}-01-05")


def test_combo_vacaciones_solo_incluye_profesionales_con_reserva_regular_activa(qtbot, conn):
    """Hallazgo #20 F19 de la auditoría, pedido explícito de la clienta:
    "no se pueden cargar vacaciones a quién no tiene reserva regular" —
    el combo de esta solapa se acorta de antemano, en vez de dejar que
    el error recién aparezca al confirmar."""
    id_profesional = _preparar(conn)
    sin_reserva = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="SinReserva")
    sin_derecho = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="SinDerecho")
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones

    assert panel.combo_profesional.findData(id_profesional) >= 0
    assert panel.combo_profesional.findData(sin_reserva) == -1
    assert panel.combo_profesional.findData(sin_derecho) == -1


def test_combo_vacaciones_conserva_a_quien_ya_tiene_historial_aunque_hoy_no_califique(qtbot, conn):
    """El combo sirve doble propósito (elegir a quién crearle una
    vacación nueva Y filtrar el historial de abajo) — alguien que YA
    tiene una vacación cargada no puede desaparecer de la lista solo
    porque hoy dejó de tener una reserva regular activa, o se quedaría
    sin forma de filtrar su propio historial."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    anio_actual = panel.spin_anio.value()
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))
    panel._crear()
    conn.commit()

    conn.execute("UPDATE ReservaRegular SET VigenciaFin = '2020-06-30' WHERE IdProfesional = ?", (id_profesional,))
    conn.commit()

    pantalla2 = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla2)
    assert pantalla2.panel_vacaciones.combo_profesional.findData(id_profesional) >= 0


def test_vacaciones_reiniciar_vuelve_filtros_al_default(qtbot, conn):
    """Punto #1.4: cambiar Profesional/Año/Desde/Hasta y llamar
    `reiniciar()` (lo que ya hace `showEvent` al volver a esta solapa)
    tiene que devolver los cuatro a su valor de recién construida."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    panel = pantalla.panel_vacaciones
    anio_actual = panel.spin_anio.value()

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.spin_anio.setValue(anio_actual + 3)
    panel.campo_desde.setDate(QDate(anio_actual + 3, 2, 1))
    panel.campo_hasta.setDate(QDate(anio_actual + 3, 2, 15))

    panel.reiniciar()

    assert panel.combo_profesional.currentIndex() == 0
    assert panel.spin_anio.value() == anio_actual
    hoy = QDate.currentDate()
    assert panel.campo_desde.date() == hoy
    assert panel.campo_hasta.date() == hoy
    qtbot.waitUntil(lambda: panel.combo_profesional.hasFocus())


def test_licencias_reiniciar_vuelve_filtros_al_default(qtbot, conn):
    """Mismo punto #1.4, sobre Licencias — además de Profesional/Desde/
    Hasta, vuelve Tipo de licencia al primero (con su % precargado) y
    Hasta al sentinel "(sin fecha)"."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    panel = pantalla.panel_licencias
    pantalla.pestanas.setCurrentWidget(panel)
    porcentaje_default = panel.spin_porcentaje.value()

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    if panel.combo_tipo.count() > 1:
        panel.combo_tipo.setCurrentIndex(1)
    panel.spin_porcentaje.setValue(porcentaje_default + 5)
    hoy = QDate.currentDate()
    panel.campo_desde.setDate(hoy.addDays(10))
    panel.campo_hasta.setDate(hoy.addDays(20))

    panel.reiniciar()

    assert panel.combo_profesional.currentIndex() == 0
    assert panel.combo_tipo.currentIndex() == 0
    assert panel.spin_porcentaje.value() == porcentaje_default
    assert panel.campo_desde.date() == hoy
    assert panel.campo_hasta.text() == "(sin fecha)"
    qtbot.waitUntil(lambda: panel.combo_profesional.hasFocus())


def test_ausencias_reiniciar_vuelve_filtros_al_default(qtbot, conn):
    """Mismo punto #1.4, sobre Ausencias por motivos varios — Profesional/
    Motivo/Desde/Hasta vuelven al default y "Horario puntual" se destilda
    con su horario de siempre (9 a 10)."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    panel = pantalla.panel_ausencias
    pantalla.pestanas.setCurrentWidget(panel)

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_motivo.setCurrentText("Algo tipeado a mano")
    hoy = QDate.currentDate()
    panel.campo_desde.setDate(hoy.addDays(5))
    panel.campo_hasta.setDate(hoy.addDays(6))
    panel.grupo_horario.setChecked(True)
    panel.spin_hora_desde.setValue(14)
    panel.spin_hora_hasta.setValue(15)

    panel.reiniciar()

    assert panel.combo_profesional.currentIndex() == 0
    assert panel.combo_motivo.currentIndex() == 0
    assert panel.campo_desde.date() == hoy
    assert panel.campo_hasta.date() == hoy
    assert panel.grupo_horario.isChecked() is False
    assert panel.spin_hora_desde.value() == 9
    assert panel.spin_hora_hasta.value() == 10
    qtbot.waitUntil(lambda: panel.combo_profesional.hasFocus())


def test_simulacion_en_vivo_del_periodo_se_actualiza_al_cambiar_las_fechas(qtbot, conn):
    """Hallazgo #20 F19, segunda parte: cálculo en vivo al elegir
    Desde/Hasta, sin necesidad de confirmar nada."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones

    assert panel.etiqueta_simulacion_periodo.text() == "Impacto del período elegido en el cupo: —"

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    anio_actual = panel.spin_anio.value()
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))

    texto = panel.etiqueta_simulacion_periodo.text()
    assert "semana(s) bonificada(s)" in texto
    assert "cupo consumido" in texto
    assert texto != "Impacto del período elegido en el cupo: —"

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(None))
    assert panel.etiqueta_simulacion_periodo.text() == "Impacto del período elegido en el cupo: —"


def test_simulacion_en_vivo_se_recalcula_despues_de_crear_una_vacacion(qtbot, conn):
    """El cupo ya consumido cambia al confirmar — la vista previa del
    mismo período tiene que reflejarlo, no quedarse con el valor de
    antes de guardar."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    anio_actual = panel.spin_anio.value()
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))
    texto_antes = panel.etiqueta_simulacion_periodo.text()

    panel._crear()

    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))
    assert panel.etiqueta_simulacion_periodo.text() != texto_antes


def test_tabla_vacaciones_muestra_cupo_utilizado_junto_al_restante(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    anio_actual = panel.spin_anio.value()
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))
    panel._crear()
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real

    assert panel.tabla.horizontalHeaderItem(5).text() == "Cupo utilizado %"
    assert panel.tabla.horizontalHeaderItem(6).text() == "Cupo restante %"
    assert panel.tabla.item(0, 5).text() == "50.0%"
    assert panel.tabla.item(0, 6).text() == "50.0%"


def test_tabla_vacaciones_oculta_valor_bonificado_de_meses_futuros(qtbot, conn):
    """El monto ya está calculado y guardado, pero no se muestra en la
    lista para períodos posteriores al mes en curso: todavía pueden no
    estar definidos los valores de referencia de esos meses."""
    id_profesional = _preparar(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-10' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-08-03"))
    panel.campo_hasta.setDate(_fecha("2026-08-09"))
    panel._crear()
    panel.campo_desde.setDate(_fecha("2026-10-05"))
    panel.campo_hasta.setDate(_fecha("2026-10-11"))
    panel._crear()

    assert panel.tabla.rowCount() == 2
    filas = {panel.tabla.item(f, 2).text(): panel.tabla.item(f, 4).text() for f in range(panel.tabla.rowCount())}
    assert filas["lun 03-08-2026"] != ""  # mes en curso: se ve el monto
    assert filas["lun 05-10-2026"] == ""  # mes futuro: en blanco


def test_cupo_vacaciones_se_actualiza_con_profesional_y_anio(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    assert "100.0%" in panel.etiqueta_cupo_disponible.text()
    assert "0.0%" in panel.etiqueta_cupo_utilizado.text()

    anio_actual = panel.spin_anio.value()
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))
    panel._crear()
    assert "100.0%" not in panel.etiqueta_cupo_disponible.text()


def test_modificar_vacacion_seleccionada_anula_y_precarga_formulario(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    anio_actual = panel.spin_anio.value()
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))
    panel._crear()
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 1

    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()

    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 0
    assert panel.combo_profesional.currentData() == id_profesional
    assert panel.campo_desde.date() == QDate(anio_actual, 9, 1)
    assert panel.campo_hasta.date() == QDate(anio_actual, 9, 7)


def test_modificar_vacacion_avisa_que_se_anulo_para_corregir_y_reconfirmar(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "Modificar" solo anula y precarga
    el formulario (sin abrir ningún cuadro de diálogo aparte, mismo
    mecanismo de siempre) — para que no dé la sensación de que "solo
    borró" el registro, agrega un cartel avisando que hay que corregir
    los datos y volver a confirmar."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    anio_actual = panel.spin_anio.value()
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 7))
    panel._crear()
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real

    textos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()
    assert len(textos) == 1
    assert "anulada" in textos[0][2]

    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 1


def test_cancelar_vacacion_bloqueada_por_aislada_muestra_advertencia(qtbot, conn, monkeypatch):
    """DC-04 §3.2/§3.3: si ya hay una aislada de otro profesional asignada
    en el consultorio que la vacación liberó, anularla tiene que avisar y
    no borrar el registro."""
    id_profesional = _preparar(conn)
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Otro")
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    crear_reserva_aislada(
        conn, id_profesional=otro_profesional, id_consultorio=id_consultorio,
        fecha="2026-09-07", hora_inicio=9, hora_fin=10,
    )
    conn.commit()

    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda self, titulo, texto: avisos.append(texto)))
    panel.tabla.selectRow(0)
    panel._cancelar()
    assert len(avisos) == 1
    assert conn.execute("SELECT COUNT(*) c FROM Vacacion").fetchone()["c"] == 1


def test_cancelar_licencia_seleccionada_elimina(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1

    panel.tabla.selectRow(0)
    panel._cancelar()
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 0


def test_panel_licencias_recibe_foco_en_profesional_al_mostrar_la_solapa(qtbot, conn):
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    pantalla.pestanas.setCurrentWidget(pantalla.panel_licencias)
    qtbot.waitUntil(lambda: pantalla.panel_licencias.combo_profesional.hasFocus())


def test_cancelar_licencia_bloqueada_por_aislada_muestra_advertencia(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Otro")
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel._crear()
    crear_reserva_aislada(
        conn, id_profesional=otro_profesional, id_consultorio=id_consultorio,
        fecha="2026-09-07", hora_inicio=9, hora_fin=10,
    )
    conn.commit()

    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda self, titulo, texto: avisos.append(texto)))
    panel.tabla.selectRow(0)
    panel._cancelar()
    assert len(avisos) == 1
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1


def test_licencias_no_tiene_campo_de_anio_a_imputar(qtbot, conn):
    """Los cupos de licencia no son anuales como los de vacaciones — no
    tiene sentido pedir un "año calendario a imputar" acá."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    assert not hasattr(panel, "spin_anio")


def test_crear_licencia_cruza_de_anio_y_persiste(qtbot, conn):
    """A diferencia de vacaciones (cupo anual), una licencia sí puede
    cruzar de un año calendario a otro en un único registro."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(QDate(2026, 12, 28))
    panel.campo_hasta.setDate(QDate(2027, 1, 3))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1


def test_tabla_licencias_muestra_columna_bonificacion(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._crear()

    assert panel.tabla.horizontalHeaderItem(4).text() == "Bonificación"
    assert panel.tabla.horizontalHeaderItem(5).text() == "Valor bonificado"
    assert panel.tabla.item(0, 4).text() == f"{panel.spin_porcentaje.value():.1f}%"


def test_tabla_licencias_oculta_valor_bonificado_de_meses_futuros(qtbot, conn):
    id_profesional = _preparar(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-10' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-08-03"))
    panel.campo_hasta.setDate(_fecha("2026-08-03"))
    panel._crear()
    panel.campo_desde.setDate(_fecha("2026-10-05"))
    panel.campo_hasta.setDate(_fecha("2026-10-05"))
    panel._crear()

    assert panel.tabla.rowCount() == 2
    filas = {panel.tabla.item(f, 2).text(): panel.tabla.item(f, 5).text() for f in range(panel.tabla.rowCount())}
    assert filas["lun 03-08-2026"] != ""  # mes en curso: se ve el monto
    assert filas["lun 05-10-2026"] == ""  # mes futuro: en blanco
    # La columna "Bonificación" (el % elegido) sigue mostrándose siempre,
    # solo se oculta el monto en pesos ya calculado para meses futuros.
    porcentajes = {panel.tabla.item(f, 2).text(): panel.tabla.item(f, 4).text() for f in range(panel.tabla.rowCount())}
    assert porcentajes["lun 05-10-2026"] != ""


def test_crear_licencia_con_porcentaje_default_no_pide_confirmacion(qtbot, conn):
    """Si no se toca el % preestablecido del tipo, no hace falta ninguna
    confirmación extra al crear (y no debe intentar mostrar el diálogo,
    que en este test no está mockeado — colgaría si se llamara)."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1


def test_crear_licencia_con_porcentaje_editado_pide_confirmacion(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel.spin_porcentaje.setValue(50)

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1
    assert panel.tabla.item(0, 4).text() == "50.0%"


def test_crear_licencia_con_porcentaje_editado_cancelado_no_persiste(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel.spin_porcentaje.setValue(50)

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 0


def test_tabla_licencias_orden_por_defecto_fecha_mas_proxima_arriba(qtbot, conn):
    """Pedido explícito de la clienta: "que las licencias se ordenen en
    la tabla de más próximo arriba a lo que viene después luego" — la
    que arranca antes (Desde más próximo) va arriba."""
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fechas fijas, pueden caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._crear()
    panel.campo_desde.setDate(_fecha("2026-09-15"))
    panel.campo_hasta.setDate(_fecha("2026-09-15"))
    panel._crear()

    assert panel.tabla.rowCount() == 2
    assert panel.tabla.item(0, 2).text() == "mar 01-09-2026"
    assert panel.tabla.item(1, 2).text() == "mar 15-09-2026"


def test_tabla_licencias_todos_ordena_por_fecha_y_luego_profesional(qtbot, conn):
    id_a = _preparar(conn)
    conn.execute("UPDATE Profesional SET IdCodigo = 'R1' WHERE IdProfesional = ?", (id_a,))
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Aaronson", IdCodigo="A1")
    conn.execute(
        "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, VigenciaInicio) "
        "VALUES (?, ?, 'Martes', 9, 12, '2020-01-01')",
        (id_b, id_consultorio),
    )
    conn.commit()
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fechas fijas, pueden caer antes del mes en curso real

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_a))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._crear()
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_b))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._crear()

    panel.combo_profesional.setCurrentIndex(0)  # Todos los profesionales
    assert panel.tabla.rowCount() == 2
    # Misma fecha en las dos -> desempata por profesional (código A1 antes que R1)
    assert panel.tabla.item(0, 0).text().startswith("A1")
    assert panel.tabla.item(1, 0).text().startswith("R1")


def test_tabla_licencias_click_en_columna_ordena_y_alterna_sentido(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fechas fijas, pueden caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._crear()
    panel.campo_desde.setDate(_fecha("2026-09-15"))
    panel.campo_hasta.setDate(_fecha("2026-09-15"))
    panel._crear()

    panel.tabla.horizontalHeader().sectionClicked.emit(2)  # "Desde" ascendente
    assert panel.tabla.item(0, 2).text() == "mar 01-09-2026"
    assert panel.tabla.item(1, 2).text() == "mar 15-09-2026"

    panel.tabla.horizontalHeader().sectionClicked.emit(2)  # de nuevo -> descendente
    assert panel.tabla.item(0, 2).text() == "mar 15-09-2026"
    assert panel.tabla.item(1, 2).text() == "mar 01-09-2026"


def test_tabla_licencias_vuelve_al_orden_por_defecto_al_reabrir_la_solapa(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fechas fijas, pueden caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._crear()
    panel.campo_desde.setDate(_fecha("2026-09-15"))
    panel.campo_hasta.setDate(_fecha("2026-09-15"))
    panel._crear()

    panel.tabla.horizontalHeader().sectionClicked.emit(2)  # "Desde" ascendente
    assert panel.tabla.item(0, 2).text() == "mar 01-09-2026"

    pantalla.pestanas.setCurrentWidget(pantalla.panel_vacaciones)
    pantalla.pestanas.setCurrentWidget(panel)
    assert panel._orden.columna is None
    # `showEvent`/`reiniciar()` también destilda el check (F3/F5 y volver a
    # entrar a la solapa comparten el mismo reset) — se vuelve a tildar
    # para poder seguir viendo las fechas fijas de este test.
    panel.check_ver_historial.setChecked(True)
    assert panel.tabla.item(0, 2).text() == "mar 01-09-2026"


def test_licencias_no_tiene_seccion_de_cupo(qtbot, conn):
    """A diferencia de Vacaciones, Licencias no tiene un cupo anual que
    mostrar (no aplica en el modelo de negocio) — no debería quedar ni la
    línea divisoria ni las etiquetas de cupo."""
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    assert not hasattr(panel, "etiqueta_cupo_utilizado")
    assert not hasattr(panel, "etiqueta_cupo_disponible")


def test_modificar_licencia_seleccionada_anula_y_precarga_formulario(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fecha fija (mes 9), puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    from app.negocio.dias import fecha_actual

    indice_duelo = panel.combo_tipo.findText("Licencia por duelo")
    panel.combo_tipo.setCurrentIndex(indice_duelo)
    anio_actual = fecha_actual(conn).year
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 3))
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1

    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()

    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 0
    assert panel.combo_profesional.currentData() == id_profesional
    assert panel.combo_tipo.currentText() == "Licencia por duelo"
    assert panel.campo_desde.date() == QDate(anio_actual, 9, 1)
    assert panel.campo_hasta.date() == QDate(anio_actual, 9, 3)


def test_modificar_licencia_avisa_que_se_anulo_para_corregir_y_reconfirmar(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.check_ver_historial.setChecked(True)  # fecha fija (mes 9), puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    from app.negocio.dias import fecha_actual

    indice_duelo = panel.combo_tipo.findText("Licencia por duelo")
    panel.combo_tipo.setCurrentIndex(indice_duelo)
    anio_actual = fecha_actual(conn).year
    panel.campo_desde.setDate(QDate(anio_actual, 9, 1))
    panel.campo_hasta.setDate(QDate(anio_actual, 9, 3))
    panel._crear()

    textos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()
    assert len(textos) == 1
    assert "anulada" in textos[0][2]

    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Licencia").fetchone()["c"] == 1


def test_cancelar_ausencia_seleccionada_elimina(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel.combo_motivo.setEditText("Congreso")
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 1

    panel.tabla.selectRow(0)
    panel._cancelar()
    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 0


def test_panel_ausencias_recibe_foco_en_profesional_al_mostrar_la_solapa(qtbot, conn):
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.pestanas.setCurrentWidget(pantalla.panel_ausencias)
    qtbot.waitUntil(lambda: pantalla.panel_ausencias.combo_profesional.hasFocus())


def test_tabla_ausencias_click_en_columna_ordena_y_alterna_sentido(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fechas fijas, pueden caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._crear()
    panel.campo_desde.setDate(_fecha("2026-09-15"))
    panel.campo_hasta.setDate(_fecha("2026-09-15"))
    panel._crear()

    panel.tabla.horizontalHeader().sectionClicked.emit(1)  # "Desde" ascendente
    assert panel.tabla.item(0, 1).text() == "mar 01-09-2026"
    assert panel.tabla.item(1, 1).text() == "mar 15-09-2026"

    panel.tabla.horizontalHeader().sectionClicked.emit(1)  # de nuevo -> descendente
    assert panel.tabla.item(0, 1).text() == "mar 15-09-2026"
    assert panel.tabla.item(1, 1).text() == "mar 01-09-2026"


def test_modificar_ausencia_sin_seleccion_no_falla(qtbot, conn):
    _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel._modificar_seleccionada()  # nada seleccionado -> no debe romper


def test_modificar_ausencia_seleccionada_anula_y_precarga_formulario(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel.combo_motivo.setEditText("Congreso")
    panel.grupo_horario.setChecked(True)
    panel.spin_hora_desde.setValue(9)
    panel.spin_hora_hasta.setValue(10)
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 1

    # deselecciona el profesional para confirmar que la precarga lo vuelve a fijar
    panel.combo_profesional.setCurrentIndex(0)
    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()

    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 0  # anulada, no editada in-place
    assert panel.combo_profesional.currentData() == id_profesional
    assert panel.combo_motivo.currentText() == "Congreso"
    assert panel.campo_desde.date() == _fecha("2026-09-07")
    assert panel.campo_hasta.date() == _fecha("2026-09-07")
    assert panel.grupo_horario.isChecked() is True
    assert (panel.spin_hora_desde.value(), panel.spin_hora_hasta.value()) == (9, 10)


def test_modificar_ausencia_avisa_que_se_anulo_para_corregir_y_reconfirmar(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel.combo_motivo.setEditText("Congreso")
    panel._crear()

    textos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()
    assert len(textos) == 1
    assert "anulada" in textos[0][2]

    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 1


def test_modificar_ausencia_bloqueada_por_aislada_muestra_advertencia(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Otro")
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel.combo_motivo.setEditText("Congreso")
    panel._crear()
    crear_reserva_aislada(
        conn, id_profesional=otro_profesional, id_consultorio=id_consultorio,
        fecha="2026-09-07", hora_inicio=9, hora_fin=10,
    )
    conn.commit()

    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda self, titulo, texto: avisos.append(texto)))
    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()
    assert len(avisos) == 1
    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 1


def test_tabla_ausencias_muestra_origen_de_reubicacion(qtbot, conn):
    id_profesional = _preparar(conn)
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    id_reserva, _ = crear_reserva_aislada(
        conn, id_profesional=id_profesional, id_consultorio=id_consultorio,
        fecha="2026-08-10", hora_inicio=9, hora_fin=10,
    )
    crear_ausencia(
        conn, id_profesional=id_profesional, fecha_desde="2026-08-17", fecha_hasta="2026-08-17",
        id_consultorio=id_consultorio, motivo="Reubicación", id_reserva_aislada=id_reserva,
    )
    crear_ausencia(conn, id_profesional=id_profesional, fecha_desde="2026-09-01", fecha_hasta="2026-09-05")
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fechas fijas, pueden caer antes del mes en curso real
    assert panel.tabla.horizontalHeaderItem(5).text() == "Origen"
    origenes = {panel.tabla.item(f, 1).text(): panel.tabla.item(f, 5).text() for f in range(panel.tabla.rowCount())}
    assert origenes["lun 17-08-2026"] == "Reubicación (aislada del 2026-08-10)"
    assert origenes["mar 01-09-2026"] == ""


def test_cancelar_ausencia_bloqueada_por_aislada_muestra_advertencia(qtbot, conn, monkeypatch):
    id_profesional = _preparar(conn)
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Otro")
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-07"))
    panel.campo_hasta.setDate(_fecha("2026-09-07"))
    panel.combo_motivo.setEditText("Congreso")
    panel._crear()
    crear_reserva_aislada(
        conn, id_profesional=otro_profesional, id_consultorio=id_consultorio,
        fecha="2026-09-07", hora_inicio=9, hora_fin=10,
    )
    conn.commit()

    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda self, titulo, texto: avisos.append(texto)))
    panel.tabla.selectRow(0)
    panel._cancelar()
    assert len(avisos) == 1
    assert conn.execute("SELECT COUNT(*) c FROM Ausencia").fetchone()["c"] == 1


def test_panel_vacaciones_grilla_preview_acota_y_pinta_azul(qtbot, conn):
    id_profesional = _preparar(conn)
    conn.execute("UPDATE Profesional SET IdCodigo = 'R1'")  # el filtro de la grilla busca por código
    conn.commit()
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    from app.negocio.grilla_operativa import AZUL_OSCURO

    assert panel.grilla.ids_unidad_seleccionadas() == [id_unidad]
    assert panel.grilla._resultado[(id_consultorio, "Lunes", 9)].color_aro == AZUL_OSCURO


def test_panel_licencias_grilla_preview_acota_y_pinta_azul(qtbot, conn):
    id_profesional = _preparar(conn)
    conn.execute("UPDATE Profesional SET IdCodigo = 'R1'")  # el filtro de la grilla busca por código
    conn.commit()
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    from app.negocio.grilla_operativa import AZUL_OSCURO

    assert panel.grilla.ids_unidad_seleccionadas() == [id_unidad]
    assert panel.grilla._resultado[(id_consultorio, "Lunes", 9)].color_aro == AZUL_OSCURO


def test_panel_ausencias_grilla_preview_acota_y_pinta_azul(qtbot, conn):
    id_profesional = _preparar(conn)
    conn.execute("UPDATE Profesional SET IdCodigo = 'R1'")  # el filtro de la grilla busca por código
    conn.commit()
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    from app.negocio.grilla_operativa import AZUL_OSCURO

    assert panel.grilla.ids_unidad_seleccionadas() == [id_unidad]
    assert panel.grilla._resultado[(id_consultorio, "Lunes", 9)].color_aro == AZUL_OSCURO


def test_panel_vacaciones_grilla_profesional_sin_reservas_queda_vacia(qtbot, conn):
    """Mismo criterio que Ausencias: la grilla se acota a lo que el
    profesional elegido realmente tiene reservado — uno sin ninguna
    reserva regular no tiene nada que mostrar (ya no "todas las
    unidades", que era el criterio viejo)."""
    id_profesional = _preparar(conn)
    id_unidad_1 = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    otro_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre Sur")
    id_unidad_2 = obtener_repositorio(conn, "Unidad").crear(IdEdificio=otro_edificio, Departamento="2B")
    obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_unidad_2, NumeroConsultorio=1, ValorHoraRegularActual=1000)
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Sin Reservas")
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    assert panel.grilla.ids_unidad_seleccionadas() == [id_unidad_1]

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(otro_profesional))
    assert panel.grilla.ids_unidad_seleccionadas() == []


def test_combo_profesional_ausencias_usa_formato_de_reservas(qtbot, conn):
    _preparar(conn)
    conn.execute("UPDATE Profesional SET IdCodigo = 'R1', Tratamiento = 'Lic.'")
    conn.commit()
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    assert panel.combo_profesional.itemText(0) == "Todos los profesionales"
    assert panel.combo_profesional.itemData(0) is None
    assert panel.combo_profesional.itemText(1) == "R1 - Lic. Gómez"


def test_horario_puntual_se_habilita_solo_con_un_unico_dia(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-05"))
    panel._actualizar_disponibilidad_horario()
    assert panel.grupo_horario.isEnabled() is False

    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._actualizar_disponibilidad_horario()
    assert panel.grupo_horario.isEnabled() is True


def test_crear_ausencia_con_horario_puntual_persiste_y_se_ve_en_la_tabla(qtbot, conn):
    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fecha fija, puede caer antes del mes en curso real
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.campo_desde.setDate(_fecha("2026-09-01"))
    panel.campo_hasta.setDate(_fecha("2026-09-01"))
    panel._actualizar_disponibilidad_horario()
    panel.grupo_horario.setChecked(True)
    panel.spin_hora_desde.setValue(9)
    panel.spin_hora_hasta.setValue(10)
    panel._crear()

    ausencia = conn.execute("SELECT HoraInicio, HoraFin FROM Ausencia").fetchone()
    assert (ausencia["HoraInicio"], ausencia["HoraFin"]) == (9, 10)
    assert panel.tabla.item(0, 3).text() == "9:00 a 10:00"


def test_tabla_ausencias_filtra_por_profesional_seleccionado(qtbot, conn):
    id_profesional = _preparar(conn)
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Otro")
    conn.commit()
    crear_ausencia(conn, id_profesional=id_profesional, fecha_desde="2026-09-01", fecha_hasta="2026-09-01")
    crear_ausencia(conn, id_profesional=otro_profesional, fecha_desde="2026-09-02", fecha_hasta="2026-09-02")
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.check_ver_historial.setChecked(True)  # fechas fijas, pueden caer antes del mes en curso real
    assert panel.tabla.rowCount() == 2

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, 1).text() == "mar 01-09-2026"


def test_panel_ausencias_grilla_resalta_verde_donde_hay_ausencia(qtbot, conn):
    id_profesional = _preparar(conn)
    conn.execute("UPDATE Profesional SET IdCodigo = 'R1'")  # el filtro de la grilla busca por código
    # fija "hoy" dentro de agosto/2026 para que la ausencia quede en el
    # rango por defecto de la grilla (el mes del período activo).
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-10' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    crear_ausencia(conn, id_profesional=id_profesional, fecha_desde="2026-08-17", fecha_hasta="2026-08-17")  # lunes
    conn.commit()

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    from app.negocio.grilla_operativa import NEGRA, VERDE

    celda = panel.grilla._resultado[(id_consultorio, "Lunes", 9)]
    assert (celda.color_aro, celda.color_centro, celda.color_fuente) == (VERDE, VERDE, NEGRA)


def test_combo_cargos_especiales_no_ofrece_categoria_b(qtbot, conn):
    """Confirmado por la clienta: "no reciben ningún cargo ni tienen que
    abonar nada, todo lo que se les carge queda bonificado" —
    `crear_cargo_especial` ya lo bloquea a nivel de negocio, sacarlo del
    combo evita que el operador llegue a chocar con ese error."""
    _preparar(conn)
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="B", Apellido="Bonificado")
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)

    categorias = {
        obtener_repositorio(conn, "Profesional").obtener(panel.combo_profesional.itemData(i))[
            "CategoriaProfesional"
        ]
        for i in range(panel.combo_profesional.count())
        if panel.combo_profesional.itemData(i) is not None
    }
    assert "B" not in categorias


def test_crear_cargo_especial_sin_concepto_no_persiste(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 0


def test_spin_monto_de_cargo_especial_acepta_punto_como_decimal(qtbot, conn):
    """Bug real reportado por la clienta: "cuando pongo en monto el
    número con el punto con decimales no me lo toma, si con coma, tiene
    que ser con punto" — `spin_monto` delegaba el parseo al separador
    decimal del locale del sistema operativo (Qt, `QDoubleSpinBox` sin
    override), que en una instalación con el decimal en "," lee un "."
    tipeado como separador de miles y multiplica el monto por 100."""
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    assert panel.spin_monto.valueFromText("150.50") == 150.5
    assert panel.spin_monto.valueFromText("150,50") == 150.5


def test_crear_cargo_especial_persiste(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))  # default Tipo=Débito
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 1
    assert panel.tabla.item(0, 4).text() == "Ajuste manual"


def _monkeypatch_clipboard(monkeypatch):
    copiado = []
    monkeypatch.setattr(
        novedades_modulo.QGuiApplication, "clipboard",
        staticmethod(lambda: type("_C", (), {"setText": lambda self, t: copiado.append(t)})()),
    )
    return copiado


def test_crear_cargo_especial_a_categoria_a_actualiza_el_portapapeles(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: cargar un cargo especial a un
    profesional categoría A tiene que dejar el "Detalle reserva" del
    período en curso copiado en el portapapeles, incluyendo el cargo que
    se acaba de crear — mismo mecanismo que Registrar pagos/Llaves."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="La Regina")
    conn.commit()
    copiado = _monkeypatch_clipboard(monkeypatch)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()

    assert len(copiado) == 1
    assert "DETALLE RESERVA" in copiado[0]


def test_crear_cargo_especial_a_categoria_r_no_toca_el_portapapeles(qtbot, conn, monkeypatch):
    _preparar(conn)
    copiado = _monkeypatch_clipboard(monkeypatch)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()

    assert copiado == []


def test_crear_cargo_especial_periodo_mes_anterior_se_rechaza(qtbot, conn):
    """A diferencia de Pagos (que sí puede corregir hasta un mes atrás), un
    cargo especial nunca se imputa a un período anterior al mes en curso
    — no hay confirmación posible, se rechaza directo."""
    _preparar(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1"
    )
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))  # default Tipo=Débito
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel.campo_periodo.setText("2026-07")

    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 0

    panel.campo_periodo.setText("2026-08")
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 1


def test_combo_profesional_cargos_especiales_arranca_en_blanco(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    assert panel.combo_profesional.currentIndex() == 0
    assert panel.combo_profesional.currentData() is None


def test_crear_cargo_especial_sin_elegir_profesional_avisa_y_no_crea(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 0


def test_tabla_cargos_especiales_usa_formato_canonico_de_profesional(qtbot, conn):
    _preparar(conn)
    conn.execute("UPDATE Profesional SET IdCodigo = 'R1', Tratamiento = 'Lic.', NombrePila = 'Virginia'")
    conn.commit()
    id_profesional = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))  # default Tipo=Débito
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()
    assert panel.tabla.item(0, 1).text() == "R1 - Lic. Virginia Gómez"


def test_panel_cargos_especiales_recibe_foco_en_profesional_al_mostrarse(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.show()
    qtbot.waitExposed(panel)
    qtbot.waitUntil(lambda: panel.combo_profesional.hasFocus())


def test_tabla_cargos_especiales_click_en_columna_ordena_y_alterna_sentido(qtbot, conn):
    _preparar(conn)
    id_profesional = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))  # default Tipo=Débito
    for concepto, monto in (("bbb", 100), ("aaa", 200)):
        panel.campo_concepto.setText(concepto)
        panel.spin_monto.setValue(monto)
        panel._crear()
    assert panel.tabla.rowCount() == 2

    panel.tabla.horizontalHeader().sectionClicked.emit(4)  # "Concepto" ascendente
    conceptos_asc = [panel.tabla.item(f, 4).text() for f in range(panel.tabla.rowCount())]
    assert conceptos_asc == ["Aaa", "Bbb"]

    panel.tabla.horizontalHeader().sectionClicked.emit(4)  # de nuevo -> descendente
    conceptos_desc = [panel.tabla.item(f, 4).text() for f in range(panel.tabla.rowCount())]
    assert conceptos_desc == ["Bbb", "Aaa"]


def test_combo_profesional_cargos_especiales_filtra_la_tabla(qtbot, conn):
    from app.negocio.pagos import crear_cargo_especial

    _preparar(conn)
    id_profesional_1 = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    id_profesional_2 = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Otro")
    crear_cargo_especial(
        conn, id_profesional=id_profesional_1, tipo="Débito", concepto="propio", monto=100,
        periodo_imputado=periodo_actual(conn),
    )
    crear_cargo_especial(
        conn, id_profesional=id_profesional_2, tipo="Débito", concepto="ajeno", monto=100,
        periodo_imputado=periodo_actual(conn),
    )
    conn.commit()

    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    assert panel.tabla.rowCount() == 2  # "Todos los profesionales" por defecto

    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional_1))
    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, 4).text() == "Propio"


def test_tabla_cargos_especiales_incluye_columna_fecha_con_formato_dia(qtbot, conn):
    _preparar(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-17' WHERE IdConfiguracion = 1"
    )
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))  # default Tipo=Débito
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()
    assert panel.tabla.horizontalHeaderItem(0).text() == "Fecha"
    assert panel.tabla.item(0, 0).text() == "Lunes 17-08-2026"


def test_tabla_cargos_especiales_monto_con_signo_y_color(qtbot, conn):
    from app.negocio.pagos import crear_cargo_especial

    from app.gui.estilos import COLOR_ROJO

    _preparar(conn)
    id_profesional = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    crear_cargo_especial(
        conn, id_profesional=id_profesional, tipo="Débito", concepto="a favor", monto=100,
        periodo_imputado=periodo_actual(conn),
    )
    crear_cargo_especial(
        conn, id_profesional=id_profesional, tipo="Crédito", concepto="en contra", monto=-50,
        periodo_imputado=periodo_actual(conn),
    )
    conn.commit()

    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    valores = {panel.tabla.item(f, 4).text(): panel.tabla.item(f, 5) for f in range(panel.tabla.rowCount())}
    assert "$" in valores["A favor"].text()
    assert valores["A favor"].foreground().color().name() != COLOR_ROJO.lower()
    assert valores["En contra"].text().startswith("-")
    assert valores["En contra"].foreground().color().name() == COLOR_ROJO.lower()


def test_tabla_cargos_especiales_orden_por_defecto_fecha_categoria_codigo(qtbot, conn):
    from app.negocio.pagos import crear_cargo_especial

    _preparar(conn)
    repo_prof = obtener_repositorio(conn, "Profesional")
    id_b1 = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    repo_prof.actualizar(id_b1, CategoriaProfesional="B", IdCodigo="B1")
    id_r2 = repo_prof.crear(CategoriaProfesional="R", Apellido="Otro", IdCodigo="R2")
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-17' WHERE IdConfiguracion = 1"
    )
    crear_cargo_especial(
        conn, id_profesional=id_r2, tipo="Débito", concepto="x", monto=100, periodo_imputado=periodo_actual(conn),
    )
    # El cargo del B se inserta directo por el repositorio, no vía
    # `crear_cargo_especial` (ahora bloquea B — "todo queda bonificado"):
    # simula un registro histórico de antes de esa validación, que la
    # tabla sigue teniendo que poder ordenar igual.
    obtener_repositorio(conn, "CargoEspecial").crear(
        IdProfesional=id_b1, Tipo="Débito", Subtipo="Ítem libre", Concepto="x", Monto=100,
        Fecha="2026-08-17", PeriodoImputado=periodo_actual(conn),
    )
    conn.commit()

    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    # mismo día -> desempata por categoría (B antes que R)
    codigos = [panel.tabla.item(f, 1).text().split(" - ")[0] for f in range(panel.tabla.rowCount())]
    assert codigos == ["B1", "R2"]


def test_cargo_ligado_a_llave_bloquea_modificar_y_eliminar(qtbot, conn):
    from app.negocio.llaves import asignar_llave, crear_llave, ingresar_copias

    _preparar(conn)
    id_profesional = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    id_llave = crear_llave(conn, valor_deposito_actual=5000)
    ingresar_copias(conn, id_llave=id_llave, cantidad=1)
    asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional, cobrar_deposito=True)
    conn.commit()

    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    assert panel.tabla.rowCount() == 1  # se ve en la tabla...

    panel.tabla.selectRow(0)
    panel._eliminar()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 1  # ...pero no se puede tocar

    panel._modificar_seleccionada()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 1


def test_eliminar_cargo_especial_sin_llave_lo_borra(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()

    panel.tabla.selectRow(0)
    panel._eliminar()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 0


def test_eliminar_cargo_especial_muestra_alerta_de_exito(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: cartel de proceso exitoso en TODOS
    los casos de este formulario — "Eliminar" era el único de los tres
    sin él ("Crear"/"Modificar" ya lo tenían)."""
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()
    panel.tabla.selectRow(0)

    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))
    panel._eliminar()
    assert llamadas


def test_modificar_cargo_especial_sin_llave_lo_precarga_para_recrear(qtbot, conn):
    _preparar(conn)
    id_profesional = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_tipo.setCurrentIndex(panel.combo_tipo.findData("Crédito"))
    panel.campo_concepto.setText("bonificación")
    panel.spin_monto.setValue(-300)
    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 1

    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 0  # se borró la vieja

    assert panel.combo_profesional.currentData() == id_profesional
    assert panel.combo_tipo.currentData() == "Crédito"
    assert panel.campo_concepto.text() == "Bonificación"
    assert panel.spin_monto.value() == -300

    panel._crear()
    assert conn.execute("SELECT COUNT(*) c FROM CargoEspecial").fetchone()["c"] == 1


def test_modificar_cargo_especial_avisa_que_se_anulo_para_corregir_y_reconfirmar(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta sobre Cargos especiales: "Modificar
    cargo especial lo elimina, no abre cuadro de diálogo para modificar
    algún registro" — el mecanismo (anular + precargar formulario, sin
    diálogo aparte) sigue siendo el mismo de siempre en las cuatro
    solapas; lo que faltaba era este cartel, para que no dé la sensación
    de que "solo borró" el registro."""
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_tipo.setCurrentIndex(panel.combo_tipo.findData("Crédito"))
    panel.campo_concepto.setText("bonificación")
    panel.spin_monto.setValue(-300)
    panel._crear()

    textos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()
    assert len(textos) == 1
    assert "anulado" in textos[0][2]


def test_tabla_cargos_especiales_encabezado_periodo_imputado(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    assert panel.tabla.horizontalHeaderItem(6).text() == "Período imputado"


def test_combo_subtipo_cargos_especiales_ofrece_los_tres_editables_sin_deposito_de_llave(qtbot, conn):
    """#42: "Depósito de llave" es estructural (se deriva de `id_llave`
    en `llaves.py`), nunca se ofrece como elección manual acá."""
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    opciones = {panel.combo_subtipo.itemData(i) for i in range(panel.combo_subtipo.count())}
    assert opciones == {"Ajuste", "Bonificación", "Ítem libre"}


def test_subtipo_ajuste_fuerza_tipo_debito_y_lo_bloquea(qtbot, conn):
    """Pedido explícito de la clienta, invertido sobre el pedido original
    (ver el historial en `_actualizar_tipo_segun_subtipo`): "el subtipo
    ajuste obliga a un débito (importe positivo) en contra del
    profesional"."""
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ajuste"))
    assert panel.combo_tipo.currentData() == "Débito"
    assert not panel.combo_tipo.isEnabled()


def test_subtipo_bonificacion_deja_tipo_editable_por_defecto_credito(qtbot, conn):
    """Mismo pedido invertido: "el subtipo bonificación obliga a un
    crédito a favor del profesional (importe negativo)"."""
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Bonificación"))
    assert panel.combo_tipo.currentData() == "Crédito"
    assert panel.combo_tipo.isEnabled()


def test_subtipo_item_libre_deja_tipo_editable_por_defecto_debito(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))
    assert panel.combo_tipo.currentData() == "Débito"
    assert panel.combo_tipo.isEnabled()


def test_crear_cargo_especial_muestra_alerta_final_de_exito(qtbot, conn, monkeypatch):
    """Punto #9.1.9, pedido explícito de la clienta al revisar esta
    solapa: faltaba la alerta final de éxito al completar el registro."""
    _preparar(conn)
    textos: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: textos.append(a)))
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))
    panel.campo_concepto.setText("item libre")
    panel.spin_monto.setValue(100)
    panel._crear()
    assert any("Cargo especial cargado con éxito" in t[2] for t in textos)


def test_subtipo_arriba_de_tipo_en_la_cadena_de_foco(qtbot, conn):
    """Pedido explícito de la clienta: "Subtipo que esté arriba de tipo"."""
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    orden = panel._foco._orden
    assert orden.index(panel.combo_subtipo) < orden.index(panel.combo_tipo)


def test_crear_cargo_especial_mes_en_curso_regenera_liquidacion_no_enviada(qtbot, conn):
    from app.negocio.liquidaciones import emitir_liquidacion

    _preparar(conn)
    id_profesional = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    id_liquidacion, _ = emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo_actual(conn))
    obtener_repositorio(conn, "LiquidacionEmitida").actualizar(id_liquidacion, EstadoEnvio="Enviada")
    conn.commit()

    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))
    panel.campo_concepto.setText("cargo del mes")
    panel.spin_monto.setValue(100)
    panel._crear()

    liquidaciones = obtener_repositorio(conn, "LiquidacionEmitida").listar(
        IdProfesional=id_profesional, Periodo=periodo_actual(conn),
    )
    ultima = max(liquidaciones, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"


def test_crear_cargo_especial_mes_proximo_no_intenta_regenerar_nada(qtbot, conn, monkeypatch):
    import app.gui.pantallas.novedades as mod_novedades

    _preparar(conn)
    llamado = []
    monkeypatch.setattr(mod_novedades, "regenerar_si_corresponde", lambda *a, **k: llamado.append((a, k)))

    id_profesional = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))
    panel.campo_concepto.setText("cargo del mes que viene")
    panel.spin_monto.setValue(100)
    panel.campo_periodo.setText(sumar_meses(periodo_actual(conn), 1))
    panel._crear()

    assert llamado == []


def test_crear_cargo_especial_con_subtipo_elegido_persiste_y_se_ve_en_la_tabla(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Bonificación"))
    panel.campo_concepto.setText("bonificación por antigüedad")
    panel.spin_monto.setValue(-500)
    panel.combo_tipo.setCurrentIndex(panel.combo_tipo.findData("Crédito"))
    panel._crear()
    assert conn.execute("SELECT Subtipo FROM CargoEspecial").fetchone()["Subtipo"] == "Bonificación"
    assert panel.tabla.item(0, 3).text() == "Bonificación"


def test_modificar_cargo_especial_sin_llave_precarga_el_subtipo(qtbot, conn):
    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(1)
    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ajuste"))  # fuerza Tipo=Débito, bloqueado
    panel.campo_concepto.setText("ajuste manual")
    panel.spin_monto.setValue(1500)
    panel._crear()

    panel.combo_subtipo.setCurrentIndex(panel.combo_subtipo.findData("Ítem libre"))  # para confirmar que se repone
    panel.tabla.selectRow(0)
    panel._modificar_seleccionada()
    assert panel.combo_subtipo.currentData() == "Ajuste"


def test_spin_monto_cargos_especiales_se_pone_rojo_en_negativo(qtbot, conn):
    from app.gui.estilos import COLOR_ROJO

    _preparar(conn)
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    assert COLOR_ROJO not in panel.spin_monto.styleSheet()

    panel.spin_monto.setValue(-100)
    assert COLOR_ROJO in panel.spin_monto.styleSheet()

    panel.spin_monto.setValue(100)
    assert COLOR_ROJO not in panel.spin_monto.styleSheet()


def test_botones_secundarios_de_cargos_especiales_son_celestes(qtbot, conn):
    """Mismo criterio que Vacaciones/Licencias/Ausencias: Modificar/
    Eliminar usan "botonSecundario" (celeste, mismo alto que el botón
    principal) en vez del gris por defecto del sistema."""
    from PySide6.QtWidgets import QPushButton

    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    textos_secundarios = {"Modificar cargo especial", "Eliminar cargo especial"}
    encontrados = {
        b.text() for b in panel.findChildren(QPushButton)
        if b.objectName() == "botonSecundario" and b.text() in textos_secundarios
    }
    assert encontrados == textos_secundarios


def test_paneles_de_cargos_especiales_usan_el_fondo_claro_de_la_solapa(qtbot, conn):
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    assert panel.objectName() == "panelSolapa"

    panel_estado_cuenta = _PanelEstadoCuentaCargos(conn)
    qtbot.addWidget(panel_estado_cuenta)
    assert panel_estado_cuenta.objectName() == "panelSolapa"


def test_estado_cuenta_cargos_tiene_filtro_a_la_izquierda_y_datos_uno_por_linea(qtbot, conn):
    """A pedido de la clienta: el selector de profesional (el único
    filtro de esta solapa) pasa a un panel a la izquierda, como el
    resto de las pantallas, con una línea divisoria abajo y cada dato
    del resumen en su propia línea en vez de todo corrido."""
    panel = _PanelEstadoCuentaCargos(conn)
    qtbot.addWidget(panel)
    assert len(panel.etiquetas_resumen) == 4


def test_estado_cuenta_cargos_saldo_actual_de_un_a_se_calcula_de_la_aislada_pendiente(qtbot, conn):
    """Mismo bug real que en Pagos (ver test_gui_pagos.py): esta solapa
    comparte `partes_resumen`, así que tenía el mismo problema — "Saldo
    actual" en $0 para un A con una aislada pendiente de pago."""
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="PB")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraAisladaActual=35434,
    )
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Diaz")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, Fecha=f"{periodo_actual(conn)}-10",
        HoraInicio=10, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    panel = _PanelEstadoCuentaCargos(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    from app.negocio.formato import formatear_moneda

    assert panel.etiquetas_resumen[0].text() == (
        f'Saldo actual: <span style="color:black;">{formatear_moneda(35434)}</span>'
    )


def test_estado_cuenta_cargos_panel_de_filtros_ancho_fijo_y_tabla_sin_blanco(qtbot, conn):
    """Pedido explícito de la clienta: el panel de filtros entero (no
    solo el combo) a un ancho fijo más ancho, para que la tabla no se
    corra al elegir profesional, y la tabla sin área en blanco a la
    derecha del último encabezado."""
    panel = _PanelEstadoCuentaCargos(conn)
    qtbot.addWidget(panel)
    panel_filtros = panel.combo_profesional.parentWidget()
    assert panel_filtros.minimumWidth() == panel_filtros.maximumWidth() == 340
    assert panel.tabla.horizontalHeader().stretchLastSection()


def test_solapa_estado_cuenta_cargos_muestra_saldos_y_tabla_igual_a_registro(qtbot, conn):
    from app.gui.estilos import COLOR_ROJO
    from app.negocio.formato import formatear_moneda

    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Lo Veci", SaldoCuentaActual=1234.5, SaldoCuentaAnterior=-678.9,
    )
    conn.execute(
        "INSERT INTO CargoEspecial (IdProfesional, Tipo, Concepto, Monto, Fecha, PeriodoImputado) "
        "VALUES (?, 'Débito', 'Depósito llave', 2000, '2026-09-01', ?)",
        (id_profesional, periodo_actual(conn)),
    )
    conn.commit()
    panel = _PanelEstadoCuentaCargos(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    assert panel.etiquetas_resumen[0].text() == (
        f'Saldo actual: <span style="color:black;">{formatear_moneda(1234.5 - 678.9)}</span>'
    )
    assert panel.etiquetas_resumen[1].text() == (
        f'Saldo anterior: <span style="color:{COLOR_ROJO};">{formatear_moneda(-678.9)}</span>'
    )

    assert [panel.tabla.horizontalHeaderItem(i).text() for i in range(panel.tabla.columnCount())] == [
        "Fecha", "Tipo", "Subtipo", "Concepto", "Monto", "Período imputado",
    ]
    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, 1).text() == "Débito"
    assert panel.tabla.item(0, 2).text() == "Ítem libre"  # default de la columna, el INSERT no lo especifica
    assert panel.tabla.item(0, 3).text() == "Depósito llave"
    assert panel.tabla.item(0, 4).text() == formatear_moneda(2000)


def test_solapa_estado_cuenta_cargos_combo_es_buscable_por_codigo_o_nombre(qtbot, conn):
    panel = _PanelEstadoCuentaCargos(conn)
    qtbot.addWidget(panel)
    completador = panel.combo_profesional.completer()
    assert isinstance(completador.model(), _ProxyBusquedaSinAcentos)


def test_grillas_de_registro_de_ausencias_dejan_fijas_columnas_y_encabezado(qtbot, conn):
    """Pedido explícito de la clienta, extendido desde Oferta de
    consultorios a toda pantalla con esta grilla compartida: Tipo de
    bloque/Horario y las filas de encabezado quedan siempre visibles al
    escrolear, en las tres solapas (Vacaciones/Licencias/Ausencias) — el
    comportamiento del mecanismo en sí queda cubierto en
    `test_gui_grilla_operativa.py`."""
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    for panel in (pantalla.panel_vacaciones, pantalla.panel_licencias, pantalla.panel_ausencias):
        assert panel.grilla._filas_columnas_fijas is True


def test_grillas_de_registro_de_ausencias_reservan_alto_para_el_scroll_horizontal(qtbot, conn):
    """Pedido explícito de la clienta ("que solo aparezca la barra que
    se necesite, sin que tape nada"), extendido a todo el sistema: sin
    `reservar_alto_scroll_horizontal()`, la barra de scroll horizontal
    — cuando la grilla la necesita, por muchos consultorios — se come
    alto del viewport sin que el tope mínimo lo contemple. El
    comportamiento del mecanismo en sí queda cubierto en
    `test_gui_grilla_operativa.py` — acá solo se confirma que las tres
    solapas lo prenden."""
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    for panel in (pantalla.panel_vacaciones, pantalla.panel_licencias, pantalla.panel_ausencias):
        assert panel.grilla._reservar_alto_scroll_horizontal is True


def test_licencias_hasta_calendario_arranca_hoy_mientras_este_en_sin_fecha(qtbot, conn):
    """Hallazgo real de la clienta: "el selector de fecha hasta... me
    lleva al año 2000 como está ahora" — con "Hasta" en el sentinel
    "(sin fecha)", el popup del calendario arrancaba en esa página en
    vez del mes en curso. `_instalar_calendario_arranca_hoy` (compartido
    con Reservas regulares, ver `test_gui_reservas.py`) re-paginea el
    calendario, sin tocar el valor real del campo, mientras siga en el
    sentinel."""
    from PySide6.QtGui import QShowEvent
    from PySide6.QtWidgets import QApplication

    from app.gui.pantallas.reservas import _FECHA_SIN_DATO
    from app.negocio.dias import fecha_actual

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias
    assert panel.campo_hasta.date() == _FECHA_SIN_DATO

    calendario = panel.campo_hasta.calendarWidget()
    calendario.setCurrentPage(2000, 1)
    QApplication.sendEvent(calendario, QShowEvent())

    hoy = fecha_actual(conn)
    assert calendario.yearShown() == hoy.year
    assert calendario.monthShown() == hoy.month


def test_cargos_especiales_reiniciar_vuelve_el_formulario_al_estado_inicial(qtbot, conn):
    """F3 ("Reiniciar solapa"): antes esta pestaña no tenía reiniciar()."""
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)

    if panel.combo_profesional.count() > 1:
        panel.combo_profesional.setCurrentIndex(1)
    if panel.combo_subtipo.count() > 1:
        panel.combo_subtipo.setCurrentIndex(1)
    panel.campo_concepto.setText("Algo tipeado")
    panel.spin_monto.setValue(1234)
    panel.campo_periodo.setText("2020-01")

    panel.reiniciar()

    assert panel.combo_profesional.currentIndex() == 0
    assert panel.combo_subtipo.currentIndex() == 0
    assert panel.campo_concepto.text() == ""
    assert panel.spin_monto.value() == 0
    assert panel.campo_periodo.text() == periodo_actual(conn)


def test_estado_cuenta_cargos_reiniciar_no_rompe(qtbot, conn):
    """F3 acá no tiene ningún filtro que resetear (Profesional se
    conserva a propósito) — solo confirma que el método existe y no
    rompe."""
    panel = _PanelEstadoCuentaCargos(conn)
    qtbot.addWidget(panel)
    panel.reiniciar()


def _crear_profesional_nuevo(conn, categoria="R", apellido="Nuevo") -> int:
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES (?, ?)", (categoria, apellido))
    conn.commit()
    return conn.execute(
        "SELECT IdProfesional FROM Profesional WHERE Apellido = ?", (apellido,)
    ).fetchone()["IdProfesional"]


def test_vacaciones_combo_profesional_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: un profesional recién creado
    no aparecía acá hasta reiniciar TODO el sistema — el combo se
    poblaba una sola vez, al construirse la pantalla. `_opciones_
    profesional_vacaciones` solo trae profesionales con una
    `ReservaRegular` vigente (criterio propio de esta solapa, sin
    relación con este bug), así que el profesional nuevo necesita una
    para poder aparecer."""
    from PySide6.QtGui import QShowEvent

    id_profesional = _preparar(conn)
    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_vacaciones

    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    id_nuevo = _crear_profesional_nuevo(conn)
    conn.execute(
        "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, VigenciaInicio) "
        "VALUES (?, ?, 'Martes', 9, 12, '2020-01-01')",
        (id_nuevo, id_consultorio),
    )
    conn.commit()
    assert id_profesional != id_nuevo

    panel.showEvent(QShowEvent())

    assert panel.combo_profesional.findData(id_nuevo) >= 0


def test_licencias_combo_profesional_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta — mismo motivo que Vacaciones."""
    from PySide6.QtGui import QShowEvent

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias

    id_nuevo = _crear_profesional_nuevo(conn)
    panel.showEvent(QShowEvent())

    assert panel.combo_profesional.findData(id_nuevo) >= 0


def test_licencias_combo_tipo_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: "Creé un nuevo tipo de
    licencia, y tuve que salir del programa y volver a ingresar para
    poder usar ese concepto para registrar con un profesional" — el
    combo "Tipo de licencia" se armaba una sola vez, al construir la
    pantalla, y nunca se volvía a leer el catálogo."""
    from PySide6.QtGui import QShowEvent

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_licencias

    id_nuevo = obtener_repositorio(conn, "TipoLicencia").crear(Nombre="Licencia nueva", Activo=1)
    panel.showEvent(QShowEvent())

    assert panel.combo_tipo.findData(id_nuevo) >= 0


def test_ausencias_combo_profesional_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta — mismo motivo que Vacaciones."""
    from PySide6.QtGui import QShowEvent

    pantalla = PantallaRegistroAusencias(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ausencias

    id_nuevo = _crear_profesional_nuevo(conn)
    panel.showEvent(QShowEvent())

    assert panel.combo_profesional.findData(id_nuevo) >= 0


def test_cargos_especiales_combo_profesional_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: acá el `showEvent` a propósito
    NO resetea el formulario — la repoblación tiene que preservar la
    selección vigente."""
    from PySide6.QtGui import QShowEvent

    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)

    id_nuevo = _crear_profesional_nuevo(conn)
    panel.showEvent(QShowEvent())

    assert panel.combo_profesional.findData(id_nuevo) >= 0


def test_cargos_especiales_combo_profesional_preserva_la_seleccion_al_volver_a_la_solapa(qtbot, conn):
    from PySide6.QtGui import QShowEvent

    id_profesional = _crear_profesional_nuevo(conn, apellido="Gómez")
    panel = _PanelCargosEspeciales(conn)
    qtbot.addWidget(panel)
    panel.combo_profesional.setCurrentIndex(panel.combo_profesional.findData(id_profesional))

    panel.showEvent(QShowEvent())

    assert panel.combo_profesional.currentData() == id_profesional


def test_estado_cuenta_cargos_combo_profesional_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: esta solapa no tenía
    `showEvent` propio — nada volvía a llamar a `actualizar()` (que ya
    repuebla el combo preservando la selección) al simplemente volver a
    entrar."""
    from PySide6.QtGui import QShowEvent

    panel = _PanelEstadoCuentaCargos(conn)
    qtbot.addWidget(panel)

    id_nuevo = _crear_profesional_nuevo(conn)
    panel.showEvent(QShowEvent())

    assert panel.combo_profesional.findData(id_nuevo) >= 0
