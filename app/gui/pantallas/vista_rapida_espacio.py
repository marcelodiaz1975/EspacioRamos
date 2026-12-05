"""Vista rápida y configuración (Espacio Ramos Consultorios) — pedido
explícito de la clienta, reestructuración de formularios ("Rediseño/
reubicación de algunos formularios y solapas", ver CLAUDE.md para la
cita completa):

- Los seis cuadritos informativos + "Estadísticas principales mes en
  curso" que antes vivían en la primera solapa de "Panel de control"
  (`app.gui.pantallas.panel_control`, ver ese módulo para el historial
  completo de cada vuelta de revisión de esos cuadritos — el contenido
  de cada uno no cambió, solo dónde viven) se mudan acá, a la solapa
  "Vista rápida" — rediseñados en una grilla de 9 cuadraditos (3x3):
  columna 1 y columna 2 con los seis cuadritos chicos (tres cada una),
  columna 3 con "Estadísticas principales mes en curso" ocupando los
  primeros dos de sus tres cuadraditos (antes ocupaba los tres) — el
  tercero queda LIBRE, sin asignar todavía, para lo que se agregue más
  adelante.
- La solapa "Configuración" junta los campos de `Configuracion` que NO
  son de alcance general del sistema (`app.gui.pantallas.configuracion.
  _GRUPOS_ESPACIO`, reusando sus mismas funciones de armado/guardado —
  ver ese módulo) más "Grilla y ocupación"/"Bloques rígidos"/"Valores y
  liquidación"/"Porcentajes de días especiales", movidas tal cual desde
  "Configuración general".
- Las solapas "Saldos iniciales"/"Depurar historial de prueba" (antes
  el formulario propio "Reinicio de prueba", con nivel de acceso
  Administrador) se mudan al final. Decisión confirmada explícitamente
  con la clienta: este formulario entero queda SIN esa restricción de
  nivel (`gui_main.construir_secciones` ya no lo suma a `nombres_nivel_
  alto`) — "Vista rápida" tiene que quedar abierta a cualquier usuario
  para uso diario, y los permisos de este sistema son por FORMULARIO
  completo, no por solapa suelta. "Depurar historial de prueba" (la
  acción irreversible) sigue pidiendo la contraseña maestra aparte,
  como siempre — esa es la protección real, no el nivel de acceso a la
  pantalla."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from html import escape

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.gui.estilos import COLOR_ROJO
from app.gui.pantallas.configuracion import (
    _GRUPOS_ESPACIO,
    actualizar_campos_configuracion,
    aplicar_hooks_post_guardar,
    construir_grupos_campos,
    leer_campos_configuracion,
)
from app.gui.pantallas.reinicio_prueba import _PanelDepurarHistorial, _PanelSaldosIniciales
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.negocio.backup import backup_vencido, carpeta_backup, ultimo_backup
from app.negocio.control_pagos import resumen_conteo_vencimientos
from app.negocio.dias import fecha_a_dia_semana, fecha_actual, fecha_real, periodo_actual
from app.negocio.formato import formatear_moneda, mes_texto, periodo_mm_aaaa
from app.negocio.panel_control import (
    calcular_estadisticas_ocupacion,
    calcular_estadisticas_ocupacion_por_unidad,
    calcular_estadisticas_principales,
    calcular_estadisticas_profesionales,
    cumpleanos_y_dias_profesion_proximos,
    fechas_especiales_proximas_dos_meses,
)
from app.repositorio.registro import obtener_repositorio
from PySide6.QtWidgets import QMessageBox, QPushButton

# Mismo valor que usaba el cuadrito en "Panel de control" — ver ese
# módulo (historial completo) para por qué este número puntual.
_ALTO_MINIMO_TARJETA = round(140 * 2 / 3)


def _linea_divisoria() -> QFrame:
    linea = QFrame()
    linea.setFrameShape(QFrame.Shape.HLine)
    linea.setFrameShadow(QFrame.Shadow.Sunken)
    return linea


def _seccion_estadisticas() -> tuple[QWidget, QVBoxLayout]:
    seccion = QWidget()
    layout = QVBoxLayout(seccion)
    layout.setContentsMargins(6, 6, 6, 6)
    return seccion, layout


def _separador_estadisticas() -> QWidget:
    separador = QWidget()
    separador.setObjectName("separadorEstadisticas")
    separador.setFixedHeight(12)
    return separador


def _texto_fecha_hora(momento: datetime, *, con_segundos: bool = False) -> str:
    dia = fecha_a_dia_semana(momento.date())[:3].lower()
    hora = f"{momento.hour:02d}:{momento.minute:02d}"
    if con_segundos:
        hora += f":{momento.second:02d}"
    return f"{dia} {momento.day:02d}-{momento.month:02d}-{momento.year} {hora}hs"


def _texto_fecha(fecha_iso: str) -> str:
    fecha = date.fromisoformat(fecha_iso)
    dia = fecha_a_dia_semana(fecha)[:3].lower()
    return f"{dia} {fecha.day:02d}-{fecha.month:02d}-{fecha.year}"


def _resaltar_si_es_hoy(linea_html: str, es_hoy: bool) -> str:
    if not es_hoy:
        return linea_html
    return f'<span style="color: {COLOR_ROJO}; font-weight: bold;">{linea_html}</span>'


def _agregar_contenido_escrolable(layout: QVBoxLayout, contenido: QWidget) -> None:
    """Ver el docstring de la versión original (`app.gui.pantallas.
    panel_control`, antes de mudarse acá) para el detalle completo de
    por qué hace falta cada parte de esto."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.viewport().setAutoFillBackground(False)
    if isinstance(contenido, QLabel):
        contenido.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    scroll.setWidget(contenido)
    layout.addWidget(scroll, stretch=1)


def _tarjeta_base() -> QFrame:
    tarjeta = QFrame()
    tarjeta.setObjectName("cuadritoInfo")
    tarjeta.setStyleSheet("QFrame#cuadritoInfo { border: 1px solid black; }")
    tarjeta.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    tarjeta.setMinimumHeight(_ALTO_MINIMO_TARJETA)
    return tarjeta


def _tarjeta(titulo: str) -> tuple[QFrame, QVBoxLayout]:
    tarjeta = _tarjeta_base()
    layout = QVBoxLayout(tarjeta)
    encabezado = QLabel(f"{titulo}:")
    encabezado.setStyleSheet("font-style: italic; font-weight: bold;")
    layout.addWidget(encabezado)
    return tarjeta, layout


def _tarjeta_sin_titulo() -> tuple[QFrame, QVBoxLayout]:
    """Mismo cuadrito que `_tarjeta`, sin el encabezado — pedido
    explícito de la clienta sobre "Estadísticas principales mes en
    curso": "dejá todo el cuadro asi como está, pero sacále ese
    título, que quede todo igual pero mas arriba sin ese título para
    que no haya que escrolear" (el contenido ya era largo, el título
    de más empujaba la última línea fuera del alto visible)."""
    tarjeta = _tarjeta_base()
    layout = QVBoxLayout(tarjeta)
    return tarjeta, layout


def _tarjeta_vacia() -> QFrame:
    """El noveno cuadradito, todavía sin asignar — pedido explícito de
    la clienta: "quedando un cuadradito libre abajo para alguna cosa
    que se quiera agregar después". Mismo tamaño/borde que el resto,
    sin título ni contenido."""
    tarjeta = _tarjeta_base()
    QVBoxLayout(tarjeta)
    return tarjeta


class _PanelVistaRapida(QWidget):
    """Grilla de 9 cuadraditos (3x3) — ver el docstring del módulo.
    Contenido de cada cuadradito idéntico al que tenían en "Panel de
    control" (`app.gui.pantallas.panel_control`, antes de esta
    reestructuración) — ese módulo conserva el historial completo de
    cada vuelta de revisión de este diseño."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.actualizar()

    def reiniciar(self) -> None:
        """F5: esta solapa no tiene ningún filtro propio que el operador
        pueda haber cambiado — alcanza con refrescar estos datos."""
        self.actualizar()

    def _armar_ui(self) -> None:
        layout_solapa = QVBoxLayout(self)

        columna_1 = QVBoxLayout()
        columna_1.addWidget(self._armar_tarjeta_periodo_y_backup(), stretch=1)
        columna_1.addWidget(self._armar_tarjeta_profesionales(), stretch=1)
        columna_1.addWidget(self._armar_tarjeta_control_pagos(), stretch=1)

        columna_2 = QVBoxLayout()
        columna_2.addWidget(self._armar_tarjeta_ocupacion(), stretch=1)
        columna_2.addWidget(self._armar_tarjeta_fechas_especiales(), stretch=1)
        columna_2.addWidget(self._armar_tarjeta_cumpleanos(), stretch=1)

        columna_3 = QVBoxLayout()
        columna_3.addWidget(self._armar_tarjeta_estadisticas_principales(), stretch=2)
        columna_3.addWidget(_tarjeta_vacia(), stretch=1)

        fila_columnas = QHBoxLayout()
        fila_columnas.addLayout(columna_1, stretch=1)
        fila_columnas.addLayout(columna_2, stretch=1)
        fila_columnas.addLayout(columna_3, stretch=1)
        layout_solapa.addLayout(fila_columnas, stretch=1)

        self._fecha_ultima_actualizacion = datetime.now().date()
        self._timer_reloj = QTimer(self)
        self._timer_reloj.timeout.connect(self._actualizar_reloj)
        self._timer_reloj.start(1000)
        self._actualizar_reloj()

    # ------------------------------------------------------------ tarjetas

    def _actualizar_reloj(self) -> None:
        ahora = datetime.now()
        self.etiqueta_reloj.setText(_texto_fecha_hora(ahora, con_segundos=True))
        if ahora.date() != self._fecha_ultima_actualizacion:
            self._fecha_ultima_actualizacion = ahora.date()
            self.actualizar()

    def _armar_tarjeta_periodo_y_backup(self) -> QFrame:
        tarjeta, layout = _tarjeta("Período actual y último backup")
        contenido = QWidget()
        layout_contenido = QVBoxLayout(contenido)
        layout_contenido.setContentsMargins(0, 0, 0, 0)
        self.etiqueta_periodo = QLabel()
        layout_contenido.addWidget(self.etiqueta_periodo)
        self.etiqueta_reloj = QLabel()
        layout_contenido.addWidget(self.etiqueta_reloj)
        self.etiqueta_backup = QLabel()
        self.etiqueta_backup.setWordWrap(True)
        layout_contenido.addWidget(self.etiqueta_backup)
        self.etiqueta_estado_backup = QLabel()
        self.etiqueta_estado_backup.setWordWrap(True)
        layout_contenido.addWidget(self.etiqueta_estado_backup)
        layout_contenido.addStretch()
        _agregar_contenido_escrolable(layout, contenido)
        return tarjeta

    def _armar_tarjeta_estadisticas_principales(self) -> QFrame:
        tarjeta, layout = _tarjeta_sin_titulo()
        contenido = QWidget()
        layout_contenido = QVBoxLayout(contenido)
        layout_contenido.setContentsMargins(0, 0, 0, 0)

        seccion_liquidaciones, layout_liquidaciones = _seccion_estadisticas()
        self.etiqueta_total_liquidado = QLabel()
        self.etiqueta_total_liquidado.setStyleSheet("font-weight: bold;")
        layout_liquidaciones.addWidget(self.etiqueta_total_liquidado)
        self.etiqueta_detalle_liquidaciones = QLabel()
        self.etiqueta_detalle_liquidaciones.setWordWrap(True)
        layout_liquidaciones.addWidget(self.etiqueta_detalle_liquidaciones)
        layout_contenido.addWidget(seccion_liquidaciones)

        layout_contenido.addWidget(_separador_estadisticas())

        seccion_resultado, layout_resultado = _seccion_estadisticas()
        self.etiqueta_balance_negocio = QLabel()
        self.etiqueta_balance_negocio.setStyleSheet("font-weight: bold;")
        layout_resultado.addWidget(self.etiqueta_balance_negocio)
        self.etiqueta_detalle_resultado = QLabel()
        self.etiqueta_detalle_resultado.setWordWrap(True)
        layout_resultado.addWidget(self.etiqueta_detalle_resultado)
        layout_contenido.addWidget(seccion_resultado)

        layout_contenido.addWidget(_separador_estadisticas())

        seccion_cobro, layout_cobro = _seccion_estadisticas()
        self.etiqueta_monto_restante_a_cobrar = QLabel()
        self.etiqueta_monto_restante_a_cobrar.setStyleSheet("font-weight: bold;")
        layout_cobro.addWidget(self.etiqueta_monto_restante_a_cobrar)
        self.etiqueta_detalle_cobro = QLabel()
        self.etiqueta_detalle_cobro.setWordWrap(True)
        layout_cobro.addWidget(self.etiqueta_detalle_cobro)
        layout_contenido.addWidget(seccion_cobro)

        layout_contenido.addStretch()
        _agregar_contenido_escrolable(layout, contenido)
        return tarjeta

    def _armar_tarjeta_fechas_especiales(self) -> QFrame:
        tarjeta, layout = _tarjeta("Feriados y fechas especiales próximas")
        self.etiqueta_fechas_especiales = QLabel()
        self.etiqueta_fechas_especiales.setWordWrap(True)
        self.etiqueta_fechas_especiales.setTextFormat(Qt.TextFormat.RichText)
        _agregar_contenido_escrolable(layout, self.etiqueta_fechas_especiales)
        return tarjeta

    def _armar_tarjeta_profesionales(self) -> QFrame:
        tarjeta, layout = _tarjeta("Profesionales")
        self.etiqueta_profesionales = QLabel()
        self.etiqueta_profesionales.setWordWrap(True)
        self.etiqueta_profesionales.setTextFormat(Qt.TextFormat.RichText)
        _agregar_contenido_escrolable(layout, self.etiqueta_profesionales)
        return tarjeta

    def _armar_tarjeta_ocupacion(self) -> QFrame:
        tarjeta, layout = _tarjeta("Ocupación y horas mes en curso")
        self.etiqueta_ocupacion = QLabel()
        self.etiqueta_ocupacion.setWordWrap(True)
        _agregar_contenido_escrolable(layout, self.etiqueta_ocupacion)
        return tarjeta

    def _armar_tarjeta_cumpleanos(self) -> QFrame:
        tarjeta, layout = _tarjeta("Cumpleaños y días de profesión")
        self.etiqueta_cumpleanos = QLabel()
        self.etiqueta_cumpleanos.setWordWrap(True)
        self.etiqueta_cumpleanos.setTextFormat(Qt.TextFormat.RichText)
        _agregar_contenido_escrolable(layout, self.etiqueta_cumpleanos)
        return tarjeta

    def _armar_tarjeta_control_pagos(self) -> QFrame:
        tarjeta, layout = _tarjeta("Control de pagos")
        self.etiqueta_control_pagos = QLabel()
        self.etiqueta_control_pagos.setWordWrap(True)
        self.etiqueta_control_pagos.setTextFormat(Qt.TextFormat.RichText)
        _agregar_contenido_escrolable(layout, self.etiqueta_control_pagos)
        return tarjeta

    def actualizar(self) -> None:
        periodo = periodo_actual(self.conn)
        anio, mes = (int(p) for p in periodo.split("-"))
        self.etiqueta_periodo.setText(f"{mes_texto(mes).capitalize()} de {anio} ({periodo_mm_aaaa(periodo)})")

        momento_backup = ultimo_backup(self.conn)
        frecuencia = self.conn.execute(
            "SELECT FrecuenciaBackupDrive FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()["FrecuenciaBackupDrive"]
        lineas_backup = [
            f"Último backup: {_texto_fecha_hora(momento_backup)}" if momento_backup is not None
            else "Todavía no se generó ningún backup.",
            f"Frecuencia configurada: {frecuencia}" if frecuencia else "Frecuencia configurada: sin definir",
        ]
        self.etiqueta_backup.setText("\n".join(lineas_backup))

        if carpeta_backup(self.conn) is None:
            self.etiqueta_estado_backup.setText("")
            self.etiqueta_estado_backup.setStyleSheet("")
        elif backup_vencido(self.conn, fecha_actual(self.conn)):
            self.etiqueta_estado_backup.setText("ESTADO: VENCIDO")
            self.etiqueta_estado_backup.setStyleSheet(f"color: {COLOR_ROJO}; font-weight: bold;")
        else:
            self.etiqueta_estado_backup.setText("Estado: al día")
            self.etiqueta_estado_backup.setStyleSheet("")

        hoy_real = fecha_real(self.conn)
        fechas = fechas_especiales_proximas_dos_meses(self.conn)
        if fechas:
            texto_fechas = "<br>".join(
                _resaltar_si_es_hoy(
                    f"•  {_texto_fecha(f['Fecha'])} — {escape(f['Descripcion'] or f['Tipo'] or 'Sin descripción')}",
                    date.fromisoformat(f["Fecha"]) == hoy_real,
                )
                for f in fechas
            )
        else:
            texto_fechas = "Sin fechas especiales cargadas para lo que resta del período."
        self.etiqueta_fechas_especiales.setText(texto_fechas)

        prof = calcular_estadisticas_profesionales(self.conn)
        texto_coincidencias = f"Coincidencias en lista de espera: {prof.coincidencias_lista_espera}"
        if prof.coincidencias_lista_espera > 0:
            texto_coincidencias = f'<span style="color:{COLOR_ROJO}; font-weight:bold;">{texto_coincidencias}</span>'
        self.etiqueta_profesionales.setText(
            f"{texto_coincidencias}<br>"
            f"Con plan de pago vigente: {prof.con_plan_pago_vigente}<br>"
            f"Con saldo fuera de tolerancia: {prof.con_saldo_fuera_de_tolerancia}<br>"
            f"Con reservas regulares activas: {prof.con_reservas_regulares_activas}<br>"
            f"Con reservas aisladas activas: {prof.con_reservas_aisladas_activas}<br>"
            f"Horarios incorporados para el mes próximo: {prof.horarios_incorporados_proximo_periodo:.1f}hs<br>"
            f"Horarios liberados para el mes próximo: {prof.horarios_liberados_proximo_periodo:.1f}hs<br>"
            f"Diferencia: {prof.diferencia_horarios_proximo_periodo:+.1f}hs"
        )

        principales = calcular_estadisticas_principales(self.conn)
        desglose = principales.desglose_liquidaciones
        fuera = principales.desglose_fuera_liquidacion
        self.etiqueta_detalle_liquidaciones.setText(
            f"Monto neto reservas regulares: {formatear_moneda(desglose.monto_neto_reservas_regulares)}\n"
            f"Descuentos por feriados no trabajados: {formatear_moneda(desglose.descuento_feriados)}\n"
            f"Descuentos por vacaciones: {formatear_moneda(desglose.descuento_vacaciones)}\n"
            f"Descuentos por licencias: {formatear_moneda(desglose.descuento_licencias)}\n"
            f"Reservas aisladas: {formatear_moneda(desglose.aisladas_en_liquidaciones)}\n"
            f"Feriados trabajados mes anterior: {formatear_moneda(desglose.feriados_trabajados_mes_anterior)}\n"
            f"Feriados trabajados mes en curso: {formatear_moneda(desglose.feriados_trabajados_mes_en_curso)}\n"
            f"Cargos especiales: {formatear_moneda(desglose.cargos_especiales)}\n"
            f"Cuotas de planes de pago: {formatear_moneda(desglose.cuotas_planes_pago)}\n"
            f"Otros ajustes: {formatear_moneda(desglose.otros_ajustes)}"
        )
        self.etiqueta_total_liquidado.setText(
            f"Total liquidado mes en curso: {formatear_moneda(principales.total_liquidado)}"
        )

        self.etiqueta_detalle_resultado.setText(
            f"Total liquidado mes en curso: {formatear_moneda(principales.total_liquidado)}\n"
            f"Horas aisladas por fuera de la liquidación: {formatear_moneda(fuera.aisladas_normales)}\n"
            f"Reservas extraordinarias por fuera de la liquidación: {formatear_moneda(fuera.reservas_extraordinarias)}\n"
            f"Otros conceptos por fuera de la liquidación: {formatear_moneda(fuera.otros_conceptos)}\n"
            f"Gastos operativos: {formatear_moneda(-principales.gastos_operativos)}"
        )
        self.etiqueta_balance_negocio.setText(
            f"Balance del negocio: {formatear_moneda(principales.balance_negocio)}"
        )

        self.etiqueta_detalle_cobro.setText(
            f"Monto liquidado más horas aisladas: {formatear_moneda(principales.monto_a_cobrar_base)}\n"
            f"Monto cobrado hasta el momento: {formatear_moneda(-principales.monto_cobrado)}"
        )
        self.etiqueta_monto_restante_a_cobrar.setText(
            f"Saldo a cobrar del mes en curso: {formatear_moneda(principales.monto_restante_a_cobrar)}"
        )

        ocup = calcular_estadisticas_ocupacion(self.conn)
        lineas_ocupacion = [
            f"Ocupación regular general: {ocup.ocupacion_regular_pct:.1f}%",
            f"Cantidad horas regulares semanales mes en curso: {ocup.horas_regulares_semanales:.1f}hs",
            f"Cantidad horas aisladas mensuales: {ocup.horas_aisladas_mes:.1f}hs",
        ]
        for unidad in calcular_estadisticas_ocupacion_por_unidad(self.conn):
            lineas_ocupacion.append(f"\n{unidad.nombre}:")
            lineas_ocupacion.append(f"Ocupación regular general: {unidad.ocupacion_pct:.1f}%")
            lineas_ocupacion.append(
                f"Cantidad horas regulares semanales mes en curso: {unidad.horas_regulares_semanales:.1f}hs"
            )
            lineas_ocupacion.append(f"Cantidad horas aisladas mensuales: {unidad.horas_aisladas_mes:.1f}hs")
        self.etiqueta_ocupacion.setText("\n".join(lineas_ocupacion))

        eventos = cumpleanos_y_dias_profesion_proximos(self.conn)
        if eventos:
            texto_eventos = "<br>".join(
                _resaltar_si_es_hoy(
                    f"•  {fecha_a_dia_semana(e.fecha_proxima)[:3].lower()} "
                    f"{e.fecha_proxima.day:02d}-{e.fecha_proxima.month:02d} — {escape(e.descripcion)}"
                    + (f" ({e.edad})" if e.edad is not None else ""),
                    e.fecha_proxima == hoy_real,
                )
                for e in eventos
            )
        else:
            texto_eventos = "Sin cumpleaños ni días de profesión para lo que resta del período."
        self.etiqueta_cumpleanos.setText(texto_eventos)

        self._actualizar_tarjeta_control_pagos()

    def _actualizar_tarjeta_control_pagos(self) -> None:
        resumen = resumen_conteo_vencimientos(self.conn)

        def _linea(etiqueta: str, clave: str, *, resaltar: bool = False) -> str:
            texto = f"{etiqueta}: {resumen[clave]}"
            if resaltar and resumen[clave] > 0:
                return f'<span style="color:{COLOR_ROJO}; font-weight:bold;">{texto}</span>'
            return texto

        self.etiqueta_control_pagos.setText("<br>".join([
            _linea("Conceptos por cargar", "por_cargar"),
            _linea("Con vencimiento hoy", "vencimiento_hoy", resaltar=True),
            _linea("Con vencimiento mañana", "vencimiento_mañana", resaltar=True),
            _linea("Con vencimiento en días", "vencimiento_en_dias"),
            _linea("Con vencimiento vencido", "vencimiento_vencido"),
            _linea("Conceptos archivados", "archivados"),
            _linea("Total conceptos", "total"),
        ]))


class PantallaVistaRapidaYConfiguracionEspacio(QWidget):
    """Contenedor de afuera: título Nivel 1 fijo + el `QTabWidget` con
    las ocho solapas (ver docstring del módulo)."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.repositorio = obtener_repositorio(conn, "Configuracion")
        self._entradas: dict[str, QWidget] = {}
        self._armar_ui()
        self.actualizar_configuracion()

    def _armar_ui(self) -> None:
        layout = QVBoxLayout(self)
        titulo = QLabel("Vista rápida y configuración".upper())
        titulo.setObjectName("tituloPantalla")
        layout.addWidget(titulo)

        self.pestanas = QTabWidget()
        self._paneles: list = []

        self.panel_vista_rapida = _PanelVistaRapida(self.conn)
        self.pestanas.addTab(self.panel_vista_rapida, "Vista rápida")
        self._paneles.append(None)  # arma su propia cadena de refresco, sin "Guardar"

        self._indices_configuracion = construir_grupos_campos(
            self.pestanas, self._paneles, self._entradas, _GRUPOS_ESPACIO, self.conn,
        )

        self.panel_saldos = _PanelSaldosIniciales(self.conn)
        self.pestanas.addTab(self.panel_saldos, "Saldos iniciales")
        self._paneles.append(None)
        self.panel_depurar = _PanelDepurarHistorial(self.conn)
        self.pestanas.addTab(self.panel_depurar, "Depurar historial de prueba")
        self._paneles.append(None)

        self.pestanas.tabBar().setDrawBase(False)
        layout.addWidget(self.pestanas, stretch=1)

        # "Guardar" es compartido por las solapas de campos de
        # configuración nomás (Configuración/Grilla y ocupación/Valores
        # y liquidación) — se oculta en el resto (Vista rápida/Saldos
        # iniciales/Depurar historial), que no lo necesitan (tienen sus
        # propios mecanismos, o ninguno).
        self.boton_guardar = QPushButton("Guardar")
        self.boton_guardar.setObjectName("botonPrimario")
        self.boton_guardar.clicked.connect(self._guardar)
        layout.addWidget(self.boton_guardar)

        self.pestanas.currentChanged.connect(self._al_cambiar_solapa)
        self._al_cambiar_solapa(self.pestanas.currentIndex())

    def _al_cambiar_solapa(self, indice: int) -> None:
        self.boton_guardar.setVisible(indice in self._indices_configuracion)
        panel = self._paneles[indice]
        if panel is None:
            return  # solapa con su propia cadena de foco (o sin ninguna)
        self._foco = instalar_enter_avanza_foco(panel.orden + [self.boton_guardar], parent=self)

    def showEvent(self, event) -> None:  # noqa: N802
        """Punto 1.4 (SistemaDF v0.11.2026.10, heredado de "Configuración
        general" — ver CLAUDE.md): al volver a entrar a esta pantalla se
        descarta cualquier cambio sin guardar en las solapas de
        configuración — `_PanelCampos.showEvent` (una por solapa) solo
        pone el foco, no relee la base, así que hace falta este
        `showEvent` de afuera para refrescar los valores reales. F5 no
        pasa por acá (`_panel_mas_interno` de `main_window.py` baja
        directo a la solapa realmente activa) — mismo criterio ya
        establecido en todo el sistema, nada nuevo de esta pantalla."""
        super().showEvent(event)
        self.actualizar_configuracion()

    def actualizar_configuracion(self) -> None:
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
        self.actualizar_configuracion()
