"""Pagos y planes de pago (secciones 3.6 y 3.23, DC-09 §3 y §8): registrar
pagos y administrar planes de pago reusando app.negocio.pagos, para que
los descuentos de saldo (SaldoCuentaActual/SaldoCuentaAnterior según el
período imputado) y la generación de cuotas se calculen siempre igual que
por código.

Es F21 (confirmado — ya referenciado así en AUDITORIA_DC01-DC10.md y en
la revisión de Novedades).

Reordenamiento de formularios (Excel de la clienta): la solapa
"Registrar pago" se renombra "Registrar pagos" — la pantalla en sí sigue
siendo la misma, sin ningún otro cambio estructural."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from PySide6.QtCore import QDateTime, QLocale, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QGuiApplication, QValidator
from PySide6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.gui.dialogos import confirmar_datos_antes_de_crear, confirmar_si_periodo_imputado_es_anterior, preguntar_si_no
from app.gui.estilos import COLOR_ROJO
from app.gui.pantallas.reservas import _opciones_profesional, _texto_profesional
from app.gui.widgets.eliminar_tecla import instalar_eliminar_con_tecla
from app.gui.widgets.foco import excluir_tabla_del_tab
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.items_tabla import item_centrado, item_numero
from app.gui.widgets.orden_tabla import OrdenTabla, clave_orden_codigo
from app.gui.widgets.resumen_saldo import TEXTO_SIN_PROFESIONAL, item_monto, partes_resumen, saldo_actual_mostrado
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional
from app.gui.widgets.spin_monto import SpinMontoSimple
from app.negocio.dias import fecha_a_dia_semana, periodo_actual, periodo_anterior
from app.negocio.formato import formatear_moneda, parsear_moneda, periodo_mm_aaaa
from app.negocio.liquidaciones import regenerar_si_corresponde
from app.negocio.listas_editables import valores_lista
from app.negocio.mensajes import mensaje_agradecimiento_transferencia, mensaje_detalle_reserva_aislada
from app.negocio.validaciones import FORMATO_PERIODO, es_periodo_valido
from app.negocio.pagos import (
    abrir_tanda_sobres,
    cancelar_plan,
    cerrar_tanda_sobres,
    crear_plan_pago,
    cuotas_pendientes_plan,
    cuotas_restantes_plan,
    deshacer_ultimo_pago,
    eliminar_pago,
    modificar_pago,
    plan_activo_de,
    refinanciar_plan,
    registrar_pago,
    resolver_profesional_para_cargo,
    subtotal_tanda_sobres,
    suspender_descuento_periodo,
    tanda_sobres_abierta,
    tanda_sobres_es_de_otro_dia,
)
from app.repositorio.registro import obtener_repositorio

_CATEGORIA_R = ("R",)
# Ronda de validaciones de categoría: "C" (contacto/prospecto, "nunca
# llegaron a pasar por el espacio") no puede tener NINGÚN movimiento —
# se excluye del combo que elige a quién registrarle un pago nuevo
# (antes `_CATEGORIAS_TODAS`, sin este descarte, se borra sin otro uso).
#
# "B" se sacó en una ronda posterior (confirmado por la clienta: "no
# reciben ningún cargo ni tienen que abonar nada, todo lo que se les
# carge queda bonificado") — `registrar_pago` ya lo bloquea a nivel de
# negocio (`resolver_profesional_para_cargo`), así que sacarlo también
# del combo evita que el operador llegue a chocar con ese error.
_CATEGORIAS_CON_PAGOS = ("R", "A", "E", "X")
_ANCHO_COMBO_PROFESIONAL = 220
_ANCHO_COL_PROFESIONAL = 180

# Pedido explícito de la clienta: "Monto"/"Saldo previo"/"Nuevo saldo"
# anchas para que entre un importe con este formato y esta cantidad de
# caracteres, sin cortarse ni sobrar — se mide con `QFontMetrics` sobre
# la fuente real de la tabla (mismo criterio que `reservas._ajustar_
# columnas`/`_PADDING_AJUSTE_MINIMO_AISLADAS`), no con `resizeColumnsTo
# Contents()` (que mide el contenido real, casi siempre más corto).
_TEXTO_MONTO_MAXIMO = "$ 0.000.000,00"
_PADDING_COLUMNA_MONTO = 10


def _linea_divisoria() -> QFrame:
    linea = QFrame()
    linea.setFrameShape(QFrame.Shape.HLine)
    linea.setFrameShadow(QFrame.Shadow.Sunken)
    return linea


def _titulo_campo(texto: str) -> QLabel:
    """Jerarquía 3 (subtituloCampo): mismo criterio que el resto de las
    pantallas para los títulos que van arriba de un selector."""
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("subtituloCampo")
    return etiqueta


def _fmt_fecha_hora_larga(iso: str | None) -> str:
    """"mar 10-08-2026 14:30:05hs" — día de la semana abreviado (las tres
    primeras letras de `DIAS_SEMANA`, no depende del locale del SO; antes
    iba con el nombre completo, "martes", la clienta pidió abreviarlo al
    revisar esta pantalla). A diferencia de otras pantallas, se muestran
    también los segundos: la clienta los usa para controlar el orden real
    en que apiló los sobres físicos cuando varios pagos quedan con la
    misma hora y minuto."""
    if not iso:
        return ""
    dt = datetime.fromisoformat(iso)
    dia = fecha_a_dia_semana(dt.date())[:3].lower()
    return f"{dia} {dt.day:02d}-{dt.month:02d}-{dt.year} {dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}hs"


class _SpinMonto(QDoubleSpinBox):
    """QDoubleSpinBox que se muestra como moneda ("$ 1.234,56", negativo
    con "-$ ..." y en rojo) en vez del formato con coma como separador de
    miles que arrastra Qt por defecto — internamente sigue siendo el
    mismo float con signo que espera `app.negocio.pagos.registrar_pago`
    (negativo resta de la cuenta del profesional, positivo suma).

    Select-all al enfocar (pedido de la clienta, "en todos los cuadros
    de texto similares del sistema"): al pinchar el campo, selecciona
    todo el contenido para poder escribir en limpio sin borrar a mano —
    mismo mecanismo (`QTimer.singleShot(0, ...)`) que ya usa el selector
    de profesional, necesario porque un `selectAll()` inmediato durante
    el propio evento de foco queda pisado por el reposicionamiento
    nativo del cursor que hace Qt justo después de un click."""

    def textFromValue(self, value: float) -> str:  # noqa: N802 (nombre impuesto por Qt)
        return formatear_moneda(value)

    def valueFromText(self, text: str) -> float:  # noqa: N802
        return parsear_moneda(text)

    def validate(self, text: str, pos: int):  # noqa: N802
        return (QValidator.State.Acceptable, text, pos)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)


class _SpinMontoAbsoluto(_SpinMonto):
    """Pedido explícito de la clienta, acotado a la solapa "Registrar
    pagos" (`_PanelRegistrarPago`): no importa si el operador tipea el
    monto en negativo o en positivo, el cuadro queda cargado siempre en
    positivo (valor absoluto) — la resta a la cuenta del profesional se
    sigue aplicando como hasta ahora, poniendo el monto en negativo al
    registrar el pago (ver `_PanelRegistrarPago._registrar`/
    `_actualizar_saldos`); acá solo cambia lo que queda cargado en el
    campo en sí. Ningún otro cuadro de Monto del sistema (este mismo
    "Modificar pago", Cargos especiales, etc.) usa esta subclase."""

    def valueFromText(self, text: str) -> float:  # noqa: N802
        return abs(super().valueFromText(text))

    def setValue(self, val: float) -> None:  # noqa: N802
        """`valueFromText` alcanza para lo que tipea el operador (el
        único camino real), pero un `setValue(-n)` directo desde código
        (reinicio del formulario, u otro código que opere sobre el
        campo) no pasa por ahí — se corrige acá también para que CUALQUIER
        forma de cargar el campo respete el mismo "siempre absoluto"."""
        super().setValue(abs(val))


class _DialogoModificarPago(QDialog):
    """Pedido explícito de la clienta: "Modificar pago" pasa de reusar
    los campos del formulario de alta (que sigue siendo solo para
    "Registrar pago" nuevo) a un cuadro de diálogo propio, precargado
    con los datos del registro elegido. Profesional y fecha de carga no
    se tocan acá — `modificar_pago` nunca los cambia — los únicos
    campos editables son los mismos cuatro que ya admitía esa función
    (Período imputado/Monto/Medio de pago/Cuenta receptora)."""

    def __init__(
        self, conn: sqlite3.Connection, registro: sqlite3.Row, profesional: sqlite3.Row | None, parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Modificar pago")
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(f"Profesional: {_texto_profesional(profesional) if profesional else '?'}"))
        layout.addWidget(QLabel(f"Fecha de carga: {_fmt_fecha_hora_larga(registro['FechaHoraCarga'])}"))

        layout.addWidget(QLabel("Período imputado"))
        self.campo_periodo = QLineEdit(registro["PeriodoImputado"] or "")
        self.campo_periodo.setPlaceholderText("aaaa-mm")
        layout.addWidget(self.campo_periodo)

        layout.addWidget(QLabel("Monto"))
        self.spin_monto = _SpinMonto()
        self.spin_monto.setRange(-100_000_000, 100_000_000)
        self.spin_monto.setDecimals(2)
        self.spin_monto.setValue(registro["Monto"])
        layout.addWidget(self.spin_monto)

        layout.addWidget(QLabel("Medio de pago"))
        self.combo_medio_pago = QComboBox()
        self.combo_medio_pago.setEditable(True)
        for valor in valores_lista(conn, "MedioPago"):
            self.combo_medio_pago.addItem(valor)
        self.combo_medio_pago.setCurrentText(registro["MedioPago"] or "")
        self.combo_medio_pago.currentTextChanged.connect(self._actualizar_cuenta_receptora)
        layout.addWidget(self.combo_medio_pago)

        layout.addWidget(QLabel("Cuenta receptora"))
        self.combo_cuenta_receptora = QComboBox()
        self.combo_cuenta_receptora.setEditable(True)
        for valor in valores_lista(conn, "CuentaReceptora"):
            self.combo_cuenta_receptora.addItem(valor)
        self.combo_cuenta_receptora.setCurrentText(registro["CuentaReceptora"] or "")
        layout.addWidget(self.combo_cuenta_receptora)
        self._actualizar_cuenta_receptora()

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
            [self.campo_periodo, self.spin_monto, self.combo_medio_pago, self.combo_cuenta_receptora,
             boton_guardar, boton_cancelar],
            parent=self,
        )
        self.campo_periodo.setFocus()

    def _es_transferencia(self) -> bool:
        return "transferencia" in self.combo_medio_pago.currentText().lower()

    def _actualizar_cuenta_receptora(self, *_args) -> None:
        self.combo_cuenta_receptora.setEnabled(self._es_transferencia())

    def _confirmar(self) -> None:
        periodo_imputado = self.campo_periodo.text().strip()
        monto = self.spin_monto.value()
        medio_pago = self.combo_medio_pago.currentText().strip()
        if not periodo_imputado or monto == 0 or not medio_pago:
            QMessageBox.warning(self, "Modificar pago", "Completá período, monto y medio de pago.")
            return
        if not es_periodo_valido(periodo_imputado):
            QMessageBox.warning(
                self, "Modificar pago", f"El período imputado no tiene el formato esperado ({FORMATO_PERIODO})."
            )
            return
        if self._es_transferencia() and not self.combo_cuenta_receptora.currentText().strip():
            QMessageBox.warning(self, "Modificar pago", "Elegí una cuenta receptora para la transferencia.")
            return
        self.periodo_imputado = periodo_imputado
        self.monto = monto
        self.medio_pago = medio_pago
        self.cuenta_receptora = (
            self.combo_cuenta_receptora.currentText().strip() if self._es_transferencia() else None
        )
        self.accept()


class PantallaPagos(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Pagos")
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        pestanas = QTabWidget()
        self.panel_pagos = _PanelRegistrarPago(conn)
        self.panel_planes = _PanelPlanesPago(conn)
        self.panel_estado_cuenta = _PanelEstadoCuentaPagos(conn)
        pestanas.addTab(self.panel_pagos, "Registrar pagos")
        pestanas.addTab(self.panel_planes, "Planes de pago")
        pestanas.addTab(self.panel_estado_cuenta, "Estado de cuenta")
        layout.addWidget(pestanas, stretch=1)

    def actualizar(self) -> None:
        self.panel_pagos.actualizar()
        self.panel_planes.actualizar()
        self.panel_estado_cuenta.actualizar()


class _PanelRegistrarPago(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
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
        el mismo `_resetear_formulario()` que ya corre después de
        Registrar/Modificar/Eliminar/Deshacer (resetea el filtro de
        Profesional —el mismo combo que la tabla lee para acotarse—,
        Período y Monto) más el orden de la tabla y un refresco."""
        self._orden.reiniciar()
        self._cargar_combo_profesional()
        self._resetear_formulario()
        self.actualizar()

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta: un profesional recién
        creado no aparecía acá hasta reiniciar TODO el sistema —
        `combo_profesional` se armaba una sola vez en `_armar_ui` y
        nunca se volvía a poblar. Se reconstruye desde cero cada vez
        que corresponde refrescarlo (`reiniciar()`, llamado desde
        `showEvent`)."""
        self.combo_profesional.blockSignals(True)
        self.combo_profesional.clear()
        self.combo_profesional.addItem("Todos los profesionales", None)
        for id_, etiqueta in _opciones_profesional(self.conn, _CATEGORIAS_CON_PAGOS):
            self.combo_profesional.addItem(etiqueta, id_)
        self.combo_profesional.blockSignals(False)

    def _armar_ui(self) -> None:
        layout = QHBoxLayout(self)
        splitter = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)

        self.combo_profesional = QComboBox()
        self.combo_profesional.setMinimumWidth(_ANCHO_COMBO_PROFESIONAL)
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._profesional_cambio)
        form.addWidget(QLabel("Profesional"))
        form.addWidget(self.combo_profesional)

        # Pedido explícito de la clienta: en vez de texto libre, alternar
        # con la flechita (↑/↓, comportamiento nativo de `QComboBox` al
        # tener el foco) entre período actual y anterior nomás — siempre
        # arranca en "actual". `_armar_combo_periodo` resuelve el texto
        # con el mes/año de cada uno para que quede claro cuál es cuál.
        self.combo_periodo = QComboBox()
        self._armar_combo_periodo()
        self.combo_periodo.currentIndexChanged.connect(self._actualizar_saldos)
        form.addWidget(QLabel("Período imputado"))
        form.addWidget(self.combo_periodo)

        self.spin_monto = _SpinMontoAbsoluto()
        self.spin_monto.setRange(0, 100_000_000)
        self.spin_monto.setDecimals(2)
        self.spin_monto.valueChanged.connect(self._actualizar_color_monto)
        self.spin_monto.valueChanged.connect(self._actualizar_saldos)
        form.addWidget(QLabel("Monto"))
        form.addWidget(self.spin_monto)

        self.combo_medio_pago = QComboBox()
        self.combo_medio_pago.setEditable(True)
        for valor in valores_lista(self.conn, "MedioPago"):
            self.combo_medio_pago.addItem(valor)
        if self.combo_medio_pago.findText("Sobre en buzón") >= 0:
            self.combo_medio_pago.setCurrentText("Sobre en buzón")
        self.combo_medio_pago.currentTextChanged.connect(self._actualizar_visibilidad_segun_medio_pago)
        form.addWidget(QLabel("Medio de pago"))
        form.addWidget(self.combo_medio_pago)

        self.combo_cuenta_receptora = QComboBox()
        self.combo_cuenta_receptora.setEditable(True)
        for valor in valores_lista(self.conn, "CuentaReceptora"):
            self.combo_cuenta_receptora.addItem(valor)
        form.addWidget(QLabel("Cuenta receptora"))
        form.addWidget(self.combo_cuenta_receptora)

        self.boton_registrar = QPushButton("Registrar pago")
        self.boton_registrar.setObjectName("botonPrimario")
        self.boton_registrar.clicked.connect(self._registrar)
        form.addWidget(self.boton_registrar)
        self.boton_modificar = QPushButton("Modificar pago")
        self.boton_modificar.setObjectName("botonSecundario")
        self.boton_modificar.clicked.connect(self._modificar)
        form.addWidget(self.boton_modificar)
        self.boton_eliminar = QPushButton("Eliminar pago")
        self.boton_eliminar.setObjectName("botonSecundario")
        self.boton_eliminar.clicked.connect(self._eliminar)
        form.addWidget(self.boton_eliminar)
        self.boton_deshacer = QPushButton("Deshacer último movimiento")
        self.boton_deshacer.setObjectName("botonSecundario")
        self.boton_deshacer.clicked.connect(self._deshacer_ultimo)
        form.addWidget(self.boton_deshacer)

        form.addWidget(_linea_divisoria())
        # Rediseño de saldos (pedido explícito de la clienta, ver
        # CLAUDE.md "Saldo actual"/"Saldo anterior"): la clienta pasa a
        # manejar/ver DOS saldos nada más, no tres — "Saldo anterior" es
        # lo que quedó del mes anterior (campo propio, SaldoCuentaAnterior),
        # "Saldo actual" es el resultado EN VIVO de la cuenta del
        # profesional (ya combinado: anterior + lo propio del período en
        # curso, ver `saldo_actual_mostrado`). La vieja etiqueta "Saldo
        # total" (que sumaba "Saldo período anterior"+"Saldo período
        # actual") queda eliminada — ese número es ahora directamente lo
        # que muestra "Saldo actual". "Nuevo saldo" se calcula sobre ESE
        # "Saldo actual" combinado más el movimiento que se está cargando
        # (ver `_actualizar_saldos`).
        self.etiqueta_saldo_anterior = QLabel()
        self.etiqueta_nuevo_saldo_anterior = QLabel()
        self.etiqueta_saldo_actual = QLabel()
        self.etiqueta_nuevo_saldo = QLabel()
        form.addWidget(self.etiqueta_saldo_anterior)
        form.addWidget(self.etiqueta_nuevo_saldo_anterior)
        form.addWidget(self.etiqueta_saldo_actual)
        form.addWidget(self.etiqueta_nuevo_saldo)

        form.addWidget(_linea_divisoria())
        form.addWidget(QLabel("Tanda de sobres"))
        self.etiqueta_estado_tanda = QLabel()
        self.etiqueta_total_tanda = QLabel()
        form.addWidget(self.etiqueta_estado_tanda)
        form.addWidget(self.etiqueta_total_tanda)
        fila_tanda = QHBoxLayout()
        boton_iniciar_tanda = QPushButton("Iniciar tanda")
        boton_iniciar_tanda.clicked.connect(self._iniciar_tanda)
        boton_cerrar_tanda = QPushButton("Cerrar tanda")
        boton_cerrar_tanda.clicked.connect(self._cerrar_tanda)
        fila_tanda.addWidget(boton_iniciar_tanda)
        fila_tanda.addWidget(boton_cerrar_tanda)
        form.addLayout(fila_tanda)

        form.addWidget(_linea_divisoria())
        self.campo_recogida_sobres = QDateTimeEdit()
        self.campo_recogida_sobres.setCalendarPopup(True)
        self.campo_recogida_sobres.setLocale(QLocale(QLocale.Language.Spanish))
        self.campo_recogida_sobres.setDisplayFormat("dddd dd-MM-yyyy HH:mm'hs'")
        form.addWidget(QLabel("Fecha y hora de recogida de sobres"))
        form.addWidget(self.campo_recogida_sobres)
        self._precargar_recogida_sobres()

        form.addStretch()
        splitter.addWidget(panel_form)

        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(10)
        # Pedido explícito de la clienta: "Saldo previo"/"Nuevo saldo"
        # pasan a ir justo después de "Monto" (antes de "Medio de
        # pago"/"Cuenta receptora", que siguen en el mismo orden relativo
        # entre sí) — ver `_clave_orden`/`actualizar` más abajo, que usan
        # estos mismos índices. Encabezados partidos en dos líneas
        # ("\n", mismo mecanismo que `estadisticas._COLUMNAS` — QHeaderView
        # ya agranda solo el alto de la fila y achica la columna al ancho
        # de la palabra más larga, sin que haga falta nada más) en
        # "Período imputado"/"Saldo previo"/"Nuevo saldo"/"Registro
        # modificado" para que esas columnas queden al ancho mínimo.
        self.tabla.setHorizontalHeaderLabels([
            "Fecha de carga", "Profesional", "Período\nimputado", "Monto", "Saldo\nprevio", "Nuevo\nsaldo",
            "Medio de pago", "Cuenta receptora", "Registro\nmodificado", "Es ajuste",
        ])
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.itemSelectionChanged.connect(self._actualizar_botones)
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        instalar_eliminar_con_tecla(self.tabla, self._eliminar)
        splitter.addWidget(self.tabla)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter)

        self._actualizar_visibilidad_segun_medio_pago()
        self._actualizar_color_monto()
        self._actualizar_saldos()
        self._actualizar_botones()
        self._foco = instalar_enter_avanza_foco([
            self.combo_profesional, self.combo_periodo, self.spin_monto, self.combo_medio_pago,
            self.combo_cuenta_receptora, self.boton_registrar, self.boton_modificar, self.boton_eliminar,
            self.boton_deshacer, boton_iniciar_tanda, boton_cerrar_tanda,
        ], parent=self)

    def _profesional_cambio(self) -> None:
        self._actualizar_saldos()
        self.actualizar()

    def _es_sobre(self) -> bool:
        return "sobre" in self.combo_medio_pago.currentText().lower()

    def _actualizar_visibilidad_segun_medio_pago(self, *_args) -> None:
        """Sección 3.6: CuentaReceptora solo se puede completar para
        transferencias — para cualquier otro medio queda deshabilitada
        (en gris) y sin nada seleccionado, y el Enter/Tab la saltea sola
        (la salteamos también programáticamente si tenía foco)."""
        es_transferencia = "transferencia" in self.combo_medio_pago.currentText().lower()
        tenia_foco = self.combo_cuenta_receptora.hasFocus() or (
            self.combo_cuenta_receptora.lineEdit() is not None and self.combo_cuenta_receptora.lineEdit().hasFocus()
        )
        self.combo_cuenta_receptora.setEnabled(es_transferencia)
        if not es_transferencia:
            self.combo_cuenta_receptora.setCurrentIndex(-1)
            if tenia_foco:
                self.campo_recogida_sobres.setFocus()

    def _actualizar_color_monto(self) -> None:
        self.spin_monto.setStyleSheet(f"color: {COLOR_ROJO};" if self.spin_monto.value() < 0 else "")

    def _fmt_saldo_label(self, prefijo: str, valor: float, *, pendiente_resaltado: bool = False) -> str:
        if pendiente_resaltado:
            return f'<b><span style="color:{COLOR_ROJO};">{prefijo}: {formatear_moneda(valor)}</span></b>'
        color = COLOR_ROJO if valor < 0 else "black"
        return f'{prefijo}: <span style="color:{color};">{formatear_moneda(valor)}</span>'

    def _actualizar_saldos(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            self.etiqueta_saldo_anterior.setText("Saldo anterior: —")
            self.etiqueta_nuevo_saldo_anterior.setText("Nuevo saldo anterior: —")
            self.etiqueta_saldo_actual.setText("Saldo actual: —")
            self.etiqueta_nuevo_saldo.setText("Nuevo saldo: —")
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        saldo_anterior = (profesional["SaldoCuentaAnterior"] or 0.0) if profesional else 0.0
        # "Saldo actual" ya viene combinado (anterior + lo propio del
        # período en curso, ver `saldo_actual_mostrado`) — es el "Saldo
        # previo" que va a quedar guardado en la fila de HistorialPagos
        # si se registra el movimiento. "Nuevo saldo" se arma sumándole
        # el monto que se está por cargar, sin ninguna etiqueta "Saldo
        # total" intermedia (pedido explícito de la clienta: dos saldos
        # nada más, el de antes y el de después del movimiento).
        saldo_actual = saldo_actual_mostrado(self.conn, profesional) if profesional else 0.0
        # `self.spin_monto` ahora solo admite valor absoluto (pedido de la
        # clienta, ver `_SpinMontoAbsoluto`) — el monto real que impacta en
        # la cuenta sigue siendo negativo, como hasta ahora.
        nuevo_saldo = saldo_actual - self.spin_monto.value()
        # Pedido explícito de la clienta: "Nuevo saldo anterior" recalcula
        # EN VIVO lo que quedaría en `SaldoCuentaAnterior` si este pago se
        # imputa al período anterior (único caso en que ese campo se
        # toca — imputado al actual, el campo queda sin cambios, mismo
        # criterio que `_aplicar_pago`/`_campo_saldo`, negocio). Si el
        # saldo anterior está pendiente (positivo, "debe") la etiqueta
        # "Saldo anterior" resalta en negrita/rojo — salvo que ESTE pago,
        # imputado al período anterior, ya lo cancele del todo (quede en
        # cero o a favor), en cuyo caso vuelve al formato normal.
        periodo_imputado = self.combo_periodo.currentData()
        imputa_a_anterior = bool(periodo_imputado) and periodo_imputado < periodo_actual(self.conn)
        nuevo_saldo_anterior = saldo_anterior - self.spin_monto.value() if imputa_a_anterior else saldo_anterior
        pendiente = saldo_anterior > 0 and not (imputa_a_anterior and nuevo_saldo_anterior <= 0)
        self.etiqueta_saldo_anterior.setText(
            self._fmt_saldo_label("Saldo anterior", saldo_anterior, pendiente_resaltado=pendiente)
        )
        self.etiqueta_nuevo_saldo_anterior.setText(self._fmt_saldo_label("Nuevo saldo anterior", nuevo_saldo_anterior))
        self.etiqueta_saldo_actual.setText(self._fmt_saldo_label("Saldo actual", saldo_actual))
        self.etiqueta_nuevo_saldo.setText(self._fmt_saldo_label("Nuevo saldo", nuevo_saldo))

    def _precargar_recogida_sobres(self) -> None:
        cfg = self.conn.execute(
            "SELECT FechaHoraRecogidaSobres FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()
        valor = cfg["FechaHoraRecogidaSobres"] if cfg else None
        dt = QDateTime.fromString(valor, Qt.DateFormat.ISODate) if valor else QDateTime()
        self.campo_recogida_sobres.setDateTime(dt if dt.isValid() else QDateTime.currentDateTime())

    def _actualizar_tanda(self) -> None:
        apertura = tanda_sobres_abierta(self.conn)
        if apertura is None:
            self.etiqueta_estado_tanda.setText("Sin tanda abierta")
            self.etiqueta_total_tanda.setText(f"Total tanda: {formatear_moneda(0)}")
            return
        self.etiqueta_estado_tanda.setText("Con tanda abierta")
        subtotal = subtotal_tanda_sobres(self.conn, apertura)
        self.etiqueta_total_tanda.setText(f"Total tanda: {formatear_moneda(subtotal)}")

    def _poner_item_monto(self, fila: int, col: int, valor: float | None) -> None:
        item = QTableWidgetItem(formatear_moneda(valor or 0.0))
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if (valor or 0.0) < 0:
            item.setForeground(QColor(COLOR_ROJO))
        self.tabla.setItem(fila, col, item)

    def actualizar(self) -> None:
        """Sin profesional elegido, muestra los pagos de todos; con uno
        elegido, se acota a los suyos. Orden por defecto: fecha y hora de
        carga, lo más nuevo arriba — IdPago ya es un orden total
        equivalente a FechaHoraCarga, así que alcanza con eso —
        overridable haciendo click en el título de una columna."""
        id_profesional_filtro = self.combo_profesional.currentData()
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        todos = obtener_repositorio(self.conn, "HistorialPagos").listar()
        if id_profesional_filtro is not None:
            registros = [r for r in todos if r["IdProfesional"] == id_profesional_filtro]
        else:
            registros = todos

        filas: list[tuple[sqlite3.Row, sqlite3.Row | None]] = [
            (r, repo_profesional.obtener(r["IdProfesional"])) for r in registros
        ]
        filas.sort(key=lambda t: -t[0]["IdPago"])
        if self._orden.columna is not None:
            filas.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        self._registros = [t[0] for t in filas]

        self.tabla.setRowCount(len(filas))
        for i, (r, profesional) in enumerate(filas):
            self.tabla.setItem(i, 0, QTableWidgetItem(_fmt_fecha_hora_larga(r["FechaHoraCarga"])))
            self.tabla.setItem(i, 1, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            self.tabla.setItem(i, 2, item_centrado(r["PeriodoImputado"] or ""))
            self._poner_item_monto(i, 3, r["Monto"])
            self._poner_item_monto(i, 4, r["SaldoAnterior"])
            self._poner_item_monto(i, 5, r["SaldoNuevo"])
            self.tabla.setItem(i, 6, QTableWidgetItem(r["MedioPago"] or ""))
            self.tabla.setItem(i, 7, QTableWidgetItem(r["CuentaReceptora"] or ""))
            self.tabla.setItem(i, 8, item_centrado("Sí" if r["RegistroModificado"] else "No"))
            self.tabla.setItem(i, 9, item_centrado("Sí" if r["EsAjuste"] else "No"))
        self.tabla.resizeColumnsToContents()
        self.tabla.setColumnWidth(1, max(self.tabla.columnWidth(1), _ANCHO_COL_PROFESIONAL))
        # Pedido explícito de la clienta: "Monto"/"Saldo previo"/"Nuevo
        # saldo" anchas justo para que entre "$ 0.000.000,00" — "Período
        # imputado"/"Registro modificado" no necesitan este paso: ya
        # quedan al mínimo solos, por el "\n" de sus encabezados (ver
        # `_armar_ui`).
        ancho_monto = QFontMetrics(self.tabla.font()).horizontalAdvance(_TEXTO_MONTO_MAXIMO) + _PADDING_COLUMNA_MONTO
        for columna in (3, 4, 5):
            self.tabla.setColumnWidth(columna, ancho_monto)
        self._actualizar_tanda()
        self._actualizar_saldos()
        self._actualizar_botones()

    @staticmethod
    def _clave_orden(columna: int):
        claves = {
            0: lambda t: t[0]["FechaHoraCarga"] or "",
            1: lambda t: clave_orden_codigo(_texto_profesional(t[1])) if t[1] else ("", -1, ""),
            2: lambda t: t[0]["PeriodoImputado"] or "",
            3: lambda t: t[0]["Monto"],
            4: lambda t: t[0]["SaldoAnterior"] or 0,
            5: lambda t: t[0]["SaldoNuevo"] or 0,
            6: lambda t: t[0]["MedioPago"] or "",
            7: lambda t: t[0]["CuentaReceptora"] or "",
            8: lambda t: bool(t[0]["RegistroModificado"]),
            9: lambda t: bool(t[0]["EsAjuste"]),
        }
        return claves[columna]

    def _armar_combo_periodo(self) -> None:
        """Dos opciones fijas nomás (pedido explícito de la clienta,
        nada de texto libre): período actual y anterior, siempre
        recalculados contra el período operativo de ahora mismo (puede
        haber cambiado si hubo un avance de mes de por medio) — "Período
        actual" queda seleccionado por defecto."""
        self.combo_periodo.clear()
        actual = periodo_actual(self.conn)
        anterior = periodo_anterior(actual)
        self.combo_periodo.addItem(f"Período actual ({periodo_mm_aaaa(actual)})", actual)
        self.combo_periodo.addItem(f"Período anterior ({periodo_mm_aaaa(anterior)})", anterior)
        self.combo_periodo.setCurrentIndex(0)

    def _resetear_formulario(self) -> None:
        self.combo_profesional.setCurrentIndex(0)
        self._armar_combo_periodo()
        self.spin_monto.setValue(0)
        if self.combo_medio_pago.findText("Sobre en buzón") >= 0:
            self.combo_medio_pago.setCurrentText("Sobre en buzón")
        self.combo_profesional.setFocus()

    def _registrar(self) -> None:
        id_profesional = self.combo_profesional.currentData()
        periodo_imputado = self.combo_periodo.currentData()
        # El cuadro solo admite valor absoluto (`_SpinMontoAbsoluto`) — el
        # monto que de verdad se registra sigue siendo negativo, resta de
        # la cuenta del profesional como hasta ahora.
        monto = -self.spin_monto.value()
        medio_pago = self.combo_medio_pago.currentText().strip()
        if id_profesional is None or monto == 0 or not medio_pago:
            QMessageBox.warning(self, "Registrar pago", "Completá profesional, período, monto y medio de pago.")
            return
        es_transferencia = "transferencia" in medio_pago.lower()
        if es_transferencia and not self.combo_cuenta_receptora.currentText().strip():
            QMessageBox.warning(self, "Registrar pago", "Elegí una cuenta receptora para la transferencia.")
            return
        if not confirmar_si_periodo_imputado_es_anterior(self, self.conn, periodo_imputado):
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        lineas = [
            f"Profesional: {_texto_profesional(profesional) if profesional else '?'}",
            f"Período imputado: {periodo_imputado}",
            f"Monto: {formatear_moneda(monto)}",
            f"Medio de pago: {medio_pago}",
        ]
        if es_transferencia:
            lineas.append(f"Cuenta receptora: {self.combo_cuenta_receptora.currentText().strip()}")
        if not confirmar_datos_antes_de_crear(self, "Registrar pago", lineas):
            return
        es_sobre = self._es_sobre()
        recogida_sobres = (
            self.campo_recogida_sobres.dateTime().toString(Qt.DateFormat.ISODate) if es_sobre else None
        )
        apertura_buzon = tanda_sobres_abierta(self.conn) if es_sobre else None
        try:
            _id_pago, cruza_tolerancia = registrar_pago(
                self.conn, id_profesional=id_profesional, monto=monto, medio_pago=medio_pago,
                cuenta_receptora=self.combo_cuenta_receptora.currentText().strip() if es_transferencia else None,
                periodo_imputado=periodo_imputado,
                fecha_hora_recogida_sobres=recogida_sobres, fecha_hora_apertura_buzon=apertura_buzon,
            )
        except ValueError as error:
            QMessageBox.warning(self, "Registrar pago", str(error))
            return
        if cruza_tolerancia:
            # `registrar_pago` ya redirigió internamente el saldo de un
            # E a su cabeza de equipo (`resolver_profesional_para_cargo`)
            # — hay que suspender el descuento sobre ESE mismo
            # profesional (el único cuyo `DescuentoSuspendidoPeriodo` lee
            # `calcular_liquidacion`), no sobre el E original.
            self._preguntar_restablecer_descuento(
                resolver_profesional_para_cargo(self.conn, id_profesional), periodo_imputado,
            )
        if periodo_imputado < periodo_actual(self.conn):
            # El pago corrige el saldo anterior, pero no se reabre la liquidación
            # ya emitida de ese período — lo que hay que regenerar y marcar como
            # no enviada es la liquidación del mes en curso, que es la que arrastra
            # ese saldo corregido.
            regenerar_si_corresponde(self.conn, id_profesional=id_profesional, periodo=periodo_actual(self.conn))
        if es_sobre and recogida_sobres:
            obtener_repositorio(self.conn, "Configuracion").actualizar(1, FechaHoraRecogidaSobres=recogida_sobres)
        self.conn.commit()
        self._actualizar_portapapeles_si_es_aislada(id_profesional)
        if es_transferencia:
            # Pedido explícito de la clienta: al procesar un pago por
            # transferencia a cualquier cuenta, dejar listo en el
            # portapapeles el agradecimiento al profesional — pisa a
            # propósito lo que haya dejado la línea de arriba (el
            # "Detalle reserva" de un A). Pedido posterior, acotado a
            # categoría A: en vez de que el agradecimiento pise del todo
            # el detalle, el portapapeles queda con los dos, el detalle
            # primero y el agradecimiento al final separados por una
            # línea en blanco — el resto de las categorías sigue
            # exactamente como antes (agradecimiento solo).
            agradecimiento = mensaje_agradecimiento_transferencia(self.conn, id_profesional)
            detalle_aislada = self._texto_detalle_aislada_o_none(id_profesional)
            texto_portapapeles = f"{detalle_aislada}\n\n{agradecimiento}" if detalle_aislada is not None else agradecimiento
            QGuiApplication.clipboard().setText(texto_portapapeles)
        self.actualizar()
        self._resetear_formulario()
        QMessageBox.information(self, "Registrar pago", "Pago registrado con éxito.")

    def _fila_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._registros[filas[0].row()]

    def _actualizar_botones(self) -> None:
        """Pedido explícito de la clienta: "Modificar pago"/"Eliminar
        pago" quedan deshabilitados (grises, e inalcanzables con el
        Tab — `_EnterAvanzaFoco` ya salta cualquier widget deshabilitado)
        hasta que haya una fila seleccionada en la tabla; "Deshacer
        último movimiento" solo necesita que exista al menos un
        movimiento, sin importar la selección."""
        hay_seleccion = self._fila_seleccionada() is not None
        self.boton_modificar.setEnabled(hay_seleccion)
        self.boton_eliminar.setEnabled(hay_seleccion)
        self.boton_deshacer.setEnabled(bool(self._registros))

    def _modificar(self) -> None:
        registro = self._fila_seleccionada()
        if registro is None:
            QMessageBox.warning(self, "Modificar pago", "Elegí una fila de la tabla para modificar.")
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(registro["IdProfesional"])
        dialogo = _DialogoModificarPago(self.conn, registro, profesional, parent=self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        periodo_viejo = registro["PeriodoImputado"]
        try:
            modificar_pago(
                self.conn, registro["IdPago"], monto=dialogo.monto, medio_pago=dialogo.medio_pago,
                cuenta_receptora=dialogo.cuenta_receptora, periodo_imputado=dialogo.periodo_imputado,
            )
        except ValueError as error:
            QMessageBox.warning(self, "Modificar pago", str(error))
            return
        # si el pago afectaba (o pasa a afectar) el saldo anterior, eso repercute
        # en la liquidación del mes en curso, que arrastra ese saldo — hay que
        # regenerarla y dejarla marcada como no enviada.
        self._regenerar_si_afecta_mes_anterior(registro["IdProfesional"], periodo_viejo)
        self._regenerar_si_afecta_mes_anterior(registro["IdProfesional"], dialogo.periodo_imputado)
        self.conn.commit()
        self._actualizar_portapapeles_si_es_aislada(registro["IdProfesional"])
        self.actualizar()
        self._resetear_formulario()
        QMessageBox.information(self, "Modificar pago", "Pago modificado con éxito.")

    def _regenerar_si_afecta_mes_anterior(self, id_profesional: int, periodo_imputado: str | None) -> None:
        """Mismo criterio que al registrar/modificar: si el pago que se
        acaba de eliminar (o deshacer) afectaba el saldo anterior, eso
        repercute en la liquidación del mes en curso, que arrastra ese
        saldo — hay que regenerarla y dejarla marcada como no enviada."""
        if periodo_imputado and periodo_imputado < periodo_actual(self.conn):
            regenerar_si_corresponde(self.conn, id_profesional=id_profesional, periodo=periodo_actual(self.conn))

    def _texto_detalle_aislada_o_none(self, id_profesional: int) -> str | None:
        """Texto de "Detalle reserva" del mes en curso para un profesional
        categoría A — `None` para cualquier otra categoría, o si
        `mensaje_detalle_reserva_aislada` no tiene nada que armar (sin
        bloques ni mes anterior/posterior con datos). Separado de
        `_actualizar_portapapeles_si_es_aislada` para que `_registrar`
        pueda combinarlo con el mensaje de agradecimiento de una
        transferencia sin recalcular la lógica de categoría/excepción
        dos veces."""
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        if profesional is None or profesional["CategoriaProfesional"] != "A":
            return None
        try:
            return mensaje_detalle_reserva_aislada(self.conn, id_profesional=id_profesional, periodo=periodo_actual(self.conn))
        except ValueError:
            return None

    def _actualizar_portapapeles_si_es_aislada(self, id_profesional: int) -> None:
        """Bug real reportado por la clienta: registrar/modificar/
        eliminar un pago (o deshacer el último movimiento) de un
        profesional categoría A no actualizaba el "Detalle reserva" del
        portapapeles — ese mensaje incluye la línea "Pagos registrados en
        mes en curso"/el saldo pendiente del mes anterior, así que
        cualquier movimiento de pago lo deja desactualizado. Mismo
        mecanismo que ya usa Reservas aisladas al confirmar/cancelar/
        modificar una reserva (`_copiar_mensaje_detalle`): regenera y
        copia sola, sin pedir nada aparte. `periodo_actual` (no el
        período imputado del pago) porque es el mismo mensaje que ya se
        viene copiando en el resto del sistema para este profesional."""
        texto = self._texto_detalle_aislada_o_none(id_profesional)
        if texto is not None:
            QGuiApplication.clipboard().setText(texto)

    def _eliminar(self) -> None:
        registro = self._fila_seleccionada()
        if registro is None:
            QMessageBox.warning(self, "Eliminar pago", "Elegí una fila de la tabla para eliminar.")
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(registro["IdProfesional"])
        periodo = registro["PeriodoImputado"] or "(sin período)"
        impacto_anterior = registro["ImpactoSaldoAnterior"] or 0.0
        impacto_actual = registro["ImpactoSaldoActual"] or 0.0
        if impacto_anterior and impacto_actual:
            # El pago se pasó del saldo del período al que se imputaba y cayó
            # en cascada sobre el otro (ver `_aplicar_pago_con_cascada`) — el
            # cartel tiene que avisar que la reversión toca los dos campos,
            # no solo el que eligió el operador al cargarlo.
            destino = "repartiéndolo entre el saldo del período anterior y el saldo actual"
        elif impacto_anterior:
            destino = "devolviéndolo al saldo del período anterior"
        else:
            destino = "devolviéndolo al saldo actual"
        respuesta = QMessageBox.question(
            self, "Eliminar pago",
            f"Esto afecta la cuenta de {_texto_profesional(profesional) if profesional else '?'}: revierte por "
            f"completo este pago de {formatear_moneda(registro['Monto'])} imputado al período {periodo}, "
            f"{destino} (de donde salió al cargarlo) y borra el registro. ¿Confirmás?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        try:
            eliminado = eliminar_pago(self.conn, registro["IdPago"])
        except ValueError as error:
            QMessageBox.warning(self, "Eliminar pago", str(error))
            return
        self._regenerar_si_afecta_mes_anterior(eliminado["IdProfesional"], eliminado["PeriodoImputado"])
        self.conn.commit()
        self._actualizar_portapapeles_si_es_aislada(eliminado["IdProfesional"])
        self.actualizar()
        self._resetear_formulario()
        QMessageBox.information(self, "Eliminar pago", "Pago eliminado con éxito.")

    def _deshacer_ultimo(self) -> None:
        if not self._registros:
            QMessageBox.warning(self, "Deshacer último movimiento", "No hay ningún movimiento para deshacer.")
            return
        respuesta = QMessageBox.question(
            self, "Deshacer último movimiento",
            "Esto revierte por completo el efecto del último movimiento registrado (le devuelve el saldo "
            "al profesional y borra el registro, sin importar quién sea). ¿Confirmás?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        try:
            deshecho = deshacer_ultimo_pago(self.conn)
        except ValueError as error:
            QMessageBox.warning(self, "Deshacer último movimiento", str(error))
            return
        self._regenerar_si_afecta_mes_anterior(deshecho["IdProfesional"], deshecho["PeriodoImputado"])
        self.conn.commit()
        self._actualizar_portapapeles_si_es_aislada(deshecho["IdProfesional"])
        self.actualizar()
        self._resetear_formulario()
        QMessageBox.information(self, "Deshacer último movimiento", "Último movimiento deshecho con éxito.")

    def _iniciar_tanda(self) -> None:
        if tanda_sobres_es_de_otro_dia(self.conn):
            respuesta = QMessageBox.question(
                self, "Tanda de sobres",
                "Hay una tanda abierta de otro día. ¿Querés mantenerla en vez de empezar una nueva?",
            )
            if respuesta == QMessageBox.StandardButton.Yes:
                return
        elif tanda_sobres_abierta(self.conn) is not None:
            QMessageBox.information(self, "Tanda de sobres", "Ya hay una tanda abierta hoy.")
            return
        abrir_tanda_sobres(self.conn)
        self.conn.commit()
        self._actualizar_tanda()

    def _cerrar_tanda(self) -> None:
        if tanda_sobres_abierta(self.conn) is None:
            return
        cerrar_tanda_sobres(self.conn)
        self.conn.commit()
        self._actualizar_tanda()

    def _preguntar_restablecer_descuento(self, id_profesional: int, periodo_imputado: str) -> None:
        """DC-06 §5.2: el saldo del mes anterior volvió a estar dentro de
        tolerancia con este pago — se pregunta si hay que restablecerle
        el descuento por cantidad de horas semanales reservadas para esa
        liquidación puntual. Pedido explícito de la clienta: el default
        queda en "Sí" (antes era "No", perder el descuento) — y los
        botones usan `preguntar_si_no` (texto "Sí"/"No" fijo) en vez de
        `QMessageBox.question` con los `StandardButton` de Qt, que
        seguía mostrándolos en inglés ("Yes") pese a la traducción
        oficial ya instalada (#140) — ver el docstring de
        `preguntar_si_no` (`app/gui/dialogos.py`)."""
        restablecer = preguntar_si_no(
            self, "Restablecer descuentos",
            f"El saldo del período {periodo_imputado} volvió a estar dentro de la tolerancia con este pago.\n\n"
            "¿Querés restablecerle el descuento por cantidad de horas semanales reservadas "
            "para esa liquidación?",
            default_si=True,
        )
        if not restablecer:
            suspender_descuento_periodo(self.conn, id_profesional=id_profesional, periodo=periodo_imputado)


class _DialogoRefinanciarPlan(QDialog):
    """Pedido explícito de la clienta: "Refinanciar plan seleccionado"
    pasa a operar sobre la fila elegida en la tabla (no sobre lo que
    tuviera cargado el combo de Profesional) y abre un cuadro de
    diálogo propio con los datos del plan nuevo — mismo criterio que
    "Modificar pago" en la otra solapa. El monto sugerido es el mismo
    cálculo de siempre ("saldo atrasado con las cuotas del plan a
    reemplazar sumadas"), movido acá desde `_profesional_cambio`."""

    def __init__(
        self, conn: sqlite3.Connection, plan: sqlite3.Row, profesional: sqlite3.Row | None, parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Refinanciar plan")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Profesional: {_texto_profesional(profesional) if profesional else '?'}"))
        layout.addWidget(QLabel(f"Plan activo desde {plan['MesAnoInicio']}"))

        layout.addWidget(QLabel("Monto a refinanciar"))
        self.spin_monto = SpinMontoSimple()
        self.spin_monto.setMaximum(100_000_000)
        saldo_anterior = (profesional["SaldoCuentaAnterior"] or 0.0) if profesional else 0.0
        sugerido = saldo_anterior + cuotas_pendientes_plan(conn, plan["IdPlan"])
        self.spin_monto.setValue(max(sugerido, 0.0))
        layout.addWidget(self.spin_monto)

        layout.addWidget(QLabel("Cantidad de cuotas"))
        self.spin_cuotas = QSpinBox()
        self.spin_cuotas.setRange(1, 60)
        self.spin_cuotas.setValue(3)
        layout.addWidget(self.spin_cuotas)

        layout.addWidget(QLabel("% Interés mensual"))
        self.spin_interes = QDoubleSpinBox()
        self.spin_interes.setRange(0, 100)
        layout.addWidget(self.spin_interes)

        fila_botones = QHBoxLayout()
        boton_guardar = QPushButton("Refinanciar")
        boton_guardar.setObjectName("botonPrimario")
        boton_guardar.clicked.connect(self._confirmar)
        boton_cancelar = QPushButton("Cancelar")
        boton_cancelar.setObjectName("botonSecundario")
        boton_cancelar.clicked.connect(self.reject)
        fila_botones.addWidget(boton_guardar)
        fila_botones.addWidget(boton_cancelar)
        layout.addLayout(fila_botones)

        self._foco = instalar_enter_avanza_foco(
            [self.spin_monto, self.spin_cuotas, self.spin_interes, boton_guardar, boton_cancelar], parent=self,
        )
        self.spin_monto.setFocus()

    def _confirmar(self) -> None:
        if self.spin_monto.value() <= 0:
            QMessageBox.warning(self, "Refinanciar plan", "El monto debe ser mayor a cero.")
            return
        self.monto = self.spin_monto.value()
        self.cantidad_cuotas = self.spin_cuotas.value()
        self.porcentaje_interes = self.spin_interes.value()
        self.accept()


class _PanelPlanesPago(QWidget):
    """F23 (confirmado con la clienta en la revisión uno por uno). Solo
    profesionales de Categoría R (DC-09 §3.6). Se arma,
    refinancia o cancela siempre a principio del mes en curso — por eso
    "Mes de inicio" es un dato visual, no un campo editable: no existe la
    posibilidad de programar una refinanciación a futuro."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._planes: list[tuple] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        """Mismo motivo que en la solapa "Registrar pagos": `setFocus()`
        durante la construcción no alcanza a "pegar"."""
        super().showEvent(event)
        self.reiniciar()

    def reiniciar(self) -> None:
        """Punto #1.4: vuelve la solapa al estado "recién entrada" —
        Profesional a "Seleccionar profesional…", cuotas/interés a su
        default, orden de la tabla reiniciado y foco en Profesional."""
        self._orden.reiniciar()
        self._cargar_combo_profesional()
        self.combo_profesional.setCurrentIndex(0)
        self.spin_cuotas.setValue(3)
        self.spin_interes.setValue(0)
        self._profesional_cambio()
        self.combo_profesional.setFocus()

    def _cargar_combo_profesional(self) -> None:
        """Bug real reportado por la clienta — ver `_PanelRegistrarPago.
        _cargar_combo_profesional`, mismo motivo y mecanismo."""
        self.combo_profesional.blockSignals(True)
        self.combo_profesional.clear()
        self.combo_profesional.addItem("Seleccionar profesional…", None)
        for id_, etiqueta in _opciones_profesional(self.conn, _CATEGORIA_R):
            self.combo_profesional.addItem(etiqueta, id_)
        self.combo_profesional.blockSignals(False)

    def _armar_ui(self) -> None:
        layout = QHBoxLayout(self)
        splitter = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        self.combo_profesional = QComboBox()
        self.combo_profesional.setMinimumWidth(_ANCHO_COMBO_PROFESIONAL)
        self._cargar_combo_profesional()
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._profesional_cambio)
        form.addWidget(QLabel("Profesional"))
        form.addWidget(self.combo_profesional)

        self.campo_mes_inicio = QLineEdit(periodo_actual(self.conn))
        self.campo_mes_inicio.setReadOnly(True)
        self.campo_mes_inicio.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        form.addWidget(QLabel("Mes de inicio"))
        form.addWidget(self.campo_mes_inicio)

        self.spin_monto = SpinMontoSimple()
        self.spin_monto.setMaximum(100_000_000)
        form.addWidget(QLabel("Monto a refinanciar"))
        form.addWidget(self.spin_monto)

        self.spin_cuotas = QSpinBox()
        self.spin_cuotas.setRange(1, 60)
        self.spin_cuotas.setValue(3)
        form.addWidget(QLabel("Cantidad de cuotas"))
        form.addWidget(self.spin_cuotas)

        self.spin_interes = QDoubleSpinBox()
        self.spin_interes.setRange(0, 100)
        form.addWidget(QLabel("% Interés mensual"))
        form.addWidget(self.spin_interes)

        self.boton_guardar = QPushButton("Guardar nuevo plan de pagos")
        self.boton_guardar.setObjectName("botonPrimario")
        self.boton_guardar.clicked.connect(self._guardar)
        self.boton_guardar.setEnabled(False)
        form.addWidget(self.boton_guardar)

        self.boton_refinanciar = QPushButton("Refinanciar plan seleccionado")
        self.boton_refinanciar.setObjectName("botonSecundario")
        self.boton_refinanciar.clicked.connect(self._refinanciar)
        self.boton_refinanciar.setEnabled(False)
        form.addWidget(self.boton_refinanciar)

        self.boton_cancelar = QPushButton("Cancelar plan seleccionado")
        self.boton_cancelar.setObjectName("botonSecundario")
        self.boton_cancelar.clicked.connect(self._cancelar)
        self.boton_cancelar.setEnabled(False)
        form.addWidget(self.boton_cancelar)
        form.addStretch()
        splitter.addWidget(panel_form)

        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(9)
        self.tabla.setHorizontalHeaderLabels(
            ["Profesional", "Inicio", "Monto refinanciado", "Cuotas del plan", "Interés mensual",
             "Importe por cuota", "Cuotas restantes", "Saldo restante", "Estado"]
        )
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.itemSelectionChanged.connect(self._actualizar_botones_fila)
        # Pedido explícito de la clienta: "dale mas ancho a Profesional
        # para aprovechar el ancho de la pantalla" — mismo criterio que
        # "Profesional" en Emisión de archivos/"Archivo" en Estado de
        # cuenta de Liquidaciones.
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._orden = OrdenTabla(self.tabla, self.actualizar)
        instalar_eliminar_con_tecla(self.tabla, self._cancelar)
        splitter.addWidget(self.tabla)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter)

        self._foco = instalar_enter_avanza_foco(
            [self.combo_profesional, self.spin_monto, self.spin_cuotas, self.spin_interes,
             self.boton_guardar, self.boton_refinanciar, self.boton_cancelar],
            parent=self,
        )

    def _fila_seleccionada_plan(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._planes[filas[0].row()][-1]

    def _actualizar_botones_fila(self) -> None:
        """Pedido explícito de la clienta: "Refinanciar plan seleccionado"/
        "Cancelar plan seleccionado" se habilitan al elegir una fila en
        la tabla (no al elegir un profesional en el combo de arriba) —
        solo si el plan de esa fila sigue Activo, los ya Cancelados/
        Finalizados no admiten ninguna de las dos acciones."""
        plan = self._fila_seleccionada_plan()
        activo = plan is not None and plan["Estado"] == "Activo"
        self.boton_refinanciar.setEnabled(activo)
        self.boton_cancelar.setEnabled(activo)

    def _profesional_cambio(self) -> None:
        """El monto a refinanciar de un plan NUEVO se sugiere con el
        saldo atrasado del profesional elegido (editable igual) — la
        sugerencia "con las cuotas del plan a reemplazar sumadas" quedó
        a cargo de `_DialogoRefinanciarPlan`, que la calcula aparte para
        el plan de la fila elegida."""
        id_profesional = self.combo_profesional.currentData()
        plan_activo = plan_activo_de(self.conn, id_profesional) if id_profesional is not None else None
        self.boton_guardar.setEnabled(id_profesional is not None and plan_activo is None)
        if id_profesional is None:
            self.spin_monto.setValue(0)
            self.actualizar()
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        saldo_anterior = (profesional["SaldoCuentaAnterior"] or 0.0) if profesional else 0.0
        self.spin_monto.setValue(max(saldo_anterior, 0.0))
        self.actualizar()

    def actualizar(self) -> None:
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        id_profesional_filtro = self.combo_profesional.currentData()
        planes = obtener_repositorio(self.conn, "PlanPago").listar()
        if id_profesional_filtro is not None:
            planes = [p for p in planes if p["IdProfesional"] == id_profesional_filtro]

        filas = []
        for p in planes:
            cuotas_restantes, saldo_restante = cuotas_restantes_plan(self.conn, p["IdPlan"])
            filas.append((
                repo_profesional.obtener(p["IdProfesional"]), p["MesAnoInicio"], p["MontoRefinanciado"],
                p["CantidadCuotas"], p["PorcentajeInteresMensual"], p["ImportePorCuota"], cuotas_restantes,
                saldo_restante, p["Estado"], p,
            ))
        filas.sort(key=lambda t: (_texto_profesional(t[0]) if t[0] else "", t[1]))
        if self._orden.columna is not None:
            filas.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        self._planes = filas

        self.tabla.setRowCount(len(filas))
        for i, (profesional, inicio, monto, cuotas, interes, importe, cuotas_restantes, saldo_restante, estado,
                 _dato) in enumerate(filas):
            self.tabla.setItem(i, 0, QTableWidgetItem(_texto_profesional(profesional) if profesional else "?"))
            self.tabla.setItem(i, 1, QTableWidgetItem(inicio))
            self.tabla.setItem(i, 2, item_numero(formatear_moneda(monto)))
            self.tabla.setItem(i, 3, item_numero(str(cuotas)))
            self.tabla.setItem(i, 4, item_numero(f"{interes or 0.0:.1f}%"))
            self.tabla.setItem(i, 5, item_numero(formatear_moneda(importe) if importe is not None else ""))
            self.tabla.setItem(i, 6, item_numero(str(cuotas_restantes)))
            self.tabla.setItem(i, 7, item_numero(formatear_moneda(saldo_restante)))
            self.tabla.setItem(i, 8, QTableWidgetItem(estado))
        self.tabla.resizeColumnsToContents()
        self._actualizar_botones_fila()

    @staticmethod
    def _clave_orden(columna: int):
        claves = {
            0: lambda t: clave_orden_codigo(_texto_profesional(t[0])) if t[0] else ("", -1, ""),
            1: lambda t: t[1],
            2: lambda t: t[2],
            3: lambda t: t[3],
            4: lambda t: t[4] or 0.0,
            5: lambda t: t[5] if t[5] is not None else -1,
            6: lambda t: t[6],
            7: lambda t: t[7],
            8: lambda t: t[8],
        }
        return claves[columna]

    def _guardar(self) -> None:
        """Bloqueado desde `_profesional_cambio` si el profesional elegido
        ya tiene un plan activo — acá solo queda validar lo que falta."""
        id_profesional = self.combo_profesional.currentData()
        if id_profesional is None:
            QMessageBox.warning(self, "Guardar plan de pagos", "Elegí un profesional.")
            return
        monto = self.spin_monto.value()
        if monto <= 0:
            QMessageBox.warning(self, "Guardar plan de pagos", "El monto debe ser mayor a cero.")
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        lineas = [
            f"Profesional: {_texto_profesional(profesional) if profesional else '?'}",
            f"Monto a refinanciar: {formatear_moneda(monto)}",
            f"Cantidad de cuotas: {self.spin_cuotas.value()}",
            f"% Interés mensual: {self.spin_interes.value():.1f}%",
        ]
        if not confirmar_datos_antes_de_crear(self, "Guardar plan de pagos", lineas):
            return
        try:
            crear_plan_pago(
                self.conn, id_profesional=id_profesional, monto_refinanciado=monto,
                cantidad_cuotas=self.spin_cuotas.value(), porcentaje_interes_mensual=self.spin_interes.value(),
            )
        except ValueError as error:
            QMessageBox.warning(self, "Guardar plan de pagos", str(error))
            return
        regenerar_si_corresponde(self.conn, id_profesional=id_profesional, periodo=periodo_actual(self.conn))
        self.conn.commit()
        self.actualizar()
        self._profesional_cambio()
        self.combo_profesional.setFocus()
        QMessageBox.information(self, "Guardar plan de pagos", "Plan de pagos creado con éxito.")

    def _refinanciar(self) -> None:
        """Pedido explícito de la clienta: opera sobre el plan de la fila
        elegida en la tabla (`_actualizar_botones_fila` ya lo exige
        Activo para habilitar este botón) y abre
        `_DialogoRefinanciarPlan` en vez de leer los campos sueltos de
        la columna izquierda, que ahora son exclusivos de "Guardar
        nuevo plan de pagos"."""
        plan = self._fila_seleccionada_plan()
        if plan is None or plan["Estado"] != "Activo":
            QMessageBox.warning(self, "Refinanciar plan", "Elegí, en la tabla, un plan activo para refinanciar.")
            return
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(plan["IdProfesional"])
        dialogo = _DialogoRefinanciarPlan(self.conn, plan, profesional, parent=self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            refinanciar_plan(
                self.conn, id_profesional=plan["IdProfesional"], monto_a_refinanciar=dialogo.monto,
                cantidad_cuotas=dialogo.cantidad_cuotas, porcentaje_interes_mensual=dialogo.porcentaje_interes,
            )
        except ValueError as error:
            QMessageBox.warning(self, "Refinanciar plan", str(error))
            return
        regenerar_si_corresponde(self.conn, id_profesional=plan["IdProfesional"], periodo=periodo_actual(self.conn))
        self.conn.commit()
        self.actualizar()
        self._profesional_cambio()
        QMessageBox.information(self, "Refinanciar plan", "Plan refinanciado con éxito.")

    def _cancelar(self) -> None:
        """Pedido explícito de la clienta: opera sobre el plan de la fila
        elegida en la tabla y abre un cartel de confirmación explicando
        el impacto (las cuotas pendientes vuelven a ser saldo atrasado)
        antes de cancelarlo — antes no pedía ninguna confirmación."""
        plan = self._fila_seleccionada_plan()
        if plan is None or plan["Estado"] != "Activo":
            QMessageBox.warning(self, "Cancelar plan", "Elegí, en la tabla, un plan activo para cancelar.")
            return
        pendientes = cuotas_pendientes_plan(self.conn, plan["IdPlan"])
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(plan["IdProfesional"])
        respuesta = QMessageBox.question(
            self, "Cancelar plan",
            f"Esto cancela el plan de {_texto_profesional(profesional) if profesional else '?'}: las cuotas que "
            f"todavía quedaban sin abonar ({formatear_moneda(pendientes)}) vuelven a sumarse como saldo "
            "atrasado. ¿Confirmás?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        try:
            cancelar_plan(self.conn, plan["IdPlan"])
        except ValueError as error:
            QMessageBox.warning(self, "Cancelar plan", str(error))
            return
        regenerar_si_corresponde(
            self.conn, id_profesional=plan["IdProfesional"], periodo=periodo_actual(self.conn)
        )
        self.conn.commit()
        self.actualizar()
        self._profesional_cambio()
        QMessageBox.information(self, "Cancelar plan", "Plan cancelado con éxito.")


class _PanelEstadoCuentaPagos(QWidget):
    """Antes vivía en la pantalla separada "Estado de cuenta" (F25),
    suprimida — mismos campos y formatos que Registrar pago, sin la
    columna Profesional (ya fija en el selector de arriba)."""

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
        Liquidaciones/Cargos especiales) — alcanza con refrescar (mismo
        motivo que `showEvent`) y devolver el foco."""
        self.actualizar()
        self.combo_profesional.setFocus()

    def _armar_ui(self) -> None:
        layout = QHBoxLayout(self)
        splitter = QSplitter()

        panel_form = QWidget()
        form = QVBoxLayout(panel_form)
        form.addWidget(_titulo_campo("Profesional"))
        self.combo_profesional = QComboBox()
        self.combo_profesional.setFixedWidth(_ANCHO_COMBO_PROFESIONAL)
        habilitar_busqueda_profesional(self.combo_profesional)
        self.combo_profesional.currentIndexChanged.connect(self._actualizar_datos)
        form.addWidget(self.combo_profesional)

        form.addWidget(_linea_divisoria())

        # Cada dato de `partes_resumen` en su propia línea (Saldo actual /
        # Saldo anterior / Pagos imputados al mes actual / al mes anterior)
        # en vez de todo corrido en un único renglón — mismo criterio que
        # Cargos especiales.
        self.etiquetas_resumen = [QLabel() for _ in range(4)]
        for etiqueta in self.etiquetas_resumen:
            form.addWidget(etiqueta)

        form.addStretch()
        splitter.addWidget(panel_form)

        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(9)
        self.tabla.setHorizontalHeaderLabels([
            "Fecha de carga", "Período imputado", "Monto", "Medio de pago", "Cuenta receptora",
            "Saldo previo", "Nuevo saldo", "Registro modificado", "Es ajuste",
        ])
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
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
        partes = partes_resumen(self.conn, id_profesional, entidad_imputado="HistorialPagos", etiqueta_imputado="Pagos")
        for etiqueta, parte in zip(self.etiquetas_resumen, partes):
            etiqueta.setText(parte)
        registros = sorted(
            obtener_repositorio(self.conn, "HistorialPagos").listar(IdProfesional=id_profesional),
            key=lambda r: -r["IdPago"],
        )
        self.tabla.setRowCount(len(registros))
        for i, r in enumerate(registros):
            self.tabla.setItem(i, 0, QTableWidgetItem(_fmt_fecha_hora_larga(r["FechaHoraCarga"])))
            self.tabla.setItem(i, 1, QTableWidgetItem(r["PeriodoImputado"] or ""))
            self.tabla.setItem(i, 2, item_monto(r["Monto"]))
            self.tabla.setItem(i, 3, QTableWidgetItem(r["MedioPago"] or ""))
            self.tabla.setItem(i, 4, QTableWidgetItem(r["CuentaReceptora"] or ""))
            self.tabla.setItem(i, 5, item_monto(r["SaldoAnterior"]))
            self.tabla.setItem(i, 6, item_monto(r["SaldoNuevo"]))
            self.tabla.setItem(i, 7, QTableWidgetItem("Sí" if r["RegistroModificado"] else "No"))
            self.tabla.setItem(i, 8, QTableWidgetItem("Sí" if r["EsAjuste"] else "No"))
        self.tabla.resizeColumnsToContents()
