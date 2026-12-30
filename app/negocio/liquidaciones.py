"""Liquidación mensual de profesionales regulares (Etapa 4, sección 4.5,
afinado por DC-01, DC-05, DC-06, DC-09, DC-11 y aclaraciones directas).

Solo los profesionales categoría R tienen liquidación mensual propia:
- Categoría E: sus horas (bruto, feriados, vacaciones, licencias, aisladas)
  se consolidan en la liquidación del R cabeza de equipo — económicamente
  es como si fueran del R. No se genera liquidación para el E.
- Categoría B: sin liquidación bajo ningún concepto — sus bloques ya están
  bonificados y nunca generan cargo.

Orden de ítems (DC-01 §1.10), con el detalle de cómo se calcula cada uno:

    Bruto (por tramo si cambian horas semanales o consultorio a mitad de
    mes) -> Descuento por horas semanales (por tramo) -> Subtotal reserva
    -> Saldo anterior -> Descuento feriados -> Descuento no laborables ->
    Descuento feriados pendientes del mes anterior -> Descuento vacaciones
    -> Descuento licencias -> Horas regulares agregadas (deferidas del mes
    anterior) -> Feriado trabajado mes anterior -> Feriado trabajado mes en
    curso -> Aisladas mes anterior -> Aisladas mes en curso -> Ajuste por
    saldo atrasado (solo si aplica) -> Cargos especiales -> Cuotas de plan
    de pago -> Total

Tramos (DC-01 §1.1/§1.2): si cambia la cantidad de horas semanales
reservadas (agrega/quita reservas) o el consultorio a mitad de mes, el %
de descuento no es uno solo para todo el bruto — cada día usa el % vigente
ESE día. En vez de "detectar" tramos por separado, se calcula día por día
(que es lo que da el monto exacto sin importar cuántos cambios haya) y
LUEGO se agrupan los días consecutivos con el mismo % y las mismas horas
semanales en tramos, solo para exponer el desglose.

Pérdida del descuento por horas (DC-02/DC-06 §5.1, aclarado en
conversación — ajustado a pedido para que el PDF sea transparente sobre
CUÁNTO descuento se pierde, no solo que se pierde): si el profesional
arrastra saldo por encima de ToleranciaDeudaDescuento, el descuento por
horas semanales se sigue calculando y APLICANDO al bruto normalmente
(`subtotal_reserva` refleja el % real, no 0%) y de inmediato se REVIERTE
con `reversion_descuento` (bruto - subtotal_reserva), que el PDF muestra
como una línea aparte junto al saldo anterior — el efecto neto sobre el
total es el mismo que forzar 0% directamente, pero mostrando el número
real en vez de esconderlo. Si las horas reservadas no alcanzan ningún
tramo con descuento, `reversion_descuento` da 0 sola (bruto ya es igual a
subtotal_reserva) y el PDF omite esa línea. El resto de los ítems que
usan "valor con descuento" calculado EN VIVO (feriados, horas agregadas,
feriado trabajado) SÍ se siguen forzando a 0% cuando se pierde el
descuento — a diferencia del bruto, no hay una línea de reversión para
cada uno de ellos, así que se calculan directamente "sin descuento".
Vacaciones y licencias quedan afuera de esta regla a propósito: su
ValorBonificado ya quedó congelado con el % vigente al momento de
registrarlas (DC-05 §1.3) y acá solo se prorratea ese valor entre los
meses que abarca — no se recalcula con el % de hoy.

Ajuste por saldo atrasado y pérdida de descuento (DC-06 §5.2, corregido en
conversación): las dos cosas se evalúan EN VIVO en cada cálculo, no una
sola vez en el avance de mes. Si el profesional paga algo imputado al mes
anterior que regulariza la situación ANTES de que se le emita y envíe la
liquidación, ni el ajuste ni la pérdida de descuento se aplican — no hace
falta ninguna reversión porque nunca llegaron a calcularse: alcanza con
que `calcular_liquidacion` siempre lea el SaldoCuentaAnterior actual (ya
neto de cualquier pago tardío, ver `pagos.registrar_pago`). El avance de
mes (`avance_mes.py`) solo trasplanta el saldo — no aplica ningún ajuste
por su cuenta.

Feriados — tres situaciones distintas (aclaradas en conversación):
1. Feriado ya conocido dentro del mes en curso: descuento normal, uno por
   día (`descuentos_feriados` / `descuentos_no_laborables`).
2. Feriado agregado a la lista DESPUÉS de emitida la liquidación del mes
   en que cae (ej. feriado extraordinario de último momento): descuento
   pendiente en la liquidación siguiente (`feriados_pendientes`).
3. Profesional que TRABAJA un feriado (en vez de tomarse el descuento):
   cargo aparte (`feriados_trabajados_mes_en_curso` /
   `_mes_anterior`), calculado con el MISMO descuento por horas semanales
   que las horas regulares (corrige DC-01 §1.5, que decía "sin descuento").
   Si se avisa antes de emitir la liquidación del mes del feriado, entra
   ese mismo mes; si se avisa después, se traslada al mes siguiente — la
   señal es FeriadoTrabajado.FechaCarga contra LiquidacionEmitida.
   FechaEmision del mes correspondiente.

SaldoCuentaActual (DC-09 §8): no se pisa con el total de la liquidación.
Se lleva como ledger: cada emisión suma el "monto generado" (todo menos
saldo_anterior) y, si es una reemisión, se resta primero lo que había
aportado la emisión anterior de ese mismo período (delta), para no perder
pagos ya registrados contra el mes en curso (esos pagos NUNCA entran en el
cálculo de la liquidación en sí — se tienen en cuenta recién al cierre del
mes, en el avance de mes).
"""
from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app.negocio.archivos_generados import carpeta_base, carpeta_profesional
from app.negocio.dias import (
    fecha_a_dia_semana,
    fecha_actual,
    parsear_periodo,
    periodo_anterior as calcular_periodo_anterior,
    periodo_operativo_actual,
    primer_dia_mes,
    ultimo_dia_mes,
)
from app.negocio.feriados import feriados_relevantes_periodo, porcentaje_efectivo_fecha_especial
from app.negocio.formato import decimales_total_liquidacion
from app.negocio.valores import horas_semanales_vigentes, obtener_porcentaje_descuento, valor_regular_por_rango_dias
from app.repositorio.registro import obtener_repositorio

CATEGORIAS_CON_LIQUIDACION_MENSUAL = ("R",)


@dataclass
class Tramo:
    fecha_desde: str
    fecha_hasta: str
    horas_semanales: float
    descuento_pct: float
    bruto: float

    @property
    def subtotal(self) -> float:
        return self.bruto * (1 - self.descuento_pct / 100)


@dataclass
class ItemFeriado:
    fecha: str
    tipo: str
    monto: float
    descripcion: str | None = None


@dataclass
class ItemHorasAgregadas:
    id_reserva_regular: int
    id_consultorio: int
    dia_semana: str
    hora_inicio: float
    hora_fin: float
    vigencia_inicio: str
    monto: float


@dataclass
class ItemFeriadoTrabajado:
    id_feriado_trabajado: int
    id_consultorio: int
    fecha: str
    hora_inicio: float
    hora_fin: float
    monto: float


@dataclass
class ItemVacacion:
    id_vacacion: int
    fecha_desde: str
    fecha_hasta: str
    monto: float


@dataclass
class ItemLicencia:
    id_licencia: int
    id_tipo_licencia: int
    fecha_desde: str
    fecha_hasta: str
    monto: float


@dataclass
class ItemAislada:
    id_reserva_aislada: int
    id_consultorio: int
    fecha: str
    hora_inicio: float
    hora_fin: float
    monto: float
    # Solo para una Reserva extraordinaria (#38, segunda vuelta: los R
    # también pueden tenerlas) — el ítem de texto libre cargado a mano,
    # para que el PDF pueda describir el cargo en vez de mostrar "Hora
    # aislada trabajada" sobre algo que no se cobró por hora×tarifa.
    item_extraordinario: str | None = None


@dataclass
class Liquidacion:
    id_profesional: int
    periodo: str
    bruto: float
    horas_semanales: float
    descuento_horas_pct: float
    subtotal_reserva: float
    saldo_anterior: float
    tramos: list[Tramo] = field(default_factory=list)
    pierde_descuento_horas: bool = False
    reversion_descuento: float = 0.0
    descuentos_feriados: list[ItemFeriado] = field(default_factory=list)
    descuentos_no_laborables: list[ItemFeriado] = field(default_factory=list)
    feriados_pendientes: list[ItemFeriado] = field(default_factory=list)
    descuento_vacaciones: list[ItemVacacion] = field(default_factory=list)
    descuento_licencias: list[ItemLicencia] = field(default_factory=list)
    horas_regulares_agregadas: list[ItemHorasAgregadas] = field(default_factory=list)
    feriados_trabajados_mes_anterior: list[ItemFeriadoTrabajado] = field(default_factory=list)
    feriados_trabajados_mes_en_curso: list[ItemFeriadoTrabajado] = field(default_factory=list)
    aisladas_mes_anterior: list[ItemAislada] = field(default_factory=list)
    aisladas_mes_en_curso: list[ItemAislada] = field(default_factory=list)
    ajuste_saldo_atrasado: float = 0.0
    cargos_especiales: list[sqlite3.Row] = field(default_factory=list)
    cuotas_plan: list[sqlite3.Row] = field(default_factory=list)
    # Redondeo del total a un peso entero (Configuracion.
    # DecimalesTotalLiquidacion = 0, ver `app.negocio.formato.
    # decimales_total_liquidacion`): calculado DESPUÉS de armar el resto de
    # la liquidación, con los centavos exactos (a favor o en contra) que
    # hacen falta para que `total` termine en un número entero — un ítem
    # más de la cuenta real, no un redondeo de pantalla.
    ajuste_redondeo: float = 0.0

    @property
    def total_descuento_feriados(self) -> float:
        return sum(i.monto for i in self.descuentos_feriados)

    @property
    def total_descuento_no_laborables(self) -> float:
        return sum(i.monto for i in self.descuentos_no_laborables)

    @property
    def total_feriados_pendientes(self) -> float:
        return sum(i.monto for i in self.feriados_pendientes)

    @property
    def total_horas_regulares_agregadas(self) -> float:
        return sum(i.monto for i in self.horas_regulares_agregadas)

    @property
    def total_feriados_trabajados_mes_anterior(self) -> float:
        return sum(i.monto for i in self.feriados_trabajados_mes_anterior)

    @property
    def total_feriados_trabajados_mes_en_curso(self) -> float:
        return sum(i.monto for i in self.feriados_trabajados_mes_en_curso)

    @property
    def total_descuento_vacaciones(self) -> float:
        return sum(i.monto for i in self.descuento_vacaciones)

    @property
    def total_descuento_licencias(self) -> float:
        return sum(i.monto for i in self.descuento_licencias)

    @property
    def total_aisladas_mes_anterior(self) -> float:
        return sum(i.monto for i in self.aisladas_mes_anterior)

    @property
    def total_aisladas_mes_en_curso(self) -> float:
        return sum(i.monto for i in self.aisladas_mes_en_curso)

    @property
    def total_cargos_especiales(self) -> float:
        """`Monto` ya viene con el signo que le corresponde al Tipo (Débito
        positivo, Crédito negativo — validado al crear el cargo), así que
        alcanza con sumarlo tal cual."""
        return sum(c["Monto"] for c in self.cargos_especiales)

    @property
    def total_cuotas_plan(self) -> float:
        return sum(c["Monto"] for c in self.cuotas_plan)

    @property
    def monto_generado(self) -> float:
        """Todo lo que esta liquidación aporta, SIN el saldo anterior (es lo
        que se acredita a SaldoCuentaActual al emitir)."""
        return (
            self.subtotal_reserva
            + self.reversion_descuento
            - self.total_descuento_feriados
            - self.total_descuento_no_laborables
            - self.total_feriados_pendientes
            - self.total_descuento_vacaciones
            - self.total_descuento_licencias
            + self.total_horas_regulares_agregadas
            + self.total_feriados_trabajados_mes_anterior
            + self.total_feriados_trabajados_mes_en_curso
            + self.total_aisladas_mes_anterior
            + self.total_aisladas_mes_en_curso
            + self.ajuste_saldo_atrasado
            + self.total_cargos_especiales
            + self.total_cuotas_plan
            + self.ajuste_redondeo
        )

    @property
    def sin_actividad(self) -> bool:
        """True solo si NO hay un solo ítem/concepto involucrado este
        período (ni horas regulares activas, ni aisladas, ni cargos, ni
        feriados, ni vacaciones/licencias, ni recargo por atraso) — el
        caso "nada que liquidar de verdad" (ej. Luisina Romano, un R sin
        ninguna actividad). Pedido explícito de la clienta: una
        liquidación que da $0 por pura CASUALIDAD, conciliando ítems
        reales entre sí (ej. un cargo especial que cancela justo el
        bruto del mes), tiene que seguir generándose igual — `sin_
        actividad` distingue ese caso del de "no hay nada" para que
        `emitir_liquidacion(omitir_si_cero=True)` solo omita el segundo."""
        return (
            self.bruto == 0
            and self.horas_semanales == 0
            and not self.aisladas_mes_anterior
            and not self.aisladas_mes_en_curso
            and not self.cargos_especiales
            and not self.cuotas_plan
            and not self.descuentos_feriados
            and not self.descuentos_no_laborables
            and not self.feriados_pendientes
            and not self.horas_regulares_agregadas
            and not self.feriados_trabajados_mes_anterior
            and not self.feriados_trabajados_mes_en_curso
            and not self.descuento_vacaciones
            and not self.descuento_licencias
            and self.ajuste_saldo_atrasado == 0
            and self.reversion_descuento == 0
        )

    @property
    def total(self) -> float:
        return self.saldo_anterior + self.monto_generado


# ------------------------------------------------------------------ utilidades de fecha

def _interseccion(desde_a: str, hasta_a: str, desde_b: str, hasta_b: str) -> tuple[str, str] | None:
    desde = max(desde_a, desde_b)
    hasta = min(hasta_a, hasta_b)
    return (desde, hasta) if desde <= hasta else None


# ------------------------------------------------------------- consolidación categoría E

def ids_consolidados(conn: sqlite3.Connection, id_profesional: int) -> list[int]:
    """El profesional R más todos los E que lo tienen como cabeza de
    equipo (DC-01 §1.1: sus horas se consolidan económicamente en el R)."""
    filas = conn.execute(
        "SELECT IdProfesional FROM Profesional WHERE ProfesionalCabezaEquipo = ? AND CategoriaProfesional = 'E'",
        (id_profesional,),
    ).fetchall()
    return [id_profesional] + [f["IdProfesional"] for f in filas]


def id_profesional_liquidable(conn: sqlite3.Connection, id_profesional: int) -> int | None:
    """El profesional R dueño de la liquidación que corresponde regenerar
    cuando algo de `id_profesional` cambia: él mismo si es R, su cabeza de
    equipo si es E (siempre que ESA sea R), o None si es B (nunca se
    liquida) o no tiene un R al que consolidarse."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None:
        return None
    if profesional["CategoriaProfesional"] == "R":
        return id_profesional
    if profesional["CategoriaProfesional"] == "E" and profesional["ProfesionalCabezaEquipo"]:
        cabeza = obtener_repositorio(conn, "Profesional").obtener(profesional["ProfesionalCabezaEquipo"])
        if cabeza is not None and cabeza["CategoriaProfesional"] == "R":
            return profesional["ProfesionalCabezaEquipo"]
    return None


def regenerar_si_corresponde(conn: sqlite3.Connection, *, id_profesional: int, periodo: str) -> None:
    """DC-08 §3.7/§4.6/§5.4: cargar/modificar/dar de baja una reserva
    regular, registrar vacaciones, o registrar un pago imputado al mes
    anterior tienen que regenerar sola la liquidación del R afectado y
    dejarla marcada como no enviada. Si no hay un R al que regenerarle
    nada, o el período no se puede reemitir (ya hay períodos posteriores
    emitidos), no hay nada que hacer — no es motivo para interrumpir la
    operación principal.

    `emitir_liquidacion` sola solo deja el registro en `LiquidacionEmitida`
    (lo que ya alcanza para que el Centro de mensajería muestre el estado
    correcto) — pero el PDF real en disco quedaba desactualizado, con los
    números de ANTES del cambio que disparó esta regeneración (bug real,
    no solo cosmético: confirmado por la clienta sobre un pago imputado al
    mes anterior). Acá también se genera el PDF nuevo y se actualiza
    `NombreArchivo`/`FechaHoraGeneracion`, mismo criterio exacto que
    `PantallaLiquidacion._emitir` — sin pedir confirmación, igual que el
    resto de esta función, y sin interrumpir nada si todavía no hay
    carpeta base configurada o el profesional no tiene código asignado."""
    id_r = id_profesional_liquidable(conn, id_profesional)
    if id_r is None:
        return
    try:
        id_liquidacion, liquidacion = emitir_liquidacion(
            conn, id_profesional=id_r, periodo=periodo, omitir_si_cero=True,
        )
    except ValueError:
        return
    if carpeta_base(conn) is None:
        return
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_r)
    if profesional is None or not profesional["IdCodigo"]:
        return
    from app.pdf.liquidacion_pdf import generar_pdf_liquidacion  # import tardío: evita el ciclo con este módulo

    # Bug real reportado por la clienta (Profesionales: "en un momento no
    # me tiró el alerta de éxito y luego sí al volver a editarlo"):
    # `generar_pdf_liquidacion` escribe el PDF en disco, y si ese archivo
    # está abierto en otro programa en ese momento (ej. un lector de PDF —
    # escenario común, la clienta suele tenerlo abierto para revisarlo) la
    # escritura tira `PermissionError` (un `OSError`). Esa excepción se
    # propagaba sin atajar hasta el llamador de `regenerar_si_corresponde`
    # (ej. `_al_actualizar_profesional`, en medio de un guardado), que la
    # dejaba sin capturar — abortaba el flujo ANTES del cartel de éxito
    # final, sin ningún aviso visible (PySide6 solo imprime el traceback a
    # la consola, invisible en el .exe empaquetado). Mismo criterio que el
    # resto de esta función: no interrumpir la operación principal (el
    # guardado del profesional, que ya se hizo, ya es un éxito real) por
    # no poder actualizar el PDF en disco — se salta sin más, igual que
    # las otras condiciones de arriba que tampoco regeneran nada.
    try:
        ruta = generar_pdf_liquidacion(conn, liquidacion, str(carpeta_profesional(conn, profesional["IdCodigo"])))
    except OSError:
        return
    obtener_repositorio(conn, "LiquidacionEmitida").actualizar(
        id_liquidacion, NombreArchivo=os.path.basename(ruta),
        FechaHoraGeneracion=datetime.now().isoformat(timespec="seconds"),
    )


# ------------------------------------------------------------------- reservas regulares

def _reservas_regulares_del_dia(
    conn: sqlite3.Connection, ids: list[int], dia: date, ids_excluir: frozenset[int] = frozenset(),
):
    placeholders = ", ".join("?" for _ in ids)
    fecha_iso = dia.isoformat()
    filas = conn.execute(
        f"""
        SELECT rr.IdReservaRegular, rr.HoraInicio, rr.HoraFin, c.ValorHoraRegularActual
        FROM ReservaRegular rr
        JOIN Consultorio c ON c.IdConsultorio = rr.IdConsultorio
        WHERE rr.IdProfesional IN ({placeholders}) AND rr.DiaSemana = ?
          AND rr.VigenciaInicio <= ? AND (rr.VigenciaFin IS NULL OR rr.VigenciaFin >= ?)
        """,
        (*ids, fecha_a_dia_semana(dia), fecha_iso, fecha_iso),
    ).fetchall()
    return [f for f in filas if f["IdReservaRegular"] not in ids_excluir]


def _descuento_pct_en_fecha(
    conn: sqlite3.Connection, ids: list[int], fecha: str, ids_excluir: frozenset[int], pierde_descuento: bool,
) -> float:
    if pierde_descuento:
        return 0.0
    horas = horas_semanales_vigentes(conn, ids, fecha, ids_excluir)
    return obtener_porcentaje_descuento(conn, horas)


def _fecha_emision_enviada_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> str | None:
    """Igual que `_fecha_emision_periodo`, pero solo cuenta como "corte"
    la fecha de la ÚLTIMA emisión de ese período si esa emisión ya quedó
    `EstadoEnvio = 'Enviada'` — si todavía está "No enviada"/"Regenerada
    no enviada", nadie la vio todavía: no hay riesgo en reflejar un
    cambio del mismo mes de una vez (`_ids_reservas_tardias` no tiene
    nada que diferir al mes siguiente). Bug real reportado por la
    clienta (ver "Hilo abierto: batch de 8 pedidos", bug liquidación con
    dos tramos en el mes, CLAUDE.md): emitió noviembre una vez, sin
    enviarla, después cambió a un profesional de consultorio/horario a
    mitad de mes — `regenerar_si_corresponde` (pensado justo para
    reflejar ese cambio al instante) quedaba pisado igual por el
    diferimiento de "tardía", aunque la liquidación de noviembre nunca
    hubiera llegado al profesional."""
    filas = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    if not filas:
        return None
    ultima = max(filas, key=lambda f: f["IdLiquidacion"])
    if ultima["EstadoEnvio"] != "Enviada":
        return None
    return ultima["FechaEmision"]


def _ids_reservas_tardias(
    conn: sqlite3.Connection, ids: list[int], anio: int, mes: int, fecha_corte: str | None,
) -> frozenset[int]:
    """Reservas con Vigencia desde dentro de (anio, mes) CARGADAS después de
    `fecha_corte` (la emisión YA ENVIADA de la liquidación de ese mismo
    mes, ver `_fecha_emision_enviada_periodo`): sus ocurrencias de ese mes
    quedan afuera del bruto y pasan como "horas regulares agregadas" al
    mes siguiente. Vacío si el mes no fue emitido, o si se emitió pero
    todavía no se envió: no hay nada que trasladar.

    Usa `FechaCarga` (cuándo se cargó el registro) para la comparación
    contra `fecha_corte` — NO `VigenciaInicio` (cuándo arranca la
    reserva), que es lo que usaba antes de esta ronda: bug real
    confirmado contra la base real de la clienta (caso R90 Coltro, ver
    comentario de la columna en `schema.sql`) — una reserva cargada CON
    ANTICIPACIÓN (Vigencia desde unos días después de cargarla) ya
    entraba en el bruto del mes en el momento de cargarla (todavía no
    había ninguna emisión ENVIADA que excluirla), pero el mes siguiente
    la volvía a sumar como "agregada" porque su Vigencia desde, por sí
    sola, quedaba después de la fecha en que esa emisión terminó
    enviándose — quedaba cobrada dos veces. `VigenciaInicio BETWEEN`
    sigue decidiendo si la reserva arrancó DENTRO de ese mes (sin
    cambios); la columna que no se mezcla con `FechaCarga` acá."""
    if fecha_corte is None:
        return frozenset()
    placeholders = ", ".join("?" for _ in ids)
    primer = primer_dia_mes(anio, mes).isoformat()
    ultimo = ultimo_dia_mes(anio, mes).isoformat()
    filas = conn.execute(
        f"SELECT IdReservaRegular FROM ReservaRegular WHERE IdProfesional IN ({placeholders}) "
        "AND VigenciaInicio BETWEEN ? AND ? AND FechaCarga IS NOT NULL AND FechaCarga > ?",
        (*ids, primer, ultimo, fecha_corte),
    ).fetchall()
    return frozenset(f["IdReservaRegular"] for f in filas)


def _bruto_y_tramos(
    conn: sqlite3.Connection, ids: list[int], primer_dia: str, ultimo_dia: str,
    ids_excluir: frozenset[int],
) -> list[Tramo]:
    """Recorre día por día el período y agrupa los días consecutivos con
    las mismas horas semanales y el mismo % de descuento en tramos. El
    monto siempre es exacto (se calcula por día); los tramos son solo para
    desglosar el PDF más adelante.

    Siempre usa el % real (no se fuerza a 0% acá aunque el profesional
    pierda el descuento por saldo atrasado) — `calcular_liquidacion` es
    quien revierte ese descuento después con `reversion_descuento`, para
    que el PDF pueda mostrar el número real aplicado y su reversión por
    separado en vez de esconderlo detrás de un "0%"."""
    tramos: list[Tramo] = []
    dia = date.fromisoformat(primer_dia)
    fin = date.fromisoformat(ultimo_dia)
    while dia <= fin:
        fecha_iso = dia.isoformat()
        horas_sem = horas_semanales_vigentes(conn, ids, fecha_iso, ids_excluir)
        pct = obtener_porcentaje_descuento(conn, horas_sem)
        bruto_dia = sum(
            (f["HoraFin"] - f["HoraInicio"]) * f["ValorHoraRegularActual"]
            for f in _reservas_regulares_del_dia(conn, ids, dia, ids_excluir)
        )
        if tramos and tramos[-1].horas_semanales == horas_sem and tramos[-1].descuento_pct == pct:
            tramos[-1].fecha_hasta = fecha_iso
            tramos[-1].bruto += bruto_dia
        else:
            tramos.append(Tramo(
                fecha_desde=fecha_iso, fecha_hasta=fecha_iso,
                horas_semanales=horas_sem, descuento_pct=pct, bruto=bruto_dia,
            ))
        dia += timedelta(days=1)
    return tramos


# --------------------------------------------------------------------------- feriados

def _fecha_emision_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> str | None:
    """Fecha de la última emisión (o reemisión) de la liquidación de ese
    período, o None si ese período todavía no fue emitido."""
    filas = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    fechas = [f["FechaEmision"] for f in filas if f["FechaEmision"]]
    return max(fechas) if fechas else None


def _monto_feriado_dia(
    conn: sqlite3.Connection, ids: list[int], fecha: str, ids_excluir: frozenset[int], pierde_descuento: bool,
    porcentaje_tipo: float = 100.0,
) -> float:
    """Valor descontado de las horas regulares reservadas para ese día de
    feriado, con el % de descuento por horas semanales vigente ese día,
    multiplicado por el % del tipo de fecha (feriado/no laborable)."""
    dia = date.fromisoformat(fecha)
    pct = _descuento_pct_en_fecha(conn, ids, fecha, ids_excluir, pierde_descuento)
    return sum(
        (f["HoraFin"] - f["HoraInicio"]) * f["ValorHoraRegularActual"] * (1 - pct / 100) * (porcentaje_tipo / 100)
        for f in _reservas_regulares_del_dia(conn, ids, dia, ids_excluir)
    )


def _calcular_descuentos_feriados(
    conn: sqlite3.Connection, ids: list[int], anio: int, mes: int,
    ids_excluir: frozenset[int], pierde_descuento: bool,
) -> tuple[list[ItemFeriado], list[ItemFeriado]]:
    feriados = feriados_relevantes_periodo(conn, anio, mes)
    nacionales, no_laborables = [], []
    for feriado in feriados:
        monto = _monto_feriado_dia(
            conn, ids, feriado["Fecha"], ids_excluir, pierde_descuento,
            porcentaje_efectivo_fecha_especial(conn, feriado),
        )
        if monto <= 0:
            continue
        item = ItemFeriado(
            fecha=feriado["Fecha"], tipo=feriado["Tipo"], monto=monto, descripcion=feriado["Descripcion"],
        )
        (nacionales if feriado["Tipo"] == "Feriado nacional" else no_laborables).append(item)
    # Pedido explícito de la clienta ("los veo mezclados", con un ejemplo
    # concreto: el feriado del 9 tiene que ir arriba del 23) — orden
    # cronológico ascendente, sin importar el orden de carga en la tabla
    # de Fechas especiales. Reemplaza el criterio anterior ("de más
    # próximo a hoy arriba a más alejado abajo", que en la práctica daba
    # el más RECIENTE primero — ver docs/historial/liquidaciones.md).
    nacionales.sort(key=lambda i: i.fecha)
    no_laborables.sort(key=lambda i: i.fecha)
    return nacionales, no_laborables


def _calcular_feriados_pendientes(
    conn: sqlite3.Connection, ids: list[int], id_profesional: int, periodo_anterior: str,
    ids_excluir: frozenset[int], pierde_descuento: bool,
) -> list[ItemFeriado]:
    """Feriados del mes anterior agregados a la lista DESPUÉS de que ya se
    había emitido la liquidación de ese mes (ej. feriado extraordinario de
    último momento): el descuento queda pendiente y se suma acá."""
    fecha_emision_ant = _fecha_emision_periodo(conn, id_profesional, periodo_anterior)
    if fecha_emision_ant is None:
        return []
    anio_ant, mes_ant = parsear_periodo(periodo_anterior)
    pendientes = []
    for feriado in feriados_relevantes_periodo(conn, anio_ant, mes_ant):
        if feriado["Fecha"] <= fecha_emision_ant:
            continue  # ya estaba en la lista cuando se emitió esa liquidación
        monto = _monto_feriado_dia(
            conn, ids, feriado["Fecha"], ids_excluir, pierde_descuento,
            porcentaje_efectivo_fecha_especial(conn, feriado),
        )
        if monto > 0:
            pendientes.append(ItemFeriado(
                fecha=feriado["Fecha"], tipo=feriado["Tipo"], monto=monto, descripcion=feriado["Descripcion"],
            ))
    pendientes.sort(key=lambda i: i.fecha)  # mismo criterio que _calcular_descuentos_feriados
    return pendientes


# ------------------------------------------------------------ horas regulares agregadas

def _calcular_horas_regulares_agregadas(
    conn: sqlite3.Connection, ids: list[int], id_profesional: int, periodo: str, pierde_descuento: bool,
) -> list[ItemHorasAgregadas]:
    """Reservas con Vigencia desde dentro del mes anterior, CARGADAS
    después de que su liquidación YA ENVIADA (`_fecha_emision_enviada_
    periodo` — si todavía estaba "No enviada", `calcular_liquidacion` del
    mes anterior ya las cobró de una, ver `_ids_reservas_tardias`, y
    contarlas de nuevo acá sería duplicarlas) se cobran ahora, con el
    mismo descuento por horas semanales que tendrían si se hubieran
    cobrado a tiempo, por las ocurrencias entre su VigenciaInicio y el
    fin de ese mes, sin contar los feriados de ese mes.

    Usa `FechaCarga` para decidir "cargada antes o después" — no
    `VigenciaInicio`, mismo motivo que `_ids_reservas_tardias` (ver su
    docstring y el comentario de la columna en `schema.sql`): tienen que
    usar el MISMO criterio para no duplicar ni perder horas entre el mes
    que las excluye de su propio bruto y el que las vuelve a sumar acá."""
    periodo_anterior = calcular_periodo_anterior(periodo)
    fecha_corte = _fecha_emision_enviada_periodo(conn, id_profesional, periodo_anterior)
    if fecha_corte is None:
        return []

    anio_ant, mes_ant = parsear_periodo(periodo_anterior)
    ultimo_dia_ant = ultimo_dia_mes(anio_ant, mes_ant)
    feriados_ant = {f["Fecha"] for f in feriados_relevantes_periodo(conn, anio_ant, mes_ant)}

    placeholders = ", ".join("?" for _ in ids)
    filas = conn.execute(
        f"""
        SELECT rr.IdReservaRegular, rr.IdConsultorio, rr.DiaSemana, rr.HoraInicio, rr.HoraFin, rr.VigenciaInicio,
               c.ValorHoraRegularActual
        FROM ReservaRegular rr
        JOIN Consultorio c ON c.IdConsultorio = rr.IdConsultorio
        WHERE rr.IdProfesional IN ({placeholders})
          AND rr.VigenciaInicio BETWEEN ? AND ?
          AND rr.FechaCarga IS NOT NULL AND rr.FechaCarga > ?
        """,
        (*ids, primer_dia_mes(anio_ant, mes_ant).isoformat(), ultimo_dia_ant.isoformat(), fecha_corte),
    ).fetchall()

    items = []
    for f in filas:
        dia = date.fromisoformat(f["VigenciaInicio"])
        monto = 0.0
        while dia <= ultimo_dia_ant:
            if fecha_a_dia_semana(dia) == f["DiaSemana"] and dia.isoformat() not in feriados_ant:
                pct = _descuento_pct_en_fecha(conn, ids, dia.isoformat(), frozenset(), pierde_descuento)
                monto += (f["HoraFin"] - f["HoraInicio"]) * f["ValorHoraRegularActual"] * (1 - pct / 100)
            dia += timedelta(days=1)
        if monto > 0:
            items.append(ItemHorasAgregadas(
                id_reserva_regular=f["IdReservaRegular"], id_consultorio=f["IdConsultorio"],
                dia_semana=f["DiaSemana"], hora_inicio=f["HoraInicio"], hora_fin=f["HoraFin"],
                vigencia_inicio=f["VigenciaInicio"], monto=monto,
            ))
    return items


# --------------------------------------------------------------------- feriado trabajado

def _valor_feriado_trabajado(
    conn: sqlite3.Connection, ids: list[int], fila: sqlite3.Row, pierde_descuento: bool, recargo_pct: float,
) -> float:
    horas = fila["HoraFin"] - fila["HoraInicio"]
    pct = _descuento_pct_en_fecha(conn, ids, fila["Fecha"], frozenset(), pierde_descuento)
    monto = horas * fila["ValorHoraRegularActual"] * (1 - pct / 100)
    if fila["AplicaRecargo"]:
        monto *= 1 + recargo_pct / 100
    return monto


def _calcular_feriados_trabajados(
    conn: sqlite3.Connection, ids: list[int], id_profesional: int, periodo: str, pierde_descuento: bool,
    recargo_pct: float,
) -> tuple[list[ItemFeriadoTrabajado], list[ItemFeriadoTrabajado]]:
    """Horas trabajadas en un feriado en vez de tomarse el descuento (DC-01
    §1.5, DC-11 caso 2). Con el mismo descuento por horas semanales que las
    horas regulares. Si se cargó antes de emitir la liquidación del mes del
    feriado entra ese mes; si se cargó después, se traslada al siguiente."""
    placeholders = ", ".join("?" for _ in ids)

    def _filas_del_mes(anio: int, mes: int) -> list[sqlite3.Row]:
        prefijo = f"{anio:04d}-{mes:02d}-"
        return conn.execute(
            f"""
            SELECT ft.IdFeriadoTrabajado, ft.IdConsultorio, ft.Fecha, ft.HoraInicio, ft.HoraFin,
                   ft.AplicaRecargo, ft.FechaCarga, c.ValorHoraRegularActual
            FROM FeriadoTrabajado ft
            JOIN Consultorio c ON c.IdConsultorio = ft.IdConsultorio
            WHERE ft.IdProfesional IN ({placeholders}) AND ft.Fecha LIKE ?
            """,
            (*ids, prefijo + "%"),
        ).fetchall()

    anio, mes = parsear_periodo(periodo)
    fecha_emision_este = _fecha_emision_periodo(conn, id_profesional, periodo)
    mes_en_curso = []
    for f in _filas_del_mes(anio, mes):
        if fecha_emision_este is not None and f["FechaCarga"] > fecha_emision_este:
            continue  # avisado después de emitida: se traslada al mes siguiente
        monto = _valor_feriado_trabajado(conn, ids, f, pierde_descuento, recargo_pct)
        mes_en_curso.append(ItemFeriadoTrabajado(
            id_feriado_trabajado=f["IdFeriadoTrabajado"], id_consultorio=f["IdConsultorio"],
            fecha=f["Fecha"], hora_inicio=f["HoraInicio"], hora_fin=f["HoraFin"], monto=monto,
        ))

    periodo_anterior = calcular_periodo_anterior(periodo)
    anio_ant, mes_ant = parsear_periodo(periodo_anterior)
    fecha_emision_ant = _fecha_emision_periodo(conn, id_profesional, periodo_anterior)
    mes_anterior = []
    if fecha_emision_ant is not None:
        for f in _filas_del_mes(anio_ant, mes_ant):
            if f["FechaCarga"] <= fecha_emision_ant:
                continue  # ya se había avisado a tiempo: entró en la liquidación de ese mes
            monto = _valor_feriado_trabajado(conn, ids, f, pierde_descuento, recargo_pct)
            mes_anterior.append(ItemFeriadoTrabajado(
                id_feriado_trabajado=f["IdFeriadoTrabajado"], id_consultorio=f["IdConsultorio"],
                fecha=f["Fecha"], hora_inicio=f["HoraInicio"], hora_fin=f["HoraFin"], monto=monto,
            ))

    return mes_anterior, mes_en_curso


# --------------------------------------------------------------- vacaciones y licencias

def _fecha_hasta_bonificable_licencia(conn: sqlite3.Connection, licencia: sqlite3.Row) -> str:
    """La licencia puede pedirse por más días de los que su tipo permite
    bonificar (DC-05 §2.3: avisa pero no bloquea, el excedente se cobra
    normal) — `licencias.crear_licencia` ya recorta el cálculo de
    ValorBonificado a esta franja, pero guarda el FechaHasta completo tal
    como se pidió. Hay que rederivar el mismo recorte acá para no prorratear
    contra días que nunca se bonificaron."""
    tipo = obtener_repositorio(conn, "TipoLicencia").obtener(licencia["IdTipoLicencia"])
    dias_max = tipo["DuracionMaximaDias"] if tipo else None
    if not dias_max:
        return licencia["FechaHasta"]
    limite = (date.fromisoformat(licencia["FechaDesde"]) + timedelta(days=dias_max - 1)).isoformat()
    return min(limite, licencia["FechaHasta"])


def _prorratear_valor_bonificado(
    conn: sqlite3.Connection, id_profesional: int, valor_bonificado: float,
    fecha_desde_bonificable: str, fecha_hasta_bonificable: str, primer_dia: str, ultimo_dia: str,
) -> float:
    """Prorratea un ValorBonificado ya congelado (vacaciones o licencias)
    según qué proporción de sus días con reserva regular cae en este
    período. Se prorratea por bruto ponderado por día, no por días
    corridos, para que un período con más horas reservadas un mes que otro
    (ej. cambia de consultorio o de cantidad de días a mitad de la
    vacación) reparta el descuento de forma proporcional y no en partes
    iguales. Nunca recalcula con el % de descuento vigente HOY: usa el
    valor ya congelado al momento de registrar (DC-05 §1.3), que es
    justamente lo que evita perder de vista el tope de cupo o de duración
    máxima ya aplicado en el registro original."""
    if not valor_bonificado:
        return 0.0
    interseccion = _interseccion(fecha_desde_bonificable, fecha_hasta_bonificable, primer_dia, ultimo_dia)
    if interseccion is None:
        return 0.0
    bruto_total = valor_regular_por_rango_dias(conn, id_profesional, fecha_desde_bonificable, fecha_hasta_bonificable)
    if bruto_total <= 0:
        return 0.0
    bruto_interseccion = valor_regular_por_rango_dias(conn, id_profesional, *interseccion)
    return valor_bonificado * (bruto_interseccion / bruto_total)


def _descuento_vacacion_mes(
    conn: sqlite3.Connection, id_profesional: int, vacacion: sqlite3.Row, primer_dia: str, ultimo_dia: str,
) -> tuple[str, str, float] | None:
    """Recorta el `ValorBonificado` ya congelado de una Vacacion al mes de
    liquidación que corresponde, consumiendo el cupo CRONOLÓGICAMENTE
    desde el primer día del período (no prorrateado por partes iguales,
    ni todo en el primer mes): cada mes muestra solo sus propios días
    (la intersección real con el período de vacaciones) y el monto que
    ya "entró" en el cupo hasta ahí. Pedido explícito de la clienta, con
    dos casos testigo reales:

    - Una vacación que entra entera en el cupo (R9 Luz, 25/1 al 7/2)
      reparte el ValorBonificado entre los dos meses según los días
      reales de cada uno (enero: 25/1 al 31/1 con su monto; febrero:
      1/2 al 7/2 con el resto).
    - Una que excede el cupo (R32 Andrea Calle, 13/1 al 22/2) agota el
      cupo íntegro dentro de enero — ese mes muestra 13/1 al 31/1 con
      el ValorBonificado completo, y febrero queda sin ninguna línea
      (nada le queda de cupo). Si quedara un remanente de cupo para
      febrero, esa línea mostraría igual TODOS los días de ausencia de
      ese mes, con el monto limitado a lo que queda de cupo (no se
      recorta la fecha, solo el importe).

    Se recalcula el % de descuento por volumen EN VIVO a partir de la
    reserva regular vigente en la FechaDesde de la vacación — misma
    referencia que usa `vacaciones.recalcular_vacacion` — porque el
    ValorBonificado total guardado ya refleja ese mismo % (y el recorte
    por cupo agotado, si lo hubo); la única pieza que falta para
    reconstruir el acumulado cronológico día a día es ese %."""
    interseccion = _interseccion(vacacion["FechaDesde"], vacacion["FechaHasta"], primer_dia, ultimo_dia)
    if interseccion is None:
        return None
    desde_mes, hasta_mes = interseccion
    total = vacacion["ValorBonificado"] or 0.0
    if not total:
        return None

    horas_semanales = horas_semanales_vigentes(conn, [id_profesional], vacacion["FechaDesde"])
    descuento_pct = obtener_porcentaje_descuento(conn, horas_semanales)

    def _acumulado_hasta(fecha_fin: str) -> float:
        bruto = valor_regular_por_rango_dias(conn, id_profesional, vacacion["FechaDesde"], fecha_fin)
        return min(total, bruto * (1 - descuento_pct / 100))

    dia_antes_mes = (date.fromisoformat(desde_mes) - timedelta(days=1)).isoformat()
    monto = _acumulado_hasta(hasta_mes) - _acumulado_hasta(dia_antes_mes)
    if monto <= 1e-9:
        return None
    return desde_mes, hasta_mes, monto


def _calcular_descuento_vacaciones(
    conn: sqlite3.Connection, ids: list[int], primer_dia: str, ultimo_dia: str,
) -> list[ItemVacacion]:
    """Un ítem por Vacacion (de R y de sus E) que todavía tenga cupo sin
    consumir en este mes de liquidación — ver `_descuento_vacacion_mes`
    para el criterio completo de recorte de fechas y monto. Nunca
    duplica el descuento total: la suma de todos los meses en que
    aparece una misma Vacacion da exactamente su `ValorBonificado`."""
    items = []
    for id_prof in ids:
        for v in obtener_repositorio(conn, "Vacacion").listar(IdProfesional=id_prof):
            resultado = _descuento_vacacion_mes(conn, id_prof, v, primer_dia, ultimo_dia)
            if resultado is None:
                continue
            desde_mes, hasta_mes, monto = resultado
            items.append(ItemVacacion(
                id_vacacion=v["IdVacacion"], fecha_desde=desde_mes, fecha_hasta=hasta_mes, monto=monto,
            ))
    return items


_PATRON_PREFIJO_NUMERO_CODIGO = re.compile(r"^(\D*)(\d+)")


def _clave_orden_codigo_profesional(codigo: str | None) -> tuple:
    """Orden natural de un código de profesional ("R1" antes que "R10") —
    mismo criterio que `clave_orden_codigo` de
    `app.gui.widgets.orden_tabla`, duplicado acá en chico (sin importarlo)
    para no hacer que `negocio` dependa de `gui`. Usado solo para
    desempatar licencias con la misma `FechaDesde` dentro de un mismo
    grupo consolidado (un R y sus E, ver `ids_consolidados`)."""
    texto = (codigo or "").strip()
    coincidencia = _PATRON_PREFIJO_NUMERO_CODIGO.match(texto)
    if not coincidencia:
        return (texto, -1, texto)
    prefijo, numero = coincidencia.groups()
    return (prefijo, int(numero), texto)


def _calcular_descuento_licencias(
    conn: sqlite3.Connection, ids: list[int], primer_dia: str, ultimo_dia: str,
) -> list[ItemLicencia]:
    """Igual criterio que vacaciones (DC-05 §2.4/§2.5), prorrateando contra
    la franja realmente bonificada (hasta el tope de duración máxima del
    tipo si el pedido lo excedió), no contra el FechaHasta completo.

    Pedido explícito de la clienta ("que las licencias se ordenen... de
    más próximo arriba a lo que viene después luego... en caso de
    igualdad de fechas que sea por código de profesional"): se devuelve
    ordenado por `FechaDesde` ascendente y, a igualdad, por el código del
    profesional al que pertenece cada licencia — el mismo orden se
    traslada solo (sin tocar nada en `liquidacion_pdf.py`) porque el PDF
    itera `liquidacion.descuento_licencias` tal cual viene de acá."""
    repo_profesional = obtener_repositorio(conn, "Profesional")
    filas: list[tuple[tuple, ItemLicencia]] = []
    for id_prof in ids:
        profesional = repo_profesional.obtener(id_prof)
        clave_codigo = _clave_orden_codigo_profesional(profesional["IdCodigo"] if profesional else None)
        for l in obtener_repositorio(conn, "Licencia").listar(IdProfesional=id_prof):
            fecha_hasta_bonificable = _fecha_hasta_bonificable_licencia(conn, l)
            monto = _prorratear_valor_bonificado(
                conn, id_prof, l["ValorBonificado"], l["FechaDesde"], fecha_hasta_bonificable, primer_dia, ultimo_dia,
            )
            if monto:
                item = ItemLicencia(
                    id_licencia=l["IdLicencia"], id_tipo_licencia=l["IdTipoLicencia"],
                    fecha_desde=l["FechaDesde"], fecha_hasta=fecha_hasta_bonificable, monto=monto,
                )
                filas.append(((l["FechaDesde"], clave_codigo), item))
    filas.sort(key=lambda t: t[0])
    return [item for _clave, item in filas]


# --------------------------------------------------------------------------- aisladas

def _aisladas_periodo(
    conn: sqlite3.Connection, ids: list[int], anio: int, mes: int, recargo_pct: float, periodo_objetivo: str,
) -> list[ItemAislada]:
    """Un ítem por ReservaAislada confirmada del período (no un total): el
    PDF de liquidación detalla cada una con fecha, horario y consultorio.

    `anio`/`mes` siguen acotando por la fecha REAL de la reserva (mes en
    curso o mes anterior, según desde dónde se llame) — eso decide en
    qué bloque del PDF cae ("a trabajar" vs "trabajada") y de qué mes es
    la tarifa congelada. `periodo_objetivo` (el período que se está
    calculando, "AAAA-MM") es un filtro ADICIONAL: bug real reportado
    por la clienta (caso testigo R51 Laura Garrido) — una reserva
    aislada creada con "Período a imputar" en "Período siguiente" (el
    default para categoría R, `_resolver_periodo_imputar` en
    `app.gui.pantallas.reservas`) de todas formas se contaba en la
    liquidación del mes de SU FECHA si esa liquidación se volvía a
    calcular/emitir después de creada — `ReservaAislada.PeriodoImputado`
    quedaba grabado en la tabla (y se mostraba en la columna "Período
    imputado") pero el motor de cálculo nunca lo leía, solo miraba la
    fecha real. Ahora una fila con `PeriodoImputado` explícito SOLO
    entra en el cálculo del período que dice ese campo (el `WHERE`
    exige que coincida con `periodo_objetivo`) — si coincide con el mes
    de su fecha (caso "actual", el default de categoría A/B y la opción
    no-default de R/E) cae en "mes en curso" como siempre; si es el mes
    siguiente (default de R/E) cae en "mes anterior" DEL PERÍODO
    SIGUIENTE, nunca en el período de su propia fecha. Una fila sin
    `PeriodoImputado` (dato viejo, de antes de que existiera esta
    columna) no se filtra por `periodo_objetivo` en absoluto
    (`PeriodoImputado IS NULL` pasa el `WHERE` siempre) — sigue el
    criterio de siempre, exclusivamente por `Fecha` dentro del mes que
    ya acota `anio`/`mes`.

    El monto usa `ra.ValorHoraAlMomentoDeLaReserva` (congelado al crear
    la reserva, ver `crear_reserva_aislada`) en vez de `Consultorio.
    ValorHoraAisladaActual` — bug real reportado por la clienta: una
    aislada tomada a fin de un mes pero que recién entra en una
    liquidación del mes siguiente (ej. "aisladas_mes_anterior" más
    abajo) usaba, sin esto, la tarifa VIGENTE HOY del consultorio en vez
    de la que tenía la reserva cuando se tomó — con un aumento de por
    medio, el monto quedaba mal ("el valor que se aplica es el valor
    que tiene la reserva en noviembre, no en diciembre"). `COALESCE`
    con el valor en vivo del consultorio solo por las dudas de una fila
    sin backfillear todavía (no debería pasar — la migración lo cubre)."""
    placeholders = ", ".join("?" for _ in ids)
    prefijo = f"{anio:04d}-{mes:02d}-"
    filas = conn.execute(
        f"""
        SELECT ra.IdReservaAislada, ra.IdConsultorio, ra.Fecha, ra.HoraInicio, ra.HoraFin,
               ra.AplicaRecargo, ra.EsReubicacion, ra.EsExtraordinaria, ra.MontoExtraordinario,
               ra.ItemExtraordinario, COALESCE(ra.ValorHoraAlMomentoDeLaReserva, c.ValorHoraAisladaActual)
                   AS ValorHoraAislada
        FROM ReservaAislada ra
        JOIN Consultorio c ON c.IdConsultorio = ra.IdConsultorio
        WHERE ra.IdProfesional IN ({placeholders}) AND ra.Estado = 'Confirmada' AND ra.Fecha LIKE ?
              AND (ra.PeriodoImputado IS NULL OR ra.PeriodoImputado = ?)
        """,
        (*ids, prefijo + "%", periodo_objetivo),
    ).fetchall()

    items = []
    for f in filas:
        if f["EsExtraordinaria"]:
            # Monto manual, ya cargado tal cual al confirmarla — ni
            # hora×tarifa ni el recargo de aisladas corren acá (#38,
            # segunda vuelta: mismo criterio que `crear_reserva_aislada`,
            # que fuerza `AplicaRecargo=False` para estas).
            monto = f["MontoExtraordinario"] or 0.0
        elif f["EsReubicacion"]:
            # compensa una ausencia del mismo profesional en otro horario —
            # ocupa el consultorio pero no genera cargo (confirmado por el usuario).
            monto = 0.0
        else:
            monto = (f["HoraFin"] - f["HoraInicio"]) * f["ValorHoraAislada"]
            if f["AplicaRecargo"]:
                monto *= 1 + recargo_pct / 100
        items.append(ItemAislada(
            id_reserva_aislada=f["IdReservaAislada"], id_consultorio=f["IdConsultorio"], fecha=f["Fecha"],
            hora_inicio=f["HoraInicio"], hora_fin=f["HoraFin"], monto=monto,
            item_extraordinario=f["ItemExtraordinario"] if f["EsExtraordinaria"] else None,
        ))
    return items


# ------------------------------------------------------------------------------ cálculo

def fecha_limite_plazo_extendido(conn: sqlite3.Connection, profesional: sqlite3.Row, periodo: str) -> date | None:
    """La fecha límite EFECTIVA del plazo de pago extendido de este
    profesional para `periodo`, o `None` si no tiene ninguna fuente
    configurada. Dos fuentes posibles (ver `plazo_extendido_vigente`,
    que delega en esta función): `PlazoPagoExtendido` materializado, si
    todavía no venció; si no, `DiaPlazoExtendidoAutomatico` resuelto
    contra el día del `periodo` (vigente o no — quien llama decide qué
    hacer con una fecha ya vencida, ej. mostrarla igual en el mensaje de
    violeta mientras se resuelve la transición a marrón).

    Extraída de `plazo_extendido_vigente` para que el mensaje de
    WhatsApp de violeta (`app.negocio.mensajes.mensaje_plazo_extendido`)
    pueda mostrar la fecha límite real sin duplicar este cálculo."""
    anio, mes = parsear_periodo(periodo)
    hoy = fecha_actual(conn)
    plazo_extendido = profesional["PlazoPagoExtendido"]
    if plazo_extendido:
        try:
            fecha_materializada = date.fromisoformat(plazo_extendido)
            if fecha_materializada >= hoy:
                return fecha_materializada
        except ValueError:
            pass
    dia_automatico = profesional["DiaPlazoExtendidoAutomatico"]
    if dia_automatico:
        return date(anio, mes, min(int(dia_automatico), ultimo_dia_mes(anio, mes).day))
    return None


def plazo_extendido_vigente(conn: sqlite3.Connection, profesional: sqlite3.Row, periodo: str) -> bool:
    """¿Tiene este profesional un plazo de pago extendido vigente (hoy
    operativo <= la fecha límite) para `periodo`? Dos fuentes posibles,
    cualquiera de las dos alcanza (no hace falta que las dos coincidan):

    - `PlazoPagoExtendido` ya materializado (cargado a mano desde Centro
      de mensajería, o por `_aplicar_plazos_extendidos_automaticos` al
      avanzar de mes) — se usa tal cual.
    - `DiaPlazoExtendidoAutomatico` de la ficha, resuelto DIRECTO contra
      el día del `periodo` consultado (no el de cuando se materializó
      `PlazoPagoExtendido` la última vez): bug real confirmado contra la
      base de la clienta — R38/R54 tenían el día configurado en la
      ficha pero `PlazoPagoExtendido` seguía en NULL para el período
      vigente (el campo configurado después del último avance de mes, o
      nunca materializado por algún motivo, no llega a tiempo si solo se
      mira el campo materializado).

    Extraída de `calcular_liquidacion` (que la usaba solo inline) para
    que `app.negocio.mensajeria.color_profesional` (color violeta)
    comparta exactamente el mismo criterio — antes solo miraba
    `PlazoPagoExtendido`, así que un R con el día automático configurado
    pero sin ese campo materializado nunca se veía violeta en Centro de
    mensajería aunque `calcular_liquidacion` ya lo tratara como vigente."""
    hoy = fecha_actual(conn)
    fecha_limite = fecha_limite_plazo_extendido(conn, profesional, periodo)
    return fecha_limite is not None and fecha_limite >= hoy


def calcular_liquidacion(conn: sqlite3.Connection, *, id_profesional: int, periodo: str) -> Liquidacion:
    """Calcula (sin persistir) la liquidación mensual de un profesional R
    para el período `periodo` (formato 'AAAA-MM'). Consolida automática-
    mente las horas de los profesionales E que lo tienen como cabeza de
    equipo."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None:
        raise ValueError(f"No existe el profesional #{id_profesional}")
    if profesional["CategoriaProfesional"] not in CATEGORIAS_CON_LIQUIDACION_MENSUAL:
        raise ValueError(
            "Solo los profesionales categoría R tienen liquidación mensual propia "
            "(categoría E se consolida en la de su R, categoría B nunca se liquida)"
        )

    ids = ids_consolidados(conn, id_profesional)
    anio, mes = parsear_periodo(periodo)
    anio_ant, mes_ant = parsear_periodo(calcular_periodo_anterior(periodo))
    primer_dia_periodo = primer_dia_mes(anio, mes).isoformat()
    ultimo_dia_periodo = ultimo_dia_mes(anio, mes).isoformat()

    saldo_anterior = profesional["SaldoCuentaAnterior"] or 0.0
    cfg = conn.execute(
        "SELECT ToleranciaDeudaDescuento, PorcentajeAjusteSaldoAtrasado, RecargoPorcentajeAisladas "
        "FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    tolerancia = cfg["ToleranciaDeudaDescuento"] if cfg else 0.0
    ajuste_pct = cfg["PorcentajeAjusteSaldoAtrasado"] if cfg else 0.0
    recargo_pct = cfg["RecargoPorcentajeAisladas"] if cfg else 0.0
    saldo_sigue_atrasado = saldo_anterior > tolerancia
    # DC-06 §5.2: si un pago imputado a este período puntual hizo que el
    # saldo volviera a estar dentro de tolerancia, pero el operador eligió
    # NO restablecer el descuento por horas semanales (`pagos.
    # suspender_descuento_periodo`), se seguía perdiendo igual para esta
    # liquidación remanente. La marca es por período: no arrastra a otros
    # meses. El ajuste por saldo atrasado (más abajo) NO se ve afectado por
    # esta decisión — depende solo del saldo real, nunca se "restablece".
    # Bug real reportado por la clienta (caso testigo R38/R54, con la
    # base real adjunta: "tienen plazo extendido hasta el día 15
    # configurado en su ficha, me genera la liquidación con recargos y
    # reversión de descuentos, eso recién lo tiene que aplicar cuando
    # vence ese plazo extendido"): mientras el profesional tenga un
    # plazo extendido vigente (hoy operativo <= la fecha límite), el
    # saldo atrasado NO cuenta todavía para esta liquidación — ni el
    # recargo (`ajuste_saldo_atrasado`, más abajo) ni la reversión del
    # descuento por horas semanales le pisan nada mientras dure la
    # gracia. Dos fuentes posibles para esa fecha límite, cualquiera de
    # las dos alcanza (no hace falta que las dos coincidan):
    # - `PlazoPagoExtendido` ya materializado (cargado a mano desde
    #   Centro de mensajería, o por `_aplicar_plazos_extendidos_
    #   automaticos` al avanzar de mes) — se usa tal cual.
    # - `DiaPlazoExtendidoAutomatico` de la ficha, resuelto directo
    #   contra el día del PERÍODO que se está liquidando (`anio`/`mes`
    #   de esta función, no el de cuando se materializó `PlazoPagoExtendido`
    #   la última vez): bug real confirmado contra la base de la
    #   clienta — R38/R54 tenían el día configurado en la ficha pero
    #   `PlazoPagoExtendido` seguía en NULL para el período vigente (el
    #   campo configurado después del último avance de mes, o nunca
    #   materializado por algún motivo, no llega a tiempo para la
    #   liquidación de ESTE período si solo se mira el campo
    #   materializado) — sin este segundo chequeo, el plazo configurado
    #   en la ficha queda sin efecto hasta el próximo avance de mes.
    # Una vez vencido el plazo (cualquiera de los dos, o ninguno
    # configurado, el caso de siempre), vuelve a evaluarse por
    # tolerancia tal cual. `limpiar_plazos_vencidos_o_regularizados`
    # (`mensajeria.py`) sigue limpiando `PlazoPagoExtendido` solo al
    # vencer o regularizarse el saldo, sin tocar — es un mecanismo
    # aparte, para la coloración del Centro de mensajería.
    if plazo_extendido_vigente(conn, profesional, periodo):
        saldo_sigue_atrasado = False
    pierde_descuento = saldo_sigue_atrasado or profesional["DescuentoSuspendidoPeriodo"] == periodo
    # Ajuste por saldo atrasado (DC-06 §5.2): se evalúa en vivo sobre el
    # saldo real. Si un pago imputado al mes anterior ya regularizó la
    # situación antes de calcular esto, saldo_anterior bajó y no aplica —
    # no hace falta ninguna reversión posterior, y la suspensión manual del
    # descuento por horas no lo reactiva.
    ajuste_saldo_atrasado = saldo_anterior * ajuste_pct / 100 if saldo_sigue_atrasado else 0.0

    fecha_emision_este_periodo = _fecha_emision_enviada_periodo(conn, id_profesional, periodo)
    ids_tardias = _ids_reservas_tardias(conn, ids, anio, mes, fecha_emision_este_periodo)

    tramos = _bruto_y_tramos(conn, ids, primer_dia_periodo, ultimo_dia_periodo, ids_tardias)
    bruto = sum(t.bruto for t in tramos)
    subtotal_reserva = sum(t.subtotal for t in tramos)
    # El descuento por horas semanales se aplica siempre (ver _bruto_y_tramos)
    # y, si se pierde por saldo atrasado, se revierte acá — da 0 solo si las
    # horas reservadas no alcanzan ningún tramo con descuento real.
    reversion_descuento = (bruto - subtotal_reserva) if pierde_descuento else 0.0

    descuentos_feriados, descuentos_no_laborables = _calcular_descuentos_feriados(
        conn, ids, anio, mes, ids_tardias, pierde_descuento
    )
    feriados_pendientes = _calcular_feriados_pendientes(
        conn, ids, id_profesional, calcular_periodo_anterior(periodo), ids_tardias, pierde_descuento
    )
    horas_regulares_agregadas = _calcular_horas_regulares_agregadas(
        conn, ids, id_profesional, periodo, pierde_descuento
    )
    feriados_trab_anterior, feriados_trab_actual = _calcular_feriados_trabajados(
        conn, ids, id_profesional, periodo, pierde_descuento, recargo_pct
    )
    descuento_vacaciones = _calcular_descuento_vacaciones(conn, ids, primer_dia_periodo, ultimo_dia_periodo)
    descuento_licencias = _calcular_descuento_licencias(conn, ids, primer_dia_periodo, ultimo_dia_periodo)

    aisladas_mes_anterior = _aisladas_periodo(conn, ids, anio_ant, mes_ant, recargo_pct, periodo)
    aisladas_mes_en_curso = _aisladas_periodo(conn, ids, anio, mes, recargo_pct, periodo)

    cargos_especiales = obtener_repositorio(conn, "CargoEspecial").listar(
        IdProfesional=id_profesional, PeriodoImputado=periodo
    )
    # pp.CantidadCuotas sumada para #37 (PDF de liquidación: "Cuota N/Total
    # del plan de pagos" en vez de "Cuota N" a secas).
    cuotas_plan = conn.execute(
        """
        SELECT cp.*, pp.CantidadCuotas FROM CuotaPlan cp
        JOIN PlanPago pp ON pp.IdPlan = cp.IdPlan
        WHERE pp.IdProfesional = ? AND cp.PeriodoImputado = ? AND cp.Pagado = 0
        """,
        (id_profesional, periodo),
    ).fetchall()

    liquidacion = Liquidacion(
        id_profesional=id_profesional, periodo=periodo, bruto=bruto,
        horas_semanales=tramos[0].horas_semanales if tramos else 0.0,
        descuento_horas_pct=tramos[0].descuento_pct if tramos else 0.0,
        subtotal_reserva=subtotal_reserva, saldo_anterior=saldo_anterior, tramos=tramos,
        pierde_descuento_horas=pierde_descuento, reversion_descuento=reversion_descuento,
        descuentos_feriados=descuentos_feriados, descuentos_no_laborables=descuentos_no_laborables,
        feriados_pendientes=feriados_pendientes,
        descuento_vacaciones=descuento_vacaciones, descuento_licencias=descuento_licencias,
        horas_regulares_agregadas=horas_regulares_agregadas,
        feriados_trabajados_mes_anterior=feriados_trab_anterior,
        feriados_trabajados_mes_en_curso=feriados_trab_actual,
        aisladas_mes_anterior=aisladas_mes_anterior, aisladas_mes_en_curso=aisladas_mes_en_curso,
        ajuste_saldo_atrasado=ajuste_saldo_atrasado,
        cargos_especiales=cargos_especiales, cuotas_plan=cuotas_plan,
    )
    # Redondeo del total a un peso entero (ver docstring de `Liquidacion.
    # ajuste_redondeo`): se calcula al final, con `ajuste_redondeo` todavía
    # en 0 (así `.total` da el valor exacto, con centavos) — la diferencia
    # contra el entero más cercano queda como un ítem más de la cuenta.
    if decimales_total_liquidacion(conn) == 0:
        total_exacto = liquidacion.total
        liquidacion.ajuste_redondeo = round(total_exacto) - total_exacto
    return liquidacion


def recargo_pendiente_de_revertir(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> float:
    """Pedido explícito de la clienta (caso testigo X39 Casagrande): al
    pasar un profesional de R a otra categoría, si la última liquidación
    emitida de este período TODAVÍA NO SE ENVIÓ, y esa última emisión ya
    le acreditó un recargo por saldo atrasado (`ajuste_saldo_atrasado`,
    un concepto exclusivo de categoría R — `calcular_liquidacion`
    rechaza cualquier otra), hay que revertirlo del saldo antes de que
    deje de ser R: ese recargo nunca debería haber corrido para la
    categoría nueva. Devuelve el importe a revertir (0.0 si no hay nada
    que revertir). Debe llamarse ANTES de guardar el cambio de categoría
    — necesita que el profesional siga siendo R en la base para poder
    recalcular.

    Si la última emisión YA se envió, devuelve 0.0 a propósito: el
    recargo ya quedó comunicado en un documento real, revertirlo sin
    que nadie se entere sería tan riesgoso como el bug que originó este
    pedido — corregirlo ahí es una decisión manual (mismo criterio que
    R81 Matesanz, ver CLAUDE.md)."""
    filas = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    if not filas:
        return 0.0
    ultima = max(filas, key=lambda f: f["IdLiquidacion"])
    if ultima["EstadoEnvio"] == "Enviada":
        return 0.0
    liquidacion = calcular_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    return liquidacion.ajuste_saldo_atrasado


class LiquidacionCeroError(ValueError):
    """Señala que la liquidación calculada da $0 (nada que facturar ni
    saldo pendiente) — `emitir_liquidacion` no persiste ninguna fila
    nueva en ese caso. Subclase de `ValueError` a propósito: todo
    llamador que ya atrapaba `ValueError` alrededor de `emitir_
    liquidacion` (`regenerar_si_corresponde`, Centro de mensajería) sigue
    manejando este caso sin ningún cambio adicional."""


def emitir_liquidacion(
    conn: sqlite3.Connection, *, id_profesional: int, periodo: str, fecha_emision: str | None = None,
    nombre_archivo: str | None = None, omitir_si_cero: bool = False,
) -> tuple[int, Liquidacion]:
    """Calcula la liquidación, la persiste en LiquidacionEmitida y acredita
    lo generado a SaldoCuentaActual. No toca SaldoCuentaAnterior (eso es
    responsabilidad del avance de mes). Si ya había una emisión previa para
    el mismo período, se acredita solo el DELTA contra esa emisión, para no
    perder pagos ya registrados contra el mes en curso mientras tanto.

    Pedido explícito de la clienta ("que las liquidaciones que dan cero no
    se generen"): caso testigo Luisina Romano — una profesional categoría R
    sin reservas ni saldo quedaba con liquidaciones en $0 generándose una y
    otra vez, cada vez que algún disparador SILENCIOSO "regenera todas las
    ya emitidas del período" (aumentos, cambios de configuración que
    afectan el saldo) volvía a tocarla, sin que hubiera ninguna forma de
    que el sistema "dejara de generarle" mientras siguiera categorizada R.

    `omitir_si_cero=True` (default `False`, no cambia nada para ningún
    llamador existente que no lo pase): si `liquidacion.total` (el mismo
    importe de "Liquidación a abonar" del PDF, ya con el redondeo aplicado)
    da $0, no se crea ninguna fila nueva en `LiquidacionEmitida` ni se
    acredita nada a `SaldoCuentaActual` — se levanta `LiquidacionCeroError`
    en su lugar. Puntual a propósito: solo lo pasan los disparadores
    SILENCIOSOS/en lote que re-tocan a TODO profesional con una emisión
    previa sin que el operador haya pedido nada puntual para ese
    profesional (`regenerar_si_corresponde`, y por extensión cualquier
    pantalla que lo use para una regeneración en cadena — Configuración
    general, Porcentajes de días especiales — más los dos barridos de
    `confirmar_aumento`/`deshacer_ultimo_aumento`). Una acción EXPLÍCITA
    del operador sobre un profesional puntual ("Emitir liquidaciones",
    tildar "Enviada" en Centro de mensajería) NUNCA pasa este parámetro —
    un profesional "verde" (al día, $0) tiene que poder marcarse Enviada
    igual que cualquier otro, para pasar a gris; bloquear esa emisión
    rompería ese flujo real, confirmado con la suite de tests existente
    (`test_marcar_enviada_emite_liquidacion_genera_pdf_y_baja_a_gris` y
    análogos, todos con un profesional "verde" en $0 real). Un profesional
    con saldo pendiente real (aunque no haya generado nada este mes) sigue
    emitiéndose normalmente en cualquier caso — el chequeo es sobre el
    TOTAL a abonar, no sobre lo generado en el período, para no ocultar
    una deuda real arrastrada.

    Refinamiento explícito de la clienta sobre el pedido original ("las
    liquidaciones que dan cero, no generar/persistir siempre y cuando no
    haya horarios activos ni otros conceptos... si hay ítems involucrados
    ahí sí generarla igual"): además de las dos condiciones de arriba, se
    exige `liquidacion.sin_actividad` — un $0 que surge de pura
    CASUALIDAD, conciliando ítems reales entre sí (ej. un cargo especial
    que cancela justo el bruto del mes), tiene que seguir generándose
    igual. Solo se omite el caso de verdad vacío (ningún ítem/concepto
    involucrado este período), mismo caso testigo Luisina Romano.

    EsReemision y EstadoEnvio se derivan solos de si ya existía una emisión
    previa para este período (DC-09 §2.1/2.2): si la última ya estaba
    Enviada, la nueva entra como "Regenerada no enviada"; si no, entra como
    "No enviada" (primera vez o todavía pendiente).

    No se puede reemitir un período si ya hay liquidaciones de períodos
    posteriores YA ALCANZADOS por el período operativo (DC-08 §6.2:
    "nunca se puede generar una liquidación de un mes anterior ya
    cerrado"): reabrirlo pisaría con valores de hoy un período que un mes
    posterior ya pudo haber usado como base para sus propios "feriados/
    horas pendientes", duplicando ese descuento.

    Bug real reportado por la clienta: cargar/editar una reserva aislada
    de un mes futuro (ej. diciembre, parado en noviembre) con "Período a
    imputar" = actual dispara `regenerar_si_corresponde` para ESE mes
    futuro (`_resolver_periodo_imputar`, `reservas.py`) — crea una
    `LiquidacionEmitida` de diciembre que es pura previsualización,
    ningún avance de mes la "cerró" todavía. Esa fila bloqueaba reemitir
    noviembre (el período EN CURSO) con el mensaje de "ya hay períodos
    posteriores", pensado para un mes posterior realmente cerrado, no
    para una preview de un mes que ni siquiera llegó. Se acota la
    consulta a `Periodo <= periodo_operativo_actual`: solo cuenta un
    período posterior si el período operativo ya lo alcanzó (ahí sí pudo
    haber usado el período que se quiere reabrir como base de cálculo).

    Segunda vuelta del mismo bug, reportada por la clienta como "saldo
    actual" inflado en algunos profesionales: esa misma
    `LiquidacionEmitida` de diciembre — pura previsualización, sin
    cerrar — SÍ acreditaba su monto a `SaldoCuentaActual`, que en ese
    momento todavía representa SOLO noviembre (el período en curso
    real). El profesional terminaba con los dos meses sumados en el
    mismo campo hasta el próximo avance de mes. Por eso la acreditación
    de más abajo también se acota a `periodo <= periodo_operativo_
    actual`: una preview de un mes que todavía no llegó deja su
    `LiquidacionEmitida`/PDF al día (para que el profesional pueda verla
    si la pide) pero no toca el saldo real todavía — ese crédito llega
    solo, con el delta de siempre, cuando el avance de mes alcance ese
    período y alguien la vuelva a emitir (ya con `SaldoCuentaActual`
    recién puesto en 0 para ese mes)."""
    repo_liq = obtener_repositorio(conn, "LiquidacionEmitida")
    if conn.execute(
        "SELECT 1 FROM LiquidacionEmitida WHERE IdProfesional = ? AND Periodo > ? AND Periodo <= ? LIMIT 1",
        (id_profesional, periodo, periodo_operativo_actual(conn)),
    ).fetchone():
        raise ValueError(
            f"No se puede reemitir la liquidación de {periodo}: ya hay liquidaciones de períodos "
            "posteriores emitidas para este profesional"
        )
    previas = repo_liq.listar(IdProfesional=id_profesional, Periodo=periodo)
    monto_generado_anterior = 0.0
    estado_envio = "No enviada"
    if previas:
        ultima = max(previas, key=lambda f: f["IdLiquidacion"])
        monto_generado_anterior = ultima["MontoGenerado"] or 0.0
        if ultima["EstadoEnvio"] == "Enviada":
            estado_envio = "Regenerada no enviada"

    liquidacion = calcular_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)

    # El chequeo exige TAMBIÉN que el delta a acreditar sea $0 (no solo el
    # total): si `monto_generado` cambió de verdad contra la emisión
    # anterior (ej. de $5000 a $0 porque se dio de baja la reserva), saltear
    # la emisión dejaría `SaldoCuentaActual` desactualizado para siempre —
    # saltear tiene que ser inofensivo, nunca esconder un cambio real. Y
    # `sin_actividad` (pedido explícito de la clienta, aclarando el pedido
    # original): una liquidación que da $0 por pura CASUALIDAD, conciliando
    # ítems reales entre sí, tiene que seguir generándose igual — solo se
    # omite si de verdad no hay un solo concepto involucrado este período.
    if (
        omitir_si_cero
        and round(liquidacion.total, 2) == 0
        and round(liquidacion.monto_generado - monto_generado_anterior, 2) == 0
        and liquidacion.sin_actividad
    ):
        raise LiquidacionCeroError(
            f"La liquidación de {periodo} da $0 (nada que facturar ni saldo pendiente) — no se generó."
        )

    id_liquidacion = repo_liq.crear(
        IdProfesional=id_profesional, Periodo=periodo, FechaEmision=fecha_emision,
        NombreArchivo=nombre_archivo, EsReemision=int(bool(previas)), EstadoEnvio=estado_envio,
        MontoGenerado=liquidacion.monto_generado,
    )

    if periodo <= periodo_operativo_actual(conn):
        delta = liquidacion.monto_generado - monto_generado_anterior
        repo_prof = obtener_repositorio(conn, "Profesional")
        profesional = repo_prof.obtener(id_profesional)
        repo_prof.actualizar(id_profesional, SaldoCuentaActual=(profesional["SaldoCuentaActual"] or 0.0) + delta)

    return id_liquidacion, liquidacion


def marcar_estado_envio(conn: sqlite3.Connection, *, id_profesional: int, periodo: str, enviada: bool) -> None:
    """Check "enviada" del centro de mensajería (sección 6.2): "marcable y
    reversible", habilita la situación 2/4 de esa liquidación. Actúa sobre
    la última emisión del período — no hay otra a la que pueda referirse
    un check que vive fuera de la pantalla de liquidación."""
    repo_liq = obtener_repositorio(conn, "LiquidacionEmitida")
    previas = repo_liq.listar(IdProfesional=id_profesional, Periodo=periodo)
    if not previas:
        raise ValueError(f"Todavía no se emitió ninguna liquidación de {periodo} para este profesional.")
    ultima = max(previas, key=lambda f: f["IdLiquidacion"])
    repo_liq.actualizar(ultima["IdLiquidacion"], EstadoEnvio="Enviada" if enviada else "No enviada")
