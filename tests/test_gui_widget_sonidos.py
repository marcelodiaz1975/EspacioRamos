from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QMessageBox

from app.gui.recursos import RUTA_SONIDO_PROCESO_COMPLETADO
from app.gui.widgets.sonidos import instalar_sonido_proceso_completado


def test_la_ruta_del_audio_existe():
    assert RUTA_SONIDO_PROCESO_COMPLETADO.exists()


def test_instalar_reproduce_el_audio_antes_de_mostrar_el_cartel(monkeypatch):
    llamadas = []
    monkeypatch.setattr(QSoundEffect, "play", lambda self: llamadas.append(True))

    instalar_sonido_proceso_completado()
    QMessageBox.information(None, "Test", "Hola")

    assert llamadas == [True]


def test_instalar_no_cambia_los_argumentos_ni_el_resultado_del_cartel_original(monkeypatch):
    llamadas_originales = []

    def original_falso(*args, **kwargs):
        llamadas_originales.append((args, kwargs))
        return "resultado-original"

    monkeypatch.setattr(QSoundEffect, "play", lambda self: None)
    monkeypatch.setattr(QMessageBox, "information", staticmethod(original_falso))

    instalar_sonido_proceso_completado()
    resultado = QMessageBox.information(None, "Título", "Texto")

    assert resultado == "resultado-original"
    assert llamadas_originales == [((None, "Título", "Texto"), {})]
