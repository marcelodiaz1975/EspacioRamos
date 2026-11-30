"""`QDoubleSpinBox` para un monto que no necesita la presentación completa
de moneda de `_SpinMonto`/`_SpinMoneda` (duplicadas en reservas.py/pagos.py/
configuracion.py, con el "$ 1.234,56" de `formatear_moneda`) — mismo campo
"pelado" de siempre (sin "$", sin separador de miles en pantalla), pero ya
sin el bug real reportado por la clienta: tipear el decimal con "." en vez
de "," lo leía como separador de miles y multiplicaba el monto por 100 (ver
`app.negocio.formato.parsear_moneda`)."""
from __future__ import annotations

from PySide6.QtWidgets import QDoubleSpinBox

from app.negocio.formato import parsear_moneda


class SpinMontoSimple(QDoubleSpinBox):
    def valueFromText(self, text: str) -> float:  # noqa: N802 (nombre impuesto por Qt)
        return parsear_moneda(text)
