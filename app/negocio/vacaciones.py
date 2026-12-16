"""Vacaciones (sección 3.12 del documento).

Solo aplican a profesionales categoría R, B o E con reservas regulares
activas. El cupo máximo es de N semanas por año calendario
(Configuracion.SemanasVacacionesMaximasPorAnio, default 2). El consumo del
cupo no se mide en días corridos sino en peso económico relativo a la
semana del profesional:

1. ValorSemanalAlMomentoDelRegistro: suma de todas sus horas regulares
   semanales × su valor con el descuento por volumen de horas aplicado.
   Se congela al momento del registro.
2. ValorBonificado: suma, para cada día del período de vacaciones que cae
   en un día de la semana en que el profesional tiene reserva regular
   vigente, de las horas de ese día × el valor con descuento. Es el
   importe que se descuenta en la liquidación.
3. FraccionSemanaConsumida = ValorBonificado / ValorSemanalAlMomentoDelRegistro.
4. CupoConsumidoPorcentaje: suma de todas las fracciones del año calendario
   (incluida esta) × 100 / SemanasVacacionesMaximasPorAnio.
5. CupoRestantePorcentaje = 100 - CupoConsumidoPorcentaje.

Si el período solicitado supera el cupo disponible, el sistema avisa pero
no bloquea: se bonifica solo la porción que entra en el cupo restante y el
resto se factura normalmente en la liquidación (no se le resta nada de
ValorBonificado).

El cupo se calcula siempre en vivo sumando las Vacacion del profesional
del año calendario correspondiente, así que no hace falta un paso de
"reseteo" en el avance de mes de enero: el año siguiente arranca en cero
porque todavía no tiene registros propios.

Categoría B (DC-05 §1.1): sin impacto económico — sus bloques ya están
bonificados en la liquidación, así que ValorBonificado se guarda siempre
en 0. El cupo (FraccionSemanaConsumida y derivados) se sigue consumiendo
igual que para R/E: sirve para saber cuándo el consultorio queda libre
para asignar aisladas, no depende de si hay o no descuento económico.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from app.negocio.ausencias import verificar_no_superposicion_ausencias
from app.negocio.conflictos_aisladas import aisladas_bloqueadas_por_anulacion, mensaje_conflicto_aislada
from app.negocio.dias import fecha_actual
from app.negocio.formato import formatear_moneda
from app.negocio.valores import (
    calcular_valor_semanal_regular,
    horas_semanales_vigentes,
    ids_profesional_con_reserva_en_consultorio,
    obtener_porcentaje_descuento,
    valor_regular_por_rango_dias,
)
from app.repositorio.registro import obtener_repositorio

CATEGORIAS_CON_DERECHO_A_VACACIONES = ("R", "B", "E")


def _profesional_tiene_derecho(conn: sqlite3.Connection, id_profesional: int) -> bool:
    prof = conn.execute(
        "SELECT CategoriaProfesional FROM Profesional WHERE IdProfesional = ?", (id_profesional,)
    ).fetchone()
    if prof is None or prof["CategoriaProfesional"] not in CATEGORIAS_CON_DERECHO_A_VACACIONES:
        return False
    tiene_reserva = conn.execute(
        "SELECT 1 FROM ReservaRegular WHERE IdProfesional = ? LIMIT 1", (id_profesional,)
    ).fetchone()
    return tiene_reserva is not None


def _cupo_maximo_semanas(conn: sqlite3.Connection) -> float:
    fila = conn.execute(
        "SELECT SemanasVacacionesMaximasPorAnio FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    return float(fila["SemanasVacacionesMaximasPorAnio"]) if fila else 2.0


def _semanas_consumidas_en_anio(
    conn: sqlite3.Connection, id_profesional: int, anio: int, *, excluir_id_vacacion: int | None = None,
) -> float:
    filas = conn.execute(
        "SELECT IdVacacion, FraccionSemanaConsumida FROM Vacacion WHERE IdProfesional = ? "
        "AND substr(FechaDesde, 1, 4) = ?",
        (id_profesional, str(anio)),
    ).fetchall()
    return sum(
        f["FraccionSemanaConsumida"] or 0 for f in filas if f["IdVacacion"] != excluir_id_vacacion
    )


def cupo_restante_actual(conn: sqlite3.Connection, id_profesional: int, fecha_referencia: str | None = None) -> float:
    """`CupoRestantePorcentaje` "en vivo": lo que quedaría del cupo anual
    si se consultara ahora mismo, sin necesidad de cargar una vacación
    nueva para poder verlo (ej. el resumen del alta de reserva regular)."""
    fecha_referencia = fecha_referencia or fecha_actual(conn).isoformat()
    anio = date.fromisoformat(fecha_referencia).year
    maximo = _cupo_maximo_semanas(conn)
    if maximo <= 0:
        return 0.0
    consumido_pct = _semanas_consumidas_en_anio(conn, id_profesional, anio) * 100 / maximo
    return max(0.0, 100 - consumido_pct)


def _valor_bonificado_bruto(
    conn: sqlite3.Connection, id_profesional: int, fecha_desde: str, fecha_hasta: str, descuento_pct: float,
) -> float:
    """Valor de las horas regulares reservadas en el período, con el
    descuento por volumen ya aplicado (sección 3.12)."""
    bruto = valor_regular_por_rango_dias(conn, id_profesional, fecha_desde, fecha_hasta)
    return bruto * (1 - descuento_pct / 100)


def _validar_periodo_no_cruza_anio(fecha_desde: str, fecha_hasta: str) -> None:
    """Una vacación sí puede cruzar de un mes a otro (el prorrateo mensual
    de `_calcular_descuento_vacaciones` en liquidaciones.py ya reparte el
    ValorBonificado congelado entre los meses que corresponda), pero no
    puede cruzar de un año calendario a otro porque el cupo se mide por
    año: se carga hasta fin de año y el resto del período va en un
    registro nuevo, imputado al año que sigue."""
    if fecha_hasta[:4] != fecha_desde[:4]:
        raise ValueError(
            "El período de vacaciones no puede cruzar de un año calendario a otro (el cupo es anual): "
            "cargá hasta fin de año y agregá un registro nuevo para el resto del período"
        )


@dataclass
class SimulacionVacacion:
    """Resultado de calcular el impacto de un período de vacaciones sobre
    el cupo anual, sin llegar a guardar nada — mismo cálculo exacto que
    `crear_vacacion`, extraído para que el formulario pueda mostrarlo en
    vivo mientras se elige Desde/Hasta (pedido de la clienta, hallazgo
    #20 F19 de la auditoría: "sin cálculo en vivo al elegir fechas")."""
    valor_bonificado: float
    fraccion_consumida: float
    cupo_consumido_pct: float
    cupo_restante_pct: float
    advertencia: str | None


def simular_vacacion(
    conn: sqlite3.Connection, *, id_profesional: int, fecha_desde: str, fecha_hasta: str,
    fecha_referencia_horas: str | None = None, excluir_id_vacacion: int | None = None,
) -> SimulacionVacacion:
    """`fecha_referencia_horas`/`excluir_id_vacacion` solo los usa
    `recalcular_vacacion` (ver más abajo): al registrar una vacación
    nueva, "la reserva vigente" es siempre la de HOY (`fecha_actual`,
    sin parámetro); al RECALCULAR una ya guardada porque la reserva
    regular del profesional cambió después, hay que evaluar horas/valor
    semanal "en base a la reserva vigente al período de vacaciones" (su
    propio FechaDesde, pedido explícito de la clienta) y excluir la
    fracción que esta misma vacación ya tenía consumida del cupo (si no,
    se contaría dos veces al recalcular)."""
    fecha_referencia_horas = fecha_referencia_horas or fecha_actual(conn).isoformat()
    horas_semanales = horas_semanales_vigentes(conn, [id_profesional], fecha_referencia_horas)
    descuento_pct = obtener_porcentaje_descuento(conn, horas_semanales)

    valor_semanal = calcular_valor_semanal_regular(conn, id_profesional, fecha_referencia_horas)
    valor_bonificado_bruto = _valor_bonificado_bruto(conn, id_profesional, fecha_desde, fecha_hasta, descuento_pct)
    fraccion_bruta = (valor_bonificado_bruto / valor_semanal) if valor_semanal > 0 else 0.0

    cupo_maximo = _cupo_maximo_semanas(conn)
    anio = date.fromisoformat(fecha_desde).year
    ya_consumido = _semanas_consumidas_en_anio(
        conn, id_profesional, anio, excluir_id_vacacion=excluir_id_vacacion
    )
    cupo_restante_antes = max(0.0, cupo_maximo - ya_consumido)
    if cupo_restante_antes < 1e-9:  # residuo de punto flotante: tratarlo como cupo agotado
        cupo_restante_antes = 0.0

    advertencia = None
    if fraccion_bruta > cupo_restante_antes:
        proporcion_cubierta = (cupo_restante_antes / fraccion_bruta) if fraccion_bruta > 0 else 0.0
        valor_bonificado = valor_bonificado_bruto * proporcion_cubierta
        fraccion_consumida = cupo_restante_antes
        valor_excedente = valor_bonificado_bruto - valor_bonificado
        advertencia = (
            "La vacación excede el cupo disponible: se bonifican "
            f"{fraccion_consumida:.2f} semana(s) (cupo agotado) y {formatear_moneda(valor_excedente)} "
            "del período se facturan normalmente en la liquidación"
        )
    else:
        valor_bonificado = valor_bonificado_bruto
        fraccion_consumida = fraccion_bruta

    consumido_total = ya_consumido + fraccion_consumida
    if cupo_maximo > 0:
        cupo_consumido_pct = consumido_total / cupo_maximo * 100
    else:
        cupo_consumido_pct = 100.0 if consumido_total > 0 else 0.0
    cupo_restante_pct = max(0.0, 100 - cupo_consumido_pct)

    # Categoría B (DC-05 §1.1): sin impacto económico — sus bloques ya están
    # bonificados, así que no hay nada que descontar en ninguna liquidación.
    # El cupo se sigue consumiendo igual (sirve para saber cuándo el
    # consultorio queda libre para aisladas).
    profesional = conn.execute(
        "SELECT CategoriaProfesional FROM Profesional WHERE IdProfesional = ?", (id_profesional,)
    ).fetchone()
    if profesional["CategoriaProfesional"] == "B":
        valor_bonificado = 0.0

    return SimulacionVacacion(
        valor_bonificado=valor_bonificado, fraccion_consumida=fraccion_consumida,
        cupo_consumido_pct=cupo_consumido_pct, cupo_restante_pct=cupo_restante_pct, advertencia=advertencia,
    )


def crear_vacacion(
    conn: sqlite3.Connection, *, id_profesional: int, fecha_desde: str, fecha_hasta: str,
) -> tuple[int, list[str]]:
    if not _profesional_tiene_derecho(conn, id_profesional):
        raise ValueError(
            "Las vacaciones solo aplican a profesionales categoría R, B o E "
            "con reservas regulares activas"
        )
    if fecha_hasta < fecha_desde:
        raise ValueError("FechaHasta debe ser posterior o igual a FechaDesde")
    _validar_periodo_no_cruza_anio(fecha_desde, fecha_hasta)
    verificar_no_superposicion_ausencias(conn, id_profesional, fecha_desde, fecha_hasta)

    sim = simular_vacacion(conn, id_profesional=id_profesional, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)
    fecha_hoy = fecha_actual(conn).isoformat()
    valor_semanal = calcular_valor_semanal_regular(conn, id_profesional, fecha_hoy)

    repo = obtener_repositorio(conn, "Vacacion")
    id_vacacion = repo.crear(
        IdProfesional=id_profesional, FechaDesde=fecha_desde, FechaHasta=fecha_hasta,
        ValorSemanalAlMomentoDelRegistro=valor_semanal, ValorBonificado=sim.valor_bonificado,
        FraccionSemanaConsumida=sim.fraccion_consumida, CupoConsumidoPorcentaje=sim.cupo_consumido_pct,
        CupoRestantePorcentaje=sim.cupo_restante_pct,
    )
    advertencias = [sim.advertencia] if sim.advertencia else []
    return id_vacacion, advertencias


def recalcular_vacacion(conn: sqlite3.Connection, id_vacacion: int) -> None:
    """Pedido explícito de la clienta: "si tengo a un profesional que me
    confirmó vacaciones ahora para enero, las registro, si luego ese
    profesional me modifica la reserva, el sistema debe detectar que
    hay vacaciones agendadas y debe rehacer el cálculo de las mismas en
    base a la reserva vigente al período de vacaciones". `crear_vacacion`
    congela ValorSemanalAlMomentoDelRegistro/ValorBonificado (y los
    derivados del cupo) en base a la reserva regular vigente al momento
    de REGISTRAR la vacación — si esa reserva cambia después para el
    profesional, esos valores quedan desactualizados sin que nada los
    vuelva a tocar. Recalcula esta vacación puntual con el mismo cálculo
    de `simular_vacacion`, pero usando su propio FechaDesde como
    referencia de "reserva vigente" (no HOY) y excluyendo su propia
    fracción ya guardada del cupo consumido del año (si no, se
    duplicaría)."""
    repo = obtener_repositorio(conn, "Vacacion")
    vacacion = repo.obtener(id_vacacion)
    if vacacion is None:
        return
    sim = simular_vacacion(
        conn, id_profesional=vacacion["IdProfesional"], fecha_desde=vacacion["FechaDesde"],
        fecha_hasta=vacacion["FechaHasta"], fecha_referencia_horas=vacacion["FechaDesde"],
        excluir_id_vacacion=id_vacacion,
    )
    valor_semanal = calcular_valor_semanal_regular(conn, vacacion["IdProfesional"], vacacion["FechaDesde"])
    repo.actualizar(
        id_vacacion, ValorSemanalAlMomentoDelRegistro=valor_semanal, ValorBonificado=sim.valor_bonificado,
        FraccionSemanaConsumida=sim.fraccion_consumida, CupoConsumidoPorcentaje=sim.cupo_consumido_pct,
        CupoRestantePorcentaje=sim.cupo_restante_pct,
    )


def recalcular_vacaciones_profesional(conn: sqlite3.Connection, id_profesional: int) -> int:
    """Se llama al modificar una reserva regular (`reservas.py`):
    recalcula toda vacación "agendada" (todavía no terminó, según la
    fecha real de hoy) de ese profesional — una ya terminada no se
    toca, ya se usó para liquidar un período cerrado. Se procesan en
    orden cronológico (FechaDesde) para que el cupo "ya consumido" que
    ve cada una al recalcularse ya refleje el recálculo de las
    anteriores del mismo año, igual que si se estuvieran dando de alta
    de nuevo en ese mismo orden. Devuelve cuántas se recalcularon."""
    hoy = fecha_actual(conn).isoformat()
    vacaciones = obtener_repositorio(conn, "Vacacion").listar(IdProfesional=id_profesional)
    agendadas = sorted((v for v in vacaciones if v["FechaHasta"] >= hoy), key=lambda v: v["FechaDesde"])
    for vacacion in agendadas:
        recalcular_vacacion(conn, vacacion["IdVacacion"])
    return len(agendadas)


def recalcular_vacaciones_consultorio(conn: sqlite3.Connection, id_consultorio: int) -> int:
    """Aclaración explícita de la clienta, cargando vacaciones a futuro:
    "Esa x cantidad [el importe que se factura normalmente al exceder el
    cupo, mostrado en el alerta] es a ese momento, no se tiene que
    congelar el valor ya que puede haber cambios en los valores de los
    consultorios para el momento de las vacaciones... aplica a cuando
    excede el cupo y cuando no también" — ya existía el recálculo
    cuando cambia la RESERVA del profesional (`recalcular_vacaciones_
    profesional`, llamada desde "Modificar reserva" en `reservas.py`),
    pero faltaba el caso en que lo que cambia es el VALOR del
    consultorio (un aumento, `app.negocio.aumentos.confirmar_aumento`,
    o una edición directa del campo en el catálogo "Consultorios")
    — mismo gap que ya se había encontrado y resuelto para las
    aisladas agendadas (`recalcular_valor_aisladas_agendadas`, mismo
    módulo de aumentos) pero nunca para vacaciones.

    Recalcula toda vacación agendada de cualquier profesional que tenga
    (o haya tenido) una `ReservaRegular` en este consultorio — más
    amplio que "solo los que la tienen vigente hoy", porque una
    vacación a futuro puede depender de una reserva que recién empieza
    a regir más adelante. Devuelve cuántas vacaciones se recalcularon
    en total."""
    ids_profesional = ids_profesional_con_reserva_en_consultorio(conn, id_consultorio)
    return sum(recalcular_vacaciones_profesional(conn, id_profesional) for id_profesional in ids_profesional)


def tiene_vacacion(conn: sqlite3.Connection, id_profesional: int, fecha: str) -> bool:
    """True si el profesional tiene una vacación registrada que cubre esa
    fecha (DC-05 §1.1: libera TODOS sus consultorios para asignar
    aisladas a otros profesionales, igual que una Ausencia)."""
    fila = conn.execute(
        "SELECT 1 FROM Vacacion WHERE IdProfesional = ? AND FechaDesde <= ? AND FechaHasta >= ? LIMIT 1",
        (id_profesional, fecha, fecha),
    ).fetchone()
    return fila is not None


def cancelar_vacacion(conn: sqlite3.Connection, id_vacacion: int) -> None:
    """Anula una vacación (DC-04 §3.2/§3.3, aclarado en conversación):
    bloquea si ya se asignó una reserva aislada a otro profesional
    aprovechando algún consultorio que esta vacación liberaba, porque
    anularla haría chocar esa aislada con la reserva regular que vuelve a
    regir."""
    repo = obtener_repositorio(conn, "Vacacion")
    vacacion = repo.obtener(id_vacacion)
    if vacacion is None:
        raise ValueError(f"No existe la vacación #{id_vacacion}")
    conflictos = aisladas_bloqueadas_por_anulacion(
        conn, id_profesional=vacacion["IdProfesional"], fecha_desde=vacacion["FechaDesde"],
        fecha_hasta=vacacion["FechaHasta"],
    )
    if conflictos:
        raise ValueError(mensaje_conflicto_aislada(conflictos))
    repo.eliminar(id_vacacion)
