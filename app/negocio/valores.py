"""Cálculo de valores compartido por vacaciones y licencias (Etapa 3).

El "valor semanal" de un profesional es lo que paga por semana por sus
reservas regulares vigentes, ya con el descuento por volumen de horas
semanales aplicado (EsquemaDescuentos, sección 3.18).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from app.negocio.dias import fecha_a_dia_semana, fecha_actual
from app.negocio.feriados import es_feriado_relevante


def obtener_porcentaje_descuento(conn: sqlite3.Connection, horas_semanales: float) -> float:
    """Porcentaje de descuento por volumen de horas semanales (sección 3.18)."""
    if horas_semanales <= 0:
        return 0.0
    fila = conn.execute(
        "SELECT PorcentajeDescuento FROM EsquemaDescuentos WHERE Activo = 1 "
        "AND HorasSemanalesDesde < ? AND HorasSemanalesHasta >= ? "
        "ORDER BY HorasSemanalesDesde LIMIT 1",
        (horas_semanales, horas_semanales),
    ).fetchone()
    if fila:
        return fila["PorcentajeDescuento"]
    # Supera todos los tramos definidos: se aplica el tope del tramo más alto.
    fila = conn.execute(
        "SELECT PorcentajeDescuento FROM EsquemaDescuentos WHERE Activo = 1 "
        "ORDER BY HorasSemanalesHasta DESC LIMIT 1"
    ).fetchone()
    return fila["PorcentajeDescuento"] if fila else 0.0


def horas_semanales_vigentes(
    conn: sqlite3.Connection, ids: list[int], fecha_referencia: str, ids_excluir: frozenset[int] = frozenset(),
) -> float:
    """Total de horas semanales reservadas (sumadas entre todos los `ids` —
    para consolidar categoría E en la liquidación del R) vigentes a
    `fecha_referencia`. `ids_excluir` deja afuera reservas puntuales (por
    IdReservaRegular) que todavía no corresponde contar, p.ej. las que se
    trasladan a la liquidación del mes siguiente."""
    placeholders = ", ".join("?" for _ in ids)
    filas = conn.execute(
        f"SELECT IdReservaRegular, HoraInicio, HoraFin FROM ReservaRegular "
        f"WHERE IdProfesional IN ({placeholders}) "
        "AND VigenciaInicio <= ? AND (VigenciaFin IS NULL OR VigenciaFin >= ?)",
        (*ids, fecha_referencia, fecha_referencia),
    ).fetchall()
    return sum(f["HoraFin"] - f["HoraInicio"] for f in filas if f["IdReservaRegular"] not in ids_excluir)


def _reservas_regulares_vigentes(conn: sqlite3.Connection, id_profesional: int, fecha_referencia: str):
    return conn.execute(
        """
        SELECT rr.DiaSemana, rr.HoraInicio, rr.HoraFin, c.ValorHoraRegularActual
        FROM ReservaRegular rr
        JOIN Consultorio c ON c.IdConsultorio = rr.IdConsultorio
        WHERE rr.IdProfesional = ?
          AND rr.VigenciaInicio <= ?
          AND (rr.VigenciaFin IS NULL OR rr.VigenciaFin >= ?)
        """,
        (id_profesional, fecha_referencia, fecha_referencia),
    ).fetchall()


def calcular_valor_semanal_regular(
    conn: sqlite3.Connection, id_profesional: int, fecha_referencia: str | None = None,
) -> float:
    """Valor semanal vigente del profesional (lo que paga por semana por
    sus reservas regulares), con el descuento por volumen de horas ya
    aplicado."""
    fecha_referencia = fecha_referencia or fecha_actual(conn).isoformat()
    filas = _reservas_regulares_vigentes(conn, id_profesional, fecha_referencia)
    horas_totales = sum(f["HoraFin"] - f["HoraInicio"] for f in filas)
    descuento_pct = obtener_porcentaje_descuento(conn, horas_totales)
    valor_bruto = sum((f["HoraFin"] - f["HoraInicio"]) * f["ValorHoraRegularActual"] for f in filas)
    return valor_bruto * (1 - descuento_pct / 100)


def valor_regular_por_rango_dias(
    conn: sqlite3.Connection, id_profesional: int, fecha_desde: str, fecha_hasta: str,
) -> float:
    """Suma, día por día del rango [fecha_desde, fecha_hasta], el valor
    bruto (sin descuento por volumen) de las horas regulares que el
    profesional tiene reservadas ese día de la semana. Usado para prorratear
    vacaciones y liquidaciones sobre reservas reales, no sobre un promedio.

    Un día que ya es feriado relevante (`es_feriado_relevante`, % > 0) se
    salta por completo — bug real reportado por la clienta: una licencia/
    vacación/ausencia que incluye un feriado dentro de su rango volvía a
    sumar el valor de ese día al monto bonificado, pese a que ese mismo
    día ya se descuenta aparte en `liquidaciones._calcular_descuentos_
    feriados` (termina doblemente descontado — el profesional queda
    debiendo menos de lo que corresponde). Un día que ya no se factura por
    ser feriado no tiene nada que "bonificar" de más por estar también
    dentro de una ausencia."""
    total = 0.0
    dia_actual = date.fromisoformat(fecha_desde)
    dia_final = date.fromisoformat(fecha_hasta)
    while dia_actual <= dia_final:
        fecha_iso = dia_actual.isoformat()
        if es_feriado_relevante(conn, fecha_iso):
            dia_actual += timedelta(days=1)
            continue
        filas = conn.execute(
            """
            SELECT rr.HoraInicio, rr.HoraFin, c.ValorHoraRegularActual
            FROM ReservaRegular rr
            JOIN Consultorio c ON c.IdConsultorio = rr.IdConsultorio
            WHERE rr.IdProfesional = ? AND rr.DiaSemana = ?
              AND rr.VigenciaInicio <= ? AND (rr.VigenciaFin IS NULL OR rr.VigenciaFin >= ?)
            """,
            (id_profesional, fecha_a_dia_semana(dia_actual), fecha_iso, fecha_iso),
        ).fetchall()
        for f in filas:
            total += (f["HoraFin"] - f["HoraInicio"]) * f["ValorHoraRegularActual"]
        dia_actual += timedelta(days=1)
    return total


def ids_profesional_con_reserva_en_consultorio(conn: sqlite3.Connection, id_consultorio: int) -> set[int]:
    """Profesionales con alguna `ReservaRegular` (vigente o no — una
    vacación/licencia a futuro puede depender de una reserva que recién
    empieza a regir más adelante) en este consultorio. Compartida por
    `vacaciones.recalcular_vacaciones_consultorio`/`licencias.
    recalcular_licencias_consultorio`: cuando cambia el valor hora del
    consultorio, cualquiera de los dos tiene que recalcular las suyas."""
    return {
        f["IdProfesional"] for f in conn.execute(
            "SELECT DISTINCT IdProfesional FROM ReservaRegular WHERE IdConsultorio = ?", (id_consultorio,)
        ).fetchall()
    }
