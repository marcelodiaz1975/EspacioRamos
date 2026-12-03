"""Fechas especiales / feriados (sección 3.17 del documento).

Se cargan a mano desde la pantalla de Fechas especiales — sin importación
automática desde ningún sitio externo (decisión explícita: evitar
depender de un formato de página/API que puede cambiar, y poder darle a
una fecha puntual un tratamiento distinto del que traería un sitio
externo).

Bug real reportado por la clienta: un "Puente turístico" (uno de los
Tipo de la lista editable "TipoFechaEspecial", no solo "Feriado
nacional"/"Día no laborable") no se descontaba en la liquidación. Antes,
`TIPOS_QUE_DESCUENTAN_100` era una tupla fija con esos dos únicos
valores — cualquier otro Tipo de esa lista (abierta, se le pueden sumar
cuantos haga falta) quedaba silenciosamente afuera del descuento, sin
ningún aviso (ver el comentario de `crud_generico.Campo.combo_editable`,
que ya documentaba el riesgo: "un valor fuera de catálogo ahí rompe en
silencio el descuento del 100%").

Generalizado acá: el % de descuento de cada Tipo vive en
`PorcentajeTipoFechaEspecial` (una fila por Tipo, configurable desde
"Configuración general" → "Porcentajes de días especiales" — ver
`app.gui.pantallas.porcentajes_fecha_especial`), con 0 (no descuenta)
para cualquier Tipo sin fila todavía. Además, cada fila puntual de
`FechasEspeciales` puede pisar ese % general con su propio
`PorcentajeOverride` (pedido explícito de la clienta: "un porcentaje
raro a un día raro" — un caso ad-hoc que no amerita su propio Tipo
reusable en la lista editable). Toda la lógica que antes miraba
`TIPOS_QUE_DESCUENTAN_100` (acá, en catálogos y en liquidaciones) ahora
mira el % EFECTIVO (`porcentaje_efectivo_fecha_especial`): > 0 es
"relevante", 0 es "no descuenta nada", sin importar el nombre del Tipo."""
from __future__ import annotations

import sqlite3
from datetime import date

from app.repositorio.registro import obtener_repositorio


def porcentajes_tipo_fecha_especial(conn: sqlite3.Connection) -> dict[str, float]:
    """% configurado para cada Tipo de la lista editable
    "TipoFechaEspecial" (incluye inactivos: no hay motivo para ocultarle
    el % ya guardado a un Tipo que se desactivó pero no se borró) — 0
    para cualquiera que todavía no tenga una fila guardada."""
    repo = obtener_repositorio(conn, "ListasEditables")
    guardados = {
        f["Tipo"]: f["Porcentaje"] for f in obtener_repositorio(conn, "PorcentajeTipoFechaEspecial").listar()
    }
    tipos = [f["Valor"] for f in repo.listar(TipoLista="TipoFechaEspecial")]
    return {tipo: guardados.get(tipo, 0.0) for tipo in tipos}


def guardar_porcentaje_tipo_fecha_especial(conn: sqlite3.Connection, tipo: str, porcentaje: float) -> None:
    repo = obtener_repositorio(conn, "PorcentajeTipoFechaEspecial")
    if repo.obtener(tipo) is None:
        repo.crear(Tipo=tipo, Porcentaje=porcentaje)
    else:
        repo.actualizar(tipo, Porcentaje=porcentaje)


def porcentaje_efectivo_fecha_especial(conn: sqlite3.Connection, fila: sqlite3.Row) -> float:
    """% que efectivamente aplica para esta fila de Fechas especiales: el
    override puntual de la fila si está cargado, si no el % general
    configurado para su Tipo (0 si el Tipo todavía no tiene uno
    guardado)."""
    if fila["PorcentajeOverride"] is not None:
        return fila["PorcentajeOverride"]
    fila_tipo = obtener_repositorio(conn, "PorcentajeTipoFechaEspecial").obtener(fila["Tipo"])
    return fila_tipo["Porcentaje"] if fila_tipo is not None else 0.0


def es_feriado_relevante(conn: sqlite3.Connection, fecha: str) -> bool:
    """¿Algún Tipo activo de esta fecha efectivamente descuenta (% > 0)?
    Mismo criterio de "relevante" que `feriados_relevantes_periodo`, pero
    para una fecha puntual — sin el filtro de domingo (específico del
    descuento en la liquidación, no aplica acá). Pensado para lo que
    afecta plata: descuento en liquidación, "feriado trabajado", texto
    del PDF — ver `hay_fecha_especial_activa` para el otro uso (¿se
    asume que nadie trabaja ese día?), que no depende del %."""
    filas = obtener_repositorio(conn, "FechasEspeciales").listar(Fecha=fecha, Activo=1)
    return any(porcentaje_efectivo_fecha_especial(conn, f) > 0 for f in filas)


def hay_fecha_especial_activa(conn: sqlite3.Connection, fecha: str) -> bool:
    """¿Hay alguna fecha especial ACTIVA para esta fecha, sin importar su
    % de descuento? Bug real reportado por la clienta: un consultorio
    marcado "Día no laborable"/"Puente turístico" seguía avisando por
    una reserva aislada que se superpone con la reserva regular habitual
    de ese día — `verificar_conflictos_aislada` ya eximía ese aviso en
    feriados, pero vía `es_feriado_relevante` (exige % > 0), así que un
    Tipo recién creado en la lista editable (ej. "Paro general", 0% por
    default hasta que se configure) no quedaba eximido, aunque por
    catálogo represente igual un día en que, en principio, ningún
    profesional trabaja — esa es la pregunta que hace falta responder
    acá, independiente de si esa fecha además descuenta plata o no (dos
    preguntas distintas que `es_feriado_relevante` conflaba en una sola
    función). Usada solo por el conflicto de ocupación de agenda
    (`app.negocio.reservas`/`app.negocio.oferta_busqueda`), nunca por
    nada que calcule un monto — eso sigue siendo `es_feriado_relevante`."""
    return bool(obtener_repositorio(conn, "FechasEspeciales").listar(Fecha=fecha, Activo=1))


def feriados_relevantes_periodo(conn: sqlite3.Connection, anio: int, mes: int) -> list[sqlite3.Row]:
    """Feriados que se descuentan en la liquidación (sección 5.4), de
    lunes a sábado (domingos se omiten) — cualquier Tipo con % efectivo
    > 0, no solo "Feriado nacional"/"Día no laborable"."""
    prefijo = f"{anio:04d}-{mes:02d}-"
    filas = obtener_repositorio(conn, "FechasEspeciales").listar(Activo=1)
    resultado = []
    for f in filas:
        if not f["Fecha"].startswith(prefijo):
            continue
        if date.fromisoformat(f["Fecha"]).weekday() == 6:  # domingo
            continue
        if porcentaje_efectivo_fecha_especial(conn, f) <= 0:
            continue
        resultado.append(f)
    return resultado
