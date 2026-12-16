"""Ausencias (sección 3.14 del documento).

Solo tienen efecto sobre reservas regulares: liberan el consultorio para
que otro profesional pueda tomar una reserva aislada durante el período,
sin afectar la liquidación ni la grilla visual de disponibilidad.
IdConsultorio nulo significa "todos los consultorios del profesional".
"""
from __future__ import annotations

import sqlite3

from app.negocio.conflictos_aisladas import aisladas_bloqueadas_por_anulacion, mensaje_conflicto_aislada
from app.repositorio.registro import obtener_repositorio

_NOMBRE_TABLA = {"Vacacion": "una vacación", "Licencia": "una licencia", "Ausencia": "una ausencia"}


def verificar_no_superposicion_ausencias(
    conn: sqlite3.Connection, id_profesional: int, fecha_desde: str, fecha_hasta: str,
) -> None:
    """Pedido explícito de la clienta: "si yo le intento cargar por
    duplicado a un profesional por error algo que tenía cargado
    previamente sin importar el tipo de ausencia registrada, sino el
    período que se carga, quiero que emita una validación y que
    bloquee la carga por superponerse en forma total o parcial con lo
    que estaba cargado de antemano" — a diferencia del resto de las
    validaciones de este módulo (avisan pero no bloquean, ej. exceso de
    cupo/duración máxima), esta SÍ bloquea: tira `ValueError` apenas
    encuentra cualquier Vacacion/Licencia/Ausencia YA cargada al mismo
    profesional cuyo rango de fechas se cruce, total o parcialmente,
    con el que se está por cargar — sin importar el tipo, ni el suyo
    propio ni el del registro existente. Llamada desde `crear_vacacion`/
    `crear_licencia`/`crear_ausencia` (manual, no la Ausencia que arma
    sola "Es reubicación" al confirmar una reserva aislada — ver el
    parámetro `verificar_superposicion` de `crear_ausencia`: ese caso
    puede legítimamente repetir fecha con otra Ausencia ya cargada, en
    un consultorio distinto del mismo profesional, y no es la carga
    manual por error que pidió cubrir este bloqueo)."""
    for tabla in ("Vacacion", "Licencia", "Ausencia"):
        fila = conn.execute(
            f"SELECT FechaDesde, FechaHasta FROM {tabla} "  # noqa: S608
            "WHERE IdProfesional = ? AND FechaDesde <= ? AND FechaHasta >= ? LIMIT 1",
            (id_profesional, fecha_hasta, fecha_desde),
        ).fetchone()
        if fila is not None:
            raise ValueError(
                f"Ya hay {_NOMBRE_TABLA[tabla]} cargada para este profesional entre "
                f"{fila['FechaDesde']} y {fila['FechaHasta']}, que se superpone con el período ingresado."
            )


def crear_ausencia(
    conn: sqlite3.Connection, *, id_profesional: int, fecha_desde: str, fecha_hasta: str,
    id_consultorio: int | None = None, motivo: str | None = None, observacion: str | None = None,
    id_reserva_aislada: int | None = None, hora_inicio: float | None = None, hora_fin: float | None = None,
    verificar_superposicion: bool = True,
) -> int:
    """`id_reserva_aislada` deja vinculada la ausencia con la reserva
    aislada que la originó (F16, "Es reubicación") — opcional, en blanco
    para las que se cargan directamente desde la pantalla de Ausencias.

    `hora_inicio`/`hora_fin` acotan la ausencia a un horario puntual —
    solo tiene sentido para un único día (FechaDesde == FechaHasta); sin
    ellas (el caso de siempre), la ausencia cubre el día completo.

    `verificar_superposicion=False` lo usa `_registrar_ausencia_por_
    reubicacion` (`reservas.py`): ese flujo automático puede generar,
    con total legitimidad, una segunda Ausencia para el mismo
    profesional/fecha en OTRO consultorio (dos reubicaciones el mismo
    día) — el bloqueo (ver `verificar_no_superposicion_ausencias`) es
    para la carga MANUAL por error desde la pantalla de Ausencias, que
    sigue con el default `True`."""
    if fecha_hasta < fecha_desde:
        raise ValueError("FechaHasta debe ser posterior o igual a FechaDesde")
    if (hora_inicio is None) != (hora_fin is None):
        raise ValueError("HoraInicio y HoraFin van juntas: las dos o ninguna")
    if hora_inicio is not None:
        if fecha_desde != fecha_hasta:
            raise ValueError("El horario puntual solo se puede usar cuando la ausencia es de un único día")
        if hora_fin <= hora_inicio:
            raise ValueError("HoraFin debe ser posterior a HoraInicio")
    if verificar_superposicion:
        verificar_no_superposicion_ausencias(conn, id_profesional, fecha_desde, fecha_hasta)
    repo = obtener_repositorio(conn, "Ausencia")
    return repo.crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio,
        FechaDesde=fecha_desde, FechaHasta=fecha_hasta, Motivo=motivo, Observacion=observacion,
        IdReservaAislada=id_reserva_aislada, HoraInicio=hora_inicio, HoraFin=hora_fin,
    )


def cancelar_ausencia(conn: sqlite3.Connection, id_ausencia: int) -> None:
    """Anula una ausencia (DC-04 §3.2/§3.3, aclarado en conversación):
    bloquea si ya se asignó una reserva aislada a otro profesional
    aprovechando el consultorio que esta ausencia liberaba, porque
    anularla haría chocar esa aislada con la reserva regular que vuelve a
    regir."""
    repo = obtener_repositorio(conn, "Ausencia")
    ausencia = repo.obtener(id_ausencia)
    if ausencia is None:
        raise ValueError(f"No existe la ausencia #{id_ausencia}")
    conflictos = aisladas_bloqueadas_por_anulacion(
        conn, id_profesional=ausencia["IdProfesional"], fecha_desde=ausencia["FechaDesde"],
        fecha_hasta=ausencia["FechaHasta"], id_consultorio=ausencia["IdConsultorio"],
    )
    if conflictos:
        raise ValueError(mensaje_conflicto_aislada(conflictos))
    repo.eliminar(id_ausencia)


def esta_ausente(
    conn: sqlite3.Connection, id_profesional: int, fecha: str, id_consultorio: int | None = None,
    hora: float | None = None,
) -> bool:
    """True si el profesional tiene una ausencia activa esa fecha que cubre
    ese consultorio (o todos, si la ausencia no especifica uno).

    Si se pasa `hora` y la ausencia encontrada tiene horario puntual
    (HoraInicio/HoraFin, solo posible en ausencias de un único día), solo
    cuenta cuando `hora` cae dentro de ese rango. Sin `hora`, o cuando la
    ausencia no tiene horario puntual (cubre el día completo), se
    comporta como siempre."""
    filas = conn.execute(
        "SELECT IdConsultorio, HoraInicio, HoraFin FROM Ausencia WHERE IdProfesional = ? "
        "AND FechaDesde <= ? AND FechaHasta >= ?",
        (id_profesional, fecha, fecha),
    ).fetchall()
    for fila in filas:
        if fila["IdConsultorio"] is not None and fila["IdConsultorio"] != id_consultorio:
            continue
        if hora is not None and fila["HoraInicio"] is not None and fila["HoraFin"] is not None:
            if not (fila["HoraInicio"] <= hora < fila["HoraFin"]):
                continue
        return True
    return False
