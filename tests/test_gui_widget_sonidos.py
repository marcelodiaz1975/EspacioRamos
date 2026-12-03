import pytest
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
    assert sonidos_modulo._rutas_cargadas["SonidoError"] == str(archivo)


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
    assert sonidos_modulo._rutas_cargadas["SonidoAdvertencia"] == str(archivo_1)

    repo.actualizar(1, SonidoAdvertencia=str(archivo_2))
    QMessageBox.warning(None, "Test", "Hola")
    assert sonidos_modulo._rutas_cargadas["SonidoAdvertencia"] == str(archivo_2)
