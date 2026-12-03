"""Motor de búsqueda de disponibilidad para armar una Oferta de
consultorios (PDF o mensaje de WhatsApp) a pedido de un profesional.

Distinto de Lista de espera (`app.negocio.lista_espera`): ahí un pedido se
persiste en `ListaEspera` y queda en seguimiento (Activo/Resuelto/
Descartado) hasta que se resuelve. Acá la búsqueda es ad-hoc — se arma y
se resuelve en el momento para un documento puntual, sin persistir nada.

Dos niveles de filtros:

  `CriteriosGlobales` — comunes a TODAS las búsquedas del mismo documento:
  tipo (Regular/Aislada, no se pueden mezclar en un mismo documento),
  localidad, edificios, unidades y consultorios sobre los que se busca.

  `Busqueda` — particulares de cada búsqueda dentro del documento: rango
  de fechas, días, horario, si se admite combinar consultorios y con qué
  alcance (nunca cruza de edificio — ver `combinacion`), características
  del consultorio, valor máximo por hora regular, cantidad de horas
  mínimas dentro del bloque (en vez de todo el bloque), y cómo se combina
  con la búsqueda siguiente ("Y"/"O") cuando hay más de una.

Regular vs Aislada:
  Regular — los días pedidos son de la semana, recurrentes: hace falta que
  TODOS tengan cobertura (si falta uno, la búsqueda no tiene alternativas).
  La cobertura de cada día se evalúa contra el mes de `fecha_desde`,
  recorriendo cada ocurrencia real de ese día dentro del mes (ver
  `_ocupado_regular`) — no la aproximación mensual de `grilla.
  calcular_ocupacion_regular` (esa queda para el PDF de Disponibilidad/
  Propuesta, pensada para revisión humana, con otro criterio).

  Aislada — los días pedidos acotan qué días de la semana entran dentro
  del rango [fecha_desde, fecha_hasta]: se evalúa CADA fecha calendario
  del rango que caiga en esos días, y cada una que tenga cobertura es una
  alternativa aparte (no hace falta que todas la tengan).

`Busqueda.combinacion` — alcance de la combinación de consultorios:
  SIN_COMBINAR         — un solo consultorio, no se admite combinar.
  COMBINAR_MISMA_UNIDAD — se puede combinar, pero sin salir de la unidad
                          elegida para el primer tramo (si en algún
                          momento no queda ningún consultorio libre DE ESA
                          unidad, la cobertura de ese bloque falla en vez
                          de saltar a otra unidad).
  COMBINAR_MISMO_EDIFICIO — se puede combinar sin restricción de unidad,
                          pero nunca cruza de edificio (cada edificio del
                          alcance es un canal independiente).

Colores de coincidencia (igual jerarquía que Lista de espera, pero sin
rojo — la combinación nunca cruza edificios, así que ese caso no existe):
  verde    — un solo consultorio cubre todo el bloque.
  amarillo — hace falta combinar, todos los consultorios de la misma unidad.
  naranja  — hace falta combinar, consultorios de distintas unidades del
             mismo edificio (nunca ocurre con COMBINAR_MISMA_UNIDAD).

Varias coincidencias por día: cuando más de un consultorio (de cualquier
unidad/edificio del alcance) puede cubrir el bloque por sí solo, se
reportan TODAS esas opciones (todas "verde") en vez de quedarse con la
primera — el operador decide cuál ofrecer. Si ninguna cubre sola, se
ofrece como respaldo UNA combinación (la primera que se encuentra), no se
buscan todas las combinaciones posibles.

Con "cantidad de horas dentro del rango" (`Busqueda.cantidad_horas_
minimas`, en vez de exigir el rango completo): cada consultorio que
alcance el mínimo ofrece SU PROPIO bloque más largo posible dentro del
rango pedido, sin que el más largo de todos le tape la alternativa a uno
más corto (pedido explícito de la clienta: un consultorio libre 8-18hs y
otro libre 8-14hs, búsqueda 9-18hs con mínimo de 4 horas, tienen que
ofrecerse LAS DOS alternativas — "9 a 18hs" y "9 a 14hs" — no solo la
más larga). Ver `_opciones_individuales_por_consultorio`.

Un mismo consultorio puede además tener MÁS DE UN bloque libre dentro
del rango pedido, separados por un tramo ocupado en el medio — bug real
reportado por la clienta: buscando una hora regular (mínimo 1hs) los
viernes de 15 a 18hs, el consultorio 3 de "15 'H'" tenía 15-16 libre,
16-17 ocupado por otro profesional y 17-18 recién liberado (una
`ReservaRegular` vigente solo hasta fin del mes activo) — el sistema
solo ofrecía 15-16 (el primer bloque que alcanzaba el mínimo) y nunca
llegaba a mostrar el 17-18, el que de verdad le importaba ofrecer
porque era el que se acababa de liberar. `_bloques_libres_individual`
(antes `_mejor_bloque_individual`, devolvía uno solo) encuentra TODOS
los tramos libres maximales de ese consultorio que alcancen el mínimo
pedido, no solo el primero/más largo — cada uno se ofrece como una
alternativa "verde" propia, mismo criterio que ya regía entre
consultorios DISTINTOS, ahora también dentro de uno mismo.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.negocio.ausencias import esta_ausente
from app.negocio.dias import (
    fecha_a_dia_semana,
    fecha_actual,
    parsear_periodo,
    periodo_actual,
    primer_dia_mes,
    sumar_meses,
    ultimo_dia_mes,
)
from app.negocio.feriados import hay_fecha_especial_activa
from app.negocio.licencias import tiene_licencia
from app.negocio.vacaciones import tiene_vacacion
from app.pdf.estilos import clave_orden_unidad

TIPO_REGULAR = "Regular"
TIPO_AISLADA = "Aislada"

# Tamaños predefinidos de consultorio (Consultorio.TamanoClasificacion,
# catálogo cerrado): usados tanto por el campo de la ficha del consultorio
# como por el filtro de tamaño de Oferta de consultorios, para que el
# filtro siempre pueda encontrar coincidencia exacta.
TAMANOS_CONSULTORIO = ["Grande", "Intermedio", "Chico"]

SALIDA_PDF = "PDF"
SALIDA_TEXTO = "Texto"

SIN_COMBINAR = "Ninguna"
COMBINAR_MISMA_UNIDAD = "MismaUnidad"
COMBINAR_MISMO_EDIFICIO = "MismoEdificio"

VERDE = "verde"
AMARILLO = "amarillo"
NARANJA = "naranja"


@dataclass
class CriteriosGlobales:
    tipo_busqueda: str  # TIPO_REGULAR | TIPO_AISLADA
    ids_edificio: list[int]
    localidad: str | None = None
    ids_unidad: list[int] | None = None  # None = todas las de los edificios seleccionados
    ids_consultorio: list[int] | None = None  # None = todos los de las unidades seleccionadas
    salida: str = SALIDA_PDF  # SALIDA_PDF | SALIDA_TEXTO — a dónde vuelca el resultado, no es un criterio de búsqueda
    # Qué tan identificada queda cada alternativa en el documento (ver
    # `app.negocio.oferta_busqueda_texto.detalle_tramo`): las tres
    # combinaciones con sentido son unidad+consultorio (detalle
    # completo), unidad sola (detalle reducido de siempre) y ninguna de
    # las dos (solo días y horarios) — `identificar_consultorio=True`
    # con `identificar_unidad=False` no tiene un caso de uso real (la
    # pantalla lo impide, ver `_PanelOferta._al_desmarcar_identificar_
    # unidad`), así que el código que lee estos dos campos normaliza
    # igual por las dudas (consultorio implica unidad).
    identificar_unidad: bool = True
    identificar_consultorio: bool = True


@dataclass
class Busqueda:
    fecha_desde: str
    fecha_hasta: str | None  # None solo válido en Regular (vigencia indefinida)
    dias: list[str]
    hora_desde: float
    hora_hasta: float
    combinacion: str = COMBINAR_MISMO_EDIFICIO  # SIN_COMBINAR | COMBINAR_MISMA_UNIDAD | COMBINAR_MISMO_EDIFICIO
    apto_camilla: bool = False
    ventana: bool = False
    sillones: bool = False
    placard: bool = False
    tamano: str | None = None
    valor_maximo_hora: float | None = None
    cantidad_horas_minimas: float | None = None
    combinacion_con_siguiente: str | None = None  # "Y" | "O" | None (última búsqueda)


@dataclass
class TramoCobertura:
    id_consultorio: int
    hora_inicio: float
    hora_fin: float


@dataclass
class Opcion:
    """Una forma posible de cubrir el bloque pedido: un color (según haga
    falta combinar o no) y los tramos que la componen (uno solo si no hace
    falta combinar)."""
    color: str
    tramos: list[TramoCobertura]


@dataclass
class Alternativa:
    """Una alternativa encontrada, con todas las opciones de cobertura que
    se hayan podido armar para ese día. `fecha` es None en Regular (el día
    de la semana se cubre de forma recurrente); en Aislada es la fecha
    calendario puntual que tuvo cobertura.

    `avisos` — solo se completa en Regular: fechas puntuales del mes en
    las que, pese a que el horario da libre de forma recurrente, hay una
    ReservaAislada confirmada superpuesta con alguno de los tramos
    ofrecidos. La disponibilidad regular se calcula IGNORANDO las horas
    aisladas (no las bloquea — una reserva aislada no debería impedir
    ofrecer un horario regular a futuro), pero se avisa igual para poder
    evaluar más adelante si conviene reubicar esa hora aislada."""
    dia_semana: str
    fecha: str | None
    opciones: list[Opcion]
    avisos: list[str] = field(default_factory=list)


@dataclass
class ResultadoBusqueda:
    alternativas: list[Alternativa] = field(default_factory=list)


def fecha_inicio_default(conn: sqlite3.Connection, tipo_busqueda: str) -> str:
    """Regular: 1er día del mes siguiente al período en curso. Aislada:
    mañana."""
    if tipo_busqueda == TIPO_REGULAR:
        anio, mes = parsear_periodo(sumar_meses(periodo_actual(conn), 1))
        return primer_dia_mes(anio, mes).isoformat()
    return (fecha_actual(conn) + timedelta(days=1)).isoformat()


def fecha_fin_default(tipo_busqueda: str, fecha_desde: str) -> str | None:
    """Regular: indefinida (None). Aislada: una semana (7 días) a partir
    de `fecha_desde`."""
    if tipo_busqueda == TIPO_REGULAR:
        return None
    return (date.fromisoformat(fecha_desde) + timedelta(days=7)).isoformat()


def _consultorios_candidatos(
    conn: sqlite3.Connection, globales: CriteriosGlobales, busqueda: Busqueda,
) -> list[sqlite3.Row]:
    # Localidad/NombreEdificioReal/DepartamentoReal (además de IdEdificioReal,
    # que ya se usaba para agrupar por edificio) se suman para poder ordenar
    # las opciones encontradas — ver `_clave_orden_opcion` — sin tener que
    # volver a consultar la base más adelante. LEFT JOIN Localidad: Edificio.
    # IdLocalidad admite nulo (mismo criterio que el resto del sistema).
    filas = conn.execute(
        "SELECT c.*, u.IdEdificio AS IdEdificioReal, u.Departamento AS DepartamentoReal, "
        "e.Nombre AS NombreEdificioReal, loc.Localidad AS LocalidadReal "
        "FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad "
        "JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
        "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad"
    ).fetchall()
    resultado = []
    for c in filas:
        if globales.ids_edificio and c["IdEdificioReal"] not in globales.ids_edificio:
            continue
        if globales.ids_unidad and c["IdUnidad"] not in globales.ids_unidad:
            continue
        if globales.ids_consultorio and c["IdConsultorio"] not in globales.ids_consultorio:
            continue
        if busqueda.apto_camilla and not c["AptoCamilla"]:
            continue
        if busqueda.ventana and not c["Ventana"]:
            continue
        if busqueda.sillones and not c["Sillones"]:
            continue
        if busqueda.placard and not c["Placard"]:
            continue
        if busqueda.tamano and (c["TamanoClasificacion"] or "").strip().lower() != busqueda.tamano.strip().lower():
            continue
        if busqueda.valor_maximo_hora is not None and (c["ValorHoraRegularActual"] or 0) > busqueda.valor_maximo_hora:
            continue
        resultado.append(c)
    return resultado


def _candidatos_por_edificio(candidatos: list[sqlite3.Row]) -> dict[int, dict[int, sqlite3.Row]]:
    por_edificio: dict[int, dict[int, sqlite3.Row]] = {}
    for c in candidatos:
        por_edificio.setdefault(c["IdEdificioReal"], {})[c["IdConsultorio"]] = c
    return por_edificio


def _duracion_libre(id_consultorio: int, indice_hora: int, horas: list[int], libres_por_hora: dict) -> int:
    """Cantidad de horas consecutivas, arrancando en horas[indice_hora], en
    que id_consultorio sigue libre — para preferir, al elegir entre varios
    candidatos, el que evita el próximo cambio más lejos en el tiempo (menos
    tramos, combinación más simple de leer)."""
    cuenta = 0
    for h in horas[indice_hora:]:
        if id_consultorio not in libres_por_hora[h]:
            break
        cuenta += 1
    return cuenta


def _elegir_consultorio(
    libres_ids: list[int], candidatos_por_id: dict, actual_id: int | None,
    indice_hora: int, horas: list[int], libres_por_hora: dict,
) -> int:
    if actual_id in libres_ids:
        return actual_id

    def clave(i: int) -> tuple[int, int]:
        # A igual duración libre restante, desempata por menor id (elección
        # estable y predecible).
        return (_duracion_libre(i, indice_hora, horas, libres_por_hora), -i)

    actual = candidatos_por_id.get(actual_id) if actual_id is not None else None
    if actual is not None:
        misma_unidad = [i for i in libres_ids if candidatos_por_id[i]["IdUnidad"] == actual["IdUnidad"]]
        if misma_unidad:
            return max(misma_unidad, key=clave)
    return max(libres_ids, key=clave)


def _libres_por_hora(candidatos_por_id: dict, horas: list[int], ocupado_lookup) -> dict[int, list[int]] | None:
    libres_por_hora = {}
    for h in horas:
        libres = [i for i in candidatos_por_id if not ocupado_lookup(i, h)]
        if not libres:
            return None
        libres_por_hora[h] = libres
    return libres_por_hora


def _combinacion_subrango(candidatos_por_id: dict, horas: list[int], libres_por_hora: dict, combinacion: str) -> list[TramoCobertura] | None:
    """Barrido hora por hora armando la combinación — asume que ya se
    probó que ningún consultorio solo cubre todo el sub-rango. Con
    COMBINAR_MISMA_UNIDAD, la unidad queda fija desde el primer tramo: si
    en algún momento no hay ningún consultorio libre DE ESA unidad, la
    cobertura falla entera en vez de saltar a otra unidad."""
    if combinacion == SIN_COMBINAR:
        return None

    unidad_fija: int | None = None
    tramos: list[TramoCobertura] = []
    actual_id: int | None = None
    inicio_tramo = horas[0]
    for indice_hora, h in enumerate(horas):
        libres = libres_por_hora[h]
        if combinacion == COMBINAR_MISMA_UNIDAD and unidad_fija is not None:
            libres = [i for i in libres if candidatos_por_id[i]["IdUnidad"] == unidad_fija]
            if not libres:
                return None
        elegido = _elegir_consultorio(libres, candidatos_por_id, actual_id, indice_hora, horas, libres_por_hora)
        if combinacion == COMBINAR_MISMA_UNIDAD and unidad_fija is None:
            unidad_fija = candidatos_por_id[elegido]["IdUnidad"]
        if actual_id is not None and elegido != actual_id:
            tramos.append(TramoCobertura(actual_id, inicio_tramo, h))
            inicio_tramo = h
        actual_id = elegido
    tramos.append(TramoCobertura(actual_id, inicio_tramo, horas[-1] + 1))
    return tramos


def _clasificar_color(candidatos_por_id: dict, ids_consultorio: set[int]) -> str:
    if len(ids_consultorio) == 1:
        return VERDE
    unidades = {candidatos_por_id[i]["IdUnidad"] for i in ids_consultorio}
    return AMARILLO if len(unidades) == 1 else NARANJA


def _opciones_en_horas(
    candidatos_por_edificio: dict[int, dict[int, sqlite3.Row]], horas: list[int], ocupado_lookup, combinacion: str,
) -> list[Opcion] | None:
    """None si ningún edificio del alcance puede cubrir estas horas (ni
    solo ni combinando). Si no, TODAS las opciones encontradas: las de un
    solo consultorio (una por cada consultorio libre, en cualquier
    edificio) MÁS una combinación por cada edificio que pueda armar una
    (siempre se prueban las dos vías — encontrar una opción de un solo
    consultorio en un edificio no descarta ofrecer también una
    combinación en ese u otro edificio)."""
    libres_por_edificio: dict[int, dict[int, list[int]]] = {}
    for id_edificio, candidatos_por_id in candidatos_por_edificio.items():
        libres_por_hora = _libres_por_hora(candidatos_por_id, horas, ocupado_lookup)
        if libres_por_hora is not None:
            libres_por_edificio[id_edificio] = libres_por_hora
    if not libres_por_edificio:
        return None

    opciones: list[Opcion] = []
    verdes_por_edificio: dict[int, set[int]] = {}
    for id_edificio, libres_por_hora in libres_por_edificio.items():
        candidatos_por_id = candidatos_por_edificio[id_edificio]
        verdes = set()
        for id_consultorio in candidatos_por_id:
            if all(id_consultorio in libres_por_hora[h] for h in horas):
                tramo = TramoCobertura(id_consultorio, horas[0], horas[-1] + 1)
                opciones.append(Opcion(color=VERDE, tramos=[tramo]))
                verdes.add(id_consultorio)
        verdes_por_edificio[id_edificio] = verdes

    # La combinación busca SOLO entre los consultorios que no alcanzan por
    # sí solos — si se dejaran los "verdes" en la bolsa, el barrido greedy
    # se queda pegado al que está libre todo el rango (siempre "disponible"
    # para seguir) y nunca llega a explorar una combinación real entre los
    # demás, aunque exista.
    for id_edificio, libres_por_hora in libres_por_edificio.items():
        candidatos_por_id = candidatos_por_edificio[id_edificio]
        verdes = verdes_por_edificio[id_edificio]
        candidatos_restantes = {i: c for i, c in candidatos_por_id.items() if i not in verdes}
        if len(candidatos_restantes) < 2:
            continue
        libres_restantes = {h: [i for i in libres if i not in verdes] for h, libres in libres_por_hora.items()}
        if any(not libres_restantes[h] for h in horas):
            continue
        tramos = _combinacion_subrango(candidatos_restantes, horas, libres_restantes, combinacion)
        if tramos is None:
            continue
        color = _clasificar_color(candidatos_por_id, {t.id_consultorio for t in tramos})
        opciones.append(Opcion(color=color, tramos=tramos))

    return opciones if opciones else None


def _bloques_libres_individual(
    id_consultorio: int, hd: int, hh: int, dur: int, ocupado_lookup,
) -> list[tuple[int, int]]:
    """TODOS los sub-rangos maximales dentro de [hd, hh) en los que
    `id_consultorio`, por sí solo, está libre — cada uno con al menos
    `dur` horas. "Maximal" es la extensión real libre completa de cada
    tramo (nunca solo `dur` horas de él, ver `test_cantidad_horas_
    minimas_ofrece_el_bloque_mas_grande_no_solo_el_minimo`), y puede
    haber más de uno si el consultorio tiene un tramo ocupado en el
    medio separando dos ventanas libres (bug real: ver docstring del
    módulo, caso consultorio 3 de "15 'H'"). Lista vacía si ni el bloque
    mínimo entra en ningún lado de [hd, hh)."""
    libre = [not ocupado_lookup(id_consultorio, h) for h in range(hd, hh)]
    bloques = []
    inicio = None
    for i, esta_libre in enumerate(libre + [False]):  # centinela final para cerrar el último tramo
        if esta_libre and inicio is None:
            inicio = i
        elif not esta_libre and inicio is not None:
            if i - inicio >= dur:
                bloques.append((hd + inicio, hd + i))
            inicio = None
    return bloques


def _opciones_individuales_por_consultorio(
    candidatos_por_edificio: dict[int, dict[int, sqlite3.Row]], hd: int, hh: int, dur: int, ocupado_lookup,
) -> list[Opcion]:
    """Pedido explícito de la clienta: con "cantidad de horas dentro del
    rango" tildado, cada consultorio candidato (de cualquier edificio del
    alcance) ofrece SU(S) PROPIO(S) bloque(s) libre(s) (ver
    `_bloques_libres_individual`) — nunca comparten una única ventana
    horaria entre todos. Ejemplo real: un consultorio libre de 8 a 18hs y
    otro libre de 8 a 14hs, búsqueda de 9 a 18hs con 4 horas de mínimo —
    antes solo se ofrecía "9 a 18hs" (el primero que cerraba con la
    ventana más larga posible) y la alternativa más corta "9 a 14hs" del
    segundo consultorio quedaba afuera, aunque también cumplía el
    mínimo. Acá cada uno entra con su propia duración, sin que uno tape
    al otro — y lo mismo dentro de UN SOLO consultorio con dos ventanas
    libres separadas por un tramo ocupado: las dos se ofrecen, no solo
    la primera."""
    opciones = []
    for candidatos_por_id in candidatos_por_edificio.values():
        for id_consultorio in candidatos_por_id:
            for inicio, fin in _bloques_libres_individual(id_consultorio, hd, hh, dur, ocupado_lookup):
                opciones.append(Opcion(color=VERDE, tramos=[TramoCobertura(id_consultorio, inicio, fin)]))
    return opciones


def _opciones_con_duracion(
    candidatos_por_edificio: dict[int, dict[int, sqlite3.Row]], busqueda: Busqueda, ocupado_lookup,
) -> list[Opcion] | None:
    """`cantidad_horas_minimas` es el mínimo que alcanza para cubrir el
    pedido, no el máximo a ofrecer (pedido explícito de la clienta): se
    busca el bloque más grande posible dentro de [hora_desde, hora_hasta)
    que tenga al menos esa duración — probando primero el rango pedido
    completo y achicándolo recién si no cierra, nunca agrandándolo más
    allá de lo que se buscó. A igual longitud, se prefiere el inicio más
    temprano (mismo criterio que antes). El profesional ve el bloque real
    completo y elige dentro de él qué hora tomar.

    Las opciones de UN SOLO consultorio ("verde") se calculan por
    separado para cada consultorio (`_opciones_individuales_por_
    consultorio`), cada una con su propio bloque — sin minimizar: con el
    rango pedido completo (`cantidad_horas_minimas` sin tildar, `dur ==
    hh - hd`), esto da exactamente el mismo resultado que antes (todo
    consultorio libre el rango entero, con ESE rango como único bloque
    posible). Las opciones de COMBINACIÓN (más de un consultorio,
    amarillo/naranja) siguen buscándose como antes: la primera que cierra
    probando desde el rango más largo hacia abajo — no se buscan todas
    las combinaciones posibles, mismo criterio ya documentado al tope de
    este módulo."""
    hd, hh = int(busqueda.hora_desde), int(busqueda.hora_hasta)
    dur = int(busqueda.cantidad_horas_minimas) if busqueda.cantidad_horas_minimas else hh - hd
    if dur <= 0 or dur > hh - hd:
        return None

    opciones = _opciones_individuales_por_consultorio(candidatos_por_edificio, hd, hh, dur, ocupado_lookup)

    for longitud in range(hh - hd, dur - 1, -1):
        encontrada_combinacion = False
        for inicio in range(hd, hh - longitud + 1):
            resultado = _opciones_en_horas(
                candidatos_por_edificio, list(range(inicio, inicio + longitud)), ocupado_lookup, busqueda.combinacion,
            )
            if resultado is not None:
                opciones += [op for op in resultado if op.color != VERDE]
                encontrada_combinacion = True
                break
        if encontrada_combinacion:
            break

    return opciones if opciones else None


def _ocupado_regular(conn: sqlite3.Connection, anio: int, mes: int, dia_semana: str, fecha_desde: date):
    """Bug real reportado por la clienta, con su base real adjunta para
    investigar: "Estoy generando una oferta por opciones de una hora
    los viernes entre 15 y 18hs. Tengo un consultorio... que se libera
    en enero, la consulta es a partir de diciembre, me lo está
    mostrando como alternativa. No tendría que hacerlo."

    `grilla.calcular_ocupacion_regular` (usada antes acá directo) trata
    cualquier `VigenciaFin` que caiga dentro del mes activo (o el
    siguiente) como "ya liberado" para TODO ese mes — aproximación a
    propósito para la vista humana de Disponibilidad/Propuesta (ver
    `grilla._termina_pronto`, que sigue sin tocarse: la usan el PDF de
    Disponibilidad y Propuesta con ese mismo criterio, deliberado).
    Para esta búsqueda, atada a un día de semana puntual, esa
    aproximación por mes entero puede quedar lisa y llanamente mal: si
    la ÚLTIMA ocurrencia real de `dia_semana` dentro del mes buscado
    todavía cae dentro de la vigencia vieja, ese día de la semana no
    tiene ningún hueco libre en todo el mes (recién se libera el que
    viene), por más que `VigenciaFin` caiga dentro del mes activo. Caso
    real: reserva de los viernes con `VigenciaFin` 31/12 (un jueves) —
    el último viernes antes de esa fecha es el 25/12, el próximo ya es
    1/1 — ningún viernes de diciembre queda libre.

    Se recorre cada fecha real de `dia_semana` dentro de [`fecha_desde`
    si cae en este mes, fin de mes] contra `ReservaRegular.
    VigenciaInicio`/`VigenciaFin` directo (sin pasar por la
    aproximación mensual): el slot queda ocupado para el mes solo si
    TODAS esas fechas están cubiertas (por una reserva sola o por más
    de una combinada, sin dejar ningún hueco) — si queda AL MENOS una
    ocurrencia libre dentro del mes, alcanza para poder arrancar el
    compromiso semanal nuevo desde esa fecha, así que el slot se sigue
    ofreciendo este mismo mes (mismo criterio que ya aceptó la clienta
    para "VigenciaFin cae justo el último día del mes activo": no exige
    que esté libre desde el día 1)."""
    primer_dia = max(primer_dia_mes(anio, mes), fecha_desde)
    ultimo = ultimo_dia_mes(anio, mes)
    fechas_del_dia = []
    fecha = primer_dia
    while fecha <= ultimo:
        if fecha_a_dia_semana(fecha) == dia_semana:
            fechas_del_dia.append(fecha.isoformat())
        fecha += timedelta(days=1)

    ocupado: set[tuple[int, int]] = set()
    if fechas_del_dia:
        reservas = conn.execute("SELECT * FROM ReservaRegular WHERE DiaSemana = ?", (dia_semana,)).fetchall()
        cubiertas: dict[tuple[int, int], set[str]] = {}
        for r in reservas:
            for h in range(int(r["HoraInicio"]), int(r["HoraFin"])):
                for fecha_iso in fechas_del_dia:
                    if r["VigenciaInicio"] <= fecha_iso and (not r["VigenciaFin"] or r["VigenciaFin"] >= fecha_iso):
                        cubiertas.setdefault((r["IdConsultorio"], h), set()).add(fecha_iso)
        ocupado = {clave for clave, fechas in cubiertas.items() if fechas == set(fechas_del_dia)}
    return lambda id_consultorio, hora: (id_consultorio, hora) in ocupado


def _avisos_aislada_regular(
    conn: sqlite3.Connection, anio: int, mes: int, dia_semana: str, opciones: list[Opcion], fecha_desde: date,
) -> list[str]:
    """Fechas puntuales del mes que caen en `dia_semana` donde alguno de
    los tramos ofrecidos (de cualquier opción) se superpone con una
    ReservaAislada confirmada en ese consultorio — la disponibilidad
    regular no las tiene en cuenta para bloquear (ver docstring de
    `Alternativa.avisos`), pero se reportan para decisión manual.

    Nunca antes de `fecha_desde` (pedido explícito de la clienta): la
    oferta regular recién arranca a partir de esa fecha (lo que haya
    pasado antes, en el mismo mes, no es parte de lo que se está
    ofreciendo) — antes se recorría el mes completo desde el día 1, así
    que una `fecha_desde` a mitad de mes podía avisar de una hora
    aislada en una fecha anterior a la propia búsqueda, ruido sin sentido
    ("se ofrece algo sobre fechas que van a estar disponibles")."""
    avisos = []
    fecha = max(primer_dia_mes(anio, mes), fecha_desde)
    ultimo = ultimo_dia_mes(anio, mes)
    tramos = [t for op in opciones for t in op.tramos]
    while fecha <= ultimo:
        if fecha_a_dia_semana(fecha) == dia_semana:
            fecha_iso = fecha.isoformat()
            for t in tramos:
                filas = conn.execute(
                    "SELECT * FROM ReservaAislada WHERE IdConsultorio = ? AND Fecha = ? AND Estado = 'Confirmada'",
                    (t.id_consultorio, fecha_iso),
                ).fetchall()
                for r in filas:
                    if r["HoraInicio"] < t.hora_fin and t.hora_inicio < r["HoraFin"]:
                        avisos.append(
                            f"Atención: el {fecha_iso} hay una hora aislada asignada en el consultorio "
                            f"#{t.id_consultorio} de {r['HoraInicio']:g} a {r['HoraFin']:g}hs, dentro de este bloque."
                        )
        fecha += timedelta(days=1)
    return avisos


def _ocupado_fecha(conn: sqlite3.Connection, fecha: date):
    """Pedido explícito de la clienta: la búsqueda de disponibilidad de
    horas aisladas tiene que contemplar que, para esta fecha puntual, un
    horario regular puede quedar libre por feriado/día no laborable,
    ausencia, vacación o licencia del profesional regular — mismo
    criterio exacto que ya usa `verificar_conflictos_aislada`
    (`app.negocio.reservas`) al validar una reserva aislada nueva, y que
    `calcular_ocupacion_fecha` (`app.negocio.grilla`, DC-03 Mensaje 2
    Variante B) usa para mostrar disponibilidad real de un día puntual
    — antes esta función no los tenía en cuenta, así que la Oferta de
    consultorios (Aislada) podía no ofrecer un horario que en los hechos
    estaba libre ese día. `hay_fecha_especial_activa` (no `es_feriado_
    relevante`), mismo motivo que en `reservas.py`: cualquier fecha
    especial activa cuenta, sin importar si además descuenta plata."""
    dia_semana = fecha_a_dia_semana(fecha)
    fecha_iso = fecha.isoformat()
    es_feriado = hay_fecha_especial_activa(conn, fecha_iso)
    ocupado: dict[tuple[int, int], bool] = {}
    for r in conn.execute("SELECT * FROM ReservaRegular WHERE DiaSemana = ?", (dia_semana,)):
        if r["VigenciaInicio"] > fecha_iso:
            continue
        if r["VigenciaFin"] and r["VigenciaFin"] < fecha_iso:
            continue
        if (
            es_feriado
            or esta_ausente(conn, r["IdProfesional"], fecha_iso, r["IdConsultorio"])
            or tiene_vacacion(conn, r["IdProfesional"], fecha_iso)
            or tiene_licencia(conn, r["IdProfesional"], fecha_iso)
        ):
            continue  # el profesional regular no va a estar: el consultorio queda libre
        for h in range(int(r["HoraInicio"]), int(r["HoraFin"])):
            ocupado[(r["IdConsultorio"], h)] = True
    for r in conn.execute("SELECT * FROM ReservaAislada WHERE Fecha = ? AND Estado = 'Confirmada'", (fecha_iso,)):
        for h in range(int(r["HoraInicio"]), int(r["HoraFin"])):
            ocupado[(r["IdConsultorio"], h)] = True
    return lambda id_consultorio, hora: ocupado.get((id_consultorio, hora), False)


def _clave_orden_opcion(opcion: Opcion, candidatos_por_id: dict[int, sqlite3.Row]) -> tuple:
    """Orden pedido por la clienta para listar las opciones encontradas en
    el PDF/texto de WhatsApp (el día de la semana/fecha ya ordena las
    `Alternativa` entre sí — ver `resolver_busqueda`): localidad, edificio,
    unidad (`clave_orden_unidad`, mismo criterio ya usado en el resto del
    sistema: departamentos con letra tipo PB/EP primero, pisos numéricos
    ascendente después) y, por último, número de consultorio. Se ordena por
    el PRIMER tramo de la opción — en una combinación, `_combinacion_
    subrango` ya arranca esa lista en la hora más temprana, así que es el
    tramo más representativo para decidir dónde cae la opción entera."""
    primer_tramo = opcion.tramos[0]
    c = candidatos_por_id.get(primer_tramo.id_consultorio)
    if c is None:
        return ("", "", (2.0, ""), 0)
    return (
        c["LocalidadReal"] or "", c["NombreEdificioReal"] or "",
        clave_orden_unidad(c["DepartamentoReal"]), c["NumeroConsultorio"],
    )


def resolver_busqueda(conn: sqlite3.Connection, globales: CriteriosGlobales, busqueda: Busqueda) -> ResultadoBusqueda:
    candidatos = _consultorios_candidatos(conn, globales, busqueda)
    candidatos_por_edificio = _candidatos_por_edificio(candidatos)
    if not candidatos_por_edificio or not busqueda.dias:
        return ResultadoBusqueda()
    candidatos_por_id = {c["IdConsultorio"]: c for c in candidatos}

    def ordenar(opciones: list[Opcion]) -> list[Opcion]:
        return sorted(opciones, key=lambda op: _clave_orden_opcion(op, candidatos_por_id))

    alternativas: list[Alternativa] = []

    if globales.tipo_busqueda == TIPO_REGULAR:
        fecha_desde = date.fromisoformat(busqueda.fecha_desde)
        anio, mes = fecha_desde.year, fecha_desde.month
        opciones_por_dia: dict[str, list[Opcion]] = {}
        for dia in busqueda.dias:
            opciones = _opciones_con_duracion(
                candidatos_por_edificio, busqueda, _ocupado_regular(conn, anio, mes, dia, fecha_desde),
            )
            if opciones is not None:
                opciones_por_dia[dia] = opciones
        if len(opciones_por_dia) != len(busqueda.dias):
            return ResultadoBusqueda()  # Regular: todos los días pedidos tienen que coincidir
        for dia in busqueda.dias:
            opciones = ordenar(opciones_por_dia[dia])
            avisos = _avisos_aislada_regular(conn, anio, mes, dia, opciones, fecha_desde)
            alternativas.append(Alternativa(dia_semana=dia, fecha=None, opciones=opciones, avisos=avisos))
    else:
        fecha = date.fromisoformat(busqueda.fecha_desde)
        fecha_fin = date.fromisoformat(busqueda.fecha_hasta) if busqueda.fecha_hasta else fecha
        while fecha <= fecha_fin:
            dia_semana = fecha_a_dia_semana(fecha)
            if dia_semana in busqueda.dias:
                opciones = _opciones_con_duracion(candidatos_por_edificio, busqueda, _ocupado_fecha(conn, fecha))
                if opciones is not None:
                    alternativas.append(
                        Alternativa(dia_semana=dia_semana, fecha=fecha.isoformat(), opciones=ordenar(opciones))
                    )
            fecha += timedelta(days=1)

    return ResultadoBusqueda(alternativas=alternativas)


def _grupos_por_combinacion(busquedas: list[Busqueda]) -> list[list[int]]:
    """Agrupa índices de búsquedas consecutivas encadenadas con "Y"
    (`Busqueda.combinacion_con_siguiente`): cada grupo es un paquete que
    tiene que cubrirse entero o no ofrecerse nada de él. Un grupo termina
    en la primera búsqueda con combinación "O" (o None, la última)."""
    if not busquedas:
        return []
    grupos: list[list[int]] = []
    actual = [0]
    for i in range(len(busquedas) - 1):
        if busquedas[i].combinacion_con_siguiente == "Y":
            actual.append(i + 1)
        else:
            grupos.append(actual)
            actual = [i + 1]
    grupos.append(actual)
    return grupos


def resolver_busquedas_documento(
    conn: sqlite3.Connection, globales: CriteriosGlobales, busquedas: list[Busqueda],
) -> list[list[Alternativa]]:
    """Resuelve todas las búsquedas de un documento y aplica la
    combinación Y/O entre ellas (`Busqueda.combinacion_con_siguiente`):
    las búsquedas encadenadas con "Y" forman un paquete que tiene que
    cubrirse ENTERO — si a alguna del paquete le falta cobertura, ninguna
    del paquete se ofrece (mismo criterio que "todos los días" dentro de
    una búsqueda Regular, aplicado ahora entre búsquedas). Las que quedan
    sueltas (combinación "O", o la última) son independientes: se ofrecen
    si tienen cobertura, sin condicionar a las demás. Devuelve una lista
    de alternativas por búsqueda, en el mismo orden que `busquedas`
    (vacía para las que quedaron descartadas por pertenecer a un paquete
    incompleto)."""
    resultados = [resolver_busqueda(conn, globales, b).alternativas for b in busquedas]
    for grupo in _grupos_por_combinacion(busquedas):
        if any(not resultados[i] for i in grupo):
            for i in grupo:
                resultados[i] = []
    return resultados
