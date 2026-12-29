"""Mensajes de WhatsApp para el centro de mensajería (DC-02, DC-03).

DC-03 da la redacción EXACTA de cada mensaje (a diferencia del spec
general, que solo describía la estructura) — el texto de acá es literal
al documento, verificado además contra ejemplos reales que confirmó el
usuario (Mensaje 1 y Mensaje 3 grupal).

Las 5 situaciones (DC-02 §5) ya no se determinan por tolerancia/plan
directamente acá — se arman por color del Centro de mensajería
(`app.negocio.mensajeria.color_profesional`), que es quien resuelve la
máquina de estados completa (violeta, gris con posible recordatorio
bordó, etc.). Cada `mensaje_situacion_N` asume que el llamador (la
pantalla) ya construyó el mensaje correcto para el color/acción según la
tabla de asignación de DC-03 "Resumen de asignaciones" — no vuelven a
validar el color acá. `mensaje_recordatorio_fin_de_mes` (bordó) es
posterior a DC-02/DC-03, pedido directo de la clienta — no tiene
numeración de "situación" del documento original.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import Callable

from app.negocio.dias import DIAS_SEMANA, fecha_real, sumar_meses, ultimo_dia_mes
from app.negocio.feriados import feriados_relevantes_periodo
from app.negocio.formato import fecha_corta, hora_fmt, mes_texto
from app.negocio.liquidaciones import CATEGORIAS_CON_LIQUIDACION_MENSUAL, fecha_limite_plazo_extendido
from app.negocio.plantillas_texto import (  # noqa: F401 (sustituir_variables se reexporta)
    DEFAULT_AGRADECIMIENTO_TRANSFERENCIA,
    DEFAULT_DETALLE_RESERVA_AISLADA,
    DEFAULT_ENVIO_LIQUIDACION,
    DEFAULT_GRUPAL,
    DEFAULT_PLAZO_EXTENDIDO,
    DEFAULT_RECORDATORIO_DEUDA_PROFESIONAL_X,
    DEFAULT_RECORDATORIO_FIN_DE_MES,
    DEFAULT_SITUACION_1,
    DEFAULT_SITUACION_2,
    DEFAULT_SITUACION_3,
    DEFAULT_SITUACION_5,
    resolver_plantilla,
    sustituir_variables,
)
from app.repositorio.registro import obtener_repositorio

NOMBRES_CONDICION = {
    "ventana": "con ventana", "aptoCamilla": "apto camilla",
    "balcon": "con balcón", "aire": "con aire acondicionado",
}


def _moneda(monto: float) -> str:
    """DC-03 reglas generales: punto como separador de miles, SIN
    decimales, sin espacio entre "$" y el número (ej. "$4.330")."""
    texto = f"{abs(monto):,.0f}".replace(",", ".")
    return f"-${texto}" if monto < 0 else f"${texto}"


def nombre_para_mensaje(profesional: sqlite3.Row) -> str:
    """Sección 5.6: Apodo -> NombrePila -> Tratamiento + Apellido."""
    if profesional["Apodo"]:
        return profesional["Apodo"]
    if profesional["NombrePila"]:
        return profesional["NombrePila"]
    tratamiento = profesional["Tratamiento"] or ""
    return f"{tratamiento} {profesional['Apellido']}".strip()


def _lista_con_y(items: list[str]) -> str:
    """"X" / "X y Z" / "X, Z y W" (sección 5.4)."""
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} y {items[-1]}"


# --------------------------------------------------------------- situaciones (5.3)

def plan_activo(conn: sqlite3.Connection, id_profesional: int) -> sqlite3.Row | None:
    filas = obtener_repositorio(conn, "PlanPago").listar(IdProfesional=id_profesional, Estado="Activo")
    return filas[0] if filas else None


def liquidacion_del_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> sqlite3.Row | None:
    """Última emisión de LiquidacionEmitida para (profesional, período), o
    None si todavía no se emitió ninguna — la misma noción de "última" que
    usa `liquidaciones.emitir_liquidacion`/`marcar_estado_envio`."""
    filas = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    return max(filas, key=lambda f: f["IdLiquidacion"]) if filas else None


def dias_desde_ultimo_pago(conn: sqlite3.Connection, id_profesional: int, hoy: date) -> int | None:
    """Días entre `hoy` y el último pago real (no ajuste) registrado —
    orden del centro de mensajería (sección 6.2). None si nunca pagó (se
    ordena antes que cualquier profesional con pagos, es a quien más
    tiempo hace falta contactar)."""
    fila = conn.execute(
        "SELECT MAX(Fecha) AS ultima FROM HistorialPagos WHERE IdProfesional = ? AND EsAjuste = 0",
        (id_profesional,),
    ).fetchone()
    ultima = fila["ultima"] if fila else None
    if not ultima:
        return None
    return (hoy - date.fromisoformat(ultima)).days


def _profesional_r(conn: sqlite3.Connection, id_profesional: int) -> sqlite3.Row:
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None or profesional["CategoriaProfesional"] not in CATEGORIAS_CON_LIQUIDACION_MENSUAL:
        raise ValueError("Las situaciones del centro de mensajería solo aplican a profesionales categoría R")
    return profesional


def _dias_remanentes(conn: sqlite3.Connection) -> int:
    cfg = conn.execute(
        "SELECT DiasEnvioLiquidacionesRemanentes FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    return cfg["DiasEnvioLiquidacionesRemanentes"] if cfg and cfg["DiasEnvioLiquidacionesRemanentes"] is not None else 5


def _fecha_y_dia_remanente(conn: sqlite3.Connection, hoy: date) -> tuple[str, str, int]:
    """DC-02 Situación 1: "{FechaRemanente} — fecha calculada: día actual +
    DiasEnvioLiquidacionesRemanentes"."""
    dias = _dias_remanentes(conn)
    fecha_remanente = hoy + timedelta(days=dias)
    dia_semana = DIAS_SEMANA[fecha_remanente.weekday()].lower()
    return dia_semana, fecha_corta(fecha_remanente.isoformat()), dias


def _cuando_remanente(dias: int, dia_semana: str, fecha: str) -> str:
    """DC-02 Situación 3: "Hoy"/"Mañana"/"Pasado mañana" según días
    restantes; el documento no cubre más de 2 días, así que para el resto
    se usa la misma forma "{día} {fecha}" que ya usa Situación 1."""
    if dias <= 0:
        return "Hoy"
    if dias == 1:
        return "Mañana"
    if dias == 2:
        return "Pasado mañana"
    return f"El {dia_semana} {fecha}"


def mensaje_situacion_1(conn: sqlite3.Connection, id_profesional: int, hoy: date) -> str:
    """Amarillo/Naranja con liquidación NO enviada, botón "Generar texto"
    (DC-02 §5). Editable desde "Textos del sistema" (clave
    `mensaje_situacion_1`) — ver `app.negocio.plantillas_texto`."""
    profesional = _profesional_r(conn, id_profesional)
    cfg = conn.execute("SELECT NombreEspacio FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    nombre_espacio = (cfg["NombreEspacio"] if cfg else None) or ""
    dia_semana, fecha, _ = _fecha_y_dia_remanente(conn, hoy)
    saldo = _moneda(profesional["SaldoCuentaAnterior"] or 0.0)
    plantilla = resolver_plantilla(conn, "mensaje_situacion_1", DEFAULT_SITUACION_1)
    return sustituir_variables(plantilla, {
        "saldo": saldo, "dia_semana": dia_semana, "fecha": fecha, "nombre_espacio": nombre_espacio,
    })


def mensaje_situacion_2(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> str:
    """Amarillo, al activar el check de envío (DC-02 §5). Editable (clave
    `mensaje_situacion_2`)."""
    profesional = _profesional_r(conn, id_profesional)
    anio, mes = periodo.split("-")
    plantilla = resolver_plantilla(conn, "mensaje_situacion_2", DEFAULT_SITUACION_2)
    return sustituir_variables(plantilla, {
        "nombre": nombre_para_mensaje(profesional), "mes": mes_texto(int(mes)),
    })


def mensaje_situacion_3(conn: sqlite3.Connection, id_profesional: int, periodo: str, hoy: date) -> str:
    """Marrón, botón "Generar texto" (al generarlo pasa a amarillo — el
    llamador es responsable de avisarle a
    `app.negocio.mensajeria.marcar_mensaje_previo_generado`). Editable
    (clave `mensaje_situacion_3`)."""
    profesional = _profesional_r(conn, id_profesional)
    anio, mes = periodo.split("-")
    dia_semana, fecha, dias = _fecha_y_dia_remanente(conn, hoy)
    cuando = _cuando_remanente(dias, dia_semana, fecha)
    saldo = _moneda(profesional["SaldoCuentaAnterior"] or 0.0)
    plantilla = resolver_plantilla(conn, "mensaje_situacion_3", DEFAULT_SITUACION_3)
    return sustituir_variables(plantilla, {
        "nombre": nombre_para_mensaje(profesional), "cuando": cuando, "mes": mes_texto(int(mes)), "saldo": saldo,
    })


def _corresponde_recordar_vacaciones(conn: sqlite3.Connection, id_profesional: int, mes: int, anio_nuevo: int) -> bool:
    """Pedido explícito de la clienta: la sección "VACACIONES" del
    recordatorio de fin de mes solo aparece en los dos recordatorios de
    temporada alta — el que se arma parado en diciembre (para enero) y
    el que se arma parado en enero (para febrero), los únicos meses en
    que `mes` (el que se está cerrando) cae en {12, 1} — y solo si el
    profesional todavía no cargó ninguna `Vacacion` para el año
    calendario nuevo que se le recuerda planificar (`anio_nuevo`, el
    año de `mes_siguiente` — el mismo tanto parado en diciembre como en
    enero). Para los otros 10 meses, o si ya informó algo, no corresponde."""
    if mes not in (12, 1):
        return False
    ya_informo = conn.execute(
        "SELECT 1 FROM Vacacion WHERE IdProfesional = ? AND substr(FechaDesde, 1, 4) = ? LIMIT 1",
        (id_profesional, str(anio_nuevo)),
    ).fetchone()
    return ya_informo is None


def mensaje_recordatorio_fin_de_mes(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> str:
    """Bordó, botón "Generar texto" (al generarlo vuelve a gris — el
    llamador es responsable de avisarle a
    `app.negocio.mensajeria.marcar_recordatorio_mensajeria_generado`).

    Modelo acordado con la clienta: empieza igual que los demás mensajes
    automáticos ("MENSAJE AUTOMATICO") y repite, casi textual, las
    secciones de "Mensaje grupal" (cierre de reservas / envío de
    liquidaciones / feriados del mes próximo) — pero agrega arriba de
    todo el estado de cuenta actual del profesional (a su favor / pendiente
    a favor del espacio / en cero), y si queda deudor, la fecha y hora de
    la última recogida de sobres (Configuracion.FechaHoraRecogidaSobres,
    el mismo valor que ya precarga el campo de Pagos) como corte de lo
    ya contemplado en ese saldo.

    Editable (clave `mensaje_recordatorio_fin_de_mes`) — "ESTADO DE CUENTA
    ACTUAL" y el bloque de feriados llegan a la plantilla ya armados como
    variables (`{estado_cuenta}`/`{bloque_feriados}`), el sistema sigue
    decidiendo cuándo y qué contienen (pedido explícito de la clienta).

    Pedido explícito de la clienta, con un mensaje modelo completo: se
    suma el tratamiento + nombre completo del profesional en negrita
    (`{nombre_profesional}`, mismo criterio "Tratamiento NombrePila
    Apellido" que `mensaje_envio_liquidacion`) entre el aviso de "no es
    necesario responder" y "ESTADO DE CUENTA ACTUAL"; y, si el saldo
    pendiente está DENTRO del monto de tolerancia (mismo criterio exacto
    que ya usa `pagos.registrar_pago` para `cruza_tolerancia`: `saldo <=
    ToleranciaDeudaDescuento`), se agrega una línea aclarando que se
    traslada al mes siguiente sin perder el descuento habitual."""
    profesional = _profesional_r(conn, id_profesional)
    # "Saldo actual" es siempre el combinado (Saldo anterior + lo propio
    # del período en curso) — pedido explícito de la clienta (ver
    # CLAUDE.md, caso testigo Vanesa Moreno). `_profesional_r` ya
    # restringe esta función a categoría R, así que alcanza con sumar
    # los dos campos reales (sin el caso especial de categoría A que sí
    # necesita `app.gui.widgets.resumen_saldo.saldo_actual_mostrado`).
    saldo = (profesional["SaldoCuentaAnterior"] or 0.0) + (profesional["SaldoCuentaActual"] or 0.0)
    partes_nombre = [p for p in (profesional["Tratamiento"], profesional["NombrePila"], profesional["Apellido"]) if p]
    nombre_profesional = " ".join(partes_nombre)

    mes = int(periodo.split("-")[1])
    mes_siguiente = sumar_meses(periodo, 1)
    anio_sig, mes_sig = (int(p) for p in mes_siguiente.split("-"))
    fecha_cierre, fecha_envio = _fecha_cierre_y_envio(conn, periodo)

    if saldo == 0:
        estado_cuenta = "* Saldo en cero, sin deuda."
    elif saldo < 0:
        estado_cuenta = f"* A favor del profesional {_moneda(abs(saldo))}."
    else:
        estado_cuenta = f"* Pendiente de cancelación {_moneda(saldo)}."
        cfg_tol = conn.execute(
            "SELECT ToleranciaDeudaDescuento FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()
        tolerancia = cfg_tol["ToleranciaDeudaDescuento"] if cfg_tol else 0.0
        if saldo <= tolerancia:
            estado_cuenta += "\n* Saldo dentro del monto de tolerancia, se traslada al mes siguiente."
        cfg = conn.execute(
            "SELECT FechaHoraRecogidaSobres FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()
        if cfg and cfg["FechaHoraRecogidaSobres"]:
            dt = datetime.fromisoformat(cfg["FechaHoraRecogidaSobres"])
            dia_semana = DIAS_SEMANA[dt.weekday()].lower()
            hora = hora_fmt(dt.hour + dt.minute / 60)
            estado_cuenta += (
                f"\n* Para el cálculo del saldo se contemplaron los sobres recogidos hasta las {hora} del "
                f"{dia_semana} {fecha_corta(dt.date().isoformat())}."
            )

    bloque_feriados = ""
    feriados = feriados_relevantes_periodo(conn, anio_sig, mes_sig)
    if feriados:
        lineas_feriados = ["", "", "_PROXIMOS FERIADOS_👇"]
        for f in feriados:
            d = date.fromisoformat(f["Fecha"])
            lineas_feriados.append(f"* {DIAS_SEMANA[d.weekday()]} {fecha_corta(f['Fecha'])}")
        bloque_feriados = "\n".join(lineas_feriados)

    bloque_vacaciones = ""
    if _corresponde_recordar_vacaciones(conn, id_profesional, mes, anio_sig):
        bloque_vacaciones = "\n".join([
            "", "", "_VACACIONES_👇", "* Informar período de vacaciones con anticipación",
        ])

    plantilla = resolver_plantilla(
        conn, "mensaje_recordatorio_fin_de_mes", DEFAULT_RECORDATORIO_FIN_DE_MES,
    )
    return sustituir_variables(plantilla, {
        "nombre_profesional": nombre_profesional,
        "estado_cuenta": estado_cuenta,
        "fecha_cierre_reservas": f"{DIAS_SEMANA[fecha_cierre.weekday()]} {fecha_corta(fecha_cierre.isoformat())}",
        "fecha_envio_liquidaciones": (
            f"{DIAS_SEMANA[fecha_envio.weekday()]} {fecha_corta(fecha_envio.isoformat())}"
        ),
        "bloque_feriados": bloque_feriados,
        "bloque_vacaciones": bloque_vacaciones,
    })


def mensaje_situacion_5(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> str:
    """Rojo con liquidación NO enviada (DC-02 §5). Editable (clave
    `mensaje_situacion_5`)."""
    profesional = _profesional_r(conn, id_profesional)
    anio, mes = periodo.split("-")
    saldo = _moneda(profesional["SaldoCuentaAnterior"] or 0.0)
    plantilla = resolver_plantilla(conn, "mensaje_situacion_5", DEFAULT_SITUACION_5)
    return sustituir_variables(plantilla, {
        "nombre": nombre_para_mensaje(profesional), "mes": mes_texto(int(mes)), "saldo": saldo,
    })


def mensaje_envio_liquidacion(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> str:
    """Mensaje 4 (DC-03): acompaña el PDF de liquidación. Asignado a
    verde/violeta/gris (botón) y verde/naranja/rojo/violeta/gris/marrón
    (check). Editable (clave `mensaje_envio_liquidacion`).

    Pedido explícito de la clienta: sumar el tratamiento + nombre
    completo del profesional, en negrita e itálica, antes del cuerpo
    del mensaje — mismo criterio de armado "Tratamiento NombrePila
    Apellido" ya usado en otros lugares del sistema (Placas, el pie de
    los PDF, etc.), sin tratar de extraerlo a un helper compartido."""
    profesional = _profesional_r(conn, id_profesional)
    anio, mes = periodo.split("-")
    partes_nombre = [p for p in (profesional["Tratamiento"], profesional["NombrePila"], profesional["Apellido"]) if p]
    plantilla = resolver_plantilla(conn, "mensaje_envio_liquidacion", DEFAULT_ENVIO_LIQUIDACION)
    return sustituir_variables(plantilla, {
        "nombre_completo": " ".join(partes_nombre), "mes": f"{mes_texto(int(mes)).upper()} {anio}",
    })


def mensaje_plazo_extendido(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> str:
    """Violeta (plazo de pago extendido vigente + saldo anterior fuera de
    tolerancia): texto final acordado con la clienta a raíz del caso
    testigo R26 Amato — reemplaza un borrador anterior que usaba
    "cantidad de días de extensión" (descartado) por la fecha límite
    real resuelta (`fecha_limite_plazo_extendido`, cualquiera de las dos
    fuentes — materializada o automática — ya que las dos pueden estar
    vigentes a la vez). Editable (clave `mensaje_plazo_extendido`)."""
    profesional = _profesional_r(conn, id_profesional)
    anio, mes = periodo.split("-")
    fecha_limite = fecha_limite_plazo_extendido(conn, profesional, periodo)
    if fecha_limite is not None:
        fecha_limite_texto = (
            f"{DIAS_SEMANA[fecha_limite.weekday()].lower()} {fecha_limite.day:02d}/{fecha_limite.month:02d}"
        )
    else:
        fecha_limite_texto = "—"
    mes_anterior_mes = sumar_meses(periodo, -1).split("-")[1]
    plantilla = resolver_plantilla(conn, "mensaje_plazo_extendido", DEFAULT_PLAZO_EXTENDIDO)
    return sustituir_variables(plantilla, {
        "mes": f"{mes_texto(int(mes)).upper()} {anio}",
        "fecha_limite": fecha_limite_texto,
        "mes_anterior": mes_texto(int(mes_anterior_mes)),
        "saldo_anterior": _moneda(profesional["SaldoCuentaAnterior"] or 0.0),
    })


def mensaje_agradecimiento_transferencia(conn: sqlite3.Connection, id_profesional: int) -> str:
    """Pedido explícito de la clienta: al registrar un pago por
    transferencia (a cualquier cuenta receptora) en Pagos/"Registrar
    pagos", dejar este texto listo en el portapapeles para agradecerle
    al profesional — sin restricción de categoría (a diferencia del
    resto de los mensajes de este módulo, no está acotado a R).
    Editable (clave `mensaje_agradecimiento_transferencia`)."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None:
        raise ValueError(f"No existe el profesional #{id_profesional}")
    plantilla = resolver_plantilla(
        conn, "mensaje_agradecimiento_transferencia", DEFAULT_AGRADECIMIENTO_TRANSFERENCIA,
    )
    return sustituir_variables(plantilla, {"apodo": nombre_para_mensaje(profesional)})


def mensaje_recordatorio_deuda_profesional_x(conn: sqlite3.Connection, id_profesional: int) -> str:
    """Marrón (categoría X con deuda), botón "Generar texto" — pedido
    posterior de la clienta, no cubierto por DC-02/DC-03 (esas categorías
    no participaban del Centro de mensajería en su momento). Sin período:
    a diferencia de R/A, un profesional X ya no tiene liquidación mensual
    en curso. Editable (clave `mensaje_recordatorio_deuda_profesional_x`)."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None or profesional["CategoriaProfesional"] != "X":
        raise ValueError("Este mensaje solo aplica a profesionales categoría X.")
    saldo = _moneda(profesional["SaldoCuentaAnterior"] or 0.0)
    cfg = conn.execute("SELECT NombreEspacio FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    nombre_espacio = (cfg["NombreEspacio"] if cfg else None) or ""
    plantilla = resolver_plantilla(
        conn, "mensaje_recordatorio_deuda_profesional_x", DEFAULT_RECORDATORIO_DEUDA_PROFESIONAL_X,
    )
    return sustituir_variables(plantilla, {"saldo": saldo, "nombre_espacio": nombre_espacio})


# ------------------------------------------------------------------- mensaje grupal (Mensaje 3, DC-03)

def _fecha_cierre_y_envio(conn: sqlite3.Connection, periodo_liquidacion: str) -> tuple[date, date]:
    """Fecha límite del mes que se cierra para informar cambios, y fecha
    de envío de la liquidación en el mes siguiente — ambas con el día
    configurable (`DiaLimiteInformarCambios`/`DiaEnvioLiquidaciones`,
    Configuracion/"Valores y liquidación"), clampeado al último día real
    del mes que corresponda si el mes tiene menos días que el número
    configurado (mismo criterio que `DiaPlazoExtendidoAutomatico`, ver
    `app.negocio.liquidaciones.fecha_limite_plazo_extendido`) — el
    default de fábrica (31/1) reproduce el comportamiento de siempre
    (último día del mes que cierra / primer día del mes siguiente).
    Compartida por `mensaje_grupal` y `mensaje_recordatorio_fin_de_mes`:
    las dos hablan del mismo cierre/envío real, no puede quedar cada una
    con su propio cálculo."""
    anio, mes = (int(p) for p in periodo_liquidacion.split("-"))
    mes_siguiente = sumar_meses(periodo_liquidacion, 1)
    anio_sig, mes_sig = (int(p) for p in mes_siguiente.split("-"))
    cfg = conn.execute(
        "SELECT DiaLimiteInformarCambios, DiaEnvioLiquidaciones FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    dia_limite = cfg["DiaLimiteInformarCambios"] if cfg and cfg["DiaLimiteInformarCambios"] else 31
    dia_envio = cfg["DiaEnvioLiquidaciones"] if cfg and cfg["DiaEnvioLiquidaciones"] else 1
    fecha_cierre = date(anio, mes, min(int(dia_limite), ultimo_dia_mes(anio, mes).day))
    fecha_envio = date(anio_sig, mes_sig, min(int(dia_envio), ultimo_dia_mes(anio_sig, mes_sig).day))
    return fecha_cierre, fecha_envio


def _texto_feriados_grupal(feriados: list[sqlite3.Row]) -> tuple[str, str]:
    """Para el mensaje grupal: lista de fechas en negrita ("El *lunes
    25/12*"[, "y el *viernes 1/1*"]) y lista de tipos ("feriado
    nacional"[, "y día no laborable"]), devueltas por separado para que
    "{fechas} se descontará(n) de la liquidación por ser {tipos}..."
    quede bien sin importar cuántos feriados haya en el mes (singular/
    plural)."""
    fechas, tipos = [], []
    for i, f in enumerate(feriados):
        d = date.fromisoformat(f["Fecha"])
        prefijo = "El" if i == 0 else "el"
        fechas.append(f"{prefijo} *{DIAS_SEMANA[d.weekday()].lower()} {fecha_corta(f['Fecha'])}*")
        tipos.append(f["Tipo"].lower())
    texto_fechas = fechas[0] if len(fechas) == 1 else f"{', '.join(fechas[:-1])} y {fechas[-1]}"
    texto_tipos = tipos[0] if len(tipos) == 1 else f"{', '.join(tipos[:-1])} y {tipos[-1]}"
    return texto_fechas, texto_tipos


def mensaje_grupal(conn: sqlite3.Connection, periodo_liquidacion: str) -> str:
    """Mensaje 3 (DC-03): "*_RECORDATORIOS VARIOS_*", para el grupo de
    WhatsApp. `periodo_liquidacion` es el mes que se está por cerrar
    (cuya liquidación se arma y envía "el mes siguiente" a él, según el
    flujo de avance de mes). Editable (clave `mensaje_grupal`) — el
    bloque de feriados llega como `{bloque_feriados}` ya armado, no es
    editable por separado en esta primera vuelta."""
    anio, mes = (int(p) for p in periodo_liquidacion.split("-"))
    mes_siguiente = sumar_meses(periodo_liquidacion, 1)
    mes_siguiente_mas1 = sumar_meses(periodo_liquidacion, 2)
    anio_sig, mes_sig = (int(p) for p in mes_siguiente.split("-"))
    fecha_cierre, fecha_envio = _fecha_cierre_y_envio(conn, periodo_liquidacion)

    bloque_feriados = ""
    feriados = feriados_relevantes_periodo(conn, anio_sig, mes_sig)
    if feriados:
        esos_ese_dias = "esos días" if len(feriados) > 1 else "ese día"
        texto_fechas, texto_tipos = _texto_feriados_grupal(feriados)
        bloque_feriados = "\n".join([
            "",
            "",
            f"_FERIADOS DE {mes_texto(mes_sig).upper()}_ 👇",
            f"• {texto_fechas} se descontará{'n' if len(feriados) > 1 else ''} de la liquidación por ser "
            f"{texto_tipos}, considerando que no habrá actividad.",
            f"• Quienes necesiten trabajar {esos_ese_dias} podrán solicitar horarios con anticipación o "
            "cerca de la fecha, incluso diferentes a los habituales.",
            "• Los horarios coordinados con anticipación se incluirán en la próxima liquidación; los "
            f"solicitados más cerca de la fecha, en la siguiente, es decir la de "
            f"{mes_texto(int(mes_siguiente_mas1.split('-')[1]))}.",
        ])

    cfg_tol = conn.execute("SELECT ToleranciaDeudaDescuento FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    tolerancia = _moneda(cfg_tol["ToleranciaDeudaDescuento"] if cfg_tol else 0.0)

    plantilla = resolver_plantilla(conn, "mensaje_grupal", DEFAULT_GRUPAL)
    return sustituir_variables(plantilla, {
        "dia_cierre": DIAS_SEMANA[fecha_cierre.weekday()].lower(),
        "fecha_cierre": fecha_corta(fecha_cierre.isoformat()),
        "mes": mes_texto(mes_sig),
        "mes_que_cierra": mes_texto(mes),
        "dia_envio": DIAS_SEMANA[fecha_envio.weekday()].lower(),
        "fecha_envio": fecha_corta(fecha_envio.isoformat()),
        "tolerancia": tolerancia,
        "bloque_feriados": bloque_feriados,
    })


# --------------------------------------------------------- detalle aisladas (5.1)

def _edificios_de_llaves_activas(conn: sqlite3.Connection, id_profesional: int) -> set[int]:
    filas = conn.execute(
        """
        SELECT DISTINCT la.IdEdificio
        FROM LlaveMovimiento asig
        JOIN LlaveAcceso la ON la.IdLlave = asig.IdLlave
        WHERE asig.IdProfesional = ? AND asig.Tipo = 'Asignación'
          AND NOT EXISTS (SELECT 1 FROM LlaveMovimiento cierre WHERE cierre.IdAsignacion = asig.IdMovimiento)
        """,
        (id_profesional,),
    ).fetchall()
    return {f["IdEdificio"] for f in filas}


def _incluir_edificio_efectivo(
    conn: sqlite3.Connection, incluir_edificio: bool, id_profesional: int | None = None,
) -> bool:
    """"Regla del edificio" (DC-03, reglas generales — aplica a todos los
    mensajes): si el espacio tiene un solo edificio se omite SIEMPRE la
    mención, aunque el control esté tildado; si el profesional tiene
    llaves de un solo edificio también se omite; si tiene llaves de más
    de un edificio se fuerza a incluir aunque el control esté destildado.
    Sin llaves todavía (recién empieza, alguien le abre la puerta la
    primera vez) y con más de un edificio en el espacio, se incluye —
    confirmado por el usuario, por eso `incluir_edificio` default True en
    los llamadores de Mensaje 1 en vez de tratar "sin llaves" como
    "omitir". Sin profesional asociado (Mensaje 2, que no está atado a
    uno en particular) solo aplica el primer nivel."""
    if conn.execute("SELECT COUNT(*) AS n FROM Edificio").fetchone()["n"] <= 1:
        return False
    if id_profesional is not None:
        edificios = _edificios_de_llaves_activas(conn, id_profesional)
        if len(edificios) == 1:
            return False
        if len(edificios) > 1:
            return True
    return incluir_edificio


def _lugar_reserva(fila: sqlite3.Row, incluir_consultorio: bool, incluir_unidad: bool, incluir_edificio: bool) -> str:
    """DC-03: "consul N del {Depto} [- Edificio {nombre}]" — el consultorio
    y la unidad se unen con la palabra "del"; el edificio, si corresponde,
    se agrega aparte con " - Edificio {nombre}". Los controles están
    "encadenados": si no se incluye el consultorio tampoco tiene sentido
    mostrar unidad/edificio solos (sin consultorio no queda claro a qué
    corresponde el importe)."""
    if not incluir_consultorio:
        return ""
    texto = f"consul {fila['NumeroConsultorio']}"
    if incluir_unidad:
        texto += f" del {fila['Departamento']}"
    if incluir_edificio:
        texto += f" - Edificio {fila['NombreEdificio']}"
    return texto


def _agrupar_bloques_continuos(reservas_dia: list[sqlite3.Row]) -> list[list[sqlite3.Row]]:
    """#44: agrupa, por consultorio, las reservas de un mismo día cuyos
    horarios son continuos (el HoraFin de una coincide con el HoraInicio
    de la siguiente, sin huecos) — "una línea por bloque continuo de
    horas", pedido explícito de la clienta para el default SIN combinar.
    Dos reservas del mismo consultorio con un hueco entre medio (ej. 10 a
    12 y 14 a 16) quedan en grupos separados, igual que antes de este
    pedido."""
    por_consultorio: dict[int, list[sqlite3.Row]] = {}
    for f in reservas_dia:
        por_consultorio.setdefault(f["IdConsultorio"], []).append(f)

    grupos: list[list[sqlite3.Row]] = []
    for filas_consultorio in por_consultorio.values():
        ordenadas = sorted(filas_consultorio, key=lambda f: f["HoraInicio"])
        bloque_actual: list[sqlite3.Row] = []
        for f in ordenadas:
            if bloque_actual and f["HoraInicio"] == bloque_actual[-1]["HoraFin"]:
                bloque_actual.append(f)
            else:
                if bloque_actual:
                    grupos.append(bloque_actual)
                bloque_actual = [f]
        if bloque_actual:
            grupos.append(bloque_actual)
    return grupos


def _lineas_reservas_aisladas(
    filas: list[sqlite3.Row], *, incluir_consultorio: bool, incluir_unidad: bool, incluir_edificio: bool,
    combinar_misma_unidad: bool, combinar_distintas_unidades: bool,
    monto_fn: Callable[[sqlite3.Row], float] | None = None,
) -> tuple[list[str], float]:
    """Sección 5.1: sin combinar (default), cada BLOQUE CONTINUO de horas
    (mismo consultorio, sin huecos entre una reserva y la siguiente)
    aparece en su propia línea, como un único rango — #44, pedido
    explícito de la clienta. Dos reservas con un hueco entre medio siguen
    en líneas separadas. Con "Combinar misma unidad" se funden en una
    sola línea TODAS las reservas del mismo día y consultorio (continuas
    o no), uniendo las franjas horarias con "y de" — sin cambios, este
    pedido no tocó ese checkbox. "Combinar distintas unidades" además
    agrupa bajo una sola fecha (con el total del día) las reservas de
    consultorios distintos ese mismo día — implica combinar misma unidad
    (no tendría sentido agrupar entre consultorios sin haber fundido antes
    los repetidos). `monto_fn` es None para "RESERVAS POSTERIORES" (sección
    5.1: esa lista va sin importe)."""
    combinar_misma_unidad = combinar_misma_unidad or combinar_distintas_unidades

    por_fecha: dict[str, list[sqlite3.Row]] = {}
    for f in filas:
        por_fecha.setdefault(f["Fecha"], []).append(f)

    lineas: list[str] = []
    total = 0.0
    for fecha, reservas_dia in por_fecha.items():
        dia_semana = DIAS_SEMANA[date.fromisoformat(fecha).weekday()]

        if combinar_misma_unidad:
            grupos: dict[int, list[sqlite3.Row]] = {}
            for f in reservas_dia:
                grupos.setdefault(f["IdConsultorio"], []).append(f)
            grupos_ordenados = list(grupos.values())
        else:
            grupos_ordenados = _agrupar_bloques_continuos(reservas_dia)

        entradas = []  # (horarios, lugar, monto | None)
        for grupo in grupos_ordenados:
            if combinar_misma_unidad:
                horarios = " y de ".join(
                    f"{hora_fmt(f['HoraInicio'])[:-2]} a {hora_fmt(f['HoraFin'])}" for f in grupo
                )
            else:
                # Bloque continuo: un único rango de punta a punta, no
                # un "y de" por cada reserva que lo compone.
                horarios = f"{hora_fmt(grupo[0]['HoraInicio'])[:-2]} a {hora_fmt(grupo[-1]['HoraFin'])}"
            lugar = _lugar_reserva(grupo[0], incluir_consultorio, incluir_unidad, incluir_edificio)
            monto = sum(monto_fn(f) for f in grupo) if monto_fn else None
            entradas.append((horarios, lugar, monto))

        if combinar_distintas_unidades and len(entradas) > 1 and monto_fn:
            total_dia = sum(monto for _, _, monto in entradas)
            lineas.append(f"+ {dia_semana} {fecha_corta(fecha)}: {_moneda(total_dia)}")
            for horarios, lugar, monto in entradas:
                sufijo_lugar = f" {lugar}" if lugar else ""
                lineas.append(f"  de {horarios}{sufijo_lugar}: {_moneda(monto)}")
            total += total_dia
        else:
            for horarios, lugar, monto in entradas:
                sufijo_lugar = f" {lugar}" if lugar else ""
                sufijo_monto = f" {_moneda(monto)}" if monto is not None else ""
                lineas.append(f"+ {dia_semana} {fecha_corta(fecha)} de {horarios}{sufijo_lugar}{sufijo_monto}")
                total += monto or 0.0

    return lineas, total


def _lineas_reservas_extraordinarias(
    filas: list[sqlite3.Row], *, incluir_consultorio: bool, incluir_unidad: bool, incluir_edificio: bool,
    mostrar_monto: bool = True,
) -> tuple[list[str], float]:
    """Reserva extraordinaria (categorías A y R, pedido de la clienta): el
    monto es el que tipeó el operador a mano (`MontoExtraordinario`), no
    uno calculado por hora×tarifa, y lo que se cobra es la descripción de
    texto libre (`ItemExtraordinario`) — pero el horario y el consultorio/
    unidad SÍ tienen que aparecer, igual que en cualquier aislada común
    (pedido explícito de la clienta, "mismo formato"): sin esos dos datos
    no queda claro CUÁNDO ni DÓNDE pasó el cargo. Mismos tres parámetros
    y mismo helper (`_lugar_reserva`) que `_lineas_reservas_aisladas`,
    para que el criterio de qué mostrar sea idéntico entre las dos.

    A diferencia de `_lineas_reservas_aisladas`, nunca se agrupa ni se
    combina entre sí (cada una describe un cobro distinto, fundir dos
    ítems distintos en una sola línea les haría perder sentido) — una
    línea por cada una, ordenadas por fecha.

    `mostrar_monto=False` (recordatorio de reservas del mes anterior
    todavía no transcurridas, ver `mensaje_detalle_reserva_aislada`):
    omite el importe de la línea, igual que `monto_fn=None` hace para
    una reserva normal en `_lineas_reservas_aisladas` — el total
    devuelto sigue calculándose igual, solo no se imprime en el texto."""
    lineas: list[str] = []
    total = 0.0
    for f in sorted(filas, key=lambda f: (f["Fecha"], f["HoraInicio"])):
        dia_semana = DIAS_SEMANA[date.fromisoformat(f["Fecha"]).weekday()]
        horario = f"{hora_fmt(f['HoraInicio'])[:-2]} a {hora_fmt(f['HoraFin'])}"
        lugar = _lugar_reserva(f, incluir_consultorio, incluir_unidad, incluir_edificio)
        sufijo_lugar = f" {lugar}" if lugar else ""
        monto = f["MontoExtraordinario"] or 0.0
        sufijo_monto = f" {_moneda(monto)}" if mostrar_monto else ""
        lineas.append(
            f"+ {dia_semana} {fecha_corta(f['Fecha'])} de {horario}{sufijo_lugar} "
            f"- {f['ItemExtraordinario']}{sufijo_monto}"
        )
        total += monto
    return lineas, total


def _lugar_llave(fila: sqlite3.Row, incluir_edificio: bool) -> str:
    """DC-03: línea de depósito/reintegro de llave — "unidad {Depto} [-
    Edificio {nombre}]" para llaves tipo Unidad; "edificio {nombre}" para
    llaves tipo Edificio, que ya identifican el edificio sin sufijo aparte."""
    if fila["TipoLlave"] == "Edificio":
        return f"edificio {fila['NombreEdificio']}"
    texto = f"unidad {fila['Departamento']}" if fila["Departamento"] else "unidad"
    if incluir_edificio and fila["NombreEdificio"]:
        texto += f" - Edificio {fila['NombreEdificio']}"
    return texto


def movimiento_periodo_aislada(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> float:
    """Movimiento de UN período (sin el saldo anterior arrastrado) de un
    profesional categoría A: reservas aisladas del período + llaves +
    ítems libres (`CargoEspecial`), menos los pagos imputados a este
    período. Es el equivalente, para A, de lo que `Profesional.
    SaldoCuentaActual` representa para un R (el neto del período en
    curso, acreditado recién al emitir la liquidación — ver
    `emitir_liquidacion`) — un A nunca acredita nada ahí porque no tiene
    liquidación propia, así que este número se calcula en vivo. Extraída
    de `saldo_actual_aislada` (bug real reportado por la clienta: Pagos/
    Cargos especiales mostraban "Saldo actual" en $0 para un A con una
    aislada pendiente, porque leían directo ese campo, que para A nunca
    se acredita) para poder mostrar el movimiento del período SOLO, sin
    sumarle el saldo anterior — `partes_resumen`/`_actualizar_saldos`
    (Pagos) ya muestran "Saldo anterior" en su propia línea aparte."""
    anio, mes = (int(p) for p in periodo.split("-"))
    prefijo_mes = f"{anio:04d}-{mes:02d}-"

    cfg = conn.execute("SELECT RecargoPorcentajeAisladas FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    recargo_pct = cfg["RecargoPorcentajeAisladas"] if cfg else 0.0

    filas = conn.execute(
        """
        SELECT ra.Fecha, ra.HoraInicio, ra.HoraFin, ra.AplicaRecargo, ra.EsReubicacion,
               ra.EsExtraordinaria, ra.ItemExtraordinario, ra.MontoExtraordinario,
               c.IdConsultorio, COALESCE(ra.ValorHoraAlMomentoDeLaReserva, c.ValorHoraAisladaActual)
                   AS ValorHoraAislada
        FROM ReservaAislada ra JOIN Consultorio c ON c.IdConsultorio = ra.IdConsultorio
        WHERE ra.IdProfesional = ? AND ra.Estado = 'Confirmada' AND ra.Fecha LIKE ?
        """,
        (id_profesional, prefijo_mes + "%"),
    ).fetchall()

    def _monto(f: sqlite3.Row) -> float:
        if f["EsReubicacion"]:
            return 0.0
        # Valor congelado al tomar la reserva (ver `crear_reserva_
        # aislada`/`app.negocio.liquidaciones._aisladas_periodo`), no el
        # vigente hoy del consultorio — mismo motivo: este "saldo actual"
        # tiene que coincidir con lo que la reserva realmente cuesta.
        monto = (f["HoraFin"] - f["HoraInicio"]) * f["ValorHoraAislada"]
        return monto * (1 + recargo_pct / 100) if f["AplicaRecargo"] else monto

    _, total_reservas = _lineas_reservas_aisladas(
        [f for f in filas if not f["EsExtraordinaria"]],
        incluir_consultorio=False, incluir_unidad=False, incluir_edificio=False,
        combinar_misma_unidad=False, combinar_distintas_unidades=False, monto_fn=_monto,
    )
    _, total_extraordinarias = _lineas_reservas_extraordinarias(
        [f for f in filas if f["EsExtraordinaria"]],
        incluir_consultorio=False, incluir_unidad=False, incluir_edificio=False,
    )
    total_reservas += total_extraordinarias

    # Bug real reportado por la clienta: una llave asignada/devuelta a
    # fin de mes con "Período a imputar" puesto en el SIGUIENTE (default
    # ya resuelto en una ronda anterior, ver `asignar_llave`/`devolver_
    # llave`) quedaba filtrada por `Fecha` real del movimiento en vez de
    # por `LlaveMovimiento.PeriodoImputado` — el depósito nunca aparecía
    # en el período al que en realidad se imputó, solo en el de la fecha
    # real de carga. `COALESCE(..., substr(Fecha, 1, 7))` preserva el
    # comportamiento de siempre para movimientos viejos sin esta columna
    # (de antes de que existiera, todos con `PeriodoImputado IS NULL`).
    llaves = conn.execute(
        "SELECT Tipo, DepositoCobrado, MontoCobrado, DepositoReintegrado, MontoReintegrado "
        "FROM LlaveMovimiento WHERE IdProfesional = ? AND Tipo IN ('Asignación', 'Devolución') "
        "AND COALESCE(PeriodoImputado, substr(Fecha, 1, 7)) = ?",
        (id_profesional, periodo),
    ).fetchall()
    total_llaves = 0.0
    for ll in llaves:
        if ll["Tipo"] == "Asignación" and ll["DepositoCobrado"]:
            total_llaves += ll["MontoCobrado"] or 0.0
        if ll["Tipo"] == "Devolución" and ll["DepositoReintegrado"]:
            total_llaves -= ll["MontoReintegrado"] or 0.0

    total_item_libre = sum(
        c["Monto"] for c in obtener_repositorio(conn, "CargoEspecial").listar(
            IdProfesional=id_profesional, PeriodoImputado=periodo,
        )
        if c["IdLlave"] is None
    )

    total_pagos = sum(
        p["Monto"] for p in conn.execute(
            "SELECT Monto FROM HistorialPagos WHERE IdProfesional = ? AND PeriodoImputado = ?",
            (id_profesional, periodo),
        ).fetchall()
    )

    return total_reservas + total_llaves + total_item_libre + total_pagos


def saldo_actual_aislada(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> float:
    """"Saldo actual" (Centro de mensajería) de un profesional categoría
    A para un período dado: `movimiento_periodo_aislada` (el período en
    sí) más el saldo pendiente del mes anterior — mismo criterio EXACTO
    que el "SALDO A ABONAR" de `mensaje_detalle_reserva_aislada`."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None:
        return 0.0
    saldo_anterior = profesional["SaldoCuentaAnterior"] or 0.0
    return saldo_anterior + movimiento_periodo_aislada(conn, id_profesional, periodo)


def mensaje_detalle_reserva_aislada(
    conn: sqlite3.Connection, *, id_profesional: int, periodo: str,
    incluir_consultorio: bool = True, incluir_unidad: bool = True, incluir_edificio: bool = True,
    combinar_misma_unidad: bool = False, combinar_distintas_unidades: bool = False,
) -> str:
    """"DETALLE RESERVA {MES}" (DC-03, Mensaje 1, categoría A). Por defecto
    (los dos combinar en False) cada reserva aislada aparece en su propia
    línea — es el comportamiento pedido, reserva por reserva. Ver
    `_lineas_reservas_aisladas` para el detalle de qué hace cada combinar.

    Mención del edificio — regla propia de ESTE mensaje, pedido explícito
    de la clienta ("que tengan siempre la dirección a mano"), acotado a
    este caso puntual (no es la "regla del edificio" general de
    `_incluir_edificio_efectivo`, que sigue existiendo para los demás
    mensajes que puedan necesitarla): mira únicamente cuántos edificios
    DISTINTOS aparecen en ESTE mensaje (`edificios_mencionados`, armado
    con las reservas del mes + posteriores), sin importar cuántos haya
    en todo el sistema ni las llaves del profesional.
    - Siempre (si `incluir_edificio` no vino en False y hay al menos un
      edificio involucrado) se agrega arriba de todo el detalle una línea
      "Edificio {nombre}: {Domicilio}, {Localidad}" por cada edificio
      distinto — reemplaza a una versión anterior de esta misma sección
      que vivía al pie del mensaje y solo se mostraba con más de uno.
    - La mención en línea de cada reserva ("- Edificio {nombre}", vía
      `_lugar_reserva`/`incluir_edificio` en `_lineas_reservas_aisladas`/
      `_lineas_reservas_extraordinarias`) solo se agrega si hay MÁS DE UN
      edificio en el mensaje — con uno solo ya quedó aclarado arriba sin
      ambigüedad posible, repetirlo en cada línea es redundante.

    Editable desde "Textos del sistema" (clave
    `mensaje_detalle_reserva_aislada`) — ver `app.negocio.plantillas_
    texto`: solo el encabezado (título + nombre) es texto de plantilla de
    verdad, el resto del cuerpo (armado con loops de reservas/llaves/
    pagos/etc.) se le entrega ya resuelto como la variable
    `{detalle_items}`, nunca editable línea por línea."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None:
        raise ValueError(f"No existe el profesional #{id_profesional}")
    anio, mes = (int(p) for p in periodo.split("-"))

    partes_nombre = [p for p in (profesional["Tratamiento"], profesional["NombrePila"], profesional["Apellido"]) if p]
    lineas: list[str] = []

    filas = conn.execute(
        """
        SELECT ra.IdReservaAislada, ra.Fecha, ra.HoraInicio, ra.HoraFin, ra.AplicaRecargo, ra.EsReubicacion,
               ra.EsExtraordinaria, ra.ItemExtraordinario, ra.MontoExtraordinario,
               c.IdConsultorio, c.NumeroConsultorio,
               COALESCE(ra.ValorHoraAlMomentoDeLaReserva, c.ValorHoraAisladaActual) AS ValorHoraAislada,
               u.IdUnidad, u.Departamento,
               e.IdEdificio, e.Nombre AS NombreEdificio, e.Domicilio, loc.Localidad AS DomicilioLocalidad
        FROM ReservaAislada ra
        JOIN Consultorio c ON c.IdConsultorio = ra.IdConsultorio
        JOIN Unidad u ON u.IdUnidad = c.IdUnidad
        JOIN Edificio e ON e.IdEdificio = u.IdEdificio
        LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad
        WHERE ra.IdProfesional = ? AND ra.Estado = 'Confirmada'
        ORDER BY ra.Fecha, ra.HoraInicio
        """,
        (id_profesional,),
    ).fetchall()

    cfg = conn.execute("SELECT RecargoPorcentajeAisladas FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    recargo_pct = cfg["RecargoPorcentajeAisladas"] if cfg else 0.0

    prefijo_mes = f"{anio:04d}-{mes:02d}-"
    del_mes = [f for f in filas if f["Fecha"].startswith(prefijo_mes)]
    posteriores = [f for f in filas if f["Fecha"] > f"{anio:04d}-{mes:02d}-31"]
    # Reservas del MES ANTERIOR al período de este mensaje, pero todavía
    # iguales o posteriores a la fecha real de hoy — pedido explícito de
    # la clienta: siguen figurando como recordatorio ("ya pasé todo el
    # mes" no aplica para una fecha que ni siquiera llegó), pero SIN
    # importe, porque ese importe ya quedó sumado dentro de "Saldo
    # pendiente mes anterior" (la liquidación de ese período ya se
    # cerró con el avance de mes). Ejemplo de la clienta: parada en
    # diciembre con fecha real 29/11 y reservas de noviembre el 15/11 y
    # el 29/11 — solo la del 29/11 (>= fecha real) entra acá, la del
    # 15/11 (ya pasada de verdad) no se menciona más.
    prefijo_mes_anterior = f"{sumar_meses(periodo, -1)}-"
    hoy_real = fecha_real(conn).isoformat()
    anteriores_recientes = [
        f for f in filas if f["Fecha"].startswith(prefijo_mes_anterior) and f["Fecha"] >= hoy_real
    ]
    # Las extraordinarias se cobran con el ítem de texto libre que tipeó
    # el operador, no con el cálculo hora×tarifa de las demás — se
    # separan ANTES de pasar por `_lineas_reservas_aisladas` (que asume
    # ese cálculo) y se formatean aparte con `_lineas_reservas_
    # extraordinarias`, pero siguen contando para la mención de edificio
    # más abajo (quedan en `del_mes`/`posteriores`/`anteriores_recientes`,
    # sin sacarlas de ahí).
    del_mes_normales = [f for f in del_mes if not f["EsExtraordinaria"]]
    del_mes_extraordinarias = [f for f in del_mes if f["EsExtraordinaria"]]
    posteriores_normales = [f for f in posteriores if not f["EsExtraordinaria"]]
    posteriores_extraordinarias = [f for f in posteriores if f["EsExtraordinaria"]]
    anteriores_recientes_normales = [f for f in anteriores_recientes if not f["EsExtraordinaria"]]
    anteriores_recientes_extraordinarias = [f for f in anteriores_recientes if f["EsExtraordinaria"]]

    # 0. dirección de cada edificio involucrado (anteriores recientes,
    # del mes y posteriores), arriba de todo el detalle — pedido
    # explícito de la clienta: "que tengan siempre la dirección a
    # mano", una línea por edificio mostrado en el texto (ya no solo
    # cuando hay más de uno, como la versión anterior de esta misma
    # sección — que vivía al pie del mensaje). Ver docstring: regla
    # propia de este mensaje, acotada a cuántos edificios distintos
    # aparecen EN ÉL, no a la "regla del edificio" general del sistema.
    edificios_mencionados: dict[int, sqlite3.Row] = {
        f["IdEdificio"]: f for f in anteriores_recientes + del_mes + posteriores
    }
    incluir_edificio_inline = incluir_edificio and len(edificios_mencionados) > 1
    if incluir_edificio and edificios_mencionados:
        for e in edificios_mencionados.values():
            lineas.append(f"Edificio {e['NombreEdificio']}: {e['Domicilio']}, {e['DomicilioLocalidad']}")
        lineas.append("")

    def _monto(f: sqlite3.Row) -> float:
        if f["EsReubicacion"]:
            # compensa una ausencia del mismo profesional en otro horario —
            # no genera cargo (confirmado por el usuario).
            return 0.0
        # Valor congelado al tomar la reserva, no el vigente hoy del
        # consultorio — mismo motivo que `saldo_actual_aislada` más
        # arriba: este detalle tiene que coincidir con lo realmente
        # facturado en la liquidación.
        monto = (f["HoraFin"] - f["HoraInicio"]) * f["ValorHoraAislada"]
        return monto * (1 + recargo_pct / 100) if f["AplicaRecargo"] else monto

    # 1. depósitos/reintegros de llaves del período: unidad primero, edificio después.
    #
    # Bug real reportado por la clienta: una llave asignada/devuelta con
    # "Período a imputar" puesto en el SIGUIENTE (ej. registrada a fin
    # de noviembre para que impute a diciembre) filtraba por `Fecha`
    # real del movimiento en vez de por `LlaveMovimiento.PeriodoImputado`
    # — nunca aparecía en el detalle del mes al que en realidad se
    # imputó. `COALESCE(..., substr(m.Fecha, 1, 7))` preserva el
    # comportamiento de siempre para movimientos viejos sin esta columna.
    llaves = conn.execute(
        """
        SELECT m.*, l.Tipo AS TipoLlave, u.Departamento, e.Nombre AS NombreEdificio
        FROM LlaveMovimiento m
        JOIN Llave l ON l.IdLlave = m.IdLlave
        LEFT JOIN LlaveAcceso la ON la.IdLlaveAcceso = (
            SELECT MIN(IdLlaveAcceso) FROM LlaveAcceso WHERE IdLlave = l.IdLlave
        )
        LEFT JOIN Unidad u ON u.IdUnidad = la.IdUnidad
        LEFT JOIN Edificio e ON e.IdEdificio = la.IdEdificio
        WHERE m.IdProfesional = ? AND m.Tipo IN ('Asignación', 'Devolución')
              AND COALESCE(m.PeriodoImputado, substr(m.Fecha, 1, 7)) = ?
        ORDER BY CASE l.Tipo WHEN 'Unidad' THEN 0 WHEN 'Edificio' THEN 1 ELSE 2 END, m.IdMovimiento
        """,
        (id_profesional, periodo),
    ).fetchall()

    # La línea de depósito/reintegro de llave sigue con la "regla del
    # edificio" general (`_incluir_edificio_efectivo`, llaves activas del
    # profesional) — el pedido de la clienta fue puntual sobre el texto
    # de LA RESERVA, no sobre esta línea, que además puede aparecer sin
    # ninguna reserva en el mensaje (edificios_mencionados vacío no debe
    # apagarla).
    incluir_edificio_llave = _incluir_edificio_efectivo(conn, incluir_edificio, id_profesional)
    total_llaves = 0.0
    for ll in llaves:
        lugar_llave = _lugar_llave(ll, incluir_edificio_llave)
        if ll["Tipo"] == "Asignación" and ll["DepositoCobrado"]:
            monto = ll["MontoCobrado"] or 0.0
            lineas.append(f"+ Depósito por llave {lugar_llave} {_moneda(monto)}")
            total_llaves += monto
        if ll["Tipo"] == "Devolución" and ll["DepositoReintegrado"]:
            monto = ll["MontoReintegrado"] or 0.0
            lineas.append(f"- Reintegro depósito llave {lugar_llave} {_moneda(-monto)}")
            total_llaves -= monto

    # 1.5. recordatorio de reservas del mes anterior todavía no
    # transcurridas (ver más arriba, `anteriores_recientes`) — SIN
    # importe, van antes de las del mes en curso porque son
    # cronológicamente anteriores.
    if anteriores_recientes:
        lineas_anteriores, _ = _lineas_reservas_aisladas(
            anteriores_recientes_normales, incluir_consultorio=incluir_consultorio, incluir_unidad=incluir_unidad,
            incluir_edificio=incluir_edificio_inline, combinar_misma_unidad=combinar_misma_unidad,
            combinar_distintas_unidades=combinar_distintas_unidades,
        )
        lineas_anteriores_extraordinarias, _ = _lineas_reservas_extraordinarias(
            anteriores_recientes_extraordinarias, incluir_consultorio=incluir_consultorio,
            incluir_unidad=incluir_unidad, incluir_edificio=incluir_edificio_inline, mostrar_monto=False,
        )
        # Pedido explícito de la clienta: mismo formato de título que el
        # detalle del mes en curso ("_RESERVAS MES DE {MES}_"), nombrando
        # el mes anterior en vez del genérico "RECORDATORIO MES ANTERIOR"
        # de antes de este pedido.
        mes_anterior = int(prefijo_mes_anterior[5:7])
        lineas += [f"_RESERVAS MES DE {mes_texto(mes_anterior).upper()}_"] + lineas_anteriores + lineas_anteriores_extraordinarias
        # Con el recordatorio del mes anterior presente, el detalle del
        # mes en curso se separa bajo su PROPIO título (mismo formato
        # itálico) para que no se confunda con lo de arriba — sin ningún
        # recordatorio que mostrar, el mensaje vuelve al formato
        # habitual (sin este título, como si el pedido nunca hubiera
        # existido).
        lineas += ["", f"_RESERVAS MES DE {mes_texto(mes).upper()}_"]

    # 2. reservas del mes con valor, cronológicas.
    lineas_reservas, total_reservas = _lineas_reservas_aisladas(
        del_mes_normales, incluir_consultorio=incluir_consultorio, incluir_unidad=incluir_unidad,
        incluir_edificio=incluir_edificio_inline, combinar_misma_unidad=combinar_misma_unidad,
        combinar_distintas_unidades=combinar_distintas_unidades, monto_fn=_monto,
    )
    lineas += lineas_reservas
    lineas_extraordinarias, total_extraordinarias = _lineas_reservas_extraordinarias(
        del_mes_extraordinarias, incluir_consultorio=incluir_consultorio, incluir_unidad=incluir_unidad,
        incluir_edificio=incluir_edificio_inline,
    )
    lineas += lineas_extraordinarias
    total_reservas += total_extraordinarias

    # 3. saldo pendiente/a favor del mes anterior — se omite si es cero.
    saldo_anterior = profesional["SaldoCuentaAnterior"] or 0.0
    if saldo_anterior > 0:
        lineas.append(f"+ Saldo pendiente mes anterior {_moneda(saldo_anterior)}")
    elif saldo_anterior < 0:
        lineas.append(f"- Saldo a favor mes anterior {_moneda(-saldo_anterior)}")

    # 4. ítem libre opcional: CargoEspecial sin llave asociada (ajustes y bonificación
    # unificados, decisión confirmada durante la auditoría).
    items_libres = [
        c for c in obtener_repositorio(conn, "CargoEspecial").listar(IdProfesional=id_profesional, PeriodoImputado=periodo)
        if c["IdLlave"] is None
    ]
    total_item_libre = 0.0
    for c in items_libres:
        signo = "+" if c["Monto"] >= 0 else "-"
        lineas.append(f"{signo} {c['Concepto']} {_moneda(abs(c['Monto']))}")
        total_item_libre += c["Monto"]

    # 5. pagos registrados en el mes en curso: una sola línea con los ajustes ya incluidos
    # (confirmado por el usuario — sin detalle pago por pago).
    #
    # Pedido explícito de la clienta ("que el item que dice 'Pagos
    # registrados en el mes en curso' sea el último de la cuenta, justo
    # antes de la línea que informa el saldo a abonar"): va DESPUÉS del
    # ítem libre de arriba (antes iba justo antes, como paso 4) — todos
    # los demás ítems de la cuenta tienen que quedar por encima.
    #
    # Pedido anterior de la clienta — bug real, encontrado con un pago
    # cargado estando parada en noviembre pero imputado a octubre (mes
    # anterior): filtra por `PeriodoImputado`, NO por `Fecha` (fecha de
    # CARGA del pago en el sistema) — un pago cargado este mes pero
    # imputado a otro período no es "de este mes" para este mensaje.
    pagos = conn.execute(
        "SELECT * FROM HistorialPagos WHERE IdProfesional = ? AND PeriodoImputado = ? ORDER BY Fecha",
        (id_profesional, periodo),
    ).fetchall()
    total_pagos = sum(p["Monto"] for p in pagos)
    if pagos:
        # `Monto` ya viene con signo (negativo = pago recibido, resta de
        # la cuenta — ver `registrar_pago`): sumarlo directo, igual que
        # `total_llaves`/`total_reservas`/`total_item_libre` más arriba.
        # Restarlo (como hacía antes) lo contaba dos veces a favor del
        # profesional en vez de una — bug real, de la mano del anterior:
        # un pago del mes en curso terminaba SUMANDO al saldo a abonar
        # en vez de descontarlo.
        lineas.append(f"- Pagos registrados en mes en curso {_moneda(abs(total_pagos))}")

    # Mismo número exacto que `saldo_actual_aislada` (Centro de
    # mensajería): se llama a esa función en vez de volver a sumar estas
    # mismas partes acá, para que ambos lugares no puedan divergir.
    saldo_a_abonar = saldo_actual_aislada(conn, id_profesional, periodo)
    lineas += ["", f"*SALDO A ABONAR: {_moneda(saldo_a_abonar)}*"]

    if posteriores:
        lineas_posteriores, _ = _lineas_reservas_aisladas(
            posteriores_normales, incluir_consultorio=incluir_consultorio, incluir_unidad=incluir_unidad,
            incluir_edificio=incluir_edificio_inline, combinar_misma_unidad=combinar_misma_unidad,
            combinar_distintas_unidades=combinar_distintas_unidades,
        )
        lineas_posteriores_extraordinarias, _ = _lineas_reservas_extraordinarias(
            posteriores_extraordinarias, incluir_consultorio=incluir_consultorio, incluir_unidad=incluir_unidad,
            incluir_edificio=incluir_edificio_inline,
        )
        lineas += ["", "_RESERVAS POSTERIORES_"] + lineas_posteriores + lineas_posteriores_extraordinarias

    # "PLACAS PARA LOS TIMBRES": pedido explícito de la clienta, para que
    # el profesional sepa en qué posición del tablero de timbres está su
    # placa en cada unidad involucrada en ESTE mensaje (del mes +
    # posteriores) — una línea "+ {Edificio} - {Unidad}: Posición {N}"
    # (mismo signo "+" que el resto de las líneas de detalle del
    # mensaje, pedido explícito — no el "*" usado en un primer intento)
    # por cada unidad donde YA tiene una placa asignada (mismo criterio
    # que `placas.placa_faltante_para_reserva`: cualquier posición de esa
    # unidad asignada a este profesional alcanza). Si no tiene placa en
    # alguna de esas unidades, esa unidad se omite sin avisar nada —el
    # aviso de placa faltante ya existe aparte, al cargar la reserva—; si
    # no tiene en NINGUNA, se omite la sección entera. Título de la
    # sección en itálica ("_PLACAS PARA LOS TIMBRES_", formato WhatsApp,
    # mismo criterio que "_RESERVAS POSTERIORES_" más abajo) — pedido
    # explícito de la clienta, junto con "*DETALLE RESERVA {MES}*" y
    # "_{nombre_profesional}_" en la plantilla (`plantillas_texto.
    # DEFAULT_DETALLE_RESERVA_AISLADA`) y "*SALDO A ABONAR: ...*" en
    # negrita más arriba.
    unidades_mencionadas: dict[int, sqlite3.Row] = {
        f["IdUnidad"]: f for f in anteriores_recientes + del_mes + posteriores
    }
    lineas_placas: list[str] = []
    for u in unidades_mencionadas.values():
        placa = next(
            (p for p in obtener_repositorio(conn, "Placa").listar(IdUnidad=u["IdUnidad"]) if p["IdProfesional"] == id_profesional),
            None,
        )
        if placa is not None:
            lineas_placas.append(f"+ {u['NombreEdificio']} - {u['Departamento']}: Posición {placa['PosicionTablero']}")
    if lineas_placas:
        lineas += ["", "_PLACAS PARA LOS TIMBRES_"] + lineas_placas

    # "PAGOS EN SOBRES IMPUTADOS": pedido explícito de la clienta, en
    # reemplazo de "ÚLTIMA LEVANTADA DE PAGOS EN SOBRES" (misma sección,
    # título e texto nuevos). Esa versión anterior derivaba la fecha/hora
    # del pago MÁS RECIENTE de ESTE profesional con medio "Sobre en
    # buzón" en este período (`HistorialPagos.FechaHoraRecogidaSobres`) —
    # un valor que solo existía si ya se había registrado un pago así, y
    # que variaba de profesional a profesional. El valor correcto es
    # otro, ya usado en `mensaje_recordatorio_fin_de_mes` más arriba:
    # `Configuracion.FechaHoraRecogidaSobres`, el campo GLOBAL de "Pagos"
    # que la clienta edita a mano cada vez que levanta los sobres del
    # buzón, independientemente de que se registre o no un pago en ese
    # momento ("yo lo edito, proceso un pago o no, ese valor queda, es
    # el que se toma") — el mismo corte para todos los profesionales. Se
    # omite la sección si ese campo está vacío (nunca se cargó).
    cfg_sobres = conn.execute(
        "SELECT FechaHoraRecogidaSobres FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    if cfg_sobres and cfg_sobres["FechaHoraRecogidaSobres"]:
        dt = datetime.fromisoformat(cfg_sobres["FechaHoraRecogidaSobres"])
        dia_semana = DIAS_SEMANA[dt.weekday()].lower()
        lineas += [
            "", "_PAGOS EN SOBRES IMPUTADOS_",
            f"+ Se contemplaron en el detalle los pagos depositados hasta el {dia_semana} "
            f"{dt.day:02d}-{dt.month:02d} a las {dt.hour}:{dt.minute:02d}hs.",
        ]

    plantilla = resolver_plantilla(
        conn, "mensaje_detalle_reserva_aislada", DEFAULT_DETALLE_RESERVA_AISLADA,
    )
    return sustituir_variables(plantilla, {
        "mes_mayus": mes_texto(mes).upper(),
        "nombre_profesional": " ".join(partes_nombre).upper(),
        "detalle_items": "\n".join(lineas),
    })


# -------------------------------------------------------- mensajes predefinidos (5.5)
# `sustituir_variables` se mudó a `app.negocio.plantillas_texto` (mismo
# mecanismo, ahora compartido también por los mensajes automáticos
# editables) — se reexporta arriba para no romper a quien ya la
# importaba de acá.
