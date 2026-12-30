import fitz
import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.dias import parsear_periodo, primer_dia_mes, ultimo_dia_mes
from app.negocio.liquidaciones import calcular_liquidacion, emitir_liquidacion, ids_consolidados
from app.negocio.pagos import crear_plan_pago_historico
from app.pdf.liquidacion_pdf import (
    _bloques_horarios,
    _consultorios_y_horas,
    _items_cuenta,
    _mapa_consultorios,
    _tabla_bloques_horarios,
    generar_pdf_liquidacion,
    nombre_archivo_liquidacion,
)
from app.pdf.numeros_en_letras import en_letras_pesos, monto_en_letras
from app.repositorio.registro import obtener_repositorio

PERIODO = "2026-08"


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _id_localidad(conn, nombre: str) -> int:
    fila = conn.execute("SELECT IdLocalidad FROM Localidad WHERE Localidad = ?", (nombre,)).fetchone()
    return fila["IdLocalidad"] if fila else obtener_repositorio(conn, "Localidad").crear(Localidad=nombre)


@pytest.fixture
def consultorio(conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 1", Domicilio="Av. Rivadavia 1234", IdLocalidad=_id_localidad(conn, "CABA")
    )
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, Ventana=1,
        ValorHoraRegularActual=1000, ValorHoraAisladaActual=500,
    )


@pytest.fixture
def profesional(conn, consultorio):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Lo Veci", NombrePila="Marcela", Tratamiento="Lic.", IdCodigo="R1",
    )
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=13, VigenciaInicio="2026-01-01",
    )
    return id_prof


def test_nombre_archivo_sigue_el_formato_del_documento(conn, profesional):
    """#39: sin sufijo de código — "sin el R1 del código", pedido
    explícito de la clienta."""
    prof = obtener_repositorio(conn, "Profesional").obtener(profesional)
    assert nombre_archivo_liquidacion("2026-08", prof) == "2026-08 - Liquidación Lic. Marcela Lo Veci.pdf"


def test_nombre_archivo_nunca_agrega_sufijo_de_codigo(conn, consultorio):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Sosa", NombrePila="Pablo", Tratamiento="Lic.", IdCodigo="R2",
    )
    prof = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert nombre_archivo_liquidacion("2026-08", prof) == "2026-08 - Liquidación Lic. Pablo Sosa.pdf"


def test_items_cuenta_respeta_el_orden_de_dc01(conn, profesional):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    consultorios = _mapa_consultorios(conn)
    items = _items_cuenta(conn, liquidacion, consultorios, {}, "agosto", "julio")
    conceptos = [c for c, _, _ in items]
    assert conceptos[0].startswith("Importe bruto correspondiente a la reserva regular de agosto")
    assert conceptos[1].startswith("Descuento (")
    assert conceptos[2] == "Subtotal por reserva para el mes de agosto"
    assert conceptos[3] == "Saldo de la liquidación anterior"  # SaldoCuentaAnterior=0 en este profesional
    assert conceptos[-1] == "Liquidación a abonar por el profesional en el mes de agosto"
    assert items[-1][1] == pytest.approx(liquidacion.total)


def test_items_cuenta_incluye_reversion_justo_despues_del_saldo_anterior(conn, profesional):
    obtener_repositorio(conn, "Profesional").actualizar(profesional, SaldoCuentaAnterior=100)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    consultorios = _mapa_consultorios(conn)
    items = _items_cuenta(conn, liquidacion, consultorios, {}, "agosto", "julio")
    conceptos = [c for c, _, _ in items]
    idx_saldo = conceptos.index("Saldo pendiente de la liquidación anterior")
    assert conceptos[idx_saldo + 1] == "Reversión del descuento por arrastrar saldos del período anterior"
    assert items[idx_saldo + 1][1] == pytest.approx(liquidacion.reversion_descuento)
    assert items[-1][1] == pytest.approx(liquidacion.total)  # se sigue sumando correctamente al total


def test_items_cuenta_saldo_anterior_positivo_dice_pendiente(conn, profesional):
    obtener_repositorio(conn, "Profesional").actualizar(profesional, SaldoCuentaAnterior=500)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    assert items[3][0] == "Saldo pendiente de la liquidación anterior"


def test_items_cuenta_saldo_anterior_negativo_dice_a_favor(conn, profesional):
    obtener_repositorio(conn, "Profesional").actualizar(profesional, SaldoCuentaAnterior=-500)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    assert items[3][0] == "Saldo a favor de la liquidación anterior"  # #34: sin "del profesional" de más


def test_feriado_pendiente_usa_el_mismo_prefijo_que_el_del_mes_en_curso(conn, profesional):
    """#35: "Descuento por feriado (mes anterior) - ..." en vez de
    "Descuento feriado pendiente - ...", mismo prefijo que el feriado del
    mes en curso."""
    emitir_liquidacion(conn, id_profesional=profesional, periodo="2026-07", fecha_emision="2026-07-01")
    # 20/7/2026 es lunes (día en que el profesional reserva, fixture) y
    # se agrega como feriado extraordinario DESPUÉS de emitida julio.
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-07-20", Descripcion="Feriado extraordinario", Tipo="Feriado nacional",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert len(liquidacion.feriados_pendientes) == 1

    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "20/7" in c)
    assert concepto.startswith("Descuento por feriado (mes anterior) - ")
    assert "pendiente" not in concepto


def test_descuento_feriado_agrega_la_descripcion_cargada(conn, profesional):
    """Pedido de la clienta: "Visita Papal" (la Descripcion cargada en
    Fechas especiales) se agrega al final del ítem, para distinguir de
    cuál feriado se trata."""
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-10", Descripcion="Visita Papal", Tipo="Feriado nacional", Activo=1,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "10/8" in c)
    assert concepto == "Descuento por feriado - Lunes 10/8 - Visita Papal"


def test_descuento_feriado_sin_descripcion_no_agrega_guion_de_mas(conn, profesional):
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-10", Descripcion=None, Tipo="Feriado nacional", Activo=1,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "10/8" in c)
    assert concepto == "Descuento por feriado - Lunes 10/8"


def test_descuentos_feriados_quedan_ordenados_cronologicamente(conn, profesional):
    """Pedido explícito de la clienta ("los veo mezclados", con un
    ejemplo concreto: el feriado del 9 tiene que ir arriba del 23) —
    orden cronológico ascendente (el más viejo arriba), sin importar el
    orden en que se cargaron en la tabla de Fechas especiales. Reemplaza
    el criterio anterior (más reciente arriba)."""
    repo = obtener_repositorio(conn, "FechasEspeciales")
    # Se cargan deliberadamente fuera de orden cronológico.
    repo.crear(Fecha="2026-08-17", Descripcion="Del medio", Tipo="Feriado nacional", Activo=1)
    repo.crear(Fecha="2026-08-03", Descripcion="El más viejo", Tipo="Feriado nacional", Activo=1)
    repo.crear(Fecha="2026-08-31", Descripcion="El más nuevo", Tipo="Feriado nacional", Activo=1)

    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert [f.fecha for f in liquidacion.descuentos_feriados] == ["2026-08-03", "2026-08-17", "2026-08-31"]

    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    conceptos_feriados = [c for c, _, _ in items if c.startswith("Descuento por feriado - ")]
    assert conceptos_feriados == [
        "Descuento por feriado - Lunes 3/8 - El más viejo",
        "Descuento por feriado - Lunes 17/8 - Del medio",
        "Descuento por feriado - Lunes 31/8 - El más nuevo",
    ]


def test_descuentos_feriados_y_no_laborables_se_intercalan_por_fecha(conn, profesional):
    """Caso real reportado por la clienta: un feriado nacional y un día
    no laborable en el mismo mes tienen que salir en UN SOLO listado
    cronológico (no dos bloques separados por tipo) — el no laborable
    (más temprano en el mes) arriba del feriado nacional (más tarde),
    a pesar de que antes cada tipo se armaba en un bloque separado."""
    repo = obtener_repositorio(conn, "FechasEspeciales")
    repo.crear(Fecha="2026-08-17", Descripcion="Feriado tarde", Tipo="Feriado nacional", Activo=1)
    repo.crear(Fecha="2026-08-03", Descripcion="No laborable temprano", Tipo="Día no laborable", Activo=1)

    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    conceptos = [c for c, _, _ in items if "3/8" in c or "17/8" in c]
    assert conceptos == [
        "Descuento por día no laborable - Lunes 3/8 - No laborable temprano",
        "Descuento por feriado - Lunes 17/8 - Feriado tarde",
    ]


def test_feriados_y_aisladas_se_intercalan_por_fecha_sin_importar_el_tipo(conn, profesional, consultorio):
    """Pedido explícito de la clienta: "no importa si es aislada o
    feriado, todo lo que tenga fecha que se ordene por fecha en el
    archivo" — un feriado trabajado, un descuento por feriado y una hora
    aislada, cargados deliberadamente fuera de orden y de tipos
    distintos, tienen que salir en UN SOLO listado cronológico."""
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-08-28",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "FeriadoTrabajado").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-08-02",
        HoraInicio=9, HoraFin=11, AplicaRecargo=0, FechaCarga="2026-08-01",
    )
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-17", Descripcion=None, Tipo="Feriado nacional", Activo=1,
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    conceptos = [c for c, _, _ in items if "2/8" in c or "17/8" in c or "28/8" in c]
    assert conceptos == [
        "Importe con descuento incluido por feriado del 2/8 de 9 a 11hs consul 1 del 7mo \"L\" - Ramos 1",
        "Descuento por feriado - Lunes 17/8",
        "Horas aisladas a trabajar en agosto: viernes 28/8 de 9 a 11hs consul 1 del 7mo \"L\" - Ramos 1",
    ]


def test_cuota_de_plan_muestra_numero_sobre_el_total(conn, profesional):
    """#37: "Cuota 1/3 del plan de pagos" en vez de "Cuota 1..." a secas."""
    crear_plan_pago_historico(
        conn, id_profesional=profesional, monto_refinanciado=300, cantidad_cuotas=3, mes_ano_inicio=PERIODO,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert len(liquidacion.cuotas_plan) == 1

    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if c.startswith("Cuota "))
    assert concepto == "Cuota 1/3 del plan de pagos"


def test_items_cuenta_agrupa_deposito_llave_antes_del_item_libre(conn, profesional):
    from app.negocio.pagos import crear_cargo_especial

    # fija la fecha ficticia dentro de PERIODO -- crear_cargo_especial no admite
    # imputar a un período ya transcurrido según el reloj real.
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15'")
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave portón", Tipo="Edificio")
    # se cargan a propósito en orden inverso al que deberían quedar en el PDF
    crear_cargo_especial(
        conn, id_profesional=profesional, tipo="Débito", concepto="Bonificación acordada", monto=200,
        periodo_imputado=PERIODO,
    )
    crear_cargo_especial(
        conn, id_profesional=profesional, tipo="Débito", concepto="Depósito llave portón", monto=1000,
        periodo_imputado=PERIODO, id_llave=id_llave,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    conceptos = [c for c, _, _ in items]
    idx_llave = conceptos.index("Depósito llave portón")
    idx_libre = conceptos.index("Bonificación acordada")
    assert idx_llave < idx_libre


def test_items_cuenta_agrupa_los_cuatro_subtipos_en_orden(conn, profesional):
    """#42: Depósito de llave → Ajuste → Bonificación → Ítem libre, sin
    importar el orden en que se cargaron."""
    from app.negocio.pagos import crear_cargo_especial

    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15'")
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave portón", Tipo="Edificio")
    # se cargan a propósito en orden inverso al que deberían quedar en el PDF
    crear_cargo_especial(
        conn, id_profesional=profesional, tipo="Débito", concepto="suelto sin subtipo", monto=50,
        periodo_imputado=PERIODO,
    )
    crear_cargo_especial(
        conn, id_profesional=profesional, tipo="Crédito", concepto="premio por antigüedad", monto=-80,
        periodo_imputado=PERIODO, subtipo="Bonificación",
    )
    crear_cargo_especial(
        conn, id_profesional=profesional, tipo="Débito", concepto="corrección de carga", monto=70,
        periodo_imputado=PERIODO, subtipo="Ajuste",
    )
    crear_cargo_especial(
        conn, id_profesional=profesional, tipo="Débito", concepto="Depósito llave portón", monto=1000,
        periodo_imputado=PERIODO, id_llave=id_llave,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    conceptos = [c for c, _, _ in items]
    orden_esperado = ["Depósito llave portón", "Corrección de carga", "Premio por antigüedad", "Suelto sin subtipo"]
    indices = [conceptos.index(c) for c in orden_esperado]
    assert indices == sorted(indices)


def test_items_cuenta_desglosa_bruto_y_descuento_por_tramo_si_cambian_horas(conn, consultorio, profesional):
    # el profesional ya tiene 3hs los lunes (fixture); agrega una reserva
    # nueva desde el 15/8 que cambia el total de horas semanales a mitad de mes
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, DiaSemana="Martes",
        HoraInicio=10, HoraFin=13, VigenciaInicio="2026-08-15",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert len(liquidacion.tramos) == 2

    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    conceptos = [c for c, _, _ in items]

    assert conceptos[0].startswith("Importe bruto tramo 1")
    assert conceptos[1].startswith("Importe bruto tramo 2")
    assert conceptos[2].startswith("Descuento (") and "tramo 1" in conceptos[2]
    assert conceptos[3].startswith("Descuento (") and "tramo 2" in conceptos[3]
    assert conceptos[4] == "Subtotal por reserva para el mes de agosto"
    # el subtotal sigue siendo la suma exacta de los dos tramos, sin redondeo intermedio
    assert items[4][1] == pytest.approx(liquidacion.subtotal_reserva)
    assert items[4][1] == pytest.approx(sum(t.subtotal for t in liquidacion.tramos))


def test_items_cuenta_incluye_linea_redondeo_justo_antes_del_total(conn, profesional):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    liquidacion.ajuste_redondeo = 0.13  # simula el ajuste ya calculado por calcular_liquidacion

    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")

    assert items[-2] == ("Redondeo", pytest.approx(0.13), False)
    assert items[-1][0].startswith("Liquidación a abonar")


def test_items_cuenta_sin_ajuste_de_redondeo_no_agrega_la_linea(conn, profesional):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert liquidacion.ajuste_redondeo == 0  # DecimalesTotalLiquidacion default (2), feature apagada

    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")

    assert all(concepto != "Redondeo" for concepto, _, _ in items)


def test_monto_en_letras_casos_basicos():
    assert monto_en_letras(0) == "Pesos cero con 00/100"
    assert monto_en_letras(21) == "Pesos veintiuno con 00/100"
    assert monto_en_letras(21000) == "Pesos veintiún mil con 00/100"
    assert monto_en_letras(1234.56) == "Pesos mil doscientos treinta y cuatro con 56/100"
    assert monto_en_letras(-50.25) == "Menos pesos cincuenta con 25/100"


def test_en_letras_pesos_formato_recuadro_total():
    assert en_letras_pesos(202544) == "(son pesos Doscientos dos mil quinientos cuarenta y cuatro)"
    assert en_letras_pesos(1234.56) == "(son pesos Mil doscientos treinta y cuatro con 56/100)"
    assert en_letras_pesos(0) == "(son pesos Cero)"


def test_generar_pdf_liquidacion_crea_archivo_valido(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))

    assert ruta.endswith(".pdf")
    with open(ruta, "rb") as f:
        contenido = f.read()
    assert contenido.startswith(b"%PDF")
    assert len(contenido) > 1000


def _texto_pdf(ruta: str) -> str:
    doc = fitz.open(ruta)
    return "\n".join(pagina.get_text() for pagina in doc)


def test_titulo_dice_liquidacion_periodo_no_detalle_reserva(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Liquidación período 08/2026 - Lic. Marcela Lo Veci" in texto
    assert "Detalle reserva" not in texto


def test_nota_de_direccion_del_edificio_aparece(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Edificio Ramos 1: Corresponde a Av. Rivadavia 1234, CABA." in texto


def test_barra_de_edificio_incluye_domicilio(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Edificio Ramos 1 - Av. Rivadavia 1234, CABA" in texto


def test_recordatorios_varios_reemplaza_las_dos_lineas_viejas_por_las_tres_nuevas(conn, profesional, tmp_path):
    """Pedido explícito de la clienta: en "Recordatorios varios para el
    profesional" las líneas "Abonar el total..."/"Los saldos
    pendiente..." se reemplazan por estas tres, en este orden."""
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, ToleranciaDeudaDescuento=500, PorcentajeAjusteSaldoAtrasado=10,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)

    assert "Abonar el total liquidado" not in texto
    assert "Los saldos pendientes que se trasladan" not in texto

    pos_1 = texto.find("El importe máximo de tolerancia que puede quedar pendiente de un mes a otro es de")
    pos_2 = texto.find("Excediendo ese tope no se aplican los descuentos por cantidad de horas semanales")
    pos_3 = texto.find("Por inconvenientes en completar el pago dentro del mes liquidado comunicarse con el")
    assert pos_1 != -1 and pos_2 != -1 and pos_3 != -1
    assert pos_1 < pos_2 < pos_3
    assert "$ 500,00" in texto
    assert "10% para mantener los mismos actualizados" in texto
    assert "antes del comienzo del nuevo mes" in texto


def test_recordatorio_de_placas_solo_lista_unidades_con_actividad_del_mes_en_curso(conn, consultorio, tmp_path):
    """Pedido explícito de la clienta: el recordatorio de posición de
    placas solo tiene que listar unidades donde el profesional tiene
    horas regulares ACTIVAS o una aislada tomada en EL MES DE ESTA
    LIQUIDACIÓN — nunca una unidad donde ya no tiene nada vigente, ni una
    donde solo tuvo una aislada de un mes anterior (esa ya se detalla en
    el cuerpo por arrastre, pero no tiene sentido como recordatorio de
    "dónde puede necesitar la placa este mes")."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Lo Veci", NombrePila="Marcela", Tratamiento="Lic.", IdCodigo="R1",
    )
    # Unidad con hora regular vigente en agosto (PERIODO) — tiene que
    # aparecer.
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=13, VigenciaInicio="2026-01-01",
    )
    id_unidad_con_regular = obtener_repositorio(conn, "Consultorio").obtener(consultorio)["IdUnidad"]
    id_edificio = obtener_repositorio(conn, "Unidad").obtener(id_unidad_con_regular)["IdEdificio"]
    obtener_repositorio(conn, "Placa").crear(
        IdUnidad=id_unidad_con_regular, PosicionTablero=5, IdProfesional=id_prof,
    )

    # Unidad con una reserva regular que YA TERMINÓ antes de agosto — no
    # tiene que aparecer.
    id_unidad_vencida = obtener_repositorio(conn, "Unidad").crear(
        IdEdificio=id_edificio, Departamento='9no "C"',
    )
    id_consultorio_vencido = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad_vencida, NumeroConsultorio=2, ValorHoraRegularActual=1000, ValorHoraAisladaActual=500,
    )
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio_vencido, DiaSemana="Martes",
        HoraInicio=10, HoraFin=11, VigenciaInicio="2026-01-01", VigenciaFin="2026-06-30",
    )
    obtener_repositorio(conn, "Placa").crear(IdUnidad=id_unidad_vencida, PosicionTablero=9, IdProfesional=id_prof)

    # Unidad con una aislada tomada en JULIO (mes anterior al liquidado) —
    # no tiene que aparecer, aunque se detalle en el cuerpo por arrastre.
    id_unidad_mes_anterior = obtener_repositorio(conn, "Unidad").crear(
        IdEdificio=id_edificio, Departamento='15 "H"',
    )
    id_consultorio_mes_anterior = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad_mes_anterior, NumeroConsultorio=3, ValorHoraRegularActual=1000, ValorHoraAisladaActual=500,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio_mes_anterior, Fecha="2026-07-11", HoraInicio=9, HoraFin=10,
    )
    obtener_repositorio(conn, "Placa").crear(
        IdUnidad=id_unidad_mes_anterior, PosicionTablero=3, IdProfesional=id_prof,
    )

    # Unidad con una aislada tomada EN AGOSTO (el mes de esta liquidación)
    # — tiene que aparecer.
    id_unidad_aislada_agosto = obtener_repositorio(conn, "Unidad").crear(
        IdEdificio=id_edificio, Departamento='EP "K"',
    )
    id_consultorio_aislada_agosto = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad_aislada_agosto, NumeroConsultorio=4, ValorHoraRegularActual=1000, ValorHoraAisladaActual=500,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio_aislada_agosto, Fecha="2026-08-15",
        HoraInicio=9, HoraFin=10,
    )
    obtener_repositorio(conn, "Placa").crear(
        IdUnidad=id_unidad_aislada_agosto, PosicionTablero=7, IdProfesional=id_prof,
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)

    assert 'en la unidad del 7mo "L"' in texto
    assert 'en la unidad del EP "K"' in texto
    assert 'en la unidad del 9no "C"' not in texto
    assert 'en la unidad del 15 "H"' not in texto


def test_condiciones_y_normas_sembradas_aparecen(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "CONDICIONES Y NORMAS GENERALES" in texto.upper()
    assert "FORMA DE PAGO" in texto.upper()
    assert "CONFORMIDAD Y CUMPLIMIENTO" in texto.upper()


def test_pdf_liquidacion_omite_condiciones_de_vacaciones_licencias_si_el_profesional_lo_tiene_tildado(
    conn, profesional, tmp_path,
):
    obtener_repositorio(conn, "Profesional").actualizar(profesional, OcultarCondicionesVacacionesLicenciasPdf=1)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta).upper()
    assert "VACACIONES" not in texto
    assert "LICENCIA POR MATERNIDAD" not in texto
    assert "LICENCIA POR MATRIMONIO" not in texto
    # El resto de las condiciones sigue, solo que renumerado.
    assert "FORMA DE PAGO" in texto
    assert "CONFORMIDAD Y CUMPLIMIENTO" in texto


def test_pdf_liquidacion_muestra_las_condiciones_de_vacaciones_licencias_por_defecto(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta).upper()
    assert "VACACIONES" in texto
    assert "LICENCIA POR MATERNIDAD" in texto
    assert "LICENCIA POR MATRIMONIO" in texto


def test_cupo_anual_por_vacaciones_aparece_entre_recordatorios_y_la_grilla(conn, profesional, tmp_path):
    """Pedido explícito de la clienta: nueva sección "Cupo anual por
    vacaciones" después de "Recordatorios varios para el profesional" y
    antes de la grilla de disponibilidad, con el cupo reconocido (en
    letras, desde Configuracion.SemanasVacacionesMaximasPorAnio) y los
    dos porcentajes en vivo (0%/100% para un profesional sin vacaciones
    cargadas este año calendario)."""
    from app.negocio.dias import fecha_actual

    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)

    pos_recordatorios = texto.find("Recordatorios varios para el profesional")
    pos_cupo = texto.find("Cupo anual por vacaciones")
    pos_grilla = texto.find("Disponibilidad de consultorios al")
    assert pos_recordatorios != -1 and pos_cupo != -1 and pos_grilla != -1
    assert pos_recordatorios < pos_cupo < pos_grilla

    assert "Cupo actual reconocido en concepto de vacaciones: Dos semanas por año calendario." in texto
    anio = fecha_actual(conn).year
    assert f"Porcentaje del cupo utilizado dentro del período {anio}: 0%." in texto
    assert f"Porcentaje del cupo disponible para el resto del período {anio}: 100%." in texto
    assert (
        "Por cualquier duda acerca de este punto leer el punto 3) de las condiciones "
        "detalladas al final de este archivo."
    ) in texto


def test_cupo_anual_por_vacaciones_refleja_el_consumo_real_del_profesional(conn, profesional, tmp_path):
    """Los porcentajes no son fijos — reflejan el cupo que ya consumió
    el profesional (mismo cálculo que `cupo_restante_actual`, ya usado
    por la pantalla de Vacaciones)."""
    from app.negocio.dias import fecha_actual
    from app.negocio.vacaciones import cupo_restante_actual, crear_vacacion

    anio = fecha_actual(conn).year
    crear_vacacion(conn, id_profesional=profesional, fecha_desde=f"{anio}-01-01", fecha_hasta=f"{anio}-01-07")
    conn.commit()
    restante_esperado = cupo_restante_actual(conn, profesional)
    consumido_esperado = 100 - restante_esperado
    assert 0 < restante_esperado < 100  # confirma que la vacación cargada sí consumió una parte del cupo

    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)

    assert f"Porcentaje del cupo utilizado dentro del período {anio}: {consumido_esperado:g}%." in texto
    assert f"Porcentaje del cupo disponible para el resto del período {anio}: {restante_esperado:g}%." in texto


def test_cupo_anual_por_vacaciones_se_oculta_con_el_check_de_ocultar_condiciones(conn, profesional, tmp_path):
    obtener_repositorio(conn, "Profesional").actualizar(profesional, OcultarCondicionesVacacionesLicenciasPdf=1)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Cupo anual por vacaciones" not in texto


def test_cupo_anual_por_vacaciones_usa_las_semanas_configuradas(conn, profesional, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, SemanasVacacionesMaximasPorAnio=1)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Cupo actual reconocido en concepto de vacaciones: Una semana por año calendario." in texto


def test_decimales_configurados_en_0_no_muestra_centavos(conn, profesional, tmp_path):
    from app.negocio.formato import formatear_moneda

    obtener_repositorio(conn, "Configuracion").actualizar(1, CantidadDecimales=0)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert formatear_moneda(liquidacion.total, decimales=0) in texto
    assert formatear_moneda(liquidacion.total, decimales=2) not in texto


def test_decimales_total_liquidacion_en_0_redondea_el_total_y_agrega_la_linea(conn, profesional, tmp_path):
    """Configuracion.DecimalesTotalLiquidacion (distinto de CantidadDecimales,
    que se deja en su default de 2 adrede): fuerza el total a un peso
    entero y agrega la línea "Redondeo" con los centavos exactos que
    hicieron falta — los demás ítems siguen mostrándose con centavos."""
    from app.negocio.formato import formatear_moneda

    obtener_repositorio(conn, "Profesional").actualizar(profesional, SaldoCuentaAnterior=0.37)
    obtener_repositorio(conn, "Configuracion").actualizar(1, DecimalesTotalLiquidacion=0)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert liquidacion.ajuste_redondeo != 0

    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)

    assert "Redondeo" in texto
    assert formatear_moneda(liquidacion.ajuste_redondeo, decimales=2) in texto
    assert abs(liquidacion.total - round(liquidacion.total)) < 1e-9


def test_decimales_total_liquidacion_en_0_no_trunca_los_items_aunque_cantidaddecimales_tambien_este_en_0(
    conn, profesional, tmp_path,
):
    """Pedido explícito de la clienta: con el redondeo del total activo,
    los ítems de la cuenta siguen con centavos sin importar lo que diga
    CantidadDecimales (el parámetro global, sin relación con este)."""
    import re

    from app.negocio.formato import formatear_moneda

    obtener_repositorio(conn, "Profesional").actualizar(profesional, SaldoCuentaAnterior=0.37)
    obtener_repositorio(conn, "Configuracion").actualizar(1, DecimalesTotalLiquidacion=0, CantidadDecimales=0)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert liquidacion.ajuste_redondeo != 0

    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)

    monto_con_centavos = formatear_moneda(liquidacion.ajuste_redondeo, decimales=2)
    monto_truncado = formatear_moneda(liquidacion.ajuste_redondeo, decimales=0)
    assert monto_con_centavos in texto
    # "$ 0" por sí solo nunca aparece (no seguido de la coma que arranca
    # los centavos) — monto_truncado sin esto sería un falso negativo, ya
    # que es literalmente el prefijo de monto_con_centavos ("$ 0" dentro
    # de "$ 0,38").
    assert re.search(re.escape(monto_truncado) + r"(?!,)", texto) is None


def test_fotos_sin_cargar_muestra_mensaje(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Sin fotos cargadas." in texto


def test_titulo_de_fotos_menciona_consultorios_reservados(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Fotos de los consultorios reservados" in texto


def test_titulo_valores_usa_la_frecuencia_de_actualizacion(conn, profesional, tmp_path):
    """Default sembrado: bimestral en meses pares — agosto vigente hasta
    septiembre, no "08/2026 y 08/2026" dos veces. Conector "y" (pedido
    explícito posterior de la clienta, reemplaza la decisión de #40 que
    había elegido "al")."""
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "comprendido entre 08/2026 y 09/2026" in texto


def test_consultorios_y_horas_ordenados_por_edificio_y_numero(conn, profesional, consultorio):
    id_edificio_b = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 0")
    id_unidad_b = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_b, Departamento="PB")
    consultorio_b = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad_b, NumeroConsultorio=9, ValorHoraRegularActual=800,
    )
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=profesional, IdConsultorio=consultorio_b, DiaSemana="Martes",
        HoraInicio=9, HoraFin=11, VigenciaInicio="2026-01-01",
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    anio, mes = parsear_periodo(PERIODO)
    filas = _consultorios_y_horas(
        conn, ids_consolidados(conn, profesional), primer_dia_mes(anio, mes).isoformat(),
        ultimo_dia_mes(anio, mes).isoformat(), _mapa_consultorios(conn), liquidacion.descuento_horas_pct,
    )
    assert [(f["edificio"], f["consultorio"]) for f in filas] == [("Ramos 0", 9), ("Ramos 1", 1)]


def test_valores_incluye_edificios_de_la_misma_localidad_aunque_no_reserve_ahi(conn, profesional, tmp_path):
    obtener_repositorio(conn, "Edificio").crear(
        Nombre="Ramos 2", Domicilio="Av. Rivadavia 8050", IdLocalidad=_id_localidad(conn, "CABA"),
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Edificio Ramos 2" in texto


def test_reversion_descuento_aparece_y_muestra_el_pct_real_cuando_se_pierde(conn, profesional, tmp_path):
    obtener_repositorio(conn, "Profesional").actualizar(profesional, SaldoCuentaAnterior=100)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert liquidacion.pierde_descuento_horas is True
    assert liquidacion.reversion_descuento > 0

    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Reversión del descuento por arrastrar saldos del período anterior" in texto
    # La línea de descuento va igual que siempre, sin aclarar la pérdida
    # ahí — la transparencia queda a cargo de la línea de reversión.
    assert "pierde el descuento por saldo atrasado" not in texto
    assert "Descuento (0%" not in texto  # muestra el % real, no 0%


def test_reversion_descuento_no_aparece_si_no_hay_descuento_real_que_perder(conn, profesional, tmp_path):
    conn.execute("DELETE FROM EsquemaDescuentos")
    conn.commit()
    obtener_repositorio(conn, "Profesional").actualizar(profesional, SaldoCuentaAnterior=100)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert liquidacion.pierde_descuento_horas is True
    assert liquidacion.reversion_descuento == 0

    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Reversión del descuento" not in texto


def test_valor_con_descuento_va_sin_descuento_cuando_se_pierde(conn, profesional, tmp_path):
    obtener_repositorio(conn, "Profesional").actualizar(profesional, SaldoCuentaAnterior=100)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    # $ 1.000,00 es el valor regular (ValorHoraRegularActual) sin descontar
    assert "$ 1.000,00" in texto


def test_valores_no_incluye_edificios_de_otra_localidad(conn, profesional, tmp_path):
    obtener_repositorio(conn, "Edificio").crear(
        Nombre="San Justo Norte", Domicilio="Av. San Martín 100", IdLocalidad=_id_localidad(conn, "San Justo"),
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "San Justo Norte" not in texto


def test_titulo_dice_valor_con_descuento_no_c_barra(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Valor con descuento" in texto
    assert "Valor c/descuento" not in texto


def test_columnas_valor_regular_y_con_descuento_tienen_el_mismo_ancho():
    from app.pdf.liquidacion_pdf import _tabla_consultorios_y_horas

    filas = [{
        "edificio": "Ramos 1", "unidad": '7mo "L"', "consultorio": 1,
        "valor_regular": 1000.0, "desc_pct": 10, "valor_con_descuento": 900.0, "horas": 3,
    }]
    tabla = _tabla_consultorios_y_horas(filas, ancho=500, decimales=2)
    assert tabla._colWidths[3] == pytest.approx(tabla._colWidths[5])


def test_fotos_de_liquidacion_no_muestran_apto_camilla(conn, profesional, consultorio, tmp_path):
    obtener_repositorio(conn, "Consultorio").actualizar(consultorio, AptoCamilla=1)
    ruta_foto = tmp_path / "foto.jpg"
    from PIL import Image as ImagenPIL
    ImagenPIL.new("RGB", (400, 300), color="red").save(ruta_foto)
    obtener_repositorio(conn, "Imagen").crear(
        IdConsultorio=consultorio, RutaArchivo=str(ruta_foto), NumeroOrden=1, Descripcion="foto",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Apto camilla" not in texto
    assert "Consultorio 1 - 7mo \"L\" - Ramos 1" in texto


def test_horas_aisladas_en_plural_cuando_el_bloque_dura_mas_de_una_hora(conn, profesional, consultorio):
    """Pedido explícito de la clienta: "Horas aisladas a trabajar en
    noviembre" en vez de "Hora aislada a trabajar en noviembre" cuando
    son más de una — en la práctica, el bloque de la aislada dura más
    de una hora (ej. "de 9 a 11hs")."""
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "5/8" in c)
    assert concepto.startswith("Horas aisladas a trabajar en agosto: ")


def test_horas_aisladas_en_singular_cuando_el_bloque_dura_una_hora(conn, profesional, consultorio):
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=10, Estado="Confirmada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "5/8" in c)
    assert concepto.startswith("Hora aislada a trabajar en agosto: ")


def test_aislada_del_mes_actual_en_fecha_de_feriado_aclara_feriado_en_vez_del_mes(conn, profesional, consultorio):
    """Pedido explícito de la clienta: "cuando se reservan horas
    aisladas en días feriados... quiero que diga 'Horas aisladas a
    trabajar en feriado del...'... que agregue lo de feriado al texto
    preestablecido" — en vez de "en agosto" (el mes), el texto aclara
    "en feriado del 5/8" cuando la fecha de la aislada cae en un
    feriado nacional/día no laborable activo (`es_feriado_relevante`,
    mismo criterio ya usado para reclasificar este mismo caso en el
    cuadrito de Panel de control)."""
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-05", Descripcion="Feriado de prueba", Tipo="Feriado nacional", Activo=1,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=10, Estado="Confirmada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "5/8" in c)
    assert concepto.startswith("Hora aislada a trabajar en feriado del 5/8: ")
    assert "en agosto" not in concepto


def test_aislada_del_mes_anterior_en_fecha_de_feriado_aclara_feriado_en_vez_del_mes(conn, profesional, consultorio):
    """Mismo criterio que el test anterior, para una aislada PENDIENTE
    del mes anterior (verbo "trabajada" en vez de "a trabajar")."""
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-07-10", Descripcion="Día no laborable de prueba", Tipo="Día no laborable", Activo=1,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-07-10",
        HoraInicio=9, HoraFin=10, Estado="Confirmada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "10/7" in c)
    assert concepto.startswith("Hora aislada trabajada en feriado del 10/7: ")
    assert "en julio" not in concepto


def test_aislada_fuera_de_un_feriado_sigue_aclarando_el_mes(conn, profesional, consultorio):
    """La aclaración de feriado es la EXCEPCIÓN — sin ninguna
    `FechasEspeciales` activa en esa fecha, el texto sigue como
    siempre, con el nombre del mes."""
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=10, Estado="Confirmada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "5/8" in c)
    assert concepto.startswith("Hora aislada a trabajar en agosto: ")
    assert "feriado" not in concepto


def test_horas_aisladas_plural_del_mes_anterior_usa_el_verbo_en_plural(conn, profesional, consultorio):
    """Bug real reportado por la clienta, con PDF real adjunto para
    mostrar el caso: un bloque de más de una hora del mes anterior
    (verbo "trabajada") decía "Horas aisladas trabajada en
    noviembre..." — la palabra ya pasaba a plural ("Horas aisladas")
    pero el verbo se quedaba fijo en singular. Confirma que ahora
    concuerda: "Horas aisladas trabajadas en julio..."."""
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-07-10",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    items = _items_cuenta(conn, liquidacion, _mapa_consultorios(conn), {}, "agosto", "julio")
    concepto = next(c for c, _, _ in items if "10/7" in c)
    assert concepto.startswith("Horas aisladas trabajadas en julio: ")


def test_hora_aislada_omite_el_edificio_con_un_solo_edificio_en_el_documento(conn, profesional, consultorio, tmp_path):
    """#38: el edificio solo se aclara cuando el documento referencia más
    de uno — con una sola aislada, en el MISMO edificio que la reserva
    regular del profesional, no hace falta repetirlo."""
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert len(liquidacion.aisladas_mes_en_curso) == 1

    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Horas aisladas a trabajar" in texto  # bloque de 2hs: plural
    assert "consul 1 del" in texto
    assert "- Ramos 1" not in texto


def test_hora_aislada_menciona_el_edificio_cuando_hay_mas_de_uno(conn, profesional, consultorio, tmp_path):
    """#38, caso contrario: una aislada en un edificio DISTINTO del de la
    reserva regular habitual del profesional — ahí sí hace falta
    aclararlo, porque el documento ya menciona dos edificios."""
    id_edificio_b = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 0")
    id_unidad_b = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio_b, Departamento="PB")
    consultorio_b = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad_b, NumeroConsultorio=9, ValorHoraAisladaActual=500,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio_b, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert len(liquidacion.aisladas_mes_en_curso) == 1

    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Horas aisladas a trabajar" in texto  # bloque de 2hs: plural
    assert "consul 9 del PB - Ramos 0" in texto


def test_reserva_extraordinaria_muestra_su_propio_item_en_vez_de_hora_aislada(conn, profesional, consultorio, tmp_path):
    """#38, segunda vuelta: una reserva extraordinaria no es una hora
    cobrada por tarifa — el PDF describe el cargo con su propio ítem de
    texto libre en vez de "Hora aislada a trabajar", que sería engañoso
    sobre algo que se cobró con un monto manual."""
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=profesional, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
        EsExtraordinaria=1, ItemExtraordinario="Uso puntual del consultorio", MontoExtraordinario=7777,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    assert len(liquidacion.aisladas_mes_en_curso) == 1

    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto = _texto_pdf(ruta)
    assert "Uso puntual del consultorio" in texto
    assert "Hora aislada" not in texto


def test_tabla_bloques_horarios_muestra_la_hora_real_por_defecto(conn, profesional):
    anio, mes = parsear_periodo(PERIODO)
    bloques = _bloques_horarios(
        conn, [profesional], primer_dia_mes(anio, mes).isoformat(), ultimo_dia_mes(anio, mes).isoformat(),
    )
    tabla = _tabla_bloques_horarios(bloques, 500.0)
    assert tabla._cellvalues[1][3] == "13hs"


def test_tabla_bloques_horarios_muestra_guion_si_se_pide_ocultar(conn, profesional):
    """Pedido explícito de la clienta: "si pongo el check activo esa
    diferencia [ocultar la hora real] a aplicar en el PDF" — el guión
    reemplaza a la hora real SOLO en la columna "Hora liberación", el
    resto de la fila (Hora inicio, Vigencia, etc.) no cambia."""
    anio, mes = parsear_periodo(PERIODO)
    bloques = _bloques_horarios(
        conn, [profesional], primer_dia_mes(anio, mes).isoformat(), ultimo_dia_mes(anio, mes).isoformat(),
    )
    tabla = _tabla_bloques_horarios(bloques, 500.0, ocultar_hora_liberacion=True)
    assert tabla._cellvalues[1][3] == "-"
    assert tabla._cellvalues[1][2] == "10hs"  # Hora inicio sigue mostrando la hora real


def _texto_bloques_horarios(texto: str) -> str:
    """Recorta el fragmento de la tabla de bloques horarios — el resto
    del documento (ej. la grilla de "Disponibilidad de consultorios")
    también usa "NNhs" para otras horas, así que buscar en el texto
    completo daría un falso positivo."""
    inicio = texto.index("Bloques de horarios regulares reservados")
    fin = texto.index("Liquidación mensual mes en curso", inicio)
    return texto[inicio:fin]


def test_pdf_liquidacion_oculta_hora_liberacion_si_el_profesional_lo_tiene_tildado(conn, profesional, tmp_path):
    obtener_repositorio(conn, "Profesional").actualizar(profesional, OcultarHoraLiberacionPdf=1)
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto_tabla = _texto_bloques_horarios(_texto_pdf(ruta))
    assert "10hs\n-\n" in texto_tabla
    assert "13hs" not in texto_tabla


def test_pdf_liquidacion_muestra_hora_liberacion_real_por_defecto(conn, profesional, tmp_path):
    liquidacion = calcular_liquidacion(conn, id_profesional=profesional, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto_tabla = _texto_bloques_horarios(_texto_pdf(ruta))
    assert "10hs\n13hs\n" in texto_tabla


def test_pdf_liquidacion_no_detalla_una_reserva_regular_ya_vencida(conn, consultorio, tmp_path):
    """Bug real reportado por la clienta (caso testigo R17 Méndez): un
    bloque horario con `VigenciaFin` anterior al mes de esta liquidación
    (ej. terminó el 30/11, liquidación de diciembre) seguía apareciendo
    en "Bloques de horarios regulares reservados" — ya no corresponde,
    ese horario dejó de estar vigente antes de empezar este mes."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Méndez", NombrePila="Alejandra", Tratamiento="Lic.", IdCodigo="R17",
    )
    # Vencida antes de PERIODO ("2026-08") — no tiene que aparecer.
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, DiaSemana="Martes",
        HoraInicio=9, HoraFin=10, VigenciaInicio="2026-01-01", VigenciaFin="2026-07-31",
    )
    # Vigente durante PERIODO — tiene que aparecer.
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=13, VigenciaInicio="2026-01-01",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    ruta = generar_pdf_liquidacion(conn, liquidacion, str(tmp_path))
    texto_tabla = _texto_bloques_horarios(_texto_pdf(ruta))
    assert "Martes" not in texto_tabla
    assert "Lunes" in texto_tabla
