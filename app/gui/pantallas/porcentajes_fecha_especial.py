"""Porcentaje de descuento por tipo de fecha especial (sección 3.17,
DC-01 §1.3 generalizado) — solapa "Porcentajes de días especiales" de
Configuración general.

Pedido explícito de la clienta ("agregame un campo en configuración para
ponerle el porcentaje a cada día especial de estos"): antes solo
"Feriado nacional"/"Día no laborable" tenían un % propio, los dos fijos
en `Configuracion` — esta solapa muestra un campo de % por cada Tipo de
la lista editable "TipoFechaEspecial" (abierta: cualquiera que se sume
ahí aparece acá solo, sin tocar código — ver `app.negocio.feriados`).

No usa `_PanelCampos` de `configuracion.py` (formulario de campos FIJOS
de `Configuracion`): la cantidad de filas acá es dinámica, una por Tipo
vigente, así que se arma a mano — mismo criterio que "Bloques rígidos"
(`bloques_rigidos.py`): se pasa directo a `addTab(...)` del `QTabWidget`
de Configuración general, con su propia cadena de foco Enter/Tab (sin
sumarse al `boton_guardar` compartido, porque esto escribe en una tabla
aparte — `PorcentajeTipoFechaEspecial`, no `Configuracion`)."""
from __future__ import annotations

import sqlite3

from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.procesando import Procesando
from app.negocio.dias import periodo_actual
from app.negocio.feriados import guardar_porcentaje_tipo_fecha_especial, porcentajes_tipo_fecha_especial
from app.negocio.liquidaciones import regenerar_si_corresponde
from app.negocio.listas_editables import valores_lista
from app.repositorio.registro import obtener_repositorio


class _PanelPorcentajesTipoFechaEspecial(QWidget):
    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.setObjectName("panelSolapa")
        self.conn = conn
        self._spines: dict[str, QDoubleSpinBox] = {}
        self.orden: list[QWidget] = []
        self._armar_ui()
        self.actualizar()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self.orden:
            self.orden[0].setFocus()

    def reiniciar(self) -> None:
        """F5: `actualizar()` ya vuelve cada % al valor guardado."""
        self.actualizar()
        if self.orden:
            self.orden[0].setFocus()

    def _armar_ui(self) -> None:
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        contenido = QWidget()
        layout = QVBoxLayout(contenido)
        etiqueta = QLabel(
            "Porcentaje de descuento que aplica en la liquidación cada tipo de fecha especial (\"Tipo\" en "
            "Fechas especiales) — 0% no descuenta nada. Para un día puntual con un porcentaje distinto al de "
            "su tipo, usá el campo \"% especial\" de esa fecha en Fechas especiales."
        )
        etiqueta.setWordWrap(True)
        layout.addWidget(etiqueta)

        self._formulario = QFormLayout()
        layout.addLayout(self._formulario)
        layout.addStretch()

        # "Guardar porcentajes" (no "Guardar" a secas): esta solapa vive
        # dentro de Configuración general, que ya tiene su PROPIO botón
        # "Guardar" compartido por las demás solapas (fuera del
        # `QTabWidget`, siempre visible) — ese botón no guarda nada de
        # acá (estos campos no son parte de `Configuracion`, viven en
        # `PorcentajeTipoFechaEspecial`), así que un segundo botón con el
        # mismo texto, apilado justo encima, sería confuso.
        self.boton_guardar = QPushButton("Guardar porcentajes")
        self.boton_guardar.setObjectName("botonPrimario")
        self.boton_guardar.clicked.connect(self._guardar)
        layout.addWidget(self.boton_guardar)

        scroll.setWidget(contenido)
        layout_externo.addWidget(scroll)

    def actualizar(self) -> None:
        # Rearma las filas desde cero: la lista de Tipos es dinámica
        # (puede haber cambiado en "Listas editables" desde la última
        # vez que se entró acá).
        while self._formulario.rowCount():
            self._formulario.removeRow(0)
        self._spines.clear()

        porcentajes = porcentajes_tipo_fecha_especial(self.conn)
        for tipo in valores_lista(self.conn, "TipoFechaEspecial"):
            spin = QDoubleSpinBox()
            spin.setRange(0, 100)
            spin.setDecimals(2)
            spin.setSuffix(" %")
            spin.setValue(porcentajes.get(tipo, 0.0))
            self._formulario.addRow(tipo, spin)
            self._spines[tipo] = spin
        self._valores_cargados = {tipo: spin.value() for tipo, spin in self._spines.items()}

        self.orden = list(self._spines.values()) + [self.boton_guardar]
        self._foco = instalar_enter_avanza_foco(self.orden, parent=self)

    def _guardar(self) -> None:
        hubo_cambios = any(
            spin.value() != self._valores_cargados.get(tipo, 0.0) for tipo, spin in self._spines.items()
        )
        for tipo, spin in self._spines.items():
            guardar_porcentaje_tipo_fecha_especial(self.conn, tipo, spin.value())
        self.conn.commit()
        self._regenerar_liquidaciones_si_corresponde(hubo_cambios)
        self._valores_cargados = {tipo: spin.value() for tipo, spin in self._spines.items()}
        QMessageBox.information(self, "Porcentajes de días especiales", "Porcentajes guardados.")

    def _regenerar_liquidaciones_si_corresponde(self, hubo_cambios: bool) -> None:
        """Mismo criterio que `configuracion._regenerar_liquidaciones_si_
        corresponde` (los siete campos de "Valores y liquidación" que
        afectan un saldo ya liquidado): un % que cambia acá puede
        modificar el descuento de un feriado ya calculado, así que
        regenera TODAS las liquidaciones ya emitidas del período actual,
        sin acotar a ningún profesional puntual — el cambio es general,
        no de un feriado específico (a diferencia de `catalogos.
        _regenerar_liquidaciones_del_periodo_actual`)."""
        if not hubo_cambios:
            return
        periodo = periodo_actual(self.conn)
        ids_profesional = {
            f["IdProfesional"] for f in obtener_repositorio(self.conn, "LiquidacionEmitida").listar(Periodo=periodo)
        }
        with Procesando(self, "Regenerando liquidaciones...") as procesando:
            for id_profesional in ids_profesional:
                regenerar_si_corresponde(self.conn, id_profesional=id_profesional, periodo=periodo)
                procesando.tick()
        if ids_profesional:
            QMessageBox.information(
                self, "Porcentajes de días especiales",
                f"Se regeneraron {len(ids_profesional)} liquidación(es) ya emitida(s) del período {periodo}: "
                "quedaron marcadas como no enviadas.",
            )
