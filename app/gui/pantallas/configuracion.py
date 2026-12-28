"""Configuración general (F01, sección 3.28): única fila de la tabla
Configuracion — pantalla de formulario simple en vez del CRUD genérico de
lista, porque no tiene sentido crear/eliminar filas de esta tabla.

Revisión "uno por uno" (ver CLAUDE.md): pasó de un `QFormLayout` plano
con los 30 campos seguidos, uno abajo del otro, a formato solapa con 5
pestañas temáticas (agrupamiento a criterio propio, aprobado por la
clienta — "cualquier cosa se reevalúa más adelante"). El botón "Guardar"
queda FUERA del `QTabWidget`, compartido por las cinco solapas (guarda
todos los campos juntos, no solo los de la pestaña visible — sigue
siendo una única fila de configuración).

Segunda vuelta sobre esta misma pantalla: los campos numéricos pasaron
de `QLineEdit` con parseo manual a `float` a `QSpinBox`/`QDoubleSpinBox`
(no hay forma de dejarlos en un estado inválido); "Fecha ficticia" pasó
al mismo selector de calendario que el resto del sistema
("Selectores y fecha"); "Ruta del logo"/"Carpeta base de archivos"/
"Carpeta de backup" suman un botón "Elegir" que abre el selector nativo
de archivo/carpeta en vez de tipear la ruta a mano.

Reordenamiento de formularios (Excel de la clienta): se suma una solapa
más, "Bloques rígidos" (`_PanelBloquesRigidos`, importado desde
`bloques_rigidos.py` — antes una pantalla propia del menú), insertada
entre "Grilla y ocupación" y "Valores y liquidación". A diferencia de
las demás solapas (todas `_PanelCampos` sobre campos simples de
`Configuracion`), esta es un catálogo completo con su propia cadena de
foco Enter/Tab (Buscar → Nuevo → Editar → Eliminar) que no tiene nada
que ver con el botón "Guardar" compartido — `_actualizar_cadena_foco`
salta esa solapa (un `None` en `self._paneles` en esa posición marca
"esta solapa arma la suya propia", mismo criterio que Gastos operativos
con `instalar_foco=False`)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from PySide6.QtCore import QDate, QLocale, Qt, QTimer
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.gui.main_window import Seccion
from app.gui.pantallas.bloques_rigidos import _PanelBloquesRigidos
from app.gui.pantallas.porcentajes_fecha_especial import _PanelPorcentajesTipoFechaEspecial
from app.gui.widgets.fecha import aplicar_color_sabado_negro, instalar_flechas_cambian_fecha_completa
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.procesando import Procesando
from app.negocio.archivos_generados import (
    eliminar_sonido_evento,
    listar_sonidos_evento,
    renombrar_carpeta_espacio,
    subir_sonido_evento,
)
from app.negocio.dias import periodo_actual
from app.negocio.formato import formatear_moneda, parsear_moneda
from app.negocio.liquidaciones import regenerar_si_corresponde
from app.negocio.secciones_activas import (
    NOMBRE_SECCION_PROTEGIDA,
    NOMBRE_SOLAPA_PROTEGIDA,
    asegurar_secciones_activas,
    asegurar_solapas_activas,
    establecer_seccion_activa,
    establecer_solapa_activa,
    estado_solapas,
    secciones_inactivas,
)
from app.negocio.seguridad import cambiar_contrasena_maestra, hay_contrasena_maestra
from app.repositorio.registro import obtener_repositorio

FORMATO_JSON = "JSON válido"
_FORMATO_FECHA_DIA = "ddd dd-MM-yyyy"  # mismo criterio que crud_generico.py (tipo="fecha")


def _es_json_valido(texto: str) -> bool:
    try:
        json.loads(texto)
        return True
    except json.JSONDecodeError:
        return False


# (nombre, validador, descripción del formato esperado para el cartel de aviso)
_VALIDADORES_TEXTO: dict[str, tuple[callable, str]] = {
    "DiasGrilla": (_es_json_valido, FORMATO_JSON),
    "MesesPeriodoActualizacion": (_es_json_valido, FORMATO_JSON),
    "RangosEstadisticasOcupacion": (_es_json_valido, FORMATO_JSON),
}

_CAMPOS_TEXTO = [
    ("NombreEspacio", "Nombre del espacio"),
    ("DiasGrilla", "Días de grilla (JSON)"),
    ("FrecuenciaActualizacionValores", "Frecuencia de actualización de valores"),
    ("MesesPeriodoActualizacion", "Meses del período de actualización (JSON)"),
    ("RangosEstadisticasOcupacion", "Rangos de estadísticas de ocupación (JSON)"),
    ("FrecuenciaBackupDrive", "Frecuencia de backup a Drive"),
    ("RutaLogo", "Ruta del archivo de logo (PNG/JPG)"),
    ("CarpetaBaseArchivos", "Carpeta base de archivos generados"),
    ("CarpetaBackup", "Carpeta de backup (sincronizada con Google Drive)"),
]
_CAMPOS_NUMERICOS = [
    ("HoraInicioGrilla", "Hora inicio de grilla"),
    ("HoraFinGrilla", "Hora fin de grilla"),
    ("FraccionGrilla", "Fracción de grilla (minutos)"),
    ("UmbralGiroGrilla", "Umbral de giro de grilla"),
    ("RecargoPorcentajeAisladas", "Recargo % reservas aisladas"),
    ("PorcentajeAjusteSaldoAtrasado", "% ajuste saldo atrasado"),
    ("ToleranciaDeudaDescuento", "Tolerancia deuda para descuento"),
    ("SemanasVacacionesMaximasPorAnio", "Semanas de vacaciones máximas por año"),
    ("DiasEnvioLiquidacionesRemanentes", "Días de margen para envío de liquidaciones"),
    (
        "DiasAntesFinMesRecordatorioGeneral",
        "Cantidad de días antes de fin de mes para activar recordatorios en mensajería",
    ),
    ("DiaEnvioLiquidaciones", "Día del mes siguiente para enviar las liquidaciones"),
    ("DiaLimiteInformarCambios", "Último día del mes en curso para informar cambios"),
    (
        "DiasRecordatorioProfesionalXDejoEspacio",
        "Días para recordatorio de pago a profesionales que dejaron el espacio",
    ),
    ("RetencionHistorialListaEsperaAnios", "Retención historial lista de espera (años)"),
    ("TamanoMaximoImagenMB", "Tamaño máximo de imagen (MB)"),
    ("CantidadDecimales", "Cantidad de decimales en los montos"),
    ("DecimalesTotalLiquidacion", "Decimales del total de liquidación (0 = redondear a entero)"),
    ("MinutosInactividadBloqueo", "Minutos de inactividad para bloqueo automático"),
]
_CAMPOS_BOOLEANOS = [
    ("RecargoAisladasActivoPorDefecto", "Recargo de aisladas activo por defecto"),
    ("ModoFechaFicticia", "Modo fecha ficticia (QA)"),
    ("MensajesPlural", 'Mensajes en plural ("les avisaremos")'),
    ("ModoOscuro", "Modo oscuro"),
    ("VisualizarCamposLibres", "Visualizar campos libres (en todos los catálogos)"),
    # Pedido explícito de la clienta ("Sonido de sistema"): "elijo yo si
    # quiero los dos, el que yo cargo solo, el que viene con el sistema
    # solo, o sin sonido alguno" — ver app.gui.widgets.sonidos.
    ("SonidoExitoMantenerDefault", "Mantener también el sonido por defecto del sistema"),
    ("SonidoErrorMantenerDefault", "Mantener también el sonido por defecto del sistema"),
    ("SonidoAdvertenciaMantenerDefault", "Mantener también el sonido por defecto del sistema"),
    ("SonidoConfirmacionMantenerDefault", "Mantener también el sonido por defecto del sistema"),
    # Pedido explícito de la clienta: "no hay forma de desactivar con el
    # sistema los sonidos por defecto de Windows..?" — ver app.gui.
    # widgets.sonidos._mostrar_sin_beep para el detalle del mecanismo y
    # por qué queda experimental/apagado por default.
    ("SuprimirSonidoNativoWindows", "Suprimir sonido nativo de Windows en los carteles (experimental)"),
]
_CAMPOS_FECHA = [
    ("FechaFicticia", "Fecha ficticia"),
]
# "Campos" especiales: no son un valor de Configuracion que se edite y
# guarde con el resto del formulario — actúan directo sobre la base/el
# disco apenas se tocan, sin pasar por "Guardar". Solo aparecen en
# _GRUPOS/_ETIQUETAS, nunca en actualizar()/_guardar() (`entradas`).
# "Contraseña maestra": un botón que abre su propio diálogo y escribe
# directo a la base (ver _CampoContrasenaMaestra). Los cuatro "Sonido
# {Tipo}" dejaron de ser una ruta única editable acá (pedido explícito
# de la clienta: "se pueden poner varios sonidos por evento... al azar
# el sistema seleccione uno") — pasan a ser una lista de archivos ya
# subidos a la carpeta de ese evento (ver `_PanelSonidoEvento`, actúa
# directo sobre `app.negocio.archivos_generados.subir_sonido_evento`/
# `eliminar_sonido_evento`, sin pasar por "Guardar"). La columna de
# `Configuracion` del mismo nombre (`_valor_configurado`, `app.gui.
# widgets.sonidos`) sigue existiendo sin tocar, como mecanismo de
# respaldo para quien configuró un sonido único ANTES de esta ronda y
# nunca llegó a usar la carpeta nueva (ver `_override_configurado`).
_CAMPOS_ESPECIALES = [
    ("ContrasenaMaestra", "Contraseña maestra"),
    ("SonidoExito", "Sonido de proceso exitoso"),
    ("SonidoError", "Sonido de error"),
    ("SonidoAdvertencia", "Sonido de advertencia"),
    ("SonidoConfirmacion", "Sonido de confirmación/pregunta"),
]

_ETIQUETAS: dict[str, str] = dict(
    _CAMPOS_TEXTO + _CAMPOS_NUMERICOS + _CAMPOS_BOOLEANOS + _CAMPOS_FECHA + _CAMPOS_ESPECIALES
)
_NOMBRES_BOOLEANOS = {nombre for nombre, _ in _CAMPOS_BOOLEANOS}
_NOMBRES_NUMERICOS = {nombre for nombre, _ in _CAMPOS_NUMERICOS}
_NOMBRES_FECHA = {nombre for nombre, _ in _CAMPOS_FECHA}

# Campos de texto que en vez de tipearse a mano eligen archivo/carpeta con
# un botón "Elegir" (QFileDialog) — la clave es el filtro de archivo para
# los de tipo archivo, `None` para los de carpeta.
_FILTRO_SONIDO = "Audio (*.wav)"
_CAMPOS_RUTA_ARCHIVO: dict[str, str] = {
    "RutaLogo": "Imágenes (*.png *.jpg *.jpeg)",
}
_CAMPOS_RUTA_CARPETA = {"CarpetaBaseArchivos", "CarpetaBackup"}
_NOMBRES_SONIDO_EVENTO = {"SonidoExito", "SonidoError", "SonidoAdvertencia", "SonidoConfirmacion"}

# (mínimo, máximo) por campo numérico — generosos a propósito: nunca deben
# recortar un valor ya guardado en la base (setValue() clampea en
# silencio), así que se prefiere de más a arriesgar perder precisión de
# un valor cargado antes de esta revisión.
_RANGOS_NUMERICOS: dict[str, tuple[float, float]] = {
    "HoraInicioGrilla": (0, 24),
    "HoraFinGrilla": (0, 24),
    "FraccionGrilla": (1, 120),
    "UmbralGiroGrilla": (1, 50),
    "RecargoPorcentajeAisladas": (0, 1000),
    "PorcentajeAjusteSaldoAtrasado": (0, 1000),
    "ToleranciaDeudaDescuento": (0, 100_000_000),
    "SemanasVacacionesMaximasPorAnio": (0, 52),
    "DiasEnvioLiquidacionesRemanentes": (0, 60),
    "DiasAntesFinMesRecordatorioGeneral": (0, 31),
    "DiaEnvioLiquidaciones": (1, 31),
    "DiaLimiteInformarCambios": (1, 31),
    "DiasRecordatorioProfesionalXDejoEspacio": (0, 3650),
    "RetencionHistorialListaEsperaAnios": (0, 50),
    "TamanoMaximoImagenMB": (0.1, 500),
    "CantidadDecimales": (0, 4),
    "DecimalesTotalLiquidacion": (0, 4),
    "MinutosInactividadBloqueo": (1, 240),
}
_CAMPOS_HORA = {"HoraInicioGrilla", "HoraFinGrilla"}
_CAMPOS_PORCENTAJE = {"RecargoPorcentajeAisladas", "PorcentajeAjusteSaldoAtrasado"}
_CAMPOS_MONEDA = {"ToleranciaDeudaDescuento"}
_CAMPOS_MB = {"TamanoMaximoImagenMB"}

# Agrupamiento en solapas (a criterio propio, aprobado por la clienta —
# "cualquier cosa se reevalúa más adelante"). Cada nombre de campo
# aparece en un único grupo; el orden acá define el orden visual dentro
# de cada solapa (de arriba abajo) y, por lo tanto, el de la cadena de
# foco Enter/Tab de esa pestaña.
#
# Reestructuración de formularios (pedido explícito de la clienta, ver
# CLAUDE.md): "Configuración general" se divide en dos pantallas que
# comparten la misma fila de `Configuracion` (IdConfiguracion=1) pero
# cada una maneja un subconjunto DISJUNTO de campos — `_GRUPOS_SISTEMA`
# sigue viviendo en "Configuración general" (Parámetros del sistema);
# `_GRUPOS_ESPACIO` pasa a la solapa "Configuración" + las solapas
# "Grilla y ocupación"/"Valores y liquidación" del formulario nuevo
# "Vista rápida y configuración" (Espacio Ramos Consultorios). Ver
# `_PanelesConfiguracionCampos` más abajo: la lógica de armado de
# solapas/guardado/actualización quedó genérica sobre QUÉ grupos recibe,
# así que las dos pantallas la reusan sin duplicar nada.
_GRUPOS_SISTEMA: list[tuple[str, list[str]]] = [
    ("General", ["ModoOscuro", "CantidadDecimales"]),
    ("Archivos y backup", [
        "FrecuenciaBackupDrive", "CarpetaBaseArchivos", "CarpetaBackup", "TamanoMaximoImagenMB",
    ]),
    ("Modo QA", ["FechaFicticia", "ModoFechaFicticia"]),
    ("Seguridad", ["MinutosInactividadBloqueo", "ContrasenaMaestra"]),
    (
        "Sonidos de alerta",
        [
            "SonidoExito", "SonidoExitoMantenerDefault",
            "SonidoError", "SonidoErrorMantenerDefault",
            "SonidoAdvertencia", "SonidoAdvertenciaMantenerDefault",
            "SonidoConfirmacion", "SonidoConfirmacionMantenerDefault",
            "SuprimirSonidoNativoWindows",
        ],
    ),
]
_GRUPOS_ESPACIO: list[tuple[str, list[str]]] = [
    ("Configuración", ["NombreEspacio", "RutaLogo", "MensajesPlural", "VisualizarCamposLibres"]),
    ("Grilla y ocupación", [
        "DiasGrilla", "HoraInicioGrilla", "HoraFinGrilla", "FraccionGrilla",
        "UmbralGiroGrilla", "RangosEstadisticasOcupacion",
    ]),
    ("Valores y liquidación", [
        "FrecuenciaActualizacionValores", "MesesPeriodoActualizacion",
        "RecargoPorcentajeAisladas", "RecargoAisladasActivoPorDefecto",
        "PorcentajeAjusteSaldoAtrasado", "ToleranciaDeudaDescuento",
        "SemanasVacacionesMaximasPorAnio", "DiasEnvioLiquidacionesRemanentes",
        "DiasAntesFinMesRecordatorioGeneral", "RetencionHistorialListaEsperaAnios",
        "DecimalesTotalLiquidacion", "DiasRecordatorioProfesionalXDejoEspacio",
        "DiaEnvioLiquidaciones", "DiaLimiteInformarCambios",
    ]),
]

# Pedido explícito de la clienta: de todos los campos de "Valores y
# liquidación", estos cinco son los que de verdad entran en el cálculo
# de un saldo ya liquidado (`app.negocio.liquidaciones.calcular_
# liquidacion`/`app.negocio.vacaciones`/`app.negocio.formato.
# decimales_total_liquidacion`) — recargo de aisladas, ajuste por saldo
# atrasado, tolerancia de deuda, semanas de vacaciones (define el % de
# descuento por semana) y los decimales del total (cambia el redondeo
# del monto final). El % de descuento por feriados/no laborables (y
# cualquier otro Tipo de fecha especial) ya no vive acá — se mudó a
# "Porcentajes de días especiales" (`porcentajes_fecha_especial.py`),
# una solapa propia con su propio aviso de regeneración (ver
# `_PanelPorcentajesTipoFechaEspecial`, no pasa por este mecanismo). El
# resto del grupo (frecuencia de actualización de valores, el default de
# "aplica recargo" para una aislada NUEVA, cadencias de recordatorios,
# retención de historial) no cambia ningún número ya calculado de una
# liquidación existente, así que editarlos no dispara nada acá.
_CAMPOS_VALORES_LIQUIDACION_AFECTAN_SALDO = [
    "RecargoPorcentajeAisladas", "PorcentajeAjusteSaldoAtrasado", "ToleranciaDeudaDescuento",
    "SemanasVacacionesMaximasPorAnio", "DecimalesTotalLiquidacion",
]


class _SpinHora(QDoubleSpinBox):
    """QDoubleSpinBox que se muestra como horario ("8:00hs") en vez del
    decimal con punto que arrastra Qt por defecto — mismo criterio que
    `_SpinHora`/`_SpinHorario` de Oferta/Reservas/Lista de espera
    (duplicado acá, no importado: son pantallas sin relación entre sí)."""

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


class _SpinMoneda(QDoubleSpinBox):
    """QDoubleSpinBox que se muestra como moneda ("$ 1.234,56") — mismo
    criterio que `_SpinMonto` de Pagos/Novedades/Llaves (duplicado acá,
    no importado). Select-all al enfocar (pedido de la clienta, "en
    todos los cuadros de texto similares del sistema") — mismo mecanismo
    que `_SpinMonto` de Pagos."""

    def textFromValue(self, value: float) -> str:  # noqa: N802
        return formatear_moneda(value)

    def valueFromText(self, text: str) -> float:  # noqa: N802
        return parsear_moneda(text)

    def validate(self, text: str, pos: int):  # noqa: N802
        return (QValidator.State.Acceptable, text, pos)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)


def _crear_spin_numerico(nombre: str) -> QWidget:
    minimo, maximo = _RANGOS_NUMERICOS[nombre]
    if nombre in _CAMPOS_HORA:
        spin = _SpinHora()
        spin.setSingleStep(0.5)
    elif nombre in _CAMPOS_PORCENTAJE:
        spin = QDoubleSpinBox()
        spin.setDecimals(1)
        spin.setSuffix("%")
    elif nombre in _CAMPOS_MONEDA:
        spin = _SpinMoneda()
        spin.setDecimals(2)
    elif nombre in _CAMPOS_MB:
        spin = QDoubleSpinBox()
        spin.setDecimals(1)
        spin.setSuffix(" MB")
    else:
        spin = QSpinBox()
    spin.setRange(minimo, maximo)
    return spin


class _CampoRuta(QWidget):
    """Campo de ruta de archivo/carpeta con un botón "Elegir" al lado
    (`QFileDialog` nativo) en vez de tipear la ruta a mano. `self.campo`
    es un `QLineEdit` común — el resto de la pantalla (`actualizar`/
    `_guardar`) lo trata exactamente igual que cualquier otro campo de
    texto, sin necesidad de distinguirlo."""

    def __init__(self, *, es_carpeta: bool, filtro: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.campo = QLineEdit()
        layout.addWidget(self.campo, stretch=1)

        self.boton = QPushButton("Elegir")
        self.boton.setObjectName("botonSecundario")
        layout.addWidget(self.boton)

        self._filtro = filtro
        self.boton.clicked.connect(self._elegir_carpeta if es_carpeta else self._elegir_archivo)

    def _elegir_carpeta(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(self, "Elegir carpeta", self.campo.text())
        if carpeta:
            self.campo.setText(carpeta)

    def _elegir_archivo(self) -> None:
        archivo, _filtro = QFileDialog.getOpenFileName(self, "Elegir archivo", self.campo.text(), self._filtro)
        if archivo:
            self.campo.setText(archivo)


class _DialogoContrasenaMaestra(QDialog):
    """Pide la contraseña maestra ANTERIOR (salvo la primera vez que se
    establece, que todavía no hay ninguna que pedir) más la nueva dos
    veces (confirmación), y escribe directo a la base
    (`cambiar_contrasena_maestra`) apenas se confirma — pedido explícito
    de la clienta: evita que cualquiera que abra esta pantalla pueda
    pisarla sin demostrar que ya la conocía."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._pide_actual = hay_contrasena_maestra(conn)
        self.setWindowTitle("Contraseña maestra")
        layout = QVBoxLayout(self)

        formulario = QFormLayout()
        if self._pide_actual:
            self.campo_actual = QLineEdit()
            self.campo_actual.setEchoMode(QLineEdit.EchoMode.Password)
            formulario.addRow("Contraseña maestra actual", self.campo_actual)
        self.campo_nueva = QLineEdit()
        self.campo_nueva.setEchoMode(QLineEdit.EchoMode.Password)
        self.campo_confirmar = QLineEdit()
        self.campo_confirmar.setEchoMode(QLineEdit.EchoMode.Password)
        formulario.addRow("Contraseña maestra nueva", self.campo_nueva)
        formulario.addRow("Confirmar", self.campo_confirmar)
        layout.addLayout(formulario)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self._validar_y_aceptar)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)

    def _validar_y_aceptar(self) -> None:
        if not self.campo_nueva.text():
            QMessageBox.warning(self, "Contraseña maestra", "La contraseña no puede estar vacía.")
            return
        if self.campo_nueva.text() != self.campo_confirmar.text():
            QMessageBox.warning(self, "Contraseña maestra", "Las dos contraseñas no coinciden.")
            return
        contrasena_actual = self.campo_actual.text() if self._pide_actual else ""
        try:
            cambiar_contrasena_maestra(self.conn, contrasena_actual, self.campo_nueva.text())
        except ValueError as error:
            QMessageBox.warning(self, "Contraseña maestra", str(error))
            return
        self.accept()


class _CampoContrasenaMaestra(QWidget):
    """Botón que abre `_DialogoContrasenaMaestra` — el diálogo mismo
    escribe a la base apenas se confirma, sin pasar por "Guardar": nunca
    queda una contraseña pendiente de guardar en memoria más tiempo del
    necesario."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.boton = QPushButton("Establecer/cambiar contraseña maestra")
        self.boton.setObjectName("botonSecundario")
        self.boton.clicked.connect(self._abrir_dialogo)
        layout.addWidget(self.boton)
        layout.addStretch(1)

    def _abrir_dialogo(self) -> None:
        dialogo = _DialogoContrasenaMaestra(self.conn, self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            QMessageBox.information(self, "Contraseña maestra", "Contraseña maestra actualizada.")


class _PanelSonidoEvento(QWidget):
    """Lista de sonidos ya subidos para un tipo de alerta + botones
    Agregar/Eliminar — pedido explícito de la clienta: "se pueden poner
    varios sonidos por evento, como para que al azar el sistema
    seleccione uno de los elegidos". Actúa directo sobre la carpeta de
    ese evento (`app.negocio.archivos_generados.subir_sonido_evento`/
    `eliminar_sonido_evento`), sin pasar por "Guardar" — mismo criterio
    que `_CampoContrasenaMaestra`: es un campo "especial", no una
    columna de `Configuracion` a leer/escribir con el resto del
    formulario (ver `_CAMPOS_ESPECIALES`)."""

    def __init__(self, conn: sqlite3.Connection, columna: str, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.columna = columna
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.lista = QListWidget()
        self.lista.setFixedHeight(90)
        self.lista.itemSelectionChanged.connect(self._actualizar_boton_eliminar)
        layout.addWidget(self.lista)

        fila_botones = QHBoxLayout()
        self.boton_agregar = QPushButton("Agregar sonido")
        self.boton_agregar.setObjectName("botonPrimario")
        self.boton_agregar.clicked.connect(self._agregar)
        self.boton_eliminar = QPushButton("Eliminar sonido")
        self.boton_eliminar.setObjectName("botonSecundario")
        self.boton_eliminar.clicked.connect(self._eliminar)
        self.boton_eliminar.setEnabled(False)
        fila_botones.addWidget(self.boton_agregar)
        fila_botones.addWidget(self.boton_eliminar)
        layout.addLayout(fila_botones)

        self.actualizar()

    def actualizar(self) -> None:
        self.lista.clear()
        for archivo in listar_sonidos_evento(self.conn, self.columna):
            self.lista.addItem(archivo.name)
        self._actualizar_boton_eliminar()

    def _actualizar_boton_eliminar(self) -> None:
        self.boton_eliminar.setEnabled(bool(self.lista.selectedItems()))

    def _agregar(self) -> None:
        ruta, _filtro = QFileDialog.getOpenFileName(self, "Elegir sonido", "", _FILTRO_SONIDO)
        if not ruta:
            return
        try:
            subir_sonido_evento(self.conn, self.columna, Path(ruta))
        except ValueError as error:
            QMessageBox.warning(self, "Agregar sonido", str(error))
            return
        self.actualizar()

    def _eliminar(self) -> None:
        items = self.lista.selectedItems()
        if not items:
            return
        eliminar_sonido_evento(self.conn, self.columna, items[0].text())
        self.actualizar()


def _crear_campo_fecha() -> QDateEdit:
    entrada = QDateEdit()
    entrada.setCalendarPopup(True)
    entrada.setDisplayFormat(_FORMATO_FECHA_DIA)
    entrada.setLocale(QLocale(QLocale.Language.Spanish))
    aplicar_color_sabado_negro(entrada)
    instalar_flechas_cambian_fecha_completa(entrada)
    return entrada


def _construir_campo(
    nombre: str, entradas: dict[str, QWidget], conn: sqlite3.Connection,
) -> tuple[QWidget, list[QWidget]]:
    """Arma el widget (o los widgets) de un campo y registra en
    `entradas` el que expone la interfaz que `actualizar`/`_guardar`
    esperan (`.text()`, `.value()`, `.isChecked()` o `.date()`). Devuelve
    (widget para la fila del formulario, widgets para la cadena de foco
    — más de uno cuando hay un botón al lado, ej. "Elegir"). Los campos
    de `_CAMPOS_ESPECIALES` (ej. "ContrasenaMaestra") no se registran en
    `entradas`: no pasan por `actualizar()`/`_guardar()`, escriben solos."""
    if nombre == "ContrasenaMaestra":
        campo = _CampoContrasenaMaestra(conn)
        return campo, [campo.boton]

    if nombre in _NOMBRES_SONIDO_EVENTO:
        campo = _PanelSonidoEvento(conn, nombre)
        return campo, [campo.boton_agregar, campo.boton_eliminar]

    if nombre in _NOMBRES_BOOLEANOS:
        entrada = QCheckBox()
        entradas[nombre] = entrada
        return entrada, [entrada]

    if nombre in _NOMBRES_NUMERICOS:
        entrada = _crear_spin_numerico(nombre)
        entradas[nombre] = entrada
        return entrada, [entrada]

    if nombre in _NOMBRES_FECHA:
        entrada = _crear_campo_fecha()
        entradas[nombre] = entrada
        return entrada, [entrada]

    if nombre in _CAMPOS_RUTA_CARPETA:
        campo_ruta = _CampoRuta(es_carpeta=True)
        entradas[nombre] = campo_ruta.campo
        return campo_ruta, [campo_ruta.campo, campo_ruta.boton]

    if nombre in _CAMPOS_RUTA_ARCHIVO:
        campo_ruta = _CampoRuta(es_carpeta=False, filtro=_CAMPOS_RUTA_ARCHIVO[nombre])
        entradas[nombre] = campo_ruta.campo
        return campo_ruta, [campo_ruta.campo, campo_ruta.boton]

    entrada = QLineEdit()
    entradas[nombre] = entrada
    return entrada, [entrada]


class _PanelCampos(QWidget):
    """Una solapa: formulario (`QFormLayout`) con los campos de un grupo,
    envuelto en un `QScrollArea` interno (mismo patrón que `_PanelReservasRegulares`
    en Reservas — el propio `panelSolapa` es el widget que se pasa a
    `addTab`, con su `showEvent` propio, y el scroll queda adentro).

    Bug real reportado por la clienta ("el fondo de las solapas
    seleccionadas tiene que ser claro... del mismo color de fondo tiene
    que quedar"): el `objectName="panelSolapa"` de más afuera (`self`)
    no le llega al contenido real porque un `QScrollArea` pinta su
    propio fondo (paleta `Base`, blanco/gris default de Qt) por encima
    — mismo diagnóstico ya documentado en CLAUDE.md ("Panel izquierdo
    gris"/Nivel 2: "CUALQUIER contenedor intermedio... tiene que quedar
    del mismo tono claro... la regla QSS no cascada a los hijos"). Se
    suma el mismo objectName al widget `contenido` de adentro del
    scroll (mismo patrón ya usado en Novedades/Oferta/Imágenes/Llaves)
    — como esta clase la reusan TANTO "Configuración general" como
    "Vista rápida y configuración" (ver `construir_grupos_campos`), un
    solo fix acá cubre las dos pantallas que lo reportaron."""

    def __init__(self, nombres: list[str], entradas: dict[str, QWidget], conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.orden: list[QWidget] = []

        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        formulario = QFormLayout(contenido)
        for nombre in nombres:
            fila_widget, controles = _construir_campo(nombre, entradas, conn)
            formulario.addRow(_ETIQUETAS[nombre], fila_widget)
            self.orden.extend(controles)

        scroll.setWidget(contenido)
        layout_externo.addWidget(scroll)

    def showEvent(self, event) -> None:  # noqa: N802
        """Mismo motivo que en Reservas/Liquidación/Estadísticas: el foco
        pedido durante la construcción no alcanza a "pegar" porque el
        QTabWidget contenedor todavía no está mostrado en ese momento."""
        super().showEvent(event)
        if self.orden:
            self.orden[0].setFocus()


def construir_grupos_campos(
    pestanas: QTabWidget, paneles: list, entradas: dict[str, QWidget],
    grupos: list[tuple[str, list[str]]], conn: sqlite3.Connection,
) -> set[int]:
    """Agrega a `pestanas` una solapa `_PanelCampos` por cada grupo de
    `grupos` (más "Bloques rígidos"/"Porcentajes de días especiales",
    insertadas a continuación de "Grilla y ocupación"/"Valores y
    liquidación" cuando están presentes — mismas dos excepciones de
    siempre, con tabla propia en vez de campos fijos de `Configuracion`).
    Agrega a `paneles` (en paralelo a los índices reales de `pestanas` —
    el llamador puede tener otras solapas propias antes/después) el
    panel correspondiente, o `None` para las dos solapas con cadena de
    foco propia (mismo criterio que ya usaba `ConfiguracionGeneral`).
    Devuelve el conjunto de índices de `pestanas` que ocupó, para que un
    llamador con solapas AJENAS a "Guardar" (ver `PantallaVistaRapida
    YConfiguracionEspacio`) sepa en cuáles mostrar ese botón.

    Reusable por "Configuración general" (`_GRUPOS_SISTEMA`) y "Vista
    rápida y configuración" (`_GRUPOS_ESPACIO`) — las dos manejan
    subconjuntos DISJUNTOS de la misma fila de `Configuracion`
    (IdConfiguracion=1); `actualizar_campos_configuracion`/`leer_campos_
    configuracion` (abajo) son genéricas sobre `entradas`, no sobre
    `grupos`, así que cada pantalla lee/escribe únicamente los campos
    que ella misma construyó."""
    indices: set[int] = set()
    for titulo_solapa, nombres in grupos:
        panel = _PanelCampos(nombres, entradas, conn)
        indices.add(pestanas.count())
        pestanas.addTab(panel, titulo_solapa)
        paneles.append(panel)
        if titulo_solapa == "Grilla y ocupación":
            panel_bloques_rigidos = _PanelBloquesRigidos(conn)
            pestanas.addTab(panel_bloques_rigidos, "Bloques rígidos")
            paneles.append(None)  # arma su propia cadena de foco, ver docstring del módulo
        if titulo_solapa == "Valores y liquidación":
            # Mismo criterio que "Bloques rígidos": la cantidad de filas
            # acá es dinámica (una por Tipo de la lista editable
            # "TipoFechaEspecial"), así que no entra en el formulario de
            # campos FIJOS de `_PanelCampos` — arma su propia cadena de
            # foco, sin sumarse a "Guardar". Tampoco suma su índice a
            # `indices`: ni esta ni "Bloques rígidos" guardan a través
            # de "Guardar" (escriben directo a la base con sus propios
            # botones), así que ese botón no tiene que mostrarse en
            # ninguna de las dos.
            panel_porcentajes = _PanelPorcentajesTipoFechaEspecial(conn)
            pestanas.addTab(panel_porcentajes, "Porcentajes de días especiales")
            paneles.append(None)
    return indices


def actualizar_campos_configuracion(entradas: dict[str, QWidget], registro: sqlite3.Row) -> None:
    """Carga en cada widget de `entradas` el valor real ya guardado en
    `registro` (una fila de `Configuracion`) — genérica sobre qué campos
    haya en `entradas`, clasificando por tipo (`_NOMBRES_BOOLEANOS`/
    `_NOMBRES_NUMERICOS`/`_NOMBRES_FECHA`, texto si no es ninguno de
    esos) en vez de iterar las listas globales `_CAMPOS_*` (que cubren
    TODOS los campos del sistema, no solo los de la pantalla que llama)."""
    for nombre, widget in entradas.items():
        if nombre in _NOMBRES_BOOLEANOS:
            widget.setChecked(bool(registro[nombre]))
        elif nombre in _NOMBRES_NUMERICOS:
            valor = registro[nombre]
            widget.setValue(valor if valor is not None else 0)
        elif nombre in _NOMBRES_FECHA:
            valor_fecha = registro[nombre]
            fecha = QDate.fromString(valor_fecha, "yyyy-MM-dd") if valor_fecha else QDate()
            widget.setDate(fecha if fecha.isValid() else QDate.currentDate())
        else:
            valor = registro[nombre]
            widget.setText("" if valor is None else str(valor))


def leer_campos_configuracion(parent: QWidget, entradas: dict[str, QWidget]) -> dict | None:
    """Lee el valor actual de cada widget de `entradas` — `None` si algún
    campo de texto no pasa su validador (`_VALIDADORES_TEXTO`), ya
    avisado con un cartel, nada para guardar todavía. Misma genericidad
    que `actualizar_campos_configuracion`."""
    valores: dict = {}
    for nombre, widget in entradas.items():
        if nombre in _NOMBRES_BOOLEANOS:
            valores[nombre] = 1 if widget.isChecked() else 0
        elif nombre in _NOMBRES_NUMERICOS:
            valores[nombre] = widget.value()
        elif nombre in _NOMBRES_FECHA:
            valores[nombre] = widget.date().toString("yyyy-MM-dd")
        else:
            texto = widget.text().strip()
            if texto and nombre in _VALIDADORES_TEXTO:
                validador, formato_esperado = _VALIDADORES_TEXTO[nombre]
                if not validador(texto):
                    QMessageBox.warning(
                        parent, "Guardar configuración",
                        f"«{_ETIQUETAS[nombre]}» no tiene el formato esperado ({formato_esperado}).",
                    )
                    return None
            valores[nombre] = texto or None
    return valores


def aplicar_hooks_post_guardar(
    parent: QWidget, conn: sqlite3.Connection, registro_anterior: sqlite3.Row | None, valores: dict,
) -> None:
    """Efectos secundarios de guardar `Configuracion`, cada uno
    disparado solo si el campo que le interesa está presente en
    `valores` (la pantalla que llama puede manejar cualquier
    subconjunto de campos, ver `construir_grupos_campos`)."""
    if "ModoOscuro" in valores:
        aplicar_tema = getattr(parent.window(), "_aplicar_tema", None)
        if aplicar_tema is not None:
            aplicar_tema()
    if registro_anterior is None:
        return
    if any(campo in valores for campo in _CAMPOS_VALORES_LIQUIDACION_AFECTAN_SALDO):
        _regenerar_liquidaciones_si_corresponde(parent, conn, registro_anterior, valores)
    if "NombreEspacio" in valores and valores["NombreEspacio"] != registro_anterior["NombreEspacio"]:
        renombrar_carpeta_espacio(conn, registro_anterior["NombreEspacio"], valores["NombreEspacio"])


def _regenerar_liquidaciones_si_corresponde(
    parent: QWidget, conn: sqlite3.Connection, registro_anterior: sqlite3.Row, valores_nuevos: dict,
) -> None:
    """Pedido explícito de la clienta: editar en "Valores y
    liquidación" cualquier campo que afecte el cálculo de un saldo ya
    liquidado (`_CAMPOS_VALORES_LIQUIDACION_AFECTAN_SALDO`) tiene que
    regenerar TODAS las liquidaciones ya emitidas del período actual y
    dejarlas marcadas como no enviadas, con el mismo indicador de
    Procesando que ya usa Fechas especiales para su propio disparador
    equivalente (`catalogos._regenerar_liquidaciones_del_periodo_
    actual`, acotado a los profesionales de un feriado puntual — acá
    es TODOS, sin acotar a nada, porque el cambio es general)."""
    if not any(
        valores_nuevos[campo] != registro_anterior[campo]
        for campo in _CAMPOS_VALORES_LIQUIDACION_AFECTAN_SALDO
    ):
        return
    periodo = periodo_actual(conn)
    ids_profesional = {
        f["IdProfesional"] for f in obtener_repositorio(conn, "LiquidacionEmitida").listar(Periodo=periodo)
    }
    with Procesando(parent, "Regenerando liquidaciones...") as procesando:
        for id_profesional in ids_profesional:
            regenerar_si_corresponde(conn, id_profesional=id_profesional, periodo=periodo)
            procesando.tick()
    if ids_profesional:
        QMessageBox.information(
            parent, "Configuración general",
            f"Se regeneraron {len(ids_profesional)} liquidación(es) ya emitida(s) del período {periodo}: "
            "quedaron marcadas como no enviadas.",
        )


_CLAVE_ITEM = Qt.ItemDataRole.UserRole


class _PanelSeccionesActivas(QWidget):
    """Árbol de checks, uno por Seccion real del menú y — al
    desplegarla — uno más por cada solapa suya. Pedido explícito de la
    clienta, en dos vueltas:

    > "Agregar una solapa mas que diga 'Secciones activas', en la misma
    > que estén enumeradas las secciones del sistema con un check en
    > cada una por defecto activado. Si lo desactivo en alguna sección
    > ese sección no se muestra mas en el sistema."
    >
    > "Aparte del formulario me gustaría tener el control de solapas
    > por solapas para habilitar y deshabilitar, se se puede que al
    > pinchar en el nombre del formulario que despligue todas las
    > solapas que hay en el formulario y que con un check que tiene
    > cada una poder realizar esa acción."

    `secciones` es la misma lista que `gui_main.construir_secciones`
    les reenvía a "Archivos y listas"/"Base de datos" para su ayuda
    contextual — ya completa para cuando el usuario llega a ver esta
    pantalla (la fábrica de cada `Seccion` es perezosa). El check de
    Seccion actúa directo sobre la base apenas se toca (`app.negocio.
    secciones_activas.establecer_seccion_activa`), sin pasar por
    "Guardar" — mismo criterio que Contraseña maestra/Sonidos de
    alerta. El de "Configuración general" (la Seccion que aloja esta
    misma solapa) queda siempre tildado y deshabilitado — ver
    `NOMBRE_SECCION_PROTEGIDA`, decisión propia para que nadie se quede
    sin forma de volver a activar una Seccion desactivada por error.

    Las solapas de cada Seccion NO se enumeran de antemano para las 22
    Secciones del sistema (construir cada pantalla compuesta, muchas
    con consultas propias a la base, solo para listar nombres de
    pestaña sería caro e innecesario la enorme mayoría de las veces) —
    se descubren recién la PRIMERA vez que se despliega esa fila
    puntual (`_desplegar_seccion`, conectado a `itemExpanded`),
    construyendo una instancia descartable de esa pantalla solo para
    leer `QTabWidget.tabText(i)`. Cada fila arranca con un hijo
    placeholder (sin check, marcado con la clave `("cargando",)`) para
    que la flechita de desplegar ya aparezca antes de saber si esa
    Seccion tiene solapas o no."""

    def __init__(self, conn: sqlite3.Connection, secciones: list[Seccion], parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._secciones_por_item: dict[int, Seccion] = {}

        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)

        contenido = QWidget()
        contenido.setObjectName("panelSolapa")
        layout = QVBoxLayout(contenido)

        self.arbol = QTreeWidget()
        self.arbol.setHeaderHidden(True)
        self.arbol.setColumnCount(1)

        asegurar_secciones_activas(conn, [(s.nombre, s.categoria) for s in secciones])
        inactivas = secciones_inactivas(conn)
        for seccion in secciones:
            item = QTreeWidgetItem([f"{seccion.categoria} — {seccion.nombre}"])
            item.setData(0, _CLAVE_ITEM, ("seccion", seccion.nombre, seccion.categoria))
            if seccion.nombre == NOMBRE_SECCION_PROTEGIDA:
                item.setFlags(Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked)
                item.setToolTip(0, "No se puede desactivar: es la pantalla que controla este mismo check.")
            else:
                item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
                estado = Qt.CheckState.Unchecked if (seccion.nombre, seccion.categoria) in inactivas \
                    else Qt.CheckState.Checked
                item.setCheckState(0, estado)
            # Placeholder: hace que la flechita de desplegar aparezca
            # sin tener que construir la pantalla todavía.
            placeholder = QTreeWidgetItem(["Cargando..."])
            placeholder.setData(0, _CLAVE_ITEM, ("cargando",))
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            item.addChild(placeholder)
            self.arbol.addTopLevelItem(item)
            self._secciones_por_item[id(item)] = seccion

        self.arbol.itemExpanded.connect(self._desplegar_seccion)
        self.arbol.itemChanged.connect(self._al_cambiar_check)
        layout.addWidget(self.arbol)

        layout_externo.addWidget(contenido)

        self.orden = [self.arbol]
        self._foco = instalar_enter_avanza_foco(self.orden, parent=self)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.arbol.setFocus()

    def _desplegar_seccion(self, item: QTreeWidgetItem) -> None:
        """Primera vez que se despliega esta fila: construye una
        instancia descartable de la pantalla real de esta Seccion solo
        para leer los nombres de sus solapas (`QTabWidget.tabText`) y
        reemplaza el placeholder por un check por solapa. Si ya se
        desplegó antes (el único hijo ya NO es el placeholder), no hace
        nada."""
        if item.childCount() != 1 or item.child(0).data(0, _CLAVE_ITEM) != ("cargando",):
            return
        seccion = self._secciones_por_item[id(item)]
        item.removeChild(item.child(0))

        widget = seccion.fabrica(self.conn)
        if widget is None:
            pestanas = None
        else:
            pestanas = widget if isinstance(widget, QTabWidget) else widget.findChild(QTabWidget)
        if pestanas is None:
            sin_solapas = QTreeWidgetItem(["Esta pantalla no tiene solapas."])
            sin_solapas.setData(0, _CLAVE_ITEM, ("sin_solapas",))
            sin_solapas.setFlags(Qt.ItemFlag.NoItemFlags)
            item.addChild(sin_solapas)
            return

        nombres_solapa = [pestanas.tabText(i) for i in range(pestanas.count())]
        asegurar_solapas_activas(self.conn, seccion.nombre, seccion.categoria, nombres_solapa)
        estados = estado_solapas(self.conn, seccion.nombre, seccion.categoria)
        self.arbol.blockSignals(True)
        try:
            for nombre_solapa in nombres_solapa:
                hijo = QTreeWidgetItem([nombre_solapa])
                hijo.setData(0, _CLAVE_ITEM, ("solapa", seccion.nombre, seccion.categoria, nombre_solapa))
                if seccion.nombre == NOMBRE_SECCION_PROTEGIDA and nombre_solapa == NOMBRE_SOLAPA_PROTEGIDA:
                    hijo.setFlags(Qt.ItemFlag.ItemIsUserCheckable)
                    hijo.setCheckState(0, Qt.CheckState.Checked)
                    hijo.setToolTip(0, "No se puede desactivar: es la solapa que controla este mismo check.")
                else:
                    hijo.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
                    estado = Qt.CheckState.Checked if estados.get(nombre_solapa, True) else Qt.CheckState.Unchecked
                    hijo.setCheckState(0, estado)
                item.addChild(hijo)
        finally:
            self.arbol.blockSignals(False)

    def _al_cambiar_check(self, item: QTreeWidgetItem, columna: int) -> None:
        clave = item.data(0, _CLAVE_ITEM)
        if clave is None:
            return
        activa = item.checkState(0) == Qt.CheckState.Checked
        if clave[0] == "seccion":
            _tipo, nombre, categoria = clave
            establecer_seccion_activa(self.conn, nombre, categoria, activa)
        elif clave[0] == "solapa":
            _tipo, nombre, categoria, nombre_solapa = clave
            establecer_solapa_activa(self.conn, nombre, categoria, nombre_solapa, activa)


class ConfiguracionGeneral(QWidget):
    def __init__(self, conn: sqlite3.Connection, secciones: list[Seccion] | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.repositorio = obtener_repositorio(conn, "Configuracion")
        self._entradas: dict[str, QWidget] = {}
        self._secciones = secciones or []
        self._armar_ui()
        self.actualizar()

    def _armar_ui(self) -> None:
        layout = QVBoxLayout(self)
        titulo = QLabel("Configuración general".upper())
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self._paneles: list[_PanelCampos | None] = []
        construir_grupos_campos(self.pestanas, self._paneles, self._entradas, _GRUPOS_SISTEMA, self.conn)

        self.panel_secciones_activas = _PanelSeccionesActivas(self.conn, self._secciones)
        self.pestanas.addTab(self.panel_secciones_activas, "Secciones activas")
        self._paneles.append(None)  # arma su propia cadena de foco, sin "Guardar"

        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)

        self.boton_guardar = QPushButton("Guardar")
        self.boton_guardar.setObjectName("botonPrimario")
        self.boton_guardar.clicked.connect(self._guardar)
        layout.addWidget(self.boton_guardar)

        # "Guardar" es compartido por todas las solapas de campos (guarda
        # todo, no solo la pestaña visible), así que la cadena de foco de
        # cada una se arma con SUS campos + ese botón al final — se
        # reinstala cada vez que se cambia de pestaña para que Enter/Tab
        # en "Guardar" vuelva siempre al primer campo de la solapa
        # realmente visible.
        self.pestanas.currentChanged.connect(self._actualizar_cadena_foco)
        self._actualizar_cadena_foco(self.pestanas.currentIndex())

    def _actualizar_cadena_foco(self, indice: int) -> None:
        panel = self._paneles[indice]
        if panel is None:
            return  # esta solapa (Bloques rígidos/Porcentajes) arma su propia cadena de foco
        self._foco = instalar_enter_avanza_foco(panel.orden + [self.boton_guardar], parent=self)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.reiniciar()

    def reiniciar(self) -> None:
        """Punto 1.4 (SistemaDF v0.11.2026.10): al volver a entrar a
        "Configuración general" (o F3) se descarta cualquier cambio sin
        guardar — `actualizar()` vuelve a leer los valores reales de
        `Configuracion`, sin tocar de qué solapa haya quedado activa."""
        self.actualizar()
        panel_actual = self._paneles[self.pestanas.currentIndex()]
        if panel_actual is not None and panel_actual.orden:
            panel_actual.orden[0].setFocus()

    def actualizar(self) -> None:
        registro = self.repositorio.obtener(1)
        if registro is None:
            return
        actualizar_campos_configuracion(self._entradas, registro)

    def _guardar(self) -> None:
        registro_anterior = self.repositorio.obtener(1)
        valores = leer_campos_configuracion(self, self._entradas)
        if valores is None:
            return
        self.repositorio.actualizar(1, **valores)
        aplicar_hooks_post_guardar(self, self.conn, registro_anterior, valores)
        QMessageBox.information(self, "Guardar configuración", "Configuración guardada.")
        self.actualizar()
