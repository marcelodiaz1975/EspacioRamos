"""Sonido compartido para los carteles de alerta de TODO el sistema (pedido
explícito de la clienta: "cambiame el sonido del alerta de proceso
completado por el de este audio que adjunto", para todos los carteles de
éxito del sistema — Avance de mes, Aumentos, regenerar liquidaciones,
Registrar pagos, Placas, etc. — no uno puntual).

`QMessageBox.information/critical/warning/question(...)` son, por
convención ya establecida en todo el código (ver CLAUDE.md, decenas de
pantallas), los cuatro mecanismos que usa cada formulario para sus propios
carteles de éxito/error/advertencia/confirmación — nunca hubo un helper
compartido al que enganchar un sonido sin tocar cada uno de esos ~150 call
sites de ~25 pantallas una por una. En vez de eso, `instalar_sonidos_
alerta()` parchea los cuatro métodos estáticos UNA sola vez al arrancar la
app (`gui_main.main`, mismo criterio que `instalar_traduccion_es`) para
que reproduzcan el audio configurado justo antes de mostrarse, sin
importar desde qué pantalla se llame ni qué texto tenga — cualquier
pantalla nueva que use estos cuatro métodos para su propio cartel queda
cubierta de entrada, sin tener que acordarse de instalar nada pantalla por
pantalla.

Segunda ronda (pedido explícito de la clienta: "quiero seleccionar si se
puede el sonido de alerta por proceso exitoso, por error, etc... subirlo
desde el mismo sistema"): los cuatro tipos (Éxito/Error/Advertencia/
Confirmación) ahora leen su propio archivo desde `Configuracion.Sonido
{Exito,Error,Advertencia,Confirmacion}` (ver la solapa "Sonidos de alerta"
en `app.gui.pantallas.configuracion`, campo de ruta con botón "Elegir",
mismo mecanismo que `RutaLogo`) en vez de un único archivo fijo para
Éxito nomás. Pedido explícito de la clienta sobre el alcance: UN sonido
por tipo, igual en todo el sistema — "por sectores" queda para una ronda
futura si hace falta, no se implementa acá.

La conexión a la base no existe todavía cuando se instala este parche
(`instalar_sonidos_alerta()` corre antes del login, antes de `init_
database` — ver `gui_main.main`) y conviene no acoplar el parche a una
conexión puntual que después puede cerrarse/reabrirse durante el arranque
(detección de base desactualizada, etc.) — `establecer_conexion(conn)` se
llama recién una vez, justo antes de construir `VentanaPrincipal` (ya
pasado todo ese reemplazo de conexión; de ahí en más `conn` no vuelve a
cambiar durante la sesión — una restauración de backup en caliente cierra
todo el programa en vez de reabrir una conexión nueva, ver `panel_control.
_restaurar_backup`). Hasta ese momento (carteles tempranos del arranque,
antes del login) no hay sonido configurado para ningún tipo: se sigue el
comportamiento de siempre (sin sonido para error/advertencia/confirmación;
Éxito cae al default embebido, ver abajo)."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QMessageBox

from app.gui.recursos import RUTA_SONIDO_PROCESO_COMPLETADO

# (columna de Configuracion, método estático de QMessageBox que dispara
# ese tipo de cartel, default embebido si no hay override configurado).
# Solo "Éxito" tiene default propio (el audio que ya venía reemplazando el
# sonido de sistema desde la ronda anterior) — los otros tres no sonaban
# antes de esta ronda, así que sin configurar quedan en silencio (ningún
# cambio de comportamiento para quien no usa la pestaña nueva).
_TIPOS: dict[str, tuple[str, Path | None]] = {
    "SonidoExito": ("information", RUTA_SONIDO_PROCESO_COMPLETADO),
    "SonidoError": ("critical", None),
    "SonidoAdvertencia": ("warning", None),
    "SonidoConfirmacion": ("question", None),
}

_conn: sqlite3.Connection | None = None
_efectos: dict[str, QSoundEffect] = {}
_rutas_cargadas: dict[str, str | None] = {}


def establecer_conexion(conn: sqlite3.Connection) -> None:
    """Ver el docstring del módulo: se llama una sola vez, ya con el login
    resuelto y la conexión final de la sesión en mano."""
    global _conn
    _conn = conn


def _ruta_configurada(columna: str) -> str | None:
    if _conn is None:
        return None
    fila = _conn.execute(f"SELECT {columna} FROM Configuracion WHERE IdConfiguracion = 1").fetchone()  # noqa: S608 (columna fija, no input de usuario)
    return fila[columna] if fila else None


def _efecto_sonido(columna: str) -> QSoundEffect | None:
    """Un `QSoundEffect` por tipo, creado recién la primera vez que hace
    falta (necesita que ya exista una `QApplication`/loop de eventos
    corriendo) y RECREADO si la ruta efectiva cambió desde la última vez
    (la clienta elige un archivo nuevo en Configuración sin reiniciar el
    programa)."""
    _, default = _TIPOS[columna]
    ruta = _ruta_configurada(columna) or (str(default) if default else None)
    if ruta is None:
        return None
    if _rutas_cargadas.get(columna) != ruta:
        efecto = QSoundEffect()
        efecto.setSource(QUrl.fromLocalFile(ruta))
        _efectos[columna] = efecto
        _rutas_cargadas[columna] = ruta
    return _efectos[columna]


def instalar_sonidos_alerta() -> None:
    """Llamar una sola vez al arrancar la app (`gui_main.main`, después de
    crear la `QApplication`). Envuelve los cuatro métodos de `QMessageBox`
    que estén instalados en ese momento (en producción, siempre los
    reales de Qt) — cualquier llamado posterior, sin importar desde qué
    pantalla, reproduce primero el audio configurado (si hay alguno) y
    recién después muestra el cartel de siempre con los mismos argumentos
    y el mismo valor de retorno."""
    for columna, (metodo, _default) in _TIPOS.items():
        original = getattr(QMessageBox, metodo)

        def _con_sonido(*args: Any, _columna: str = columna, _original: Any = original, **kwargs: Any) -> Any:
            efecto = _efecto_sonido(_columna)
            if efecto is not None:
                efecto.play()
            return _original(*args, **kwargs)

        setattr(QMessageBox, metodo, staticmethod(_con_sonido))
