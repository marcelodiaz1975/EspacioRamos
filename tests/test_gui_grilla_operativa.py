from datetime import date

import pytest
from PySide6.QtWidgets import QCheckBox, QFrame, QGridLayout, QLabel, QPushButton, QStyle, QWidget

import app.negocio.avance_mes as avance_mes_modulo
import app.negocio.dias as dias_modulo
from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.widgets.grilla_operativa import GrillaOperativaWidget
from app.gui.widgets.selector_profesional import _ProxyBusquedaSinAcentos
from app.negocio.grilla_operativa import AZUL_OSCURO, BLANCO, ROJO
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    connection.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-10' WHERE IdConfiguracion = 1"
    )
    connection.commit()
    yield connection
    connection.close()


def _id_localidad(conn, nombre: str) -> int:
    fila = conn.execute("SELECT IdLocalidad FROM Localidad WHERE Localidad = ?", (nombre,)).fetchone()
    return fila["IdLocalidad"] if fila else obtener_repositorio(conn, "Localidad").crear(Localidad=nombre)


def _preparar(conn, codigo_virginia="R1"):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 1", IdLocalidad=_id_localidad(conn, "Ramos Mejía")
    )
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000,
    )
    id_virginia = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Lo Veci", NombrePila="Virginia", Tratamiento="Lic.", IdCodigo=codigo_virginia,
    )
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_virginia, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=9, HoraFin=10, VigenciaInicio="2026-01-01",
    )
    conn.commit()
    return id_edificio, id_unidad, id_consultorio, id_virginia


def test_filtros_arrancan_colapsados_con_el_resumen_correcto(qtbot, conn):
    """Confirmado por la clienta: la lista no se ve desplegada, solo un
    botón-resumen ("Todas las X") que la abre al pincharlo. Bug real
    encontrado al implementar esto: la población inicial corre con
    `blockSignals(True)`, así que el resumen no se actualizaba solo con
    la señal — hace falta refrescarlo a mano."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    assert widget.lista_localidad.isHidden() is True
    assert widget.lista_edificio.isHidden() is True
    assert widget.lista_unidad.isHidden() is True
    assert widget._filtro_localidad._boton.text() == "Todas las localidades"
    assert widget._filtro_edificio._boton.text() == "Todos los edificios"
    assert widget._filtro_unidad._boton.text() == "Todas las unidades"

    widget._filtro_unidad._boton.setChecked(True)
    widget._filtro_unidad._alternar()
    assert widget.lista_unidad.isHidden() is False


def test_filtros_por_defecto_incluyen_todo(qtbot, conn):
    """Confirmado por la clienta: por defecto solo queda tildado el ítem
    "Todas las X" de cada lista, no cada valor real uno por uno."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    assert widget.lista_localidad.count() == 2  # "Todas las localidades" + 1 real
    assert [i.text() for i in widget.lista_localidad.selectedItems()] == ["Todas las localidades"]
    assert widget.lista_edificio.count() == 2  # "Todos los edificios" + 1 real
    assert [i.text() for i in widget.lista_edificio.selectedItems()] == ["Todos los edificios"]
    assert widget.lista_unidad.count() == 2  # "Todas las unidades" + 1 real
    assert [i.text() for i in widget.lista_unidad.selectedItems()] == ["Todas las unidades"]
    assert all(check.isChecked() for check in widget._checks_dia.values())
    assert widget.campo_profesional.currentData() is None
    assert widget.combo_modo.currentData() == "regular"


def test_periodo_por_defecto_es_el_mes_en_curso(qtbot, conn):
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget.combo_periodo.currentData() == "2026-08"
    assert not hasattr(widget, "campo_desde")
    assert not hasattr(widget, "campo_hasta")


def _congelar_hoy_real(monkeypatch, anio, mes, dia):
    """Mismo patrón que `test_avance_mes._congelar_hoy_real`: pisa
    `date.today()` en los dos módulos que lo usan para la regla de
    "avance adelantado" (`avance_mes.puede_avanzarse_mes`, que
    `combo_periodo` consulta para decidir si ofrece el mes anterior)."""
    class _FechaFija(date):
        @classmethod
        def today(cls):
            return date(anio, mes, dia)

    monkeypatch.setattr(dias_modulo, "date", _FechaFija)
    monkeypatch.setattr(avance_mes_modulo, "date", _FechaFija)


def test_combo_periodo_ofrece_el_mes_anterior_si_la_fecha_real_no_lo_alcanzo(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: parada en diciembre (`Periodo
    OperativoActual`) con la fecha real todavía en noviembre, la grilla
    tiene que poder seguir mostrando noviembre — con diciembre, el
    período donde está parada, como default."""
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 0, PeriodoOperativoActual = '2026-12' "
        "WHERE IdConfiguracion = 1"
    )
    conn.commit()
    _congelar_hoy_real(monkeypatch, 2026, 11, 29)

    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    datos = [widget.combo_periodo.itemData(i) for i in range(widget.combo_periodo.count())]
    assert datos[0] == "2026-11"
    assert widget.combo_periodo.currentData() == "2026-12"


def test_combo_periodo_no_ofrece_el_mes_anterior_una_vez_que_la_fecha_real_lo_alcanza(qtbot, conn, monkeypatch):
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 0, PeriodoOperativoActual = '2026-12' "
        "WHERE IdConfiguracion = 1"
    )
    conn.commit()
    _congelar_hoy_real(monkeypatch, 2026, 12, 1)

    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    datos = [widget.combo_periodo.itemData(i) for i in range(widget.combo_periodo.count())]
    assert "2026-11" not in datos
    assert widget.combo_periodo.currentData() == "2026-12"


def test_grilla_muestra_codigo_de_reserva_regular(qtbot, conn):
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    clave = (id_consultorio, "Lunes", 9)
    assert clave in widget._resultado
    assert widget._resultado[clave].codigo == "R1"
    assert widget._resultado[clave].color_aro == BLANCO  # sin fecha de liberación cargada: blanco liso


def test_clic_en_celda_muestra_detalle(qtbot, conn):
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    clave = (id_consultorio, "Lunes", 9)
    widget._mostrar_detalle(clave)
    assert widget.texto_detalle.toPlainText() == widget._resultado[clave].detalle
    assert "Lic. Virginia Lo Veci (R1)" in widget.texto_detalle.toPlainText()


def test_cambiar_modo_a_aisladas_recalcula(qtbot, conn):
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    indice_aislada = widget.combo_modo.findData("aislada")
    widget.combo_modo.setCurrentIndex(indice_aislada)

    clave = (id_consultorio, "Lunes", 9)
    assert widget._resultado[clave].color_aro == ROJO  # bloqueado por la reserva regular


def test_campo_profesional_es_buscable_por_codigo_o_nombre(qtbot, conn):
    """Confirmado por la clienta: el selector de profesional buscable
    corre en todos los formularios del sistema, Grilla operativa
    incluida."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    completador = widget.campo_profesional.completer()
    assert isinstance(completador.model(), _ProxyBusquedaSinAcentos)


def test_filtro_profesional_pinta_azul(qtbot, conn):
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    indice = widget.campo_profesional.findData(id_virginia)
    widget.campo_profesional.setCurrentIndex(indice)

    clave = (id_consultorio, "Lunes", 9)
    assert widget._resultado[clave].color_aro == AZUL_OSCURO


def test_filtro_exclusivo_profesional_oculta_a_los_demas(qtbot, conn):
    """Sin activar el filtro exclusivo, la celda de otro profesional en
    otro horario del mismo consultorio se sigue viendo normal. Al
    activarlo con un profesional elegido, esa celda ajena queda en
    blanco — solo se ve lo del profesional filtrado."""
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    id_otro = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Otro", IdCodigo="R9",
    )
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_otro, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=14, HoraFin=15, VigenciaInicio="2026-01-01",
    )
    conn.commit()

    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    indice = widget.campo_profesional.findData(id_virginia)
    widget.campo_profesional.setCurrentIndex(indice)

    clave_propia = (id_consultorio, "Lunes", 9)
    clave_ajena = (id_consultorio, "Lunes", 14)
    assert widget._resultado[clave_ajena].codigo == "R9"  # sin filtro exclusivo, se ve

    widget.activar_filtro_exclusivo_profesional(True)
    assert widget._resultado[clave_propia].codigo == "R1"
    assert widget._resultado[clave_ajena].codigo is None  # con el filtro exclusivo, desaparece


def test_columna_se_ensancha_con_codigo_de_4_caracteres(qtbot, conn):
    _preparar(conn, codigo_virginia="R123")
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    ancho_corto = widget.fontMetrics().horizontalAdvance("A99") + 14
    assert widget.tabla.columnWidth(2) > ancho_corto  # columna 0=Tipo Bloque, 1=Horario, 2+=datos


def test_lista_unidad_ordena_por_piso_pb_ep_numerico(qtbot, conn):
    """Confirmado por la clienta: PB primero, después EP, después los
    pisos numéricos ascendentes (acá, alfabético dentro del mismo edificio
    ya que las unidades no comparten piso)."""
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    for departamento in ['7mo "L"', 'EP "K"', 'PB "D"', '1ro "A"']:
        obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento=departamento)
    conn.commit()

    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    nombres = [widget.lista_unidad.item(i).text() for i in range(widget.lista_unidad.count())]
    assert nombres == [
        "Todas las unidades", 'Ramos 1 - PB "D"', 'Ramos 1 - EP "K"', 'Ramos 1 - 1ro "A"', 'Ramos 1 - 7mo "L"',
    ]


def test_grilla_ordena_columnas_por_piso_pb_ep_numerico(qtbot, conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    ids_unidad = []
    for departamento in ['7mo "L"', 'PB "D"', 'EP "K"']:
        id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento=departamento)
        obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000)
        ids_unidad.append(id_unidad)
    conn.commit()

    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    columnas = widget._columnas(ids_unidad, ["Lunes"])
    assert [c["departamento"] for c in columnas] == ['PB "D"', 'EP "K"', '7mo "L"']


def test_cascada_edificio_a_unidad(qtbot, conn):
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    otro_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 2", IdLocalidad=_id_localidad(conn, "Ramos Mejía")
    )
    otra_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=otro_edificio, Departamento="2do B")
    obtener_repositorio(conn, "Consultorio").crear(IdUnidad=otra_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000)
    conn.commit()

    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget.lista_edificio.count() == 3  # "Todos los edificios" + 2 reales
    assert widget.lista_unidad.count() == 3  # "Todas las unidades" + 2 reales

    widget.lista_edificio.clearSelection()
    for i in range(widget.lista_edificio.count()):
        if widget.lista_edificio.item(i).text() == "Ramos 1":
            widget.lista_edificio.item(i).setSelected(True)

    assert widget.lista_unidad.count() == 2  # "Todas las unidades" + 1 real
    assert widget.lista_unidad.item(1).text() == 'Ramos 1 - 7mo "L"'


def test_sin_unidades_seleccionadas_deja_grilla_vacia(qtbot, conn):
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.lista_unidad.clearSelection()
    assert widget.tabla.rowCount() == 0
    assert widget._resultado == {}


def test_filtrar_por_unidad_acota_la_seleccion(qtbot, conn):
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    otro_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 2", IdLocalidad=_id_localidad(conn, "Ramos Mejía")
    )
    otra_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=otro_edificio, Departamento="2do B")
    obtener_repositorio(conn, "Consultorio").crear(IdUnidad=otra_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000)
    conn.commit()

    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert set(widget.ids_unidad_seleccionadas()) == {id_unidad, otra_unidad}

    widget.filtrar_por_unidad(id_unidad)
    assert widget.ids_unidad_seleccionadas() == [id_unidad]

    widget.filtrar_por_unidad(None)
    assert set(widget.ids_unidad_seleccionadas()) == {id_unidad, otra_unidad}


def test_filtrar_por_profesional_fija_y_limpia_el_campo(qtbot, conn):
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    clave = (id_consultorio, "Lunes", 9)
    widget.filtrar_por_profesional(id_virginia)
    assert widget._resultado[clave].color_aro == AZUL_OSCURO

    widget.filtrar_por_profesional(None)
    assert widget.campo_profesional.currentData() is None
    assert widget._resultado[clave].color_aro == BLANCO


def test_filtrar_por_dias_acota_la_seleccion(qtbot, conn):
    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert all(check.isChecked() for check in widget._checks_dia.values())

    widget.filtrar_por_dias(["Lunes", "Martes"])
    assert {dia for dia, check in widget._checks_dia.items() if check.isChecked()} == {"Lunes", "Martes"}

    widget.filtrar_por_dias([])
    assert all(not check.isChecked() for check in widget._checks_dia.values())

    widget.filtrar_por_dias(None)
    assert all(check.isChecked() for check in widget._checks_dia.values())


def test_dias_con_reserva_vigente(qtbot, conn):
    from app.gui.widgets.grilla_operativa import dias_con_reserva_vigente

    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    assert dias_con_reserva_vigente(conn, id_virginia) == ["Lunes"]
    assert dias_con_reserva_vigente(conn, None) == []

    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Sin Reserva")
    conn.commit()
    assert dias_con_reserva_vigente(conn, otro_profesional) == []


def test_unidades_con_reserva_incluye_aisladas(qtbot, conn):
    from app.gui.widgets.grilla_operativa import unidades_con_reserva

    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    # id_virginia ya tiene una reserva regular en id_unidad (armada por _preparar)
    assert unidades_con_reserva(conn, id_virginia) == [id_unidad]
    assert unidades_con_reserva(conn, None) == []

    # un profesional sin ninguna reserva regular, solo una aislada, igual aparece
    otro_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 2", IdLocalidad=_id_localidad(conn, "Ramos Mejía")
    )
    otra_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=otro_edificio, Departamento="2do B")
    otro_consultorio = obtener_repositorio(conn, "Consultorio").crear(IdUnidad=otra_unidad, NumeroConsultorio=1)
    solo_aislada = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Ajeno")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=solo_aislada, IdConsultorio=otro_consultorio, Fecha="2026-08-17", HoraInicio=9, HoraFin=10,
    )
    conn.commit()
    assert unidades_con_reserva(conn, solo_aislada) == [otra_unidad]


def test_dias_con_reserva_incluye_aisladas(qtbot, conn):
    from app.gui.widgets.grilla_operativa import dias_con_reserva

    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    assert dias_con_reserva(conn, id_virginia) == ["Lunes"]
    assert dias_con_reserva(conn, None) == []

    solo_aislada = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Ajeno")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=solo_aislada, IdConsultorio=id_consultorio, Fecha="2026-08-18", HoraInicio=9, HoraFin=10,
    )
    conn.commit()
    from app.negocio.dias import fecha_a_dia_semana
    from datetime import date

    assert dias_con_reserva(conn, solo_aislada) == [fecha_a_dia_semana(date(2026, 8, 18))]


def test_pares_dia_unidad_con_reserva_vigente(qtbot, conn):
    from app.gui.widgets.grilla_operativa import pares_dia_unidad_con_reserva_vigente

    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    otro_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 2", IdLocalidad=_id_localidad(conn, "Ramos Mejía")
    )
    otra_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=otro_edificio, Departamento="2do B")
    otro_consultorio = obtener_repositorio(conn, "Consultorio").crear(IdUnidad=otra_unidad, NumeroConsultorio=1)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_virginia, IdConsultorio=otro_consultorio, DiaSemana="Miércoles",
        HoraInicio=9, HoraFin=10, VigenciaInicio="2026-01-01",
    )
    conn.commit()

    # _preparar ya cargó Lunes en id_unidad; sumamos Miércoles en otra_unidad
    assert pares_dia_unidad_con_reserva_vigente(conn, id_virginia) == {
        ("Lunes", id_unidad), ("Miércoles", otra_unidad),
    }
    assert pares_dia_unidad_con_reserva_vigente(conn, None) == set()


def test_pares_dia_unidad_con_reserva_incluye_aisladas(qtbot, conn):
    from app.gui.widgets.grilla_operativa import pares_dia_unidad_con_reserva

    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    otro_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 2", IdLocalidad=_id_localidad(conn, "Ramos Mejía")
    )
    otra_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=otro_edificio, Departamento="2do B")
    otro_consultorio = obtener_repositorio(conn, "Consultorio").crear(IdUnidad=otra_unidad, NumeroConsultorio=1)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_virginia, IdConsultorio=otro_consultorio, Fecha="2026-08-18", HoraInicio=9, HoraFin=10,
    )
    conn.commit()

    from app.negocio.dias import fecha_a_dia_semana
    from datetime import date

    dia_aislada = fecha_a_dia_semana(date(2026, 8, 18))
    assert pares_dia_unidad_con_reserva(conn, id_virginia) == {
        ("Lunes", id_unidad), (dia_aislada, otra_unidad),
    }
    assert pares_dia_unidad_con_reserva(conn, None) == set()


def test_filtrar_por_pares_unidad_dia_evita_combinaciones_fantasma(qtbot, conn):
    """Sin la restricción por pares, cruzar el filtro de Unidad (ambas)
    con el de Día (ambos) mostraría también la unidad del miércoles bajo
    la columna del lunes (y viceversa), aunque el profesional no tenga
    nada ahí ese día — la restricción por pares evita esas columnas
    fantasma."""
    from app.negocio.dias import DIAS_SEMANA
    from app.gui.widgets.grilla_operativa import pares_dia_unidad_con_reserva_vigente

    id_edificio, id_unidad, id_consultorio, id_virginia = _preparar(conn)
    otro_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 2", IdLocalidad=_id_localidad(conn, "Ramos Mejía")
    )
    otra_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=otro_edificio, Departamento="2do B")
    otro_consultorio = obtener_repositorio(conn, "Consultorio").crear(IdUnidad=otra_unidad, NumeroConsultorio=1)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_virginia, IdConsultorio=otro_consultorio, DiaSemana="Miércoles",
        HoraInicio=9, HoraFin=10, VigenciaInicio="2026-01-01",
    )
    conn.commit()

    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    pares = pares_dia_unidad_con_reserva_vigente(conn, id_virginia)
    ids_unidad = sorted({u for _, u in pares})
    dias = sorted({d for d, _ in pares}, key=DIAS_SEMANA.index)
    widget.filtrar_por_unidades(ids_unidad)
    widget.filtrar_por_dias(dias)

    # sin restricción por pares: cruce completo, 2 unidades x 2 días = 4 columnas de datos
    assert widget.tabla.columnCount() - 2 == 4

    widget.filtrar_por_pares_unidad_dia(pares)
    # con la restricción: solo las 2 combinaciones reales
    assert widget.tabla.columnCount() - 2 == 2

    widget.filtrar_por_pares_unidad_dia(None)
    assert widget.tabla.columnCount() - 2 == 4


def test_fijar_titulo_filtros_cambia_el_titulo_del_panel(qtbot, conn):
    """Pensado para Oferta de consultorios, donde el panel funciona como
    referencia visual completa de la semana, no solo como filtros."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._panel_filtros.title() == "Filtros"

    widget.fijar_titulo_filtros("Grilla semanal")

    assert widget._panel_filtros.title() == "Grilla semanal"


def test_filtro_colapsable_foco_widget_es_el_boton_resumen(qtbot, conn):
    """La lista de multiselección arranca oculta (colapsada) — un
    widget invisible se saltea siempre en una cadena de Enter-avanza-
    foco, así que el que tiene que recibirlo es el botón-resumen,
    siempre visible."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._filtro_localidad.foco_widget() is widget._filtro_localidad._boton


def test_fijar_modo_deja_el_modo_y_bloquea_el_combo(qtbot, conn):
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    widget.fijar_modo("aislada")

    assert widget.combo_modo.currentData() == "aislada"
    assert widget.combo_modo.isEnabled() is False


# ----------------------------------------------------------- leyenda de colores

def test_leyenda_colores_oculta_por_defecto(qtbot, conn):
    """"Vista rápida" ya trae su propia leyenda debajo de la grilla
    completa — la que va embebida en el panel de Filtros del widget
    compartido arranca oculta, la revela quien la necesite (Reservas)."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._leyenda_colores.isHidden() is True


def _textos_leyenda_visibles(leyenda) -> list[str]:
    """`takeAt()` + `hide()` + `deleteLater()` (ver `LeyendaColores.
    actualizar`) saca los QLabel viejos de pantalla al toque, pero siguen
    siendo hijos de Qt hasta que el loop de eventos procesa el
    `deleteLater` — así que `findChildren` los sigue devolviendo. Filtrar
    por `isHidden()` es lo que realmente ve el usuario."""
    return [lbl.text() for lbl in leyenda.findChildren(QLabel) if not lbl.isHidden()]


def test_mostrar_leyenda_colores_la_revela_con_las_referencias_de_regular(qtbot, conn):
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores()
    assert widget._leyenda_colores.isHidden() is False
    textos = _textos_leyenda_visibles(widget._leyenda_colores)
    assert "Profesional filtrado." in textos
    assert "Se libera en el futuro." in textos  # propia de "regular"
    assert "Libre de reserva regular." not in textos  # propia de "aislada"


def test_muestras_de_la_leyenda_quedan_recuadradas_pegadas_a_su_contorno(qtbot, conn):
    """Punto #9.1.2 (SistemaDF v0.11.2026.10): cada muestra de color de
    "Referencias de colores" queda envuelta en un `QFrame` propio con
    `objectName="muestraLeyenda"`, para que el QSS de `estilos.py` le
    pinte un marco negro cerrado en las 4 caras. Bug real reportado con
    foto/video de la app real, aclarado después por la clienta: sin
    `setFixedSize` en ese `QFrame`, el grid layout lo estiraba a toda la
    celda (más ancha/alta que la muestra si algún vecino de esa columna
    pedía más lugar) — el borde quedaba alrededor de esa "celda
    invisible" más grande, no pegado al contorno real de la muestra
    ("dos rectángulos" en la foto). `marco_muestra.setFixedSize(...)`
    (mismo tamaño que la muestra que envuelve) ata el QFrame a ese
    tamaño exacto, sea cual sea el ancho real de la columna."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores()
    marcos = [
        w for w in widget._leyenda_colores.findChildren(QFrame) if w.objectName() == "muestraLeyenda"
    ]
    assert len(marcos) > 0
    for marco in marcos:
        muestra = marco.findChild(QWidget)
        assert muestra is not None
        assert marco.size() == muestra.size()


def test_leyenda_colores_sigue_al_cambio_de_modo(qtbot, conn):
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores()

    widget.combo_modo.setCurrentIndex(widget.combo_modo.findData("aislada"))

    textos = _textos_leyenda_visibles(widget._leyenda_colores)
    assert "Libre de reserva regular." in textos
    assert "Se libera en el futuro." not in textos


def test_mostrar_leyenda_colores_compacta_pasa_a_dos_columnas_y_muestra_mas_chica(qtbot, conn):
    """Pedido de la clienta al revisar Reservas: con `compacta=True` la
    leyenda entra a 2 columnas (en vez de 1) y la muestra de color se
    achica — para caber en el panel angosto de Filtros embebido ahí."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores(compacta=True)

    assert widget._leyenda_colores._columnas == 2
    assert widget._leyenda_colores._tamano_muestra == (28, 16)
    textos = _textos_leyenda_visibles(widget._leyenda_colores)
    assert "Profesional filtrado." in textos  # sigue mostrando todas las referencias


def test_mostrar_leyenda_colores_sin_compacta_mantiene_una_columna(qtbot, conn):
    """El resto de los usos (Oferta de consultorios) no pide `compacta` y
    tiene que seguir viéndose igual que siempre."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores()

    assert widget._leyenda_colores._columnas == 1
    assert widget._leyenda_colores._tamano_muestra == (40, 24)


def test_tamano_muestra_leyenda_devuelve_el_tamano_actual(qtbot, conn):
    """Pensado para que quien la use (Reservas aisladas) pueda calcular
    cuánto agrandar las muestras a partir del tamaño de hoy, sin acceder
    a `_leyenda_colores` desde afuera."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores(compacta=True)

    assert widget.tamano_muestra_leyenda() == (28, 16)


def test_agrandar_muestras_leyenda_cambia_el_tamano_y_refresca(qtbot, conn):
    """Pedido de la clienta al revisar Reservas aisladas: cuando la
    grilla se muestra completa y queda más alta que el panel de Filtros
    de al lado, la diferencia se reparte entre los "cuadraditos" de
    "Referencias de colores" (no se deja como hueco en blanco al final)
    — `agrandar_muestras_leyenda` cambia el tamaño Y refresca la leyenda
    de una sola vez (a diferencia de `fijar_tamano_muestra`, que solo
    guarda el valor nuevo, sin tocar lo ya dibujado)."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores(compacta=True)

    widget.agrandar_muestras_leyenda(28, 30)

    assert widget.tamano_muestra_leyenda() == (28, 30)
    muestras = widget._leyenda_colores.findChildren(QWidget)
    # Al menos una muestra ya construida con el tamaño nuevo (no solo
    # guardado para la próxima vez).
    assert any(m.height() == 30 and m.width() == 28 for m in muestras)


def test_fijar_ancho_etiqueta_leyenda_agranda_las_filas_que_wrappean(qtbot, conn):
    """Bug real detectado al revisar Oferta de consultorios (a una sola
    columna, con descripciones largas): sin esto, cada fila de la grilla
    se dimensiona con `QLabel.sizeHint()`, que devuelve el alto de una
    sola línea SIN WRAPEAR — con un texto más largo que el ancho final de
    la columna, la fila queda más baja de lo que el texto wrapeado
    necesita y, como `QLabel` centra verticalmente por default, el texto
    de más queda recortado arriba y abajo en vez de mostrarse completo.
    `fijar_ancho_etiqueta_leyenda` calcula el alto real a mano con
    `QFontMetrics` para un ancho puntual, sin depender de que Qt vuelva a
    propagar el `sizeHint` después del wrap."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores()  # una sola columna, texto sin achicar

    # Con un ancho angosto, va a necesitar varias líneas de wrap para las
    # descripciones más largas — sin el ancho fijado, `minimumHeight()`
    # se queda en el alto de una sola línea.
    widget.fijar_ancho_etiqueta_leyenda(100)

    etiquetas = [
        widget._leyenda_colores._layout.itemAtPosition(i, 1).widget()
        for i in range(widget._leyenda_colores._layout.rowCount())
        if widget._leyenda_colores._layout.itemAtPosition(i, 1) is not None
    ]
    # La descripción más larga necesita bastante más que una línea a 100px.
    assert max(e.minimumHeight() for e in etiquetas) > 30


def test_fijar_ancho_etiqueta_leyenda_no_afecta_si_no_se_llama(qtbot, conn):
    """Opt-in: el resto de los usos de esta grilla (Reservas) no llaman a
    `fijar_ancho_etiqueta_leyenda` y no tienen por qué verse afectados —
    sin ancho fijado, las etiquetas se siguen construyendo sin forzar
    ningún `minimumHeight` puntual."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores(compacta=True)

    assert widget._leyenda_colores._ancho_etiqueta is None


def test_fijar_tamano_fuente_leyenda_usa_setfont_no_solo_estilo(qtbot, conn):
    """Bug real detectado al armar Oferta de consultorios con dos tamaños
    de letra distintos (Regular/Aislada): un `setStyleSheet` de CSS
    cambia lo que Qt PINTA pero no lo que devuelve `QLabel.font()` — el
    `QFontMetrics` de `fijar_ancho_etiqueta` seguía midiendo con la letra
    VIEJA (más chica) mientras el texto se pintaba con la nueva (más
    grande), y el texto terminaba recortado arriba y abajo.
    `fijar_tamano_fuente_leyenda` usa `QLabel.setFont` en su lugar, así
    que el tamaño puesto ahí es el mismo que después mide `QFontMetrics`."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores()
    widget.fijar_ancho_etiqueta_leyenda(100)

    widget.fijar_tamano_fuente_leyenda(20)

    etiquetas = [
        widget._leyenda_colores._layout.itemAtPosition(i, 1).widget()
        for i in range(widget._leyenda_colores._layout.rowCount())
        if widget._leyenda_colores._layout.itemAtPosition(i, 1) is not None
    ]
    assert all(e.font().pixelSize() == 20 for e in etiquetas)
    # Con la letra más grande el alto mínimo calculado también crece
    # (mismo ancho de 100px, mucho más texto por línea a medir).
    alto_con_fuente_20 = max(e.minimumHeight() for e in etiquetas)
    widget.fijar_tamano_fuente_leyenda(10)
    etiquetas = [
        widget._leyenda_colores._layout.itemAtPosition(i, 1).widget()
        for i in range(widget._leyenda_colores._layout.rowCount())
        if widget._leyenda_colores._layout.itemAtPosition(i, 1) is not None
    ]
    alto_con_fuente_10 = max(e.minimumHeight() for e in etiquetas)
    assert alto_con_fuente_10 < alto_con_fuente_20


def test_agrandar_panel_filtros_cambia_el_ancho_maximo(qtbot, conn):
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._panel_filtros.maximumWidth() == 260

    widget.agrandar_panel_filtros(290)

    assert widget._panel_filtros.maximumWidth() == 290


def test_agrupar_dias_en_pares_arma_una_grilla_de_2_columnas(qtbot, conn):
    """Pedido de la clienta: el filtro "Día de la semana" pasa de una
    lista vertical a una grilla de 2 columnas, sin perder ninguno de los
    checks ya construidos (siguen siendo los mismos objetos, solo
    cambian de contenedor)."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    checks_antes = dict(widget._checks_dia)

    widget.agrupar_dias_en_pares()

    assert widget._checks_dia == checks_antes
    grid = widget._contenedor_dias.layout()
    assert isinstance(grid, QGridLayout)
    dias = list(widget._checks_dia)
    for i, dia in enumerate(dias):
        check = widget._checks_dia[dia]
        assert isinstance(check, QCheckBox)
        indice = grid.indexOf(check)
        fila, columna, _, _ = grid.getItemPosition(indice)
        assert (fila, columna) == (i // 2, i % 2)


def test_fijar_titulo_filtros_vacio_saca_el_titulo(qtbot, conn):
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._panel_filtros.title() == "Filtros"

    widget.fijar_titulo_filtros("")

    assert widget._panel_filtros.title() == ""


def test_renombrar_etiquetas_filtro_deja_profesional_como_estaba(qtbot, conn):
    """Pedido de la clienta al revisar Reservas: sin el título "Filtros",
    cada filtro individual pasa a nombrarse "Filtro de ..."; Profesional
    no lo pidió y se queda igual."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    widget.renombrar_etiquetas_filtro()

    assert widget._etiqueta_localidad.text() == "Filtro de localidad"
    assert widget._etiqueta_edificio.text() == "Filtro de edificio"
    assert widget._etiqueta_unidad.text() == "Filtro de unidad"
    assert widget._etiqueta_dia.text() == "Filtro de día de la semana"


def test_dar_stretch_a_detalle_pasa_el_estirado_de_la_grilla_al_cuadro_detalle(qtbot, conn):
    """Pedido de la clienta al revisar Reservas regulares ("que quede
    parejo" con la columna del formulario, más alta): en vez de que la
    grilla absorba cualquier alto de sobra (quedando con relleno en
    blanco debajo de la última hora), ese estirado pasa al cuadro
    "Detalle", que además deja de tener un alto máximo."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._layout_grilla.stretch(widget._layout_grilla.indexOf(widget.tabla)) == 1
    assert widget.texto_detalle.maximumHeight() == 90

    widget.dar_stretch_a_detalle()

    assert widget._layout_grilla.stretch(widget._layout_grilla.indexOf(widget.tabla)) == 0
    assert widget._layout_grilla.stretch(widget._layout_grilla.indexOf(widget.texto_detalle)) == 1
    assert widget.texto_detalle.maximumHeight() > 90


def test_achicar_detalle_baja_el_alto_maximo(qtbot, conn):
    """Pedido de la clienta al revisar Reservas aisladas: acá es la
    columna de la grilla (no la del formulario) la que sobra en alto, así
    que se achica el cuadro "Detalle" para recuperar lugar."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget.texto_detalle.maximumHeight() == 90

    widget.achicar_detalle(40)

    assert widget.texto_detalle.maximumHeight() == 40


def test_extraer_detalle_saca_la_etiqueta_y_el_texto_de_la_grilla(qtbot, conn):
    """Pedido de la clienta al revisar Reservas aisladas: "Detalle" pasa a
    ocupar todo el ancho de la grilla (Filtros + grid), en vez de la
    columna angosta de la grilla nomás — para eso, primero hay que
    sacarlo del layout donde vive por default."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._layout_grilla.indexOf(widget.etiqueta_detalle) != -1
    assert widget._layout_grilla.indexOf(widget.texto_detalle) != -1

    etiqueta, texto = widget.extraer_detalle()

    assert etiqueta is widget.etiqueta_detalle
    assert texto is widget.texto_detalle
    assert widget._layout_grilla.indexOf(widget.etiqueta_detalle) == -1
    assert widget._layout_grilla.indexOf(widget.texto_detalle) == -1


def test_alto_natural_filtros_devuelve_el_sizehint_del_panel_de_filtros(qtbot, conn):
    """Pensado para que quien use esta grilla (Reservas) pueda alinear la
    columna de la grilla contra el panel de Filtros sin acceder a
    `_panel_filtros` desde afuera — `sizeHint()`, no `.height()`, porque
    ese panel tiene un `addStretch()` final que infla su alto real más
    allá de su contenido visible."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    assert widget.alto_natural_filtros() == widget._panel_filtros.sizeHint().height()


def test_alto_natural_grilla_devuelve_el_sizehint_de_la_columna_de_la_grilla(qtbot, conn):
    """Análogo a `alto_natural_filtros`, pero para esta misma columna
    (Período/Visualización + la tabla) — pensado para pasarle a
    `limitar_alto_grilla` un tope "igual a lo que ya mide hoy" (Reservas
    regulares, que solo quiere dejarla scrolleable a futuro sin cambiar
    nada visible ahora) sin tener que acceder a `_panel_grilla` desde
    afuera."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    assert widget.alto_natural_grilla() == widget._panel_grilla.sizeHint().height()


def test_limitar_alto_grilla_con_el_alto_natural_no_cambia_nada(qtbot, conn):
    """Tope "igual a lo que ya mide hoy" (`alto_natural_grilla()`, más
    holgado que el alto real de la tabla porque incluye el margen de
    `layout_grilla`) — no debe achicar la tabla por debajo de su alto
    natural: mismo criterio que usa Reservas regulares para dejar la
    grilla scrolleable a futuro sin tocar nada visible ahora."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    alto_tabla_antes = widget.tabla.minimumHeight()
    alto_widget_antes = widget.sizeHint().height()

    widget.limitar_alto_grilla(widget.alto_natural_grilla())

    assert widget.tabla.minimumHeight() == alto_tabla_antes
    assert widget.maximumHeight() >= alto_widget_antes


def test_limitar_alto_grilla_con_un_tope_mas_chico_recorta_la_tabla_y_el_widget(qtbot, conn):
    """Tope MENOR al natural (Reservas aisladas, para alinear la grilla
    con el panel de Filtros de al lado): la tabla queda con alto fijo en
    ese tope (descontando la fila Período/Visualización y los márgenes
    de `layout_grilla`, que no existen del otro lado) y el widget entero
    también queda topeado en el valor pedido — sin este último, el
    widget seguía estirándose por fuera (ej. un `QSplitter`) más allá de
    su contenido real, dejando un hueco muerto antes de lo que venga
    después. Ver `test_gui_reservas.py` para la comprobación de punta a
    punta ("Detalle" pegado debajo de la grilla en Aisladas), acá solo
    se cubre lo que hace este método en sí."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    # La mitad del alto natural de la tabla asegura un recorte real, sin
    # depender de cuánto de `alto_natural_grilla()` se lleva el resto de
    # la columna (fila de controles, "Detalle" todavía sin extraer, etc.)
    # en este widget "crudo" (sin pasar por Reservas).
    tabla_natural = widget.tabla.minimumHeight()
    alto_tabla_esperado = tabla_natural // 2
    tope = widget._alto_fila_controles + alto_tabla_esperado

    widget.limitar_alto_grilla(tope)

    assert widget.maximumHeight() == tope
    assert widget.tabla.maximumHeight() == alto_tabla_esperado
    assert widget.tabla.minimumHeight() == alto_tabla_esperado


def test_reservar_alto_scroll_horizontal_suma_el_alto_de_la_barra(qtbot, conn):
    """Sin esto, el alto mínimo de la tabla alcanza justo para la suma de
    sus filas, sin dejarle lugar a la barra de scroll horizontal — que,
    al aparecer, le come al viewport el espacio de su propia altura,
    tapando la última fila con su línea inferior (bug real detectado en
    Oferta de consultorios: la última hora de la grilla, con la línea
    inferior incluida, quedaba tapada por la barra). Como la grilla ya
    tiene filas armadas al construirse (con `_preparar` ya cargado), el
    método tiene que reaplicar de una el alto extra — no alcanza con
    dejarlo para la próxima reconstrucción real, porque el modo
    "regular" es el default de `combo_modo` y `fijar_modo("regular")` no
    dispara ninguna reconstrucción (mismo criterio que
    `limitar_alto_grilla`, que también reaplica de una si la grilla ya
    tiene filas)."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget.tabla.rowCount() > 0
    alto_antes = widget.tabla.minimumHeight()

    widget.reservar_alto_scroll_horizontal()

    extra = widget.tabla.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
    assert widget.tabla.minimumHeight() == alto_antes + extra


def test_reservar_alto_scroll_horizontal_es_opt_in(qtbot, conn):
    """No afecta a un uso "crudo" de esta grilla compartida que no lo
    pida — mismo criterio que el resto de los métodos opt-in de este
    widget (Reservas regulares/aisladas y Oferta de consultorios sí lo
    llaman, ver `test_grillas_de_reservas_reservan_alto_para_el_scroll_
    horizontal` en `test_gui_reservas.py`)."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._reservar_alto_scroll_horizontal is False


def test_activar_filas_y_columnas_fijas_es_opt_in(qtbot, conn):
    """No afecta al resto de los usos de esta grilla compartida (Reservas,
    Novedades, Grilla semanal) — que no lo llaman."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    assert widget._filas_columnas_fijas is False
    assert widget._tabla_esquina is None
    assert widget._tabla_fila_fija is None
    assert widget._tabla_columna_fija is None


def test_activar_filas_y_columnas_fijas_arma_las_tres_tablas_con_las_dimensiones_correctas(qtbot, conn):
    """Pedido explícito de la clienta: Tipo de bloque/Horario (columnas) y
    Día de la semana/.../Consultorio (filas de encabezado) quedan siempre
    visibles al escrolear. `_tabla_esquina` cubre la intersección fija
    (filas de encabezado × columnas fijas), `_tabla_fila_fija` el resto
    de las filas de encabezado (mismas columnas de datos que `self.tabla`)
    y `_tabla_columna_fija` el resto de las columnas fijas (mismas filas
    de datos que `self.tabla`) — las tres del mismo tamaño que la porción
    de `self.tabla` que reemplazan."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    widget.activar_filas_y_columnas_fijas()

    filas_encabezado = widget._filas_encabezado_actual
    assert filas_encabezado > 0
    n_filas_datos = widget.tabla.rowCount() - filas_encabezado
    n_columnas_datos = widget.tabla.columnCount() - 2

    assert widget._tabla_esquina.rowCount() == filas_encabezado
    assert widget._tabla_esquina.columnCount() == 2
    assert widget._tabla_fila_fija.rowCount() == filas_encabezado
    assert widget._tabla_fila_fija.columnCount() == n_columnas_datos
    assert widget._tabla_columna_fija.rowCount() == n_filas_datos
    assert widget._tabla_columna_fija.columnCount() == 2


def test_activar_filas_y_columnas_fijas_duplica_el_contenido(qtbot, conn):
    """El texto de cada celda fija (etiqueta de encabezado, Tipo de
    bloque, Horario) tiene que coincidir entre `self.tabla` y la tabla
    fija que la duplica — sin esto, las tablas fijas quedarían vacías o
    con contenido viejo mientras `self.tabla` (tapada por ellas) muestra
    lo real."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)

    widget.activar_filas_y_columnas_fijas()

    def _texto(tabla, fila, col) -> str:
        return tabla.cellWidget(fila, col)._texto

    filas_encabezado = widget._filas_encabezado_actual
    # Etiqueta de la primera fila de encabezado ("Día de la semana"),
    # fusionada en `self.tabla` en las columnas 0-1 — en `_tabla_esquina`
    # arranca en su propia columna 0.
    assert _texto(widget._tabla_esquina, 0, 0) == _texto(widget.tabla, 0, 0)
    # Un valor agrupado de esa misma fila (columna de datos 0, la primera
    # después de Tipo de bloque/Horario) — en `_tabla_fila_fija` arranca
    # en su propia columna 0.
    assert _texto(widget._tabla_fila_fija, 0, 0) == _texto(widget.tabla, 0, 2)
    # "Tipo de bloque" de la primera fila de datos — en `_tabla_columna_
    # fija` arranca en su propia fila 0.
    assert _texto(widget._tabla_columna_fija, 0, 0) == _texto(widget.tabla, filas_encabezado, 0)
    assert _texto(widget._tabla_columna_fija, 0, 1) == _texto(widget.tabla, filas_encabezado, 1)


def test_activar_filas_y_columnas_fijas_sincroniza_el_scroll(qtbot, conn):
    """El scroll de `self.tabla` (horizontal y vertical) se reenvía tal
    cual, sin ningún descuento, a las tablas fijas correspondientes —
    ninguna fila/columna de `self.tabla` se oculta (se probó ocultarlas
    para no necesitar este reenvío directo y resultó un error real: Qt
    reacomoda el contenido visible para no dejar hueco donde antes había
    algo oculto, corriendo las filas/columnas de datos hacia la zona que
    debía quedar tapada por la tabla fija), así que el mismo valor de
    scroll siempre corresponde a la misma columna/fila visible en las dos
    tablas."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.activar_filas_y_columnas_fijas()

    hbar = widget.tabla.horizontalScrollBar()
    if hbar.maximum() > 0:
        hbar.setValue(hbar.maximum())
        assert widget._tabla_fila_fija.horizontalScrollBar().value() == hbar.maximum()

    vbar = widget.tabla.verticalScrollBar()
    widget.limitar_alto_grilla(widget.alto_natural_grilla() // 2)
    if vbar.maximum() > 0:
        vbar.setValue(vbar.maximum())
        assert widget._tabla_columna_fija.verticalScrollBar().value() == vbar.maximum()


def test_activar_filas_y_columnas_fijas_geometria_cubre_la_esquina_del_viewport(qtbot, conn):
    """Las tres tablas fijas quedan superpuestas en la esquina superior
    izquierda del viewport de `self.tabla`: `_tabla_esquina` en el
    origen, `_tabla_fila_fija` a su derecha (mismo alto) y `_tabla_
    columna_fija` debajo (mismo ancho) — así tapan, con el contenido
    correcto, la porción que tiene que quedar fija."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.show()
    qtbot.waitExposed(widget)
    widget.activar_filas_y_columnas_fijas()

    origen = widget.tabla.viewport().pos()
    esquina = widget._tabla_esquina.geometry()
    fila_fija = widget._tabla_fila_fija.geometry()
    columna_fija = widget._tabla_columna_fija.geometry()

    assert esquina.topLeft() == origen
    assert esquina.width() > 0 and esquina.height() > 0
    assert fila_fija.top() == esquina.top()
    assert fila_fija.left() == esquina.right() + 1
    assert fila_fija.height() == esquina.height()
    assert columna_fija.left() == esquina.left()
    assert columna_fija.top() == esquina.bottom() + 1
    assert columna_fija.width() == esquina.width()


def test_agregar_widgets_debajo_de_leyenda_quedan_despues_y_antes_del_stretch(qtbot, conn):
    """Pedido de la clienta al revisar Oferta de consultorios: los tres
    botones de acción se mudan al panel de Filtros, debajo de
    "Referencias de colores" — se insertan justo antes del
    `addStretch()` final de `layout_filtros`, así ese stretch sigue
    absorbiendo el resto del alto disponible después de los widgets
    nuevos, en vez de quedar "atrapado" entre la leyenda y los botones."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.mostrar_leyenda_colores()
    boton_1 = QPushButton("Uno")
    boton_2 = QPushButton("Dos")

    widget.agregar_widgets_debajo_de_leyenda(boton_1, boton_2)

    layout = widget._panel_filtros.layout()
    indice_leyenda = layout.indexOf(widget._leyenda_colores)
    indice_1 = layout.indexOf(boton_1)
    indice_2 = layout.indexOf(boton_2)
    assert indice_leyenda < indice_1 < indice_2 < layout.count() - 1  # el último item sigue siendo el stretch
    assert boton_1.parentWidget() is widget._panel_filtros


def test_widgets_filtro_para_foco_devuelve_el_orden_visual_completo(qtbot, conn):
    """`widgets_filtro_para_foco` (opt-in, usada por Reservas) tiene que
    devolver, en orden de arriba a abajo, los botones-resumen de los tres
    filtros colapsables, cada check de día (en el mismo orden que
    `_checks_dia`, que es el que usa `agrupar_dias_en_pares` para la
    grilla de 2 columnas) y el combo de Profesional al final — ninguno de
    los widgets reales (las listas internas de los colapsables, que
    arrancan ocultas) debe colarse."""
    _preparar(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.agrupar_dias_en_pares()

    orden = widget.widgets_filtro_para_foco()

    assert orden[0] is widget._filtro_localidad.foco_widget()
    assert orden[1] is widget._filtro_edificio.foco_widget()
    assert orden[2] is widget._filtro_unidad.foco_widget()
    dias_esperados = list(widget._checks_dia.values())
    assert orden[3 : 3 + len(dias_esperados)] == dias_esperados
    assert orden[-1] is widget.campo_profesional


# ------------------------------------------------- filtro colapsable: auto-cierre


def _preparar_dos_localidades(conn):
    """Dos localidades reales (más "Todas las localidades") para poder
    probar selección múltiple en `lista_localidad`."""
    _preparar(conn)
    id_edificio_2 = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 2", IdLocalidad=_id_localidad(conn, "Haedo")
    )
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_2, Departamento="PB")
    conn.commit()


def test_filtro_colapsable_se_contrae_al_elegir_un_unico_valor(qtbot, conn):
    """Pedido de la clienta al revisar Grilla semanal: elegir un único
    valor en Localidad/Edificio/Unidad carga el campo Y contrae el menú
    colapsable solo, sin tener que volver a tocar el botón-resumen —
    mismo mecanismo en todos los filtros colapsables del sistema."""
    _preparar_dos_localidades(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    lista = widget.lista_localidad
    widget._filtro_localidad._boton.setChecked(True)
    lista.setVisible(True)

    lista.clearSelection()
    lista.item(1).setSelected(True)  # un único valor real (no "Todas")

    assert lista.isHidden() is True
    assert widget._filtro_localidad._boton.isChecked() is False
    assert widget._filtro_localidad._boton.text() == lista.item(1).text()


def test_filtro_colapsable_no_se_contrae_con_seleccion_multiple(qtbot, conn):
    """Si queda más de un valor tildado (Ctrl+clic en curso), el menú se
    deja desplegado — contraerlo en cada clic rompería la selección
    múltiple."""
    _preparar_dos_localidades(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    lista = widget.lista_localidad
    lista.blockSignals(True)
    lista.clearSelection()
    lista.item(1).setSelected(True)
    lista.blockSignals(False)
    widget._filtro_localidad._boton.setChecked(True)
    lista.setVisible(True)  # desplegada a mano, como si el usuario la hubiera vuelto a abrir

    lista.item(2).setSelected(True)  # Ctrl+clic sumando un segundo valor

    assert lista.isHidden() is False


# --------------------------------------------- líneas de unidad/día (color nuevo)


def _preparar_dos_unidades_mismo_dia(conn):
    """Dos consultorios, cada uno en su propia Unidad, mismo Edificio —
    para poder distinguir un límite de UNIDAD (sin cambio de día) de un
    límite de DÍA."""
    id_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 1", IdLocalidad=_id_localidad(conn, "Ramos Mejía")
    )
    id_unidad_1 = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="7mo")
    id_consultorio_1 = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad_1, NumeroConsultorio=7, ValorHoraRegularActual=1000,
    )
    id_unidad_2 = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="9no")
    obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad_2, NumeroConsultorio=1, ValorHoraRegularActual=1000,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Test", IdCodigo="R1")
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio_1, DiaSemana="Lunes",
        HoraInicio=9, HoraFin=10, VigenciaInicio="2026-01-01",
    )
    conn.commit()


def test_separacion_de_unidad_usa_el_color_intermedio_no_el_negro_de_dia(qtbot, conn):
    """Pedido de la clienta: la línea que separa dos unidades DENTRO del
    mismo día (ej. consultorio de un piso con el de otro) usa un color
    intermedio nuevo, distinto de la línea negra gruesa que separa
    días."""
    from app.gui.widgets.grilla_operativa import _COL_DATOS_INICIO

    _preparar_dos_unidades_mismo_dia(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.filtrar_por_dias(["Lunes"])  # dos columnas nomás: consultorio 7 y consultorio (unidad 9no)

    # Con una sola localidad y un solo edificio, filas_encabezado = 3
    # (Día de la semana, Unidad, Consultorio) — ver `_construir_tabla`.
    fila_consultorio = 2
    celda_consultorio_0 = widget.tabla.cellWidget(fila_consultorio, _COL_DATOS_INICIO)
    assert "right_medio" in celda_consultorio_0._bordes
    assert "right" not in celda_consultorio_0._bordes

    fila_dato = fila_consultorio + 1  # primera hora de la grilla
    celda_dato_0 = widget.tabla.cellWidget(fila_dato, _COL_DATOS_INICIO)
    assert "right_medio" in celda_dato_0._bordes
    assert "right" not in celda_dato_0._bordes


def test_fila_dia_de_la_semana_separa_con_el_color_intermedio(qtbot, conn):
    """Pedido de la clienta: la fila "Día de la semana" (la de más
    arriba) se separa del resto de las filas de encabezado (Unidad/
    Consultorio) con el mismo color intermedio nuevo."""
    from app.gui.widgets.grilla_operativa import _COL_TIPO_BLOQUE

    _preparar_dos_unidades_mismo_dia(conn)
    widget = GrillaOperativaWidget(conn)
    qtbot.addWidget(widget)
    widget.filtrar_por_dias(["Lunes"])

    etiqueta_dia = widget.tabla.cellWidget(0, _COL_TIPO_BLOQUE)
    assert "bottom_medio" in etiqueta_dia._bordes
