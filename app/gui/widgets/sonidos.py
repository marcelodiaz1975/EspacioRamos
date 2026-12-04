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

Tercera ronda (pedido explícito de la clienta, al subir un sonido propio
de Éxito y notar que seguía sonando también el "plium" de siempre):
"me gustaría identificar con un check para las cuatro posibilidades si
quiero mantener además ese sonido por defecto que viene con el sistema...
elijo yo si quiero los dos, el que yo cargo solo, el que viene con el
sistema solo, o sin sonido alguno." `Configuracion.Sonido{Exito,Error,
Advertencia,Confirmacion}MantenerDefault` (booleano, default apagado —
mismo criterio de "cero cambio de comportamiento para quien no toca la
pestaña nueva" de la ronda anterior) controla, por tipo, si el default
embebido se reproduce TAMBIÉN cuando hay un sonido propio cargado (antes,
el propio pisaba al default por completo) — ver `_efectos_a_reproducir`.
Con el check apagado (default) o sin sonido propio cargado, el
comportamiento es exactamente el de antes de esta ronda.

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


def _valor_configurado(columna: str) -> Any:
    if _conn is None:
        return None
    fila = _conn.execute(f"SELECT {columna} FROM Configuracion WHERE IdConfiguracion = 1").fetchone()  # noqa: S608 (columna fija, no input de usuario)
    return fila[columna] if fila else None


def _mantener_default(columna: str) -> bool:
    return bool(_valor_configurado(f"{columna}MantenerDefault"))


def _efecto_para_ruta(clave_cache: str, ruta: str) -> QSoundEffect:
    """Un `QSoundEffect` por `clave_cache`, creado recién la primera vez
    que hace falta (necesita que ya exista una `QApplication`/loop de
    eventos corriendo) y RECREADO si la ruta cambió desde la última vez
    (la clienta elige un archivo nuevo en Configuración sin reiniciar el
    programa)."""
    if _rutas_cargadas.get(clave_cache) != ruta:
        efecto = QSoundEffect()
        efecto.setSource(QUrl.fromLocalFile(ruta))
        _efectos[clave_cache] = efecto
        _rutas_cargadas[clave_cache] = ruta
    return _efectos[clave_cache]


def _efectos_a_reproducir(columna: str) -> list[QSoundEffect]:
    """Qué `QSoundEffect`(s) disparar para este tipo, en orden — ver el
    docstring del módulo (tercera ronda). Con un sonido propio cargado Y
    "mantener default" tildado, los dos (default primero, el propio
    después); con un sonido propio cargado y el check apagado, solo el
    propio (comportamiento de la ronda anterior); sin sonido propio
    cargado, solo el default si lo hay (Éxito) o ninguno (los otros
    tres) — el check no tiene nada para agregar en ese caso."""
    _, default = _TIPOS[columna]
    override = _valor_configurado(columna)
    efectos = []
    if override:
        if default is not None and _mantener_default(columna):
            efectos.append(_efecto_para_ruta(f"{columna}:default", str(default)))
        efectos.append(_efecto_para_ruta(f"{columna}:override", override))
    elif default is not None:
        efectos.append(_efecto_para_ruta(f"{columna}:default", str(default)))
    return efectos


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
            for efecto in _efectos_a_reproducir(_columna):
                efecto.play()
            return _original(*args, **kwargs)

        setattr(QMessageBox, metodo, staticmethod(_con_sonido))
