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

Cuarta ronda (pregunta explícita de la clienta, retomando el "plium" de
la ronda anterior): "no hay forma de desactivar con el sistema los
sonidos por defecto de Windows..?" — investigado: el beep nativo que
Windows asocia a cada ícono de alerta (Asterisco/Exclamación/Alto
crítico/Pregunta) lo dispara Qt mismo al MOSTRAR un `QMessageBox` cuyo
`icon` (el enum, seteado por `setIcon()` — las cuatro funciones
estáticas de Qt lo hacen internamente según cuál se llame) no es
`NoIcon`, replicando a propósito el look&feel nativo de Windows. El
truco ya documentado en la comunidad de Qt para evitarlo sin perder el
ícono visual: en vez de `setIcon(icono_real)`, usar `setIcon(NoIcon)` +
`setIconPixmap(...)` con el pixmap de ese ícono (que si se puede leer
armando un `QMessageBox` descartable que nunca se muestra — el beep se
dispara al MOSTRAR el diálogo, no al construirlo/al llamar `setIcon`
sobre uno que nunca se exhibe).

`_mostrar_sin_beep` reimplementa a mano la firma de las cuatro
funciones estáticas de Qt (parent, title, text, buttons, defaultButton)
armando el `QMessageBox` así, en vez de delegar en el método real de
Qt. Como esto no se puede probar en este entorno (Linux, sin Windows
real para confirmar que el beep efectivamente deja de sonar) y cambia
la forma en que se arma CUALQUIER cartel de los ~350 call sites del
sistema, queda detrás de un flag nuevo, apagado por default
(`Configuracion.SuprimirSonidoNativoWindows`, solapa "Sonidos de
alerta") — con el flag apagado (default), `_con_sonido` sigue
delegando en el método real de Qt exactamente como antes de esta ronda
(cero cambio de comportamiento, y los tests que monkeypatchean
`QMessageBox.{método}` para no abrir un diálogo real durante la suite
siguen funcionando igual). Con el flag prendido, cualquier pantalla
nueva que llame a estos cuatro métodos queda cubierta de entrada, sin
tener que tocar nada pantalla por pantalla — mismo criterio que el
resto de este mecanismo.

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
from app.negocio.archivos_generados import elegir_sonido_al_azar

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

# Ícono y botones por default de cada uno de los cuatro métodos
# estáticos de Qt — usados por `_mostrar_sin_beep` para reconstruir el
# cartel a mano sin pasar por el camino que dispara el beep nativo de
# Windows (ver el docstring del módulo, cuarta ronda).
_ICONOS: dict[str, QMessageBox.Icon] = {
    "information": QMessageBox.Icon.Information,
    "critical": QMessageBox.Icon.Critical,
    "warning": QMessageBox.Icon.Warning,
    "question": QMessageBox.Icon.Question,
}
_BOTONES_DEFAULT: dict[str, QMessageBox.StandardButton] = {
    "information": QMessageBox.StandardButton.Ok,
    "critical": QMessageBox.StandardButton.Ok,
    "warning": QMessageBox.StandardButton.Ok,
    "question": QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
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


def _override_configurado(columna: str) -> str | None:
    """Pedido explícito de la clienta (quinta ronda): "se pueden poner
    varios sonidos por evento, como para que al azar el sistema
    seleccione uno de los elegidos" — con al menos un sonido subido a
    la carpeta de este evento (`app.negocio.archivos_generados.
    listar_sonidos_evento`/`carpeta_sonidos_evento`), se elige uno al
    azar en cada llamada (el cache por ruta de `_efecto_para_ruta` ya
    recrea el `QSoundEffect` solo si la ruta elegida cambió respecto de
    la vez anterior). Sin ningún sonido subido a esa carpeta todavía,
    cae al mecanismo viejo de un único archivo (`Configuracion.
    {columna}`, ver rondas anteriores) — mismo criterio de "cero
    cambio de comportamiento" para quien no usa la carpeta nueva."""
    if _conn is not None:
        elegido = elegir_sonido_al_azar(_conn, columna)
        if elegido is not None:
            return str(elegido)
    return _valor_configurado(columna)


def _efectos_a_reproducir(columna: str) -> list[QSoundEffect]:
    """Qué `QSoundEffect`(s) disparar para este tipo, en orden — ver el
    docstring del módulo (tercera ronda). Con un sonido propio cargado Y
    "mantener default" tildado, los dos (default primero, el propio
    después); con un sonido propio cargado y el check apagado, solo el
    propio (comportamiento de la ronda anterior); sin sonido propio
    cargado, solo el default si lo hay (Éxito) o ninguno (los otros
    tres) — el check no tiene nada para agregar en ese caso."""
    _, default = _TIPOS[columna]
    override = _override_configurado(columna)
    efectos = []
    if override:
        if default is not None and _mantener_default(columna):
            efectos.append(_efecto_para_ruta(f"{columna}:default", str(default)))
        efectos.append(_efecto_para_ruta(f"{columna}:override", override))
    elif default is not None:
        efectos.append(_efecto_para_ruta(f"{columna}:default", str(default)))
    return efectos


def _pixmap_para(icono: QMessageBox.Icon):
    """Arma el pixmap de un ícono estándar de `QMessageBox` sin llegar a
    mostrar ningún diálogo — el beep nativo de Windows lo dispara Qt al
    MOSTRAR un `QMessageBox` con ese ícono seteado, no al construirlo,
    así que un `QMessageBox` descartable (nunca `exec()`/`show()`) con
    `setIcon(icono)` deja leer el mismo pixmap que usaría el diálogo
    real sin disparar nada."""
    temporal = QMessageBox()
    temporal.setIcon(icono)
    return temporal.iconPixmap()


def _armar_caja_sin_beep(metodo: str, *args: Any, **kwargs: Any) -> QMessageBox:
    """Reconstruye a mano lo que arma `QMessageBox.{metodo}(parent, title,
    text, buttons=..., defaultButton=...)` — mismos nombres/orden
    posicionales que la firma real de Qt — pero con `setIcon(NoIcon)` +
    `setIconPixmap(...)` en vez de `setIcon(icono real)`, para evitar
    que Qt dispare el beep nativo de Windows asociado a ese ícono (ver
    docstring del módulo, cuarta ronda). Separado de `_mostrar_sin_beep`
    (que además llama `.exec()`) para poder inspeccionar la caja ya
    armada en un test sin tener que mostrar ningún diálogo real."""
    parent = args[0] if len(args) > 0 else kwargs.get("parent")
    title = args[1] if len(args) > 1 else kwargs.get("title", "")
    text = args[2] if len(args) > 2 else kwargs.get("text", "")
    buttons = args[3] if len(args) > 3 else kwargs.get("buttons", _BOTONES_DEFAULT[metodo])
    default_button = args[4] if len(args) > 4 else kwargs.get("defaultButton", QMessageBox.StandardButton.NoButton)

    caja = QMessageBox(parent)
    caja.setWindowTitle(title)
    caja.setText(text)
    caja.setStandardButtons(buttons)
    caja.setDefaultButton(default_button)
    caja.setIcon(QMessageBox.Icon.NoIcon)
    caja.setIconPixmap(_pixmap_para(_ICONOS[metodo]))
    return caja


def _mostrar_sin_beep(metodo: str, *args: Any, **kwargs: Any) -> Any:
    """Arma la caja con `_armar_caja_sin_beep` y la muestra — devuelve lo
    mismo que devuelve `QMessageBox.exec()` (el botón estándar
    clickeado), igual que las cuatro funciones de Qt que reemplaza."""
    return _armar_caja_sin_beep(metodo, *args, **kwargs).exec()


def instalar_sonidos_alerta() -> None:
    """Llamar una sola vez al arrancar la app (`gui_main.main`, después de
    crear la `QApplication`). Envuelve los cuatro métodos de `QMessageBox`
    que estén instalados en ese momento (en producción, siempre los
    reales de Qt) — cualquier llamado posterior, sin importar desde qué
    pantalla, reproduce primero el audio configurado (si hay alguno) y
    recién después muestra el cartel: con `Configuracion.Suprimir
    SonidoNativoWindows` apagado (default), el de siempre, con los
    mismos argumentos y el mismo valor de retorno; prendido, el
    reconstruido a mano por `_mostrar_sin_beep` (ver docstring del
    módulo, cuarta ronda) — mismo aspecto visual, sin el ícono real que
    dispara el beep."""
    for columna, (metodo, _default) in _TIPOS.items():
        original = getattr(QMessageBox, metodo)

        def _con_sonido(
            *args: Any, _columna: str = columna, _metodo: str = metodo, _original: Any = original, **kwargs: Any,
        ) -> Any:
            for efecto in _efectos_a_reproducir(_columna):
                efecto.play()
            if _valor_configurado("SuprimirSonidoNativoWindows"):
                return _mostrar_sin_beep(_metodo, *args, **kwargs)
            return _original(*args, **kwargs)

        setattr(QMessageBox, metodo, staticmethod(_con_sonido))
