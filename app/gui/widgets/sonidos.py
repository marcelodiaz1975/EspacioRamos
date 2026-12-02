"""Sonido compartido para los carteles de éxito/"proceso completado" de
TODO el sistema (pedido explícito de la clienta: "cambiame el sonido del
alerta de proceso completado por el de este audio que adjunto", para
todos los carteles de éxito del sistema — Avance de mes, Aumentos,
regenerar liquidaciones, Registrar pagos, Placas, etc. — no uno
puntual).

`QMessageBox.information(...)` es, por convención ya establecida en todo
el código (ver CLAUDE.md, decenas de pantallas), el mecanismo que usa
cada formulario para su propio "cartel de éxito"/"proceso completado" —
nunca hubo un helper compartido al que enganchar un sonido sin tocar
cada uno de esos ~120 call sites de ~25 pantallas una por una. En vez de
eso, `instalar_sonido_proceso_completado()` parchea el método estático
`QMessageBox.information` UNA sola vez al arrancar la app
(`gui_main.main`, mismo criterio que `instalar_traduccion_es`) para que
reproduzca el audio de la clienta justo antes de mostrarse, sin importar
desde qué pantalla se llame ni qué texto tenga — cualquier pantalla
nueva que use `QMessageBox.information` para su propio cartel de éxito
queda cubierta de entrada, sin tener que acordarse de instalar nada
pantalla por pantalla."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QMessageBox

from app.gui.recursos import RUTA_SONIDO_PROCESO_COMPLETADO

_efecto: QSoundEffect | None = None


def _efecto_sonido() -> QSoundEffect:
    """`QSoundEffect` se crea una sola vez, y recién la primera vez que
    hace falta (no al importar este módulo) — necesita que ya exista una
    `QApplication`/loop de eventos corriendo, que todavía no pasó al
    definirse este módulo."""
    global _efecto
    if _efecto is None:
        _efecto = QSoundEffect()
        _efecto.setSource(QUrl.fromLocalFile(str(RUTA_SONIDO_PROCESO_COMPLETADO)))
    return _efecto


def instalar_sonido_proceso_completado() -> None:
    """Llamar una sola vez al arrancar la app (`gui_main.main`, después de
    crear la `QApplication`). Envuelve el `QMessageBox.information` que
    esté instalado en ese momento (en producción, siempre el real de Qt)
    — cualquier llamado posterior a `QMessageBox.information(...)`, sin
    importar desde qué pantalla, reproduce primero el audio y recién
    después muestra el cartel de siempre con los mismos argumentos y el
    mismo valor de retorno."""
    original = QMessageBox.information

    def _information_con_sonido(*args: Any, **kwargs: Any) -> Any:
        _efecto_sonido().play()
        return original(*args, **kwargs)

    QMessageBox.information = staticmethod(_information_con_sonido)
