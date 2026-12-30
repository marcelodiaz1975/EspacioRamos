"""Backup y avance de mes (Etapa 6.1, FA1) — antes "Panel de control".

Reestructuración de formularios (pedido explícito de la clienta, ver
CLAUDE.md "Rediseño/reubicación de algunos formularios y solapas" para
la cita completa): los seis cuadritos informativos + "Estadísticas
principales mes en curso" que vivían en esta misma solapa se mudaron a
la solapa "Vista rápida" del formulario nuevo "Vista rápida y
configuración" (`app.gui.pantallas.vista_rapida_espacio` — ese módulo
conserva el historial completo de cada vuelta de revisión de esos
cuadritos, el contenido de cada uno no cambió, solo dónde viven). Esta
solapa se renombra a "Backup y avance de mes" y se queda solo con la
parte de arriba: los tres botones (Generar backup ahora/Restaurar
backup/Avanzar de mes) con su explicación al lado de cada uno. El
formulario entero (con su segunda solapa "Importación datos desde
Excel", sin cambios) se muda de la categoría del espacio a "Parámetros
del sistema", como primer formulario de esa categoría."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.gui.estilos import COLOR_ROJO, COLOR_TEXTO_CLARO
from app.gui.pantallas.importacion import _PanelImportacion
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.procesando import Procesando
from app.negocio.avance_mes import avanzar_mes, pedidos_activos_vencidos, puede_avanzarse_mes
from app.negocio.backup import (
    _ruta_base_datos,
    carpeta_backup,
    generar_backup,
    listar_backups,
    modo_sin_sincronizar_activo,
    restaurar_backup_desde,
)
from app.negocio.dias import periodo_actual

_ANCHO_BOTON = 220

_TEXTO_EXPLICACION_BACKUP = (
    "Generar backup ahora copia la base de datos y toda la carpeta de archivos generados a la carpeta de "
    "backup configurada, sin esperar a que se cumpla la frecuencia automática."
)
_TEXTO_EXPLICACION_RESTAURAR = (
    "Restaurar backup reemplaza la base de datos actual por un backup elegido de una carpeta de Google "
    "Drive — lo que se haya cargado después de ese backup se pierde. El programa se cierra al terminar; "
    "hay que volver a abrirlo para seguir trabajando con los datos restaurados."
)
_TEXTO_EXPLICACION_AVANZAR = (
    "Avanzar de mes realiza el pase de un mes a otro en el sistema. Este proceso ubica virtualmente al "
    "operador en el nuevo período cualquier sea la fecha real del día."
)


def _linea_divisoria() -> QFrame:
    linea = QFrame()
    linea.setFrameShape(QFrame.Shape.HLine)
    linea.setFrameShadow(QFrame.Shadow.Sunken)
    return linea


def _texto_explicacion(texto: str) -> QLabel:
    etiqueta = QLabel(texto)
    etiqueta.setWordWrap(True)
    etiqueta.setStyleSheet("border: 1px solid black; padding: 8px;")
    return etiqueta


class PantallaBackupYAvanceMes(QWidget):
    """Contenedor de afuera: título Nivel 1 fijo ("Backup y avance de
    mes") + las dos solapas (`_PanelBackupYAvanceMes`/`_PanelImportacion`,
    ver docstring del módulo)."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._armar_ui()
        self.actualizar()

    def _armar_ui(self) -> None:
        layout = QVBoxLayout(self)

        self.titulo = QLabel("Backup y avance de mes".upper())
        self.titulo.setObjectName("tituloPantalla")
        layout.addWidget(self.titulo)

        solapas = QTabWidget()
        self.panel_backup_avance = _PanelBackupYAvanceMes(self.conn)
        solapas.addTab(self.panel_backup_avance, "Backup y avance de mes")
        self.panel_importacion = _PanelImportacion(self.conn)
        solapas.addTab(self.panel_importacion, "Importación datos desde Excel")
        solapas.tabBar().setDrawBase(False)
        layout.addWidget(solapas, stretch=1)

    def actualizar(self) -> None:
        self.panel_backup_avance.actualizar()


class _PanelBackupYAvanceMes(QWidget):
    """Solapa "Backup y avance de mes": los tres botones (Generar backup
    ahora/Restaurar backup/Avanzar de mes) con su explicación al lado de
    cada uno — ver el docstring del módulo para qué se sacó de acá."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.actualizar()
        self.boton_backup.setFocus()

    def reiniciar(self) -> None:
        """F5: esta solapa no tiene ningún filtro propio que el operador
        pueda haber cambiado — alcanza con refrescar esos datos y
        devolver el foco al primer botón, igual que `showEvent`."""
        self.actualizar()
        self.boton_backup.setFocus()

    def _armar_ui(self) -> None:
        layout_solapa = QVBoxLayout(self)

        # Aviso permanente mientras esta instalación esté en "modo local,
        # sin sincronizar" (ver app.negocio.backup, sección "Backup y
        # sincronización" de CLAUDE.md) — oculto en el caso normal,
        # self.actualizar() lo muestra/oculta según corresponda.
        self.etiqueta_modo_sin_sincronizar = QLabel(
            "MODO LOCAL, SIN SINCRONIZAR — los backups están deshabilitados en esta instalación. "
            "Restaurá la versión sincronizada desde Google Drive en cuanto puedas."
        )
        self.etiqueta_modo_sin_sincronizar.setWordWrap(True)
        self.etiqueta_modo_sin_sincronizar.setStyleSheet(
            f"background-color: {COLOR_ROJO}; color: {COLOR_TEXTO_CLARO}; font-weight: bold; padding: 8px;"
        )
        self.etiqueta_modo_sin_sincronizar.setVisible(False)
        layout_solapa.addWidget(self.etiqueta_modo_sin_sincronizar)

        self.boton_backup = QPushButton("Generar backup ahora")
        self.boton_backup.setObjectName("botonSecundario")
        self.boton_backup.setFixedWidth(_ANCHO_BOTON)
        self.boton_backup.clicked.connect(self._generar_backup)
        self.etiqueta_explicacion_backup = _texto_explicacion(_TEXTO_EXPLICACION_BACKUP)
        fila_backup = QHBoxLayout()
        fila_backup.addWidget(self.boton_backup, alignment=Qt.AlignmentFlag.AlignTop)
        fila_backup.addWidget(self.etiqueta_explicacion_backup, stretch=1)

        self.boton_restaurar = QPushButton("Restaurar backup")
        self.boton_restaurar.setObjectName("botonSecundario")
        self.boton_restaurar.setFixedWidth(_ANCHO_BOTON)
        self.boton_restaurar.clicked.connect(self._restaurar_backup)
        self.etiqueta_explicacion_restaurar = _texto_explicacion(_TEXTO_EXPLICACION_RESTAURAR)
        fila_restaurar = QHBoxLayout()
        fila_restaurar.addWidget(self.boton_restaurar, alignment=Qt.AlignmentFlag.AlignTop)
        fila_restaurar.addWidget(self.etiqueta_explicacion_restaurar, stretch=1)

        self.boton_avanzar = QPushButton("Avanzar de mes")
        self.boton_avanzar.setObjectName("botonPrimario")
        self.boton_avanzar.setFixedWidth(_ANCHO_BOTON)
        self.boton_avanzar.clicked.connect(self._avanzar_mes)
        self.etiqueta_explicacion_avanzar = _texto_explicacion(_TEXTO_EXPLICACION_AVANZAR)
        fila_avanzar = QHBoxLayout()
        fila_avanzar.addWidget(self.boton_avanzar, alignment=Qt.AlignmentFlag.AlignTop)
        fila_avanzar.addWidget(self.etiqueta_explicacion_avanzar, stretch=1)

        layout_solapa.addLayout(fila_backup)
        layout_solapa.addLayout(fila_restaurar)
        layout_solapa.addWidget(_linea_divisoria())
        layout_solapa.addLayout(fila_avanzar)
        layout_solapa.addStretch(1)

        self._foco = instalar_enter_avanza_foco(
            [self.boton_backup, self.boton_restaurar, self.boton_avanzar], parent=self,
        )

    def actualizar(self) -> None:
        ruta_db = _ruta_base_datos(self.conn)
        self.etiqueta_modo_sin_sincronizar.setVisible(
            ruta_db is not None and modo_sin_sincronizar_activo(ruta_db)
        )

    def _avanzar_mes(self) -> None:
        periodo = periodo_actual(self.conn)

        if not puede_avanzarse_mes(self.conn):
            QMessageBox.information(
                self, "Avanzar de mes",
                f"Ya estás parado en el período {periodo}, un mes por delante de la fecha real de hoy. "
                "No se puede avanzar más de un período hasta que la fecha real alcance ese mes.",
            )
            return

        confirmacion = QMessageBox.question(
            self, "Avanzar de mes",
            f"¿Confirmás el avance de mes para el período {periodo}? Esta acción traspasa saldos, "
            f"cierra cuotas y genera el snapshot mensual.",
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return

        vencidos = pedidos_activos_vencidos(self.conn)
        eliminar_vencidos = False
        if vencidos:
            cantidad = len(vencidos)
            pedido_o_pedidos = "pedido" if cantidad == 1 else "pedidos"
            respuesta_vencidos = QMessageBox.question(
                self, "Lista de espera — pedidos vencidos",
                f"Hay {cantidad} {pedido_o_pedidos} Activo(s) en Lista de espera vencidos: superaron la "
                "retención configurada en Configuración. ¿Confirmás eliminarlos ahora?\n\n"
                "Si elegís \"No\" se conservan un tiempo más: podés eliminarlos a mano cuando quieras "
                "(descartando el pedido) o esperar a que se vuelva a avisar en un próximo avance de mes.",
            )
            eliminar_vencidos = respuesta_vencidos == QMessageBox.StandardButton.Yes

        with Procesando(self, "Procesando avance de mes..."):
            resumen = avanzar_mes(
                self.conn, periodo_cerrado=periodo, eliminar_activos_vencidos_lista_espera=eliminar_vencidos,
            )
            self.conn.commit()
        mensaje_backup = (
            f"Backup previo generado en:\n{resumen.ruta_backup}\n\n" if resumen.backup_generado
            else "No se generó backup previo (falta configurar la carpeta de backup).\n\n"
        )
        mensaje_plazos = (
            f" Se aplicó el plazo extendido automático a {resumen.plazos_extendidos_automaticos_aplicados} "
            f"profesional(es)."
            if resumen.plazos_extendidos_automaticos_aplicados else ""
        )
        mensaje_fechas_especiales = (
            f" Se eliminaron {resumen.fechas_especiales_antiguas_eliminadas} feriado(s)/fecha(s) especial(es) "
            f"que ya no tienen efecto en liquidaciones nuevas."
            if resumen.fechas_especiales_antiguas_eliminadas else ""
        )
        QMessageBox.information(
            self, "Avance de mes completado",
            f"{mensaje_backup}Se traspasó el saldo de {resumen.profesionales_con_traspaso} profesional(es), se cerraron "
            f"{resumen.cuotas_cerradas} cuota(s) y se generó el snapshot #{resumen.id_snapshot}."
            f"{mensaje_plazos}{mensaje_fechas_especiales}",
        )
        # Bug real reportado por la clienta: el badge de período (barra de
        # estado, `VentanaPrincipal._actualizar_badge_periodo`) se queda
        # con el período viejo hasta reiniciar la app — solo se refresca
        # al cambiar de Seccion (`_cambiar_seccion`), que acá no ocurre
        # (el operador se queda en esta pantalla). `getattr` con default
        # porque esta pantalla también se instancia sola en los tests,
        # sin ventana principal real detrás (mismo criterio que
        # `lista_espera.py`/`self.window()`).
        actualizar_badge = getattr(self.window(), "_actualizar_badge_periodo", None)
        if actualizar_badge is not None:
            actualizar_badge()
        actualizar_barra_fecha_ficticia = getattr(self.window(), "_actualizar_barra_fecha_ficticia", None)
        if actualizar_barra_fecha_ficticia is not None:
            actualizar_barra_fecha_ficticia()
        self.actualizar()

    def _generar_backup(self) -> None:
        try:
            ruta = generar_backup(self.conn)
        except ValueError as error:
            QMessageBox.warning(self, "Generar backup", str(error))
            return
        QMessageBox.information(self, "Generar backup", f"Backup generado en:\n{ruta}")
        self.actualizar()

    def _restaurar_backup(self) -> None:
        """Restauración manual, a pedido — a diferencia de las dos vías
        automáticas de `gui_main.py` (instalación nueva / base
        desactualizada), acá el operador elige CUÁL backup restaurar, no
        siempre el más reciente (`listar_backups`, no `buscar_backup_
        mas_reciente`). Como la restauración reemplaza el archivo de la
        base en el lugar, hay que cerrar esta conexión (compartida por
        toda la ventana) antes de tocarlo — y como no hay forma segura de
        reabrir una conexión nueva y "pasarla" a todos los demás paneles
        ya construidos, la única salida consistente es cerrar el programa
        entero después: el sistema operativo libera el lock de instancia
        única solo con que el proceso termine (ver `BloqueoInstanciaUnica`),
        sin necesitar ningún código extra acá."""
        carpeta_sugerida = str(carpeta_backup(self.conn) or "")
        carpeta = QFileDialog.getExistingDirectory(
            self, "Elegir la carpeta de backups de Google Drive", carpeta_sugerida,
        )
        if not carpeta:
            return
        backups = listar_backups(Path(carpeta))
        if not backups:
            QMessageBox.warning(self, "Restaurar backup", f"No se encontró ningún backup en {carpeta}.")
            return
        nombres = [b.name for b in backups]
        nombre_elegido, confirmado = QInputDialog.getItem(
            self, "Restaurar backup", "Elegí qué backup restaurar (el más reciente aparece primero):",
            nombres, 0, False,
        )
        if not confirmado:
            return
        origen = backups[nombres.index(nombre_elegido)]
        if not list(origen.glob("*.db")):
            QMessageBox.warning(
                self, "Restaurar backup", f"El backup en {origen} no tiene ningún archivo de base de datos.",
            )
            return
        respuesta = QMessageBox.question(
            self, "Restaurar backup",
            f"Esto va a reemplazar la base de datos actual por el backup \"{origen.name}\" — lo que se "
            "haya cargado después de ese momento se va a perder.\n\n"
            "Después de restaurar, el programa se cierra — hay que volver a abrirlo para seguir trabajando "
            "con los datos restaurados.\n\n¿Confirmás?",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        db_path = _ruta_base_datos(self.conn)
        if db_path is None:
            QMessageBox.warning(self, "Restaurar backup", "No se pudo determinar la ruta de la base de datos.")
            return
        self.conn.close()
        try:
            restaurar_backup_desde(origen, db_path)
        except ValueError as error:
            QMessageBox.warning(self, "Restaurar backup", str(error))
            return
        QMessageBox.information(
            self, "Restaurar backup", f"Se restauró: {origen.name}.\n\nEl programa se va a cerrar ahora.",
        )
        QApplication.instance().quit()
