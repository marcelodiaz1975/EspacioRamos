"""Pagos, cargos especiales y planes de pago (secciones 3.6, 3.15 y 3.23,
planes afinados por DC-09 §3).

CargoEspecial es el mecanismo genérico para los ítems manuales que después
aparecen en la liquidación (sección 4.5): ajustes, depósito/reintegro de
llave (IdLlave), ítems libres y feriados trabajados avisados con horas ya
calculadas manualmente. No hace falta un modelo separado para cada uno,
alcanza con Tipo (Débito/Crédito), Concepto y el período que imputan.

PlanPago admite refinanciación con interés simple (todas las cuotas
tienen el mismo importe): MontoTotalAPagar = MontoRefinanciado × (1 +
PorcentajeInteresMensual/100 × CantidadCuotas). Solo puede haber un plan
Activo por profesional a la vez — para otro hay que cancelar o refinanciar
el existente.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from app.negocio.dias import fecha_actual, periodo_actual, sumar_meses
from app.negocio.mensajes import movimiento_periodo_aislada
from app.repositorio.registro import obtener_repositorio

TIPOS_CARGO = ("Débito", "Crédito")

# #42: antes solo existía la distinción implícita "con llave" (IdLlave) /
# "sin llave" (todo lo demás, mostrado como un único "ítem libre" en el
# PDF). Ajuste y Bonificación se separan como subtipos propios dentro de
# ese "sin llave" — "Depósito de llave" sigue siendo exclusivo de
# `app.negocio.llaves` (nunca se elige a mano desde el formulario de
# Cargos especiales, se deriva solo de `id_llave`). Orden fijo: es el
# mismo que agrupa `app.pdf.liquidacion_pdf._items_cuenta`.
SUBTIPOS_CARGO = ("Depósito de llave", "Ajuste", "Bonificación", "Ítem libre")


def _capitalizar(texto: str) -> str:
    texto = texto.strip()
    return texto[:1].upper() + texto[1:] if texto else texto


def resolver_profesional_para_cargo(conn: sqlite3.Connection, id_profesional: int) -> int:
    """Devuelve el id de profesional al que REALMENTE corresponde
    imputar un cargo/pago — compartida por `registrar_pago` y
    `crear_cargo_especial` (y, de rebote, por los depósitos/reintegros
    de llave de `app.negocio.llaves`, que llaman a `crear_cargo_
    especial` internamente, así que no necesitan su propio chequeo).

    Confirmado por la clienta sobre las seis categorías de Profesional:
    - **R/A/X**: a sí mismo — son las únicas con cuenta propia.
    - **E**: a su cabeza de equipo (tiene que ser un R válido). Nada lee
      nunca el saldo propio de un E: `liquidaciones.
      CATEGORIAS_CON_LIQUIDACION_MENSUAL` es solo `("R",)`, y
      `calcular_liquidacion` filtra `CargoEspecial` por el IdProfesional
      exacto del R que se está liquidando, no por los ids consolidados
      del equipo — un cargo o pago dejado en el E quedaría huérfano
      para siempre, sin que nadie se entere ni lo cobre.
    - **B**: nunca — "todo lo que se les carga queda bonificado", no
      tiene cuenta propia.
    - **C**: nunca — "no se puede hacer ningún otro movimiento con
      ellos". Ya excluido de los combos de creación de las tres
      pantallas (Cargos especiales, Pagos, Llaves); esto es la defensa
      en profundidad a nivel de negocio, mismo criterio que
      `reservas._validar_categoria_reserva`."""
    repo = obtener_repositorio(conn, "Profesional")
    profesional = repo.obtener(id_profesional)
    if profesional is None:
        raise ValueError(f"No existe el profesional #{id_profesional}")
    categoria = profesional["CategoriaProfesional"]
    if categoria == "C":
        raise ValueError("Un profesional categoría C no puede recibir ningún cargo ni pago.")
    if categoria == "B":
        raise ValueError(
            "Un profesional categoría B no puede recibir ningún cargo ni pago: todo queda bonificado."
        )
    if categoria == "E":
        id_cabeza = profesional["ProfesionalCabezaEquipo"]
        cabeza = repo.obtener(id_cabeza) if id_cabeza else None
        if cabeza is None or cabeza["CategoriaProfesional"] != "R":
            raise ValueError(
                "Este profesional categoría E no tiene un cabeza de equipo válido (categoría R) — "
                "corregilo desde Profesionales antes de imputarle algo."
            )
        return id_cabeza
    return id_profesional


def _campo_saldo(conn: sqlite3.Connection, periodo_imputado: str | None) -> str:
    es_mes_anterior = bool(periodo_imputado) and periodo_imputado < periodo_actual(conn)
    return "SaldoCuentaAnterior" if es_mes_anterior else "SaldoCuentaActual"


def _aplicar_pago(
    conn: sqlite3.Connection, id_profesional: int, monto: float, periodo_imputado: str | None,
) -> tuple[float, float]:
    """Aplica `monto` (con signo) a UN SOLO campo de Profesional (el que
    decide `_campo_saldo` según `periodo_imputado`) y devuelve
    `(impacto_anterior, impacto_actual)` — el otro valor siempre da 0.0.

    Antes este helper repartía en cascada un pago que cubría de más el
    campo imputado y además cancelaba una deuda del OTRO campo (ver
    `docs/historial/pagos.md`, "saldos cruzados") — eso dejó de hacer
    falta: "Saldo actual" pasa a MOSTRARSE siempre combinado (`Saldo
    anterior` + lo acumulado del período en curso, ver
    `saldo_actual_mostrado` más abajo), así que un crédito en un
    campo que cubre una deuda del otro YA se ve reflejado en ese
    combinado sin necesidad de mezclar los dos campos guardados —
    mezclarlos, al revés, terminaba destruyendo la separación real
    entre "lo que se arrastra de antes" y "lo que pasó este período"
    (caso real reportado por la clienta, ver `app.db.migraciones.
    _revertir_correccion_saldos_cruzados`)."""
    repo_prof = obtener_repositorio(conn, "Profesional")
    profesional = repo_prof.obtener(id_profesional)
    campo_objetivo = _campo_saldo(conn, periodo_imputado)
    saldo_previo = profesional[campo_objetivo] or 0.0
    nuevo_saldo = saldo_previo + monto
    repo_prof.actualizar(id_profesional, **{campo_objetivo: nuevo_saldo})

    impacto = nuevo_saldo - saldo_previo
    if campo_objetivo == "SaldoCuentaAnterior":
        return impacto, 0.0
    return 0.0, impacto


def saldo_actual_mostrado(conn: sqlite3.Connection, profesional: sqlite3.Row) -> float:
    """"Saldo actual" que corresponde mostrar para un profesional: el
    resultado en vivo de cómo está la cuenta, definición de la clienta
    (caso testigo: Vanesa Moreno, ver CLAUDE.md) — "Saldo anterior" (lo
    que quedó del mes anterior) MÁS lo propio del período en curso,
    nunca el bucket del período solo.

    Bug real reportado por la clienta: para categoría A no hay
    liquidación mensual propia (ver `app.negocio.liquidaciones.
    CATEGORIAS_CON_LIQUIDACION_MENSUAL`), así que nada acredita nunca
    `Profesional.SaldoCuentaActual` — el bucket propio de este período
    se calcula en vivo (`movimiento_periodo_aislada`, mismo criterio
    EXACTO que usa Centro de mensajería); para el resto, el campo
    persistido ya es el bucket correcto (se acredita al emitir la
    liquidación, para R, o al registrar un pago/cargo).

    Vivía en `app.gui.widgets.resumen_saldo` (un módulo de GUI) a pesar
    de ser lógica de negocio pura, sin ningún uso de Qt — se mudó para
    acá (caso real reportado: A19 Marcela La Regina, ver CLAUDE.md)
    porque `registrar_pago`/`modificar_pago` también la necesitan para
    el snapshot "Saldo antes/después del pago" que guardan en
    `HistorialPagos`, y ese módulo de negocio no puede depender de la
    capa de GUI. `app.gui.widgets.resumen_saldo` la reexporta para no
    tener que tocar ningún llamador de pantallas."""
    if profesional["CategoriaProfesional"] == "A":
        bucket = movimiento_periodo_aislada(conn, profesional["IdProfesional"], periodo_actual(conn))
    else:
        bucket = profesional["SaldoCuentaActual"] or 0.0
    return (profesional["SaldoCuentaAnterior"] or 0.0) + bucket


def registrar_pago(
    conn: sqlite3.Connection, *, id_profesional: int, monto: float, fecha: str | None = None,
    medio_pago: str | None = None, cuenta_receptora: str | None = None,
    periodo_imputado: str | None = None, es_ajuste: bool = False, observacion: str | None = None,
    fecha_transferencia: str | None = None, hora_transferencia: str | None = None,
    fecha_hora_recogida_sobres: str | None = None, fecha_hora_apertura_buzon: str | None = None,
) -> tuple[int, bool]:
    """Registra un movimiento de cuenta (pago o ajuste). `monto` es un
    valor con signo: negativo se resta de la cuenta del profesional (un
    pago recibido, que reduce lo que debe), positivo se suma (un cargo,
    que aumenta lo que debe). Si se imputa a un período anterior al mes
    en curso afecta SaldoCuentaAnterior (DC-09 §8); si no,
    SaldoCuentaActual — un pago nunca toca los dos campos a la vez
    (ver `_aplicar_pago`): "Saldo actual" se MUESTRA siempre combinado
    (`saldo_actual_mostrado`), así que un pago grande que deja un
    crédito en el campo imputado ya se refleja bien ahí sin necesidad
    de mezclar los dos campos guardados.

    `fecha`, si no se pasa, toma la fecha de hoy (antes era un campo que
    cargaba el operador a mano; con el rediseño del formulario de Pagos
    ese dato pasó a ser siempre "ahora", igual que FechaHoraCarga).

    El segundo valor devuelto (`cruza_tolerancia`) es True cuando el pago
    imputado al mes anterior hace que ese saldo pase de estar por encima de
    ToleranciaDeudaDescuento a estar dentro — el caso en que corresponde
    preguntarle al operador si restablece el descuento por horas semanales
    para la liquidación remanente de ese período puntual (DC-06 §5.2).
    Solo tiene sentido para categoría R: es la única con liquidación
    mensual propia y, por lo tanto, la única con un descuento por horas
    semanales que restablecer (`CATEGORIAS_CON_LIQUIDACION_MENSUAL`) — un
    B nunca genera importe, a un E se le abona por su cabeza de equipo
    (ya redirigido más arriba por `resolver_profesional_para_cargo`), un X
    ya no está en el espacio y a un C nunca se le generó importe alguno,
    así que para cualquiera de esas categorías `cruza_tolerancia` queda
    siempre en False, sin importar el cruce de saldo."""
    id_profesional = resolver_profesional_para_cargo(conn, id_profesional)
    if periodo_imputado and periodo_imputado < sumar_meses(periodo_actual(conn), -1):
        raise ValueError("Un pago no se puede imputar a más de un mes anterior al mes en curso")

    campo_objetivo = _campo_saldo(conn, periodo_imputado)
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    saldo_campo_previo = profesional[campo_objetivo] or 0.0
    # Pedido explícito de la clienta: "Saldo antes del pago"/"Saldo
    # después del pago" en Estado de cuenta/Registrar pagos muestran el
    # COMBINADO de los dos períodos (antes mostraban un solo campo,
    # según a qué período se imputaba el pago — daba un número
    # "incompleto" al mirar la fila sola, mismo problema que ya se
    # había corregido una vez para las etiquetas de arriba, ver
    # `_actualizar_saldos` en la GUI). `saldo_actual_mostrado` (no la
    # suma cruda de los dos campos) porque para categoría A el bucket
    # real no es el campo persistido sino el cálculo en vivo
    # (`movimiento_periodo_aislada`) — bug real reportado por la
    # clienta (A19 Marcela La Regina, ver CLAUDE.md).
    saldo_previo = saldo_actual_mostrado(conn, profesional)

    impacto_anterior, impacto_actual = _aplicar_pago(conn, id_profesional, monto, periodo_imputado)
    # El combinado siempre se mueve en exactamente `monto` (ver test_
    # registrar_pago_saldo_antes_y_despues_combina_los_dos_periodos) —
    # no hace falta volver a calcular `saldo_actual_mostrado` después de
    # aplicar el pago: para un A, esa segunda llamada todavía no vería
    # el efecto de ESTE pago en `movimiento_periodo_aislada` (recién se
    # inserta en HistorialPagos más abajo), así que daría un valor
    # viejo en vez del real.
    nuevo_saldo = saldo_previo + monto

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    saldo_campo_nuevo = profesional[campo_objetivo] or 0.0
    es_mes_anterior = campo_objetivo == "SaldoCuentaAnterior"

    repo = obtener_repositorio(conn, "HistorialPagos")
    id_pago = repo.crear(
        IdProfesional=id_profesional, Fecha=fecha or fecha_actual(conn).isoformat(), Monto=monto,
        MedioPago=medio_pago, CuentaReceptora=cuenta_receptora,
        FechaHoraCarga=datetime.now().isoformat(timespec="seconds"),
        FechaTransferencia=fecha_transferencia, HoraTransferencia=hora_transferencia,
        PeriodoImputado=periodo_imputado, EsAjuste=int(es_ajuste), Observacion=observacion,
        FechaHoraRecogidaSobres=fecha_hora_recogida_sobres, FechaHoraAperturaBuzon=fecha_hora_apertura_buzon,
        SaldoAnterior=saldo_previo, SaldoNuevo=nuevo_saldo, RegistroModificado=0,
        ImpactoSaldoAnterior=impacto_anterior, ImpactoSaldoActual=impacto_actual,
    )

    # El cruce de tolerancia sigue mirando el campo puntual (Saldo
    # período anterior), no el combinado — es una decisión de negocio
    # distinta (DC-06 §5.2: si LA DEUDA DEL MES ANTERIOR puntual bajó
    # del umbral), no afectada por este cambio de qué se muestra.
    cruza_tolerancia = False
    if es_mes_anterior and profesional["CategoriaProfesional"] == "R":
        cfg = conn.execute(
            "SELECT ToleranciaDeudaDescuento FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()
        tolerancia = cfg["ToleranciaDeudaDescuento"] if cfg else 0.0
        cruza_tolerancia = saldo_campo_previo > tolerancia >= saldo_campo_nuevo
    return id_pago, cruza_tolerancia


def modificar_pago(
    conn: sqlite3.Connection, id_pago: int, *, monto: float | None = None, medio_pago: str | None = None,
    cuenta_receptora: str | None = None, periodo_imputado: str | None = None,
    fecha_hora_recogida_sobres: str | None = None,
) -> None:
    """Edita un pago ya cargado in-place (a diferencia de Vacaciones/
    Licencias/Ausencias, acá no se anula y se recrea): revierte el efecto
    que tenía sobre el saldo del profesional (usando los deltas exactos
    que guardó en `ImpactoSaldoAnterior`/`ImpactoSaldoActual` — un pago
    solo toca uno de los dos campos, ver `_aplicar_pago`, pero un pago
    cargado antes de este cambio puede tener el impacto repartido entre
    los dos; el revertido funciona igual en los dos casos) y aplica el
    nuevo, conserva FechaHoraCarga tal cual quedó la primera vez, y marca
    RegistroModificado. Los parámetros en None dejan ese campo como
    estaba — pasar explícitamente el valor actual si se quiere "no
    cambiarlo" pero de todos modos tocar otro campo."""
    repo = obtener_repositorio(conn, "HistorialPagos")
    pago = repo.obtener(id_pago)
    if pago is None:
        raise ValueError(f"No existe el pago #{id_pago}")
    repo_prof = obtener_repositorio(conn, "Profesional")
    profesional = repo_prof.obtener(pago["IdProfesional"])
    if profesional is None:
        raise ValueError(f"No existe el profesional #{pago['IdProfesional']}")
    if periodo_imputado and periodo_imputado < sumar_meses(periodo_actual(conn), -1):
        raise ValueError("Un pago no se puede imputar a más de un mes anterior al mes en curso")

    repo_prof.actualizar(
        pago["IdProfesional"],
        SaldoCuentaAnterior=(profesional["SaldoCuentaAnterior"] or 0.0) - (pago["ImpactoSaldoAnterior"] or 0.0),
        SaldoCuentaActual=(profesional["SaldoCuentaActual"] or 0.0) - (pago["ImpactoSaldoActual"] or 0.0),
    )
    # Para categoría A, el combinado se recalcula EN VIVO desde
    # HistorialPagos (`saldo_actual_mostrado` -> `movimiento_periodo_
    # aislada`) — revertir el impacto en los campos crudos (arriba) no
    # alcanza para que "Saldo antes de este pago" excluya la versión
    # VIEJA de este mismo pago, porque esta fila sigue en la tabla con
    # su Monto viejo hasta el `repo.actualizar` de más abajo. Se la
    # pone en 0 momentáneamente para que ese cálculo en vivo no la
    # cuente — el `repo.actualizar` final la deja con el Monto real
    # de todas formas, así que no hace falta revertir este paso.
    repo.actualizar(id_pago, Monto=0.0)

    nuevo_monto = monto if monto is not None else pago["Monto"]
    nuevo_periodo = periodo_imputado if periodo_imputado is not None else pago["PeriodoImputado"]
    profesional = repo_prof.obtener(pago["IdProfesional"])
    # Combinado de los dos períodos — mismo criterio que `registrar_pago`
    # (`saldo_actual_mostrado`, no la suma cruda: bug real reportado por
    # la clienta para categoría A, ver CLAUDE.md).
    saldo_previo = saldo_actual_mostrado(conn, profesional)

    impacto_anterior, impacto_actual = _aplicar_pago(conn, pago["IdProfesional"], nuevo_monto, nuevo_periodo)
    # Mismo motivo que en `registrar_pago`: el combinado se mueve en
    # exactamente `nuevo_monto`, sin volver a calcular `saldo_actual_
    # mostrado` (que para un A todavía no vería este pago modificado).
    nuevo_saldo = saldo_previo + nuevo_monto

    repo.actualizar(
        id_pago, Monto=nuevo_monto,
        MedioPago=medio_pago if medio_pago is not None else pago["MedioPago"],
        CuentaReceptora=cuenta_receptora if cuenta_receptora is not None else pago["CuentaReceptora"],
        PeriodoImputado=nuevo_periodo,
        FechaHoraRecogidaSobres=(
            fecha_hora_recogida_sobres if fecha_hora_recogida_sobres is not None else pago["FechaHoraRecogidaSobres"]
        ),
        SaldoAnterior=saldo_previo, SaldoNuevo=nuevo_saldo, RegistroModificado=1,
        ImpactoSaldoAnterior=impacto_anterior, ImpactoSaldoActual=impacto_actual,
    )


def eliminar_pago(conn: sqlite3.Connection, id_pago: int) -> sqlite3.Row:
    """Revierte por completo un movimiento de HistorialPagos: le devuelve
    al profesional el saldo que tenía antes de ese movimiento (en los dos
    campos, por los deltas exactos de `ImpactoSaldoAnterior`/
    `ImpactoSaldoActual` — ver `modificar_pago`) y borra el registro.
    Devuelve la fila borrada, para que quien la llame pueda avisar qué se
    eliminó (y, si corresponde, regenerar la liquidación del mes en curso
    — eso queda a cargo de quien llama, igual que ya hace `modificar_
    pago` vía la pantalla)."""
    repo = obtener_repositorio(conn, "HistorialPagos")
    pago = repo.obtener(id_pago)
    if pago is None:
        raise ValueError(f"No existe el pago #{id_pago}")

    repo_prof = obtener_repositorio(conn, "Profesional")
    profesional = repo_prof.obtener(pago["IdProfesional"])
    if profesional is not None:
        repo_prof.actualizar(
            pago["IdProfesional"],
            SaldoCuentaAnterior=(profesional["SaldoCuentaAnterior"] or 0.0) - (pago["ImpactoSaldoAnterior"] or 0.0),
            SaldoCuentaActual=(profesional["SaldoCuentaActual"] or 0.0) - (pago["ImpactoSaldoActual"] or 0.0),
        )

    repo.eliminar(id_pago)
    return pago


def deshacer_ultimo_pago(conn: sqlite3.Connection) -> sqlite3.Row:
    """Como `eliminar_pago`, pero sobre el último movimiento registrado en
    HistorialPagos (el de IdPago más alto), sin necesidad de elegirlo a
    mano."""
    todos = obtener_repositorio(conn, "HistorialPagos").listar()
    if not todos:
        raise ValueError("No hay ningún movimiento para deshacer")
    ultimo = max(todos, key=lambda p: p["IdPago"])
    return eliminar_pago(conn, ultimo["IdPago"])


# --------------------------------------------------------------- tanda de sobres (DC-08 §5.3)
#
# Una "tanda" no tiene tabla propia: se identifica por su FechaHoraApertura
# (el momento en que se abrió), guardada en Configuracion mientras está
# abierta. Cada pago por sobre registrado durante esa tanda guarda el mismo
# valor en HistorialPagos.FechaHoraAperturaBuzon, que es lo que permite
# sumar el subtotal en vivo sin necesitar una tabla aparte ni un ID: dos
# pagos "pertenecen a la misma tanda" si comparten esa marca de tiempo.

def tanda_sobres_abierta(conn: sqlite3.Connection) -> str | None:
    """Fecha y hora de apertura de la tanda actual, o None si no hay
    ninguna abierta."""
    cfg = conn.execute(
        "SELECT TandaSobresAbierta, TandaSobresApertura FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    if cfg and cfg["TandaSobresAbierta"]:
        return cfg["TandaSobresApertura"]
    return None


def abrir_tanda_sobres(conn: sqlite3.Connection) -> str:
    """Abre una tanda nueva (o reemplaza la que estuviera abierta: el
    operador ya decidió no mantenerla, ver `tanda_sobres_es_de_otro_dia`).
    Devuelve la marca de tiempo de apertura."""
    apertura = datetime.now().isoformat(timespec="seconds")
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, TandaSobresAbierta=1, TandaSobresApertura=apertura,
    )
    return apertura


def cerrar_tanda_sobres(conn: sqlite3.Connection) -> None:
    obtener_repositorio(conn, "Configuracion").actualizar(1, TandaSobresAbierta=0)


def tanda_sobres_es_de_otro_dia(conn: sqlite3.Connection) -> bool:
    """True si hay una tanda abierta pero de un día calendario distinto al
    de hoy — el caso en que corresponde preguntarle al operador si la
    mantiene o arranca una nueva (DC-08 §5.3)."""
    apertura = tanda_sobres_abierta(conn)
    if apertura is None:
        return False
    return apertura[:10] != fecha_actual(conn).isoformat()


def subtotal_tanda_sobres(conn: sqlite3.Connection, apertura: str) -> float:
    """Suma de los pagos por sobre registrados durante la tanda que abrió
    en `apertura` — el subtotal en vivo para cuadrar contra el efectivo
    físico al ir abriendo los sobres."""
    fila = conn.execute(
        "SELECT COALESCE(SUM(Monto), 0) AS total FROM HistorialPagos "
        "WHERE MedioPago = 'Sobre en buzón' AND FechaHoraAperturaBuzon = ?",
        (apertura,),
    ).fetchone()
    return fila["total"]


def suspender_descuento_periodo(conn: sqlite3.Connection, *, id_profesional: int, periodo: str) -> None:
    """DC-06 §5.2, rama "No" (la recomendada por defecto): aunque el saldo
    anterior ya volvió a estar dentro de tolerancia, el descuento por horas
    semanales queda perdido igual para la liquidación remanente de ese
    período puntual — los meses siguientes se evalúan de forma
    independiente, sin arrastrar esta decisión."""
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, DescuentoSuspendidoPeriodo=periodo)


def crear_cargo_especial(
    conn: sqlite3.Connection, *, id_profesional: int, tipo: str, concepto: str, monto: float,
    periodo_imputado: str, subtipo: str | None = None, id_llave: int | None = None,
    id_unidad: int | None = None, observacion: str | None = None,
) -> int:
    """A diferencia de Pagos (que sí puede corregir hasta un mes atrás), un
    cargo especial nunca se imputa a un período ya cerrado — ajustes,
    bonificaciones y depósitos/reintegros de llave se cargan siempre al mes
    en curso o al que viene, nunca más adelante (pedido explícito de la
    clienta: "solo se puede agendar para el mes en curso o el que viene"),
    para no tener que reabrir una liquidación ya emitida. El monto lleva
    directo el signo que le corresponde al Tipo (Débito positivo, Crédito
    negativo) — Tipo queda como una validación cruzada de ese signo, no
    hace falta derivarlo aparte en ningún lado que sume estos montos.

    Esta función NO regenera ninguna liquidación — eso queda del lado de
    la GUI (`_PanelCargosEspeciales._crear`, mismo criterio que Vacaciones/
    Licencias/Reservas regulares): si el cargo se imputa al mes en curso,
    la liquidación de ESE período ya emitida tiene que regenerarse y
    quedar marcada como no enviada; si se imputa al mes que viene, no hay
    nada para regenerar todavía — `calcular_liquidacion` ya lo toma solo
    cuando le llegue el turno a ese período (filtra `CargoEspecial` por
    `PeriodoImputado` exacto).

    `subtipo` (#42) se deriva solo cuando viene `id_llave`: "Depósito de
    llave" siempre, sin importar lo que se pase — es estructural (ver
    `app.negocio.llaves`), no una elección del operador. Sin `id_llave`,
    tiene que ser uno de los otros tres (Ajuste/Bonificación/Ítem libre);
    sin indicar ninguno, cae a "Ítem libre" (mismo default que la columna
    en la base, para no romper a ningún llamador de antes de este
    pedido — el formulario de Cargos especiales sí lo pasa siempre).

    `id_profesional` pasa primero por `resolver_profesional_para_cargo`:
    un E se redirige solo a su cabeza de equipo (cubre también los
    depósitos/reintegros de llave, que llaman a esta función), B/C
    nunca pueden recibir un cargo."""
    id_profesional = resolver_profesional_para_cargo(conn, id_profesional)
    if tipo not in TIPOS_CARGO:
        raise ValueError(f"Tipo de cargo inválido: {tipo!r} (debe ser Débito o Crédito)")
    if not periodo_imputado:
        raise ValueError("El período imputado es obligatorio")
    periodo_siguiente = sumar_meses(periodo_actual(conn), 1)
    if periodo_imputado not in (periodo_actual(conn), periodo_siguiente):
        raise ValueError(
            "Un cargo especial solo se puede imputar al mes en curso o al que viene "
            f"({periodo_actual(conn)} o {periodo_siguiente})"
        )
    if tipo == "Débito" and monto <= 0:
        raise ValueError("Un cargo especial Débito debe cargarse con un monto positivo")
    if tipo == "Crédito" and monto >= 0:
        raise ValueError("Un cargo especial Crédito debe cargarse con un monto negativo")
    if id_llave is not None:
        subtipo = "Depósito de llave"
    elif subtipo is None:
        subtipo = "Ítem libre"
    elif subtipo not in SUBTIPOS_CARGO or subtipo == "Depósito de llave":
        raise ValueError(f"Subtipo de cargo inválido: {subtipo!r} (debe ser Ajuste, Bonificación o Ítem libre)")

    repo = obtener_repositorio(conn, "CargoEspecial")
    return repo.crear(
        IdProfesional=id_profesional, Tipo=tipo, Subtipo=subtipo, Concepto=_capitalizar(concepto), Monto=monto,
        Fecha=fecha_actual(conn).isoformat(), PeriodoImputado=periodo_imputado,
        IdLlave=id_llave, IdUnidad=id_unidad, Observacion=observacion,
    )


def _generar_cuotas(conn: sqlite3.Connection, id_plan: int, monto_total_a_pagar: float,
                     importe_por_cuota: float, cantidad_cuotas: int, mes_ano_inicio: str) -> None:
    repo_cuota = obtener_repositorio(conn, "CuotaPlan")
    # la última cuota absorbe el resto del redondeo para que la suma cierre exacto
    acumulado = 0.0
    for numero in range(1, cantidad_cuotas + 1):
        if numero < cantidad_cuotas:
            monto_cuota = importe_por_cuota
            acumulado += monto_cuota
        else:
            monto_cuota = round(monto_total_a_pagar - acumulado, 2)
        repo_cuota.crear(
            IdPlan=id_plan, NumeroCuota=numero,
            PeriodoImputado=sumar_meses(mes_ano_inicio, numero - 1),
            Monto=monto_cuota, Pagado=0, Estado="Pendiente",
        )


def _validar_sin_plan_activo(conn: sqlite3.Connection, id_profesional: int) -> None:
    plan_activo = obtener_repositorio(conn, "PlanPago").listar(IdProfesional=id_profesional, Estado="Activo")
    if plan_activo:
        raise ValueError(
            f"El profesional #{id_profesional} ya tiene un plan de pagos activo "
            f"(#{plan_activo[0]['IdPlan']}); hay que cancelarlo o refinanciarlo, no puede haber dos a la vez"
        )


def crear_plan_pago(
    conn: sqlite3.Connection, *, id_profesional: int, monto_refinanciado: float, cantidad_cuotas: int,
    porcentaje_interes_mensual: float = 0.0, observacion: str | None = None,
) -> int:
    """Formulario de "Guardar nuevo plan de pagos" (DC-09 §3.6, aclarado en
    conversación): se arma siempre a principio del mes en curso.
    `monto_refinanciado` sale del saldo atrasado (SaldoCuentaAnterior), que
    se descuenta acá — deja de ser deuda suelta y pasa a pagarse en cuotas.
    La primera cuota queda imputada al período actual y se cobra sola en
    la próxima liquidación de este mes, junto con lo demás
    (`calcular_liquidacion` ya suma las CuotaPlan pendientes del período)."""
    _validar_sin_plan_activo(conn, id_profesional)
    repo_prof = obtener_repositorio(conn, "Profesional")
    profesional = repo_prof.obtener(id_profesional)
    if profesional is None:
        raise ValueError(f"No existe el profesional #{id_profesional}")
    repo_prof.actualizar(
        id_profesional, SaldoCuentaAnterior=(profesional["SaldoCuentaAnterior"] or 0.0) - monto_refinanciado
    )
    return _crear_plan_pago(
        conn, id_profesional=id_profesional, monto_refinanciado=monto_refinanciado,
        cantidad_cuotas=cantidad_cuotas, mes_ano_inicio=periodo_actual(conn),
        porcentaje_interes_mensual=porcentaje_interes_mensual, observacion=observacion,
    )


def crear_plan_pago_historico(
    conn: sqlite3.Connection, *, id_profesional: int, monto_refinanciado: float, cantidad_cuotas: int,
    mes_ano_inicio: str, porcentaje_interes_mensual: float = 0.0, observacion: str | None = None,
) -> int:
    """Para reconstruir un plan que ya venía en curso antes de empezar a
    usar el sistema (importación de Excel, `importar_excel.
    _crear_plan_pago_importado`): a diferencia de `crear_plan_pago`, no
    toca SaldoCuentaAnterior — ese estado ya viene reflejado aparte en el
    saldo importado del profesional — y admite cualquier MesAnoInicio,
    no solo el período actual."""
    _validar_sin_plan_activo(conn, id_profesional)
    return _crear_plan_pago(
        conn, id_profesional=id_profesional, monto_refinanciado=monto_refinanciado,
        cantidad_cuotas=cantidad_cuotas, mes_ano_inicio=mes_ano_inicio,
        porcentaje_interes_mensual=porcentaje_interes_mensual, observacion=observacion,
    )


def _crear_plan_pago(
    conn: sqlite3.Connection, *, id_profesional: int, monto_refinanciado: float, cantidad_cuotas: int,
    mes_ano_inicio: str, porcentaje_interes_mensual: float = 0.0, observacion: str | None = None,
    es_refinanciacion: bool = False, id_plan_anterior: int | None = None,
) -> int:
    """Crea el plan sin verificar el invariante de "un solo plan activo" —
    `refinanciar_plan` ya canceló el plan vigente (o decidió a propósito no
    hacerlo) antes de llamar acá, así que no corresponde repetir el chequeo."""
    if cantidad_cuotas <= 0:
        raise ValueError("La cantidad de cuotas debe ser mayor a cero")

    monto_total_a_pagar = monto_refinanciado * (1 + (porcentaje_interes_mensual / 100) * cantidad_cuotas)
    importe_por_cuota = round(monto_total_a_pagar / cantidad_cuotas, 2)

    repo_plan = obtener_repositorio(conn, "PlanPago")
    id_plan = repo_plan.crear(
        IdProfesional=id_profesional, MontoRefinanciado=monto_refinanciado,
        PorcentajeInteresMensual=porcentaje_interes_mensual, MontoTotalAPagar=monto_total_a_pagar,
        CantidadCuotas=cantidad_cuotas, ImportePorCuota=importe_por_cuota, MesAnoInicio=mes_ano_inicio,
        Estado="Activo", EsRefinanciacion=int(es_refinanciacion), IdPlanAnterior=id_plan_anterior,
        Observacion=observacion,
    )
    _generar_cuotas(conn, id_plan, monto_total_a_pagar, importe_por_cuota, cantidad_cuotas, mes_ano_inicio)
    return id_plan


def plan_activo_de(conn: sqlite3.Connection, id_profesional: int) -> sqlite3.Row | None:
    """El plan de pagos Activo del profesional, si tiene uno (nunca puede
    haber más de uno a la vez)."""
    activos = obtener_repositorio(conn, "PlanPago").listar(IdProfesional=id_profesional, Estado="Activo")
    return activos[0] if activos else None


def cuotas_restantes_plan(conn: sqlite3.Connection, id_plan: int) -> tuple[int, float]:
    """Cantidad y monto de las cuotas del plan que todavía no cerró el
    avance de mes (`avance_mes._cerrar_cuotas` las pasa a Estado="Cerrada"
    al cerrar el período al que estaban imputadas, cobradas o no vía la
    liquidación de ese mes) — son las que de verdad quedan sin abonar,
    incluida la del período en curso si todavía no se cerró."""
    fila = conn.execute(
        "SELECT COUNT(*) AS cantidad, COALESCE(SUM(Monto), 0) AS total FROM CuotaPlan "
        "WHERE IdPlan = ? AND Estado != 'Cerrada'",
        (id_plan,),
    ).fetchone()
    return fila["cantidad"], fila["total"]


def cuotas_pendientes_plan(conn: sqlite3.Connection, id_plan: int) -> float:
    """Ver `cuotas_restantes_plan` — esto es solo el monto."""
    return cuotas_restantes_plan(conn, id_plan)[1]


def cancelar_plan(conn: sqlite3.Connection, id_plan: int) -> None:
    """Cancela un plan activo. Las cuotas que todavía quedaban sin abonar
    (incluida la del mes en curso si no se cerró) se suman a
    SaldoCuentaAnterior: vuelven a ser saldo atrasado, tal como estaban
    antes de armar el plan (DC-09 §3.5, aclarado en conversación)."""
    repo_plan = obtener_repositorio(conn, "PlanPago")
    plan = repo_plan.obtener(id_plan)
    if plan is None:
        raise ValueError(f"No existe el plan #{id_plan}")
    if plan["Estado"] != "Activo":
        raise ValueError(f"El plan #{id_plan} no está activo (Estado={plan['Estado']!r})")

    pendientes = cuotas_pendientes_plan(conn, id_plan)
    repo_plan.actualizar(id_plan, Estado="Cancelado")
    if pendientes:
        repo_prof = obtener_repositorio(conn, "Profesional")
        profesional = repo_prof.obtener(plan["IdProfesional"])
        repo_prof.actualizar(
            plan["IdProfesional"], SaldoCuentaAnterior=(profesional["SaldoCuentaAnterior"] or 0.0) + pendientes
        )


def refinanciar_plan(
    conn: sqlite3.Connection, *, id_profesional: int, monto_a_refinanciar: float, cantidad_cuotas: int,
    porcentaje_interes_mensual: float = 0.0, observacion: str | None = None,
) -> int:
    """Formulario de refinanciación (DC-09 §3.6, aclarado en conversación):
    se arma siempre a principio del mes en curso. Cancela el plan vigente
    (las cuotas que le quedaban, incluida la de este mes, se suman a
    SaldoCuentaAnterior — ver `cancelar_plan`), descuenta de ahí
    `monto_a_refinanciar` (que en la pantalla ya viene sugerido como ese
    mismo saldo atrasado, con las cuotas del plan viejo incluidas) y arma
    el plan nuevo con eso."""
    plan_activo = obtener_repositorio(conn, "PlanPago").listar(IdProfesional=id_profesional, Estado="Activo")
    if not plan_activo:
        raise ValueError(f"El profesional #{id_profesional} no tiene un plan de pagos activo para refinanciar")
    id_plan_anterior = plan_activo[0]["IdPlan"]
    cancelar_plan(conn, id_plan_anterior)

    repo_prof = obtener_repositorio(conn, "Profesional")
    profesional = repo_prof.obtener(id_profesional)
    if profesional is None:
        raise ValueError(f"No existe el profesional #{id_profesional}")
    repo_prof.actualizar(
        id_profesional, SaldoCuentaAnterior=(profesional["SaldoCuentaAnterior"] or 0.0) - monto_a_refinanciar
    )

    return _crear_plan_pago(
        conn, id_profesional=id_profesional, monto_refinanciado=monto_a_refinanciar,
        cantidad_cuotas=cantidad_cuotas, mes_ano_inicio=periodo_actual(conn),
        porcentaje_interes_mensual=porcentaje_interes_mensual, observacion=observacion,
        es_refinanciacion=True, id_plan_anterior=id_plan_anterior,
    )


def marcar_cuota_pagada(conn: sqlite3.Connection, id_cuota: int) -> None:
    repo_cuota = obtener_repositorio(conn, "CuotaPlan")
    cuota = repo_cuota.obtener(id_cuota)
    if cuota is None:
        raise ValueError(f"No existe la cuota #{id_cuota}")

    repo_cuota.actualizar(id_cuota, Pagado=1, Estado="Pagada")

    pendientes = conn.execute(
        "SELECT COUNT(*) FROM CuotaPlan WHERE IdPlan = ? AND Pagado = 0", (cuota["IdPlan"],)
    ).fetchone()[0]
    if pendientes == 0:
        obtener_repositorio(conn, "PlanPago").actualizar(cuota["IdPlan"], Estado="Finalizado")
