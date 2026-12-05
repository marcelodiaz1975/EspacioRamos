"""Módulo extendido ME1 — "Facturación mensual" (sección 3 de este
archivo): formulario nuevo dentro de "Módulo personal y familiar", debajo
de "Control de pagos" (ver `gui_main.construir_secciones`). Pedido
explícito de la clienta — ver CLAUDE.md ("Facturación mensual") para la
cita completa y las decisiones de diseño (reuso de `PersonaFamilia`/
`CuentaReceptora`, las dos tablas nuevas, etc.)

Dos solapas:

- "Ingreso de datos" (`_PanelIngresoDatos`): carga manual de una
  transferencia ya identificada. El cuadro de búsqueda (mismo mecanismo
  `habilitar_busqueda_profesional`, reusado tal cual — es genérico, no
  depende de que las opciones sean profesionales) combina Profesional Y
  PersonaFamilia en un solo desplegable; elegir una opción solo PRECARGA
  Nombre/CUIT (y, para un Profesional, "Profesional del espacio" en
  Relación) — el registro que se crea queda en su propia tabla, sin
  ninguna referencia de vuelta. "Agregar nuevo a la base" da de alta una
  PersonaFamilia rápida (Nombre/CUIT/Condición fiscal) sin salir de esta
  pantalla, para el caso "CUIT que no está cargado todavía".

- "Listado por período" (`_PanelListadoPorPeriodo`): todo lo de
  `listar_facturacion` para el período elegido (actual/anterior,
  default actual) — la carga manual de arriba MÁS las instancias
  automáticas generadas solas para cualquier Profesional/PersonaFamilia
  con "Incluír en el listado de facturación" tildado. Filtrable también
  por Titular de cuenta receptora. Botones por fila: Facturado/Archivar
  (pide un motivo)/Deshacer (mismo criterio verde→gris que Control de
  pagos) y CUIT/Concepto (copian al portapapeles — Concepto solo
  existe en una fila automática)."""
from __future__ import annotations

import sqlite3

from PySide6.QtCore import QDate
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.gui.estilos import COLOR_GRIS, COLOR_TEXTO_CLARO, COLOR_VERDE
from app.gui.pantallas.novedades import _titulo_campo
from app.gui.pantallas.pagos import _SpinMonto
from app.gui.widgets.fecha import aplicar_color_sabado_negro, instalar_flechas_cambian_fecha_completa
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.items_tabla import item_centrado, item_numero
from app.gui.widgets.resumen_saldo import item_monto
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional
from app.negocio.dias import fecha_actual, periodo_actual, periodo_anterior
from app.negocio.archivos_generados import carpeta_facturacion_mensual
from app.negocio.facturacion_mensual import (
    FilaFacturacion,
    archivar,
    clave_orden_facturacion,
    cuit_sin_guiones,
    deshacer,
    facturar,
    generar_instancias_facturacion,
    listar_facturacion,
    nombre_profesional_facturacion,
)
from app.negocio.listas_editables import opciones_lista
from app.negocio.profesionales import normalizar_cuit
from app.negocio.validaciones import es_cuit_valido
from app.pdf.facturacion_mensual_pdf import generar_pdf_facturacion_mensual
from app.repositorio.registro import obtener_repositorio

_ANCHO_CAMPO = 260
_ANCHO_CAMPO_FILTRO = 180
_FORMATO_FECHA = "ddd dd-MM-yyyy"

# Sentinel para "Todos" en el filtro de Titular (ver "Filtros que solo
# afectan la visualización" en CLAUDE.md) — no se usa `None`, que es un
# valor real posible para "sin origen" en otros combos del sistema, pero
# acá alcanza con no mandarlo en el filtro (ver `listar_facturacion`).
_TODOS_LOS_TITULARES = object()


def _campo_fecha_transferencia(conn: sqlite3.Connection) -> QDateEdit:
    campo = QDateEdit()
    campo.setDisplayFormat(_FORMATO_FECHA)
    campo.setCalendarPopup(True)
    aplicar_color_sabado_negro(campo)
    instalar_flechas_cambian_fecha_completa(campo)
    campo.setFixedWidth(_ANCHO_CAMPO)
    hoy = fecha_actual(conn)
    campo.setDate(QDate(hoy.year, hoy.month, hoy.day))
    return campo


def _fmt_fecha_corta(fecha_iso: str | None) -> str:
    """"27-08-2026" ("dd-mm-yyyy", formato por defecto de fecha del
    sistema, CLAUDE.md) a partir del "yyyy-mm-dd" interno — pedido
    explícito de la clienta para la columna Fecha de las dos tablas de
    esta pantalla."""
    if not fecha_iso:
        return ""
    return QDate.fromString(fecha_iso, "yyyy-MM-dd").toString("dd-MM-yyyy")


class _DialogoAgregarPersonaRapido(QDialog):
    """Pedido explícito de la clienta: "en el caso de que quiera
    ingresar un CUIT que NO está cargado quiero que me dé la opción de
    ingresarlo a la base de datos" — alta rápida de una PersonaFamilia
    (Nombre/CUIT/Condición fiscal) sin salir de "Ingreso de datos"."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setWindowTitle("Agregar a la base")
        layout = QVBoxLayout(self)

        layout.addWidget(_titulo_campo("Nombre"))
        self.campo_nombre = QLineEdit()
        layout.addWidget(self.campo_nombre)

        layout.addWidget(_titulo_campo("CUIT"))
        self.campo_cuit = QLineEdit()
        layout.addWidget(self.campo_cuit)

        layout.addWidget(_titulo_campo("Condición fiscal"))
        self.combo_condicion_fiscal = QComboBox()
        self.combo_condicion_fiscal.setEditable(True)
        for valor, etiqueta in opciones_lista("CondicionFiscal")(conn):
            self.combo_condicion_fiscal.addItem(etiqueta, valor)
        layout.addWidget(self.combo_condicion_fiscal)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self._validar_y_aceptar)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)
        self._foco = instalar_enter_avanza_foco(
            [
                self.campo_nombre, self.campo_cuit, self.combo_condicion_fiscal,
                botones.button(QDialogButtonBox.StandardButton.Ok),
            ],
            parent=self,
        )

    def _validar_y_aceptar(self) -> None:
        if not self.campo_nombre.text().strip():
            QMessageBox.warning(self, "Agregar a la base", "Ingresá un nombre.")
            return
        cuit = normalizar_cuit(self.campo_cuit.text().strip())
        if cuit and not es_cuit_valido(cuit):
            QMessageBox.warning(self, "Agregar a la base", "El CUIT no tiene el formato esperado.")
            return
        self.accept()

    def id_persona_creada(self) -> int:
        return obtener_repositorio(self.conn, "PersonaFamilia").crear(
            Nombre=self.campo_nombre.text().strip(),
            CUIT=normalizar_cuit(self.campo_cuit.text().strip()) or None,
            CondicionFiscal=self.combo_condicion_fiscal.currentText().strip() or None,
        )


def _opciones_busqueda(conn: sqlite3.Connection) -> list[tuple]:
    opciones = [(None, "(elegir de la base)")]
    for p in obtener_repositorio(conn, "Profesional").listar():
        nombre = nombre_profesional_facturacion(p)
        etiqueta = f"{nombre} - CUIT {p['CUIT']}" if p["CUIT"] else (nombre or f"Profesional #{p['IdProfesional']}")
        opciones.append((("Profesional", p["IdProfesional"]), etiqueta))
    for persona in obtener_repositorio(conn, "PersonaFamilia").listar():
        etiqueta = f"{persona['Nombre']} - CUIT {persona['CUIT']}" if persona["CUIT"] else persona["Nombre"]
        opciones.append((("PersonaFamilia", persona["IdPersonaFamilia"]), etiqueta))
    return opciones


class _PanelIngresoDatos(QWidget):
    _COL_FECHA, _COL_NOMBRE, _COL_CUIT, _COL_CONDICION_FISCAL, _COL_RELACION = 0, 1, 2, 3, 4
    _COL_TITULAR, _COL_IMPORTE, _COL_ESTADO = 5, 6, 7

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setObjectName("panelSolapa")
        self._id_seleccionado: int | None = None
        # Pedido explícito de la clienta ("Condición fiscal"): origen
        # (tipo, id) elegido en la búsqueda, para escribir de vuelta
        # ahí el dato nuevo/modificado al crear — ver
        # `_sincronizar_condicion_fiscal_con_origen`.
        self._origen_precargado: tuple[str, int] | None = None
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.combo_busqueda.setFocus()

    def _armar_ui(self) -> None:
        # Pedido explícito de la clienta: la tabla pasa a vivir a la
        # derecha de la primera columna (antes quedaba abajo de todo el
        # formulario) — panel izquierdo de ancho fijo con la búsqueda y
        # el formulario, tabla a la derecha aprovechando el resto del
        # ancho disponible. `objectName="panelSolapa"` en el widget
        # intermedio (regla general de CLAUDE.md: cualquier contenedor
        # dentro de la solapa activa tiene que quedar del mismo tono
        # claro, no el gris default de Qt).
        layout_externo = QHBoxLayout(self)
        panel_izquierda = QWidget()
        panel_izquierda.setObjectName("panelSolapa")
        layout = QVBoxLayout(panel_izquierda)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(_titulo_campo("Buscar profesional o persona (por CUIT o nombre)"))
        self.combo_busqueda = QComboBox()
        self.combo_busqueda.setFixedWidth(_ANCHO_CAMPO)
        habilitar_busqueda_profesional(self.combo_busqueda)
        self.combo_busqueda.activated.connect(self._precargar_desde_busqueda)
        layout.addWidget(self.combo_busqueda)

        # Pedido explícito de la clienta: "Agregar nuevo a la base" pasa
        # a ir debajo del campo de búsqueda (antes a su lado, en la
        # misma fila) — después sigue el resto del formulario.
        self.boton_agregar_a_base = QPushButton("Agregar nuevo a la base")
        self.boton_agregar_a_base.setObjectName("botonSecundario")
        self.boton_agregar_a_base.setFixedWidth(_ANCHO_CAMPO)
        self.boton_agregar_a_base.clicked.connect(self._agregar_a_base)
        layout.addWidget(self.boton_agregar_a_base)

        layout.addWidget(_titulo_campo("Fecha"))
        self.campo_fecha = _campo_fecha_transferencia(self.conn)
        layout.addWidget(self.campo_fecha)

        layout.addWidget(_titulo_campo("Nombre completo"))
        self.campo_nombre = QLineEdit()
        self.campo_nombre.setFixedWidth(_ANCHO_CAMPO)
        layout.addWidget(self.campo_nombre)

        layout.addWidget(_titulo_campo("CUIT"))
        self.campo_cuit = QLineEdit()
        self.campo_cuit.setFixedWidth(_ANCHO_CAMPO)
        layout.addWidget(self.campo_cuit)

        # Pedido explícito de la clienta: "Abajo del Cuit agregar un
        # cuadro de 'Condición fiscal'" — se precarga desde el origen
        # elegido en la búsqueda, igual que CUIT/Relación; el dato
        # nuevo o modificado acá también se escribe de vuelta al
        # origen al crear el registro (`_sincronizar_condicion_fiscal_
        # con_origen`).
        layout.addWidget(_titulo_campo("Condición fiscal"))
        self.combo_condicion_fiscal = QComboBox()
        self.combo_condicion_fiscal.setEditable(True)
        self.combo_condicion_fiscal.setFixedWidth(_ANCHO_CAMPO)
        for valor, etiqueta in opciones_lista("CondicionFiscal")(self.conn):
            self.combo_condicion_fiscal.addItem(etiqueta, valor)
        layout.addWidget(self.combo_condicion_fiscal)

        layout.addWidget(_titulo_campo("Relación"))
        self.combo_relacion = QComboBox()
        self.combo_relacion.setEditable(True)
        self.combo_relacion.setFixedWidth(_ANCHO_CAMPO)
        for valor, etiqueta in opciones_lista("RelacionFacturacionMensual")(self.conn):
            self.combo_relacion.addItem(etiqueta, valor)
        layout.addWidget(self.combo_relacion)

        layout.addWidget(_titulo_campo("Titular cuenta receptora"))
        self.combo_titular = QComboBox()
        self.combo_titular.setEditable(True)
        self.combo_titular.setFixedWidth(_ANCHO_CAMPO)
        for valor, etiqueta in opciones_lista("CuentaReceptora")(self.conn):
            self.combo_titular.addItem(etiqueta, valor)
        layout.addWidget(self.combo_titular)

        layout.addWidget(_titulo_campo("Importe"))
        self.spin_importe = _SpinMonto()
        self.spin_importe.setRange(0, 100_000_000)
        self.spin_importe.setFixedWidth(_ANCHO_CAMPO)
        layout.addWidget(self.spin_importe)

        self.boton_crear = QPushButton("Crear")
        self.boton_crear.setObjectName("botonPrimario")
        self.boton_crear.setFixedWidth(_ANCHO_CAMPO)
        self.boton_crear.clicked.connect(self._crear)
        layout.addWidget(self.boton_crear)
        # Pedido explícito de la clienta: los nombres de los botones
        # tienen que coincidir con lo que hacen ("Editar registro"/
        # "Eliminar registro", en vez de "Guardar edición"/"Eliminar").
        self.boton_guardar_edicion = QPushButton("Editar registro")
        self.boton_guardar_edicion.setObjectName("botonSecundario")
        self.boton_guardar_edicion.setFixedWidth(_ANCHO_CAMPO)
        self.boton_guardar_edicion.clicked.connect(self._guardar_edicion)
        layout.addWidget(self.boton_guardar_edicion)
        self.boton_eliminar = QPushButton("Eliminar registro")
        self.boton_eliminar.setObjectName("botonSecundario")
        self.boton_eliminar.setFixedWidth(_ANCHO_CAMPO)
        self.boton_eliminar.clicked.connect(self._eliminar)
        layout.addWidget(self.boton_eliminar)
        layout.addStretch(1)
        layout_externo.addWidget(panel_izquierda)

        self.tabla = QTableWidget(0, 8)
        self.tabla.setHorizontalHeaderLabels(
            [
                "Fecha", "Nombre completo", "CUIT", "Condición fiscal", "Relación",
                "Titular cuenta receptora", "Importe", "Estado",
            ],
        )
        # Bug real reportado por la clienta: sin esto, un click en la
        # tabla selecciona la CELDA tocada, no la fila entera — por lo
        # que `selectionModel().selectedRows()` (`_seleccionar_fila`)
        # nunca encontraba nada y "Editar registro"/"Eliminar registro"
        # quedaban siempre deshabilitados. Mismo criterio que el resto
        # de las tablas editables del sistema (`crud_generico.py`,
        # `control_pagos.py`).
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.itemSelectionChanged.connect(self._seleccionar_fila)
        # Pedido explícito de la clienta: aprovechar el ancho disponible
        # de la pantalla — "Nombre completo"/"Titular cuenta receptora"
        # (las columnas de texto más variable) se estiran, el resto
        # queda al ancho justo de su contenido.
        header = self.tabla.horizontalHeader()
        for columna in (self._COL_NOMBRE, self._COL_TITULAR):
            header.setSectionResizeMode(columna, QHeaderView.ResizeMode.Stretch)
        for columna in (
            self._COL_FECHA, self._COL_CUIT, self._COL_CONDICION_FISCAL, self._COL_RELACION,
            self._COL_IMPORTE, self._COL_ESTADO,
        ):
            header.setSectionResizeMode(columna, QHeaderView.ResizeMode.ResizeToContents)
        layout_externo.addWidget(self.tabla, stretch=1)

        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_busqueda, self.boton_agregar_a_base, self.campo_fecha, self.campo_nombre,
                self.campo_cuit, self.combo_condicion_fiscal, self.combo_relacion, self.combo_titular,
                self.spin_importe, self.boton_crear, self.boton_guardar_edicion, self.boton_eliminar,
            ],
            parent=self,
        )
        self._actualizar_botones()

    def _precargar_desde_busqueda(self, _indice: int) -> None:
        dato = self.combo_busqueda.currentData()
        if not dato:
            self._origen_precargado = None
            return
        tipo, id_origen = dato
        tabla = "Profesional" if tipo == "Profesional" else "PersonaFamilia"
        origen = obtener_repositorio(self.conn, tabla).obtener(id_origen)
        if origen is None:
            self._origen_precargado = None
            return
        if tipo == "Profesional":
            nombre = nombre_profesional_facturacion(origen)
            self.combo_relacion.setCurrentText("Profesional del espacio")
        else:
            nombre = origen["Nombre"]
            self.combo_relacion.setCurrentText(origen["Relacion"] or "")
        self.campo_nombre.setText(nombre or "")
        self.campo_cuit.setText(origen["CUIT"] or "")
        self.combo_condicion_fiscal.setCurrentText(origen["CondicionFiscal"] or "")
        self._origen_precargado = (tipo, id_origen)

    def _agregar_a_base(self) -> None:
        dialogo = _DialogoAgregarPersonaRapido(self.conn, parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            dialogo.id_persona_creada()
            self._repoblar_busqueda()

    def _repoblar_busqueda(self) -> None:
        self.combo_busqueda.blockSignals(True)
        self.combo_busqueda.clear()
        for valor, etiqueta in _opciones_busqueda(self.conn):
            self.combo_busqueda.addItem(etiqueta, valor)
        self.combo_busqueda.blockSignals(False)

    def _limpiar_formulario(self) -> None:
        # Pedido explícito de la clienta: la Fecha NO se limpia acá —
        # "quiero que esa fecha quede por defecto seleccionada en ese
        # campo para la carga del próximo ítem" — queda con el último
        # valor elegido para el próximo registro.
        self._id_seleccionado = None
        self._origen_precargado = None
        self.campo_nombre.clear()
        self.campo_cuit.clear()
        self.combo_condicion_fiscal.setCurrentText("")
        self.combo_relacion.setCurrentText("")
        self.combo_titular.setCurrentText("")
        self.spin_importe.setValue(0)
        self.tabla.clearSelection()
        self._actualizar_botones()

    def _actualizar_botones(self) -> None:
        hay_seleccion = self._id_seleccionado is not None
        self.boton_guardar_edicion.setEnabled(hay_seleccion)
        self.boton_eliminar.setEnabled(hay_seleccion)

    def _valores_formulario(self) -> dict | None:
        nombre = self.campo_nombre.text().strip()
        if not nombre:
            QMessageBox.warning(self, "Ingreso de datos", "Ingresá el nombre completo.")
            return None
        importe = self.spin_importe.value()
        if importe <= 0:
            QMessageBox.warning(self, "Ingreso de datos", "Ingresá un importe mayor a cero.")
            return None
        return {
            "Fecha": self.campo_fecha.date().toString("yyyy-MM-dd"),
            "NombreCompleto": nombre,
            "CUIT": normalizar_cuit(self.campo_cuit.text().strip()) or None,
            "CondicionFiscal": self.combo_condicion_fiscal.currentText().strip() or None,
            "Relacion": self.combo_relacion.currentText().strip() or None,
            "TitularCuentaReceptora": self.combo_titular.currentText().strip() or None,
            "Importe": importe,
        }

    def _sincronizar_condicion_fiscal_con_origen(self, condicion_fiscal: str | None) -> None:
        """Pedido explícito de la clienta: "en el caso de que [la
        Condición fiscal] no [esté cargada] o que quiera modificar algo
        ahí, cuando pongo Crear el registro que el dato nuevo o el dato
        modificado ingrese a la base de datos correspondiente" — además
        de precargar desde el origen elegido en la búsqueda, el valor
        cargado/modificado en el formulario se escribe de vuelta a ese
        mismo origen al crear. No se toca el origen si el campo quedó
        vacío (no es un pedido de "borrar" el dato ya cargado ahí)."""
        if self._origen_precargado is None or not condicion_fiscal:
            return
        tipo, id_origen = self._origen_precargado
        tabla = "Profesional" if tipo == "Profesional" else "PersonaFamilia"
        obtener_repositorio(self.conn, tabla).actualizar(id_origen, CondicionFiscal=condicion_fiscal)

    def _crear(self) -> None:
        valores = self._valores_formulario()
        if valores is None:
            return
        obtener_repositorio(self.conn, "RegistroFacturacionMensual").crear(Estado="Pendiente", **valores)
        self._sincronizar_condicion_fiscal_con_origen(valores["CondicionFiscal"])
        self._limpiar_formulario()
        self.actualizar()
        QMessageBox.information(self, "Ingreso de datos", "Registro creado con éxito.")

    def _guardar_edicion(self) -> None:
        if self._id_seleccionado is None:
            return
        valores = self._valores_formulario()
        if valores is None:
            return
        obtener_repositorio(self.conn, "RegistroFacturacionMensual").actualizar(self._id_seleccionado, **valores)
        self._limpiar_formulario()
        self.actualizar()
        QMessageBox.information(self, "Ingreso de datos", "Registro actualizado con éxito.")

    def _eliminar(self) -> None:
        if self._id_seleccionado is None:
            return
        respuesta = QMessageBox.question(
            self, "Ingreso de datos", "¿Eliminar este registro?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        obtener_repositorio(self.conn, "RegistroFacturacionMensual").eliminar(self._id_seleccionado)
        self._limpiar_formulario()
        self.actualizar()
        QMessageBox.information(self, "Ingreso de datos", "Registro eliminado con éxito.")

    def _seleccionar_fila(self) -> None:
        filas_sel = self.tabla.selectionModel().selectedRows()
        if not filas_sel:
            return
        registro = self._registros[filas_sel[0].row()]
        self._id_seleccionado = registro["IdRegistroFacturacion"]
        self._origen_precargado = None
        self.campo_fecha.setDate(QDate.fromString(registro["Fecha"], "yyyy-MM-dd"))
        self.campo_nombre.setText(registro["NombreCompleto"])
        self.campo_cuit.setText(registro["CUIT"] or "")
        self.combo_condicion_fiscal.setCurrentText(registro["CondicionFiscal"] or "")
        self.combo_relacion.setCurrentText(registro["Relacion"] or "")
        self.combo_titular.setCurrentText(registro["TitularCuentaReceptora"] or "")
        self.spin_importe.setValue(registro["Importe"] or 0)
        self._actualizar_botones()

    def actualizar(self) -> None:
        self._repoblar_busqueda()
        # Pedido explícito de la clienta: "Las tablas ordenadas por
        # fecha, lo más reciente arriba, y luego por Titular de cuenta
        # receptora, y luego por CUIT" (`clave_orden_facturacion`,
        # compartida con "Listado por período").
        self._registros = sorted(
            obtener_repositorio(self.conn, "RegistroFacturacionMensual").listar(),
            key=lambda r: clave_orden_facturacion(r["Fecha"], r["TitularCuentaReceptora"], r["CUIT"]),
        )
        self.tabla.setRowCount(0)
        self.tabla.setRowCount(len(self._registros))
        for fila_idx, registro in enumerate(self._registros):
            self.tabla.setItem(fila_idx, self._COL_FECHA, item_centrado(_fmt_fecha_corta(registro["Fecha"])))
            self.tabla.setItem(fila_idx, self._COL_NOMBRE, QTableWidgetItem(registro["NombreCompleto"]))
            self.tabla.setItem(fila_idx, self._COL_CUIT, QTableWidgetItem(registro["CUIT"] or ""))
            self.tabla.setItem(
                fila_idx, self._COL_CONDICION_FISCAL, QTableWidgetItem(registro["CondicionFiscal"] or ""),
            )
            self.tabla.setItem(fila_idx, self._COL_RELACION, QTableWidgetItem(registro["Relacion"] or ""))
            self.tabla.setItem(
                fila_idx, self._COL_TITULAR, QTableWidgetItem(registro["TitularCuentaReceptora"] or ""),
            )
            self.tabla.setItem(fila_idx, self._COL_IMPORTE, item_monto(registro["Importe"]))
            self.tabla.setItem(fila_idx, self._COL_ESTADO, item_centrado(registro["Estado"]))


class _PanelListadoPorPeriodo(QWidget):
    _COL_FECHA, _COL_NOMBRE, _COL_CUIT, _COL_CONDICION_FISCAL, _COL_RELACION = 0, 1, 2, 3, 4
    _COL_TITULAR, _COL_IMPORTE, _COL_ESTADO = 5, 6, 7
    _COL_FACTURADO, _COL_ARCHIVAR, _COL_DESHACER, _COL_CUIT_BOTON, _COL_CONCEPTO = 8, 9, 10, 11, 12

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setObjectName("panelSolapa")
        self._filas: list[FilaFacturacion] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.combo_periodo.setFocus()

    def _armar_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Pedido explícito de la clienta: los dos filtros más chicos
        # para que entren los tres elementos (Período, Titular y el
        # botón "Exportar a PDF") en la misma línea.
        fila_filtros = QHBoxLayout()
        columna_periodo = QVBoxLayout()
        columna_periodo.addWidget(_titulo_campo("Período"))
        self.combo_periodo = QComboBox()
        self.combo_periodo.setFixedWidth(_ANCHO_CAMPO_FILTRO)
        self.combo_periodo.addItem(f"Período actual ({periodo_actual(self.conn)})", periodo_actual(self.conn))
        self.combo_periodo.addItem(
            f"Período anterior ({periodo_anterior(periodo_actual(self.conn))})",
            periodo_anterior(periodo_actual(self.conn)),
        )
        self.combo_periodo.currentIndexChanged.connect(self.actualizar)
        columna_periodo.addWidget(self.combo_periodo)
        fila_filtros.addLayout(columna_periodo)

        columna_titular = QVBoxLayout()
        columna_titular.addWidget(_titulo_campo("Titular cuenta receptora"))
        self.combo_titular = QComboBox()
        self.combo_titular.setFixedWidth(_ANCHO_CAMPO_FILTRO)
        self.combo_titular.addItem("Todos", _TODOS_LOS_TITULARES)
        for valor, etiqueta in opciones_lista("CuentaReceptora")(self.conn):
            self.combo_titular.addItem(etiqueta, valor)
        self.combo_titular.currentIndexChanged.connect(self.actualizar)
        columna_titular.addWidget(self.combo_titular)
        fila_filtros.addLayout(columna_titular)

        columna_exportar = QVBoxLayout()
        columna_exportar.addWidget(_titulo_campo(""))  # mismo alto que los dos títulos de al lado, para alinear
        self.boton_exportar_pdf = QPushButton("Exportar a PDF")
        self.boton_exportar_pdf.setObjectName("botonSecundario")
        self.boton_exportar_pdf.setFixedWidth(_ANCHO_CAMPO_FILTRO)
        self.boton_exportar_pdf.clicked.connect(self._exportar_pdf)
        columna_exportar.addWidget(self.boton_exportar_pdf)
        fila_filtros.addLayout(columna_exportar)
        fila_filtros.addStretch(1)
        layout.addLayout(fila_filtros)

        self.tabla = QTableWidget(0, 13)
        self.tabla.setHorizontalHeaderLabels(
            [
                "Fecha", "Nombre completo", "CUIT", "Condición fiscal", "Relación",
                "Titular cuenta receptora", "Importe", "Estado", "", "", "", "", "",
            ],
        )
        # Pedido explícito de la clienta: aprovechar todo el ancho
        # disponible — "Nombre completo"/"Titular cuenta receptora" se
        # estiran, el resto de las columnas de datos queda al ancho
        # justo de su contenido y las cinco de botones al ancho fijo de
        # cada botón.
        header = self.tabla.horizontalHeader()
        for columna in (self._COL_NOMBRE, self._COL_TITULAR):
            header.setSectionResizeMode(columna, QHeaderView.ResizeMode.Stretch)
        for columna in (
            self._COL_FECHA, self._COL_CUIT, self._COL_CONDICION_FISCAL, self._COL_RELACION,
            self._COL_IMPORTE, self._COL_ESTADO,
            self._COL_FACTURADO, self._COL_ARCHIVAR, self._COL_DESHACER, self._COL_CUIT_BOTON, self._COL_CONCEPTO,
        ):
            header.setSectionResizeMode(columna, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tabla, stretch=1)

        self._foco = instalar_enter_avanza_foco(
            [self.combo_periodo, self.combo_titular, self.boton_exportar_pdf], parent=self,
        )

    def reiniciar(self) -> None:
        """F5: vuelve el filtro a período actual/Todos — mismo criterio
        que el resto del sistema (CLAUDE.md, "F5... reinicia desde
        cero, distinto de showEvent")."""
        self.combo_periodo.setCurrentIndex(0)
        self.combo_titular.setCurrentIndex(0)
        self.actualizar()

    def _periodo_elegido(self) -> str:
        return self.combo_periodo.currentData() or periodo_actual(self.conn)

    def _titular_elegido(self) -> str | None:
        dato = self.combo_titular.currentData()
        return None if dato is _TODOS_LOS_TITULARES else dato

    def actualizar(self) -> None:
        periodo = self._periodo_elegido()
        generar_instancias_facturacion(self.conn, periodo)
        self._filas = listar_facturacion(self.conn, periodo, self._titular_elegido())

        self.tabla.setRowCount(0)
        self.tabla.setRowCount(len(self._filas))
        for fila_idx, fila in enumerate(self._filas):
            self.tabla.setItem(fila_idx, self._COL_FECHA, item_centrado(_fmt_fecha_corta(fila.fecha)))
            self.tabla.setItem(fila_idx, self._COL_NOMBRE, QTableWidgetItem(fila.nombre_completo))
            self.tabla.setItem(fila_idx, self._COL_CUIT, QTableWidgetItem(fila.cuit or ""))
            self.tabla.setItem(
                fila_idx, self._COL_CONDICION_FISCAL, QTableWidgetItem(fila.condicion_fiscal or ""),
            )
            self.tabla.setItem(fila_idx, self._COL_RELACION, QTableWidgetItem(fila.relacion or ""))
            self.tabla.setItem(
                fila_idx, self._COL_TITULAR, QTableWidgetItem(fila.titular_cuenta_receptora or ""),
            )
            celda_importe = item_monto(fila.importe) if fila.importe is not None else item_numero("")
            self.tabla.setItem(fila_idx, self._COL_IMPORTE, celda_importe)
            self.tabla.setItem(fila_idx, self._COL_ESTADO, item_centrado(fila.estado))
            self._armar_botones_fila(fila_idx, fila)

            color = COLOR_VERDE if fila.estado == "Pendiente" else COLOR_GRIS
            fondo = QColor(color)
            for columna in range(self._COL_FECHA, self._COL_ESTADO + 1):
                item = self.tabla.item(fila_idx, columna)
                if item is not None:
                    item.setBackground(fondo)
                    item.setForeground(QColor(COLOR_TEXTO_CLARO))

    def _armar_botones_fila(self, fila_idx: int, fila: FilaFacturacion) -> None:
        def _boton(columna: int, texto: str, callback) -> QPushButton:
            boton = QPushButton(texto)
            boton.setObjectName("botonSecundario")
            boton.clicked.connect(callback)
            self.tabla.setCellWidget(fila_idx, columna, boton)
            return boton

        boton_facturado = _boton(
            self._COL_FACTURADO, "Facturado", lambda _c=False, f=fila: self._facturar(f),
        )
        boton_facturado.setEnabled(fila.estado == "Pendiente")
        boton_archivar = _boton(
            self._COL_ARCHIVAR, "Archivar", lambda _c=False, f=fila: self._archivar(f),
        )
        boton_archivar.setEnabled(fila.estado == "Pendiente")
        boton_deshacer = _boton(self._COL_DESHACER, "↩", lambda _c=False, f=fila: self._deshacer(f))
        boton_deshacer.setEnabled(fila.estado != "Pendiente")
        boton_cuit = _boton(self._COL_CUIT_BOTON, "CUIT", lambda _c=False, f=fila: self._copiar_cuit(f))
        boton_cuit.setEnabled(bool(fila.cuit))
        boton_concepto = _boton(
            self._COL_CONCEPTO, "Concepto", lambda _c=False, f=fila: self._copiar_concepto(f),
        )
        boton_concepto.setEnabled(bool(fila.concepto_a_facturar))

    def _facturar(self, fila: FilaFacturacion) -> None:
        facturar(self.conn, fila.tipo, fila.id)
        self.actualizar()
        QMessageBox.information(self, "Facturado", "Registro marcado como facturado con éxito.")

    def _archivar(self, fila: FilaFacturacion) -> None:
        motivo, confirmado = QInputDialog.getText(
            self, "Archivar", "Motivo (por qué no se facturó este registro):",
        )
        if not confirmado:
            return
        archivar(self.conn, fila.tipo, fila.id, motivo.strip() or None)
        self.actualizar()
        QMessageBox.information(self, "Archivar", "Registro archivado con éxito.")

    def _deshacer(self, fila: FilaFacturacion) -> None:
        deshacer(self.conn, fila.tipo, fila.id)
        self.actualizar()
        QMessageBox.information(self, "Deshacer", "Registro vuelto a dejar pendiente.")

    def _copiar_cuit(self, fila: FilaFacturacion) -> None:
        QGuiApplication.clipboard().setText(cuit_sin_guiones(fila.cuit))

    def _copiar_concepto(self, fila: FilaFacturacion) -> None:
        QGuiApplication.clipboard().setText(fila.concepto_a_facturar or "")

    def _exportar_pdf(self) -> None:
        """Pedido explícito de la clienta: genera un PDF con lo que está
        filtrado en este momento (período + Titular), guardado en
        "Módulo personal y familiar/Facturación mensual" con el nombre
        "{yyyy-mm} - Facturación mensual.pdf"."""
        periodo = self._periodo_elegido()
        try:
            directorio = carpeta_facturacion_mensual(self.conn)
        except ValueError as error:
            QMessageBox.warning(self, "Exportar a PDF", str(error))
            return
        ruta = generar_pdf_facturacion_mensual(periodo, self._filas, str(directorio))
        QMessageBox.information(self, "Exportar a PDF", f"PDF generado con éxito: {ruta}")


class PantallaFacturacionMensual(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Facturación mensual".upper())
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self.panel_ingreso_datos = _PanelIngresoDatos(conn)
        self.pestanas.addTab(self.panel_ingreso_datos, "Ingreso de datos")
        self.panel_listado_periodo = _PanelListadoPorPeriodo(conn)
        self.pestanas.addTab(self.panel_listado_periodo, "Listado por período")
        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)

    def reiniciar(self) -> None:
        """F5: delega en la solapa activa — mismo criterio que el resto
        de las pantallas compuestas del sistema."""
        panel = self.pestanas.currentWidget()
        reiniciar = getattr(panel, "reiniciar", None)
        if reiniciar is not None:
            reiniciar()
