"""Reservas regulares y aisladas (F16/F17, secciones 3.9-3.10): reusa
app.negocio.reservas para el alta (con toda la validación de conflictos,
bloques rígidos y ausencias) y la cancelación de aisladas, en vez de
escribir directamente en las tablas.

Reordenamiento de formularios (Excel de la clienta): las dos solapas se
renombran "Reservas regulares"/"Reservas aisladas" (antes "Regulares"/
"Aisladas") — la pantalla en sí sigue siendo la misma, sin ningún otro
cambio estructural."""
from __future__ import annotations

import re
import sqlite3
from datetime import date

import shiboken6
from PySide6.QtCore import QDate, QEvent, QLocale, QObject, QTimer
from PySide6.QtGui import QFontMetrics, QGuiApplication, QValidator
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStyle,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.gui.dialogos import confirmar_datos_antes_de_crear, confirmar_si_fecha_es_mes_anterior
from app.gui.widgets.eliminar_tecla import instalar_eliminar_con_tecla
from app.gui.widgets.fecha import aplicar_color_sabado_negro, instalar_flechas_cambian_fecha_completa
from app.gui.widgets.foco import excluir_tabla_del_tab
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.grilla_operativa import (
    GrillaOperativaWidget,
    pares_dia_unidad_con_reserva,
    pares_dia_unidad_con_reserva_vigente,
)
from app.gui.widgets.items_tabla import item_centrado, item_numero
from app.gui.widgets.orden_tabla import OrdenTabla, clave_orden_codigo, clave_orden_profesional
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional, repoblar_combo_profesional
from app.pdf.estilos import clave_orden_unidad
from app.negocio.ausencias import crear_ausencia
from app.negocio.dias import DIAS_SEMANA, fecha_a_dia_semana, fecha_actual, periodo_actual, primer_dia_mes, sumar_meses
from app.negocio.estadisticas import regenerar_snapshot_si_corresponde
from app.negocio.formato import formatear_moneda, parsear_moneda
from app.negocio.licencias import recalcular_licencias_profesional
from app.negocio.lista_espera import GrupoCobertura, marcar_resuelto
from app.negocio.liquidaciones import calcular_liquidacion, id_profesional_liquidable, regenerar_si_corresponde
from app.negocio.llaves import llaves_faltantes_para_reserva
from app.negocio.mensajeria import marcar_mensaje_aislada_generado
from app.negocio.mensajes import mensaje_detalle_reserva_aislada
from app.negocio.placas import placa_faltante_para_reserva
from app.negocio.reservas import (
    ConflictoBloqueanteError,
    cancelar_reserva_aislada,
    eliminar_reserva_aislada,
    crear_reserva_aislada,
    crear_reserva_regular,
    eliminar_reserva_regular,
    modificar_reserva_aislada,
    modificar_reserva_regular,
)
from app.negocio.vacaciones import recalcular_vacaciones_profesional
from app.repositorio.registro import obtener_repositorio

_DIAS_RESERVA = DIAS_SEMANA[:6]
_ANCHO_COMBO_PROFESIONAL = 190
_ANCHO_PANEL_FILTROS_GRILLA = 290
_ANCHO_COL_PROFESIONAL = 180
_FORMATO_FECHA = "dd-MM-yyyy"
_FECHA_SIN_DATO = QDate(2000, 1, 1)  # sentinel de QDateEdit.setSpecialValueText: "sin fecha"
# Punto #9.1.8 (SistemaDF v0.11.2026.10): "Dale un poco más de ancho a
# las columnas de la tabla, hay lugar" — mismo criterio y mismo valor
# que `novedades._ajustar_columnas`/`llaves._ajustar_columnas`
# (duplicado acá, pantallas sin relación entre sí).
_PADDING_COLUMNA = 30

# Índices de columna de la tabla de Reservas extraordinarias (único uso
# de `_ajustar_columnas`, ver más abajo) — "Profesional", "Localidad",
# "Edificio", "Unidad", "Consultorio"/"Consul", "Día", "Fecha",
# "Horario", "Ítem", "Monto", "Estado", "Período imputado", en ese
# orden fijo (ver `_PanelReservaExtraordinaria.actualizar`).
_COL_EXTRAORDINARIA_ITEM = 8
_COLS_EXTRAORDINARIA_AL_MINIMO = frozenset({4, 10, 11})  # Consul, Estado, Período imputado


def _ajustar_columnas(tabla: QTableWidget) -> None:
    tabla.resizeColumnsToContents()
    for columna in range(tabla.columnCount()):
        tabla.setColumnWidth(columna, tabla.columnWidth(columna) + _PADDING_COLUMNA)
    tabla.setColumnWidth(0, max(tabla.columnWidth(0), _ANCHO_COL_PROFESIONAL))
    # Pedido explícito de la clienta sobre esta misma tabla (índices
    # fijos — único uso hoy de esta función, ver `_PanelReservaExtra
    # ordinaria.actualizar`): "Profesional"/"Localidad"/"Edificio" (0,
    # 1, 2) un 15% más de ancho; "Ítem" (8) un 30% más; "Consul" (4),
    # "Estado" (10) y "Período imputado" (11) al mínimo — no reciben
    # nada del sobrante más abajo, quedan tal cual natural+padding.
    for columna in (0, 1, 2):
        ancho = tabla.columnWidth(columna)
        tabla.setColumnWidth(columna, ancho + ancho * 15 // 100)
    ancho_item = tabla.columnWidth(_COL_EXTRAORDINARIA_ITEM)
    tabla.setColumnWidth(_COL_EXTRAORDINARIA_ITEM, ancho_item + ancho_item * 30 // 100)

    # "Redistribuí el ancho sobrante de la pantalla entre todas las
    # columnas de la tabla" (pedido original, primera ronda) sigue
    # vigente para el resto — a diferencia de otras pantallas (que
    # priorizan una columna puntual), acá se reparte en partes iguales,
    # el residuo de la división (si no es exacta) para las primeras —
    # salvo las tres que la clienta pidió "al mínimo" en esta segunda
    # ronda, que quedan afuera del reparto.
    disponible = tabla.viewport().width()
    suma_natural = sum(tabla.columnWidth(c) for c in range(tabla.columnCount()))
    sobrante = disponible - suma_natural
    if sobrante <= 0 or tabla.columnCount() == 0:
        return
    columnas_a_crecer = [c for c in range(tabla.columnCount()) if c not in _COLS_EXTRAORDINARIA_AL_MINIMO]
    if not columnas_a_crecer:
        return
    por_columna, residuo = divmod(sobrante, len(columnas_a_crecer))
    for i, columna in enumerate(columnas_a_crecer):
        extra = por_columna + (1 if i < residuo else 0)
        tabla.setColumnWidth(columna, tabla.columnWidth(columna) + extra)


# Índices de columna de la tabla de abajo de Reservas aisladas (ver
# `_PanelReservasAisladas._armar_ui`, `setHorizontalHeaderLabels`) — se
# usan en `_ajustar_columnas_aisladas` para los recortes puntuales
# pedidos por la clienta, ronda de cierre de esta solapa. "Estado" ya
# no existe como columna (eliminada, ver `_armar_ui`) — los índices que
# quedan corren uno menos desde "Valor" en adelante.
_COL_AISLADAS_PROFESIONAL = 0
_COL_AISLADAS_LOCALIDAD = 1
_COL_AISLADAS_EDIFICIO = 2
_COL_AISLADAS_UNIDAD = 3
_COL_AISLADAS_CONSULTORIO = 4
_COL_AISLADAS_DIA = 5
_COL_AISLADAS_FECHA = 6
_COL_AISLADAS_HORARIO = 7
_COL_AISLADAS_REUBICACION = 8
_COL_AISLADAS_PERIODO_IMPUTADO = 10
# Ancho fijo del encabezado vertical (número de fila) de esta tabla —
# ver el comentario junto a `setFixedWidth` en `_armar_ui` para el bug
# real que esto corrige. Mide lo mismo que Qt calcula nativamente para
# 4 dígitos (medido con un script de geometría offscreen: 21px para 1
# dígito, 29px para 2, 38px para 3, 46px para 4 — la progresión no es
# lineal porque `QHeaderView::section` en `estilos.py` ya le suma su
# propio padding fijo de 4px por lado más la negrita, encima del ancho
# de los caracteres).
_ANCHO_HEADER_VERTICAL_AISLADAS = 46
# Margen chico para calcular cuánto medía la columna "Estado" (ya
# eliminada, ver `_armar_ui`) cuando se ajustaba "al mínimo que entre
# justo" con `QFontMetrics` en vez de `resizeColumnsToContents()` —
# compensa el margen interno que Qt le suma a cada celda por su cuenta
# (no hay ningún `QTableWidget::item` en `estilos.py` que lo fije a un
# valor propio, así que es el default nativo del estilo, unos pocos
# píxels por lado). Sigue usándose en `_ajustar_columnas_aisladas` para
# calcular cuánto ancho se LIBERÓ al sacar esa columna (ese ancho, no
# la columna en sí, es lo que ahora se reparte entre Profesional/
# Localidad/Edificio/Fecha).
_PADDING_AJUSTE_MINIMO_AISLADAS = 10
# `QTableView { border: 1px solid #000000; }` en `estilos.py` — 1px a
# cada lado del widget entero, antes de llegar al encabezado vertical o
# al viewport. Usado en `_distribuir_ancho_sobrante_aisladas` para no
# contarlo de más ni de menos al repartir el ancho sobrante.
_ANCHO_BORDE_TABLA = 2


def _ajustar_columnas_aisladas(tabla: QTableWidget) -> None:
    """Variante de `_ajustar_columnas` solo para la tabla de abajo de
    Reservas aisladas — pedido explícito de la clienta, cierre de esta
    solapa: "el objetivo es que se vea todo sin escrolear en horizontal".
    Arranca igual (`resizeColumnsToContents()` + el mismo relleno de
    `_PADDING_COLUMNA` que el resto del sistema) y despues recorta las
    columnas puntuales que pidió, cada una con su propio criterio:

    - Unidad/Día: un porcentaje fijo de recorte sobre el ancho ya
      calculado arriba (con relleno incluido, el mismo que ve la clienta
      en pantalla).
    - Consultorio/Fecha/Reubicación/Período imputado: "que entre justo"
      — ancho NATURAL que ya calculó `resizeColumnsToContents()` ANTES de
      sumarle `_PADDING_COLUMNA` (guardado en `anchos_sin_relleno`), sin
      relleno extra. Ese método ya mide tanto el título (en negrita, tal
      cual lo pinta `QHeaderView::section`) como el contenido real de
      cada celda (acá ya cargado con el formato final — "mar 15-10-2026"
      para Fecha, ver `_fmt_fecha_dia_abrev` — antes de llamar a esta
      función), así que no hace falta recalcular nada a mano con
      `QFontMetrics` (que además mediría la fuente del título SIN
      negrita si se usa `header.font()` directo — la negrita es CSS, no
      está reflejada ahí, mismo problema ya documentado en
      `LeyendaColores.fijar_tamano_fuente`). Consultorio en particular:
      el 60% de recorte pedido originalmente, aplicado sobre el ancho
      CON relleno (88px con "Consul" ya puesto), daba 35px y recortaba
      la propia etiqueta "Consul" a la mitad ("onsu" en pantalla,
      confirmado con una captura) — se descartó ese porcentaje a favor
      de este mismo criterio "que entre justo".
    - "Estado" ya no es una columna real (eliminada — ver `_armar_ui`),
      pero el ancho que hubiera ocupado ("que la palabra 'Confirmada'
      entre justo", mismo cálculo de siempre con `QFontMetrics`, la
      celda no tenía negrita a diferencia del título) sigue
      calculándose, solo para repartirlo en partes iguales entre
      Profesional/Localidad/Edificio/Fecha (pedido explícito de la
      clienta) en vez de perderse sin más.

    Al final, `_distribuir_ancho_sobrante_aisladas` le da a "Profesional"
    lo que sobre del ancho total de la tabla una vez puestas todas las
    demás columnas, para que no quede espacio en blanco al final ni
    escrolee en horizontal — ver esa función para el detalle."""
    tabla.resizeColumnsToContents()
    anchos_sin_relleno = [tabla.columnWidth(c) for c in range(tabla.columnCount())]
    for columna in range(tabla.columnCount()):
        tabla.setColumnWidth(columna, anchos_sin_relleno[columna] + _PADDING_COLUMNA)
    tabla.setColumnWidth(0, max(tabla.columnWidth(0), _ANCHO_COL_PROFESIONAL))

    for columna, factor in (
        (_COL_AISLADAS_UNIDAD, 0.8),
        (_COL_AISLADAS_DIA, 0.85),
    ):
        tabla.setColumnWidth(columna, round(tabla.columnWidth(columna) * factor))

    for columna in (
        _COL_AISLADAS_CONSULTORIO, _COL_AISLADAS_FECHA, _COL_AISLADAS_REUBICACION, _COL_AISLADAS_PERIODO_IMPUTADO,
    ):
        tabla.setColumnWidth(columna, anchos_sin_relleno[columna])

    # Ancho que la columna "Estado" (ya eliminada) hubiera ocupado —
    # repartido en partes iguales entre Profesional/Localidad/Edificio/
    # Fecha, pedido explícito de la clienta ("repartí ese ancho en
    # partes iguales"). Se suma DESPUÉS de los ajustes puntuales de
    # arriba (Fecha ya está en su ancho "entre justo", por ejemplo), no
    # los reemplaza.
    ancho_estado_liberado = QFontMetrics(tabla.font()).horizontalAdvance("Confirmada") + _PADDING_AJUSTE_MINIMO_AISLADAS
    reparto = ancho_estado_liberado // 4
    for columna in (
        _COL_AISLADAS_PROFESIONAL, _COL_AISLADAS_LOCALIDAD, _COL_AISLADAS_EDIFICIO, _COL_AISLADAS_FECHA,
    ):
        tabla.setColumnWidth(columna, tabla.columnWidth(columna) + reparto)

    _distribuir_ancho_sobrante_aisladas(tabla)


def _distribuir_ancho_sobrante_aisladas(tabla: QTableWidget) -> None:
    """Pedido explícito de la clienta, cierre de esta solapa: "si vos
    notás que queda algo de blanco visible al final de la tabla, ese
    ancho dáselo a la columna 'Profesional'... sin espacios en blanco al
    final y sin necesidad de que se vea la barra de desplazamiento
    horizontal". Se llama al final de `_ajustar_columnas_aisladas`, con
    las otras 10 columnas ya en su ancho definitivo — "Profesional" se
    lleva lo que sobre (o lo que falte, moderado por el piso de
    `_ANCHO_COL_PROFESIONAL`) para que la suma de las 11 columnas
    coincida exactamente con el ancho disponible.

    "Contemplá que vas a ver sí o sí la barra de desplazamiento
    vertical": el cálculo le resta el ancho de esa barra SIEMPRE (`QStyle
    .PM_ScrollBarExtent`, el que usa Qt para reservarle lugar), esté
    mostrándose en este momento o no — esta tabla crece con las reservas
    cargadas y en la práctica casi siempre va a necesitarla; sin este
    descuento, el día que aparezca de verdad le robaría ancho al
    viewport y de rebote aparecería también la barra horizontal, que es
    justo lo que se quiere evitar. `tabla.width()` recién refleja el
    ancho real una vez que la ventana está mostrada de verdad — esta
    función se llama en cada `actualizar()` (incluido el que dispara
    `showEvent`), mismo criterio que el resto de los valores geométricos
    de esta pantalla que dependen del primer show real."""
    ancho_vertical_header = tabla.verticalHeader().width()
    ancho_scrollbar_vertical = tabla.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
    ancho_disponible = tabla.width() - ancho_vertical_header - ancho_scrollbar_vertical - _ANCHO_BORDE_TABLA
    suma_resto = sum(
        tabla.columnWidth(c) for c in range(tabla.columnCount()) if c != _COL_AISLADAS_PROFESIONAL
    )
    tabla.setColumnWidth(_COL_AISLADAS_PROFESIONAL, max(ancho_disponible - suma_resto, _ANCHO_COL_PROFESIONAL))


# Índices de columna de la tabla de abajo de Reservas regulares (ver
# `_PanelReservasRegulares._armar_ui`, `setHorizontalHeaderLabels`) —
# mismo criterio que `_COL_AISLADAS_*`, usados en `_ajustar_columnas_
# regulares`.
_COL_REGULARES_PROFESIONAL = 0
_COL_REGULARES_LOCALIDAD = 1
_COL_REGULARES_EDIFICIO = 2
_COL_REGULARES_UNIDAD = 3
_COL_REGULARES_CONSULTORIO = 4
_COL_REGULARES_HORARIO = 6


def _ajustar_columnas_regulares(tabla: QTableWidget) -> None:
    """Variante de `_ajustar_columnas` para la tabla de abajo de
    Reservas regulares — mismo criterio y mismos helpers que `_ajustar_
    columnas_aisladas` (ver esa función), pedido explícito de la clienta
    sobre esta solapa: Unidad y "Consul" (antes "Consultorio") más
    angostas y centradas, y Profesional/Localidad/Edificio se reparten
    el ancho sobrante para que la tabla llegue hasta el borde derecho
    disponible sin dejar hueco en blanco (ver `_distribuir_ancho_
    sobrante_regulares`) — a diferencia de Aisladas, que le da TODO el
    sobrante a Profesional sola, acá la clienta pidió repartirlo entre
    las tres."""
    tabla.resizeColumnsToContents()
    anchos_sin_relleno = [tabla.columnWidth(c) for c in range(tabla.columnCount())]
    for columna in range(tabla.columnCount()):
        tabla.setColumnWidth(columna, tabla.columnWidth(columna) + _PADDING_COLUMNA)
    # Mismo piso mínimo que la variante genérica (`_ajustar_columnas`) y
    # que Aisladas (`_ANCHO_COL_PROFESIONAL`) — se aplica ANTES de
    # `_distribuir_ancho_sobrante_regulares`, que lo toma como "piso" al
    # repartir el sobrante (nunca termina más angosta que esto).
    tabla.setColumnWidth(
        _COL_REGULARES_PROFESIONAL, max(tabla.columnWidth(_COL_REGULARES_PROFESIONAL), _ANCHO_COL_PROFESIONAL),
    )
    tabla.setColumnWidth(_COL_REGULARES_UNIDAD, round(tabla.columnWidth(_COL_REGULARES_UNIDAD) * 0.8))
    # "Que entre justo" — mismo criterio que Consultorio/Fecha/etc. en
    # Aisladas: el ancho natural (sin relleno) ya calculado arriba, que
    # `resizeColumnsToContents()` mide sobre el título en negrita
    # ("Consul") y el contenido real de la celda.
    tabla.setColumnWidth(_COL_REGULARES_CONSULTORIO, anchos_sin_relleno[_COL_REGULARES_CONSULTORIO])
    _distribuir_ancho_sobrante_regulares(tabla)


_ANCHO_MINIMO_EDIFICIO = 60
# Ancho mínimo absoluto para "Edificio" en `_distribuir_ancho_sobrante_
# regulares" — pedido explícito de la clienta: "sacale ancho a la
# columna edificio" cuando no alcanza, nunca a Profesional/Localidad.
# No se calcula con `QFontMetrics` sobre el título como el resto de los
# anchos "que entran justo" de este archivo: alcanza con no desaparecer
# del todo, el contenido real puede seguir recortándose en pantalla si
# el nombre del edificio es largo — ese es el costo aceptado de nunca
# mostrar la barra de scroll horizontal.


def _distribuir_ancho_sobrante_regulares(tabla: QTableWidget) -> None:
    """Pedido explícito de la clienta: "dale más ancho a las columnas
    profesional, localidad y edificio para que el fin de la tabla
    llegue al pixel 1475... teniendo en cuenta también la barra de
    scroll vertical" (ronda anterior) — mismo mecanismo que `_distribuir_
    ancho_sobrante_aisladas` (mismo descuento de barra de scroll
    vertical/borde, ver esa función), pero repartido entre TRES columnas
    en vez de una sola.

    Pedido explícito de la clienta, ronda siguiente: "ajustá la tabla
    sacándole ancho a la columna edificio... así no se ve la barra de
    escroll horizontal". El primer reparto (parejo entre las tres, cada
    una con un piso igual a su propio ancho natural) podía terminar
    pidiendo MÁS ancho total del que había disponible si el piso natural
    de Profesional+Localidad+Edificio juntos ya superaba `ancho_
    disponible` (nombres reales más largos que los de prueba) —
    `max(ancho_para_repartir, suma de los tres pisos)` dejaba que la
    tabla se pasara de ancho en vez de recortar algo, apareciendo el
    scroll horizontal que se quiere evitar siempre. Profesional y
    Localidad se quedan con el reparto parejo + piso de siempre (nunca
    bajan de su propio ancho natural, para no recortar nombres); Edificio
    pasa a ser la única que cede: se lleva lo que sobre después de esas
    dos (puede terminar MÁS ANGOSTA que su propio ancho natural si hace
    falta, con un piso absoluto bajo — `_ANCHO_MINIMO_EDIFICIO` — para no
    desaparecer del todo)."""
    ancho_vertical_header = tabla.verticalHeader().width()
    ancho_scrollbar_vertical = tabla.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
    ancho_disponible = tabla.width() - ancho_vertical_header - ancho_scrollbar_vertical - _ANCHO_BORDE_TABLA
    columnas_a_repartir = (_COL_REGULARES_PROFESIONAL, _COL_REGULARES_LOCALIDAD, _COL_REGULARES_EDIFICIO)
    pisos = {c: tabla.columnWidth(c) for c in columnas_a_repartir}
    suma_resto = sum(tabla.columnWidth(c) for c in range(tabla.columnCount()) if c not in columnas_a_repartir)
    # Sin el piso-suma de antes: puede dar menos que lo que Profesional/
    # Localidad/Edificio ya miden hoy — es intencional, Edificio lo va a
    # compensar cediendo más abajo.
    ancho_para_repartir = max(ancho_disponible - suma_resto, 0)
    base = ancho_para_repartir // len(columnas_a_repartir)
    resto_redondeo = ancho_para_repartir - base * len(columnas_a_repartir)
    anchos = {}
    for i, columna in enumerate(columnas_a_repartir):
        anchos[columna] = base + (resto_redondeo if i == len(columnas_a_repartir) - 1 else 0)

    faltante = 0
    for columna in (_COL_REGULARES_PROFESIONAL, _COL_REGULARES_LOCALIDAD):
        if anchos[columna] < pisos[columna]:
            faltante += pisos[columna] - anchos[columna]
            anchos[columna] = pisos[columna]
    anchos[_COL_REGULARES_EDIFICIO] = max(anchos[_COL_REGULARES_EDIFICIO] - faltante, _ANCHO_MINIMO_EDIFICIO)

    for columna, ancho in anchos.items():
        tabla.setColumnWidth(columna, ancho)


class _FiltroCalendarioArrancaHoy(QObject):
    """Hallazgo real de la clienta en Licencias ("el selector de fecha
    hasta... me lleva al año 2000"), mismo patrón en Reservas regulares
    (Vigencia hasta): mientras el campo sigue en el sentinel
    `_FECHA_SIN_DATO`, el popup del calendario arranca en esa página
    (año 2000) en vez del mes en curso — hay que retroceder casi tres
    décadas para llegar a una fecha real. Qt sincroniza la página
    visible del calendario con `date()` al armar el popup, ANTES de
    mostrarlo — instalado sobre el propio `calendarWidget()` y
    disparando en su evento Show (después de esa sincronización),
    `setCurrentPage` solo cambia qué página se VE, sin tocar el valor
    real del campo ni perder el sentinel."""

    def __init__(self, conn: sqlite3.Connection, campo: QDateEdit, parent=None):
        super().__init__(parent)
        self._conn = conn
        self._campo = campo

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (override de Qt)
        if event.type() == QEvent.Type.Show and self._campo.date() == _FECHA_SIN_DATO:
            hoy = fecha_actual(self._conn)
            watched.setCurrentPage(hoy.year, hoy.month)
        return False


def _instalar_calendario_arranca_hoy(conn: sqlite3.Connection, campo: QDateEdit) -> None:
    """Ver `_FiltroCalendarioArrancaHoy` — para cualquier `QDateEdit` con
    `setCalendarPopup(True)` y el sentinel `_FECHA_SIN_DATO` como
    "sin fecha" (Reservas regulares acá mismo, Licencias en
    `novedades.py`, importado cruzado)."""
    filtro = _FiltroCalendarioArrancaHoy(conn, campo, parent=campo)
    campo.calendarWidget().installEventFilter(filtro)


# Pedido de la clienta: el campo "Fecha" de Reservas aisladas pasa al
# mismo formato "día de la semana abreviado" que Registro de ausencias/
# Fechas especiales (ej. "lun 07-09-2026") — mismo criterio, duplicado
# acá porque son pantallas sin relación entre sí.
_FORMATO_FECHA_DIA = "ddd dd-MM-yyyy"
_LOCALE_ES = QLocale(QLocale.Language.Spanish)
# Pedido de la clienta: "Profesional" (primer título de la columna del
# formulario) tiene que arrancar a la misma altura que "Filtro de
# localidad" (primer título del panel de Filtros de al lado) — y, desde
# que se empezó a revisar esta pantalla ("que el primer elemento de
# cada columna arranque en el pixel 85 como en reservas aisladas...
# subí todo lo más posible para darle más espacio a la tabla de
# abajo"), también a la misma altura que esas dos etiquetas en Reservas
# aisladas (`_ALTO_ETIQUETA_COLUMNAS_1_2_AISLADAS` más abajo en este
# archivo) — acá no hace falta compensar ningún desplazamiento extra de
# esa pantalla, el panel de esta arranca pegado arriba. Bajó de 21
# (primera ronda, solo alineaba las columnas 1 y 2 entre sí) a 7 (ronda
# siguiente, medido programáticamente). Las columnas 1 y 2 se mueven
# juntas, mismo valor para las dos, para no perder la alineación entre
# "Profesional" y "Filtro de localidad" entre sí.
_ALTO_TITULO_COLUMNAS_REGULARES = 7
# `grupo_grilla` (el QGroupBox sin título que envuelve la columna 2 —
# ver `_armar_ui`) reserva 6px propios arriba ANTES de que arranque el
# panel de Filtros embebido adentro, aunque no tenga título ni borde —
# medido programáticamente, columna 1 no tiene este mismo colchón
# (vive directo en el splitter). Se resta de `_ALTO_TITULO_COLUMNAS_
# REGULARES` al fijar el margen de "Filtro de localidad" (ver más
# abajo, `quitar_marco_panel_filtros`) para que las dos terminen en el
# mismo píxel final a pesar de partir de bases distintas.
_ALTO_BASE_GRUPO_GRILLA = 6
# Espaciado entre campos de la columna del formulario (6px por defecto
# en Qt) — se achica un poco en Reservas regulares para compensar el
# alto que le suma `_ALTO_TITULO_COLUMNAS_REGULARES` de arriba, ver el
# comentario en `_PanelReservasRegulares._armar_ui`.
_ESPACIADO_FORM = 4
# Colchón extra (px) sumado, además de la propia barra de scroll
# horizontal, al presupuesto de `self.grilla` cuando esa barra está
# visible — ver `_PanelReservasRegulares._presupuesto_columna_grilla`.
_COLCHON_SCROLL_HORIZONTAL_GRILLA = 6
# Colchón extra (px) al fijar el alto de `_scroll_superior` — pedido
# explícito de la clienta, propuesto por ella misma como la forma más
# simple de terminar de cerrar la barra de scroll vertical de la solapa
# que seguía apareciendo "por un pelín" en la PC real con fuentes
# distintas a las de este sandbox (ver el historial de esta sección en
# `docs/historial/reservas.md`): unos pocos píxeles de margen absorben
# una pequeña diferencia de medición sin arriesgar que el contenido
# real no entre — a costa de esos mismos píxeles de menos para la
# tabla de abajo
# (`panel_tabla`, que se queda con lo que `scroll` no usa). Pedido
# explícito de la clienta, ronda siguiente a la que ya resolvió la
# causa de fondo del sobrante real (ver `_ajustar_alto_detalle` sobre
# el presupuesto de `self.grilla` sin descontar `_ALTO_BASE_GRUPO_
# GRILLA`): ya no es un colchón para absorber un sobrante sin explicar
# — es LITERALMENTE la separación pedida entre el pie de "Eliminar
# reserva" y el techo de la tabla de abajo ("subí la tabla... hasta
# antes del botón 'Eliminar reserva' con una separación de 5 pixeles"),
# bajado de 10 a 5 ahora que `alto_hasta_eliminar` (no el piso de
# `minimumSizeHint()`) es el que de verdad gobierna este cálculo.
# Reporte real de la clienta, ronda siguiente: "se superpone un poco la
# tabla con el botón de 'Eliminar reserva'. Baja la posición de la
# tabla 5px" — subido de 5 a 10 (+5 más sobre el mismo colchón, mismo
# pedido literal que ya se había hecho una vez en la ronda 6).
_MARGEN_SCROLL_SUPERIOR_REGULARES = 10
# Alto (px) de fila de encabezado/dato de la grilla embebida (columna 3),
# más chico que el default de `GrillaOperativaWidget` (26px/24px) —
# mismos valores que Reservas aisladas (`_ALTO_FILA_ENCABEZADO_AISLADAS`/
# `_ALTO_FILA_DATO_AISLADAS`): pedido explícito de la clienta ("que sea
# visible de la misma manera que la de reservas aisladas... en principio
# de 8 a 22hs se tiene que ver todo entero sin escrolear"). Sin achicar
# esto, las 14 horas con el alto de fila default no entraban en el alto
# de columna disponible (el de la columna 1, ver `limitar_alto_grilla`
# más abajo) sin que el cuadro "Detalle" quedara superpuesto con la
# última fila.
_ALTO_FILA_ENCABEZADO_REGULARES = 18
_ALTO_FILA_DATO_REGULARES = 16
# Pedido explícito de la clienta, solo para esta pantalla (no se toca
# `estilos.py`): los tres botones de acción (Crear/Modificar/Finalizar-
# Cancelar) quedaban más altos que el resto de los controles de esta
# columna (los botones-resumen de los filtros colapsables, ~22px) por el
# padding vertical default de `botonPrimario`/`botonSecundario` (8px,
# ~32px de alto total) — se lo pisa acá nomás, por widget, para bajarlo a
# 22px sin perder el color/borde que ya les da el objectName.
_ESTILO_BOTON_COMPACTO = "padding: 3px 16px;"
# Pedido explícito de la clienta, puntual de los tres botones de acción
# de Reservas AISLADAS (Crear/Modificar/Cancelar): en una ronda anterior
# crecían a propósito (`padding: 11px 16px`, después bajado a `5px` al
# sumar "Período a imputar") para alinear "Horas aisladas mensuales" con
# el borde inferior del cuadro "Detalle" — ver el historial completo en
# versiones anteriores de este comentario.
#
# Punto #9.1.3 (SistemaDF v0.11.2026.10): "Achicá el alto de los tres
# botones un poco más, al mínimo, para que se vean los tres... hoy por
# hoy veo dos nada más" — pasan al mismo mínimo que el resto de la
# columna (`_ESTILO_BOTON_COMPACTO`, 22px), sin ninguna distinción
# propia.
_ESTILO_BOTON_AISLADAS_ALTO = _ESTILO_BOTON_COMPACTO
# Pedido de la clienta: la tabla de abajo (Horarios reservados/Reservas
# aisladas) tiene que verse, título y un par de filas, sin scrollear el
# panel entero — ver el rearmado de `_armar_ui` en las dos clases de
# abajo, que la saca del QScrollArea de la grilla para que quede siempre
# visible en su propio espacio fijo. Muestra exactamente esta cantidad de
# filas (ver `_alto_para_filas`) y no una altura mínima aproximada: cuanto
# menos alto se lleve, más le queda disponible al panel de arriba
# (formulario + grilla, con su "Detalle" que antes quedaba fuera de la
# vista). Subido de 3 a 4 (pedido explícito de la clienta, ronda sobre el
# reposicionamiento de esta tabla contra el pie de "Eliminar reserva" —
# ver `showEvent`), mismo valor que ya tenía Aisladas.
_FILAS_VISIBLES_TABLA_INFERIOR_REGULARES = 4
_FILAS_VISIBLES_TABLA_INFERIOR_AISLADAS = 4
# Hasta la ronda anterior, `layout_externo` (form+grilla scrolleable,
# `stretch=1`, seguido de la tabla de abajo, sin stretch) le daba TODO el
# alto sobrante de la ventana a `scroll` — cualquier alto que `panel_
# tabla` dejara de necesitar (sacar un título, un margen) había que
# compensarlo con un espaciador fijo al final para que no se lo llevara
# de vuelta el scroll, empujando la tabla hacia abajo en la misma medida.
# Pedido explícito de la clienta, ronda posterior ("ampliá el tamaño de
# la tabla... que llegue lo más abajo posible... solo tocá la tabla"):
# se invirtió el reparto — `scroll` pasa a un alto FIJO igual a su propio
# mínimo (`contenido.minimumSizeHint()`, ver `_armar_ui` de las dos
# clases) y es `panel_tabla` el que se queda con `stretch=1`, así la
# tabla crece con TODO el sobrante en vez de que quede invisible dentro
# del scroll. Sin nada que compensar (el sobrante ahora es tabla de
# verdad, no hueco muerto), `_ALTO_TITULO_PANEL_TABLA`/`_ALTO_TITULO_
# PANEL_TABLA_REGULARES` — los espaciadores fijos de las dos rondas
# anteriores — dejaron de usarse y se sacaron.
# Rediseño a 4 columnas de Reservas aisladas (pedido explícito de la
# clienta, confirmado con una captura mockup antes de tocar código):
# formulario / filtros de la grilla / referencias de colores+Detalle /
# grilla, las primeras tres del mismo ancho fijo para que queden
# simétricas entre sí.
_ANCHO_COLUMNA_AISLADAS = 260
# Columnas 2 y 3 (filtros / referencias+Detalle), achicadas a dos
# tercios de `_ANCHO_COLUMNA_AISLADAS` — pedido explícito de la clienta,
# tercera ronda sobre la pantalla ya en uso: el ancho que le sacan a
# estas dos columnas va en ganancia de la columna 4 (la grilla,
# `stretch=1`, no necesita código propio para aprovecharlo). La columna
# 1 se queda con el ancho completo — no se pidió achicarla.
_ANCHO_COLUMNA_ANGOSTA_AISLADAS = _ANCHO_COLUMNA_AISLADAS * 2 // 3
# Alto (px) de fila de encabezado/dato de la grilla en esa columna 4,
# más chico que el default de `GrillaOperativaWidget` (26px/24px) para
# que las 14 horas (8 a 22hs, configuración de hoy) entren sin necesitar
# scroll vertical — pedido explícito de la clienta, ver `fijar_alto_
# filas`.
_ALTO_FILA_ENCABEZADO_AISLADAS = 18
_ALTO_FILA_DATO_AISLADAS = 16
# Margen de arriba de las columnas 1 y 2 — mismo motivo que
# `_ALTO_TITULO_COLUMNAS_REGULARES` (Regulares), pero bajado de 21:
# pedido explícito de la clienta, sobre la pantalla ya en uso ("todo
# arranque bien arriba, pegado a la línea que define la solapa...
# libera espacio para la tabla"). Bajó de 21 a 9 (lo mínimo que la columna 3 necesitaba para no
# recortar el título "Referencias de colores") a 18 (quedaba "apelmazado"
# con la primera referencia) y ahora a 2: pedido explícito de la
# clienta, tercera ronda — "Profesional" sube al mismo píxel donde
# arranca "Referencias de colores" (columna 3, que se queda en 18, ver
# `_ALTO_TITULO_COLUMNA_AISLADAS` — a esa columna no se le pidió cambiar
# de posición esta vez, solo de ancho). Las columnas 1 y 2 se mueven
# juntas (mismo valor para las dos) para no perder la alineación entre
# "Profesional" y "Filtro de localidad".
_ALTO_ETIQUETA_COLUMNAS_1_2_AISLADAS = 2
# Margen de arriba de la columna 3 (separado del de las columnas 1 y 2
# desde la ronda anterior) — ver el comentario completo en
# `_ALTO_ETIQUETA_COLUMNAS_1_2_AISLADAS`: a esta columna no se le pidió
# subir de posición en la ronda siguiente, solo achicar el ancho (ver
# `_ANCHO_COLUMNA_ANGOSTA_AISLADAS`).
_ALTO_TITULO_COLUMNA_AISLADAS = 18


def _alto_para_filas(tabla: QTableWidget, filas: int) -> int:
    """Alto fijo para que se vean exactamente `filas` filas sin scroll (la
    tabla sigue siendo scrolleable para el resto) — mismo criterio que
    `app.gui.pantallas.llaves._alto_para_filas`, duplicado acá porque son
    pantallas sin relación entre sí."""
    alto_fila = tabla.verticalHeader().defaultSectionSize()
    alto_header = tabla.horizontalHeader().sizeHint().height()
    return alto_header + alto_fila * filas + 2 * tabla.frameWidth()


def _fmt_fecha(fecha_iso: str | None) -> str:
    if not fecha_iso:
        return ""
    return QDate.fromString(fecha_iso, "yyyy-MM-dd").toString(_FORMATO_FECHA)


def _fmt_fecha_dia_abrev(fecha_iso: str | None) -> str:
    """"mar 15-10-2026": mismo formato (`_FORMATO_FECHA_DIA`/`_LOCALE_ES`,
    ya usados por el campo "Fecha" del formulario de Reservas aisladas)
    pedido explícito de la clienta, cierre de esta solapa, para la
    columna "Fecha" de la TABLA de abajo de esa misma pantalla — no
    reemplaza a `_fmt_fecha` (sigue usándose en Regulares/Extraordinaria,
    que no pidieron este cambio)."""
    if not fecha_iso:
        return ""
    return _LOCALE_ES.toString(QDate.fromString(fecha_iso, "yyyy-MM-dd"), _FORMATO_FECHA_DIA)


def _fmt_hora(valor: float) -> str:
    """"9:00", "14:30" — mismo criterio que `_SpinHorario`, para las
    columnas de horario de las tablas (que no son spinboxes) y los
    combos que arman su propia etiqueta con un horario adentro."""
    horas = int(valor)
    minutos = round((valor - horas) * 60)
    return f"{horas}:{minutos:02d}"


def _fmt_horario(hora_inicio: float, hora_fin: float) -> str:
    return f"{_fmt_hora(hora_inicio)} a {_fmt_hora(hora_fin)}"


def _confirmar_llave_o_placa_faltante(parent: QWidget, faltantes: list[str]) -> bool:
    """Pedido explícito de la clienta: al cargar una reserva (regular o
    aislada), si al profesional le falta alguna llave de acceso
    (`llaves_faltantes_para_reserva`) y/o una placa en la unidad
    (`placa_faltante_para_reserva`), avisa con un cartel Sí/No en vez de
    bloquear la carga — ninguna de las dos cosas impide atender ahí (una
    llave la puede suplir otro profesional presente; una placa se puede
    encargar después), "pero está bueno que el sistema avise". Los dos
    chequeos se combinan en una sola lista y un solo cartel — si falta
    solo una llave, solo una placa, o ambas, el texto las menciona todas
    juntas; si no falta nada, no se llama a esta función. Devuelve True
    si el operador elige seguir igual (Sí), False si cancela (No) —
    mismo criterio (`QMessageBox.question`, Sí/No) que el resto de los
    carteles de confirmación de esta pantalla (ej.
    `ConflictoBloqueanteError`)."""
    respuesta = QMessageBox.question(
        parent, "Falta llave o placa",
        "Al profesional le falta " + " y ".join(faltantes) + ".\n\n"
        "¿Confirmás la reserva de todos modos?",
    )
    return respuesta == QMessageBox.StandardButton.Yes


class _SpinHorario(QDoubleSpinBox):
    """QDoubleSpinBox que se muestra como horario ("9:00", "14:30") en vez
    del decimal ("9,00", "14,5") que arrastra el separador de la
    configuración regional — internamente sigue siendo el mismo float en
    horas que espera `app.negocio.reservas` (9.0, 14.5, ...)."""

    def textFromValue(self, value: float) -> str:  # noqa: N802 (nombre impuesto por Qt)
        return _fmt_hora(value)

    def valueFromText(self, text: str) -> float:  # noqa: N802
        texto = text.strip()
        if ":" in texto:
            horas_str, minutos_str = texto.split(":", 1)
            return int(horas_str or 0) + int(minutos_str or 0) / 60
        return float(texto.replace(",", ".") or 0)

    def validate(self, text: str, pos: int):  # noqa: N802
        return (QValidator.State.Acceptable, text, pos)


class _SpinMonto(QDoubleSpinBox):
    """QDoubleSpinBox que se muestra como moneda ("$ 1.234,56") — mismo
    criterio que `_SpinMonto` de Pagos/`_SpinMoneda` de Configuración
    general (duplicado acá, no importado). Pedido de la clienta sobre
    "Monto a cobrar" de Reserva extraordinaria, extendido a "todos los
    cuadros de texto similares del sistema": separador de miles (en vez
    del decimal con coma que arrastra Qt por defecto) y select-all al
    enfocar, para poder tipear en limpio sin borrar a mano.

    `valueFromText` delega en `parsear_moneda` (bug real: tipear el
    decimal con "." en vez de "," lo leía como separador de miles y
    multiplicaba el monto por 100 — ver su docstring)."""

    def textFromValue(self, value: float) -> str:  # noqa: N802
        return formatear_moneda(value)

    def valueFromText(self, text: str) -> float:  # noqa: N802
        return parsear_moneda(text)

    def validate(self, text: str, pos: int):  # noqa: N802
        return (QValidator.State.Acceptable, text, pos)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)


_CATEGORIAS_REGULARES = ("R", "B", "E")
# Pedido de la clienta: Aisladas/Extraordinarias se abren a las cuatro
# categorías (A/B/R/E) — B solo para marcar ocupación (nunca imputa,
# sin liquidación propia), E puede imputar igual que R (afecta la
# liquidación de su cabeza de equipo). Ver `_categoria_requiere_
# periodo_editable`/`_resolver_periodo_imputar`.
_CATEGORIAS_AISLADAS = ("A", "B", "R", "E")
_ORDEN_CATEGORIA_REGULAR = {"B": 0, "R": 1, "E": 2}
_SIN_ELEGIR = object()  # sentinel del placeholder "Seleccionar…" de Localidad (None ya es un valor real: "sin localidad")


def _numero_codigo(codigo: str | None) -> int:
    """El número de "R12" -> 12, para ordenar numéricamente en vez de
    alfabéticamente (que pondría "R10" antes que "R2"). Sin código, o sin
    ningún dígito en él, se manda al final."""
    if not codigo:
        return 10**9
    coincidencia = re.search(r"\d+", codigo)
    return int(coincidencia.group()) if coincidencia else 10**9


def _texto_profesional(fila: sqlite3.Row) -> str:
    """"R1 - Lic. Virginia Lo Veci": código (si tiene) + Tratamiento +
    NombrePila + Apellido, estos últimos tres opcionales si el
    profesional no los tiene cargados."""
    partes = [p for p in (fila["Tratamiento"], fila["NombrePila"], fila["Apellido"]) if p]
    nombre = " ".join(partes) if partes else fila["Apellido"]
    codigo = fila["IdCodigo"]
    return f"{codigo} - {nombre}" if codigo else nombre


def _opciones_profesional(
    conn: sqlite3.Connection, categorias: tuple[str, ...] | None = None
) -> list[tuple[int, str]]:
    """`categorias=None` trae todos los profesionales sin filtrar por
    categoría (por ejemplo, para pantallas donde puede aparecer cualquier
    profesional sin importar su categoría).

    Orden: jerarquía de categorías B, R, A, E, X, C y, dentro de cada
    una, código natural (`clave_orden_profesional`) — pedido explícito
    de la clienta sobre TODOS los selectores de profesional del sistema,
    reemplaza al orden alfabético por Apellido que tenía antes."""
    if categorias is None:
        filas = conn.execute(
            "SELECT IdProfesional, IdCodigo, Tratamiento, Apellido, NombrePila, CategoriaProfesional "
            "FROM Profesional"
        ).fetchall()
    else:
        placeholders = ", ".join("?" for _ in categorias)
        filas = conn.execute(
            f"SELECT IdProfesional, IdCodigo, Tratamiento, Apellido, NombrePila, CategoriaProfesional "
            f"FROM Profesional WHERE CategoriaProfesional IN ({placeholders})",
            categorias,
        ).fetchall()
    filas = sorted(filas, key=lambda f: clave_orden_profesional(f["CategoriaProfesional"], f["IdCodigo"]))
    return [(f["IdProfesional"], _texto_profesional(f)) for f in filas]


def _opciones_profesional_con_categoria(
    conn: sqlite3.Connection, categorias: tuple[str, ...],
) -> list[tuple[int, str, str]]:
    """Mismo orden que `_opciones_profesional` (jerarquía B/R/A/E/X/C +
    código natural) pero devuelve también la categoría de cada uno —
    la necesitan Reservas aisladas/extraordinarias para decidir si
    "Período a imputar" queda editable (R/E) o fijo en "Período
    actual" (A/B, sin liquidación mensual propia).

    Reemplaza a la vieja `_opciones_profesional_extraordinaria` (A antes
    que R, orden propio de esa pantalla cuando solo admitía esas dos
    categorías): al ampliarse a cuatro categorías (pedido de la clienta,
    ver el docstring de `_PanelReservaExtraordinaria`/`_PanelReservas
    Aisladas`), se adopta la jerarquía global en vez de mantener una
    excepción puntual para solo dos de las cuatro."""
    opciones = _opciones_profesional(conn, categorias)
    placeholders = ", ".join("?" for _ in categorias)
    categoria_por_id = {
        f["IdProfesional"]: f["CategoriaProfesional"]
        for f in conn.execute(
            f"SELECT IdProfesional, CategoriaProfesional FROM Profesional "
            f"WHERE CategoriaProfesional IN ({placeholders})",
            categorias,
        )
    }
    return [(id_, etiqueta, categoria_por_id[id_]) for id_, etiqueta in opciones]


def _categoria_requiere_periodo_editable(categoria: str | None) -> bool:
    """R y E pueden imputar al período actual (rehace y marca no enviada
    la liquidación del profesional liquidable) o al próximo (no toca
    nada ahora, entra sola en el cálculo del mes siguiente) — ver
    `_resolver_periodo_imputar`. A y B no tienen liquidación mensual
    propia (`id_profesional_liquidable` da `None` para los dos), así que
    el selector queda fijo en "Período actual" y deshabilitado: elegir
    cualquier valor para ellos es un no-op funcional, la clienta solo
    pidió que el campo se vea parejo en las cuatro categorías."""
    return categoria in ("R", "E")


def _periodo_imputado_resuelto(conn: sqlite3.Connection, periodo_reserva: str, periodo_a_imputar: str) -> str:
    """Resuelve el combo "Período a imputar" ("actual"/"siguiente") al
    'AAAA-MM' real que corresponde guardar — compartida por el
    `periodo_imputado` que se graba en la `ReservaAislada` (Reservas
    aisladas y extraordinarias) y por `_resolver_periodo_imputar`
    (decide qué liquidación regenerar), para que las dos cosas
    coincidan siempre.

    Bug real reportado por la clienta: cargar una reserva de un mes YA
    CERRADO (ej. parada en diciembre, reserva del 30/11) imputándola
    "a mano" al período actual de la reserva (noviembre) la deja
    huérfana — esa liquidación de noviembre ya se cerró con el avance
    de mes y nunca más se vuelve a calcular, así que esa reserva no
    entraría a ninguna liquidación nunca. Si el mes de la reserva ya
    quedó ATRÁS del período operativo (`periodo_actual`, el período
    donde está parado el sistema), se fuerza a imputar al período
    operativo actual — sin importar qué haya elegido el operador en el
    combo ("por mas que yo haya puesto la otra opción"): es el único
    período todavía abierto al que puede entrar."""
    periodo_vigente = periodo_actual(conn)
    if periodo_reserva < periodo_vigente:
        return periodo_vigente
    return periodo_reserva if periodo_a_imputar == "actual" else sumar_meses(periodo_reserva, 1)


def _resolver_periodo_imputar(
    conn: sqlite3.Connection, id_profesional: int, periodo_reserva: str, periodo_a_imputar: str,
) -> None:
    """Respuesta de la clienta: "si se imputa al mismo período de la
    liquidación, la rehace y la marca como no enviada. Si la imputa para
    el período siguiente, [lo mismo, pero] para la liquidación del mes
    siguiente." Compartida por Reservas aisladas y Reservas
    extraordinarias — mismo mecanismo, ninguna de las dos pantallas
    necesita más que esto.

    Bug real reportado por la clienta: cargar una reserva aislada de un
    mes YA PASADO (ej. 14 de octubre, parada en noviembre) para corregir
    una omisión, imputada al "período siguiente" (que en ese caso resulta
    ser noviembre, el período EN CURSO — no necesariamente un mes futuro
    como asume el nombre) no regeneraba nada: la versión vieja de esta
    función solo llamaba a `regenerar_si_corresponde` para "actual" y
    directamente no hacía nada para "siguiente", asumiendo que ese
    período siempre estaba sin alcanzar todavía ("el mes que viene la
    recoge sola" al calcularla por primera vez). Esa asunción es cierta
    para el caso normal (reserva del mes en curso imputada al próximo,
    todavía no calculado) pero falsa en este caso: el "período siguiente"
    de una reserva de un mes YA pasado puede ser el período operativo
    actual, cuya liquidación bien puede ya estar emitida de antes y
    necesitar regenerarse YA, no "sola en el próximo cálculo".

    Se calcula el período real que corresponde ("actual" ->
    `periodo_reserva`, "siguiente" -> el mes siguiente a
    `periodo_reserva`) y se llama a `regenerar_si_corresponde` SOLO si
    ese período ya está alcanzado por el período operativo (`periodo <=
    periodo_actual`) — nunca para un período genuinamente futuro.

    Bug real reportado por la clienta, segunda vuelta sobre esta misma
    función: cargar una reserva aislada del mes EN CURSO imputada al
    "período siguiente" (el caso normal, no el de arriba) SÍ disparaba
    `regenerar_si_corresponde` para ese mes futuro — `emitir_liquidacion`
    lo trata sin romper nada (deja una `LiquidacionEmitida`/PDF "preview"
    al día, sin acreditar `SaldoCuentaActual` todavía, ver su docstring),
    pero la clienta pidió que directamente no se genere NADA para un mes
    que todavía no llegó: "no lo tiene que hacer, solo tiene que agendar
    la reserva... cuando avancemos de mes y se generen las liquidaciones
    de ese mes, ahí en ese momento contemplar esas reservas" — la idea
    es emitir la liquidación de cada profesional una sola vez por mes,
    no ir generando (ni como preview) algo que todavía puede cambiar de
    valores antes de llegar a ese mes. La reserva en sí ya quedó
    guardada (este helper se llama DESPUÉS de crearla) — sin este
    guard, lo único que se pierde es la regeneración/el PDF preview
    prematuros, nunca la reserva. Para el período YA alcanzado (el caso
    de arriba, o el normal "actual") sigue regenerando de una, como
    siempre."""
    periodo_real = _periodo_imputado_resuelto(conn, periodo_reserva, periodo_a_imputar)
    if periodo_real <= periodo_actual(conn):
        regenerar_si_corresponde(conn, id_profesional=id_profesional, periodo=periodo_real)
    conn.commit()


def _regenerar_segun_periodo_imputado(conn: sqlite3.Connection, id_profesional: int, periodo_imputado: str | None) -> None:
    """Pedido de la clienta ("Reservas extraordinarias"): "si la reserva
    afecta mes en curso de una profesional R que regenere la liquidación
    y la marque como no enviada" — cancelar o modificar una reserva
    extraordinaria YA CREADA no lo estaba haciendo (solo `_crear`, vía
    `_resolver_periodo_imputar`, regeneraba algo; `_cancelar_registro`/
    `_modificar_seleccionada` solo llamaban a `regenerar_snapshot_si_
    corresponde`, que actualiza la grilla operativa, nunca la
    liquidación). Mismo mecanismo y mismo guard que `_resolver_periodo_
    imputar` ("nunca para un período genuinamente futuro"), pero acá el
    período ya está resuelto de antes (`PeriodoImputado`, guardado en la
    fila al crearla) en vez de venir como 'actual'/'siguiente' de un
    combo — no hace falta reinterpretarlo."""
    if periodo_imputado and periodo_imputado <= periodo_actual(conn):
        regenerar_si_corresponde(conn, id_profesional=id_profesional, periodo=periodo_imputado)
        conn.commit()


def _total_liquidacion_del_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> float | None:
    """Monto total calculado (sin persistir nada, `calcular_liquidacion`
    es de solo lectura) de la liquidación de `periodo` para el R al que
    `id_profesional` liquida — `None` si no hay ningún R al que
    liquidarle nada (A/B, o un E sin cabeza R) o si ese período no se
    puede calcular todavía (`ValueError`, ej. categoría sin liquidación
    mensual propia). Se usa comparando el valor ANTES y DESPUÉS de una
    modificación para saber si de verdad cambió algo económico en ese
    período — devolver `None` en estos casos (en vez de 0.0) evita que
    dos "no se pudo calcular" se lean como "no cambió nada", perdiendo
    así una regeneración real."""
    id_r = id_profesional_liquidable(conn, id_profesional)
    if id_r is None:
        return None
    try:
        return calcular_liquidacion(conn, id_profesional=id_r, periodo=periodo).total
    except ValueError:
        return None


def _afecta_economicamente_el_periodo_actual(
    conn: sqlite3.Connection, id_profesional: int, periodo: str, antes: float | None,
) -> bool:
    """Pedido de la clienta ("Reservas regulares"): "si no afecta
    económicamente al mes en curso no tiene que" regenerar su liquidación
    — el caso real reportado es "Modificar reserva" para ponerle una
    Vigencia hasta en el último día del mes en curso (una "liberación"
    con finalización, en palabras de la clienta): la reserva sigue
    cubriendo TODOS los días del mes en curso igual que antes (la
    `VigenciaFin` nueva recién empieza a excluir días a partir del mes
    SIGUIENTE), así que el total de la liquidación de este período no
    cambia un centavo — no hay ningún motivo real para regenerarla y
    marcarla "no enviada" de nuevo.

    Si no se pudo calcular el total ANTES (`antes is None`, ver
    `_total_liquidacion_del_periodo`) se asume que sí afecta — más vale
    regenerar de más (el comportamiento de siempre) que perder una
    regeneración real por no poder comparar."""
    if antes is None:
        return True
    return _total_liquidacion_del_periodo(conn, id_profesional, periodo) != antes


def _opciones_horario_regular(conn: sqlite3.Connection, id_profesional: int | None) -> list[tuple[int, str]]:
    """Horarios regulares vigentes del profesional — para que, al marcar
    "Es reubicación" en el alta de una reserva aislada, el operador pueda
    elegir cuál de ellos no va a usar esta vez."""
    if id_profesional is None:
        return []
    filas = conn.execute(
        "SELECT r.IdConsultorio, r.DiaSemana, r.HoraInicio, r.HoraFin, u.Departamento, c.NumeroConsultorio "
        "FROM ReservaRegular r JOIN Consultorio c ON c.IdConsultorio = r.IdConsultorio "
        "JOIN Unidad u ON u.IdUnidad = c.IdUnidad "
        "WHERE r.IdProfesional = ? AND (r.VigenciaFin IS NULL OR r.VigenciaFin >= ?) "
        "ORDER BY r.DiaSemana, r.HoraInicio",
        (id_profesional, fecha_actual(conn).isoformat()),
    ).fetchall()
    return [
        (
            f["IdConsultorio"],
            f"{f['DiaSemana']} {_fmt_horario(f['HoraInicio'], f['HoraFin'])} - {f['Departamento']} - {f['NumeroConsultorio']}",
        )
        for f in filas
    ]


def _opciones_localidad(conn: sqlite3.Connection) -> list[tuple[int | None, str]]:
    filas = conn.execute(
        "SELECT DISTINCT e.IdLocalidad, loc.Localidad FROM Edificio e "
        "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad ORDER BY loc.Localidad"
    ).fetchall()
    return [(f["IdLocalidad"], f["Localidad"] or "(Sin localidad)") for f in filas]


def _opciones_edificio(conn: sqlite3.Connection, id_localidad: int | None) -> list[tuple[int, str]]:
    if id_localidad is None:
        filas = conn.execute(
            "SELECT IdEdificio, Nombre FROM Edificio WHERE IdLocalidad IS NULL ORDER BY Nombre"
        ).fetchall()
    else:
        filas = conn.execute(
            "SELECT IdEdificio, Nombre FROM Edificio WHERE IdLocalidad = ? ORDER BY Nombre", (id_localidad,)
        ).fetchall()
    return [(f["IdEdificio"], f["Nombre"]) for f in filas]


def _opciones_unidad(conn: sqlite3.Connection, id_edificio: int | None) -> list[tuple[int, str]]:
    """Orden por piso (PB, EP, después ascendente numérico —
    `clave_orden_unidad`, no expresable en el ORDER BY de SQL), pedido
    explícito de la clienta sobre este selector y "todos los similares
    del sistema": el orden alfabético puro de `Departamento` ponía "EP"
    antes de "PB" y rompía con pisos de dos dígitos (ej. "10mo" antes de
    "9no")."""
    if id_edificio is None:
        return []
    filas = conn.execute(
        "SELECT IdUnidad, Departamento FROM Unidad WHERE IdEdificio = ?", (id_edificio,)
    ).fetchall()
    filas = sorted(filas, key=lambda f: clave_orden_unidad(f["Departamento"]))
    return [(f["IdUnidad"], f["Departamento"]) for f in filas]


def _opciones_consultorio_de_unidad(conn: sqlite3.Connection, id_unidad: int | None) -> list[tuple[int, str]]:
    if id_unidad is None:
        return []
    filas = conn.execute(
        "SELECT IdConsultorio, NumeroConsultorio FROM Consultorio WHERE IdUnidad = ? ORDER BY NumeroConsultorio",
        (id_unidad,),
    ).fetchall()
    return [(f["IdConsultorio"], f"Consultorio {f['NumeroConsultorio']}") for f in filas]


def _recargar_unidades(conn: sqlite3.Connection, combo_edificio: QComboBox, combo_unidad: QComboBox) -> None:
    id_edificio = combo_edificio.currentData()
    combo_unidad.blockSignals(True)
    combo_unidad.clear()
    for id_, depto in _opciones_unidad(conn, id_edificio):
        combo_unidad.addItem(depto, id_)
    combo_unidad.blockSignals(False)


def _recargar_consultorios(conn: sqlite3.Connection, combo_unidad: QComboBox, combo_consultorio: QComboBox) -> None:
    id_unidad = combo_unidad.currentData()
    combo_consultorio.blockSignals(True)
    combo_consultorio.clear()
    for id_, etiqueta in _opciones_consultorio_de_unidad(conn, id_unidad):
        combo_consultorio.addItem(etiqueta, id_)
    combo_consultorio.blockSignals(False)


class _DialogoModificarReservaRegular(QDialog):
    """Punto #9.1.4 (SistemaDF v0.11.2026.10): "Modificar reserva" pasa de
    finalizar la fila vieja y precargar el formulario de alta (que
    parecía solo "cancelarla", sin dejar en claro que había quedado algo
    pendiente de confirmar) a este diálogo propio — edita Horario/
    Vigencia de la fila EXISTENTE, dejándola corriendo con la
    modificación aplicada. "Si quiero la termino desde el cuadro de
    diálogo" — alcanza con poner una Vigencia hasta real en vez de
    dejarla en "(sin fecha)", no hace falta ningún control aparte para
    eso. Profesional/Consultorio/Día no se pueden tocar acá (cambiarlos
    es, en los hechos, dar de alta una reserva distinta) — se muestran
    de solo lectura, arriba de los campos editables."""

    def __init__(self, conn: sqlite3.Connection, reserva: sqlite3.Row, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Modificar reserva")
        layout = QVBoxLayout(self)

        profesional = obtener_repositorio(conn, "Profesional").obtener(reserva["IdProfesional"])
        consultorio = conn.execute(
            "SELECT c.NumeroConsultorio, u.Departamento, e.Nombre AS NombreEdificio, "
            "loc.Localidad AS DomicilioLocalidad "
            "FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
            "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad "
            "WHERE c.IdConsultorio = ?",
            (reserva["IdConsultorio"],),
        ).fetchone()
        layout.addWidget(QLabel(f"Profesional: {_texto_profesional(profesional) if profesional else '?'}"))
        if consultorio is not None:
            layout.addWidget(QLabel(
                f"Ubicación: {consultorio['DomicilioLocalidad'] or '(Sin localidad)'} - "
                f"{consultorio['NombreEdificio']} - {consultorio['Departamento']} - "
                f"Consultorio {consultorio['NumeroConsultorio']}"
            ))
        layout.addWidget(QLabel(f"Día: {reserva['DiaSemana']}"))

        fila_horario = QHBoxLayout()
        self.spin_desde = _SpinHorario()
        self.spin_desde.setRange(0, 23)
        self.spin_desde.setValue(reserva["HoraInicio"])
        self.spin_hasta = _SpinHorario()
        self.spin_hasta.setRange(1, 24)
        self.spin_hasta.setValue(reserva["HoraFin"])
        fila_horario.addWidget(QLabel("Desde"))
        fila_horario.addWidget(self.spin_desde)
        fila_horario.addWidget(QLabel("Hasta"))
        fila_horario.addWidget(self.spin_hasta)
        layout.addLayout(fila_horario)

        layout.addWidget(QLabel("Vigencia desde"))
        self.campo_vigencia_inicio = QDateEdit()
        self.campo_vigencia_inicio.setDisplayFormat(_FORMATO_FECHA_DIA)
        self.campo_vigencia_inicio.setLocale(_LOCALE_ES)
        self.campo_vigencia_inicio.setCalendarPopup(True)
        aplicar_color_sabado_negro(self.campo_vigencia_inicio)
        instalar_flechas_cambian_fecha_completa(self.campo_vigencia_inicio)
        self.campo_vigencia_inicio.setDate(QDate.fromString(reserva["VigenciaInicio"], "yyyy-MM-dd"))
        layout.addWidget(self.campo_vigencia_inicio)

        layout.addWidget(QLabel("Vigencia hasta (opcional — poné una fecha para terminar la reserva)"))
        self.campo_vigencia_fin = QDateEdit()
        self.campo_vigencia_fin.setDisplayFormat(_FORMATO_FECHA_DIA)
        self.campo_vigencia_fin.setLocale(_LOCALE_ES)
        self.campo_vigencia_fin.setCalendarPopup(True)
        aplicar_color_sabado_negro(self.campo_vigencia_fin)
        instalar_flechas_cambian_fecha_completa(self.campo_vigencia_fin)
        self.campo_vigencia_fin.setMinimumDate(_FECHA_SIN_DATO)
        self.campo_vigencia_fin.setSpecialValueText("(sin fecha)")
        self.campo_vigencia_fin.setDate(
            QDate.fromString(reserva["VigenciaFin"], "yyyy-MM-dd") if reserva["VigenciaFin"] else _FECHA_SIN_DATO
        )
        _instalar_calendario_arranca_hoy(conn, self.campo_vigencia_fin)
        layout.addWidget(self.campo_vigencia_fin)

        fila_botones = QHBoxLayout()
        boton_guardar = QPushButton("Guardar cambios")
        boton_guardar.setObjectName("botonPrimario")
        boton_guardar.clicked.connect(self._confirmar)
        boton_cancelar = QPushButton("Cancelar")
        boton_cancelar.setObjectName("botonSecundario")
        boton_cancelar.clicked.connect(self.reject)
        fila_botones.addWidget(boton_guardar)
        fila_botones.addWidget(boton_cancelar)
        layout.addLayout(fila_botones)

        self._foco = instalar_enter_avanza_foco(
            [self.spin_desde, self.spin_hasta, self.campo_vigencia_inicio, self.campo_vigencia_fin,
             boton_guardar, boton_cancelar],
            parent=self,
        )
        self.spin_desde.setFocus()

    def _confirmar(self) -> None:
        if self.spin_hasta.value() <= self.spin_desde.value():
            QMessageBox.warning(self, "Modificar reserva", "\"Hasta\" tiene que ser posterior a \"Desde\".")
            return
        self.hora_inicio = self.spin_desde.value()
        self.hora_fin = self.spin_hasta.value()
        self.vigencia_inicio = self.campo_vigencia_inicio.date().toPython().isoformat()
        self.vigencia_fin = (
            None if self.campo_vigencia_fin.date() == _FECHA_SIN_DATO
            else self.campo_vigencia_fin.date().toPython().isoformat()
        )
        self.accept()


class PantallaReservas(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Reservas")
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self.panel_regulares = _PanelReservasRegulares(conn)
        self.panel_aisladas = _PanelReservasAisladas(conn)
        self.panel_extraordinaria = _PanelReservaExtraordinaria(conn)
        self.pestanas.addTab(self.panel_regulares, "Reservas regulares")
        self.pestanas.addTab(self.panel_aisladas, "Reservas aisladas")
        self.pestanas.addTab(self.panel_extraordinaria, "Reservas extraordinarias")
        layout.addWidget(self.pestanas, stretch=1)

    def actualizar(self) -> None:
        self.panel_regulares.actualizar()
        self.panel_aisladas.actualizar()
        self.panel_extraordinaria.actualizar()


class _PanelReservasRegulares(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._reservas: list[sqlite3.Row] = []
        # #22 ("Confirmar reserva" de Lista de espera): cola de partes
        # pendientes de precargar cuando una cobertura necesita más de una
        # ReservaRegular para cubrir todo el pedido — ver `precargar_
        # desde_pedido`. Vacía en el uso manual de siempre.
        self._cola_precarga_pedido: list[GrupoCobertura] = []
        self._armar_ui()
        self.actualizar()

    def _presupuesto_columna_grilla(self) -> int:
        """Presupuesto de alto para `self.grilla` (`limitar_alto_grilla`):
        el de siempre (columna 1 menos el chroma propio de `grupo_grilla`,
        `_ALTO_BASE_GRUPO_GRILLA`) — salvo que la grilla necesite scroll
        horizontal con los filtros actuales (muchas unidades/días
        elegidos a la vez), caso en el que se le suma el alto real de esa
        barra más un colchón chico (`_COLCHON_SCROLL_HORIZONTAL_GRILLA`).

        Bug real reportado por la clienta: "veo todo bien, pero no me
        permite usar la barra de scroll horizontal en la grilla, está
        visible pero no se puede pinchar y correr". `reservar_alto_
        scroll_horizontal()` (activado para esta pantalla) ya le reserva
        a `self.tabla` el alto que esa barra necesita (`_construir_tabla`
        suma `PM_ScrollBarExtent` al alto mínimo) — pero el presupuesto
        de ESTA columna (`limitar_alto_grilla`, que fija el alto de TODO
        `self.grilla`, filtros + grilla) no lo contemplaba: con el
        presupuesto justo, el layout de `layout_grilla` terminaba
        ubicando el espacio antes de "Detalle" (`agregar_espacio_antes_
        de_detalle`) unos píxeles DENTRO del propio alto de `self.tabla`
        — tapando exactamente la franja donde vive la barra de scroll
        horizontal y absorbiendo los clics que deberían llegarle a ella.
        Sumar ese mismo alto acá, al presupuesto de la columna completa,
        le da a `self.tabla` el margen real que necesita dentro del
        layout y saca al espacio/Detalle de encima.

        Solo pasa con la grilla realmente angosta (muchas columnas,
        pocas unidades en pantalla) — con el presupuesto de siempre
        alcanza en el caso común, por eso el agregado es condicional, no
        un colchón fijo siempre puesto (que correría la columna 2/3 por
        encima de la 1 sin necesidad)."""
        presupuesto = self._alto_referencia_regulares - _ALTO_BASE_GRUPO_GRILLA
        if self.grilla.tabla.horizontalScrollBar().isVisible():
            extent = self.grilla.tabla.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
            presupuesto += extent + _COLCHON_SCROLL_HORIZONTAL_GRILLA
        return presupuesto

    def showEvent(self, event) -> None:  # noqa: N802
        """`setFocus()` durante la construcción no alcanza a "pegar":
        el QTabWidget contenedor todavía no está mostrado y se termina
        quedando el foco en su tab bar. Al mostrarse la pestaña (al
        abrir la pantalla o volver a esta solapa) se repite el pedido
        de foco en Profesional, que es cuando realmente surte efecto —
        vía `reiniciar()` (punto #1.4), que de paso es lo mismo que
        dispara F3 ("Reiniciar solapa"). De paso, vuelve a fijar el
        alto de `_scroll_superior` (ver `_armar_ui`): el
        `minimumSizeHint()` calculado ANTES de este primer show puede
        quedar unos pixels desincronizado del real. Mismo motivo para
        `_alto_referencia_regulares` (alto de la columna 1, tomado como
        referencia para la columna 2 — ver `_armar_ui`).

        `_scroll_superior.setFixedHeight(...)` (ver `_fijar_alto_scroll_
        superior`) se fija DESPUÉS de `_ajustar_alto_detalle()` — que
        puede agrandar `texto_detalle` (y con él, el alto mínimo real de
        `_contenido_superior`) — para no quedar desincronizado con ese
        cambio (ver el historial de esta sección en `docs/historial/
        reservas.md` para el hilo completo de bugs reales ya resueltos
        acá: superposición de
        "Detalle" con la grilla, barra de scroll vertical de la solapa de
        más, tabla de abajo sin llegar al final)."""
        super().showEvent(event)
        # `.minimumSizeHint()` (el piso GENUINO de columna 1, que no
        # depende de cuánto la haya estirado el splitter), no `.height()`
        # (una ronda anterior lo había preferido sobre `sizeHint()` para
        # que la leyenda/grilla de la columna 2 tuviera el mismo alto de
        # sobra que columna 1 — pero acá `.height()` resultó ser el lado
        # MALO de la misma moneda: si `self.grilla` alguna vez pide más
        # alto del que columna 1 necesita de verdad (ver `_ajustar_alto_
        # detalle` sobre el presupuesto de Detalle), el splitter estira
        # columna 1 para dárselo, y en la siguiente pasada `.height()` ya
        # refleja ESE estirón — un ciclo que se retroalimenta solo y no
        # converge al pie real de "Eliminar reserva" (confirmado con
        # datos reales densos: `panel_form.height()` terminaba en 547px,
        # 23px por encima de su propio `minimumSizeHint()`, 524px, que sí
        # coincide con el pie de "Eliminar reserva"). `minimumSizeHint()`
        # rompe el ciclo: es el piso real de columna 1, no se mueve
        # aunque el splitter la haya estirado de más en una pasada previa.
        self._alto_referencia_regulares = self._panel_form_regulares.minimumSizeHint().height()
        # Ver `_presupuesto_columna_grilla` — descuenta `_ALTO_BASE_GRUPO_
        # GRILLA` (chroma propio de `grupo_grilla`, el `QGroupBox` que
        # envuelve a `self.grilla` en el splitter) y suma, si hace falta,
        # el alto de la barra de scroll horizontal de la grilla.
        self.grilla.limitar_alto_grilla(self._presupuesto_columna_grilla())
        self._ajustar_alto_detalle()
        self._fijar_alto_scroll_superior()
        self.reiniciar()
        # Mismo motivo y mismo mecanismo que Reservas aisladas (ver
        # `QTimer.singleShot` en el `showEvent` de esa solapa): tanto el
        # alto de `panel_form` como el ancho de `self.tabla` (para
        # `_ajustar_columnas_regulares`/`_distribuir_ancho_sobrante_
        # regulares`, pedido explícito de la clienta — "que el fin de la
        # tabla llegue al pixel 1475") pueden seguir desincronizados en
        # este punto de `showEvent`, antes de que Qt termine de resolver
        # el layout de toda la ventana — se vuelve a correr apenas el
        # loop de eventos procese ese layout pendiente.
        QTimer.singleShot(0, self._reajustar_alto_y_columnas_si_sigue_vivo)

    def _ajustar_alto_detalle(self) -> None:
        """Pedido explícito de la clienta, ronda siguiente a la que dejó
        el cuadro a la mitad del sobrante (ver el historial de esta
        sección en `docs/historial/reservas.md`): "ampliá la altura del
        cuadro de detalle respetando donde termina, o sea de abajo lo
        estirás para arriba 1/2 de tamaño que tiene ahora... si mide
        100 que mida 150" — el PIE del cuadro sigue siendo el mismo
        tope de siempre, `min(pie_eliminar, pie_maximo_grilla)` (sin
        tocar), pero en vez de quedarse con la mitad del sobrante total
        ahora se queda con 1.5 veces esa mitad (3/4 del sobrante total)
        — el espacio en blanco de arriba (el mismo widget real de
        `agregar_espacio_antes_de_detalle`) se achica a la cuarta parte
        que le queda, sin que el PIE del cuadro se mueva un pixel.

        `texto_detalle` es un `QTextEdit` con alto FIJO
        (`setFixedHeight`) — ya viene con scrollbar vertical `AsNeeded`
        por default de Qt (nunca se le pisó esa política en este
        archivo), así que un detalle más largo que el cuadro ya
        reducido/agrandado escrolea solo, sin recortarse ("que el
        cuadro se escrolee solo si es necesario", ya cubierto de
        fábrica).

        La referencia de TECHO para medir el sobrante total es el pie
        real de `self.grilla.tabla` (la grilla de horarios, con su
        barra de scroll horizontal si está visible) — estable, no
        depende de cuánto midan el espacio ni el cuadro en este momento,
        así que el cálculo es idempotente sin necesitar resetear nada
        antes de medir, aunque este método se llame dos veces por
        entrada a la solapa.

        El presupuesto de la columna 2/3 (`pie_maximo_grilla`) resta
        `_ALTO_BASE_GRUPO_GRILLA`: `grupo_grilla` (el `QGroupBox` que
        envuelve a `self.grilla` en el splitter, ver `_armar_ui`) le
        suma 6px propios de chroma ARRIBA de `self.grilla` que el
        presupuesto nunca restaba — ver el historial de esta sección en
        `docs/historial/reservas.md` para el detalle completo de por
        qué hace falta este descuento."""
        pie_eliminar = self.boton_eliminar.mapToGlobal(self.boton_eliminar.rect().bottomLeft()).y()
        techo_grilla = self.grilla.mapToGlobal(self.grilla.rect().topLeft()).y()
        pie_maximo_grilla = techo_grilla + self._alto_referencia_regulares - _ALTO_BASE_GRUPO_GRILLA
        pie_fijo = min(pie_eliminar, pie_maximo_grilla)
        techo_fijo = self.grilla.tabla.mapToGlobal(self.grilla.tabla.rect().bottomLeft()).y()
        alto_total = pie_fijo - techo_fijo
        if alto_total > 0:
            alto_cuadro_mitad = alto_total // 2
            alto_cuadro = min(alto_total, alto_cuadro_mitad + alto_cuadro_mitad // 2)
            alto_espacio = alto_total - alto_cuadro
            self.grilla.fijar_espacio_y_alto_cuadro_detalle(alto_espacio, alto_cuadro)

    def _fijar_alto_scroll_superior(self) -> None:
        """Fija el alto de `_scroll_superior` (el `QScrollArea` que
        envuelve formulario+grilla+Detalle, ver `_armar_ui`) — de ese
        alto depende dónde arranca la tabla de abajo (`panel_tabla`, que
        se queda con lo que `scroll` no usa, `stretch=1`).

        Pedido explícito de la clienta: "la tabla subila un poco hasta
        abajo del botón 'Eliminar reserva', sin superponerse con esa
        altura, justo abajo" — en vez de basar el alto de `scroll`
        únicamente en `_contenido_superior.minimumSizeHint()` (que
        puede incluir de más: `panel_form` termina con un `addStretch()`
        final que el splitter puede estirar más allá del pie de
        `boton_eliminar` cuando la columna de al lado, `self.grilla`,
        necesita más alto — ver `dar_stretch_a_detalle`/`limitar_alto_
        grilla`), se mide también la distancia real entre el techo de
        `scroll` y el pie de `boton_eliminar`, y se usa esa medida
        siempre que sea suficiente.

        `max(...)` con `minimumSizeHint()` sigue siendo necesario como
        piso — nunca hay que dejar a `scroll` más chico que lo que su
        contenido realmente ocupa (bug real documentado en el historial
        de esta sección: un `scroll` más chico que su contenido le hace
        mostrar su propia barra de scroll vertical, el síntoma que varias
        rondas anteriores ya resolvieron) — el pie de `boton_eliminar`
        es la referencia preferida cuando alcanza, pero nunca se usa por
        debajo de ese piso."""
        pie_eliminar = self.boton_eliminar.mapToGlobal(self.boton_eliminar.rect().bottomLeft()).y()
        techo_scroll = self._scroll_superior.mapToGlobal(self._scroll_superior.rect().topLeft()).y()
        alto_hasta_eliminar = pie_eliminar - techo_scroll
        alto_minimo_contenido = self._contenido_superior.minimumSizeHint().height()
        self._scroll_superior.setFixedHeight(
            max(alto_hasta_eliminar, alto_minimo_contenido) + _MARGEN_SCROLL_SUPERIOR_REGULARES
        )

    def _reajustar_alto_y_columnas_si_sigue_vivo(self) -> None:
        """Ver el `QTimer.singleShot` en `showEvent` — mismo guard que
        `_PanelReservasAisladas._distribuir_ancho_sobrante_si_sigue_
        vivo` para el mismo problema (la pantalla pudo cerrarse antes de
        que el loop de eventos llegue a disparar el timer).

        Vuelve a fijar el alto de `_scroll_superior` también acá (`_fijar_
        alto_scroll_superior`), después de `_ajustar_alto_detalle()`
        (mismo motivo que en `showEvent` — ver ese docstring): este paso
        diferido es el que mide contra el layout ya resuelto de verdad,
        así que si `_ajustar_alto_detalle` cambia el alto de `texto_
        detalle` en esta segunda pasada (puede diferir del primer
        cálculo sincrónico de `showEvent`, antes de que Qt termine de
        acomodar toda la ventana), `_scroll_superior` tiene que quedar
        sincronizado con ese valor final — sin este refresco quedaba
        fijado al valor de `showEvent` para siempre."""
        if shiboken6.isValid(self._panel_form_regulares) and shiboken6.isValid(self.tabla):
            # `.minimumSizeHint()`, no `.height()` — mismo motivo que en
            # `showEvent`, ver ese docstring (rompe el ciclo splitter <->
            # presupuesto de Detalle que no convergía al pie real de
            # "Eliminar reserva").
            self._alto_referencia_regulares = self._panel_form_regulares.minimumSizeHint().height()
            # Ver `_presupuesto_columna_grilla` — mismo motivo que en
            # `showEvent`.
            self.grilla.limitar_alto_grilla(self._presupuesto_columna_grilla())
            self._ajustar_alto_detalle()
            self._fijar_alto_scroll_superior()
            self.actualizar()

    def _armar_ui(self) -> None:
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        # Sin espaciado default de Qt entre los ítems (pedido de la
        # clienta: separación mínima entre lo de arriba y la tabla) — ver
        # más abajo cómo se reparte el alto entre `scroll` y `panel_
        # tabla`.
        layout_externo.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout = QVBoxLayout(contenido)
        # Sin margen propio (pedido de la clienta: que "% Descuento" se vea
        # sin scrollear) — panel_form/grupo_grilla ya traen su propio
        # respiro interno, este margen extra solo le restaba alto
        # disponible a la columna del formulario, que es la más alta de
        # las dos y la que termina fijando cuánto hay que scrollear.
        layout.setContentsMargins(0, 0, 0, 0)
        splitter_superior = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        # Sin margen abajo (mismo motivo que el de `contenido` más arriba:
        # esta columna es la más alta de las dos y cualquier margen de
        # sobra le resta a lo que necesitamos recuperar para que "%
        # Descuento" se vea sin scrollear). El margen de arriba, en
        # cambio, no se saca del todo: queda en `_ALTO_TITULO_COLUMNAS_
        # REGULARES` para que "Profesional" arranque a la misma altura
        # que "Filtro de localidad" (el título del panel de al lado,
        # ver más abajo `self.grilla.quitar_marco_panel_filtros`) Y que
        # las dos arranquen al mismo píxel que Reservas aisladas. Ese
        # margen nuevo hay que recuperarlo de algún lado para que "%
        # Descuento" se siga viendo sin scrollear: `_ESPACIADO_FORM`
        # (4px, menos que el 6px default de Qt) achica un poco el
        # espacio entre cada campo de esta columna (son muchos: 5
        # combos, "Días", horario, dos vigencias, 3 botones, separador,
        # 2 títulos informativos), alcanza para compensarlo.
        form.setContentsMargins(9, _ALTO_TITULO_COLUMNAS_REGULARES, 9, 0)
        form.setSpacing(_ESPACIADO_FORM)
        self.combo_profesional = QComboBox()
        self.combo_profesional.setMinimumWidth(_ANCHO_COMBO_PROFESIONAL)
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self.actualizar)
        form.addWidget(QLabel("Profesional"))
        form.addWidget(self.combo_profesional)

        self.combo_localidad = QComboBox()
        opciones_localidad = _opciones_localidad(self.conn)
        if len(opciones_localidad) > 1:
            self.combo_localidad.addItem("Seleccionar…", _SIN_ELEGIR)
        for valor, etiqueta in opciones_localidad:
            self.combo_localidad.addItem(etiqueta, valor)
        self.combo_localidad.setEnabled(len(opciones_localidad) > 1)
        self.combo_localidad.currentIndexChanged.connect(self._cargar_edificios)
        form.addWidget(QLabel("Localidad"))
        form.addWidget(self.combo_localidad)

        self.combo_edificio = QComboBox()
        self.combo_edificio.currentIndexChanged.connect(self._cargar_unidades)
        form.addWidget(QLabel("Edificio"))
        form.addWidget(self.combo_edificio)

        self.combo_unidad = QComboBox()
        self.combo_unidad.currentIndexChanged.connect(self._cargar_consultorios)
        form.addWidget(QLabel("Unidad"))
        form.addWidget(self.combo_unidad)

        self.combo_consultorio = QComboBox()
        self.combo_consultorio.currentIndexChanged.connect(self._sincronizar_grilla)
        form.addWidget(QLabel("Consultorio"))
        form.addWidget(self.combo_consultorio)

        form.addWidget(QLabel("Días"))
        self._checks_dia: dict[str, QCheckBox] = {}
        contenedor_dias = QWidget()
        grid_dias = QGridLayout(contenedor_dias)
        grid_dias.setContentsMargins(0, 0, 0, 0)
        # Dos por línea (Lunes/Martes, Miércoles/Jueves, Viernes/Sábado),
        # pedido explícito de la clienta — a diferencia de la grilla de
        # Oferta de consultorios (mitad arriba/mitad abajo), acá son
        # siempre 2 columnas fijas: si se suma Domingo a `_DIAS_RESERVA`
        # más adelante, cae solo en una fila nueva debajo de Viernes/
        # Sábado, sin acompañante en la segunda columna.
        for i, dia in enumerate(_DIAS_RESERVA):
            check = QCheckBox(dia)
            check.setChecked(dia == "Lunes")
            self._checks_dia[dia] = check
            grid_dias.addWidget(check, i // 2, i % 2)
        form.addWidget(contenedor_dias)

        fila_horario = QHBoxLayout()
        self.spin_desde = _SpinHorario()
        self.spin_desde.setRange(0, 23)
        self.spin_desde.setValue(9)
        self.spin_hasta = _SpinHorario()
        self.spin_hasta.setRange(1, 24)
        self.spin_hasta.setValue(10)
        fila_horario.addWidget(QLabel("Desde"))
        fila_horario.addWidget(self.spin_desde)
        fila_horario.addWidget(QLabel("Hasta"))
        fila_horario.addWidget(self.spin_hasta)
        form.addLayout(fila_horario)

        # Mismo formato "día de la semana abreviado" que "Fecha" en
        # Reservas aisladas (pedido explícito de la clienta, "que se
        # comporte igual") — duplicado acá, sin relación entre las dos
        # solapas más que este formato compartido.
        self.campo_vigencia_inicio = QDateEdit()
        self.campo_vigencia_inicio.setDisplayFormat(_FORMATO_FECHA_DIA)
        self.campo_vigencia_inicio.setLocale(_LOCALE_ES)
        self.campo_vigencia_inicio.setCalendarPopup(True)
        aplicar_color_sabado_negro(self.campo_vigencia_inicio)
        instalar_flechas_cambian_fecha_completa(self.campo_vigencia_inicio)
        form.addWidget(QLabel("Vigencia desde"))
        form.addWidget(self.campo_vigencia_inicio)

        self.campo_vigencia_fin = QDateEdit()
        self.campo_vigencia_fin.setDisplayFormat(_FORMATO_FECHA_DIA)
        self.campo_vigencia_fin.setLocale(_LOCALE_ES)
        self.campo_vigencia_fin.setCalendarPopup(True)
        aplicar_color_sabado_negro(self.campo_vigencia_fin)
        instalar_flechas_cambian_fecha_completa(self.campo_vigencia_fin)
        self.campo_vigencia_fin.setMinimumDate(_FECHA_SIN_DATO)
        self.campo_vigencia_fin.setSpecialValueText("(sin fecha)")
        self.campo_vigencia_fin.setDate(_FECHA_SIN_DATO)
        _instalar_calendario_arranca_hoy(self.conn, self.campo_vigencia_fin)
        form.addWidget(QLabel("Vigencia hasta (opcional)"))
        form.addWidget(self.campo_vigencia_fin)

        boton_crear = QPushButton("Crear reserva regular")
        boton_crear.setObjectName("botonPrimario")
        boton_crear.setStyleSheet(_ESTILO_BOTON_COMPACTO)
        boton_crear.clicked.connect(self._crear)
        form.addWidget(boton_crear)
        # Punto #9.1.3 (SistemaDF v0.11.2026.10): deshabilitados sin
        # ninguna fila seleccionada en la tabla — ver `_actualizar_
        # botones`, conectada a `itemSelectionChanged` y llamada también
        # al final de `actualizar()`.
        self.boton_modificar = QPushButton("Modificar reserva")
        self.boton_modificar.setObjectName("botonSecundario")
        self.boton_modificar.setStyleSheet(_ESTILO_BOTON_COMPACTO)
        self.boton_modificar.clicked.connect(self._modificar_seleccionada)
        form.addWidget(self.boton_modificar)
        # Punto #9.1.6: "Finalizar reserva a fin de mes" pasa a "Eliminar
        # reserva" — ya no finaliza la vigencia, borra la fila por
        # completo (alerta mediante) y la saca de la tabla.
        self.boton_eliminar = QPushButton("Eliminar reserva")
        self.boton_eliminar.setObjectName("botonSecundario")
        self.boton_eliminar.setStyleSheet(_ESTILO_BOTON_COMPACTO)
        self.boton_eliminar.clicked.connect(self._eliminar_seleccionada)
        form.addWidget(self.boton_eliminar)

        form.addStretch()
        splitter_superior.addWidget(panel_form)
        self._panel_form_regulares = panel_form

        # Sin título (pedido de la clienta) — antes decía "Vista previa:
        # grilla operativa".
        grupo_grilla = QGroupBox()
        layout_grupo_grilla = QVBoxLayout(grupo_grilla)
        layout_grupo_grilla.setContentsMargins(0, 0, 0, 0)
        self.grilla = GrillaOperativaWidget(self.conn)
        # Hay que fijarlo ANTES de la primera construcción real de la
        # grilla (ver `fijar_alto_filas`) — mismo criterio que Reservas
        # aisladas.
        self.grilla.fijar_alto_filas(_ALTO_FILA_ENCABEZADO_REGULARES, _ALTO_FILA_DATO_REGULARES)
        self.grilla.fijar_modo("regular")
        # Pedido explícito de la clienta: el combo "Visualización" pasa a
        # quedar habilitado (en vez de bloqueado en "Reservas regulares"
        # para siempre, que es lo que hace `fijar_modo` sola) tanto acá
        # como en Reservas aisladas, para poder ver la grilla en el otro
        # modo sin cambiar de solapa — "Reservas regulares" sigue siendo
        # el valor por default de ESTA solapa (ya lo dejó `fijar_modo`
        # arriba), reactivarlo después no le cambia el valor actual.
        self.grilla.combo_modo.setEnabled(True)
        self.grilla.activar_filtro_exclusivo_profesional(True)
        self.grilla.agrandar_panel_filtros(_ANCHO_PANEL_FILTROS_GRILLA)
        self.grilla.agrupar_dias_en_pares()
        self.grilla.mostrar_leyenda_colores(compacta=True)
        # Pedido explícito de la clienta ("hace un poquito mas grande el
        # cuadrito de las referencias a lo alto, hay lugar para
        # hacerlo"): "Referencias de colores" ya ocupa un lugar fijo
        # dentro del panel de Filtros (no crece ni se achica según su
        # propio contenido — lo determina el resto de los filtros de
        # arriba, con el sobrante yendo a un `addStretch()` interno), así
        # que agrandar la muestra no cambia el alto del panel: solo
        # reduce el hueco en blanco que quedaba entre el contenido y el
        # borde inferior del cuadro. Medido: con las 8 referencias de
        # Regulares (2 columnas, 4 filas) ese lugar fijo alcanza sin
        # comprimir nada hasta muestras de ~50px de alto — 26px se queda
        # con margen de sobra, "un poquito" más grande, no al límite.
        self.grilla.agrandar_muestras_leyenda(28, 26)
        # Pedido explícito de la clienta, misma ronda que el tope de alto
        # de más abajo ("ajustá lo necesario en tamaño del recuadro de
        # referencia y tamaño de la fuente... para que entre todo sin
        # apelmazar"): al alinear esta columna contra `panel_form` (ver
        # `limitar_alto_grilla` más abajo), el panel de Filtros pasó a
        # tener más alto disponible, y con él quedó visible un bug real
        # preexistente (confirmado con `git stash` en una ronda anterior,
        # documentado como hilo abierto) — `hacer_compacta()` fija la
        # letra con un `setStyleSheet` de CSS crudo, que cambia lo que Qt
        # PINTA pero no lo que devuelve `QLabel.font()`; como ninguna
        # descripción de Regulares había disparado wrap todavía en rondas
        # anteriores (texto corto, panel más chico), no se había notado.
        # Mismo arreglo de fondo que ya usa Oferta de consultorios (ver
        # `docs/historial/disponibilidad.md`): `fijar_tamano_fuente_
        # leyenda` fija la letra con `QLabel.setFont` (no CSS), así el
        # `QFontMetrics` que usa `fijar_ancho_etiqueta_leyenda` para
        # calcular el alto de fila mide la letra REAL, no el default de
        # la app. 98px es el ancho real medido de cada columna de
        # etiqueta (panel de 272px, dos columnas de muestra+etiqueta).
        self.grilla.fijar_tamano_fuente_leyenda(10)
        self.grilla.fijar_ancho_etiqueta_leyenda(98)
        # Pedido explícito de la clienta al empezar a revisar esta solapa
        # ("quitale el recuadro a las referencias de colores"): mismo
        # tratamiento ya aplicado antes en Reservas aisladas — el título
        # "Referencias de colores" se queda, solo se saca la caja nativa
        # de QGroupBox que lo envuelve. Margen de arriba explícito (no el
        # mínimo nativo, 9px): mismo bug ya documentado en Aisladas
        # ("queda apelmazada con la primera referencia") — acá se nota
        # más todavía porque esta ronda agranda la leyenda para ocupar el
        # alto nuevo (ver `fijar_ancho_etiqueta_leyenda` más abajo),
        # medido para dejar un respiro claro entre el título y la
        # primera fila sin tocar el resto de la leyenda.
        self.grilla.quitar_marco_leyenda_colores(20)
        # Sin título "Filtros" (pedido de la clienta) — cada filtro pasa a
        # nombrarse solo con "Filtro de ...", ver `renombrar_etiquetas_
        # filtro`.
        self.grilla.fijar_titulo_filtros("")
        self.grilla.renombrar_etiquetas_filtro()
        # Pedido explícito de la clienta, misma ronda que el margen de
        # arriba de la columna 1 (`_ALTO_TITULO_COLUMNAS_REGULARES`,
        # ver el comentario completo ahí): sin título visible, el marco
        # nativo de este panel solo le sumaba un borde y un alto de
        # título reservado de más que ya no hace falta — se saca con el
        # mismo mecanismo que "Referencias de colores" más arriba, con
        # el mismo margen nuevo para que "Filtro de localidad" siga
        # alineado con "Profesional".
        self.grilla.quitar_marco_panel_filtros(_ALTO_TITULO_COLUMNAS_REGULARES - _ALTO_BASE_GRUPO_GRILLA)
        # Columna 3 (Período/Visualización + la grilla): mismo motivo que
        # la columna 2 de arriba — por defecto, el margen de Qt (9px) la
        # dejaba arrancando 8px más abajo que "Filtro de localidad" y
        # "Profesional" (medido programáticamente, geometría real),
        # aunque las tres viven dentro del mismo splitter/HBoxLayout sin
        # margen propio. Mismo valor que la columna 2, por el mismo
        # motivo (son hermanas dentro de `self.grilla`, sin nada propio
        # de la columna 1 que compensar acá).
        self.grilla.fijar_margen_superior_grilla(_ALTO_TITULO_COLUMNAS_REGULARES - _ALTO_BASE_GRUPO_GRILLA)
        # El panel_form de al lado (con Días/Vigencia/3 botones) es más
        # alto que esta columna — sin esto, ese sobrante lo absorbía la
        # grilla (relleno en blanco debajo de la última hora); pasa el
        # estirado al cuadro "Detalle" para que la columna termine a la
        # misma altura que el formulario ("que quede parejo", pedido
        # explícito de la clienta), ver `dar_stretch_a_detalle`.
        self.grilla.dar_stretch_a_detalle()
        # Reporte real de la clienta sobre la ronda anterior (que había
        # bajado este valor a 2): "la etiqueta 'Detalle' está superpuesta
        # a la barra de scroll horizontal... cuando te digo subir la
        # altura del cuadro... no tiene en cuenta lo que ocupa ese
        # título, esa etiqueta, y termina quedando arriba de la barra."
        # Causa real: 2px de margen EXPLÍCITO, pensados para sumarse al
        # espaciado por defecto de `layout_grilla` (el de la hoja de
        # estilos NATIVA de Qt — `QVBoxLayout.spacing() == -1`, "usar el
        # del estilo", 6px en este sandbox), dependían de que ese
        # default resuelva igual en la PC real de la clienta — no hay
        # garantía de eso (mismo tipo de diferencia de entorno que las
        # fuentes, ver "Metodología de trabajo", pero en espaciado de
        # layout). Subido a 8 (valor de arranque nomás — `_ajustar_alto_
        # detalle` lo recalcula enseguida vía `fijar_espacio_y_alto_
        # cuadro_detalle`, ver más abajo): lo bastante generoso como
        # para que el gap real quede seguro aunque el estilo nativo de
        # Windows resuelva un default bien más chico que el de acá — sin
        # volver a los 14px de antes, que la clienta había pedido
        # reducir.
        self.grilla.agregar_espacio_antes_de_detalle(8)
        # Pedido explícito de la clienta, ronda siguiente: "una vez
        # reducido el cuadro, para no tener más problemas, eliminá la
        # etiqueta que dice 'Detalle', que quede solo el cuadro" — ver
        # `GrillaOperativaWidget.ocultar_etiqueta_detalle`.
        self.grilla.ocultar_etiqueta_detalle()
        # Tope de alto IGUAL al de `panel_form` (columna 1, con Días/
        # Vigencia/3 botones) en vez de a `alto_natural_grilla()` (el
        # alto natural de la grilla sola): pedido explícito de la
        # clienta al sacar la línea divisoria y las dos etiquetas de
        # resumen del pie de la columna 1 ("que la columna termine a la
        # misma altura que la primer columna"). Mismo mecanismo que
        # `_alto_referencia_aisladas` en Reservas aisladas — `alto` tapa
        # TODO este widget (`self.grilla`, panel de Filtros + grilla),
        # así que el panel de Filtros (incluida la leyenda compacta) deja
        # de quedar apretado contra el tope más chico de la grilla sola
        # y pasa a tener el mismo alto de sobra que la columna 1 (ver
        # `limitar_alto_grilla`). Vuelve a recalcularse en `showEvent`
        # (mismo motivo que `_scroll_superior` más abajo: el `sizeHint()`
        # de acá, antes del primer show, no siempre coincide con el real).
        self._alto_referencia_regulares = panel_form.minimumSizeHint().height()
        # Ver `_presupuesto_columna_grilla` — acá, en plena construcción,
        # la grilla todavía no tiene datos reales cargados (`reservar_
        # alto_scroll_horizontal()`/`activar_filas_y_columnas_fijas()`
        # recién se llaman unas líneas más abajo), así que el agregado por
        # scroll horizontal nunca aplica en este primer llamado puntual —
        # queda igual al valor de siempre; se usa el mismo helper que
        # `showEvent` solo para no duplicar la cuenta en un tercer lugar.
        self.grilla.limitar_alto_grilla(self._presupuesto_columna_grilla())
        # Pedido explícito de la clienta, extendido desde Oferta de
        # consultorios a toda pantalla con esta grilla: Tipo de bloque/
        # Horario y las filas de encabezado quedan siempre visibles al
        # escrolear — solo se escrolea el bloque de datos.
        self.grilla.activar_filas_y_columnas_fijas()
        # Pedido explícito de la clienta, extendido a todo el sistema: sin
        # esto, cuando la grilla necesita scroll horizontal (muchos
        # consultorios), la barra se come alto del viewport sin que el
        # tope mínimo lo contemple — tapaba la última fila y podía
        # disparar un scroll vertical de más, innecesario.
        self.grilla.reservar_alto_scroll_horizontal()
        # Cadena de foco propia del panel de Filtros de la grilla (pedido
        # de la clienta: "el Tab se salta el filtro de Día de la semana
        # entre Unidad y Profesional") — este panel nunca tuvo una cadena
        # explícita, dependía del orden nativo de Tab de Qt, que `agrupar_
        # dias_en_pares()` termina rompiendo. Cadena propia, separada de
        # `self._foco` (el formulario de alta de la izquierda): son dos
        # columnas con propósitos distintos (una carga la reserva, la
        # otra solo filtra la grilla de referencia), sin que la una
        # dependa del orden de Tab de la otra.
        self._foco_filtros_grilla = instalar_enter_avanza_foco(
            self.grilla.widgets_filtro_para_foco(), parent=self.grilla,
        )
        layout_grupo_grilla.addWidget(self.grilla)
        # `limitar_alto_grilla` le pone un tope de alto a `self.grilla` —
        # sin este spacer, cuando el splitter le da a `grupo_grilla` más
        # alto del que ese tope permite usar, Qt centra `self.grilla`
        # dentro del sobrante en vez de dejarlo pegado arriba (mismo
        # mecanismo que el `addStretch()` de `GrillaOperativaWidget.
        # _armar_ui`, acá un nivel más afuera).
        layout_grupo_grilla.addStretch()
        splitter_superior.addWidget(grupo_grilla)

        splitter_superior.setStretchFactor(0, 0)
        splitter_superior.setStretchFactor(1, 1)
        layout.addWidget(splitter_superior)

        hoy = fecha_actual(self.conn)
        # Pedido explícito de la clienta: "cuando asigno una reserva
        # regular que por defecto me ponga el primer día del mes" — en
        # vez del día de hoy, que no tiene ningún significado especial
        # para cuándo arranca a correr una reserva nueva.
        self.campo_vigencia_inicio.setDate(QDate(hoy.year, hoy.month, 1))

        scroll.setWidget(contenido)
        # Pedido explícito de la clienta ("ampliá el tamaño de la tabla,
        # subiéndola arriba al límite de cuando termina el cuadro de
        # Detalle... y que llegue lo más abajo posible dentro de la
        # pantalla que se visualiza — solo tocá la tabla, nada del
        # resto"): antes `scroll` tenía `stretch=1` (se llevaba TODO el
        # alto sobrante de la ventana, quedando más alto que lo que su
        # propio contenido necesita — 585px contra un mínimo real de
        # 569px, medido con `contenido.minimumSizeHint()`) mientras la
        # tabla de abajo quedaba con un alto fijo de 3 filas nomás, sin
        # importar cuánta ventana sobrara debajo. Se invierte quién se
        # queda con el sobrante: `scroll` pasa a un alto FIJO, igual a lo
        # que su contenido realmente necesita (sin dejarle nada de más,
        # así el contenido de arriba — formulario, grilla, botones,
        # Detalle — no se mueve ni un pixel, "nada del resto"), y el
        # sobrante que eso libera se lo lleva la tabla de abajo (`stretch
        # =1` en `panel_tabla`, ver más abajo) — la tabla crece hasta
        # pegarse contra el borde de Detalle arriba y contra el borde de
        # la ventana abajo. Ya no hace falta ningún espaciador que
        # compense nada (`_ALTO_TITULO_PANEL_TABLA_REGULARES` deja de
        # usarse acá): no hay más hueco muerto que esconder, todo el
        # sobrante pasa a ser tabla de verdad.
        scroll.setFixedHeight(contenido.minimumSizeHint().height())
        # Guardados aparte: el `sizeHint()` calculado ACÁ (antes de que la
        # pantalla se muestre de verdad) no siempre coincide con el que
        # da el mismo widget una vez mostrado (mismo tipo de imprecisión
        # ya documentado en Aisladas para `alto_natural_grilla()` — el
        # offscreen platform de Qt no soporta `propagateSizeHints`) —
        # `showEvent` vuelve a fijar el alto con el valor ya asentado.
        self._scroll_superior = scroll
        self._contenido_superior = contenido
        layout_externo.addWidget(scroll)

        # Sin título (pedido de la clienta: "eliminá el título 'Horarios
        # reservados' así la tabla puede situarse un poco más arriba") —
        # el `QGroupBox` sigue existiendo (borde propio, `panelSolapa`),
        # solo pierde el título, mismo criterio que `grupo_grilla` de
        # arriba, que ya no tiene título desde una ronda anterior.
        panel_tabla = QGroupBox()
        panel_tabla.setObjectName("panelSolapa")
        layout_tabla = QVBoxLayout(panel_tabla)
        # Pedido explícito de la clienta ("las tablas tienen un espacio en
        # blanco arriba... más pegado al contenido que está arriba"): sin
        # margen superior, la tabla arranca pegada al borde de arriba del
        # cuadro en vez de dejar el margen default de Qt (9px) como hueco
        # en blanco antes del encabezado — el margen izquierdo/derecho/
        # inferior se queda igual, para no pegar el resto del contenido a
        # los otros tres bordes.
        layout_tabla.setContentsMargins(9, 0, 9, 9)
        # Pedido explícito de la clienta: "Las reservas finalizadas
        # correspondientes al mes anterior o mas atras no las quiero
        # tener a la vista en la tabla... Lo que no interviene en el
        # mes en curso o períodos posteriores no me es relevante" —
        # filtro de VISUALIZACIÓN nomás (mismo criterio ya usado en
        # Reservas aisladas, "Ver reservas anteriores"): nunca se
        # borran de la base (las reservas finalizadas siguen pudiendo
        # hacer falta para revisar un historial puntual), desactivado
        # por defecto. F5 lo resetea a desactivado.
        #
        # Pedido explícito de la clienta, ronda de unificación del check
        # en todas las pantallas con grilla: la etiqueta pasa a "Ver
        # reservas anteriores (historial completo)" en TODAS (acá,
        # Vacaciones, Licencias, Ausencias, Reservas aisladas y
        # extraordinarias) — el criterio y la posición de ESTA pantalla
        # (mes en curso o posteriores por defecto, a la derecha de
        # "Visualización") siguen igual, es la referencia que las demás
        # copian.
        self.check_ver_historial = QCheckBox("Ver reservas anteriores (historial completo)")
        self.check_ver_historial.stateChanged.connect(self.actualizar)
        # Pedido explícito de la clienta en una ronda posterior: "El
        # check de ver historial completo ponelo a la derecha del
        # cuadro de visualización arriba de la grilla, para que la
        # tabla suba bien arriba pegada a los botones y a la referencia
        # de colores como estaba antes de la incorporación de este
        # check" — en vez de su propia fila acá arriba de `self.tabla`
        # (que la empujaba hacia abajo), se suma a la fila "Período/
        # Visualización" de `self.grilla` (`agregar_widget_fila_
        # controles`, nuevo en `GrillaOperativaWidget`), a la derecha
        # del combo "Visualización".
        self.grilla.agregar_widget_fila_controles(self.check_ver_historial)
        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(9)
        self.tabla.setHorizontalHeaderLabels(
            [
                # "Consultorio" pasa a "Consul" (pedido explícito de la
                # clienta, mismo criterio ya aplicado en Reservas
                # aisladas) — ver `_ajustar_columnas_regulares` para el
                # recorte de ancho que además se le aplica a esta
                # columna.
                "Profesional", "Localidad", "Edificio", "Unidad", "Consul", "Día", "Horario",
                "Vigencia desde", "Vigencia hasta",
            ]
        )
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        # Antes `setFixedHeight` a 3 filas justas — pasa a `setMinimumHeight`
        # (mismo cálculo de `_alto_para_filas`, ahora como piso en vez de
        # techo) para que la tabla pueda crecer con `panel_tabla` sin dejar
        # de mostrar al menos esas 3 filas en una ventana chica. Sigue
        # siendo scrolleable sola si hay más filas de las que entran en el
        # alto que le toque, sea cual sea ese alto.
        self.tabla.setMinimumHeight(_alto_para_filas(self.tabla, _FILAS_VISIBLES_TABLA_INFERIOR_REGULARES))
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        instalar_eliminar_con_tecla(self.tabla, self._eliminar_seleccionada)
        self.tabla.itemSelectionChanged.connect(self._actualizar_botones)
        layout_tabla.addWidget(self.tabla, stretch=1)
        layout_externo.addWidget(panel_tabla, stretch=1)

        self._cargar_edificios()
        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_profesional, self.combo_localidad, self.combo_edificio, self.combo_unidad,
                self.combo_consultorio, *(self._checks_dia[dia] for dia in _DIAS_RESERVA),
                self.spin_desde, self.spin_hasta,
                self.campo_vigencia_inicio, self.campo_vigencia_fin, boton_crear,
                self.boton_modificar, self.boton_eliminar,
            ],
            parent=self,
        )
        self._actualizar_botones()

    def actualizar(self) -> None:
        """Filtro de profesional y filtro de historial son independientes
        entre sí: el primero recorta a un profesional puntual (o
        "Todos"), el segundo (`check_ver_historial`, pedido explícito de
        la clienta: "lo que no interviene en el mes en curso o períodos
        posteriores no me es relevante") oculta, desactivado por
        defecto, cualquier reserva ya finalizada antes del mes en curso
        — tildado, muestra el historial completo (antes el único
        comportamiento posible con un profesional elegido). Orden por
        defecto: categoría del profesional (B, R, E, en ese orden fijo —
        no alfabético), número de profesional, día de la semana y hora
        de inicio del bloque — overridable haciendo click en el título
        de una columna (ver `OrdenTabla`)."""
        id_profesional_filtro = self.combo_profesional.currentData()
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        todas = obtener_repositorio(self.conn, "ReservaRegular").listar()
        if id_profesional_filtro is not None:
            todas = [r for r in todas if r["IdProfesional"] == id_profesional_filtro]
        if self.check_ver_historial.isChecked():
            filtradas = todas
        else:
            hoy = fecha_actual(self.conn)
            primer_dia = primer_dia_mes(hoy.year, hoy.month).isoformat()
            filtradas = [r for r in todas if not r["VigenciaFin"] or r["VigenciaFin"] >= primer_dia]

        filas: list[tuple[sqlite3.Row, sqlite3.Row | None, sqlite3.Row | None]] = []
        for r in filtradas:
            profesional = repo_profesional.obtener(r["IdProfesional"])
            consultorio = self.conn.execute(
                "SELECT c.NumeroConsultorio, u.Departamento, e.Nombre AS NombreEdificio, "
                "loc.Localidad AS DomicilioLocalidad "
                "FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
                "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad "
                "WHERE c.IdConsultorio = ?",
                (r["IdConsultorio"],),
            ).fetchone()
            filas.append((r, profesional, consultorio))
        filas.sort(key=lambda t: (
            _ORDEN_CATEGORIA_REGULAR.get(t[1]["CategoriaProfesional"], 99) if t[1] else 99,
            _numero_codigo(t[1]["IdCodigo"] if t[1] else None),
            DIAS_SEMANA.index(t[0]["DiaSemana"]),
            t[0]["HoraInicio"],
        ))
        if self._orden.columna is not None:
            filas.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        self._reservas = [t[0] for t in filas]

        self.tabla.setRowCount(len(filas))
        for fila_idx, (r, profesional, consultorio) in enumerate(filas):
            self.tabla.setItem(fila_idx, 0, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            self.tabla.setItem(
                fila_idx, 1,
                QTableWidgetItem((consultorio["DomicilioLocalidad"] or "(Sin localidad)") if consultorio else "?"),
            )
            self.tabla.setItem(fila_idx, 2, QTableWidgetItem(consultorio["NombreEdificio"] if consultorio else "?"))
            # Centrado (pedido explícito de la clienta, mismo criterio ya
            # aplicado en Reservas aisladas) — código corto, a diferencia
            # de Localidad/Edificio (texto largo, a la izquierda).
            self.tabla.setItem(
                fila_idx, 3, item_centrado(consultorio["Departamento"] if consultorio else "?"),
            )
            self.tabla.setItem(
                fila_idx, 4, item_centrado(str(consultorio["NumeroConsultorio"]) if consultorio else "?"),
            )
            self.tabla.setItem(fila_idx, 5, QTableWidgetItem(r["DiaSemana"]))
            # "hs" al final, alineado a la derecha (ej. "9:00 a
            # 10:00hs") — mismo pedido puntual ya aplicado en Aisladas.
            self.tabla.setItem(fila_idx, 6, item_numero(_fmt_horario(r["HoraInicio"], r["HoraFin"]) + "hs"))
            # "ddd dd-MM-yyyy" (ej. "mar 15-10-2026"), alineado a la
            # derecha — mismo formato y alineación ya usados en la
            # columna "Fecha" de Aisladas (`_fmt_fecha_dia_abrev`); el
            # orden por click en el encabezado sigue ordenando por el
            # AAAA-MM-DD real (`_clave_orden`), no por este texto.
            self.tabla.setItem(fila_idx, 7, item_numero(_fmt_fecha_dia_abrev(r["VigenciaInicio"])))
            self.tabla.setItem(fila_idx, 8, item_numero(_fmt_fecha_dia_abrev(r["VigenciaFin"])))
        _ajustar_columnas_regulares(self.tabla)
        self._sincronizar_grilla()
        self._actualizar_botones()

    @staticmethod
    def _clave_orden(columna: int):
        claves = {
            0: lambda t: clave_orden_codigo(_texto_profesional(t[1])) if t[1] else ("", -1, ""),
            1: lambda t: (t[2]["DomicilioLocalidad"] or "") if t[2] else "",
            2: lambda t: (t[2]["NombreEdificio"] or "") if t[2] else "",
            3: lambda t: (t[2]["Departamento"] or "") if t[2] else "",
            4: lambda t: (t[2]["NumeroConsultorio"] if t[2] else 0),
            5: lambda t: DIAS_SEMANA.index(t[0]["DiaSemana"]),
            6: lambda t: t[0]["HoraInicio"],
            7: lambda t: t[0]["VigenciaInicio"] or "",
            8: lambda t: t[0]["VigenciaFin"] or "",
        }
        return claves[columna]

    def _cargar_edificios(self) -> None:
        """Localidad/Edificio fuerzan una elección explícita cuando hay
        más de una opción — "Seleccionar…" habilitado, en vez de quedarse
        en la primera opción sin que el operador la haya elegido a
        propósito."""
        localidad = self.combo_localidad.currentData()
        self.combo_edificio.blockSignals(True)
        self.combo_edificio.clear()
        if localidad is _SIN_ELEGIR:
            self.combo_edificio.blockSignals(False)
            self.combo_edificio.setEnabled(False)
            self._cargar_unidades()
            return
        opciones_edificio = _opciones_edificio(self.conn, localidad)
        if len(opciones_edificio) > 1:
            self.combo_edificio.addItem("Seleccionar…", None)
        for id_, nombre in opciones_edificio:
            self.combo_edificio.addItem(nombre, id_)
        self.combo_edificio.blockSignals(False)
        self.combo_edificio.setEnabled(len(opciones_edificio) > 1)
        self._cargar_unidades()

    def _cargar_unidades(self) -> None:
        _recargar_unidades(self.conn, self.combo_edificio, self.combo_unidad)
        self._cargar_consultorios()

    def _cargar_consultorios(self) -> None:
        _recargar_consultorios(self.conn, self.combo_unidad, self.combo_consultorio)
        self._sincronizar_grilla()

    def _seleccionar_ubicacion(self, id_consultorio: int) -> None:
        fila = self.conn.execute(
            "SELECT e.IdLocalidad, u.IdEdificio, c.IdUnidad FROM Consultorio c "
            "JOIN Unidad u ON u.IdUnidad = c.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
            "WHERE c.IdConsultorio = ?", (id_consultorio,),
        ).fetchone()
        if fila is None:
            return
        indice_localidad = self.combo_localidad.findData(fila["IdLocalidad"])
        if indice_localidad >= 0:
            self.combo_localidad.setCurrentIndex(indice_localidad)
        indice_edificio = self.combo_edificio.findData(fila["IdEdificio"])
        if indice_edificio >= 0:
            self.combo_edificio.setCurrentIndex(indice_edificio)
        indice_unidad = self.combo_unidad.findData(fila["IdUnidad"])
        if indice_unidad >= 0:
            self.combo_unidad.setCurrentIndex(indice_unidad)
        indice_consultorio = self.combo_consultorio.findData(id_consultorio)
        if indice_consultorio >= 0:
            self.combo_consultorio.setCurrentIndex(indice_consultorio)

    def _sincronizar_grilla(self) -> None:
        """Con un profesional elegido, la vista previa muestra su horario
        regular — acotada a las unidades (con todos sus consultorios) y a
        los días en los que ya tiene algo reservado (vacía para uno nuevo,
        sin nada reservado todavía), con su propia reserva pintada de
        azul. Con "Todos los profesionales" no tiene sentido acotar a
        nada — se saca cualquier filtro y queda la grilla completa (todas
        las localidades/edificios/unidades/consultorios), con los mismos
        criterios de colores que la pantalla de Grilla operativa. Se
        vuelve a calcular también en cada refresco de la tabla (después
        de cada alta/baja), así queda siempre al día de lo que el
        profesional ya tiene reservado antes de seguir cargando."""
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            self.grilla.filtrar_por_unidades(None)
            self.grilla.filtrar_por_dias(None)
            self.grilla.filtrar_por_pares_unidad_dia(None)
            self.grilla.filtrar_por_profesional(None)
        else:
            pares = pares_dia_unidad_con_reserva_vigente(self.conn, id_profesional)
            ids_unidad = sorted({u for _, u in pares})
            dias = sorted({d for d, _ in pares}, key=DIAS_SEMANA.index)
            self.grilla.filtrar_por_unidades(ids_unidad)
            self.grilla.filtrar_por_dias(dias)
            self.grilla.filtrar_por_pares_unidad_dia(pares)
            self.grilla.filtrar_por_profesional(id_profesional)

    def _resetear_formulario(self) -> None:
        """Después de crear una reserva, deja el resto del formulario
        listo para cargar otra — PERO sin tocar "Profesional" (punto
        #9.1.9, pedido explícito de la clienta: "queda cargado el
        nombre del profesional en el selector, solo cambia si se
        abandona el foco de la solapa") — ese reset vive aparte, en
        `reiniciar()`, que es lo que corre al reingresar a la solapa."""
        if self.combo_localidad.count():
            self.combo_localidad.setCurrentIndex(0)
        self._cargar_edificios()
        for dia, check in self._checks_dia.items():
            check.setChecked(dia == "Lunes")
        self.spin_desde.setValue(9)
        self.spin_hasta.setValue(10)
        hoy = fecha_actual(self.conn)
        self.campo_vigencia_inicio.setDate(QDate(hoy.year, hoy.month, 1))
        self.campo_vigencia_fin.setDate(_FECHA_SIN_DATO)
        self.combo_profesional.setFocus()

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta: cambiar la categoría de un
        profesional (ej. de X a R) en la pantalla de Profesionales no lo
        hacía aparecer en este combo hasta cerrar y volver a abrir el
        sistema — `combo_profesional` se armaba una sola vez en
        `_armar_ui` y nunca se volvía a poblar. Se reconstruye desde
        cero (no solo se resetea el índice) cada vez que corresponde
        refrescarlo, para que una categoría cambiada en caliente ya
        aparezca sin reiniciar nada."""
        self.combo_profesional.blockSignals(True)
        self.combo_profesional.clear()
        self.combo_profesional.addItem("Todos los profesionales", None)
        for id_, etiqueta in _opciones_profesional(self.conn, _CATEGORIAS_REGULARES):
            self.combo_profesional.addItem(etiqueta, id_)
        self.combo_profesional.blockSignals(False)

    def reiniciar(self) -> None:
        """Punto #1.4: reset completo de filtros al reingresar a la
        solapa (incluido "Profesional", a diferencia de `_resetear_
        formulario`) + foco en el primer control — ver el comentario de
        esa función para por qué están separadas. Se llama desde
        `showEvent` y desde F3 ("Reiniciar solapa"); de paso, reconstruye
        `combo_profesional` (`_cargar_combo_profesional`) para que un
        cambio de categoría reciente ya se vea sin reiniciar el sistema.

        Pedido explícito de la clienta: si el combo "Visualización" de
        la grilla se tocó (ver `combo_modo.setEnabled(True)`, ronda
        anterior), F5 lo vuelve a "Reservas regulares" — el default
        propio de ESTA solapa — igual que cualquier otro filtro de la
        pantalla."""
        self._orden.reiniciar()
        self._cargar_combo_profesional()
        self.combo_profesional.setCurrentIndex(0)
        self.check_ver_historial.setChecked(False)
        self._resetear_formulario()
        self.grilla.combo_modo.setCurrentIndex(self.grilla.combo_modo.findData("regular"))
        self.actualizar()

    def _dias_seleccionados(self) -> list[str]:
        return [dia for dia, check in self._checks_dia.items() if check.isChecked()]

    def precargar_desde_pedido(self, *, id_profesional: int, grupos: list[GrupoCobertura]) -> None:
        """#22: Lista de espera llama esto desde "Confirmar reserva" —
        carga la primera `GrupoCobertura` de `grupos` en el formulario y
        deja el resto en cola. Cada "Crear reserva regular" exitoso avanza
        solo a la parte siguiente (ver `_crear`), sin que el operador
        tenga que volver a Lista de espera entre una parte y la otra."""
        if not grupos:
            return
        self._cola_precarga_pedido = list(grupos[1:])
        self._cargar_grupo_cobertura(id_profesional, grupos[0])

    def _cargar_grupo_cobertura(self, id_profesional: int, grupo: GrupoCobertura) -> None:
        indice_profesional = self.combo_profesional.findData(id_profesional)
        if indice_profesional >= 0:
            self.combo_profesional.setCurrentIndex(indice_profesional)
        self._seleccionar_ubicacion(grupo.id_consultorio)
        for dia, check in self._checks_dia.items():
            check.setChecked(dia in grupo.dias)
        self.spin_desde.setValue(grupo.hora_inicio)
        self.spin_hasta.setValue(grupo.hora_fin)
        hoy = fecha_actual(self.conn)
        self.campo_vigencia_inicio.setDate(QDate(hoy.year, hoy.month, hoy.day))
        self.campo_vigencia_fin.setDate(_FECHA_SIN_DATO)
        self._sincronizar_grilla()
        self.combo_profesional.setFocus()

    def _crear(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            QMessageBox.warning(self, "Crear reserva regular", "Elegí un profesional.")
            return
        id_consultorio = self.combo_consultorio.currentData()
        if id_consultorio is None:
            QMessageBox.warning(self, "Crear reserva regular", "Elegí localidad, edificio, unidad y consultorio.")
            return
        dias = self._dias_seleccionados()
        if not dias:
            QMessageBox.warning(self, "Crear reserva regular", "Elegí al menos un día.")
            return
        # Pedido explícito de la clienta: chequear una sola vez por carga
        # (no una vez por día elegido) si al profesional le falta alguna
        # llave para entrar al lugar de la reserva y/o una placa en la
        # unidad — un solo cartel combinado, ver `_confirmar_llave_o_
        # placa_faltante`.
        faltantes = llaves_faltantes_para_reserva(
            self.conn, id_profesional=id_profesional, id_consultorio=id_consultorio,
        ) + placa_faltante_para_reserva(self.conn, id_profesional=id_profesional, id_consultorio=id_consultorio)
        if faltantes and not _confirmar_llave_o_placa_faltante(self, faltantes):
            return
        # Pedido explícito de la clienta ("EN GENERAL"): antes de crear
        # cualquier reserva, una vista previa de los datos con Confirmar/
        # Cancelar — si cancela, no se toca nada del formulario (ver
        # `confirmar_datos_antes_de_crear`).
        vigencia_fin_texto = (
            "sin fecha de fin" if self.campo_vigencia_fin.date() == _FECHA_SIN_DATO
            else self.campo_vigencia_fin.date().toString("dd-MM-yyyy")
        )
        if not confirmar_datos_antes_de_crear(self, "Crear reserva regular", [
            f"Profesional: {self.combo_profesional.currentText()}",
            f"Ubicación: {self.combo_localidad.currentText()} - {self.combo_edificio.currentText()} - "
            f"{self.combo_unidad.currentText()} - {self.combo_consultorio.currentText()}",
            f"Días: {', '.join(dias)}",
            f"Horario: {_fmt_hora(self.spin_desde.value())} a {_fmt_hora(self.spin_hasta.value())}",
            f"Vigencia: desde {self.campo_vigencia_inicio.date().toString('dd-MM-yyyy')} hasta {vigencia_fin_texto}",
        ]):
            return
        periodo = periodo_actual(self.conn)
        # Bug real reportado por la clienta: sumar un horario NUEVO con
        # Vigencia desde el mes que viene (una "incorporación" para el
        # próximo período, no un cambio de este mes) regeneraba y
        # marcaba "no enviada" la liquidación del período EN CURSO sin
        # que cambiara un centavo — a diferencia de `_modificar_
        # seleccionada` (ver `_afecta_economicamente_el_periodo_actual`),
        # `_crear` nunca tuvo este guard. Capturado ANTES de crear,
        # mismo criterio exacto que esa otra función.
        total_antes = _total_liquidacion_del_periodo(self.conn, id_profesional, periodo)
        advertencias_totales: list[str] = []
        algun_dia_creado = False
        for dia in dias:
            creado, advertencias = self._crear_un_dia(dia)
            if creado:
                algun_dia_creado = True
                advertencias_totales.extend(f"{dia}: {a}" for a in advertencias)
        if not algun_dia_creado:
            return
        if advertencias_totales:
            QMessageBox.information(self, "Reserva creada", "Reserva creada con avisos:\n" + "\n".join(advertencias_totales))
        else:
            # Punto #9.1.9: alerta final de éxito.
            QMessageBox.information(self, "Reserva creada", "Reserva cargada con éxito.")
        if _afecta_economicamente_el_periodo_actual(self.conn, id_profesional, periodo, total_antes):
            regenerar_si_corresponde(self.conn, id_profesional=id_profesional, periodo=periodo)
        self.conn.commit()
        self.actualizar()
        if self._cola_precarga_pedido:
            # #22: todavía falta cubrir otra parte del mismo pedido — se
            # precarga sola, sin volver a Lista de espera. El pedido recién
            # se marca Resuelto (más abajo) cuando no queda ninguna parte
            # pendiente, para no cerrarlo a mitad de camino.
            siguiente = self._cola_precarga_pedido.pop(0)
            self._cargar_grupo_cobertura(id_profesional, siguiente)
            return
        self._resolver_lista_espera_si_corresponde(id_profesional)
        self._resetear_formulario()
        self._sincronizar_grilla()

    def _crear_un_dia(self, dia_semana: str) -> tuple[bool, list[str]]:
        datos = dict(
            id_profesional=self.combo_profesional.currentData(),
            id_consultorio=self.combo_consultorio.currentData(),
            dia_semana=dia_semana,
            hora_inicio=self.spin_desde.value(),
            hora_fin=self.spin_hasta.value(),
            vigencia_inicio=self.campo_vigencia_inicio.date().toPython().isoformat(),
            vigencia_fin=(
                None if self.campo_vigencia_fin.date() == _FECHA_SIN_DATO
                else self.campo_vigencia_fin.date().toPython().isoformat()
            ),
        )
        try:
            _id, advertencias = crear_reserva_regular(self.conn, **datos)
        except ConflictoBloqueanteError as error:
            # Pedido explícito de la clienta ("lo más sagrado de este
            # sistema"): una superposición de horarios YA NO ofrece
            # crear la reserva de todos modos — alerta bloqueante con el
            # detalle exacto (nombres, días, horarios y consultorios,
            # armado en `Conflicto.mensaje`) e interrumpe el proceso,
            # sin ninguna forma de sortearla.
            QMessageBox.warning(self, "Conflicto de horarios", f"{dia_semana}: {error}")
            return False, []
        except ValueError as error:
            QMessageBox.warning(self, "Crear reserva regular", f"{dia_semana}: {error}")
            return False, []
        self.conn.commit()
        return True, advertencias

    def _resolver_lista_espera_si_corresponde(self, id_profesional: int) -> None:
        """DC-10 §2.2 paso 5: confirmar la reserva regular en F16 cierra
        solo, sin preguntar, el pedido de Lista de espera que la originó —
        pedido explícito de la clienta, reemplazando la confirmación Sí/No
        que tenía antes. Con un solo pedido Activo del profesional alcanza
        para resolverlo; con más de uno queda a criterio manual (no hay
        forma de saber cuál de todos se acaba de cubrir)."""
        pedidos = obtener_repositorio(self.conn, "ListaEspera").listar(
            IdProfesional=id_profesional, Estado="Activo",
        )
        if len(pedidos) != 1:
            return
        marcar_resuelto(self.conn, pedidos[0]["IdPedido"])
        self.conn.commit()

    def _fila_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._reservas[filas[0].row()]

    def _actualizar_botones(self) -> None:
        """Punto #9.1.3 (SistemaDF v0.11.2026.10): "Modificar reserva"/
        "Eliminar reserva" quedan deshabilitados (grises, salteados por
        el Tab) sin ninguna fila en foco en la tabla."""
        hay_seleccion = self._fila_seleccionada() is not None
        self.boton_modificar.setEnabled(hay_seleccion)
        self.boton_eliminar.setEnabled(hay_seleccion)

    def _modificar_seleccionada(self) -> None:
        """Punto #9.1.4: "Modificar reserva" abre un cuadro de diálogo
        propio (`_DialogoModificarReservaRegular`) que edita la fila
        EXISTENTE — sin finalizarla ni precargar el formulario de alta
        — "si quiero modifico algo puntual y la reserva sigue corriendo
        con esa modificación". Desde el mismo diálogo se la puede
        "terminar" poniendo una Vigencia hasta real."""
        reserva = self._fila_seleccionada()
        if reserva is None:
            QMessageBox.warning(self, "Modificar reserva", "Elegí una fila de la tabla para modificar.")
            return
        dialogo = _DialogoModificarReservaRegular(self.conn, reserva, parent=self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        periodo = periodo_actual(self.conn)
        # Capturado ANTES de modificar (ver `_afecta_economicamente_el_
        # periodo_actual`): pedido de la clienta, "liberación con
        # finalización el último día del mes en curso" (poner Vigencia
        # hasta ahí) no tiene que regenerar nada si la reserva sigue
        # cubriendo igual todos los días de este período — solo cambia a
        # partir del mes siguiente.
        total_antes = _total_liquidacion_del_periodo(self.conn, reserva["IdProfesional"], periodo)
        try:
            advertencias = modificar_reserva_regular(
                self.conn, reserva["IdReservaRegular"], hora_inicio=dialogo.hora_inicio,
                hora_fin=dialogo.hora_fin, vigencia_inicio=dialogo.vigencia_inicio,
                vigencia_fin=dialogo.vigencia_fin,
            )
        except ConflictoBloqueanteError as error:
            # Pedido explícito de la clienta ("lo más sagrado de este
            # sistema"): alerta bloqueante con el detalle exacto, sin
            # ofrecer modificar la reserva de todos modos.
            QMessageBox.warning(self, "Conflicto de horarios", str(error))
            return
        except ValueError as error:
            QMessageBox.warning(self, "Modificar reserva", str(error))
            return
        if _afecta_economicamente_el_periodo_actual(self.conn, reserva["IdProfesional"], periodo, total_antes):
            regenerar_si_corresponde(self.conn, id_profesional=reserva["IdProfesional"], periodo=periodo)
        # Pedido explícito de la clienta: si el profesional ya tiene
        # vacaciones agendadas (ValorBonificado/etc. congelados contra
        # la reserva regular vigente al registrarlas), modificar esa
        # reserva después las deja desactualizadas — se recalculan
        # contra la reserva vigente a su propio período. Ronda
        # posterior ("todo lo que hoy por hoy congele un valor para el
        # futuro"): mismo criterio exacto para Licencias.
        recalcular_vacaciones_profesional(self.conn, reserva["IdProfesional"])
        recalcular_licencias_profesional(self.conn, reserva["IdProfesional"])
        self.conn.commit()
        if advertencias:
            QMessageBox.information(
                self, "Reserva modificada", "Reserva modificada con avisos:\n" + "\n".join(advertencias),
            )
        else:
            QMessageBox.information(self, "Modificar reserva", "Reserva modificada con éxito.")
        self.actualizar()

    def _eliminar_seleccionada(self) -> None:
        """Punto #9.1.6: "Finalizar reserva a fin de mes" pasa a
        "Eliminar reserva" — con una fila seleccionada, borra esa
        reserva (alerta mediante) y la saca de la tabla directamente, en
        vez de solo ponerle fecha de fin."""
        reserva = self._fila_seleccionada()
        if reserva is None:
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(reserva["IdProfesional"])
        nombre_profesional = _texto_profesional(profesional) if profesional else "?"
        confirmacion = QMessageBox.question(
            self, "Eliminar reserva",
            f"¿Eliminar la reserva regular de {nombre_profesional} los {reserva['DiaSemana']} de "
            f"{_fmt_horario(reserva['HoraInicio'], reserva['HoraFin'])}?",
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return
        periodo = periodo_actual(self.conn)
        # Mismo guard que `_crear`/`_modificar_seleccionada` (bug real
        # reportado por la clienta): eliminar una reserva cuya Vigencia
        # todavía no alcanzó el mes en curso (ej. una incorporación para
        # el mes que viene, dada de baja antes de que empiece a correr)
        # no tiene que regenerar/marcar "no enviada" la liquidación de
        # ESTE período si su total no cambia. Capturado ANTES de borrar.
        total_antes = _total_liquidacion_del_periodo(self.conn, reserva["IdProfesional"], periodo)
        try:
            eliminar_reserva_regular(self.conn, reserva["IdReservaRegular"])
        except ValueError as error:
            QMessageBox.warning(self, "Eliminar reserva", str(error))
            return
        # Punto #9.1.9: cualquiera de los tres botones (Crear/Modificar/
        # Eliminar) que toque el período en curso regenera y marca no
        # enviada la liquidación del profesional afectado.
        if _afecta_economicamente_el_periodo_actual(self.conn, reserva["IdProfesional"], periodo, total_antes):
            regenerar_si_corresponde(self.conn, id_profesional=reserva["IdProfesional"], periodo=periodo)
        self.conn.commit()
        QMessageBox.information(self, "Eliminar reserva", "Reserva eliminada con éxito.")
        self.actualizar()
        self.combo_profesional.setFocus()


class _DialogoModificarReservaAislada(QDialog):
    """Homólogo de `_DialogoModificarReservaRegular` para Reservas
    aisladas/extraordinarias (pedido explícito de la clienta, "que los
    botones 'Modificar reserva'/'Cancelar reserva' se comporten de la
    misma manera que los homólogos de Regulares, #9.1.4 y #9.1.6"):
    edita la fila EXISTENTE (horario, y recargo o ítem/monto según el
    tipo) en vez de cancelarla y precargar el formulario de alta.
    Profesional/Ubicación/Fecha quedan de solo lectura — cambiarlos es,
    en los hechos, dar de alta una reserva distinta."""

    def __init__(self, conn: sqlite3.Connection, reserva: sqlite3.Row, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Modificar reserva")
        self._es_extraordinaria = bool(reserva["EsExtraordinaria"])
        layout = QVBoxLayout(self)

        profesional = obtener_repositorio(conn, "Profesional").obtener(reserva["IdProfesional"])
        consultorio = conn.execute(
            "SELECT c.NumeroConsultorio, u.Departamento, e.Nombre AS NombreEdificio, "
            "loc.Localidad AS DomicilioLocalidad "
            "FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
            "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad "
            "WHERE c.IdConsultorio = ?",
            (reserva["IdConsultorio"],),
        ).fetchone()
        layout.addWidget(QLabel(f"Profesional: {_texto_profesional(profesional) if profesional else '?'}"))
        if consultorio is not None:
            layout.addWidget(QLabel(
                f"Ubicación: {consultorio['DomicilioLocalidad'] or '(Sin localidad)'} - "
                f"{consultorio['NombreEdificio']} - {consultorio['Departamento']} - "
                f"Consultorio {consultorio['NumeroConsultorio']}"
            ))
        layout.addWidget(QLabel(f"Fecha: {_fmt_fecha(reserva['Fecha'])}"))

        fila_horario = QHBoxLayout()
        self.spin_desde = _SpinHorario()
        self.spin_desde.setRange(0, 23)
        self.spin_desde.setSingleStep(0.5)
        self.spin_desde.setValue(reserva["HoraInicio"])
        self.spin_hasta = _SpinHorario()
        self.spin_hasta.setRange(0.5, 24)
        self.spin_hasta.setSingleStep(0.5)
        self.spin_hasta.setValue(reserva["HoraFin"])
        fila_horario.addWidget(QLabel("Desde"))
        fila_horario.addWidget(self.spin_desde)
        fila_horario.addWidget(QLabel("Hasta"))
        fila_horario.addWidget(self.spin_hasta)
        layout.addLayout(fila_horario)

        widgets_foco = [self.spin_desde, self.spin_hasta]

        self.casilla_recargo: QCheckBox | None = None
        self.campo_item: QLineEdit | None = None
        self.campo_monto: _SpinMonto | None = None
        if self._es_extraordinaria:
            layout.addWidget(QLabel("Ítem a cargar"))
            self.campo_item = QLineEdit(reserva["ItemExtraordinario"] or "")
            layout.addWidget(self.campo_item)
            layout.addWidget(QLabel("Monto a cobrar"))
            self.campo_monto = _SpinMonto()
            self.campo_monto.setRange(0, 10_000_000)
            self.campo_monto.setValue(reserva["MontoExtraordinario"] or 0.0)
            layout.addWidget(self.campo_monto)
            widgets_foco += [self.campo_item, self.campo_monto]
        else:
            self.casilla_recargo = QCheckBox("Aplica recargo")
            self.casilla_recargo.setChecked(bool(reserva["AplicaRecargo"]))
            layout.addWidget(self.casilla_recargo)
            widgets_foco.append(self.casilla_recargo)

        fila_botones = QHBoxLayout()
        boton_guardar = QPushButton("Guardar cambios")
        boton_guardar.setObjectName("botonPrimario")
        boton_guardar.clicked.connect(self._confirmar)
        boton_cancelar = QPushButton("Cancelar")
        boton_cancelar.setObjectName("botonSecundario")
        boton_cancelar.clicked.connect(self.reject)
        fila_botones.addWidget(boton_guardar)
        fila_botones.addWidget(boton_cancelar)
        layout.addLayout(fila_botones)

        widgets_foco += [boton_guardar, boton_cancelar]
        self._foco = instalar_enter_avanza_foco(widgets_foco, parent=self)
        self.spin_desde.setFocus()

    def _confirmar(self) -> None:
        if self.spin_hasta.value() <= self.spin_desde.value():
            QMessageBox.warning(self, "Modificar reserva", "\"Hasta\" tiene que ser posterior a \"Desde\".")
            return
        if self._es_extraordinaria and not self.campo_item.text().strip():
            QMessageBox.warning(self, "Modificar reserva", "Cargá un ítem a cobrar.")
            return
        self.hora_inicio = self.spin_desde.value()
        self.hora_fin = self.spin_hasta.value()
        self.aplica_recargo = self.casilla_recargo.isChecked() if self.casilla_recargo else None
        self.item_extraordinario = self.campo_item.text().strip() if self.campo_item else None
        self.monto_extraordinario = self.campo_monto.value() if self.campo_monto else None
        self.accept()


class _PanelReservasAisladas(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._reservas: list[sqlite3.Row] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """Mismo motivo que en Reservas regulares: `setFocus()` durante la
        construcción no alcanza a "pegar" porque el QTabWidget contenedor
        todavía no está mostrado. De paso, vuelve a fijar el alto de
        `_scroll_superior` (ver esa misma solapa).

        A diferencia de Reservas regulares, este `showEvent` NO llama a
        `reiniciar()` — simplemente volver a esta solapa no tiene que
        perder el filtro de Profesional que el operador ya había
        elegido (comportamiento de siempre, sin tocar); `reiniciar()`
        es exclusivamente para F3 ("Reiniciar solapa"), que sí es un
        pedido explícito de empezar de cero. Sí repuebla `combo_
        profesional` (`_cargar_combo_profesional`, bug real — ver esa
        función) PRESERVANDO la selección vigente, a diferencia de
        Reservas regulares: acá no corresponde resetear a "Todos los
        profesionales" solo por repoblar la lista."""
        super().showEvent(event)
        self._cargar_combo_profesional()
        # `sizeHint()`, no `minimumSizeHint()` (a diferencia de Reservas
        # regulares, ver esa solapa): acá la columna 2 (Filtros) tiene
        # `QSizePolicy.Expanding` para estirarse hasta el pie de la
        # columna 1 (ver `_armar_ui`) — un widget `Expanding` puede
        # encogerse bastante más que su alto real, así que `minimum
        # SizeHint()` quedaba unos pixels por debajo de lo que el
        # contenido necesita de verdad, y el `QScrollArea` terminaba
        # mostrando una barra de scroll vertical de pocos pixels, sin
        # hacer falta — bug real, reproducido con un script de geometría
        # (`vscroll.maximum()` daba 41, no 0).
        self._scroll_superior.setFixedHeight(self._contenido_superior.sizeHint().height())
        # Mismo motivo: `_alto_referencia_aisladas` (alto de la columna 1,
        # tomado como referencia para las columnas 2/3/4 — ver `_armar_ui`)
        # puede quedar unos pixels desincronizado hasta este primer show
        # real, así que se vuelve a medir y a reaplicar los tres topes acá.
        self._alto_referencia_aisladas = self._panel_form_aisladas.sizeHint().height()
        self._panel_filtros_aisladas.setMaximumHeight(self._alto_referencia_aisladas)
        self._panel_col_detalle_aisladas.setMaximumHeight(self._alto_referencia_aisladas)
        self.grilla.limitar_alto_grilla(self._alto_referencia_aisladas)
        self._orden.reiniciar()
        self.actualizar()
        self.combo_profesional.setFocus()
        # `_distribuir_ancho_sobrante_aisladas` (dentro de `actualizar()`
        # -> `_ajustar_columnas_aisladas`) usa `self.tabla.width()`, que
        # recién refleja el ancho final de verdad una vez que Qt terminó
        # de resolver el layout de TODA la ventana — en este punto de
        # `showEvent` puede seguir desincronizado (mismo motivo que
        # `_alto_referencia_aisladas` más arriba, pero acá no alcanza con
        # volver a medir ya mismo: el ancho todavía no está resuelto ni
        # leyendo de nuevo). `QTimer.singleShot(0, ...)` lo vuelve a
        # correr apenas el loop de eventos procese el layout pendiente —
        # confirmado con un script de geometría: sin este reintento la
        # columna "Profesional" se quedaba en el piso de `_ANCHO_COL_
        # PROFESIONAL` en vez de repartirse el sobrante real.
        QTimer.singleShot(0, self._distribuir_ancho_sobrante_si_sigue_vivo)

    def _distribuir_ancho_sobrante_si_sigue_vivo(self) -> None:
        """Ver el `QTimer.singleShot` en `showEvent`: si la pantalla se
        cerró (o este panel se destruyó) antes de que el loop de eventos
        llegue a disparar el timer, `self.tabla` ya no existe del lado de
        C++ aunque el wrapper de Python siga vivo — tocar cualquiera de
        sus métodos revienta con "libshiboken: Internal C++ object...
        already deleted" (bug real, reproducido corriendo la suite
        completa). Mismo guard que `selector_profesional._Seleccionar
        TodoAlEnfocar`/`foco._EnterAvanzaFoco` para este mismo problema."""
        if shiboken6.isValid(self.tabla):
            _distribuir_ancho_sobrante_aisladas(self.tabla)

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta: un profesional recién
        creado (o con la categoría recién cambiada) no aparecía acá
        hasta reiniciar TODO el sistema — `combo_profesional` se
        armaba una sola vez en `_armar_ui` y nunca se volvía a poblar.
        Se llama desde `showEvent` (preservando la selección vigente,
        ver esa función — `repoblar_combo_profesional` lo hace por id)
        y desde `_armar_ui`, para no duplicar la carga inicial."""
        opciones = _opciones_profesional_con_categoria(self.conn, _CATEGORIAS_AISLADAS)
        self._categoria_por_profesional = {id_: categoria for id_, _etiqueta, categoria in opciones}
        repoblar_combo_profesional(
            self.combo_profesional,
            [(None, "Todos los profesionales")] + [(id_, etiqueta) for id_, etiqueta, _categoria in opciones],
        )

    def reiniciar(self) -> None:
        """F3 ("Reiniciar solapa"): mismo criterio que `_PanelReservas
        Regulares.reiniciar` — a diferencia de esa solapa, acá
        `_resetear_formulario` ya incluye "Profesional" (punto #9.1.9
        no aplica acá), así que alcanza con llamarla directo.
        "Ver reservas anteriores" vuelve a su valor inicial
        (desactivado) — mismo criterio que el resto de los filtros.
        Mismo pedido que en Reservas regulares (ver esa solapa): el
        combo "Visualización" de la grilla vuelve a "Reservas
        aisladas", el default propio de ESTA solapa."""
        self._orden.reiniciar()
        self._resetear_formulario()
        self.check_mostrar_todas.setChecked(False)
        self.grilla.combo_modo.setCurrentIndex(self.grilla.combo_modo.findData("aislada"))
        self.actualizar()
        self.combo_profesional.setFocus()

    def _armar_ui(self) -> None:
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        # Mismo motivo que Regulares: sin espaciado default de Qt entre
        # `scroll` y la tabla de abajo, para una separación mínima.
        layout_externo.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout = QVBoxLayout(contenido)
        # Sin margen propio (mismo motivo que en Reservas regulares): le
        # deja más alto disponible a esta columna antes de tener que
        # scrollear, espacio que acá se usa para mostrar más filas en la
        # tabla de abajo sin perder de vista "Detalle"/"% Descuento".
        layout.setContentsMargins(0, 0, 0, 0)
        # Rediseño a 4 columnas (pedido de la clienta, ver constantes
        # `_ANCHO_COLUMNA_AISLADAS`/`_ALTO_FILA_*_AISLADAS` más arriba en
        # el archivo): reemplaza el `QSplitter` de 2 paneles (formulario +
        # grilla con filtros embebidos) de antes.
        fila_columnas = QHBoxLayout()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        # Margen de arriba en `_ALTO_ETIQUETA_COLUMNAS_1_2_AISLADAS` (su
        # propia constante, no comparte valor con `_ALTO_TITULO_
        # COLUMNAS_REGULARES`, aunque esa terminó en el mismo píxel
        # final — ver el comentario de esa constante): pedido explícito
        # de la clienta, ronda siguiente sobre la pantalla ya en uso —
        # "Profesional" sube al mismo píxel que arranca "Referencias de
        # colores" (16px más arriba de donde había quedado la ronda
        # anterior). "Filtro de localidad" (columna 2, más abajo) sube
        # la misma cantidad, mismo valor.
        form.setContentsMargins(9, _ALTO_ETIQUETA_COLUMNAS_1_2_AISLADAS, 9, 0)
        self.combo_profesional = QComboBox()
        self.combo_profesional.setMinimumWidth(_ANCHO_COMBO_PROFESIONAL)
        self._categoria_por_profesional: dict[int, str] = {}
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self.actualizar)
        self.combo_profesional.currentIndexChanged.connect(self._al_cambiar_profesional)
        form.addWidget(QLabel("Profesional"))
        form.addWidget(self.combo_profesional)

        # "Período a imputar" (pedido de la clienta): siempre visible,
        # pero fijo en "Período actual" y deshabilitado para A/B (sin
        # liquidación mensual propia) — `_al_cambiar_profesional` lo
        # habilita y lo lleva a "Período siguiente" por defecto para R/E.
        self.etiqueta_periodo_imputar = QLabel("Período a imputar")
        self.combo_periodo_imputar = QComboBox()
        self.combo_periodo_imputar.addItem("Período actual (el de la fecha cargada)", "actual")
        self.combo_periodo_imputar.addItem("Período siguiente", "siguiente")
        # Estado inicial explícito: la primera selección de "Profesional"
        # (índice 0, "Todos los profesionales") dispara `currentIndexChanged`
        # ANTES de que este método termine de conectarlo a `_al_cambiar_
        # profesional` (Qt ya emite ese cambio al agregar el primer ítem al
        # combo, más arriba) — sin este default a mano, el combo quedaba
        # habilitado por default de Qt en vez de arrancar deshabilitado.
        self.combo_periodo_imputar.setEnabled(False)
        form.addWidget(self.etiqueta_periodo_imputar)
        form.addWidget(self.combo_periodo_imputar)

        self.combo_localidad = QComboBox()
        opciones_localidad = _opciones_localidad(self.conn)
        if len(opciones_localidad) > 1:
            self.combo_localidad.addItem("Seleccionar…", _SIN_ELEGIR)
        for valor, etiqueta in opciones_localidad:
            self.combo_localidad.addItem(etiqueta, valor)
        self.combo_localidad.setEnabled(len(opciones_localidad) > 1)
        self.combo_localidad.currentIndexChanged.connect(self._cargar_edificios)
        form.addWidget(QLabel("Localidad"))
        form.addWidget(self.combo_localidad)

        self.combo_edificio = QComboBox()
        self.combo_edificio.currentIndexChanged.connect(self._cargar_unidades)
        form.addWidget(QLabel("Edificio"))
        form.addWidget(self.combo_edificio)

        self.combo_unidad = QComboBox()
        self.combo_unidad.currentIndexChanged.connect(self._cargar_consultorios)
        form.addWidget(QLabel("Unidad"))
        form.addWidget(self.combo_unidad)

        self.combo_consultorio = QComboBox()
        self.combo_consultorio.currentIndexChanged.connect(self._sincronizar_grilla)
        form.addWidget(QLabel("Consultorio"))
        form.addWidget(self.combo_consultorio)

        self.campo_fecha = QDateEdit()
        self.campo_fecha.setDisplayFormat(_FORMATO_FECHA_DIA)
        self.campo_fecha.setLocale(_LOCALE_ES)
        self.campo_fecha.setCalendarPopup(True)
        aplicar_color_sabado_negro(self.campo_fecha)
        instalar_flechas_cambian_fecha_completa(self.campo_fecha)
        form.addWidget(QLabel("Fecha"))
        form.addWidget(self.campo_fecha)

        fila_horario = QHBoxLayout()
        self.spin_desde = _SpinHorario()
        self.spin_desde.setRange(0, 23)
        self.spin_desde.setSingleStep(0.5)
        self.spin_desde.setValue(9)
        self.spin_hasta = _SpinHorario()
        self.spin_hasta.setRange(0.5, 24)
        self.spin_hasta.setSingleStep(0.5)
        self.spin_hasta.setValue(10)
        fila_horario.addWidget(QLabel("Desde"))
        fila_horario.addWidget(self.spin_desde)
        fila_horario.addWidget(QLabel("Hasta"))
        fila_horario.addWidget(self.spin_hasta)
        form.addLayout(fila_horario)

        # Punto "la etiqueta del check... cambiala a 'Es reubicación' y
        # ponelos en la misma línea uno al lado del otro" (SistemaDF
        # v0.11.2026.10, Reservas aisladas): la aclaración larga que
        # tenía el check de reubicación se saca del todo (ya no hace
        # falta el salto de línea a mano de la ronda anterior, que
        # existía justamente para compensar ese texto largo) y los dos
        # checks pasan a una sola fila.
        fila_checks = QHBoxLayout()
        self.casilla_recargo = QCheckBox("Aplica recargo")
        fila_checks.addWidget(self.casilla_recargo)
        self.casilla_reubicacion = QCheckBox("Es reubicación")
        self.casilla_reubicacion.stateChanged.connect(self._alternar_reubicacion)
        fila_checks.addWidget(self.casilla_reubicacion)
        form.addLayout(fila_checks)

        self.contenedor_reubicacion = QWidget()
        layout_reubicacion = QVBoxLayout(self.contenedor_reubicacion)
        layout_reubicacion.setContentsMargins(0, 0, 0, 0)
        layout_reubicacion.addWidget(QLabel("Horario que no va a usar"))
        self.combo_horario_no_usado = QComboBox()
        layout_reubicacion.addWidget(self.combo_horario_no_usado)
        layout_reubicacion.addWidget(QLabel("Fecha que falta"))
        self.campo_fecha_ausencia = QDateEdit()
        self.campo_fecha_ausencia.setDisplayFormat(_FORMATO_FECHA)
        self.campo_fecha_ausencia.setCalendarPopup(True)
        aplicar_color_sabado_negro(self.campo_fecha_ausencia)
        instalar_flechas_cambian_fecha_completa(self.campo_fecha_ausencia)
        layout_reubicacion.addWidget(self.campo_fecha_ausencia)
        self.contenedor_reubicacion.setVisible(False)
        form.addWidget(self.contenedor_reubicacion)

        boton_crear = QPushButton("Crear reserva aislada")
        boton_crear.setObjectName("botonPrimario")
        boton_crear.setStyleSheet(_ESTILO_BOTON_AISLADAS_ALTO)
        boton_crear.clicked.connect(self._crear)
        form.addWidget(boton_crear)
        # Mismo criterio que Reservas regulares (regla general "EN
        # GENERAL": edición de tabla vía selección + diálogo): deshabilitados
        # sin ninguna fila en foco en la tabla.
        self.boton_modificar = QPushButton("Modificar reserva")
        self.boton_modificar.setObjectName("botonSecundario")
        self.boton_modificar.setStyleSheet(_ESTILO_BOTON_AISLADAS_ALTO)
        self.boton_modificar.clicked.connect(self._modificar_seleccionada)
        form.addWidget(self.boton_modificar)
        # "Eliminar reserva" (antes "Cancelar reserva", renombrado a
        # pedido explícito de la clienta): borra la reserva de la tabla/
        # base directamente en vez de marcarla cancelada — ver
        # `eliminar_reserva_aislada` (negocio) y `_eliminar`/`_eliminar_
        # registro` más abajo. Puntual de esta solapa — Reserva
        # extraordinaria sigue cancelando (`cancelar_reserva_aislada`),
        # no se tocó.
        self.boton_cancelar = QPushButton("Eliminar reserva")
        self.boton_cancelar.setObjectName("botonSecundario")
        self.boton_cancelar.setStyleSheet(_ESTILO_BOTON_AISLADAS_ALTO)
        self.boton_cancelar.clicked.connect(self._eliminar)
        form.addWidget(self.boton_cancelar)

        # Sin `addStretch()` acá (a diferencia de antes): pedido explícito
        # de la clienta, tercera ronda — la tabla de abajo tiene que
        # arrancar justo debajo de "Eliminar reserva", así que esta
        # columna no se estira con nada de sobra; es la referencia de
        # alto para las otras tres (ver más abajo, `alto_referencia`).
        panel_form.setFixedWidth(_ANCHO_COLUMNA_AISLADAS)
        # Alto de referencia para las columnas 2, 3 y 4 (ver más abajo:
        # `panel_filtros_aisladas`/`panel_col_detalle`.setMaximumHeight`,
        # `self.grilla.limitar_alto_grilla`) — pedido explícito de la
        # clienta, tercera ronda: "que el cuadro de detalle"/"el
        # contenedor de la grilla terminen a la misma altura que el
        # botón 'Cancelar reserva'". Guardado aparte (no solo usado acá)
        # para volver a aplicarlo en `showEvent`, mismo criterio que
        # `_scroll_superior`/`_contenido_superior` — el `sizeHint()` de
        # acá puede quedar unos pixels desincronizado hasta el primer
        # show real.
        self._alto_referencia_aisladas = panel_form.sizeHint().height()
        # Guardado aparte, mismo motivo que `_alto_referencia_aisladas`:
        # `showEvent` necesita volver a medir y reaplicar los tres topes
        # de alto (columnas 2/3/4) una vez que la pantalla ya está
        # mostrada de verdad.
        self._panel_form_aisladas = panel_form
        fila_columnas.addWidget(panel_form)

        # --- Columna 2: solo los filtros de la grilla (Localidad/
        # Edificio/Unidad/Día de la semana/Profesional), mismo ancho que
        # la columna 1, estirados hasta su misma altura. Rediseño de 4
        # columnas pedido por la clienta sobre el formulario anterior (2
        # columnas: formulario + grilla con sus filtros embebidos) —
        # "vamos a agregar una cuarta columna a ver cómo queda".
        self.grilla = GrillaOperativaWidget(self.conn)
        self.grilla.fijar_modo("aislada")
        # Mismo pedido que en Reservas regulares (ver esa solapa): combo
        # "Visualización" habilitado, con "Reservas aisladas" como
        # default propio de ESTA solapa.
        self.grilla.combo_modo.setEnabled(True)
        self.grilla.activar_filtro_exclusivo_profesional(True)
        self.grilla.mostrar_leyenda_colores(compacta=False)
        # Sin título "Filtros" (pedido de la clienta) — cada filtro pasa a
        # nombrarse solo con "Filtro de ...", ver `renombrar_etiquetas_
        # filtro`.
        self.grilla.fijar_titulo_filtros("")
        self.grilla.renombrar_etiquetas_filtro()
        # Celdas más bajas que el default (26px/24px) para que las 14
        # horas (8 a 22hs, configuración de hoy) entren en la columna 4
        # sin necesitar scroll vertical — pedido explícito de la clienta
        # en este rediseño. Hay que fijarlo ANTES de la primera
        # construcción real de la grilla (ver `fijar_alto_filas`).
        self.grilla.fijar_alto_filas(_ALTO_FILA_ENCABEZADO_AISLADAS, _ALTO_FILA_DATO_AISLADAS)

        panel_filtros_aisladas = self.grilla.extraer_panel_filtros()
        # Dos tercios del ancho de la columna 1 — pedido explícito de la
        # clienta, tercera ronda (ver `_ANCHO_COLUMNA_ANGOSTA_AISLADAS`).
        panel_filtros_aisladas.setFixedWidth(_ANCHO_COLUMNA_ANGOSTA_AISLADAS)
        # Sin marco (pedido de la clienta sobre la pantalla ya en uso,
        # mismo motivo que `LeyendaColores.quitar_marco`): el título ya
        # viene vacío (`fijar_titulo_filtros("")`), pero el borde de
        # `QGroupBox` igual reserva arriba el alto nativo de un título
        # (aunque esté vacío) MÁS el propio grosor del marco — entre
        # los dos corrían "Filtro de localidad" más abajo que "Profesional"
        # (columna 1). Se saca el marco y se fuerza el mismo margen de
        # arriba que la columna 1 (`_ALTO_ETIQUETA_COLUMNAS_1_2_
        # AISLADAS`, no `_ALTO_TITULO_COLUMNA_AISLADAS` — esa es la de la
        # columna 3, que no sube de posición esta ronda), dejando los
        # otros tres lados como ya estaban.
        panel_filtros_aisladas.setStyleSheet("QGroupBox { border: none; }")
        margenes_filtros = panel_filtros_aisladas.layout().contentsMargins()
        panel_filtros_aisladas.layout().setContentsMargins(
            margenes_filtros.left(), _ALTO_ETIQUETA_COLUMNAS_1_2_AISLADAS,
            margenes_filtros.right(), margenes_filtros.bottom(),
        )
        # "Referencias de colores" se separa del panel de Filtros: pasa a
        # su propia columna 3, arriba del cuadro "Detalle" — pedido
        # explícito de la clienta ("arrancás con las referencias de
        # colores... de a una por fila").
        leyenda_colores = self.grilla.extraer_leyenda_colores()
        # Una referencia por fila (no a dos columnas, que es lo que arma
        # `mostrar_leyenda_colores(compacta=True)` para el panel angosto
        # de Filtros embebido de siempre). Ronda siguiente, sobre la
        # pantalla ya en uso: sin el recuadro que las envolvía ("sacale
        # el recuadro que recubre las referencias de colores"), muestras
        # al triple de alto (14 -> 42) y letra un poco más grande (9 ->
        # 12), alineadas a la izquierda con el texto pegado a la muestra
        # (espaciado horizontal por defecto de Qt, 6px, bajado a 4px) —
        # todo pedido explícito de la clienta. Lo que este sector gana de
        # alto se lo saca al cuadro "Detalle" de abajo solo, sin que haga
        # falta nada más: no tiene stretch propio (ver más abajo, `layout_
        # col_detalle.addWidget(leyenda_colores)` sin stretch) y
        # "Detalle" sí (`stretch=1`), así que el que cede el lugar de
        # sobra es siempre "Detalle".
        leyenda_colores.fijar_columnas(1)
        leyenda_colores.fijar_tamano_muestra(24, 42)
        leyenda_colores.fijar_tamano_fuente(12)
        # Mismo margen de arriba que las columnas 1 y 2
        # (`_ALTO_TITULO_COLUMNA_AISLADAS`), no el mínimo nativo que
        # `quitar_marco()` usa por defecto (quedaba apelmazado con la
        # primera referencia, ver el comentario completo de esa
        # constante) — mantiene las tres columnas alineadas entre sí.
        leyenda_colores.quitar_marco(_ALTO_TITULO_COLUMNA_AISLADAS)
        leyenda_colores.alinear_contenido_izquierda(4)
        leyenda_colores.actualizar(self.grilla.combo_modo.currentData() or "aislada")
        # La columna de Filtros se estira hasta la misma altura que la
        # columna 1 (ver `fila_columnas` más abajo, que iguala el alto de
        # las cuatro columnas) — pedido explícito de la clienta ("si es
        # necesario... poné los días de la semana de a uno", ya el
        # default de esta grilla, para que llegue simétrico sin hueco en
        # blanco al final).
        # Sin margen propio: el panel ya trae su propio margen nativo de
        # `QGroupBox` (el mismo que, sin título, alineaba "Filtro de
        # localidad" con "Profesional" cuando vivía embebido directo en
        # `self.grilla`) — sumarle acá otro encima de `_ALTO_TITULO_
        # FILTROS` lo corría de más.
        panel_filtros_aisladas.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        # Tope de alto explícito, igual al de la columna 1 — pedido
        # explícito de la clienta, tercera ronda: ya no alcanza con
        # `Expanding` + `stretch=1` (eso la estiraba hasta lo que
        # midiera la columna MÁS ALTA de la fila, que podía terminar
        # siendo la 3 o la 4) — ahora la referencia es siempre la
        # columna 1, nunca al revés.
        panel_filtros_aisladas.setMaximumHeight(self._alto_referencia_aisladas)
        self._panel_filtros_aisladas = panel_filtros_aisladas

        # Pedido explícito de la clienta: la tabla de abajo acumulaba
        # TODAS las aisladas que se hayan cargado alguna vez, sin ningún
        # filtro de fecha — con el tiempo queda larga de reservas que ya
        # pasaron y no aportan nada para el trabajo del día a día. Check
        # "Ver reservas anteriores (historial completo)" — desactivado
        # por defecto, así que la tabla solo muestra desde hoy en
        # adelante (ver `actualizar`); activado, muestra el historial
        # completo como antes. Puro filtro de VISUALIZACIÓN (mismo
        # criterio que "Filtros que solo afectan la visualización" de
        # Vista rápida/Aumentos): no borra ni deja de leer ninguna fila
        # de la base — Estadísticas (Historial general) y Balance del
        # negocio siguen necesitando las aisladas viejas para sus
        # reportes de períodos pasados, así que nunca se tocan.
        #
        # Pedido explícito de la clienta, ronda de unificación del check
        # en todas las pantallas con grilla: reubicado de debajo del
        # filtro de Profesional (con su propia línea divisoria) a la
        # derecha del combo "Visualización" de la grilla — mismo
        # mecanismo y misma posición que Reservas regulares
        # (`agregar_widget_fila_controles`); el criterio de filtrado en
        # sí (hoy exacto, no mes en curso) no cambia, es el único que
        # sigue "como hasta ahora" junto con Reservas regulares.
        self.check_mostrar_todas = QCheckBox("Ver reservas anteriores (historial completo)")
        self.check_mostrar_todas.stateChanged.connect(self.actualizar)
        self.grilla.agregar_widget_fila_controles(self.check_mostrar_todas)

        layout_col_filtros = QVBoxLayout()
        layout_col_filtros.setContentsMargins(0, 0, 0, 0)
        layout_col_filtros.addWidget(panel_filtros_aisladas, stretch=1)
        fila_columnas.addLayout(layout_col_filtros)

        # --- Columna 3: referencias de colores arriba, "Detalle" abajo
        # (estirado hasta el final, sin tope de alto). Dos tercios del
        # ancho de la columna 1, igual que la columna 2 — pedido
        # explícito de la clienta, tercera ronda (ver `_ANCHO_COLUMNA_
        # ANGOSTA_AISLADAS`).
        panel_col_detalle = QWidget()
        panel_col_detalle.setFixedWidth(_ANCHO_COLUMNA_ANGOSTA_AISLADAS)
        # Tope de alto explícito, igual al de la columna 1 — pedido
        # explícito de la clienta, tercera ronda ("que el cuadro de
        # detalle termine a la misma altura que el botón 'Cancelar
        # reserva'"). "Detalle" (`stretch=1`, sin tope propio, ver más
        # abajo) absorbe lo que le sobre a "Referencias de colores"
        # dentro de este tope — si el tope quedara más bajo que el alto
        # natural de la leyenda, sería ella la que se recortaría
        # (`leyenda_colores` no es scrolleable), no "Detalle".
        panel_col_detalle.setMaximumHeight(self._alto_referencia_aisladas)
        self._panel_col_detalle_aisladas = panel_col_detalle
        layout_col_detalle = QVBoxLayout(panel_col_detalle)
        # Sin margen propio: "Referencias de colores" (`leyenda_colores`,
        # ver más arriba) ya trae su propio margen de arriba
        # (`_ALTO_TITULO_COLUMNA_AISLADAS`, aplicado en `LeyendaColores.
        # quitar_marco`) — sumarle otro encima la corría de más.
        layout_col_detalle.setContentsMargins(0, 0, 0, 0)
        layout_col_detalle.addWidget(leyenda_colores)
        etiqueta_detalle, texto_detalle = self.grilla.extraer_detalle()
        layout_col_detalle.addWidget(etiqueta_detalle)
        # Sin tope de alto (90px por defecto): el cuadro de Detalle se
        # estira hasta el final de la columna en vez de quedar chico con
        # un hueco en blanco debajo — pedido explícito de la clienta
        # ("estiralo hasta abajo donde terminan las otras columnas").
        texto_detalle.setMaximumHeight(16_777_215)
        layout_col_detalle.addWidget(texto_detalle, stretch=1)
        fila_columnas.addWidget(panel_col_detalle)

        # --- Columna 4: la grilla en sí (ya sin el panel de Filtros ni
        # la leyenda, sacados arriba), con el resto del ancho disponible.
        # Pedido explícito de la clienta, extendido desde Oferta de
        # consultorios a toda pantalla con esta grilla: Tipo de bloque/
        # Horario y las filas de encabezado quedan siempre visibles al
        # escrolear — solo se escrolea el bloque de datos.
        self.grilla.activar_filas_y_columnas_fijas()
        # Pedido explícito de la clienta, extendido a todo el sistema: sin
        # esto, cuando la grilla necesita scroll horizontal (muchos
        # consultorios), la barra se come alto del viewport sin que el
        # tope mínimo lo contemple — tapaba la última fila y podía
        # disparar un scroll vertical de más, innecesario.
        self.grilla.reservar_alto_scroll_horizontal()
        # Tope de alto explícito, igual al de la columna 1 — pedido
        # explícito de la clienta, tercera ronda ("que el contenedor de
        # la grilla termine a la misma altura que el botón 'Cancelar
        # reserva'"). Si las 14 horas (8 a 22hs) no entran en ese tope,
        # la grilla scrollea sola adentro (mismo mecanismo que ya usaba
        # el diseño anterior de 2 columnas) en vez de desbordar la fila.
        self.grilla.limitar_alto_grilla(self._alto_referencia_aisladas)
        # Mismo criterio que Reservas regulares (ver esa solapa): cadena
        # de foco propia para el panel de Filtros de la grilla, separada
        # de `self._foco` (el formulario de alta). `check_mostrar_todas`
        # ya no forma parte de esta cadena desde que se reubicó junto a
        # "Visualización" — mismo criterio que esa pantalla, donde su
        # propio check tampoco está en ninguna cadena de Tab/Enter (es
        # un control de solo visualización, no de carga de datos).
        self._foco_filtros_grilla = instalar_enter_avanza_foco(
            self.grilla.widgets_filtro_para_foco(), parent=self.grilla,
        )
        fila_columnas.addWidget(self.grilla, stretch=1)

        layout.addLayout(fila_columnas)

        hoy = fecha_actual(self.conn)
        self.campo_fecha.setDate(QDate(hoy.year, hoy.month, hoy.day))
        self.campo_fecha_ausencia.setDate(QDate(hoy.year, hoy.month, hoy.day))

        scroll.setWidget(contenido)
        # Mismo mecanismo que Reservas regulares (ver esa solapa para el
        # detalle completo): `scroll` pasa de `stretch=1` a un alto FIJO
        # igual a lo que su contenido realmente necesita, así el sobrante
        # de la ventana se lo lleva la tabla de abajo en vez de quedar
        # invisible dentro del scroll — "Reservas aisladas" sigue
        # quedando FUERA de este `QScrollArea` para que su título y un
        # par de filas siempre se vean sin scrollear todo el panel.
        # `sizeHint()`, no `minimumSizeHint()` como en Regulares — ver
        # `showEvent` para el motivo completo (la columna 2, con
        # `QSizePolicy.Expanding`, hace que el mínimo quede por debajo de
        # lo que el contenido necesita de verdad).
        scroll.setFixedHeight(contenido.sizeHint().height())
        # Guardados aparte para volver a fijar el alto en `showEvent` (ver
        # esa solapa en Regulares) — el `sizeHint()` de acá puede
        # quedar unos pixels desincronizado hasta el primer show real.
        self._scroll_superior = scroll
        self._contenido_superior = contenido
        layout_externo.addWidget(scroll)

        # Sin título (mismo pedido y mismo criterio que Regulares, ver
        # esa solapa) — la tabla sube lo más posible sin tocar nada de
        # lo que está arriba (form + grilla + Detalle).
        panel_tabla = QGroupBox()
        panel_tabla.setObjectName("panelSolapa")
        layout_tabla = QVBoxLayout(panel_tabla)
        # Pedido explícito de la clienta ("las tablas tienen un espacio en
        # blanco arriba... más pegado al contenido que está arriba"): sin
        # margen superior, la tabla arranca pegada al borde de arriba del
        # cuadro en vez de dejar el margen default de Qt (9px) como hueco
        # en blanco antes del encabezado — el margen izquierdo/derecho/
        # inferior se queda igual, para no pegar el resto del contenido a
        # los otros tres bordes.
        layout_tabla.setContentsMargins(9, 0, 9, 9)
        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(11)
        self.tabla.setHorizontalHeaderLabels(
            [
                # "Consultorio" pasa a "Consul" SOLO en esta tabla (pedido
                # explícito de la clienta, cierre de esta solapa) — ver
                # `_ajustar_columnas_aisladas` para el recorte de ancho
                # que además se le aplica a esta columna y a las otras
                # puntuales. "Estado" eliminada (pedido explícito,
                # ronda posterior): con "Eliminar reserva" borrando la
                # fila directamente en vez de marcarla cancelada, toda
                # fila de esta tabla es, por definición, una reserva
                # confirmada — ver `_eliminar`.
                "Profesional", "Localidad", "Edificio", "Unidad", "Consul", "Día", "Fecha", "Horario",
                "Reubicación", "Valor", "Período imputado",
            ]
        )
        # Pedido explícito de la clienta: ancho fijo para que entren 4
        # caracteres numéricos SIEMPRE, sin importar cuántas filas haya
        # cargadas en este momento — ver `_distribuir_ancho_sobrante_
        # aisladas`, que resta este ancho del total disponible para
        # repartir el resto entre las demás columnas (con "Profesional"
        # llevándose lo que sobre). Antes quedaba al ancho NATIVO de Qt
        # (variable según la cantidad de dígitos necesarios para el
        # número de fila más alto mostrado en este momento — 21px con 1
        # dígito, 38px con 3), lo cual causaba un bug real reportado por
        # la clienta: al volver a "Todos los profesionales" después de
        # filtrar a uno solo, aparecía la barra de desplazamiento
        # horizontal. Causa real (confirmada con un script de geometría
        # offscreen): `_distribuir_ancho_sobrante_aisladas` lee `tabla.
        # verticalHeader().width()` para calcular cuánto darle a
        # "Profesional", pero en el momento exacto en que corre (dentro
        # del mismo `actualizar()` que acaba de cambiar la cantidad de
        # filas) Qt todavía no había vuelto a calcular el ancho nativo
        # del encabezado para la nueva cantidad de dígitos — leía el
        # valor VIEJO (más angosto, de la consulta filtrada anterior),
        # así que "Profesional" quedaba de más ancho del que en
        # realidad correspondía; recién DESPUÉS Qt actualizaba el
        # encabezado al ancho correcto (más ancho), y para entonces la
        # suma total ya desbordaba el viewport por esa misma diferencia.
        # Con el ancho fijo, el encabezado nunca cambia de valor —
        # ningún momento en el que pueda quedar desactualizado.
        self.tabla.verticalHeader().setFixedWidth(_ANCHO_HEADER_VERTICAL_AISLADAS)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        # Antes `setFixedHeight` a 4 filas justas — mismo cambio que
        # Regulares, pasa a `setMinimumHeight` (piso, no techo) para que
        # la tabla crezca con `panel_tabla` y use el sobrante que antes
        # se quedaba invisible dentro de `scroll`.
        self.tabla.setMinimumHeight(_alto_para_filas(self.tabla, _FILAS_VISIBLES_TABLA_INFERIOR_AISLADAS))
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        self.tabla.itemSelectionChanged.connect(self._actualizar_botones)
        instalar_eliminar_con_tecla(self.tabla, self._eliminar)
        layout_tabla.addWidget(self.tabla, stretch=1)
        layout_externo.addWidget(panel_tabla, stretch=1)

        self._cargar_edificios()
        self._foco = instalar_enter_avanza_foco(
            [
                # Pedido explícito de la clienta: "si elijo un profesional
                # categoría R el foco desde el selector del profesional
                # pasa al 'Período a imputar', no lo saltea" — faltaba de
                # la cadena por completo; al estar deshabilitado para A/B
                # (`_al_cambiar_profesional`), `instalar_enter_avanza_foco`
                # ya lo saltea sola sin necesitar ninguna condición acá.
                self.combo_profesional, self.combo_periodo_imputar,
                self.combo_localidad, self.combo_edificio, self.combo_unidad,
                self.combo_consultorio, self.campo_fecha, self.spin_desde, self.spin_hasta,
                self.casilla_recargo, self.casilla_reubicacion, self.combo_horario_no_usado,
                self.campo_fecha_ausencia, boton_crear, self.boton_modificar, self.boton_cancelar,
            ],
            parent=self,
        )
        self._actualizar_botones()

    def _cargar_edificios(self) -> None:
        """Mismo criterio que en Reservas regulares: Localidad/Edificio
        fuerzan una elección explícita cuando hay más de una opción —
        "Seleccionar…" habilitado, en vez de quedarse en la primera
        opción sin que el operador la haya elegido a propósito."""
        localidad = self.combo_localidad.currentData()
        self.combo_edificio.blockSignals(True)
        self.combo_edificio.clear()
        if localidad is _SIN_ELEGIR:
            self.combo_edificio.blockSignals(False)
            self.combo_edificio.setEnabled(False)
            self._cargar_unidades()
            return
        opciones_edificio = _opciones_edificio(self.conn, localidad)
        if len(opciones_edificio) > 1:
            self.combo_edificio.addItem("Seleccionar…", None)
        for id_, nombre in opciones_edificio:
            self.combo_edificio.addItem(nombre, id_)
        self.combo_edificio.blockSignals(False)
        self.combo_edificio.setEnabled(len(opciones_edificio) > 1)
        self._cargar_unidades()

    def _cargar_unidades(self) -> None:
        _recargar_unidades(self.conn, self.combo_edificio, self.combo_unidad)
        self._cargar_consultorios()

    def _cargar_consultorios(self) -> None:
        _recargar_consultorios(self.conn, self.combo_unidad, self.combo_consultorio)
        self._sincronizar_grilla()

    def _seleccionar_ubicacion(self, id_consultorio: int) -> None:
        """Helper interno (y de tests): puebla los cuatro combos de
        ubicación en cascada a partir de un `IdConsultorio`."""
        fila = self.conn.execute(
            "SELECT e.IdLocalidad, u.IdEdificio, c.IdUnidad FROM Consultorio c "
            "JOIN Unidad u ON u.IdUnidad = c.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
            "WHERE c.IdConsultorio = ?", (id_consultorio,),
        ).fetchone()
        if fila is None:
            return
        indice_localidad = self.combo_localidad.findData(fila["IdLocalidad"])
        if indice_localidad >= 0:
            self.combo_localidad.setCurrentIndex(indice_localidad)
        indice_edificio = self.combo_edificio.findData(fila["IdEdificio"])
        if indice_edificio >= 0:
            self.combo_edificio.setCurrentIndex(indice_edificio)
        indice_unidad = self.combo_unidad.findData(fila["IdUnidad"])
        if indice_unidad >= 0:
            self.combo_unidad.setCurrentIndex(indice_unidad)
        indice_consultorio = self.combo_consultorio.findData(id_consultorio)
        if indice_consultorio >= 0:
            self.combo_consultorio.setCurrentIndex(indice_consultorio)

    def _sincronizar_grilla(self) -> None:
        """Mismo criterio que en Reservas regulares, pero considerando
        también las aisladas del profesional (puede no tener nunca una
        reserva regular, ej. categoría A): acotada a las unidades y días
        en los que ya tiene algo reservado, con su propia reserva
        pintada de azul — en modo "Reservas aisladas" porque acá
        interesa ver qué está libre AHORA, no los conflictos futuros. Con
        "Todos los profesionales" no tiene sentido acotar a nada — se
        saca cualquier filtro y queda la grilla completa."""
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            self.grilla.filtrar_por_unidades(None)
            self.grilla.filtrar_por_dias(None)
            self.grilla.filtrar_por_pares_unidad_dia(None)
            self.grilla.filtrar_por_profesional(None)
        else:
            pares = pares_dia_unidad_con_reserva(self.conn, id_profesional)
            ids_unidad = sorted({u for _, u in pares})
            dias = sorted({d for d, _ in pares}, key=DIAS_SEMANA.index)
            self.grilla.filtrar_por_unidades(ids_unidad)
            self.grilla.filtrar_por_dias(dias)
            self.grilla.filtrar_por_pares_unidad_dia(pares)
            self.grilla.filtrar_por_profesional(id_profesional)
        if self.casilla_reubicacion.isChecked():
            self._cargar_horarios_no_usados()

    def _alternar_reubicacion(self) -> None:
        marcado = self.casilla_reubicacion.isChecked()
        self.contenedor_reubicacion.setVisible(marcado)
        if marcado:
            self._cargar_horarios_no_usados()

    def _al_cambiar_profesional(self) -> None:
        """"Período a imputar" queda editable (default "Período
        siguiente") para R/E, fijo en "Período actual" y deshabilitado
        para A/B/sin profesional elegido — ver `_categoria_requiere_
        periodo_editable`."""
        id_profesional = self.combo_profesional.currentData()
        categoria = self._categoria_por_profesional.get(id_profesional) if id_profesional is not None else None
        editable = _categoria_requiere_periodo_editable(categoria)
        self.combo_periodo_imputar.setEnabled(editable)
        self.combo_periodo_imputar.setCurrentIndex(1 if editable else 0)

    def _cargar_horarios_no_usados(self) -> None:
        """Al marcar "Es reubicación", ofrece elegir cuál de los horarios
        regulares vigentes del profesional no va a usar esta vez — para
        dejarlo registrado como Ausencia de ese consultorio en esa fecha
        puntual (así queda libre para que otro profesional lo tome como
        aislada), sin afectar la reserva regular ni la grilla visual."""
        id_profesional = self.combo_profesional.currentData()
        self.combo_horario_no_usado.clear()
        self.combo_horario_no_usado.addItem("Sin especificar", None)
        for id_consultorio, etiqueta in _opciones_horario_regular(self.conn, id_profesional):
            self.combo_horario_no_usado.addItem(etiqueta, id_consultorio)

    def _resetear_formulario(self) -> None:
        """Igual que en Reservas regulares: después de aplicar un cambio,
        deja el formulario listo y en blanco para cargar otro registro,
        aunque sea de otro profesional — y, pedido explícito de la
        clienta, el foco vuelve al selector de Profesional (mismo
        criterio que ya tenía `_eliminar`, más abajo, para ese otro
        proceso exitoso de esta misma solapa)."""
        self.combo_profesional.setCurrentIndex(0)
        if self.combo_localidad.count():
            self.combo_localidad.setCurrentIndex(0)
        self._cargar_edificios()
        self.spin_desde.setValue(9)
        self.spin_hasta.setValue(10)
        hoy = fecha_actual(self.conn)
        self.campo_fecha.setDate(QDate(hoy.year, hoy.month, hoy.day))
        self.campo_fecha_ausencia.setDate(QDate(hoy.year, hoy.month, hoy.day))
        self.casilla_recargo.setChecked(False)
        self.casilla_reubicacion.setChecked(False)
        self.combo_profesional.setFocus()

    def _valor_reserva(self, reserva: sqlite3.Row, valor_hora_aislada: float, recargo_pct: float) -> str:
        """Vacío si la reserva cae en un período posterior al actual —
        todavía no corresponde mostrarle un valor de facturación. Una
        reserva extraordinaria muestra el monto manual que se tipeó al
        cargarla (`MontoExtraordinario`), no un cálculo de hora×tarifa —
        esta tabla también lista las extraordinarias (son una
        ReservaAislada más), así que su columna "Valor" tiene que
        reflejar lo que de verdad se cobra."""
        if reserva["Fecha"][:7] > periodo_actual(self.conn):
            return ""
        if reserva["EsExtraordinaria"]:
            return formatear_moneda(reserva["MontoExtraordinario"] or 0.0)
        if reserva["EsReubicacion"]:
            return formatear_moneda(0.0)
        monto = (reserva["HoraFin"] - reserva["HoraInicio"]) * valor_hora_aislada
        if reserva["AplicaRecargo"]:
            monto *= 1 + recargo_pct / 100
        return formatear_moneda(monto)

    def actualizar(self) -> None:
        """Sin profesional elegido ("Todos los profesionales"), muestra
        las reservas aisladas comunes de todos los profesionales —
        pedido explícito de la clienta: las extraordinarias quedan
        afuera (tienen su propia solapa), y el orden por defecto pasa a
        ser fecha, hora de inicio y código de profesional (sin agrupar
        por categoría). Con un profesional elegido, se acota a las de
        ese profesional únicamente (incluidas extraordinarias y su
        historia — canceladas incluidas — para poder revisarla), mismo
        orden por fecha/hora (la categoría/código no distinguen nada
        dentro de un solo profesional). Overridable en los dos casos
        haciendo click en el título de una columna (ver `OrdenTabla`).

        `check_mostrar_todas` desactivado (default): solo se listan las
        de hoy en adelante — pedido explícito de la clienta, puro filtro
        de VISUALIZACIÓN (no borra ni deja de leer nada de la base, ver
        el comentario completo en `_armar_ui` sobre por qué las aisladas
        viejas siguen haciendo falta para Estadísticas/Balance)."""
        id_profesional_filtro = self.combo_profesional.currentData()
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        todas = obtener_repositorio(self.conn, "ReservaAislada").listar()
        if id_profesional_filtro is not None:
            filtradas = [r for r in todas if r["IdProfesional"] == id_profesional_filtro]
        else:
            filtradas = [r for r in todas if not r["EsExtraordinaria"]]
        if not self.check_mostrar_todas.isChecked():
            hoy_iso = fecha_actual(self.conn).isoformat()
            filtradas = [r for r in filtradas if r["Fecha"] >= hoy_iso]

        cfg = self.conn.execute(
            "SELECT RecargoPorcentajeAisladas FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()
        recargo_pct = cfg["RecargoPorcentajeAisladas"] if cfg else 0.0

        filas: list[tuple[sqlite3.Row, sqlite3.Row | None, sqlite3.Row | None]] = []
        for r in filtradas:
            profesional = repo_profesional.obtener(r["IdProfesional"])
            consultorio = self.conn.execute(
                "SELECT c.NumeroConsultorio, c.ValorHoraAisladaActual, u.Departamento, "
                "e.Nombre AS NombreEdificio, loc.Localidad AS DomicilioLocalidad FROM Consultorio c "
                "JOIN Unidad u ON u.IdUnidad = c.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
                "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad "
                "WHERE c.IdConsultorio = ?",
                (r["IdConsultorio"],),
            ).fetchone()
            filas.append((r, profesional, consultorio))
        filas.sort(key=lambda t: (
            t[0]["Fecha"], t[0]["HoraInicio"],
            _numero_codigo(t[1]["IdCodigo"] if t[1] else None),
        ))
        if self._orden.columna is not None:
            filas.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        self._reservas = [t[0] for t in filas]

        self.tabla.setRowCount(len(filas))
        for fila_idx, (r, profesional, consultorio) in enumerate(filas):
            self.tabla.setItem(fila_idx, 0, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            self.tabla.setItem(
                fila_idx, 1,
                QTableWidgetItem((consultorio["DomicilioLocalidad"] or "(Sin localidad)") if consultorio else "?"),
            )
            self.tabla.setItem(fila_idx, 2, QTableWidgetItem(consultorio["NombreEdificio"] if consultorio else "?"))
            # Centrado (pedido explícito de la clienta) — a diferencia de
            # Localidad/Edificio (texto largo, se alinea a la izquierda
            # como el resto del sistema), Unidad es un código corto
            # (ej. "7mo \"L\""), mismo criterio que Consul/Reubicación/
            # Período imputado más abajo.
            self.tabla.setItem(
                fila_idx, 3, item_centrado(consultorio["Departamento"] if consultorio else "?"),
            )
            self.tabla.setItem(
                fila_idx, 4, item_centrado(str(consultorio["NumeroConsultorio"]) if consultorio else "?"),
            )
            self.tabla.setItem(fila_idx, 5, QTableWidgetItem(fecha_a_dia_semana(date.fromisoformat(r["Fecha"]))))
            # "ddd dd-MM-yyyy" (ej. "mar 15-10-2026", `_fmt_fecha_dia_
            # abrev`) en vez del `_fmt_fecha` compartido con Regulares/
            # Extraordinaria — pedido puntual de esta tabla, cierre de
            # esta solapa.
            self.tabla.setItem(fila_idx, 6, item_numero(_fmt_fecha_dia_abrev(r["Fecha"])))
            # "hs" al final (ej. "9:00 a 10:00hs") — mismo pedido puntual.
            self.tabla.setItem(fila_idx, 7, item_numero(_fmt_horario(r["HoraInicio"], r["HoraFin"]) + "hs"))
            self.tabla.setItem(fila_idx, 8, item_centrado("Sí" if r["EsReubicacion"] else "No"))
            # Columna "Estado" eliminada (pedido explícito de la clienta,
            # consecuencia directa de "Cancelar reserva" pasar a
            # "Eliminar reserva" — ver `_eliminar`/`eliminar_reserva_
            # aislada`): con el botón borrando la fila directamente en
            # vez de marcarla cancelada, toda reserva que figure en esta
            # tabla es, por definición, una reserva confirmada — ya no
            # hay ningún otro valor posible que mostrar ahí.
            valor_hora = consultorio["ValorHoraAisladaActual"] if consultorio else 0.0
            self.tabla.setItem(fila_idx, 9, item_numero(self._valor_reserva(r, valor_hora, recargo_pct)))
            self.tabla.setItem(fila_idx, 10, item_centrado(r["PeriodoImputado"] or ""))
        _ajustar_columnas_aisladas(self.tabla)
        # Pedido explícito de la clienta: al activar "Mostrar todas las
        # reservas" (o al refrescar con el check ya activado) la tabla
        # NO tiene que arrancar escroleada arriba de todo (la más
        # vieja) — se posiciona en la primera fila de hoy en adelante,
        # dejando habilitado escrolear para atrás (lo más viejo) además
        # de para adelante (lo más nuevo), como ya pasaba con el check
        # desactivado. Solo tiene sentido con el orden por defecto
        # (fecha/hora/código) — un click en un encabezado de columna
        # cambia el criterio de orden, así que "hoy" ya no tiene una
        # posición fija dentro de la tabla.
        #
        # Pedido explícito de la clienta, ronda nueva: esa fila ("la
        # primer reserva del día de la fecha si es que la hubiera, o
        # bien la primer reserva posterior si ese día no hubiera
        # ninguna" — exactamente lo que ya resuelve `indice_hoy` de
        # arriba) además de quedar a la vista tiene que quedar
        # SELECCIONADA.
        if self.check_mostrar_todas.isChecked() and self._orden.columna is None:
            hoy_iso = fecha_actual(self.conn).isoformat()
            indice_hoy = next((i for i, (r, _, _) in enumerate(filas) if r["Fecha"] >= hoy_iso), None)
            if indice_hoy is not None:
                self.tabla.scrollToItem(self.tabla.item(indice_hoy, 0), QAbstractItemView.ScrollHint.PositionAtTop)
                self.tabla.selectRow(indice_hoy)
        self._sincronizar_grilla()
        self.grilla.actualizar()

    @staticmethod
    def _clave_orden(columna: int):
        claves = {
            0: lambda t: clave_orden_codigo(_texto_profesional(t[1])) if t[1] else ("", -1, ""),
            1: lambda t: (t[2]["DomicilioLocalidad"] or "") if t[2] else "",
            2: lambda t: (t[2]["NombreEdificio"] or "") if t[2] else "",
            3: lambda t: (t[2]["Departamento"] or "") if t[2] else "",
            4: lambda t: (t[2]["NumeroConsultorio"] if t[2] else 0),
            5: lambda t: date.fromisoformat(t[0]["Fecha"]).weekday(),
            6: lambda t: t[0]["Fecha"],
            7: lambda t: t[0]["HoraInicio"],
            8: lambda t: bool(t[0]["EsReubicacion"]),
            9: lambda t: t[0]["HoraFin"] - t[0]["HoraInicio"],
            10: lambda t: t[0]["PeriodoImputado"] or "",
        }
        return claves[columna]

    def _crear(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            QMessageBox.warning(self, "Crear reserva aislada", "Elegí un profesional.")
            return
        # Capturado ACÁ, antes de que `_resetear_formulario()` (al final,
        # si todo sale bien) vuelva a pisar este combo.
        periodo_a_imputar = self.combo_periodo_imputar.currentData()
        id_consultorio = self.combo_consultorio.currentData()
        if id_consultorio is None:
            QMessageBox.warning(self, "Crear reserva aislada", "Elegí localidad, edificio, unidad y consultorio.")
            return
        fecha = self.campo_fecha.date().toPython().isoformat()
        if not confirmar_si_fecha_es_mes_anterior(self, self.conn, fecha):
            return
        faltantes = llaves_faltantes_para_reserva(
            self.conn, id_profesional=id_profesional, id_consultorio=id_consultorio,
        ) + placa_faltante_para_reserva(self.conn, id_profesional=id_profesional, id_consultorio=id_consultorio)
        if faltantes and not _confirmar_llave_o_placa_faltante(self, faltantes):
            return
        # Pedido explícito de la clienta ("EN GENERAL"): vista previa de
        # los datos con Confirmar/Cancelar antes de crear — mismo
        # criterio que Reservas regulares.
        if not confirmar_datos_antes_de_crear(self, "Crear reserva aislada", [
            f"Profesional: {self.combo_profesional.currentText()}",
            f"Ubicación: {self.combo_localidad.currentText()} - {self.combo_edificio.currentText()} - "
            f"{self.combo_unidad.currentText()} - {self.combo_consultorio.currentText()}",
            f"Fecha: {self.campo_fecha.date().toString('dd-MM-yyyy')}",
            f"Horario: {_fmt_hora(self.spin_desde.value())} a {_fmt_hora(self.spin_hasta.value())}",
            f"Aplica recargo: {'Sí' if self.casilla_recargo.isChecked() else 'No'}",
            f"Es reubicación: {'Sí' if self.casilla_reubicacion.isChecked() else 'No'}",
            f"Período a imputar: {self.combo_periodo_imputar.currentText()}",
        ]):
            return
        datos = dict(
            id_profesional=id_profesional,
            id_consultorio=id_consultorio,
            fecha=fecha,
            hora_inicio=self.spin_desde.value(),
            hora_fin=self.spin_hasta.value(),
            aplica_recargo=self.casilla_recargo.isChecked(),
            es_reubicacion=self.casilla_reubicacion.isChecked(),
            # "En la tabla agregar el campo 'Período imputado'" — se
            # guarda ya resuelto a "AAAA-MM" (no "actual"/"siguiente" tal
            # cual viene del combo) con `_periodo_imputado_resuelto`,
            # que además corrige el caso de un mes ya cerrado (ver su
            # docstring) — mismo criterio que usa `_resolver_periodo_
            # imputar` para decidir qué liquidación regenerar.
            periodo_imputado=_periodo_imputado_resuelto(self.conn, fecha[:7], periodo_a_imputar),
        )
        try:
            _id, advertencias = crear_reserva_aislada(self.conn, **datos)
        except ConflictoBloqueanteError as error:
            # Pedido explícito de la clienta ("lo más sagrado de este
            # sistema"): alerta bloqueante con el detalle exacto, sin
            # ofrecer crear la reserva de todos modos.
            QMessageBox.warning(self, "Conflicto de horarios", str(error))
            return
        except ValueError as error:
            QMessageBox.warning(self, "Crear reserva aislada", str(error))
            return
        self.conn.commit()
        regenerar_snapshot_si_corresponde(self.conn, fecha[:7])
        _resolver_periodo_imputar(self.conn, id_profesional, fecha[:7], periodo_a_imputar)
        if datos["es_reubicacion"]:
            self._registrar_ausencia_por_reubicacion(id_profesional, fecha, _id)
        if advertencias:
            QMessageBox.information(self, "Reserva creada", "Reserva creada con avisos:\n" + "\n".join(advertencias))
        else:
            # Mismo criterio "EN GENERAL" que Reservas regulares (punto
            # #9.1.9) y el resto del sistema: alerta de éxito aunque no
            # haya nada puntual que avisar. Texto "Reserva asignada con
            # éxito." (no "creada") — pedido explícito de la clienta al
            # revisar el flujo de carga de horas aisladas, que ella
            # misma llama "proceso de asignación de horas aisladas".
            QMessageBox.information(self, "Reserva creada", "Reserva asignada con éxito.")
        self._copiar_mensaje_detalle(datos["id_profesional"])
        self.actualizar()
        self._resetear_formulario()
        self._sincronizar_grilla()

    def _registrar_ausencia_por_reubicacion(self, id_profesional: int, fecha_aislada: str, id_reserva_aislada: int) -> None:
        """Si al marcar "Es reubicación" el operador indicó cuál de los
        horarios regulares del profesional no va a usar, deja registrada
        la Ausencia de ese consultorio en la fecha indicada — vinculada a
        la reserva aislada que la originó, así queda libre para que otro
        profesional lo tome como aislada, sin afectar la reserva regular
        ni la grilla visual (mismo criterio que ya usa la pantalla de
        Ausencias)."""
        id_consultorio_no_usado = self.combo_horario_no_usado.currentData()
        if id_consultorio_no_usado is None:
            return
        fecha_ausencia = self.campo_fecha_ausencia.date().toPython().isoformat()
        crear_ausencia(
            self.conn, id_profesional=id_profesional, fecha_desde=fecha_ausencia, fecha_hasta=fecha_ausencia,
            id_consultorio=id_consultorio_no_usado, motivo="Reubicación",
            observacion=f"Compensada por la reserva aislada del {fecha_aislada}",
            id_reserva_aislada=id_reserva_aislada,
            # Este flujo automático puede repetir legítimamente la misma
            # fecha con otra Ausencia ya cargada, en un consultorio
            # distinto del mismo profesional (dos reubicaciones el mismo
            # día) — el bloqueo por superposición es para la carga
            # MANUAL por error desde la pantalla de Ausencias.
            verificar_superposicion=False,
        )
        self.conn.commit()

    def _copiar_mensaje_detalle(self, id_profesional: int) -> None:
        """DC-02/DC-03/DC-04: confirmar, cancelar o modificar una reserva
        aislada carga sola el mensaje de detalle al portapapeles — sin
        reemplazar la posibilidad de volver a generarlo a mano desde el
        Centro de mensajería.

        `periodo=periodo_actual(self.conn)` (el período de HOY, no el de
        la reserva que se está cargando) — mismo criterio que usa el
        Centro de mensajería (`_texto_para_boton`, `mensajeria.py`): si el
        profesional ya tiene reservas confirmadas este mes y la que se
        está cargando ahora es para un mes posterior, pasarle el período
        de la reserva nueva (bug real, encontrado por la clienta) dejaba
        completamente afuera el detalle del mes en curso — `mensaje_
        detalle_reserva_aislada` solo mira "del mes" (el período
        consultado) y "posteriores" (estrictamente después), así que una
        reserva de hoy quedaba sin encajar en ninguna de las dos listas
        si se consultaba con el período de la reserva nueva (más
        adelante)."""
        try:
            texto = mensaje_detalle_reserva_aislada(
                self.conn, id_profesional=id_profesional, periodo=periodo_actual(self.conn),
            )
        except ValueError:
            return
        QGuiApplication.clipboard().setText(texto)
        # Pedido explícito de la clienta: copiar el mensaje acá ya
        # cuenta como "mandado" para el Centro de mensajería — un
        # profesional A queda celeste->azul en el acto, sin esperar a
        # que alguien pase por esa pantalla y toque "Generar texto".
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        if profesional is not None and profesional["CategoriaProfesional"] == "A":
            marcar_mensaje_aislada_generado(self.conn, id_profesional, periodo_actual(self.conn))

    def _fila_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._reservas[filas[0].row()]

    def _eliminar_registro(self, reserva: sqlite3.Row, titulo: str) -> bool:
        try:
            requiere_aviso = eliminar_reserva_aislada(self.conn, reserva["IdReservaAislada"])
        except ValueError as error:
            QMessageBox.warning(self, titulo, str(error))
            return False
        self.conn.commit()
        regenerar_snapshot_si_corresponde(self.conn, reserva["Fecha"][:7])
        # Pedido explícito de la clienta: si la aislada eliminada era del
        # mes anterior, afectaba el "saldo anterior" de la liquidación
        # ACTUAL (`_aisladas_periodo` la toma por fecha real, no por
        # Período imputado — ver el hilo "reserva aislada de un mes
        # pasado" en `docs/historial/reservas.md`) — hay que rehacerla
        # y dejarla marcada como no enviada, mismo mecanismo que ya usa
        # el resto del sistema (`regenerar_si_corresponde`, sin efecto
        # si no hay nada que reemitir para este profesional/período).
        regenerar_si_corresponde(self.conn, id_profesional=reserva["IdProfesional"], periodo=periodo_actual(self.conn))
        self.conn.commit()
        if requiere_aviso:
            QMessageBox.information(self, titulo, "Eliminada el mismo día: avisar al profesional.")
        else:
            # Pedido explícito de la clienta: "como con todos los demás
            # procesos" — faltaba la alerta final de éxito para el caso
            # normal (no el mismo día), mismo criterio que ya tiene
            # Reserva extraordinaria (`_cancelar_registro`) para su
            # propio "Cancelar reserva".
            QMessageBox.information(self, titulo, "Reserva eliminada con éxito.")
        self._copiar_mensaje_detalle(reserva["IdProfesional"])
        self.actualizar()
        return True

    def _actualizar_botones(self) -> None:
        """Mismo criterio que Reservas regulares: "Modificar reserva"/
        "Eliminar reserva" quedan deshabilitados sin ninguna fila en
        foco en la tabla."""
        hay_seleccion = self._fila_seleccionada() is not None
        self.boton_modificar.setEnabled(hay_seleccion)
        self.boton_cancelar.setEnabled(hay_seleccion)

    def _eliminar(self) -> None:
        """Punto #9.1.6 (homólogo de "Eliminar reserva" en Regulares):
        pide confirmación explícita antes de eliminar, con los datos
        completos de la reserva (profesional/día/horario) en vez de
        borrar directo sin preguntar nada. Antes "Cancelar reserva"
        (`cancelar_reserva_aislada`, marcaba `Estado="Cancelada"` sin
        sacar la fila) — pedido explícito de la clienta, borra la
        reserva de la tabla/base directamente (`eliminar_reserva_
        aislada`)."""
        reserva = self._fila_seleccionada()
        if reserva is None:
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(reserva["IdProfesional"])
        nombre_profesional = _texto_profesional(profesional) if profesional else "?"
        dia_semana = fecha_a_dia_semana(date.fromisoformat(reserva["Fecha"]))
        confirmacion = QMessageBox.question(
            self, "Eliminar reserva",
            f"¿Eliminar la reserva aislada de {nombre_profesional} el {dia_semana} "
            f"{_fmt_fecha(reserva['Fecha'])} de {_fmt_horario(reserva['HoraInicio'], reserva['HoraFin'])}?",
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return
        if self._eliminar_registro(reserva, "Eliminar reserva"):
            self.combo_profesional.setFocus()

    def _modificar_seleccionada(self) -> None:
        """Punto #9.1.4 (homólogo de Reservas regulares): abre
        `_DialogoModificarReservaAislada`, que edita la fila EXISTENTE
        (horario, y recargo o ítem/monto si es extraordinaria) sin
        cancelarla ni precargar el formulario de alta."""
        reserva = self._fila_seleccionada()
        if reserva is None:
            QMessageBox.warning(self, "Modificar reserva", "Elegí una fila de la tabla para modificar.")
            return
        dialogo = _DialogoModificarReservaAislada(self.conn, reserva, parent=self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            advertencias = modificar_reserva_aislada(
                self.conn, reserva["IdReservaAislada"], hora_inicio=dialogo.hora_inicio,
                hora_fin=dialogo.hora_fin, aplica_recargo=dialogo.aplica_recargo,
                item_extraordinario=dialogo.item_extraordinario, monto_extraordinario=dialogo.monto_extraordinario,
            )
        except ConflictoBloqueanteError as error:
            # Pedido explícito de la clienta ("lo más sagrado de este
            # sistema"): alerta bloqueante con el detalle exacto, sin
            # ofrecer modificar la reserva de todos modos.
            QMessageBox.warning(self, "Conflicto de horarios", str(error))
            return
        except ValueError as error:
            QMessageBox.warning(self, "Modificar reserva", str(error))
            return
        self.conn.commit()
        regenerar_snapshot_si_corresponde(self.conn, reserva["Fecha"][:7])
        self._copiar_mensaje_detalle(reserva["IdProfesional"])
        if advertencias:
            QMessageBox.information(
                self, "Reserva modificada", "Reserva modificada con avisos:\n" + "\n".join(advertencias),
            )
        else:
            QMessageBox.information(self, "Modificar reserva", "Reserva modificada con éxito.")
        self.actualizar()
        self.combo_profesional.setFocus()


# Pedido explícito de la clienta: "Reducí al mínimo la columna de los
# filtros para que salgan todos los elementos y las etiquetas sin
# cortar" — antes reusaba `_ANCHO_PANEL_FILTROS_GRILLA` (290, calibrado
# para Regulares/Aisladas, con su propia grilla de referencia embebida)
# sin relación real con lo que necesita ESTA solapa, deliberadamente
# simple y sin esa grilla (ver docstring de la clase). Medido a mano
# (offscreen, con la hoja de estilos real aplicada, sacándole el ancho
# fijo a los botones para ver cuánto necesita cada uno de verdad): el
# elemento más angosto de todos es la fila "Desde"/"Hasta" (dos
# etiquetas + dos spinbox), no el botón "Crear reserva extraordinaria"
# (más corto de lo que parece, 200px) — el panel completo nunca
# necesita menos de ~259px de ancho total. 270 deja un colchón chico
# sin volver a los 290 de antes.
_ANCHO_PANEL_FILTROS_EXTRAORDINARIA = 270
# Mismo motivo que antes (ver más abajo, docstring de la clase): el
# `QVBoxLayout` de `panel_form` se queda con el margen default de Qt
# (9px por lado) — el ancho de CONTENIDO real es `_ANCHO_PANEL_FILTROS_
# EXTRAORDINARIA - 9 - 9`. Los tres botones de acción se fijan a ese
# ancho de contenido, no al total del panel.
_ANCHO_BOTON_EXTRAORDINARIA = _ANCHO_PANEL_FILTROS_EXTRAORDINARIA - 18


class _TablaConAnchoDinamico(QTableWidget):
    """Notifica a `al_redimensionar` cada vez que cambia de tamaño —
    mismo motivo y mismo patrón que `app.gui.pantallas.imagenes.
    _TablaConAnchoDinamico`: el ancho real disponible (para repartir el
    sobrante, ver `_ajustar_columnas`) recién se conoce después de que
    el layout se resuelve, no al construirse."""

    def __init__(self, al_redimensionar, parent=None):
        super().__init__(parent)
        self._al_redimensionar = al_redimensionar

    def resizeEvent(self, evento) -> None:  # noqa: N802 (nombre impuesto por Qt)
        super().resizeEvent(evento)
        self._al_redimensionar()


class _PanelReservaExtraordinaria(QWidget):
    """Reserva extraordinaria (pedido de la clienta): una `ReservaAislada`
    más — mismo modelo de conflictos, ocupación de grilla y cancelación
    que cualquier otra aislada (`crear_reserva_aislada`/
    `cancelar_reserva_aislada`, sin duplicar nada de esa lógica) — pero
    con un ítem a cargar de texto libre y un monto manual en vez de
    hora×tarifa del consultorio. Al confirmar, el mensaje de detalle
    (`mensaje_detalle_reserva_aislada`, el mismo que ya usa Centro de
    mensajería) ya la incluye sola, con el saldo anterior y los demás
    conceptos especiales (llaves, ítems libres) — no hace falta ningún
    mensaje ni cálculo aparte, se copia al portapapeles con el mismo
    mecanismo que cualquier alta de aislada.

    Pedido explícito de la clienta, ampliado en rondas sucesivas: el
    combo de profesional admite las cuatro categorías A/B/R/E (no solo
    A) — B participa solo para marcar ocupación (nunca imputa, sin
    liquidación propia); R y E (vía su cabeza de equipo) sí pueden
    afectar una `LiquidacionEmitida` ya generada, de ahí "Período a
    imputar" — ver `_al_cambiar_profesional`/`_resolver_periodo_imputar`
    (función compartida con Reservas aisladas, mismo mecanismo).

    A diferencia de Reservas regulares/aisladas (con rondas y rondas de
    calibración pixel a pixel documentadas en `docs/historial/
    reservas.md`), esta solapa es
    un primer armado deliberadamente simple — sin grilla de referencia
    embebida —, para no arriesgar esa geometría ya afinada de las otras
    dos solapas."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._reservas: list[sqlite3.Row] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """No llama a `reiniciar()` — mismo motivo que en Reservas
        aisladas: volver a esta solapa no tiene que perder el filtro de
        Profesional elegido. Sí repuebla `combo_profesional`
        (`_cargar_combo_profesional`, bug real — ver esa función)
        preservando la selección vigente."""
        super().showEvent(event)
        self._cargar_combo_profesional()
        self._orden.reiniciar()
        self.actualizar()
        self.combo_profesional.setFocus()

    def reiniciar(self) -> None:
        """F3 ("Reiniciar solapa"): mismo criterio que las otras dos
        solapas de Reservas."""
        self._orden.reiniciar()
        self.check_ver_historial.setChecked(False)
        self._resetear_formulario()
        self.actualizar()
        self.combo_profesional.setFocus()

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta: ver el mismo método en
        `_PanelReservasAisladas` — idéntico motivo y mecanismo, esta
        solapa usa el mismo universo de categorías (`_CATEGORIAS_
        AISLADAS`)."""
        opciones = _opciones_profesional_con_categoria(self.conn, _CATEGORIAS_AISLADAS)
        self._categoria_por_profesional = {id_: categoria for id_, _etiqueta, categoria in opciones}
        repoblar_combo_profesional(
            self.combo_profesional,
            [(None, "Todos los profesionales")] + [(id_, etiqueta) for id_, etiqueta, _categoria in opciones],
        )

    def _armar_ui(self) -> None:
        layout_externo = QHBoxLayout(self)

        panel_form = QWidget()
        panel_form.setFixedWidth(_ANCHO_PANEL_FILTROS_EXTRAORDINARIA)
        form = QVBoxLayout(panel_form)

        self.combo_profesional = QComboBox()
        self._categoria_por_profesional: dict[int, str] = {}
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._al_cambiar_profesional)
        form.addWidget(QLabel("Profesional"))
        form.addWidget(self.combo_profesional)

        # "Período a imputar" (pedido de la clienta): siempre visible,
        # pero fijo en "Período actual" y deshabilitado para A/B — ver
        # `_al_cambiar_profesional`.
        self.etiqueta_periodo_imputar = QLabel("Período a imputar")
        self.combo_periodo_imputar = QComboBox()
        self.combo_periodo_imputar.addItem("Período actual (el de la fecha cargada)", "actual")
        self.combo_periodo_imputar.addItem("Período siguiente", "siguiente")
        # Mismo motivo que en Reservas aisladas (ver esa solapa): el
        # primer ítem agregado ya dispara `currentIndexChanged` de
        # `combo_profesional` antes de que termine de conectarse acá.
        self.combo_periodo_imputar.setEnabled(False)
        form.addWidget(self.etiqueta_periodo_imputar)
        form.addWidget(self.combo_periodo_imputar)

        self.combo_localidad = QComboBox()
        opciones_localidad = _opciones_localidad(self.conn)
        if len(opciones_localidad) > 1:
            self.combo_localidad.addItem("Seleccionar…", _SIN_ELEGIR)
        for valor, etiqueta in opciones_localidad:
            self.combo_localidad.addItem(etiqueta, valor)
        self.combo_localidad.setEnabled(len(opciones_localidad) > 1)
        self.combo_localidad.currentIndexChanged.connect(self._cargar_edificios)
        form.addWidget(QLabel("Localidad"))
        form.addWidget(self.combo_localidad)

        self.combo_edificio = QComboBox()
        self.combo_edificio.currentIndexChanged.connect(self._cargar_unidades)
        form.addWidget(QLabel("Edificio"))
        form.addWidget(self.combo_edificio)

        self.combo_unidad = QComboBox()
        self.combo_unidad.currentIndexChanged.connect(self._cargar_consultorios)
        form.addWidget(QLabel("Unidad"))
        form.addWidget(self.combo_unidad)

        self.combo_consultorio = QComboBox()
        form.addWidget(QLabel("Consultorio"))
        form.addWidget(self.combo_consultorio)

        self.campo_fecha = QDateEdit()
        self.campo_fecha.setDisplayFormat(_FORMATO_FECHA_DIA)
        self.campo_fecha.setLocale(_LOCALE_ES)
        self.campo_fecha.setCalendarPopup(True)
        aplicar_color_sabado_negro(self.campo_fecha)
        instalar_flechas_cambian_fecha_completa(self.campo_fecha)
        form.addWidget(QLabel("Fecha"))
        form.addWidget(self.campo_fecha)

        fila_horario = QHBoxLayout()
        self.spin_desde = _SpinHorario()
        self.spin_desde.setRange(0, 23)
        self.spin_desde.setSingleStep(0.5)
        self.spin_desde.setValue(9)
        self.spin_hasta = _SpinHorario()
        self.spin_hasta.setRange(0.5, 24)
        self.spin_hasta.setSingleStep(0.5)
        self.spin_hasta.setValue(10)
        fila_horario.addWidget(QLabel("Desde"))
        fila_horario.addWidget(self.spin_desde)
        fila_horario.addWidget(QLabel("Hasta"))
        fila_horario.addWidget(self.spin_hasta)
        form.addLayout(fila_horario)

        self.campo_item = QLineEdit()
        self.campo_item.setPlaceholderText("Qué se está cobrando")
        form.addWidget(QLabel("Ítem a cargar"))
        form.addWidget(self.campo_item)

        self.spin_monto = _SpinMonto()
        self.spin_monto.setRange(0, 99_999_999)
        self.spin_monto.setDecimals(2)
        self.spin_monto.setSingleStep(100)
        form.addWidget(QLabel("Monto a cobrar"))
        form.addWidget(self.spin_monto)

        boton_crear = QPushButton("Crear reserva extraordinaria")
        boton_crear.setObjectName("botonPrimario")
        boton_crear.setFixedWidth(_ANCHO_BOTON_EXTRAORDINARIA)
        boton_crear.clicked.connect(self._crear)
        form.addWidget(boton_crear)

        self.boton_modificar = QPushButton("Modificar reserva")
        self.boton_modificar.setObjectName("botonSecundario")
        self.boton_modificar.setFixedWidth(_ANCHO_BOTON_EXTRAORDINARIA)
        self.boton_modificar.clicked.connect(self._modificar_seleccionada)
        form.addWidget(self.boton_modificar)

        self.boton_cancelar = QPushButton("Cancelar reserva")
        self.boton_cancelar.setObjectName("botonSecundario")
        self.boton_cancelar.setFixedWidth(_ANCHO_BOTON_EXTRAORDINARIA)
        self.boton_cancelar.clicked.connect(self._cancelar)
        form.addWidget(self.boton_cancelar)

        # Pedido explícito de la clienta, ronda de unificación del check
        # en todas las pantallas con grilla: acá no hay grilla propia
        # embebida (a diferencia de Vacaciones/Licencias/Ausencias), así
        # que en vez de ir a la derecha de un combo "Visualización" va
        # debajo de "Cancelar reserva" — mismo criterio y mismo nombre de
        # etiqueta que el resto de las pantallas ("Ver reservas
        # anteriores (historial completo)"), destildado por defecto.
        self.check_ver_historial = QCheckBox("Ver reservas anteriores (historial completo)")
        self.check_ver_historial.stateChanged.connect(self.actualizar)
        form.addWidget(self.check_ver_historial)

        form.addStretch()
        layout_externo.addWidget(panel_form)

        columnas = [
            "Profesional", "Localidad", "Edificio", "Unidad", "Consul",
            "Día", "Fecha", "Horario", "Ítem", "Monto", "Estado", "Período imputado",
        ]
        self.tabla = _TablaConAnchoDinamico(self._reajustar_ancho_tabla)
        self.tabla.setColumnCount(len(columnas))
        self.tabla.setHorizontalHeaderLabels(columnas)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.verticalHeader().setVisible(False)
        excluir_tabla_del_tab(self.tabla)
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        self.tabla.itemSelectionChanged.connect(self._actualizar_botones)
        instalar_eliminar_con_tecla(self.tabla, self._cancelar)
        layout_externo.addWidget(self.tabla, stretch=1)

        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_profesional, self.combo_periodo_imputar, self.combo_localidad, self.combo_edificio,
                self.combo_unidad, self.combo_consultorio, self.campo_fecha, self.spin_desde, self.spin_hasta,
                self.campo_item, self.spin_monto, boton_crear, self.boton_modificar, self.boton_cancelar,
            ],
            parent=self,
        )
        self._actualizar_botones()
        # `_resetear_formulario` (no solo `_cargar_edificios`, que también
        # llama) para que "Fecha" arranque en HOY en vez del default de
        # `QDateEdit` sin fecha puesta (01-01-2000) — mismo motivo por el
        # que Reservas aisladas fija ese campo recién en su primer
        # `_resetear_formulario`, acá adelantado a la construcción porque
        # esta solapa no tiene un `showEvent` que lo haga por otro lado.
        self._resetear_formulario()

    def _al_cambiar_profesional(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        categoria = self._categoria_por_profesional.get(id_profesional) if id_profesional is not None else None
        editable = _categoria_requiere_periodo_editable(categoria)
        self.combo_periodo_imputar.setEnabled(editable)
        self.combo_periodo_imputar.setCurrentIndex(1 if editable else 0)
        self.actualizar()

    def _cargar_edificios(self) -> None:
        localidad = self.combo_localidad.currentData()
        self.combo_edificio.blockSignals(True)
        self.combo_edificio.clear()
        if localidad is _SIN_ELEGIR:
            self.combo_edificio.blockSignals(False)
            self.combo_edificio.setEnabled(False)
            self._cargar_unidades()
            return
        opciones_edificio = _opciones_edificio(self.conn, localidad)
        if len(opciones_edificio) > 1:
            self.combo_edificio.addItem("Seleccionar…", None)
        for id_, nombre in opciones_edificio:
            self.combo_edificio.addItem(nombre, id_)
        self.combo_edificio.blockSignals(False)
        self.combo_edificio.setEnabled(len(opciones_edificio) > 1)
        self._cargar_unidades()

    def _cargar_unidades(self) -> None:
        _recargar_unidades(self.conn, self.combo_edificio, self.combo_unidad)
        self._cargar_consultorios()

    def _cargar_consultorios(self) -> None:
        _recargar_consultorios(self.conn, self.combo_unidad, self.combo_consultorio)

    def _fila_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._reservas[filas[0].row()]

    def _copiar_mensaje_detalle(self, id_profesional: int) -> None:
        """Mismo mecanismo que Reservas aisladas (ver esa solapa para el
        detalle completo del bug de período que corrige `periodo_actual`
        en vez del período de la reserva): confirmar o cancelar una
        reserva extraordinaria carga sola el mensaje de detalle
        actualizado al portapapeles."""
        try:
            texto = mensaje_detalle_reserva_aislada(
                self.conn, id_profesional=id_profesional, periodo=periodo_actual(self.conn),
            )
        except ValueError:
            return
        QGuiApplication.clipboard().setText(texto)
        # Mismo criterio que "Reservas aisladas": copiar el mensaje acá
        # ya cuenta como "mandado" para el Centro de mensajería.
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        if profesional is not None and profesional["CategoriaProfesional"] == "A":
            marcar_mensaje_aislada_generado(self.conn, id_profesional, periodo_actual(self.conn))

    def _crear(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            QMessageBox.warning(self, "Crear reserva extraordinaria", "Elegí un profesional.")
            return
        # Capturado ACÁ, antes de que `_resetear_formulario()` (al final,
        # si todo sale bien) vuelva a reiniciar este combo.
        periodo_a_imputar = self.combo_periodo_imputar.currentData()
        id_consultorio = self.combo_consultorio.currentData()
        if id_consultorio is None:
            QMessageBox.warning(
                self, "Crear reserva extraordinaria", "Elegí localidad, edificio, unidad y consultorio.",
            )
            return
        item = self.campo_item.text().strip()
        if not item:
            QMessageBox.warning(self, "Crear reserva extraordinaria", "Cargá el ítem que se está cobrando.")
            return
        monto = self.spin_monto.value()
        if monto <= 0:
            QMessageBox.warning(self, "Crear reserva extraordinaria", "Cargá el monto a cobrar.")
            return
        fecha = self.campo_fecha.date().toPython().isoformat()
        if not confirmar_si_fecha_es_mes_anterior(self, self.conn, fecha):
            return
        faltantes = llaves_faltantes_para_reserva(
            self.conn, id_profesional=id_profesional, id_consultorio=id_consultorio,
        ) + placa_faltante_para_reserva(self.conn, id_profesional=id_profesional, id_consultorio=id_consultorio)
        if faltantes and not _confirmar_llave_o_placa_faltante(self, faltantes):
            return
        # Pedido explícito de la clienta ("EN GENERAL"): vista previa de
        # los datos con Confirmar/Cancelar antes de crear — mismo
        # criterio que Reservas regulares/aisladas.
        lineas_confirmacion = [
            f"Profesional: {self.combo_profesional.currentText()}",
            f"Ubicación: {self.combo_localidad.currentText()} - {self.combo_edificio.currentText()} - "
            f"{self.combo_unidad.currentText()} - {self.combo_consultorio.currentText()}",
            f"Fecha: {self.campo_fecha.date().toString('dd-MM-yyyy')}",
            f"Horario: {_fmt_hora(self.spin_desde.value())} a {_fmt_hora(self.spin_hasta.value())}",
            f"Ítem a cargar: {item}",
            f"Monto a cobrar: {formatear_moneda(monto)}",
            f"Período a imputar: {self.combo_periodo_imputar.currentText()}",
        ]
        if not confirmar_datos_antes_de_crear(self, "Crear reserva extraordinaria", lineas_confirmacion):
            return
        try:
            _id, advertencias = crear_reserva_aislada(
                self.conn, id_profesional=id_profesional, id_consultorio=id_consultorio, fecha=fecha,
                hora_inicio=self.spin_desde.value(), hora_fin=self.spin_hasta.value(),
                es_extraordinaria=True, item_extraordinario=item, monto_extraordinario=monto,
                # Mismo criterio que Reservas aisladas: se guarda ya
                # resuelto a "AAAA-MM" con `_periodo_imputado_resuelto`,
                # para la columna "Período imputado".
                periodo_imputado=_periodo_imputado_resuelto(self.conn, fecha[:7], periodo_a_imputar),
            )
        except ConflictoBloqueanteError as error:
            # Pedido explícito de la clienta ("lo más sagrado de este
            # sistema"): alerta bloqueante con el detalle exacto, sin
            # ofrecer crear la reserva de todos modos.
            QMessageBox.warning(self, "Conflicto de horarios", str(error))
            return
        except ValueError as error:
            QMessageBox.warning(self, "Crear reserva extraordinaria", str(error))
            return
        self.conn.commit()
        regenerar_snapshot_si_corresponde(self.conn, fecha[:7])
        _resolver_periodo_imputar(self.conn, id_profesional, fecha[:7], periodo_a_imputar)
        if advertencias:
            QMessageBox.information(self, "Reserva creada", "Reserva creada con avisos:\n" + "\n".join(advertencias))
        else:
            # Mismo criterio "EN GENERAL" que el resto del sistema:
            # alerta de éxito aunque no haya nada puntual que avisar —
            # faltaba acá (ver Reservas aisladas, mismo gap detectado y
            # corregido ahí).
            QMessageBox.information(self, "Reserva creada", "Reserva creada con éxito.")
        self._copiar_mensaje_detalle(id_profesional)
        self.actualizar()
        self._resetear_formulario()

    def _cancelar_registro(self, reserva: sqlite3.Row, titulo: str) -> bool:
        try:
            requiere_aviso = cancelar_reserva_aislada(self.conn, reserva["IdReservaAislada"])
        except ValueError as error:
            QMessageBox.warning(self, titulo, str(error))
            return False
        self.conn.commit()
        regenerar_snapshot_si_corresponde(self.conn, reserva["Fecha"][:7])
        _regenerar_segun_periodo_imputado(self.conn, reserva["IdProfesional"], reserva["PeriodoImputado"])
        if requiere_aviso:
            QMessageBox.information(self, titulo, "Cancelada el mismo día: avisar al profesional.")
        else:
            QMessageBox.information(self, titulo, "Reserva cancelada con éxito.")
        self._copiar_mensaje_detalle(reserva["IdProfesional"])
        self.actualizar()
        return True

    def _actualizar_botones(self) -> None:
        """Mismo criterio que Reservas regulares/aisladas: "Modificar
        reserva"/"Cancelar reserva" quedan deshabilitados sin ninguna
        fila en foco en la tabla."""
        hay_seleccion = self._fila_seleccionada() is not None
        self.boton_modificar.setEnabled(hay_seleccion)
        self.boton_cancelar.setEnabled(hay_seleccion)

    def _cancelar(self) -> None:
        """Punto #9.1.6 (homólogo de Reservas aisladas): pide
        confirmación explícita antes de cancelar, con los datos
        completos de la reserva (profesional/día/horario/ítem) en vez
        de cancelar directo sin preguntar nada."""
        reserva = self._fila_seleccionada()
        if reserva is None:
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(reserva["IdProfesional"])
        nombre_profesional = _texto_profesional(profesional) if profesional else "?"
        dia_semana = fecha_a_dia_semana(date.fromisoformat(reserva["Fecha"]))
        confirmacion = QMessageBox.question(
            self, "Cancelar reserva",
            f"¿Cancelar la reserva extraordinaria de {nombre_profesional} el {dia_semana} "
            f"{_fmt_fecha(reserva['Fecha'])} de {_fmt_horario(reserva['HoraInicio'], reserva['HoraFin'])} "
            f"({reserva['ItemExtraordinario']})?",
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return
        if self._cancelar_registro(reserva, "Cancelar reserva"):
            self.combo_profesional.setFocus()

    def _modificar_seleccionada(self) -> None:
        """Punto #9.1.4 (homólogo de Reservas regulares/aisladas):
        reusa `_DialogoModificarReservaAislada`/`modificar_reserva_
        aislada` (ya armados genéricos sobre `EsExtraordinaria`, ver
        Reservas aisladas) — edita la fila EXISTENTE (horario, ítem y
        monto) sin cancelarla ni precargar el formulario de alta."""
        reserva = self._fila_seleccionada()
        if reserva is None:
            QMessageBox.warning(self, "Modificar reserva", "Elegí una fila de la tabla para modificar.")
            return
        dialogo = _DialogoModificarReservaAislada(self.conn, reserva, parent=self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            advertencias = modificar_reserva_aislada(
                self.conn, reserva["IdReservaAislada"], hora_inicio=dialogo.hora_inicio,
                hora_fin=dialogo.hora_fin, item_extraordinario=dialogo.item_extraordinario,
                monto_extraordinario=dialogo.monto_extraordinario,
            )
        except ConflictoBloqueanteError as error:
            # Pedido explícito de la clienta ("lo más sagrado de este
            # sistema"): alerta bloqueante con el detalle exacto, sin
            # ofrecer modificar la reserva de todos modos.
            QMessageBox.warning(self, "Conflicto de horarios", str(error))
            return
        except ValueError as error:
            QMessageBox.warning(self, "Modificar reserva", str(error))
            return
        self.conn.commit()
        regenerar_snapshot_si_corresponde(self.conn, reserva["Fecha"][:7])
        _regenerar_segun_periodo_imputado(self.conn, reserva["IdProfesional"], reserva["PeriodoImputado"])
        self._copiar_mensaje_detalle(reserva["IdProfesional"])
        if advertencias:
            QMessageBox.information(
                self, "Reserva modificada", "Reserva modificada con avisos:\n" + "\n".join(advertencias),
            )
        else:
            QMessageBox.information(self, "Modificar reserva", "Reserva modificada con éxito.")
        self.actualizar()

    def _resetear_formulario(self) -> None:
        self.combo_profesional.setCurrentIndex(0)
        if self.combo_localidad.count():
            self.combo_localidad.setCurrentIndex(0)
        self._cargar_edificios()
        self.spin_desde.setValue(9)
        self.spin_hasta.setValue(10)
        hoy = fecha_actual(self.conn)
        self.campo_fecha.setDate(QDate(hoy.year, hoy.month, hoy.day))
        # Pedido explícito de la clienta: "que el valor por defecto
        # precargado sea 'Reserva extraordinaria'" — antes quedaba
        # vacío (solo el placeholder gris "Qué se está cobrando").
        self.campo_item.setText("Reserva extraordinaria")
        self.spin_monto.setValue(0)
        # Pedido explícito de la clienta: que el foco vuelva al inicio de
        # la cadena al cargar una reserva — mismo criterio que Reservas
        # aisladas, que ya lo hace acá mismo (`_resetear_formulario`, no
        # en `_crear`, para que valga también para F3/`reiniciar`).
        self.combo_profesional.setFocus()

    def actualizar(self) -> None:
        id_profesional_filtro = self.combo_profesional.currentData()
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        todas = [r for r in obtener_repositorio(self.conn, "ReservaAislada").listar() if r["EsExtraordinaria"]]
        if id_profesional_filtro is not None:
            todas = [r for r in todas if r["IdProfesional"] == id_profesional_filtro]
        if self.check_ver_historial.isChecked():
            filtradas = todas
        else:
            hoy = fecha_actual(self.conn)
            primer_dia = primer_dia_mes(hoy.year, hoy.month).isoformat()
            filtradas = [r for r in todas if r["Fecha"] >= primer_dia]

        filas: list[tuple[sqlite3.Row, sqlite3.Row | None, sqlite3.Row | None]] = []
        for r in filtradas:
            profesional = repo_profesional.obtener(r["IdProfesional"])
            consultorio = self.conn.execute(
                "SELECT c.NumeroConsultorio, u.Departamento, e.Nombre AS NombreEdificio, "
                "loc.Localidad AS DomicilioLocalidad FROM Consultorio c "
                "JOIN Unidad u ON u.IdUnidad = c.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
                "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad WHERE c.IdConsultorio = ?",
                (r["IdConsultorio"],),
            ).fetchone()
            filas.append((r, profesional, consultorio))
        # Orden por defecto ascendente (pedido explícito de la clienta:
        # "las reservas tienen que aparecer por orden de fecha, lo mas
        # próximo arriba") — antes quedaba descendente (la fecha más
        # lejana en el tiempo primero).
        filas.sort(key=lambda t: (t[0]["Fecha"], t[0]["HoraInicio"]))
        if self._orden.columna is not None:
            filas.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        self._reservas = [t[0] for t in filas]

        self.tabla.setRowCount(len(filas))
        for fila_idx, (r, profesional, consultorio) in enumerate(filas):
            self.tabla.setItem(fila_idx, 0, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            self.tabla.setItem(
                fila_idx, 1,
                QTableWidgetItem((consultorio["DomicilioLocalidad"] or "(Sin localidad)") if consultorio else "?"),
            )
            self.tabla.setItem(fila_idx, 2, QTableWidgetItem(consultorio["NombreEdificio"] if consultorio else "?"))
            self.tabla.setItem(
                fila_idx, 3, item_centrado(consultorio["Departamento"] if consultorio else "?"),
            )
            self.tabla.setItem(
                fila_idx, 4, item_centrado(str(consultorio["NumeroConsultorio"]) if consultorio else "?"),
            )
            self.tabla.setItem(fila_idx, 5, QTableWidgetItem(fecha_a_dia_semana(date.fromisoformat(r["Fecha"]))))
            self.tabla.setItem(fila_idx, 6, item_centrado(_fmt_fecha(r["Fecha"])))
            # "Horario" (pedido explícito de la clienta): termina con
            # "hs" ("9:00 a 10:00hs") y queda alineado a la derecha
            # (`item_numero`, mismo criterio que cualquier columna
            # numérica) — no se toca `_fmt_horario` en sí (compartida
            # con el resto de las tablas de Reservas, que no pidieron
            # este cambio), se le agrega el sufijo acá nomás, al armar
            # la celda.
            self.tabla.setItem(
                fila_idx, 7, item_numero(f"{_fmt_horario(r['HoraInicio'], r['HoraFin'])}hs"),
            )
            self.tabla.setItem(fila_idx, 8, QTableWidgetItem(r["ItemExtraordinario"] or ""))
            self.tabla.setItem(fila_idx, 9, item_numero(formatear_moneda(r["MontoExtraordinario"] or 0.0)))
            self.tabla.setItem(fila_idx, 10, QTableWidgetItem(r["Estado"]))
            self.tabla.setItem(fila_idx, 11, QTableWidgetItem(r["PeriodoImputado"] or ""))
        _ajustar_columnas(self.tabla)
        # Pedido explícito de la clienta, ronda de unificación del check
        # en todas las pantallas con grilla: al tildar "Ver reservas
        # anteriores (historial completo)" (que pasa a mostrar TODO, ver
        # arriba), la tabla queda parada en el primer registro del mes en
        # curso en vez de arrancar escroleada en lo más viejo — mismo
        # mecanismo que ya usa Reservas aisladas, acá anclado al mes en
        # curso (el criterio de ESTA pantalla) en vez de a hoy exacto.
        # Solo tiene sentido con el orden por defecto (fecha/hora) — un
        # click en un encabezado de columna cambia el criterio de orden.
        if self.check_ver_historial.isChecked() and self._orden.columna is None:
            hoy = fecha_actual(self.conn)
            primer_dia = primer_dia_mes(hoy.year, hoy.month).isoformat()
            indice = next((i for i, (r, _, _) in enumerate(filas) if r["Fecha"] >= primer_dia), None)
            if indice is not None:
                self.tabla.scrollToItem(self.tabla.item(indice, 0), QAbstractItemView.ScrollHint.PositionAtTop)
        self._actualizar_botones()

    def _reajustar_ancho_tabla(self) -> None:
        """Se llama sola cada vez que `self.tabla` cambia de tamaño
        (`_TablaConAnchoDinamico`), no solo al refrescar los datos —
        para que el reparto del ancho sobrante (`_ajustar_columnas`) se
        recalcule si se redimensiona la ventana."""
        if self.tabla.columnCount() == 0:
            return
        _ajustar_columnas(self.tabla)

    @staticmethod
    def _clave_orden(columna: int):
        claves = {
            0: lambda t: clave_orden_codigo(_texto_profesional(t[1])) if t[1] else ("", -1, ""),
            1: lambda t: (t[2]["DomicilioLocalidad"] or "") if t[2] else "",
            2: lambda t: (t[2]["NombreEdificio"] or "") if t[2] else "",
            3: lambda t: (t[2]["Departamento"] or "") if t[2] else "",
            4: lambda t: (t[2]["NumeroConsultorio"] if t[2] else 0),
            5: lambda t: date.fromisoformat(t[0]["Fecha"]).weekday(),
            6: lambda t: t[0]["Fecha"],
            7: lambda t: t[0]["HoraInicio"],
            8: lambda t: t[0]["ItemExtraordinario"] or "",
            9: lambda t: t[0]["MontoExtraordinario"] or 0.0,
            10: lambda t: t[0]["Estado"],
            11: lambda t: t[0]["PeriodoImputado"] or "",
        }
        return claves[columna]
