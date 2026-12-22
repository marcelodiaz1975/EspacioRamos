"""Registro de ausencias por profesional (secciones 3.12-3.14): Vacaciones,
Licencias y Ausencias en pestañas — plazos por inactividad únicamente. Los
Cargos especiales (sección 3.15) son otra cosa (`_PanelCargosEspeciales`/
`_PanelEstadoCuentaCargos`, más abajo), porque no son un plazo de
inactividad. Son registros históricos que alimentan el cálculo de la
liquidación (Etapa 4) — el alta reusa siempre las funciones de negocio
(crear_vacacion/crear_licencia/crear_ausencia/crear_cargo_especial) para no
perderse los valores derivados (bonificado, cupo consumido, etc.) que esas
funciones calculan; no se edita ni borra desde acá, son historial.

Números de formulario (revisión uno por uno con la clienta): Vacaciones es
F19 (confirmado). Licencias es F20 — asignado por nosotros en esa revisión,
entre F19 (Vacaciones) y F21 (Pagos), porque no había un número confirmado
para esta pestaña en ningún documento del proyecto; si la planilla original
de la clienta ya le tenía otro número, hay que corregirlo acá. Ausencias
es F27 — también asignado por nosotros (la clienta confirmó que no hace
falta que sea correlativo con Vacaciones/Licencias), lógica y diseño ya
aprobados. Cargos especiales es F28.

Reordenamiento de formularios (Excel de la clienta): "Registro de
ausencias" suma el catálogo "Tipos de licencia" (antes pantalla propia
del menú) como cuarta solapa, anidado (`catalogos.pantalla_tipos_
licencia(conn, anidado=True)`) — está relacionado porque Licencias lee
ese catálogo para el combo de tipo. La solapa "Ausencias" se renombra
"Ausencias por motivos varios" (más descriptivo, para no confundirla con
el nombre genérico de la pantalla). Por separado, "Cargos especiales"
deja de ser un formulario propio del menú: su contenedor
(`PantallaCargosEspeciales`) se borra y sus dos solapas (`_PanelCargos
Especiales`/`_PanelEstadoCuentaCargos`, sin cambios) se importan cruzadas
en el nuevo formulario "Llaves y otros conceptos"
(`llaves_y_otros_conceptos.py`), junto a la pantalla de Llaves."""
from __future__ import annotations

import sqlite3
from datetime import date

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.gui.dialogos import confirmar_datos_antes_de_crear
from app.gui.estilos import COLOR_ROJO
from app.gui.pantallas import catalogos
from app.gui.pantallas.reservas import (
    _FECHA_SIN_DATO,
    _SpinHorario,
    _fmt_fecha,
    _fmt_horario,
    _instalar_calendario_arranca_hoy,
    _numero_codigo,
    _opciones_profesional,
    _texto_profesional,
)
from app.gui.widgets.eliminar_tecla import instalar_eliminar_con_tecla
from app.gui.widgets.fecha import aplicar_color_sabado_negro, instalar_flechas_cambian_fecha_completa
from app.gui.widgets.foco import excluir_tabla_del_tab
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.grilla_operativa import GrillaOperativaWidget, pares_dia_unidad_con_reserva_vigente
from app.gui.widgets.items_tabla import item_numero
from app.gui.widgets.orden_tabla import OrdenTabla, clave_orden_codigo, clave_orden_profesional
from app.gui.widgets.resumen_saldo import TEXTO_SIN_PROFESIONAL, partes_resumen
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional, repoblar_combo_profesional
from app.gui.widgets.spin_monto import SpinMontoSimple
from app.negocio.ausencias import cancelar_ausencia, crear_ausencia
from app.negocio.dias import DIAS_SEMANA, fecha_a_dia_semana, fecha_actual, periodo_actual, primer_dia_mes, ultimo_dia_mes
from app.negocio.formato import formatear_moneda
from app.negocio.licencias import cancelar_licencia, crear_licencia
from app.negocio.liquidaciones import regenerar_si_corresponde
from app.negocio.listas_editables import valores_lista
from app.negocio.mensajes import mensaje_detalle_reserva_aislada
from app.negocio.reservas import FIN_INDEFINIDO
from app.negocio.pagos import SUBTIPOS_CARGO, TIPOS_CARGO, crear_cargo_especial

# #42: los tres subtipos que elige el operador a mano — "Depósito de
# llave" (el restante de SUBTIPOS_CARGO) se deriva solo, nunca se ofrece
# en este combo (ver crear_cargo_especial).
_SUBTIPOS_CARGO_EDITABLES = tuple(s for s in SUBTIPOS_CARGO if s != "Depósito de llave")
from app.negocio.vacaciones import (
    CATEGORIAS_CON_DERECHO_A_VACACIONES,
    cancelar_vacacion,
    crear_vacacion,
    cupo_restante_actual,
    simular_vacacion,
)
from app.repositorio.registro import obtener_repositorio

_CATEGORIAS_TODAS = ("R", "A", "B", "E", "X", "C")
# Ronda de validaciones de categoría: "C" (contacto/prospecto, "nunca
# llegaron a pasar por el espacio") no puede tener ningún movimiento —
# se excluye del combo de Cargos especiales (crear uno nuevo), que
# hasta ahora usaba `_CATEGORIAS_TODAS` sin ese descarte. Licencias/
# Ausencias (más arriba en este mismo archivo) no fueron parte de este
# pedido, se quedan con `_CATEGORIAS_TODAS`.
#
# "B" se sacó en una ronda posterior (confirmado por la clienta: "no
# reciben ningún cargo ni tienen que abonar nada, todo lo que se les
# carge queda bonificado") — `crear_cargo_especial` ya lo bloquea a
# nivel de negocio (`resolver_profesional_para_cargo`), así que sacarlo
# también del combo evita que el operador llegue a chocar con ese error.
_CATEGORIAS_CON_CARGOS = ("R", "A", "E", "X")
_ORDEN_CATEGORIA_CARGOS = {"B": 0, "R": 1, "A": 2, "E": 3}
_ANCHO_CAMPO = 265  # ancho compartido por todo lo que va en la columna izquierda de las tres solapas
                    # (combos, fechas y botones), para que las tres queden del mismo ancho — el valor
                    # alcanza para "Modificar ausencia seleccionada" con el padding de botonSecundario
                    # (8px 16px, más ancho que el botón sin estilo de antes)
_ANCHO_COMBO_PROFESIONAL = _ANCHO_CAMPO
_ANCHO_COL_PROFESIONAL = 180
# Pedido explícito de la clienta sobre "Estado de cuenta" (solapa de
# Cargos especiales): el panel de filtros entero, no solo el combo, para
# que la tabla no se corra al elegir profesional — mismo criterio y
# mismo valor que `_ANCHO_PANEL_FILTROS_ESTADO_CUENTA` de Liquidaciones.
_ANCHO_PANEL_FILTROS_ESTADO_CUENTA_CARGOS = 340
_PADDING_COLUMNA = 30  # pedido de la clienta: las columnas se veían apretadas, sobraba ancho de sobra
# Pedido explícito de la clienta sobre Vacaciones, replicado después a
# Licencias y Ausencias ("todos los cambios que te pedí en la solapa de
# vacaciones replicalos en estas solapas"): "que los elementos de las
# tres columnas arranquen en el pixel 85 como en reservas regulares" —
# mismo mecanismo que esa pantalla (`_ALTO_TITULO_COLUMNAS_REGULARES`/
# `_ALTO_BASE_GRUPO_GRILLA` en `reservas.py`, ver esos comentarios para
# el detalle completo): "Profesional" (columna 1, `form.setContentsMargins`)
# y "Filtro de localidad"/la grilla (columnas 2 y 3, `quitar_marco_panel_
# filtros`/`fijar_margen_superior_grilla`) tienen que arrancar a la misma
# altura. Valor propio (no se reusa el de Reservas regulares): los
# formularios de estas tres solapas son mucho más cortos, así que el
# margen que alinea sus columnas entre sí no tiene por qué coincidir con
# el de esa pantalla — medido programáticamente contra el panel de
# Filtros de la grilla, mismo criterio, y resultó ser el mismo valor en
# las tres (son hechos de chroma de Qt — margen de `QVBoxLayout`,
# colchón de `QGroupBox` — no algo que dependa del contenido de cada
# formulario).
_ALTO_TITULO_COLUMNAS_NOVEDADES = 7
# `grupo_grilla` (el QGroupBox sin título que envuelve la columna 2/3 de
# cada una de las tres solapas) reserva un colchón propio arriba ANTES
# de que arranque el panel de Filtros embebido adentro, aunque no tenga
# título ni borde — medido programáticamente, mismo motivo que
# `_ALTO_BASE_GRUPO_GRILLA` de Reservas regulares.
_ALTO_BASE_GRUPO_GRILLA_NOVEDADES = 6
_LOCALE_ES = QLocale(QLocale.Language.Spanish)
_FORMATO_FECHA_DIA = "ddd dd-MM-yyyy"  # ej. "lun 07-09-2026" — pedido de la clienta al revisar esta
                                       # pantalla, para las fechas Desde/Hasta y el contenido de las
                                       # tablas de las tres solapas (no toca Cargos especiales, que ya
                                       # tenía su propio formato con el nombre del día completo)


def _titulo_campo(texto: str) -> QLabel:
    """Jerarquía 3 (subtituloCampo): mismo criterio que Placas para los
    títulos que van arriba de un selector. Se probó en negrita, pero la
    clienta pidió sacarla al revisar esta pantalla — queda con el
    objectName nada más, por si hace falta diferenciarla más adelante."""
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("subtituloCampo")
    return etiqueta


def _ajustar_columnas(tabla: QTableWidget) -> None:
    """`resizeColumnsToContents` deja las columnas al ancho justo del
    contenido — la clienta pidió más aire, dado que suele sobrar ancho
    en el panel: se les agrega `_PADDING_COLUMNA` de más a cada una,
    manteniendo sus anchos relativos (no las iguala como en Placas)."""
    tabla.resizeColumnsToContents()
    for columna in range(tabla.columnCount()):
        tabla.setColumnWidth(columna, tabla.columnWidth(columna) + _PADDING_COLUMNA)
    tabla.setColumnWidth(0, max(tabla.columnWidth(0), _ANCHO_COL_PROFESIONAL))


def _campo_fecha(conn: sqlite3.Connection) -> QDateEdit:
    """QDateEdit con el día de la semana abreviado + "dd-mm-aaaa"
    (`_FORMATO_FECHA_DIA`), precargado con la fecha de hoy."""
    campo = QDateEdit()
    campo.setDisplayFormat(_FORMATO_FECHA_DIA)
    campo.setLocale(_LOCALE_ES)
    campo.setCalendarPopup(True)
    aplicar_color_sabado_negro(campo)
    instalar_flechas_cambian_fecha_completa(campo)
    campo.setFixedWidth(_ANCHO_CAMPO)
    hoy = fecha_actual(conn)
    campo.setDate(QDate(hoy.year, hoy.month, hoy.day))
    return campo


def _campo_fecha_opcional(conn: sqlite3.Connection) -> QDateEdit:
    """Como `_campo_fecha`, pero admite quedar en blanco ("(sin fecha)") —
    mismo sentinel `_FECHA_SIN_DATO` que usa Reservas para Vigencia hasta.
    `_instalar_calendario_arranca_hoy` corrige el hallazgo real de la
    clienta en Licencias ("Hasta" la llevaba al año 2000 al abrir el
    calendario) — ver su docstring en `reservas.py`."""
    campo = _campo_fecha(conn)
    campo.setMinimumDate(_FECHA_SIN_DATO)
    campo.setSpecialValueText("(sin fecha)")
    campo.setDate(_FECHA_SIN_DATO)
    _instalar_calendario_arranca_hoy(conn, campo)
    return campo


def _spin_anio(conn: sqlite3.Connection) -> QSpinBox:
    """"Año calendario a imputar": arranca en el año actual, pero se puede
    cambiar libremente a cualquier otro (para consultar años anteriores o
    cargar por adelantado el que viene)."""
    spin = QSpinBox()
    spin.setRange(2000, 2100)
    spin.setValue(fecha_actual(conn).year)
    return spin


def _opciones_profesional_vacaciones(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    """Combo de la solapa Vacaciones (hallazgo #20 F19 de la auditoría,
    pedido explícito de la clienta): "no se pueden cargar vacaciones a
    quién no tiene reserva regular" — acorta la lista de antemano a
    categoría R/B/E con una `ReservaRegular` VIGENTE HOY (mismo criterio
    de "activa" que `app.negocio.panel_control._reserva_regular_activa`),
    en vez de dejar que el cartel de error de `crear_vacacion` avise
    recién al confirmar.

    Este combo sirve doble propósito (elegir a quién crearle una vacación
    Y filtrar el historial de la tabla de abajo) — para no perder la
    posibilidad de filtrar el historial de alguien que YA tiene vacaciones
    cargadas pero hoy no cumple más el criterio (ya no reserva, p.ej.), la
    lista es la unión de los elegibles hoy con los que ya tienen al menos
    una Vacacion registrada."""
    hoy = fecha_actual(conn).isoformat()
    placeholders = ", ".join("?" for _ in CATEGORIAS_CON_DERECHO_A_VACACIONES)
    filas = conn.execute(
        f"""
        SELECT DISTINCT p.IdProfesional, p.IdCodigo, p.Tratamiento, p.Apellido, p.NombrePila,
               p.CategoriaProfesional
        FROM Profesional p
        WHERE (
            p.CategoriaProfesional IN ({placeholders})
            AND EXISTS (
                SELECT 1 FROM ReservaRegular r WHERE r.IdProfesional = p.IdProfesional
                AND r.VigenciaInicio <= ? AND (r.VigenciaFin IS NULL OR r.VigenciaFin >= ?)
            )
        ) OR EXISTS (SELECT 1 FROM Vacacion v WHERE v.IdProfesional = p.IdProfesional)
        """,
        (*CATEGORIAS_CON_DERECHO_A_VACACIONES, hoy, hoy),
    ).fetchall()
    filas = sorted(filas, key=lambda f: clave_orden_profesional(f["CategoriaProfesional"], f["IdCodigo"]))
    return [(f["IdProfesional"], _texto_profesional(f)) for f in filas]


def _texto_valor_bonificado(valor: float | None, fecha_desde: str, periodo_en_curso: str) -> str:
    """En blanco para los períodos futuros (posteriores al mes en curso):
    el monto ya está calculado y congelado en la base (así funciona el
    prorrateo mensual de liquidaciones, DC-05 §1.3), pero mostrarlo en la
    lista antes de tiempo podría ser engañoso — los valores de referencia
    de esos meses (aumentos, etc.) todavía pueden no estar definidos."""
    if fecha_desde[:7] > periodo_en_curso:
        return ""
    return formatear_moneda(valor) if valor is not None else ""


def _linea_divisoria() -> QFrame:
    linea = QFrame()
    linea.setFrameShape(QFrame.Shape.HLine)
    linea.setFrameShadow(QFrame.Shadow.Sunken)
    return linea


def _fmt_fecha_dia(fecha_iso: str) -> str:
    """"Lunes 27-08-2026": día de la semana + fecha, para columnas de
    tablas donde interesa ver de un vistazo qué día se cargó el registro."""
    dia = fecha_a_dia_semana(date.fromisoformat(fecha_iso))
    return f"{dia} {_fmt_fecha(fecha_iso)}"


def _fmt_fecha_dia_abrev(fecha_iso: str | None) -> str:
    """"lun 07-09-2026": mismo formato que `_FORMATO_FECHA_DIA` de los
    campos Desde/Hasta de Vacaciones/Licencias/Ausencias, para que las
    columnas Desde/Hasta de esas tres tablas muestren exactamente lo
    mismo que se eligió en el formulario — a diferencia de
    `_fmt_fecha_dia` (nombre completo del día, "Lunes"), acá va
    abreviado ("lun"), a pedido puntual de la clienta para esta
    pantalla."""
    if not fecha_iso:
        return ""
    return _LOCALE_ES.toString(QDate.fromString(fecha_iso, "yyyy-MM-dd"), _FORMATO_FECHA_DIA)


def _rango_afecta_periodo_actual(conn: sqlite3.Connection, fecha_desde: str, fecha_hasta: str | None) -> bool:
    """Bug real reportado por la clienta: agendar una vacación/licencia
    para un mes FUTURO (ej. parado en diciembre, vacación para enero)
    regeneraba igual la liquidación del período en curso y la marcaba
    como no enviada en el Centro de mensajería — sin que la vacación
    afecte en nada ese cálculo, porque está fuera de rango. `regenerar_
    si_corresponde` siempre regenera (y deja "no enviada") cuando se la
    llama, sin mirar si de verdad cambió algo — así que el guardarraíl
    tiene que ir ANTES de llamarla, no dentro de ella (que sirve a varios
    llamadores con distinto criterio). Mismo criterio de intersección
    que `liquidaciones._prorratear_valor_bonificado` (si los rangos no
    se solapan, esa función daría 0 de todas formas — esto evita la
    regeneración entera, no solo el prorrateo). `fecha_hasta=None`
    (licencia todavía sin fecha de fin) se trata como abierta hacia
    adelante (`FIN_INDEFINIDO`)."""
    anio, mes = (int(p) for p in periodo_actual(conn).split("-"))
    primer_dia = primer_dia_mes(anio, mes).isoformat()
    ultimo_dia = ultimo_dia_mes(anio, mes).isoformat()
    hasta = fecha_hasta or FIN_INDEFINIDO
    return max(fecha_desde, primer_dia) <= min(hasta, ultimo_dia)


def _item_monto(valor: float) -> QTableWidgetItem:
    """Importes negativos en rojo, positivos en negro (criterio confirmado
    por la clienta para Cargos especiales; se va a ir extendiendo al resto
    de las pantallas a medida que las revisemos), alineados a la derecha
    (confirmado para todo el sistema)."""
    item = QTableWidgetItem(formatear_moneda(valor))
    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    if valor < 0:
        item.setForeground(QColor(COLOR_ROJO))
    return item


def _item_centrado(texto: str) -> QTableWidgetItem:
    """A pedido de la clienta: "Año calendario" (un año suelto, no un
    importe) queda centrado en vez de alineado a la derecha como el
    resto de las columnas numéricas."""
    item = QTableWidgetItem(texto)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


class PantallaRegistroAusencias(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Registro de ausencias")
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self.panel_vacaciones = _PanelVacaciones(conn)
        self.panel_licencias = _PanelLicencias(conn)
        self.panel_ausencias = _PanelAusencias(conn)
        self.panel_tipos_licencia = catalogos.pantalla_tipos_licencia(conn, anidado=True)
        self.pestanas.addTab(self.panel_vacaciones, "Vacaciones")
        self.pestanas.addTab(self.panel_licencias, "Licencias")
        self.pestanas.addTab(self.panel_tipos_licencia, "Tipos de licencia")
        self.pestanas.addTab(self.panel_ausencias, "Ausencias por motivos varios")
        layout.addWidget(self.pestanas, stretch=1)

    def actualizar(self) -> None:
        for panel in (self.panel_vacaciones, self.panel_licencias, self.panel_ausencias):
            panel.actualizar()


class _PanelVacaciones(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._registros: list[sqlite3.Row] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """`setFocus()` durante la construcción no alcanza a "pegar":
        el QTabWidget contenedor todavía no está mostrado y se termina
        quedando el foco en su tab bar. Al mostrarse la pestaña (al
        abrir la pantalla o volver a esta solapa) se repite el pedido
        de foco en Profesional, que es cuando realmente surte efecto."""
        super().showEvent(event)
        self.reiniciar()

    def reiniciar(self) -> None:
        """Punto #1.4: vuelve la solapa al estado "recién entrada" —
        Profesional a "Todos los profesionales", Año calendario al
        actual, Desde/Hasta al default que corresponda (ver
        `_actualizar_fecha_default_por_anio`), orden de la tabla
        reiniciado, check "Ver historial completo" destildado (mismo
        criterio que Reservas regulares) y foco en Profesional."""
        self._orden.reiniciar()
        self._cargar_combo_profesional()
        self.combo_profesional.setCurrentIndex(0)
        self.spin_anio.setValue(fecha_actual(self.conn).year)
        self._actualizar_fecha_default_por_anio()
        self.check_ver_historial.setChecked(False)
        self.actualizar()
        self.combo_profesional.setFocus()

    def _actualizar_fecha_default_por_anio(self) -> None:
        """Pedido explícito de la clienta: "si yo estoy parado en
        diciembre, y tengo que cargar vacaciones para 2027, quiero que
        el selector de fecha arranque seteado en el 1/1/27" — cargar
        por adelantado el año que viene (`spin_anio` admite cualquier
        año, "para consultar años anteriores o cargar por adelantado
        el que viene") no tiene sentido que arranque en el día de hoy,
        que todavía cae en el año anterior. "Si ya llegáramos a estar
        en el 2027, que ese selector arranque en el día de la fecha
        real" — una vez que el año elegido ES el año en curso (el caso
        de siempre), sigue arrancando en hoy, sin cambios.

        Se llama al entrar a la solapa (`reiniciar`) y cada vez que se
        cambia "Año calendario a imputar" (`_anio_cambio`) — en
        `reiniciar` el año elegido siempre es el año en curso (recién
        seteado arriba), así que ahí este método siempre resuelve a
        hoy; el caso de un año FUTURO solo se da cuando el operador lo
        cambia a mano."""
        hoy = fecha_actual(self.conn)
        anio_seleccionado = self.spin_anio.value()
        fecha_default = QDate(anio_seleccionado, 1, 1) if anio_seleccionado > hoy.year else QDate(hoy.year, hoy.month, hoy.day)
        self.campo_desde.setDate(fecha_default)
        self.campo_hasta.setDate(fecha_default)

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta: un profesional recién
        creado no aparecía acá hasta reiniciar TODO el sistema —
        `combo_profesional` se armaba una sola vez en `_armar_ui` y
        nunca se volvía a poblar. Se reconstruye desde cero cada vez
        que corresponde refrescarlo (`reiniciar()`, llamado desde
        `showEvent` — mismo criterio que `_PanelReservasRegulares`)."""
        self.combo_profesional.blockSignals(True)
        self.combo_profesional.clear()
        self.combo_profesional.addItem("Todos los profesionales", None)
        for id_, etiqueta in _opciones_profesional_vacaciones(self.conn):
            self.combo_profesional.addItem(etiqueta, id_)
        self.combo_profesional.blockSignals(False)

    def _armar_ui(self) -> None:
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        # Sin espaciado default de Qt entre lo de arriba y la tabla —
        # mismo criterio que Reservas regulares (ver `_PanelReservas
        # Regulares._armar_ui`).
        layout_externo.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout = QVBoxLayout(contenido)
        layout.setContentsMargins(0, 0, 0, 0)
        splitter_superior = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        # Pedido explícito de la clienta: "que el primer elemento de cada
        # columna arranque en el pixel 85 como en reservas regulares" —
        # mismo mecanismo que esa pantalla (`_ALTO_TITULO_COLUMNAS_
        # REGULARES`/`quitar_marco_panel_filtros`/`fijar_margen_superior_
        # grilla`, ver más abajo): "Profesional" (columna 1) y "Filtro de
        # localidad"/el encabezado de la grilla (columnas 2 y 3) tienen
        # que arrancar a la misma altura — valor medido programáticamente
        # contra el panel de Filtros de la grilla, mismo criterio que esa
        # pantalla.
        form.setContentsMargins(9, _ALTO_TITULO_COLUMNAS_NOVEDADES, 9, 0)
        self.combo_profesional = QComboBox()
        self.combo_profesional.setFixedWidth(_ANCHO_COMBO_PROFESIONAL)
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._profesional_cambio)
        form.addWidget(_titulo_campo("Profesional"))
        form.addWidget(self.combo_profesional)

        self.spin_anio = _spin_anio(self.conn)
        self.spin_anio.setFixedWidth(_ANCHO_CAMPO)
        self.spin_anio.valueChanged.connect(self._anio_cambio)
        form.addWidget(_titulo_campo("Año calendario a imputar"))
        form.addWidget(self.spin_anio)

        self.campo_desde = _campo_fecha(self.conn)
        self.campo_desde.dateChanged.connect(self._actualizar_simulacion_periodo)
        form.addWidget(_titulo_campo("Desde"))
        form.addWidget(self.campo_desde)
        self.campo_hasta = _campo_fecha(self.conn)
        self.campo_hasta.dateChanged.connect(self._actualizar_simulacion_periodo)
        form.addWidget(_titulo_campo("Hasta"))
        form.addWidget(self.campo_hasta)

        self.etiqueta_simulacion_periodo = QLabel()
        self.etiqueta_simulacion_periodo.setWordWrap(True)
        form.addWidget(self.etiqueta_simulacion_periodo)

        self.boton_crear = QPushButton("Crear vacaciones")
        self.boton_crear.setObjectName("botonPrimario")
        self.boton_crear.setFixedWidth(_ANCHO_CAMPO)
        self.boton_crear.clicked.connect(self._crear)
        form.addWidget(self.boton_crear)
        boton_modificar = QPushButton("Modificar vacaciones")
        boton_modificar.setObjectName("botonSecundario")
        boton_modificar.setFixedWidth(_ANCHO_CAMPO)
        boton_modificar.clicked.connect(self._modificar_seleccionada)
        form.addWidget(boton_modificar)
        boton_cancelar = QPushButton("Anular vacaciones")
        boton_cancelar.setObjectName("botonSecundario")
        boton_cancelar.setFixedWidth(_ANCHO_CAMPO)
        boton_cancelar.clicked.connect(self._cancelar)
        form.addWidget(boton_cancelar)

        form.addWidget(_linea_divisoria())
        self.etiqueta_cupo_utilizado = QLabel()
        self.etiqueta_cupo_disponible = QLabel()
        form.addWidget(self.etiqueta_cupo_utilizado)
        form.addWidget(self.etiqueta_cupo_disponible)

        form.addStretch()
        splitter_superior.addWidget(panel_form)
        self._panel_form_vacaciones = panel_form

        # Sin título (pedido explícito de la clienta: "en la grilla sacar
        # la etiqueta de 'Grilla operativa'") — antes decía "Vista
        # previa: grilla operativa", mismo criterio que Reservas
        # regulares (que tampoco tiene título acá).
        grupo_grilla = QGroupBox()
        layout_grupo_grilla = QVBoxLayout(grupo_grilla)
        layout_grupo_grilla.setContentsMargins(0, 0, 0, 0)
        self.grilla = GrillaOperativaWidget(self.conn)
        # Pedido explícito de la clienta, ronda siguiente a la que armó
        # esta grilla "como en reservas regulares": "dejá la grilla en
        # esta solapa con la visualización fija en 'Reservas
        # regulares'" — mismo mecanismo que esa pantalla (`fijar_modo`,
        # deja el combo "Visualización" bloqueado en ese valor).
        self.grilla.fijar_modo("regular")
        # Pedido explícito de la clienta: check "Ver reservas anteriores
        # (historial completo)" (etiqueta unificada en una ronda
        # posterior, antes decía solo "Ver historial completo") a la
        # derecha del combo de Visualización (bloqueado en "regular"
        # arriba), mismo lugar/mecanismo ya usado en Reservas regulares
        # (`agregar_widget_fila_controles`) — ver `actualizar()` para el
        # filtro que gobierna.
        self.check_ver_historial = QCheckBox("Ver reservas anteriores (historial completo)")
        self.check_ver_historial.stateChanged.connect(self.actualizar)
        self.grilla.agregar_widget_fila_controles(self.check_ver_historial)
        # Pedido explícito de la clienta: "que no aparezcan las
        # referencias de colores ni los colores en la grilla, el único
        # color que quiero que se vea es del azul oscuro, el que marca
        # el profesional filtrado" — `activar_filtro_exclusivo_
        # profesional` ya hace exactamente esto (deja en blanco
        # cualquier celda que no sea del profesional filtrado); sin un
        # profesional filtrado ("Todos los profesionales") no hay nada
        # que resaltar, así que no hace falta la leyenda tampoco — a
        # diferencia de la ronda anterior, acá NO se llama `mostrar_
        # leyenda_colores` (sigue oculta, default de esta grilla
        # compartida).
        self.grilla.activar_filtro_exclusivo_profesional(True)
        # Pedido explícito de la clienta, extendido desde Oferta de
        # consultorios a toda pantalla con esta grilla: Tipo de bloque/
        # Horario y las filas de encabezado quedan siempre visibles al
        # escrolear — solo se escrolea el bloque de datos.
        self.grilla.activar_filas_y_columnas_fijas()
        # Pedido explícito de la clienta, extendido a todo el sistema:
        # sin esto, cuando la grilla necesita scroll horizontal (muchos
        # consultorios), la barra se come alto del viewport sin que el
        # tope mínimo lo contemple — tapaba la última fila y podía
        # disparar un scroll vertical de más, innecesario.
        self.grilla.reservar_alto_scroll_horizontal()
        # Sin título "Filtros" (cada filtro se renombra "Filtro de..."),
        # sin el marco nativo del panel de Filtros — mismo tratamiento
        # visual que Reservas regulares.
        self.grilla.fijar_titulo_filtros("")
        self.grilla.renombrar_etiquetas_filtro()
        self.grilla.quitar_marco_panel_filtros(_ALTO_TITULO_COLUMNAS_NOVEDADES - _ALTO_BASE_GRUPO_GRILLA_NOVEDADES)
        self.grilla.fijar_margen_superior_grilla(_ALTO_TITULO_COLUMNAS_NOVEDADES - _ALTO_BASE_GRUPO_GRILLA_NOVEDADES)
        # Pedido explícito de la clienta: "el cuadro de detalle y su
        # etiqueta en esta solapa eliminalo" — `extraer_detalle` los
        # saca de `_layout_grilla` (donde ocupaban espacio); como acá no
        # se los reubica en ningún otro lado, se ocultan también (sin
        # esto quedarían flotando, fuera de cualquier layout pero
        # igual visibles).
        etiqueta_detalle, texto_detalle = self.grilla.extraer_detalle()
        etiqueta_detalle.hide()
        texto_detalle.hide()
        # Pedido explícito de la clienta: "fija la altura de la grilla de
        # entrada cuando está seleccionado 'Todos los profesionales' que
        # sea lo mismo que cuando elijo a un profesional... quiero que la
        # grilla aparezca así de entrada" — con "Todos" (sin profesional
        # puntual), `_sincronizar_grilla` deja la grilla sin ningún
        # día/unidad marcado (grilla vacía, alto 0); con un profesional
        # elegido, la cantidad de FILAS (horas de Configuración) es
        # siempre la misma, nunca cambia según cuál sea — solo cambia el
        # ANCHO (sus propios días/consultorios). Se mide una sola vez,
        # forzando momentáneamente la grilla sin filtro (`None` en los
        # tres filtros — "todos los días, todas las unidades, sin
        # restricción de pares") para que arme sus filas reales, y se fija
        # ese alto como piso permanente (`setMinimumHeight`, API nativa de
        # `QWidget`) — así la grilla nunca vuelve a colapsar a 0, esté
        # "Todos" seleccionado o no. `_sincronizar_grilla()`, más abajo en
        # este mismo método, deja el filtro real (vacío con "Todos") sin
        # tocar el alto ya fijado acá.
        self.grilla.filtrar_por_unidades(None)
        self.grilla.filtrar_por_dias(None)
        self.grilla.filtrar_por_pares_unidad_dia(None)
        self.grilla.setMinimumHeight(self.grilla.alto_natural_grilla())
        layout_grupo_grilla.addWidget(self.grilla)
        splitter_superior.addWidget(grupo_grilla)

        splitter_superior.setStretchFactor(0, 0)
        splitter_superior.setStretchFactor(1, 1)
        layout.addWidget(splitter_superior, stretch=2)

        scroll.setWidget(contenido)
        # Sin esto, cuando la ventana no alcanza para mostrar todo
        # (splitter + tabla de abajo) de una, `layout_externo` aprieta
        # este `scroll` por debajo de lo que su contenido necesita (en
        # vez de reducir "Vacaciones tomadas", que tiene su propio
        # scroll nativo de sobra para eso) — superponiendo la grilla con
        # "Detalle" en vez de dejar que escrolee. Un piso explícito, del
        # alto que el contenido realmente pide, para que sea siempre
        # "Vacaciones tomadas" la que cede espacio primero.
        scroll.setMinimumHeight(contenido.sizeHint().height())
        layout_externo.addWidget(scroll)

        panel_tabla = QGroupBox("Vacaciones tomadas")
        panel_tabla.setObjectName("panelSolapa")
        layout_tabla = QVBoxLayout(panel_tabla)
        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(7)
        self.tabla.setHorizontalHeaderLabels(
            ["Profesional", "Año calendario", "Desde", "Hasta", "Valor bonificado", "Cupo utilizado %", "Cupo restante %"]
        )
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        instalar_eliminar_con_tecla(self.tabla, self._cancelar)
        # Pedido explícito de la clienta: "amplia el ancho de las
        # columnas para que se aproveche el ancho de la pantalla" —
        # Desde/Hasta/Valor bonificado/Cupo utilizado/Cupo restante se
        # reparten el ancho sobrante del panel (mismo criterio que
        # Registrar pagos/Liquidaciones simuladas), Profesional/Año
        # calendario se quedan con su ancho natural + padding de
        # `_ajustar_columnas`.
        header_vacaciones = self.tabla.horizontalHeader()
        for columna in (2, 3, 4, 5, 6):
            header_vacaciones.setSectionResizeMode(columna, QHeaderView.ResizeMode.Stretch)
        layout_tabla.addWidget(self.tabla, stretch=1)
        # Pedido explícito de la clienta: "que la tabla sea escroleable"
        # — fuera del `scroll` de arriba (que antes envolvía splitter Y
        # tabla, dejando que la página entera escroleara en vez de la
        # tabla sola), mismo criterio que Reservas regulares
        # (`panel_tabla` vive directo en `layout_externo`, con el
        # sobrante de la ventana — la tabla escrolea con su propia barra
        # nativa cuando no entran todas las filas).
        layout_externo.addWidget(panel_tabla, stretch=1)

        self._actualizar_disponibilidad_crear()
        self._sincronizar_grilla()
        self._actualizar_simulacion_periodo()
        self._foco = instalar_enter_avanza_foco(
            [self.combo_profesional, self.spin_anio, self.campo_desde, self.campo_hasta, self.boton_crear],
            parent=self,
        )

    def _profesional_cambio(self) -> None:
        self._sincronizar_grilla()
        self._actualizar_simulacion_periodo()
        self.actualizar()

    def _anio_cambio(self) -> None:
        self._actualizar_fecha_default_por_anio()
        self._actualizar_disponibilidad_crear()
        self.actualizar()

    def _actualizar_simulacion_periodo(self) -> None:
        """Cálculo en vivo del período Desde/Hasta tal cual está tipeado
        ahora (hallazgo #20 F19 de la auditoría, pedido explícito de la
        clienta: "sumá el cálculo en vivo, me parece interesante y
        útil") — reusa `simular_vacacion` (el mismo cálculo exacto que
        hace `crear_vacacion` al guardar) sin llegar a crear nada, así
        que se puede mostrar en cualquier momento mientras se eligen las
        fechas, incluso con datos todavía inválidos (sin profesional, un
        Hasta anterior al Desde, un período que cruza de año) — en esos
        casos se muestra un guión en vez de romper."""
        id_profesional = self.combo_profesional.currentData()
        fecha_desde = self.campo_desde.date().toPython().isoformat()
        fecha_hasta = self.campo_hasta.date().toPython().isoformat()
        if id_profesional is None:
            self.etiqueta_simulacion_periodo.setText("Impacto del período elegido en el cupo: —")
            return
        try:
            sim = simular_vacacion(
                self.conn, id_profesional=id_profesional, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta,
            )
        except (ValueError, ZeroDivisionError):
            self.etiqueta_simulacion_periodo.setText("Impacto del período elegido en el cupo: —")
            return
        texto = (
            f"Impacto del período elegido en el cupo: {sim.fraccion_consumida:.2f} semana(s) "
            f"bonificada(s), {formatear_moneda(sim.valor_bonificado)} — "
            f"cupo consumido {sim.cupo_consumido_pct:.1f}%, restante {sim.cupo_restante_pct:.1f}%"
        )
        if sim.advertencia:
            texto += f"\n{sim.advertencia}"
        self.etiqueta_simulacion_periodo.setText(texto)

    def _actualizar_disponibilidad_crear(self) -> None:
        """"Del año anterior solo consulta": el año elegido para imputar
        ya terminado deja "Crear vacaciones" deshabilitado — se puede
        seguir viendo la tabla y el cupo de ese año, pero no cargar nada
        nuevo ahí."""
        anio_actual = fecha_actual(self.conn).year
        self.boton_crear.setEnabled(self.spin_anio.value() >= anio_actual)

    def _sincronizar_grilla(self) -> None:
        """Mismo criterio que Ausencias: acotada a las unidades (con
        todos sus consultorios) y a los días en los que el profesional ya
        tiene una reserva regular, con su propio horario pintado de azul."""
        id_profesional = self.combo_profesional.currentData()
        pares = pares_dia_unidad_con_reserva_vigente(self.conn, id_profesional)
        ids_unidad = sorted({u for _, u in pares})
        dias = sorted({d for d, _ in pares}, key=DIAS_SEMANA.index)
        self.grilla.filtrar_por_unidades(ids_unidad)
        self.grilla.filtrar_por_dias(dias)
        self.grilla.filtrar_por_pares_unidad_dia(pares)
        self.grilla.filtrar_por_profesional(id_profesional)

    def _actualizar_cupo(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            self.etiqueta_cupo_utilizado.setText("Porcentaje cupo utilizado: —")
            self.etiqueta_cupo_disponible.setText("Porcentaje cupo disponible: —")
            return
        disponible = cupo_restante_actual(self.conn, id_profesional, fecha_referencia=f"{self.spin_anio.value()}-01-01")
        self.etiqueta_cupo_utilizado.setText(f"Porcentaje cupo utilizado: {100 - disponible:.1f}%")
        self.etiqueta_cupo_disponible.setText(f"Porcentaje cupo disponible: {disponible:.1f}%")

    def actualizar(self) -> None:
        """La lista de abajo, sin profesional elegido, muestra las de
        todos; con uno elegido se acota a las suyas. El año de "Año
        calendario a imputar" solo controla qué se va a crear y el cupo
        mostrado más abajo, por eso la lista lleva su propia columna
        "Año calendario" para distinguir a qué período corresponde cada
        fila. Orden por defecto (sin ningún click en un encabezado),
        pedido explícito de la clienta: "Año calendario" de menor a
        mayor, luego "Desde", luego "Hasta", luego Código de profesional
        — "Año calendario" es literalmente el año de FechaDesde, así que
        ordenar por FechaDesde ya alcanza para los dos primeros
        criterios a la vez.

        `check_ver_historial` (pedido explícito de la clienta, mismo
        criterio que Reservas regulares): destildado por defecto, oculta
        cualquier vacación que no afecte en forma total ni parcial al
        mes en curso o posteriores (`FechaHasta` anterior al primer día
        del mes en curso) — antes la lista era siempre el historial
        completo, todos los años. Tildado, vuelve a mostrar todo y la
        tabla se para en el primer registro del mes en curso (pedido
        explícito de la clienta en la ronda de unificación del check)."""
        id_profesional_filtro = self.combo_profesional.currentData()
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        todas = obtener_repositorio(self.conn, "Vacacion").listar()
        filtradas = todas
        if id_profesional_filtro is not None:
            filtradas = [r for r in filtradas if r["IdProfesional"] == id_profesional_filtro]
        hoy = fecha_actual(self.conn)
        primer_dia = primer_dia_mes(hoy.year, hoy.month).isoformat()
        if not self.check_ver_historial.isChecked():
            filtradas = [r for r in filtradas if r["FechaHasta"] >= primer_dia]

        filas: list[tuple[sqlite3.Row, sqlite3.Row | None]] = [
            (r, repo_profesional.obtener(r["IdProfesional"])) for r in filtradas
        ]
        filas.sort(key=lambda t: (
            t[0]["FechaDesde"][:4], t[0]["FechaDesde"], t[0]["FechaHasta"],
            clave_orden_codigo(t[1]["IdCodigo"]) if t[1] else ("", -1, ""),
        ))
        if self._orden.columna is not None:
            filas.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        self._registros = [t[0] for t in filas]

        periodo_en_curso = periodo_actual(self.conn)
        self.tabla.setRowCount(len(filas))
        for i, (r, profesional) in enumerate(filas):
            self.tabla.setItem(i, 0, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            self.tabla.setItem(i, 1, _item_centrado(r["FechaDesde"][:4]))
            # Pedido explícito de la clienta: "contenido de fecha
            # alineado a la derecha" — `item_numero` en vez de
            # `QTableWidgetItem` liso (alineación default a la
            # izquierda), mismo helper que ya usan los importes.
            self.tabla.setItem(i, 2, item_numero(_fmt_fecha_dia_abrev(r["FechaDesde"])))
            self.tabla.setItem(i, 3, item_numero(_fmt_fecha_dia_abrev(r["FechaHasta"])))
            texto_valor = _texto_valor_bonificado(r["ValorBonificado"], r["FechaDesde"], periodo_en_curso)
            self.tabla.setItem(i, 4, item_numero(texto_valor))
            cupo_utilizado = r["CupoConsumidoPorcentaje"]
            self.tabla.setItem(i, 5, item_numero(f"{cupo_utilizado:.1f}%" if cupo_utilizado is not None else ""))
            cupo_restante = r["CupoRestantePorcentaje"]
            self.tabla.setItem(i, 6, item_numero(f"{cupo_restante:.1f}%" if cupo_restante is not None else ""))
        _ajustar_columnas(self.tabla)
        # Pedido explícito de la clienta, ronda de unificación del check
        # en todas las pantallas con grilla: al tildar "Ver reservas
        # anteriores (historial completo)", la tabla queda parada en el
        # primer registro del mes en curso en vez de arrancar escroleada
        # en lo más viejo — mismo mecanismo que ya usa Reservas aisladas
        # (acá anclado al mes en curso, no a hoy exacto, porque son
        # rangos de fechas y no un día puntual). Solo con el orden por
        # defecto — un click en un encabezado cambia el criterio.
        if self.check_ver_historial.isChecked() and self._orden.columna is None:
            indice = next((i for i, r in enumerate(self._registros) if r["FechaHasta"] >= primer_dia), None)
            if indice is not None:
                self.tabla.scrollToItem(self.tabla.item(indice, 0), QAbstractItemView.ScrollHint.PositionAtTop)
        self._actualizar_cupo()
        self.grilla.actualizar()

    @staticmethod
    def _clave_orden(columna: int):
        claves = {
            0: lambda t: clave_orden_codigo(_texto_profesional(t[1])) if t[1] else ("", -1, ""),
            1: lambda t: t[0]["FechaDesde"][:4],
            2: lambda t: t[0]["FechaDesde"],
            3: lambda t: t[0]["FechaHasta"],
            4: lambda t: t[0]["ValorBonificado"] or 0,
            5: lambda t: t[0]["CupoConsumidoPorcentaje"] or 0,
            6: lambda t: t[0]["CupoRestantePorcentaje"] or 0,
        }
        return claves[columna]

    def _crear(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        anio_actual = fecha_actual(self.conn).year
        if self.spin_anio.value() < anio_actual:
            QMessageBox.warning(
                self, "Crear vacaciones", "No se puede imputar una vacación a un año calendario que ya terminó.",
            )
            return
        if id_profesional is None:
            QMessageBox.warning(self, "Crear vacaciones", "Elegí un profesional.")
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        lineas = [
            f"Profesional: {_texto_profesional(profesional) if profesional else '?'}",
            f"Año calendario a imputar: {self.spin_anio.value()}",
            f"Desde: {_fmt_fecha_dia_abrev(self.campo_desde.date().toPython().isoformat())}",
            f"Hasta: {_fmt_fecha_dia_abrev(self.campo_hasta.date().toPython().isoformat())}",
        ]
        if not confirmar_datos_antes_de_crear(self, "Crear vacaciones", lineas):
            return
        try:
            _id, advertencias = crear_vacacion(
                self.conn, id_profesional=id_profesional,
                fecha_desde=self.campo_desde.date().toPython().isoformat(),
                fecha_hasta=self.campo_hasta.date().toPython().isoformat(),
            )
        except ValueError as error:
            QMessageBox.warning(self, "Crear vacaciones", str(error))
            return
        self.conn.commit()
        # Pedido explícito de la clienta: alerta de éxito al completar
        # cualquier proceso de las cuatro solapas de "Registro de
        # ausencias" — antes acá solo se avisaba si había advertencias.
        mensaje = "Vacación cargada con éxito."
        if advertencias:
            mensaje += "\n\n" + "\n".join(advertencias)
        QMessageBox.information(self, "Vacación creada", mensaje)
        # Bug real reportado por la clienta: agendar una vacación para un
        # mes futuro no tiene que regenerar/marcar como no enviada la
        # liquidación del período en curso — ver `_rango_afecta_periodo_
        # actual`.
        if _rango_afecta_periodo_actual(
            self.conn, self.campo_desde.date().toPython().isoformat(), self.campo_hasta.date().toPython().isoformat(),
        ):
            regenerar_si_corresponde(self.conn, id_profesional=id_profesional, periodo=periodo_actual(self.conn))
            self.conn.commit()
        self.actualizar()
        self._actualizar_simulacion_periodo()
        self.combo_profesional.setFocus()

    def _fila_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._registros[filas[0].row()]

    def _cancelar_registro(self, registro: sqlite3.Row, titulo: str) -> bool:
        try:
            cancelar_vacacion(self.conn, registro["IdVacacion"])
        except ValueError as error:
            QMessageBox.warning(self, titulo, str(error))
            return False
        self.conn.commit()
        # Mismo criterio que `_crear`: anular una vacación de un mes
        # futuro no afecta la liquidación del período en curso.
        if _rango_afecta_periodo_actual(self.conn, registro["FechaDesde"], registro["FechaHasta"]):
            regenerar_si_corresponde(
                self.conn, id_profesional=registro["IdProfesional"], periodo=periodo_actual(self.conn),
            )
            self.conn.commit()
        self.actualizar()
        self._actualizar_simulacion_periodo()
        return True

    def _cancelar(self) -> None:
        registro = self._fila_seleccionada()
        if registro is None:
            return
        if self._cancelar_registro(registro, "Anular vacaciones"):
            QMessageBox.information(self, "Anular vacaciones", "Vacación anulada con éxito.")
            self.combo_profesional.setFocus()

    def _modificar_seleccionada(self) -> None:
        """Mismo criterio que Ausencias: anula la vacación seleccionada
        (bloquea si ya hay una aislada de otro profesional asignada
        aprovechando el consultorio liberado) y precarga el formulario
        con sus datos para dar de alta la versión corregida."""
        registro = self._fila_seleccionada()
        if registro is None:
            QMessageBox.warning(self, "Modificar vacaciones", "Elegí una fila de la tabla para modificar.")
            return
        if not self._cancelar_registro(registro, "Modificar vacaciones"):
            return

        indice_profesional = self.combo_profesional.findData(registro["IdProfesional"])
        if indice_profesional >= 0:
            self.combo_profesional.setCurrentIndex(indice_profesional)
        self.campo_desde.setDate(QDate.fromString(registro["FechaDesde"], "yyyy-MM-dd"))
        self.campo_hasta.setDate(QDate.fromString(registro["FechaHasta"], "yyyy-MM-dd"))
        self.spin_anio.setValue(int(registro["FechaDesde"][:4]))
        self._sincronizar_grilla()
        QMessageBox.information(
            self, "Modificar vacaciones",
            'Vacación anulada. Corregí los datos en el formulario y volvé a tocar "Crear vacaciones" para confirmar los cambios.',
        )


class _PanelLicencias(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._registros: list[sqlite3.Row] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """`setFocus()` durante la construcción no alcanza a "pegar":
        el QTabWidget contenedor todavía no está mostrado y se termina
        quedando el foco en su tab bar. Al mostrarse la pestaña (al
        abrir la pantalla o volver a esta solapa) se repite el pedido
        de foco en Profesional, que es cuando realmente surte efecto."""
        super().showEvent(event)
        self.reiniciar()

    def reiniciar(self) -> None:
        """Punto #1.4: vuelve la solapa al estado "recién entrada" —
        Profesional a "Todos los profesionales", Tipo de licencia al
        primero (con su % de bonificación precargado), Desde a hoy,
        Hasta a "(sin fecha)", check "Ver reservas anteriores (historial
        completo)" destildado, orden de la tabla reiniciado y foco en
        Profesional."""
        self._orden.reiniciar()
        self._cargar_combo_profesional()
        self.combo_profesional.setCurrentIndex(0)
        self._cargar_combo_tipo()
        self.combo_tipo.setCurrentIndex(0)
        self._precargar_porcentaje()
        hoy = fecha_actual(self.conn)
        self.campo_desde.setDate(QDate(hoy.year, hoy.month, hoy.day))
        self.campo_hasta.setDate(_FECHA_SIN_DATO)
        self.check_ver_historial.setChecked(False)
        self.actualizar()
        self.combo_profesional.setFocus()

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta — ver `_PanelVacaciones.
        _cargar_combo_profesional`, mismo motivo y mecanismo."""
        self.combo_profesional.blockSignals(True)
        self.combo_profesional.clear()
        self.combo_profesional.addItem("Todos los profesionales", None)
        for id_, etiqueta in _opciones_profesional(self.conn, _CATEGORIAS_TODAS):
            self.combo_profesional.addItem(etiqueta, id_)
        self.combo_profesional.blockSignals(False)

    def _cargar_combo_tipo(self) -> None:
        """Bug real reportado por la clienta: "Creé un nuevo tipo de
        licencia, y tuve que salir del programa y volver a ingresar
        para poder usar ese concepto para registrar con un
        profesional". El combo se armaba una sola vez, al construir la
        pantalla (`_armar_ui`) — un alta nueva en el catálogo "Tipos de
        licencia" (otra solapa) nunca se reflejaba acá, ni volviendo a
        entrar a esta solapa ni con F5, porque nada volvía a leer la
        tabla. Se recarga en cada `reiniciar()` (ídem `_cargar_combo_
        profesional`, mismo mecanismo con `blockSignals` para no
        disparar `_tipo_cambio` en cada ítem agregado)."""
        self.combo_tipo.blockSignals(True)
        self.combo_tipo.clear()
        for t in obtener_repositorio(self.conn, "TipoLicencia").listar(Activo=1):
            self.combo_tipo.addItem(t["Nombre"], t["IdTipoLicencia"])
        self.combo_tipo.blockSignals(False)

    def _armar_ui(self) -> None:
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        # Sin espaciado default de Qt entre lo de arriba y la tabla —
        # mismo criterio que Vacaciones/Reservas regulares.
        layout_externo.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout = QVBoxLayout(contenido)
        layout.setContentsMargins(0, 0, 0, 0)
        splitter_superior = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        # Pedido explícito de la clienta ("todos los cambios que te pedí
        # en la solapa de vacaciones replicalos en estas solapas"): ver
        # el comentario completo de `_ALTO_TITULO_COLUMNAS_NOVEDADES`
        # más arriba en este archivo — "Profesional" y "Filtro de
        # localidad"/la grilla tienen que arrancar a la misma altura.
        form.setContentsMargins(9, _ALTO_TITULO_COLUMNAS_NOVEDADES, 9, 0)
        self.combo_profesional = QComboBox()
        self.combo_profesional.setFixedWidth(_ANCHO_COMBO_PROFESIONAL)
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._profesional_cambio)
        form.addWidget(_titulo_campo("Profesional"))
        form.addWidget(self.combo_profesional)

        self.combo_tipo = QComboBox()
        self.combo_tipo.setFixedWidth(_ANCHO_CAMPO)
        self._cargar_combo_tipo()
        self.combo_tipo.currentIndexChanged.connect(self._tipo_cambio)
        form.addWidget(_titulo_campo("Tipo de licencia"))
        form.addWidget(self.combo_tipo)

        self.spin_porcentaje = QDoubleSpinBox()
        self.spin_porcentaje.setRange(0, 100)
        self.spin_porcentaje.setSuffix(" %")
        self.spin_porcentaje.setFixedWidth(_ANCHO_CAMPO)
        form.addWidget(_titulo_campo("% de bonificación (editable caso por caso)"))
        form.addWidget(self.spin_porcentaje)
        self._precargar_porcentaje()

        self.campo_desde = _campo_fecha(self.conn)
        form.addWidget(_titulo_campo("Desde"))
        form.addWidget(self.campo_desde)
        self.campo_hasta = _campo_fecha_opcional(self.conn)
        form.addWidget(_titulo_campo("Hasta (vacío si el tipo la calcula sola)"))
        form.addWidget(self.campo_hasta)

        self.boton_crear = QPushButton("Crear licencia")
        self.boton_crear.setObjectName("botonPrimario")
        self.boton_crear.setFixedWidth(_ANCHO_CAMPO)
        self.boton_crear.clicked.connect(self._crear)
        form.addWidget(self.boton_crear)
        boton_modificar = QPushButton("Modificar licencia")
        boton_modificar.setObjectName("botonSecundario")
        boton_modificar.setFixedWidth(_ANCHO_CAMPO)
        boton_modificar.clicked.connect(self._modificar_seleccionada)
        form.addWidget(boton_modificar)
        boton_cancelar = QPushButton("Anular licencia")
        boton_cancelar.setObjectName("botonSecundario")
        boton_cancelar.setFixedWidth(_ANCHO_CAMPO)
        boton_cancelar.clicked.connect(self._cancelar)
        form.addWidget(boton_cancelar)

        form.addStretch()
        splitter_superior.addWidget(panel_form)
        self._panel_form_licencias = panel_form

        # Sin título (pedido explícito de la clienta, replicado de
        # Vacaciones) — antes decía "Vista previa: grilla operativa".
        grupo_grilla = QGroupBox()
        layout_grupo_grilla = QVBoxLayout(grupo_grilla)
        layout_grupo_grilla.setContentsMargins(0, 0, 0, 0)
        self.grilla = GrillaOperativaWidget(self.conn)
        # Pedido explícito de la clienta, replicado de Vacaciones: la
        # grilla queda fija en "Reservas regulares" y solo se ve el azul
        # oscuro del profesional filtrado — ver el comentario completo
        # en `_PanelVacaciones._armar_ui`.
        self.grilla.fijar_modo("regular")
        self.grilla.activar_filtro_exclusivo_profesional(True)
        # Pedido explícito de la clienta, ronda de unificación del check
        # en todas las pantallas con grilla: "Ver reservas anteriores
        # (historial completo)" a la derecha del combo de Visualización,
        # mismo mecanismo y misma etiqueta que Vacaciones/Reservas
        # regulares — ver `actualizar()` para el filtro que gobierna.
        self.check_ver_historial = QCheckBox("Ver reservas anteriores (historial completo)")
        self.check_ver_historial.stateChanged.connect(self.actualizar)
        self.grilla.agregar_widget_fila_controles(self.check_ver_historial)
        # Pedido explícito de la clienta, extendido desde Oferta de
        # consultorios a toda pantalla con esta grilla: Tipo de bloque/
        # Horario y las filas de encabezado quedan siempre visibles al
        # escrolear — solo se escrolea el bloque de datos.
        self.grilla.activar_filas_y_columnas_fijas()
        # Pedido explícito de la clienta, extendido a todo el sistema:
        # sin esto, cuando la grilla necesita scroll horizontal (muchos
        # consultorios), la barra se come alto del viewport sin que el
        # tope mínimo lo contemple — tapaba la última fila y podía
        # disparar un scroll vertical de más, innecesario.
        self.grilla.reservar_alto_scroll_horizontal()
        self.grilla.fijar_titulo_filtros("")
        self.grilla.renombrar_etiquetas_filtro()
        self.grilla.quitar_marco_panel_filtros(_ALTO_TITULO_COLUMNAS_NOVEDADES - _ALTO_BASE_GRUPO_GRILLA_NOVEDADES)
        self.grilla.fijar_margen_superior_grilla(_ALTO_TITULO_COLUMNAS_NOVEDADES - _ALTO_BASE_GRUPO_GRILLA_NOVEDADES)
        # Pedido explícito de la clienta, replicado de Vacaciones: sin
        # cuadro "Detalle" ni su etiqueta en esta solapa.
        etiqueta_detalle, texto_detalle = self.grilla.extraer_detalle()
        etiqueta_detalle.hide()
        texto_detalle.hide()
        # Pedido explícito de la clienta, replicado de Vacaciones: la
        # grilla tiene que arrancar con la misma altura esté o no
        # elegido un profesional puntual — ver el comentario completo en
        # `_PanelVacaciones._armar_ui`.
        self.grilla.filtrar_por_unidades(None)
        self.grilla.filtrar_por_dias(None)
        self.grilla.filtrar_por_pares_unidad_dia(None)
        self.grilla.setMinimumHeight(self.grilla.alto_natural_grilla())
        layout_grupo_grilla.addWidget(self.grilla)
        splitter_superior.addWidget(grupo_grilla)

        splitter_superior.setStretchFactor(0, 0)
        splitter_superior.setStretchFactor(1, 1)
        layout.addWidget(splitter_superior, stretch=2)

        scroll.setWidget(contenido)
        # Pedido explícito de la clienta, replicado de Vacaciones: piso
        # explícito para que sea siempre "Licencias tomadas" la que cede
        # espacio primero — ver el comentario completo en
        # `_PanelVacaciones._armar_ui`.
        scroll.setMinimumHeight(contenido.sizeHint().height())
        layout_externo.addWidget(scroll)

        panel_tabla = QGroupBox("Licencias tomadas")
        panel_tabla.setObjectName("panelSolapa")
        layout_tabla = QVBoxLayout(panel_tabla)
        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(6)
        self.tabla.setHorizontalHeaderLabels(
            ["Profesional", "Tipo", "Desde", "Hasta", "Bonificación", "Valor bonificado"]
        )
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        instalar_eliminar_con_tecla(self.tabla, self._cancelar)
        # Pedido explícito de la clienta, replicado de Vacaciones: las
        # columnas se reparten el ancho sobrante del panel, "Profesional"
        # se queda con su ancho natural + padding de `_ajustar_columnas`.
        header_licencias = self.tabla.horizontalHeader()
        for columna in (1, 2, 3, 4, 5):
            header_licencias.setSectionResizeMode(columna, QHeaderView.ResizeMode.Stretch)
        layout_tabla.addWidget(self.tabla, stretch=1)
        # Pedido explícito de la clienta, replicado de Vacaciones: la
        # tabla queda fuera del `scroll` de arriba, con su propio scroll
        # nativo.
        layout_externo.addWidget(panel_tabla, stretch=1)

        self._sincronizar_grilla()
        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_profesional, self.combo_tipo, self.spin_porcentaje,
                self.campo_desde, self.campo_hasta, self.boton_crear,
            ],
            parent=self,
        )

    def _profesional_cambio(self) -> None:
        self._sincronizar_grilla()
        self.actualizar()

    def _tipo_cambio(self) -> None:
        self._precargar_porcentaje()
        self.actualizar()

    def _sincronizar_grilla(self) -> None:
        """Mismo criterio que Ausencias: acotada a las unidades (con
        todos sus consultorios) y a los días en los que el profesional ya
        tiene una reserva regular, con su propio horario pintado de azul."""
        id_profesional = self.combo_profesional.currentData()
        pares = pares_dia_unidad_con_reserva_vigente(self.conn, id_profesional)
        ids_unidad = sorted({u for _, u in pares})
        dias = sorted({d for d, _ in pares}, key=DIAS_SEMANA.index)
        self.grilla.filtrar_por_unidades(ids_unidad)
        self.grilla.filtrar_por_dias(dias)
        self.grilla.filtrar_por_pares_unidad_dia(pares)
        self.grilla.filtrar_por_profesional(id_profesional)

    def _precargar_porcentaje(self) -> None:
        id_tipo = self.combo_tipo.currentData()
        tipo = obtener_repositorio(self.conn, "TipoLicencia").obtener(id_tipo) if id_tipo is not None else None
        self.spin_porcentaje.setValue(tipo["PorcentajeBonificacion"] if tipo else 0)

    def actualizar(self) -> None:
        """Sin profesional elegido ("Todos los profesionales") muestra
        las licencias de todos; con uno elegido, todas las de ese
        profesional (no hay filtro de año: los cupos de licencia no son
        anuales). Orden por defecto (pedido explícito de la clienta: "que
        las licencias se ordenen en la tabla de más próximo arriba a lo
        que viene después luego"): `FechaDesde` ascendente y, a igualdad
        de fecha, por código de profesional — overridable haciendo click
        en el título de una columna (ver `OrdenTabla`). El mismo orden se
        traslada al PDF de liquidaciones (`_calcular_descuento_licencias`
        en `liquidaciones.py`, que ordena igual).

        `check_ver_historial` (pedido explícito de la clienta, ronda de
        unificación del check en todas las pantallas con grilla, mismo
        criterio que Vacaciones): destildado por defecto, oculta
        cualquier licencia que no afecte en forma total ni parcial al
        mes en curso o posteriores (`FechaHasta` anterior al primer día
        del mes en curso). Tildado, vuelve a mostrar todo y la tabla se
        para en el primer registro del mes en curso."""
        id_profesional_filtro = self.combo_profesional.currentData()
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        cache_tipo = {t["IdTipoLicencia"]: t for t in obtener_repositorio(self.conn, "TipoLicencia").listar()}
        todas = obtener_repositorio(self.conn, "Licencia").listar()
        filtradas = todas
        if id_profesional_filtro is not None:
            filtradas = [r for r in filtradas if r["IdProfesional"] == id_profesional_filtro]
        hoy = fecha_actual(self.conn)
        primer_dia = primer_dia_mes(hoy.year, hoy.month).isoformat()
        if not self.check_ver_historial.isChecked():
            filtradas = [r for r in filtradas if r["FechaHasta"] >= primer_dia]

        filas: list[tuple[sqlite3.Row, sqlite3.Row | None]] = [
            (r, repo_profesional.obtener(r["IdProfesional"])) for r in filtradas
        ]
        filas.sort(key=lambda t: clave_orden_codigo(t[1]["IdCodigo"]) if t[1] else ("", -1, ""))
        filas.sort(key=lambda t: t[0]["FechaDesde"])
        if self._orden.columna is not None:
            clave = self._clave_orden(self._orden.columna, cache_tipo)
            filas.sort(key=clave, reverse=not self._orden.ascendente)
        self._registros = [t[0] for t in filas]

        periodo_en_curso = periodo_actual(self.conn)
        self.tabla.setRowCount(len(filas))
        for i, (r, profesional) in enumerate(filas):
            self.tabla.setItem(i, 0, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            tipo = cache_tipo.get(r["IdTipoLicencia"])
            self.tabla.setItem(i, 1, QTableWidgetItem(tipo["Nombre"] if tipo else "?"))
            # Pedido explícito de la clienta, replicado de Vacaciones:
            # fecha alineada a la derecha.
            self.tabla.setItem(i, 2, item_numero(_fmt_fecha_dia_abrev(r["FechaDesde"])))
            self.tabla.setItem(i, 3, item_numero(_fmt_fecha_dia_abrev(r["FechaHasta"])))
            porcentaje = r["PorcentajeBonificacionAplicado"]
            self.tabla.setItem(i, 4, item_numero(f"{porcentaje:.1f}%" if porcentaje is not None else ""))
            texto_valor = _texto_valor_bonificado(r["ValorBonificado"], r["FechaDesde"], periodo_en_curso)
            self.tabla.setItem(i, 5, item_numero(texto_valor))
        _ajustar_columnas(self.tabla)
        # Mismo mecanismo que Vacaciones: al tildar el check, la tabla
        # queda parada en el primer registro del mes en curso (solo con
        # el orden por defecto, sin ningún click en un encabezado).
        if self.check_ver_historial.isChecked() and self._orden.columna is None:
            indice = next((i for i, r in enumerate(self._registros) if r["FechaHasta"] >= primer_dia), None)
            if indice is not None:
                self.tabla.scrollToItem(self.tabla.item(indice, 0), QAbstractItemView.ScrollHint.PositionAtTop)
        self.grilla.actualizar()

    @staticmethod
    def _clave_orden(columna: int, cache_tipo: dict):
        claves = {
            0: lambda t: clave_orden_codigo(_texto_profesional(t[1])) if t[1] else ("", -1, ""),
            1: lambda t: (cache_tipo.get(t[0]["IdTipoLicencia"]) or {}).get("Nombre", ""),
            2: lambda t: t[0]["FechaDesde"],
            3: lambda t: t[0]["FechaHasta"],
            4: lambda t: t[0]["PorcentajeBonificacionAplicado"] or 0,
            5: lambda t: t[0]["ValorBonificado"] or 0,
        }
        return claves[columna]

    def _crear(self) -> None:
        id_tipo = self.combo_tipo.currentData()
        if id_tipo is None:
            QMessageBox.warning(self, "Crear licencia", "Primero hay que cargar un tipo de licencia.")
            return
        tipo = obtener_repositorio(self.conn, "TipoLicencia").obtener(id_tipo)
        porcentaje_tipo = tipo["PorcentajeBonificacion"] if tipo else 0
        if self.spin_porcentaje.value() != porcentaje_tipo:
            respuesta = QMessageBox.question(
                self, "Crear licencia",
                f"El porcentaje de bonificación de '{tipo['Nombre']}' es {porcentaje_tipo:.1f}% en realidad, "
                f"pero se va a cargar con {self.spin_porcentaje.value():.1f}%. ¿Confirmar de todas formas?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if respuesta != QMessageBox.StandardButton.Yes:
                return
        fecha_desde = self.campo_desde.date().toPython().isoformat()
        fecha_hasta = (
            None if self.campo_hasta.date() == _FECHA_SIN_DATO
            else self.campo_hasta.date().toPython().isoformat()
        )
        try:
            _id, advertencias = crear_licencia(
                self.conn, id_profesional=self.combo_profesional.currentData(), id_tipo_licencia=id_tipo,
                fecha_desde=fecha_desde, fecha_hasta=fecha_hasta,
                porcentaje_bonificacion=self.spin_porcentaje.value(),
            )
        except ValueError as error:
            QMessageBox.warning(self, "Crear licencia", str(error))
            return
        self.conn.commit()
        # Pedido explícito de la clienta: alerta de éxito al completar
        # cualquier proceso de las cuatro solapas de "Registro de
        # ausencias" — antes acá solo se avisaba si había advertencias.
        mensaje = "Licencia cargada con éxito."
        if advertencias:
            mensaje += "\n\n" + "\n".join(advertencias)
        QMessageBox.information(self, "Licencia creada", mensaje)
        # Mismo criterio que Vacaciones: si la licencia recién cargada afecta
        # al período en curso (su valor bonificado se prorratea contra ese
        # mes), la liquidación ya emitida de ese período tiene que
        # regenerarse y quedar marcada como no enviada — pero no si cae
        # fuera de rango (ver `_rango_afecta_periodo_actual`).
        if _rango_afecta_periodo_actual(self.conn, fecha_desde, fecha_hasta):
            regenerar_si_corresponde(
                self.conn, id_profesional=self.combo_profesional.currentData(), periodo=periodo_actual(self.conn)
            )
            self.conn.commit()
        self.actualizar()
        self.combo_profesional.setFocus()

    def _fila_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._registros[filas[0].row()]

    def _cancelar_registro(self, registro: sqlite3.Row, titulo: str) -> bool:
        try:
            cancelar_licencia(self.conn, registro["IdLicencia"])
        except ValueError as error:
            QMessageBox.warning(self, titulo, str(error))
            return False
        self.conn.commit()
        # Mismo criterio que `_crear`: anular una licencia de un mes
        # futuro no afecta la liquidación del período en curso.
        if _rango_afecta_periodo_actual(self.conn, registro["FechaDesde"], registro["FechaHasta"]):
            regenerar_si_corresponde(
                self.conn, id_profesional=registro["IdProfesional"], periodo=periodo_actual(self.conn),
            )
            self.conn.commit()
        self.actualizar()
        return True

    def _cancelar(self) -> None:
        registro = self._fila_seleccionada()
        if registro is None:
            return
        if self._cancelar_registro(registro, "Anular licencia"):
            QMessageBox.information(self, "Anular licencia", "Licencia anulada con éxito.")
            self.combo_profesional.setFocus()

    def _modificar_seleccionada(self) -> None:
        registro = self._fila_seleccionada()
        if registro is None:
            QMessageBox.warning(self, "Modificar licencia", "Elegí una fila de la tabla para modificar.")
            return
        if not self._cancelar_registro(registro, "Modificar licencia"):
            return

        indice_profesional = self.combo_profesional.findData(registro["IdProfesional"])
        if indice_profesional >= 0:
            self.combo_profesional.setCurrentIndex(indice_profesional)
        indice_tipo = self.combo_tipo.findData(registro["IdTipoLicencia"])
        if indice_tipo >= 0:
            self.combo_tipo.setCurrentIndex(indice_tipo)
        self.spin_porcentaje.setValue(registro["PorcentajeBonificacionAplicado"] or 0)
        self.campo_desde.setDate(QDate.fromString(registro["FechaDesde"], "yyyy-MM-dd"))
        self.campo_hasta.setDate(QDate.fromString(registro["FechaHasta"], "yyyy-MM-dd"))
        self._sincronizar_grilla()
        QMessageBox.information(
            self, "Modificar licencia",
            'Licencia anulada. Corregí los datos en el formulario y volvé a tocar "Crear licencia" para confirmar los cambios.',
        )


def _fmt_horario_ausencia(registro: sqlite3.Row) -> str:
    if registro["HoraInicio"] is None or registro["HoraFin"] is None:
        return "Todo el día"
    return _fmt_horario(registro["HoraInicio"], registro["HoraFin"])


class _PanelAusencias(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._registros: list[sqlite3.Row] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """`setFocus()` durante la construcción no alcanza a "pegar":
        el QTabWidget contenedor todavía no está mostrado y se termina
        quedando el foco en su tab bar. Al mostrarse la pestaña (al
        abrir la pantalla o volver a esta solapa) se repite el pedido
        de foco en Profesional, que es cuando realmente surte efecto."""
        super().showEvent(event)
        self.reiniciar()

    def reiniciar(self) -> None:
        """Punto #1.4: vuelve la solapa al estado "recién entrada" —
        Profesional a "Todos los profesionales", Motivo al primero,
        Desde/Hasta a hoy, Horario puntual destildado con su horario
        default (9 a 10), check "Ver reservas anteriores (historial
        completo)" destildado, orden de la tabla reiniciado y foco en
        Profesional."""
        self._orden.reiniciar()
        self._cargar_combo_profesional()
        self.combo_profesional.setCurrentIndex(0)
        self.combo_motivo.setCurrentIndex(0)
        hoy = fecha_actual(self.conn)
        self.campo_desde.setDate(QDate(hoy.year, hoy.month, hoy.day))
        self.campo_hasta.setDate(QDate(hoy.year, hoy.month, hoy.day))
        self.grupo_horario.setChecked(False)
        self.spin_hora_desde.setValue(9)
        self.spin_hora_hasta.setValue(10)
        self.check_ver_historial.setChecked(False)
        self.actualizar()
        self.combo_profesional.setFocus()

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta — ver `_PanelVacaciones.
        _cargar_combo_profesional`, mismo motivo y mecanismo."""
        self.combo_profesional.blockSignals(True)
        self.combo_profesional.clear()
        self.combo_profesional.addItem("Todos los profesionales", None)
        for id_, etiqueta in _opciones_profesional(self.conn, _CATEGORIAS_TODAS):
            self.combo_profesional.addItem(etiqueta, id_)
        self.combo_profesional.blockSignals(False)

    def _armar_ui(self) -> None:
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        # Sin espaciado default de Qt entre lo de arriba y la tabla —
        # mismo criterio que Vacaciones/Licencias/Reservas regulares.
        layout_externo.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout = QVBoxLayout(contenido)
        layout.setContentsMargins(0, 0, 0, 0)
        splitter_superior = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        # Pedido explícito de la clienta ("todos los cambios que te pedí
        # en la solapa de vacaciones replicalos en estas solapas"): ver
        # el comentario completo de `_ALTO_TITULO_COLUMNAS_NOVEDADES`
        # más arriba en este archivo — "Profesional" y "Filtro de
        # localidad"/la grilla tienen que arrancar a la misma altura.
        form.setContentsMargins(9, _ALTO_TITULO_COLUMNAS_NOVEDADES, 9, 0)
        self.combo_profesional = QComboBox()
        self.combo_profesional.setFixedWidth(_ANCHO_COMBO_PROFESIONAL)
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._profesional_cambio)
        form.addWidget(_titulo_campo("Profesional"))
        form.addWidget(self.combo_profesional)

        self.combo_motivo = QComboBox()
        self.combo_motivo.setEditable(True)
        self.combo_motivo.setFixedWidth(_ANCHO_CAMPO)
        for valor in valores_lista(self.conn, "MotivoAusencia"):
            self.combo_motivo.addItem(valor)
        form.addWidget(_titulo_campo("Motivo"))
        form.addWidget(self.combo_motivo)

        self.campo_desde = _campo_fecha(self.conn)
        self.campo_desde.dateChanged.connect(self._actualizar_disponibilidad_horario)
        form.addWidget(_titulo_campo("Desde"))
        form.addWidget(self.campo_desde)
        self.campo_hasta = _campo_fecha(self.conn)
        self.campo_hasta.dateChanged.connect(self._actualizar_disponibilidad_horario)
        form.addWidget(_titulo_campo("Hasta"))
        form.addWidget(self.campo_hasta)

        self.grupo_horario = QGroupBox("Horario puntual (solo si es por un día)")
        self.grupo_horario.setCheckable(True)
        self.grupo_horario.setChecked(False)
        fila_horario = QHBoxLayout(self.grupo_horario)
        self.spin_hora_desde = _SpinHorario()
        self.spin_hora_desde.setRange(0, 23)
        self.spin_hora_desde.setValue(9)
        self.spin_hora_hasta = _SpinHorario()
        self.spin_hora_hasta.setRange(1, 24)
        self.spin_hora_hasta.setValue(10)
        fila_horario.addWidget(_titulo_campo("Desde"))
        fila_horario.addWidget(self.spin_hora_desde)
        fila_horario.addWidget(_titulo_campo("Hasta"))
        fila_horario.addWidget(self.spin_hora_hasta)
        form.addWidget(self.grupo_horario)
        self._actualizar_disponibilidad_horario()

        boton = QPushButton("Crear ausencia")
        boton.setObjectName("botonPrimario")
        boton.setFixedWidth(_ANCHO_CAMPO)
        boton.clicked.connect(self._crear)
        form.addWidget(boton)
        self.boton_modificar = QPushButton("Modificar ausencia seleccionada")
        self.boton_modificar.setObjectName("botonSecundario")
        self.boton_modificar.setFixedWidth(_ANCHO_CAMPO)
        self.boton_modificar.clicked.connect(self._modificar_seleccionada)
        form.addWidget(self.boton_modificar)
        self.boton_cancelar = QPushButton("Anular ausencia seleccionada")
        self.boton_cancelar.setObjectName("botonSecundario")
        self.boton_cancelar.setFixedWidth(_ANCHO_CAMPO)
        self.boton_cancelar.clicked.connect(self._cancelar)
        form.addWidget(self.boton_cancelar)
        form.addStretch()
        splitter_superior.addWidget(panel_form)
        self._panel_form_ausencias = panel_form

        # Sin título (pedido explícito de la clienta, replicado de
        # Vacaciones) — antes decía "Vista previa: grilla operativa".
        grupo_grilla = QGroupBox()
        layout_grupo_grilla = QVBoxLayout(grupo_grilla)
        layout_grupo_grilla.setContentsMargins(0, 0, 0, 0)
        self.grilla = GrillaOperativaWidget(self.conn)
        # Pedido explícito de la clienta, replicado de Vacaciones: la
        # grilla queda fija en "Reservas regulares" y solo se ve el azul
        # oscuro del profesional filtrado — ver el comentario completo
        # en `_PanelVacaciones._armar_ui`. `activar_resalte_ausencias`
        # (pedido puntual, anterior, propio de esta solapa — no tocado)
        # sigue funcionando igual sobre las celdas del profesional
        # filtrado, que el filtro exclusivo no toca.
        self.grilla.fijar_modo("regular")
        self.grilla.activar_filtro_exclusivo_profesional(True)
        self.grilla.activar_resalte_ausencias(True)
        # Pedido explícito de la clienta, ronda de unificación del check
        # en todas las pantallas con grilla: "Ver reservas anteriores
        # (historial completo)" a la derecha del combo de Visualización,
        # mismo mecanismo y misma etiqueta que Vacaciones/Licencias —
        # ver `actualizar()` para el filtro que gobierna.
        self.check_ver_historial = QCheckBox("Ver reservas anteriores (historial completo)")
        self.check_ver_historial.stateChanged.connect(self.actualizar)
        self.grilla.agregar_widget_fila_controles(self.check_ver_historial)
        # Pedido explícito de la clienta, extendido desde Oferta de
        # consultorios a toda pantalla con esta grilla: Tipo de bloque/
        # Horario y las filas de encabezado quedan siempre visibles al
        # escrolear — solo se escrolea el bloque de datos.
        self.grilla.activar_filas_y_columnas_fijas()
        # Pedido explícito de la clienta, extendido a todo el sistema:
        # sin esto, cuando la grilla necesita scroll horizontal (muchos
        # consultorios), la barra se come alto del viewport sin que el
        # tope mínimo lo contemple — tapaba la última fila y podía
        # disparar un scroll vertical de más, innecesario.
        self.grilla.reservar_alto_scroll_horizontal()
        self.grilla.fijar_titulo_filtros("")
        self.grilla.renombrar_etiquetas_filtro()
        self.grilla.quitar_marco_panel_filtros(_ALTO_TITULO_COLUMNAS_NOVEDADES - _ALTO_BASE_GRUPO_GRILLA_NOVEDADES)
        self.grilla.fijar_margen_superior_grilla(_ALTO_TITULO_COLUMNAS_NOVEDADES - _ALTO_BASE_GRUPO_GRILLA_NOVEDADES)
        # Pedido explícito de la clienta, replicado de Vacaciones: sin
        # cuadro "Detalle" ni su etiqueta en esta solapa.
        etiqueta_detalle, texto_detalle = self.grilla.extraer_detalle()
        etiqueta_detalle.hide()
        texto_detalle.hide()
        # Pedido explícito de la clienta, replicado de Vacaciones: la
        # grilla tiene que arrancar con la misma altura esté o no
        # elegido un profesional puntual — ver el comentario completo en
        # `_PanelVacaciones._armar_ui`.
        self.grilla.filtrar_por_unidades(None)
        self.grilla.filtrar_por_dias(None)
        self.grilla.filtrar_por_pares_unidad_dia(None)
        self.grilla.setMinimumHeight(self.grilla.alto_natural_grilla())
        layout_grupo_grilla.addWidget(self.grilla)
        splitter_superior.addWidget(grupo_grilla)

        splitter_superior.setStretchFactor(0, 0)
        splitter_superior.setStretchFactor(1, 1)
        layout.addWidget(splitter_superior, stretch=2)

        scroll.setWidget(contenido)
        # Pedido explícito de la clienta, replicado de Vacaciones: piso
        # explícito para que sea siempre "Ausencias registradas" la que
        # cede espacio primero — ver el comentario completo en
        # `_PanelVacaciones._armar_ui`.
        scroll.setMinimumHeight(contenido.sizeHint().height())
        layout_externo.addWidget(scroll)

        panel_tabla = QGroupBox("Ausencias registradas")
        panel_tabla.setObjectName("panelSolapa")
        layout_tabla = QVBoxLayout(panel_tabla)
        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(6)
        self.tabla.setHorizontalHeaderLabels(["Profesional", "Desde", "Hasta", "Horario", "Motivo", "Origen"])
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.itemSelectionChanged.connect(self._actualizar_botones)
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        instalar_eliminar_con_tecla(self.tabla, self._cancelar)
        # Pedido explícito de la clienta, replicado de Vacaciones: las
        # columnas se reparten el ancho sobrante del panel, "Profesional"
        # se queda con su ancho natural + padding de `_ajustar_columnas`.
        header_ausencias = self.tabla.horizontalHeader()
        for columna in (1, 2, 3, 4, 5):
            header_ausencias.setSectionResizeMode(columna, QHeaderView.ResizeMode.Stretch)
        layout_tabla.addWidget(self.tabla, stretch=1)
        # Pedido explícito de la clienta, replicado de Vacaciones: la
        # tabla queda fuera del `scroll` de arriba, con su propio scroll
        # nativo.
        layout_externo.addWidget(panel_tabla, stretch=1)

        self._sincronizar_grilla()
        self._actualizar_botones()
        self._foco = instalar_enter_avanza_foco(
            [self.combo_profesional, self.combo_motivo, self.campo_desde, self.campo_hasta, boton],
            parent=self,
        )

    def _actualizar_botones(self) -> None:
        """Pedido explícito de la clienta: "Modificar ausencia
        seleccionada"/"Anular ausencia seleccionada" quedan
        deshabilitados (y fuera de la cadena de Tab, que ya saltea
        cualquier widget deshabilitado) hasta que haya una fila elegida
        en la tabla."""
        hay_seleccion = self._fila_seleccionada() is not None
        self.boton_modificar.setEnabled(hay_seleccion)
        self.boton_cancelar.setEnabled(hay_seleccion)

    def _profesional_cambio(self) -> None:
        self._sincronizar_grilla()
        self.actualizar()

    def _actualizar_disponibilidad_horario(self) -> None:
        """El horario puntual solo tiene sentido para una ausencia de un
        único día — se habilita apenas Desde y Hasta coinciden, y se
        vuelve a deshabilitar (destildando) apenas dejan de coincidir."""
        un_solo_dia = self.campo_desde.date() == self.campo_hasta.date()
        self.grupo_horario.setEnabled(un_solo_dia)
        if not un_solo_dia:
            self.grupo_horario.setChecked(False)

    def _sincronizar_grilla(self) -> None:
        """Mismo criterio que la vista previa de Reservas regulares:
        acotada a las unidades (con todos sus consultorios) y a los días
        en los que el profesional ya tiene una reserva regular, con su
        propio horario pintado de azul — y, adicionalmente acá, en verde
        con letra negra donde además tiene una ausencia registrada."""
        id_profesional = self.combo_profesional.currentData()
        pares = pares_dia_unidad_con_reserva_vigente(self.conn, id_profesional)
        ids_unidad = sorted({u for _, u in pares})
        dias = sorted({d for d, _ in pares}, key=DIAS_SEMANA.index)
        self.grilla.filtrar_por_unidades(ids_unidad)
        self.grilla.filtrar_por_dias(dias)
        self.grilla.filtrar_por_pares_unidad_dia(pares)
        self.grilla.filtrar_por_profesional(id_profesional)

    def _origen(self, registro: sqlite3.Row) -> str:
        """En blanco para las que se cargan directamente acá; si vienen
        de "Es reubicación" en Reservas aisladas, queda a la vista de
        cuál reserva puntual surgieron (F16)."""
        if not registro["IdReservaAislada"]:
            return ""
        aislada = obtener_repositorio(self.conn, "ReservaAislada").obtener(registro["IdReservaAislada"])
        if aislada is None:
            return "Reubicación (reserva aislada eliminada)"
        return f"Reubicación (aislada del {aislada['Fecha']})"

    def actualizar(self) -> None:
        """Sin profesional elegido, muestra las ausencias de todos los
        profesionales; con uno elegido, se acota a las de ese profesional
        únicamente. Orden por defecto (pedido explícito de la clienta,
        ronda de unificación del check: "que la tabla de Ausencias por
        motivos varios se ordene por fecha como en reservas aisladas o
        regulares"): `FechaDesde` ascendente y, a igualdad de fecha, por
        código de profesional — antes era al revés (código primero).

        `check_ver_historial` (mismo criterio que Vacaciones/Licencias):
        destildado por defecto, oculta cualquier ausencia que no afecte
        en forma total ni parcial al mes en curso o posteriores
        (`FechaHasta` anterior al primer día del mes en curso). Tildado,
        vuelve a mostrar todo y la tabla se para en el primer registro
        del mes en curso."""
        id_profesional_filtro = self.combo_profesional.currentData()
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        todas = obtener_repositorio(self.conn, "Ausencia").listar()
        if id_profesional_filtro is not None:
            filtradas = [r for r in todas if r["IdProfesional"] == id_profesional_filtro]
        else:
            filtradas = todas
        hoy = fecha_actual(self.conn)
        primer_dia = primer_dia_mes(hoy.year, hoy.month).isoformat()
        if not self.check_ver_historial.isChecked():
            filtradas = [r for r in filtradas if r["FechaHasta"] >= primer_dia]

        filas: list[tuple[sqlite3.Row, sqlite3.Row | None]] = [
            (r, repo_profesional.obtener(r["IdProfesional"])) for r in filtradas
        ]
        filas.sort(key=lambda t: (t[0]["FechaDesde"], clave_orden_codigo(t[1]["IdCodigo"]) if t[1] else ("", -1, "")))
        if self._orden.columna is not None:
            filas.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        self._registros = [t[0] for t in filas]

        self.tabla.setRowCount(len(filas))
        for i, (r, profesional) in enumerate(filas):
            self.tabla.setItem(i, 0, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            # Pedido explícito de la clienta, replicado de Vacaciones:
            # fecha alineada a la derecha.
            self.tabla.setItem(i, 1, item_numero(_fmt_fecha_dia_abrev(r["FechaDesde"])))
            self.tabla.setItem(i, 2, item_numero(_fmt_fecha_dia_abrev(r["FechaHasta"])))
            self.tabla.setItem(i, 3, QTableWidgetItem(_fmt_horario_ausencia(r)))
            self.tabla.setItem(i, 4, QTableWidgetItem(r["Motivo"] or ""))
            self.tabla.setItem(i, 5, QTableWidgetItem(self._origen(r)))
        _ajustar_columnas(self.tabla)
        # Mismo mecanismo que Vacaciones/Licencias: al tildar el check,
        # la tabla queda parada en el primer registro del mes en curso
        # (solo con el orden por defecto).
        if self.check_ver_historial.isChecked() and self._orden.columna is None:
            indice = next((i for i, r in enumerate(self._registros) if r["FechaHasta"] >= primer_dia), None)
            if indice is not None:
                self.tabla.scrollToItem(self.tabla.item(indice, 0), QAbstractItemView.ScrollHint.PositionAtTop)
        self.grilla.actualizar()
        self._actualizar_botones()

    def _clave_orden(self, columna: int):
        claves = {
            0: lambda t: clave_orden_codigo(_texto_profesional(t[1])) if t[1] else ("", -1, ""),
            1: lambda t: t[0]["FechaDesde"],
            2: lambda t: t[0]["FechaHasta"],
            3: lambda t: _fmt_horario_ausencia(t[0]),
            4: lambda t: t[0]["Motivo"] or "",
            5: lambda t: self._origen(t[0]),
        }
        return claves[columna]

    def _crear(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            QMessageBox.warning(self, "Crear ausencia", "Elegí un profesional.")
            return
        hora_inicio = hora_fin = None
        if self.grupo_horario.isEnabled() and self.grupo_horario.isChecked():
            hora_inicio = self.spin_hora_desde.value()
            hora_fin = self.spin_hora_hasta.value()
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        lineas = [
            f"Profesional: {_texto_profesional(profesional) if profesional else '?'}",
            f"Desde: {_fmt_fecha_dia_abrev(self.campo_desde.date().toPython().isoformat())}",
            f"Hasta: {_fmt_fecha_dia_abrev(self.campo_hasta.date().toPython().isoformat())}",
            f"Motivo: {self.combo_motivo.currentText().strip() or '(sin motivo)'}",
        ]
        if hora_inicio is not None:
            lineas.append(f"Horario puntual: {_fmt_horario(hora_inicio, hora_fin)}")
        if not confirmar_datos_antes_de_crear(self, "Crear ausencia", lineas):
            return
        try:
            crear_ausencia(
                self.conn, id_profesional=id_profesional,
                fecha_desde=self.campo_desde.date().toPython().isoformat(),
                fecha_hasta=self.campo_hasta.date().toPython().isoformat(),
                motivo=self.combo_motivo.currentText().strip() or None,
                hora_inicio=hora_inicio, hora_fin=hora_fin,
            )
        except ValueError as error:
            QMessageBox.warning(self, "Crear ausencia", str(error))
            return
        self.conn.commit()
        # Punto #9.1.9: faltaba la alerta final de éxito — pedido
        # explícito de la clienta al revisar esta solapa.
        QMessageBox.information(self, "Ausencia creada", "Ausencia cargada con éxito.")
        self.actualizar()
        self.combo_profesional.setFocus()

    def _fila_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._registros[filas[0].row()]

    def _cancelar_registro(self, registro: sqlite3.Row, titulo: str) -> bool:
        try:
            cancelar_ausencia(self.conn, registro["IdAusencia"])
        except ValueError as error:
            QMessageBox.warning(self, titulo, str(error))
            return False
        self.conn.commit()
        self.actualizar()
        return True

    def _cancelar(self) -> None:
        registro = self._fila_seleccionada()
        if registro is None:
            return
        if self._cancelar_registro(registro, "Anular ausencia"):
            QMessageBox.information(self, "Anular ausencia", "Ausencia anulada con éxito.")
            self.combo_profesional.setFocus()

    def _modificar_seleccionada(self) -> None:
        """Mismo criterio que Reservas aisladas: no se edita la fila
        histórica in-place — se anula la ausencia seleccionada (bloquea
        si ya hay una aislada de otro profesional asignada aprovechando
        el consultorio liberado) y se precarga el formulario con sus
        datos para dar de alta la versión corregida. El operador ajusta
        lo que haga falta y confirma con "Crear ausencia", como
        cualquier alta."""
        registro = self._fila_seleccionada()
        if registro is None:
            QMessageBox.warning(self, "Modificar ausencia", "Elegí una fila de la tabla para modificar.")
            return
        if not self._cancelar_registro(registro, "Modificar ausencia"):
            return

        indice_profesional = self.combo_profesional.findData(registro["IdProfesional"])
        if indice_profesional >= 0:
            self.combo_profesional.setCurrentIndex(indice_profesional)
        self.combo_motivo.setCurrentText(registro["Motivo"] or "")
        self.campo_desde.setDate(QDate.fromString(registro["FechaDesde"], "yyyy-MM-dd"))
        self.campo_hasta.setDate(QDate.fromString(registro["FechaHasta"], "yyyy-MM-dd"))
        tiene_horario = registro["HoraInicio"] is not None and registro["HoraFin"] is not None
        self.grupo_horario.setChecked(tiene_horario)
        if tiene_horario:
            self.spin_hora_desde.setValue(registro["HoraInicio"])
            self.spin_hora_hasta.setValue(registro["HoraFin"])
        self._sincronizar_grilla()
        QMessageBox.information(
            self, "Modificar ausencia",
            'Ausencia anulada. Corregí los datos en el formulario y volvé a tocar "Crear ausencia" para confirmar los cambios.',
        )


class _PanelCargosEspeciales(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._registros: list[sqlite3.Row] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """Mismo motivo que en las demás pestañas de esta pantalla:
        `setFocus()` durante la construcción no alcanza a "pegar". Sí
        repuebla `combo_profesional` (`_cargar_combo_profesional`, bug
        real — ver esa función) preservando la selección vigente: a
        diferencia de F3 (`reiniciar()`), simplemente volver a esta
        solapa no tiene que perder el profesional elegido."""
        super().showEvent(event)
        self._cargar_combo_profesional()
        self._orden.reiniciar()
        self.actualizar()
        self.combo_profesional.setFocus()

    def reiniciar(self) -> None:
        """F3 ("Reiniciar solapa"): a diferencia de `showEvent` (que no
        toca el formulario — simplemente volver a esta solapa no tiene
        que perder lo que el operador ya había tipeado), F3 es un
        pedido explícito de empezar de cero: vuelve el formulario
        completo (incluido "Profesional", que acá además filtra la
        tabla) al estado inicial, mismo criterio que Reservas
        regulares."""
        self._orden.reiniciar()
        self._cargar_combo_profesional()
        self.combo_profesional.setCurrentIndex(0)
        self.combo_subtipo.setCurrentIndex(0)
        self._actualizar_tipo_segun_subtipo()
        self.campo_concepto.clear()
        self.spin_monto.setValue(0)
        self.campo_periodo.setText(periodo_actual(self.conn))
        self.actualizar()
        self.combo_profesional.setFocus()

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta — ver `_PanelVacaciones.
        _cargar_combo_profesional`. Acá se llama también desde
        `showEvent` (no solo desde `reiniciar()`/F3), preservando la
        selección vigente (`repoblar_combo_profesional`), porque esta
        solapa no resetea el formulario al simplemente volver a
        entrar."""
        opciones = [(None, "Todos los profesionales")] + list(
            _opciones_profesional(self.conn, _CATEGORIAS_CON_CARGOS)
        )
        repoblar_combo_profesional(self.combo_profesional, opciones)

    def _armar_ui(self) -> None:
        layout = QHBoxLayout(self)
        splitter = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        self.combo_profesional = QComboBox()
        self.combo_profesional.setMinimumWidth(_ANCHO_COMBO_PROFESIONAL)
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self.actualizar)
        form.addWidget(QLabel("Profesional"))
        form.addWidget(self.combo_profesional)

        # Subtipo arriba de Tipo (pedido explícito de la clienta) — el
        # Subtipo elegido define el Tipo por defecto y, para Bonificación,
        # lo bloquea (ver `_actualizar_tipo_segun_subtipo`).
        self.combo_subtipo = QComboBox()
        for s in _SUBTIPOS_CARGO_EDITABLES:
            self.combo_subtipo.addItem(s, s)
        form.addWidget(QLabel("Subtipo"))
        form.addWidget(self.combo_subtipo)

        self.combo_tipo = QComboBox()
        for t in TIPOS_CARGO:
            self.combo_tipo.addItem(t, t)
        form.addWidget(QLabel("Tipo"))
        form.addWidget(self.combo_tipo)
        self.combo_subtipo.currentIndexChanged.connect(self._actualizar_tipo_segun_subtipo)
        self._actualizar_tipo_segun_subtipo()

        self.campo_concepto = QLineEdit()
        form.addWidget(QLabel("Concepto"))
        form.addWidget(self.campo_concepto)

        self.spin_monto = SpinMontoSimple()
        self.spin_monto.setRange(-100_000_000, 100_000_000)
        self.spin_monto.valueChanged.connect(self._actualizar_color_monto)
        form.addWidget(QLabel("Monto (Débito positivo, Crédito negativo)"))
        form.addWidget(self.spin_monto)

        self.campo_periodo = QLineEdit()
        self.campo_periodo.setText(periodo_actual(self.conn))
        form.addWidget(QLabel("Período imputado"))
        form.addWidget(self.campo_periodo)

        boton = QPushButton("Crear cargo especial")
        boton.setObjectName("botonPrimario")
        boton.clicked.connect(self._crear)
        form.addWidget(boton)
        boton_modificar = QPushButton("Modificar cargo especial")
        boton_modificar.setObjectName("botonSecundario")
        boton_modificar.clicked.connect(self._modificar_seleccionada)
        form.addWidget(boton_modificar)
        boton_eliminar = QPushButton("Eliminar cargo especial")
        boton_eliminar.setObjectName("botonSecundario")
        boton_eliminar.clicked.connect(self._eliminar)
        form.addWidget(boton_eliminar)
        form.addStretch()
        splitter.addWidget(panel_form)

        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(7)
        self.tabla.setHorizontalHeaderLabels(
            ["Fecha", "Profesional", "Tipo", "Subtipo", "Concepto", "Monto", "Período imputado"]
        )
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        instalar_eliminar_con_tecla(self.tabla, self._eliminar)
        splitter.addWidget(self.tabla)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter)
        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_profesional, self.combo_subtipo, self.combo_tipo, self.campo_concepto,
                self.spin_monto, self.campo_periodo, boton, boton_modificar, boton_eliminar,
            ],
            parent=self,
        )

    def _actualizar_tipo_segun_subtipo(self) -> None:
        """Pedido explícito de la clienta, invertido sobre el pedido
        original (ver historial más abajo): "el subtipo ajuste obliga a
        un débito (importe positivo) en contra del profesional, y el
        subtipo bonificación obliga a un crédito a favor del profesional
        (importe negativo)" — Ajuste queda bloqueado en Débito, igual que
        antes quedaba Bonificación; Ítem libre sigue igual (editable, por
        defecto Débito). Aclaración de la clienta sobre el motivo de la
        confusión: en general el sistema mira Débito/Crédito desde la
        óptica del espacio, pero en Cargos especiales tiene más sentido
        mirarlo desde el impacto en la cuenta del PROFESIONAL — un Ajuste
        a su favor sería un Crédito para el espacio pero acá se sigue
        llamando "Débito" porque es lo que el profesional le debe de más
        al espacio (monto positivo); viceversa para Bonificación.

        Pedido original (antes de esta vuelta, con los roles de Ajuste/
        Bonificación al revés): "Si se selecciona 'Bonificación' el tipo
        se pone en débito y no se puede modificar; si es ajuste se puede
        editar tipo pero que sea por defecto crédito; si es ítem libre se
        puede editar pero que sea por defecto débito."

        Se reaplica cada vez que cambia el Subtipo (no solo al construir
        la pantalla), así que elegir un Subtipo siempre vuelve el Tipo a
        su default para ESE subtipo."""
        subtipo = self.combo_subtipo.currentData()
        if subtipo == "Ajuste":
            self.combo_tipo.setCurrentIndex(self.combo_tipo.findData("Débito"))
            self.combo_tipo.setEnabled(False)
            return
        self.combo_tipo.setEnabled(True)
        default = "Crédito" if subtipo == "Bonificación" else "Débito"  # Ítem libre -> Débito
        self.combo_tipo.setCurrentIndex(self.combo_tipo.findData(default))

    def _actualizar_color_monto(self) -> None:
        """Mismo criterio que la tabla: negativo en rojo, positivo en
        negro, ya mientras se está cargando el monto (no recién después de
        confirmar)."""
        self.spin_monto.setStyleSheet(f"color: {COLOR_ROJO};" if self.spin_monto.value() < 0 else "")

    def actualizar(self) -> None:
        """Sin profesional elegido, muestra los cargos especiales de todos
        los profesionales; con uno elegido, se acota a los suyos. Orden
        por defecto: fecha de carga (lo más nuevo arriba), categoría del
        profesional (B, R, A, E — orden fijo específico de esta pantalla,
        no el mismo que usa Reservas regulares) y número de profesional."""
        id_profesional_filtro = self.combo_profesional.currentData()
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        todos = obtener_repositorio(self.conn, "CargoEspecial").listar()
        if id_profesional_filtro is not None:
            registros = [r for r in todos if r["IdProfesional"] == id_profesional_filtro]
        else:
            registros = todos

        filas: list[tuple[sqlite3.Row, sqlite3.Row | None]] = [
            (r, repo_profesional.obtener(r["IdProfesional"])) for r in registros
        ]
        filas.sort(key=lambda t: (
            _ORDEN_CATEGORIA_CARGOS.get(t[1]["CategoriaProfesional"], 99) if t[1] else 99,
            _numero_codigo(t[1]["IdCodigo"] if t[1] else None),
        ))
        filas.sort(key=lambda t: t[0]["Fecha"] or "", reverse=True)  # más nuevo arriba, estable sobre lo anterior
        if self._orden.columna is not None:
            filas.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        self._registros = [t[0] for t in filas]

        self.tabla.setRowCount(len(filas))
        for i, (r, profesional) in enumerate(filas):
            self.tabla.setItem(i, 0, QTableWidgetItem(_fmt_fecha_dia(r["Fecha"]) if r["Fecha"] else ""))
            self.tabla.setItem(i, 1, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            self.tabla.setItem(i, 2, QTableWidgetItem(r["Tipo"]))
            self.tabla.setItem(i, 3, QTableWidgetItem(r["Subtipo"]))
            self.tabla.setItem(i, 4, QTableWidgetItem(r["Concepto"]))
            self.tabla.setItem(i, 5, _item_monto(r["Monto"]))
            self.tabla.setItem(i, 6, QTableWidgetItem(r["PeriodoImputado"] or ""))
        self.tabla.resizeColumnsToContents()
        self.tabla.setColumnWidth(1, max(self.tabla.columnWidth(1), _ANCHO_COL_PROFESIONAL))

    @staticmethod
    def _clave_orden(columna: int):
        claves = {
            0: lambda t: t[0]["Fecha"] or "",
            1: lambda t: clave_orden_codigo(_texto_profesional(t[1])) if t[1] else ("", -1, ""),
            2: lambda t: t[0]["Tipo"],
            3: lambda t: t[0]["Subtipo"],
            4: lambda t: t[0]["Concepto"],
            5: lambda t: t[0]["Monto"],
            6: lambda t: t[0]["PeriodoImputado"] or "",
        }
        return claves[columna]

    def _crear(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            QMessageBox.warning(self, "Crear cargo especial", "Elegí un profesional.")
            return
        concepto = self.campo_concepto.text().strip()
        if not concepto:
            QMessageBox.warning(self, "Crear cargo especial", "El concepto es obligatorio.")
            return
        periodo_imputado = self.campo_periodo.text().strip()
        try:
            crear_cargo_especial(
                self.conn, id_profesional=id_profesional, tipo=self.combo_tipo.currentData(),
                subtipo=self.combo_subtipo.currentData(),
                concepto=concepto, monto=self.spin_monto.value(), periodo_imputado=periodo_imputado,
            )
        except ValueError as error:
            QMessageBox.warning(self, "Crear cargo especial", str(error))
            return
        self.conn.commit()
        # Punto #9.1.9: faltaba la alerta final de éxito — pedido
        # explícito de la clienta al revisar esta solapa.
        QMessageBox.information(self, "Cargo especial creado", "Cargo especial cargado con éxito.")
        # Pedido explícito de la clienta: imputado al mes en curso, la
        # liquidación de ESE período (si ya estaba emitida) se regenera y
        # queda marcada como no enviada; imputado al mes que viene, no hay
        # nada que regenerar todavía — `calcular_liquidacion` lo toma solo
        # cuando le llegue el turno a ese período.
        if periodo_imputado == periodo_actual(self.conn):
            regenerar_si_corresponde(self.conn, id_profesional=id_profesional, periodo=periodo_imputado)
            self.conn.commit()
        self._actualizar_portapapeles_si_es_aislada(id_profesional)
        self.actualizar()
        self.combo_profesional.setFocus()

    def _actualizar_portapapeles_si_es_aislada(self, id_profesional: int) -> None:
        """Pedido explícito de la clienta: cargar un cargo especial a un
        profesional categoría A tiene que dejar el "Detalle reserva" del
        período en curso ya copiado en el portapapeles, incluyendo el
        cargo que se acaba de crear — mismo mecanismo ya usado en
        Registrar pagos (`_actualizar_portapapeles_si_es_aislada`) y
        Reservas aisladas (`_copiar_mensaje_detalle`)."""
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        if profesional is None or profesional["CategoriaProfesional"] != "A":
            return
        try:
            texto = mensaje_detalle_reserva_aislada(self.conn, id_profesional=id_profesional, periodo=periodo_actual(self.conn))
        except ValueError:
            return
        QGuiApplication.clipboard().setText(texto)

    def _fila_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._registros[filas[0].row()]

    def _bloqueado_por_llave(self, registro: sqlite3.Row, titulo: str) -> bool:
        """Un cargo especial ligado a una llave (IdLlave) se generó solo
        desde la pantalla de Llaves al asignarla, devolverla o perderla —
        tocarlo acá (modificarlo, eliminarlo o deshacerlo) desincronizaría
        el movimiento registrado en LlaveMovimiento, así que se bloquea y
        se indica corregirlo desde la pantalla de Llaves."""
        if registro["IdLlave"] is None:
            return False
        QMessageBox.warning(
            self, titulo,
            "Este cargo especial viene de un depósito o reintegro de llave — corregilo desde la pantalla de Llaves.",
        )
        return True

    def _eliminar(self) -> None:
        registro = self._fila_seleccionada()
        if registro is None:
            QMessageBox.warning(self, "Eliminar cargo especial", "Elegí una fila de la tabla para eliminar.")
            return
        if self._bloqueado_por_llave(registro, "Eliminar cargo especial"):
            return
        obtener_repositorio(self.conn, "CargoEspecial").eliminar(registro["IdCargo"])
        self.conn.commit()
        if registro["PeriodoImputado"] == periodo_actual(self.conn):
            regenerar_si_corresponde(
                self.conn, id_profesional=registro["IdProfesional"], periodo=registro["PeriodoImputado"],
            )
            self.conn.commit()
        self.actualizar()
        self.combo_profesional.setFocus()
        QMessageBox.information(self, "Eliminar cargo especial", "Cargo especial eliminado con éxito.")

    def _modificar_seleccionada(self) -> None:
        """No se edita la fila in-place: se elimina la seleccionada y se
        precarga el formulario con sus datos para dar de alta la versión
        corregida, como en Vacaciones/Licencias/Ausencias."""
        registro = self._fila_seleccionada()
        if registro is None:
            QMessageBox.warning(self, "Modificar cargo especial", "Elegí una fila de la tabla para modificar.")
            return
        if self._bloqueado_por_llave(registro, "Modificar cargo especial"):
            return
        obtener_repositorio(self.conn, "CargoEspecial").eliminar(registro["IdCargo"])
        self.conn.commit()
        if registro["PeriodoImputado"] == periodo_actual(self.conn):
            regenerar_si_corresponde(
                self.conn, id_profesional=registro["IdProfesional"], periodo=registro["PeriodoImputado"],
            )
            self.conn.commit()
        self.actualizar()

        indice_profesional = self.combo_profesional.findData(registro["IdProfesional"])
        if indice_profesional >= 0:
            self.combo_profesional.setCurrentIndex(indice_profesional)
        # Subtipo primero: `_actualizar_tipo_segun_subtipo` se dispara solo
        # y pisa Tipo con el default de ese subtipo — para Bonificación/
        # Ítem libre se vuelve a pisar después con el Tipo real ya
        # guardado (puede no coincidir con el default); para Ajuste el
        # default SIEMPRE es Débito y queda bloqueado, así que no hay nada
        # que restaurar.
        self.combo_subtipo.setCurrentIndex(self.combo_subtipo.findData(registro["Subtipo"]))
        if registro["Subtipo"] != "Ajuste":
            self.combo_tipo.setCurrentIndex(self.combo_tipo.findData(registro["Tipo"]))
        self.campo_concepto.setText(registro["Concepto"])
        self.spin_monto.setValue(registro["Monto"])
        self.campo_periodo.setText(registro["PeriodoImputado"] or periodo_actual(self.conn))
        QMessageBox.information(
            self, "Modificar cargo especial",
            'Cargo especial anulado. Corregí los datos en el formulario y volvé a tocar "Crear cargo especial" para confirmar los cambios.',
        )



class _PanelEstadoCuentaCargos(QWidget):
    """Antes vivía en la pantalla separada "Estado de cuenta" (F25),
    suprimida — mismos campos y formatos que Registro de cargos
    especiales, sin la columna Profesional (ya fija en el selector de
    arriba)."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """Bug real reportado por la clienta: un profesional recién
        creado no aparecía acá hasta reiniciar TODO el sistema —
        `actualizar()` ya repoblaba `combo_profesional` preservando la
        selección (ver esa función), pero nada la volvía a llamar al
        simplemente volver a esta solapa (no tenía `showEvent` propio)."""
        super().showEvent(event)
        self.actualizar()
        self.combo_profesional.setFocus()

    def reiniciar(self) -> None:
        """F3 ("Reiniciar solapa"): no hay ningún filtro que resetear
        acá — "Profesional" se conserva a propósito al refrescar (ver
        `actualizar()`, mismo criterio que el Estado de cuenta de
        Liquidaciones/Pagos) — alcanza con refrescar (mismo motivo que
        `showEvent`) y devolver el foco."""
        self.actualizar()
        self.combo_profesional.setFocus()

    def _armar_ui(self) -> None:
        layout = QHBoxLayout(self)
        splitter = QSplitter()

        # Pedido explícito de la clienta: el panel ENTERO (no solo el
        # combo) a un ancho fijo más generoso — con solo un máximo (o
        # nada), el panel se achica al ancho natural de su contenido y la
        # tabla termina ocupando distinto lugar según qué tan ancho sea el
        # combo desplegado en ese momento, dando la sensación de que "se
        # corre" al elegir profesional. Mismo criterio y mismo valor que
        # `_ANCHO_PANEL_FILTROS_ESTADO_CUENTA` de Liquidaciones.
        panel_form = QWidget()
        panel_form.setFixedWidth(_ANCHO_PANEL_FILTROS_ESTADO_CUENTA_CARGOS)
        form = QVBoxLayout(panel_form)
        form.addWidget(_titulo_campo("Profesional"))
        self.combo_profesional = QComboBox()
        self.combo_profesional.setFixedWidth(_ANCHO_CAMPO)
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._actualizar_datos)
        form.addWidget(self.combo_profesional)

        form.addWidget(_linea_divisoria())

        # Cada dato de `partes_resumen` en su propia línea (Saldo actual /
        # Saldo anterior / Cargos especiales imputados al mes actual / al
        # mes anterior) en vez de todo corrido en un único renglón.
        self.etiquetas_resumen = [QLabel() for _ in range(4)]
        for etiqueta in self.etiquetas_resumen:
            form.addWidget(etiqueta)

        form.addStretch()
        splitter.addWidget(panel_form)

        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(6)
        self.tabla.setHorizontalHeaderLabels(["Fecha", "Tipo", "Subtipo", "Concepto", "Monto", "Período imputado"])
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        # Pedido explícito de la clienta: sin esto, `resizeColumnsToContents`
        # deja la tabla con un área en blanco a la derecha del último
        # encabezado — la última columna se estira para ocupar el resto
        # del ancho disponible del viewport.
        self.tabla.horizontalHeader().setStretchLastSection(True)
        splitter.addWidget(self.tabla)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter)

    def actualizar(self) -> None:
        id_anterior = self.combo_profesional.currentData()
        self.combo_profesional.blockSignals(True)
        self.combo_profesional.clear()
        for id_, etiqueta in _opciones_profesional(self.conn):
            self.combo_profesional.addItem(etiqueta, id_)
        indice = self.combo_profesional.findData(id_anterior)
        self.combo_profesional.setCurrentIndex(indice if indice >= 0 else 0)
        self.combo_profesional.blockSignals(False)
        self._actualizar_datos()

    def _actualizar_datos(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            self.etiquetas_resumen[0].setText(TEXTO_SIN_PROFESIONAL)
            for etiqueta in self.etiquetas_resumen[1:]:
                etiqueta.clear()
            self.tabla.setRowCount(0)
            return
        partes = partes_resumen(
            self.conn, id_profesional, entidad_imputado="CargoEspecial", etiqueta_imputado="Cargos especiales",
        )
        for etiqueta, parte in zip(self.etiquetas_resumen, partes):
            etiqueta.setText(parte)
        registros = sorted(
            obtener_repositorio(self.conn, "CargoEspecial").listar(IdProfesional=id_profesional),
            key=lambda r: r["Fecha"] or "", reverse=True,
        )
        self.tabla.setRowCount(len(registros))
        for i, r in enumerate(registros):
            self.tabla.setItem(i, 0, QTableWidgetItem(_fmt_fecha_dia(r["Fecha"]) if r["Fecha"] else ""))
            self.tabla.setItem(i, 1, QTableWidgetItem(r["Tipo"]))
            self.tabla.setItem(i, 2, QTableWidgetItem(r["Subtipo"]))
            self.tabla.setItem(i, 3, QTableWidgetItem(r["Concepto"]))
            self.tabla.setItem(i, 4, _item_monto(r["Monto"]))
            self.tabla.setItem(i, 5, QTableWidgetItem(r["PeriodoImputado"] or ""))
        self.tabla.resizeColumnsToContents()
