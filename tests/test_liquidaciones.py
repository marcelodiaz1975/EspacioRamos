import calendar
from datetime import date

import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.dias import fecha_a_dia_semana
from app.negocio.feriados import guardar_porcentaje_tipo_fecha_especial
from app.negocio.liquidaciones import ItemVacacion, calcular_liquidacion, emitir_liquidacion, marcar_estado_envio
from app.negocio.pagos import crear_cargo_especial, crear_plan_pago_historico, marcar_cuota_pagada, registrar_pago
from app.negocio.valores import obtener_porcentaje_descuento
from app.repositorio.registro import obtener_repositorio

VALOR_HORA_REGULAR = 1000
VALOR_HORA_AISLADA = 500
PERIODO = "2026-08"
PERIODO_ANTERIOR = "2026-07"


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    # Este archivo entero asume que "hoy" cae dentro de PERIODO ("2026-08")
    # — varios tests pasan por registrar_pago/crear_cargo_especial, que
    # validan periodo_imputado contra la fecha REAL del sistema si no se
    # fija la fecha ficticia (sin esto, los tests quedan "atados" al mes en
    # que se escribieron y se rompen solos con el paso del calendario).
    connection.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1"
    )
    connection.commit()
    yield connection
    connection.close()


@pytest.fixture
def consultorio(conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1,
        ValorHoraRegularActual=VALOR_HORA_REGULAR, ValorHoraAisladaActual=VALOR_HORA_AISLADA,
    )


def _crear_profesional(conn, categoria="R", cabeza_equipo=None):
    return obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional=categoria, Apellido="Lo Veci", ProfesionalCabezaEquipo=cabeza_equipo,
    )


def _crear_reserva(conn, id_prof, consultorio, dia_semana="Lunes", horas=2, vigencia_inicio="2026-01-01",
                    vigencia_fin=None, fecha_carga=None):
    """`fecha_carga` (default `vigencia_inicio`, el caso más común: se
    carga la reserva el mismo día en que arranca) decide si una reserva
    agregada a mitad de mes se considera "cargada antes o después" de la
    última emisión ya enviada de ese mes (`_ids_reservas_tardias`/
    `_calcular_horas_regulares_agregadas`, `app/negocio/liquidaciones.
    py`) — ya NO es `VigenciaInicio` (ver bug real R90 Coltro,
    comentario de la columna en `schema.sql`): un test que necesite
    reproducir ese caso (cargada CON ANTICIPACIÓN, antes de que la
    liquidación de ese mes se termine de enviar) pasa un `fecha_carga`
    explícito anterior a `vigencia_inicio`."""
    return obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, DiaSemana=dia_semana,
        HoraInicio=10, HoraFin=10 + horas, VigenciaInicio=vigencia_inicio, VigenciaFin=vigencia_fin,
        FechaCarga=fecha_carga if fecha_carga is not None else vigencia_inicio,
    )


def _profesional_con_reserva_lunes(conn, consultorio, categoria="R", horas=2):
    id_prof = _crear_profesional(conn, categoria=categoria)
    _crear_reserva(conn, id_prof, consultorio, "Lunes", horas)
    return id_prof


def _cantidad_dia(anio: int, mes: int, dia_semana: str) -> int:
    total_dias = calendar.monthrange(anio, mes)[1]
    return sum(
        1 for d in range(1, total_dias + 1)
        if fecha_a_dia_semana(date(anio, mes, d)) == dia_semana
    )


def test_categorias_sin_liquidacion_propia_lanzan_error(conn, consultorio):
    for categoria in ("A", "B", "E", "X", "C"):
        id_prof = _profesional_con_reserva_lunes(conn, consultorio, categoria=categoria)
        with pytest.raises(ValueError):
            calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)


def test_ajuste_saldo_atrasado_no_puede_calcularse_para_categoria_x(conn):
    """Pedido explícito de la clienta: el recargo por saldo atrasado
    (`ajuste_saldo_atrasado`, 3% sobre `SaldoCuentaAnterior` fuera de
    tolerancia) solo puede aplicarse a categoría R, nunca a X. Caso
    testigo X39 Casagrande: investigado contra su base real, el recargo
    se calculó y acreditó MIENTRAS todavía era categoría R (antes del
    pase a X) — estructuralmente no hay forma de que vuelva a calcularse
    para ella una vez que es X, porque `calcular_liquidacion` (la ÚNICA
    función que calcula `ajuste_saldo_atrasado` en todo el sistema,
    confirmado por búsqueda — ningún otro módulo lo toca) rechaza con
    `ValueError` cualquier categoría fuera de `CATEGORIAS_CON_
    LIQUIDACION_MENSUAL = ("R",)` antes de llegar a calcular nada. Este
    test deja esa garantía explícita y nombrada, con un saldo anterior
    grande de sobra para disparar el recargo si el guardarraíl no
    existiera."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="X", Apellido="Casagrande", SaldoCuentaAnterior=42224,
    )
    with pytest.raises(ValueError):
        calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)


def test_bruto_y_subtotal_reserva(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    lunes_en_agosto = _cantidad_dia(2026, 8, "Lunes")
    bruto_esperado = lunes_en_agosto * 2 * VALOR_HORA_REGULAR
    descuento_pct = obtener_porcentaje_descuento(conn, 2)

    assert liquidacion.bruto == pytest.approx(bruto_esperado)
    assert liquidacion.subtotal_reserva == pytest.approx(bruto_esperado * (1 - descuento_pct / 100))
    assert liquidacion.saldo_anterior == 0
    assert len(liquidacion.tramos) == 1
    assert liquidacion.total == pytest.approx(liquidacion.subtotal_reserva)


def test_categoria_e_se_consolida_en_liquidacion_del_r(conn, consultorio):
    id_r = _crear_profesional(conn, categoria="R")
    _crear_reserva(conn, id_r, consultorio, "Lunes", horas=2)
    id_e = _crear_profesional(conn, categoria="E", cabeza_equipo=id_r)
    _crear_reserva(conn, id_e, consultorio, "Martes", horas=3)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_r, periodo=PERIODO)

    lunes = _cantidad_dia(2026, 8, "Lunes")
    martes = _cantidad_dia(2026, 8, "Martes")
    bruto_esperado = lunes * 2 * VALOR_HORA_REGULAR + martes * 3 * VALOR_HORA_REGULAR
    descuento_pct = obtener_porcentaje_descuento(conn, 5)  # 2hs (R) + 3hs (E) = 5hs consolidadas

    assert liquidacion.bruto == pytest.approx(bruto_esperado)
    assert liquidacion.subtotal_reserva == pytest.approx(bruto_esperado * (1 - descuento_pct / 100))

    # el E no tiene liquidación propia
    with pytest.raises(ValueError):
        calcular_liquidacion(conn, id_profesional=id_e, periodo=PERIODO)


def test_tramos_se_desglosan_si_cambian_horas_semanales_a_mitad_de_mes(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    # 15/8 es sábado: agrega una reserva nueva desde ese día (sin emisión previa, se cobra completa)
    _crear_reserva(conn, id_prof, consultorio, "Martes", horas=3, vigencia_inicio="2026-08-15")

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert len(liquidacion.tramos) == 2
    assert liquidacion.tramos[0].fecha_desde == "2026-08-01"
    assert liquidacion.tramos[0].fecha_hasta == "2026-08-14"
    assert liquidacion.tramos[0].horas_semanales == pytest.approx(2)
    assert liquidacion.tramos[1].fecha_desde == "2026-08-15"
    assert liquidacion.tramos[1].fecha_hasta == "2026-08-31"
    assert liquidacion.tramos[1].horas_semanales == pytest.approx(5)
    assert liquidacion.tramos[0].descuento_pct == pytest.approx(obtener_porcentaje_descuento(conn, 2))
    assert liquidacion.tramos[1].descuento_pct == pytest.approx(obtener_porcentaje_descuento(conn, 5))
    assert liquidacion.subtotal_reserva == pytest.approx(sum(t.subtotal for t in liquidacion.tramos))


def test_pierde_descuento_horas_si_saldo_anterior_supera_tolerancia(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=100)
    # tolerancia por defecto es 0 -> cualquier saldo positivo hace perder el descuento

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    descuento_pct = obtener_porcentaje_descuento(conn, 2)
    assert liquidacion.pierde_descuento_horas is True
    # el % real se sigue aplicando y mostrando (subtotal < bruto)...
    assert liquidacion.tramos[0].descuento_pct == pytest.approx(descuento_pct)
    assert liquidacion.subtotal_reserva == pytest.approx(liquidacion.bruto * (1 - descuento_pct / 100))
    # ...pero se revierte por completo, así que el total final no cambia
    # (el % de descuento aplicado y su reversión se cancelan entre sí)
    assert liquidacion.reversion_descuento == pytest.approx(liquidacion.bruto - liquidacion.subtotal_reserva)
    assert liquidacion.total == pytest.approx(
        liquidacion.bruto + liquidacion.saldo_anterior + liquidacion.ajuste_saldo_atrasado
    )


def test_reversion_descuento_es_cero_si_las_horas_no_alcanzan_ningun_tramo(conn, consultorio):
    """Si no hay ningún tramo de descuento que aplique (0% real), no hay
    nada que revertir aunque se pierda el descuento por saldo atrasado."""
    conn.execute("DELETE FROM EsquemaDescuentos")
    conn.commit()
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=100)
    assert obtener_porcentaje_descuento(conn, 2) == 0

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.pierde_descuento_horas is True
    assert liquidacion.reversion_descuento == 0


def test_no_pierde_descuento_si_saldo_anterior_dentro_de_tolerancia(conn, consultorio):
    obtener_repositorio(conn, "Configuracion").actualizar(1, ToleranciaDeudaDescuento=500)
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=100)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.pierde_descuento_horas is False
    assert liquidacion.tramos[0].descuento_pct == pytest.approx(obtener_porcentaje_descuento(conn, 2))


def test_suspender_descuento_periodo_mantiene_perdido_el_descuento_de_horas(conn, consultorio):
    """DC-06 §5.2: aunque el saldo ya volvió a estar dentro de tolerancia,
    si el operador eligió NO restablecer el descuento, sigue perdido para
    esa liquidación puntual — pero el ajuste por saldo atrasado (mecanismo
    aparte) no se ve afectado, porque depende solo del saldo real."""
    from app.negocio.pagos import suspender_descuento_periodo

    obtener_repositorio(conn, "Configuracion").actualizar(1, ToleranciaDeudaDescuento=500)
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=100)  # ya dentro de tolerancia
    suspender_descuento_periodo(conn, id_profesional=id_prof, periodo=PERIODO)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.pierde_descuento_horas is True
    assert liquidacion.ajuste_saldo_atrasado == 0  # no se reactiva por la suspensión manual


def test_suspender_descuento_periodo_no_afecta_otros_periodos(conn, consultorio):
    """La decisión es por período puntual: no arrastra a los meses
    siguientes, que se evalúan de forma independiente."""
    from app.negocio.pagos import suspender_descuento_periodo

    obtener_repositorio(conn, "Configuracion").actualizar(1, ToleranciaDeudaDescuento=500)
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=100)
    suspender_descuento_periodo(conn, id_profesional=id_prof, periodo=PERIODO_ANTERIOR)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.pierde_descuento_horas is False


def test_plazo_extendido_vigente_no_pierde_descuento_ni_recarga(conn, consultorio):
    """Bug real reportado por la clienta (caso testigo R38/R54): "tienen
    plazo extendido hasta el día 15 configurado en su ficha, me genera la
    liquidación con recargos y reversión de descuentos, eso recién lo
    tiene que aplicar cuando vence ese plazo extendido". "Hoy" en este
    archivo es 2026-08-15 (`FechaFicticia` del fixture `conn`) — un
    `PlazoPagoExtendido` en esa misma fecha o después sigue vigente."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, SaldoCuentaAnterior=100, PlazoPagoExtendido="2026-08-15",
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.pierde_descuento_horas is False
    assert liquidacion.reversion_descuento == 0
    assert liquidacion.ajuste_saldo_atrasado == 0


def test_plazo_extendido_vencido_vuelve_a_perder_descuento_y_recargar(conn, consultorio):
    """Mismo escenario, pero el plazo ya venció (anterior a "hoy") — el
    saldo atrasado vuelve a contar normalmente, igual que si nunca
    hubiera tenido un plazo extendido."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, SaldoCuentaAnterior=100, PlazoPagoExtendido="2026-08-10",
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.pierde_descuento_horas is True
    assert liquidacion.reversion_descuento == pytest.approx(liquidacion.bruto - liquidacion.subtotal_reserva)


def test_recargo_pendiente_de_revertir_devuelve_el_recargo_de_la_ultima_emision_no_enviada(conn):
    """Pedido explícito de la clienta (caso testigo X39 Casagrande): al
    pasar un R a X, si la última liquidación del período (sin enviar)
    ya le acreditó un recargo por saldo atrasado, hay que poder
    recuperar ese importe para revertirlo del saldo."""
    from app.negocio.liquidaciones import emitir_liquidacion, recargo_pendiente_de_revertir

    obtener_repositorio(conn, "Configuracion").actualizar(
        1, ToleranciaDeudaDescuento=500, PorcentajeAjusteSaldoAtrasado=3,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Casagrande", SaldoCuentaAnterior=42224,
    )
    _, liquidacion = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.ajuste_saldo_atrasado == pytest.approx(42224 * 0.03)

    recargo = recargo_pendiente_de_revertir(conn, id_prof, PERIODO)

    assert recargo == pytest.approx(liquidacion.ajuste_saldo_atrasado)


def test_recargo_pendiente_de_revertir_da_cero_si_la_ultima_emision_ya_se_envio(conn):
    """El recargo ya quedó comunicado en un documento real enviado — no
    se revierte en silencio, queda para una corrección manual."""
    from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio, recargo_pendiente_de_revertir

    obtener_repositorio(conn, "Configuracion").actualizar(
        1, ToleranciaDeudaDescuento=500, PorcentajeAjusteSaldoAtrasado=3,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Casagrande", SaldoCuentaAnterior=42224,
    )
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=id_prof, periodo=PERIODO, enviada=True)

    assert recargo_pendiente_de_revertir(conn, id_prof, PERIODO) == 0.0


def test_recargo_pendiente_de_revertir_da_cero_sin_ninguna_emision(conn):
    from app.negocio.liquidaciones import recargo_pendiente_de_revertir

    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Casagrande", SaldoCuentaAnterior=42224,
    )
    assert recargo_pendiente_de_revertir(conn, id_prof, PERIODO) == 0.0


def test_dia_plazo_extendido_automatico_protege_aunque_no_este_materializado(conn, consultorio):
    """Bug real confirmado contra la base real de la clienta (R38/R54):
    `DiaPlazoExtendidoAutomatico` configurado en la ficha (15, en este
    caso) pero `PlazoPagoExtendido` seguía en NULL para el período
    vigente — `_aplicar_plazos_extendidos_automaticos` solo lo
    materializa al avanzar de mes, así que un profesional al que recién
    se le configura el día quedaba sin protección hasta el próximo
    avance. Acá se resuelve directo contra el día del período que se
    está liquidando, sin depender de que `PlazoPagoExtendido` ya
    exista. "Hoy" es 2026-08-15 (`FechaFicticia`): día 15 sigue
    vigente."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, SaldoCuentaAnterior=100, DiaPlazoExtendidoAutomatico=15, PlazoPagoExtendido=None,
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.pierde_descuento_horas is False
    assert liquidacion.reversion_descuento == 0
    assert liquidacion.ajuste_saldo_atrasado == 0


def test_dia_plazo_extendido_automatico_vencido_vuelve_a_recargar(conn, consultorio):
    """Mismo mecanismo, pero el día configurado (10) ya pasó respecto de
    "hoy" (15) — vuelve a evaluarse por tolerancia tal cual."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, SaldoCuentaAnterior=100, DiaPlazoExtendidoAutomatico=10, PlazoPagoExtendido=None,
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.pierde_descuento_horas is True
    assert liquidacion.reversion_descuento == pytest.approx(liquidacion.bruto - liquidacion.subtotal_reserva)


def test_ajuste_saldo_atrasado_por_encima_de_tolerancia(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=1000)
    # tolerancia por defecto 0, PorcentajeAjusteSaldoAtrasado por defecto 3%

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.ajuste_saldo_atrasado == pytest.approx(30)


def test_ajuste_no_aplica_dentro_de_tolerancia(conn, consultorio):
    obtener_repositorio(conn, "Configuracion").actualizar(1, ToleranciaDeudaDescuento=2000)
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=1000)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.ajuste_saldo_atrasado == 0


def test_pago_imputado_a_mes_anterior_regulariza_antes_de_calcular_y_evita_ajuste(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=1000)

    liquidacion_antes = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion_antes.ajuste_saldo_atrasado > 0
    assert liquidacion_antes.pierde_descuento_horas is True

    # paga el saldo del mes anterior (2026-07) antes de que se calcule/emita la liquidación
    registrar_pago(conn, id_profesional=id_prof, monto=-1000, periodo_imputado=PERIODO_ANTERIOR)

    liquidacion_despues = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion_despues.saldo_anterior == 0
    assert liquidacion_despues.ajuste_saldo_atrasado == 0
    assert liquidacion_despues.pierde_descuento_horas is False


def test_descuento_feriado_nacional_se_lista_por_dia(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    assert fecha_a_dia_semana(date(2026, 8, 17)) == "Lunes"
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-17", Descripcion="Feriado de prueba", Tipo="Feriado nacional",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    descuento_pct = obtener_porcentaje_descuento(conn, 2)
    monto_esperado = 2 * VALOR_HORA_REGULAR * (1 - descuento_pct / 100)

    assert len(liquidacion.descuentos_feriados) == 1
    assert liquidacion.descuentos_feriados[0].fecha == "2026-08-17"
    assert liquidacion.descuentos_feriados[0].monto == pytest.approx(monto_esperado)
    assert liquidacion.descuentos_no_laborables == []
    assert liquidacion.total == pytest.approx(liquidacion.subtotal_reserva - monto_esperado)


def test_porcentaje_de_feriado_es_independiente_del_no_laborable(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    guardar_porcentaje_tipo_fecha_especial(conn, "Feriado nacional", 50)
    guardar_porcentaje_tipo_fecha_especial(conn, "Día no laborable", 100)
    conn.commit()
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-17", Descripcion="Feriado de prueba", Tipo="Feriado nacional",
    )
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-24", Descripcion="No laborable de prueba", Tipo="Día no laborable",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    descuento_pct = obtener_porcentaje_descuento(conn, 2)
    monto_completo = 2 * VALOR_HORA_REGULAR * (1 - descuento_pct / 100)

    assert liquidacion.descuentos_feriados[0].monto == pytest.approx(monto_completo * 0.5)
    assert liquidacion.descuentos_no_laborables[0].monto == pytest.approx(monto_completo)


def test_descuento_dia_no_laborable_va_en_lista_separada(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-24", Descripcion="No laborable de prueba", Tipo="Día no laborable",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.descuentos_feriados == []
    assert len(liquidacion.descuentos_no_laborables) == 1
    assert liquidacion.descuentos_no_laborables[0].fecha == "2026-08-24"


def test_feriado_pendiente_agregado_despues_de_emitida_la_liquidacion_del_mes_anterior(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO_ANTERIOR, fecha_emision="2026-07-01")

    # el 20/7 (lunes) se agrega como feriado extraordinario DESPUÉS de emitida julio
    assert fecha_a_dia_semana(date(2026, 7, 20)) == "Lunes"
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-07-20", Descripcion="Feriado extraordinario", Tipo="Feriado nacional",
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert len(liquidacion.feriados_pendientes) == 1
    assert liquidacion.feriados_pendientes[0].fecha == "2026-07-20"
    descuento_pct = obtener_porcentaje_descuento(conn, 2)
    assert liquidacion.feriados_pendientes[0].monto == pytest.approx(2 * VALOR_HORA_REGULAR * (1 - descuento_pct / 100))


def test_feriado_conocido_antes_de_emitir_no_queda_pendiente(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-07-06", Descripcion="Feriado conocido", Tipo="Feriado nacional",
    )
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO_ANTERIOR, fecha_emision="2026-07-10")

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.feriados_pendientes == []


def test_aisladas_mes_en_curso_y_mes_anterior(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    conn.execute("UPDATE Configuracion SET RecargoPorcentajeAisladas = 10 WHERE IdConfiguracion = 1")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-07-06",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=1,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.total_aisladas_mes_en_curso == pytest.approx(2 * VALOR_HORA_AISLADA)
    assert liquidacion.total_aisladas_mes_anterior == pytest.approx(2 * VALOR_HORA_AISLADA * 1.10)


def test_aislada_imputada_al_periodo_siguiente_no_se_cuenta_en_el_mes_de_su_fecha(conn, consultorio):
    """Bug real reportado por la clienta (caso testigo R51 Laura
    Garrido): una reserva aislada fechada DENTRO del mes que se está
    calculando, pero con `PeriodoImputado` explícito al mes siguiente
    (el default de "Período a imputar" para categoría R, ver
    `_resolver_periodo_imputar` en `app.gui.pantallas.reservas`), no
    tiene que contarse en la liquidación del mes de su fecha aunque esa
    liquidación se recalcule/reemita después de creada — antes de este
    fix, `_aisladas_periodo` solo miraba la fecha real y nunca leía
    `PeriodoImputado`, así que la igual la contaba en agosto."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-08-23",
        HoraInicio=13, HoraFin=18, Estado="Confirmada", AplicaRecargo=0,
        PeriodoImputado="2026-09",
    )
    liquidacion_agosto = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion_agosto.total_aisladas_mes_en_curso == 0.0
    assert liquidacion_agosto.total_aisladas_mes_anterior == 0.0

    liquidacion_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    assert liquidacion_septiembre.total_aisladas_mes_en_curso == 0.0
    assert liquidacion_septiembre.total_aisladas_mes_anterior == pytest.approx(5 * VALOR_HORA_AISLADA)


def test_aislada_imputada_al_periodo_actual_se_cuenta_pese_a_la_de_periodo_siguiente(conn, consultorio):
    """Mismo escenario que el test de arriba, pero confirmando que una
    aislada con `PeriodoImputado` explícito al MISMO mes de su fecha
    ("actual", la opción no-default) sigue contándose en "mes en
    curso" como siempre — el fix no excluye de más, solo la que
    explícitamente dice que es para otro período."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-08-23",
        HoraInicio=13, HoraFin=18, Estado="Confirmada", AplicaRecargo=0,
        PeriodoImputado="2026-08",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.total_aisladas_mes_en_curso == pytest.approx(5 * VALOR_HORA_AISLADA)


def test_aislada_usa_el_valor_congelado_no_el_vigente_del_consultorio(conn, consultorio):
    """Bug real reportado por la clienta: una aislada tomada a fin de
    julio pero imputada/incluida en la liquidación de agosto (vía
    "aisladas_mes_anterior") tiene que usar el valor que tenía el
    consultorio en julio (cuando se tomó), no el vigente en agosto si
    hubo un aumento de por medio — "el valor que se aplica es el valor
    que tiene la reserva en noviembre, no en diciembre" (mismo caso,
    meses distintos)."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-07-06",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
        ValorHoraAlMomentoDeLaReserva=VALOR_HORA_AISLADA,
    )
    # Aumento: el consultorio pasa a valer el doble para agosto.
    obtener_repositorio(conn, "Consultorio").actualizar(consultorio, ValorHoraAisladaActual=VALOR_HORA_AISLADA * 2)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.total_aisladas_mes_anterior == pytest.approx(2 * VALOR_HORA_AISLADA)


def test_reserva_aislada_cancelada_no_se_factura(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=11, Estado="Cancelada", AplicaRecargo=0,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.total_aisladas_mes_en_curso == 0


def test_reserva_aislada_de_reubicacion_no_genera_cargo(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=1, EsReubicacion=1,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.total_aisladas_mes_en_curso == 0


def test_reserva_extraordinaria_de_un_r_usa_el_monto_manual_no_hora_por_tarifa(conn, consultorio):
    """#38, segunda vuelta: antes de abrir "Reservas extraordinarias" a
    categoría R, `_aisladas_periodo` nunca había necesitado distinguir
    `EsExtraordinaria` — calculaba TODO con hora×tarifa, lo que hubiera
    facturado un número incorrecto (ignorando el monto manual cargado a
    mano) apenas un R tuviera una."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-08-05",
        HoraInicio=9, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
        EsExtraordinaria=1, ItemExtraordinario="Ajuste puntual", MontoExtraordinario=12345,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    # 12345, no 2 * VALOR_HORA_AISLADA (1000) — confirma que no se coló
    # ningún cálculo por hora×tarifa.
    assert liquidacion.total_aisladas_mes_en_curso == pytest.approx(12345)
    assert liquidacion.aisladas_mes_en_curso[0].item_extraordinario == "Ajuste puntual"


def test_descuento_vacaciones_al_cruzar_fin_de_mes_reparte_segun_los_dias_reales_de_cada_mes(conn, consultorio):
    """Pedido explícito de la clienta, con casos testigo reales (R9 Luz,
    R32 Andrea Calle): un período de vacaciones que cruza de un mes a
    otro SIN exceder el cupo reparte el ValorBonificado entre los dos
    meses según los días reales de cada uno (consumo cronológico del
    cupo desde el primer día del período) — acá, reservas todos los
    días por igual: 4 de los 7 días del período (28/8 al 3/9) caen en
    agosto y 3 en septiembre, así que la proporción es 4/7 y 3/7."""
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    id_prof = _crear_profesional(conn)
    for dia in dias:
        _crear_reserva(conn, id_prof, consultorio, dia, horas=2)
    from app.negocio.vacaciones import crear_vacacion
    id_vacacion, _ = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-08-28", fecha_hasta="2026-09-03",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    liq_agosto = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-08")
    liq_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")

    assert liq_agosto.total_descuento_vacaciones == pytest.approx(vacacion["ValorBonificado"] * 4 / 7)
    assert liq_septiembre.total_descuento_vacaciones == pytest.approx(vacacion["ValorBonificado"] * 3 / 7)
    suma = liq_agosto.total_descuento_vacaciones + liq_septiembre.total_descuento_vacaciones
    assert suma == pytest.approx(vacacion["ValorBonificado"])


def test_descuento_vacaciones_al_cruzar_fin_de_anio_en_registro_viejo_reparte_segun_los_dias(
    conn, consultorio, monkeypatch,
):
    # Una vacación no puede cargarse cruzando de año calendario (el cupo es
    # anual), pero el cálculo de liquidaciones tiene que seguir
    # funcionando bien con registros viejos/importados de antes de esa
    # regla que sí cruzan de año — se simula ese caso salteando la
    # validación acá.
    monkeypatch.setattr("app.negocio.vacaciones._validar_periodo_no_cruza_anio", lambda *a, **k: None)
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    id_prof = _crear_profesional(conn)
    for dia in dias:
        _crear_reserva(conn, id_prof, consultorio, dia, horas=2)
    from app.negocio.vacaciones import crear_vacacion
    id_vacacion, _ = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-12-28", fecha_hasta="2027-01-03",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    liq_diciembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-12")
    liq_enero = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2027-01")

    assert liq_diciembre.total_descuento_vacaciones == pytest.approx(vacacion["ValorBonificado"] * 4 / 7)
    assert liq_enero.total_descuento_vacaciones == pytest.approx(vacacion["ValorBonificado"] * 3 / 7)


def test_descuento_vacaciones_periodo_de_mas_de_un_mes_no_tiene_impacto_economico_en_el_segundo_mes(
    conn, consultorio,
):
    """Un período de vacaciones que toma más de un mes entero (1/1 al
    14/2, con reservas todos los días) excede ampliamente el cupo anual
    por defecto (2 semanas) — el cupo se agota cronológicamente DENTRO
    de enero (a los 14 días), así que el descuento queda íntegro en
    enero y febrero en cero (caso real análogo: R32 Andrea Calle, ver
    `test_descuento_vacaciones_excede_el_cupo_agotandolo_dentro_del_
    primer_mes_no_deja_nada_para_el_segundo` más abajo, con una
    reserva semanal de un solo día)."""
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    id_prof = _crear_profesional(conn)
    for dia in dias:
        _crear_reserva(conn, id_prof, consultorio, dia, horas=2)
    from app.negocio.vacaciones import crear_vacacion
    id_vacacion, _ = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2027-01-01", fecha_hasta="2027-02-14",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    liq_enero = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2027-01")
    liq_febrero = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2027-02")

    assert liq_enero.total_descuento_vacaciones == pytest.approx(vacacion["ValorBonificado"])
    assert liq_febrero.total_descuento_vacaciones == 0


def test_descuento_licencias_dia_por_dia(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    from app.negocio.licencias import crear_licencia
    id_tipo = obtener_repositorio(conn, "TipoLicencia").listar(Nombre="Licencia médica")[0]["IdTipoLicencia"]
    id_licencia, _ = crear_licencia(
        conn, id_profesional=id_prof, id_tipo_licencia=id_tipo,
        fecha_desde="2026-08-29", fecha_hasta="2026-09-04",
    )
    licencia = obtener_repositorio(conn, "Licencia").obtener(id_licencia)
    assert licencia["ValorBonificado"] > 0

    liq_agosto = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-08")
    liq_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    suma = liq_agosto.total_descuento_licencias + liq_septiembre.total_descuento_licencias
    assert suma == pytest.approx(licencia["ValorBonificado"])


def test_descuento_licencias_puede_cruzar_de_anio_a_otro(conn, consultorio):
    # A diferencia de vacaciones, las licencias no tienen cupo anual: se
    # puede cargar un único registro cruzando de año calendario y el
    # sistema reparte el ValorBonificado mes a mes igual que cuando cruza
    # de mes dentro del mismo año.
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    from app.negocio.licencias import crear_licencia
    id_tipo = obtener_repositorio(conn, "TipoLicencia").listar(Nombre="Licencia médica")[0]["IdTipoLicencia"]
    id_licencia, _ = crear_licencia(
        conn, id_profesional=id_prof, id_tipo_licencia=id_tipo,
        fecha_desde="2026-12-28", fecha_hasta="2027-01-03",
    )
    licencia = obtener_repositorio(conn, "Licencia").obtener(id_licencia)
    assert licencia["ValorBonificado"] > 0

    liq_diciembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-12")
    liq_enero = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2027-01")
    suma = liq_diciembre.total_descuento_licencias + liq_enero.total_descuento_licencias
    assert suma == pytest.approx(licencia["ValorBonificado"])


def test_descuento_vacaciones_dentro_del_cupo_muestra_fechas_recortadas_por_mes(conn, consultorio):
    """Caso testigo real (R9 Luz Riváldez Sánchez, 25/1 al 7/2): una
    vacación que entra ENTERA dentro del cupo anual (sin excederlo) se
    reparte entre los meses que cruza mostrando, en cada uno, SOLO las
    fechas de ese mes (no el rango completo) y el monto que corresponde
    a esos días reales — acá, con una sola reserva semanal los martes,
    el período cae exactamente mitad en enero (un martes) y mitad en
    febrero (otro martes)."""
    id_prof = _crear_profesional(conn)
    _crear_reserva(conn, id_prof, consultorio, "Martes", horas=2)
    from app.negocio.vacaciones import crear_vacacion
    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2027-01-25", fecha_hasta="2027-02-07",
    )
    assert advertencias == []  # entra justo en el cupo, sin exceder
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    liq_enero = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2027-01")
    liq_febrero = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2027-02")

    assert liq_enero.descuento_vacaciones == [
        ItemVacacion(
            id_vacacion=id_vacacion, fecha_desde="2027-01-25", fecha_hasta="2027-01-31",
            monto=pytest.approx(vacacion["ValorBonificado"] / 2),
        ),
    ]
    assert liq_febrero.descuento_vacaciones == [
        ItemVacacion(
            id_vacacion=id_vacacion, fecha_desde="2027-02-01", fecha_hasta="2027-02-07",
            monto=pytest.approx(vacacion["ValorBonificado"] / 2),
        ),
    ]


def test_descuento_vacaciones_que_excede_el_cupo_deja_remanente_para_el_segundo_mes(conn, consultorio):
    """Si el cupo no se agota del todo dentro del primer mes, el mes
    siguiente SÍ muestra una línea — con TODOS los días de ausencia de
    ese mes (no se recorta la fecha por el remanente), pero el monto
    limitado a lo que quedaba de cupo. Acá, con una reserva semanal los
    martes y un pedido de 5 semanas (26/1, 2/2, 9/2, 16/2 y 23/2) contra
    un cupo de 2: el cupo se agota recién en la segunda semana de
    febrero (2/2), así que enero se lleva 1 semana de cupo y febrero la
    semana restante, aunque el profesional esté ausente los martes de
    febrero hasta el 23/2 inclusive."""
    id_prof = _crear_profesional(conn)
    _crear_reserva(conn, id_prof, consultorio, "Martes", horas=2)
    from app.negocio.vacaciones import crear_vacacion
    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2027-01-26", fecha_hasta="2027-02-23",
    )
    assert len(advertencias) == 1  # excede el cupo de 2 semanas (pide 5)
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    liq_enero = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2027-01")
    liq_febrero = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2027-02")

    mitad = vacacion["ValorBonificado"] / 2  # 2 semanas de cupo repartidas en 1 + 1
    assert liq_enero.descuento_vacaciones == [
        ItemVacacion(
            id_vacacion=id_vacacion, fecha_desde="2027-01-26", fecha_hasta="2027-01-31",
            monto=pytest.approx(mitad),
        ),
    ]
    assert liq_febrero.descuento_vacaciones == [
        ItemVacacion(
            id_vacacion=id_vacacion, fecha_desde="2027-02-01", fecha_hasta="2027-02-23",
            monto=pytest.approx(mitad),
        ),
    ]


def test_descuento_vacaciones_respeta_tope_de_cupo_sin_duplicar(conn, consultorio):
    # cupo chico a propósito para forzar que la vacación exceda y se prorratee
    obtener_repositorio(conn, "Configuracion").actualizar(1, SemanasVacacionesMaximasPorAnio=0.5)
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    id_prof = _crear_profesional(conn)
    for dia in dias:
        _crear_reserva(conn, id_prof, consultorio, dia, horas=2)
    from app.negocio.vacaciones import crear_vacacion
    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-08-28", fecha_hasta="2026-09-03",  # 1 semana pedida
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert len(advertencias) == 1  # excede el cupo de 0.5 semanas
    assert 0 < vacacion["ValorBonificado"] < 14 * VALOR_HORA_REGULAR  # capeado, no el bruto semanal completo

    liq_agosto = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-08")
    liq_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    suma = liq_agosto.total_descuento_vacaciones + liq_septiembre.total_descuento_vacaciones
    # la suma entre los dos meses tiene que dar EXACTO el ValorBonificado ya
    # capeado, nunca más (antes del fix se recalculaba sobre el rango
    # completo pedido y se perdía el recorte por cupo agotado)
    assert suma == pytest.approx(vacacion["ValorBonificado"])


def test_descuento_licencias_respeta_tope_de_duracion_maxima_sin_duplicar(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    from app.negocio.licencias import crear_licencia
    id_tipo = obtener_repositorio(conn, "TipoLicencia").listar(Nombre="Licencia por duelo")[0]["IdTipoLicencia"]  # 5 días, 100%
    # pide 12 días (30/8 al 10/9); el tope de 5 días solo llega a cubrir hasta el 3/9,
    # así que el lunes 7/9 (dentro del rango pedido pero fuera del bonificable) es excedente
    assert fecha_a_dia_semana(date(2026, 9, 7)) == "Lunes"
    id_licencia, advertencias = crear_licencia(
        conn, id_profesional=id_prof, id_tipo_licencia=id_tipo,
        fecha_desde="2026-08-30", fecha_hasta="2026-09-10",
    )
    licencia = obtener_repositorio(conn, "Licencia").obtener(id_licencia)
    assert len(advertencias) == 1

    liq_agosto = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-08")
    liq_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    suma = liq_agosto.total_descuento_licencias + liq_septiembre.total_descuento_licencias
    # si se contara el lunes 7/9 (excedente) la suma daría de más
    assert suma == pytest.approx(licencia["ValorBonificado"])


def test_descuento_licencias_se_ordena_por_fecha_y_luego_codigo_de_profesional(conn, consultorio):
    """Pedido explícito de la clienta: "que las licencias se ordenen en
    la tabla de más próximo arriba a lo que viene después luego... en
    caso de igualdad de fechas que sea por código de profesional" — el
    mismo orden de la tabla de la solapa Licencias se traslada al PDF de
    liquidaciones, que itera `liquidacion.descuento_licencias` tal cual
    viene de `_calcular_descuento_licencias`. Un R consolida
    económicamente las horas y licencias de sus E (DC-01 §1.1,
    `ids_consolidados`, que siempre devuelve primero al R); acá el E
    tiene código "A1" (alfabéticamente antes que "R5" del R) y, con la
    MISMA FechaDesde que la licencia del R, tiene que listarse primero
    en el PDF pese a que `ids_consolidados` devuelve al R antes."""
    from app.negocio.licencias import crear_licencia

    id_r = _crear_profesional(conn, categoria="R")
    obtener_repositorio(conn, "Profesional").actualizar(id_r, IdCodigo="R5")
    _crear_reserva(conn, id_r, consultorio, "Lunes", horas=2)
    id_e = _crear_profesional(conn, categoria="E", cabeza_equipo=id_r)
    obtener_repositorio(conn, "Profesional").actualizar(id_e, IdCodigo="A1")
    _crear_reserva(conn, id_e, consultorio, "Martes", horas=2)

    id_tipo = obtener_repositorio(conn, "TipoLicencia").listar(Nombre="Licencia médica")[0]["IdTipoLicencia"]
    id_licencia_r, _ = crear_licencia(
        conn, id_profesional=id_r, id_tipo_licencia=id_tipo, fecha_desde="2026-08-03", fecha_hasta="2026-08-09",
    )
    id_licencia_e, _ = crear_licencia(
        conn, id_profesional=id_e, id_tipo_licencia=id_tipo, fecha_desde="2026-08-03", fecha_hasta="2026-08-09",
    )

    liquidacion = calcular_liquidacion(conn, id_profesional=id_r, periodo=PERIODO)
    assert [item.id_licencia for item in liquidacion.descuento_licencias] == [id_licencia_e, id_licencia_r]


def test_emitir_liquidacion_rechaza_reemitir_periodo_anterior_a_uno_ya_emitido(conn, consultorio):
    """El período posterior (septiembre) tiene que estar REALMENTE
    alcanzado por el período operativo para que bloquee — fijado acá
    explícitamente en vez de depender de la fecha real del sistema al
    correr el test (ver `test_emitir_liquidacion_no_rechaza_reemitir_si_
    el_periodo_posterior_es_solo_una_preview_futura`, el caso que este
    mismo fijo corrigió)."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    conn.execute("UPDATE Configuracion SET PeriodoOperativoActual = '2026-09' WHERE IdConfiguracion = 1")
    conn.commit()
    emitir_liquidacion(conn, id_profesional=id_prof, periodo="2026-08", fecha_emision="2026-08-01")
    emitir_liquidacion(conn, id_profesional=id_prof, periodo="2026-09", fecha_emision="2026-09-01")

    with pytest.raises(ValueError):
        emitir_liquidacion(conn, id_profesional=id_prof, periodo="2026-08", fecha_emision="2026-09-15")


def test_emitir_liquidacion_no_rechaza_reemitir_si_el_periodo_posterior_es_solo_una_preview_futura(
    conn, consultorio,
):
    """Bug real reportado por la clienta: parada en agosto (período
    operativo actual), cargó una reserva aislada de septiembre (mes
    futuro) con "Período a imputar" = actual — eso dispara
    `regenerar_si_corresponde` para septiembre (`_resolver_periodo_
    imputar`, `reservas.py`), que crea una `LiquidacionEmitida` de
    septiembre puramente de previsualización, sin que ningún avance de
    mes la haya "cerrado" todavía. Eso bloqueaba reemitir agosto (el
    período EN CURSO) con el mensaje de "ya hay períodos posteriores" —
    pensado para un mes posterior realmente cerrado, no para una preview
    de un mes que ni siquiera llegó."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    conn.execute("UPDATE Configuracion SET PeriodoOperativoActual = '2026-08' WHERE IdConfiguracion = 1")
    conn.commit()
    emitir_liquidacion(conn, id_profesional=id_prof, periodo="2026-08", fecha_emision="2026-08-01")
    emitir_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")  # preview futura, sin cerrar

    emitir_liquidacion(conn, id_profesional=id_prof, periodo="2026-08", fecha_emision="2026-08-20")  # no explota


def test_emitir_liquidacion_de_un_periodo_futuro_sin_cerrar_no_infla_el_saldo_actual(conn, consultorio):
    """Segunda vuelta del mismo bug real: la clienta reportó "saldo
    actual" muy superior al del mes en algunos profesionales con una
    reserva aislada agendada para un mes futuro (diciembre, parada en
    noviembre). La emisión preview de ese mes futuro (disparada sola por
    `regenerar_si_corresponde` al cargar/editar esa reserva) tiene que
    dejar su `LiquidacionEmitida`/monto al día para quien quiera verla,
    pero SIN acreditar nada a `SaldoCuentaActual` todavía — ese campo
    representa solo el período operativo real (agosto en este test), no
    la suma de agosto + la preview de septiembre."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    conn.execute("UPDATE Configuracion SET PeriodoOperativoActual = '2026-08' WHERE IdConfiguracion = 1")
    conn.commit()

    _, liq_agosto = emitir_liquidacion(conn, id_profesional=id_prof, periodo="2026-08", fecha_emision="2026-08-01")
    saldo_tras_agosto = obtener_repositorio(conn, "Profesional").obtener(id_prof)["SaldoCuentaActual"]
    assert saldo_tras_agosto == pytest.approx(liq_agosto.monto_generado)

    id_liq_sep, liq_septiembre = emitir_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    assert liq_septiembre.monto_generado > 0  # la preview tiene un monto real, no cero

    registro_sep = obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liq_sep)
    assert registro_sep["MontoGenerado"] == pytest.approx(liq_septiembre.monto_generado)

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    # El saldo actual sigue siendo SOLO el de agosto — la preview de
    # septiembre no se le suma encima.
    assert profesional["SaldoCuentaActual"] == pytest.approx(saldo_tras_agosto)


def test_marcar_estado_envio_falla_sin_liquidacion_emitida(conn):
    id_prof = _crear_profesional(conn)
    with pytest.raises(ValueError):
        marcar_estado_envio(conn, id_profesional=id_prof, periodo=PERIODO, enviada=True)


def test_marcar_estado_envio_marca_y_revierte(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")

    marcar_estado_envio(conn, id_profesional=id_prof, periodo=PERIODO, enviada=True)
    ultima = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_prof, Periodo=PERIODO)[0]
    assert ultima["EstadoEnvio"] == "Enviada"

    marcar_estado_envio(conn, id_profesional=id_prof, periodo=PERIODO, enviada=False)
    ultima = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_prof, Periodo=PERIODO)[0]
    assert ultima["EstadoEnvio"] == "No enviada"


def test_marcar_estado_envio_actua_sobre_la_ultima_emision(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    id_liq_1, _ = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")
    id_liq_2, _ = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-05")

    marcar_estado_envio(conn, id_profesional=id_prof, periodo=PERIODO, enviada=True)

    repo = obtener_repositorio(conn, "LiquidacionEmitida")
    assert repo.obtener(id_liq_2)["EstadoEnvio"] == "Enviada"
    assert repo.obtener(id_liq_1)["EstadoEnvio"] == "No enviada"


def test_reserva_agregada_sin_emision_previa_se_cobra_completa(conn, consultorio):
    id_prof = _crear_profesional(conn)
    id_reserva = _crear_reserva(conn, id_prof, consultorio, "Martes", horas=2, vigencia_inicio="2026-08-15")
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    # martes de agosto 2026 desde el 15 en adelante: 18 y 25
    assert liquidacion.bruto == pytest.approx(2 * 2 * VALOR_HORA_REGULAR)
    assert liquidacion.horas_regulares_agregadas == []
    assert id_reserva is not None


def test_reserva_agregada_luego_de_emitida_y_enviada_se_traslada_al_mes_siguiente(conn, consultorio):
    """Si la liquidación de ese mes ya quedó "Enviada" al profesional, una
    reserva agregada después se difiere al mes siguiente — no se reabre
    una liquidación que el profesional ya recibió."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")
    marcar_estado_envio(conn, id_profesional=id_prof, periodo=PERIODO, enviada=True)

    id_reserva_nueva = _crear_reserva(conn, id_prof, consultorio, "Martes", horas=2, vigencia_inicio="2026-08-15")

    liq_agosto = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    lunes_en_agosto = _cantidad_dia(2026, 8, "Lunes")
    assert liq_agosto.bruto == pytest.approx(lunes_en_agosto * 2 * VALOR_HORA_REGULAR)
    assert liq_agosto.horas_regulares_agregadas == []

    liq_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    assert len(liq_septiembre.horas_regulares_agregadas) == 1
    item = liq_septiembre.horas_regulares_agregadas[0]
    assert item.id_reserva_regular == id_reserva_nueva
    assert liq_septiembre.total_horas_regulares_agregadas > 0


def test_reserva_agregada_luego_de_emitida_pero_no_enviada_se_cobra_ese_mismo_mes(conn, consultorio):
    """Bug real reportado por la clienta: emitió la liquidación una vez
    (sin enviarla) y después, ese mismo mes, cambió a un profesional de
    consultorio a mitad de mes (finalizar + crear de nuevo, típico de un
    cambio de consultorio) — la reserva nueva quedaba en $0 ese mes y la
    plata aparecía recién al mes siguiente, aunque nadie hubiera visto
    todavía la liquidación de este mes. Si la última emisión del período
    sigue "No enviada"/"Regenerada no enviada", el cambio se refleja
    completo ese mismo mes."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")

    id_reserva_nueva = _crear_reserva(conn, id_prof, consultorio, "Martes", horas=2, vigencia_inicio="2026-08-15")

    liq_agosto = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    lunes_en_agosto = _cantidad_dia(2026, 8, "Lunes")
    martes_desde_15_agosto = sum(
        1 for d in range(15, 32) if fecha_a_dia_semana(date(2026, 8, d)) == "Martes"
    )
    assert liq_agosto.bruto == pytest.approx(
        lunes_en_agosto * 2 * VALOR_HORA_REGULAR + martes_desde_15_agosto * 2 * VALOR_HORA_REGULAR
    )
    assert liq_agosto.horas_regulares_agregadas == []

    liq_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    assert liq_septiembre.horas_regulares_agregadas == []
    assert id_reserva_nueva is not None


def test_reserva_cargada_con_anticipacion_y_luego_enviada_no_se_duplica_el_mes_siguiente(conn, consultorio):
    """Bug real confirmado contra la base real de la clienta (caso R90
    Coltro, ver comentario de `ReservaRegular.FechaCarga` en
    `schema.sql`): cargó la reserva nueva el 3/8 con Vigencia desde el
    15/8 (unos días por delante, a propósito) — en ese momento agosto
    todavía no tenía ninguna emisión Enviada, así que quedó incluida
    directo en el bruto de agosto (mismo caso que el test anterior). La
    liquidación de agosto, YA con esa reserva adentro, se terminó
    marcando Enviada más tarde (18/8). Antes de esta ronda, el mes
    siguiente la volvía a sumar como "horas regulares agregadas" porque
    comparaba `VigenciaInicio` (15/8) contra la fecha de esa emisión
    Enviada (18/8) — 15/8 no es posterior a 18/8, así que ni siquiera
    debería haber disparado la vieja condición rota en este escenario
    puntual; el bug real aparecía cuando la emisión Enviada quedaba
    fechada ANTES del 15/8 (ej. el mismo 3/8, el día que se cargó) — ver
    el próximo test, que sí reproduce esa combinación exacta."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")

    id_reserva_nueva = _crear_reserva(
        conn, id_prof, consultorio, "Martes", horas=2, vigencia_inicio="2026-08-15", fecha_carga="2026-08-03",
    )
    calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)  # recalcula con la reserva nueva adentro
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-18")
    marcar_estado_envio(conn, id_profesional=id_prof, periodo=PERIODO, enviada=True)

    liq_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    assert liq_septiembre.horas_regulares_agregadas == []
    assert id_reserva_nueva is not None


def test_reserva_cargada_antes_de_enviar_pero_con_vigencia_futura_no_se_duplica(conn, consultorio):
    """Mismo bug real (R90 Coltro), reproduciendo la combinación EXACTA
    que lo disparaba: la reserva se carga (`FechaCarga`) ANTES de que la
    liquidación de ese mes termine enviándose, pero con una Vigencia
    desde unos días DESPUÉS de esa fecha de envío — con el criterio
    viejo (`VigenciaInicio > fecha_corte`) esto se leía como "llegó
    tarde" y se cobraba otra vez el mes siguiente, aunque ya estuviera
    adentro del bruto que el profesional recibió. Con `FechaCarga` en su
    lugar, no se duplica."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")

    # Cargada el 3/8 (antes de que agosto se envíe), con Vigencia desde
    # el 15/8 — entra directo en el bruto de agosto en el momento de
    # cargarla (nada que excluir todavía, agosto sigue "No enviada").
    id_reserva_nueva = _crear_reserva(
        conn, id_prof, consultorio, "Martes", horas=2, vigencia_inicio="2026-08-15", fecha_carga="2026-08-03",
    )
    liq_agosto = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    lunes_en_agosto = _cantidad_dia(2026, 8, "Lunes")
    martes_desde_15_agosto = sum(
        1 for d in range(15, 32) if fecha_a_dia_semana(date(2026, 8, d)) == "Martes"
    )
    assert liq_agosto.bruto == pytest.approx(
        lunes_en_agosto * 2 * VALOR_HORA_REGULAR + martes_desde_15_agosto * 2 * VALOR_HORA_REGULAR
    )
    assert liq_agosto.horas_regulares_agregadas == []

    # Agosto se envía recién el 10/8 — ANTERIOR a la Vigencia desde
    # (15/8) de la reserva nueva, aunque esa reserva ya estaba cargada
    # (y ya adentro del bruto) desde el 3/8.
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-10")
    marcar_estado_envio(conn, id_profesional=id_prof, periodo=PERIODO, enviada=True)

    liq_septiembre = calcular_liquidacion(conn, id_profesional=id_prof, periodo="2026-09")
    assert liq_septiembre.horas_regulares_agregadas == []
    assert id_reserva_nueva is not None


def test_feriado_trabajado_mes_en_curso_avisado_antes_de_emitir(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "FeriadoTrabajado").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-08-17",
        HoraInicio=9, HoraFin=11, AplicaRecargo=0, FechaCarga="2026-08-01",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert len(liquidacion.feriados_trabajados_mes_en_curso) == 1
    descuento_pct = obtener_porcentaje_descuento(conn, 2)
    esperado = 2 * VALOR_HORA_REGULAR * (1 - descuento_pct / 100)
    assert liquidacion.feriados_trabajados_mes_en_curso[0].monto == pytest.approx(esperado)
    assert liquidacion.feriados_trabajados_mes_anterior == []


def test_feriado_trabajado_mes_anterior_avisado_despues_de_emitir(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO_ANTERIOR, fecha_emision="2026-07-05")

    obtener_repositorio(conn, "FeriadoTrabajado").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-07-09",
        HoraInicio=9, HoraFin=11, AplicaRecargo=0, FechaCarga="2026-07-20",  # avisó después de emitida julio
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert len(liquidacion.feriados_trabajados_mes_anterior) == 1
    assert liquidacion.feriados_trabajados_mes_en_curso == []


def test_feriado_trabajado_avisado_a_tiempo_no_se_duplica_al_mes_siguiente(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "FeriadoTrabajado").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, Fecha="2026-07-09",
        HoraInicio=9, HoraFin=11, AplicaRecargo=0, FechaCarga="2026-07-01",  # antes de emitir julio
    )
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO_ANTERIOR, fecha_emision="2026-07-05")

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.feriados_trabajados_mes_anterior == []


def test_cargos_especiales_suman_con_signo(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    crear_cargo_especial(
        conn, id_profesional=id_prof, tipo="Débito", concepto="reintegro llave",
        monto=500, periodo_imputado=PERIODO,
    )
    crear_cargo_especial(
        conn, id_profesional=id_prof, tipo="Crédito", concepto="ajuste manual",
        monto=-200, periodo_imputado=PERIODO,
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.total_cargos_especiales == pytest.approx(300)


def test_cuotas_de_plan_pendientes_del_periodo_se_incluyen(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    id_plan = crear_plan_pago_historico(
        conn, id_profesional=id_prof, monto_refinanciado=300, cantidad_cuotas=3, mes_ano_inicio="2026-08",
    )
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.total_cuotas_plan == pytest.approx(100)

    cuota = obtener_repositorio(conn, "CuotaPlan").listar(IdPlan=id_plan, PeriodoImputado=PERIODO)[0]
    marcar_cuota_pagada(conn, cuota["IdCuota"])
    liquidacion_luego_de_pagar = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion_luego_de_pagar.total_cuotas_plan == 0


def test_emitir_liquidacion_no_toca_saldo_anterior_y_acredita_lo_generado(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=1000, SaldoCuentaActual=0)

    id_liquidacion, liquidacion = emitir_liquidacion(
        conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01",
    )
    registro = obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liquidacion)
    assert registro["Periodo"] == PERIODO
    assert registro["EstadoEnvio"] == "No enviada"
    assert registro["MontoGenerado"] == pytest.approx(liquidacion.monto_generado)

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["SaldoCuentaAnterior"] == pytest.approx(1000)  # sin tocar
    assert profesional["SaldoCuentaActual"] == pytest.approx(liquidacion.monto_generado)
    assert liquidacion.total == pytest.approx(1000 + liquidacion.monto_generado)


def test_estado_envio_y_reemision_se_derivan_solos(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)

    id_liq_1, _ = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")
    liq_1 = obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liq_1)
    assert liq_1["EstadoEnvio"] == "No enviada"
    assert liq_1["EsReemision"] == 0

    # regenerar sin haberla marcado como enviada: sigue "No enviada"
    id_liq_2, _ = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-02")
    liq_2 = obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liq_2)
    assert liq_2["EstadoEnvio"] == "No enviada"
    assert liq_2["EsReemision"] == 1

    # el operador la marca como enviada; una regeneración posterior pasa a "Regenerada no enviada"
    obtener_repositorio(conn, "LiquidacionEmitida").actualizar(id_liq_2, EstadoEnvio="Enviada")
    id_liq_3, _ = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-15")
    liq_3 = obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liq_3)
    assert liq_3["EstadoEnvio"] == "Regenerada no enviada"
    assert liq_3["EsReemision"] == 1


def test_id_profesional_liquidable_devuelve_al_r_para_un_e_consolidado(conn, consultorio):
    from app.negocio.liquidaciones import id_profesional_liquidable

    id_r = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    id_e = _crear_profesional(conn, categoria="E", cabeza_equipo=id_r)
    id_b = _crear_profesional(conn, categoria="B")

    assert id_profesional_liquidable(conn, id_r) == id_r
    assert id_profesional_liquidable(conn, id_e) == id_r
    assert id_profesional_liquidable(conn, id_b) is None


def test_emitir_liquidacion_con_omitir_si_cero_no_persiste_si_da_cero(conn):
    """Pedido explícito de la clienta ("que las liquidaciones que dan
    cero no se generen"), caso testigo Luisina Romano: un R sin ninguna
    reserva ni saldo da $0 siempre — con `omitir_si_cero=True` no se crea
    ninguna fila nueva en `LiquidacionEmitida`."""
    from app.negocio.liquidaciones import LiquidacionCeroError

    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Romano")
    with pytest.raises(LiquidacionCeroError):
        emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, omitir_si_cero=True)
    assert obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_prof) == []


def test_emitir_liquidacion_sin_omitir_si_cero_persiste_igual_si_da_cero(conn):
    """`omitir_si_cero` tiene que ser opt-in: una acción EXPLÍCITA del
    operador (el botón "Emitir liquidaciones", tildar "Enviada" en
    Centro de mensajería) nunca lo pasa — un profesional "verde" al día
    en $0 real tiene que poder emitirse/enviarse igual que cualquier
    otro, sin este guardarraíl."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Romano")
    id_liq, liquidacion = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion.total == 0
    assert obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liq) is not None


def test_emitir_liquidacion_con_omitir_si_cero_no_omite_si_hay_saldo_pendiente_real(conn):
    """El chequeo es sobre el TOTAL a abonar (saldo anterior + lo
    generado), no sobre lo generado en el período solo: un profesional
    sin actividad este mes pero con una deuda real arrastrada tiene que
    seguir emitiéndose, nunca ocultarse."""
    from app.negocio.liquidaciones import LiquidacionCeroError

    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Con deuda", SaldoCuentaAnterior=5000,
    )
    try:
        id_liq, liquidacion = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, omitir_si_cero=True)
    except LiquidacionCeroError:
        pytest.fail("No tenía que omitirse: hay un saldo anterior pendiente real.")
    assert liquidacion.total > 0
    assert obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liq) is not None


def test_emitir_liquidacion_con_omitir_si_cero_no_omite_si_el_delta_es_real(conn, consultorio):
    """Si `monto_generado` cambió de verdad contra la emisión anterior
    (ej. se dio de baja la reserva y ahora da $0), saltear la emisión
    dejaría `SaldoCuentaActual` desactualizado para siempre — el
    guardarraíl nunca esconde un cambio real, solo evita repetir un
    no-op."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    id_liq_1, liquidacion_1 = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion_1.monto_generado > 0

    obtener_repositorio(conn, "ReservaRegular").eliminar(
        obtener_repositorio(conn, "ReservaRegular").listar(IdProfesional=id_prof)[0]["IdReservaRegular"]
    )
    id_liq_2, liquidacion_2 = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, omitir_si_cero=True)
    assert liquidacion_2.total == 0
    assert id_liq_2 != id_liq_1

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["SaldoCuentaActual"] == 0


def test_regenerar_si_corresponde_no_regenera_si_sigue_dando_cero(conn):
    """Caso testigo Luisina Romano a nivel de `regenerar_si_corresponde`
    (el disparador silencioso que usan las regeneraciones en lote de
    Configuración general/Aumentos): un R sin reservas ni saldo que ya
    tiene una liquidación en $0 de antes no vuelve a generar una fila
    nueva cada vez que se lo vuelve a tocar."""
    from app.negocio.liquidaciones import regenerar_si_corresponde

    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Romano")
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    cantidad_antes = len(obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_prof))

    regenerar_si_corresponde(conn, id_profesional=id_prof, periodo=PERIODO)

    cantidad_despues = len(obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_prof))
    assert cantidad_despues == cantidad_antes


def test_emitir_liquidacion_con_omitir_si_cero_no_omite_si_da_cero_por_casualidad_con_items(conn, consultorio):
    """Refinamiento explícito de la clienta sobre el pedido original: una
    liquidación que da $0 por pura CASUALIDAD, conciliando ítems reales
    entre sí (acá, un cargo especial Crédito que cancela justo el bruto
    de la reserva regular), tiene que seguir generándose/persistiéndose
    igual — "si hay ítems involucrados ahí sí generarla igual"."""
    from app.negocio.liquidaciones import LiquidacionCeroError

    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    liquidacion_sin_cargo = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion_sin_cargo.total > 0
    assert not liquidacion_sin_cargo.sin_actividad

    crear_cargo_especial(
        conn, id_profesional=id_prof, tipo="Crédito", concepto="Ajuste a cero",
        monto=-liquidacion_sin_cargo.total, periodo_imputado=PERIODO,
    )
    conn.commit()

    liquidacion_con_cargo = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    assert liquidacion_con_cargo.total == 0
    assert liquidacion_con_cargo.cargos_especiales
    assert not liquidacion_con_cargo.sin_actividad

    try:
        id_liq, liquidacion = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, omitir_si_cero=True)
    except LiquidacionCeroError:
        pytest.fail("No tenía que omitirse: el $0 surge de conciliar ítems reales, no de la ausencia de ellos.")
    assert liquidacion.total == 0
    assert obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liq) is not None


def test_regenerar_si_corresponde_marca_no_enviada_la_liquidacion_del_r(conn, consultorio):
    """DC-08 §3.7/§4.6/§5.4: la regeneración automática se dispara para el
    R aunque el cambio venga de un E consolidado en su equipo, y no rompe
    nada si el profesional es B (nunca tiene liquidación)."""
    from app.negocio.liquidaciones import regenerar_si_corresponde

    id_r = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    id_e = _crear_profesional(conn, categoria="E", cabeza_equipo=id_r)
    id_b = _crear_profesional(conn, categoria="B")

    id_liq, _ = emitir_liquidacion(conn, id_profesional=id_r, periodo=PERIODO, fecha_emision="2026-08-01")
    obtener_repositorio(conn, "LiquidacionEmitida").actualizar(id_liq, EstadoEnvio="Enviada")

    regenerar_si_corresponde(conn, id_profesional=id_e, periodo=PERIODO)  # dispara vía el E
    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_r, Periodo=PERIODO)
    assert len(emisiones) == 2
    assert max(emisiones, key=lambda f: f["IdLiquidacion"])["EstadoEnvio"] == "Regenerada no enviada"

    regenerar_si_corresponde(conn, id_profesional=id_b, periodo=PERIODO)  # no hace nada, no rompe


def test_regenerar_si_corresponde_tambien_regenera_el_pdf(conn, consultorio, tmp_path):
    """Bug real reportado por la clienta sobre un pago imputado al mes
    anterior: `regenerar_si_corresponde` dejaba la liquidación marcada
    "no enviada" en la base (lo que ya hacía que el Centro de mensajería
    mostrara bien el estado), pero el PDF en disco quedaba con los
    números de ANTES del cambio — nunca se regeneraba de verdad."""
    from app.negocio.liquidaciones import regenerar_si_corresponde

    id_r = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_r, IdCodigo="R1")
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))

    id_liq, _ = emitir_liquidacion(conn, id_profesional=id_r, periodo=PERIODO, fecha_emision="2026-08-01")
    obtener_repositorio(conn, "LiquidacionEmitida").actualizar(id_liq, EstadoEnvio="Enviada", NombreArchivo="viejo.pdf")

    regenerar_si_corresponde(conn, id_profesional=id_r, periodo=PERIODO)

    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_r, Periodo=PERIODO)
    nueva = max(emisiones, key=lambda f: f["IdLiquidacion"])
    assert nueva["EstadoEnvio"] == "Regenerada no enviada"
    assert nueva["NombreArchivo"] is not None
    assert nueva["NombreArchivo"] != "viejo.pdf"
    assert (tmp_path / "Sistema DF" / "Profesionales" / "R1 - Lo Veci" / nueva["NombreArchivo"]).exists()


def test_regenerar_si_corresponde_no_rompe_si_el_pdf_esta_bloqueado(conn, consultorio, tmp_path, monkeypatch):
    """Bug real reportado por la clienta (Profesionales: "en un momento
    no me tiró el alerta de éxito y luego sí al volver a editarlo"): si
    el PDF de la liquidación está abierto en otro programa (ej. un
    lector de PDF) en el momento de regenerarlo, la escritura en disco
    tira `PermissionError` (un `OSError`) — antes eso se propagaba sin
    atajar hasta el llamador (ej. `_al_actualizar_profesional`, en medio
    de un guardado), abortando el flujo ANTES de su cartel de éxito
    final, sin ningún aviso visible. Ahora se salta sin romper nada,
    igual que las otras condiciones de esta función que tampoco
    regeneran el PDF (sin carpeta base, sin código, etc.)."""
    import app.negocio.liquidaciones as liquidaciones_modulo

    id_r = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_r, IdCodigo="R1")
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))

    id_liq, _ = emitir_liquidacion(conn, id_profesional=id_r, periodo=PERIODO, fecha_emision="2026-08-01")
    obtener_repositorio(conn, "LiquidacionEmitida").actualizar(id_liq, EstadoEnvio="Enviada", NombreArchivo="viejo.pdf")

    def _generar_pdf_bloqueado(*args, **kwargs):
        raise PermissionError("El proceso no tiene acceso al archivo porque está siendo utilizado por otro proceso")

    monkeypatch.setattr("app.pdf.liquidacion_pdf.generar_pdf_liquidacion", _generar_pdf_bloqueado)

    liquidaciones_modulo.regenerar_si_corresponde(conn, id_profesional=id_r, periodo=PERIODO)  # no debe lanzar

    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_r, Periodo=PERIODO)
    nueva = max(emisiones, key=lambda f: f["IdLiquidacion"])
    assert nueva["EstadoEnvio"] == "Regenerada no enviada"  # la liquidación en la base SÍ se regeneró
    assert nueva["NombreArchivo"] is None  # pero el PDF en disco no se pudo tocar


def test_regenerar_si_corresponde_sin_carpeta_base_no_genera_pdf_ni_rompe(conn, consultorio):
    """Sin carpeta base configurada todavía, sigue dejando la liquidación
    marcada en la base (lo que ya alcanza para el Centro de mensajería),
    sin intentar generar ningún PDF ni romper por eso."""
    from app.negocio.liquidaciones import regenerar_si_corresponde

    id_r = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_r, IdCodigo="R1")

    regenerar_si_corresponde(conn, id_profesional=id_r, periodo=PERIODO)

    emision = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_r, Periodo=PERIODO)[0]
    assert emision["NombreArchivo"] is None


def test_reemision_no_pisa_pagos_ya_registrados_contra_el_mes_en_curso(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=0, SaldoCuentaActual=0)

    _, liq_1 = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")
    registrar_pago(conn, id_profesional=id_prof, monto=-500)  # pago contra el mes en curso

    saldo_tras_pago = obtener_repositorio(conn, "Profesional").obtener(id_prof)["SaldoCuentaActual"]
    assert saldo_tras_pago == pytest.approx(liq_1.monto_generado - 500)

    crear_cargo_especial(
        conn, id_profesional=id_prof, tipo="Débito", concepto="depósito llave", monto=300, periodo_imputado=PERIODO,
    )
    _, liq_2 = emitir_liquidacion(
        conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-10",
    )
    assert liq_2.monto_generado == pytest.approx(liq_1.monto_generado + 300)

    saldo_final = obtener_repositorio(conn, "Profesional").obtener(id_prof)["SaldoCuentaActual"]
    # el pago de 500 sigue descontado; el cargo de 300 se suma encima, sin repetir lo ya emitido
    assert saldo_final == pytest.approx(liq_1.monto_generado - 500 + 300)


# ---------------------------------------------------------- ajuste_redondeo (Configuracion.DecimalesTotalLiquidacion)

def test_sin_el_parametro_activo_el_total_no_se_toca(conn, consultorio):
    """Default (2 decimales, "sin redondear") — mismo comportamiento de
    siempre, con un saldo anterior fraccionario que deja el total con
    centavos (acá, además, dispara de rebote el ajuste por saldo
    atrasado ya existente — sin relación con este cambio — porque
    ToleranciaDeudaDescuento default es 0: con esto alcanza para
    confirmar que, sin el parámetro nuevo, el total NO se fuerza a
    ningún entero)."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=0.37)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.ajuste_redondeo == 0
    assert abs(liquidacion.total - round(liquidacion.total)) > 1e-6


def test_con_el_parametro_en_cero_el_total_queda_entero(conn, consultorio):
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=0.37)

    # Referencia: el total "exacto" (con centavos) que daría esta misma
    # liquidación sin el parámetro activo — más confiable que recalcular
    # a mano los componentes (ajuste_saldo_atrasado también entra en juego).
    sin_redondeo = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)
    total_exacto = sin_redondeo.total
    assert abs(total_exacto - round(total_exacto)) > 1e-6  # de partida, con centavos

    obtener_repositorio(conn, "Configuracion").actualizar(1, DecimalesTotalLiquidacion=0)
    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.ajuste_redondeo == pytest.approx(round(total_exacto) - total_exacto)
    assert liquidacion.total == pytest.approx(round(total_exacto), abs=1e-9)
    # de verdad entero, no solo "cerca" de uno por los centavos de sobra
    assert abs(liquidacion.total - round(liquidacion.total)) < 1e-9


def test_el_ajuste_de_redondeo_no_hace_falta_si_el_total_ya_es_entero(conn, consultorio):
    """subtotal_reserva (múltiplo de VALOR_HORA_REGULAR, sin saldo
    anterior) ya cae en un peso entero — el ajuste tiene que dar 0, no
    agregar ni restar nada de más."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Configuracion").actualizar(1, DecimalesTotalLiquidacion=0)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO)

    assert liquidacion.ajuste_redondeo == 0


def test_ajuste_redondeo_se_acredita_de_verdad_en_saldocuentaactual(conn, consultorio):
    """Es un ajuste contable real (confirmado por la clienta), no solo de
    presentación: tiene que viajar a través de monto_generado hasta
    MontoGenerado/SaldoCuentaActual, igual que ajuste_saldo_atrasado."""
    id_prof = _profesional_con_reserva_lunes(conn, consultorio, horas=2)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=0.37, SaldoCuentaActual=0)
    obtener_repositorio(conn, "Configuracion").actualizar(1, DecimalesTotalLiquidacion=0)

    _, liquidacion = emitir_liquidacion(conn, id_profesional=id_prof, periodo=PERIODO, fecha_emision="2026-08-01")

    assert liquidacion.ajuste_redondeo != 0
    # SaldoCuentaActual arrancó en 0, así que queda igual a lo generado —
    # el ajuste de redondeo viaja hasta ahí (no es solo de presentación).
    saldo = obtener_repositorio(conn, "Profesional").obtener(id_prof)["SaldoCuentaActual"]
    assert saldo == pytest.approx(liquidacion.monto_generado)
    assert abs(liquidacion.total - round(liquidacion.total)) < 1e-9
