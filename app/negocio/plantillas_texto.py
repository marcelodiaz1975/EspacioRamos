"""Plantillas de texto editables: pedido de la clienta de poder editar sin
tocar código tanto los mensajes automáticos del Centro de mensajería como
la ayuda contextual F1 de cada pantalla (este último, además, es el
hallazgo #23 de la auditoría DC-01/DC-10: "la ayuda F1 funciona y es
contextual, pero no es editable sin tocar código") — más, en una segunda
vuelta, el texto de WhatsApp de Oferta de consultorios/Disponibilidad
(`generar_texto_oferta_busqueda`), auditado explícitamente a pedido de la
clienta para confirmar que no quedaba ningún otro texto generado por el
sistema con el mismo perfil (prosa que la clienta lee/copia/envía a un
profesional o alguien externo). Revisados y descartados en esa auditoría,
por no encajar en ese perfil: `mensaje_conflicto_aislada` (cartel de
error, solo para la operadora, nunca se envía a nadie), `texto_para_
imprimir` de Placas (no es prosa de fábrica, es texto libre que ya se
tipea por placa), y los PDFs (tablas/Paragraphs de ReportLab, un proyecto
de maquetación aparte, no de redacción).

Mecanismo (reusa `sustituir_variables`, ya aprobado para `MensajePredefinido`,
en vez de inventar uno nuevo): cada "slot" del sistema (un mensaje
puntual, la ayuda de una pantalla puntual) tiene una CLAVE fija y un texto
de fábrica hardcodeado en Python (`DEFAULT_*` acá, o el propio
`Seccion.ayuda` para la ayuda F1). `PlantillaTexto` guarda, por clave, un
override opcional — sin fila para esa clave, se usa el texto de fábrica.
No hay alta/baja desde la GUI (los slots son un conjunto fijo que define
el código), solo edición y "Restablecer al original" (que borra la fila,
no la deja en blanco: un texto vacío a propósito es distinto de "no
personalizado" — por eso `guardar_texto_personalizado` nunca persiste
una cadena vacía, la trata como "sin override").

Decisión explícita de la clienta: las partes condicionales de un mensaje
(si hay feriados cargados, si el profesional queda deudor, etc.) las
sigue resolviendo el código — a la plantilla le llegan ya armadas como
una variable más (ej. `{bloque_feriados}`), nunca como lógica editable
dentro del texto. Esto evita que una plantilla mal escrita rompa la
decisión de cuándo mostrar cada sección, a costa de que esos bloques en
sí (la redacción de las 3 líneas de feriados del Mensaje grupal, por
ejemplo) no sean editables en esta primera vuelta — si hace falta,
sumarlos como slots propios más adelante es un cambio acotado."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from app.repositorio.registro import obtener_repositorio


def sustituir_variables(texto: str, variables: dict[str, str]) -> str:
    """Reemplaza "{variable}" en el texto de una plantilla (de
    `MensajePredefinido`, o de las de acá) por su valor. Los saltos de
    línea del texto guardado se respetan tal cual.

    Último paso, pedido explícito de la clienta ("WhatsApp Web
    interpreta mal un '-' al principio de línea, como si fuera una
    llamada/viñeta/formato en vez del carácter literal"): cualquier
    línea que termine empezando con "-" (sea del texto de fábrica, de
    una variable sustituida, o de una plantilla personalizada por la
    clienta) suma un espacio adelante — WhatsApp ya no lo confunde con
    su propia sintaxis. Acá, al final de la única función que arma TODO
    mensaje editable del sistema (automáticos y `MensajePredefinido`),
    cubre a cualquiera sin tener que tocar cada función de armado una
    por una."""
    resultado = texto
    for clave, valor in variables.items():
        resultado = resultado.replace(f"{{{clave}}}", str(valor))
    return "\n".join(f" {linea}" if linea.startswith("-") else linea for linea in resultado.split("\n"))


def obtener_texto_personalizado(conn: sqlite3.Connection, clave: str) -> str | None:
    filas = obtener_repositorio(conn, "PlantillaTexto").listar(Clave=clave)
    return filas[0]["TextoPersonalizado"] if filas and filas[0]["TextoPersonalizado"] else None


def guardar_texto_personalizado(conn: sqlite3.Connection, clave: str, texto: str | None) -> None:
    """`texto` en blanco (o None) restablece al original: se borra la fila
    en vez de guardar una cadena vacía, para no confundir "nunca se
    personalizó" con "se personalizó a propósito como texto vacío"."""
    repo = obtener_repositorio(conn, "PlantillaTexto")
    filas = repo.listar(Clave=clave)
    valor = texto.strip() if texto and texto.strip() else None
    if filas:
        if valor is None:
            repo.eliminar(filas[0]["IdPlantilla"])
        else:
            repo.actualizar(filas[0]["IdPlantilla"], TextoPersonalizado=valor)
    elif valor is not None:
        repo.crear(Clave=clave, TextoPersonalizado=valor)


def resolver_plantilla(conn: sqlite3.Connection, clave: str, default: str) -> str:
    """El texto efectivo para esta clave: el personalizado si existe, si
    no el de fábrica. Separado de `sustituir_variables` porque la ayuda
    F1 no tiene variables que sustituir — solo necesita esta función."""
    personalizado = obtener_texto_personalizado(conn, clave)
    return personalizado if personalizado is not None else default


# --------------------------------------------------------------------------
# Registro de los mensajes automáticos del Centro de mensajería (DC-02/
# DC-03) y del texto de WhatsApp de Oferta/Disponibilidad que pasan a ser
# editables. Separados acá (y no mezclados con la lógica de armado en
# `app.negocio.mensajes`/`app.negocio.oferta_busqueda_whatsapp`) para que
# la pantalla de edición pueda listar nombre/variables sin tener que
# importar ni ejecutar ninguna función de armado de mensajes.
#
# `mensaje_detalle_reserva_aislada` (sumado en una segunda vuelta, después
# de quedar afuera de la primera por su complejidad) arma casi todo su
# cuerpo con loops (llaves, reservas, saldo, pagos, ítems libres, reservas
# posteriores, edificios mencionados, nota de sobres) — mismo criterio que
# `{bloque_feriados}` del Mensaje grupal: todo ese cuerpo se entrega a la
# plantilla como una única variable ya armada, `{detalle_items}`, nunca
# como líneas editables por separado. Lo único que queda editable de
# verdad es el encabezado (título + nombre del profesional).
#
# `oferta_busqueda_whatsapp` (sumado en la misma segunda vuelta) sigue el
# mismo criterio: sus tres secciones con contenido armado por loops
# (detalle de la búsqueda, listado de alternativas, comentario de
# edificios/avisos) se entregan como tres variables de bloque ya
# resueltas — `{bloque_detalle_busqueda}`/`{bloque_alternativas}`/
# `{bloque_comentario}` — nunca editables línea por línea; lo editable de
# verdad son los tres títulos en negrita de WhatsApp ("*Búsqueda
# requerida...*", "*Detalle de la búsqueda*", "*Listado de alternativas
# encontradas*") más, dentro de `{bloque_comentario}`, su propio título
# "*Comentario*" queda adentro del bloque (igual que en el Mensaje
# grupal) para que la sección entera desaparezca junto con su título
# cuando no hay nada que comentar. Los marcadores estructurales de
# WhatsApp (viñetas "- ", la numeración "_Alternativa N_") y la frase de
# "Sin disponibilidad..." quedan del lado del código, dentro de
# `{bloque_alternativas}` — mismo criterio que el resto de las
# condiciones de este mecanismo, el sistema decide cuándo y cómo, nunca
# una plantilla mal escrita.

DEFAULT_SITUACION_1 = (
    "MENSAJE AUTOMATICO\n\n"
    "Al día de la fecha se registra un saldo de {saldo} correspondiente al período anterior, por ende se "
    "retiene la liquidación para ser enviada el {dia_semana} {fecha} contemplando las nuevas cancelaciones "
    "que se vayan a realizar desde ahora hasta ese momento con el fin de que en este plazo se regularice la "
    "situación.\n\n"
    "Se recuerda que los descuentos por cantidad de horas semanales reservadas se realizan únicamente cuando "
    "el saldo está al día al momento de comenzar el nuevo mes, y por otro lado los saldos atrasados que "
    "queden al momento de enviar la nueva liquidación se ajustarán para mantener los mismos actualizados.\n\n"
    "Por cualquier consulta o duda acerca de lo expresado en este texto responder este mensaje para con "
    "gusto conversar todas las inquietudes que pudieran existir.\n\n"
    "Saludos, {nombre_espacio}."
)

DEFAULT_SITUACION_2 = (
    "Hola {nombre}, cómo estás..? Te envío la liquidación del mes de {mes} en forma manual tal cual te había "
    "adelantado que iba a hacer luego del mensaje que se disparó anteriormente en forma automática. Por "
    "cualquier cosa me escribís, saludos..!"
)

DEFAULT_SITUACION_3 = (
    "Hola {nombre}, cómo estás? {cuando} se van a mandar los archivos con las liquidaciones de {mes} a los "
    "profesionales que están al día con sus saldos, en tu caso se va a llegar un mensaje automático en lugar "
    "del PDF, esto es porque quedó un saldo pendiente de {saldo} correspondiente al período anterior.\n\n"
    "Obviamente la diferencia no es significativa, yo luego de ese mensaje te mando el archivo en forma "
    "manual con los descuentos contemplados como siempre, solo te estoy anticipando esta secuencia para que "
    "no te sorprenda ya que todo se hace de manera automática.\n\n"
    "Luego del mensaje te escribo, saludos..!"
)

DEFAULT_SITUACION_5 = (
    "Hola {nombre}, cómo estás..? El mes de {mes} ya se encuentra cerrado en base a tu reserva actual, te va "
    "a llegar en breve un mensaje automático informándote que hay saldos para regularizar en lugar del "
    "archivo de la liquidación del mes.\n\n"
    "Como te informé hace unos días no se pueden trasladar saldos de un mes a otro cuando hay un plan de "
    "pagos acordado. El saldo a regularizar es de {saldo}. Quedo atento a tu comentario para estar al tanto "
    "de como tenés pensado manejar la situación, aguardo tu respuesta, gracias."
)

DEFAULT_ENVIO_LIQUIDACION = (
    "*MENSAJE AUTOMATICO*\n"
    "_(no es necesario responder)_\n\n"
    "*_{nombre_completo}_*\n\n"
    "* Se adjunta liquidación correspondiente al mes de *{mes}*\n"
    "* Abrir el archivo al recibirlo para que quede en guardado en el teléfono\n"
    "* Revisar el contenido, por cualquier duda comunicarse con el administrador"
)

DEFAULT_PLAZO_EXTENDIDO = (
    "*MENSAJE AUTOMATICO*\n"
    "_(no es necesario responder)_\n\n"
    "* Se retiene el envío de la liquidación correspondiente al mes de *{mes}* por plazo extendido acordado "
    "hasta el día {fecha_limite}.\n"
    "* La misma se emitirá incluyendo los pagos realizados desde ahora y hasta ese momento.\n"
    "* El saldo pendiente a regularizar por el mes de {mes_anterior} es de {saldo_anterior}.\n"
    "* Por cualquier duda comunicarse con el administrador."
)

DEFAULT_GRUPAL = (
    "*_RECORDATORIOS VARIOS_*\n"
    "\n"
    "_CIERRE DE RESERVAS_ 👇\n"
    "• El *{dia_cierre} {fecha_cierre}* cerramos las reservas de *{mes}*. Hasta ese día inclusive por "
    "privado podrán informar pagos, vacaciones o cualquier modificación relacionada con dichas reservas.\n"
    "\n"
    "_ENVÍO DE LIQUIDACIONES_👇\n"
    "• El *{dia_envio} {fecha_envio}* se enviarán las liquidaciones de *{mes}*.\n"
    "• Se mantendrán los descuentos habituales por cantidad de horas semanales para las cuentas al día o "
    "con una deuda máxima de {tolerancia} al momento de la emisión.\n"
    "• Los saldos pendientes se actualizarán al trasladarse de un mes a otro.\n"
    "• Quienes tengan dificultades puntuales para cancelar {mes_que_cierra} podrán solicitar por privado, "
    "antes del cierre de reservas, un plazo excepcional para evitar perder los descuentos y recibir los "
    "ajustes mencionados.{bloque_feriados}"
)

DEFAULT_RECORDATORIO_DEUDA_PROFESIONAL_X = (
    "*MENSAJE AUTOMATICO*\n\n"
    "* Al día de la fecha se registra un saldo de {saldo} pendiente de cancelación.\n"
    "* Agradecemos responder este mensaje para comunicarse con el administrador y coordinar para regularizar "
    "la situación\n\n"
    "_{nombre_espacio}_"
)

DEFAULT_RECORDATORIO_FIN_DE_MES = (
    "*_MENSAJE AUTOMATICO_*\n"
    "\n"
    "(Texto recordatorio de carácter informativo, no es necesario responder)\n"
    "\n"
    "*{nombre_profesional}*\n"
    "\n"
    "_ESTADO DE CUENTA ACTUAL_ 👇\n"
    "{estado_cuenta}\n"
    "\n"
    "_CIERRE DE RESERVAS_👇\n"
    "* {fecha_cierre_reservas}\n"
    "\n"
    "_ENVIO DE LIQUIDACIONES_ 👇\n"
    "* {fecha_envio_liquidaciones}{bloque_feriados}{bloque_vacaciones}"
)

DEFAULT_DETALLE_RESERVA_AISLADA = (
    "*DETALLE RESERVA {mes_mayus}*\n"
    "_{nombre_profesional}_\n\n"
    "{detalle_items}"
)

DEFAULT_OFERTA_BUSQUEDA_WHATSAPP = (
    "*Búsqueda requerida por el profesional*\n\n"
    "*Detalle de la búsqueda*\n"
    "{bloque_detalle_busqueda}\n\n"
    "*Listado de alternativas encontradas*\n\n"
    "{bloque_alternativas}"
    "{bloque_comentario}"
)

DEFAULT_OFERTA_BUSQUEDA_COMENTARIO_RESERVAS_REGULARES = (
    "Reservas regulares: Las horas que van de 9 a 11hs de lunes a sábados y las que van de 18 a 21hs de lunes "
    "a viernes son bloques rígidos que no se fraccionan."
)

DEFAULT_OFERTA_BUSQUEDA_COMENTARIO_RESERVAS_AISLADAS = (
    "Reservas aisladas: No hay limitación alguna para reservar horarios bajo esta modalidad."
)

DEFAULT_OFERTA_BUSQUEDA_COMENTARIO_ALTERNATIVAS_OFRECIDAS = (
    "Alternativas ofrecidas: Los horarios ofrecidos pueden ser tomados en forma total o parcial, solo se "
    "muestra la disponibilidad total de los bloques para que el profesional ubique dentro de esas horas su "
    "mejor opción."
)

DEFAULT_AGRADECIMIENTO_TRANSFERENCIA = (
    "Muchas gracias {apodo} 😊\n\n"
    "Seguimos en contacto por cualquier cosa, saludos..!"
)


@dataclass
class PlantillaMensaje:
    clave: str
    nombre: str
    default: str
    variables: tuple[str, ...]


MENSAJES_EDITABLES: list[PlantillaMensaje] = [
    PlantillaMensaje(
        "mensaje_situacion_1", "Aviso de saldo pendiente (se retiene la liquidación)",
        DEFAULT_SITUACION_1, ("saldo", "dia_semana", "fecha", "nombre_espacio"),
    ),
    PlantillaMensaje(
        "mensaje_situacion_2", "Envío manual de liquidación (ya regularizado)",
        DEFAULT_SITUACION_2, ("nombre", "mes"),
    ),
    PlantillaMensaje(
        "mensaje_situacion_3", "Aviso previo de envío de liquidaciones (con saldo pendiente)",
        DEFAULT_SITUACION_3, ("nombre", "cuando", "mes", "saldo"),
    ),
    PlantillaMensaje(
        "mensaje_situacion_5", "Liquidación ya cerrada, saldo a regularizar (con plan de pagos)",
        DEFAULT_SITUACION_5, ("nombre", "mes", "saldo"),
    ),
    PlantillaMensaje(
        "mensaje_envio_liquidacion", "Mensaje que acompaña el PDF de liquidación",
        DEFAULT_ENVIO_LIQUIDACION, ("nombre_completo", "mes"),
    ),
    PlantillaMensaje(
        "mensaje_plazo_extendido", "Plazo de pago extendido vigente (color Violeta)",
        DEFAULT_PLAZO_EXTENDIDO, ("mes", "fecha_limite", "mes_anterior", "saldo_anterior"),
    ),
    PlantillaMensaje(
        "mensaje_grupal", "Mensaje grupal de fin de mes (cierre de reservas y envío de liquidaciones)",
        DEFAULT_GRUPAL, ("dia_cierre", "fecha_cierre", "mes", "mes_que_cierra", "dia_envio", "fecha_envio",
                          "tolerancia", "bloque_feriados"),
    ),
    PlantillaMensaje(
        "mensaje_recordatorio_fin_de_mes", "Recordatorio de fin de mes (color Bordó)",
        DEFAULT_RECORDATORIO_FIN_DE_MES, ("nombre_profesional", "estado_cuenta", "fecha_cierre_reservas",
                                           "fecha_envio_liquidaciones", "bloque_feriados", "bloque_vacaciones"),
    ),
    PlantillaMensaje(
        "mensaje_recordatorio_deuda_profesional_x",
        "Recordatorio de deuda a profesionales que dejaron el espacio (categoría X, color Marrón)",
        DEFAULT_RECORDATORIO_DEUDA_PROFESIONAL_X, ("saldo", "nombre_espacio"),
    ),
    PlantillaMensaje(
        "mensaje_detalle_reserva_aislada", "Detalle de reserva aislada del mes (encabezado)",
        DEFAULT_DETALLE_RESERVA_AISLADA, ("mes_mayus", "nombre_profesional", "detalle_items"),
    ),
    PlantillaMensaje(
        "oferta_busqueda_whatsapp", "Texto de WhatsApp de Oferta de consultorios/Disponibilidad",
        DEFAULT_OFERTA_BUSQUEDA_WHATSAPP, ("bloque_detalle_busqueda", "bloque_alternativas", "bloque_comentario"),
    ),
    PlantillaMensaje(
        "oferta_busqueda_comentario_reservas_regulares",
        'Oferta de consultorios/Disponibilidad: comentario "Reservas regulares" (PDF y WhatsApp)',
        DEFAULT_OFERTA_BUSQUEDA_COMENTARIO_RESERVAS_REGULARES, (),
    ),
    PlantillaMensaje(
        "oferta_busqueda_comentario_reservas_aisladas",
        'Oferta de consultorios/Disponibilidad: comentario "Reservas aisladas" (PDF y WhatsApp)',
        DEFAULT_OFERTA_BUSQUEDA_COMENTARIO_RESERVAS_AISLADAS, (),
    ),
    PlantillaMensaje(
        "oferta_busqueda_comentario_alternativas_ofrecidas",
        'Oferta de consultorios/Disponibilidad: comentario "Alternativas ofrecidas" (PDF y WhatsApp)',
        DEFAULT_OFERTA_BUSQUEDA_COMENTARIO_ALTERNATIVAS_OFRECIDAS, (),
    ),
    PlantillaMensaje(
        "mensaje_agradecimiento_transferencia",
        "Agradecimiento al registrar un pago por transferencia (Pagos/Registrar pagos)",
        DEFAULT_AGRADECIMIENTO_TRANSFERENCIA, ("apodo",),
    ),
]
