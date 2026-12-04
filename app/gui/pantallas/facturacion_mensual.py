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
from app.negocio.facturacion_mensual import (
    FilaFacturacion,
    archivar,
    cuit_sin_guiones,
    deshacer,
    facturar,
    generar_instancias_facturacion,
    listar_facturacion,
)
from app.negocio.listas_editables import opciones_lista
from app.negocio.profesionales import normalizar_cuit
from app.negocio.validaciones import es_cuit_valido
from app.repositorio.registro import obtener_repositorio

_ANCHO_CAMPO = 260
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
        nombre = p["NombreCompleto"] or " ".join(x for x in (p["Tratamiento"], p["NombrePila"], p["Apellido"]) if x)
        etiqueta = f"{nombre} - CUIT {p['CUIT']}" if p["CUIT"] else (nombre or f"Profesional #{p['IdProfesional']}")
        opciones.append((("Profesional", p["IdProfesional"]), etiqueta))
    for persona in obtener_repositorio(conn, "PersonaFamilia").listar():
        etiqueta = f"{persona['Nombre']} - CUIT {persona['CUIT']}" if persona["CUIT"] else persona["Nombre"]
        opciones.append((("PersonaFamilia", persona["IdPersonaFamilia"]), etiqueta))
    return opciones


class _PanelIngresoDatos(QWidget):
    _COL_FECHA, _COL_NOMBRE, _COL_CUIT, _COL_RELACION = 0, 1, 2, 3
    _COL_TITULAR, _COL_IMPORTE, _COL_ESTADO = 4, 5, 6

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setObjectName("panelSolapa")
        self._id_seleccionado: int | None = None
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.combo_busqueda.setFocus()

    def _armar_ui(self) -> None:
        layout = QVBoxLayout(self)

        layout.addWidget(_titulo_campo("Buscar profesional o persona (por CUIT o nombre)"))
        fila_busqueda = QHBoxLayout()
        self.combo_busqueda = QComboBox()
        self.combo_busqueda.setFixedWidth(_ANCHO_CAMPO)
        habilitar_busqueda_profesional(self.combo_busqueda)
        self.combo_busqueda.activated.connect(self._precargar_desde_busqueda)
        fila_busqueda.addWidget(self.combo_busqueda)
        self.boton_agregar_a_base = QPushButton("Agregar nuevo a la base")
        self.boton_agregar_a_base.setObjectName("botonSecundario")
        self.boton_agregar_a_base.clicked.connect(self._agregar_a_base)
        fila_busqueda.addWidget(self.boton_agregar_a_base)
        layout.addLayout(fila_busqueda)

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
        self.boton_guardar_edicion = QPushButton("Guardar edición")
        self.boton_guardar_edicion.setObjectName("botonSecundario")
        self.boton_guardar_edicion.setFixedWidth(_ANCHO_CAMPO)
        self.boton_guardar_edicion.clicked.connect(self._guardar_edicion)
        layout.addWidget(self.boton_guardar_edicion)
        self.boton_eliminar = QPushButton("Eliminar")
        self.boton_eliminar.setObjectName("botonSecundario")
        self.boton_eliminar.setFixedWidth(_ANCHO_CAMPO)
        self.boton_eliminar.clicked.connect(self._eliminar)
        layout.addWidget(self.boton_eliminar)

        self.tabla = QTableWidget(0, 7)
        self.tabla.setHorizontalHeaderLabels(
            ["Fecha", "Nombre completo", "CUIT", "Relación", "Titular cuenta receptora", "Importe", "Estado"],
        )
        self.tabla.itemSelectionChanged.connect(self._seleccionar_fila)
        layout.addWidget(self.tabla, stretch=1)

        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_busqueda, self.boton_agregar_a_base, self.campo_fecha, self.campo_nombre,
                self.campo_cuit, self.combo_relacion, self.combo_titular, self.spin_importe,
                self.boton_crear, self.boton_guardar_edicion, self.boton_eliminar,
            ],
            parent=self,
        )
        self._actualizar_botones()

    def _precargar_desde_busqueda(self, _indice: int) -> None:
        dato = self.combo_busqueda.currentData()
        if not dato:
            return
        tipo, id_origen = dato
        tabla = "Profesional" if tipo == "Profesional" else "PersonaFamilia"
        origen = obtener_repositorio(self.conn, tabla).obtener(id_origen)
        if origen is None:
            return
        if tipo == "Profesional":
            nombre = origen["NombreCompleto"] or " ".join(
                x for x in (origen["Tratamiento"], origen["NombrePila"], origen["Apellido"]) if x
            )
            self.combo_relacion.setCurrentText("Profesional del espacio")
        else:
            nombre = origen["Nombre"]
            self.combo_relacion.setCurrentText(origen["Relacion"] or "")
        self.campo_nombre.setText(nombre or "")
        self.campo_cuit.setText(origen["CUIT"] or "")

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
        self._id_seleccionado = None
        self.campo_nombre.clear()
        self.campo_cuit.clear()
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
            "Relacion": self.combo_relacion.currentText().strip() or None,
            "TitularCuentaReceptora": self.combo_titular.currentText().strip() or None,
            "Importe": importe,
        }

    def _crear(self) -> None:
        valores = self._valores_formulario()
        if valores is None:
            return
        obtener_repositorio(self.conn, "RegistroFacturacionMensual").crear(Estado="Pendiente", **valores)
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
        self.campo_fecha.setDate(QDate.fromString(registro["Fecha"], "yyyy-MM-dd"))
        self.campo_nombre.setText(registro["NombreCompleto"])
        self.campo_cuit.setText(registro["CUIT"] or "")
        self.combo_relacion.setCurrentText(registro["Relacion"] or "")
        self.combo_titular.setCurrentText(registro["TitularCuentaReceptora"] or "")
        self.spin_importe.setValue(registro["Importe"] or 0)
        self._actualizar_botones()

    def actualizar(self) -> None:
        self._repoblar_busqueda()
        self._registros = sorted(
            obtener_repositorio(self.conn, "RegistroFacturacionMensual").listar(), key=lambda r: r["Fecha"],
            reverse=True,
        )
        self.tabla.setRowCount(0)
        self.tabla.setRowCount(len(self._registros))
        for fila_idx, registro in enumerate(self._registros):
            self.tabla.setItem(fila_idx, self._COL_FECHA, item_centrado(registro["Fecha"]))
            self.tabla.setItem(fila_idx, self._COL_NOMBRE, QTableWidgetItem(registro["NombreCompleto"]))
            self.tabla.setItem(fila_idx, self._COL_CUIT, QTableWidgetItem(registro["CUIT"] or ""))
            self.tabla.setItem(fila_idx, self._COL_RELACION, QTableWidgetItem(registro["Relacion"] or ""))
            self.tabla.setItem(
                fila_idx, self._COL_TITULAR, QTableWidgetItem(registro["TitularCuentaReceptora"] or ""),
            )
            self.tabla.setItem(fila_idx, self._COL_IMPORTE, item_monto(registro["Importe"]))
            self.tabla.setItem(fila_idx, self._COL_ESTADO, item_centrado(registro["Estado"]))
        self.tabla.resizeColumnsToContents()


class _PanelListadoPorPeriodo(QWidget):
    _COL_FECHA, _COL_NOMBRE, _COL_CUIT, _COL_RELACION = 0, 1, 2, 3
    _COL_TITULAR, _COL_IMPORTE, _COL_ESTADO = 4, 5, 6
    _COL_FACTURADO, _COL_ARCHIVAR, _COL_DESHACER, _COL_CUIT_BOTON, _COL_CONCEPTO = 7, 8, 9, 10, 11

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

        fila_filtros = QHBoxLayout()
        columna_periodo = QVBoxLayout()
        columna_periodo.addWidget(_titulo_campo("Período"))
        self.combo_periodo = QComboBox()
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
        self.combo_titular.addItem("Todos", _TODOS_LOS_TITULARES)
        for valor, etiqueta in opciones_lista("CuentaReceptora")(self.conn):
            self.combo_titular.addItem(etiqueta, valor)
        self.combo_titular.currentIndexChanged.connect(self.actualizar)
        columna_titular.addWidget(self.combo_titular)
        fila_filtros.addLayout(columna_titular)
        layout.addLayout(fila_filtros)

        self.tabla = QTableWidget(0, 12)
        self.tabla.setHorizontalHeaderLabels(
            [
                "Fecha", "Nombre completo", "CUIT", "Relación", "Titular cuenta receptora", "Importe", "Estado",
                "", "", "", "", "",
            ],
        )
        layout.addWidget(self.tabla, stretch=1)

        self._foco = instalar_enter_avanza_foco([self.combo_periodo, self.combo_titular], parent=self)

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
            self.tabla.setItem(fila_idx, self._COL_FECHA, item_centrado(fila.fecha or ""))
            self.tabla.setItem(fila_idx, self._COL_NOMBRE, QTableWidgetItem(fila.nombre_completo))
            self.tabla.setItem(fila_idx, self._COL_CUIT, QTableWidgetItem(fila.cuit or ""))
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
        self.tabla.resizeColumnsToContents()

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
