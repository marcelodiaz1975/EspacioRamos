"""Centro de mensajería (DC-02): máquina de colores por profesional.

Categorías R, A y X (esta última, con deuda, pedido posterior de la
clienta) participan. Para R el color se deriva de SaldoCuentaAnterior,
plan de pagos, plazo de pago extendido y estado de envío de la
liquidación del período; para A, de si ya se generó el mensaje de
detalle de aisladas; para X, de si tiene deuda y de cuánto hace que se le
generó el último recordatorio. Las transiciones que no se pueden derivar
de otra tabla (celeste->azul, gris->bordó->gris, marrón->gris->marrón de
X) se trackean en EstadoMensajeriaPeriodo (por profesional y período,
R/A) o directo en Profesional (X, que ya no tiene período operativo
propio) — sin fila/fecha todavía = arranque, nunca bordó (DC-02 §2.2 /
DC-06 §4.2).

Precedencia de colores para R (violeta primero, después gris con posible
recordatorio de fin de mes, después el resto):
    violeta > gris (± bordó) > verde/amarillo/naranja/rojo

Marrón (pedido posterior de la clienta, reemplaza el uso original del
color para "R con deuda dentro de tolerancia" — ver `amarillo` más
abajo): exclusivo de categoría X con SaldoCuentaAnterior > 0 (sin
tolerancia — cualquier deuda cuenta, ya dejó de reservar). Al generar su
mensaje (botón "Generar texto") pasa a gris, y vuelve solo a marrón
cuando pasan `DiasRecordatorioProfesionalXDejoEspacio` días desde esa
generación (`Profesional.FechaUltimoRecordatorioDeudaX`) — a diferencia
de bordó->gris (que se queda en gris el resto del período sin volver
atrás), ACÁ el ciclo se repite solo mientras siga con deuda.

Amarillo (R con deuda dentro de tolerancia): hasta una ronda anterior
tenía un sub-estado propio (marrón/amarillo según si ya se había
generado un "mensaje previo") que ahora quedó sin uso — pedido explícito
de la clienta: "en la práctica, al menos por ahora, va a ser lo mismo
que el verde" (mismo mensaje a generar). El flag que distinguía ese
sub-estado (`EstadoMensajeriaPeriodo.MensajePrevioGenerado`) y los
mensajes que lo acompañaban (Situación 2/3 de DC-02) quedaron en el
código sin ningún llamador desde este módulo — la clienta puede pedir
retomarlos más adelante al revisar los mensajes predefinidos.

Bordó (pedido de la clienta, posterior a DC-02/DC-03): reemplaza a la
vieja reactivación gris->rojo cerca de fin de mes (que solo miraba plan de
pago + deuda del mes en curso) — la clienta la descartó explícitamente y
pidió en su lugar un recordatorio que aplica a CUALQUIER profesional R,
sin importar deuda ni plan: a partir de
`DiasAntesFinMesRecordatorioGeneral` días de fin de mes, un gris pasa a
bordó; al generar su mensaje (botón "Generar texto") vuelve a gris por
el resto del período, aunque sigan dándose las mismas condiciones — se
trackea con `RecordatorioMensajeriaGenerado`. Primera vuelta de este
pedido lo acotaba a quienes tuvieran una `ReservaRegular` vigente — la
clienta pidió después sacar esa condición: "la idea es que se active el
recordatorio en bordó para todos los profesionales de esa categoría",
sin mirar reservas.

Un gris que ya pasó por bordó este período sigue siendo "especial" para
el botón "Generar texto": pedido explícito de la clienta, un reenvío
manual (`recordatorio_mensajeria_ya_generado`) tiene que seguir
generando el mismo mensaje de recordatorio de fin de mes (con los
saldos vigentes al momento del reenvío), no el mensaje de envío de
liquidación que usa el resto de los grises que nunca pasaron por bordó
— la transición de color (bordó->gris) no cambia."""
from __future__ import annotations

import sqlite3
from datetime import date

from app.negocio.dias import fecha_actual, parsear_periodo, periodo_actual, ultimo_dia_mes
from app.negocio.liquidaciones import plazo_extendido_vigente
from app.negocio.mensajes import liquidacion_del_periodo, plan_activo
from app.repositorio.registro import obtener_repositorio

COLORES_R = ("verde", "amarillo", "naranja", "rojo", "violeta", "marron", "bordo", "gris")
COLORES_A = ("celeste", "azul")
COLORES_X = ("marron", "gris")
COLORES_PENDIENTES_ENVIO = ("marron", "verde", "amarillo", "naranja", "rojo", "violeta", "celeste")
COLORES_ENVIADOS = ("azul", "bordo", "gris")


def _estado_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> sqlite3.Row | None:
    filas = obtener_repositorio(conn, "EstadoMensajeriaPeriodo").listar(IdProfesional=id_profesional, Periodo=periodo)
    return filas[0] if filas else None


def _obtener_o_crear_estado_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> sqlite3.Row:
    estado = _estado_periodo(conn, id_profesional, periodo)
    if estado is not None:
        return estado
    repo = obtener_repositorio(conn, "EstadoMensajeriaPeriodo")
    id_estado = repo.crear(IdProfesional=id_profesional, Periodo=periodo)
    return repo.obtener(id_estado)


def marcar_mensaje_previo_generado(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> None:
    """Marrón -> amarillo (DC-02 §2.1): se llama al generar el texto de la
    Situación 3 (mensaje previo) para un profesional marrón."""
    estado = _obtener_o_crear_estado_periodo(conn, id_profesional, periodo)
    obtener_repositorio(conn, "EstadoMensajeriaPeriodo").actualizar(
        estado["IdEstadoMensajeria"], MensajePrevioGenerado=1,
    )


def marcar_mensaje_aislada_generado(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> None:
    """Celeste -> azul (DC-02 §2.1): se llama al generar el Mensaje 1 (detalle
    de aisladas) para un profesional celeste. Idempotente para azul."""
    estado = _obtener_o_crear_estado_periodo(conn, id_profesional, periodo)
    obtener_repositorio(conn, "EstadoMensajeriaPeriodo").actualizar(
        estado["IdEstadoMensajeria"], MensajeAisladaGenerado=1,
    )


def marcar_recordatorio_mensajeria_generado(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> None:
    """Bordó -> gris: se llama al generar el texto del recordatorio de fin
    de mes para un profesional bordó. A diferencia de marrón->amarillo/
    celeste->azul (que suben de urgencia), esta transición baja: una vez
    generado, el profesional se queda en gris el resto del período aunque
    sigan dándose las mismas condiciones (reserva regular activa, dentro
    de la ventana de días antes de fin de mes)."""
    estado = _obtener_o_crear_estado_periodo(conn, id_profesional, periodo)
    obtener_repositorio(conn, "EstadoMensajeriaPeriodo").actualizar(
        estado["IdEstadoMensajeria"], RecordatorioMensajeriaGenerado=1,
    )


def recordatorio_mensajeria_ya_generado(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> bool:
    """True si este profesional ya pasó por bordó en este período (el
    recordatorio de fin de mes ya se generó al menos una vez) — lo usa
    el botón "Generar texto" para, ya en gris, seguir reenviando ESE
    mismo mensaje (actualizado con los saldos vigentes) en vez del
    mensaje de envío de liquidación que usa el resto de los grises que
    nunca pasaron por bordó. Pedido explícito de la clienta: un
    reenvío manual no tiene que perder el tipo de mensaje."""
    estado = _estado_periodo(conn, id_profesional, periodo)
    return estado is not None and bool(estado["RecordatorioMensajeriaGenerado"])


def marcar_fue_violeta_este_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> None:
    """Violeta -> marrón (pedido explícito de la clienta a raíz del caso
    testigo R26 Amato): se llama desde `limpiar_plazos_vencidos_o_
    regularizados` cada vez que un R calcula violeta en el refresco de
    Centro de mensajería — deja memoria de "este R tuvo un plazo de pago
    extendido vigente con deuda real este período", aunque la condición
    que lo hacía violeta (plazo vigente + deuda fuera de tolerancia) deje
    de cumplirse más tarde en el mismo período, por cualquiera de las dos
    vías que puede resolverse ("cuando el plazo vence o cuando la
    situación se regulariza... no necesariamente a todos al mismo
    momento"). Idempotente — no reescribe si ya estaba marcado."""
    estado = _obtener_o_crear_estado_periodo(conn, id_profesional, periodo)
    if not estado["FueVioletaEstePeriodo"]:
        obtener_repositorio(conn, "EstadoMensajeriaPeriodo").actualizar(
            estado["IdEstadoMensajeria"], FueVioletaEstePeriodo=1,
        )


def fue_violeta_este_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> bool:
    """¿Este R calculó violeta al menos una vez en este período? Lo usa
    `color_profesional` para decidir marrón: una vez marcado, se queda
    marcado para el resto del período (el flag no se borra solo), así
    que sigue valiendo aunque el profesional se desmarque/vuelva a
    marcar "Enviada" varias veces dentro del mismo período."""
    estado = _estado_periodo(conn, id_profesional, periodo)
    return estado is not None and bool(estado["FueVioletaEstePeriodo"])


def marcar_recordatorio_deuda_x_generado(conn: sqlite3.Connection, id_profesional: int, hoy: date) -> None:
    """Marrón -> gris (categoría X con deuda, pedido posterior de la
    clienta: "las tareas de X"): se llama al generar el texto del
    recordatorio de deuda. A diferencia de marrón->amarillo (sube de
    urgencia), esta baja — y a diferencia de bordó->gris (se queda en
    gris el resto del período, sin importar nada más), ACÁ vuelve sola a
    marrón cuando pasan `DiasRecordatorioProfesionalXDejoEspacio` días
    desde esta fecha (ver `_debe_recordar_deuda_x`). Se guarda directo en
    `Profesional` (no en `EstadoMensajeriaPeriodo`, que es por período):
    un profesional X ya no tiene período operativo propio, la cuenta de
    días corre sobre el calendario real, no sobre meses de liquidación."""
    obtener_repositorio(conn, "Profesional").actualizar(
        id_profesional, FechaUltimoRecordatorioDeudaX=hoy.isoformat(),
    )


def _debe_recordar_deuda_x(profesional: sqlite3.Row, dias_param: int, hoy: date) -> bool:
    ultima = profesional["FechaUltimoRecordatorioDeudaX"]
    if not ultima:
        return True
    dias_transcurridos = (hoy - date.fromisoformat(ultima)).days
    return dias_transcurridos >= dias_param


def _tolerancia(conn: sqlite3.Connection) -> float:
    cfg = conn.execute("SELECT ToleranciaDeudaDescuento FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    return cfg["ToleranciaDeudaDescuento"] if cfg else 0.0


def _dias_recordatorio_mensajeria(conn: sqlite3.Connection) -> int:
    """Días antes de fin de mes para activar el recordatorio bordó — reusa
    `DiasAntesFinMesRecordatorioGeneral` (ya existía en el schema sin
    ningún lector), expuesto en Configuración general / Valores y
    liquidación."""
    cfg = conn.execute(
        "SELECT DiasAntesFinMesRecordatorioGeneral FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    return cfg["DiasAntesFinMesRecordatorioGeneral"] if cfg else 5


def _dias_recordatorio_deuda_x(conn: sqlite3.Connection) -> int:
    """Días desde el último recordatorio generado para que un profesional
    categoría X con deuda vuelva a aparecer marrón — expuesto en
    Configuración general / Valores y liquidación, por defecto 30."""
    cfg = conn.execute(
        "SELECT DiasRecordatorioProfesionalXDejoEspacio FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    return cfg["DiasRecordatorioProfesionalXDejoEspacio"] if cfg else 30


def _plazo_vigente(profesional: sqlite3.Row, hoy: date) -> bool:
    plazo = profesional["PlazoPagoExtendido"]
    if not plazo:
        return False
    try:
        return date.fromisoformat(plazo) >= hoy
    except ValueError:
        return False


def _limpiar_plazo_extendido(conn: sqlite3.Connection, id_profesional: int) -> None:
    obtener_repositorio(conn, "Profesional").actualizar(
        id_profesional, PlazoPagoExtendido=None, MotivoPlazoExtra=None,
    )


def limpiar_plazos_vencidos_o_regularizados(conn: sqlite3.Connection) -> None:
    """DC-02 §2.4: al vencer el plazo sin marcar enviado, o al regularizarse
    el saldo (confirmado por el usuario: "se pone en cero o entra en
    tolerancia"), el plazo EXCEPCIONAL (`PlazoPagoExtendido`) se borra
    solo — el AUTOMÁTICO (`DiaPlazoExtendidoAutomatico`) nunca, pedido
    explícito de la clienta ("el estado de extensión de plazo permanente
    no se borra nunca, salvo que lo haga yo fehacientemente") — y el
    profesional pasa al color que corresponda según su deuda real. Se
    llama en cada refresco de la pantalla — no hace falta un paso de
    avance de mes para esto.

    De paso (mismo refresco, mismo criterio de "esta es la función de
    escritura que acompaña a `color_profesional`"), marca `FueVioleta
    EstePeriodo` para cualquier R que calcule violeta ahora mismo — es
    la única forma de que, más tarde en el período, cuando el plazo
    venza o el saldo se regularice, `color_profesional` pueda devolver
    marrón en vez de caer directo a verde/amarillo/naranja/rojo como si
    nunca hubiera estado en violeta (pedido explícito de la clienta,
    caso testigo R26 Amato/R38/R54)."""
    hoy = fecha_actual(conn)
    tolerancia = _tolerancia(conn)
    periodo = periodo_actual(conn)
    for p in obtener_repositorio(conn, "Profesional").listar(CategoriaProfesional="R"):
        if not p["PlazoPagoExtendido"] and not p["DiaPlazoExtendidoAutomatico"]:
            continue
        saldo_anterior = p["SaldoCuentaAnterior"] or 0.0
        dentro_tolerancia = saldo_anterior <= tolerancia
        if plazo_extendido_vigente(conn, p, periodo) and not dentro_tolerancia:
            marcar_fue_violeta_este_periodo(conn, p["IdProfesional"], periodo)
        if p["PlazoPagoExtendido"]:
            vigente_excepcional = _plazo_vigente(p, hoy)
            if not vigente_excepcional or dentro_tolerancia:
                _limpiar_plazo_extendido(conn, p["IdProfesional"])


def color_profesional(conn: sqlite3.Connection, profesional: sqlite3.Row, periodo: str) -> str | None:
    """Uno de los colores del Centro de mensajería (DC-02 §2.1 + bordó +
    marrón/gris de X), o None si la categoría no participa (ni R, A ni X
    con deuda). Asume que `limpiar_plazos_vencidos_o_regularizados` ya
    corrió en este refresco — no vuelve a limpiar acá para no mezclar
    lectura con escritura."""
    categoria = profesional["CategoriaProfesional"]
    id_profesional = profesional["IdProfesional"]

    if categoria == "A":
        estado = _estado_periodo(conn, id_profesional, periodo)
        generado = bool(estado["MensajeAisladaGenerado"]) if estado else False
        return "azul" if generado else "celeste"

    if categoria == "X":
        saldo = profesional["SaldoCuentaAnterior"] or 0.0
        if saldo <= 0:
            return None
        hoy = fecha_actual(conn)
        dias_param = _dias_recordatorio_deuda_x(conn)
        return "marron" if _debe_recordar_deuda_x(profesional, dias_param, hoy) else "gris"

    if categoria != "R":
        return None

    hoy = fecha_actual(conn)
    tolerancia = _tolerancia(conn)
    saldo_anterior = profesional["SaldoCuentaAnterior"] or 0.0

    # Bug real reportado por la clienta (casos testigo R26 Amato, R38,
    # R54): `_plazo_vigente` solo mira `PlazoPagoExtendido` materializado
    # — un profesional con `DiaPlazoExtendidoAutomatico` configurado pero
    # sin ese campo materializado para el período vigente nunca se veía
    # violeta acá, aunque `calcular_liquidacion` (vía `plazo_extendido_
    # vigente`, mismo criterio) ya lo tratara como con plazo vigente.
    if plazo_extendido_vigente(conn, profesional, periodo) and saldo_anterior > tolerancia:
        return "violeta"

    liquidacion = liquidacion_del_periodo(conn, id_profesional, periodo)
    if liquidacion is not None and liquidacion["EstadoEnvio"] == "Enviada":
        if _debe_recordar_fin_de_mes(conn, id_profesional, periodo, hoy):
            return "bordo"
        return "gris"

    # Marrón para R (pedido explícito de la clienta, caso testigo R26
    # Amato/R38/R54): un R que CALCULÓ violeta en algún momento de este
    # período (`FueVioletaEstePeriodo`, marcado por `limpiar_plazos_
    # vencidos_o_regularizados`) y todavía no se marcó Enviada, pero cuya
    # situación ya se resolvió (el `if plazo_extendido_vigente...` de
    # arriba no devolvió violeta esta vez — venció el plazo, o el saldo
    # se regularizó, lo que pase primero) pasa a marrón en vez de caer
    # directo a verde/amarillo/naranja/rojo como si nunca hubiera estado
    # en violeta: "ya tengo la liquidación lista para enviar". Se ordena
    # por encima de bordó (ver `_ORDEN_COLOR` en la pantalla) — a
    # diferencia del marrón de categoría X (mismo nombre de color, otro
    # significado y otro orden), acá nunca compite con bordó/gris porque
    # el chequeo de liquidación enviada ya devolvió arriba.
    if fue_violeta_este_periodo(conn, id_profesional, periodo):
        return "marron"

    if saldo_anterior <= 0:
        return "verde"

    # Pedido de la clienta: "amarillo" ya no distingue si el mensaje
    # previo se generó o no (ese flag, MensajePrevioGenerado, quedó sin
    # ningún lector) — cualquier deuda dentro de la tolerancia es
    # amarillo directo, con el mismo tratamiento que verde (mismo mensaje
    # a generar, "Textos del sistema" pendiente de revisar más adelante).
    if saldo_anterior <= tolerancia:
        return "amarillo"

    return "rojo" if plan_activo(conn, id_profesional) is not None else "naranja"


def _debe_recordar_fin_de_mes(conn: sqlite3.Connection, id_profesional: int, periodo: str, hoy: date) -> bool:
    """Gris -> bordó: a N días de fin de mes (parámetro configurable), un
    gris que todavía no generó su recordatorio este período pasa a
    bordó. Sin importar deuda ni plan de pago, ni si sigue reservando
    regular — aplica a CUALQUIER profesional R, pedido explícito de la
    clienta tanto al descartar la vieja reactivación a rojo como, en una
    ronda posterior, al sacarle la condición de "reserva regular activa"
    con la que se armó la primera vez ("la idea es que se active el
    recordatorio en bordó para todos los profesionales de esa
    categoría")."""
    estado = _estado_periodo(conn, id_profesional, periodo)
    if estado is not None and estado["RecordatorioMensajeriaGenerado"]:
        return False
    anio, mes = parsear_periodo(periodo)
    dias_para_fin_de_mes = (ultimo_dia_mes(anio, mes) - hoy).days
    return dias_para_fin_de_mes <= _dias_recordatorio_mensajeria(conn)
