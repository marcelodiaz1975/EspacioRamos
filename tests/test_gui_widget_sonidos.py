import pytest
from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.recursos import RUTA_SONIDO_PROCESO_COMPLETADO
from app.gui.widgets import sonidos as sonidos_modulo
from app.gui.widgets.sonidos import establecer_conexion, instalar_sonidos_alerta
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


@pytest.fixture(autouse=True)
def _limpiar_estado_del_modulo():
    """Los `QSoundEffect` cacheados y la conexión establecida son estado
    de MÓDULO (ver el docstring de `sonidos.py`) — se resetea antes y
    después de cada test para que uno no herede el estado de otro."""
    def _limpiar():
        sonidos_modulo._conn = None
        sonidos_modulo._efectos.clear()
        sonidos_modulo._rutas_cargadas.clear()

    _limpiar()
    yield
    _limpiar()


_METODOS = ["information", "critical", "warning", "question"]


def test_la_ruta_del_audio_default_existe():
    assert RUTA_SONIDO_PROCESO_COMPLETADO.exists()


@pytest.mark.parametrize("metodo", _METODOS)
def test_instalar_no_cambia_los_argumentos_ni_el_resultado_del_cartel_original(monkeypatch, metodo):
    llamadas_originales = []

    def original_falso(*args, **kwargs):
        llamadas_originales.append((args, kwargs))
        return "resultado-original"

    monkeypatch.setattr(QSoundEffect, "play", lambda self: None)
    monkeypatch.setattr(QMessageBox, metodo, staticmethod(original_falso))

    instalar_sonidos_alerta()
    resultado = getattr(QMessageBox, metodo)(None, "Título", "Texto")

    assert resultado == "resultado-original"
    assert llamadas_originales == [((None, "Título", "Texto"), {})]


def test_sin_conexion_establecida_exito_reproduce_el_default(monkeypatch):
    """Sin `establecer_conexion` (ej. los carteles tempranos del arranque,
    antes del login) Éxito sigue cayendo al audio embebido de siempre —
    ningún cambio de comportamiento para quien no usa la pestaña nueva."""
    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(True))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))

    instalar_sonidos_alerta()
    QMessageBox.information(None, "Test", "Hola")

    assert llamadas == [True]


@pytest.mark.parametrize("metodo", ["critical", "warning", "question"])
def test_sin_conexion_establecida_los_otros_tipos_no_reproducen_nada(monkeypatch, metodo):
    """Antes de esta ronda, error/advertencia/confirmación nunca tuvieron
    sonido propio — sin conexión (o con conexión pero sin override
    configurado, ver el test de abajo) siguen en silencio."""
    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(True))
    monkeypatch.setattr(QMessageBox, metodo, staticmethod(lambda *a, **k: None))

    instalar_sonidos_alerta()
    getattr(QMessageBox, metodo)(None, "Test", "Hola")

    assert llamadas == []


def test_con_conexion_pero_sin_override_configurado_mismo_comportamiento_que_sin_conexion(monkeypatch, conn):
    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(True))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.critical(None, "Test", "Hola")

    assert llamadas == []


def test_con_un_sonido_subido_a_la_carpeta_de_evento_lo_reproduce(monkeypatch, conn, tmp_path):
    """Pedido explícito de la clienta: "se pueden poner varios sonidos
    por evento, como para que al azar el sistema seleccione uno de los
    elegidos" — con al menos un sonido subido a la carpeta del evento
    (`app.negocio.archivos_generados.subir_sonido_evento`), ese
    mecanismo nuevo tiene prioridad sobre el viejo campo de un único
    archivo (`Configuracion.SonidoError`, sin configurar acá)."""
    from app.negocio.archivos_generados import subir_sonido_evento

    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path / "base"))
    origen = tmp_path / "mi_sonido.wav"
    origen.write_bytes(b"")
    destino = subir_sonido_evento(conn, "SonidoError", origen)

    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(self.source()))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.critical(None, "Test", "Hola")

    assert llamadas == [QUrl.fromLocalFile(str(destino))]


def test_sin_nada_en_la_carpeta_de_evento_cae_al_campo_viejo_de_un_unico_archivo(monkeypatch, conn, tmp_path):
    """Cero cambio de comportamiento para quien configuró el sonido con
    el mecanismo viejo (`Configuracion.SonidoError`) y nunca tocó la
    carpeta nueva."""
    archivo = tmp_path / "viejo.wav"
    archivo.write_bytes(b"")
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, SonidoError=str(archivo), CarpetaBaseArchivos=str(tmp_path / "base"),
    )

    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(self.source()))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.critical(None, "Test", "Hola")

    assert llamadas == [QUrl.fromLocalFile(str(archivo))]


def test_con_varios_sonidos_subidos_va_cambiando_el_elegido(monkeypatch, conn, tmp_path):
    """Confirma que el cache de `_efecto_para_ruta` (por ruta) recrea el
    `QSoundEffect` cada vez que el sorteo elige un archivo distinto del
    de la última vez — sin esto, una vez cacheado el primero elegido,
    seguiría sonando siempre el mismo sin importar el sorteo."""
    from app.negocio.archivos_generados import subir_sonido_evento

    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path / "base"))
    for nombre in ("uno.wav", "dos.wav", "tres.wav", "cuatro.wav", "cinco.wav"):
        origen = tmp_path / nombre
        origen.write_bytes(b"")
        subir_sonido_evento(conn, "SonidoError", origen)

    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(self.source()))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    for _ in range(20):
        QMessageBox.critical(None, "Test", "Hola")

    assert len({url.toString() for url in llamadas}) > 1


def test_con_override_configurado_reproduce_ese_archivo(monkeypatch, conn, tmp_path):
    """Pedido explícito de la clienta: elegir un sonido propio para
    Error desde la solapa "Sonidos de alerta" de Configuración."""
    archivo = tmp_path / "mi_sonido_de_error.wav"
    archivo.write_bytes(b"")
    obtener_repositorio(conn, "Configuracion").actualizar(1, SonidoError=str(archivo))

    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(True))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.critical(None, "Test", "Hola")

    assert llamadas == [True]
    assert sonidos_modulo._rutas_cargadas["SonidoError:override"] == str(archivo)


def test_cambiar_el_archivo_configurado_recarga_el_efecto(monkeypatch, conn, tmp_path):
    archivo_1 = tmp_path / "uno.wav"
    archivo_2 = tmp_path / "dos.wav"
    archivo_1.write_bytes(b"")
    archivo_2.write_bytes(b"")
    repo = obtener_repositorio(conn, "Configuracion")
    repo.actualizar(1, SonidoAdvertencia=str(archivo_1))

    monkeypatch.setattr(QSoundEffect, "play", lambda self: None)
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.warning(None, "Test", "Hola")
    assert sonidos_modulo._rutas_cargadas["SonidoAdvertencia:override"] == str(archivo_1)

    repo.actualizar(1, SonidoAdvertencia=str(archivo_2))
    QMessageBox.warning(None, "Test", "Hola")
    assert sonidos_modulo._rutas_cargadas["SonidoAdvertencia:override"] == str(archivo_2)


# ---------------------------------------------- "mantener también el sonido por defecto"


def test_con_override_y_mantener_default_destildado_solo_reproduce_el_propio(monkeypatch, conn, tmp_path):
    """Default apagado (valor de siempre) — mismo comportamiento que
    antes de esta ronda: el propio pisa por completo al default."""
    archivo = tmp_path / "mi_sonido.wav"
    archivo.write_bytes(b"")
    obtener_repositorio(conn, "Configuracion").actualizar(1, SonidoExito=str(archivo))

    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(self))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.information(None, "Test", "Hola")

    assert len(llamadas) == 1


def test_con_override_y_mantener_default_tildado_reproduce_los_dos_en_orden(monkeypatch, conn, tmp_path):
    """Pedido explícito de la clienta: "elijo yo si quiero los dos, el
    que yo cargo solo, el que viene con el sistema solo, o sin sonido
    alguno" — con el check tildado, default PRIMERO y el propio DESPUÉS
    (mismo orden en que ella describió haberlos escuchado)."""
    archivo = tmp_path / "mi_sonido.wav"
    archivo.write_bytes(b"")
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, SonidoExito=str(archivo), SonidoExitoMantenerDefault=1,
    )

    orden_reproducido = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: orden_reproducido.append(self.source()))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.information(None, "Test", "Hola")

    assert len(orden_reproducido) == 2
    assert orden_reproducido[0] == QUrl.fromLocalFile(str(RUTA_SONIDO_PROCESO_COMPLETADO))
    assert orden_reproducido[1] == QUrl.fromLocalFile(str(archivo))


def test_mantener_default_tildado_sin_override_no_duplica_nada(monkeypatch, conn):
    """El check solo tiene efecto si hay un sonido PROPIO cargado — sin
    override, el default (si lo hay) sigue siendo el único sonido, se
    reproduce una sola vez."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, SonidoExitoMantenerDefault=1)

    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(True))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.information(None, "Test", "Hola")

    assert llamadas == [True]


def test_suprimir_sonido_nativo_windows_apagado_sigue_delegando_en_el_original(monkeypatch, conn):
    """Default (flag apagado): cero cambio de comportamiento — sigue
    delegando en el método real/mockeado, mismo criterio que el resto
    de la suite (los monkeypatch de QMessageBox en TODO el sistema
    siguen funcionando igual sin este flag)."""
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append((a, k)) or "ok"))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    resultado = QMessageBox.information(None, "Título", "Texto")

    assert resultado == "ok"
    assert llamadas == [((None, "Título", "Texto"), {})]


@pytest.mark.parametrize("metodo", _METODOS)
def test_armar_caja_sin_beep_arma_el_cartel_equivalente_sin_el_icono_real(qtbot, metodo):
    """Pedido explícito de la clienta: "no hay forma de desactivar con
    el sistema los sonidos por defecto de Windows..?" — en vez de
    `setIcon(icono real)` (lo que dispara el beep nativo de Windows
    asociado a ese ícono), arma la caja con `setIcon(NoIcon)` +
    `setIconPixmap(...)`, mismo aspecto visual sin ese ícono "real". Se
    arma la caja directo (sin pasar por `.exec()`, nunca mostrada) para
    no depender del manejo de diálogos modales de pytest-qt."""
    from app.gui.widgets.sonidos import _BOTONES_DEFAULT, _armar_caja_sin_beep

    caja = _armar_caja_sin_beep(metodo, None, "Título", "Texto")

    assert caja.windowTitle() == "Título"
    assert caja.text() == "Texto"
    assert caja.icon() == QMessageBox.Icon.NoIcon
    assert not caja.iconPixmap().isNull()
    assert caja.standardButtons() == _BOTONES_DEFAULT[metodo]


@pytest.mark.parametrize("metodo", _METODOS)
def test_suprimir_sonido_nativo_windows_prendido_no_delega_en_el_original(monkeypatch, conn, metodo):
    """Con el flag prendido, `_con_sonido` tiene que despachar a
    `_mostrar_sin_beep` en vez de delegar en el método real de Qt —
    monkeypatchea `_mostrar_sin_beep` (no `.exec()`) para no depender
    del manejo de diálogos modales de pytest-qt."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, SuprimirSonidoNativoWindows=1)
    llamadas_originales = []
    monkeypatch.setattr(QMessageBox, metodo, staticmethod(lambda *a, **k: llamadas_originales.append(1)))

    llamadas_sin_beep = []
    monkeypatch.setattr(
        sonidos_modulo, "_mostrar_sin_beep",
        lambda _metodo, *a, **k: (llamadas_sin_beep.append((_metodo, a, k)), "sin-beep")[1],
    )

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    resultado = getattr(QMessageBox, metodo)(None, "Título", "Texto")

    assert llamadas_originales == []  # nunca delegó en el método real
    assert resultado == "sin-beep"
    assert llamadas_sin_beep == [(metodo, (None, "Título", "Texto"), {})]


def test_mantener_default_tildado_en_tipo_sin_default_no_reproduce_nada_de_mas(monkeypatch, conn, tmp_path):
    """Error/Advertencia/Confirmación no tienen ningún default embebido
    — tildar el check ahí no tiene nada para agregar, solo suena el
    propio (si hay)."""
    archivo = tmp_path / "mi_sonido_error.wav"
    archivo.write_bytes(b"")
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, SonidoError=str(archivo), SonidoErrorMantenerDefault=1,
    )

    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(True))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))

    establecer_conexion(conn)
    instalar_sonidos_alerta()
    QMessageBox.critical(None, "Test", "Hola")

    assert llamadas == [True]
