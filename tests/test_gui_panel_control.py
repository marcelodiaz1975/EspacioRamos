from datetime import date, datetime

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QInputDialog,
    QMessageBox,
    QTabWidget,
)

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.main_window import Seccion, VentanaPrincipal
from app.gui.pantallas.panel_control import PantallaBackupYAvanceMes
from app.negocio.backup import activar_modo_sin_sincronizar, generar_backup
from app.negocio.lista_espera import crear_pedido
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


@pytest.fixture(autouse=True)
def _sin_dialogos_modales(monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))


def test_panel_control_muestra_su_propio_nombre_en_mayuscula(qtbot, conn):
    """Nivel 1 (ver CLAUDE.md): mismo formato MAYÚSCULA que el resto de
    los títulos de pantalla del sistema. Reestructuración de formularios
    (ver CLAUDE.md "Rediseño/reubicación de algunos formularios y
    solapas"): "Panel de control" se renombró a "Backup y avance de
    mes" y se mudó a "Parámetros del sistema" — los cuadritos
    informativos se fueron a "Vista rápida y configuración" (ver
    `test_gui_vista_rapida_espacio.py`)."""
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.titulo.text() == "BACKUP Y AVANCE DE MES"


def test_panel_backup_avance_reiniciar_no_rompe_y_refresca(qtbot, conn):
    """F5: esta solapa no tiene filtros propios (solo refresca el banner
    de "modo sin sincronizar" y devuelve el foco al primer botón)."""
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_backup_avance.reiniciar()  # no debe lanzar ninguna excepción


def test_panel_importacion_reiniciar_limpia_archivo_y_resultados(qtbot, conn):
    """F5: `_PanelImportacion` no tenía ningún `reiniciar()` — volvía a
    mostrar el archivo/resultados de la última importación aunque se
    saliera y volviera a entrar a la solapa."""
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_importacion
    panel.campo_ruta.setText("/tmp/alguna_planilla.xlsx")
    panel.boton_importar.setEnabled(True)
    panel.tabla_resultados.setRowCount(2)
    panel.texto_errores.setPlainText("un error cualquiera")
    panel.texto_integridad.setPlainText("un informe cualquiera")

    panel.reiniciar()

    assert panel.campo_ruta.text() == ""
    assert panel.boton_importar.isEnabled() is False
    assert panel.tabla_resultados.rowCount() == 0
    assert panel.texto_errores.toPlainText() == ""
    assert panel.texto_integridad.toPlainText() == ""


def test_generar_backup_sin_carpeta_configurada_no_falla(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_backup_avance._generar_backup()  # solo debe avisar, no lanzar


def test_generar_backup_con_carpeta_configurada(qtbot, conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBackup=str(tmp_path / "backups"))
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_backup_avance._generar_backup()
    assert list((tmp_path / "backups").iterdir())


def test_avanzar_mes_genera_backup_cuando_esta_configurado(qtbot, conn, tmp_path, monkeypatch):
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-31', CarpetaBackup = ? "
        "WHERE IdConfiguracion = 1",
        (str(tmp_path / "backups"),),
    )
    conn.commit()
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    _confirmar_avance(monkeypatch)

    pantalla.panel_backup_avance._avanzar_mes()

    assert list((tmp_path / "backups").iterdir())


def _confirmar_avance(monkeypatch) -> None:
    """"Sí" a confirmar el avance — único `QMessageBox.question` que queda
    en el flujo desde que se sacó la pregunta de "¿querés evaluar un
    aumento...?" (pedido explícito de la clienta: no tiene sentido
    ofrecerlo para el período que se está cerrando, ya pasó todo el mes)."""
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))


def test_avanzar_mes_avanza_sin_preguntar_por_aumentos(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: sacar la pregunta "¿querés evaluar
    un aumento de valores... antes de avanzar de mes?" — no tiene sentido
    ofrecer un aumento para el período que se está cerrando, ya pasó todo
    el mes. `avanzar_mes` sigue recogiendo solo por su cuenta un aumento
    ya confirmado antes (ver `tests/test_avance_mes.py`, sin GUI de por
    medio) — acá solo importa que la pregunta ya no aparezca."""
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-31' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)

    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda self, titulo, texto, *a, **k: (preguntas.append(texto), QMessageBox.StandardButton.Yes)[1]),
    )

    pantalla.panel_backup_avance._avanzar_mes()

    assert len(preguntas) == 1  # solo la confirmación del avance
    assert "aumento" not in preguntas[0].lower()
    snapshots = obtener_repositorio(conn, "SnapshotMensual").listar()
    assert len(snapshots) == 1
    assert snapshots[0]["PorcentajeAumentoAplicado"] is None


def test_avanzar_mes_bloqueado_si_ya_esta_un_periodo_por_delante_de_la_fecha_real(qtbot, conn, monkeypatch):
    """Confirmado por la clienta: "si estoy realmente en octubre, que me
    permita avanzar a noviembre y no más de eso" — un segundo click sobre
    "Avanzar de mes" sin que la fecha real haya alcanzado ese período
    tiene que avisar y NO ejecutar nada (sin backup, cuotas, snapshot,
    etc.). Usa la fecha REAL del sistema operativo (no el modo QA de
    fecha ficticia, que esta regla ignora a propósito)."""
    from app.negocio import avance_mes as avance_mes_modulo
    from app.negocio import dias as dias_modulo

    class _FechaFija(date):
        @classmethod
        def today(cls):
            return date(2026, 10, 25)

    monkeypatch.setattr(dias_modulo, "date", _FechaFija)
    monkeypatch.setattr(avance_mes_modulo, "date", _FechaFija)
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    _confirmar_avance(monkeypatch)
    pantalla.panel_backup_avance._avanzar_mes()  # avance válido: cierra 2026-10, queda parado en 2026-11
    snapshots_tras_el_avance = len(obtener_repositorio(conn, "SnapshotMensual").listar())

    avisos = []
    monkeypatch.setattr(
        QMessageBox, "information",
        staticmethod(lambda self, titulo, texto, *a, **k: avisos.append(texto)),
    )
    pantalla.panel_backup_avance._avanzar_mes()  # 2do intento, sin que la fecha real haya llegado a noviembre

    assert len(avisos) == 1
    assert "no se puede avanzar" in avisos[0].lower()
    assert len(obtener_repositorio(conn, "SnapshotMensual").listar()) == snapshots_tras_el_avance


def _crear_pedido_vencido(conn) -> int:
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="C", Apellido="Vencido")
    return crear_pedido(
        conn, id_profesional=id_prof,
        bloques=[{"dias": ["Lunes"], "horario_desde": 14, "horario_hasta": 16}], fecha_pedido="2015-01-01",
    )


def test_avanzar_mes_avisa_de_vencidos_y_los_elimina_si_se_confirma(qtbot, conn, monkeypatch):
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-31' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    id_pedido = _crear_pedido_vencido(conn)
    conn.commit()
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)

    # "Sí" a confirmar el avance, "Sí" a eliminar los vencidos.
    preguntas = []
    respuestas = iter([QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.Yes])
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda self, titulo, texto, *a, **k: (preguntas.append(texto), next(respuestas))[1]),
    )

    pantalla.panel_backup_avance._avanzar_mes()

    assert any("vencidos" in p.lower() for p in preguntas)
    assert obtener_repositorio(conn, "ListaEspera").obtener(id_pedido) is None


def test_avanzar_mes_conserva_vencidos_si_no_se_confirma(qtbot, conn, monkeypatch):
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-31' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    id_pedido = _crear_pedido_vencido(conn)
    conn.commit()
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)

    # "Sí" a confirmar el avance, "No" a eliminar los vencidos.
    respuestas = iter([QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No])
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: next(respuestas)))

    pantalla.panel_backup_avance._avanzar_mes()

    assert obtener_repositorio(conn, "ListaEspera").obtener(id_pedido) is not None
    snapshots = obtener_repositorio(conn, "SnapshotMensual").listar()
    assert len(snapshots) == 1  # el avance de mes se ejecutó igual


def test_avanzar_mes_refresca_el_badge_de_periodo_sin_cambiar_de_seccion(qtbot, conn, monkeypatch):
    """Bug real reportado por la clienta: el badge de período (barra de
    estado, `VentanaPrincipal._actualizar_badge_periodo`) se quedaba con
    el período viejo hasta reiniciar la app — solo se refrescaba al
    cambiar de Sección (`_cambiar_seccion`), que acá no ocurre: el
    operador avanza de mes sin salir de esta pantalla.

    Sin modo fecha ficticia a propósito: con ese modo activo, `fecha_
    actual`/`periodo_actual` devuelven siempre la fecha fija configurada,
    sin importar a qué período avance `PeriodoOperativoActual` — el
    badge (que lee `periodo_actual`) no se movería aunque el fix
    funcionara. Se fija `date.today()` (mismo criterio que
    `test_avanzar_mes_bloqueado_si_ya_esta_un_periodo_por_delante_de_la_
    fecha_real`) para no depender del reloj real del sandbox."""
    from app.negocio import avance_mes as avance_mes_modulo
    from app.negocio import dias as dias_modulo

    class _FechaFija(date):
        @classmethod
        def today(cls):
            return date(2026, 9, 15)

    monkeypatch.setattr(dias_modulo, "date", _FechaFija)
    monkeypatch.setattr(avance_mes_modulo, "date", _FechaFija)
    conn.execute("UPDATE Configuracion SET PeriodoOperativoActual = '2026-08' WHERE IdConfiguracion = 1")
    conn.commit()
    ventana = VentanaPrincipal(
        conn, [Seccion("Backup y avance de mes", lambda c: PantallaBackupYAvanceMes(c), categoria="Principal")],
    )
    qtbot.addWidget(ventana)
    assert ventana._badge_periodo.text() == "PERÍODO 08/2026"

    pantalla = ventana._pila.widget(1)  # 0 es `_pantalla_inicial`
    _confirmar_avance(monkeypatch)
    pantalla.panel_backup_avance._avanzar_mes()

    assert ventana._badge_periodo.text() == "PERÍODO 09/2026"


def test_ventana_principal_navega_entre_secciones(qtbot, conn):
    secciones = [
        Seccion("Backup y avance de mes", lambda c: PantallaBackupYAvanceMes(c), categoria="Principal"),
        Seccion("Otra pantalla", lambda c: PantallaBackupYAvanceMes(c), categoria="Principal"),
    ]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    assert ventana._pila.count() == 3  # pantalla inicial + las dos secciones
    ventana._navegacion.setCurrentRow(2)  # fila 0 = separador, 1 = primera, 2 = segunda
    assert ventana._pila.currentIndex() == 2


# --------------------------------------------------------- formato solapa


def test_tiene_dos_solapas_backup_y_avance_de_mes_e_importacion(qtbot, conn):
    """Reordenamiento de formularios: esta pantalla absorbió a la vieja
    pantalla "Importar planilla" como segunda solapa; la primera solapa
    se renombró de "Avance de período, backup, y vista rápida" a
    "Backup y avance de mes" al sacarle los cuadritos (ver CLAUDE.md)."""
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas is not None
    assert solapas.count() == 2
    assert solapas.tabText(0) == "Backup y avance de mes"
    assert solapas.tabText(1) == "Importación datos desde Excel"
    assert pantalla.panel_backup_avance.objectName() == "panelSolapa"
    assert pantalla.panel_importacion.objectName() == "panelSolapa"


def test_solapa_importacion_es_un_panel_importacion_funcional(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_importacion.boton_importar.objectName() == "botonPrimario"
    assert pantalla.panel_importacion.boton_importar.isEnabled() is False


def test_avanzar_de_mes_es_primario_y_backup_secundario(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_backup_avance.boton_avanzar.objectName() == "botonPrimario"
    assert pantalla.panel_backup_avance.boton_backup.objectName() == "botonSecundario"


def test_los_dos_botones_comparten_el_mismo_ancho_fijo(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_backup_avance.boton_avanzar.width() == pantalla.panel_backup_avance.boton_backup.width()


def test_hay_una_linea_divisoria_entre_los_dos_botones(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    panel_backup_avance = pantalla.panel_backup_avance
    lineas = [
        w for w in panel_backup_avance.findChildren(QFrame)
        if w.frameShape() == QFrame.Shape.HLine and w.parentWidget() is panel_backup_avance
    ]
    assert len(lineas) == 1


def test_cada_boton_tiene_su_propia_explicacion_al_lado(qtbot, conn):
    """Cada botón tiene su propia explicación, en la misma fila que su
    botón — pedido explícito de la clienta ("a la par del botón
    correspondiente")."""
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    panel_backup_avance = pantalla.panel_backup_avance

    assert "Generar backup ahora copia la base de datos" in panel_backup_avance.etiqueta_explicacion_backup.text()
    assert panel_backup_avance.etiqueta_explicacion_avanzar.text() == (
        "Avanzar de mes realiza el pase de un mes a otro en el sistema. Este proceso ubica virtualmente al "
        "operador en el nuevo período cualquier sea la fecha real del día."
    )
    # Misma fila que su botón: ambos comparten padre directo (el QHBoxLayout
    # de esa fila reparenta sus widgets al mismo widget dueño del layout).
    assert (
        panel_backup_avance.etiqueta_explicacion_backup.parentWidget()
        is panel_backup_avance.boton_backup.parentWidget()
    )
    assert (
        panel_backup_avance.etiqueta_explicacion_avanzar.parentWidget()
        is panel_backup_avance.boton_avanzar.parentWidget()
    )


def test_foco_inicial_queda_en_generar_backup(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    qtbot.waitUntil(lambda: pantalla.panel_backup_avance.boton_backup.hasFocus())


def test_cadena_de_foco_entre_los_tres_botones_da_la_vuelta(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    panel_backup_avance = pantalla.panel_backup_avance
    assert panel_backup_avance._foco._orden == [
        panel_backup_avance.boton_backup, panel_backup_avance.boton_restaurar, panel_backup_avance.boton_avanzar,
    ]
    pantalla.show()
    qtbot.waitExposed(pantalla)
    panel_backup_avance.boton_avanzar.setFocus()
    qtbot.waitUntil(lambda: panel_backup_avance.boton_avanzar.hasFocus())
    panel_backup_avance._foco._mover(panel_backup_avance.boton_avanzar, retroceder=False, seleccionar_todo=False)
    qtbot.waitUntil(lambda: panel_backup_avance.boton_backup.hasFocus())


def test_boton_restaurar_backup_es_secundario_y_mismo_ancho_que_generar(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    panel_backup_avance = pantalla.panel_backup_avance
    assert panel_backup_avance.boton_restaurar.objectName() == "botonSecundario"
    assert panel_backup_avance.boton_restaurar.width() == panel_backup_avance.boton_backup.width()


def test_restaurar_backup_sin_elegir_carpeta_no_hace_nada(qtbot, conn, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_backup_avance._restaurar_backup()  # no debe romper ni tocar la conexión
    conn.execute("SELECT 1")  # sigue abierta


def test_restaurar_backup_carpeta_sin_backups_avisa_y_no_rompe(qtbot, conn, tmp_path, monkeypatch):
    carpeta_vacia = tmp_path / "sin_backups"
    carpeta_vacia.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(carpeta_vacia)))
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_backup_avance._restaurar_backup()
    conn.execute("SELECT 1")  # sigue abierta, no se tocó nada


def test_restaurar_backup_cancelado_en_la_eleccion_no_hace_nada(qtbot, conn, tmp_path, monkeypatch):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBackup=str(tmp_path))
    conn.commit()
    generar_backup(conn, momento=datetime(2026, 1, 1, 10, 0))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path)))
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: ("", False)))
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_backup_avance._restaurar_backup()
    conn.execute("SELECT 1")  # sigue abierta


def test_restaurar_backup_confirmado_restaura_la_base_y_cierra_el_programa(qtbot, conn, tmp_path, monkeypatch):
    """Caso real de punta a punta: genera un backup con un dato puntual,
    cambia ese dato SIN volver a respaldar, restaura por el botón, y
    confirma (con una conexión nueva, ya que la vieja se cierra) que el
    archivo en disco volvió al estado del backup — y que el programa
    pidió cerrarse, no que sigue funcionando con la conexión vieja."""
    carpeta_backups = tmp_path / "Drive"
    repo_cfg = obtener_repositorio(conn, "Configuracion")
    repo_cfg.actualizar(1, CarpetaBackup=str(carpeta_backups), NombreEspacio="Antes del backup")
    conn.commit()
    ruta_backup = generar_backup(conn, momento=datetime(2026, 1, 1, 10, 0))
    repo_cfg.actualizar(1, NombreEspacio="Cargado después, sin respaldar")
    conn.commit()
    db_path = conn.execute("PRAGMA database_list").fetchone()["file"]

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(carpeta_backups)))
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: (ruta_backup.name, True)))
    llamadas_quit = []
    monkeypatch.setattr(QApplication, "quit", lambda *a, **k: llamadas_quit.append(1))

    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_backup_avance._restaurar_backup()

    assert llamadas_quit == [1]
    conn_nueva = init_database(db_path)
    fila = conn_nueva.execute("SELECT NombreEspacio FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["NombreEspacio"] == "Antes del backup"
    conn_nueva.close()


def test_banner_sin_sincronizar_oculto_por_defecto(qtbot, conn):
    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_backup_avance.etiqueta_modo_sin_sincronizar.isHidden() is True


def test_banner_sin_sincronizar_visible_cuando_el_modo_esta_activo(qtbot, conn):
    db_path = conn.execute("PRAGMA database_list").fetchone()["file"]
    activar_modo_sin_sincronizar(db_path)

    pantalla = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_backup_avance.etiqueta_modo_sin_sincronizar.isHidden() is False
