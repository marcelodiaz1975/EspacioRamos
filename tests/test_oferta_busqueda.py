import pytest

from app.negocio.oferta_busqueda import (
    AMARILLO,
    COMBINAR_MISMA_UNIDAD,
    COMBINAR_MISMO_EDIFICIO,
    NARANJA,
    SIN_COMBINAR,
    VERDE,
    Busqueda,
    CriteriosGlobales,
    resolver_busqueda,
)
from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.repositorio.registro import obtener_repositorio

ANIO, MES = 2026, 8


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _crear_edificio(conn, nombre="Ramos 1"):
    return obtener_repositorio(conn, "Edificio").crear(Nombre=nombre)


def _crear_unidad(conn, id_edificio, departamento):
    return obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento=departamento)


def _crear_consultorio(conn, id_unidad, numero, **kwargs):
    return obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_unidad, NumeroConsultorio=numero, **kwargs)


def _ocupar_regular(conn, id_consultorio, dia, hora_inicio, hora_fin, vigencia_inicio="2020-01-01", vigencia_fin=None):
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ocupante")
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana=dia,
        HoraInicio=hora_inicio, HoraFin=hora_fin, VigenciaInicio=vigencia_inicio, VigenciaFin=vigencia_fin,
    )
    return id_prof


def _ocupar_aislada(conn, id_consultorio, fecha, hora_inicio, hora_fin):
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ocupante")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha=fecha, HoraInicio=hora_inicio, HoraFin=hora_fin,
    )


def test_regular_verde_un_consultorio_cubre_todo(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11)

    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    alt = resultado.alternativas[0]
    assert alt.fecha is None
    assert len(alt.opciones) == 1
    assert alt.opciones[0].color == VERDE
    assert alt.opciones[0].tramos[0].id_consultorio == id_consultorio


def test_regular_reporta_todas_las_opciones_verdes(conn):
    """Si más de un consultorio puede cubrir el bloque por sí solo, se
    reportan TODAS las opciones, no solo la primera."""
    id_edificio = _crear_edificio(conn)
    id_unidad1 = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_unidad2 = _crear_unidad(conn, id_edificio, '3ro "B"')
    id_c1 = _crear_consultorio(conn, id_unidad1, 1)
    id_c2 = _crear_consultorio(conn, id_unidad2, 1)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)

    alt = resultado.alternativas[0]
    assert len(alt.opciones) == 2
    assert all(op.color == VERDE for op in alt.opciones)
    ids_ofrecidos = {op.tramos[0].id_consultorio for op in alt.opciones}
    assert ids_ofrecidos == {id_c1, id_c2}


def test_regular_exige_todos_los_dias_pedidos(conn):
    """Si un día pedido no tiene cobertura, la búsqueda entera queda sin
    alternativas (regular: todos los días tienen que coincidir)."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    _ocupar_regular(conn, id_consultorio, "Martes", 9, 11)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes", "Martes"], hora_desde=9, hora_hasta=11,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert resultado.alternativas == []


def test_regular_no_ofrece_un_consultorio_si_ninguna_ocurrencia_del_dia_esta_libre_este_mes(conn):
    """Bug real reportado por la clienta, con su base real adjunta para
    investigar: "Estoy generando una oferta por opciones de una hora
    los viernes entre 15 y 18hs. Tengo un consultorio... que se libera
    en enero, la consulta es a partir de diciembre, me lo está
    mostrando como alternativa. No tendría que hacerlo."

    Reserva de los viernes con `VigenciaFin` el 31/12/2026 (un jueves):
    el último viernes antes de esa fecha es el 25/12, el próximo ya es
    1/1/2027 — ningún viernes de diciembre queda libre, por más que
    `VigenciaFin` caiga dentro de diciembre (el mes buscado)."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    _ocupar_regular(conn, id_consultorio, "Viernes", 15, 18, vigencia_fin="2026-12-31")

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde="2026-12-01", fecha_hasta=None, dias=["Viernes"], hora_desde=15, hora_hasta=18)
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert resultado.alternativas == []

    # a partir de enero (primer viernes ya liberado del todo) sí se ofrece.
    busqueda_enero = Busqueda(fecha_desde="2027-01-01", fecha_hasta=None, dias=["Viernes"], hora_desde=15, hora_hasta=18)
    resultado_enero = resolver_busqueda(conn, globales, busqueda_enero)
    assert len(resultado_enero.alternativas) == 1
    assert resultado_enero.alternativas[0].opciones[0].tramos[0].id_consultorio == id_consultorio


def test_regular_ofrece_un_consultorio_si_la_ultima_ocurrencia_del_dia_coincide_con_la_liberacion(conn):
    """Caso borde opuesto al de arriba: si la última ocurrencia del día
    pedido dentro del mes buscado ya cae DESPUÉS de que termina la
    reserva vieja, ese día ya está libre — se sigue ofreciendo este
    mismo mes."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    # lunes 31/08/2026 es el último lunes de agosto; la reserva termina
    # el lunes anterior (24/08) -> el 31/08 ya está libre.
    _ocupar_regular(conn, id_consultorio, "Lunes", 14, 16, vigencia_fin="2026-08-24")

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde="2026-08-01", fecha_hasta=None, dias=["Lunes"], hora_desde=14, hora_hasta=16)
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert len(resultado.alternativas) == 1
    assert resultado.alternativas[0].opciones[0].tramos[0].id_consultorio == id_consultorio


def test_aislada_alternativas_no_requieren_todas_las_fechas(conn):
    """Aislada: alcanza con que ALGUNAS fechas del rango tengan cobertura,
    no todas."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    # 2026-08-03 es lunes, 2026-08-10 es el lunes siguiente.
    _ocupar_aislada(conn, id_consultorio, "2026-08-03", 9, 11)

    globales = CriteriosGlobales(tipo_busqueda="Aislada", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde="2026-08-03", fecha_hasta="2026-08-10", dias=["Lunes"], hora_desde=9, hora_hasta=11,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    assert resultado.alternativas[0].fecha == "2026-08-10"


def test_aislada_ofrece_horario_regular_liberado_por_ausencia(conn):
    """Pedido explícito de la clienta: la búsqueda de disponibilidad de
    horas aisladas tiene que contemplar las ausencias del profesional
    regular — si está ausente esa fecha puntual, el horario regular
    queda libre para ofrecerse como aislada, mismo criterio que ya
    aplica `verificar_conflictos_aislada` al cargar una reserva aislada
    a mano."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    id_prof = _ocupar_regular(conn, id_consultorio, "Lunes", 9, 11)  # 2026-08-03 es lunes
    obtener_repositorio(conn, "Ausencia").crear(
        IdProfesional=id_prof, FechaDesde="2026-08-03", FechaHasta="2026-08-03", Motivo="Ausencia",
    )

    globales = CriteriosGlobales(tipo_busqueda="Aislada", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde="2026-08-03", fecha_hasta="2026-08-03", dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    assert resultado.alternativas[0].fecha == "2026-08-03"


def test_aislada_ofrece_horario_regular_liberado_por_vacacion(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    id_prof = _ocupar_regular(conn, id_consultorio, "Lunes", 9, 11)  # 2026-08-03 es lunes
    obtener_repositorio(conn, "Vacacion").crear(IdProfesional=id_prof, FechaDesde="2026-08-03", FechaHasta="2026-08-10")

    globales = CriteriosGlobales(tipo_busqueda="Aislada", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde="2026-08-03", fecha_hasta="2026-08-03", dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    assert resultado.alternativas[0].fecha == "2026-08-03"


def test_aislada_ofrece_horario_regular_liberado_por_licencia(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    id_prof = _ocupar_regular(conn, id_consultorio, "Lunes", 9, 11)  # 2026-08-03 es lunes
    id_tipo_licencia = obtener_repositorio(conn, "TipoLicencia").listar()[0]["IdTipoLicencia"]
    obtener_repositorio(conn, "Licencia").crear(
        IdProfesional=id_prof, IdTipoLicencia=id_tipo_licencia, FechaDesde="2026-08-03", FechaHasta="2026-08-03",
    )

    globales = CriteriosGlobales(tipo_busqueda="Aislada", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde="2026-08-03", fecha_hasta="2026-08-03", dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    assert resultado.alternativas[0].fecha == "2026-08-03"


def test_aislada_ofrece_horario_regular_liberado_por_feriado(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    _ocupar_regular(conn, id_consultorio, "Lunes", 9, 11)  # 2026-08-03 es lunes
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-03", Tipo="Feriado nacional", Activo=1)

    globales = CriteriosGlobales(tipo_busqueda="Aislada", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde="2026-08-03", fecha_hasta="2026-08-03", dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    assert resultado.alternativas[0].fecha == "2026-08-03"


def test_aislada_no_ofrece_horario_regular_sin_ninguna_excepcion(conn):
    """Caso base de los cuatro tests de arriba: sin ausencia/vacación/
    licencia/feriado, el horario regular sigue ocupado como siempre."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    _ocupar_regular(conn, id_consultorio, "Lunes", 9, 11)  # 2026-08-03 es lunes

    globales = CriteriosGlobales(tipo_busqueda="Aislada", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde="2026-08-03", fecha_hasta="2026-08-03", dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert resultado.alternativas == []


def test_sin_combinar_rechaza_cobertura_combinada(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_c1 = _crear_consultorio(conn, id_unidad, 1)
    id_c2 = _crear_consultorio(conn, id_unidad, 2)
    _ocupar_regular(conn, id_c1, "Lunes", 10, 11)
    _ocupar_regular(conn, id_c2, "Lunes", 9, 10)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
        combinacion=SIN_COMBINAR,
    )
    assert resolver_busqueda(conn, globales, busqueda).alternativas == []

    busqueda.combinacion = COMBINAR_MISMO_EDIFICIO
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert len(resultado.alternativas) == 1
    assert resultado.alternativas[0].opciones[0].color == AMARILLO


def test_combinar_misma_unidad_no_salta_a_otra_unidad(conn):
    """Con COMBINAR_MISMA_UNIDAD, si la unidad elegida para el primer
    tramo se queda sin consultorios libres, la cobertura falla en vez de
    saltar a otra unidad — aunque, SIN esa restricción (mismo edificio),
    la combinación cruzando unidades sí resolvería el bloque."""
    id_edificio = _crear_edificio(conn)
    id_unidad1 = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_unidad2 = _crear_unidad(conn, id_edificio, '3ro "B"')
    id_c1 = _crear_consultorio(conn, id_unidad1, 1)
    id_c2 = _crear_consultorio(conn, id_unidad2, 1)
    # Ninguno de los dos consultorios cubre 9-11 solo: c1 libre a las 9,
    # ocupado a las 10; c2 al revés. Combinando c1(9)+c2(10) se cubriría
    # todo el rango, pero eso cruza de unidad.
    _ocupar_regular(conn, id_c1, "Lunes", 10, 11)
    _ocupar_regular(conn, id_c2, "Lunes", 9, 10)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])

    busqueda_misma_unidad = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
        combinacion=COMBINAR_MISMA_UNIDAD,
    )
    assert resolver_busqueda(conn, globales, busqueda_misma_unidad).alternativas == []

    busqueda_mismo_edificio = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
        combinacion=COMBINAR_MISMO_EDIFICIO,
    )
    resultado = resolver_busqueda(conn, globales, busqueda_mismo_edificio)
    assert resultado.alternativas[0].opciones[0].color == NARANJA


def test_combinacion_nunca_cruza_edificios(conn):
    """Con 2 edificios en el alcance, cada uno es un canal independiente:
    si ninguno solo puede cubrir todo el rango, la búsqueda no combina
    consultorios entre ambos (no existe un color "naranja entre
    edificios" ni equivalente a rojo)."""
    id_edificio1 = _crear_edificio(conn, "Ramos 1")
    id_edificio2 = _crear_edificio(conn, "Ramos 2")
    id_unidad1 = _crear_unidad(conn, id_edificio1, '7mo "L"')
    id_unidad2 = _crear_unidad(conn, id_edificio2, '3ro "B"')
    id_c1 = _crear_consultorio(conn, id_unidad1, 1)
    id_c2 = _crear_consultorio(conn, id_unidad2, 1)
    _ocupar_regular(conn, id_c1, "Lunes", 10, 11)
    _ocupar_regular(conn, id_c2, "Lunes", 9, 10)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio1, id_edificio2])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
    )
    assert resolver_busqueda(conn, globales, busqueda).alternativas == []


def test_cantidad_horas_minimas_encuentra_subrango(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    _ocupar_regular(conn, id_consultorio, "Lunes", 9, 11)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=13,
        cantidad_horas_minimas=2,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert len(resultado.alternativas) == 1
    tramo = resultado.alternativas[0].opciones[0].tramos[0]
    assert (tramo.hora_inicio, tramo.hora_fin) == (11, 13)


def test_cantidad_horas_minimas_ofrece_el_bloque_mas_grande_no_solo_el_minimo(conn):
    """Pedido explícito de la clienta: "solo con una hora alcanza para
    cubrir el pedido" no significa ofrecer apenas esa hora — tiene que
    ofrecer el bloque real más grande que haya, siempre dentro del rango
    buscado (nunca afuera). Libre de 9 a 12 (ocupado recién a partir de
    las 12) dentro de una búsqueda de 9 a 13 con 1 hora mínima: se
    ofrece el bloque entero 9-12, no solo 9-10."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    _ocupar_regular(conn, id_consultorio, "Lunes", 12, 13)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=13,
        cantidad_horas_minimas=1,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert len(resultado.alternativas) == 1
    tramo = resultado.alternativas[0].opciones[0].tramos[0]
    assert (tramo.hora_inicio, tramo.hora_fin) == (9, 12)


def test_cantidad_horas_minimas_nunca_ofrece_horas_fuera_del_rango_buscado(conn):
    """El bloque real libre es más grande que lo buscado (libre de 8 a
    13), pero la búsqueda pidió desde las 9: no tiene que ofrecer la
    hora de las 8, aunque esté libre — se respeta siempre el rango
    pedido como techo."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    _crear_consultorio(conn, id_unidad, 1)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=13,
        cantidad_horas_minimas=1,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert len(resultado.alternativas) == 1
    tramo = resultado.alternativas[0].opciones[0].tramos[0]
    assert (tramo.hora_inicio, tramo.hora_fin) == (9, 13)


def test_opciones_ordenadas_por_localidad_edificio_unidad_consultorio(conn):
    """Pedido explícito de la clienta: orden de los consultorios ofrecidos
    (PDF y texto de WhatsApp) por localidad, luego edificio, luego unidad
    (letras tipo PB/EP antes que los pisos numéricos, `clave_orden_unidad`
    — mismo criterio ya usado en el resto del sistema), luego consultorio.
    Acá se verifica directo sobre `alt.opciones`, antes de que el PDF/texto
    lo consuman — los tres consumen la misma lista ya ordenada."""
    id_loc_haedo = obtener_repositorio(conn, "Localidad").crear(Localidad="Haedo")
    id_loc_ramos = obtener_repositorio(conn, "Localidad").crear(Localidad="Ramos Mejía")

    id_edificio_imperio = obtener_repositorio(conn, "Edificio").crear(Nombre="Imperio", IdLocalidad=id_loc_ramos)
    id_unidad_3b = _crear_unidad(conn, id_edificio_imperio, '3 "B"')
    id_c_3b = _crear_consultorio(conn, id_unidad_3b, 1)
    id_unidad_pb = _crear_unidad(conn, id_edificio_imperio, 'PB "A"')
    id_c_pb = _crear_consultorio(conn, id_unidad_pb, 2)

    id_edificio_sol = obtener_repositorio(conn, "Edificio").crear(Nombre="Sol", IdLocalidad=id_loc_haedo)
    id_unidad_sol = _crear_unidad(conn, id_edificio_sol, '1 "A"')
    id_c_sol = _crear_consultorio(conn, id_unidad_sol, 5)

    globales = CriteriosGlobales(
        tipo_busqueda="Regular", ids_edificio=[id_edificio_imperio, id_edificio_sol],
    )
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)

    ids_en_orden = [op.tramos[0].id_consultorio for op in resultado.alternativas[0].opciones]
    assert ids_en_orden == [id_c_sol, id_c_pb, id_c_3b]


def test_cantidad_horas_minimas_ofrece_el_bloque_propio_de_cada_consultorio(conn):
    """Bug real reportado por la clienta: "si yo tengo un consultorio
    libre entre 8 y 18hs y otro entre 8 y 14hs, pongo una búsqueda para
    ese día de 9 a 18hs, con 4 horas alcanza... me tendría que poner
    ambos consultorios como alternativa, uno me tendría que decir de 9 a
    18hs, y otro de 9 a 14hs, solo me pone el de 9 a 18hs". Antes, al
    encontrar una opción con el rango completo (9-18hs, el consultorio
    libre todo el día), la búsqueda se quedaba ahí y nunca llegaba a
    ofrecer el bloque más corto (9-14hs) del segundo consultorio, aunque
    también cumplía el mínimo de 4 horas pedido."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_libre_todo_el_dia = _crear_consultorio(conn, id_unidad, 1)
    id_libre_hasta_las_14 = _crear_consultorio(conn, id_unidad, 2)
    _ocupar_regular(conn, id_libre_hasta_las_14, "Lunes", 14, 18)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=18,
        cantidad_horas_minimas=4,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    opciones = resultado.alternativas[0].opciones
    assert len(opciones) == 2
    assert all(op.color == VERDE for op in opciones)
    bloques = {op.tramos[0].id_consultorio: (op.tramos[0].hora_inicio, op.tramos[0].hora_fin) for op in opciones}
    assert bloques == {id_libre_todo_el_dia: (9, 18), id_libre_hasta_las_14: (9, 14)}


def test_cantidad_horas_minimas_consultorio_que_no_llega_al_minimo_no_se_ofrece(conn):
    """El consultorio que ni siquiera llega al mínimo pedido (3 horas
    libres, contra un mínimo de 4) no se ofrece como alternativa — ni con
    su bloque corto ni de ninguna otra forma."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_libre_todo_el_dia = _crear_consultorio(conn, id_unidad, 1)
    id_libre_3_horas = _crear_consultorio(conn, id_unidad, 2)
    _ocupar_regular(conn, id_libre_3_horas, "Lunes", 12, 18)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=18,
        cantidad_horas_minimas=4,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    opciones = resultado.alternativas[0].opciones
    assert len(opciones) == 1
    assert opciones[0].tramos[0].id_consultorio == id_libre_todo_el_dia


def test_cantidad_horas_minimas_ofrece_los_dos_bloques_de_un_mismo_consultorio(conn):
    """Bug real reportado por la clienta, con su base real: pedido de una
    hora regular viernes de 15 a 18hs. El consultorio 3 de "15 'H'"
    tenía 15-16 libre, 16-17 ocupado por otro profesional y 17-18 recién
    liberado (una reserva que terminaba a fin del mes activo) — el
    sistema solo ofrecía 15-16 (el primer bloque que alcanzaba el
    mínimo) y nunca el 17-18, justo el que se había liberado y que le
    importaba ofrecer. Un consultorio con dos ventanas libres separadas
    por un tramo ocupado en el medio tiene que ofrecer LAS DOS, no solo
    la primera."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '15 "H"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 3)
    _ocupar_regular(conn, id_consultorio, "Viernes", 16, 17)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Viernes"], hora_desde=15, hora_hasta=18,
        cantidad_horas_minimas=1,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1
    opciones = resultado.alternativas[0].opciones
    bloques = sorted((op.tramos[0].hora_inicio, op.tramos[0].hora_fin) for op in opciones)
    assert bloques == [(15, 16), (17, 18)]
    assert all(op.tramos[0].id_consultorio == id_consultorio for op in opciones)


def test_valor_maximo_hora_descarta_consultorios_caros(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    _crear_consultorio(conn, id_unidad, 1, ValorHoraRegularActual=5000)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
        valor_maximo_hora=3000,
    )
    assert resolver_busqueda(conn, globales, busqueda).alternativas == []


def test_sillones_y_tamano_filtran_candidatos(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    _crear_consultorio(conn, id_unidad, 1, Sillones=0, TamanoClasificacion="chico")
    id_c_grande = _crear_consultorio(conn, id_unidad, 2, Sillones=1, TamanoClasificacion="grande")

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
        sillones=True, tamano="grande",
    )
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert resultado.alternativas[0].opciones[0].tramos[0].id_consultorio == id_c_grande


def test_placard_filtra_candidatos(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    _crear_consultorio(conn, id_unidad, 1, Placard=0)
    id_c_con_placard = _crear_consultorio(conn, id_unidad, 2, Placard=1)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
        placard=True,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert resultado.alternativas[0].opciones[0].tramos[0].id_consultorio == id_c_con_placard


def test_naranja_combina_unidades_distintas_mismo_edificio(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad1 = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_unidad2 = _crear_unidad(conn, id_edificio, '3ro "B"')
    id_c1 = _crear_consultorio(conn, id_unidad1, 1)
    id_c2 = _crear_consultorio(conn, id_unidad2, 1)
    _ocupar_regular(conn, id_c1, "Lunes", 10, 11)
    _ocupar_regular(conn, id_c2, "Lunes", 9, 10)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert resultado.alternativas[0].opciones[0].color == NARANJA


def test_regular_avisa_hora_aislada_superpuesta_sin_bloquear(conn):
    """Una ReservaAislada no bloquea la disponibilidad regular (se ignora
    para calcular ocupación), pero si cae dentro del bloque ofrecido tiene
    que avisarse — 2026-08-10 es lunes."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    _ocupar_aislada(conn, id_consultorio, "2026-08-10", 9, 10)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)

    assert len(resultado.alternativas) == 1  # no se bloquea
    alt = resultado.alternativas[0]
    assert alt.opciones[0].color == VERDE
    assert len(alt.avisos) == 1
    assert "2026-08-10" in alt.avisos[0]


def test_regular_no_avisa_hora_aislada_anterior_a_la_fecha_desde(conn):
    """Pedido explícito de la clienta: "si yo pongo en una búsqueda para
    el 1/12 o a partir del 1/12... si tengo alguna reserva anterior a esa
    fecha... que no me avise, está todo bien porque se ofrece algo sobre
    fechas que van a estar disponibles". 2026-08-03 y 2026-08-17 son los
    dos primeros lunes de agosto; la búsqueda arranca el 10/08 (después
    del primero, antes del segundo) — solo avisa del segundo."""
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_consultorio = _crear_consultorio(conn, id_unidad, 1)
    _ocupar_aislada(conn, id_consultorio, "2026-08-03", 9, 10)  # ANTES de fecha_desde: no avisa
    _ocupar_aislada(conn, id_consultorio, "2026-08-17", 9, 10)  # DESPUÉS de fecha_desde: sí avisa

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde="2026-08-10", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)

    alt = resultado.alternativas[0]
    assert len(alt.avisos) == 1
    assert "2026-08-17" in alt.avisos[0]
    assert "2026-08-03" not in alt.avisos[0]


def test_regular_sin_hora_aislada_no_genera_avisos(conn):
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn, id_edificio, '7mo "L"')
    _crear_consultorio(conn, id_unidad, 1)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Lunes"], hora_desde=9, hora_hasta=11)
    resultado = resolver_busqueda(conn, globales, busqueda)
    assert resultado.alternativas[0].avisos == []


def test_ofrece_opcion_verde_y_combinada_juntas(conn):
    """Si un consultorio cubre el bloque solo Y ADEMÁS otros dos, en otra
    unidad, lo cubren combinados, hay que ofrecer las dos alternativas —
    encontrar la opción de un solo consultorio no debe cortar la búsqueda
    de combinaciones."""
    id_edificio = _crear_edificio(conn)
    id_unidad_sola = _crear_unidad(conn, id_edificio, '15 "H"')
    id_c_solo = _crear_consultorio(conn, id_unidad_sola, 1)  # libre las 5 horas

    id_unidad_combi = _crear_unidad(conn, id_edificio, 'EP "K"')
    id_c4 = _crear_consultorio(conn, id_unidad_combi, 4)
    id_c2 = _crear_consultorio(conn, id_unidad_combi, 2)
    # c4 libre 13-16 y ocupado 16-18; c2 al revés — combinados cubren 13-18.
    _ocupar_regular(conn, id_c4, "Viernes", 16, 18)
    _ocupar_regular(conn, id_c2, "Viernes", 13, 16)

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Viernes"], hora_desde=13, hora_hasta=18,
        combinacion=COMBINAR_MISMO_EDIFICIO,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)

    alt = resultado.alternativas[0]
    assert len(alt.opciones) == 2
    colores = {op.color for op in alt.opciones}
    assert colores == {VERDE, AMARILLO}
    opcion_verde = next(op for op in alt.opciones if op.color == VERDE)
    assert opcion_verde.tramos[0].id_consultorio == id_c_solo
    opcion_combinada = next(op for op in alt.opciones if op.color == AMARILLO)
    ids_combinados = {t.id_consultorio for t in opcion_combinada.tramos}
    assert ids_combinados == {id_c2, id_c4}


def test_combinacion_prefiere_el_tramo_mas_largo_para_no_fragmentar(conn):
    """Reporte real: al elegir con qué consultorio arrancar la combinación,
    el barrido no debe quedarse con el primero que esté libre (menor id) si
    hay otro que sigue libre más tiempo — si no, arma una combinación de más
    tramos y cruzando unidades sin necesidad, en vez de la más simple
    posible (acá: 2 tramos, ambos en la misma unidad)."""
    id_edificio = _crear_edificio(conn)

    id_unidad_decoy = _crear_unidad(conn, id_edificio, '7mo "L"')
    id_c_decoy = _crear_consultorio(conn, id_unidad_decoy, 1)  # id más bajo, libre solo la 1ra hora

    id_unidad_combi = _crear_unidad(conn, id_edificio, 'EP "K"')
    id_c4 = _crear_consultorio(conn, id_unidad_combi, 4)
    id_c2 = _crear_consultorio(conn, id_unidad_combi, 2)

    _ocupar_regular(conn, id_c_decoy, "Viernes", 14, 18)  # libre solo 13-14
    _ocupar_regular(conn, id_c4, "Viernes", 16, 18)  # libre 13-16
    _ocupar_regular(conn, id_c2, "Viernes", 13, 16)  # libre 16-18

    globales = CriteriosGlobales(tipo_busqueda="Regular", ids_edificio=[id_edificio])
    busqueda = Busqueda(
        fecha_desde=f"{ANIO}-{MES:02d}-01", fecha_hasta=None, dias=["Viernes"], hora_desde=13, hora_hasta=18,
        combinacion=COMBINAR_MISMO_EDIFICIO,
    )
    resultado = resolver_busqueda(conn, globales, busqueda)

    alt = resultado.alternativas[0]
    assert len(alt.opciones) == 1
    opcion = alt.opciones[0]
    assert opcion.color == AMARILLO
    assert len(opcion.tramos) == 2
    tramos_por_id = {t.id_consultorio: (t.hora_inicio, t.hora_fin) for t in opcion.tramos}
    assert tramos_por_id == {id_c4: (13, 16), id_c2: (16, 18)}
