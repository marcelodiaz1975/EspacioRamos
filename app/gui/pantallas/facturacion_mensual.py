"""Módulo extendido ME1 — "Facturación mensual" (sección 3 de este
archivo): formulario nuevo dentro de "Módulo personal y familiar", debajo
de "Control de pagos" (ver `gui_main.construir_secciones`). Pedido
explícito de la clienta — ver CLAUDE.md ("Facturación mensual") para la
cita completa y las decisiones de diseño (reuso de `PersonaFamilia`/
`CuentaReceptora`, las dos tablas nuevas, etc.)

Dos solapas (renombradas/reordenadas en una ronda posterior — ver
CLAUDE.md: "Transferencias recibidas", antes "Ingreso de datos", y
"Facturas para emitir", antes "Listado por período" y ahora en primer
lugar; las variables Python y el resto de este docstring usan los
nombres originales, documentados acá antes del renombre):

- "Ingreso de datos" (`_PanelIngresoDatos`): carga manual de una
  transferencia ya identificada. El cuadro de búsqueda (mismo mecanismo
  `habilitar_busqueda_profesional`, reusado tal cual — es genérico, no
  depende de que las opciones sean profesionales) combina Profesional Y
  PersonaFamilia en un solo desplegable; elegir una opción solo PRECARGA
  Nombre/CUIT (y, para un Profesional, "Profesional del espacio" en
  Relación) — el registro que se crea queda en su propia tabla, sin
  ninguna referencia de vuelta (salvo por "Crear", que además escribe de
  vuelta al origen elegido — ver `_sincronizar_datos_con_origen`).
  "Agregar a la base"/"Editar de la base" dan de alta o editan una
  PersonaFamilia (Nombre/CUIT/Condición fiscal/Relación,
  `_DialogoPersonaRapida`) sin salir de esta pantalla.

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
from pathlib import Path

from PySide6.QtCore import QDate, QPoint, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.gui.crud_generico import _normalizar_busqueda
from app.gui.estilos import (
    COLOR_AMARILLO,
    COLOR_GRIS,
    COLOR_NARANJA,
    COLOR_ROJO,
    COLOR_TEXTO_CLARO,
    COLOR_TEXTO_OSCURO,
    COLOR_VERDE,
    COLOR_VIOLETA,
)
from app.gui.pantallas.imagenes import _pixmap_primera_pagina_pdf
from app.gui.pantallas.llaves import _alto_para_filas
from app.gui.pantallas.novedades import _titulo_campo
from app.gui.pantallas.pagos import _SpinMonto
from app.gui.pantallas.reservas import _opciones_profesional
from app.gui.widgets.fecha import aplicar_color_sabado_negro, instalar_flechas_cambian_fecha_completa
from app.gui.widgets.foco import instalar_enter_avanza_foco, instalar_seleccionar_todo_al_enfocar
from app.gui.widgets.items_tabla import item_centrado, item_numero
from app.gui.widgets.resumen_saldo import item_monto
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional, repoblar_combo_profesional
from app.negocio.dias import (
    fecha_actual, parsear_periodo, periodo_actual, periodo_anterior, primer_dia_mes, ultimo_dia_mes,
)
from app.negocio.archivos_generados import (
    carpeta_facturacion_mensual,
    carpeta_rendicion_it_expert,
    ruta_comprobante_propia_it_expert,
    ruta_comprobante_tercero_it_expert,
    subir_comprobante_propia_it_expert,
    subir_comprobante_tercero_it_expert,
    subir_factura_emitida,
)
from app.negocio.imagenes import es_imagen
from app.negocio.rendicion_it_expert import (
    MODELOS_CONCEPTO_FACTURA_PROPIA,
    agregar_factura_propia,
    agregar_factura_tercero,
    calcular_resumen,
    datos_persona_familia,
    editar_factura_propia,
    editar_factura_tercero,
    eliminar_factura_propia,
    eliminar_factura_tercero,
    generar_facturas as generar_facturas_it_expert,
    guardar_configuracion as guardar_configuracion_it_expert,
    listar_facturas_propias,
    listar_facturas_terceros,
    obtener_configuracion as obtener_configuracion_it_expert,
    opciones_destinatario,
    opciones_emisor,
)
from app.pdf.rendicion_it_expert_pdf import generar_pdf_rendicion_it_expert
from app.negocio.facturacion_myrian_castro import (
    calcular_datos,
    generar_facturas,
    guardar_configuracion,
    obtener_configuracion,
    opciones_consultorio,
    opciones_dia_semana,
)
from app.negocio.facturacion_inquilinos import (
    agregar_configuracion,
    concepto_default as concepto_default_inquilino,
    dar_de_baja_configuracion,
    editar_configuracion,
    generar_facturas as generar_facturas_inquilinos,
    listar_configuraciones,
    opciones_inmueble,
    opciones_inquilino,
    texto_concepto_resuelto,
)
from app.negocio.facturacion_mensual import (
    FilaFacturacion,
    archivar,
    campos_editables_facturacion,
    categoria_desde_relacion,
    clave_orden_facturacion,
    concepto_default_desde_categoria,
    cuit_sin_guiones,
    deshacer,
    deshacer_generacion,
    duplicar_registro_manual,
    editar_registro_facturacion,
    facturar,
    fila_facturacion_manual,
    generar_instancias_facturacion,
    importe_sin_formato,
    invalidar_y_acumular_total_cf,
    listar_facturacion,
    nivel_color_facturas_para_emitir,
    nombre_profesional_facturacion,
    origen_generado_automaticamente,
    texto_concepto_facturar,
)
from app.negocio.formato import formatear_moneda
from app.negocio.listas_editables import opciones_lista
from app.negocio.plantillas_texto import resolver_plantilla
from app.negocio.profesionales import normalizar_cuit
from app.negocio.validaciones import es_cuit_valido
from app.pdf.facturacion_mensual_pdf import generar_pdf_facturacion_mensual
from app.repositorio.registro import obtener_repositorio

_ANCHO_CAMPO = 260
_ANCHO_CAMPO_FILTRO = 180
_FORMATO_FECHA = "ddd dd-MM-yyyy"

# "Facturas para emitir": color de fondo por nivel (ver `nivel_color_
# facturas_para_emitir`, `app/negocio/facturacion_mensual.py`).
_COLOR_POR_NIVEL = {
    "rojo": COLOR_ROJO, "naranja": COLOR_NARANJA, "amarillo": COLOR_AMARILLO,
    "verde": COLOR_VERDE, "violeta": COLOR_VIOLETA, "gris": COLOR_GRIS,
}

# Pedido explícito de la clienta: "Agregar a la base"/"Editar de la
# base" (a la mitad del ancho normal, `_ANCHO_CAMPO // 2`) no entraban
# con el padding horizontal default de `botonSecundario` — se achica
# SOLO para estos dos botones (no en `estilos.py`, no es un cambio de
# alcance general), manteniendo el mismo ancho/alto fijo.
_ESTILO_BOTON_MEDIA_COLUMNA = "QPushButton#botonSecundario { padding: 8px 6px; }"
# Pedido explícito de la clienta: "Con ese cambio rediseña el alto de
# los botones para que entren a lo largo de la columna aprovechando el
# alto de la pantalla" — al achicar a la mitad "Editar registro"/
# "Eliminar registro" (antes dos filas) y fusionar CUIT/Período en una
# sola fila de filtros, el panel izquierdo de "Ingreso de datos" quedó
# con lugar de sobra; los botones de acción suben de alto (33px default
# de `botonPrimario`/`botonSecundario`) para aprovecharlo — mismo
# criterio que `_ALTO_BOTON_BUSCAR` de Placas.
#
# Ajuste posterior, también pedido explícito: "Reducí un poquito, un
# 15% o 20%, el alto de los 5 botones... sin cambiar la posición de
# los mismos como para que haya mas separación entre los elementos" —
# 44 baja a 36 (18%, dentro del rango pedido); el espacio que se gana
# se reparte como separación extra alrededor de los grupos de botones
# (`_ESPACIADO_EXTRA_INGRESO`, más abajo), no como un alto mayor de
# campo en ningún otro control.
#
# Ajuste posterior, también pedido explícito: "Dale el ancho del
# cuadro de filtro 'Filtrar por nombre' a los cuadros 'Filtrar por
# CUIT', 'Filtrar por período' y 'Filtrar por cuenta receptora', esos
# pocos pixeles que necesitás sacáselos a los altos de los 5 botones" —
# CUIT/Período dejan de compartir una fila a media columna (ver más
# abajo) y pasan a una fila propia de ancho completo cada uno, mismo
# criterio que Nombre/Cuenta receptora — eso suma una fila entera de
# alto al panel. 36 baja a 30 para recuperar ese alto (medido contra la
# geometría real: sin este ajuste ya entraba igual en la ventana de
# referencia de este sistema, pero con margen justo — bajar el alto
# deja un margen más cómodo, mismo pedido literal de "sacarle" alto a
# los botones).
_ALTO_BOTON_INGRESO = 30
_ESPACIADO_EXTRA_INGRESO = 6

# Sentinel para "Todos" en el filtro de Titular (ver "Filtros que solo
# afectan la visualización" en CLAUDE.md) — no se usa `None`, que es un
# valor real posible para "sin origen" en otros combos del sistema, pero
# acá alcanza con no mandarlo en el filtro (ver `listar_facturacion`).
_TODOS_LOS_TITULARES = object()

# Mismo criterio para el filtro de Período de "Ingreso de datos" — ver
# `_PanelIngresoDatos._repoblar_filtro_periodo`.
_TODOS_LOS_PERIODOS = object()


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


def _subtitulo_seccion(texto: str) -> QLabel:
    """Nivel 2 suelto (CLAUDE.md, "Jerarquía de títulos") — referencia de
    sección dentro de una solapa que no llega a ameritar una solapa
    propia (ej. las dos tablas de "Rendición IT Expert SRL")."""
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("subtituloSeccion")
    return etiqueta


class _DialogoPersonaRapida(QDialog):
    """Pedido explícito de la clienta: "en el caso de que quiera
    ingresar un CUIT que NO está cargado quiero que me dé la opción de
    ingresarlo a la base de datos" — alta rápida de una PersonaFamilia
    (Nombre/CUIT/Condición fiscal/Relación) sin salir de "Ingreso de
    datos". `persona` (opcional) pasa este mismo diálogo a modo
    edición — precarga los cuatro campos desde una PersonaFamilia YA
    existente y `guardar()` actualiza en vez de crear (botón "Editar
    de la base": "edita en una persona existente alguno de esos campos
    y lo memoriza")."""

    def __init__(self, conn: sqlite3.Connection, persona: sqlite3.Row | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._persona = persona
        self.setWindowTitle("Editar de la base" if persona is not None else "Agregar a la base")
        layout = QVBoxLayout(self)

        layout.addWidget(_titulo_campo("Nombre"))
        self.campo_nombre = QLineEdit(persona["Nombre"] if persona is not None else "")
        layout.addWidget(self.campo_nombre)

        layout.addWidget(_titulo_campo("CUIT"))
        self.campo_cuit = QLineEdit((persona["CUIT"] or "") if persona is not None else "")
        layout.addWidget(self.campo_cuit)

        layout.addWidget(_titulo_campo("Condición fiscal"))
        self.combo_condicion_fiscal = QComboBox()
        self.combo_condicion_fiscal.setEditable(True)
        for valor, etiqueta in opciones_lista("CondicionFiscal")(conn):
            self.combo_condicion_fiscal.addItem(etiqueta, valor)
        if persona is not None and persona["CondicionFiscal"]:
            self.combo_condicion_fiscal.setCurrentText(persona["CondicionFiscal"])
        layout.addWidget(self.combo_condicion_fiscal)

        # Pedido explícito de la clienta: "o se carga la relación con
        # la carga del registro y/o también con el botón 'Agregar a la
        # base' se crea uno teniendo en cuenta el campo de la relación
        # también" — se suma acá, mismo criterio que el resto de los
        # campos de este diálogo.
        layout.addWidget(_titulo_campo("Relación"))
        self.combo_relacion = QComboBox()
        self.combo_relacion.setEditable(True)
        for valor, etiqueta in opciones_lista("RelacionFacturacionMensual")(conn):
            self.combo_relacion.addItem(etiqueta, valor)
        if persona is not None and persona["Relacion"]:
            self.combo_relacion.setCurrentText(persona["Relacion"])
        layout.addWidget(self.combo_relacion)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self._validar_y_aceptar)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)
        self._foco = instalar_enter_avanza_foco(
            [
                self.campo_nombre, self.campo_cuit, self.combo_condicion_fiscal, self.combo_relacion,
                botones.button(QDialogButtonBox.StandardButton.Ok),
            ],
            parent=self,
        )

    def _validar_y_aceptar(self) -> None:
        if not self.campo_nombre.text().strip():
            QMessageBox.warning(self, self.windowTitle(), "Ingresá un nombre.")
            return
        cuit = normalizar_cuit(self.campo_cuit.text().strip())
        if cuit and not es_cuit_valido(cuit):
            QMessageBox.warning(self, self.windowTitle(), "El CUIT no tiene el formato esperado.")
            return
        self.accept()

    def guardar(self) -> int:
        """Crea una PersonaFamilia nueva, o actualiza la que se pasó
        por `persona` — devuelve el id en los dos casos.

        Bug real reportado por la clienta: lo cargado acá como
        "Paciente de Celeste" terminaba en el catálogo "Personas de la
        familia" en vez de "Pacientes de Celeste" — esta función nunca
        seteaba `Categoria`, así que quedaba siempre en el default de
        esquema. `categoria_desde_relacion` la deriva de la Relación
        elegida en este mismo diálogo — se aplica tanto al crear como al
        editar (un "Editar de la base" que corrige la Relación de un
        registro ya mal categorizado lo recategoriza de rebote, sin
        pedir nada extra).

        `ConceptoAFacturar` solo se fuerza al CREAR (self._persona is
        None) — un "Editar de la base" nunca lo toca, para no pisar un
        concepto ya cargado/personalizado a mano desde "Ingreso de
        datos"/la ficha del catálogo. Sin esto, una PersonaFamilia nueva
        creada desde acá (a diferencia de la creada desde el diálogo
        completo del catálogo) caía siempre al DEFAULT general de
        columna sin importar la Categoria elegida — ver
        `concepto_default_desde_categoria`."""
        relacion = self.combo_relacion.currentText().strip() or None
        categoria = categoria_desde_relacion(relacion)
        valores = {
            "Nombre": self.campo_nombre.text().strip(),
            "CUIT": normalizar_cuit(self.campo_cuit.text().strip()) or None,
            "CondicionFiscal": self.combo_condicion_fiscal.currentText().strip() or None,
            "Relacion": relacion,
            "Categoria": categoria,
        }
        repo = obtener_repositorio(self.conn, "PersonaFamilia")
        if self._persona is not None:
            repo.actualizar(self._persona["IdPersonaFamilia"], **valores)
            return self._persona["IdPersonaFamilia"]
        valores["ConceptoAFacturar"] = concepto_default_desde_categoria(categoria)
        return repo.crear(**valores)


class _DialogoEditarCuitCondicionFiscalProfesional(QDialog):
    """"Editar de la base" sobre un Profesional del espacio (en vez de
    una persona de la BD paralela): pedido explícito de la clienta —
    "Quiero que si selecciono a un profesional del espacio al pinchar
    en 'Editar de la base' abra un cuadro similar a de las personas para
    editar únicamente CUIT y condición fiscal" — a diferencia de
    `_DialogoPersonaRapida` (Nombre/Relación incluidos), acá solo esos
    dos campos: un Profesional ya tiene su propia ficha completa para
    el resto ("Profesionales", no esta pantalla)."""

    def __init__(self, conn: sqlite3.Connection, profesional: sqlite3.Row, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._profesional = profesional
        self.setWindowTitle("Editar de la base")
        layout = QVBoxLayout(self)

        layout.addWidget(_titulo_campo("CUIT"))
        self.campo_cuit = QLineEdit(profesional["CUIT"] or "")
        layout.addWidget(self.campo_cuit)

        layout.addWidget(_titulo_campo("Condición fiscal"))
        self.combo_condicion_fiscal = QComboBox()
        self.combo_condicion_fiscal.setEditable(True)
        for valor, etiqueta in opciones_lista("CondicionFiscal")(conn):
            self.combo_condicion_fiscal.addItem(etiqueta, valor)
        if profesional["CondicionFiscal"]:
            self.combo_condicion_fiscal.setCurrentText(profesional["CondicionFiscal"])
        layout.addWidget(self.combo_condicion_fiscal)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self._validar_y_aceptar)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)
        self._foco = instalar_enter_avanza_foco(
            [self.campo_cuit, self.combo_condicion_fiscal, botones.button(QDialogButtonBox.StandardButton.Ok)],
            parent=self,
        )

    def _validar_y_aceptar(self) -> None:
        cuit = normalizar_cuit(self.campo_cuit.text().strip())
        if cuit and not es_cuit_valido(cuit):
            QMessageBox.warning(self, self.windowTitle(), "El CUIT no tiene el formato esperado.")
            return
        self.accept()

    def guardar(self) -> None:
        obtener_repositorio(self.conn, "Profesional").actualizar(
            self._profesional["IdProfesional"],
            CUIT=normalizar_cuit(self.campo_cuit.text().strip()) or None,
            CondicionFiscal=self.combo_condicion_fiscal.currentText().strip() or None,
        )


class _DialogoEditarRegistroFacturacion(QDialog):
    """Pedido explícito de la clienta sobre el botón "Editar" (antes
    "Editar CUIT/C.F.") de "Facturas para emitir": "al presionarlo
    primero quiero que me habilite la posibilidad de editar cualquier
    dato, ya sea del registro en sí como lo que aplique a la base de
    datos... Fecha, Nombre, CUIT, Condición Fiscal, Relación (si aplica
    posibilidad de cambios), Cuenta receptora, Importe" — un botón más
    por fila abre este diálogo, precargado con lo que esa fila ya
    muestra. Qué campos quedan HABILITADOS (los demás se ven pero no se
    pueden tocar) depende del tipo de fila — ver `app.negocio.
    facturacion_mensual.campos_editables_facturacion` para el criterio
    completo (una fila "auto" de un Profesional no tiene Nombre/
    Relación propios editables acá, por ejemplo). `editar_registro_
    facturacion` resuelve a dónde se escribe cada cambio según `tipo`.

    Suma también "Subir comprobante o factura" (pedido explícito):
    levanta un archivo de donde la clienta lo señale, lo borra de ahí y
    lo guarda en la carpeta de "Facturas emitidas" del período de esta
    fila (`periodo_fila` — su propia Fecha para una fila manual, o el
    período que esté mirando la pantalla para una automática, que no
    tiene Fecha propia)."""

    def __init__(self, conn: sqlite3.Connection, fila: FilaFacturacion, periodo_fila: str, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._fila = fila
        self._periodo_fila = periodo_fila
        self._campos_habilitados = campos_editables_facturacion(fila)
        self.setWindowTitle(f"Editar — {fila.nombre_completo}")
        layout = QVBoxLayout(self)

        layout.addWidget(_titulo_campo("Fecha"))
        self.campo_fecha = _campo_fecha_transferencia(conn)
        if fila.fecha:
            self.campo_fecha.setDate(QDate.fromString(fila.fecha, "yyyy-MM-dd"))
        self.campo_fecha.setEnabled("fecha" in self._campos_habilitados)
        layout.addWidget(self.campo_fecha)

        layout.addWidget(_titulo_campo("Nombre completo"))
        self.campo_nombre = QLineEdit(fila.nombre_completo or "")
        self.campo_nombre.setEnabled("nombre" in self._campos_habilitados)
        layout.addWidget(self.campo_nombre)

        layout.addWidget(_titulo_campo("CUIT"))
        self.campo_cuit = QLineEdit(fila.cuit or "")
        self.campo_cuit.setEnabled("cuit" in self._campos_habilitados)
        layout.addWidget(self.campo_cuit)

        layout.addWidget(_titulo_campo("Condición fiscal"))
        self.combo_condicion_fiscal = QComboBox()
        self.combo_condicion_fiscal.setEditable(True)
        for valor, etiqueta in opciones_lista("CondicionFiscal")(conn):
            self.combo_condicion_fiscal.addItem(etiqueta, valor)
        if fila.condicion_fiscal:
            self.combo_condicion_fiscal.setCurrentText(fila.condicion_fiscal)
        self.combo_condicion_fiscal.setEnabled("condicion_fiscal" in self._campos_habilitados)
        layout.addWidget(self.combo_condicion_fiscal)

        layout.addWidget(_titulo_campo("Relación"))
        self.combo_relacion = QComboBox()
        self.combo_relacion.setEditable(True)
        for valor, etiqueta in opciones_lista("RelacionFacturacionMensual")(conn):
            self.combo_relacion.addItem(etiqueta, valor)
        if fila.relacion:
            self.combo_relacion.setCurrentText(fila.relacion)
        self.combo_relacion.setEnabled("relacion" in self._campos_habilitados)
        layout.addWidget(self.combo_relacion)

        layout.addWidget(_titulo_campo("Titular cuenta receptora"))
        self.combo_titular = QComboBox()
        self.combo_titular.setEditable(True)
        for valor, etiqueta in opciones_lista("CuentaReceptora")(conn):
            self.combo_titular.addItem(etiqueta, valor)
        if fila.titular_cuenta_receptora and fila.titular_cuenta_receptora != "(varios)":
            self.combo_titular.setCurrentText(fila.titular_cuenta_receptora)
        self.combo_titular.setEnabled("titular_cuenta_receptora" in self._campos_habilitados)
        layout.addWidget(self.combo_titular)

        layout.addWidget(_titulo_campo("Importe"))
        self.spin_importe = _SpinMonto()
        self.spin_importe.setRange(0, 100_000_000)
        if fila.importe is not None:
            self.spin_importe.setValue(fila.importe)
        self.spin_importe.setEnabled("importe" in self._campos_habilitados)
        layout.addWidget(self.spin_importe)

        self.boton_subir_factura = QPushButton("Subir comprobante o factura")
        self.boton_subir_factura.setObjectName("botonSecundario")
        self.boton_subir_factura.clicked.connect(self._subir_factura)
        layout.addWidget(self.boton_subir_factura)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self._validar_y_aceptar)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)
        self._foco = instalar_enter_avanza_foco(
            [
                self.campo_fecha, self.campo_nombre, self.campo_cuit, self.combo_condicion_fiscal,
                self.combo_relacion, self.combo_titular, self.spin_importe, self.boton_subir_factura,
                botones.button(QDialogButtonBox.StandardButton.Ok),
            ],
            parent=self,
        )

    def _validar_y_aceptar(self) -> None:
        cuit = normalizar_cuit(self.campo_cuit.text().strip())
        if cuit and not es_cuit_valido(cuit):
            QMessageBox.warning(self, self.windowTitle(), "El CUIT no tiene el formato esperado.")
            return
        self.accept()

    def valores(self) -> dict:
        """Solo los campos HABILITADOS — uno deshabilitado no tiene un
        valor real que aplicar (ver `campos_editables_facturacion`)."""
        valores = {}
        if "fecha" in self._campos_habilitados:
            valores["fecha"] = self.campo_fecha.date().toString("yyyy-MM-dd")
        if "nombre" in self._campos_habilitados:
            valores["nombre"] = self.campo_nombre.text().strip()
        if "cuit" in self._campos_habilitados:
            valores["cuit"] = normalizar_cuit(self.campo_cuit.text().strip()) or None
        if "condicion_fiscal" in self._campos_habilitados:
            valores["condicion_fiscal"] = self.combo_condicion_fiscal.currentText().strip() or None
        if "relacion" in self._campos_habilitados:
            valores["relacion"] = self.combo_relacion.currentText().strip() or None
        if "titular_cuenta_receptora" in self._campos_habilitados:
            valores["titular_cuenta_receptora"] = self.combo_titular.currentText().strip() or None
        if "importe" in self._campos_habilitados:
            valores["importe"] = self.spin_importe.value()
        return valores

    def _subir_factura(self) -> None:
        ruta_str, _filtro = QFileDialog.getOpenFileName(self, "Subir comprobante o factura")
        if not ruta_str:
            return
        nombre = self.campo_nombre.text().strip() or self._fila.nombre_completo
        cuit = self.campo_cuit.text().strip() or self._fila.cuit
        try:
            destino = subir_factura_emitida(self.conn, self._periodo_fila, nombre, cuit, Path(ruta_str))
        except ValueError as error:
            QMessageBox.warning(self, "Subir comprobante o factura", str(error))
            return
        QMessageBox.information(self, "Subir comprobante o factura", f"Archivo guardado con éxito: {destino}")


def _opciones_busqueda(conn: sqlite3.Connection) -> list[tuple]:
    """Bug real reportado por la clienta: el CUIT se muestra SIN
    guiones acá (`cuit_sin_guiones`) a propósito — el buscador
    (`habilitar_busqueda_profesional`) filtra por cualquier parte del
    texto tipeado, número corrido, sin tener que poner el guión; si el
    texto tuviera guiones, tipear los dígitos de corrido dejaba de
    matchear en cuanto el tipeo cruzaba la posición del guión real
    ("efecto visual raro" — el desplegable perdía la coincidencia a
    mitad de tipeo). El CUIT con guión sigue viniendo de la base tal
    cual al precargar (`_precargar_desde_busqueda` lee `origen["CUIT"]`
    directo, no esta etiqueta) — "luego cuando se selecciona va con
    guión"."""
    opciones = [(None, "(elegir de la base)")]
    for p in obtener_repositorio(conn, "Profesional").listar():
        nombre = nombre_profesional_facturacion(p)
        cuit = cuit_sin_guiones(p["CUIT"])
        etiqueta = f"{nombre} - CUIT {cuit}" if cuit else (nombre or f"Profesional #{p['IdProfesional']}")
        opciones.append((("Profesional", p["IdProfesional"]), etiqueta))
    for persona in obtener_repositorio(conn, "PersonaFamilia").listar():
        cuit = cuit_sin_guiones(persona["CUIT"])
        etiqueta = f"{persona['Nombre']} - CUIT {cuit}" if cuit else persona["Nombre"]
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
        """Bug real reportado por la clienta: cargó una segunda
        transferencia para un CUIT ya facturado en otro momento desde
        "Transferencias recibidas" y, al pasar a "Facturas para
        emitir" SIN cerrar y reabrir el sistema, el acumulado seguía
        mostrando el importe viejo — solo se veía actualizado después
        de reiniciar el programa entero. Mismo motivo en los dos
        sentidos: ninguna de las dos solapas refrescaba su tabla al
        reingresar, solo al reconstruirse desde cero. `actualizar()` ya
        es el refresco NO destructivo establecido (preserva filtros,
        selección de fila, orden aplicado — a diferencia de F5/
        `reiniciar()`), así que alcanza con llamarlo acá — de paso ya
        repuebla el buscador (`_repoblar_busqueda()` es parte de
        `actualizar()`), sin necesidad de llamarla aparte."""
        super().showEvent(event)
        self.actualizar()
        self.campo_fecha.setFocus()

    def _armar_ui(self) -> None:
        # Pedido explícito de la clienta: la tabla pasa a vivir a la
        # derecha de la primera columna (antes quedaba abajo de todo el
        # formulario) — panel izquierdo de ancho fijo con la búsqueda y
        # el formulario, tabla a la derecha aprovechando el resto del
        # ancho disponible. `objectName="panelSolapa"` en el widget
        # intermedio (regla general de CLAUDE.md: cualquier contenedor
        # dentro de la solapa activa tiene que quedar del mismo tono
        # claro, no el gris default de Qt).
        #
        # Bug real reportado por la clienta: "no hay botón eliminar
        # registro" — el panel izquierdo (buscador + formulario + los
        # tres pares de botones + los cuatro filtros) nunca estuvo
        # envuelto en un `QScrollArea`, a diferencia de TODAS las demás
        # pantallas del sistema (convención de CLAUDE.md) y de las otras
        # tres solapas de casos especiales de este mismo archivo (Myrian
        # Castro/Inquilinos/Rendición IT Expert SRL, que sí lo tienen) —
        # en una ventana/resolución más chica que la usada al diseñar
        # esta solapa, el contenido no entraba completo y lo de más
        # abajo (Editar/Eliminar registro, los filtros) quedaba
        # recortado fuera del área visible, sin ninguna forma de
        # desplazarse para verlo. Mismo patrón "anidado" exacto que
        # `PantallaCRUD`/`crud_generico.py`: se envuelve TODO (panel
        # izquierdo + tabla) en un solo `QScrollArea`, la tabla sigue
        # con `stretch=1` adentro — el scroll solo aparece si de verdad
        # no entra, invisible en una ventana normal.
        layout_scroll = QVBoxLayout(self)
        layout_scroll.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout_externo = QHBoxLayout(contenido)
        panel_izquierda = QWidget()
        panel_izquierda.setObjectName("panelSolapa")
        layout = QVBoxLayout(panel_izquierda)
        layout.setContentsMargins(0, 0, 0, 0)

        # Pedido explícito de la clienta ("Transferencias recibidas"):
        # Fecha pasa a ser el primer campo del formulario (antes iba
        # después de Buscar/Agregar a la base) — coherente con que
        # también sea el primero de la cadena de foco (ver `showEvent`/
        # `reiniciar()`). El resto de los elementos que antes iban
        # arriba (Buscar + los dos botones "a la base") se corren para
        # abajo, sin cambiar su orden relativo entre ellos.
        layout.addWidget(_titulo_campo("Fecha"))
        self.campo_fecha = _campo_fecha_transferencia(self.conn)
        layout.addWidget(self.campo_fecha)
        layout.addSpacing(_ESPACIADO_EXTRA_INGRESO)
        # Pedido explícito de la clienta: el contenido de Fecha queda
        # seleccionado por completo al entrar al formulario/reiniciar la
        # cadena de foco (`showEvent`/`_crear()`/`reiniciar()`, los tres
        # puntos que le hacen `.setFocus()`) y también al hacer click
        # directamente en el campo — mismo mecanismo general de CLAUDE.md
        # ("seleccionar todo al enfocar un campo prefijado"), cubre los
        # dos casos de una sola vez sin código propio acá.
        self._foco_seleccion_fecha = instalar_seleccionar_todo_al_enfocar(self.campo_fecha, parent=self)

        layout.addWidget(_titulo_campo("Buscar profesional o persona (por CUIT o nombre)"))
        self.combo_busqueda = QComboBox()
        self.combo_busqueda.setFixedWidth(_ANCHO_CAMPO)
        habilitar_busqueda_profesional(self.combo_busqueda)
        self.combo_busqueda.activated.connect(self._precargar_desde_busqueda)
        layout.addWidget(self.combo_busqueda)

        # Pedido explícito de la clienta: "Agregar nuevo a la base" pasa
        # a ir debajo del campo de búsqueda (antes a su lado, en la
        # misma fila) — después sigue el resto del formulario. Más
        # adelante (otro pedido explícito) el botón se acorta a
        # "Agregar a la base" y queda en la mitad izquierda de la fila;
        # la mitad derecha suma "Editar de la base" (edita la
        # PersonaFamilia actualmente precargada por la búsqueda).
        fila_base = QHBoxLayout()
        # Pedido explícito de la clienta: a la mitad del ancho normal
        # de un botón, el padding horizontal default (16px) no deja
        # lugar para el texto completo sin cortarlo — se achica SOLO
        # acá (no en `estilos.py`: no es un cambio de alcance general)
        # el padding horizontal, manteniendo el mismo ancho/alto de
        # botón.
        self.boton_agregar_a_base = QPushButton("Agregar a la base")
        self.boton_agregar_a_base.setObjectName("botonSecundario")
        self.boton_agregar_a_base.setFixedWidth(_ANCHO_CAMPO // 2)
        self.boton_agregar_a_base.setFixedHeight(_ALTO_BOTON_INGRESO)
        self.boton_agregar_a_base.setStyleSheet(_ESTILO_BOTON_MEDIA_COLUMNA)
        self.boton_agregar_a_base.clicked.connect(self._agregar_a_base)
        fila_base.addWidget(self.boton_agregar_a_base)
        self.boton_editar_de_base = QPushButton("Editar de la base")
        self.boton_editar_de_base.setObjectName("botonSecundario")
        self.boton_editar_de_base.setFixedWidth(_ANCHO_CAMPO // 2)
        self.boton_editar_de_base.setFixedHeight(_ALTO_BOTON_INGRESO)
        self.boton_editar_de_base.setStyleSheet(_ESTILO_BOTON_MEDIA_COLUMNA)
        self.boton_editar_de_base.clicked.connect(self._editar_de_base)
        fila_base.addWidget(self.boton_editar_de_base)
        layout.addLayout(fila_base)
        layout.addSpacing(_ESPACIADO_EXTRA_INGRESO)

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
        # Pedido explícito de la clienta: "Estirá un poco hacia la
        # derecha el botón 'Crear' para que termine a la misma altura
        # [ancho] que el botón inferior 'Eliminar registro'" — medido
        # contra la fila de Editar/Eliminar registro: esa fila (un
        # `QHBoxLayout` anidado) termina 20px más a la derecha que un
        # botón de `_ANCHO_CAMPO` agregado directo a la columna (mismo
        # desfasaje que ya tenía la fila de Agregar/Editar a la base,
        # nunca corregido porque esos dos no tienen ningún botón de
        # ancho completo al lado para comparar).
        self.boton_crear.setFixedWidth(_ANCHO_CAMPO + 20)
        self.boton_crear.setFixedHeight(_ALTO_BOTON_INGRESO)
        self.boton_crear.clicked.connect(self._crear)
        layout.addWidget(self.boton_crear)
        layout.addSpacing(_ESPACIADO_EXTRA_INGRESO)

        # Pedido explícito de la clienta: "los botones de 'Editar
        # registro' y 'Eliminar registro' ponémelos a la par ocupando
        # la mitad del ancho como los de 'Agregar a la base' y 'Editar
        # de la base'" — mismo criterio exacto que esos dos (ancho/alto/
        # padding), para ganar lugar en la columna. Los nombres de los
        # botones coinciden con lo que hacen ("Editar registro"/
        # "Eliminar registro", en vez de "Guardar edición"/"Eliminar").
        fila_editar_eliminar = QHBoxLayout()
        self.boton_guardar_edicion = QPushButton("Editar registro")
        self.boton_guardar_edicion.setObjectName("botonSecundario")
        self.boton_guardar_edicion.setFixedWidth(_ANCHO_CAMPO // 2)
        self.boton_guardar_edicion.setFixedHeight(_ALTO_BOTON_INGRESO)
        self.boton_guardar_edicion.setStyleSheet(_ESTILO_BOTON_MEDIA_COLUMNA)
        self.boton_guardar_edicion.clicked.connect(self._guardar_edicion)
        fila_editar_eliminar.addWidget(self.boton_guardar_edicion)
        self.boton_eliminar = QPushButton("Eliminar registro")
        self.boton_eliminar.setObjectName("botonSecundario")
        self.boton_eliminar.setFixedWidth(_ANCHO_CAMPO // 2)
        self.boton_eliminar.setFixedHeight(_ALTO_BOTON_INGRESO)
        self.boton_eliminar.setStyleSheet(_ESTILO_BOTON_MEDIA_COLUMNA)
        self.boton_eliminar.clicked.connect(self._eliminar)
        fila_editar_eliminar.addWidget(self.boton_eliminar)
        layout.addLayout(fila_editar_eliminar)
        layout.addSpacing(_ESPACIADO_EXTRA_INGRESO)

        # Pedido explícito de la clienta: "Agregame tres filtros abajo
        # de los botones, Nombre, Cuit, Período" — filtros que solo
        # afectan la visualización (CLAUDE.md), ocultan filas de la
        # tabla sin tocar qué registro está seleccionado para Editar/
        # Eliminar. Una ronda posterior los fusionó en una sola fila a
        # media columna (CUIT+Período); pedido explícito más adelante:
        # "Dale el ancho del cuadro de filtro 'Filtrar por nombre' a los
        # cuadros 'Filtrar por CUIT', 'Filtrar por período' y 'Filtrar
        # por cuenta receptora'" — vuelven a ser 4 filas de ancho
        # completo, una debajo de la otra (el alto que esto suma se
        # recupera de los botones, ver `_ALTO_BOTON_INGRESO`).
        layout.addWidget(_titulo_campo("Filtrar por nombre"))
        self.filtro_nombre = QLineEdit()
        self.filtro_nombre.setFixedWidth(_ANCHO_CAMPO)
        self.filtro_nombre.textChanged.connect(self._aplicar_filtros)
        layout.addWidget(self.filtro_nombre)

        layout.addWidget(_titulo_campo("Filtrar por CUIT"))
        self.filtro_cuit = QLineEdit()
        self.filtro_cuit.setFixedWidth(_ANCHO_CAMPO)
        self.filtro_cuit.textChanged.connect(self._aplicar_filtros)
        layout.addWidget(self.filtro_cuit)

        # Pedido explícito de la clienta: "Que el filtro por período sea
        # con selector dentro de los períodos que ya están cargados en
        # la tabla, simular al selector de 'Estadísticas varias'" — a
        # diferencia de ese selector (que arma el rango COMPLETO desde
        # el período más antiguo con datos, `_opciones_periodo` de
        # `estadisticas.py`), acá alcanza con los períodos que de verdad
        # tienen algún registro cargado (`_repoblar_filtro_periodo`,
        # llamado en cada `actualizar()` — un registro nuevo puede sumar
        # un período que todavía no estaba en la lista).
        layout.addWidget(_titulo_campo("Filtrar por período"))
        self.filtro_periodo = QComboBox()
        self.filtro_periodo.setFixedWidth(_ANCHO_CAMPO)
        self.filtro_periodo.currentIndexChanged.connect(self._aplicar_filtros)
        layout.addWidget(self.filtro_periodo)

        # Pedido explícito de la clienta: "Abajo de esos dos agregame un
        # cuarto filtro por Cuenta receptora" — mismo sentinel
        # `_TODOS_LOS_TITULARES` que ya usa el filtro análogo de
        # "Listado por período".
        layout.addWidget(_titulo_campo("Filtrar por cuenta receptora"))
        self.filtro_titular = QComboBox()
        self.filtro_titular.setFixedWidth(_ANCHO_CAMPO)
        self.filtro_titular.addItem("Todos", _TODOS_LOS_TITULARES)
        for valor, etiqueta in opciones_lista("CuentaReceptora")(self.conn):
            self.filtro_titular.addItem(etiqueta, valor)
        self.filtro_titular.currentIndexChanged.connect(self._aplicar_filtros)
        layout.addWidget(self.filtro_titular)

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
        # Pedido explícito de la clienta: "Al pinchar en la tabla que
        # sea ordenable" — click en un encabezado de columna ordena
        # (Qt ya lo resuelve solo con esto, sin conectar nada a mano);
        # `actualizar()` apaga/prende esto alrededor del repoblado
        # (patrón estándar de Qt: si queda prendido mientras se llena
        # fila por fila, reordena a mitad de carga y mezcla filas a
        # medio llenar) y guarda el índice ORIGINAL de cada fila como
        # `Qt.ItemDataRole.UserRole` en la celda de Fecha — necesario
        # porque, ordenada la tabla, la posición visual de una fila ya
        # no coincide con su posición en `self._registros`
        # (`_seleccionar_fila`/`_aplicar_filtros` resuelven por ese
        # índice guardado, no por la posición visual).
        self.tabla.setSortingEnabled(True)
        # Mismo saneamiento preventivo que `_PanelListadoPorPeriodo.
        # _armar_ui` (ver su comentario para el bug real que lo motivó):
        # `setSortingEnabled(True)` deja a Qt con un indicador de orden
        # DEFAULT (columna 0, descendente) ya activo, que podría volver
        # a aplicar un sort nativo por el texto de Fecha por encima del
        # ya calculado en Python (`clave_orden_facturacion`) en algún
        # caso futuro donde dejen de coincidir — acá hoy coinciden
        # siempre (Fecha es la clave PRIMARIA de los dos, misma
        # dirección), así que no es un bug activo en esta tabla, pero se
        # limpia igual por las dudas, mismo criterio preventivo.
        self.tabla.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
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

        scroll.setWidget(contenido)
        layout_scroll.addWidget(scroll)

        self._foco = instalar_enter_avanza_foco(
            [
                self.campo_fecha, self.combo_busqueda, self.boton_agregar_a_base, self.boton_editar_de_base,
                self.campo_nombre, self.campo_cuit, self.combo_condicion_fiscal, self.combo_relacion,
                self.combo_titular, self.spin_importe, self.boton_crear, self.boton_guardar_edicion,
                self.boton_eliminar, self.filtro_nombre, self.filtro_cuit, self.filtro_periodo,
                self.filtro_titular,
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
        dialogo = _DialogoPersonaRapida(self.conn, parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            dialogo.guardar()
            self._repoblar_busqueda()
            QMessageBox.information(self, "Agregar a la base", "Persona agregada con éxito.")

    def _editar_de_base(self) -> None:
        """Pedido explícito de la clienta: "Ese botón edita en una
        persona existente alguno de esos campos y lo memoriza". Si lo
        precargado es un Profesional del espacio, pedido explícito
        aparte: "quiero que... abra un cuadro similar a de las personas
        para editar únicamente CUIT y condición fiscal" (el resto de su
        ficha se edita desde "Profesionales", no desde acá) — para una
        PersonaFamilia sigue el comportamiento de siempre."""
        if self._origen_precargado is None:
            QMessageBox.warning(
                self, "Editar de la base", "Elegí un profesional o una persona de la base con el buscador de arriba.",
            )
            return
        if self._origen_precargado[0] == "Profesional":
            id_profesional = self._origen_precargado[1]
            profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
            if profesional is None:
                return
            dialogo = _DialogoEditarCuitCondicionFiscalProfesional(self.conn, profesional, parent=self)
            if dialogo.exec() == QDialog.DialogCode.Accepted:
                dialogo.guardar()
                self._precargar_desde_busqueda(self.combo_busqueda.currentIndex())
                QMessageBox.information(self, "Editar de la base", "Profesional actualizado con éxito.")
            return
        _, id_persona = self._origen_precargado
        persona = obtener_repositorio(self.conn, "PersonaFamilia").obtener(id_persona)
        if persona is None:
            return
        dialogo = _DialogoPersonaRapida(self.conn, persona=persona, parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            dialogo.guardar()
            self._repoblar_busqueda()
            # `combo_busqueda.findData(...)` no sirve acá: cada
            # `_repoblar_busqueda()` arma tuplas `(tipo, id)` NUEVAS
            # (`_opciones_busqueda`), y la comparación de `QVariant` de
            # PySide6 para un objeto Python genérico (una tupla) es por
            # identidad, no por igualdad — nunca encontraría la recién
            # creada. Se busca a mano comparando con `==` en Python.
            indice = next(
                (i for i in range(self.combo_busqueda.count())
                 if self.combo_busqueda.itemData(i) == ("PersonaFamilia", id_persona)),
                -1,
            )
            if indice >= 0:
                self.combo_busqueda.setCurrentIndex(indice)
                self._precargar_desde_busqueda(indice)
            QMessageBox.information(self, "Editar de la base", "Persona actualizada con éxito.")

    def _repoblar_busqueda(self) -> None:
        """Bug real reportado por la clienta: "Cargué una Obra Social
        en la BD y recién la pude ver cuando sali y volví a entrar al
        sistema... Lo mismo con una paciente de Celeste" — un registro
        nuevo agregado desde "Base de datos" (otra pantalla) no
        aparecía acá hasta reiniciar TODO el programa. Se llama también
        desde `showEvent` (mismo bug y mismo criterio que `_cargar_
        combo_profesional_filtro`/`_cargar_combo_profesional_imprimir`
        de Placas), preservando la selección vigente — `findData(...)`
        no sirve acá (ver `_editar_de_base`): comparación manual."""
        dato_actual = self.combo_busqueda.currentData()
        self.combo_busqueda.blockSignals(True)
        self.combo_busqueda.clear()
        for valor, etiqueta in _opciones_busqueda(self.conn):
            self.combo_busqueda.addItem(etiqueta, valor)
        indice = next(
            (i for i in range(self.combo_busqueda.count()) if self.combo_busqueda.itemData(i) == dato_actual), 0,
        )
        self.combo_busqueda.setCurrentIndex(indice)
        self.combo_busqueda.blockSignals(False)

    def _limpiar_formulario(self) -> None:
        # Pedido explícito de la clienta: la Fecha NO se limpia acá —
        # "quiero que esa fecha quede por defecto seleccionada en ese
        # campo para la carga del próximo ítem" — queda con el último
        # valor elegido para el próximo registro. Mismo criterio para
        # Titular cuenta receptora ("Al igual que la fecha, una vez
        # cargado un registro tiene que retener la última cuenta
        # receptora para que quede precargada para la próxima carga").
        self._id_seleccionado = None
        self._origen_precargado = None
        # Pedido explícito de la clienta: "Cuando se carga un registro
        # que vuelva al campo 'Buscar profesional o persona'... y que
        # ese campo sí esté en blanco en ese momento" — a diferencia de
        # Fecha/Titular (arriba), que sí retienen su último valor, acá
        # se pide explícitamente lo contrario: volver al placeholder
        # "(elegir de la base)" (índice 0 de `_opciones_busqueda`).
        self.combo_busqueda.setCurrentIndex(0)
        self.campo_nombre.clear()
        self.campo_cuit.clear()
        self.combo_condicion_fiscal.setCurrentText("")
        self.combo_relacion.setCurrentText("")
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

    def _sincronizar_datos_con_origen(self, valores: dict) -> None:
        """Pedido explícito de la clienta: "en el caso de que [el dato]
        no [esté cargado] o que quiera modificar algo ahí, cuando pongo
        Crear el registro que el dato nuevo o el dato modificado
        ingrese a la base de datos correspondiente" — además de
        precargar desde el origen elegido en la búsqueda, CUIT/
        Condición fiscal (los dos, bug real reportado: solo se
        sincronizaba Condición fiscal) y, para una PersonaFamilia,
        también Relación ("empecé a cargar un paciente de Celeste...
        no lo memorizó") se escriben de vuelta a ese mismo origen al
        crear. No se toca ningún campo que quedó vacío en el
        formulario (no es un pedido de "borrar" el dato ya cargado)."""
        if self._origen_precargado is None:
            return
        tipo, id_origen = self._origen_precargado
        tabla = "Profesional" if tipo == "Profesional" else "PersonaFamilia"
        cambios = {}
        if valores.get("CUIT"):
            cambios["CUIT"] = valores["CUIT"]
        if valores.get("CondicionFiscal"):
            cambios["CondicionFiscal"] = valores["CondicionFiscal"]
        if tipo == "PersonaFamilia" and valores.get("Relacion"):
            cambios["Relacion"] = valores["Relacion"]
        if cambios:
            obtener_repositorio(self.conn, tabla).actualizar(id_origen, **cambios)

    def _crear(self) -> None:
        valores = self._valores_formulario()
        if valores is None:
            return
        obtener_repositorio(self.conn, "RegistroFacturacionMensual").crear(Estado="Pendiente", **valores)
        self._sincronizar_datos_con_origen(valores)
        self._limpiar_formulario()
        # Pedido explícito de la clienta: "Si ingreso un concepto con un
        # filtro activo, al terminar de ingresarlo quiero que resetee a
        # su estado original a todos los filtros en los cuales había
        # seleccionado algo" — a diferencia de Fecha/Titular cuenta
        # receptora (que sí retienen su valor, pedido explícito de otra
        # ronda), los filtros de visualización vuelven siempre a su
        # estado inicial después de Crear.
        self._resetear_filtros()
        self.actualizar()
        QMessageBox.information(self, "Ingreso de datos", "Registro creado con éxito.")
        # Pedido explícito de la clienta: "Cuando creo un registro
        # quiero que luego vuelva el foco al inicio de la cadena."
        self.campo_fecha.setFocus()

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
        try:
            obtener_repositorio(self.conn, "RegistroFacturacionMensual").eliminar(self._id_seleccionado)
        except sqlite3.IntegrityError:
            # Un registro todavía vinculado a una tabla de rastreo de caso
            # especial (Myrian Castro/Inquilinos/Rendición IT Expert SRL,
            # ver `_TABLAS_INSTANCIA_CASO_ESPECIAL`) no se puede borrar
            # directo desde acá — la FK lo bloquea (`PRAGMA foreign_keys =
            # ON`), y antes esto desaparecía en silencio (error no
            # manejado en un slot de Qt). Se avisa y se indica el camino
            # correcto: "Deshacer" en "Facturas para emitir" borra las dos
            # filas juntas (`deshacer_generacion`).
            QMessageBox.warning(
                self, "Ingreso de datos",
                "No se puede eliminar: este registro fue generado desde una solapa especial "
                "(Myrian Castro/Inquilinos/Rendición IT Expert SRL) y todavía está vinculado.\n\n"
                "Para borrarlo, usá el botón de deshacer (↩) de ese registro en 'Facturas para "
                "emitir' — ahí se elimina junto con su vínculo.",
            )
            return
        self._limpiar_formulario()
        self.actualizar()
        QMessageBox.information(self, "Ingreso de datos", "Registro eliminado con éxito.")

    def _seleccionar_fila(self) -> None:
        filas_sel = self.tabla.selectionModel().selectedRows()
        if not filas_sel:
            return
        # Con la tabla ordenable (click en encabezado), la posición
        # VISUAL de la fila ya no coincide con su posición en
        # `self._registros` — se resuelve por el índice original
        # guardado como `UserRole` en la celda de Fecha al poblar
        # (`actualizar()`), no por `filas_sel[0].row()` directo.
        indice_original = self.tabla.item(filas_sel[0].row(), self._COL_FECHA).data(Qt.ItemDataRole.UserRole)
        registro = self._registros[indice_original]
        self._id_seleccionado = registro["IdRegistroFacturacion"]
        self._origen_precargado = None
        # Pedido explícito de la clienta: "Quiero que al pinchar en un
        # registro lleve el nombre de la persona, profesional, empresa,
        # etc al campo de búsqueda en el cual se inicia el foco en la
        # solapa" — solo texto visual (el combo es editable), no implica
        # que haya un origen real vinculado (`_origen_precargado` sigue
        # en `None`, ver arriba).
        self.combo_busqueda.setCurrentText(registro["NombreCompleto"] or "")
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
        # Apagado mientras se puebla (patrón estándar de Qt): si queda
        # prendido durante el loop, reordena a mitad de carga, mezclando
        # columnas de filas todavía incompletas.
        self.tabla.setSortingEnabled(False)
        self.tabla.setRowCount(0)
        self.tabla.setRowCount(len(self._registros))
        for fila_idx, registro in enumerate(self._registros):
            item_fecha = item_centrado(_fmt_fecha_corta(registro["Fecha"]))
            # Índice ORIGINAL de esta fila en `self._registros` — con la
            # tabla ordenable, la posición visual después de un click en
            # un encabezado ya no coincide con este índice; `_seleccionar_
            # fila`/`_aplicar_filtros` lo leen de acá para saber a qué
            # registro real corresponde cada fila visual.
            item_fecha.setData(Qt.ItemDataRole.UserRole, fila_idx)
            self.tabla.setItem(fila_idx, self._COL_FECHA, item_fecha)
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
        self.tabla.setSortingEnabled(True)
        self._repoblar_filtro_periodo()
        self._aplicar_filtros()

    def _repoblar_filtro_periodo(self) -> None:
        """Repuebla el combo con los períodos que de verdad tienen
        algún registro cargado — un registro nuevo puede sumar un
        período que todavía no estaba en la lista. Conserva la
        selección vigente si ese período sigue estando (si ya no
        queda ningún registro de ese período, cae a "Todos")."""
        periodo_elegido = self.filtro_periodo.currentData() if self.filtro_periodo.count() else _TODOS_LOS_PERIODOS
        self.filtro_periodo.blockSignals(True)
        self.filtro_periodo.clear()
        self.filtro_periodo.addItem("Todos", _TODOS_LOS_PERIODOS)
        for periodo in sorted({r["Fecha"][:7] for r in self._registros if r["Fecha"]}, reverse=True):
            self.filtro_periodo.addItem(periodo, periodo)
        indice = self.filtro_periodo.findData(periodo_elegido)
        self.filtro_periodo.setCurrentIndex(indice if indice >= 0 else 0)
        self.filtro_periodo.blockSignals(False)

    def _aplicar_filtros(self) -> None:
        """Pedido explícito de la clienta: cuatro filtros (Nombre/CUIT/
        Período/Cuenta receptora) debajo de los botones — mismo
        criterio que "Filtros que solo afectan la visualización"
        (CLAUDE.md): ocultan filas de la tabla, nunca cambian qué
        registro está seleccionado para Editar/Eliminar registro."""
        nombre = _normalizar_busqueda(self.filtro_nombre.text().strip())
        cuit = self.filtro_cuit.text().strip().replace("-", "").replace(" ", "")
        periodo = self.filtro_periodo.currentData()
        titular = self.filtro_titular.currentData()
        # Recorre las filas VISUALES (0..rowCount), no `self._registros`
        # en su orden natural — con la tabla ordenable, después de un
        # click en un encabezado ya no coinciden (ver el comentario de
        # `setSortingEnabled` más arriba).
        for fila_idx in range(self.tabla.rowCount()):
            indice_original = self.tabla.item(fila_idx, self._COL_FECHA).data(Qt.ItemDataRole.UserRole)
            registro = self._registros[indice_original]
            coincide_nombre = nombre in _normalizar_busqueda(registro["NombreCompleto"] or "")
            coincide_cuit = cuit in (registro["CUIT"] or "").replace("-", "")
            coincide_periodo = periodo is _TODOS_LOS_PERIODOS or (registro["Fecha"] or "")[:7] == periodo
            coincide_titular = titular is _TODOS_LOS_TITULARES or registro["TitularCuentaReceptora"] == titular
            self.tabla.setRowHidden(
                fila_idx, not (coincide_nombre and coincide_cuit and coincide_periodo and coincide_titular),
            )

    def _resetear_filtros(self) -> None:
        self.filtro_nombre.clear()
        self.filtro_cuit.clear()
        self.filtro_periodo.setCurrentIndex(0)
        self.filtro_titular.setCurrentIndex(0)

    def reiniciar(self) -> None:
        """F5: vuelve los cuatro filtros a vacío/"Todos", el orden de
        la tabla al original (pedido explícito de la clienta: "con F5
        que devuelva todo a su estado original" — si se había
        ordenado por click en un encabezado) y el foco al principio de
        la cadena — mismo criterio que el resto del sistema (CLAUDE.md,
        "F5... reinicia desde cero")."""
        self._resetear_filtros()
        self.tabla.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.actualizar()
        self.campo_fecha.setFocus()


class _PanelListadoPorPeriodo(QWidget):
    _COL_FECHA, _COL_NOMBRE, _COL_CUIT, _COL_CONDICION_FISCAL, _COL_RELACION = 0, 1, 2, 3, 4
    _COL_TITULAR, _COL_IMPORTE, _COL_ESTADO = 5, 6, 7
    # Pedido explícito de la clienta: "Cambiamos el orden de los
    # botones al final de cada registro. 'Editar' primero, 'Facturado'
    # segundo, 'Archivar' tercero, Flecha Deshacer cuarto, 'CUIT'
    # quinto, 'Concepto' sexto". Ronda posterior: "Ubicame un botón
    # chico del tamaño de la flecha de deshacer con una 'X' entre el
    # botón 'Archivar' y el botón 'Deshacer'" — invalidar entre las dos,
    # el resto corrido una posición.
    #
    # Pedido explícito de otra ronda posterior: "para hacer la tabla
    # mas visible, mas ancho de columna, se le puede dar mas alto a la
    # fila y hacer una doble fila de botones al final de la línea para
    # ganar ese espacio de ancho y redistribuirlo en las columnas" — los
    # siete botones (antes una columna cada uno) pasan a cuatro columnas
    # de dos botones apilados cada una (la última, con uno solo), mismo
    # orden de lectura de siempre leyendo cada columna de arriba hacia
    # abajo antes de pasar a la siguiente: Editar/Facturado, Archivar/X,
    # Deshacer/CUIT, Concepto. `_armar_botones_fila` arma cada columna
    # con un `QWidget`/`QVBoxLayout` propio (ver `_contenedor_botones`);
    # `actualizar()` suma `resizeRowsToContents()` al final del
    # repoblado para que la fila crezca sola hasta el alto que esos dos
    # botones apilados necesitan, sin tener que fijar un número a mano.
    _COL_BOTONES_1, _COL_BOTONES_2, _COL_BOTONES_3, _COL_BOTONES_4 = 8, 9, 10, 11

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setObjectName("panelSolapa")
        self._filas: list[FilaFacturacion] = []
        self._fila_seleccionada: FilaFacturacion | None = None
        self._armar_ui()
        self.actualizar()
        # Pedido explícito de la clienta: "Quiero que por defecto el
        # período seleccionado sea el anterior" — mismo criterio que el
        # resto de las solapas de este formulario (índice 1, "Período
        # anterior"); F5 (`reiniciar`, más abajo) sigue siendo un caso
        # aparte, documentado ahí mismo, que vuelve a "Período actual".
        self.combo_periodo.setCurrentIndex(1)

    def showEvent(self, event) -> None:  # noqa: N802
        """Bug real reportado por la clienta: ver el comentario gemelo
        en `_PanelIngresoDatos.showEvent` — acá es el sentido que
        encontró en la práctica (una transferencia cargada en
        "Transferencias recibidas" no aparecía acumulada acá hasta
        reiniciar el sistema entero)."""
        super().showEvent(event)
        self.actualizar()
        self.combo_periodo.setFocus()

    def _armar_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Pedido explícito de la clienta: "Agregar el filtro por nombre
        # también... El orden de los filtros que quede como en la otra
        # solapa, Nombre, CUIT, Período, Cuenta receptora y luego el
        # botón de 'Exportar a PDF'" — mismo orden y mismo criterio
        # ("Filtros que solo afectan la visualización", CLAUDE.md) que
        # "Ingreso de datos".
        fila_filtros = QHBoxLayout()
        columna_nombre = QVBoxLayout()
        columna_nombre.addWidget(_titulo_campo("Nombre"))
        self.filtro_nombre = QLineEdit()
        self.filtro_nombre.setFixedWidth(_ANCHO_CAMPO_FILTRO)
        self.filtro_nombre.textChanged.connect(self._aplicar_filtros)
        columna_nombre.addWidget(self.filtro_nombre)
        fila_filtros.addLayout(columna_nombre)

        # Pedido explícito de la clienta: "Agregame el filtro de CUIT
        # también antes del botón en la solapa del listado" — filtro
        # que solo afecta la visualización (CLAUDE.md), igual criterio
        # que el de "Ingreso de datos".
        columna_cuit = QVBoxLayout()
        columna_cuit.addWidget(_titulo_campo("CUIT"))
        self.filtro_cuit = QLineEdit()
        self.filtro_cuit.setFixedWidth(_ANCHO_CAMPO_FILTRO)
        self.filtro_cuit.textChanged.connect(self._aplicar_filtros)
        columna_cuit.addWidget(self.filtro_cuit)
        fila_filtros.addLayout(columna_cuit)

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

        # Pedido explícito de la clienta: "Agregame un botón al lado de
        # 'Exportar a PDF' para duplicar un registro seleccionado que
        # diga 'Duplicar registro' por si tengo que hacer mas de una
        # factura... Recordá que al seleccionar algo de la tabla aplica
        # no a la celda sino al registro entero" — solo tiene sentido
        # para una fila MANUAL de un único movimiento (ver `_al_cambiar_
        # seleccion`); una instancia automática no tiene ningún registro
        # propio que duplicar, y una fila acumulada no tiene un único
        # movimiento al que apuntar.
        columna_duplicar = QVBoxLayout()
        columna_duplicar.addWidget(_titulo_campo(""))
        self.boton_duplicar = QPushButton("Duplicar registro")
        self.boton_duplicar.setObjectName("botonSecundario")
        self.boton_duplicar.setEnabled(False)
        self.boton_duplicar.clicked.connect(self._duplicar_registro)
        columna_duplicar.addWidget(self.boton_duplicar)
        fila_filtros.addLayout(columna_duplicar)

        # Pedido explícito de la clienta: "Agregame un check al lado del
        # nuevo botón 'Duplicar registro' por defecto desactivado, que
        # diga 'Mostrar registros anteriores' — Si está seleccionado,
        # muestra en la tabla los registros anteriores al período
        # seleccionado; si no esta seleccionado solo muestra desde el
        # período seleccionado en adelante" — ver `listar_facturacion`
        # (`incluir_anteriores`), que solo amplía las filas MANUALES (una
        # instancia automática está atada 1:1 a su propio período).
        columna_anteriores = QVBoxLayout()
        columna_anteriores.addWidget(_titulo_campo(""))
        self.check_mostrar_anteriores = QCheckBox("Mostrar registros anteriores")
        self.check_mostrar_anteriores.toggled.connect(self.actualizar)
        columna_anteriores.addWidget(self.check_mostrar_anteriores)
        fila_filtros.addLayout(columna_anteriores)

        fila_filtros.addStretch(1)
        layout.addLayout(fila_filtros)

        self.tabla = QTableWidget(0, 12)
        self.tabla.setHorizontalHeaderLabels(
            [
                "Fecha", "Nombre completo", "CUIT", "Condición fiscal", "Relación",
                "Titular cuenta receptora", "Importe", "Estado", "", "", "", "",
            ],
        )
        # Pedido explícito de la clienta: aprovechar todo el ancho
        # disponible — "Nombre completo"/"Titular cuenta receptora" se
        # estiran, el resto de las columnas de datos queda al ancho
        # justo de su contenido y las cuatro de botones (dos apilados
        # cada una) al ancho fijo del botón más ancho de su columna.
        header = self.tabla.horizontalHeader()
        for columna in (self._COL_NOMBRE, self._COL_TITULAR):
            header.setSectionResizeMode(columna, QHeaderView.ResizeMode.Stretch)
        for columna in (
            self._COL_FECHA, self._COL_CUIT, self._COL_CONDICION_FISCAL, self._COL_RELACION,
            self._COL_IMPORTE, self._COL_ESTADO,
            self._COL_BOTONES_1, self._COL_BOTONES_2, self._COL_BOTONES_3, self._COL_BOTONES_4,
        ):
            header.setSectionResizeMode(columna, QHeaderView.ResizeMode.ResizeToContents)
        # Pedido explícito de la clienta sobre "Duplicar registro":
        # "Recordá que al seleccionar algo de la tabla aplica no a la
        # celda sino al registro entero" — esta tabla no tenía ningún
        # concepto de "fila seleccionada" hasta ahora (cada botón ya
        # actuaba sobre SU propia fila); se suma selección de fila
        # completa, mismo criterio que el resto de las tablas editables
        # del sistema.
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.itemSelectionChanged.connect(self._al_cambiar_seleccion)
        # Pedido explícito de la clienta: "Al pinchar en la tabla que
        # sea ordenable" — mismo mecanismo y mismo motivo que "Ingreso
        # de datos"/"Transferencias recibidas" (ver su comentario):
        # `actualizar()` apaga/prende esto alrededor del repoblado y
        # guarda el índice ORIGINAL de cada fila como `UserRole` en la
        # celda de Fecha, porque acá además hay cuatro columnas de
        # botones por fila (`_armar_botones_fila`, que ya capturan su
        # propia `FilaFacturacion` por clausura — no dependen del
        # índice de fila y no se ven afectadas por el reordenamiento).
        self.tabla.setSortingEnabled(True)
        # Bug real encontrado al implementar el nivel de color: `setSortingEnabled(True)`
        # deja a Qt con un indicador de orden DEFAULT (columna 0,
        # descendente) ya activo, así que cada `actualizar()` siguiente
        # vuelve a aplicar ESE sort nativo (por el texto de la celda
        # Fecha) por encima del orden ya calculado en Python
        # (`clave_orden_facturas_para_emitir`) — invisible hasta ahora
        # porque el orden viejo (Fecha descendente) coincidía con el
        # default de Qt; el nuevo orden (período + nivel de color) ya
        # no coincide, así que quedaba sin aplicarse en la pantalla real
        # aunque `self._filas` ya estuviera bien ordenada (confirmado
        # armando un script aislado, comparando con y sin este fix). Se
        # limpia una sola vez acá, en la construcción —
        # `setSortIndicator(-1, ...)` no se vuelve a perder en los
        # `setSortingEnabled(False)`/`True` que hace `actualizar()` en
        # cada repoblado, así que el orden por encabezado que el usuario
        # elija después sigue funcionando exactamente igual.
        self.tabla.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        layout.addWidget(self.tabla, stretch=1)

        self._foco = instalar_enter_avanza_foco(
            [
                self.filtro_nombre, self.filtro_cuit, self.combo_periodo, self.combo_titular,
                self.boton_exportar_pdf, self.boton_duplicar, self.check_mostrar_anteriores,
            ],
            parent=self,
        )

    def reiniciar(self) -> None:
        """F5: vuelve los filtros a período anterior/Todos/vacío, y el
        orden de la tabla al original (pedido explícito de la clienta:
        "con F5 que devuelva todo a su estado original" — si se había
        ordenado por click en un encabezado) — mismo criterio que el
        resto del sistema (CLAUDE.md, "F5... reinicia desde cero,
        distinto de showEvent"). Ronda posterior: "Agregame a las
        tareas, a presionar F5... que esté seleccionado el período
        anterior, no el actual" — mismo índice 1 ("Período anterior")
        ya usado como default de `__init__` desde una ronda anterior
        ("Facturas para emitir: default período anterior")."""
        self.filtro_nombre.clear()
        self.filtro_cuit.clear()
        self.combo_periodo.setCurrentIndex(1)
        self.combo_titular.setCurrentIndex(0)
        self.check_mostrar_anteriores.setChecked(False)
        self.tabla.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.actualizar()

    def _periodo_elegido(self) -> str:
        return self.combo_periodo.currentData() or periodo_actual(self.conn)

    def _titular_elegido(self) -> str | None:
        dato = self.combo_titular.currentData()
        return None if dato is _TODOS_LOS_TITULARES else dato

    def actualizar(self) -> None:
        periodo = self._periodo_elegido()
        generar_instancias_facturacion(self.conn, periodo)
        self._filas = listar_facturacion(
            self.conn, periodo, self._titular_elegido(),
            incluir_anteriores=self.check_mostrar_anteriores.isChecked(),
        )

        # Apagado mientras se puebla, mismo motivo que "Ingreso de
        # datos" (ver su comentario de `setSortingEnabled`).
        self.tabla.setSortingEnabled(False)
        self.tabla.setRowCount(0)
        self.tabla.setRowCount(len(self._filas))
        for fila_idx, fila in enumerate(self._filas):
            item_fecha = item_centrado(_fmt_fecha_corta(fila.fecha))
            # Índice ORIGINAL de esta fila en `self._filas` — con la
            # tabla ordenable, la posición visual después de un click
            # en un encabezado ya no coincide; `_al_cambiar_seleccion`/
            # `_aplicar_filtros` lo leen de acá (los botones de cada
            # fila, en cambio, ya capturan su propia `FilaFacturacion`
            # por clausura en `_armar_botones_fila` y no lo necesitan).
            item_fecha.setData(Qt.ItemDataRole.UserRole, fila_idx)
            self.tabla.setItem(fila_idx, self._COL_FECHA, item_fecha)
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

            nivel = nivel_color_facturas_para_emitir(fila)
            fondo = QColor(_COLOR_POR_NIVEL[nivel])
            # Pedido explícito de la clienta: la fuente de los registros
            # (las filas reales de facturas, cualquier nivel de color)
            # pasa a negro — se mantiene en blanco únicamente la fila
            # sintética "Total para CF" (violeta), que no es un registro
            # propio sino un subtotal, y se lee mal en negro sobre ese
            # fondo oscuro.
            color_texto = COLOR_TEXTO_CLARO if nivel == "violeta" else COLOR_TEXTO_OSCURO
            for columna in range(self._COL_FECHA, self._COL_ESTADO + 1):
                item = self.tabla.item(fila_idx, columna)
                if item is not None:
                    item.setBackground(fondo)
                    item.setForeground(QColor(color_texto))
                    # Pedido explícito de la clienta: "un cuadro
                    # flotante cuando el cursor pasa arriba de una
                    # celda... que muestre el contenido completo de
                    # dicha celda" (sin tocar ningún ancho de columna)
                    # — aplicado a las ocho columnas de datos de esta
                    # tabla (no a las seis de botones, que no truncan
                    # nada: ya se dimensionan a su propio texto fijo).
                    if item.text():
                        item.setToolTip(item.text())
        self.tabla.setSortingEnabled(True)
        # Pedido explícito de la clienta: "se le puede dar mas alto a la
        # fila... para ganar ese espacio de ancho" — cada columna de
        # botones ahora apila dos (`_armar_botones_fila`), así que la
        # fila necesita más alto que una sola línea de texto; en vez de
        # fijar un número a mano, se la deja crecer sola hasta lo que
        # ese contenedor de dos botones necesita.
        self.tabla.resizeRowsToContents()
        self._aplicar_filtros()

    def _aplicar_filtros(self) -> None:
        """Pedido explícito de la clienta: "Agregar el filtro por
        nombre también" (se suma a CUIT, ya existente) — solo afectan
        la visualización (CLAUDE.md), no cambian sobre qué filas
        actúan los botones de cada fila (cada botón ya actúa sobre su
        propia fila, filtrada o no)."""
        nombre = _normalizar_busqueda(self.filtro_nombre.text().strip())
        cuit = self.filtro_cuit.text().strip().replace("-", "").replace(" ", "")
        # Recorre las filas VISUALES, no `self._filas` en su orden
        # natural — con la tabla ordenable, después de un click en un
        # encabezado ya no coinciden (ver el comentario de
        # `setSortingEnabled` en la construcción de la tabla).
        for fila_idx in range(self.tabla.rowCount()):
            indice_original = self.tabla.item(fila_idx, self._COL_FECHA).data(Qt.ItemDataRole.UserRole)
            fila = self._filas[indice_original]
            coincide_nombre = nombre in _normalizar_busqueda(fila.nombre_completo or "")
            coincide_cuit = cuit in (fila.cuit or "").replace("-", "")
            self.tabla.setRowHidden(fila_idx, not (coincide_nombre and coincide_cuit))

    def _al_cambiar_seleccion(self) -> None:
        """Pedido explícito de la clienta: "Duplicar registro" actúa
        sobre la fila SELECCIONADA (fila entera, no celda) — solo tiene
        sentido para una fila manual de un único movimiento (no una
        instancia automática, que no tiene ningún registro propio; no
        una fila acumulada, que no tiene un único movimiento al que
        apuntar)."""
        filas_sel = self.tabla.selectionModel().selectedRows()
        if not filas_sel:
            self._fila_seleccionada = None
        else:
            # Mismo criterio que `_aplicar_filtros`: la posición visual
            # ya no coincide con `self._filas` después de un sort por
            # encabezado — se resuelve por el índice original guardado.
            indice_original = self.tabla.item(filas_sel[0].row(), self._COL_FECHA).data(Qt.ItemDataRole.UserRole)
            self._fila_seleccionada = self._filas[indice_original] if indice_original < len(self._filas) else None
        puede_duplicar = (
            self._fila_seleccionada is not None and self._fila_seleccionada.tipo == "manual"
            and not isinstance(self._fila_seleccionada.id, list)
        )
        self.boton_duplicar.setEnabled(puede_duplicar)

    def _armar_botones_fila(self, fila_idx: int, fila: FilaFacturacion) -> None:
        def _boton(texto: str, callback) -> QPushButton:
            boton = QPushButton(texto)
            boton.setObjectName("botonSecundario")
            boton.clicked.connect(callback)
            return boton

        def _contenedor(columna: int, *botones: QPushButton) -> None:
            # Pedido explícito de la clienta: "para hacer la tabla mas
            # visible, mas ancho de columna... hacer una doble fila de
            # botones al final de la línea para ganar ese espacio de
            # ancho" — cada columna apila hasta dos botones (la última,
            # uno solo) en vez de uno por columna, mismo orden de
            # lectura de siempre leyendo de arriba hacia abajo antes de
            # pasar a la columna siguiente.
            contenedor = QWidget()
            contenido = QVBoxLayout(contenedor)
            contenido.setContentsMargins(2, 2, 2, 2)
            contenido.setSpacing(2)
            for boton in botones:
                contenido.addWidget(boton)
            self.tabla.setCellWidget(fila_idx, columna, contenedor)

        # Pedido explícito de la clienta: "Cambiamos el orden de los
        # botones... 'Editar' primero, 'Facturado' segundo, 'Archivar'
        # tercero, Flecha Deshacer cuarto, '{ícono de copiar}CUIT'
        # quinto, '{ícono de copiar}Concepto' sexto" — siempre
        # habilitado (tiene sentido cargar datos que todavía no
        # existen, no solo corregir los ya cargados).
        boton_editar = _boton("Editar", lambda _c=False, f=fila: self._editar_registro(f))
        boton_facturado = _boton("Facturado", lambda _c=False, f=fila: self._facturar(f))
        boton_facturado.setEnabled(fila.estado == "Pendiente")
        _contenedor(self._COL_BOTONES_1, boton_editar, boton_facturado)

        boton_archivar = _boton("Archivar", lambda _c=False, f=fila: self._archivar(f))
        boton_archivar.setEnabled(fila.estado == "Pendiente")
        # Pedido explícito de la clienta: "Ubicame un botón chico del
        # tamaño de la flecha de deshacer con una 'X' entre el botón
        # 'Archivar' y el botón 'Deshacer' — Ese botón archiva el
        # registro, lo manda a gris, le cambia el estado a Invalido, y
        # genera un nuevo registro... 'Total para CF'... el importe va
        # a ir acumulando" — solo tiene sentido para una fila "manual"
        # (tiene un Importe propio que acumular; una instancia "auto"
        # no lo tiene), mismo criterio de habilitado que "Facturado"/
        # "Archivar" (no corresponde invalidar algo que ya se bajó).
        # Ronda posterior: "La etiqueta del botón 'X' cambiala a
        # 'Acumular'" — mismo método/lógica, solo cambia el texto.
        boton_invalidar = _boton("Acumular", lambda _c=False, f=fila: self._invalidar(f))
        boton_invalidar.setEnabled(fila.tipo == "manual" and fila.estado == "Pendiente")
        _contenedor(self._COL_BOTONES_2, boton_archivar, boton_invalidar)

        boton_deshacer = _boton("↩", lambda _c=False, f=fila: self._deshacer(f))
        # Pedido explícito de la clienta: "Deshacer"... "tendría dos
        # funciones, deshace cuando se pone el ítem en la lista, y
        # revierte el estado cuando se baja como facturado o archivado"
        # — además del caso de siempre (fila.estado != "Pendiente"),
        # también se habilita para una fila Pendiente que haya sido
        # GENERADA automáticamente (Myrian Castro/Inquilinos/listado
        # general), para poder "ungenerarla" (ver `_deshacer`).
        boton_deshacer.setEnabled(
            fila.estado != "Pendiente" or origen_generado_automaticamente(self.conn, fila)
        )
        # "{ícono/símbolo de copiar, dos hojitas o algo así} CUIT"/
        # "Concepto" — mismo criterio del resto del sistema (texto
        # plano, sin assets de ícono nuevos, ver "↩" arriba): se
        # antepone el emoji de portapapeles al texto del botón.
        boton_cuit = _boton("📋 CUIT", lambda _c=False, f=fila: self._copiar_cuit(f))
        boton_cuit.setEnabled(bool(fila.cuit))
        _contenedor(self._COL_BOTONES_3, boton_deshacer, boton_cuit)

        boton_concepto = _boton("📋 Concepto", lambda _c=False, f=fila: self._copiar_concepto(f))
        boton_concepto.setEnabled(bool(fila.concepto_a_facturar))
        # Pedido explícito de la clienta: "Abajo del botón 'Concepto'
        # agregame uno que diga 'Importe' con el símbolo de copiar
        # también adelante... Al presionar ahí me copia el importe en
        # números, sin signo de moneda ni separadores de miles" —
        # mismo criterio que "CUIT"/"Concepto" (emoji de portapapeles
        # antepuesto, deshabilitado si no hay nada que copiar).
        boton_importe = _boton("📋 Importe", lambda _c=False, f=fila: self._copiar_importe(f))
        boton_importe.setEnabled(fila.importe is not None)
        _contenedor(self._COL_BOTONES_4, boton_concepto, boton_importe)

    def _enfocar_primera_fila(self) -> None:
        """Pedido explícito de la clienta: "Cuando un concepto de
        factura o se archiva baja como gris abajo de los verdes,
        estilo el centro de mensajería, y el foco queda en el primer
        registro de la tabla" — el reordenado en sí ya lo da gratis
        `clave_orden_facturas_para_emitir` (gris queda al final); acá
        solo hace falta mover el foco/selección al primer renglón."""
        if self.tabla.rowCount() > 0:
            self.tabla.setCurrentCell(0, self._COL_FECHA)
        self.tabla.setFocus()

    def _facturar(self, fila: FilaFacturacion) -> None:
        facturar(self.conn, fila.tipo, fila.id)
        self.actualizar()
        self._enfocar_primera_fila()
        QMessageBox.information(self, "Facturado", "Registro marcado como facturado con éxito.")

    def _archivar(self, fila: FilaFacturacion) -> None:
        motivo, confirmado = QInputDialog.getText(
            self, "Archivar", "Motivo (por qué no se facturó este registro):",
        )
        if not confirmado:
            return
        archivar(self.conn, fila.tipo, fila.id, motivo.strip() or None)
        self.actualizar()
        self._enfocar_primera_fila()
        QMessageBox.information(self, "Archivar", "Registro archivado con éxito.")

    def _invalidar(self, fila: FilaFacturacion) -> None:
        invalidar_y_acumular_total_cf(self.conn, fila.id, self._periodo_elegido())
        self.actualizar()
        self._enfocar_primera_fila()
        QMessageBox.information(
            self, "Invalidar", "Registro invalidado con éxito — el importe se acumuló en \"Total para CF\".",
        )

    def _deshacer(self, fila: FilaFacturacion) -> None:
        """Doble función pedida por la clienta: si la fila ya está
        Pendiente (fue generada automáticamente y nunca se bajó de
        nivel), "deshacer" la elimina del todo — "Generar facturas"
        la vuelve a crear si todavía corresponde. Si ya está Facturada/
        Archivada/Invalida, el comportamiento de siempre (vuelve a
        Pendiente)."""
        if fila.estado == "Pendiente":
            respuesta = QMessageBox.question(
                self, "Deshacer",
                "Este registro se generó automáticamente y todavía no se bajó de nivel — "
                "¿eliminarlo de la lista? Si todavía corresponde, \"Generar facturas\" lo vuelve a crear.",
            )
            if respuesta != QMessageBox.StandardButton.Yes:
                return
            deshacer_generacion(self.conn, fila.id)
            self.actualizar()
            self._enfocar_primera_fila()
            QMessageBox.information(self, "Deshacer", "Generación deshecha con éxito.")
            return
        deshacer(self.conn, fila.tipo, fila.id)
        self.actualizar()
        QMessageBox.information(self, "Deshacer", "Registro vuelto a dejar pendiente.")

    def _copiar_cuit(self, fila: FilaFacturacion) -> None:
        QGuiApplication.clipboard().setText(cuit_sin_guiones(fila.cuit))

    def _copiar_concepto(self, fila: FilaFacturacion) -> None:
        QGuiApplication.clipboard().setText(fila.concepto_a_facturar or "")

    def _copiar_importe(self, fila: FilaFacturacion) -> None:
        QGuiApplication.clipboard().setText(importe_sin_formato(fila.importe))

    def _editar_registro(self, fila: FilaFacturacion) -> None:
        """Pedido explícito de la clienta: el botón "Editar" (antes
        "Editar CUIT/C.F.") — "me habilite la posibilidad de editar
        cualquier dato". `periodo_fila` es el período REAL de esta fila
        (su propia Fecha para una manual; el período que esté mirando
        la pantalla para una automática, que no tiene Fecha propia) —
        lo necesita "Subir comprobante o factura" para la carpeta."""
        periodo_fila = fila.fecha[:7] if fila.fecha else self._periodo_elegido()
        dialogo = _DialogoEditarRegistroFacturacion(self.conn, fila, periodo_fila, parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            editar_registro_facturacion(self.conn, fila.tipo, fila.id, dialogo.valores())
            self.actualizar()
            QMessageBox.information(self, "Editar", "Registro actualizado con éxito.")

    def _duplicar_registro(self) -> None:
        """Pedido explícito de la clienta: "Duplicar registro"... "por
        si tengo que hacer mas de una factura. Cuando duplico me genera
        la linea y me ofrecer cargar los datos necesarios para
        completar el registro" — duplica y abre "Editar" de inmediato
        sobre la fila nueva para completar lo que haga falta
        diferenciar."""
        fila = self._fila_seleccionada
        if fila is None or fila.tipo != "manual" or isinstance(fila.id, list):
            return
        nuevo_id = duplicar_registro_manual(self.conn, fila.id)
        if nuevo_id is None:
            return
        self.actualizar()
        QMessageBox.information(self, "Duplicar registro", "Registro duplicado con éxito.")
        # `fila_facturacion_manual` arma la fila SIN pasar por la
        # acumulación por CUIT (`_acumular_manuales`) — si no, la
        # recién duplicada (mismo CUIT que la original) podría
        # aparecer ya mezclada con ella en una sola fila acumulada, sin
        # poder editarle Fecha/Importe/Titular en este momento puntual
        # (ver `campos_editables_facturacion`).
        nueva_fila = fila_facturacion_manual(self.conn, nuevo_id)
        if nueva_fila is not None:
            self._editar_registro(nueva_fila)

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


class _PanelMyrianCastro(QWidget):
    """Pedido explícito de la clienta: "A Myrian le hago dos facturas
    por mes... vos lo acomodás en base a la estética y a la
    organización de las solapas y los diseños que venimos manejando" —
    ver CLAUDE.md para la cita completa y el detalle de cada fórmula.
    Panel de un solo formulario (sin tabla — acá no hay "muchos
    registros", solo una configuración + dos conceptos calculados por
    período), mismo criterio de `QScrollArea`/`panelSolapa` que el
    resto del sistema."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setObjectName("panelSolapa")
        self._armar_ui()
        self._cargar_configuracion()
        self.combo_periodo.setCurrentIndex(1)  # "Período anterior", default al entrar (ver showEvent)

    def showEvent(self, event) -> None:  # noqa: N802
        """Pedido explícito de la clienta: "por defecto el periodo
        anterior al ingresar a cada solapa" — pero cambiar de período a
        mano, dentro de la misma visita, no tiene que perder lo ya
        calculado/editado (`actualizar()` nunca se llama solo porque se
        reingresa a la solapa, a diferencia de F5)."""
        super().showEvent(event)
        self._repoblar_combo_profesional()

    def _armar_ui(self) -> None:
        """Pedido explícito de la clienta: "Lo de abajo del botón
        calcular, reubicalo a la derecha de los elementos de la primer
        columna, dale altura a los cuadros como aprovechar el alto de la
        pantalla sin escrolear" — columna izquierda (configuración,
        ancho fijo) + columna derecha (los tres conceptos calculados,
        stretch) en vez de una única columna vertical larga."""
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout_filas = QHBoxLayout(contenido)

        columna_izquierda = QVBoxLayout()

        columna_izquierda.addWidget(_titulo_campo("Profesional"))
        self.combo_profesional = QComboBox()
        self.combo_profesional.setFixedWidth(_ANCHO_CAMPO)
        habilitar_busqueda_profesional(self.combo_profesional)
        columna_izquierda.addWidget(self.combo_profesional)

        columna_izquierda.addWidget(_titulo_campo("Período"))
        self.combo_periodo = QComboBox()
        self.combo_periodo.setFixedWidth(_ANCHO_CAMPO)
        self.combo_periodo.addItem(f"Período actual ({periodo_actual(self.conn)})", periodo_actual(self.conn))
        self.combo_periodo.addItem(
            f"Período anterior ({periodo_anterior(periodo_actual(self.conn))})",
            periodo_anterior(periodo_actual(self.conn)),
        )
        columna_izquierda.addWidget(self.combo_periodo)

        columna_izquierda.addWidget(_titulo_campo("Consultorio de referencia"))
        self.combo_consultorio = QComboBox()
        self.combo_consultorio.setFixedWidth(_ANCHO_CAMPO)
        for id_consultorio, etiqueta in opciones_consultorio(self.conn):
            self.combo_consultorio.addItem(etiqueta, id_consultorio)
        columna_izquierda.addWidget(self.combo_consultorio)

        columna_izquierda.addWidget(_titulo_campo("Día de la semana a contar"))
        self.combo_dia_semana = QComboBox()
        self.combo_dia_semana.setFixedWidth(_ANCHO_CAMPO)
        self.combo_dia_semana.addItems(opciones_dia_semana())
        columna_izquierda.addWidget(self.combo_dia_semana)

        columna_izquierda.addWidget(_titulo_campo("Cantidad de horas por día a facturar"))
        self.spin_multiplicador_concepto1 = QDoubleSpinBox()
        self.spin_multiplicador_concepto1.setFixedWidth(_ANCHO_CAMPO)
        self.spin_multiplicador_concepto1.setRange(0, 1000)
        columna_izquierda.addWidget(self.spin_multiplicador_concepto1)

        columna_izquierda.addWidget(_titulo_campo("Valor hora para la factura"))
        self.spin_valor_hora_factura = _SpinMonto()
        self.spin_valor_hora_factura.setFixedWidth(_ANCHO_CAMPO)
        self.spin_valor_hora_factura.setRange(0, 10_000_000)
        columna_izquierda.addWidget(self.spin_valor_hora_factura)

        columna_izquierda.addWidget(_titulo_campo("Multiplicador del cuadro informativo"))
        self.spin_multiplicador_info = QDoubleSpinBox()
        self.spin_multiplicador_info.setFixedWidth(_ANCHO_CAMPO)
        self.spin_multiplicador_info.setRange(0, 1000)
        columna_izquierda.addWidget(self.spin_multiplicador_info)

        columna_izquierda.addWidget(_titulo_campo("Cuenta receptora"))
        self.combo_cuenta_receptora = QComboBox()
        self.combo_cuenta_receptora.setFixedWidth(_ANCHO_CAMPO)
        self.combo_cuenta_receptora.setEditable(True)
        for valor, etiqueta in opciones_lista("CuentaReceptora")(self.conn):
            self.combo_cuenta_receptora.addItem(etiqueta, valor)
        columna_izquierda.addWidget(self.combo_cuenta_receptora)

        self.boton_guardar_configuracion = QPushButton("Guardar configuración")
        self.boton_guardar_configuracion.setObjectName("botonSecundario")
        self.boton_guardar_configuracion.setFixedWidth(_ANCHO_CAMPO)
        self.boton_guardar_configuracion.clicked.connect(self._guardar_configuracion)
        columna_izquierda.addWidget(self.boton_guardar_configuracion)

        self.boton_calcular = QPushButton("Calcular")
        self.boton_calcular.setObjectName("botonSecundario")
        self.boton_calcular.setFixedWidth(_ANCHO_CAMPO)
        self.boton_calcular.clicked.connect(self._calcular)
        columna_izquierda.addWidget(self.boton_calcular)

        columna_izquierda.addStretch(1)
        layout_filas.addLayout(columna_izquierda)

        columna_derecha = QVBoxLayout()

        fila_concepto1 = QHBoxLayout()
        columna_concepto1 = QVBoxLayout()
        columna_concepto1.addWidget(_titulo_campo("Concepto 1"))
        self.texto_concepto1 = QPlainTextEdit()
        self.texto_concepto1.setFixedHeight(150)
        columna_concepto1.addWidget(self.texto_concepto1)
        fila_concepto1.addLayout(columna_concepto1, stretch=1)
        columna_boton1 = QVBoxLayout()
        columna_boton1.addWidget(_titulo_campo(""))
        self.boton_copiar_concepto1 = QPushButton("📋")
        self.boton_copiar_concepto1.setObjectName("botonSecundario")
        self.boton_copiar_concepto1.clicked.connect(
            lambda: QGuiApplication.clipboard().setText(self.texto_concepto1.toPlainText()),
        )
        columna_boton1.addWidget(self.boton_copiar_concepto1)
        fila_concepto1.addLayout(columna_boton1)
        columna_derecha.addLayout(fila_concepto1)

        columna_derecha.addWidget(_titulo_campo("Importe Concepto 1"))
        self.spin_importe_concepto1 = _SpinMonto()
        self.spin_importe_concepto1.setFixedWidth(_ANCHO_CAMPO)
        self.spin_importe_concepto1.setRange(-10_000_000, 10_000_000)
        columna_derecha.addWidget(self.spin_importe_concepto1)

        fila_concepto2 = QHBoxLayout()
        columna_concepto2 = QVBoxLayout()
        columna_concepto2.addWidget(_titulo_campo("Concepto 2"))
        self.texto_concepto2 = QPlainTextEdit()
        self.texto_concepto2.setFixedHeight(150)
        columna_concepto2.addWidget(self.texto_concepto2)
        fila_concepto2.addLayout(columna_concepto2, stretch=1)
        columna_boton2 = QVBoxLayout()
        columna_boton2.addWidget(_titulo_campo(""))
        self.boton_copiar_concepto2 = QPushButton("📋")
        self.boton_copiar_concepto2.setObjectName("botonSecundario")
        self.boton_copiar_concepto2.clicked.connect(
            lambda: QGuiApplication.clipboard().setText(self.texto_concepto2.toPlainText()),
        )
        columna_boton2.addWidget(self.boton_copiar_concepto2)
        fila_concepto2.addLayout(columna_boton2)
        columna_derecha.addLayout(fila_concepto2)

        columna_derecha.addWidget(_titulo_campo("Importe Concepto 2"))
        self.spin_importe_concepto2 = _SpinMonto()
        self.spin_importe_concepto2.setFixedWidth(_ANCHO_CAMPO)
        self.spin_importe_concepto2.setRange(-10_000_000, 10_000_000)
        columna_derecha.addWidget(self.spin_importe_concepto2)

        fila_informativo = QHBoxLayout()
        columna_informativo = QVBoxLayout()
        columna_informativo.addWidget(_titulo_campo("Cuadro informativo"))
        self.texto_cuadro_informativo = QPlainTextEdit()
        self.texto_cuadro_informativo.setFixedHeight(100)
        columna_informativo.addWidget(self.texto_cuadro_informativo)
        fila_informativo.addLayout(columna_informativo, stretch=1)
        columna_boton_informativo = QVBoxLayout()
        columna_boton_informativo.addWidget(_titulo_campo(""))
        self.boton_copiar_informativo = QPushButton("📋")
        self.boton_copiar_informativo.setObjectName("botonSecundario")
        self.boton_copiar_informativo.clicked.connect(
            lambda: QGuiApplication.clipboard().setText(self.texto_cuadro_informativo.toPlainText()),
        )
        columna_boton_informativo.addWidget(self.boton_copiar_informativo)
        fila_informativo.addLayout(columna_boton_informativo)
        columna_derecha.addLayout(fila_informativo)

        self.boton_generar_facturas = QPushButton("Generar facturas")
        self.boton_generar_facturas.setObjectName("botonPrimario")
        self.boton_generar_facturas.setFixedWidth(_ANCHO_CAMPO)
        self.boton_generar_facturas.clicked.connect(self._generar_facturas)
        columna_derecha.addWidget(self.boton_generar_facturas)

        columna_derecha.addStretch(1)
        layout_filas.addLayout(columna_derecha, stretch=1)

        scroll.setWidget(contenido)
        layout_externo.addWidget(scroll)

        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_profesional, self.combo_periodo, self.combo_consultorio, self.combo_dia_semana,
                self.spin_multiplicador_concepto1, self.spin_valor_hora_factura, self.spin_multiplicador_info,
                self.combo_cuenta_receptora, self.boton_guardar_configuracion,
                self.boton_calcular, self.texto_concepto1, self.spin_importe_concepto1,
                self.texto_concepto2, self.spin_importe_concepto2, self.texto_cuadro_informativo,
                self.boton_generar_facturas,
            ],
            parent=self,
        )

    def _repoblar_combo_profesional(self) -> None:
        dato_actual = self.combo_profesional.currentData()
        repoblar_combo_profesional(self.combo_profesional, list(_opciones_profesional(self.conn)))
        if dato_actual is not None:
            for i in range(self.combo_profesional.count()):
                if self.combo_profesional.itemData(i) == dato_actual:
                    self.combo_profesional.setCurrentIndex(i)
                    break

    def _cargar_configuracion(self) -> None:
        self._repoblar_combo_profesional()
        config = obtener_configuracion(self.conn)
        if config["IdProfesional"]:
            for i in range(self.combo_profesional.count()):
                if self.combo_profesional.itemData(i) == config["IdProfesional"]:
                    self.combo_profesional.setCurrentIndex(i)
                    break
        if config["IdConsultorioReferencia"]:
            indice = self.combo_consultorio.findData(config["IdConsultorioReferencia"])
            if indice >= 0:
                self.combo_consultorio.setCurrentIndex(indice)
        self.combo_dia_semana.setCurrentText(config["DiaSemana"])
        self.spin_multiplicador_concepto1.setValue(config["MultiplicadorConcepto1"])
        self.spin_valor_hora_factura.setValue(config["ValorHoraFactura"])
        self.spin_multiplicador_info.setValue(config["MultiplicadorCuadroInformativo"])
        if config["CuentaReceptora"]:
            self.combo_cuenta_receptora.setCurrentText(config["CuentaReceptora"])

    def _persistir_configuracion(self) -> None:
        guardar_configuracion(
            self.conn,
            IdProfesional=self.combo_profesional.currentData(),
            IdConsultorioReferencia=self.combo_consultorio.currentData(),
            DiaSemana=self.combo_dia_semana.currentText(),
            MultiplicadorConcepto1=self.spin_multiplicador_concepto1.value(),
            ValorHoraFactura=self.spin_valor_hora_factura.value(),
            MultiplicadorCuadroInformativo=self.spin_multiplicador_info.value(),
            CuentaReceptora=self.combo_cuenta_receptora.currentText().strip() or None,
        )

    def _guardar_configuracion(self) -> None:
        self._persistir_configuracion()
        QMessageBox.information(self, "Guardar configuración", "Configuración guardada con éxito.")

    def _periodo_elegido(self) -> str:
        return self.combo_periodo.currentData() or periodo_anterior(periodo_actual(self.conn))

    def _calcular(self) -> None:
        """Pedido explícito de la clienta: "Quiero tener la opción de
        cambiar de período manteniendo lo editado en esta solapa" — acá
        es donde se recalculan los valores sugeridos a partir del
        período elegido; cambiar el combo de período por sí solo NUNCA
        pisa lo ya editado (solo este botón, acción explícita, lo
        hace)."""
        self._persistir_configuracion()
        datos = calcular_datos(self.conn, self._periodo_elegido())
        self.texto_concepto1.setPlainText(datos.texto_concepto1)
        self.spin_importe_concepto1.setValue(datos.importe_concepto1)
        self.texto_concepto2.setPlainText(datos.texto_concepto2)
        self.spin_importe_concepto2.setValue(datos.importe_concepto2)
        self.texto_cuadro_informativo.setPlainText(datos.texto_cuadro_informativo)

    def _generar_facturas(self) -> None:
        self._persistir_configuracion()
        try:
            generar_facturas(
                self.conn, self._periodo_elegido(),
                importe_concepto1=self.spin_importe_concepto1.value(),
                importe_concepto2=self.spin_importe_concepto2.value(),
            )
        except ValueError as error:
            QMessageBox.warning(self, "Generar facturas", str(error))
            return
        except Exception as error:  # noqa: BLE001
            # Pedido explícito de la clienta: "Toco el botón y no hace
            # nada, ni cartel alerta" — cualquier error, no solo los
            # esperados (`ValueError`), tiene que avisar. Un slot de Qt
            # no vuelve a propagar una excepción no atrapada, así que
            # sin este chequeo el error real quedaba invisible.
            QMessageBox.critical(self, "Generar facturas", f"No se pudieron generar las facturas:\n\n{error}")
            return
        QMessageBox.information(
            self, "Generar facturas",
            "Facturas generadas con éxito — ya están disponibles en \"Facturas para emitir\".",
        )


class _DialogoConfiguracionInquilino(QDialog):
    """"Agregar local"/"Editar local" de la solapa "Inquilinos" — un
    local comercial (`InmueblePersonal`) vinculado a un inquilino
    (`PersonaFamilia`, categoría "Inquilinos"), con su concepto/importe/
    cuenta receptora propios. `configuracion` (opcional) pasa este mismo
    diálogo a modo edición."""

    def __init__(self, conn: sqlite3.Connection, configuracion=None, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._configuracion = configuracion
        self.setWindowTitle("Editar inmueble" if configuracion is not None else "Agregar inmueble")
        layout = QVBoxLayout(self)

        layout.addWidget(_titulo_campo("Inmueble"))
        self.combo_inmueble = QComboBox()
        for id_inmueble, etiqueta in opciones_inmueble(conn):
            self.combo_inmueble.addItem(etiqueta, id_inmueble)
        self.combo_inmueble.currentIndexChanged.connect(self._al_cambiar_inmueble)
        layout.addWidget(self.combo_inmueble)

        layout.addWidget(_titulo_campo("Inquilino"))
        self.combo_inquilino = QComboBox()
        self.combo_inquilino.addItem("(sin vincular)", None)
        for id_persona, etiqueta in opciones_inquilino(conn):
            self.combo_inquilino.addItem(etiqueta, id_persona)
        layout.addWidget(self.combo_inquilino)

        layout.addWidget(_titulo_campo("Concepto a facturar"))
        self.texto_concepto = QPlainTextEdit()
        self.texto_concepto.setFixedHeight(70)
        layout.addWidget(self.texto_concepto)

        layout.addWidget(_titulo_campo("Importe"))
        self.spin_importe = _SpinMonto()
        self.spin_importe.setRange(0, 100_000_000)
        layout.addWidget(self.spin_importe)

        layout.addWidget(_titulo_campo("Cuenta receptora"))
        self.combo_cuenta_receptora = QComboBox()
        self.combo_cuenta_receptora.setEditable(True)
        for valor, etiqueta in opciones_lista("CuentaReceptora")(conn):
            self.combo_cuenta_receptora.addItem(etiqueta, valor)
        layout.addWidget(self.combo_cuenta_receptora)

        if configuracion is not None:
            indice = self.combo_inmueble.findData(configuracion.id_inmueble)
            if indice >= 0:
                self.combo_inmueble.setCurrentIndex(indice)
            indice = self.combo_inquilino.findData(configuracion.id_persona_familia)
            if indice >= 0:
                self.combo_inquilino.setCurrentIndex(indice)
            self.texto_concepto.setPlainText(configuracion.concepto_a_facturar)
            self.spin_importe.setValue(configuracion.importe)
            if configuracion.cuenta_receptora:
                self.combo_cuenta_receptora.setCurrentText(configuracion.cuenta_receptora)
        else:
            self._al_cambiar_inmueble()

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)
        self._foco = instalar_enter_avanza_foco(
            [
                self.combo_inmueble, self.combo_inquilino, self.texto_concepto, self.spin_importe,
                self.combo_cuenta_receptora, botones.button(QDialogButtonBox.StandardButton.Ok),
            ],
            parent=self,
        )

    def _al_cambiar_inmueble(self) -> None:
        """Solo precarga el concepto por defecto en un local NUEVO — en
        edición, el texto ya editado por la clienta nunca se pisa solo
        (mismo criterio que el resto del sistema: un combo que cambia
        por sí solo no reescribe un campo de texto ya cargado)."""
        if self._configuracion is not None:
            return
        id_inmueble = self.combo_inmueble.currentData()
        if id_inmueble is not None:
            self.texto_concepto.setPlainText(concepto_default_inquilino(self.conn, id_inmueble))

    def valores(self) -> dict:
        return {
            "id_inmueble": self.combo_inmueble.currentData(),
            "id_persona_familia": self.combo_inquilino.currentData(),
            "concepto_a_facturar": self.texto_concepto.toPlainText(),
            "importe": self.spin_importe.value(),
            "cuenta_receptora": self.combo_cuenta_receptora.currentText().strip() or None,
        }


class _PanelInquilinos(QWidget):
    """Pedido explícito de la clienta: "Le tengo que hacer dos facturas
    por mes a dos inquilinos, uno por cada local comercial que tengo
    cargado en el base. Se pueden agregar y sacar locales comerciales...
    vos lo acomodás en base a la estética y a la organización de las
    solapas y los diseños que venimos manejando" — ver CLAUDE.md para la
    cita completa.

    A diferencia de Myrian Castro (un solo formulario, singleton), acá
    el conjunto de locales a facturar es configurable — tabla con
    Agregar/Editar/Dar de baja (permanente, mismo criterio que "Dar de
    baja concepto" de Control de pagos) en vez de un formulario único."""

    _COL_LOCAL, _COL_INQUILINO, _COL_CONCEPTO, _COL_IMPORTE, _COL_CUENTA, _COL_ACTIVO = range(6)

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setObjectName("panelSolapa")
        self._armar_ui()
        self.actualizar()
        self.combo_periodo.setCurrentIndex(1)  # "Período anterior", default al entrar (ver showEvent)

    def showEvent(self, event) -> None:  # noqa: N802
        """Mismo criterio que "Myrian Castro": reingresar a la solapa
        refresca la tabla (puede haber cambiado desde otra pantalla,
        ej. un Inmueble nuevo en "Base de datos") pero nunca toca el
        período ya elegido ni la selección vigente."""
        super().showEvent(event)
        self.actualizar()

    def _armar_ui(self) -> None:
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout = QVBoxLayout(contenido)

        fila_botones = QHBoxLayout()
        self.boton_agregar = QPushButton("Agregar inmueble")
        self.boton_agregar.setObjectName("botonPrimario")
        self.boton_agregar.clicked.connect(self._agregar_local)
        fila_botones.addWidget(self.boton_agregar)
        self.boton_editar = QPushButton("Editar inmueble")
        self.boton_editar.setObjectName("botonSecundario")
        self.boton_editar.clicked.connect(self._editar_local)
        fila_botones.addWidget(self.boton_editar)
        self.boton_dar_de_baja = QPushButton("Dar de baja inmueble")
        self.boton_dar_de_baja.setObjectName("botonSecundario")
        self.boton_dar_de_baja.clicked.connect(self._dar_de_baja_local)
        fila_botones.addWidget(self.boton_dar_de_baja)
        layout.addLayout(fila_botones)

        self.tabla = QTableWidget(0, 6)
        self.tabla.setHorizontalHeaderLabels(
            ["Inmueble", "Inquilino", "Concepto a facturar", "Importe", "Cuenta receptora", "Activo"],
        )
        header = self.tabla.horizontalHeader()
        header.setSectionResizeMode(self._COL_CONCEPTO, QHeaderView.ResizeMode.Stretch)
        for columna in (self._COL_LOCAL, self._COL_INQUILINO, self._COL_IMPORTE, self._COL_CUENTA, self._COL_ACTIVO):
            header.setSectionResizeMode(columna, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.itemSelectionChanged.connect(self._al_cambiar_seleccion)
        # Pedido explícito de la clienta ("Dale el triple de alto a la
        # tabla", ronda anterior): el triplicado literal (`sizeHint() *
        # 3`) dejaba la tabla tan alta que el botón "Generar facturas"
        # de más abajo quedaba fuera de pantalla — pedido explícito de
        # ESTA ronda: "Reducí el alto de la tabla de manera que el
        # botón 'Generar facturas' se vea dentro de la pantalla sin
        # necesidad de escrolear". Se reemplaza por un alto fijo en
        # cantidad de filas (`_alto_para_filas`, mismo mecanismo ya
        # usado en Llaves/Reservas/IT Expert) en vez de un múltiplo del
        # alto automático — 5 filas entran cómodas sin escrolear para
        # los inmuebles ya cargados, dejando lugar debajo para el resto
        # del formulario.
        self.tabla.setFixedHeight(_alto_para_filas(self.tabla, 5))
        layout.addWidget(self.tabla)

        layout.addWidget(_titulo_campo("Período"))
        self.combo_periodo = QComboBox()
        self.combo_periodo.setFixedWidth(_ANCHO_CAMPO)
        self.combo_periodo.addItem(f"Período actual ({periodo_actual(self.conn)})", periodo_actual(self.conn))
        self.combo_periodo.addItem(
            f"Período anterior ({periodo_anterior(periodo_actual(self.conn))})",
            periodo_anterior(periodo_actual(self.conn)),
        )
        self.combo_periodo.currentIndexChanged.connect(self.actualizar)
        layout.addWidget(self.combo_periodo)

        self.boton_generar_facturas = QPushButton("Generar facturas")
        self.boton_generar_facturas.setObjectName("botonPrimario")
        self.boton_generar_facturas.setFixedWidth(_ANCHO_CAMPO)
        self.boton_generar_facturas.clicked.connect(self._generar_facturas)
        layout.addWidget(self.boton_generar_facturas)

        layout.addStretch(1)
        scroll.setWidget(contenido)
        layout_externo.addWidget(scroll)

        self._al_cambiar_seleccion()
        self._foco = instalar_enter_avanza_foco(
            [
                self.boton_agregar, self.boton_editar, self.boton_dar_de_baja, self.tabla,
                self.combo_periodo, self.boton_generar_facturas,
            ],
            parent=self,
        )

    def actualizar(self) -> None:
        self._configuraciones = listar_configuraciones(self.conn)
        self.tabla.setRowCount(0)
        periodo = self._periodo_elegido()
        for config in self._configuraciones:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            self.tabla.setItem(fila, self._COL_LOCAL, QTableWidgetItem(config.direccion))
            self.tabla.setItem(fila, self._COL_INQUILINO, QTableWidgetItem(config.nombre_inquilino or "(sin vincular)"))
            # Muestra el concepto ya resuelto contra el período elegido
            # (no la plantilla con el token "{mm-yyyy}" literal) — el
            # tooltip conserva la plantilla cruda para referencia al
            # editarlo desde "Editar local".
            item_concepto = QTableWidgetItem(texto_concepto_resuelto(config, periodo))
            item_concepto.setToolTip(config.concepto_a_facturar)
            self.tabla.setItem(fila, self._COL_CONCEPTO, item_concepto)
            self.tabla.setItem(fila, self._COL_IMPORTE, item_monto(config.importe))
            self.tabla.setItem(fila, self._COL_CUENTA, QTableWidgetItem(config.cuenta_receptora or ""))
            self.tabla.setItem(fila, self._COL_ACTIVO, item_centrado("Sí" if config.activo else "No"))
            if not config.activo:
                for columna in range(self.tabla.columnCount()):
                    self.tabla.item(fila, columna).setForeground(QColor(COLOR_GRIS))
        self._al_cambiar_seleccion()

    def _configuracion_seleccionada(self):
        filas = self.tabla.selectionModel().selectedRows() if self.tabla.selectionModel() else []
        if not filas:
            return None
        return self._configuraciones[filas[0].row()]

    def _al_cambiar_seleccion(self) -> None:
        config = self._configuracion_seleccionada()
        self.boton_editar.setEnabled(config is not None)
        self.boton_dar_de_baja.setEnabled(config is not None and config.activo)

    def _agregar_local(self) -> None:
        dialogo = _DialogoConfiguracionInquilino(self.conn, parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            agregar_configuracion(self.conn, **dialogo.valores())
            self.actualizar()
            QMessageBox.information(self, "Agregar inmueble", "Inmueble agregado con éxito.")

    def _editar_local(self) -> None:
        config = self._configuracion_seleccionada()
        if config is None:
            return
        dialogo = _DialogoConfiguracionInquilino(self.conn, configuracion=config, parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            editar_configuracion(self.conn, config.id_configuracion, **dialogo.valores())
            self.actualizar()
            QMessageBox.information(self, "Editar inmueble", "Inmueble editado con éxito.")

    def _dar_de_baja_local(self) -> None:
        config = self._configuracion_seleccionada()
        if config is None:
            return
        respuesta = QMessageBox.question(
            self, "Dar de baja inmueble",
            f"¿Dar de baja «{config.direccion}» para siempre? No se va a volver a generar en los próximos "
            "períodos (las facturas ya generadas no se tocan).",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        dar_de_baja_configuracion(self.conn, config.id_configuracion)
        self.actualizar()
        QMessageBox.information(self, "Dar de baja inmueble", "Inmueble dado de baja con éxito.")

    def _periodo_elegido(self) -> str:
        return self.combo_periodo.currentData() or periodo_anterior(periodo_actual(self.conn))

    def _generar_facturas(self) -> None:
        try:
            generar_facturas_inquilinos(self.conn, self._periodo_elegido())
        except ValueError as error:
            QMessageBox.warning(self, "Generar facturas", str(error))
            return
        except Exception as error:  # noqa: BLE001
            # Mismo criterio que "Myrian Castro" (ver ahí la cita de la
            # clienta) — nunca dejar un error sin mostrar.
            QMessageBox.critical(self, "Generar facturas", f"No se pudieron generar las facturas:\n\n{error}")
            return
        QMessageBox.information(
            self, "Generar facturas",
            "Facturas generadas con éxito — ya están disponibles en \"Facturas para emitir\".",
        )


_TEXTO_LIBRE_CONCEPTO = "Texto libre"


class _DialogoFacturaPropiaITExpert(QDialog):
    """"Agregar factura"/"Editar factura" de la tabla "Facturas
    familiares a IT Expert SRL" (solapa "Rendición IT Expert SRL") —
    Fecha/Comprobante/Emisor/CUIT emisor/Destinatario/CUIT destinatario/
    Cuenta receptora/Concepto/Importe. `factura` (opcional) pasa este
    mismo diálogo a modo edición.

    Pedido explícito de la clienta (dos rondas): Emisor como lista
    desplegable de "Miembro de la familia" (default "Marcelo Díaz");
    Concepto elegible entre los tres modelos prefijados (con "{mm-yyyy}"
    ya resuelto contra `periodo`) o un texto libre; Fecha por defecto
    el último día de `periodo`. Ronda nueva: "Cambiame el cuadro de
    diálogo... que aparezca comprobante, Emisor, CUIT emisor,
    Destinatario (por defecto IT Expert SRL), CUIT destinatario (por
    defecto el CUIT de la empresa), Cuenta receptora" — "IT Expert SRL"
    ya está cargada como `PersonaFamilia` (catálogo "Empresas y
    comercios", Relación "Empresa vinculada", con su CUIT real), así
    que Destinatario es un combo igual de criterio que Emisor
    (`opciones_destinatario`), default "IT Expert SRL" si está cargada.
    "CUIT emisor"/"CUIT destinatario" son de solo lectura — se resuelven
    EN VIVO contra la `PersonaFamilia` elegida en cada combo
    (`datos_persona_familia`), nunca se guardan por separado (mismo
    criterio ya usado en todo el sistema: el origen es la fuente de
    verdad). "Cuenta receptora" reusa la `ListaEditable` ya usada en
    toda Facturación mensual."""

    def __init__(
        self, conn: sqlite3.Connection, periodo: str, factura: sqlite3.Row | None = None, parent=None,
    ):
        super().__init__(parent)
        self.conn = conn
        self._periodo = periodo
        self.setWindowTitle("Editar factura" if factura is not None else "Agregar factura")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)

        layout.addWidget(_titulo_campo("Fecha"))
        self.campo_fecha = _campo_fecha_transferencia(conn)
        layout.addWidget(self.campo_fecha)

        layout.addWidget(_titulo_campo("Comprobante"))
        self.campo_comprobante = QLineEdit()
        layout.addWidget(self.campo_comprobante)

        layout.addWidget(_titulo_campo("Emisor"))
        self.combo_emisor = QComboBox()
        for nombre in opciones_emisor(conn):
            self.combo_emisor.addItem(nombre)
        self.combo_emisor.currentTextChanged.connect(self._al_cambiar_emisor)
        layout.addWidget(self.combo_emisor)

        layout.addWidget(_titulo_campo("CUIT emisor"))
        self.campo_cuit_emisor = QLineEdit()
        self.campo_cuit_emisor.setReadOnly(True)
        layout.addWidget(self.campo_cuit_emisor)

        layout.addWidget(_titulo_campo("Destinatario"))
        self.combo_destinatario = QComboBox()
        for nombre in opciones_destinatario(conn):
            self.combo_destinatario.addItem(nombre)
        self.combo_destinatario.currentTextChanged.connect(self._al_cambiar_destinatario)
        layout.addWidget(self.combo_destinatario)

        layout.addWidget(_titulo_campo("CUIT destinatario"))
        self.campo_cuit_destinatario = QLineEdit()
        self.campo_cuit_destinatario.setReadOnly(True)
        layout.addWidget(self.campo_cuit_destinatario)

        layout.addWidget(_titulo_campo("Cuenta receptora"))
        self.combo_cuenta_receptora = QComboBox()
        self.combo_cuenta_receptora.setEditable(True)
        for valor, etiqueta in opciones_lista("CuentaReceptora")(conn):
            self.combo_cuenta_receptora.addItem(etiqueta, valor)
        layout.addWidget(self.combo_cuenta_receptora)

        layout.addWidget(_titulo_campo("Modelo de concepto"))
        self.combo_modelo_concepto = QComboBox()
        for _clave, etiqueta, _texto in MODELOS_CONCEPTO_FACTURA_PROPIA:
            self.combo_modelo_concepto.addItem(etiqueta)
        self.combo_modelo_concepto.addItem(_TEXTO_LIBRE_CONCEPTO)
        self.combo_modelo_concepto.setCurrentText(_TEXTO_LIBRE_CONCEPTO)
        self.combo_modelo_concepto.currentIndexChanged.connect(self._al_elegir_modelo_concepto)
        layout.addWidget(self.combo_modelo_concepto)

        layout.addWidget(_titulo_campo("Concepto"))
        self.texto_concepto = QPlainTextEdit()
        self.texto_concepto.setFixedHeight(100)
        layout.addWidget(self.texto_concepto)

        layout.addWidget(_titulo_campo("Importe"))
        self.spin_importe = _SpinMonto()
        self.spin_importe.setRange(0, 100_000_000)
        layout.addWidget(self.spin_importe)

        if factura is not None:
            if factura["Fecha"]:
                self.campo_fecha.setDate(QDate.fromString(factura["Fecha"], "yyyy-MM-dd"))
            self.campo_comprobante.setText(factura["Comprobante"] or "")
            if factura["Emisor"]:
                self.combo_emisor.setCurrentText(factura["Emisor"])
            if factura["Destinatario"]:
                self.combo_destinatario.setCurrentText(factura["Destinatario"])
            if factura["CuentaReceptora"]:
                self.combo_cuenta_receptora.setCurrentText(factura["CuentaReceptora"])
            self.texto_concepto.setPlainText(factura["Concepto"] or "")
            self.spin_importe.setValue(factura["Importe"])
        else:
            anio, mes = parsear_periodo(periodo)
            self.campo_fecha.setDate(QDate.fromString(ultimo_dia_mes(anio, mes).isoformat(), "yyyy-MM-dd"))
            indice_marcelo = self.combo_emisor.findText("Marcelo Díaz")
            if indice_marcelo >= 0:
                self.combo_emisor.setCurrentIndex(indice_marcelo)
            indice_it_expert = self.combo_destinatario.findText("IT Expert SRL")
            if indice_it_expert >= 0:
                self.combo_destinatario.setCurrentIndex(indice_it_expert)
        self._al_cambiar_emisor()
        self._al_cambiar_destinatario()

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)
        self._foco = instalar_enter_avanza_foco(
            [
                self.campo_fecha, self.campo_comprobante, self.combo_emisor, self.combo_destinatario,
                self.combo_cuenta_receptora, self.combo_modelo_concepto, self.texto_concepto, self.spin_importe,
                botones.button(QDialogButtonBox.StandardButton.Ok),
            ],
            parent=self,
        )

    def _al_cambiar_emisor(self) -> None:
        """"CUIT emisor" se resuelve en vivo contra la `PersonaFamilia`
        elegida — de solo lectura, nunca se guarda por separado."""
        persona = datos_persona_familia(self.conn, self.combo_emisor.currentText().strip() or None)
        self.campo_cuit_emisor.setText((persona["CUIT"] if persona else None) or "")

    def _al_cambiar_destinatario(self) -> None:
        """"CUIT destinatario" se resuelve en vivo contra la
        `PersonaFamilia` elegida (catálogo "Empresas y comercios") — de
        solo lectura, nunca se guarda por separado."""
        persona = datos_persona_familia(self.conn, self.combo_destinatario.currentText().strip() or None)
        self.campo_cuit_destinatario.setText((persona["CUIT"] if persona else None) or "")

    def _al_elegir_modelo_concepto(self) -> None:
        """Pedido explícito de la clienta: elegir uno de los tres
        modelos PRECARGA el texto completo (con "{mm-yyyy}" ya resuelto
        contra el período de esta factura) — "Texto libre" no toca lo
        ya escrito, solo deja el campo libre para tipear. El texto en sí
        se resuelve con `resolver_plantilla` (en vez del texto de
        fábrica directo) para que una personalización guardada desde
        "Textos del sistema" se refleje acá también."""
        texto = self.combo_modelo_concepto.currentText()
        for clave, etiqueta, plantilla_default in MODELOS_CONCEPTO_FACTURA_PROPIA:
            if etiqueta == texto:
                plantilla = resolver_plantilla(self.conn, clave, plantilla_default)
                self.texto_concepto.setPlainText(texto_concepto_facturar(plantilla, self._periodo))
                return

    def valores(self) -> dict:
        return {
            "fecha": self.campo_fecha.date().toString("yyyy-MM-dd"),
            "comprobante": self.campo_comprobante.text().strip() or None,
            "emisor": self.combo_emisor.currentText().strip() or None,
            "destinatario": self.combo_destinatario.currentText().strip() or None,
            "cuenta_receptora": self.combo_cuenta_receptora.currentText().strip() or None,
            "concepto": self.texto_concepto.toPlainText().strip() or None,
            "importe": self.spin_importe.value(),
        }


_CAMPOS_MONTO_FACTURA_TERCERO = (
    ("spin_total_facturado", "Total facturado"), ("spin_iva", "IVA"), ("spin_percepcion_iva", "Percepción IVA"),
    ("spin_perc_ib_pcia", "Perc. IB Pcia"), ("spin_perc_ib_caba", "Perc. IB CABA"),
    ("spin_costo_envios", "Costo envíos"), ("spin_otros_impuestos", "Otros impuestos"),
)


class _DialogoFacturaTerceroITExpert(QDialog):
    """"Agregar factura"/"Editar factura" de la tabla "Facturas por
    compras varias hechas por Marcelo" — mismas columnas que el modelo
    en PDF que adjuntó la clienta, más "Detalle" (pedido explícito:
    "agregame luego del 'Emisor' una columna que diga 'Detalle' como
    para poner ahi lo que se está comprando", solo en esta pantalla —
    el PDF no la incluye). `factura` (opcional) pasa este mismo diálogo
    a modo edición. En un alta nueva, la Fecha arranca en el PRIMER día
    del período elegido ("En el segundo cuadro de diálogo... que la
    fecha por defecto sea el primer día del período seleccionado") —
    al revés del diálogo de factura propia, que usa el ÚLTIMO día."""

    def __init__(self, conn: sqlite3.Connection, periodo: str, factura: sqlite3.Row | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setWindowTitle("Editar factura" if factura is not None else "Agregar factura")
        layout = QVBoxLayout(self)

        layout.addWidget(_titulo_campo("Fecha"))
        self.campo_fecha = _campo_fecha_transferencia(conn)
        layout.addWidget(self.campo_fecha)

        layout.addWidget(_titulo_campo("Comprobante"))
        self.campo_comprobante = QLineEdit()
        layout.addWidget(self.campo_comprobante)

        layout.addWidget(_titulo_campo("Emisor"))
        self.campo_emisor = QLineEdit()
        layout.addWidget(self.campo_emisor)

        layout.addWidget(_titulo_campo("Detalle"))
        self.campo_detalle = QLineEdit()
        layout.addWidget(self.campo_detalle)

        for atributo, etiqueta in _CAMPOS_MONTO_FACTURA_TERCERO:
            layout.addWidget(_titulo_campo(etiqueta))
            spin = _SpinMonto()
            spin.setRange(0, 100_000_000)
            setattr(self, atributo, spin)
            layout.addWidget(spin)

        if factura is not None:
            if factura["Fecha"]:
                self.campo_fecha.setDate(QDate.fromString(factura["Fecha"], "yyyy-MM-dd"))
            self.campo_comprobante.setText(factura["Comprobante"] or "")
            self.campo_emisor.setText(factura["Emisor"] or "")
            self.campo_detalle.setText(factura["Detalle"] or "")
            self.spin_total_facturado.setValue(factura["TotalFacturado"])
            self.spin_iva.setValue(factura["IVA"])
            self.spin_percepcion_iva.setValue(factura["PercepcionIVA"])
            self.spin_perc_ib_pcia.setValue(factura["PercIBPcia"])
            self.spin_perc_ib_caba.setValue(factura["PercIBCABA"])
            self.spin_costo_envios.setValue(factura["CostoEnvios"])
            self.spin_otros_impuestos.setValue(factura["OtrosImpuestos"])
        else:
            anio, mes = parsear_periodo(periodo)
            self.campo_fecha.setDate(QDate.fromString(primer_dia_mes(anio, mes).isoformat(), "yyyy-MM-dd"))

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)
        self._foco = instalar_enter_avanza_foco(
            [
                self.campo_fecha, self.campo_comprobante, self.campo_emisor, self.campo_detalle,
                self.spin_total_facturado, self.spin_iva, self.spin_percepcion_iva, self.spin_perc_ib_pcia,
                self.spin_perc_ib_caba, self.spin_costo_envios, self.spin_otros_impuestos,
                botones.button(QDialogButtonBox.StandardButton.Ok),
            ],
            parent=self,
        )

    def valores(self) -> dict:
        return {
            "fecha": self.campo_fecha.date().toString("yyyy-MM-dd"),
            "comprobante": self.campo_comprobante.text().strip() or None,
            "emisor": self.campo_emisor.text().strip() or None,
            "detalle": self.campo_detalle.text().strip() or None,
            "total_facturado": self.spin_total_facturado.value(),
            "iva": self.spin_iva.value(),
            "percepcion_iva": self.spin_percepcion_iva.value(),
            "perc_ib_pcia": self.spin_perc_ib_pcia.value(),
            "perc_ib_caba": self.spin_perc_ib_caba.value(),
            "costo_envios": self.spin_costo_envios.value(),
            "otros_impuestos": self.spin_otros_impuestos.value(),
        }


class _EtiquetaPreviewAmpliable(QLabel):
    """Pedido explícito de la clienta sobre el cuadro de
    previsualización de "Rendición IT Expert SRL": "cuando paso el
    cursor por arriba preferentemente... que se abra un cuadro
    flotante grande que ocupe el alto de la pantalla para ver la
    imagen más grande, si luego corro el punto afuera de la imagen ahi
    ese cuadro vuelve a su estado original" — hover elegido sobre click
    (la propia clienta lo marcó como preferencia: "preferentemente...
    si no queda otra" el click). `al_entrar`/`al_salir` son callbacks
    del panel contenedor (`_mostrar_preview_ampliada`/`_ocultar_
    preview_ampliada`), sin lógica propia acá."""

    def __init__(self, al_entrar, al_salir, parent=None):
        super().__init__(parent)
        self._al_entrar = al_entrar
        self._al_salir = al_salir

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self._al_entrar()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self._al_salir()


class _PanelRendicionITExpert(QWidget):
    """Pedido explícito de la clienta: "Tengo un familiar que tiene una
    empresa... Por cada factura propia que le genero el me reintegra el
    3,5% del total facturado, y de las facturas de terceros detalladas
    el me devuelve el IVA y las distintas percepciones... Quiero
    generar algo similar [al PDF adjuntado], algo que me haga la
    cuenta, que me permita imprimirla en un archivo PDF y que a su vez
    me permita ir subiendo información y cargar comprobantes" — ver
    CLAUDE.md para la cita completa y la verificación del modelo
    adjuntado. Réplica de ese modelo: dos tablas editables (Agregar/
    Editar/Eliminar, sin "dar de baja" permanente — a diferencia de
    Inquilinos, acá no hay nada en "Facturas para emitir" que dependa
    de esto, así que eliminar de verdad no rompe ningún historial) +
    un resumen general calculado solo."""

    _COL_P_FECHA, _COL_P_COMPROBANTE, _COL_P_EMISOR, _COL_P_CONCEPTO, _COL_P_IMPORTE = range(5)
    _COL_P_COMPROBANTE_SUBIDO = 5
    (
        _COL_T_FECHA, _COL_T_COMPROBANTE, _COL_T_EMISOR, _COL_T_DETALLE, _COL_T_TOTAL, _COL_T_IVA, _COL_T_PERIVA,
        _COL_T_PIBPCIA, _COL_T_PIBCABA, _COL_T_ENVIOS, _COL_T_OTROS, _COL_T_COMPROBANTE_SUBIDO,
    ) = range(12)

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.setObjectName("panelSolapa")
        self._preview_origen: tuple[str, sqlite3.Row] | None = None
        self._armar_ui()
        self.actualizar()
        self.combo_periodo.setCurrentIndex(1)  # "Período anterior", default al entrar (ver showEvent)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.actualizar()

    def reiniciar(self) -> None:
        """F5: pedido explícito de la clienta ("Al ingresar a la solapa
        o al refrescar con F5 que por defecto el período seleccionado
        sea el anterior") — "al ingresar a la solapa" ya lo hacía
        `__init__` (índice 1, "Período anterior"); F5 no tenía ningún
        `reiniciar()` todavía (mismo criterio de CLAUDE.md, F5 ≠
        `showEvent`: F5 sí resetea, reingresar a la solapa no tiene por
        qué perder lo ya elegido)."""
        self.combo_periodo.setCurrentIndex(1)
        self.actualizar()

    def _periodo_elegido(self) -> str:
        return self.combo_periodo.currentData() or periodo_anterior(periodo_actual(self.conn))

    def _armar_ui(self) -> None:
        """Pedido explícito de la clienta: "La etiqueta 'Período' ponela
        en negrita, y abajo del selector de período ubicame el botón
        'Exportar a PDF'. A la derecha de eso ubicame el resumen
        general... y a la derecha de eso el cuadro de previsualización
        de la segunda tabla. La segunda tabla ampliala para que ocupe
        el ancho de la pantalla, y regulá el alto de las dos tablas para
        que ocupen el alto de la pantalla sin escolear. Que las dos
        tablas sean escroleables, en la primera deja la altura como
        para que se vean tres registros sin escrolear, y en la segunda
        dale el resto del alto" — fila superior de tres columnas
        (Período+Exportar / Resumen general / Previsualización) y,
        debajo, las dos tablas a ancho completo; `tabla_terceros` se
        agrega con `stretch=1` (mismo criterio que "Movimientos" de
        Llaves y otros conceptos, `_alto_para_filas`) para que reclame
        el alto que le sobra al `QScrollArea` en vez de depender de su
        propio contenido."""
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout = QVBoxLayout(contenido)

        fila_superior = QHBoxLayout()

        columna_periodo = QVBoxLayout()
        etiqueta_periodo = _titulo_campo("Período")
        etiqueta_periodo.setStyleSheet("font-weight: bold;")
        columna_periodo.addWidget(etiqueta_periodo)
        self.combo_periodo = QComboBox()
        self.combo_periodo.setFixedWidth(_ANCHO_CAMPO)
        self.combo_periodo.addItem(f"Período actual ({periodo_actual(self.conn)})", periodo_actual(self.conn))
        self.combo_periodo.addItem(
            f"Período anterior ({periodo_anterior(periodo_actual(self.conn))})",
            periodo_anterior(periodo_actual(self.conn)),
        )
        self.combo_periodo.currentIndexChanged.connect(self.actualizar)
        columna_periodo.addWidget(self.combo_periodo)
        self.boton_exportar_pdf = QPushButton("Exportar a PDF")
        self.boton_exportar_pdf.setObjectName("botonSecundario")
        self.boton_exportar_pdf.setFixedWidth(_ANCHO_CAMPO)
        self.boton_exportar_pdf.clicked.connect(self._exportar_pdf)
        columna_periodo.addWidget(self.boton_exportar_pdf)
        # Pedido explícito de la clienta: "Abajo del botón 'Exportar a
        # PDF' agregame un botón que diga 'Generar facturas'... Similar
        # comportamiento al de las solapas 'Myrian Castro' e
        # 'Inquilinos'."
        self.boton_generar_facturas = QPushButton("Generar facturas")
        self.boton_generar_facturas.setObjectName("botonPrimario")
        self.boton_generar_facturas.setFixedWidth(_ANCHO_CAMPO)
        self.boton_generar_facturas.clicked.connect(self._generar_facturas)
        columna_periodo.addWidget(self.boton_generar_facturas)
        columna_periodo.addStretch(1)
        fila_superior.addLayout(columna_periodo)

        columna_resumen = QVBoxLayout()
        columna_resumen.addWidget(_subtitulo_seccion("Resumen general"))
        fila_porcentaje = QHBoxLayout()
        fila_porcentaje.addWidget(_titulo_campo("Porcentaje facturas Marcelo"))
        self.spin_porcentaje = QDoubleSpinBox()
        self.spin_porcentaje.setRange(0, 100)
        self.spin_porcentaje.setSuffix("%")
        self.spin_porcentaje.setFixedWidth(100)
        self.spin_porcentaje.valueChanged.connect(self._guardar_porcentaje_y_recalcular)
        fila_porcentaje.addWidget(self.spin_porcentaje)
        fila_porcentaje.addStretch(1)
        columna_resumen.addLayout(fila_porcentaje)
        self.etiqueta_resumen = QLabel()
        self.etiqueta_resumen.setTextFormat(Qt.TextFormat.RichText)
        columna_resumen.addWidget(self.etiqueta_resumen)
        columna_resumen.addStretch(1)
        fila_superior.addLayout(columna_resumen, stretch=1)

        # Pedido explícito de la clienta: "algún cuadro de previsualización
        # de los comprobantes subidos si es que entra en la pantalla y no
        # rompe la estética" — cuadro chico al costado, imagen si se puede
        # o nombre de archivo si no.
        self._pixmap_preview_completo: QPixmap | None = None
        self._ventana_preview_ampliada: QLabel | None = None
        self.etiqueta_preview = _EtiquetaPreviewAmpliable(
            self._mostrar_preview_ampliada, self._ocultar_preview_ampliada,
        )
        self.etiqueta_preview.setText("Seleccioná una factura con comprobante para verlo acá.")
        self.etiqueta_preview.setFixedSize(180, 180)
        self.etiqueta_preview.setWordWrap(True)
        self.etiqueta_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.etiqueta_preview.setStyleSheet("border: 1px solid #000000; background-color: #FFFFFF;")
        fila_superior.addWidget(self.etiqueta_preview)

        layout.addLayout(fila_superior)

        layout.addWidget(_subtitulo_seccion("Facturas familiares"))
        fila_botones_propias = QHBoxLayout()
        self.boton_agregar_propia = QPushButton("Agregar factura")
        self.boton_agregar_propia.setObjectName("botonPrimario")
        self.boton_agregar_propia.clicked.connect(self._agregar_propia)
        fila_botones_propias.addWidget(self.boton_agregar_propia)
        self.boton_editar_propia = QPushButton("Editar factura")
        self.boton_editar_propia.setObjectName("botonSecundario")
        self.boton_editar_propia.clicked.connect(self._editar_propia)
        fila_botones_propias.addWidget(self.boton_editar_propia)
        self.boton_eliminar_propia = QPushButton("Eliminar factura")
        self.boton_eliminar_propia.setObjectName("botonSecundario")
        self.boton_eliminar_propia.clicked.connect(self._eliminar_propia)
        fila_botones_propias.addWidget(self.boton_eliminar_propia)
        self.boton_subir_comprobante_propia = QPushButton("Subir comprobante")
        self.boton_subir_comprobante_propia.setObjectName("botonSecundario")
        self.boton_subir_comprobante_propia.clicked.connect(self._subir_comprobante_propia)
        fila_botones_propias.addWidget(self.boton_subir_comprobante_propia)
        layout.addLayout(fila_botones_propias)

        self.tabla_propias = QTableWidget(0, 6)
        self.tabla_propias.setHorizontalHeaderLabels(
            ["Fecha", "Comprobante", "Emisor", "Concepto", "Importe", "Comprobante"],
        )
        header_propias = self.tabla_propias.horizontalHeader()
        header_propias.setSectionResizeMode(self._COL_P_CONCEPTO, QHeaderView.ResizeMode.Stretch)
        for columna in (
            self._COL_P_FECHA, self._COL_P_COMPROBANTE, self._COL_P_EMISOR, self._COL_P_IMPORTE,
            self._COL_P_COMPROBANTE_SUBIDO,
        ):
            header_propias.setSectionResizeMode(columna, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_propias.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_propias.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla_propias.itemSelectionChanged.connect(self._al_cambiar_seleccion_propia)
        # Pedido explícito de la clienta: "en la primera deja la altura
        # como para que se vean tres registros sin escrolear" (mismo
        # criterio que "Tipos"/"Accesos" de Llaves y otros conceptos).
        self.tabla_propias.setFixedHeight(_alto_para_filas(self.tabla_propias, 3))
        layout.addWidget(self.tabla_propias)

        layout.addWidget(_subtitulo_seccion("Facturas de terceros"))
        fila_botones_terceros = QHBoxLayout()
        self.boton_agregar_tercero = QPushButton("Agregar factura")
        self.boton_agregar_tercero.setObjectName("botonPrimario")
        self.boton_agregar_tercero.clicked.connect(self._agregar_tercero)
        fila_botones_terceros.addWidget(self.boton_agregar_tercero)
        self.boton_editar_tercero = QPushButton("Editar factura")
        self.boton_editar_tercero.setObjectName("botonSecundario")
        self.boton_editar_tercero.clicked.connect(self._editar_tercero)
        fila_botones_terceros.addWidget(self.boton_editar_tercero)
        self.boton_eliminar_tercero = QPushButton("Eliminar factura")
        self.boton_eliminar_tercero.setObjectName("botonSecundario")
        self.boton_eliminar_tercero.clicked.connect(self._eliminar_tercero)
        fila_botones_terceros.addWidget(self.boton_eliminar_tercero)
        self.boton_subir_comprobante_tercero = QPushButton("Subir comprobante")
        self.boton_subir_comprobante_tercero.setObjectName("botonSecundario")
        self.boton_subir_comprobante_tercero.clicked.connect(self._subir_comprobante_tercero)
        fila_botones_terceros.addWidget(self.boton_subir_comprobante_tercero)
        layout.addLayout(fila_botones_terceros)

        self.tabla_terceros = QTableWidget(0, 12)
        self.tabla_terceros.setHorizontalHeaderLabels(
            [
                "Fecha", "Comprobante", "Emisor", "Detalle", "Total facturado", "IVA", "Percepción IVA",
                "Perc. IB Pcia", "Perc. IB CABA", "Costo envíos", "Otros impuestos", "Comprobante",
            ],
        )
        header_terceros = self.tabla_terceros.horizontalHeader()
        header_terceros.setSectionResizeMode(self._COL_T_EMISOR, QHeaderView.ResizeMode.Stretch)
        header_terceros.setSectionResizeMode(self._COL_T_DETALLE, QHeaderView.ResizeMode.Stretch)
        for columna in (
            self._COL_T_FECHA, self._COL_T_COMPROBANTE, self._COL_T_TOTAL, self._COL_T_IVA, self._COL_T_PERIVA,
            self._COL_T_PIBPCIA, self._COL_T_PIBCABA, self._COL_T_ENVIOS, self._COL_T_OTROS,
            self._COL_T_COMPROBANTE_SUBIDO,
        ):
            header_terceros.setSectionResizeMode(columna, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_terceros.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_terceros.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla_terceros.itemSelectionChanged.connect(self._al_cambiar_seleccion_tercero)
        # "La segunda tabla ampliala para que ocupe el ancho de la
        # pantalla... en la segunda dale el resto del alto" — ancho
        # completo (ya no comparte fila con la previsualización, que se
        # movió arriba) y `stretch=1` para reclamar el alto sobrante.
        layout.addWidget(self.tabla_terceros, stretch=1)

        scroll.setWidget(contenido)
        layout_externo.addWidget(scroll)

        self._al_cambiar_seleccion_propia()
        self._al_cambiar_seleccion_tercero()
        self._foco = instalar_enter_avanza_foco(
            [
                # Orden de foco: arranca arriba de todo y baja — fila
                # superior primero (Período/Exportar/% en ese orden,
                # izquierda a derecha, CLAUDE.md), después las dos tablas.
                self.combo_periodo, self.boton_exportar_pdf, self.boton_generar_facturas, self.spin_porcentaje,
                self.boton_agregar_propia, self.boton_editar_propia, self.boton_eliminar_propia,
                self.boton_subir_comprobante_propia, self.tabla_propias, self.boton_agregar_tercero,
                self.boton_editar_tercero, self.boton_eliminar_tercero, self.boton_subir_comprobante_tercero,
                self.tabla_terceros,
            ],
            parent=self,
        )

    def actualizar(self) -> None:
        periodo = self._periodo_elegido()
        self._propias = listar_facturas_propias(self.conn, periodo)
        self.tabla_propias.setRowCount(0)
        for factura in self._propias:
            fila = self.tabla_propias.rowCount()
            self.tabla_propias.insertRow(fila)
            self.tabla_propias.setItem(fila, self._COL_P_FECHA, item_centrado(_fmt_fecha_corta(factura["Fecha"])))
            self.tabla_propias.setItem(fila, self._COL_P_COMPROBANTE, QTableWidgetItem(factura["Comprobante"] or ""))
            self.tabla_propias.setItem(fila, self._COL_P_EMISOR, QTableWidgetItem(factura["Emisor"] or ""))
            self.tabla_propias.setItem(fila, self._COL_P_CONCEPTO, QTableWidgetItem(factura["Concepto"] or ""))
            self.tabla_propias.setItem(fila, self._COL_P_IMPORTE, item_monto(factura["Importe"]))
            tiene_comprobante_propia = ruta_comprobante_propia_it_expert(
                self.conn, periodo, factura["Comprobante"], factura["Emisor"]
            ) is not None
            self.tabla_propias.setItem(
                fila, self._COL_P_COMPROBANTE_SUBIDO, item_centrado("Sí" if tiene_comprobante_propia else "No")
            )

        self._terceros = listar_facturas_terceros(self.conn, periodo)
        self.tabla_terceros.setRowCount(0)
        for factura in self._terceros:
            fila = self.tabla_terceros.rowCount()
            self.tabla_terceros.insertRow(fila)
            self.tabla_terceros.setItem(fila, self._COL_T_FECHA, item_centrado(_fmt_fecha_corta(factura["Fecha"])))
            self.tabla_terceros.setItem(
                fila, self._COL_T_COMPROBANTE, QTableWidgetItem(factura["Comprobante"] or "")
            )
            self.tabla_terceros.setItem(fila, self._COL_T_EMISOR, QTableWidgetItem(factura["Emisor"] or ""))
            self.tabla_terceros.setItem(fila, self._COL_T_DETALLE, QTableWidgetItem(factura["Detalle"] or ""))
            self.tabla_terceros.setItem(fila, self._COL_T_TOTAL, item_monto(factura["TotalFacturado"]))
            self.tabla_terceros.setItem(fila, self._COL_T_IVA, item_monto(factura["IVA"]))
            self.tabla_terceros.setItem(fila, self._COL_T_PERIVA, item_monto(factura["PercepcionIVA"]))
            self.tabla_terceros.setItem(fila, self._COL_T_PIBPCIA, item_monto(factura["PercIBPcia"]))
            self.tabla_terceros.setItem(fila, self._COL_T_PIBCABA, item_monto(factura["PercIBCABA"]))
            self.tabla_terceros.setItem(fila, self._COL_T_ENVIOS, item_monto(factura["CostoEnvios"]))
            self.tabla_terceros.setItem(fila, self._COL_T_OTROS, item_monto(factura["OtrosImpuestos"]))
            tiene_comprobante = ruta_comprobante_tercero_it_expert(
                self.conn, periodo, factura["Detalle"], factura["Emisor"]
            ) is not None
            self.tabla_terceros.setItem(
                fila, self._COL_T_COMPROBANTE_SUBIDO, item_centrado("Sí" if tiene_comprobante else "No")
            )

        config = obtener_configuracion_it_expert(self.conn)
        self.spin_porcentaje.blockSignals(True)
        self.spin_porcentaje.setValue(config["PorcentajeReintegro"])
        self.spin_porcentaje.blockSignals(False)
        self._recalcular_resumen()
        self._al_cambiar_seleccion_propia()
        self._al_cambiar_seleccion_tercero()

    def _recalcular_resumen(self) -> None:
        """Pedido explícito de la clienta: "La alineación de los
        importes de la cuenta realizada en la sección 'Resumen
        general' que sea a la derecha, es decir todos los importes que
        se vean bien encolumnados, los centavos arriba de los
        centavos" + "El subtitulo final que dice 'SUBTOTAL ITEMS
        ANTERIORES' pasalo a fuente blanca" — un `QLabel` RichText con
        líneas de texto de distinto largo (el mecanismo de antes) nunca
        alinea columnas de verdad; se pasa a una tabla HTML (sí
        soportada por el subconjunto RichText de Qt) con los importes
        en su propia columna `align="right"`. Fondo naranja + texto
        blanco de la fila final, mismo criterio exacto que ya tiene esa
        misma fila en el PDF (`COLOR_NARANJA` == `COLOR_NIVEL_2` del
        PDF)."""
        resumen = calcular_resumen(self.conn, self._periodo_elegido())
        self._resumen = resumen
        porcentaje = f"{resumen.porcentaje_reintegro:g}".replace(".", ",")
        filas = [
            (f"Porcentaje facturas Marcelo ({porcentaje}%):", resumen.monto_reintegro_propias),
            ("Total IVA en compras varias en general:", resumen.total_iva),
            ("Total percepciones de IVA en compras varias en general:", resumen.total_percepcion_iva),
            ("Total percepciones de IB Provincia en compras varias en general:", resumen.total_perc_ib_pcia),
            ("Total percepciones de IB CABA en compras varias en general:", resumen.total_perc_ib_caba),
        ]
        filas_html = "".join(
            f'<tr><td>{etiqueta}</td><td align="right">{formatear_moneda(monto)}</td></tr>'
            for etiqueta, monto in filas
        )
        fila_subtotal = (
            f'<tr bgcolor="{COLOR_NARANJA}">'
            '<td><b><span style="color:#FFFFFF;">SUBTOTAL ITEMS ANTERIORES</span></b></td>'
            f'<td align="right"><b><span style="color:#FFFFFF;">{formatear_moneda(resumen.subtotal)}</span>'
            "</b></td></tr>"
        )
        self.etiqueta_resumen.setText(f'<table cellspacing="4">{filas_html}{fila_subtotal}</table>')

    def _guardar_porcentaje_y_recalcular(self) -> None:
        guardar_configuracion_it_expert(self.conn, PorcentajeReintegro=self.spin_porcentaje.value())
        self._recalcular_resumen()

    def _factura_propia_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla_propias.selectionModel().selectedRows() if self.tabla_propias.selectionModel() else []
        if not filas:
            return None
        return self._propias[filas[0].row()]

    def _al_cambiar_seleccion_propia(self) -> None:
        factura = self._factura_propia_seleccionada()
        hay_seleccion = factura is not None
        self.boton_editar_propia.setEnabled(hay_seleccion)
        self.boton_eliminar_propia.setEnabled(hay_seleccion)
        self.boton_subir_comprobante_propia.setEnabled(hay_seleccion)
        if hay_seleccion:
            self._preview_origen = ("propia", factura)
            self._actualizar_preview()
        elif self._factura_tercero_seleccionada() is None:
            self._preview_origen = None
            self._actualizar_preview()

    def _factura_tercero_seleccionada(self) -> sqlite3.Row | None:
        filas = self.tabla_terceros.selectionModel().selectedRows() if self.tabla_terceros.selectionModel() else []
        if not filas:
            return None
        return self._terceros[filas[0].row()]

    def _al_cambiar_seleccion_tercero(self) -> None:
        factura = self._factura_tercero_seleccionada()
        hay_seleccion = factura is not None
        self.boton_editar_tercero.setEnabled(hay_seleccion)
        self.boton_eliminar_tercero.setEnabled(hay_seleccion)
        self.boton_subir_comprobante_tercero.setEnabled(hay_seleccion)
        if hay_seleccion:
            self._preview_origen = ("tercero", factura)
            self._actualizar_preview()
        elif self._factura_propia_seleccionada() is None:
            self._preview_origen = None
            self._actualizar_preview()

    def _ruta_comprobante_previsualizado(self) -> Path | None:
        if self._preview_origen is None:
            return None
        tipo, factura = self._preview_origen
        if tipo == "propia":
            return ruta_comprobante_propia_it_expert(
                self.conn, self._periodo_elegido(), factura["Comprobante"], factura["Emisor"]
            )
        return ruta_comprobante_tercero_it_expert(
            self.conn, self._periodo_elegido(), factura["Detalle"], factura["Emisor"]
        )

    def _actualizar_preview(self) -> None:
        """Pedido explícito de la clienta: "En el cuadro de
        previsualización no estoy pudiendo ver el contenido de un PDF
        que subí a modo prueba, chequear." — bug real: esta función
        solo intentaba `QPixmap(ruta)` (nunca funciona para un PDF, Qt
        no lo decodifica como imagen) y caía directo al fallback de
        nombre de archivo. Fix: para un PDF, usa `_pixmap_primera_
        pagina_pdf` (mismo helper ya usado por "Archivos varios"/
        Profesionales para miniaturas de PDF vía PyMuPDF) antes de caer
        al nombre de archivo.

        `self._preview_origen` (("propia"|"tercero", fila) o `None`)
        refleja cuál de las dos tablas cambió su selección por última
        vez — pedido explícito: "arriba de la tabla 'Facturas
        familiares'... el botón de 'Subir comprobante' con el mismo
        comportamiento", así que el cuadro de previsualización, antes
        exclusivo de "Facturas de terceros", ahora sirve a las dos."""
        self._pixmap_preview_completo = None
        if self._preview_origen is None:
            self.etiqueta_preview.setPixmap(QPixmap())
            self.etiqueta_preview.setText("Seleccioná una factura con comprobante para verlo acá.")
            return
        ruta = self._ruta_comprobante_previsualizado()
        if ruta is None:
            self.etiqueta_preview.setPixmap(QPixmap())
            self.etiqueta_preview.setText("Sin comprobante subido.")
            return
        pixmap = None
        if es_imagen(str(ruta)):
            pixmap = QPixmap(str(ruta))
            if pixmap.isNull():
                pixmap = None
        elif ruta.suffix.lower() == ".pdf":
            pixmap = _pixmap_primera_pagina_pdf(str(ruta))
        if pixmap is not None:
            self._pixmap_preview_completo = pixmap
            self.etiqueta_preview.setText("")
            self.etiqueta_preview.setPixmap(
                pixmap.scaled(
                    self.etiqueta_preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            return
        self.etiqueta_preview.setPixmap(QPixmap())
        self.etiqueta_preview.setText(f"Comprobante:\n{ruta.name}")

    def _mostrar_preview_ampliada(self) -> None:
        """Pedido explícito de la clienta: "cuando paso el cursor por
        arriba... que se abra un cuadro flotante grande que ocupe el
        alto de la pantalla para ver la imagen más grande" — usa el
        pixmap COMPLETO guardado por `_actualizar_preview` (no la
        versión ya achicada a 180x180 del cuadro chico, que perdería
        calidad al agrandarla)."""
        if self._pixmap_preview_completo is None:
            return
        pantalla = QGuiApplication.screenAt(self.etiqueta_preview.mapToGlobal(QPoint(0, 0)))
        pantalla = pantalla or QGuiApplication.primaryScreen()
        if pantalla is None:
            return
        geometria = pantalla.availableGeometry()
        alto_ventana = int(geometria.height() * 0.9)
        ventana = QLabel()
        ventana.setWindowFlags(Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        ventana.setStyleSheet("background-color: #FFFFFF; border: 2px solid #000000;")
        ventana.setPixmap(
            self._pixmap_preview_completo.scaledToHeight(alto_ventana, Qt.TransformationMode.SmoothTransformation)
        )
        ventana.adjustSize()
        # Centrada en la pantalla, no pegada al cuadro chico — si se
        # superpusiera con él, el cursor "saldría" del cuadro chico en
        # cuanto la ventana grande aparece encima, disparando `leaveEvent`
        # y cerrándola de inmediato.
        ventana.move(
            geometria.center().x() - ventana.width() // 2, geometria.center().y() - ventana.height() // 2,
        )
        ventana.show()
        self._ventana_preview_ampliada = ventana

    def _ocultar_preview_ampliada(self) -> None:
        """"si luego corro el punto afuera de la imagen ahi ese cuadro
        vuelve a su estado original"."""
        if self._ventana_preview_ampliada is not None:
            self._ventana_preview_ampliada.close()
            self._ventana_preview_ampliada = None

    def _agregar_propia(self) -> None:
        dialogo = _DialogoFacturaPropiaITExpert(self.conn, self._periodo_elegido(), parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            agregar_factura_propia(self.conn, self._periodo_elegido(), **dialogo.valores())
            self.actualizar()
            QMessageBox.information(self, "Agregar factura", "Factura agregada con éxito.")

    def _editar_propia(self) -> None:
        factura = self._factura_propia_seleccionada()
        if factura is None:
            return
        dialogo = _DialogoFacturaPropiaITExpert(self.conn, self._periodo_elegido(), factura=factura, parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            editar_factura_propia(self.conn, factura["IdFacturaPropiaITExpert"], **dialogo.valores())
            self.actualizar()
            QMessageBox.information(self, "Editar factura", "Factura editada con éxito.")

    def _eliminar_propia(self) -> None:
        factura = self._factura_propia_seleccionada()
        if factura is None:
            return
        respuesta = QMessageBox.question(self, "Eliminar factura", "¿Eliminar esta factura?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        eliminar_factura_propia(self.conn, factura["IdFacturaPropiaITExpert"])
        self.actualizar()
        QMessageBox.information(self, "Eliminar factura", "Factura eliminada con éxito.")

    def _agregar_tercero(self) -> None:
        dialogo = _DialogoFacturaTerceroITExpert(self.conn, self._periodo_elegido(), parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            agregar_factura_tercero(self.conn, self._periodo_elegido(), **dialogo.valores())
            self.actualizar()
            QMessageBox.information(self, "Agregar factura", "Factura agregada con éxito.")

    def _editar_tercero(self) -> None:
        factura = self._factura_tercero_seleccionada()
        if factura is None:
            return
        dialogo = _DialogoFacturaTerceroITExpert(self.conn, self._periodo_elegido(), factura=factura, parent=self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            editar_factura_tercero(self.conn, factura["IdFacturaTerceroITExpert"], **dialogo.valores())
            self.actualizar()
            QMessageBox.information(self, "Editar factura", "Factura editada con éxito.")

    def _eliminar_tercero(self) -> None:
        factura = self._factura_tercero_seleccionada()
        if factura is None:
            return
        respuesta = QMessageBox.question(self, "Eliminar factura", "¿Eliminar esta factura?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        eliminar_factura_tercero(self.conn, factura["IdFacturaTerceroITExpert"])
        self.actualizar()
        QMessageBox.information(self, "Eliminar factura", "Factura eliminada con éxito.")

    def _reseleccionar_propia(self, id_factura: int) -> None:
        """Mismo criterio que `_reseleccionar_tercero` — reusado
        después de "Subir comprobante" sobre "Facturas familiares"."""
        for fila, factura in enumerate(self._propias):
            if factura["IdFacturaPropiaITExpert"] == id_factura:
                self.tabla_propias.selectRow(fila)
                return

    def _reseleccionar_tercero(self, id_factura: int) -> None:
        """`actualizar()` reconstruye la tabla entera (`setRowCount(0)`
        + reinsertar), lo que pierde la selección vigente — reusado
        después de "Subir comprobante" para que la Vista previa del
        comprobante recién subido se vea de inmediato, sin que la
        clienta tenga que volver a clickear la fila."""
        for fila, factura in enumerate(self._terceros):
            if factura["IdFacturaTerceroITExpert"] == id_factura:
                self.tabla_terceros.selectRow(fila)
                return

    def _subir_comprobante_propia(self) -> None:
        """Pedido explícito de la clienta: "que los botones de arriba
        de la tabla 'Facturas familiares' sean los mismos e iguales
        que los que están arriba de 'Facturas de terceros'... agregá
        el botón de 'Subir comprobante' con el mismo comportamiento
        arriba de la primer tabla"."""
        factura = self._factura_propia_seleccionada()
        if factura is None:
            return
        ruta_str, _filtro = QFileDialog.getOpenFileName(self, "Subir comprobante")
        if not ruta_str:
            return
        id_factura = factura["IdFacturaPropiaITExpert"]
        subir_comprobante_propia_it_expert(
            self.conn, self._periodo_elegido(), factura["Comprobante"], factura["Emisor"], Path(ruta_str)
        )
        self.actualizar()
        self._reseleccionar_propia(id_factura)
        QMessageBox.information(self, "Subir comprobante", "Comprobante subido con éxito.")

    def _subir_comprobante_tercero(self) -> None:
        factura = self._factura_tercero_seleccionada()
        if factura is None:
            return
        ruta_str, _filtro = QFileDialog.getOpenFileName(self, "Subir comprobante")
        if not ruta_str:
            return
        id_factura = factura["IdFacturaTerceroITExpert"]
        subir_comprobante_tercero_it_expert(
            self.conn, self._periodo_elegido(), factura["Detalle"], factura["Emisor"], Path(ruta_str)
        )
        self.actualizar()
        self._reseleccionar_tercero(id_factura)
        QMessageBox.information(self, "Subir comprobante", "Comprobante subido con éxito.")

    def _exportar_pdf(self) -> None:
        try:
            directorio = carpeta_rendicion_it_expert(self.conn, self._periodo_elegido())
        except ValueError as error:
            QMessageBox.warning(self, "Exportar a PDF", str(error))
            return
        ruta = generar_pdf_rendicion_it_expert(
            self._periodo_elegido(), self._propias, self._terceros, self._resumen, str(directorio),
        )
        QMessageBox.information(self, "Exportar a PDF", f"PDF generado con éxito: {ruta}")

    def _generar_facturas(self) -> None:
        """Pedido explícito de la clienta: "Similar comportamiento al
        de las solapas 'Myrian Castro' e 'Inquilinos'... que pase
        todas las facturas y no solo una, si por un bug se pasó algo
        que quedó mal y luego se corrige que ese registro mal
        generado se pueda revertir" — mismo criterio defensivo (ver
        las otras dos solapas): cualquier excepción, no solo
        `ValueError`, se muestra en un cartel en vez de quedar en
        silencio."""
        try:
            generar_facturas_it_expert(self.conn, self._periodo_elegido())
        except ValueError as error:
            QMessageBox.warning(self, "Generar facturas", str(error))
            return
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, "Generar facturas", f"No se pudieron generar las facturas:\n\n{error}")
            return
        QMessageBox.information(
            self, "Generar facturas",
            "Facturas generadas con éxito — ya están disponibles en \"Facturas para emitir\".",
        )


class PantallaFacturacionMensual(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QVBoxLayout(self)
        titulo = QLabel("Facturación mensual".upper())
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        # Pedido explícito de la clienta: "Le cambiamos el nombre a
        # 'Facturas para emitir', y la ponemos en primer lugar en el
        # formulario" + "Cambiale el nombre a la solapa [Ingreso de
        # datos], que diga 'Transferencias recibidas'" — las variables
        # Python (`panel_ingreso_datos`/`panel_listado_periodo`) se
        # dejan sin tocar, solo el texto visible y el orden de las
        # solapas.
        self.panel_listado_periodo = _PanelListadoPorPeriodo(conn)
        self.pestanas.addTab(self.panel_listado_periodo, "Facturas para emitir")
        self.panel_ingreso_datos = _PanelIngresoDatos(conn)
        self.pestanas.addTab(self.panel_ingreso_datos, "Transferencias recibidas")
        # Pedido explícito de la clienta: "Formulario 'Facturación
        # mensual', nueva solapa 'Myrian Castro'" — caso de facturación
        # individualizado, al final de las solapas existentes.
        self.panel_myrian_castro = _PanelMyrianCastro(conn)
        self.pestanas.addTab(self.panel_myrian_castro, "Myrian Castro")
        # Pedido explícito de la clienta: "Formulario 'Facturación
        # mensual', nueva solapa 'Inquilinos'" — mismo criterio de "caso
        # especial al final", después de Myrian Castro.
        self.panel_inquilinos = _PanelInquilinos(conn)
        self.pestanas.addTab(self.panel_inquilinos, "Inquilinos")
        # Pedido explícito de la clienta: "Formulario 'Facturación
        # mensual', nueva solapa 'Rendición IT Expert SRL'" — tercer y
        # último caso especial de esta ronda, al final de todas.
        self.panel_rendicion_it_expert = _PanelRendicionITExpert(conn)
        self.pestanas.addTab(self.panel_rendicion_it_expert, "Rendición IT Expert SRL")
        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)

    def reiniciar(self) -> None:
        """F5: delega en la solapa activa — mismo criterio que el resto
        de las pantallas compuestas del sistema."""
        panel = self.pestanas.currentWidget()
        reiniciar = getattr(panel, "reiniciar", None)
        if reiniciar is not None:
            reiniciar()
