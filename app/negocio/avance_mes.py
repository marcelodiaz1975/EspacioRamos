"""Avance de mes (DC-06), subconjunto de las Etapas 4, 6 y 9.

Cubre lo que le compete a liquidaciones, pagos, lista de espera y
estadísticas: backup previo, traspaso de saldo, cierre de cuotas del mes
cerrado, limpieza de la lista de espera y, al final del proceso (DC-06
§2 Paso 9 — corregido en el repaso de la auditoría DC-01/DC-10, antes se
generaba como segundo paso, justo después del backup), el snapshot del
mes que se cierra.
El resto del proceso de 9 pasos del documento (oferta de análisis de
valores, archivo de aisladas, reset del centro de mensajería) pertenece a
otras etapas (centro de mensajería: Etapa 8; análisis de valores: Etapa
5) y se integra acá cuando corresponda. El archivo de aisladas del mes
cerrado tampoco necesita código: "desaparecer de la vista operativa" es
un filtro de pantalla (Etapa 8), no una migración de datos — los
registros siguen enteros, solo se dejan de mostrar como "del mes en
curso".

El reset de cupo de vacaciones en enero (DC-06 Paso 7) no necesita código:
el cupo se calcula siempre en vivo filtrando por año calendario (ver
`vacaciones.py`), así que el año nuevo arranca en cero solo, sin ningún
campo que resetear.

El ajuste por saldo atrasado (DC-06 Paso 4) NO es un paso de este proceso
(corregido en conversación): se evalúa en vivo cada vez que se calcula una
liquidación, no una sola vez acá. Si el operador espera a generar la
liquidación remanente y en el medio el profesional paga algo imputado al
mes anterior que regulariza la situación, el ajuste directamente no se
llega a aplicar — no hace falta revertir nada. Ver
`liquidaciones.calcular_liquidacion` (usa el SaldoCuentaAnterior vigente
en ese momento, después de traspasado acá).

El plazo de pago extendido automático (Miscelánea, confirmado por el
usuario) tampoco es un paso separado del documento original: es un
agregado sobre el traspaso de saldo, para profesionales R que siempre
tienen el mismo día límite del mes (ej. R54 y R38, hasta el 15) sin que
el operador tenga que volver a setearlo a mano cada vez.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date

from app.negocio.archivos_generados import (
    SUBCARPETA_DISPONIBILIDAD,
    SUBCARPETA_OFERTA,
    SUBCARPETA_PLACAS,
    SUBCARPETA_PROPUESTA,
    carpeta_archivos_varios,
    carpeta_base,
    carpeta_liquidaciones_simuladas,
    carpeta_profesional,
    limpiar_liquidaciones_antiguas,
    limpiar_liquidaciones_simuladas_antiguas,
    vaciar_carpeta,
)
from app.negocio.backup import generar_backup
from app.negocio.dias import (
    fecha_actual, parsear_periodo, periodo_operativo_actual, primer_dia_mes, sumar_meses, ultimo_dia_mes,
)
from app.negocio.estadisticas import generar_snapshot, limpiar_snapshots_operacion_importante_antiguos
from app.negocio.lista_espera import eliminar_pedido
from app.negocio.mensajes import movimiento_periodo_aislada
from app.repositorio.registro import obtener_repositorio


@dataclass
class ResumenAvanceMes:
    periodo_cerrado: str
    backup_generado: bool = False
    ruta_backup: str | None = None
    id_snapshot: int = 0
    profesionales_con_traspaso: int = 0
    plazos_extendidos_automaticos_aplicados: int = 0
    cuotas_cerradas: int = 0
    planes_finalizados: list[int] = field(default_factory=list)
    pedidos_lista_espera_eliminados: int = 0
    pedidos_activos_vencidos_eliminados: int = 0
    archivos_varios_regenerados: bool = False
    liquidaciones_antiguas_eliminadas: int = 0
    liquidaciones_simuladas_antiguas_eliminadas: int = 0
    ofertas_eliminadas: int = 0
    snapshots_operacion_importante_eliminados: int = 0
    fechas_especiales_antiguas_eliminadas: int = 0


def _traspasar_saldos(conn: sqlite3.Connection, periodo_cerrado: str) -> int:
    """Paso 2: SaldoCuentaAnterior = SaldoCuentaAnterior + bucket del
    período que se cierra; SaldoCuentaActual arranca en cero para el mes
    nuevo (se va cargando con las liquidaciones y pagos que se registren).

    Bug real encontrado y arreglado (pedido explícito de la clienta de
    revisar el traspaso al indagar un desajuste de saldo puntual): antes
    este paso REEMPLAZABA SaldoCuentaAnterior por SaldoCuentaActual en vez
    de SUMARLOS — si un profesional terminaba el mes sin haber pagado del
    todo el saldo anterior (ej. le queda $81.236 pendientes de antes y este
    mes se le generaron $277.292 más), ese saldo anterior sin pagar se
    PERDÍA directo al avanzar de mes (quedaba en $277.292 en vez de
    $358.528) — plata que dejaba de figurar en ningún lado, sin que nadie
    la hubiera pagado ni perdonado. No afecta ningún otro significado de
    los dos campos (`SaldoCuentaAnterior` sigue siendo "lo que se arrastra,
    pendiente de pago"; `SaldoCuentaActual` sigue arrancando en cero cada
    mes) — un arreglo quirúrgico, no una redefinición de para qué se usa
    cada campo en el resto del sistema (planes de pago, mensajería
    automática, panel de control, reinicio de prueba).

    Segundo bug real, mismo síntoma pero causa distinta (caso real de la
    clienta: A3 Lucía Morbidoni, terminó noviembre debiendo $44.122 y el
    avance de mes la dejó con $43.821 A FAVOR): para categoría A el campo
    `SaldoCuentaActual` NUNCA se acredita con lo generado del período —
    solo "no tiene liquidación mensual propia"
    (`liquidaciones.CATEGORIAS_CON_LIQUIDACION_MENSUAL`), así que nada
    escribe ahí el bruto de sus aisladas; lo único que sí lo toca son los
    pagos registrados (`pagos.registrar_pago`, que le resta el
    `ImpactoSaldoActual`). Sumar ese campo tal cual (como para un R, a
    quien SÍ se le acredita lo generado al emitir su liquidación) deja a
    un A con pagos registrados pero sin que el BRUTO de sus aisladas
    nunca haya entrado a la cuenta — el saldo se va hundiendo en
    negativo (a favor) por cada pago, sin importar cuánto debía en
    realidad. El "bucket" real de un A para el período es el mismo que ya
    usa `pagos.saldo_actual_mostrado` para mostrarlo en pantalla:
    `mensajes.movimiento_periodo_aislada` (reservas aisladas + llaves +
    ítems libres, menos los pagos imputados a ESE período) — se calcula
    en vivo en vez de leer un campo que nunca se mantuvo al día."""
    repo = obtener_repositorio(conn, "Profesional")
    profesionales = repo.listar()
    for p in profesionales:
        if p["CategoriaProfesional"] == "A":
            bucket = movimiento_periodo_aislada(conn, p["IdProfesional"], periodo_cerrado)
        else:
            bucket = p["SaldoCuentaActual"] or 0.0
        repo.actualizar(
            p["IdProfesional"],
            SaldoCuentaAnterior=(p["SaldoCuentaAnterior"] or 0.0) + bucket,
            SaldoCuentaActual=0.0,
        )
    return len(profesionales)


def _aplicar_plazos_extendidos_automaticos(conn: sqlite3.Connection, periodo_nuevo: str) -> int:
    """Miscelánea (confirmado por el usuario, ejemplo real: R54 y R38 tienen
    plazo hasta el día 15 de cada mes): un profesional R con
    DiaPlazoExtendidoAutomatico configurado recibe el PlazoPagoExtendido del
    mes que arranca sin que el operador tenga que setearlo a mano cada vez.
    Se aplica siempre, sin mirar si hay deuda este mes — si no la hay,
    `limpiar_plazos_vencidos_o_regularizados` lo limpia solo en el próximo
    refresco del Centro de mensajería, igual que un plazo cargado a mano."""
    anio, mes = parsear_periodo(periodo_nuevo)
    ultimo_dia = ultimo_dia_mes(anio, mes).day
    repo = obtener_repositorio(conn, "Profesional")
    aplicados = 0
    for p in repo.listar(CategoriaProfesional="R"):
        dia = p["DiaPlazoExtendidoAutomatico"]
        if not dia:
            continue
        fecha_plazo = date(anio, mes, min(int(dia), ultimo_dia))
        repo.actualizar(
            p["IdProfesional"], PlazoPagoExtendido=fecha_plazo.isoformat(),
            MotivoPlazoExtra="Plazo extendido automático (configurado en la ficha del profesional)",
        )
        aplicados += 1
    return aplicados


def _cerrar_cuotas(conn: sqlite3.Connection, periodo_cerrado: str) -> tuple[int, list[int]]:
    """Paso 3: las cuotas del mes cerrado pasan a Cerrada, pagas o no. Si
    con eso un plan no tiene ninguna cuota fuera de Cerrada, se finaliza."""
    repo_cuota = obtener_repositorio(conn, "CuotaPlan")
    cuotas = repo_cuota.listar(PeriodoImputado=periodo_cerrado)
    planes_afectados = {c["IdPlan"] for c in cuotas}
    for c in cuotas:
        if c["Estado"] != "Cerrada":
            repo_cuota.actualizar(c["IdCuota"], Estado="Cerrada")

    repo_plan = obtener_repositorio(conn, "PlanPago")
    finalizados = []
    for id_plan in planes_afectados:
        plan = repo_plan.obtener(id_plan)
        if plan is None or plan["Estado"] != "Activo":
            continue
        total_no_cerradas = conn.execute(
            "SELECT COUNT(*) FROM CuotaPlan WHERE IdPlan = ? AND Estado != 'Cerrada'", (id_plan,)
        ).fetchone()[0]
        if total_no_cerradas == 0:
            repo_plan.actualizar(id_plan, Estado="Finalizado")
            finalizados.append(id_plan)
    return len(cuotas), finalizados


def _limite_retencion_activos(conn: sqlite3.Connection) -> tuple[int, str]:
    cfg = conn.execute(
        "SELECT RetencionHistorialListaEsperaAnios FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    anios_retencion = cfg["RetencionHistorialListaEsperaAnios"] if cfg else 5
    hoy = fecha_actual(conn)
    try:
        limite = hoy.replace(year=hoy.year - anios_retencion).isoformat()
    except ValueError:  # 29 de febrero sin año bisiesto equivalente
        limite = hoy.replace(year=hoy.year - anios_retencion, day=28).isoformat()
    return anios_retencion, limite


def pedidos_activos_vencidos(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Activos con más de RetencionHistorialListaEsperaAnios de antigüedad —
    expuesto aparte para que la pantalla de avance de mes pueda avisar y
    pedir confirmación ANTES de llamar a `avanzar_mes` (confirmado por la
    clienta: si llegan a este lapso, se avisa al avanzar de mes y ahí se
    confirma si se borran o se conservan un tiempo más; independientemente
    de esto, un pedido Activo se puede sacar de la lista en cualquier
    momento a mano con "Descartar pedido")."""
    _anios, limite = _limite_retencion_activos(conn)
    repo = obtener_repositorio(conn, "ListaEspera")
    return [p for p in repo.listar(Estado="Activo") if p["FechaPedido"] < limite]


def _limpiar_lista_espera(conn: sqlite3.Connection, *, eliminar_activos_vencidos: bool) -> tuple[int, int]:
    """Paso 6 (DC-06, DC-08 §2.6): Resueltos y Descartados se eliminan
    siempre. Los Activos con más de RetencionHistorialListaEsperaAnios de
    antigüedad solo se eliminan si el operador ya confirmó la limpieza
    (`eliminar_activos_vencidos=True`); por defecto se conservan (equivale
    a la opción "conservar por un mes más" del documento)."""
    repo = obtener_repositorio(conn, "ListaEspera")
    cerrados = repo.listar(Estado="Resuelto") + repo.listar(Estado="Descartado")
    for c in cerrados:
        eliminar_pedido(conn, c["IdPedido"])

    vencidos_eliminados = 0
    if eliminar_activos_vencidos:
        vencidos = pedidos_activos_vencidos(conn)
        for p in vencidos:
            eliminar_pedido(conn, p["IdPedido"])
        vencidos_eliminados = len(vencidos)

    return len(cerrados), vencidos_eliminados


def _generar_backup_previo(conn: sqlite3.Connection) -> str | None:
    """Paso 1 (DC-06): backup de la base de datos y de la carpeta base de
    archivos antes de tocar nada. Si todavía no se configuró la carpeta
    de backup, o la copia falla por algún problema de disco/permisos, no
    bloquea el resto del avance de mes — se informa en el resumen."""
    try:
        return str(generar_backup(conn))
    except (ValueError, OSError):
        return None


def _regenerar_archivos_varios(conn: sqlite3.Connection) -> bool:
    """Paso 9 (Etapa 9): Propuesta, Disponibilidad y Placas se regeneran
    contra el estado del mes que arranca y quedan listas en Archivos
    varios; la carpeta de Oferta se vacía entera (esas búsquedas ya no
    aplican al mes nuevo). Si todavía no se configuró la carpeta base, se
    salta sin romper el resto del avance de mes — el operador la
    configura cuando quiera empezar a usar esta parte."""
    if carpeta_base(conn) is None:
        return False
    from app.pdf.disponibilidad_pdf import generar_pdfs_disponibilidad_por_localidad
    from app.pdf.placas_pdf import generar_pdf_placas
    from app.pdf.propuesta_pdf import generar_pdfs_propuesta_por_localidad

    generar_pdfs_propuesta_por_localidad(conn, str(carpeta_archivos_varios(conn, SUBCARPETA_PROPUESTA)))
    generar_pdfs_disponibilidad_por_localidad(conn, str(carpeta_archivos_varios(conn, SUBCARPETA_DISPONIBILIDAD)))
    generar_pdf_placas(conn, str(carpeta_archivos_varios(conn, SUBCARPETA_PLACAS)))
    return True


def _limpiar_liquidaciones_antiguas_todos(conn: sqlite3.Connection, hoy) -> int:
    if carpeta_base(conn) is None:
        return 0
    repo = obtener_repositorio(conn, "Profesional")
    total = 0
    for p in repo.listar():
        if not p["IdCodigo"]:
            continue
        total += limpiar_liquidaciones_antiguas(carpeta_profesional(conn, p["IdCodigo"]), hoy)
    return total


def _limpiar_liquidaciones_simuladas_antiguas(conn: sqlite3.Connection, hoy) -> int:
    """Pedido de la clienta: retención de 3 meses para "Liquidaciones
    simuladas" (ver `app.negocio.liquidacion_simulada`), a diferencia del
    año de retención por profesional de las liquidaciones reales — acá es
    una única carpeta compartida, no una por profesional."""
    if carpeta_base(conn) is None:
        return 0
    return limpiar_liquidaciones_simuladas_antiguas(carpeta_liquidaciones_simuladas(conn), hoy)


def _limpiar_fechas_especiales_antiguas(conn: sqlite3.Connection, periodo_cerrado: str) -> int:
    """Pedido de la clienta: un feriado/fecha especial del período que se
    cierra (o de cualquiera anterior, por si quedó alguno de una ronda
    previa) ya no tiene ningún efecto sobre liquidaciones nuevas, así que
    se puede borrar solo al avanzar de mes. Dos motivos, no uno:
    - Su propio período nunca se vuelve a calcular (DC-08 §6.2: no se
      puede reemitir un mes anterior una vez que hay liquidaciones de
      meses posteriores — y, si se llegó a este paso del avance de mes,
      es porque ese período ya está cerrado).
    - El único lugar donde un feriado del período cerrado podía seguir
      pesando era como "feriado pendiente" del período siguiente
      (`liquidaciones._calcular_feriados_pendientes`) — pero esa función
      filtra contra la fecha de emisión YA FIJADA del período cerrado
      (`feriado['Fecha'] <= fecha_emision_ant`), un valor que no cambia
      nunca más. Si el feriado ya existía antes de esa emisión (el caso
      normal), ya quedó excluido de "pendientes" para siempre, sin
      importar cuándo se corra esta limpieza."""
    anio, mes = parsear_periodo(periodo_cerrado)
    limite = ultimo_dia_mes(anio, mes).isoformat()
    repo = obtener_repositorio(conn, "FechasEspeciales")
    antiguas = [f for f in repo.listar() if f["Fecha"] <= limite]
    for f in antiguas:
        repo.eliminar(f["IdFecha"])
    return len(antiguas)


def porcentaje_aumento_del_periodo(conn: sqlite3.Connection, periodo: str) -> float | None:
    """Último % de aumento confirmado (`aumentos.confirmar_aumento`) para
    `periodo` — una corrección posterior en el mismo mes reemplaza, no se
    suma (DC-10 §1.3), así que alcanza con el registro más reciente."""
    aplicados = obtener_repositorio(conn, "AumentoAplicado").listar(Periodo=periodo)
    if not aplicados:
        return None
    return max(aplicados, key=lambda a: a["IdAumento"])["PorcentajeGeneral"]


def puede_avanzarse_mes(conn: sqlite3.Connection) -> bool:
    """Tope de un período de anticipo (confirmado por la clienta: "si
    estoy realmente en octubre, que me permita avanzar a noviembre y no
    más de eso"): si "Avanzar de mes" ya dejó al operador parado en un
    período que la fecha real todavía no alcanzó, no se puede volver a
    avanzar hasta que la realidad llegue a ese período — expuesto aparte,
    mismo criterio que `pedidos_activos_vencidos`, para que la pantalla
    de avance de mes pueda avisar y cortar el flujo ANTES de ofrecer el
    resto de los pasos (evaluar aumento, confirmar el pase, etc.)."""
    anio, mes = parsear_periodo(periodo_operativo_actual(conn))
    return primer_dia_mes(anio, mes) <= date.today()


def avanzar_mes(
    conn: sqlite3.Connection, *, periodo_cerrado: str, eliminar_activos_vencidos_lista_espera: bool = False,
    porcentaje_aumento_aplicado: float | None = None,
) -> ResumenAvanceMes:
    """Ejecuta el subconjunto de Etapas 4, 6 y 9 del avance de mes para el
    período que se está cerrando (formato 'AAAA-MM').

    `porcentaje_aumento_aplicado` queda en el snapshot si ese mes se
    confirmó un aumento (sección 6.1: "ofrece evaluar aumentos o
    saltear"). Si no se pasa explícito, se busca solo en AumentoAplicado
    para `periodo_cerrado`: la pantalla de avance de mes ofrece ir a
    evaluar aumentos ANTES de avanzar (`aumentos.confirmar_aumento` deja
    ahí el registro), así que para cuando se llega acá alcanza con
    consultar si ya se confirmó uno — no hace falta que el llamador
    pase el valor a mano."""
    if porcentaje_aumento_aplicado is None:
        porcentaje_aumento_aplicado = porcentaje_aumento_del_periodo(conn, periodo_cerrado)
    periodo_nuevo = sumar_meses(periodo_cerrado, 1)
    resumen = ResumenAvanceMes(periodo_cerrado=periodo_cerrado)
    resumen.ruta_backup = _generar_backup_previo(conn)
    resumen.backup_generado = resumen.ruta_backup is not None
    resumen.profesionales_con_traspaso = _traspasar_saldos(conn, periodo_cerrado)
    resumen.plazos_extendidos_automaticos_aplicados = _aplicar_plazos_extendidos_automaticos(conn, periodo_nuevo)
    resumen.cuotas_cerradas, resumen.planes_finalizados = _cerrar_cuotas(conn, periodo_cerrado)
    resumen.pedidos_lista_espera_eliminados, resumen.pedidos_activos_vencidos_eliminados = _limpiar_lista_espera(
        conn, eliminar_activos_vencidos=eliminar_activos_vencidos_lista_espera,
    )

    resumen.archivos_varios_regenerados = _regenerar_archivos_varios(conn)
    resumen.liquidaciones_antiguas_eliminadas = _limpiar_liquidaciones_antiguas_todos(conn, fecha_actual(conn))
    resumen.liquidaciones_simuladas_antiguas_eliminadas = _limpiar_liquidaciones_simuladas_antiguas(
        conn, fecha_actual(conn),
    )
    resumen.fechas_especiales_antiguas_eliminadas = _limpiar_fechas_especiales_antiguas(conn, periodo_cerrado)
    # Módulo extendido ME1 "Control de pagos": a propósito, avanzar de
    # mes NO toca las instancias Pendientes del período que se cierra —
    # pedido explícito de la clienta (ronda posterior a la que archivaba
    # solas las no abonadas): quedan en pantalla hasta que ella decida
    # archivarlas en blanco o marcarlas como abonadas; `generar_
    # instancias_periodo` (llamado desde el `showEvent` de "Carga y
    # control") se encarga de generar las del período nuevo aparte.
    # DC-06 §6 (hallazgo de la auditoría DC-01/DC-10): retención de 12
    # meses para los snapshots "de operación importante" (ver
    # `aumentos.confirmar_aumento`) — los mensuales de siempre no se
    # tocan, se siguen conservando para siempre.
    resumen.snapshots_operacion_importante_eliminados = limpiar_snapshots_operacion_importante_antiguos(
        conn, fecha_actual(conn),
    )
    if carpeta_base(conn) is not None:
        resumen.ofertas_eliminadas = vaciar_carpeta(carpeta_archivos_varios(conn, SUBCARPETA_OFERTA))

    # Paso 9 (DC-06 §2, último paso del proceso — hallazgo de la auditoría
    # DC-01/DC-10: se generaba como segundo paso, justo después del backup,
    # en vez de al final). No cambia ningún valor calculado (ningún paso de
    # arriba toca ReservaRegular/ReservaAislada/Consultorio.ValorHora*, que
    # es todo lo que `generar_snapshot` lee), pero sí importa para que el
    # snapshot quede como el cierre real del mes, después de que el resto
    # del proceso ya corrió — no una "foto" tomada a mitad de camino.
    resumen.id_snapshot = generar_snapshot(
        conn, periodo_cerrado, porcentaje_aumento_aplicado=porcentaje_aumento_aplicado,
    )

    # Último paso, después de todo lo anterior (que todavía calcula sobre
    # `fecha_actual`/`periodo_actual` del período que se está cerrando):
    # recién acá se mueve el ancla, para que el "hoy" que vieron los pasos
    # de arriba no cambie a mitad de la propia operación de avance.
    conn.execute(
        "UPDATE Configuracion SET PeriodoOperativoActual = ? WHERE IdConfiguracion = 1", (periodo_nuevo,),
    )
    return resumen
