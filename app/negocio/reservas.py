"""Validaciones y alta/baja de reservas (Etapa 2).

Reglas tomadas de las secciones 3.9 a 3.11 del documento de planificación:

- Dos reservas del mismo consultorio no pueden superponerse en día/horario,
  excepto que sean de un profesional categoría E y su propio R (cat.
  "ProfesionalCabezaEquipo"): en ese caso se avisa pero no se bloquea.
- Un bloque rígido no se debería reservar parcialmente (si una reserva toca
  un bloque rígido activo ese día, lo ideal es que lo cubra completo), pero
  esto solo genera un aviso, nunca bloquea la carga.
- Cancelar una reserva aislada el mismo día está permitida (con aviso),
  salvo que el horario caiga dentro de un bloque rígido.
- Una reserva regular no genera conflicto contra una aislada si el
  profesional de la regular tiene una Ausencia activa ese día (sección
  3.14): el consultorio queda libre mientras dure la ausencia.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date

from app.negocio.ausencias import esta_ausente
from app.negocio.dias import fecha_a_dia_semana, parsear_periodo, periodo_anterior, primer_dia_mes, ultimo_dia_mes
from app.negocio.dias import fecha_actual as _fecha_actual_sistema
from app.negocio.feriados import hay_fecha_especial_activa
from app.negocio.licencias import tiene_licencia
from app.negocio.liquidaciones import id_profesional_liquidable
from app.negocio.profesionales import sugerir_codigo
from app.negocio.vacaciones import tiene_vacacion
from app.repositorio.registro import obtener_repositorio

FIN_INDEFINIDO = "9999-12-31"


def _validar_categoria_reserva(
    conn: sqlite3.Connection, id_profesional: int, *,
    categorias_permitidas: tuple[str, ...], categoria_sugerida: str, descripcion_tipo: str,
) -> None:
    """Guardarraíl de categoría (ronda de validaciones de categorías de
    Profesional, confirmada con la clienta) — defensa en profundidad:
    los combos de profesional de las tres solapas de Reservas ya NO
    ofrecen las categorías que no corresponden (A/X/C para regulares,
    X/C para aisladas), así que en el uso normal de la GUI esto nunca
    debería saltar — pero la validación en sí vive acá, no solo en el
    combo, para que cualquier otro camino (importación, un uso directo
    de `crear_reserva_regular`/`crear_reserva_aislada`, un bug de
    combo) quede igual de cubierto.

    Un E se valida distinto del resto: en vez de mirar
    `categorias_permitidas`, exige que tenga un Cabeza de equipo
    cargado y que ese cabeza sea categoría R — mismo criterio exacto
    que `app.gui.pantallas.profesionales._al_guardar_profesional` (el
    guardarraíl que impide guardar un E sin cabeza válido), para que un
    E nunca quede "huérfano" (sin liquidación, sin que nadie se
    entere) ni siquiera por una vía que no pase por ese diálogo."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None:
        raise ValueError(f"No existe el profesional #{id_profesional}")
    categoria = profesional["CategoriaProfesional"]
    if categoria == "E":
        id_cabeza = profesional["ProfesionalCabezaEquipo"]
        cabeza = obtener_repositorio(conn, "Profesional").obtener(id_cabeza) if id_cabeza else None
        if cabeza is None or cabeza["CategoriaProfesional"] != "R":
            raise ValueError(
                "Este profesional categoría E no tiene un Cabeza de equipo categoría R válido "
                f"cargado — no se le pueden asignar horarios {descripcion_tipo} hasta corregirlo."
            )
        return
    if categoria not in categorias_permitidas:
        sugerido = sugerir_codigo(conn, categoria_sugerida)
        raise ValueError(
            f"La categoría de este profesional no admite horarios {descripcion_tipo}. Para "
            f"habilitarlo, cambiale la categoría a {categoria_sugerida} — código sugerido: {sugerido}."
        )


@dataclass
class Conflicto:
    bloqueante: bool
    mensaje: str
    reserva_existente: sqlite3.Row


class ConflictoBloqueanteError(Exception):
    def __init__(self, conflictos: list[Conflicto] | None = None, mensajes: list[str] | None = None):
        self.conflictos = conflictos or []
        self.mensajes_adicionales = mensajes or []
        textos = [c.mensaje for c in self.conflictos] + self.mensajes_adicionales
        super().__init__("; ".join(textos))


# ---------------------------------------------------------------- utilidades

def _solapan(inicio_a, fin_a, inicio_b, fin_b) -> bool:
    return inicio_a < fin_b and inicio_b < fin_a


def _vigencias_solapan(inicio_a, fin_a, inicio_b, fin_b) -> bool:
    fin_a = fin_a or FIN_INDEFINIDO
    fin_b = fin_b or FIN_INDEFINIDO
    return inicio_a <= fin_b and inicio_b <= fin_a


def _texto_consultorio_conflicto(conn: sqlite3.Connection, id_consultorio: int) -> str:
    """Pedido explícito de la clienta ("con nombres, días, horarios y
    consultorios exactos"): el mensaje de un conflicto de superposición
    no mencionaba el consultorio en absoluto (se daba por obvio porque es
    el mismo que se está intentando reservar) — se agrega explícito,
    mismo formato "Consultorio N (Unidad - Edificio)" ya usado en los
    combos de ubicación de este mismo formulario."""
    fila = conn.execute(
        "SELECT c.NumeroConsultorio, u.Departamento, e.Nombre AS NombreEdificio "
        "FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad "
        "JOIN Edificio e ON e.IdEdificio = u.IdEdificio WHERE c.IdConsultorio = ?",
        (id_consultorio,),
    ).fetchone()
    if fila is None:
        return f"consultorio #{id_consultorio}"
    return f"Consultorio {fila['NumeroConsultorio']} ({fila['Departamento']} - {fila['NombreEdificio']})"


def _texto_profesional_conflicto(conn: sqlite3.Connection, id_profesional: int) -> str:
    """Punto #9.1.5 (SistemaDF v0.11.2026.10): los mensajes de conflicto
    identificaban al profesional solo por su número interno — pedido
    explícito de la clienta, pasan a mostrar "Tratamiento Nombre
    Apellido" (sin el número ni el código, que no agregan nada acá).
    Sin ninguno de los tres datos cargados, cae al número de siempre
    (nunca deja el mensaje sin ninguna forma de identificarlo)."""
    fila = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if fila is None:
        return f"#{id_profesional}"
    partes = [p for p in (fila["Tratamiento"], fila["NombrePila"], fila["Apellido"]) if p]
    return " ".join(partes) if partes else f"#{id_profesional}"


def _relacion_equipo(conn: sqlite3.Connection, id_profesional_a: int, id_profesional_b: int) -> bool:
    """True si a y b son la misma persona, o un par E / su propio R (superposición
    permitida con aviso en vez de bloqueo, según sección 3.9)."""
    if id_profesional_a == id_profesional_b:
        return True
    prof_a = conn.execute(
        "SELECT CategoriaProfesional, ProfesionalCabezaEquipo FROM Profesional WHERE IdProfesional = ?",
        (id_profesional_a,),
    ).fetchone()
    prof_b = conn.execute(
        "SELECT CategoriaProfesional, ProfesionalCabezaEquipo FROM Profesional WHERE IdProfesional = ?",
        (id_profesional_b,),
    ).fetchone()
    if prof_a is None or prof_b is None:
        return False
    if prof_a["CategoriaProfesional"] == "E" and prof_a["ProfesionalCabezaEquipo"] == id_profesional_b:
        return True
    if prof_b["CategoriaProfesional"] == "E" and prof_b["ProfesionalCabezaEquipo"] == id_profesional_a:
        return True
    return False


def _validar_fraccion_grilla(conn: sqlite3.Connection, *horas: float) -> None:
    """Sección 3.28 (Configuracion.FraccionGrilla, default 30 min): los
    horarios de reserva tienen que caer en esa fracción — con 30 min,
    10.5 es válido pero 10.25 no."""
    cfg = conn.execute("SELECT FraccionGrilla FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    fraccion_min = cfg["FraccionGrilla"] if cfg else 30
    fraccion_horas = fraccion_min / 60
    for hora in horas:
        pasos = hora / fraccion_horas
        if abs(pasos - round(pasos)) > 1e-6:
            raise ValueError(
                f"El horario {hora}hs no coincide con la fracción de grilla configurada ({fraccion_min:g} min)."
            )


def verificar_bloques_rigidos(conn: sqlite3.Connection, dia_semana: str, hora_inicio: float, hora_fin: float) -> list[str]:
    problemas = []
    for fila in conn.execute("SELECT * FROM BloqueRigido WHERE Activo = 1").fetchall():
        dias = json.loads(fila["DiasLogica"] or "[]")
        if dia_semana not in dias:
            continue
        b_ini, b_fin = fila["HoraInicio"], fila["HoraFin"]
        if not _solapan(hora_inicio, hora_fin, b_ini, b_fin):
            continue
        if hora_inicio > b_ini or hora_fin < b_fin:
            problemas.append(
                f"El bloque rígido de {b_ini}–{b_fin}hs de los {dia_semana} no se puede "
                f"reservar parcialmente: la reserva debe cubrirlo completo"
            )
    return problemas


# -------------------------------------------------------- verificación de conflictos

def verificar_conflictos_regular(
    conn: sqlite3.Connection, *, id_consultorio: int, dia_semana: str,
    hora_inicio: float, hora_fin: float, vigencia_inicio: str,
    vigencia_fin: str | None, id_profesional: int, excluir_id: int | None = None,
) -> list[Conflicto]:
    conflictos = []
    texto_consultorio = _texto_consultorio_conflicto(conn, id_consultorio)
    filas = conn.execute(
        "SELECT * FROM ReservaRegular WHERE IdConsultorio = ? AND DiaSemana = ?",
        (id_consultorio, dia_semana),
    ).fetchall()
    for fila in filas:
        if excluir_id is not None and fila["IdReservaRegular"] == excluir_id:
            continue
        if not _solapan(hora_inicio, hora_fin, fila["HoraInicio"], fila["HoraFin"]):
            continue
        if not _vigencias_solapan(vigencia_inicio, vigencia_fin, fila["VigenciaInicio"], fila["VigenciaFin"]):
            continue
        bloqueante = not _relacion_equipo(conn, id_profesional, fila["IdProfesional"])
        conflictos.append(Conflicto(
            bloqueante=bloqueante,
            mensaje=(
                f"Se superpone con la reserva regular #{fila['IdReservaRegular']} del "
                f"profesional {_texto_profesional_conflicto(conn, fila['IdProfesional'])} "
                f"({dia_semana} {fila['HoraInicio']}–{fila['HoraFin']}hs, {texto_consultorio})"
            ),
            reserva_existente=fila,
        ))
    return conflictos


def verificar_conflictos_aislada(
    conn: sqlite3.Connection, *, id_consultorio: int, fecha: str,
    hora_inicio: float, hora_fin: float, id_profesional: int, excluir_id: int | None = None,
) -> list[Conflicto]:
    conflictos = []
    dia_semana = fecha_a_dia_semana(date.fromisoformat(fecha))
    texto_consultorio = _texto_consultorio_conflicto(conn, id_consultorio)

    filas = conn.execute(
        "SELECT * FROM ReservaAislada WHERE IdConsultorio = ? AND Fecha = ? AND Estado = 'Confirmada'",
        (id_consultorio, fecha),
    ).fetchall()
    for fila in filas:
        if excluir_id is not None and fila["IdReservaAislada"] == excluir_id:
            continue
        if not _solapan(hora_inicio, hora_fin, fila["HoraInicio"], fila["HoraFin"]):
            continue
        # Bug real reportado por la clienta: cargó una aislada de 9 a
        # 11hs para un profesional que ya tenía una de 10 a 11hs ese
        # mismo día/consultorio, sin recordarlo — el sistema avisó pero
        # igual creó las dos, superpuestas. `_relacion_equipo` devuelve
        # True para "misma persona" (pensado para el caso legítimo de
        # "aislada vs SU PROPIA regular" — reubicación, más abajo en
        # este mismo archivo), pero acá, entre dos aisladas, nunca tiene
        # sentido que un profesional quede doblemente reservado consigo
        # mismo en el mismo horario: eso siempre bloquea, sin pasar por
        # `_relacion_equipo` (que sigue aplicando tal cual para el caso
        # de distintos profesionales de un mismo equipo, ej. E y su R).
        mismo_profesional = id_profesional == fila["IdProfesional"]
        bloqueante = True if mismo_profesional else not _relacion_equipo(conn, id_profesional, fila["IdProfesional"])
        conflictos.append(Conflicto(
            bloqueante=bloqueante,
            mensaje=(
                f"Se superpone con la reserva aislada #{fila['IdReservaAislada']} del "
                f"profesional {_texto_profesional_conflicto(conn, fila['IdProfesional'])} "
                f"({fecha} {fila['HoraInicio']}–{fila['HoraFin']}hs, {texto_consultorio})"
            ),
            reserva_existente=fila,
        ))

    # Pedido explícito de la clienta: si la fecha es feriado/día no
    # laborable/puente turístico (cualquier fecha especial activa, sin
    # importar si además descuenta plata — `hay_fecha_especial_activa`,
    # no `es_feriado_relevante`: un Tipo recién creado en la lista
    # editable sin % configurado todavía igual representa un día en que
    # nadie trabaja), el consultorio se considera libre de la reserva
    # regular para TODO el día, sin importar si el profesional regular
    # decide igual usar su horario ese día o si lo usa otro distinto —
    # mismo criterio que ya existía para ausencia/vacación/licencia,
    # ahora sumando el feriado como otra razón por la que "el
    # profesional regular no va a estar". La única validación que sigue
    # corriendo en un feriado es la de más arriba (aislada contra otra
    # aislada ya confirmada ese mismo día/horario/consultorio) — esa no
    # cambia.
    es_feriado = hay_fecha_especial_activa(conn, fecha)
    filas = conn.execute(
        "SELECT * FROM ReservaRegular WHERE IdConsultorio = ? AND DiaSemana = ?",
        (id_consultorio, dia_semana),
    ).fetchall()
    for fila in filas:
        if not _solapan(hora_inicio, hora_fin, fila["HoraInicio"], fila["HoraFin"]):
            continue
        if not _vigencias_solapan(fecha, fecha, fila["VigenciaInicio"], fila["VigenciaFin"]):
            continue
        if (
            es_feriado
            or esta_ausente(conn, fila["IdProfesional"], fecha, id_consultorio)
            or tiene_vacacion(conn, fila["IdProfesional"], fecha)
            or tiene_licencia(conn, fila["IdProfesional"], fecha)
        ):
            continue  # el profesional regular no va a estar: el consultorio queda libre
        bloqueante = not _relacion_equipo(conn, id_profesional, fila["IdProfesional"])
        conflictos.append(Conflicto(
            bloqueante=bloqueante,
            mensaje=(
                f"Se superpone con la reserva regular #{fila['IdReservaRegular']} del "
                f"profesional {_texto_profesional_conflicto(conn, fila['IdProfesional'])} "
                f"({dia_semana} {fila['HoraInicio']}–{fila['HoraFin']}hs, {texto_consultorio})"
            ),
            reserva_existente=fila,
        ))
    return conflictos


def verificar_conflicto_aisladas_futuras(
    conn: sqlite3.Connection, *, id_consultorio: int, dia_semana: str,
    hora_inicio: float, hora_fin: float, vigencia_inicio: str, vigencia_fin: str | None = None,
) -> list[Conflicto]:
    """Reservas aisladas ya confirmadas en el mismo consultorio dentro del
    período de vigencia de la nueva regular (sección DC-04 §1.3). Es aviso,
    no bloqueo: DC-08 §3.4 aclara que la única validación que bloquea por
    completo es la superposición entre dos reservas regulares, y por orden
    de prioridad entre documentos complementarios ese criterio prevalece.

    Pedido explícito de la clienta: una ocurrencia que cae en feriado/día
    no laborable/puente turístico (`hay_fecha_especial_activa`) no
    genera aviso — en principio el profesional regular no trabaja ese
    día, mismo criterio que ya aplica en `verificar_conflictos_aislada`
    para la regular-contra-aislada (acá es al revés: aislada YA
    EXISTENTE contra la regular que se está creando). Al crear una
    aislada NUEVA para ese mismo bloque sigue avisando/bloqueando igual
    que siempre (`verificar_conflictos_aislada`, sin tocar) — el
    feriado solo afecta esta dirección."""
    conflictos = []
    fecha_hasta = vigencia_fin or FIN_INDEFINIDO
    filas = conn.execute(
        "SELECT * FROM ReservaAislada WHERE IdConsultorio = ? AND Estado = 'Confirmada' "
        "AND Fecha >= ? AND Fecha <= ?",
        (id_consultorio, vigencia_inicio, fecha_hasta),
    ).fetchall()
    for fila in filas:
        if fecha_a_dia_semana(date.fromisoformat(fila["Fecha"])) != dia_semana:
            continue
        if not _solapan(hora_inicio, hora_fin, fila["HoraInicio"], fila["HoraFin"]):
            continue
        if hay_fecha_especial_activa(conn, fila["Fecha"]):
            continue
        conflictos.append(Conflicto(
            bloqueante=False,
            mensaje=(
                f"Ya hay una reserva aislada confirmada #{fila['IdReservaAislada']} del profesional "
                f"{_texto_profesional_conflicto(conn, fila['IdProfesional'])} en ese consultorio el "
                f"{fila['Fecha']} de {fila['HoraInicio']}–{fila['HoraFin']}hs"
            ),
            reserva_existente=fila,
        ))
    return conflictos


# ------------------------------------------------------------------------ servicio

def _periodo_regular_cerrado(conn: sqlite3.Connection, id_profesional: int, fecha_iso: str) -> bool:
    """DC-06 §3: a diferencia de una reserva aislada (que una vez
    confirmada en un período ya cerrado ajusta sola el saldo y lo
    traslada al período en curso, sin tocar ninguna liquidación ya
    emitida — ver `app.negocio.liquidaciones._aisladas_periodo`), una
    reserva regular SÍ altera la base de cálculo de una liquidación: no
    hay forma de aplicar el cambio sin reabrir un período que una
    liquidación posterior ya pudo haber usado como base (DC-08 §6.2,
    mismo guardarraíl exacto que `liquidaciones.emitir_liquidacion`).

    "Cerrado" acá es ese mismo criterio: ya existe una `LiquidacionEmitida`
    de un período POSTERIOR al de `fecha_iso` para el profesional
    liquidable (el R mismo, o su cabeza de equipo si es categoría E). Sin
    eso, el período sigue "abierto" aunque ya haya pasado — no hay ninguna
    liquidación posterior que una reclasificación pudiera desalinear."""
    id_r = id_profesional_liquidable(conn, id_profesional)
    if id_r is None:
        return False
    periodo = fecha_iso[:7]
    return conn.execute(
        "SELECT 1 FROM LiquidacionEmitida WHERE IdProfesional = ? AND Periodo > ? LIMIT 1",
        (id_r, periodo),
    ).fetchone() is not None


def _validar_vigencia_no_cerrada(conn: sqlite3.Connection, id_profesional: int, fecha_iso: str | None) -> None:
    if fecha_iso and _periodo_regular_cerrado(conn, id_profesional, fecha_iso):
        raise ValueError(
            f"No se puede cargar ni modificar una reserva regular con vigencia en {fecha_iso[:7]}: ya hay "
            "liquidaciones de un período posterior emitidas para este profesional. Para corregir algo de un "
            "período ya cerrado, usá un Cargo especial en vez de tocar la reserva."
        )


def _ultimo_dia_cerrado(conn: sqlite3.Connection, id_profesional: int) -> str | None:
    """Pedido de la clienta: el guardarraíl de período cerrado
    (`_validar_vigencia_no_cerrada`) bloqueaba también "finalizar" una
    reserva vieja (ponerle una Vigencia hasta) para poder cargar una
    nueva con otro horario/consultorio desde el mes en curso — aunque
    ESE cambio puntual no reabre nada: la reserva sigue habiendo estado
    activa, sin ningún cambio, durante todo lo que un período cerrado
    ya tuvo en cuenta.

    Devuelve el último día real del último período YA cerrado para este
    profesional (None si no hay ninguno todavía) — el borde seguro: una
    Vigencia hasta nueva que caiga en esa fecha o después no cambia nada
    de lo que un período cerrado ya calculó, así que no hace falta
    bloquearla. Un día ANTERIOR a ese borde sí la acortaría dentro de un
    período cerrado — eso sigue bloqueado."""
    id_r = id_profesional_liquidable(conn, id_profesional)
    if id_r is None:
        return None
    fila = conn.execute(
        "SELECT MAX(Periodo) AS periodo_max FROM LiquidacionEmitida WHERE IdProfesional = ?", (id_r,),
    ).fetchone()
    periodo_max = fila["periodo_max"] if fila else None
    if periodo_max is None:
        return None
    anio, mes = parsear_periodo(periodo_anterior(periodo_max))
    return ultimo_dia_mes(anio, mes).isoformat()


def _validar_finalizacion_no_retroactiva(conn: sqlite3.Connection, id_profesional: int, vigencia_fin: str) -> None:
    ultimo_cerrado = _ultimo_dia_cerrado(conn, id_profesional)
    if ultimo_cerrado is not None and vigencia_fin < ultimo_cerrado:
        raise ValueError(
            f"No se puede finalizar esta reserva regular el {vigencia_fin}: ese día todavía cae dentro de un "
            "período ya cerrado (hay liquidaciones de un período posterior emitidas para este profesional). "
            f"La fecha más temprana permitida es el {ultimo_cerrado}."
        )


def crear_reserva_regular(
    conn: sqlite3.Connection, *, id_profesional: int, id_consultorio: int, dia_semana: str,
    hora_inicio: float, hora_fin: float, vigencia_inicio: str, vigencia_fin: str | None = None,
    es_excepcion: bool = False, observacion: str | None = None,
) -> tuple[int, list[str]]:
    """Pedido explícito de la clienta ("lo más sagrado de este sistema"):
    una superposición de horarios bloqueante (`Conflicto.bloqueante`,
    `ConflictoBloqueanteError`) ya NO se puede forzar desde ningún lado
    — se sacó el parámetro `forzar` que antes permitía crear la reserva
    igual después de que el operador confirmara un cartel de "¿Crear de
    todos modos?" en la GUI. Mismo criterio sin excepción que la
    validación de período cerrado (`_validar_vigencia_no_cerrada`) y la
    categoría del profesional (`_validar_categoria_reserva`): ninguna de
    las tres se puede sortear."""
    _validar_categoria_reserva(
        conn, id_profesional, categorias_permitidas=("R", "B"), categoria_sugerida="R",
        descripcion_tipo="regulares",
    )
    _validar_vigencia_no_cerrada(conn, id_profesional, vigencia_inicio)
    _validar_vigencia_no_cerrada(conn, id_profesional, vigencia_fin)
    _validar_fraccion_grilla(conn, hora_inicio, hora_fin)
    conflictos = verificar_conflictos_regular(
        conn, id_consultorio=id_consultorio, dia_semana=dia_semana,
        hora_inicio=hora_inicio, hora_fin=hora_fin,
        vigencia_inicio=vigencia_inicio, vigencia_fin=vigencia_fin,
        id_profesional=id_profesional,
    )
    conflictos_aisladas = verificar_conflicto_aisladas_futuras(
        conn, id_consultorio=id_consultorio, dia_semana=dia_semana,
        hora_inicio=hora_inicio, hora_fin=hora_fin,
        vigencia_inicio=vigencia_inicio, vigencia_fin=vigencia_fin,
    )
    problemas_rigidos = verificar_bloques_rigidos(conn, dia_semana, hora_inicio, hora_fin)
    bloqueantes = [c for c in conflictos if c.bloqueante]
    if bloqueantes:
        raise ConflictoBloqueanteError(bloqueantes)

    repo = obtener_repositorio(conn, "ReservaRegular")
    id_reserva = repo.crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, DiaSemana=dia_semana,
        HoraInicio=hora_inicio, HoraFin=hora_fin, VigenciaInicio=vigencia_inicio,
        VigenciaFin=vigencia_fin, EsExcepcion=int(es_excepcion), Observacion=observacion,
        FechaCarga=_fecha_actual_sistema(conn).isoformat(),
    )
    advertencias = (
        [c.mensaje for c in conflictos if not c.bloqueante]
        + [c.mensaje for c in conflictos_aisladas]
        + problemas_rigidos
    )
    return id_reserva, advertencias


def finalizar_reserva_regular(conn: sqlite3.Connection, id_reserva_regular: int, vigencia_fin: str) -> None:
    """Pone `VigenciaFin` a una reserva regular existente ("Finalizar
    reserva a fin de mes" en Reservas regulares, el único botón que
    sigue usando este mecanismo — "Modificar reserva" pasó a
    `modificar_reserva_regular`, ver más abajo) — con la misma
    validación de período cerrado que `crear_reserva_regular`, para que
    no haya una vía alternativa (editar en vez de crear) que la
    sortee."""
    reserva = obtener_repositorio(conn, "ReservaRegular").obtener(id_reserva_regular)
    if reserva is None:
        raise ValueError(f"No existe la reserva regular #{id_reserva_regular}")
    _validar_vigencia_no_cerrada(conn, reserva["IdProfesional"], vigencia_fin)
    obtener_repositorio(conn, "ReservaRegular").actualizar(id_reserva_regular, VigenciaFin=vigencia_fin)


def modificar_reserva_regular(
    conn: sqlite3.Connection, id_reserva_regular: int, *, hora_inicio: float, hora_fin: float,
    vigencia_inicio: str, vigencia_fin: str | None,
) -> list[str]:
    """Punto #9.1.4 (SistemaDF v0.11.2026.10): "Modificar reserva" pasa de
    finalizar la fila vieja y precargar el formulario para dar de alta
    una nueva (lo que seguía haciendo creer que el botón solo cancelaba)
    a editar la fila EXISTENTE — "si quiero modifico algo puntual y la
    reserva sigue corriendo con esa modificación". Sigue pudiendo
    "terminarla" desde el mismo diálogo: alcanza con poner una Vigencia
    hasta real en vez de dejarla en blanco, no hace falta un camino
    aparte para eso.

    Mismos guardarraíles que `crear_reserva_regular`: ninguna vigencia
    (la vieja de la fila NI la nueva que se está aplicando) puede caer en
    un período ya cerrado, y la superposición contra otra reserva del
    mismo consultorio/día se vuelve a chequear (excluyendo a la propia
    fila vía `excluir_id`) porque el horario/vigencia nuevos pueden
    generar un conflicto que la versión vieja no tenía.

    EXCEPCIÓN puntual (pedido de la clienta): si el único cambio real es
    "finalizarla" (Horario y Vigencia desde quedan exactamente igual,
    Vigencia hasta se acorta o se fija por primera vez) y la Vigencia
    hasta nueva no se mete DENTRO de un período ya cerrado (ver
    `_ultimo_dia_cerrado`/`_validar_finalizacion_no_retroactiva`), se
    permite aunque la Vigencia desde de la fila sea de un período
    cerrado — ese cambio puntual no reabre nada: la reserva sigue
    habiendo estado activa, sin ningún cambio, durante todo lo que ese
    período cerrado ya tuvo en cuenta. Cualquier otro cambio (horario,
    Vigencia desde, o estirar la Vigencia hasta en vez de acortarla)
    sigue con el guardarraíl estricto de siempre."""
    repo = obtener_repositorio(conn, "ReservaRegular")
    reserva = repo.obtener(id_reserva_regular)
    if reserva is None:
        raise ValueError(f"No existe la reserva regular #{id_reserva_regular}")
    solo_finaliza = (
        hora_inicio == reserva["HoraInicio"] and hora_fin == reserva["HoraFin"]
        and vigencia_inicio == reserva["VigenciaInicio"]
        and vigencia_fin is not None
        and (reserva["VigenciaFin"] is None or vigencia_fin < reserva["VigenciaFin"])
    )
    if solo_finaliza:
        _validar_finalizacion_no_retroactiva(conn, reserva["IdProfesional"], vigencia_fin)
    else:
        _validar_vigencia_no_cerrada(conn, reserva["IdProfesional"], reserva["VigenciaInicio"])
        _validar_vigencia_no_cerrada(conn, reserva["IdProfesional"], vigencia_inicio)
        _validar_vigencia_no_cerrada(conn, reserva["IdProfesional"], vigencia_fin)
    _validar_fraccion_grilla(conn, hora_inicio, hora_fin)
    conflictos = verificar_conflictos_regular(
        conn, id_consultorio=reserva["IdConsultorio"], dia_semana=reserva["DiaSemana"],
        hora_inicio=hora_inicio, hora_fin=hora_fin, vigencia_inicio=vigencia_inicio,
        vigencia_fin=vigencia_fin, id_profesional=reserva["IdProfesional"], excluir_id=id_reserva_regular,
    )
    bloqueantes = [c for c in conflictos if c.bloqueante]
    if bloqueantes:
        raise ConflictoBloqueanteError(bloqueantes)
    repo.actualizar(
        id_reserva_regular, HoraInicio=hora_inicio, HoraFin=hora_fin,
        VigenciaInicio=vigencia_inicio, VigenciaFin=vigencia_fin,
    )
    advertencias = [c.mensaje for c in conflictos if not c.bloqueante]
    return advertencias


def eliminar_reserva_regular(conn: sqlite3.Connection, id_reserva_regular: int) -> None:
    """Botón "Eliminar reserva" (antes "Finalizar reserva a fin de mes",
    renombrado a pedido explícito de la clienta) — a diferencia de
    `finalizar_reserva_regular` (pone `VigenciaFin`, conserva la fila
    histórica), esto BORRA la fila por completo. Mismo guardarraíl de
    período cerrado que el resto de este módulo, aplicado sobre
    `VigenciaInicio` de la fila (no hay otro punto de referencia real:
    borrar una reserva cuya vigencia ya fue usada por una liquidación
    posterior desalinearía esa liquidación sin dejar ningún rastro al
    que una futura revisión pudiera recurrir).

    EXCEPCIÓN puntual (pedido explícito de la clienta, aceptando el
    costo a sabiendas): si la reserva sigue ACTIVA al día de hoy —
    `VigenciaFin` en blanco o posterior al borde del último período
    cerrado (`_ultimo_dia_cerrado`), el caso real de "tengo una reserva
    vieja corriendo y quiero reemplazarla ya por otra distinta" — se
    permite borrarla igual, aunque eso pierda el rastro de que existió
    durante el período cerrado. Si ya estaba finalizada ANTES de ese
    borde (una fila puramente histórica, ya cerrada en el pasado), sigue
    bloqueado: borrar esa no tiene el mismo motivo de negocio detrás."""
    repo = obtener_repositorio(conn, "ReservaRegular")
    reserva = repo.obtener(id_reserva_regular)
    if reserva is None:
        raise ValueError(f"No existe la reserva regular #{id_reserva_regular}")
    ultimo_cerrado = _ultimo_dia_cerrado(conn, reserva["IdProfesional"])
    reserva_activa_al_cierre = ultimo_cerrado is None or (
        reserva["VigenciaFin"] is None or reserva["VigenciaFin"] >= ultimo_cerrado
    )
    if not reserva_activa_al_cierre:
        _validar_vigencia_no_cerrada(conn, reserva["IdProfesional"], reserva["VigenciaInicio"])
    repo.eliminar(id_reserva_regular)


def crear_reserva_aislada(
    conn: sqlite3.Connection, *, id_profesional: int, id_consultorio: int, fecha: str,
    hora_inicio: float, hora_fin: float, aplica_recargo: bool | None = None,
    es_reubicacion: bool = False, observacion: str | None = None,
    es_extraordinaria: bool = False, item_extraordinario: str | None = None,
    monto_extraordinario: float | None = None, periodo_imputado: str | None = None,
) -> tuple[int, list[str]]:
    """Las reservas aisladas no tienen ninguna restricción de bloques
    rígidos (DC-04 §2.2, confirmado por el usuario): esos bloques son una
    regla pensada para reservas regulares, no para compromisos de un solo
    día.

    "Reserva extraordinaria" (pedido de la clienta): una `ReservaAislada`
    más, con el mismo modelo de conflictos/ocupación de grilla/cancelación
    que cualquier otra — solo cambia CÓMO se cobra. En vez de hora×tarifa
    del consultorio (`ValorHoraAisladaActual`), el monto es el que tipea
    el operador a mano (`monto_extraordinario`), junto con una descripción
    de texto libre de qué se está cobrando (`item_extraordinario`) — "el
    ítem a cargar que sea de texto libre", confirmado explícitamente que
    el monto también se tipea a mano (no se calcula con la tarifa).

    Se puede asignar a categoría A o R (pedido explícito de la clienta,
    segunda vuelta: "los R también pueden tener reservas
    extraordinarias... aparte de los saldos habría que tocar las
    liquidaciones" — ver `app.gui.pantallas.reservas._PanelReserva
    Extraordinaria._resolver_liquidacion_si_corresponde`, que reemite la
    `LiquidacionEmitida` del R afectado cuando corresponde). `AplicaRecargo`
    no tiene sentido acá (el monto ya es el final a cobrar) — se ignora el
    parámetro `aplica_recargo` cuando es extraordinaria.
    `mensaje_detalle_reserva_aislada` (`app.negocio.mensajes`) ya lee
    CUALQUIER `ReservaAislada` del profesional del período, así que una
    extraordinaria entra sola en el "SALDO A ABONAR" del mes junto con el
    resto (saldo anterior, llaves, ítems libres) — no hace falta ningún
    mensaje ni cálculo aparte."""
    if es_extraordinaria:
        profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
        # Pedido de la clienta, ampliado de A/R a las cuatro categorías
        # imputables: B participa solo para marcar ocupación (nunca
        # afecta ninguna liquidación, "horas bonificadas"); E puede
        # imputar igual que R, afectando la de su cabeza de equipo
        # (`id_profesional_liquidable` ya resuelve esa consolidación).
        if profesional is None or profesional["CategoriaProfesional"] not in ("A", "B", "R", "E"):
            raise ValueError(
                "Una reserva extraordinaria solo se puede asignar a un profesional categoría A, B, R o E."
            )
        if not (item_extraordinario or "").strip():
            raise ValueError("Una reserva extraordinaria necesita un ítem a cargar (texto libre).")
        if monto_extraordinario is None:
            raise ValueError("Una reserva extraordinaria necesita un monto a cobrar.")
    else:
        # Mismo guardarraíl que `crear_reserva_regular` (ver
        # `_validar_categoria_reserva`), solo para la aislada "común" —
        # la extraordinaria ya tiene su propia validación de categoría
        # arriba (A/B/R/E, sin sugerencia de código porque no es un
        # gate de "categoría equivocada" sino una lista cerrada propia
        # de esa funcionalidad).
        _validar_categoria_reserva(
            conn, id_profesional, categorias_permitidas=("A", "B", "R"), categoria_sugerida="A",
            descripcion_tipo="aislados",
        )
    if hora_fin <= hora_inicio:
        # #45: sin esta validación, un horario tipeado al revés (ej.
        # "desde" 23, "hasta" 1) se guardaba tal cual — el formulario no
        # lo impedía (los dos spines son independientes) y el cálculo de
        # monto quedaba silenciosamente negativo. Una reserva aislada que
        # de verdad cruza medianoche no es un caso soportado hoy (no se
        # parte en dos días): se bloquea con un mensaje claro en vez de
        # guardar un dato inconsistente.
        raise ValueError(
            'El horario "hasta" tiene que ser posterior al horario "desde" — una reserva aislada '
            "no puede cruzar medianoche (no se parte en dos días)."
        )
    _validar_fraccion_grilla(conn, hora_inicio, hora_fin)
    conflictos = verificar_conflictos_aislada(
        conn, id_consultorio=id_consultorio, fecha=fecha,
        hora_inicio=hora_inicio, hora_fin=hora_fin, id_profesional=id_profesional,
    )
    bloqueantes = [c for c in conflictos if c.bloqueante]
    if bloqueantes:
        raise ConflictoBloqueanteError(bloqueantes)

    if es_extraordinaria:
        aplica_recargo = False
    elif aplica_recargo is None:
        fila_cfg = conn.execute(
            "SELECT RecargoAisladasActivoPorDefecto FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()
        aplica_recargo = bool(fila_cfg["RecargoAisladasActivoPorDefecto"]) if fila_cfg else False

    # Bug real reportado por la clienta: el monto de una aislada se
    # recalculaba siempre contra `Consultorio.ValorHoraAisladaActual` —
    # el valor VIGENTE AL MOMENTO DE ARMAR LA LIQUIDACIÓN, no el que
    # tenía la reserva cuando se tomó. Si hay un aumento de por medio
    # entre el mes en que se toma la reserva y el mes en que termina
    # entrando en una liquidación (ej. tomada a fin de noviembre,
    # imputada a diciembre), el monto terminaba usando la tarifa de
    # diciembre en vez de la de noviembre, que es la que corresponde
    # ("el valor que se aplica es el valor que tiene la reserva en
    # noviembre, no en diciembre", confirmado por la clienta). Se
    # congela acá, al crear la reserva — mismo criterio que `Vacacion.
    # ValorSemanalAlMomentoDelRegistro` — y `_aisladas_periodo`
    # (`app.negocio.liquidaciones`) pasa a usar este valor en vez de
    # volver a leer el del consultorio en vivo.
    valor_consultorio = conn.execute(
        "SELECT ValorHoraAisladaActual FROM Consultorio WHERE IdConsultorio = ?", (id_consultorio,)
    ).fetchone()
    repo = obtener_repositorio(conn, "ReservaAislada")
    id_reserva = repo.crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, Fecha=fecha,
        HoraInicio=hora_inicio, HoraFin=hora_fin, Estado="Confirmada",
        AplicaRecargo=int(aplica_recargo), EsReubicacion=int(es_reubicacion), Observacion=observacion,
        EsExtraordinaria=int(es_extraordinaria),
        ItemExtraordinario=item_extraordinario if es_extraordinaria else None,
        MontoExtraordinario=monto_extraordinario if es_extraordinaria else None,
        # Punto "En la tabla agregar el campo 'Período imputado'"
        # (SistemaDF v0.11.2026.10, Reservas aisladas/extraordinarias):
        # guardado tal cual lo resolvió la GUI (`_resolver_periodo_
        # imputar`/el combo "Período a imputar") — "actual" o "siguiente"
        # ya resuelto a un "AAAA-MM" concreto, para poder mostrarlo en la
        # tabla sin tener que recalcularlo cada vez.
        PeriodoImputado=periodo_imputado,
        ValorHoraAlMomentoDeLaReserva=valor_consultorio["ValorHoraAisladaActual"] if valor_consultorio else None,
    )
    advertencias = [c.mensaje for c in conflictos if not c.bloqueante]
    return id_reserva, advertencias


def recalcular_valor_aisladas_agendadas(
    conn: sqlite3.Connection, *, id_consultorio: int, periodo: str, valor_hora_aislada: float,
) -> int:
    """Llamada desde `app.negocio.aumentos.confirmar_aumento` al
    actualizar la tarifa aislada de un consultorio. Bug real reportado
    por la clienta: una reserva aislada agendada con anticipación (ej.
    tomada en noviembre para una fecha de diciembre) congela `ValorHora
    AlMomentoDeLaReserva` con la tarifa vigente al CREARLA (ver `crear_
    reserva_aislada`) — si diciembre trae un aumento antes de que la
    reserva ocurra, esa tarifa queda vieja para siempre, aunque el
    servicio se preste en diciembre a precio de diciembre.

    Toda reserva CONFIRMADA de este consultorio con `Fecha` dentro de
    `periodo` o en un mes posterior se actualiza a `valor_hora_aislada`
    (la tarifa nueva) — nunca una de un mes YA CERRADO (anterior a
    `periodo`): esa sigue reflejando la tarifa vigente cuando
    efectivamente ocurrió, mismo criterio ya resuelto para "aislada
    tomada a fin de mes, liquidada el mes siguiente" (comentario en
    `crear_reserva_aislada`) — no hay que deshacer ese fix para
    resolver este, son las dos caras de la misma regla: la tarifa que
    aplica es siempre la vigente EN LA FECHA de la reserva, no la del
    momento en que se la creó ni la del momento en que se la liquida.
    Devuelve la cantidad de filas actualizadas."""
    anio, mes = parsear_periodo(periodo)
    desde = primer_dia_mes(anio, mes).isoformat()
    cursor = conn.execute(
        "UPDATE ReservaAislada SET ValorHoraAlMomentoDeLaReserva = ? "
        "WHERE IdConsultorio = ? AND Estado = 'Confirmada' AND Fecha >= ?",
        (valor_hora_aislada, id_consultorio, desde),
    )
    conn.commit()
    return cursor.rowcount


def cancelar_reserva_aislada(
    conn: sqlite3.Connection, id_reserva_aislada: int, fecha_actual: str | None = None,
) -> bool:
    """Cancela una reserva aislada. Devuelve True si la cancelación
    requiere aviso (porque fue el mismo día) — nunca bloquea, ni siquiera
    si el horario cae dentro de un bloque rígido (DC-04 §4.3, confirmado
    por el usuario)."""
    repo = obtener_repositorio(conn, "ReservaAislada")
    reserva = repo.obtener(id_reserva_aislada)
    if reserva is None:
        raise ValueError(f"No existe la reserva aislada #{id_reserva_aislada}")

    fecha_actual = fecha_actual or _fecha_actual_sistema(conn).isoformat()
    requiere_aviso = fecha_actual == reserva["Fecha"]

    repo.actualizar(id_reserva_aislada, Estado="Cancelada")
    return requiere_aviso


def eliminar_reserva_aislada(
    conn: sqlite3.Connection, id_reserva_aislada: int, fecha_actual: str | None = None,
) -> bool:
    """Botón "Eliminar reserva" de la solapa Reservas aisladas (antes
    "Cancelar reserva", renombrado y cambiado a pedido explícito de la
    clienta): a diferencia de `cancelar_reserva_aislada` (que sigue
    existiendo tal cual, todavía usada por Reserva extraordinaria —
    pedido puntual de esta solapa, no un cambio general), esto BORRA la
    fila por completo en vez de marcarla `Estado="Cancelada"` —
    consecuencia directa de que, en Reservas aisladas, la columna
    "Estado" deja de tener sentido una vez que toda fila que figure en
    la tabla es, por definición, una reserva confirmada (ya no hay
    manera de distinguir "cancelada" de "confirmada" en esa tabla, ni
    falta hace). Pierde el historial de canceladas por profesional que
    antes se podía revisar ahí (aceptado explícitamente por la clienta,
    parte del mismo pedido). Devuelve True si la eliminación requiere
    aviso (mismo día), igual que la versión anterior — nunca bloquea, ni
    siquiera dentro de un bloque rígido (DC-04 §4.3, confirmado por el
    usuario)."""
    repo = obtener_repositorio(conn, "ReservaAislada")
    reserva = repo.obtener(id_reserva_aislada)
    if reserva is None:
        raise ValueError(f"No existe la reserva aislada #{id_reserva_aislada}")

    fecha_actual = fecha_actual or _fecha_actual_sistema(conn).isoformat()
    requiere_aviso = fecha_actual == reserva["Fecha"]

    repo.eliminar(id_reserva_aislada)
    return requiere_aviso


def modificar_reserva_aislada(
    conn: sqlite3.Connection, id_reserva_aislada: int, *, hora_inicio: float, hora_fin: float,
    aplica_recargo: bool | None = None, item_extraordinario: str | None = None,
    monto_extraordinario: float | None = None,
) -> list[str]:
    """Homólogo de `modificar_reserva_regular` para aisladas/
    extraordinarias (#9.1.4 de Reservas regulares, pedido explícito de
    que las otras dos solapas se comporten "de la misma manera"):
    "Modificar reserva" edita la fila EXISTENTE (horario, y recargo o
    ítem/monto según el tipo) en vez de cancelarla y precargar el
    formulario para darla de alta de nuevo — profesional, ubicación y
    fecha quedan fijos, se ajusta el resto desde un cuadro de diálogo.

    Sin guardarraíl de "período cerrado" (a diferencia de la versión de
    Regulares): una `ReservaAislada` nunca bloquea por eso, DC-06 §3 ya
    la resuelve sola con el reparto de saldo entre períodos — este
    método no cambia esa parte, solo el horario/monto de la fila."""
    repo = obtener_repositorio(conn, "ReservaAislada")
    reserva = repo.obtener(id_reserva_aislada)
    if reserva is None:
        raise ValueError(f"No existe la reserva aislada #{id_reserva_aislada}")
    if hora_fin <= hora_inicio:
        raise ValueError(
            'El horario "hasta" tiene que ser posterior al horario "desde" — una reserva aislada '
            "no puede cruzar medianoche (no se parte en dos días)."
        )
    _validar_fraccion_grilla(conn, hora_inicio, hora_fin)
    conflictos = verificar_conflictos_aislada(
        conn, id_consultorio=reserva["IdConsultorio"], fecha=reserva["Fecha"],
        hora_inicio=hora_inicio, hora_fin=hora_fin, id_profesional=reserva["IdProfesional"],
        excluir_id=id_reserva_aislada,
    )
    bloqueantes = [c for c in conflictos if c.bloqueante]
    if bloqueantes:
        raise ConflictoBloqueanteError(bloqueantes)

    campos: dict = dict(HoraInicio=hora_inicio, HoraFin=hora_fin)
    if reserva["EsExtraordinaria"]:
        if not (item_extraordinario or "").strip():
            raise ValueError("Una reserva extraordinaria necesita un ítem a cargar (texto libre).")
        if monto_extraordinario is None:
            raise ValueError("Una reserva extraordinaria necesita un monto a cobrar.")
        campos["ItemExtraordinario"] = item_extraordinario
        campos["MontoExtraordinario"] = monto_extraordinario
    else:
        campos["AplicaRecargo"] = int(bool(aplica_recargo))
    repo.actualizar(id_reserva_aislada, **campos)

    advertencias = [c.mensaje for c in conflictos if not c.bloqueante]
    return advertencias
