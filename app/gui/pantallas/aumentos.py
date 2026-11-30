"""Aumentos y descuentos (FA2, Etapa 5, DC-10 §1): dos solapas.

"Aumentos" simula un % general de aumento sobre los valores de todos los
consultorios (filtrables por Localidad/Edificio/Unidad SOLO para la
visualización — el aumento que se confirma siempre alcanza a todos los
consultorios, se estén viendo o no) y permite, fila por fila, pisar ese %
general con un "porcentaje diferencial" propio (botón "Editar porcentaje
diferencial" habilita esa columna) — nunca se muestran los dos valores
juntos en una fila, el que no aplica queda con una rayita "-". El
checkbox "Redondear valores" (activado por defecto, a múltiplo de 1)
redondea los valores nuevos calculados al múltiplo elegido (1/10/100/
1000) — no afecta los valores fijados a mano (override en $, no en
%). Confirmar reusa app.negocio.aumentos.confirmar_aumento, que además
regenera (dejándolas "Regenerada no enviada") las liquidaciones ya
emitidas del período afectado.

DC-10 §1.2 (hallazgo #30 de la auditoría DC-01/DC-10): tres piezas que
le faltaban a esta pantalla.
- **"Editar valores manuales"** (botón hermano de "Editar porcentaje
  diferencial"): habilita a editar directo, en $, las columnas "Regular
  nuevo"/"Aislada nuevo" — es el nivel más específico de los tres
  ("más detallado todavía" que el % diferencial), ya soportado desde
  siempre por `simular_aumento`/`confirmar_aumento` (`valores_override`)
  pero sin ningún control en la GUI hasta ahora. Fijar un valor a mano
  en una de las dos columnas (Regular/Aislada se editan independiente)
  limpia el % diferencial de esa fila y viceversa — mismo criterio "un
  solo tipo de override por fila" que ya regía entre % general/
  diferencial.
- **Resaltado amarillo** (`COLOR_AMARILLO`, reusado de `estilos.py`) en
  la celda "Regular nuevo"/"Aislada nuevo" cuando ESE valor puntual sale
  de un override a mano — nunca cuando sale de aplicar el % general o el
  diferencial, que siguen siendo "calculado por %" aunque sea un %
  puntual de esa fila.
- **Botón "Restablecer" por fila** (columna nueva, sin título, un botón
  por fila vía `setCellWidget` — deshabilitado si esa fila no tiene
  ningún override): limpia de una el % diferencial Y el valor manual de
  esa fila, volviéndola a calcular por el % general.
- **Aviso de liquidaciones a regenerar, ANTES de confirmar**: el cartel
  de confirmación ahora dice cuántas liquidaciones ya emitidas de ese
  período se van a regenerar (`app.negocio.aumentos.cantidad_
  liquidaciones_a_regenerar`, mismo criterio exacto que el loop real de
  `confirmar_aumento`) — antes esa cantidad solo aparecía en el cartel
  de éxito, después de que ya se habían regenerado.

"Esquema de descuentos" es el único lugar desde donde se puede tocar el
esquema de descuentos (DC-10 §1.1: "solo modificable al ejecutar análisis
de aumentos"; la pantalla de catálogo lo muestra en solo lectura), y la
única forma de armarlo es con estos 3 parámetros ("Cantidad de horas",
"Porcentaje descuento", "Porcentaje tope descuento" — ver
app.negocio.aumentos.generar_tramos_esquema): no hay (ni va a haber) un
editor de tramos libres como en la versión vieja de esta pantalla. Al
entrar a la pantalla se intenta reconocer esos 3 parámetros a partir del
esquema vigente (app.negocio.aumentos.detectar_parametros_esquema, por
"ida y vuelta": si regenerarlos con los 3 candidatos da exactamente los
mismos tramos, son esos) para precargar los campos y la vista previa con
lo que está vigente de verdad — de acá en adelante esto siempre va a
poder reconocerse, porque el propio seed y esta pantalla son las únicas
fuentes de tramos. El único caso en que no se puede reconocer es una
base que ya traía un esquema viejo cargado a mano con el editor libre
que existía ANTES de este cambio: ahí se avisa con un cartel, los 3
campos quedan en sus valores por defecto (2/1/25) pero la vista previa
muestra los tramos vigentes TAL CUAL (no los que generarían esos 3
default) hasta que se edite algún campo — recién ahí la vista previa
pasa a mostrar en vivo lo que se generaría. La vista previa muestra
"Xhs" (sin decimales) en Horas desde/Horas hasta, salvo la última fila
(la que llega al tope): esa queda fusionada como "Más de Xhs", porque en
los hechos ese tramo es abierto (el descuento se queda topado más allá,
ver `valores.obtener_porcentaje_descuento`) y repetir un "Hasta" ahí no
significaría nada. "Confirmar cambios" pide la misma confirmación que un
aumento (avisa que se modifican valores en el sistema).

Reordenamiento de formularios (Excel de la clienta): "Aumentos y
descuentos" deja de ser una pantalla propia del menú — sus dos solapas
("Aumentos"/"Esquema de descuentos") pasan a ser la 2da y 3ra solapa de
"Valores" (`valores.py`), junto a "Valores vigentes" (antes "Valores de
los consultorios" de Vista rápida). El contenedor de afuera que
envolvía estas dos solapas (`PantallaAumentos`, título propio + su
`QTabWidget`) se retira: `_PanelAumentos`/`_PanelEsquemaDescuentos`
quedan como las dos clases de este módulo, importadas directo (cross
import, mismo criterio que el resto de los merges) en `valores.py`."""
from __future__ import annotations

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.gui.estilos import COLOR_AMARILLO
from app.gui.widgets.foco import excluir_tabla_del_tab
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.items_tabla import item_centrado, item_numero
from app.gui.widgets.resumen_saldo import item_monto
from app.negocio.aumentos import (
    actualizar_esquema_descuentos,
    cantidad_liquidaciones_a_regenerar,
    confirmar_aumento,
    detectar_parametros_esquema,
    generar_tramos_esquema,
    simular_aumento,
)
from app.negocio.dias import periodo_actual
from app.negocio.formato import formatear_moneda
from app.negocio.liquidaciones import regenerar_si_corresponde
from app.pdf.estilos import clave_orden_unidad
from app.repositorio.registro import obtener_repositorio

_ID_CONSULTORIO = Qt.ItemDataRole.UserRole
_COL_LOCALIDAD = 0
_COL_EDIFICIO = 1
_COL_UNIDAD = 2
_COL_CONSULTORIO = 3
_COL_PORCENTAJE_GENERAL = 4
_COL_PORCENTAJE_DIFERENCIAL = 5
_COL_REGULAR_ACTUAL = 6
_COL_REGULAR_NUEVO = 7
_COL_DIF_REGULAR = 8
_COL_AISLADA_ACTUAL = 9
_COL_AISLADA_NUEVO = 10
_COL_DIF_AISLADA = 11
_COL_RESTABLECER = 12

_ANCHO_CAMPO = 300  # ancho compartido por todo lo que va en el panel izquierdo de "Aumentos"
_PADDING_COLUMNA = 30  # mismo criterio y mismo valor que novedades._ajustar_columnas/llaves._ajustar_columnas
_MULTIPLOS_REDONDEO = (1, 10, 100, 1000)
_GUION = "-"
_TODAS = object()  # sentinel para "Todas/Todos" en los combos de filtro, distinto de una localidad real en None

_HORAS_DEFAULT = 2.0
_PORCENTAJE_DESCUENTO_DEFAULT = 1.0
_PORCENTAJE_TOPE_DEFAULT = 25.0


def _titulo_campo(texto: str) -> QLabel:
    """Jerarquía 3 (subtituloCampo): mismo criterio que el resto de las
    pantallas para los títulos que van arriba de un selector."""
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("subtituloCampo")
    return etiqueta


def _fmt_porcentaje(valor: float) -> str:
    return f"{valor:.2f}".replace(".", ",") + "%"


def _fmt_horas(valor: float) -> str:
    return f"{round(valor):d}hs"


def _parsear_monto(texto: str) -> float:
    """Inverso de `app.negocio.formato.formatear_moneda` ("$ 1.234,56"):
    saca el signo pesos y el separador de miles, pasa la coma decimal a
    punto. También acepta un número "a secas" (sin separador de miles),
    tipeado directo por el operador."""
    texto = texto.strip().replace("$", "").replace(" ", "")
    negativo = texto.startswith("-")
    texto = texto.lstrip("-")
    texto = texto.replace(".", "").replace(",", ".")
    valor = float(texto)
    return -valor if negativo else valor


def _celda_no_editable(texto: str) -> QTableWidgetItem:
    item = QTableWidgetItem(texto)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


def _celda_centrada_no_editable(texto: str) -> QTableWidgetItem:
    """"Unidad"/"Consul" (pedido explícito de la clienta: contenido
    centralizado) — mismo criterio que `_celda_no_editable` para el
    resto de las columnas de solo texto de esta tabla, con `item_
    centrado` en vez de la alineación por default (izquierda)."""
    item = item_centrado(texto)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


def _celda_monto_fija(valor: float) -> QTableWidgetItem:
    item = item_monto(valor)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


def _celda_monto_nuevo(valor: float, *, resaltada: bool) -> QTableWidgetItem:
    """"Regular nuevo"/"Aislada nuevo": a diferencia de `_celda_monto_fija`
    (el resto de las columnas de monto, siempre de solo lectura), estas
    dos se pueden fijar a mano (DC-10 §1.2) — pero no editando la celda
    directo, sino clickeándola (`_al_click_celda` abre un diálogo propio
    por fila, en vez de un checkbox global que habilitaba la edición in-
    place de toda la columna a la vez). Cuando el valor que muestran
    viene de ese override a mano (no de aplicar el % general ni el
    diferencial) se resaltan en amarillo — distinto de `item_monto`, que
    solo colorea en rojo un valor negativo; acá la celda nunca es
    negativa (es un valor hora), así que no hay conflicto entre los dos
    colores."""
    item = item_monto(valor)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    if resaltada:
        item.setBackground(QColor(COLOR_AMARILLO))
    return item


class _DialogoValorFila(QDialog):
    """Diálogo chico y genérico para editar el override de UNA fila de la
    tabla de Aumentos (% diferencial, o valor manual regular/aislada) —
    reemplaza al checkbox global "Editar porcentaje diferencial"/"Editar
    valores manuales" + edición in-place de toda la columna (pedido
    explícito de la clienta: "que se pueda clickear la celda puntual,
    no habilitar edición de toda la columna"). Deja el campo vacío para
    quitar el override de esa fila y volver a calcularla por el %
    general — mismo criterio que antes al borrar el texto de la celda."""

    def __init__(self, parent, titulo: str, etiqueta: str, valor_inicial: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(etiqueta))
        self.campo = QLineEdit(valor_inicial)
        self.campo.setPlaceholderText("Vacío = quitar el override y volver a calcular por %")
        layout.addWidget(self.campo)
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)
        self.campo.setFocus()
        self.campo.selectAll()

    def texto(self) -> str:
        return self.campo.text().strip()


class _TablaConAnchoDinamico(QTableWidget):
    """Notifica a `al_redimensionar` cada vez que cambia de tamaño —
    mismo motivo y mismo patrón que `app.gui.pantallas.imagenes.
    _TablaConAnchoDinamico`: el ancho real disponible (para repartir el
    sobrante, ver `_PanelAumentos._ajustar_columnas`) recién se conoce
    después de que el layout se resuelve, no al construirse."""

    def __init__(self, al_redimensionar, parent=None):
        super().__init__(parent)
        self._al_redimensionar = al_redimensionar

    def resizeEvent(self, evento) -> None:  # noqa: N802 (nombre impuesto por Qt)
        super().resizeEvent(evento)
        self._al_redimensionar()


_COLUMNAS_FIJAS_AUMENTOS = (_COL_LOCALIDAD, _COL_EDIFICIO, _COL_UNIDAD, _COL_CONSULTORIO)
"""Pedido explícito de la clienta, primera ronda: "que se inmovilice la
navegación a partir de Regular actual, o sea que hasta % diferencial
esté todo a la vista" (es decir, Localidad..% diferencial fijas). Pedido
explícito de la clienta, segunda ronda, corrigiendo lo de arriba: "que
quede inmovilizada luego de la columna de 'Consul', hasta ahi quieto,
lo demás se mueve con el escroleo" — "% general"/"% diferencial" pasan
a escrolear junto con el resto, solo estas cuatro quedan FIJAS (no
escrolean horizontalmente) en el overlay (`self._tabla_fija`, ver más
abajo)."""


def _ajustar_columnas(tabla: QTableWidget) -> None:
    """Pedido explícito de la clienta, segunda ronda sobre esta misma
    tabla: "que sea escroleable en horizontal, no hay manera que entre
    todo en la misma pantalla" — al revés del pedido original de la
    ronda anterior ("se tiene que ver la tabla entera... sin escrolear
    y sin espacio en blanco"), así que la redistribución del sobrante
    para llenar la pantalla QUEDA SIN EFECTO: cada columna va a su
    ancho NATURAL (contenido + padding de siempre), sin estirarse de
    más — si la suma total termina superando el ancho disponible, la
    tabla escrolea (comportamiento nativo de `QTableWidget`), en vez de
    forzar que todo entre.

    "Ancho de las columnas desde %general en adelante iguales a
    %general a como está ahora" (confirmado con la clienta: el ancho de
    %general es un PISO común, no un tope — una columna cuyo contenido
    real necesite más, ej. un importe largo, crece por encima de ese
    piso en vez de truncarse; nunca se trunca un importe): el ancho
    natural de `_COL_PORCENTAJE_GENERAL` pasa a ser el mínimo de todas
    las columnas desde ahí en adelante (Regular actual/nuevo, Dif.
    regular, Aislada actual/nuevo, Dif. aislada, y el botón
    "Restablecer", sin título propio pero con el mismo criterio -
    "en adelante" no distingue)."""
    tabla.resizeColumnsToContents()
    for columna in range(tabla.columnCount()):
        tabla.setColumnWidth(columna, tabla.columnWidth(columna) + _PADDING_COLUMNA)
    if tabla.columnCount() <= _COL_PORCENTAJE_GENERAL:
        return
    piso_desde_general = tabla.columnWidth(_COL_PORCENTAJE_GENERAL)
    for columna in range(_COL_PORCENTAJE_GENERAL, tabla.columnCount()):
        tabla.setColumnWidth(columna, max(tabla.columnWidth(columna), piso_desde_general))


class _PanelAumentos(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._consultorios_info: dict[int, dict] = {}
        self._orden_consultorios: list[int] = []
        self._filas: dict[int, object] = {}
        self._diferenciales: dict[int, float] = {}
        self._valores_manuales: dict[int, dict[str, float]] = {}
        self._botones_restablecer: dict[int, QPushButton] = {}
        self._armar_ui()
        self._armar_tabla_fija()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """Pedido explícito de la clienta ("que me lo cambie de entrada"
        — bug real: aplicó un aumento apenas avanzó de mes y el período
        ofrecido seguía siendo el anterior hasta reiniciar la app):
        `campo_periodo` ya no es editable (ver `_armar_ui`), así que
        mostrar el período vigente real cada vez que se vuelve a entrar
        a la solapa no pisa ninguna elección del operador — a diferencia
        de un filtro, no hay nada que "perder" acá."""
        super().showEvent(event)
        self._actualizar_periodo()
        self.combo_localidad.setFocus()

    def _actualizar_periodo(self) -> None:
        self.campo_periodo.setText(periodo_actual(self.conn))

    def reiniciar(self) -> None:
        """F5: `actualizar()` ya vuelve período/Localidad-Edificio-Unidad/
        porcentaje/redondeo/múltiplo y las ediciones por celda (`_diferenciales`/
        `_valores_manuales`) a su valor inicial, así que alcanza con
        llamarla y devolver el foco al principio de la cadena."""
        self.actualizar()
        self.combo_localidad.setFocus()

    def _armar_ui(self) -> None:
        # Pedido explícito de la clienta, ronda posterior a la que
        # había armado dos columnas lado a lado: "Volveme a poner en la
        # primer columna los filtros y todos los elementos, hasta la
        # leyenda que está abajo de los botones... Desarmamos esas dos
        # columnas, no corren más." Vuelve el `QHBoxLayout` de siempre:
        # una sola columna (filtros + acciones apilados, orden de
        # siempre) al lado de la tabla, que ahora "arranca arriba" (ver
        # más abajo) en vez de quedar debajo de dos columnas. El orden
        # de foco no cambia (se arma con la misma lista, mismo orden).
        layout = QHBoxLayout(self)

        columna = QWidget()
        form = QVBoxLayout(columna)
        form.setContentsMargins(0, 0, 0, 0)

        form.addWidget(_titulo_campo("Período"))
        # Pedido explícito de la clienta ("no se pueden modificar valores
        # de períodos anteriores o posteriores, solo del mes en el cual
        # estoy parado"): antes era texto libre, se podía tipear
        # cualquier período — ahora solo muestra el período vigente
        # (`periodo_actual`, ver `_actualizar_periodo`/`actualizar`), sin
        # poder escribir otro.
        self.campo_periodo = QLineEdit()
        self.campo_periodo.setReadOnly(True)
        self.campo_periodo.setFixedWidth(_ANCHO_CAMPO)
        form.addWidget(self.campo_periodo)

        form.addWidget(_titulo_campo("Localidad"))
        self.combo_localidad = QComboBox()
        self.combo_localidad.setFixedWidth(_ANCHO_CAMPO)
        self.combo_localidad.currentIndexChanged.connect(self._cargar_combo_edificio)
        form.addWidget(self.combo_localidad)

        form.addWidget(_titulo_campo("Edificio"))
        self.combo_edificio = QComboBox()
        self.combo_edificio.setFixedWidth(_ANCHO_CAMPO)
        self.combo_edificio.currentIndexChanged.connect(self._cargar_combo_unidad)
        form.addWidget(self.combo_edificio)

        form.addWidget(_titulo_campo("Unidad"))
        self.combo_unidad = QComboBox()
        self.combo_unidad.setFixedWidth(_ANCHO_CAMPO)
        self.combo_unidad.currentIndexChanged.connect(self._aplicar_filtro_visual)
        form.addWidget(self.combo_unidad)

        form.addWidget(_titulo_campo("Porcentaje aumento general a aplicar"))
        self.spin_porcentaje = QDoubleSpinBox()
        self.spin_porcentaje.setFixedWidth(_ANCHO_CAMPO)
        self.spin_porcentaje.setRange(-100, 1000)
        self.spin_porcentaje.setDecimals(2)
        self.spin_porcentaje.setSuffix(" %")
        form.addWidget(self.spin_porcentaje)

        self.check_redondear = QCheckBox("Redondear valores")
        self.check_redondear.setChecked(True)
        self.check_redondear.toggled.connect(self._al_tildar_redondear)
        form.addWidget(self.check_redondear)

        panel_multiplo = QWidget()
        grilla_multiplo = QGridLayout(panel_multiplo)
        grilla_multiplo.setContentsMargins(0, 0, 0, 0)
        self._grupo_multiplo = QButtonGroup(self)
        self._radios_multiplo: dict[int, QRadioButton] = {}
        for indice, multiplo in enumerate(_MULTIPLOS_REDONDEO):
            radio = QRadioButton(f"Múltiplos de {multiplo}")
            radio.setChecked(multiplo == 1)
            radio.toggled.connect(self._al_cambiar_multiplo)
            self._grupo_multiplo.addButton(radio)
            self._radios_multiplo[multiplo] = radio
            grilla_multiplo.addWidget(radio, indice // 2, indice % 2)
        form.addWidget(panel_multiplo)
        self.panel_multiplo = panel_multiplo

        self.boton_simular = QPushButton("Simular")
        self.boton_simular.setObjectName("botonSecundario")
        self.boton_simular.setFixedWidth(_ANCHO_CAMPO)
        self.boton_simular.clicked.connect(self._simular)
        form.addWidget(self.boton_simular)

        self.boton_confirmar = QPushButton("Confirmar y aplicar aumentos")
        self.boton_confirmar.setObjectName("botonPrimario")
        self.boton_confirmar.setFixedWidth(_ANCHO_CAMPO)
        self.boton_confirmar.clicked.connect(self._confirmar)
        form.addWidget(self.boton_confirmar)

        self.etiqueta_ayuda_edicion = QLabel(
            "Para fijar un % diferencial o un valor manual en una fila puntual, clickeá la celda "
            "correspondiente ('% diferencial', 'Regular nuevo' o 'Aislada nuevo')."
        )
        self.etiqueta_ayuda_edicion.setWordWrap(True)
        self.etiqueta_ayuda_edicion.setFixedWidth(_ANCHO_CAMPO)
        form.addWidget(self.etiqueta_ayuda_edicion)

        form.addStretch()
        layout.addWidget(columna)

        # Pedido explícito de la clienta: "la tabla la ponemos a la
        # derecha de la columna, arranca arriba como antes" — y "que
        # sea escroleable en horizontal, no hay manera que entre todo
        # en la misma pantalla" (ver `_ajustar_columnas`, que ya NO
        # fuerza que todo entre sin scroll). `_tabla_fija` (ver
        # `_armar_tabla_fija`) inmoviliza Localidad..% diferencial.
        self.tabla = _TablaConAnchoDinamico(self._reajustar_ancho_tabla)
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(13)
        self.tabla.setHorizontalHeaderLabels([
            "Localidad", "Edificio", "Unidad", "Consul", "% general", "% diferencial",
            "Regular actual", "Regular nuevo", "Dif. regular", "Aislada actual", "Aislada nuevo", "Dif. aislada",
            "",
        ])
        self.tabla.cellClicked.connect(self._al_click_celda)
        layout.addWidget(self.tabla, stretch=1)

        self._foco = instalar_enter_avanza_foco([
            self.combo_localidad, self.combo_edificio, self.combo_unidad,
            self.spin_porcentaje, self.check_redondear, *self._radios_multiplo.values(),
            self.boton_simular, self.boton_confirmar,
        ], parent=self)

    def _armar_tabla_fija(self) -> None:
        """Pedido explícito de la clienta: "que se inmovilice la
        navegación a partir de Regular actual, o sea que hasta %
        diferencial esté todo a la vista, como inmovilizar columnas en
        Excel" — mismo mecanismo (overlay encima de `self.tabla`,
        sincronizado a mano) que `GrillaOperativaWidget.
        activar_filas_y_columnas_fijas` (`app.gui.widgets.
        grilla_operativa`), simplificado: acá no hace falta inmovilizar
        NINGUNA fila (solo el encabezado, que Qt ya deja fijo solo), así
        que alcanza con UNA tabla de encima en vez de las tres
        (esquina/fila fija/columna fija) que usa ese mecanismo más
        general — ver `_sincronizar_tabla_fija`/`_actualizar_geometria_
        tabla_fija`."""
        self._tabla_fija = QTableWidget(self.tabla)
        self._tabla_fija.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tabla_fija.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._tabla_fija.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        excluir_tabla_del_tab(self._tabla_fija)
        self._tabla_fija.verticalHeader().setVisible(False)
        self._tabla_fija.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tabla_fija.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tabla_fija.setColumnCount(len(_COLUMNAS_FIJAS_AUMENTOS))
        self._tabla_fija.setHorizontalHeaderLabels(
            [self.tabla.horizontalHeaderItem(c).text() for c in _COLUMNAS_FIJAS_AUMENTOS]
        )
        # Ninguna de las cuatro columnas fijas (Localidad/Edificio/
        # Unidad/Consul) es clickeable para editar — a diferencia de la
        # primera ronda (que llegaba hasta "% diferencial" y necesitaba
        # traducir el click de acá arriba hacia `_al_click_celda`), acá
        # no hace falta ningún passthrough de clicks.
        self.tabla.verticalScrollBar().valueChanged.connect(self._tabla_fija.verticalScrollBar().setValue)

    def _actualizar_geometria_tabla_fija(self) -> None:
        """A diferencia de `GrillaOperativaWidget.activar_filas_y_
        columnas_fijas` (que escucha el resize del viewport porque su
        tabla es un `QTableWidget` liso), acá alcanza con que esto se
        llame desde `_sincronizar_tabla_fija` — `self.tabla` ya es
        `_TablaConAnchoDinamico`, que dispara su propio resize hacia
        `_reajustar_ancho_tabla` en cualquier cambio de tamaño, directo
        o indirecto (de la ventana completa). Geometría relativa a
        `self.tabla` (no a su viewport): `_tabla_fija` tiene su PROPIO
        encabezado visible (el real escrolea horizontalmente junto con
        sus columnas, no queda fijo solo) — arrancando en (0, 0) ese
        encabezado se superpone pixel a pixel contra el real (mismas
        columnas, mismo ancho), y las filas de dato de abajo quedan
        alineadas solas."""
        # La X sí sale del viewport (no de (0, 0) liso): descuenta lo que
        # ocupan el encabezado vertical (números de fila) y el borde del
        # frame de `self.tabla`, que `_tabla_fija` no tiene — sin este
        # descuento, la columna 0 del overlay no caía exactamente encima
        # de "Localidad" (confirmado con una captura: quedaba corrido a
        # la izquierda, dejando ver un sliver de la tabla real detrás).
        origen_x = self.tabla.viewport().pos().x()
        ancho_fijo = sum(self._tabla_fija.columnWidth(i) for i in range(len(_COLUMNAS_FIJAS_AUMENTOS)))
        self._tabla_fija.setGeometry(origen_x, 0, ancho_fijo, self.tabla.height())
        self._tabla_fija.raise_()

    def _sincronizar_tabla_fija(self) -> None:
        """Se llama después de cualquier cambio real a `self.tabla`
        (repoblar filas, aplicar el filtro visual, o un simple resize
        que mueve el ancho de columnas) — clona filas/anchos/visibilidad
        hacia `_tabla_fija`, nunca al revés (`self.tabla` sigue siendo
        la única fuente de verdad)."""
        self._tabla_fija.setRowCount(self.tabla.rowCount())
        for fila in range(self.tabla.rowCount()):
            self._tabla_fija.setRowHidden(fila, self.tabla.isRowHidden(fila))
            self._tabla_fija.setRowHeight(fila, self.tabla.rowHeight(fila))
            for indice, columna_real in enumerate(_COLUMNAS_FIJAS_AUMENTOS):
                origen = self.tabla.item(fila, columna_real)
                if origen is None:
                    continue
                clon = QTableWidgetItem(origen.text())
                clon.setTextAlignment(Qt.AlignmentFlag(origen.textAlignment()))
                clon.setFlags(origen.flags())
                clon.setData(_ID_CONSULTORIO, origen.data(_ID_CONSULTORIO))
                self._tabla_fija.setItem(fila, indice, clon)
        for indice, columna_real in enumerate(_COLUMNAS_FIJAS_AUMENTOS):
            self._tabla_fija.setColumnWidth(indice, self.tabla.columnWidth(columna_real))
        self._actualizar_geometria_tabla_fija()

    def _reajustar_ancho_tabla(self) -> None:
        """Se llama sola cada vez que `self.tabla` cambia de tamaño
        (`_TablaConAnchoDinamico`), no solo al refrescar los datos —
        para que los anchos (`_ajustar_columnas`) y la tabla fija de
        encima se recalculen si se redimensiona la ventana."""
        if self.tabla.columnCount() == 0:
            return
        _ajustar_columnas(self.tabla)
        self._sincronizar_tabla_fija()

    def actualizar(self) -> None:
        self._actualizar_periodo()
        self._diferenciales.clear()
        self._valores_manuales.clear()
        self._botones_restablecer.clear()
        self.spin_porcentaje.setValue(0)
        self.check_redondear.setChecked(True)
        self._radios_multiplo[1].setChecked(True)
        self._cargar_consultorios_info()
        self._cargar_combo_localidad()
        self._simular()

    def _redondear_a(self) -> int | None:
        if not self.check_redondear.isChecked():
            return None
        boton = self._grupo_multiplo.checkedButton()
        for multiplo, radio in self._radios_multiplo.items():
            if radio is boton:
                return multiplo
        return None

    def _al_tildar_redondear(self, tildado: bool) -> None:
        self.panel_multiplo.setEnabled(tildado)
        self._simular()

    def _al_cambiar_multiplo(self, tildado: bool) -> None:
        if tildado:
            self._simular()

    def _cargar_consultorios_info(self) -> None:
        filas = self.conn.execute(
            "SELECT c.IdConsultorio, c.NumeroConsultorio, u.IdUnidad, u.Departamento, "
            "e.IdEdificio, e.Nombre AS NombreEdificio, e.IdLocalidad, loc.Localidad AS NombreLocalidad "
            "FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad "
            "JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
            "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad "
            "ORDER BY loc.Localidad, e.Nombre, c.NumeroConsultorio"
        ).fetchall()
        # El orden de Unidad (piso + letra, `clave_orden_unidad`) no es
        # expresable en el ORDER BY de SQL — se reordena en Python, pedido
        # general de la clienta sobre cualquier listado con unidades.
        filas = sorted(filas, key=lambda f: (f["NombreLocalidad"] or "", f["NombreEdificio"], clave_orden_unidad(f["Departamento"])))
        self._consultorios_info = {}
        self._orden_consultorios = []
        for f in filas:
            self._consultorios_info[f["IdConsultorio"]] = {
                "localidad_raw": f["IdLocalidad"],
                "localidad": f["NombreLocalidad"] or "(Sin localidad)",
                "id_edificio": f["IdEdificio"],
                "edificio": f["NombreEdificio"],
                "id_unidad": f["IdUnidad"],
                "unidad": f["Departamento"],
                "numero": f["NumeroConsultorio"],
            }
            self._orden_consultorios.append(f["IdConsultorio"])

    def _cargar_combo_localidad(self) -> None:
        self.combo_localidad.blockSignals(True)
        self.combo_localidad.clear()
        self.combo_localidad.addItem("Todas las localidades", _TODAS)
        filas = self.conn.execute(
            "SELECT DISTINCT e.IdLocalidad, loc.Localidad FROM Edificio e "
            "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad ORDER BY loc.Localidad"
        ).fetchall()
        for f in filas:
            self.combo_localidad.addItem(f["Localidad"] or "(Sin localidad)", f["IdLocalidad"])
        self.combo_localidad.setCurrentIndex(0)
        self.combo_localidad.blockSignals(False)
        self._cargar_combo_edificio()

    def _cargar_combo_edificio(self) -> None:
        self.combo_edificio.blockSignals(True)
        self.combo_edificio.clear()
        self.combo_edificio.addItem("Todos los edificios", _TODAS)
        loc = self.combo_localidad.currentData()
        sql = "SELECT IdEdificio, Nombre FROM Edificio"
        parametros: list = []
        if loc is not _TODAS:
            sql += " WHERE IdLocalidad IS NULL" if loc is None else " WHERE IdLocalidad = ?"
            if loc is not None:
                parametros.append(loc)
        sql += " ORDER BY Nombre"
        for f in self.conn.execute(sql, parametros).fetchall():
            self.combo_edificio.addItem(f["Nombre"], f["IdEdificio"])
        self.combo_edificio.setCurrentIndex(0)
        self.combo_edificio.blockSignals(False)
        self._cargar_combo_unidad()

    def _cargar_combo_unidad(self) -> None:
        self.combo_unidad.blockSignals(True)
        self.combo_unidad.clear()
        self.combo_unidad.addItem("Todas las unidades", _TODAS)
        id_edificio = self.combo_edificio.currentData()
        sql = "SELECT IdUnidad, Departamento FROM Unidad"
        parametros: list = []
        if id_edificio is not _TODAS:
            sql += " WHERE IdEdificio = ?"
            parametros.append(id_edificio)
        filas = self.conn.execute(sql, parametros).fetchall()
        filas = sorted(filas, key=lambda f: clave_orden_unidad(f["Departamento"]))
        for f in filas:
            self.combo_unidad.addItem(f["Departamento"], f["IdUnidad"])
        self.combo_unidad.setCurrentIndex(0)
        self.combo_unidad.blockSignals(False)
        self._aplicar_filtro_visual()

    def _aplicar_filtro_visual(self) -> None:
        """Solo cambia qué filas se ven — nunca lo que se simula/confirma,
        que siempre es el conjunto completo de consultorios (pedido
        explícito de la clienta)."""
        loc = self.combo_localidad.currentData()
        id_edificio = self.combo_edificio.currentData()
        id_unidad = self.combo_unidad.currentData()
        for fila in range(self.tabla.rowCount()):
            item = self.tabla.item(fila, _COL_LOCALIDAD)
            if item is None:
                continue
            info = self._consultorios_info.get(item.data(_ID_CONSULTORIO), {})
            oculto = (
                (loc is not _TODAS and info.get("localidad_raw") != loc)
                or (id_edificio is not _TODAS and info.get("id_edificio") != id_edificio)
                or (id_unidad is not _TODAS and info.get("id_unidad") != id_unidad)
            )
            self.tabla.setRowHidden(fila, oculto)
        self._sincronizar_tabla_fija()

    def _simular(self) -> None:
        periodo = periodo_actual(self.conn)
        filas = simular_aumento(
            self.conn, porcentaje_general=self.spin_porcentaje.value(),
            porcentajes_override=self._diferenciales, valores_override=self._valores_manuales,
            redondear_a=self._redondear_a(), periodo=periodo,
        )
        self._filas = {f.id_consultorio: f for f in filas}
        self._renderizar_tabla()

    def _renderizar_tabla(self) -> None:
        general_pct = self.spin_porcentaje.value()
        self.tabla.blockSignals(True)
        try:
            self.tabla.setRowCount(len(self._orden_consultorios))
            for fila, id_consultorio in enumerate(self._orden_consultorios):
                info = self._consultorios_info[id_consultorio]
                item_localidad = _celda_no_editable(info["localidad"])
                item_localidad.setData(_ID_CONSULTORIO, id_consultorio)
                self.tabla.setItem(fila, _COL_LOCALIDAD, item_localidad)
                self.tabla.setItem(fila, _COL_EDIFICIO, _celda_no_editable(info["edificio"]))
                # Pedido explícito de la clienta: "Consul" en lugar de
                # "Consultorio" (encabezado, ver `_armar_ui`), y
                # "Unidad"/"Consul" con el contenido centralizado.
                self.tabla.setItem(fila, _COL_UNIDAD, _celda_centrada_no_editable(info["unidad"]))
                self.tabla.setItem(fila, _COL_CONSULTORIO, _celda_centrada_no_editable(str(info["numero"])))

                diferencial = self._diferenciales.get(id_consultorio)
                self.tabla.setItem(
                    fila, _COL_PORCENTAJE_GENERAL,
                    self._celda_porcentaje(None if diferencial is not None else general_pct, editable=False),
                )
                self.tabla.setItem(
                    fila, _COL_PORCENTAJE_DIFERENCIAL, self._celda_porcentaje(diferencial, editable=False),
                )

                manual = self._valores_manuales.get(id_consultorio, {})
                f = self._filas.get(id_consultorio)
                if f is not None:
                    self.tabla.setItem(fila, _COL_REGULAR_ACTUAL, _celda_monto_fija(f.valor_regular_actual))
                    self.tabla.setItem(
                        fila, _COL_REGULAR_NUEVO,
                        _celda_monto_nuevo(f.valor_regular_nuevo, resaltada="regular" in manual),
                    )
                    self.tabla.setItem(fila, _COL_DIF_REGULAR, _celda_monto_fija(f.diferencia_regular))
                    self.tabla.setItem(fila, _COL_AISLADA_ACTUAL, _celda_monto_fija(f.valor_aislada_actual))
                    self.tabla.setItem(
                        fila, _COL_AISLADA_NUEVO,
                        _celda_monto_nuevo(f.valor_aislada_nuevo, resaltada="aislada" in manual),
                    )
                    self.tabla.setItem(fila, _COL_DIF_AISLADA, _celda_monto_fija(f.diferencia_aislada))

                # `setCellWidget` NO borra solo el widget que reemplaza —
                # a diferencia de `setItem`, que sí limpia el item viejo —
                # y `deleteLater()` tampoco alcanza (la deleción queda
                # pendiente del event loop, que acá no llega a correr
                # entre un render y el siguiente): un botón nuevo por
                # render dejaba huérfanos colgados del viewport, sin
                # posición asignada por la tabla, que Qt terminaba
                # pintando en la esquina superior izquierda, superpuestos
                # contra las primeras columnas en vez de desaparecer.
                # Se resuelve reusando UN solo botón por consultorio
                # (`self._botones_restablecer`, se limpia en
                # `actualizar()` cuando cambia el conjunto de
                # consultorios) en vez de crear uno nuevo en cada render.
                boton_restablecer = self._botones_restablecer.get(id_consultorio)
                if boton_restablecer is None:
                    boton_restablecer = QPushButton("Restablecer")
                    boton_restablecer.setObjectName("botonSecundario")
                    boton_restablecer.clicked.connect(
                        lambda _chk=False, id_c=id_consultorio: self._restablecer_fila(id_c)
                    )
                    self._botones_restablecer[id_consultorio] = boton_restablecer
                tiene_override = id_consultorio in self._diferenciales or id_consultorio in self._valores_manuales
                boton_restablecer.setEnabled(tiene_override)
                self.tabla.setCellWidget(fila, _COL_RESTABLECER, boton_restablecer)
        finally:
            self.tabla.blockSignals(False)
        _ajustar_columnas(self.tabla)
        self._aplicar_filtro_visual()

    @staticmethod
    def _celda_porcentaje(valor: float | None, *, editable: bool) -> QTableWidgetItem:
        item = item_numero(_GUION if valor is None else _fmt_porcentaje(valor))
        if editable:
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        else:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        return item

    def _restablecer_fila(self, id_consultorio: int) -> None:
        """Vuelve una fila puntual a calcularse por el % general, sea cual
        sea el override que tuviera (diferencial, valor manual, o los dos
        — DC-10 §1.2: botón "Restablecer" por fila individual)."""
        self._diferenciales.pop(id_consultorio, None)
        self._valores_manuales.pop(id_consultorio, None)
        self._simular()

    def _al_click_celda(self, fila: int, columna: int) -> None:
        """Pedido explícito de la clienta: clickear la celda puntual
        abre un diálogo para ESA fila, en vez de un checkbox global que
        habilita la edición in-place de toda la columna a la vez."""
        if columna == _COL_PORCENTAJE_DIFERENCIAL:
            self._editar_diferencial(fila)
        elif columna == _COL_REGULAR_NUEVO:
            self._editar_valor_manual(fila, "regular")
        elif columna == _COL_AISLADA_NUEVO:
            self._editar_valor_manual(fila, "aislada")

    def _id_consultorio_de_fila(self, fila: int) -> int:
        return self.tabla.item(fila, _COL_LOCALIDAD).data(_ID_CONSULTORIO)

    def _editar_diferencial(self, fila: int) -> None:
        id_consultorio = self._id_consultorio_de_fila(fila)
        actual = self._diferenciales.get(id_consultorio)
        info = self._consultorios_info[id_consultorio]
        dialogo = _DialogoValorFila(
            self, "Porcentaje diferencial",
            f"% diferencial para el consultorio {info['numero']} ({info['edificio']} - {info['unidad']}):",
            "" if actual is None else f"{actual:.2f}".replace(".", ","),
        )
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        texto = dialogo.texto()
        if texto == "":
            self._diferenciales.pop(id_consultorio, None)
        else:
            try:
                valor = float(texto.replace(",", ".").replace("%", ""))
            except ValueError:
                QMessageBox.warning(self, "Porcentaje diferencial", "Valor inválido.")
                return
            self._diferenciales[id_consultorio] = valor
            # Un % diferencial puntual y un valor fijado a mano son dos
            # formas de override mutuamente excluyentes para la misma
            # fila — mismo criterio que ya rige entre % general/
            # diferencial ("nunca se muestran los dos juntos").
            self._valores_manuales.pop(id_consultorio, None)
        self._simular()

    def _editar_valor_manual(self, fila: int, campo: str) -> None:
        id_consultorio = self._id_consultorio_de_fila(fila)
        info = self._consultorios_info[id_consultorio]
        manual = self._valores_manuales.get(id_consultorio, {})
        f = self._filas.get(id_consultorio)
        valor_actual = manual.get(campo)
        if valor_actual is None and f is not None:
            valor_actual = f.valor_regular_nuevo if campo == "regular" else f.valor_aislada_nuevo
        etiqueta_campo = "Regular nuevo" if campo == "regular" else "Aislada nuevo"
        dialogo = _DialogoValorFila(
            self, f"Valor {etiqueta_campo.lower()}",
            f"{etiqueta_campo} para el consultorio {info['numero']} ({info['edificio']} - {info['unidad']}):",
            formatear_moneda(valor_actual) if valor_actual is not None else "",
        )
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        texto = dialogo.texto()
        if texto == "":
            self._valores_manuales.get(id_consultorio, {}).pop(campo, None)
            if not self._valores_manuales.get(id_consultorio):
                self._valores_manuales.pop(id_consultorio, None)
        else:
            try:
                valor = _parsear_monto(texto)
            except ValueError:
                QMessageBox.warning(self, "Valor manual", "Valor inválido.")
                return
            self._valores_manuales.setdefault(id_consultorio, {})[campo] = valor
            self._diferenciales.pop(id_consultorio, None)
        self._simular()

    def _confirmar(self) -> None:
        if not self._filas:
            QMessageBox.warning(self, "Confirmar aumento", "Primero hay que simular el aumento.")
            return
        periodo = periodo_actual(self.conn)
        # DC-10 §1.2 (hallazgo de la auditoría): la cantidad de liquidaciones
        # que se van a regenerar se avisa ACÁ, antes de confirmar — antes
        # solo aparecía en el cartel de éxito, después de que ya se habían
        # regenerado.
        cantidad_liq = cantidad_liquidaciones_a_regenerar(self.conn, periodo)
        aviso_liquidaciones = (
            f" Hay {cantidad_liq} liquidación(es) ya emitida(s) para ese período: se van a regenerar con los "
            "valores nuevos." if cantidad_liq
            else " Todavía no hay ninguna liquidación emitida para ese período."
        )
        confirmacion = QMessageBox.question(
            self, "Confirmar aumento",
            f"¿Confirmás el aumento para el período {periodo}? Al aplicar los aumentos se modifican valores "
            f"en el sistema.{aviso_liquidaciones}",
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return

        # Pedido explícito de la clienta: "me aplicó los aumentos sin el
        # cartel de alerta de proceso completado" — `confirmar_aumento`
        # ya deja escritos los valores de consultorio y el `AumentoAplicado`
        # antes de llegar a regenerar liquidaciones (`emitir_liquidacion`
        # puede rechazar un período que ya no es el actual/siguiente — ver
        # su docstring, "DC-08 §6.2"), así que sin este try/except una
        # excepción ahí cortaba el método ANTES del cartel de éxito de más
        # abajo, dejando la sensación de "se aplicó solo, sin avisar".
        # `campo_periodo` ya no se puede desincronizar del período vigente
        # (ver `showEvent`/punto 6 de esta ronda), así que este caso no
        # debería volver a darse — queda como red de protección.
        try:
            resumen = confirmar_aumento(
                self.conn, porcentaje_general=self.spin_porcentaje.value(),
                porcentajes_override=dict(self._diferenciales), valores_override=dict(self._valores_manuales),
                redondear_a=self._redondear_a(), periodo=periodo,
            )
        except ValueError as error:
            QMessageBox.warning(self, "Confirmar aumento", str(error))
            return
        self.conn.commit()
        mensaje = f"Se actualizaron {resumen.consultorios_actualizados} consultorio(s)."
        if resumen.liquidaciones_regeneradas:
            mensaje = (
                f"Se actualizaron {resumen.consultorios_actualizados} consultorio(s) y se regeneraron "
                f"{len(resumen.liquidaciones_regeneradas)} liquidación(es) del período {resumen.periodo}."
            )
        QMessageBox.information(self, "Aumento confirmado", mensaje)
        self.actualizar()


class _PanelEsquemaDescuentos(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._valores_cargados = (_HORAS_DEFAULT, _PORCENTAJE_DESCUENTO_DEFAULT, _PORCENTAJE_TOPE_DEFAULT)
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.spin_horas.setFocus()

    def reiniciar(self) -> None:
        """F5: `actualizar()` ya vuelve los tres parámetros al esquema
        vigente real (no a un valor fijo — es lo correcto para esta
        solapa) y deshabilita "Confirmar cambios" hasta que se toque
        algo de nuevo."""
        self.actualizar()
        self.spin_horas.setFocus()

    def _armar_ui(self) -> None:
        layout = QHBoxLayout(self)

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)

        form.addWidget(_titulo_campo("Cantidad de horas"))
        self.spin_horas = QDoubleSpinBox()
        self.spin_horas.setFixedWidth(_ANCHO_CAMPO)
        self.spin_horas.setRange(0.5, 168)
        self.spin_horas.setDecimals(1)
        self.spin_horas.setSuffix(" hs")
        self.spin_horas.valueChanged.connect(self._al_cambiar_parametros)
        form.addWidget(self.spin_horas)

        form.addWidget(_titulo_campo("Porcentaje descuento"))
        self.spin_porcentaje_descuento = QDoubleSpinBox()
        self.spin_porcentaje_descuento.setFixedWidth(_ANCHO_CAMPO)
        self.spin_porcentaje_descuento.setRange(0, 100)
        self.spin_porcentaje_descuento.setDecimals(2)
        self.spin_porcentaje_descuento.setSuffix(" %")
        self.spin_porcentaje_descuento.valueChanged.connect(self._al_cambiar_parametros)
        form.addWidget(self.spin_porcentaje_descuento)

        form.addWidget(_titulo_campo("Porcentaje tope descuento"))
        self.spin_porcentaje_tope = QDoubleSpinBox()
        self.spin_porcentaje_tope.setFixedWidth(_ANCHO_CAMPO)
        self.spin_porcentaje_tope.setRange(0, 100)
        self.spin_porcentaje_tope.setDecimals(2)
        self.spin_porcentaje_tope.setSuffix(" %")
        self.spin_porcentaje_tope.valueChanged.connect(self._al_cambiar_parametros)
        form.addWidget(self.spin_porcentaje_tope)

        self.boton_confirmar = QPushButton("Confirmar cambios")
        self.boton_confirmar.setObjectName("botonPrimario")
        self.boton_confirmar.setFixedWidth(_ANCHO_CAMPO)
        self.boton_confirmar.setEnabled(False)
        self.boton_confirmar.clicked.connect(self._confirmar_cambios)
        form.addWidget(self.boton_confirmar)

        self.etiqueta_aviso = QLabel(
            "No se pudieron reconocer estos 3 parámetros a partir del esquema vigente (viene de tramos cargados "
            "a mano). Se muestran los valores por defecto; la vista previa de la derecha sí es la vigente real."
        )
        self.etiqueta_aviso.setWordWrap(True)
        self.etiqueta_aviso.setFixedWidth(_ANCHO_CAMPO)
        self.etiqueta_aviso.setVisible(False)
        form.addWidget(self.etiqueta_aviso)

        form.addStretch()
        layout.addWidget(panel_form)

        self.tabla_preview = QTableWidget()
        excluir_tabla_del_tab(self.tabla_preview)
        self.tabla_preview.setColumnCount(3)
        self.tabla_preview.setHorizontalHeaderLabels(["Horas desde", "Horas hasta", "% Descuento"])
        self.tabla_preview.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tabla_preview, stretch=1)

        self._foco = instalar_enter_avanza_foco([
            self.spin_horas, self.spin_porcentaje_descuento, self.spin_porcentaje_tope, self.boton_confirmar,
        ], parent=self)

    def actualizar(self) -> None:
        tramos_vigentes = [
            (t["HorasSemanalesDesde"], t["HorasSemanalesHasta"], t["PorcentajeDescuento"])
            for t in obtener_repositorio(self.conn, "EsquemaDescuentos").listar(Activo=1)
        ]
        detectados = detectar_parametros_esquema(tramos_vigentes)
        valores = detectados or (_HORAS_DEFAULT, _PORCENTAJE_DESCUENTO_DEFAULT, _PORCENTAJE_TOPE_DEFAULT)

        self.spin_horas.blockSignals(True)
        self.spin_porcentaje_descuento.blockSignals(True)
        self.spin_porcentaje_tope.blockSignals(True)
        self.spin_horas.setValue(valores[0])
        self.spin_porcentaje_descuento.setValue(valores[1])
        self.spin_porcentaje_tope.setValue(valores[2])
        self.spin_horas.blockSignals(False)
        self.spin_porcentaje_descuento.blockSignals(False)
        self.spin_porcentaje_tope.blockSignals(False)
        self._valores_cargados = valores
        self.boton_confirmar.setEnabled(False)
        self.etiqueta_aviso.setVisible(detectados is None and bool(tramos_vigentes))
        if detectados is None:
            self._mostrar_tramos(sorted(tramos_vigentes, key=lambda t: t[0]))
        else:
            self._actualizar_preview()

    def _valores_actuales(self) -> tuple[float, float, float]:
        return (self.spin_horas.value(), self.spin_porcentaje_descuento.value(), self.spin_porcentaje_tope.value())

    def _al_cambiar_parametros(self, *_args) -> None:
        self.boton_confirmar.setEnabled(self._valores_actuales() != self._valores_cargados)
        self.etiqueta_aviso.setVisible(False)
        self._actualizar_preview()

    def _actualizar_preview(self) -> None:
        horas, porcentaje, tope = self._valores_actuales()
        tramos = generar_tramos_esquema(cantidad_horas=horas, porcentaje_descuento=porcentaje, porcentaje_tope=tope)
        self._mostrar_tramos(tramos)

    def _mostrar_tramos(self, tramos: list[tuple[float, float, float]]) -> None:
        """La última fila (la que llega al tope) es, en los hechos, un
        tramo abierto — el descuento se queda topado ahí por más horas
        que se sumen (ver `obtener_porcentaje_descuento`, que usa el
        tramo más alto como resto por cualquier valor que supere a todos
        los definidos). Por eso se muestra fusionada como "Más de Xhs" en
        vez de repetir el "Hasta" de ese último tramo, que no significa
        nada por sí solo."""
        self.tabla_preview.setRowCount(len(tramos))
        ultima_fila = len(tramos) - 1
        for fila, (desde, hasta, pct) in enumerate(tramos):
            if self.tabla_preview.columnSpan(fila, 0) > 1:  # limpia un "Más de Xhs" fusionado de un render anterior
                self.tabla_preview.setSpan(fila, 0, 1, 1)
            if fila == ultima_fila:
                self.tabla_preview.setSpan(fila, 0, 1, 2)
                item_mas_de = QTableWidgetItem(f"Más de {round(desde):d}hs")
                item_mas_de.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item_mas_de.setFlags(item_mas_de.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tabla_preview.setItem(fila, 0, item_mas_de)
                self.tabla_preview.setItem(fila, 1, item_numero(""))
            else:
                self.tabla_preview.setItem(fila, 0, item_numero(_fmt_horas(desde)))
                self.tabla_preview.setItem(fila, 1, item_numero(_fmt_horas(hasta)))
            self.tabla_preview.setItem(fila, 2, item_numero(_fmt_porcentaje(pct)))
        self.tabla_preview.resizeColumnsToContents()

    def _confirmar_cambios(self) -> None:
        horas, porcentaje, tope = self._valores_actuales()
        periodo = periodo_actual(self.conn)
        # Mismo criterio que Aumentos/Fechas especiales: el aviso de
        # cuántas liquidaciones ya emitidas se van a regenerar aparece
        # ANTES de confirmar, no solo en el cartel de éxito posterior.
        cantidad_liq = cantidad_liquidaciones_a_regenerar(self.conn, periodo)
        aviso_liquidaciones = (
            f" Hay {cantidad_liq} liquidación(es) ya emitida(s) para el período en curso ({periodo}): se van a "
            "regenerar con el esquema nuevo y van a quedar marcadas como no enviadas." if cantidad_liq
            else " Todavía no hay ninguna liquidación emitida para el período en curso."
        )
        confirmacion = QMessageBox.question(
            self, "Confirmar cambios",
            "¿Confirmás el nuevo esquema de descuentos? Al confirmar se modifican valores en el sistema: el "
            f"esquema vigente queda reemplazado (pasa a historial).{aviso_liquidaciones}",
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return
        tramos = generar_tramos_esquema(cantidad_horas=horas, porcentaje_descuento=porcentaje, porcentaje_tope=tope)
        actualizar_esquema_descuentos(self.conn, tramos)
        ids_profesional = {
            f["IdProfesional"] for f in obtener_repositorio(self.conn, "LiquidacionEmitida").listar(Periodo=periodo)
        }
        for id_profesional in ids_profesional:
            regenerar_si_corresponde(self.conn, id_profesional=id_profesional, periodo=periodo)
        self.conn.commit()
        mensaje = "Se actualizó el esquema de descuentos."
        if ids_profesional:
            mensaje += f" Se regeneraron {len(ids_profesional)} liquidación(es) del período {periodo}."
        QMessageBox.information(self, "Esquema de descuentos", mensaje)
        self._valores_cargados = (horas, porcentaje, tope)
        self.boton_confirmar.setEnabled(False)
        self.etiqueta_aviso.setVisible(False)
