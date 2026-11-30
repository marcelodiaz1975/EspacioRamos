"""Oferta de consultorios (Etapa 9, motor ad-hoc `app.negocio.oferta_busqueda`):
arma una búsqueda para un profesional puntual y genera el PDF o el texto de
WhatsApp con las alternativas encontradas, siempre resuelta contra la
disponibilidad vigente en el momento — no se guarda ningún historial de
búsquedas (decisión de la clienta: "búsqueda realizada es búsqueda
terminada", si hace falta se vuelve a generar en el momento).

Un documento puede tener varias franjas (una por cada característica de
búsqueda distinta, p. ej. "lunes y miércoles de mañana" + "viernes de
tarde"): el formulario arma UNA franja por vez y "Agregar franja" la suma
a la lista de la búsqueda actual, con su combinación con la próxima franja
(O: alcanza con que cualquiera tenga cobertura; Y: forman un paquete que
se ofrece entero o no se ofrece nada de él — ver
`app.negocio.oferta_busqueda.resolver_busquedas_documento`). Si no se
agrega ninguna franja explícita, "Generar" usa directo lo cargado en el
formulario como franja única (cubre el caso más común sin pasos de más).

Antes de generar, se muestra una previsualización
(`_DialogoPrevisualizacion`) con todas las alternativas encontradas y un
casillero por opción para destildar puntualmente las que no se quieran
ofrecer (p. ej. porque se prefiere guardar ese consultorio libre para
otro profesional) sin descartar el resto de la búsqueda.

En el lugar donde antes vivía el historial va la grilla operativa
(`GrillaOperativaWidget`) como referencia visual mientras se arma la
búsqueda, con sus propios filtros — el modo (regular/aislada) queda
fijado según el "Tipo de búsqueda" elegido, igual criterio que las
solapas de Reservas. El formulario no se resetea solo: lo cargado queda
tal cual si se sale de la pantalla y se vuelve a entrar (el widget sigue
vivo en memoria), y "Nueva búsqueda" es la única forma de limpiarlo a
propósito.

Reordenamiento de formularios (Excel de la clienta): dejó de ser una
pantalla propia del menú y pasó a ser la solapa "Oferta de consultorios"
de "Disponibilidad" (`_PanelOferta`, junto a "Lista de espera" y
"Archivos para enviar" — ver `disponibilidad.py`). Por eso ya no tiene
título Nivel 1 ni su propio `QTabWidget` externo — mismo criterio que el
resto de los merges de esta reorganización; mantiene su `QScrollArea`
interno (mismo criterio que `_PanelCampos`/`_PanelGestorArchivos`)."""
from __future__ import annotations

import math
import sqlite3

import shiboken6
from PySide6.QtCore import QDate, QLocale, Qt, QTimer
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import (
    QApplication,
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
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.gui.pantallas.reservas import _opciones_profesional_con_categoria
from app.gui.widgets.eliminar_tecla import instalar_eliminar_con_tecla
from app.gui.widgets.fecha import aplicar_color_sabado_negro, instalar_flechas_cambian_fecha_completa
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.grilla_operativa import (
    GrillaOperativaWidget,
    _agregar_item_todos,
    _corregir_seleccion_todos,
    _FiltroColapsable,
    _ids_reales,
    _ids_seleccionados,
    _lista_multiseleccion,
    _seleccionar_todos,
)
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional, repoblar_combo_profesional
from app.gui.widgets.spin_monto import SpinMontoSimple
from app.negocio.archivos_generados import SUBCARPETA_OFERTA, carpeta_archivos_varios
from app.negocio.dias import DIAS_SEMANA
from app.negocio.oferta_busqueda import (
    COMBINAR_MISMA_UNIDAD,
    COMBINAR_MISMO_EDIFICIO,
    SIN_COMBINAR,
    TAMANOS_CONSULTORIO,
    TIPO_AISLADA,
    TIPO_REGULAR,
    Busqueda,
    CriteriosGlobales,
    fecha_fin_default,
    fecha_inicio_default,
)
from app.negocio.oferta_busqueda_texto import (
    COMENTARIO_ALTERNATIVAS_OFRECIDAS,
    COMENTARIO_RESERVAS_AISLADAS,
    COMENTARIO_RESERVAS_REGULARES,
    avisos_para_documento,
    opciones_a_destildar_por_bloque,
    previsualizar_documento,
    resumen_busqueda,
)
from app.negocio.oferta_busqueda_whatsapp import generar_texto_oferta_busqueda
from app.pdf.estilos import clave_orden_unidad
from app.pdf.oferta_busqueda_pdf import generar_pdf_oferta_busqueda

_TAMANOS = [("Cualquier tamaño", None)] + [(t, t) for t in TAMANOS_CONSULTORIO]
_ANCHO_BOTON_ACCION = 220  # Generar PDF / Generar texto WhatsApp / Nueva búsqueda, los tres iguales
# "Agregar franja a la búsqueda"/"Quitar franja seleccionada" (columna 1):
# padding vertical reducido, mismo criterio puntual que `_ESTILO_BOTON_
# COMPACTO` de Reservas — un override de estilo solo para estos dos
# botones, sin tocar `estilos.py`. Objetivo: que terminen a la altura
# donde hoy (antes de esta ronda de compresión) termina "Alcanza con esta
# franja sola (O)" — el resto de la columna 1 se achica (combo reubicado,
# checks de sillones/placard sacados) para dejarle a estos dos botones el
# mismo lugar que ya tenían, sin que la columna crezca más allá de eso.
_ESTILO_BOTON_COMPACTO_FRANJA = "padding: 3px 16px;"
_ANCHO_PANEL_FILTROS_GRILLA = 280  # baja desde 355: con las 4 columnas de la ronda D, un ancho fijo mayor le sacaba lugar a la grilla (columna 4) y forzaba scroll horizontal de toda la pantalla
# Medidos con un script de geometría: agrandan un poco la muestra de color y
# la letra de "Referencias de colores" (antes compactada a 2 columnas, ver
# más abajo) para que la leyenda llegue de verdad al pie de la columna de
# Filtros — un residuo de 3px (irreductible, confirmado probando varios
# valores: crece la leyenda Y la columna de al lado por igual, el gap no se
# cierra) queda como el mismo tipo de resto imperceptible ya aceptado en
# otras rondas de esta revisión. Regular tiene 8 referencias, Aislada 6 —
# con menos filas para repartir el mismo alto, Aislada necesita una muestra
# y una letra más grandes todavía para llegar al mismo pie (ver
# `_ajustar_tamano_leyenda`, que aplica el juego de valores que corresponda
# cada vez que cambia "Tipo de búsqueda").
#
# La letra baja de 13/15 a 12/11 (pedido explícito de la clienta: texto
# "cortado" en algunas referencias) — de paso destapó el bug real detrás de
# ese recorte, no el tamaño de letra en sí: `fijar_ancho_etiqueta_leyenda`
# asumía 220px de ancho real para la etiqueta, mientras el ancho REAL
# renderizado (medido con un script de geometría, estable entre Regular y
# Aislada porque solo depende de `_ANCHO_PANEL_FILTROS_GRILLA`, no de la
# letra) es 186px — con 220 de más, `QFontMetrics.boundingRect` calculaba
# menos líneas de wrap de las que el texto necesitaba de verdad a su ancho
# real, dejando corta la última línea de las descripciones más largas
# ("Reservado a futuro + aislada confirmada este mes.", que a 220px wrapea
# a 2 líneas pero a 186px necesita 3). Con el ancho corregido a 186 el
# recorte ya no aparece con NINGÚN tamaño de letra — bajar la letra además
# (lo que pidió la clienta) evita que la mayoría de las descripciones largas
# lleguen a necesitar ese tercer renglón, dejando la leyenda más compacta y
# despejada. Los `_AJUSTE_ALTO_MUESTRA_LEYENDA_*` se volvieron a medir desde
# cero con el ancho ya corregido y la letra ya más chica (no alcanza con
# reusar los valores de la ronda anterior: con el ancho real bien calculado,
# el alto que cada descripción necesita de verdad cambia).
_AJUSTE_ALTO_MUESTRA_LEYENDA_REGULAR = 33
_TAMANO_FUENTE_LEYENDA_REGULAR = 12
_AJUSTE_ALTO_MUESTRA_LEYENDA_AISLADA = 54
_TAMANO_FUENTE_LEYENDA_AISLADA = 11
_AJUSTE_EXTRA_MUESTRA_PARES = 9  # pedido de la clienta: los días siempre de a pares, ver _ajustar_tamano_leyenda
# Ancho de la muestra de color en modo `compacta=True` (`LeyendaColores.
# hacer_compacta`, 2 columnas de referencias) — pedido explícito de la
# clienta sobre esta vuelta ("los cuadraditos, y la fuente también
# reducila, de manera que estén dos por línea"), reemplaza a la versión
# grande (40px) de rondas anteriores. Los `_AJUSTE_ALTO_MUESTRA_LEYENDA_*`
# de arriba se volvieron a medir desde cero para este modo compacto, con
# un script de geometría (`self.grilla._panel_filtros.sizeHint()` después
# de `updateGeometry()` — bajo la plataforma offscreen, `sizeHint()` no
# refleja un cambio de tamaño de la leyenda sin ese llamado de más) hasta
# que el panel de Filtros llega aproximadamente a la misma altura que el
# formulario de la columna 1, ya recortado (ver _armar_ui).
_ANCHO_MUESTRA_LEYENDA_COMPACTA = 28

_DIAS_BUSQUEDA = DIAS_SEMANA[:6]  # de acuerdo a los parámetros del sistema: reservas de lunes a sábado
_CATEGORIAS_TODAS = ("R", "A", "B", "E", "X", "C")

_COMBINACIONES = [
    ("Sin combinación de consultorios", SIN_COMBINAR),
    ("Combinar, misma unidad", COMBINAR_MISMA_UNIDAD),
    ("Combinar, mismo edificio", COMBINAR_MISMO_EDIFICIO),
]
_UNION_FRANJAS = [
    ("Alcanza con esta franja sola (O)", "O"),
    ("Hace falta también la próxima (Y)", "Y"),
]


class _SpinHora(QDoubleSpinBox):
    """QDoubleSpinBox que se muestra como horario ("12:00hs", "9:30hs")
    en vez del decimal con punto que arrastra Qt por defecto — sigue
    siendo el mismo float por dentro (9.5 = 9:30) que espera
    `app.negocio.oferta_busqueda.Busqueda`, mismo criterio que
    `_SpinMonto` en Pagos."""

    def textFromValue(self, value: float) -> str:  # noqa: N802 (nombre impuesto por Qt)
        horas = int(value)
        minutos = round((value - horas) * 60)
        return f"{horas}:{minutos:02d}hs"

    def valueFromText(self, text: str) -> float:  # noqa: N802
        texto = text.strip().lower().replace("hs", "").strip()
        if ":" in texto:
            horas_str, minutos_str = texto.split(":", 1)
            try:
                return float(horas_str or 0) + float(minutos_str or 0) / 60
            except ValueError:
                return 0.0
        try:
            return float(texto) if texto else 0.0
        except ValueError:
            return 0.0

    def validate(self, text: str, pos: int):  # noqa: N802
        return (QValidator.State.Acceptable, text, pos)


class _DialogoTexto(QDialog):
    """Muestra el texto de WhatsApp generado, listo para copiar."""

    def __init__(self, texto: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Texto para WhatsApp")
        self.resize(520, 480)
        layout = QVBoxLayout(self)
        campo = QPlainTextEdit()
        campo.setPlainText(texto)
        campo.setReadOnly(True)
        layout.addWidget(campo)
        boton_copiar = QPushButton("Copiar al portapapeles")
        boton_copiar.clicked.connect(lambda: QApplication.clipboard().setText(texto))
        layout.addWidget(boton_copiar)
        boton_cerrar = QPushButton("Cerrar")
        boton_cerrar.clicked.connect(self.accept)
        layout.addWidget(boton_cerrar)


_COMENTARIOS_DISPONIBLES = [
    (COMENTARIO_RESERVAS_REGULARES, "Reservas regulares"),
    (COMENTARIO_RESERVAS_AISLADAS, "Reservas aisladas"),
    (COMENTARIO_ALTERNATIVAS_OFRECIDAS, "Alternativas ofrecidas"),
]


class _DialogoPrevisualizacion(QDialog):
    """Muestra las alternativas encontradas (ya con la combinación Y/O
    entre franjas aplicada) con un casillero por opción: destildar una la
    deja afuera del documento sin descartar el resto de la búsqueda. El
    texto de cada fila siempre identifica la ubicación completa
    (Localidad/Edificio/Unidad/Consultorio), sin importar "Identificar
    unidad/consultorio" — ver `previsualizar_documento`.

    Pedido explícito de la clienta, agregado en la misma pantalla:
    - "Seleccionar solo una opción por bloque" (debajo de la lista):
      auto-destilda las opciones superpuestas de menor extensión dentro
      de cada día (ver `opciones_a_destildar_por_bloque`) — se puede
      revertir a mano volviendo a tildar una fila, no es un filtro que
      se reaplique solo.
    - Cuadro "Comentarios a incluír" (arriba de los botones): los tres
      comentarios fijos de "Textos del sistema", todos destildados por
      defecto — solo entra al documento final el que esté tildado en
      esta generación puntual.
    - Debajo de esos tres, un cuadro de texto libre ("Comentario libre")
      para un comentario puntual de ESTA generación (pedido explícito de
      la clienta: "un cuadro de texto libre para agregar un comentario
      al final del archivo o del texto generado como si fuera un punto
      como los tres checks que están prefijados") — a diferencia de los
      tres fijos, no se guarda en "Textos del sistema" ni se recuerda de
      una búsqueda a la siguiente: vacío por defecto, se escribe de
      cero cada vez."""

    def __init__(self, filas: list[tuple[int, int, int, str, float, float]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Previsualización de la oferta")
        self.resize(560, 560)
        self._filas = filas
        layout = QVBoxLayout(self)

        if not filas:
            layout.addWidget(QLabel("No se encontraron alternativas para los criterios cargados."))
            self.lista = None
            self.casilla_una_opcion_por_bloque = None
        else:
            layout.addWidget(QLabel("Destildá las opciones que no querés ofrecer:"))
            self.lista = QListWidget()
            for _, _, _, texto, _, _ in filas:
                item = QListWidgetItem(texto)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked)
                self.lista.addItem(item)
            layout.addWidget(self.lista, stretch=1)

            self.casilla_una_opcion_por_bloque = QCheckBox("Seleccionar solo una opción por bloque")
            self.casilla_una_opcion_por_bloque.toggled.connect(self._al_tildar_una_opcion_por_bloque)
            layout.addWidget(self.casilla_una_opcion_por_bloque)

        cuadro_comentarios = QGroupBox("Comentarios a incluír")
        layout_comentarios = QVBoxLayout(cuadro_comentarios)
        self._casillas_comentario: dict[str, QCheckBox] = {}
        for clave, etiqueta in _COMENTARIOS_DISPONIBLES:
            casilla = QCheckBox(etiqueta)
            self._casillas_comentario[clave] = casilla
            layout_comentarios.addWidget(casilla)
        layout_comentarios.addWidget(QLabel("Comentario libre:"))
        self.campo_comentario_libre = QPlainTextEdit()
        self.campo_comentario_libre.setFixedHeight(60)
        layout_comentarios.addWidget(self.campo_comentario_libre)
        layout.addWidget(cuadro_comentarios)

        fila_botones = QHBoxLayout()
        boton_confirmar = QPushButton("Confirmar y generar")
        boton_confirmar.setObjectName("botonPrimario")
        boton_confirmar.clicked.connect(self.accept)
        boton_cancelar = QPushButton("Cancelar")
        boton_cancelar.clicked.connect(self.reject)
        fila_botones.addWidget(boton_confirmar)
        fila_botones.addWidget(boton_cancelar)
        layout.addLayout(fila_botones)

    def _al_tildar_una_opcion_por_bloque(self, activado: bool) -> None:
        """Acción de una sola vía (pedido de la clienta — ver empate más
        abajo): al tildarse, destilda las opciones perdedoras de cada
        grupo superpuesto; destildar este check NO revierte lo ya
        auto-destildado, para no pisar un ajuste manual posterior."""
        if not activado or self.lista is None:
            return
        destildar = opciones_a_destildar_por_bloque(self._filas)
        for i, fila in enumerate(self._filas):
            if fila[:3] in destildar:
                self.lista.item(i).setCheckState(Qt.CheckState.Unchecked)

    def excluidas(self) -> set[tuple[int, int, int]]:
        if self.lista is None:
            return set()
        excluidas = set()
        for i in range(self.lista.count()):
            if self.lista.item(i).checkState() != Qt.CheckState.Checked:
                excluidas.add(self._filas[i][:3])
        return excluidas

    def comentarios_incluidos(self) -> set[str]:
        return {clave for clave, casilla in self._casillas_comentario.items() if casilla.isChecked()}

    def comentario_libre(self) -> str:
        return self.campo_comentario_libre.toPlainText().strip()


class _PanelOferta(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._franjas: list[Busqueda] = []
        self._armar_ui()
        self._cargar_profesionales()
        self._cargar_localidades()

    def _armar_ui(self) -> None:
        splitter = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        # Margen superior +6px (9 -> 15) para que "Profesional" arranque a
        # la misma altura que "Localidad" (primer filtro del panel de
        # Filtros de la grilla, sin título desde este cambio) — valor
        # medido con un script de geometría, no a ojo. Mismo motivo que
        # `_ALTO_TITULO_FILTROS` en Reservas, con un valor distinto
        # porque acá `form` parte de los márgenes default de Qt (9px) en
        # vez de 0.
        form.setContentsMargins(9, 15, 9, 9)
        # Pedido explícito de la clienta: todavía quedaba una barra de
        # scroll vertical mínima en esta solapa — el formulario (columna
        # 1, con ~20 campos entre labels/combos/checks) es la columna más
        # alta de las cuatro y la que termina fijando cuánto mide el
        # contenido completo. El espaciado nativo de Qt entre cada ítem
        # (6px, sin fijar hasta ahora) nunca tuvo un valor propio acá —
        # mismo criterio ya aplicado en Reservas (`_ESPACIADO_FORM`, 4px
        # en vez de 6) para recuperar unos milímetros de alto sin
        # amontonar los campos entre sí.
        form.setSpacing(4)

        self.combo_profesional = QComboBox()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._al_cambiar_profesional)
        form.addWidget(QLabel("Profesional"))
        form.addWidget(self.combo_profesional)

        self.combo_tipo = QComboBox()
        self.combo_tipo.addItem("Regular", TIPO_REGULAR)
        self.combo_tipo.addItem("Aislada", TIPO_AISLADA)
        self.combo_tipo.currentIndexChanged.connect(self._al_cambiar_tipo)
        form.addWidget(QLabel("Tipo de búsqueda"))
        form.addWidget(self.combo_tipo)

        fila_fechas = QHBoxLayout()
        self.campo_fecha_desde = QDateEdit()
        self.campo_fecha_desde.setCalendarPopup(True)
        self.campo_fecha_desde.setLocale(QLocale(QLocale.Language.Spanish))
        self.campo_fecha_desde.setDisplayFormat("ddd dd-MM-yyyy")
        aplicar_color_sabado_negro(self.campo_fecha_desde)
        instalar_flechas_cambian_fecha_completa(self.campo_fecha_desde)
        self.campo_fecha_hasta = QDateEdit()
        self.campo_fecha_hasta.setCalendarPopup(True)
        self.campo_fecha_hasta.setLocale(QLocale(QLocale.Language.Spanish))
        self.campo_fecha_hasta.setDisplayFormat("ddd dd-MM-yyyy")
        aplicar_color_sabado_negro(self.campo_fecha_hasta)
        instalar_flechas_cambian_fecha_completa(self.campo_fecha_hasta)
        fila_fechas.addWidget(QLabel("Desde"))
        fila_fechas.addWidget(self.campo_fecha_desde)
        fila_fechas.addStretch()
        # "Hasta" nomás (antes "Hasta (solo Aislada)") — pedido explícito
        # de la clienta, el comportamiento no cambia: sigue deshabilitado
        # (gris) en modo Regular, ver `_al_cambiar_tipo`.
        fila_fechas.addWidget(QLabel("Hasta"))
        fila_fechas.addWidget(self.campo_fecha_hasta)
        fila_fechas.addStretch()
        form.addLayout(fila_fechas)

        form.addWidget(QLabel("Localidad"))
        self.lista_localidad = _lista_multiseleccion()
        self.lista_localidad.itemSelectionChanged.connect(self._cargar_edificios)
        self._filtro_localidad = _FiltroColapsable(self.lista_localidad)
        form.addWidget(self._filtro_localidad)

        form.addWidget(QLabel("Edificio"))
        self.lista_edificio = _lista_multiseleccion()
        self.lista_edificio.itemSelectionChanged.connect(self._cargar_unidades)
        self._filtro_edificio = _FiltroColapsable(self.lista_edificio)
        form.addWidget(self._filtro_edificio)

        form.addWidget(QLabel("Unidad"))
        self.lista_unidad = _lista_multiseleccion()
        self.lista_unidad.itemSelectionChanged.connect(self._unidad_seleccion_cambio)
        self._filtro_unidad = _FiltroColapsable(self.lista_unidad)
        form.addWidget(self._filtro_unidad)

        form.addWidget(QLabel("Días"))
        contenedor_dias = QWidget()
        grid_dias = QGridLayout(contenedor_dias)
        grid_dias.setContentsMargins(0, 0, 0, 0)
        self._checks_dia: dict[str, QCheckBox] = {}
        # En una sola tanda de filas (mitad arriba, mitad abajo) en vez de
        # una lista vertical larga — más legible. Se arma para la cantidad
        # de días que haya en `_DIAS_BUSQUEDA`, así que si el día domingo
        # se suma más adelante como opción de reserva, esto se adapta solo
        # (7 días -> 4 arriba y 3 abajo) sin tocar el layout a mano.
        columnas = math.ceil(len(_DIAS_BUSQUEDA) / 2)
        for i, dia in enumerate(_DIAS_BUSQUEDA):
            check = QCheckBox(dia)
            self._checks_dia[dia] = check
            grid_dias.addWidget(check, i // columnas, i % columnas)
        form.addWidget(contenedor_dias)

        fila_horario = QHBoxLayout()
        self.spin_desde = _SpinHora()
        self.spin_desde.setRange(0, 23)
        self.spin_desde.setValue(9)
        self.spin_hasta = _SpinHora()
        self.spin_hasta.setRange(1, 24)
        self.spin_hasta.setValue(12)
        fila_horario.addWidget(QLabel("Desde"))
        fila_horario.addWidget(self.spin_desde)
        fila_horario.addStretch()
        fila_horario.addWidget(QLabel("Hasta"))
        fila_horario.addWidget(self.spin_hasta)
        fila_horario.addStretch()
        form.addLayout(fila_horario)

        fila_horas_minimas = QHBoxLayout()
        self.casilla_horas_minimas = QCheckBox("Cantidad de horas dentro del rango\n(en vez del rango completo)")
        self.spin_horas_minimas = QDoubleSpinBox()
        self.spin_horas_minimas.setRange(0.5, 24)
        self.spin_horas_minimas.setValue(1)
        self.spin_horas_minimas.setEnabled(False)
        self.casilla_horas_minimas.toggled.connect(self.spin_horas_minimas.setEnabled)
        fila_horas_minimas.addWidget(self.casilla_horas_minimas)
        fila_horas_minimas.addWidget(self.spin_horas_minimas)
        form.addLayout(fila_horas_minimas)

        # "Combinación de consultorios" pierde su etiqueta propia y pasa
        # a vivir debajo del título de "Requisitos de búsqueda" (antes
        # "Características pedidas") — pedido explícito de la clienta,
        # para ganar la altura que ocupaba esa etiqueta suelta.
        form.addWidget(QLabel("Requisitos de búsqueda"))
        self.combo_combinacion = QComboBox()
        for etiqueta, valor in _COMBINACIONES:
            self.combo_combinacion.addItem(etiqueta, valor)
        # Pedido explícito de la clienta: arranca en "Sin combinación de
        # consultorios" (antes "Combinar, mismo edificio") — el caso más
        # común es buscar un consultorio que cubra todo el pedido solo,
        # no uno que ya arranque combinando.
        self.combo_combinacion.setCurrentIndex(0)
        form.addWidget(self.combo_combinacion)

        self.casilla_ventana = QCheckBox("Con ventana")
        self.casilla_camilla = QCheckBox("Apto camilla")
        self.casilla_tamano = QCheckBox("Tamaño")
        self.combo_tamano = QComboBox()
        for etiqueta, valor in _TAMANOS:
            self.combo_tamano.addItem(etiqueta, valor)
        self.combo_tamano.setEnabled(False)
        self.casilla_tamano.toggled.connect(self.combo_tamano.setEnabled)
        self.casilla_valor_maximo = QCheckBox("Valor máximo por hora regular")
        self.spin_valor_maximo = SpinMontoSimple()
        self.spin_valor_maximo.setRange(0, 10_000_000)
        self.spin_valor_maximo.setEnabled(False)
        self.casilla_valor_maximo.toggled.connect(self.spin_valor_maximo.setEnabled)
        # Grilla de 2 columnas, checkbox de a pares por fila. "Con
        # sillones"/"Con placard" se sacan (pedido explícito de la
        # clienta, para ganar altura) — quedan Ventana/Camilla arriba y
        # Tamaño/Valor máximo abajo, cada uno junto a su propio selector.
        self._grid_caracteristicas = grid_caracteristicas = QGridLayout()
        grid_caracteristicas.addWidget(self.casilla_ventana, 0, 0)
        grid_caracteristicas.addWidget(self.casilla_camilla, 0, 1)
        grid_caracteristicas.addWidget(self.casilla_tamano, 1, 0)
        grid_caracteristicas.addWidget(self.combo_tamano, 1, 1)
        grid_caracteristicas.addWidget(self.casilla_valor_maximo, 2, 0)
        grid_caracteristicas.addWidget(self.spin_valor_maximo, 2, 1)
        form.addLayout(grid_caracteristicas)

        self.combo_union_franja = QComboBox()
        for etiqueta, valor in _UNION_FRANJAS:
            self.combo_union_franja.addItem(etiqueta, valor)
        form.addWidget(QLabel("Combinación con la próxima franja"))
        form.addWidget(self.combo_union_franja)

        # Reemplaza al viejo check único "Detalle reducido" (pedido
        # explícito de la clienta): dos checks en la misma línea,
        # activados por defecto. Desactivar "Identificar unidad"
        # desactiva de una "Identificar consultorio" también (no tiene
        # sentido identificar el consultorio sin identificar antes la
        # unidad que lo contiene) y la deja inhabilitada mientras tanto
        # — en ese estado el documento muestra solo días y horarios, sin
        # ubicación. Con "Identificar unidad" solo (sin "Identificar
        # consultorio") se reproduce el viejo "detalle reducido".
        self.casilla_identificar_unidad = QCheckBox("Identificar unidad")
        self.casilla_identificar_unidad.setChecked(True)
        self.casilla_identificar_consultorio = QCheckBox("Identificar consultorio")
        self.casilla_identificar_consultorio.setChecked(True)
        self.casilla_identificar_unidad.toggled.connect(self._al_desmarcar_identificar_unidad)
        fila_identificar = QHBoxLayout()
        fila_identificar.addWidget(self.casilla_identificar_unidad)
        fila_identificar.addWidget(self.casilla_identificar_consultorio)
        form.addLayout(fila_identificar)

        # "Agregar franja a la búsqueda"/"Quitar franja seleccionada" SE
        # CONSERVAN (corregido: una vuelta anterior los había sacado por
        # error, interpretando mal el pedido de la clienta — lo que pedía
        # era reducir la ALTURA de estos dos botones, no eliminarlos, para
        # que terminen a la altura de "Alcanza con esta franja sola (O)").
        # `_ESTILO_BOTON_COMPACTO_FRANJA` baja su padding vertical (mismo
        # criterio "override puntual de esta pantalla" que `_ESTILO_
        # BOTON_COMPACTO` de Reservas) para ganar la altura que antes se
        # intentó ganar sacándolos del todo.
        fila_franja = QHBoxLayout()
        self.boton_agregar_franja = QPushButton("Agregar franja\na la búsqueda")
        self.boton_agregar_franja.setStyleSheet(_ESTILO_BOTON_COMPACTO_FRANJA)
        self.boton_agregar_franja.clicked.connect(self._agregar_franja)
        self.boton_quitar_franja = QPushButton("Quitar franja\nseleccionada")
        self.boton_quitar_franja.setStyleSheet(_ESTILO_BOTON_COMPACTO_FRANJA)
        self.boton_quitar_franja.clicked.connect(self._quitar_franja_seleccionada)
        fila_franja.addWidget(self.boton_agregar_franja)
        fila_franja.addWidget(self.boton_quitar_franja)
        form.addLayout(fila_franja)
        splitter.addWidget(panel_form)

        # Segunda columna: "Franjas agregadas a esta búsqueda" + los tres
        # botones de acción, reubicados al pie. Pedido explícito de la
        # clienta sobre esta vuelta: el cuadro quedó "extremadamente
        # chico" con el alto fijo de la ronda anterior (~3 líneas) — se
        # revierte a `stretch=1` SIN tope (vuelve a crecer hasta el pie
        # de la columna, con su propio scroll para cuando hay más
        # franjas de las que entran) y se saca el `addStretch()` final
        # que antes empujaba el contenido hacia arriba. Con la lista
        # como único elemento flexible de esta columna, absorbe sola
        # cualquier alto de sobra que le imponga el `QSplitter` (que
        # ahora iguala las cuatro columnas a la más alta, la del
        # formulario, con los botones de franja ya restaurados al pie) —
        # los tres botones de abajo quedan empujados hasta el borde
        # inferior de la columna, terminando "Nueva búsqueda" a la misma
        # altura que "Agregar franja"/"Quitar franja" de la columna 1.
        panel_franjas = QWidget()
        # Pedido explícito de la clienta ("achicá la columna al mínimo
        # para darle más espacio a la visualización de la grilla"):
        # `setFixedWidth` (no solo un tope) para que esta columna no
        # pueda terminar más ancha de lo que en verdad necesita — el
        # ancho de los tres botones de abajo (fijo, `_ANCHO_BOTON_
        # ACCION`) sigue siendo lo que manda, pero el margen horizontal
        # del layout baja de los 9px default de Qt a 4px (mismo criterio
        # que `_ESPACIADO_FORM` en Reservas) para no regalarle más ancho
        # del necesario a la columna de al lado (la tercera, la de
        # Filtros de la grilla embebida, se deja sin tocar — ver
        # `_ANCHO_PANEL_FILTROS_GRILLA`).
        columna_franjas = QVBoxLayout(panel_franjas)
        columna_franjas.setContentsMargins(4, 9, 4, 9)
        panel_franjas.setFixedWidth(_ANCHO_BOTON_ACCION + 8)
        etiqueta_franjas = QLabel("Franjas agregadas a esta búsqueda")
        etiqueta_franjas.setWordWrap(True)
        columna_franjas.addWidget(etiqueta_franjas)
        self.lista_franjas = QListWidget()
        # Pedido explícito de la clienta: no se veía la línea del borde
        # izquierdo de este cuadro — el marco nativo `StyledPanel`
        # sunken (sin ningún `objectName`/QSS propio hasta ahora) queda
        # a merced de cómo cada estilo nativo dibuja ese marco, que en
        # la PC real de la clienta terminaba casi invisible de ese lado.
        # Mismo criterio que el resto de los cuadros importantes del
        # sistema (`QTableView`, `muestraLeyenda`, botones, combos): un
        # borde negro de 1px explícito por QSS (`estilos.py`,
        # `QListWidget#listaFranjas`), que no depende del estilo nativo
        # de la plataforma y se ve igual en los cuatro lados siempre.
        self.lista_franjas.setObjectName("listaFranjas")
        instalar_eliminar_con_tecla(self.lista_franjas, self._quitar_franja_seleccionada)
        columna_franjas.addWidget(self.lista_franjas, stretch=1)

        self.boton_pdf = QPushButton("Generar PDF")
        self.boton_pdf.setObjectName("botonSecundario")
        self.boton_pdf.clicked.connect(self._generar_pdf)
        self.boton_texto = QPushButton("Generar texto WhatsApp")
        self.boton_texto.setObjectName("botonSecundario")
        self.boton_texto.clicked.connect(self._generar_texto)
        self.boton_nueva = QPushButton("Nueva búsqueda")
        self.boton_nueva.setObjectName("botonPrimario")
        self.boton_nueva.clicked.connect(self._nueva_busqueda)
        for boton in (self.boton_pdf, self.boton_texto, self.boton_nueva):
            boton.setFixedWidth(_ANCHO_BOTON_ACCION)
            columna_franjas.addWidget(boton)
        splitter.addWidget(panel_franjas)

        self.grilla = GrillaOperativaWidget(self.conn)
        self.grilla.agrandar_panel_filtros(_ANCHO_PANEL_FILTROS_GRILLA)
        # `agrandar_panel_filtros` solo pone un TOPE (`setMaximumWidth`):
        # sin ningún stretch propio dentro del `QHBoxLayout` interno de la
        # grilla (`layout_principal`, filtros | grilla), este panel se
        # queda con su ancho natural (bastante más angosto que el tope,
        # ~190px) y toda la columna 4 (la grilla) se lleva el resto — acá
        # sí interesa que la columna de Filtros ocupe ese ancho de
        # verdad, para que "Referencias de colores" tenga sitio. Ancho
        # mínimo = ancho máximo lo deja fijo en ese valor.
        self.grilla._panel_filtros.setMinimumWidth(_ANCHO_PANEL_FILTROS_GRILLA)
        # Ancho real de la columna de texto de "Referencias de colores"
        # dentro de este panel de Filtros (contentsRect del QGroupBox de
        # la leyenda, descontando la columna de la muestra de color y el
        # espaciado de la grilla) — valor medido con un script de
        # geometría a partir de `_ANCHO_PANEL_FILTROS_GRILLA`, ver
        # `LeyendaColores.fijar_ancho_etiqueta` para el bug que resuelve
        # (sin esto, algunas descripciones largas quedaban recortadas
        # arriba y abajo en vez de mostrarse completas). Antes en 220 —
        # corregido a 186, el ancho REAL medido con `QLabel.width()` ya
        # renderizado (el mismo en Regular y en Aislada, no depende de la
        # letra): con 220 de más, algunas descripciones necesitaban un
        # renglón más de wrap del que se les calculaba, quedando cortas
        # justo esa última línea (bug real detectado al revisar el pedido
        # de "letras cortadas" de la clienta, ver el comentario de
        # `_TAMANO_FUENTE_LEYENDA_REGULAR` más arriba).
        self.grilla.fijar_ancho_etiqueta_leyenda(186)
        # Filtro de "Día de la semana" de la grilla embebida siempre de a
        # pares (`agrupar_dias_en_pares`, mismo método que ya usa
        # Reservas) — pedido explícito de la clienta sobre esta vuelta,
        # reemplaza al criterio anterior ("una sola columna salvo que el
        # sistema tenga domingo sumado a Días de grilla"). Con un total
        # impar de días (ej. si se suma domingo a `Configuracion.
        # DiasGrilla`), ese mismo método deja al último solo en su
        # propia fila, "al final", sin necesitar ningún caso especial.
        self._domingo_en_filtro_dia = "Domingo" in self.grilla._checks_dia
        self.grilla.agrupar_dias_en_pares()
        # "Referencias de colores" compacta (2 columnas, cuadraditos y
        # letra más chicos — mismo criterio `hacer_compacta()` que ya usa
        # Reservas) en vez de la versión grande de una sola columna —
        # pedido explícito de la clienta, para que la columna de Filtros
        # (3) llegue a la misma altura que el resto del formulario sin
        # necesitar tanto alto.
        self.grilla.mostrar_leyenda_colores(compacta=True)
        # Sin título (antes "Grilla semanal") — pedido explícito de la
        # clienta, mismo criterio que Reservas (`fijar_titulo_filtros("")`).
        self.grilla.fijar_titulo_filtros("")
        # La grilla (tabla de horarios) vuelve al comportamiento DEFAULT
        # de `GrillaOperativaWidget` (stretch=1, "Detalle" con su alto
        # máximo fijo de siempre) — antes esta pantalla llamaba
        # `dar_stretch_a_detalle()` para que "Detalle" absorbiera el
        # alto de sobra; pedido explícito de la clienta sobre esta
        # vuelta ("la grilla comé altura del cuadro de detalle"): ahora
        # es la GRILLA la que crece con cualquier alto de sobra, y
        # "Detalle" se queda en su tamaño chico de siempre. Sin ningún
        # llamado a `dar_stretch_a_detalle`/`achicar_detalle` acá.
        # Sin la etiqueta "Visualización:" (el combo queda solo,
        # deshabilitado — acá siempre lo maneja "Tipo de búsqueda", ver
        # `_al_cambiar_tipo`) — pedido explícito de la clienta: esa fila
        # (Período + Visualización) era la que fijaba el ancho mínimo de
        # esta columna, más ancha que lo que la tabla en sí necesita
        # (que ya scrollea sola), forzando scroll horizontal de toda la
        # pantalla en vez de solo de la grilla.
        self.grilla.quitar_etiqueta_visualizacion()
        # La grilla queda más angosta acá que en el resto de los usos de
        # este widget, así que necesita scroll horizontal para mostrar los
        # seis días — sin esto, la barra le come al viewport de la tabla
        # el alto de su propia altura al aparecer, tapando la última fila
        # (el horario más tardío) junto con su línea inferior.
        self.grilla.reservar_alto_scroll_horizontal()
        # Pedido explícito de la clienta: las columnas Tipo de bloque/
        # Horario y las filas de encabezado (Día de la semana/.../
        # Consultorio) quedan siempre visibles al escrolear — solo se
        # escrolea el bloque de datos.
        self.grilla.activar_filas_y_columnas_fijas()

        splitter.addWidget(self.grilla)
        splitter.setStretchFactor(2, 1)
        self.splitter = splitter
        self._panel_form = panel_form

        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout_contenido = QVBoxLayout(contenido)
        layout_contenido.setContentsMargins(0, 0, 0, 0)
        layout_contenido.addWidget(splitter)
        scroll.setWidget(contenido)
        layout_externo.addWidget(scroll)
        self._al_cambiar_tipo()

        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_profesional, self.combo_tipo, self.campo_fecha_desde, self.campo_fecha_hasta,
                self._filtro_localidad.foco_widget(), self._filtro_edificio.foco_widget(),
                self._filtro_unidad.foco_widget(),
                *(self._checks_dia[dia] for dia in _DIAS_BUSQUEDA),
                self.spin_desde, self.spin_hasta, self.casilla_horas_minimas, self.spin_horas_minimas,
                self.combo_combinacion, self.casilla_ventana, self.casilla_camilla,
                self.casilla_tamano, self.combo_tamano,
                self.casilla_valor_maximo, self.spin_valor_maximo,
                self.combo_union_franja, self.casilla_identificar_unidad, self.casilla_identificar_consultorio,
                self.boton_agregar_franja, self.boton_quitar_franja,
                self.boton_pdf, self.boton_texto, self.boton_nueva,
            ],
            parent=self,
        )

    def showEvent(self, event) -> None:  # noqa: N802
        """Mismo motivo que Reservas: `setFocus()` durante la
        construcción no alcanza a "pegar" porque la pantalla todavía no
        está mostrada en ese momento.

        Bug real reportado por la clienta: "se ve raro al ingresar al
        sistema, luego con la navegación se va acomodando de una manera
        distinta... se ve apenitas la barra de scroll vertical del
        formulario". `self.splitter` reparte sus columnas la primera vez
        que se resuelve su layout — para la columna 1 (`panel_form`, la
        única de las tres sin un ancho fijo/tope propio, a diferencia de
        `panel_franjas` y `self.grilla`) ese reparto inicial depende del
        `sizeHint` de un formulario largo (muchos combos/checks/labels),
        que puede calcularse ANTES de que esta pantalla cuelgue de
        verdad del árbol de la ventana real con su hoja de estilos
        aplicada (mismo motivo ya documentado en `_PanelPromedios.
        showEvent`, Valores vigentes: un widget recién construido, todavía
        huérfano, mide con la fuente sin estilar). A diferencia de esa
        pantalla, acá nada vuelve a pedirle al `QSplitter` que reparta de
        nuevo sus columnas una vez mostrado de verdad — se queda con el
        reparto inicial (de ahí que "se vea raro al entrar" y recién se
        acomode bien después de un evento que SÍ fuerza un relayout,
        como cambiar de solapa y volver). Pedirle acá, ya con el estilo
        real puesto, que vuelva a repartir sus columnas según el
        `sizeHint` actual dejan la pantalla estable desde la primera
        entrada, sin depender de una navegación extra para "acomodarse".

        También repuebla `combo_profesional` (`_cargar_profesionales`,
        bug real — ver esa función) preservando la selección vigente,
        sin tocar la última búsqueda cargada."""
        super().showEvent(event)
        self._cargar_profesionales()
        self.combo_profesional.setFocus()
        self._reacomodar_columnas_splitter()
        # Mismo motivo que Reservas regulares/Grilla semanal (ver el
        # `QTimer.singleShot` en sus propios `showEvent`): en este punto
        # Qt puede no haber terminado de resolver el layout de toda la
        # ventana todavía — se repite apenas el loop de eventos lo
        # procese, ya con la geometría final asentada.
        QTimer.singleShot(0, self._reacomodar_columnas_splitter_si_sigue_vivo)

    def _reacomodar_columnas_splitter(self) -> None:
        ancho_form = self._panel_form.sizeHint().width()
        self.splitter.setSizes([ancho_form, self.splitter.widget(1).width(), self.splitter.widget(2).width()])

    def _reacomodar_columnas_splitter_si_sigue_vivo(self) -> None:
        if shiboken6.isValid(self.splitter):
            self._reacomodar_columnas_splitter()

    def _cargar_profesionales(self) -> None:
        """Bug real reportado por la clienta: un profesional recién
        creado no aparecía acá hasta reiniciar TODO el sistema — antes
        solo se llamaba una vez, en `_armar_ui`. Ahora también se llama
        desde `showEvent` (ver esa función) y desde `_nueva_busqueda`/F5
        — `repoblar_combo_profesional` preserva la selección vigente
        por id, así que entrar y salir de la solapa sigue sin tocar la
        última búsqueda cargada (pedido explícito de la clienta, ver
        `_nueva_busqueda`)."""
        opciones = _opciones_profesional_con_categoria(self.conn, _CATEGORIAS_TODAS)
        self._categoria_por_profesional = {id_: categoria for id_, _etiqueta, categoria in opciones}
        repoblar_combo_profesional(
            self.combo_profesional, [(id_, etiqueta) for id_, etiqueta, _categoria in opciones]
        )
        # Llamado explícito (no alcanza con el signal de `addItem`, que no
        # dispara si el combo ya arranca o se queda en el índice 0): deja
        # "Tipo de búsqueda" ya precargado según la categoría del primer
        # profesional de la lista.
        self._ajustar_tipo_busqueda_segun_profesional()

    def _al_cambiar_profesional(self) -> None:
        self._ajustar_tipo_busqueda_segun_profesional()

    def _ajustar_tipo_busqueda_segun_profesional(self) -> None:
        """Pedido explícito de la clienta: elegir un profesional precarga
        "Tipo de búsqueda" según su categoría — "Aislada" solo para
        categoría A, "Regular" para cualquier otra (R/B/E/X/C) — pero el
        campo queda siempre editable, nunca se deshabilita: el operador
        puede cambiarlo a mano después sin ninguna restricción."""
        id_profesional = self.combo_profesional.currentData()
        categoria = self._categoria_por_profesional.get(id_profesional)
        tipo = TIPO_AISLADA if categoria == "A" else TIPO_REGULAR
        indice = self.combo_tipo.findData(tipo)
        if indice >= 0:
            self.combo_tipo.setCurrentIndex(indice)

    def _cargar_localidades(self) -> None:
        """Cascada Localidad -> Edificio -> Unidad, mismo patrón compacto
        (con "Todas las X" tildado por defecto y colapsada hasta que se
        la abre) que ya usa `GrillaOperativaWidget` — reusa sus mismos
        helpers en vez de reimplementar la cascada acá."""
        self.lista_localidad.blockSignals(True)
        self.lista_localidad.clear()
        _agregar_item_todos(self.lista_localidad, "Todas las localidades")
        localidades = self.conn.execute(
            "SELECT DISTINCT e.IdLocalidad, loc.Localidad FROM Edificio e "
            "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad ORDER BY loc.Localidad"
        ).fetchall()
        for fila in localidades:
            item = QListWidgetItem(fila["Localidad"] or "(Sin localidad)")
            item.setData(Qt.ItemDataRole.UserRole, fila["IdLocalidad"])
            self.lista_localidad.addItem(item)
        _seleccionar_todos(self.lista_localidad)
        self.lista_localidad.blockSignals(False)
        self._filtro_localidad.actualizar_resumen()
        self._cargar_edificios()

    def _cargar_edificios(self) -> None:
        _corregir_seleccion_todos(self.lista_localidad)
        self._filtro_localidad.actualizar_resumen()
        localidades = _ids_seleccionados(self.lista_localidad)
        self.lista_edificio.blockSignals(True)
        self.lista_edificio.clear()
        _agregar_item_todos(self.lista_edificio, "Todos los edificios")
        sql = "SELECT IdEdificio, Nombre FROM Edificio"
        parametros: list = []
        if localidades:
            marcas = []
            for loc in localidades:
                if loc is None:
                    marcas.append("IdLocalidad IS NULL")
                else:
                    marcas.append("IdLocalidad = ?")
                    parametros.append(loc)
            sql += " WHERE " + " OR ".join(marcas)
        sql += " ORDER BY Nombre"
        for fila in self.conn.execute(sql, parametros).fetchall():
            item = QListWidgetItem(fila["Nombre"])
            item.setData(Qt.ItemDataRole.UserRole, fila["IdEdificio"])
            self.lista_edificio.addItem(item)
        _seleccionar_todos(self.lista_edificio)
        self.lista_edificio.blockSignals(False)
        self._filtro_edificio.actualizar_resumen()
        self._cargar_unidades()

    def _cargar_unidades(self) -> None:
        _corregir_seleccion_todos(self.lista_edificio)
        self._filtro_edificio.actualizar_resumen()
        ids_edificio = _ids_seleccionados(self.lista_edificio)
        self.lista_unidad.blockSignals(True)
        self.lista_unidad.clear()
        _agregar_item_todos(self.lista_unidad, "Todas las unidades")
        sql = (
            "SELECT u.IdUnidad, u.Departamento, e.Nombre AS NombreEdificio FROM Unidad u "
            "JOIN Edificio e ON e.IdEdificio = u.IdEdificio"
        )
        parametros: list = []
        if ids_edificio:
            placeholders = ", ".join("?" for _ in ids_edificio)
            sql += f" WHERE u.IdEdificio IN ({placeholders})"
            parametros = ids_edificio
        # Punto #1.3: orden PB/EP/piso (no alfabético puro) dentro de cada
        # edificio — mismo criterio y mismo helper que el resto del
        # sistema (`clave_orden_unidad`, de `app.pdf.estilos`).
        filas = sorted(
            self.conn.execute(sql, parametros).fetchall(),
            key=lambda f: (f["NombreEdificio"], clave_orden_unidad(f["Departamento"])),
        )
        for fila in filas:
            item = QListWidgetItem(f"{fila['NombreEdificio']} - {fila['Departamento']}")
            item.setData(Qt.ItemDataRole.UserRole, fila["IdUnidad"])
            self.lista_unidad.addItem(item)
        _seleccionar_todos(self.lista_unidad)
        self.lista_unidad.blockSignals(False)
        self._filtro_unidad.actualizar_resumen()

    def _unidad_seleccion_cambio(self) -> None:
        _corregir_seleccion_todos(self.lista_unidad)
        self._filtro_unidad.actualizar_resumen()

    def _ids_unidad_seleccionadas(self) -> list[int]:
        return _ids_reales(self.lista_unidad)

    def _al_desmarcar_identificar_unidad(self, activado: bool) -> None:
        """Pedido explícito de la clienta: desactivar "Identificar
        unidad" desactiva de una "Identificar consultorio" (no hay caso
        de uso para identificar el consultorio sin identificar antes la
        unidad que lo contiene) y la deja inhabilitada mientras tanto,
        para que no se pueda volver a tildar sola en ese estado."""
        if not activado:
            self.casilla_identificar_consultorio.setChecked(False)
        self.casilla_identificar_consultorio.setEnabled(activado)

    def _al_cambiar_tipo(self) -> None:
        tipo = self.combo_tipo.currentData()
        desde_iso = fecha_inicio_default(self.conn, tipo)
        self.campo_fecha_desde.setDate(QDate.fromString(desde_iso, Qt.DateFormat.ISODate))
        hasta_iso = fecha_fin_default(tipo, desde_iso)
        if hasta_iso:
            self.campo_fecha_hasta.setDate(QDate.fromString(hasta_iso, Qt.DateFormat.ISODate))
        self.campo_fecha_hasta.setEnabled(tipo == TIPO_AISLADA)
        self.grilla.fijar_modo("regular" if tipo == TIPO_REGULAR else "aislada")
        self._ajustar_tamano_leyenda(tipo)

    def _ajustar_tamano_leyenda(self, tipo: str) -> None:
        """Agranda la muestra de color y la letra de "Referencias de
        colores" para que la leyenda llegue de verdad al pie de la
        columna de Filtros (columna 3), en vez de dejar un tramo de
        `addStretch()` en blanco debajo — pedido explícito de la clienta,
        "de manera similar" a como quedó Regular. Regular tiene 8
        referencias, Aislada 6: con menos filas para repartir el mismo
        alto total, Aislada necesita un ajuste más grande, así que se
        aplica un juego de valores propio por tipo (medidos con un
        script de geometría, no a ojo) cada vez que cambia "Tipo de
        búsqueda" — la leyenda ya se refrescó con el set de referencias
        que corresponde al llamar a `fijar_modo` más arriba, esto solo
        le ajusta el tamaño.

        `fijar_tamano_fuente_leyenda` (no un `setStyleSheet` de CSS) para
        que el alto calculado por `fijar_ancho_etiqueta_leyenda`
        (`QFontMetrics`) coincida con la letra que Qt termina pintando de
        verdad — un CSS "font-size" cambia lo pintado pero no lo que
        devuelve `QLabel.font()`, y el texto quedaba recortado arriba y
        abajo al medir con una letra más chica que la real (bug real,
        detectado al armar la leyenda de Aislada más grande que la de
        Regular)."""
        ajuste, tamano_fuente = (
            (_AJUSTE_ALTO_MUESTRA_LEYENDA_REGULAR, _TAMANO_FUENTE_LEYENDA_REGULAR) if tipo == TIPO_REGULAR
            else (_AJUSTE_ALTO_MUESTRA_LEYENDA_AISLADA, _TAMANO_FUENTE_LEYENDA_AISLADA)
        )
        # El filtro de "Día de la semana" siempre va de a pares (ver más
        # arriba) — ocupa bastante menos alto que una lista vertical de
        # un check por línea, así que la leyenda necesita este empujón
        # extra para seguir llegando al pie de la columna (valor medido
        # con un script de geometría, no a ojo).
        ajuste += _AJUSTE_EXTRA_MUESTRA_PARES
        self.grilla.fijar_tamano_fuente_leyenda(tamano_fuente)
        # `_ANCHO_MUESTRA_LEYENDA_COMPACTA` (28px) es el ancho de la
        # muestra en modo `compacta=True` (`LeyendaColores.hacer_
        # compacta`, 2 columnas de referencias) — a diferencia de la
        # versión grande (40px) de rondas anteriores, acá interesa el
        # tamaño compacto para que "Referencias de colores" quepa en
        # menos alto, no más ancho.
        self.grilla.agrandar_muestras_leyenda(_ANCHO_MUESTRA_LEYENDA_COMPACTA, 16 + ajuste)

    def _dias_seleccionados(self) -> list[str]:
        return [dia for dia, check in self._checks_dia.items() if check.isChecked()]

    def _armar_busqueda_actual(self) -> Busqueda | None:
        """Arma la franja a partir de lo cargado en el formulario ahora
        mismo (sin tocar `self._franjas`)."""
        dias = self._dias_seleccionados()
        if not dias:
            QMessageBox.warning(self, "Oferta de consultorios", "Elegí al menos un día.")
            return None
        tipo = self.combo_tipo.currentData()
        fecha_hasta = self.campo_fecha_hasta.date().toString(Qt.DateFormat.ISODate)
        return Busqueda(
            fecha_desde=self.campo_fecha_desde.date().toString(Qt.DateFormat.ISODate),
            fecha_hasta=fecha_hasta if tipo == TIPO_AISLADA else None,
            dias=dias,
            hora_desde=self.spin_desde.value(),
            hora_hasta=self.spin_hasta.value(),
            combinacion=self.combo_combinacion.currentData(),
            apto_camilla=self.casilla_camilla.isChecked(),
            ventana=self.casilla_ventana.isChecked(),
            # "Con sillones"/"Con placard" se sacaron de este formulario
            # (ver _armar_ui) — quedan en False, nunca filtran nada acá.
            sillones=False,
            placard=False,
            tamano=self.combo_tamano.currentData() if self.casilla_tamano.isChecked() else None,
            valor_maximo_hora=self.spin_valor_maximo.value() if self.casilla_valor_maximo.isChecked() else None,
            cantidad_horas_minimas=self.spin_horas_minimas.value() if self.casilla_horas_minimas.isChecked() else None,
        )

    def _agregar_franja(self) -> None:
        busqueda = self._armar_busqueda_actual()
        if busqueda is None:
            return
        busqueda.combinacion_con_siguiente = self.combo_union_franja.currentData()
        self._franjas.append(busqueda)
        resumen = resumen_busqueda(busqueda, self.combo_tipo.currentData())
        if busqueda.combinacion_con_siguiente == "Y":
            resumen += " (Y con la próxima)"
        self.lista_franjas.addItem(resumen)
        for check in self._checks_dia.values():
            check.setChecked(False)

    def _quitar_franja_seleccionada(self) -> None:
        fila = self.lista_franjas.currentRow()
        if fila < 0:
            return
        self.lista_franjas.takeItem(fila)
        del self._franjas[fila]

    def _armar_criterios(self) -> tuple[int, CriteriosGlobales, list[Busqueda]] | None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            QMessageBox.warning(self, "Oferta de consultorios", "No hay profesionales cargados.")
            return None

        if self._franjas:
            busquedas = list(self._franjas)
        else:
            busqueda = self._armar_busqueda_actual()
            if busqueda is None:
                return None
            busquedas = [busqueda]

        globales = CriteriosGlobales(
            tipo_busqueda=self.combo_tipo.currentData(),
            ids_edificio=[],
            ids_unidad=self._ids_unidad_seleccionadas(),
            identificar_unidad=self.casilla_identificar_unidad.isChecked(),
            identificar_consultorio=self.casilla_identificar_consultorio.isChecked(),
        )
        return id_profesional, globales, busquedas

    def _limpiar_franjas(self) -> None:
        self._franjas = []
        self.lista_franjas.clear()

    def _generar_y_mostrar(self, generador) -> None:
        armado = self._armar_criterios()
        if armado is None:
            return
        id_profesional, globales, busquedas = armado

        try:
            filas = previsualizar_documento(self.conn, id_profesional, globales, busquedas)
        except ValueError as error:
            QMessageBox.warning(self, "Oferta de consultorios", str(error))
            return

        # Pedido explícito de la clienta: los avisos de hora aislada
        # asignada dentro de un horario regular ofrecido ya no van
        # impresos en el PDF/texto (el profesional no tiene por qué
        # verlos) — se avisan acá, en pantalla, antes de la
        # previsualización, para que el operador los tenga en cuenta al
        # decidir qué alternativas ofrecer.
        avisos = avisos_para_documento(self.conn, globales, busquedas)
        if avisos:
            QMessageBox.information(self, "Oferta de consultorios", "\n\n".join(avisos))

        dialogo = _DialogoPrevisualizacion(filas, self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        excluir = dialogo.excluidas()
        comentarios_incluidos = dialogo.comentarios_incluidos()
        comentario_libre = dialogo.comentario_libre()

        try:
            generador(id_profesional, globales, busquedas, excluir, comentarios_incluidos, comentario_libre)
        except ValueError as error:
            QMessageBox.warning(self, "Oferta de consultorios", str(error))
            return
        self._limpiar_franjas()

    def _generar_pdf(self) -> None:
        def hacer(id_profesional, globales, busquedas, excluir, comentarios_incluidos, comentario_libre) -> None:
            directorio = str(carpeta_archivos_varios(self.conn, SUBCARPETA_OFERTA))
            ruta = generar_pdf_oferta_busqueda(
                self.conn, directorio, id_profesional, globales, busquedas, excluir, comentarios_incluidos,
                comentario_libre,
            )
            QMessageBox.information(self, "Oferta de consultorios", f"Se generó:\n{ruta}")
        self._generar_y_mostrar(hacer)

    def _generar_texto(self) -> None:
        def hacer(id_profesional, globales, busquedas, excluir, comentarios_incluidos, comentario_libre) -> None:
            texto = generar_texto_oferta_busqueda(
                self.conn, id_profesional, globales, busquedas, excluir, comentarios_incluidos, comentario_libre,
            )
            _DialogoTexto(texto, self).exec()
        self._generar_y_mostrar(hacer)

    def reiniciar(self) -> None:
        """F5: a diferencia de entrar/salir de la solapa (que a propósito
        NO toca nada, ver `_nueva_busqueda`), el atajo de "empezar de
        cero" sí tiene que limpiar el formulario — mismo reset completo
        que ya hace el botón "Nueva búsqueda"."""
        self._nueva_busqueda()

    def _nueva_busqueda(self) -> None:
        """Único punto que limpia el formulario a propósito — entrar y
        salir de la pantalla NO lo resetea (confirmado por la clienta:
        la última búsqueda queda cargada tal cual se la dejó)."""
        self._cargar_profesionales()
        self.combo_profesional.setCurrentIndex(0)
        # "Tipo de búsqueda" vuelve a quedar según la categoría del
        # profesional que termine seleccionado en el combo (ver
        # `_ajustar_tipo_busqueda_segun_profesional`) — ya no se fuerza a
        # "Regular" sin mirar la categoría.
        self._ajustar_tipo_busqueda_segun_profesional()
        self._al_cambiar_tipo()
        self._cargar_localidades()  # vuelve la cascada a "Todas las..." en los tres niveles
        for check in self._checks_dia.values():
            check.setChecked(False)
        self.spin_desde.setValue(9)
        self.spin_hasta.setValue(12)
        self.casilla_horas_minimas.setChecked(False)
        self.spin_horas_minimas.setValue(1)
        self.combo_combinacion.setCurrentIndex(0)  # "Sin combinación de consultorios" — mismo default que al abrir
        self.casilla_ventana.setChecked(False)
        self.casilla_camilla.setChecked(False)
        self.casilla_tamano.setChecked(False)
        self.combo_tamano.setCurrentIndex(0)
        self.casilla_valor_maximo.setChecked(False)
        self.spin_valor_maximo.setValue(0)
        self.casilla_identificar_unidad.setChecked(True)
        self.casilla_identificar_consultorio.setChecked(True)
        self.combo_union_franja.setCurrentIndex(0)
        self._limpiar_franjas()
        self.combo_profesional.setFocus()
