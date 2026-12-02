"""Centro de mensajería (DC-02, DC-03): lista de profesionales categoría
R, A y X con deuda, ordenada por color (bordó, verde, amarillo, naranja,
rojo, violeta, celeste, azul, marrón, gris — bordó primero de todos,
pedido explícito de la clienta: el recordatorio de fin de mes es
urgente y tiene que verse antes que cualquier otro color, DC-02 §2.1 +
bordó + marrón/X, estos dos últimos pedidos posteriores de la clienta)
y, dentro de cada color, por código — salvo gris, donde los X quedan al
final de ese grupo, después de los grises de R/A (ver `actualizar`).

Cada fila tiene dos controles independientes (DC-02 §3): el check "Enviada"
(solo habilitado para los colores que lo tienen asignado — DC-03 "Resumen
de asignaciones", nunca para categoría X: no tiene liquidación que marcar)
y el botón "Generar texto" (siempre disponible, carga al portapapeles el
mensaje que corresponde al color actual). No están encadenados: el check
cambia el estado, el botón solo genera texto.

Sección 5.1: para categoría A, los 5 controles (todos marcados por
default salvo los "combinar") que arman el detalle de reserva aislada —
Incluir consultorio / Incluir unidad / Incluir edificio / Combinar misma
unidad / Combinar distintas unidades.

Filtros exactos de DC-02 §4: Todos / Pendientes de envío / Enviados /
Solo regulares / Solo aisladas — "Todos" es el valor por defecto al
entrar (pedido de la clienta, reemplaza "Pendientes de envío"). Debajo
del filtro de visualización y antes de Período, un selector de
profesional (buscable por código o nombre, "Todos los profesionales" por
defecto) acota la tabla a uno puntual — mismo criterio que "Filtros que
solo afectan la visualización" de CLAUDE.md, no cambia la categoría de
nadie ni lo que hace un botón.

Reordenamiento de formularios (Excel de la clienta): dejó de ser una
pantalla propia del menú y pasó a ser la solapa "Centro de mensajería"
de "Grilla y mensajería" (`_PanelCentroMensajeria`, junto a "Grilla
semanal" y "Mensajes predefinidos" — ver `grilla_y_mensajeria.py`). Por
eso ya no tiene título Nivel 1 ni su propio `QTabWidget`/`QScrollArea`
externo — mismo criterio que `_PanelImportacion`/`_PanelBloquesRigidos`."""
from __future__ import annotations

import os
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.gui.pantallas.reservas import _opciones_profesional
from app.gui.widgets.foco import excluir_tabla_del_tab
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.orden_tabla import clave_orden_codigo
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional
from app.negocio.archivos_generados import carpeta_base, carpeta_profesional
from app.negocio.dias import fecha_actual, fecha_real, periodo_actual, ultimo_dia_mes
from app.negocio.formato import formatear_moneda
from app.negocio.liquidaciones import emitir_liquidacion, ids_consolidados, marcar_estado_envio
from app.negocio.mensajeria import (
    COLORES_ENVIADOS,
    COLORES_PENDIENTES_ENVIO,
    color_profesional,
    limpiar_plazos_vencidos_o_regularizados,
    marcar_mensaje_aislada_generado,
    marcar_recordatorio_deuda_x_generado,
    marcar_recordatorio_mensajeria_generado,
    recordatorio_mensajeria_ya_generado,
)
from app.gui.widgets.resumen_saldo import saldo_actual_mostrado
from app.negocio.mensajes import (
    liquidacion_del_periodo,
    mensaje_detalle_reserva_aislada,
    mensaje_envio_liquidacion,
    mensaje_grupal,
    mensaje_plazo_extendido,
    mensaje_recordatorio_deuda_profesional_x,
    mensaje_recordatorio_fin_de_mes,
)
from app.pdf.liquidacion_pdf import generar_pdf_liquidacion
from app.repositorio.registro import obtener_repositorio

_COLUMNA_PROFESIONAL = 1
_COLUMNA_SALDO_ANTERIOR = 3
_COLUMNA_SALDO_ACTUAL = 4
_COLUMNA_ENVIADA = 5
_COLUMNA_BOTON = 6

_ORDEN_COLOR = {
    color: orden for orden, color in enumerate(
        # Bordó primero de todos (pedido explícito de la clienta: el
        # recordatorio de fin de mes tiene que verse antes que cualquier
        # otro color, ver docstring del módulo). Marrón (categoría X con
        # deuda) pedido explícito de la clienta: último color antes de
        # los grises, ya no primero (el viejo marrón de R, "deuda dentro
        # de tolerancia", se unificó con amarillo). El marrón NUEVO de R
        # (plazo extendido resuelto, sin enviar) no entra acá — comparte
        # el mismo nombre de color que el de X pero va arriba de todo
        # ("se ubica arriba de todo en la lista", pedido explícito de la
        # clienta) — ver `_orden_color` más abajo, que sí distingue por
        # categoría.
        ("bordo", "verde", "amarillo", "naranja", "rojo", "violeta", "celeste", "azul", "marron", "gris")
    )
}


def _orden_color(categoria: str, color: str | None) -> int:
    """Mismo `_ORDEN_COLOR`, salvo el marrón NUEVO de categoría R (plazo
    extendido resuelto — plazo vencido o saldo regularizado — pero la
    liquidación todavía no se marcó Enviada, pedido explícito de la
    clienta a raíz del caso testigo R26 Amato): ese marrón se ubica
    ARRIBA de todo, antes incluso que bordó — a diferencia del marrón de
    categoría X (deuda de quien ya dejó el espacio, sin ninguna urgencia
    de liquidación de por medio), que sigue yendo justo antes de los
    grises, sin cambios."""
    if categoria == "R" and color == "marron":
        return -1
    return _ORDEN_COLOR.get(color, 99)

# Texto de la columna "Estado" (confirmado por el usuario) — el color de la
# fila ya identifica visualmente cuál es cuál, esto es la descripción en
# palabras para quien lo lea sin distinguir colores.
_ESTADO_TEXTO = {
    "verde": "Situación regular",
    "amarillo": "Deuda en rango de tolerancia",
    "naranja": "Deuda fuera del rango de tolerancia",
    "rojo": "Plan acordado y con deuda",
    "violeta": "Plazo extendido activo",
    "celeste": "Con aisladas para enviar mensaje",
    "azul": "Con aisladas y mensaje enviado",
    "bordo": "Liquidación enviada, recordatorio de fin de mes",
    "gris": "Liquidación enviada",
    "marron": "Plazo extendido resuelto, pendiente de envío",
}
# Categoría X con deuda: mismos colores marrón/gris que R/A pero otro
# significado (sin liquidación de por medio) — se consulta por categoría
# ANTES que `_ESTADO_TEXTO` en vez de sumarse ahí (ver `_texto_estado`).
_ESTADO_TEXTO_X = {
    "marron": "Dejó el espacio, con deuda pendiente",
    "gris": "Recordatorio de deuda ya enviado, en espera",
}


def _texto_estado(categoria: str, color: str | None) -> str:
    if categoria == "X":
        return _ESTADO_TEXTO_X.get(color, "")
    return _ESTADO_TEXTO.get(color, "")
_COLOR_FONDO = {
    "marron": "#8D6E63", "verde": "#4CAF50", "amarillo": "#F5D547",
    "naranja": "#E07B39", "rojo": "#C0392B", "violeta": "#8E44AD",
    "celeste": "#5DADE2", "azul": "#2E5C8A", "bordo": "#6D1B2A", "gris": "#9E9E9E",
}
_COLOR_TEXTO_CLARO = {"amarillo", "celeste"}  # el resto usa letra blanca

# DC-03 "Resumen de asignaciones": check de envío solo disponible para estos colores.
# Bordó se suma con el mismo criterio que gris (liquidación ya enviada, el
# check sigue sirviendo para desmarcarla a mano si hiciera falta corregir).
# Violeta queda afuera a propósito (pedido explícito de la clienta): la
# liquidación se retiene mientras el plazo extendido esté vigente — solo se
# habilita el envío cuando el profesional pasa a marrón (paga o vence el
# plazo, lo que ocurra antes).
_COLORES_CON_CHECK = {"amarillo", "verde", "naranja", "rojo", "marron", "bordo", "gris"}

_FILTROS = [
    ("Todos", "todos"),
    ("Pendientes de envío", "pendientes"),
    ("Enviados", "enviados"),
    ("Solo regulares", "regulares"),
    ("Solo aisladas", "aisladas"),
]
_FILTRO_DEFAULT = "todos"
_ANCHO_CAMPO = 280  # combo Filtro, campo Período y los botones del panel izquierdo


def _titulo_campo(texto: str) -> QLabel:
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("subtituloCampo")
    return etiqueta


def _linea_divisoria() -> QFrame:
    linea = QFrame()
    linea.setFrameShape(QFrame.Shape.HLine)
    linea.setFrameShadow(QFrame.Shadow.Sunken)
    return linea


def _nombre_con_tratamiento(profesional: sqlite3.Row) -> str:
    """Columna "Profesional" de la grilla: tratamiento, nombre y apellido
    tal cual (ej. "Lic. Virginia Lo Veci"), para que el operador
    identifique a la persona sin ambigüedad — a diferencia de
    `nombre_para_mensaje` (Apodo/NombrePila/Tratamiento), pensado para el
    texto que recibe el profesional, no para esta lista."""
    partes = [p for p in (profesional["Tratamiento"], profesional["NombrePila"], profesional["Apellido"]) if p]
    return " ".join(partes)


class _ItemCodigo(QTableWidgetItem):
    """Ordena la columna "Código" con el mismo criterio natural que ya
    usa el orden por defecto (`clave_orden_codigo`, compartida con el
    resto del sistema — ver CLAUDE.md "Orden natural de códigos de
    profesional") — comparar como texto pondría "R10" antes que "R2"."""

    def __lt__(self, other: object) -> bool:
        if isinstance(other, _ItemCodigo):
            return clave_orden_codigo(self.text()) < clave_orden_codigo(other.text())
        return super().__lt__(other)


class _ItemMoneda(QTableWidgetItem):
    """Ordena las columnas "Saldo anterior"/"Saldo actual" por el valor
    numérico real, no por el texto ya formateado ("$ 1.234,00"), y va
    alineado a la derecha (confirmado por la clienta para todo el
    sistema)."""

    def __init__(self, texto: str, valor: float):
        super().__init__(texto)
        self._valor = valor
        self.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other: object) -> bool:
        if isinstance(other, _ItemMoneda):
            return self._valor < other._valor
        return super().__lt__(other)


class _TablaConAnchoDinamico(QTableWidget):
    """Notifica a `al_redimensionar` cada vez que cambia de tamaño —
    mismo motivo y mismo patrón que `app.gui.pantallas.imagenes.
    _TablaConAnchoDinamico`: el ancho real disponible (para repartir el
    sobrante, ver `_PanelCentroMensajeria._ajustar_columnas`) recién se
    conoce después de que el layout se resuelve, no al construirse."""

    def __init__(self, al_redimensionar, parent=None):
        super().__init__(parent)
        self._al_redimensionar = al_redimensionar

    def resizeEvent(self, evento) -> None:  # noqa: N802 (nombre impuesto por Qt)
        super().resizeEvent(evento)
        self._al_redimensionar()


class _PanelCentroMensajeria(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._profesionales: list[sqlite3.Row] = []
        self._actualizando_tabla = False
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """`setFocus()` durante la construcción no alcanza a "pegar":
        el QTabWidget contenedor todavía no está mostrado y el foco se
        queda en su tab bar. Al mostrarse la solapa se repite el pedido
        de foco en Filtro, que es cuando realmente surte efecto (mismo
        motivo que Reservas/Liquidación)."""
        super().showEvent(event)
        self.reiniciar()

    def reiniciar(self) -> None:
        """Punto 1.4: al volver a entrar (o F3) se resetean los
        filtros propios de esta solapa a su valor por defecto — distinto
        del refresco de punto 90 (al marcar "Enviada"), que a propósito
        CONSERVA el filtro/período/checks elegidos."""
        self.combo_filtro.setCurrentIndex([clave for _, clave in _FILTROS].index(_FILTRO_DEFAULT))
        self._cargar_combo_profesional()
        self.combo_profesional_filtro.setCurrentIndex(0)
        self.campo_periodo.setText(periodo_actual(self.conn))
        self.check_combinar_misma_unidad.setChecked(False)
        self.check_combinar_distintas_unidades.setChecked(False)
        self.actualizar()
        self.combo_filtro.setFocus()

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta: un profesional recién
        creado no aparecía acá hasta reiniciar TODO el sistema —
        `combo_profesional_filtro` se armaba una sola vez en `_armar_ui`
        y nunca se volvía a poblar. Se reconstruye desde cero cada vez
        que corresponde refrescarlo (`reiniciar()`, llamado desde
        `showEvent`)."""
        self.combo_profesional_filtro.blockSignals(True)
        self.combo_profesional_filtro.clear()
        self.combo_profesional_filtro.addItem("Todos los profesionales", None)
        for id_profesional, etiqueta in _opciones_profesional(self.conn, ("R", "A", "X")):
            self.combo_profesional_filtro.addItem(etiqueta, id_profesional)
        self.combo_profesional_filtro.blockSignals(False)

    def _armar_ui(self) -> None:
        layout_solapa = QHBoxLayout(self)

        panel_izquierda = QWidget()
        columna = QVBoxLayout(panel_izquierda)
        columna.setContentsMargins(0, 0, 0, 0)

        columna.addWidget(_titulo_campo("Filtro de visualización"))
        self.combo_filtro = QComboBox()
        for etiqueta, clave in _FILTROS:
            self.combo_filtro.addItem(etiqueta, clave)
        self.combo_filtro.setCurrentIndex([clave for _, clave in _FILTROS].index(_FILTRO_DEFAULT))
        self.combo_filtro.currentIndexChanged.connect(self.actualizar)
        self.combo_filtro.setFixedWidth(_ANCHO_CAMPO)
        columna.addWidget(self.combo_filtro)

        columna.addWidget(_titulo_campo("Profesional"))
        self.combo_profesional_filtro = QComboBox()
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional_filtro)
        self.combo_profesional_filtro.currentIndexChanged.connect(self.actualizar)
        self.combo_profesional_filtro.setFixedWidth(_ANCHO_CAMPO)
        columna.addWidget(self.combo_profesional_filtro)

        columna.addWidget(_titulo_campo("Período"))
        self.campo_periodo = QLineEdit()
        self.campo_periodo.editingFinished.connect(self.actualizar)
        self.campo_periodo.setFixedWidth(_ANCHO_CAMPO)
        columna.addWidget(self.campo_periodo)

        self.check_combinar_misma_unidad = QCheckBox("Combinar misma unidad")
        columna.addWidget(self.check_combinar_misma_unidad)
        self.check_combinar_distintas_unidades = QCheckBox("Combinar distintas unidades")
        columna.addWidget(self.check_combinar_distintas_unidades)

        boton_copiar = QPushButton("Copiar mensaje")
        boton_copiar.setObjectName("botonPrimario")
        boton_copiar.clicked.connect(self._copiar_mensaje)
        columna.addWidget(boton_copiar)

        boton_actualizar = QPushButton("Actualizar")
        boton_actualizar.setObjectName("botonSecundario")
        boton_actualizar.clicked.connect(self.actualizar)
        columna.addWidget(boton_actualizar)

        boton_grupal = QPushButton("Mensaje grupal")
        boton_grupal.setObjectName("botonSecundario")
        boton_grupal.clicked.connect(self._mostrar_mensaje_grupal)
        columna.addWidget(boton_grupal)

        for boton in (boton_copiar, boton_actualizar, boton_grupal):
            boton.setFixedWidth(_ANCHO_CAMPO)

        columna.addWidget(_linea_divisoria())
        columna.addWidget(_titulo_campo("Vista previa"))
        self.texto_mensaje = QPlainTextEdit()
        self.texto_mensaje.setFixedWidth(_ANCHO_CAMPO)
        # Sin alto fijo: se estira con `stretch=1` para llegar hasta el
        # mismo borde inferior que la tabla de la derecha — pedido
        # explícito de la clienta, en vez del alto fijo (220px) + un
        # `addStretch()` final que dejaba un espacio en blanco debajo del
        # cuadro sin usar.
        columna.addWidget(self.texto_mensaje, stretch=1)
        layout_solapa.addWidget(panel_izquierda)

        self.tabla = _TablaConAnchoDinamico(self._reajustar_ancho_tabla)
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(7)
        self.tabla.setHorizontalHeaderLabels(
            ["Código", "Profesional", "Estado", "Saldo anterior", "Saldo actual", "Enviada", ""]
        )
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        # Por defecto queda en el orden de siempre (por color); un clic en
        # un título la ordena por esa columna hasta el próximo refresco
        # (`actualizar()` vuelve a dejarla en el orden por color).
        self.tabla.setSortingEnabled(True)
        self.tabla.itemChanged.connect(self._al_cambiar_enviada)
        layout_solapa.addWidget(self.tabla, stretch=1)

        self.campo_periodo.setText(periodo_actual(self.conn))

        # Cadena de foco explícita, excluyendo a propósito "Vista previa"
        # (self.texto_mensaje): es solo visual, nunca se carga a mano —
        # sin esta cadena, Tab seguía el orden nativo de Qt y terminaba
        # cayendo ahí después de "Mensaje grupal", insertando tabulaciones
        # dentro del mensaje en vez de seguir la cadena. Al no estar en
        # `orden`, nunca recibe el filtro de Enter/Tab y queda salteado de
        # punta a punta — de "Mensaje grupal" se vuelve directo a "Filtro".
        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_filtro, self.combo_profesional_filtro, self.campo_periodo,
                self.check_combinar_misma_unidad, self.check_combinar_distintas_unidades,
                boton_copiar, boton_actualizar, boton_grupal,
            ],
            parent=self,
        )

    # ------------------------------------------------------------------ listado

    def actualizar(self) -> None:
        periodo = self._periodo()
        limpiar_plazos_vencidos_o_regularizados(self.conn)
        filtro = self.combo_filtro.currentData()
        id_profesional_filtro = self.combo_profesional_filtro.currentData()
        self._profesionales = self._listar_filtrados(periodo, filtro, id_profesional_filtro)
        # Un solo cálculo de color por profesional (consulta la base) en
        # vez de recalcularlo en cada sort y de nuevo en el loop de abajo.
        colores = {p["IdProfesional"]: color_profesional(self.conn, p, periodo) for p in self._profesionales}

        # Tres pasadas (sort estable): código ascendente, después color
        # (corregido a pedido de la clienta: los códigos numéricos tienen
        # que quedar de menor a mayor, arriba los más chicos dentro de
        # cada color) y por último "es gris de categoría X" — como gris
        # ya es el último color (ver `_ORDEN_COLOR`), esto empuja a esos
        # grises en particular al final de ESE grupo sin tocar el resto
        # del orden (pedido de la clienta: "primero los grises de
        # siempre, al final los grises X, ordenados por código").
        self._profesionales.sort(key=lambda p: clave_orden_codigo(p["IdCodigo"]))
        self._profesionales.sort(key=lambda p: _orden_color(p["CategoriaProfesional"], colores[p["IdProfesional"]]))
        self._profesionales.sort(
            key=lambda p: p["CategoriaProfesional"] == "X" and colores[p["IdProfesional"]] == "gris"
        )

        # Desactivada mientras se repuebla: si no, un clic previo en un
        # título reordenaría filas fila por fila a medida que se van
        # cargando, mezclando el índice de `self._profesionales` con la
        # tabla — se vuelve a activar recién al final, ya en el orden por
        # color de siempre.
        self.tabla.setSortingEnabled(False)
        self._actualizando_tabla = True
        try:
            self.tabla.setRowCount(len(self._profesionales))
            for fila_idx, profesional in enumerate(self._profesionales):
                color = colores[profesional["IdProfesional"]]
                saldo_anterior = profesional["SaldoCuentaAnterior"] or 0.0
                # "Saldo actual" es siempre el combinado (Saldo anterior +
                # lo propio del período en curso), mismo helper compartido
                # que ya usan Pagos/Cargos especiales/Liquidación mensual
                # (`saldo_actual_mostrado`) — ya resuelve el caso de un A
                # (nada acredita nunca `SaldoCuentaActual` para esa
                # categoría, se calcula en vivo con el mismo criterio
                # exacto que el "SALDO A ABONAR" del mensaje de detalle).
                saldo_actual = saldo_actual_mostrado(self.conn, profesional)
                self.tabla.setItem(fila_idx, 0, _ItemCodigo(profesional["IdCodigo"] or ""))
                self.tabla.setItem(fila_idx, 1, QTableWidgetItem(_nombre_con_tratamiento(profesional)))
                estado = _texto_estado(profesional["CategoriaProfesional"], color)
                self.tabla.setItem(fila_idx, 2, QTableWidgetItem(estado))
                self.tabla.setItem(fila_idx, 3, _ItemMoneda(formatear_moneda(saldo_anterior), saldo_anterior))
                self.tabla.setItem(fila_idx, 4, _ItemMoneda(formatear_moneda(saldo_actual), saldo_actual))
                self.tabla.setItem(fila_idx, _COLUMNA_ENVIADA, self._item_enviada(profesional, color, periodo))

                # Reusa el botón si la fila ya tenía uno (ej. al cambiar de
                # filtro) en vez de destruirlo y crear uno nuevo en la misma
                # celda: reemplazar un cellWidget in situ es un bug real de
                # Qt (comprobado con capturas) — el botón viejo puede seguir
                # pintado, superpuesto o angosto, hasta que el próximo
                # refresco de la tabla lo termina de limpiar. Igual criterio
                # que la leyenda de colores de Vista rápida, resuelto acá
                # evitando directamente el reemplazo en vez de ocultarlo.
                boton = self.tabla.cellWidget(fila_idx, _COLUMNA_BOTON)
                if boton is None:
                    boton = QPushButton("Generar texto")
                    self.tabla.setCellWidget(fila_idx, _COLUMNA_BOTON, boton)
                else:
                    boton.clicked.disconnect()
                boton.clicked.connect(lambda _checked=False, p=profesional: self._generar_y_mostrar(p))

                if color in _COLOR_FONDO:
                    fondo = QColor(_COLOR_FONDO[color])
                    letra = QColor("#000000" if color in _COLOR_TEXTO_CLARO else "#FFFFFF")
                    for columna in range(5):
                        celda = self.tabla.item(fila_idx, columna)
                        celda.setBackground(fondo)
                        celda.setForeground(letra)
        finally:
            self._actualizando_tabla = False
        self.tabla.setSortingEnabled(True)
        self._ajustar_columnas()

    def _ajustar_columnas(self) -> None:
        """Pedido explícito de la clienta: "Saldo anterior"/"Saldo
        actual" al ancho natural más un tercio, y el ancho que falte
        para cubrir la pantalla (el sobrante después de eso) para
        "Profesional" — no para el resto de las columnas. Se vuelve a
        llamar sola cada vez que la tabla cambia de tamaño
        (`_TablaConAnchoDinamico`), no solo al refrescar los datos."""
        if self.tabla.columnCount() == 0:
            return
        self.tabla.resizeColumnsToContents()
        for columna in (_COLUMNA_SALDO_ANTERIOR, _COLUMNA_SALDO_ACTUAL):
            ancho = self.tabla.columnWidth(columna)
            self.tabla.setColumnWidth(columna, ancho + ancho // 3)
        disponible = self.tabla.viewport().width()
        suma_natural = sum(self.tabla.columnWidth(c) for c in range(self.tabla.columnCount()))
        sobrante = disponible - suma_natural
        if sobrante > 0:
            self.tabla.setColumnWidth(_COLUMNA_PROFESIONAL, self.tabla.columnWidth(_COLUMNA_PROFESIONAL) + sobrante)

    def _reajustar_ancho_tabla(self) -> None:
        self._ajustar_columnas()

    def _listar_filtrados(
        self, periodo: str, filtro: str, id_profesional_filtro: int | None,
    ) -> list[sqlite3.Row]:
        """Base = profesionales de categoría R, A o X con deuda (las
        únicas con contenido propio en este centro de mensajería),
        acotada según el filtro elegido (DC-02 §4). Los A sin ninguna
        reserva aislada del mes en curso en adelante se depuran de la
        lista (DC-02 §2.2: "los profesionales que ya no tienen reservas
        aisladas activas ni pendientes se depuran") — mismo criterio
        para los R sin ninguna reserva regular vigente (ni propia ni de
        un E consolidado en su equipo): si ya no tiene nada agendado,
        tampoco tiene nada que hacer en esta solapa. Los X sin deuda
        (SaldoCuentaAnterior <= 0) ni siquiera participan — no hay nada
        para hacerles acá."""
        candidatos = [
            p for p in obtener_repositorio(self.conn, "Profesional").listar()
            if p["CategoriaProfesional"] in ("R", "A", "X")
        ]
        candidatos = [
            p for p in candidatos
            if p["CategoriaProfesional"] != "A" or self._tiene_aisladas_vigentes(p["IdProfesional"])
        ]
        candidatos = [
            p for p in candidatos
            if p["CategoriaProfesional"] != "R" or self._tiene_regulares_vigentes(p["IdProfesional"])
        ]
        candidatos = [
            p for p in candidatos
            if p["CategoriaProfesional"] != "X" or (p["SaldoCuentaAnterior"] or 0.0) > 0
        ]
        if id_profesional_filtro is not None:
            candidatos = [p for p in candidatos if p["IdProfesional"] == id_profesional_filtro]
        if filtro == "regulares":
            return [p for p in candidatos if p["CategoriaProfesional"] == "R"]
        if filtro == "aisladas":
            return [p for p in candidatos if p["CategoriaProfesional"] == "A"]
        if filtro in ("pendientes", "enviados"):
            grupo = COLORES_PENDIENTES_ENVIO if filtro == "pendientes" else COLORES_ENVIADOS
            return [p for p in candidatos if color_profesional(self.conn, p, periodo) in grupo]
        return candidatos  # "todos"

    def _tiene_aisladas_vigentes(self, id_profesional: int) -> bool:
        """DC-02 §2.2: "mes en curso o posteriores" se evalúa contra la
        fecha REAL del calendario (`fecha_real`), no contra el período
        operativo (que puede estar atrasado si todavía no se apretó
        "Avanzar de mes") ni contra el período que esté tipeado en el
        filtro de esta pantalla (que puede ser uno viejo, a propósito,
        para revisar saldos pasados) — mismo criterio que ya usa el
        cuadrito de cumpleaños del Panel de control (`fecha_real`, no
        `fecha_actual`): si el profesional todavía tiene algo agendado
        desde HOY en adelante, sigue siendo un contacto activo sin
        importar en qué período esté parado el sistema."""
        primer_dia_mes_real = fecha_real(self.conn).replace(day=1).isoformat()
        fila = self.conn.execute(
            "SELECT 1 FROM ReservaAislada WHERE IdProfesional = ? AND Estado = 'Confirmada' AND Fecha >= ? LIMIT 1",
            (id_profesional, primer_dia_mes_real),
        ).fetchone()
        return fila is not None

    def _tiene_regulares_vigentes(self, id_profesional: int) -> bool:
        """Mismo criterio que `_tiene_aisladas_vigentes` (fecha REAL, no
        operativa ni la tipeada en el filtro) para reservas regulares:
        alcanza con que la vigencia de ALGUNA reserva (propia o de un E
        consolidado en su equipo, `ids_consolidados`) siga abierta o
        termine en el mes real en curso o después — `VigenciaFin IS NULL
        OR VigenciaFin >= primer_dia_mes_real`.

        Bug real reportado por la clienta (caso testigo R110 Palumbo, con
        base real adjunta): una reserva cuya `VigenciaInicio` recién
        arranca en un mes FUTURO (ej. cargada en diciembre para empezar
        en febrero) contaba igual como "vigente" acá — el chequeo de
        arriba nunca miraba `VigenciaInicio`, solo `VigenciaFin` — así que
        la profesional aparecía en Centro de mensajería (en verde, con
        $0) meses antes de empezar a trabajar de verdad. Se suma
        `VigenciaInicio <= ultimo_dia_mes_real`: la reserva tiene que
        haber arrancado dentro del mes real en curso o antes para que
        cuente — una que arranca en cualquier mes posterior no hace
        "vigente" a la reserva todavía, por más que no tenga fecha de
        fin."""
        primer_dia_mes_real = fecha_real(self.conn).replace(day=1)
        ultimo_dia_mes_real = ultimo_dia_mes(primer_dia_mes_real.year, primer_dia_mes_real.month).isoformat()
        ids = ids_consolidados(self.conn, id_profesional)
        placeholders = ", ".join("?" for _ in ids)
        fila = self.conn.execute(
            f"SELECT 1 FROM ReservaRegular WHERE IdProfesional IN ({placeholders}) "
            "AND (VigenciaFin IS NULL OR VigenciaFin >= ?) AND VigenciaInicio <= ? LIMIT 1",
            (*ids, primer_dia_mes_real.isoformat(), ultimo_dia_mes_real),
        ).fetchone()
        return fila is not None

    def _item_enviada(self, profesional: sqlite3.Row, color: str | None, periodo: str) -> QTableWidgetItem:
        """Check "Enviada" (DC-02 §3, DC-03 "Resumen de asignaciones"):
        marcable y reversible, solo disponible para los colores que lo
        tienen asignado. Guarda el IdProfesional en el propio ítem: con
        los títulos ordenables, la fila que ve el usuario al tildar ya no
        tiene por qué coincidir con su posición en `self._profesionales`."""
        item = QTableWidgetItem()
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        item.setData(Qt.ItemDataRole.UserRole, profesional["IdProfesional"])
        # Categoría X nunca tiene liquidación que marcar como enviada,
        # sin importar el color (marrón o gris) — a diferencia de R/A, el
        # check acá no tiene ningún sentido.
        if profesional["CategoriaProfesional"] == "X" or color not in _COLORES_CON_CHECK:
            item.setFlags(Qt.ItemFlag.ItemIsSelectable)
            item.setToolTip("El check de envío no está disponible para este color.")
            return item
        liquidacion = liquidacion_del_periodo(self.conn, profesional["IdProfesional"], periodo)
        enviada = liquidacion is not None and liquidacion["EstadoEnvio"] == "Enviada"
        item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        item.setCheckState(Qt.CheckState.Checked if enviada else Qt.CheckState.Unchecked)
        return item

    def _periodo(self) -> str:
        return self.campo_periodo.text().strip() or periodo_actual(self.conn)

    # -------------------------------------------------------------- check envío

    def _al_cambiar_enviada(self, item: QTableWidgetItem) -> None:
        if self._actualizando_tabla or item.column() != _COLUMNA_ENVIADA:
            return
        id_profesional = item.data(Qt.ItemDataRole.UserRole)
        profesional = next(p for p in self._profesionales if p["IdProfesional"] == id_profesional)
        periodo = self._periodo()
        marcar = item.checkState() == Qt.CheckState.Checked
        try:
            if marcar:
                self._marcar_como_enviada(profesional, periodo)
            else:
                self._desmarcar_enviada(profesional, periodo)
        except ValueError as error:
            QMessageBox.warning(self, "Centro de mensajería", str(error))
        self.actualizar()
        # Punto 90 (SistemaDF v0.11.2026.10): "quiero visualizar siempre
        # la parte de arriba de la tabla" — el refresco ya conserva el
        # filtro/período/checks (actualizar() los lee tal cual están),
        # pero el reordenamiento por color puede mover la fila recién
        # marcada lejos de donde estaba el scroll.
        self.tabla.scrollToTop()

    def _desmarcar_enviada(self, profesional: sqlite3.Row, periodo: str) -> None:
        marcar_estado_envio(
            self.conn, id_profesional=profesional["IdProfesional"], periodo=periodo, enviada=False,
        )

    def _marcar_como_enviada(self, profesional: sqlite3.Row, periodo: str) -> None:
        """DC-02 §2.3: al marcar el check se genera el PDF de la
        liquidación, se carga el texto al portapapeles y el profesional
        baja al grupo gris.

        Pedido explícito de la clienta: violeta nunca puede marcarse
        Enviada — la liquidación se retiene mientras el plazo extendido
        esté vigente, el envío se habilita solo al pasar a marrón (paga o
        vence el plazo). `_item_enviada` ya saca el check de la vista para
        este color (`_COLORES_CON_CHECK`), pero este chequeo es la
        barrera real: `setCheckState` en el modelo dispara `itemChanged`
        sin importar los flags del ítem, así que la vista sola no
        alcanza. El plazo excepcional (`PlazoPagoExtendido`) ya se borra
        solo en la transición violeta→marrón (`limpiar_plazos_vencidos_o_
        regularizados`, `app/negocio/mensajeria.py`) — no hace falta
        volver a borrarlo acá."""
        id_profesional = profesional["IdProfesional"]
        color = color_profesional(self.conn, profesional, periodo)
        if color == "violeta":
            raise ValueError(
                "No se puede marcar como enviada la liquidación de un profesional en violeta — "
                "el envío se habilita solo cuando pasa a marrón (paga o vence el plazo extendido)."
            )

        if carpeta_base(self.conn) is None:
            raise ValueError("Configurá primero la carpeta base de archivos en Configuración general.")

        directorio = carpeta_profesional(self.conn, profesional["IdCodigo"])
        id_liquidacion, liquidacion = emitir_liquidacion(
            self.conn, id_profesional=id_profesional, periodo=periodo,
            fecha_emision=fecha_actual(self.conn).isoformat(),
        )
        ruta_generada = generar_pdf_liquidacion(self.conn, liquidacion, str(directorio))
        obtener_repositorio(self.conn, "LiquidacionEmitida").actualizar(
            id_liquidacion, NombreArchivo=os.path.basename(ruta_generada)
        )
        marcar_estado_envio(self.conn, id_profesional=id_profesional, periodo=periodo, enviada=True)

        texto = mensaje_envio_liquidacion(self.conn, id_profesional, periodo)
        self.texto_mensaje.setPlainText(texto)
        QGuiApplication.clipboard().setText(texto)

    # -------------------------------------------------------- botón "Generar texto"

    def _generar_y_mostrar(self, profesional: sqlite3.Row) -> None:
        periodo = self._periodo()
        color = color_profesional(self.conn, profesional, periodo)
        try:
            texto = self._texto_para_boton(profesional, color, periodo)
        except ValueError as error:
            texto = str(error)
        self.texto_mensaje.setPlainText(texto)
        QGuiApplication.clipboard().setText(texto)
        self.actualizar()

    def _texto_para_boton(self, profesional: sqlite3.Row, color: str | None, periodo: str) -> str:
        """DC-03 "Resumen de asignaciones", botón "Generar texto". Celeste
        dispara una transición de estado (a azul); marrón/gris de
        categoría X también, en los dos sentidos (ver más abajo).

        Consultorio y unidad van siempre (los checks "Incluir..." son de
        las pantallas de oferta/búsqueda, no de este mensaje); el
        edificio se agrega solo o no según la regla del edificio
        (`mensaje_detalle_reserva_aislada` ya la aplica sola con el
        default `incluir_edificio=True`, no hace falta pasarlo)."""
        id_profesional = profesional["IdProfesional"]
        categoria = profesional["CategoriaProfesional"]

        if categoria == "A":
            texto = mensaje_detalle_reserva_aislada(
                self.conn, id_profesional=id_profesional, periodo=periodo,
                combinar_misma_unidad=self.check_combinar_misma_unidad.isChecked(),
                combinar_distintas_unidades=self.check_combinar_distintas_unidades.isChecked(),
            )
            marcar_mensaje_aislada_generado(self.conn, id_profesional, periodo)
            return texto

        if categoria == "X":
            # Tanto desde marrón (primera vez, o vuelta a aparecer tras
            # los días del parámetro) como desde gris (reenvío manual):
            # siempre reescribe el mismo mensaje y reinicia la cuenta de
            # días — pedido de la clienta solo cubre el caso marrón, pero
            # volver a enviar desde gris con el mismo criterio es
            # consistente y no tiene ningún caso de uso distinto.
            texto = mensaje_recordatorio_deuda_profesional_x(self.conn, id_profesional)
            marcar_recordatorio_deuda_x_generado(self.conn, id_profesional, fecha_actual(self.conn))
            return texto

        # Violeta tiene su propio mensaje ("plazo extendido acordado hasta
        # el día...", pedido explícito de la clienta a raíz del caso
        # testigo R26 Amato) — antes compartía el mismo texto que verde/
        # amarillo/gris (`mensaje_envio_liquidacion`), que no tenía ningún
        # sentido para un profesional cuya liquidación todavía se está
        # RETENIENDO, no enviando.
        if color == "violeta":
            return mensaje_plazo_extendido(self.conn, id_profesional, periodo)
        if color == "bordo":
            texto = mensaje_recordatorio_fin_de_mes(self.conn, id_profesional, periodo)
            marcar_recordatorio_mensajeria_generado(self.conn, id_profesional, periodo)
            return texto
        if color == "gris" and recordatorio_mensajeria_ya_generado(self.conn, id_profesional, periodo):
            # Reenvío manual de un gris que ya pasó por bordó este período:
            # sigue siendo el mensaje de recordatorio de fin de mes (con los
            # saldos vigentes al momento del reenvío), no el de envío de
            # liquidación que usa el resto de los grises.
            return mensaje_recordatorio_fin_de_mes(self.conn, id_profesional, periodo)
        # Pedido explícito de la clienta: naranja y rojo pasan a compartir
        # el mismo texto que verde/amarillo/gris — antes usaban
        # `mensaje_situacion_1`/`mensaje_situacion_5` (DC-02 §5, un texto
        # más largo explicando la retención del saldo), que ya no se
        # llaman desde ningún lado de este archivo.
        # Marrón de R (plazo extendido ya resuelto, sin enviar) comparte
        # el mismo mensaje que verde/amarillo — pedido explícito de la
        # clienta ("cuando se pasa a marrón el mensaje es el mismo que
        # los verdes y los amarillos"). No hace ninguna transición de
        # estado propia al generarlo (a diferencia de celeste/bordó/
        # marrón de X): queda marrón hasta que se tilde "Enviada", igual
        # que cualquier otro color pendiente de envío.
        if color in ("verde", "amarillo", "naranja", "rojo", "marron", "gris"):
            return mensaje_envio_liquidacion(self.conn, id_profesional, periodo)
        return ""

    # ------------------------------------------------------------------- varios

    def _copiar_mensaje(self) -> None:
        QGuiApplication.clipboard().setText(self.texto_mensaje.toPlainText())

    def _mostrar_mensaje_grupal(self) -> None:
        texto = mensaje_grupal(self.conn, self._periodo())
        self.texto_mensaje.setPlainText(texto)
        QGuiApplication.clipboard().setText(texto)
        self.tabla.clearSelection()
