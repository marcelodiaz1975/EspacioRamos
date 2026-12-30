"""PDF de liquidación mensual (Etapa 7, sección 4.5), reconstruido sobre un
modelo real ya generado por el sistema previo (no sobre la redacción
original de la sección 4.5 del documento, que quedó desactualizada).

Estructura, de arriba a abajo:
    Título + subtítulo + línea
    Nivel 1: "Detalle reserva {MM/AAAA} - {Tratamiento} {Nombre} {Apellido}"
      Nivel 2: Bloques de horarios regulares reservados
      Nivel 2: Liquidación mensual mes en curso (ítems + subtotal + total)
      Nivel 2: Consultorios y cantidad de horas utilizadas
    Nivel 2: Valores de los consultorios para el período X-Y (por edificio)
    Nivel 2: Esquema de descuentos
    Nivel 2: Recordatorios varios para el profesional
    Nivel 2: Disponibilidad de consultorios al {fecha} (por edificio)
    Nivel 2: Condiciones y normas generales de convivencia...

Es una página única continua (no A4 paginado): se estima una altura
generosa a partir del volumen de datos de este profesional en particular
y, si la estimación se queda corta, simplemente se agrega una página de
continuación del mismo ancho — no es un error, es el mismo comportamiento
que tiene el documento modelo (que también deja margen de sobra al final).

El orden y el cálculo de los montos de la cuenta siguen siendo los de
DC-01 §1.10 (los que ya usa `negocio.liquidaciones`) — categoría B nunca
se liquida, categoría E se consolida en la de su R.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import date, timedelta
from math import ceil

from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from app.negocio.dias import DIAS_SEMANA, fecha_actual, parsear_periodo, primer_dia_mes, ultimo_dia_mes
from app.negocio.feriados import es_feriado_relevante, feriados_relevantes_periodo
from app.negocio.formato import fecha_corta, fecha_larga, hora_fmt, mes_texto, periodo_mm_aaaa
from app.negocio.liquidaciones import Liquidacion, ids_consolidados
from app.negocio.formato import decimales_configurados, decimales_total_liquidacion, formatear_moneda
from app.negocio.pagos import SUBTIPOS_CARGO
from app.negocio.vacaciones import cupo_restante_actual
from app.pdf.estilos import (
    COLOR_NIVEL_1,
    COLOR_ROJO,
    FUENTE,
    FUENTE_NEGRITA,
    FUENTE_NEGRITA_ITALICA,
    construir_sin_saltos,
    encabezado,
    encabezado_espacio,
    estilo_texto,
)
from app.pdf.fotos_pdf import imagenes_de_consultorios, tabla_fotos
from app.pdf.grilla_pdf import altura_estimada_grilla, secciones_disponibilidad
from app.pdf.numeros_en_letras import en_letras_pesos, entero_en_letras
from app.pdf.valores_pdf import (
    bloques_esquema_descuentos,
    condiciones_normas,
    matriz_valores_edificio,
    rango_actualizacion,
)
from app.repositorio.registro import obtener_repositorio


def nombre_archivo_liquidacion(periodo: str, profesional: sqlite3.Row) -> str:
    """#39: sin sufijo de código — "{periodo} - Liquidación {Tratamiento}
    {Nombre} {Apellido}.pdf", pedido explícito de la clienta ("sin el R1
    del código"). No hace falta desambiguar contra otro archivo del
    mismo profesional: cada uno vive en su propia carpeta
    (`Profesionales/{código}`, ver `app.negocio.archivos_generados.
    carpeta_profesional`), así que dos profesionales nunca comparten
    directorio aunque tuvieran el mismo nombre."""
    tratamiento = profesional["Tratamiento"] or ""
    nombre = profesional["NombrePila"] or ""
    apellido = profesional["Apellido"]
    partes = " ".join(p for p in (tratamiento, nombre, apellido) if p)
    return f"{periodo} - Liquidación {partes}.pdf"


def _nombre_completo(profesional: sqlite3.Row) -> str:
    tratamiento = profesional["Tratamiento"] or ""
    nombre = profesional["NombrePila"] or ""
    apellido = profesional["Apellido"]
    return " ".join(p for p in (tratamiento, nombre, apellido) if p)


def _mapa_consultorios(conn: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    filas = conn.execute(
        """
        SELECT c.IdConsultorio, c.NumeroConsultorio, c.Ventana,
               c.ValorHoraRegularActual, c.ValorHoraAisladaActual,
               u.IdUnidad, u.Departamento, e.IdEdificio, e.Nombre AS NombreEdificio,
               e.Domicilio, e.IdLocalidad, loc.Localidad AS DomicilioLocalidad
        FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad
        JOIN Edificio e ON e.IdEdificio = u.IdEdificio
        LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad
        """
    ).fetchall()
    return {f["IdConsultorio"]: f for f in filas}


def _lugar(consultorios: dict, id_consultorio: int, mostrar_edificio: bool = True) -> str:
    """#38: el edificio solo se aclara cuando el PDF referencia más de
    uno — mismo criterio que ya usan Placas y el pie de foto de Oferta
    de consultorios (ver `_items_cuenta`, que calcula `mostrar_edificio`
    una sola vez por documento)."""
    c = consultorios[id_consultorio]
    base = f"consul {c['NumeroConsultorio']} del {c['Departamento']}"
    return f"{base} - {c['NombreEdificio']}" if mostrar_edificio else base


def _ids_consultorio_reservados(conn: sqlite3.Connection, ids: list[int]) -> list[int]:
    placeholders = ", ".join("?" for _ in ids)
    filas = conn.execute(
        f"SELECT DISTINCT IdConsultorio FROM ReservaRegular WHERE IdProfesional IN ({placeholders})", ids,
    ).fetchall()
    return [f["IdConsultorio"] for f in filas]


def _dia_y_fecha(fecha_iso: str) -> tuple[str, str]:
    dia_semana = DIAS_SEMANA[date.fromisoformat(fecha_iso).weekday()]
    return dia_semana, fecha_corta(fecha_iso)


def _sufijo_descripcion(descripcion: str | None) -> str:
    """Pedido de la clienta: la descripción cargada en Fechas especiales
    (ej. "Visita Papal") se agrega al final del ítem de descuento por
    feriado/día no laborable, para distinguir de cuál feriado se trata —
    vacío si no se cargó ninguna."""
    return f" - {descripcion}" if descripcion else ""


# ------------------------------------------------------------------- bloques horarios

def _bloques_horarios(conn: sqlite3.Connection, ids: list[int], primer_dia: str, ultimo_dia: str) -> list[sqlite3.Row]:
    """Bug real reportado por la clienta (caso testigo R17 Méndez): antes
    de `primer_dia`/`ultimo_dia` esta consulta traía TODAS las reservas
    regulares que alguna vez tuvo el profesional, incluidas las ya
    VENCIDAS (`VigenciaFin` anterior al mes de esta liquidación) — el PDF
    de diciembre seguía listando un bloque que terminó el 30/11. Solo
    entran las reservas vigentes dentro del mes liquidado — mismo
    criterio que el resto del sistema usa para "vigente este período"
    (`VigenciaInicio <= ultimo_dia AND (VigenciaFin IS NULL OR
    VigenciaFin >= primer_dia)`)."""
    placeholders = ", ".join("?" for _ in ids)
    filas = conn.execute(
        f"""
        SELECT rr.DiaSemana, rr.HoraInicio, rr.HoraFin, rr.VigenciaInicio, rr.VigenciaFin,
               c.NumeroConsultorio, u.Departamento, e.Nombre AS NombreEdificio, e.IdEdificio,
               e.Domicilio, e.IdLocalidad, loc.Localidad AS DomicilioLocalidad
        FROM ReservaRegular rr
        JOIN Consultorio c ON c.IdConsultorio = rr.IdConsultorio
        JOIN Unidad u ON u.IdUnidad = c.IdUnidad
        JOIN Edificio e ON e.IdEdificio = u.IdEdificio
        LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad
        WHERE rr.IdProfesional IN ({placeholders})
          AND rr.VigenciaInicio <= ? AND (rr.VigenciaFin IS NULL OR rr.VigenciaFin >= ?)
        """,
        (*ids, ultimo_dia, primer_dia),
    ).fetchall()
    return sorted(
        filas,
        key=lambda f: (f["NombreEdificio"], DIAS_SEMANA.index(f["DiaSemana"]), f["HoraInicio"]),
    )


def _direccion_edificio(info: sqlite3.Row) -> str:
    partes = [p for p in (info["Domicilio"], info["DomicilioLocalidad"]) if p]
    return ", ".join(partes)


def _notas_direcciones_edificios(edificios: dict[int, sqlite3.Row]) -> list:
    """Aclaración con asterisco de a qué domicilio corresponde cada
    edificio mencionado en la tabla de bloques horarios, ej: "* Edificio
    Ramos 1: Corresponde a Av. Rivadavia 13876, Ramos Mejía."."""
    style = estilo_texto(8)
    story = []
    for info in edificios.values():
        direccion = _direccion_edificio(info)
        if direccion:
            story.append(Paragraph(f"* Edificio {info['NombreEdificio']}: Corresponde a {direccion}.", style))
    return story


def _edificios_para_valores(conn: sqlite3.Connection, edificios_reservados: dict[int, sqlite3.Row]) -> list[sqlite3.Row]:
    """La sección "Valores de los consultorios" lista todos los edificios
    de la(s) localidad(es) donde el profesional reserva, no solo los
    edificios donde reserva puntualmente — si algún día llega a reservar
    en otro edificio de esa misma localidad, ya tiene sus valores a mano.
    Los edificios sin localidad cargada no se pueden agrupar por
    localidad, así que solo entran si el profesional reserva ahí."""
    ids_localidad = {info["IdLocalidad"] for info in edificios_reservados.values() if info["IdLocalidad"]}
    resultado = {id_ed: info for id_ed, info in edificios_reservados.items()}
    if ids_localidad:
        placeholders = ", ".join("?" for _ in ids_localidad)
        filas = conn.execute(
            f"SELECT e.IdEdificio, e.Nombre AS NombreEdificio, e.Domicilio, e.IdLocalidad, "
            f"loc.Localidad AS DomicilioLocalidad FROM Edificio e "
            f"LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad "
            f"WHERE e.IdLocalidad IN ({placeholders})",
            list(ids_localidad),
        ).fetchall()
        for f in filas:
            resultado.setdefault(f["IdEdificio"], f)
    return sorted(resultado.values(), key=lambda info: info["NombreEdificio"])


def _tabla_bloques_horarios(bloques: list[sqlite3.Row], ancho: float, ocultar_hora_liberacion: bool = False) -> Table:
    filas = [["Edificio", "Día", "Hora inicio", "Hora liberación", "Unidad", "Consultorio", "Vigencia desde", "Vigencia hasta"]]
    for b in bloques:
        # Pedido explícito de la clienta ("por defecto que se vea la hora
        # real, si pongo el check activo esa diferencia a aplicar en el
        # PDF"): el PDF es siempre de UN solo profesional (el titular de
        # la liquidación), así que un único flag alcanza para todos los
        # bloques de esta tabla (ver `Profesional.OcultarHoraLiberacionPdf`).
        texto_hora_liberacion = "-" if ocultar_hora_liberacion else hora_fmt(b["HoraFin"])
        filas.append([
            b["NombreEdificio"], b["DiaSemana"], hora_fmt(b["HoraInicio"]), texto_hora_liberacion,
            b["Departamento"], str(b["NumeroConsultorio"]),
            fecha_larga(b["VigenciaInicio"]), fecha_larga(b["VigenciaFin"]),
        ])
    anchos = [ancho * p for p in (0.14, 0.11, 0.11, 0.13, 0.13, 0.11, 0.135, 0.135)]
    tabla = Table(filas, colWidths=anchos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), FUENTE_NEGRITA), ("FONTNAME", (0, 1), (-1, -1), FUENTE),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("GRID", (0, 0), (-1, -1), 0.6, "#000000"),
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_NIVEL_1), ("TEXTCOLOR", (0, 0), (-1, 0), "#FFFFFF"),
    ]))
    return tabla


# ---------------------------------------------------------------- ítems de la cuenta

def _texto_horas_agregadas(consultorios: dict, h, mostrar_edificio: bool = True) -> str:
    return (
        f"Horas regulares agregadas a partir del {h.dia_semana.lower()} {fecha_corta(h.vigencia_inicio)} "
        f"de {hora_fmt(h.hora_inicio)[:-2]} a {hora_fmt(h.hora_fin)} "
        f"{_lugar(consultorios, h.id_consultorio, mostrar_edificio)}"
    )


def _texto_feriado_trabajado_actual(consultorios: dict, item, tipo: str, mostrar_edificio: bool = True) -> str:
    concepto = "feriado" if tipo == "Feriado nacional" else "día no laborable"
    return (
        f"Importe con descuento incluido por {concepto} del {fecha_corta(item.fecha)} "
        f"de {hora_fmt(item.hora_inicio)[:-2]} a {hora_fmt(item.hora_fin)} "
        f"{_lugar(consultorios, item.id_consultorio, mostrar_edificio)}"
    )


def _texto_feriado_trabajado_anterior(consultorios: dict, item, mes_ant_texto: str, mostrar_edificio: bool = True) -> str:
    dia_semana = DIAS_SEMANA[date.fromisoformat(item.fecha).weekday()]
    return (
        f"Feriado trabajado en {mes_ant_texto}: {dia_semana.lower()} {fecha_corta(item.fecha)} "
        f"de {hora_fmt(item.hora_inicio)[:-2]} a {hora_fmt(item.hora_fin)} "
        f"{_lugar(consultorios, item.id_consultorio, mostrar_edificio)}"
    )


def _texto_aislada(
    conn: sqlite3.Connection, consultorios: dict, item, verbo: str, mes_texto_opt: str | None,
    mostrar_edificio: bool = True,
) -> str:
    dia_semana = DIAS_SEMANA[date.fromisoformat(item.fecha).weekday()]
    # Una Reserva extraordinaria (#38, segunda vuelta) no es una hora
    # cobrada por tarifa — se describe con su propio ítem de texto libre
    # en vez de "Hora aislada trabajada/a trabajar", que sería engañoso.
    # Pedido explícito de la clienta: "Horas aisladas" en plural cuando
    # el bloque dura más de una hora (ej. "de 9 a 11hs"), en vez de
    # "Hora aislada" fijo sin importar la duración real del bloque.
    palabra = "Horas aisladas" if (item.hora_fin - item.hora_inicio) > 1 else "Hora aislada"
    # Bug real reportado por la clienta: con `palabra` en plural
    # ("Horas aisladas") el verbo quedaba fijo en singular
    # ("trabajada"), dando "Horas aisladas trabajada en..." — concuerda
    # el número del verbo con el de `palabra` ("a trabajar" es
    # invariante, no hace falta tocarlo).
    if palabra == "Horas aisladas" and verbo == "trabajada":
        verbo = "trabajadas"
    concepto = getattr(item, "item_extraordinario", None) or f"{palabra} {verbo}"
    # Pedido explícito de la clienta: cuando la aislada cae en un día
    # feriado/no laborable (la única alternativa que tiene el sistema
    # hoy para cargar un "feriado trabajado" de verdad, ver CLAUDE.md
    # "Panel de control: ... bug real — aisladas cargadas en fecha de
    # feriado"), el texto lo aclara en vez de solo decir en qué mes
    # cae — la fecha exacta sigue apareciendo más abajo en la misma
    # línea, así que no hace falta repetir también el nombre del mes.
    if es_feriado_relevante(conn, item.fecha):
        prefijo = f"{concepto} en feriado del {fecha_corta(item.fecha)}: "
    elif mes_texto_opt:
        prefijo = f"{concepto} en {mes_texto_opt}: "
    else:
        prefijo = f"{concepto}: "
    return (
        f"{prefijo}{dia_semana.lower()} {fecha_corta(item.fecha)} "
        f"de {hora_fmt(item.hora_inicio)[:-2]} a {hora_fmt(item.hora_fin)} "
        f"{_lugar(consultorios, item.id_consultorio, mostrar_edificio)}"
    )


def _items_cuenta(
    conn: sqlite3.Connection, liquidacion: Liquidacion, consultorios: dict, tipos_feriado_actual: dict[str, str],
    mes_actual_texto: str, mes_anterior_texto: str, mostrar_edificio: bool = True,
) -> list[tuple[str, float, bool]]:
    """(concepto, importe, es_subtotal) — DC-01 §1.10, con la redacción del
    modelo real: sin prefijos de categoría genéricos para cargos
    especiales (se muestra el Concepto tal cual se cargó). Dentro de
    cargos especiales, se agrupa por Subtipo (#42: Depósito de llave →
    Ajuste → Bonificación → Ítem libre, el mismo orden de `SUBTIPOS_CARGO`)
    en vez de aparecer intercalados por orden de carga — mismo criterio de
    separación que ya usa el Mensaje 1 de WhatsApp (`mensajes.py`).
    `mostrar_edificio` (#38) decide si las líneas de
    horas agregadas/feriados trabajados/aisladas aclaran el edificio —
    `generar_pdf_liquidacion` lo calcula una sola vez por documento
    (True si el profesional tiene lugares en más de un edificio, mismo
    criterio que ya usan Placas y el pie de foto de Oferta de
    consultorios). Los ítems de `descuento_licencias` deben traer ya
    colgado `.nombre_tipo` (ver `generar_pdf_liquidacion`, que lo resuelve
    una sola vez)."""
    items: list[tuple[str, float, bool]] = []
    tramos = liquidacion.tramos
    multi_tramo = len(tramos) > 1
    if multi_tramo:
        # DC-01 §1.2/§1.10: si cambiaron las horas semanales (y por lo tanto
        # el % de descuento) a mitad de mes, se desglosan todos los brutos
        # primero y todos los descuentos después — no intercalados — para
        # que el profesional vea claro qué corresponde a cada tramo.
        for i, t in enumerate(tramos, start=1):
            desde, hasta = fecha_corta(t.fecha_desde), fecha_corta(t.fecha_hasta)
            items.append((f"Importe bruto tramo {i} ({desde} al {hasta})", t.bruto, False))
        for i, t in enumerate(tramos, start=1):
            desde, hasta = fecha_corta(t.fecha_desde), fecha_corta(t.fecha_hasta)
            concepto_desc = (
                f"Descuento ({t.descuento_pct:g}%) por cantidad de horas semanales reservadas "
                f"({t.horas_semanales:g}hs) tramo {i} ({desde} al {hasta})"
            )
            items.append((concepto_desc, -(t.bruto - t.subtotal), False))
    else:
        items.append((f"Importe bruto correspondiente a la reserva regular de {mes_actual_texto}", liquidacion.bruto, False))
        concepto_desc = (
            f"Descuento ({liquidacion.descuento_horas_pct:g}%) por cantidad de horas semanales "
            f"reservadas ({liquidacion.horas_semanales:g}hs)"
        )
        items.append((concepto_desc, -(liquidacion.bruto - liquidacion.subtotal_reserva), False))
    items.append((f"Subtotal por reserva para el mes de {mes_actual_texto}", liquidacion.subtotal_reserva, True))
    if liquidacion.saldo_anterior > 0:
        concepto_saldo = "Saldo pendiente de la liquidación anterior"
    elif liquidacion.saldo_anterior < 0:
        # #34: "del profesional" de más — redundante, es obviamente a
        # favor del profesional si es SU liquidación (mismo texto, sin
        # esa aclaración, que ya usa el Mensaje de texto equivalente,
        # `mensajes.py` "Saldo a favor mes anterior").
        concepto_saldo = "Saldo a favor de la liquidación anterior"
    else:
        concepto_saldo = "Saldo de la liquidación anterior"
    items.append((concepto_saldo, liquidacion.saldo_anterior, False))
    if liquidacion.reversion_descuento:
        items.append((
            "Reversión del descuento por arrastrar saldos del período anterior",
            liquidacion.reversion_descuento, False,
        ))

    # Pedido explícito de la clienta ("no importa si es aislada o
    # feriado, todo lo que tenga fecha que se ordene por fecha en el
    # archivo"): un solo listado cronológico para TODO lo que tiene un
    # día puntual del período, sin importar el tipo — descuentos por
    # feriado/día no laborable (actual + pendientes del mes anterior),
    # feriados trabajados (actual + mes anterior) y horas aisladas
    # (actual + mes anterior) — en vez de bloques separados por tipo que
    # antes podían salir desordenados entre sí (ej. una aislada del 2/11
    # tiene que ir arriba de un feriado del 10/2 del período siguiente).
    # Alcance acordado explícitamente con la clienta: vacaciones/
    # licencias (un RANGO de fechas, no un día puntual) y horas
    # regulares agregadas (vigencia desde una fecha) quedan en sus
    # bloques de siempre, más abajo — no entran en este único listado.
    eventos_con_fecha: list[tuple[str, str, float]] = []
    for f in [*liquidacion.descuentos_feriados, *liquidacion.descuentos_no_laborables]:
        dia_semana, fecha = _dia_y_fecha(f.fecha)
        etiqueta = "feriado" if f.tipo == "Feriado nacional" else "día no laborable"
        eventos_con_fecha.append((
            f.fecha, f"Descuento por {etiqueta} - {dia_semana} {fecha}{_sufijo_descripcion(f.descripcion)}", -f.monto,
        ))
    for f in liquidacion.feriados_pendientes:
        dia_semana, fecha = _dia_y_fecha(f.fecha)
        # #35: mismo prefijo que el feriado del mes en curso ("Descuento
        # por feriado..."), con la aclaración de que es de un período ya
        # cerrado entre paréntesis, en vez de una redacción distinta
        # ("Descuento feriado pendiente...") para el mismo concepto.
        eventos_con_fecha.append((
            f.fecha,
            f"Descuento por feriado (mes anterior) - {dia_semana} {fecha}{_sufijo_descripcion(f.descripcion)}",
            -f.monto,
        ))
    for item in liquidacion.feriados_trabajados_mes_anterior:
        eventos_con_fecha.append((
            item.fecha, _texto_feriado_trabajado_anterior(consultorios, item, mes_anterior_texto, mostrar_edificio),
            item.monto,
        ))
    for item in liquidacion.feriados_trabajados_mes_en_curso:
        tipo = tipos_feriado_actual.get(item.fecha, "Feriado nacional")
        eventos_con_fecha.append((
            item.fecha, _texto_feriado_trabajado_actual(consultorios, item, tipo, mostrar_edificio), item.monto,
        ))
    for item in liquidacion.aisladas_mes_anterior:
        eventos_con_fecha.append((
            item.fecha,
            _texto_aislada(conn, consultorios, item, "trabajada", mes_anterior_texto, mostrar_edificio),
            item.monto,
        ))
    for item in liquidacion.aisladas_mes_en_curso:
        eventos_con_fecha.append((
            item.fecha,
            _texto_aislada(conn, consultorios, item, "a trabajar", mes_actual_texto, mostrar_edificio),
            item.monto,
        ))
    # `sorted` es estable: entre eventos de la misma fecha exacta
    # conserva el orden de carga arriba (feriado/no laborable primero,
    # después feriado trabajado, después aislada), igual que ya hacía el
    # `sorted` anterior entre feriados nacionales y no laborables.
    for _fecha, texto, monto in sorted(eventos_con_fecha, key=lambda e: e[0]):
        items.append((texto, monto, False))

    for v in liquidacion.descuento_vacaciones:
        d1, f1 = _dia_y_fecha(v.fecha_desde)
        d2, f2 = _dia_y_fecha(v.fecha_hasta)
        items.append((
            f"Descuento del cupo disponible por vacaciones desde el {d1.lower()} {f1} hasta el {d2.lower()} {f2} inclusive",
            -v.monto, False,
        ))
    for lic in liquidacion.descuento_licencias:
        d1, f1 = _dia_y_fecha(lic.fecha_desde)
        d2, f2 = _dia_y_fecha(lic.fecha_hasta)
        items.append((
            f"Descuento por {lic.nombre_tipo.lower()} desde el {d1.lower()} {f1} hasta el {d2.lower()} {f2} inclusive",
            -lic.monto, False,
        ))

    for h in liquidacion.horas_regulares_agregadas:
        items.append((_texto_horas_agregadas(consultorios, h, mostrar_edificio), h.monto, False))
    if liquidacion.ajuste_saldo_atrasado:
        items.append(("Ajuste por saldo atrasado", liquidacion.ajuste_saldo_atrasado, False))
    # #42: por Subtipo, en el orden fijo de SUBTIPOS_CARGO — mismo criterio
    # de separación que ya usa el Mensaje 1 de WhatsApp (mensajes.py).
    for subtipo in SUBTIPOS_CARGO:
        for c in liquidacion.cargos_especiales:
            if c["Subtipo"] != subtipo:
                continue
            items.append((c["Concepto"], c["Monto"], False))
    for c in liquidacion.cuotas_plan:
        # #37: "Cuota 3/12 del plan de pagos" en vez de "Cuota 3..." a
        # secas — CantidadCuotas se suma a esta consulta en `liquidaciones.
        # calcular_liquidacion`.
        items.append((f"Cuota {c['NumeroCuota']}/{c['CantidadCuotas']} del plan de pagos", c["Monto"], False))
    if liquidacion.ajuste_redondeo:
        # Configuracion.DecimalesTotalLiquidacion = 0 (ver Liquidacion.
        # ajuste_redondeo): los centavos exactos, a favor o en contra, que
        # hicieron falta para que el total termine en un peso entero.
        items.append(("Redondeo", liquidacion.ajuste_redondeo, False))
    items.append((f"Liquidación a abonar por el profesional en el mes de {mes_actual_texto}", liquidacion.total, True))
    return items


def _tabla_items(items: list[tuple[str, float, bool]], ancho: float, decimales: int) -> list:
    """Filas simples (sin grilla, como el modelo real) para los ítems, y
    una caja con borde para cada fila marcada `es_subtotal` (el subtotal
    intermedio y el total final)."""
    story = []
    filas_simples: list[tuple[str, float]] = []
    for concepto, importe, es_subtotal in items[:-1]:
        if es_subtotal:
            if filas_simples:
                story.append(_tabla_plana(filas_simples, ancho, decimales))
                filas_simples = []
            story.append(_caja_subtotal(concepto, importe, ancho, decimales))
        else:
            filas_simples.append((concepto, importe))
    if filas_simples:
        story.append(_tabla_plana(filas_simples, ancho, decimales))

    concepto_total, importe_total, _ = items[-1]
    story.append(_caja_total(concepto_total, importe_total, ancho, decimales))
    return story


def _tabla_plana(filas: list[tuple[str, float]], ancho: float, decimales: int) -> Table:
    datos = [[concepto, formatear_moneda(importe, decimales)] for concepto, importe in filas]
    tabla = Table(datos, colWidths=[ancho * 0.78, ancho * 0.22])
    estilo = [
        ("FONTNAME", (0, 0), (-1, -1), FUENTE), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for i, (_, importe) in enumerate(filas):
        if importe < 0:
            estilo.append(("TEXTCOLOR", (1, i), (1, i), COLOR_ROJO))
    tabla.setStyle(TableStyle(estilo))
    return tabla


def _caja_subtotal(concepto: str, importe: float, ancho: float, decimales: int) -> Table:
    tabla = Table([[concepto, formatear_moneda(importe, decimales)]], colWidths=[ancho * 0.78, ancho * 0.22])
    tabla.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FUENTE_NEGRITA), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"), ("BOX", (0, 0), (-1, -1), 1, "#000000"),
        ("BACKGROUND", (0, 0), (-1, -1), "#EEEEEE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return tabla


def _caja_total(concepto: str, importe: float, ancho: float, decimales: int) -> Table:
    style_letras = estilo_texto(8, alignment=TA_RIGHT)
    letras = Paragraph(en_letras_pesos(importe), style_letras)
    tabla = Table(
        [[concepto, formatear_moneda(importe, decimales)], ["", letras]],
        colWidths=[ancho * 0.55, ancho * 0.45],
    )
    tabla.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, 1), FUENTE_NEGRITA), ("FONTSIZE", (0, 0), (0, 1), 10),
        ("FONTNAME", (1, 0), (1, 0), FUENTE_NEGRITA_ITALICA), ("FONTSIZE", (1, 0), (1, 0), 12),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        # El concepto ancla arriba (fila del importe): si el texto en
        # letras se envuelve en más de una línea, la fila de abajo crece
        # sola sin arrastrar el concepto hacia el medio de las dos líneas.
        ("VALIGN", (0, 0), (0, 1), "TOP"), ("VALIGN", (1, 0), (1, 1), "TOP"),
        ("SPAN", (0, 0), (0, 1)), ("BOX", (0, 0), (-1, -1), 1.2, "#000000"),
        ("BACKGROUND", (0, 0), (-1, -1), "#EEEEEE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return tabla


# --------------------------------------------------------- consultorios y horas

def _consultorios_y_horas(
    conn: sqlite3.Connection, ids: list[int], primer_dia: str, ultimo_dia: str,
    consultorios: dict, descuento_pct: float,
) -> list[dict]:
    placeholders = ", ".join("?" for _ in ids)
    acumulado: dict[int, float] = {}
    dia = date.fromisoformat(primer_dia)
    fin = date.fromisoformat(ultimo_dia)
    while dia <= fin:
        filas = conn.execute(
            f"""
            SELECT rr.IdConsultorio, rr.HoraInicio, rr.HoraFin
            FROM ReservaRegular rr
            WHERE rr.IdProfesional IN ({placeholders}) AND rr.DiaSemana = ?
              AND rr.VigenciaInicio <= ? AND (rr.VigenciaFin IS NULL OR rr.VigenciaFin >= ?)
            """,
            (*ids, DIAS_SEMANA[dia.weekday()], dia.isoformat(), dia.isoformat()),
        ).fetchall()
        for f in filas:
            acumulado[f["IdConsultorio"]] = acumulado.get(f["IdConsultorio"], 0.0) + (f["HoraFin"] - f["HoraInicio"])
        dia += timedelta(days=1)

    filas_resultado = []
    for id_consultorio, horas in acumulado.items():
        c = consultorios[id_consultorio]
        valor_regular = c["ValorHoraRegularActual"]
        valor_con_descuento = valor_regular * (1 - descuento_pct / 100)
        filas_resultado.append({
            "edificio": c["NombreEdificio"], "unidad": c["Departamento"], "consultorio": c["NumeroConsultorio"],
            "valor_regular": valor_regular, "desc_pct": descuento_pct, "valor_con_descuento": valor_con_descuento,
            "horas": horas,
        })
    filas_resultado.sort(key=lambda f: (f["edificio"], f["consultorio"]))
    return filas_resultado


def _tabla_consultorios_y_horas(filas_datos: list[dict], ancho: float, decimales: int) -> Table:
    filas = [["Edificio", "Unidad", "Consul.", "Valor regular", "Desc.", "Valor con descuento", "Horas mensuales"]]
    for f in filas_datos:
        filas.append([
            f["edificio"], f["unidad"], str(f["consultorio"]), formatear_moneda(f["valor_regular"], decimales),
            f"{f['desc_pct']:g}%", formatear_moneda(f["valor_con_descuento"], decimales), f"{f['horas']:g}",
        ])

    # "Valor regular" y "Valor con descuento" van al mismo ancho — el que
    # necesite el título más largo de los dos para no cortarse — sacando
    # la diferencia de "Horas mensuales" en vez de fracciones fijas, así
    # el ajuste sigue siendo válido si cambia cualquiera de los dos textos.
    padding = 12  # LEFT+RIGHTPADDING por defecto de reportlab (6pt c/u)
    ancho_valor_regular = ancho * 0.15
    ancho_valor_descuento = ancho * 0.17
    ancho_horas = ancho * 0.21
    minimo_valor = max(
        stringWidth("Valor regular", FUENTE_NEGRITA, 8),
        stringWidth("Valor con descuento", FUENTE_NEGRITA, 8),
    ) + padding
    ancho_columna_valor = max(ancho_valor_regular, ancho_valor_descuento, minimo_valor)
    delta = (ancho_columna_valor - ancho_valor_regular) + (ancho_columna_valor - ancho_valor_descuento)
    minimo_horas = stringWidth("Horas mensuales", FUENTE_NEGRITA, 8) + padding
    ancho_horas = max(ancho_horas - delta, minimo_horas)

    anchos = [ancho * 0.17, ancho * 0.14, ancho * 0.08, ancho_columna_valor, ancho * 0.08, ancho_columna_valor, ancho_horas]
    tabla = Table(filas, colWidths=anchos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), FUENTE_NEGRITA), ("FONTNAME", (0, 1), (-1, -1), FUENTE),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"), ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
        ("ALIGN", (2, 1), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, "#000000"), ("BACKGROUND", (0, 0), (-1, 0), COLOR_NIVEL_1),
        ("TEXTCOLOR", (0, 0), (-1, 0), "#FFFFFF"),
    ]))
    return tabla


# ------------------------------------------------------------------- recordatorios

def _recordatorios(
    conn: sqlite3.Connection, ids: list[int], ajuste_pct: float, tolerancia: float, decimales: int,
    primer_dia: str, ultimo_dia: str,
) -> list:
    """Pedido explícito de la clienta: el recordatorio de posición de
    placas solo tiene que listar las unidades donde el profesional tiene
    horas REGULARES ACTIVAS (vigentes dentro del mes de esta liquidación)
    o una reserva AISLADA tomada en ESE MISMO MES (`primer_dia`/
    `ultimo_dia`, no meses anteriores que se detallan en el cuerpo por
    arrastre) — es un recordatorio de "dónde puede necesitar la placa
    este mes", no un listado de todas sus placas activas en el sistema.
    """
    placeholders = ", ".join("?" for _ in ids)
    unidades_con_actividad = {
        fila["IdUnidad"]
        for fila in conn.execute(
            f"""
            SELECT DISTINCT c.IdUnidad
            FROM ReservaRegular rr JOIN Consultorio c ON c.IdConsultorio = rr.IdConsultorio
            WHERE rr.IdProfesional IN ({placeholders})
              AND rr.VigenciaInicio <= ? AND (rr.VigenciaFin IS NULL OR rr.VigenciaFin >= ?)
            """,
            (*ids, ultimo_dia, primer_dia),
        ).fetchall()
    } | {
        fila["IdUnidad"]
        for fila in conn.execute(
            f"""
            SELECT DISTINCT c.IdUnidad
            FROM ReservaAislada ra JOIN Consultorio c ON c.IdConsultorio = ra.IdConsultorio
            WHERE ra.IdProfesional IN ({placeholders}) AND ra.Estado = 'Confirmada'
              AND ra.Fecha BETWEEN ? AND ?
            """,
            (*ids, primer_dia, ultimo_dia),
        ).fetchall()
    }
    placas = conn.execute(
        f"""
        SELECT p.PosicionTablero, p.IdUnidad, u.Departamento, e.Nombre AS NombreEdificio
        FROM Placa p JOIN Unidad u ON u.IdUnidad = p.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio
        WHERE p.IdProfesional IN ({placeholders}) AND p.Activo = 1
        """,
        ids,
    ).fetchall()
    style = estilo_texto(8)
    story = []
    for p in placas:
        if p["IdUnidad"] not in unidades_con_actividad:
            continue
        story.append(Paragraph(
            f"* Placa para los timbres en la unidad del {p['Departamento']} del edificio "
            f"{p['NombreEdificio']} en la posición {p['PosicionTablero']} del tablero", style,
        ))
    story.append(Paragraph(
        f"* El importe máximo de tolerancia que puede quedar pendiente de un mes a otro es de "
        f"{formatear_moneda(tolerancia, decimales)}.", style,
    ))
    story.append(Paragraph(
        f"* Excediendo ese tope no se aplican los descuentos por cantidad de horas semanales "
        f"reservadas y los saldos pendientes reciben un ajuste del {ajuste_pct:g}% para mantener "
        f"los mismos actualizados.", style,
    ))
    story.append(Paragraph(
        "* Por inconvenientes en completar el pago dentro del mes liquidado comunicarse con el "
        "administrador para arreglar un plazo extendido antes del comienzo del nuevo mes.", style,
    ))
    return story


def _cupo_vacaciones(conn: sqlite3.Connection, id_profesional: int) -> list:
    """Nivel 2 "Cupo anual por vacaciones", pedido explícito de la
    clienta: cupo reconocido (Configuracion.SemanasVacacionesMaximasPorAnio,
    en letras) y los dos porcentajes EN VIVO del profesional (mismo
    cálculo que ya usa la pantalla de Vacaciones, `cupo_restante_actual`)
    — para el año calendario en el que se genera este PDF (`fecha_actual`,
    no el período que cubre la liquidación: para cuando el profesional
    recibe el archivo, el cupo que le importa es el del año en curso, no
    el del mes ya cerrado que se está liquidando). El llamador se ocupa
    de no incluir esta sección si el profesional tiene tildado "Ocultar
    condiciones de Vacaciones/Licencias en el PDF" — se relaciona
    directamente con el punto 3 (VACACIONES) de Condiciones y normas."""
    style = estilo_texto(8)
    cfg = conn.execute(
        "SELECT SemanasVacacionesMaximasPorAnio FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    semanas = int(cfg["SemanasVacacionesMaximasPorAnio"]) if cfg else 2
    cantidad = "una" if semanas == 1 else entero_en_letras(semanas)
    texto_semanas = f"{cantidad} semana{'' if semanas == 1 else 's'} por año calendario"
    texto_semanas = texto_semanas[0].upper() + texto_semanas[1:]

    anio = fecha_actual(conn).year
    restante_pct = cupo_restante_actual(conn, id_profesional, date(anio, 1, 1).isoformat())
    consumido_pct = 100 - restante_pct

    return [
        Paragraph(f"* Cupo actual reconocido en concepto de vacaciones: {texto_semanas}.", style),
        Paragraph(f"* Porcentaje del cupo utilizado dentro del período {anio}: {consumido_pct:g}%.", style),
        Paragraph(f"* Porcentaje del cupo disponible para el resto del período {anio}: {restante_pct:g}%.", style),
        Paragraph(
            "* Por cualquier duda acerca de este punto leer el punto 3) de las condiciones "
            "detalladas al final de este archivo.", style,
        ),
    ]


# --------------------------------------------------------------------------- altura

def _altura_estimada(
    n_bloques: int, n_items: int, n_consultorios: int, n_edificios_valores: int,
    n_tramos_descuento: int, n_recordatorios: int, altura_disponibilidad: float,
    n_condiciones: int, n_notas_direccion: int = 0, n_fotos: int = 0,
    incluye_cupo_vacaciones: bool = False,
) -> float:
    altura = 4 * cm  # logo/nombre + línea
    altura += 1.5 * cm + max(n_bloques, 1) * 0.55 * cm + n_notas_direccion * 0.4 * cm  # bloques horarios + notas
    altura += 1.5 * cm + n_items * 0.55 * cm + 3 * cm  # ítems + subtotal + total
    altura += 1.5 * cm + max(n_consultorios, 1) * 0.5 * cm + 1 * cm  # consultorios y horas
    altura += 1.5 * cm + n_edificios_valores * 3 * cm  # valores vigentes
    altura += 1.5 * cm + ceil(n_tramos_descuento / 9) * 1.4 * cm  # esquema descuentos
    altura += 1.5 * cm + max(n_recordatorios, 1) * 0.45 * cm  # recordatorios
    if incluye_cupo_vacaciones:
        altura += 1.5 * cm + 4 * 0.45 * cm  # cupo anual por vacaciones (4 ítems fijos)
    altura += altura_disponibilidad  # disponibilidad (grilla, o girada si supera el umbral)
    altura += 1.5 * cm + ceil(max(n_fotos, 1) / 2) * 6.8 * cm  # fotos
    altura += 1.5 * cm + n_condiciones * 1.3 * cm  # condiciones
    return altura * 1.15


# ------------------------------------------------------------------------------ main

def generar_pdf_liquidacion(conn: sqlite3.Connection, liquidacion: Liquidacion, directorio: str) -> str:
    """Genera el PDF de liquidación mensual y devuelve la ruta completa del
    archivo creado (`directorio` debe existir)."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(liquidacion.id_profesional)
    cfg = conn.execute("SELECT * FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    decimales = decimales_configurados(conn)
    if decimales_total_liquidacion(conn) == 0:
        # Con el redondeo del total activo, los ítems de la cuenta siguen
        # mostrándose con centavos (pedido explícito de la clienta) aunque
        # CantidadDecimales esté en 0 para el resto del sistema — solo el
        # total, ya forzado a entero por `ajuste_redondeo`, se ve afectado.
        decimales = 2

    ids = ids_consolidados(conn, liquidacion.id_profesional)
    anio, mes = parsear_periodo(liquidacion.periodo)
    anio_ant, mes_ant = parsear_periodo(f"{anio - 1:04d}-12" if mes == 1 else f"{anio:04d}-{mes - 1:02d}")
    primer_dia = primer_dia_mes(anio, mes).isoformat()
    ultimo_dia = ultimo_dia_mes(anio, mes).isoformat()
    consultorios = _mapa_consultorios(conn)

    # Resolver los nombres de TipoLicencia una sola vez, no en cada ítem.
    repo_tipo_lic = obtener_repositorio(conn, "TipoLicencia")
    for lic in liquidacion.descuento_licencias:
        tipo = repo_tipo_lic.obtener(lic.id_tipo_licencia)
        lic.nombre_tipo = tipo["Nombre"] if tipo else "licencia"

    tipos_feriado_actual = {f["Fecha"]: f["Tipo"] for f in feriados_relevantes_periodo(conn, anio, mes)}
    mes_actual_texto = mes_texto(mes)
    mes_anterior_texto = mes_texto(mes_ant)

    bloques = _bloques_horarios(conn, ids, primer_dia, ultimo_dia)
    edificios_bloques: dict[int, sqlite3.Row] = {}
    for b in bloques:
        edificios_bloques.setdefault(b["IdEdificio"], b)

    # #38: el edificio solo se aclara en las líneas de horas agregadas/
    # feriados trabajados/aisladas cuando este documento en conjunto
    # referencia más de uno — mismo criterio que ya usan Placas y el pie
    # de foto de Oferta de consultorios, trasladado acá. Se junta el
    # edificio de las reservas regulares (`edificios_bloques`, ya
    # calculado arriba) con el de cada ítem puntual, no solo el primero:
    # una aislada en un edificio distinto del habitual también cuenta.
    ids_edificio_lugares = set(edificios_bloques.keys())
    for h in liquidacion.horas_regulares_agregadas:
        ids_edificio_lugares.add(consultorios[h.id_consultorio]["IdEdificio"])
    for item in (
        *liquidacion.feriados_trabajados_mes_anterior, *liquidacion.feriados_trabajados_mes_en_curso,
        *liquidacion.aisladas_mes_anterior, *liquidacion.aisladas_mes_en_curso,
    ):
        ids_edificio_lugares.add(consultorios[item.id_consultorio]["IdEdificio"])
    mostrar_edificio = len(ids_edificio_lugares) > 1

    items = _items_cuenta(
        conn, liquidacion, consultorios, tipos_feriado_actual, mes_actual_texto, mes_anterior_texto,
        mostrar_edificio,
    )
    # El "valor con descuento" de cada consultorio es un valor final "en
    # vivo" (igual que feriados trabajados u horas agregadas): si se pierde
    # el descuento por saldo atrasado, va sin descuento — a diferencia del
    # bruto, acá no hay una línea de reversión que lo compense.
    descuento_pct_valores = 0.0 if liquidacion.pierde_descuento_horas else liquidacion.descuento_horas_pct
    filas_consultorios = _consultorios_y_horas(
        conn, ids, primer_dia, ultimo_dia, consultorios, descuento_pct_valores
    )

    imagenes = imagenes_de_consultorios(conn, _ids_consultorio_reservados(conn, ids))

    n_tramos_descuento = conn.execute("SELECT COUNT(*) FROM EsquemaDescuentos WHERE Activo = 1").fetchone()[0]
    n_condiciones = conn.execute("SELECT COUNT(*) FROM CondicionNorma WHERE Activo = 1").fetchone()[0]
    altura_disponibilidad = altura_estimada_grilla(conn, list(edificios_bloques.keys()) or None)
    n_notas_direccion = sum(1 for info in edificios_bloques.values() if _direccion_edificio(info))
    edificios_valores = _edificios_para_valores(conn, edificios_bloques)

    altura = _altura_estimada(
        n_bloques=len(bloques), n_items=len(items), n_consultorios=len(filas_consultorios),
        n_edificios_valores=len(edificios_valores), n_tramos_descuento=n_tramos_descuento,
        n_recordatorios=3, altura_disponibilidad=altura_disponibilidad,
        n_condiciones=n_condiciones, n_notas_direccion=n_notas_direccion, n_fotos=len(imagenes),
        incluye_cupo_vacaciones=not profesional["OcultarCondicionesVacacionesLicenciasPdf"],
    )

    fecha_titulo = fecha_larga(fecha_actual(conn).isoformat()).replace("/", "-")
    desde, hasta = rango_actualizacion(conn, liquidacion.periodo)

    def _construir_story(ancho: float) -> list:
        # Los flowables (Paragraph/Table) no se pueden reusar entre
        # distintos `doc.build()` — si `construir_sin_saltos` reintenta con
        # más alto, este closure se vuelve a llamar entero, así que todo
        # (incluidas las condiciones) se arma de cero acá adentro.
        condiciones_flowables = condiciones_normas(
            conn, excluir_vacaciones_licencias=bool(profesional["OcultarCondicionesVacacionesLicenciasPdf"]),
        )
        story = []

        # Logo centrado (o el nombre del espacio si no hay uno configurado)
        # y línea separatoria — sin subtítulo ni localidad: un profesional
        # puede reservar en edificios de más de una localidad, no hay una
        # localidad única "de este documento" como sí la hay en
        # Disponibilidad/Propuesta.
        story.extend(encabezado_espacio(conn, ancho, mostrar_localidad=False))

        titulo_detalle = f"Liquidación período {periodo_mm_aaaa(liquidacion.periodo)} - {_nombre_completo(profesional)}"
        story.append(encabezado(1, titulo_detalle, ancho))
        story.append(Spacer(1, 6))

        story.append(Spacer(1, 6))
        story.append(encabezado(2, "Bloques de horarios regulares reservados", ancho))
        story.append(Spacer(1, 6))
        if bloques:
            story.append(_tabla_bloques_horarios(bloques, ancho, bool(profesional["OcultarHoraLiberacionPdf"])))
        else:
            story.append(Paragraph("Sin bloques horarios regulares vigentes.", estilo_texto(9)))
        notas_direcciones = _notas_direcciones_edificios(edificios_bloques)
        if notas_direcciones:
            story.append(Spacer(1, 3))
            story.extend(notas_direcciones)
        story.append(Spacer(1, 8))

        story.append(Spacer(1, 6))
        story.append(encabezado(2, "Liquidación mensual mes en curso", ancho))
        story.append(Spacer(1, 6))
        story.extend(_tabla_items(items, ancho, decimales))
        story.append(Spacer(1, 8))

        story.append(Spacer(1, 6))
        story.append(encabezado(2, "Consultorios y cantidad de horas utilizadas por el profesional en el mes liquidado", ancho))
        story.append(Spacer(1, 6))
        if filas_consultorios:
            story.append(_tabla_consultorios_y_horas(filas_consultorios, ancho, decimales))
            total_horas = sum(f["horas"] for f in filas_consultorios)
            story.append(Spacer(1, 3))
            story.append(Paragraph(
                f"<para align=right><b>Total horas mensuales: {total_horas:g}hs - "
                f"Subtotal liquidación: {formatear_moneda(liquidacion.subtotal_reserva, decimales)}</b></para>",
                estilo_texto(9),
            ))
        story.append(Spacer(1, 10))

        # Pedido explícito posterior de la clienta (revisión del PDF de
        # Disponibilidad): "y" en vez de "al" — reemplaza la decisión de
        # #40, que había elegido "al" para este mismo rango.
        titulo_valores = (
            f"Valores de los consultorios para el período comprendido entre "
            f"{periodo_mm_aaaa(desde)} y {periodo_mm_aaaa(hasta)}"
        )
        story.append(Spacer(1, 6))
        story.append(encabezado(2, titulo_valores, ancho))
        for info in edificios_valores:
            story.append(Spacer(1, 6))
            direccion = _direccion_edificio(info)
            texto_edificio = f"Edificio {info['NombreEdificio']} - {direccion}" if direccion else f"Edificio {info['NombreEdificio']}"
            story.append(encabezado(3, texto_edificio, ancho))
            story.append(Spacer(1, 6))
            story.extend(matriz_valores_edificio(conn, info["IdEdificio"], ancho))
            story.append(Spacer(1, 6))

        story.append(Spacer(1, 6))
        story.append(encabezado(2, "Esquema de descuentos", ancho))
        story.append(Spacer(1, 6))
        story.extend(bloques_esquema_descuentos(conn, ancho))

        story.append(Spacer(1, 6))
        story.append(encabezado(2, "Recordatorios varios para el profesional", ancho))
        story.append(Spacer(1, 6))
        story.extend(_recordatorios(
            conn, ids, cfg["PorcentajeAjusteSaldoAtrasado"] if cfg else 0,
            cfg["ToleranciaDeudaDescuento"] if cfg else 0, decimales, primer_dia, ultimo_dia,
        ))
        story.append(Spacer(1, 10))

        if not profesional["OcultarCondicionesVacacionesLicenciasPdf"]:
            story.append(Spacer(1, 6))
            story.append(encabezado(2, "Cupo anual por vacaciones", ancho))
            story.append(Spacer(1, 6))
            story.extend(_cupo_vacaciones(conn, profesional["IdProfesional"]))
            story.append(Spacer(1, 10))

        story.append(Spacer(1, 6))
        story.extend(secciones_disponibilidad(
            conn, anio, mes, ancho, fecha_titulo, ids_edificio=list(edificios_bloques.keys()) or None,
        ))

        story.append(Spacer(1, 6))
        story.append(encabezado(2, "Fotos de los consultorios reservados", ancho))
        story.append(Spacer(1, 6))
        story.extend(tabla_fotos(imagenes, ancho, mostrar_apto_camilla=False))

        if condiciones_flowables:
            titulo_condiciones = "Condiciones y normas generales de convivencia relacionadas con la reserva en el espacio"
            story.append(Spacer(1, 6))
            story.append(Spacer(1, 6))
            story.append(encabezado(2, titulo_condiciones, ancho))
            story.append(Spacer(1, 6))
            story.extend(condiciones_flowables)

        return story

    ruta = os.path.join(directorio, nombre_archivo_liquidacion(liquidacion.periodo, profesional))
    construir_sin_saltos(ruta, _construir_story, altura)
    return ruta
