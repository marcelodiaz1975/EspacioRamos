"""Licencias (sección 3.13 del documento, afinado por DC-05).

Cada TipoLicencia define un % de bonificación, una duración máxima opcional
y si es "manual" (el usuario tiene que indicar la fecha de fin a mano) o no
(la fecha de fin se calcula sola a partir de la duración máxima, como pasa
con duelo, matrimonio o maternidad).

Cálculo de ValorBonificado (DC-05 §2.4) — mismo criterio que vacaciones:
1. ValorHoraConDescuento = valor regular del consultorio × (1 - descuento
   por horas semanales vigente al registrar).
2. ValorBonificado = suma, para cada día del período que cae en un día de
   la semana con reserva regular activa, de horas × ValorHoraConDescuento
   × (PorcentajeBonificacion / 100).
A diferencia de vacaciones no hay cupo anual: el tope es la duración
máxima del tipo de licencia. Si el período pedido la supera, se avisa pero
no bloquea — solo se bonifican los primeros DuracionMaximaDias días desde
FechaDesde; el resto se cobra normalmente en la liquidación (queda fuera
de ValorBonificado).

Categoría B (DC-05 §2.1): sin impacto económico — ValorBonificado se
guarda en 0 aunque el registro sea válido (sirve solo para saber cuándo
el consultorio queda libre).

Igual que vacaciones (DC-05 §2.1), solo aplican a profesionales categoría
R, B o E con reserva regular activa. El % de bonificación del tipo de
licencia es el valor por defecto, pero se puede editar caso por caso al
registrarla (DC-05 §2.2).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from app.negocio.ausencias import verificar_no_superposicion_ausencias
from app.negocio.conflictos_aisladas import aisladas_bloqueadas_por_anulacion, mensaje_conflicto_aislada
from app.negocio.dias import fecha_actual
from app.negocio.vacaciones import CATEGORIAS_CON_DERECHO_A_VACACIONES
from app.negocio.valores import (
    calcular_valor_semanal_regular,
    horas_semanales_vigentes,
    ids_profesional_con_reserva_en_consultorio,
    obtener_porcentaje_descuento,
    valor_regular_por_rango_dias,
)
from app.repositorio.registro import obtener_repositorio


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


@dataclass
class SimulacionLicencia:
    """Resultado de calcular el impacto de una licencia sin llegar a
    guardar nada — mismo cálculo exacto que usaba `crear_licencia`,
    extraído para que `recalcular_licencia` (ver más abajo) pueda
    reusarlo contra una licencia YA EXISTENTE, mismo criterio que
    `SimulacionVacacion`/`simular_vacacion` (`app.negocio.vacaciones`)."""
    valor_semanal: float
    valor_bonificado: float
    fecha_hasta_bonificable: str
    advertencia: str | None


def simular_licencia(
    conn: sqlite3.Connection, *, id_profesional: int, id_tipo_licencia: int,
    fecha_desde: str, fecha_hasta: str, porcentaje_bonificacion: float | None = None,
    fecha_referencia_horas: str | None = None,
) -> SimulacionLicencia:
    """`fecha_referencia_horas` solo la usa `recalcular_licencia`: al
    registrar una licencia nueva, "la reserva vigente" es siempre la de
    HOY (`fecha_actual`, sin parámetro); al recalcular una ya guardada
    porque la reserva regular o el valor del consultorio cambiaron
    después, hay que evaluar horas/valor semanal "en base a la reserva
    vigente al período de la licencia" (su propio FechaDesde), mismo
    criterio que `simular_vacacion`."""
    tipo = obtener_repositorio(conn, "TipoLicencia").obtener(id_tipo_licencia)
    if tipo is None:
        raise ValueError(f"No existe el tipo de licencia #{id_tipo_licencia}")

    dias = (date.fromisoformat(fecha_hasta) - date.fromisoformat(fecha_desde)).days + 1
    if dias <= 0:
        raise ValueError("FechaHasta debe ser posterior o igual a FechaDesde")

    advertencia = None
    fecha_hasta_bonificable = fecha_hasta
    if tipo["DuracionMaximaDias"] and dias > tipo["DuracionMaximaDias"]:
        fecha_hasta_bonificable = (
            date.fromisoformat(fecha_desde) + timedelta(days=tipo["DuracionMaximaDias"] - 1)
        ).isoformat()
        dias_excedentes = dias - tipo["DuracionMaximaDias"]
        advertencia = (
            f"El período supera la duración máxima de '{tipo['Nombre']}' "
            f"({tipo['DuracionMaximaDias']} días): {dias_excedentes} día(s) excedente(s) "
            "se cobran normalmente en la liquidación"
        )

    fecha_referencia_horas = fecha_referencia_horas or fecha_actual(conn).isoformat()
    horas_semanales = horas_semanales_vigentes(conn, [id_profesional], fecha_referencia_horas)
    descuento_pct = obtener_porcentaje_descuento(conn, horas_semanales)
    valor_semanal = calcular_valor_semanal_regular(conn, id_profesional, fecha_referencia_horas)

    porcentaje = porcentaje_bonificacion if porcentaje_bonificacion is not None else tipo["PorcentajeBonificacion"]
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is not None and profesional["CategoriaProfesional"] == "B":
        valor_bonificado = 0.0
    else:
        bruto = valor_regular_por_rango_dias(conn, id_profesional, fecha_desde, fecha_hasta_bonificable)
        valor_bonificado = bruto * (1 - descuento_pct / 100) * (porcentaje / 100)

    return SimulacionLicencia(
        valor_semanal=valor_semanal, valor_bonificado=valor_bonificado,
        fecha_hasta_bonificable=fecha_hasta_bonificable, advertencia=advertencia,
    )


def crear_licencia(
    conn: sqlite3.Connection, *, id_profesional: int, id_tipo_licencia: int,
    fecha_desde: str, fecha_hasta: str | None = None, porcentaje_bonificacion: float | None = None,
) -> tuple[int, list[str]]:
    if not _profesional_tiene_derecho(conn, id_profesional):
        raise ValueError(
            "Las licencias solo aplican a profesionales categoría R, B o E "
            "con reservas regulares activas"
        )
    tipo = obtener_repositorio(conn, "TipoLicencia").obtener(id_tipo_licencia)
    if tipo is None:
        raise ValueError(f"No existe el tipo de licencia #{id_tipo_licencia}")

    if fecha_hasta is None:
        if tipo["EsManual"] or not tipo["DuracionMaximaDias"]:
            raise ValueError(
                f"El tipo de licencia '{tipo['Nombre']}' requiere que se indique FechaHasta"
            )
        fecha_hasta = (
            date.fromisoformat(fecha_desde) + timedelta(days=tipo["DuracionMaximaDias"] - 1)
        ).isoformat()
    verificar_no_superposicion_ausencias(conn, id_profesional, fecha_desde, fecha_hasta)

    sim = simular_licencia(
        conn, id_profesional=id_profesional, id_tipo_licencia=id_tipo_licencia,
        fecha_desde=fecha_desde, fecha_hasta=fecha_hasta, porcentaje_bonificacion=porcentaje_bonificacion,
    )
    porcentaje = porcentaje_bonificacion if porcentaje_bonificacion is not None else tipo["PorcentajeBonificacion"]

    repo = obtener_repositorio(conn, "Licencia")
    id_licencia = repo.crear(
        IdProfesional=id_profesional, IdTipoLicencia=id_tipo_licencia,
        FechaDesde=fecha_desde, FechaHasta=fecha_hasta,
        PorcentajeBonificacionAplicado=porcentaje,
        ValorSemanalAlMomentoDelRegistro=sim.valor_semanal, ValorBonificado=sim.valor_bonificado,
    )
    advertencias = [sim.advertencia] if sim.advertencia else []
    return id_licencia, advertencias


def recalcular_licencia(conn: sqlite3.Connection, id_licencia: int) -> None:
    """Aclaración explícita de la clienta (mismo criterio ya aplicado a
    Vacaciones): "hacé lo mismo para licencias y para todo lo que hoy
    por hoy congele un valor para el futuro. Lo que siempre cuenta es
    el valor al momento del evento" — `crear_licencia` congela
    `ValorSemanalAlMomentoDelRegistro`/`ValorBonificado` en base a la
    reserva/tarifa vigente al momento de REGISTRAR la licencia; si la
    reserva regular del profesional o el valor del consultorio cambian
    después, estos quedan desactualizados sin que nada los vuelva a
    tocar. Recalcula esta licencia puntual con el mismo cálculo de
    `simular_licencia`, usando su propio FechaDesde como referencia de
    "reserva vigente" (no HOY) y preservando `PorcentajeBonificacion
    Aplicado` tal cual quedó guardado (nunca el default del tipo, por
    si se editó caso por caso al registrarla)."""
    repo = obtener_repositorio(conn, "Licencia")
    licencia = repo.obtener(id_licencia)
    if licencia is None:
        return
    sim = simular_licencia(
        conn, id_profesional=licencia["IdProfesional"], id_tipo_licencia=licencia["IdTipoLicencia"],
        fecha_desde=licencia["FechaDesde"], fecha_hasta=licencia["FechaHasta"],
        porcentaje_bonificacion=licencia["PorcentajeBonificacionAplicado"],
        fecha_referencia_horas=licencia["FechaDesde"],
    )
    repo.actualizar(
        id_licencia, ValorSemanalAlMomentoDelRegistro=sim.valor_semanal, ValorBonificado=sim.valor_bonificado,
    )


def recalcular_licencias_profesional(conn: sqlite3.Connection, id_profesional: int) -> int:
    """Se llama al modificar una reserva regular (`reservas.py`), mismo
    criterio que `vacaciones.recalcular_vacaciones_profesional`:
    recalcula toda licencia "agendada" (todavía no terminó, según la
    fecha real de hoy) de ese profesional. A diferencia de Vacaciones,
    Licencias no tiene cupo anual compartido entre registros, así que
    no hace falta ningún orden cronológico ni exclusión — cada una se
    recalcula de forma independiente. Devuelve cuántas se
    recalcularon."""
    hoy = fecha_actual(conn).isoformat()
    licencias = obtener_repositorio(conn, "Licencia").listar(IdProfesional=id_profesional)
    agendadas = [f for f in licencias if f["FechaHasta"] >= hoy]
    for licencia in agendadas:
        recalcular_licencia(conn, licencia["IdLicencia"])
    return len(agendadas)


def recalcular_licencias_consultorio(conn: sqlite3.Connection, id_consultorio: int) -> int:
    """Mismo criterio que `vacaciones.recalcular_vacaciones_consultorio`
    — se llama cuando cambia el valor hora de un consultorio (un
    aumento o una edición directa del catálogo), para cualquier
    profesional con una `ReservaRegular` ahí. Devuelve cuántas
    licencias se recalcularon en total."""
    ids_profesional = ids_profesional_con_reserva_en_consultorio(conn, id_consultorio)
    return sum(recalcular_licencias_profesional(conn, id_profesional) for id_profesional in ids_profesional)


def tiene_licencia(conn: sqlite3.Connection, id_profesional: int, fecha: str) -> bool:
    """True si el profesional tiene una licencia registrada que cubre esa
    fecha (DC-05 §2.1: libera TODOS sus consultorios para asignar
    aisladas a otros profesionales, igual que una Ausencia)."""
    fila = conn.execute(
        "SELECT 1 FROM Licencia WHERE IdProfesional = ? AND FechaDesde <= ? AND FechaHasta >= ? LIMIT 1",
        (id_profesional, fecha, fecha),
    ).fetchone()
    return fila is not None


def cancelar_licencia(conn: sqlite3.Connection, id_licencia: int) -> None:
    """Anula una licencia (DC-04 §3.2/§3.3, aclarado en conversación):
    bloquea si ya se asignó una reserva aislada a otro profesional
    aprovechando algún consultorio que esta licencia liberaba, porque
    anularla haría chocar esa aislada con la reserva regular que vuelve a
    regir."""
    repo = obtener_repositorio(conn, "Licencia")
    licencia = repo.obtener(id_licencia)
    if licencia is None:
        raise ValueError(f"No existe la licencia #{id_licencia}")
    conflictos = aisladas_bloqueadas_por_anulacion(
        conn, id_profesional=licencia["IdProfesional"], fecha_desde=licencia["FechaDesde"],
        fecha_hasta=licencia["FechaHasta"],
    )
    if conflictos:
        raise ValueError(mensaje_conflicto_aislada(conflictos))
    repo.eliminar(id_licencia)
