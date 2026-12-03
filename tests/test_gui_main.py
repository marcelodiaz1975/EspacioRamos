import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.archivos_y_listas import PantallaArchivosYListas
from app.negocio.backup import modo_sin_sincronizar_activo
from app.repositorio.registro import obtener_repositorio
from gui_main import _abrir_en_solo_lectura, construir_secciones, instalar_traduccion_es


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def test_abrir_en_solo_lectura_copia_el_archivo_y_no_toca_el_original(tmp_path):
    """Pedido explícito de la clienta: la opción "Ver solo lectura" del
    cartel de base desactualizada tiene que poder usarse sin que nada
    de lo que se haga en esa sesión llegue a tocar ni el archivo viejo
    original ni (sobre todo) nada sincronizado — se arma sobre una
    copia descartable en una carpeta temporal."""
    db_path = tmp_path / "test.db"
    conn_original = init_database(db_path)
    sembrar_valores_por_defecto(conn_original)
    obtener_repositorio(conn_original, "Edificio").crear(Nombre="Original")
    conn_original.commit()
    conn_original.close()
    tamano_original = db_path.stat().st_size

    conn, copia = _abrir_en_solo_lectura(db_path)

    assert copia != db_path
    assert copia.parent != db_path.parent
    assert obtener_repositorio(conn, "Edificio").listar()[0]["Nombre"] == "Original"
    # Esta sesión queda bloqueada para generar backups (mismo mecanismo
    # que el modo "sin sincronizar" persistente, aplicado sobre la
    # copia, nunca sobre el archivo real).
    assert modo_sin_sincronizar_activo(copia) is True
    assert modo_sin_sincronizar_activo(db_path) is False

    # Escribir en la copia (simula trabajar la sesión) no toca el original.
    obtener_repositorio(conn, "Edificio").crear(Nombre="Nuevo en la copia")
    conn.commit()
    conn.close()
    assert db_path.stat().st_size == tamano_original


def test_todas_las_secciones_tienen_ayuda_cargada():
    secciones = construir_secciones()
    sin_ayuda = [s.nombre for s in secciones if not s.ayuda.strip()]
    assert sin_ayuda == []


def test_categorias_son_parametros_del_sistema_y_el_nombre_del_espacio_y_van_contiguas():
    """SistemaDF v0.11.2026.10, puntos 19/20: "Sistema" pasa a llamarse
    "Parámetros del sistema" y "Operativa diaria" pasa a mostrar el
    nombre del espacio configurado (en mayúsculas) — sin `conn`, o con
    `NombreEspacio` todavía sin configurar, cae al nombre default
    "Sistema DF" (pedido explícito de la clienta: una base recién
    instalada no tiene por qué mostrar el nombre de un negocio de
    ejemplo que no es el suyo). `VentanaPrincipal` arma un separador
    cada vez que la categoría cambia respecto de la sección anterior
    (no agrupa por nombre repetido en toda la lista) — así que las de
    una misma categoría tienen que quedar todas juntas, sin
    intercalarse con la otra."""
    secciones = construir_secciones()
    categorias = [s.categoria for s in secciones]
    assert set(categorias) == {"Parámetros del sistema", "SISTEMA DF"}
    cambios = sum(1 for a, b in zip(categorias, categorias[1:]) if a != b)
    assert cambios == 1  # un solo cambio de categoría en toda la lista


def test_categoria_del_espacio_usa_el_nombre_configurado(conn):
    """Con un nombre de espacio real cargado, la categoría lo refleja en
    mayúsculas en vez de caer al fallback default."""
    conn.execute("UPDATE Configuracion SET NombreEspacio = ? WHERE IdConfiguracion = 1", ("Consultorios del Sur",))
    conn.commit()
    secciones = construir_secciones(conn=conn)
    categorias = {s.categoria for s in secciones}
    assert "CONSULTORIOS DEL SUR" in categorias
    assert "SISTEMA DF" not in categorias


def test_panel_de_control_es_la_primera_seccion_de_la_categoria_del_espacio():
    """Punto 74: "Panel de control" pasa a ser el primero de la categoría
    del espacio (no de "Parámetros del sistema"), arriba de "Grilla y
    mensajería"."""
    secciones = construir_secciones()
    nombres_del_espacio = [s.nombre for s in secciones if s.categoria == "SISTEMA DF"]
    assert nombres_del_espacio[0] == "Panel de control"
    assert nombres_del_espacio[1] == "Grilla y mensajería"
    assert "Panel de control" not in [s.nombre for s in secciones if s.categoria == "Parámetros del sistema"]


def test_control_pagos_solo_aparece_con_modulos_extendidos_prendido(conn):
    """Módulo extendido ME1: pedido explícito de la clienta sobre
    `Configuracion.ModulosExtendidos` — con el parámetro apagado (el
    default) no tiene que verse ni la solapa ni nada. Prendido, aparece
    en una categoría PROPIA, tercera del menú ("Módulo personal y
    familiar" — renombrada de "Módulos extendidos" a pedido explícito
    de la clienta, ver CLAUDE.md), no mezclada con "Parámetros del
    sistema" ni con la del espacio."""
    secciones_apagado = construir_secciones(conn=conn)
    assert "Control de pagos" not in [s.nombre for s in secciones_apagado]
    assert "Módulo personal y familiar" not in {s.categoria for s in secciones_apagado}

    conn.execute("UPDATE Configuracion SET ModulosExtendidos = 1 WHERE IdConfiguracion = 1")
    conn.commit()
    secciones_prendido = construir_secciones(conn=conn)
    seccion = next(s for s in secciones_prendido if s.nombre == "Control de pagos")
    assert seccion.ayuda.strip() != ""
    assert seccion.categoria == "Módulo personal y familiar"
    # Tres categorías, cada una contigua (un solo tramo de cada una,
    # no intercalada con las otras) — mismo criterio que la pantalla
    # arma los separadores del menú lateral.
    categorias = [s.categoria for s in secciones_prendido]
    cambios = sum(1 for a, b in zip(categorias, categorias[1:]) if a != b)
    assert cambios == 2

    secciones_sin_conn = construir_secciones()
    assert "Control de pagos" not in [s.nombre for s in secciones_sin_conn]


def test_archivos_y_listas_recibe_la_lista_completa_de_secciones(qtbot, conn):
    """"Manual del usuario" (reubicado en Gestor de archivos del espacio,
    ver imagenes.py) sigue necesitando la lista completa de secciones
    para armar la ayuda contextual del manual."""
    secciones = construir_secciones()
    indice_archivos_y_listas = next(i for i, s in enumerate(secciones) if s.nombre == "Archivos y listas")

    pantalla = secciones[indice_archivos_y_listas].fabrica(conn)
    qtbot.addWidget(pantalla)

    assert isinstance(pantalla, PantallaArchivosYListas)
    assert len(pantalla.panel_gestor_archivos._secciones) == len(secciones)


def test_locale_espanol_tiene_la_semana_empezando_en_lunes(qtbot):
    """Pedido de la clienta: "que todos los selectores de fecha del
    sistema empiecen la semana en lunes, no en domingo". `gui_main.main()`
    fija `QLocale.setDefault(QLocale(QLocale.Language.Spanish))` antes de
    mostrar cualquier pantalla — no testeable invocando `main()` en sí
    (abre una base real y un diálogo de login, mismo criterio ya
    documentado para `showMaximized()`), así que esto confirma la pieza
    real: ese locale tiene `firstDayOfWeek() == Monday`, y un QDateEdit
    construido bajo ese locale por default arranca su calendario ahí."""
    from PySide6.QtCore import QLocale, Qt
    from PySide6.QtWidgets import QDateEdit

    locale_espanol = QLocale(QLocale.Language.Spanish)
    assert locale_espanol.firstDayOfWeek() == Qt.DayOfWeek.Monday

    anterior = QLocale.system()
    try:
        QLocale.setDefault(locale_espanol)
        campo = QDateEdit()
        campo.setCalendarPopup(True)
        qtbot.addWidget(campo)
        assert campo.calendarWidget().firstDayOfWeek() == Qt.DayOfWeek.Monday
    finally:
        QLocale.setDefault(anterior)


def test_instalar_traduccion_es_pone_si_no_en_los_botones_de_mensajebox(qtbot):
    """Mismo criterio que el test de "semana empieza en lunes" más
    arriba: no es testeable invocando `main()` en sí (abre una base
    real y un diálogo de login), así que esto confirma la pieza real —
    los botones ESTÁNDAR de un `QMessageBox` (Sí/No, también Aceptar/
    Cancelar) quedan en español después de instalar la traducción, en
    vez de en inglés como viene por default Qt."""
    from PySide6.QtWidgets import QApplication, QMessageBox

    app = QApplication.instance()
    traductor = instalar_traduccion_es(app)
    try:
        caja = QMessageBox()
        caja.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        textos = {boton.text().replace("&", "") for boton in caja.buttons()}
        assert textos == {"Sí", "No"}
    finally:
        app.removeTranslator(traductor)
