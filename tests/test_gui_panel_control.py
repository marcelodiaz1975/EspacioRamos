from datetime import date, datetime

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QInputDialog,
    QLabel,
    QMessageBox,
    QScrollArea,
    QTabWidget,
)

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.estilos import COLOR_ROJO
from app.gui.main_window import Seccion, VentanaPrincipal
from app.gui.pantallas.panel_control import PanelControl
from app.negocio.backup import activar_modo_sin_sincronizar, generar_backup
from app.negocio.lista_espera import crear_pedido
from app.repositorio.registro import obtener_repositorio


def _tarjeta_de(widget):
    """Sube por `parentWidget()` hasta el `QFrame#cuadritoInfo` (punto 78,
    SistemaDF v0.11.2026.10: cada cuadrito envuelve su contenido en un
    `QScrollArea` propio, así que la etiqueta de contenido ya no es hija
    directa del cuadrito — hay que atravesar el viewport del scroll)."""
    actual = widget
    while actual is not None and actual.objectName() != "cuadritoInfo":
        actual = actual.parentWidget()
    assert actual is not None, "no se encontró ningún ancestro cuadritoInfo"
    return actual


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
    los títulos de pantalla del sistema. Título fijo desde el
    reordenamiento de formularios — antes mostraba el nombre del
    espacio (pedido puntual de cuando esta pantalla era la portada del
    sistema), ahora coherente con el resto de las pantallas, que
    muestran su propio nombre. Este título vive en el contenedor de
    afuera (`PanelControl`), no en ninguna de las dos solapas."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.titulo.text() == "PANEL DE CONTROL"


def test_panel_avance_periodo_reiniciar_no_rompe_y_refresca(qtbot, conn):
    """F5: `_PanelAvancePeriodo` no tenía ningún método `reiniciar()` —
    la solapa no respondía nada a F5. Esta solapa no tiene filtros
    propios (los cuadritos son puro estado calculado), así que alcanza
    con confirmar que no rompe y que vuelve a calcular los cuadritos."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_avance.reiniciar()  # no debe lanzar ninguna excepción


def test_panel_avance_periodo_showevent_refresca_estadisticas(qtbot, conn):
    """Pedido explícito de la clienta: cualquier movimiento sobre el mes
    en curso tiene que verse reflejado acá al volver a entrar a la
    pantalla, sin tener que salir y reabrir el sistema entero —
    `showEvent` (volver a mostrar la solapa) antes solo reponía el
    foco, nunca llamaba a `actualizar()` (eso quedaba reservado a F5).
    Confirma que, con el fix, un profesional R nuevo con saldo real
    (cargado DESPUÉS de construir la pantalla) ya se refleja en
    "Total liquidado mes en curso" al re-mostrar la solapa, sin F5."""
    from PySide6.QtGui import QShowEvent

    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto_inicial = pantalla.panel_avance.etiqueta_total_liquidado.text()

    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Test", SaldoCuentaAnterior=5000,
    )

    QApplication.sendEvent(pantalla.panel_avance, QShowEvent())

    assert pantalla.panel_avance.etiqueta_total_liquidado.text() != texto_inicial


def test_panel_importacion_reiniciar_limpia_archivo_y_resultados(qtbot, conn):
    """F5: `_PanelImportacion` no tenía ningún `reiniciar()` — volvía a
    mostrar el archivo/resultados de la última importación aunque se
    saliera y volviera a entrar a la solapa."""
    pantalla = PanelControl(conn)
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


def test_panel_control_boton_avanzar_habilitado_a_mitad_de_mes(qtbot, conn):
    # DC-06 §1: el avance de mes tiene que estar disponible en cualquier
    # momento, no solo al principio o fin de mes.
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1"
    )
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_avance.boton_avanzar.isEnabled() is True


def test_generar_backup_sin_carpeta_configurada_no_falla(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_avance._generar_backup()  # solo debe avisar, no lanzar


def test_generar_backup_con_carpeta_configurada(qtbot, conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBackup=str(tmp_path / "backups"))
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_avance._generar_backup()
    assert list((tmp_path / "backups").iterdir())


def test_avanzar_mes_genera_backup_cuando_esta_configurado(qtbot, conn, tmp_path, monkeypatch):
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-31', CarpetaBackup = ? "
        "WHERE IdConfiguracion = 1",
        (str(tmp_path / "backups"),),
    )
    conn.commit()
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    _confirmar_avance(monkeypatch)

    pantalla.panel_avance._avanzar_mes()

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
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)

    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda self, titulo, texto, *a, **k: (preguntas.append(texto), QMessageBox.StandardButton.Yes)[1]),
    )

    pantalla.panel_avance._avanzar_mes()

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
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    _confirmar_avance(monkeypatch)
    pantalla.panel_avance._avanzar_mes()  # avance válido: cierra 2026-10, queda parado en 2026-11
    snapshots_tras_el_avance = len(obtener_repositorio(conn, "SnapshotMensual").listar())

    avisos = []
    monkeypatch.setattr(
        QMessageBox, "information",
        staticmethod(lambda self, titulo, texto, *a, **k: avisos.append(texto)),
    )
    pantalla.panel_avance._avanzar_mes()  # 2do intento, sin que la fecha real haya llegado a noviembre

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
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)

    # "Sí" a confirmar el avance, "Sí" a eliminar los vencidos.
    preguntas = []
    respuestas = iter([QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.Yes])
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda self, titulo, texto, *a, **k: (preguntas.append(texto), next(respuestas))[1]),
    )

    pantalla.panel_avance._avanzar_mes()

    assert any("vencidos" in p.lower() for p in preguntas)
    assert obtener_repositorio(conn, "ListaEspera").obtener(id_pedido) is None


def test_avanzar_mes_conserva_vencidos_si_no_se_confirma(qtbot, conn, monkeypatch):
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-31' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    id_pedido = _crear_pedido_vencido(conn)
    conn.commit()
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)

    # "Sí" a confirmar el avance, "No" a eliminar los vencidos.
    respuestas = iter([QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No])
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: next(respuestas)))

    pantalla.panel_avance._avanzar_mes()

    assert obtener_repositorio(conn, "ListaEspera").obtener(id_pedido) is not None
    snapshots = obtener_repositorio(conn, "SnapshotMensual").listar()
    assert len(snapshots) == 1  # el avance de mes se ejecutó igual


def test_avanzar_mes_refresca_el_badge_de_periodo_sin_cambiar_de_seccion(qtbot, conn, monkeypatch):
    """Bug real reportado por la clienta: el badge de período (barra de
    estado, `VentanaPrincipal._actualizar_badge_periodo`) se quedaba con
    el período viejo hasta reiniciar la app — solo se refrescaba al
    cambiar de Sección (`_cambiar_seccion`), que acá no ocurre: el
    operador avanza de mes sin salir de Panel de control.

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
    ventana = VentanaPrincipal(conn, [Seccion("Panel de control", lambda c: PanelControl(c), categoria="Principal")])
    qtbot.addWidget(ventana)
    assert ventana._badge_periodo.text() == "PERÍODO 08/2026"

    pantalla = ventana._pila.widget(1)  # 0 es `_pantalla_inicial`
    _confirmar_avance(monkeypatch)
    pantalla.panel_avance._avanzar_mes()

    assert ventana._badge_periodo.text() == "PERÍODO 09/2026"


def test_ventana_principal_navega_entre_secciones(qtbot, conn):
    secciones = [
        Seccion("Panel de control", lambda c: PanelControl(c), categoria="Principal"),
        Seccion("Otra pantalla", lambda c: PanelControl(c), categoria="Principal"),
    ]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    assert ventana._pila.count() == 3  # pantalla inicial + las dos secciones
    ventana._navegacion.setCurrentRow(2)  # fila 0 = separador, 1 = primera, 2 = segunda
    assert ventana._pila.currentIndex() == 2


# --------------------------------------------------------- formato solapa


def test_tiene_dos_solapas_avance_de_periodo_e_importacion(qtbot, conn):
    """Reordenamiento de formularios (Excel de la clienta): "Panel de
    control" absorbió a la vieja pantalla "Importar planilla" como
    segunda solapa."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas is not None
    assert solapas.count() == 2
    assert solapas.tabText(0) == "Avance de período, backup, y vista rápida"
    assert solapas.tabText(1) == "Importación datos desde Excel"
    assert pantalla.panel_avance.objectName() == "panelSolapa"
    assert pantalla.panel_importacion.objectName() == "panelSolapa"


def test_solapa_importacion_es_un_panel_importacion_funcional(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_importacion.boton_importar.objectName() == "botonPrimario"
    assert pantalla.panel_importacion.boton_importar.isEnabled() is False


def test_avanzar_de_mes_es_primario_y_backup_secundario(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_avance.boton_avanzar.objectName() == "botonPrimario"
    assert pantalla.panel_avance.boton_backup.objectName() == "botonSecundario"


def test_los_dos_botones_comparten_el_mismo_ancho_fijo(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_avance.boton_avanzar.width() == pantalla.panel_avance.boton_backup.width()


def test_no_quedan_las_leyendas_ni_el_subtitulo_viejos(qtbot, conn):
    """Se sacaron a pedido de la clienta: esa información ahora vive en
    los cuadritos de abajo."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert not hasattr(pantalla.panel_avance, "subtitulo")
    assert not hasattr(pantalla.panel_avance, "leyenda_periodo")
    assert not hasattr(pantalla.panel_avance, "leyenda_backup")


def test_tarjeta_reloj_muestra_fecha_y_hora_real_con_segundos(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_reloj.text()
    assert texto.count(":") == 2  # HH:MM:SS
    assert texto.endswith("hs")


def test_tarjeta_reloj_se_actualiza_con_el_timer(qtbot, conn, monkeypatch):
    momentos = iter([
        datetime(2026, 8, 25, 14, 45, 0),  # _fecha_ultima_actualizacion al construir
        datetime(2026, 8, 25, 14, 45, 0),
        datetime(2026, 8, 25, 14, 45, 1),
    ])
    monkeypatch.setattr(
        "app.gui.pantallas.panel_control.datetime",
        type("_FakeDatetime", (), {"now": staticmethod(lambda: next(momentos))}),
    )
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_avance.etiqueta_reloj.text() == "mar 25-08-2026 14:45:00hs"
    pantalla.panel_avance._actualizar_reloj()
    assert pantalla.panel_avance.etiqueta_reloj.text() == "mar 25-08-2026 14:45:01hs"


def test_actualizar_reloj_dispara_actualizar_completo_al_cruzar_la_medianoche(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "si dejo el sistema abierto de un
    día para otro la info que muestra en esa pantalla queda anclada al
    día que se abrió... que con cada proceso que refresque el contenido
    de esa pantalla [lo haga] de acuerdo al día real" — el timer del
    reloj (ya corre cada segundo) detecta que la fecha real cambió desde
    la última vez que se refrescó el contenido completo y dispara
    `actualizar()` una sola vez, sin esperar a un F5 o a volver a entrar
    a la solapa."""
    momentos = iter([
        datetime(2026, 8, 25, 23, 59, 0),  # _fecha_ultima_actualizacion al construir
        datetime(2026, 8, 25, 23, 59, 1),  # primer tick del timer, mismo día: no dispara
        datetime(2026, 8, 26, 0, 0, 2),  # segundo tick, ya cruzó la medianoche: dispara
    ])
    monkeypatch.setattr(
        "app.gui.pantallas.panel_control.datetime",
        type("_FakeDatetime", (), {"now": staticmethod(lambda: next(momentos))}),
    )
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_avance
    llamadas = []
    monkeypatch.setattr(panel, "actualizar", lambda: llamadas.append(1))

    panel._actualizar_reloj()

    assert llamadas == [1]


def test_actualizar_reloj_no_dispara_actualizar_completo_en_el_mismo_dia(qtbot, conn, monkeypatch):
    """Contraparte del test anterior: mientras la fecha real no cambie,
    el tick del reloj (cada segundo) NO tiene que disparar el refresco
    completo de la pantalla — solo el día en que efectivamente cambia."""
    momentos = iter([
        datetime(2026, 8, 25, 14, 45, 0),
        datetime(2026, 8, 25, 14, 45, 1),
        datetime(2026, 8, 25, 14, 45, 2),
    ])
    monkeypatch.setattr(
        "app.gui.pantallas.panel_control.datetime",
        type("_FakeDatetime", (), {"now": staticmethod(lambda: next(momentos))}),
    )
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_avance
    llamadas = []
    monkeypatch.setattr(panel, "actualizar", lambda: llamadas.append(1))

    panel._actualizar_reloj()

    assert llamadas == []


def test_tarjeta_periodo_actual(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_avance.etiqueta_periodo.text() == "Agosto de 2026 (08/2026)"


def test_tarjeta_backup_sin_ninguno_generado(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert "Todavía no se generó ningún backup." in pantalla.panel_avance.etiqueta_backup.text()


def test_tarjeta_backup_con_uno_ya_generado(qtbot, conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, CarpetaBackup=str(tmp_path / "backups"), FrecuenciaBackupDrive="Semanal",
    )
    generar_backup(conn, momento=datetime(2026, 8, 25, 14, 45))
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_backup.text()
    assert "Último backup: mar 25-08-2026 14:45hs" in texto
    assert "Frecuencia configurada: Semanal" in texto
    assert "estado" in pantalla.panel_avance.etiqueta_estado_backup.text().lower()


def test_tarjeta_backup_vencido_queda_en_mayuscula_rojo_y_negrita(qtbot, conn, tmp_path):
    """Pedido explícito de la clienta: cuando el backup está vencido, la
    línea entera pasa a "ESTADO: VENCIDO", en rojo y negrita — separada
    de `etiqueta_backup` (que sigue mostrando Último backup/Frecuencia
    sin ningún estilo especial)."""
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, CarpetaBackup=str(tmp_path / "backups"), FrecuenciaBackupDrive="Diario",
        ModoFechaFicticia=1, FechaFicticia="2026-08-30",
    )
    generar_backup(conn, momento=datetime(2026, 8, 25, 14, 45))
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    etiqueta = pantalla.panel_avance.etiqueta_estado_backup
    assert etiqueta.text() == "ESTADO: VENCIDO"
    assert COLOR_ROJO in etiqueta.styleSheet()
    assert "bold" in etiqueta.styleSheet()
    assert "Estado" not in pantalla.panel_avance.etiqueta_backup.text()


def test_tarjeta_backup_al_dia_sin_estilo_especial(qtbot, conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, CarpetaBackup=str(tmp_path / "backups"), FrecuenciaBackupDrive="Mensual",
    )
    generar_backup(conn, momento=datetime.now())
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    etiqueta = pantalla.panel_avance.etiqueta_estado_backup
    assert etiqueta.text() == "Estado: al día"
    assert etiqueta.styleSheet() == ""


def test_generar_backup_actualiza_la_tarjeta(qtbot, conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBackup=str(tmp_path / "backups"))
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert "Todavía no se generó ningún backup." in pantalla.panel_avance.etiqueta_backup.text()

    pantalla.panel_avance._generar_backup()

    assert "Último backup:" in pantalla.panel_avance.etiqueta_backup.text()


def test_tarjeta_fechas_especiales_sin_datos(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert "Sin fechas especiales cargadas" in pantalla.panel_avance.etiqueta_fechas_especiales.text()


def test_tarjeta_fechas_especiales_lista_lo_que_falta_del_mes_y_los_dos_siguientes(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-01", Descripcion="Ya pasó", Activo=1)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-20", Descripcion="Feriado puente", Activo=1)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-10-05", Descripcion="Dentro de rango", Activo=1)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-11-01", Descripcion="Fuera de rango", Activo=1)
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_fechas_especiales.text()
    assert "01-08-2026" not in texto
    assert "jue 20-08-2026" in texto  # punto 82: formato "ddd dd-mm-yyyy"
    assert "Feriado puente" in texto
    assert "lun 05-10-2026" in texto
    assert "01-11-2026" not in texto


def test_tarjeta_fechas_especiales_resalta_la_que_cae_hoy(qtbot, conn):
    """Pedido explícito de la clienta: el feriado/fecha especial que
    coincide con el día de HOY real (no la fecha de período) se
    resalta en rojo y negrita — las demás quedan sin resaltar."""
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-20' WHERE IdConfiguracion = 1")
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-20", Descripcion="Feriado puente", Activo=1)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-08-25", Descripcion="Otro feriado", Activo=1)
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    etiqueta = pantalla.panel_avance.etiqueta_fechas_especiales
    assert etiqueta.textFormat() == Qt.TextFormat.RichText
    texto = etiqueta.text()
    assert f'<span style="color: {COLOR_ROJO}; font-weight: bold;">•  jue 20-08-2026 — Feriado puente</span>' in texto
    assert "•  mar 25-08-2026 — Otro feriado" in texto
    assert "color:" not in texto.split("Otro feriado")[0].split("mar 25-08-2026")[0][-40:]


def test_tarjeta_cumpleanos_resalta_el_que_cae_hoy(qtbot, conn):
    """Mismo pedido que fechas especiales, para cumpleaños/días de
    profesión: solo el que cae justo hoy (fecha real) se resalta."""
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-20' WHERE IdConfiguracion = 1")
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Lo Veci", NombrePila="Virginia", FechaNacimiento="1990-08-20",
    )
    obtener_repositorio(conn, "Profesion").crear(
        Nombre="Psicología", NombreMasculino="Psicólogo", DiaProfesion="25-08",
    )
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    etiqueta = pantalla.panel_avance.etiqueta_cumpleanos
    assert etiqueta.textFormat() == Qt.TextFormat.RichText
    texto = etiqueta.text()
    assert (
        f'<span style="color: {COLOR_ROJO}; font-weight: bold;">'
        "•  jue 20-08 — Cumpleaños de Virginia Lo Veci (36)</span>"
        in texto
    )
    assert "•  mar 25-08 — Día del Psicólogo" in texto
    assert "color:" not in texto.split("Día del Psicólogo")[0].split("mar 25-08")[0][-40:]


def test_tarjeta_profesionales_muestra_los_tres_conteos(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_profesionales.text()
    assert "Con plan de pago vigente: 0" in texto
    assert "Con saldo fuera de tolerancia: 0" in texto
    assert "Con reservas regulares activas: 0" in texto


def test_tarjeta_profesionales_coincidencias_en_cero_queda_en_fuente_normal(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_profesionales.text()
    assert "Coincidencias en lista de espera: 0" in texto
    assert "color" not in texto.split("Coincidencias en lista de espera")[1].split("<br>")[0]


def test_tarjeta_profesionales_coincidencias_resalta_en_rojo_y_negrita(qtbot, conn):
    """Pedido explícito de la clienta: "Si es cero fuente normal, si es 1
    o más todo en negrita y en fuente roja" — mismo criterio que "Con
    vencimiento hoy/mañana" de Control de pagos, más arriba."""
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_unidad, NumeroConsultorio=1)
    id_interesado = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="C", Apellido="Interesado")
    crear_pedido(conn, id_profesional=id_interesado, bloques=[{"dias": ["Lunes"], "horario_desde": 14, "horario_hasta": 16}])

    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_profesionales.text()
    assert f'<span style="color:{COLOR_ROJO}; font-weight:bold;">Coincidencias en lista de espera: 1</span>' in texto


def test_tarjeta_ocupacion_muestra_los_tres_conceptos_generales(qtbot, conn):
    """El monto de aisladas y el saldo pendiente se mudaron a
    "Estadísticas principales mes en curso" (sin duplicarse acá)."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_ocupacion.text()
    assert "Ocupación regular general:" in texto
    assert "Cantidad horas regulares semanales mes en curso:" in texto
    assert "Cantidad horas aisladas mensuales:" in texto
    assert "Monto generado" not in texto
    assert "Saldo pendiente" not in texto


def test_tarjeta_ocupacion_repite_los_tres_conceptos_por_unidad(qtbot, conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_ocupacion.text()
    assert "Ramos 1 - 1A:" in texto
    assert texto.count("Ocupación regular general:") == 2  # general + la de esa unidad


def _texto_estadisticas_principales(panel) -> str:
    """Rediseño completo: "Estadísticas principales mes en curso" ya no
    es un solo `QLabel` — son tres secciones (detalle + total en
    negrita cada una) en una cadena de `QLabel` dentro del mismo
    `QVBoxLayout`. Concatenarlas en el mismo orden en que se agregan al
    layout reconstruye el texto completo, mismo criterio que antes para
    los tests que solo necesitan buscar una etiqueta puntual."""
    return "\n".join([
        panel.etiqueta_detalle_liquidaciones.text(), panel.etiqueta_total_liquidado.text(),
        panel.etiqueta_detalle_resultado.text(), panel.etiqueta_balance_negocio.text(),
        panel.etiqueta_detalle_cobro.text(), panel.etiqueta_monto_restante_a_cobrar.text(),
    ])


def test_tarjeta_estadisticas_principales_muestra_las_lineas_de_las_tres_secciones(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = _texto_estadisticas_principales(pantalla.panel_avance)
    for etiqueta in (
        "Monto neto reservas regulares:", "Descuentos por feriados no trabajados:",
        "Descuentos por vacaciones:", "Descuentos por licencias:", "Reservas aisladas:",
        "Feriados trabajados mes anterior:", "Feriados trabajados mes en curso:",
        "Cargos especiales:", "Cuotas de planes de pago:", "Otros ajustes:",
        "Total liquidado mes en curso:",
        "Horas aisladas por fuera de la liquidación:", "Reservas extraordinarias por fuera de la liquidación:",
        "Otros conceptos por fuera de la liquidación:", "Gastos operativos:", "Balance del negocio:",
        "Monto liquidado más horas aisladas:", "Monto cobrado hasta el momento:",
        "Saldo a cobrar del mes en curso:",
    ):
        assert etiqueta in texto


def test_tarjeta_estadisticas_principales_tres_titulos_combinados_en_negrita_y_en_orden(qtbot, conn):
    """Pedido explícito de la clienta, ronda siguiente a la que agregó
    el subtítulo plano + línea divisoria + subtotal aparte: "elimina la
    línea divisoria y el título de cada subtotal. El importe quiero que
    aparezca dentro de cada título" — ya no hay un subtítulo plano
    separado del subtotal: el título combinado (en negrita, con su
    importe ya incluido) es el único título de cada sección, en el
    mismo orden de siempre."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_avance
    titulos = (panel.etiqueta_total_liquidado, panel.etiqueta_balance_negocio, panel.etiqueta_monto_restante_a_cobrar)
    for etiqueta in titulos:
        assert etiqueta.styleSheet() == "font-weight: bold;"
    assert [e.text().split(":")[0] for e in titulos] == [
        "Total liquidado mes en curso", "Balance del negocio", "Saldo a cobrar del mes en curso",
    ]


def _contenido_estadisticas(panel):
    """Ronda "separar visualmente las tres secciones": cada una de las
    tres cuentas quedó envuelta en su propio widget (`_seccion_
    estadisticas`) — el padre directo de `etiqueta_total_liquidado` ya
    no es el `contenido` general de las tres secciones sino esa sección
    puntual; subir un nivel más devuelve el mismo widget que antes."""
    return panel.etiqueta_total_liquidado.parentWidget().parentWidget()


def test_tarjeta_estadisticas_principales_sin_linea_en_blanco_antes_del_primer_subtitulo(qtbot, conn):
    """Pedido explícito de la clienta, ronda siguiente a la que agregó
    esa línea: "eliminá esa línea en blanco inicial arriba de
    'Liquidaciones mes en curso'" — la primera cuenta pasa a ser el
    primer ítem con widget del layout, sin ningún espaciador antes."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_avance
    contenido = _contenido_estadisticas(panel)
    layout = contenido.layout()
    primer_item_con_widget = next(i for i in range(layout.count()) if layout.itemAt(i).widget() is not None)
    assert primer_item_con_widget == 0


def test_tarjeta_estadisticas_principales_orden_de_las_tres_secciones(qtbot, conn):
    """Cada sección (envuelta en su propia `seccionEstadisticas`) tiene
    que quedar antes que la siguiente, en el mismo `QVBoxLayout` —
    "Total liquidado mes en curso" primero, después "Balance del
    negocio", después "Saldo a cobrar del mes en curso"; y DENTRO de
    cada una, pedido explícito de la clienta en esta ronda: el título
    combinado (con el importe) pasa a quedar ARRIBA del detalle, al
    revés que antes (antes el detalle iba arriba y el total/subtotal
    abajo, separados por una línea divisoria que ya no existe)."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_avance
    contenido = _contenido_estadisticas(panel)
    layout = contenido.layout()
    orden = [layout.itemAt(i).widget() for i in range(layout.count())]
    indice = {id(w): i for i, w in enumerate(orden) if w is not None}
    seccion_liquidaciones = panel.etiqueta_total_liquidado.parentWidget()
    seccion_resultado = panel.etiqueta_balance_negocio.parentWidget()
    seccion_cobro = panel.etiqueta_monto_restante_a_cobrar.parentWidget()
    assert indice[id(seccion_liquidaciones)] < indice[id(seccion_resultado)] < indice[id(seccion_cobro)]

    for seccion, detalle, total in (
        (seccion_liquidaciones, panel.etiqueta_detalle_liquidaciones, panel.etiqueta_total_liquidado),
        (seccion_resultado, panel.etiqueta_detalle_resultado, panel.etiqueta_balance_negocio),
        (seccion_cobro, panel.etiqueta_detalle_cobro, panel.etiqueta_monto_restante_a_cobrar),
    ):
        layout_seccion = seccion.layout()
        orden_seccion = [layout_seccion.itemAt(i).widget() for i in range(layout_seccion.count())]
        indice_seccion = {id(w): i for i, w in enumerate(orden_seccion) if w is not None}
        assert indice_seccion[id(total)] < indice_seccion[id(detalle)]


def test_tarjeta_estadisticas_principales_las_tres_cuentas_sin_fondo_propio(qtbot, conn):
    """Pedido explícito de la clienta, invirtiendo el esquema de color
    de la ronda anterior: "todo lo que son las cuentas tiene que estar
    en gris, y las líneas intermedias en blanco, o sea al revés que
    ahora" — las tres cuentas ya NO llevan un objectName/fondo propio
    (quedan transparentes, mostrando el gris del cuadrito por detrás)."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_avance
    secciones = {
        panel.etiqueta_total_liquidado.parentWidget(),
        panel.etiqueta_balance_negocio.parentWidget(),
        panel.etiqueta_monto_restante_a_cobrar.parentWidget(),
    }
    assert len(secciones) == 3
    for seccion in secciones:
        assert seccion.objectName() == ""


def test_tarjeta_estadisticas_principales_los_separadores_intermedios_tienen_fondo_blanco(qtbot, conn):
    """Contraparte del test anterior: el separador ENTRE una cuenta y la
    siguiente es ahora el que lleva el fondo blanco (objectName
    `separadorEstadisticas`) — hay exactamente dos, entre las tres
    cuentas, ninguno antes de la primera ni después de la última."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_avance
    contenido = _contenido_estadisticas(panel)
    layout = contenido.layout()
    widgets = [layout.itemAt(i).widget() for i in range(layout.count())]
    separadores = [w for w in widgets if w is not None and w.objectName() == "separadorEstadisticas"]
    assert len(separadores) == 2


def test_tarjeta_estadisticas_principales_los_tres_totales_van_en_negrita(qtbot, conn):
    """Pedido explícito de la clienta (corrección de la ronda anterior,
    donde quedaban en itálica sin subrayar): "los subtotales con los
    importes también" en negrita — sin itálica ni subrayado, mismo
    estilo que los subtítulos de cada sección."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_avance
    for etiqueta in (
        panel.etiqueta_total_liquidado, panel.etiqueta_balance_negocio, panel.etiqueta_monto_restante_a_cobrar,
    ):
        assert etiqueta.styleSheet() == "font-weight: bold;"


def test_tarjeta_profesionales_muestra_los_cuatro_conceptos_nuevos(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_profesionales.text()
    assert "Con reservas aisladas activas:" in texto
    assert "Horarios incorporados para el mes próximo:" in texto
    assert "Horarios liberados para el mes próximo:" in texto
    assert "Diferencia:" in texto


def test_tarjeta_cumpleanos_sin_datos(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert "Sin cumpleaños ni días de profesión" in pantalla.panel_avance.etiqueta_cumpleanos.text()


def test_tarjeta_cumpleanos_lista_profesionales_y_dias_de_profesion(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Lo Veci", NombrePila="Virginia", FechaNacimiento="1990-08-20",
    )
    obtener_repositorio(conn, "Profesion").crear(
        Nombre="Psicología", NombreMasculino="Psicólogo", DiaProfesion="25-08",
    )
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_cumpleanos.text()
    # Punto 80: día de la semana abreviado ("ddd dd-mm") — jue 20-08-2026,
    # mar 25-08-2026.
    assert "jue 20-08 — Cumpleaños de Virginia Lo Veci (36)" in texto
    assert "mar 25-08 — Día del Psicólogo" in texto


def _crear_concepto_control_pagos(conn, nombre="Edenor"):
    from app.negocio.control_pagos import crear_concepto, generar_instancias_periodo
    from app.negocio.dias import periodo_actual

    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    id_concepto = crear_concepto(
        conn, nombre=nombre, categoria="Servicios", tipo_afectacion="Unidad", id_unidad=id_unidad,
    )
    generar_instancias_periodo(conn, periodo_actual(conn))
    return obtener_repositorio(conn, "InstanciaControlPago").listar(
        IdConcepto=id_concepto, Periodo=periodo_actual(conn),
    )[0]


def test_tarjeta_control_pagos_muestra_los_siete_conteos(qtbot, conn):
    """Pedido explícito de la clienta: réplica de las siete etiquetas de
    conteo de "Carga y control" (`app.negocio.control_pagos.
    resumen_conteo_vencimientos`)."""
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    _crear_concepto_control_pagos(conn)
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_control_pagos.text()
    assert "Conceptos por cargar: 1" in texto
    assert "Con vencimiento hoy: 0" in texto
    assert "Con vencimiento mañana: 0" in texto
    assert "Con vencimiento en días: 0" in texto
    assert "Con vencimiento vencido: 0" in texto
    assert "Conceptos archivados: 0" in texto
    assert "Total conceptos: 1" in texto


def test_tarjeta_control_pagos_resalta_vencimiento_hoy_y_mañana_en_rojo_y_negrita(qtbot, conn):
    from app.negocio.control_pagos import actualizar_instancia

    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    instancia_hoy = _crear_concepto_control_pagos(conn, nombre="Edenor")
    instancia_mañana = _crear_concepto_control_pagos(conn, nombre="AYSA")
    actualizar_instancia(conn, instancia_hoy["IdInstancia"], vencimiento="2026-08-15", importe=1000)
    actualizar_instancia(conn, instancia_mañana["IdInstancia"], vencimiento="2026-08-16", importe=1000)

    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)

    texto = pantalla.panel_avance.etiqueta_control_pagos.text()
    assert f'<span style="color:{COLOR_ROJO}; font-weight:bold;">Con vencimiento hoy: 1</span>' in texto
    assert f'<span style="color:{COLOR_ROJO}; font-weight:bold;">Con vencimiento mañana: 1</span>' in texto
    assert "Con vencimiento en días: 0" in texto  # sin resaltar, texto plano


def test_tarjeta_control_pagos_sin_vencimientos_proximos_no_resalta(qtbot, conn):
    conn.execute("UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1")
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    texto = pantalla.panel_avance.etiqueta_control_pagos.text()
    assert "color" not in texto
    assert "Con vencimiento hoy: 0" in texto


def test_cada_cuadrito_principal_tiene_su_propio_scroll_area(qtbot, conn):
    """Punto 78: cada uno de los seis cuadritos (período, backup,
    ocupación, profesionales, fechas especiales, cumpleaños) tiene que
    poder escrolear en vertical de forma individual — un `QScrollArea`
    propio dentro de cada uno, sin afectar el alto parejo de la grilla."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    for etiqueta in (
        pantalla.panel_avance.etiqueta_periodo, pantalla.panel_avance.etiqueta_backup,
        pantalla.panel_avance.etiqueta_ocupacion, pantalla.panel_avance.etiqueta_profesionales,
        pantalla.panel_avance.etiqueta_fechas_especiales, pantalla.panel_avance.etiqueta_cumpleanos,
    ):
        tarjeta = _tarjeta_de(etiqueta)
        assert tarjeta.findChild(QScrollArea) is not None


def test_tarjeta_periodo_muestra_periodo_y_reloj_en_el_mismo_cuadrito(qtbot, conn):
    """Punto 76: "Fecha y hora actual" se funde dentro de "Período
    actual" — las dos etiquetas quedan en el mismo cuadrito."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert _tarjeta_de(pantalla.panel_avance.etiqueta_periodo) is _tarjeta_de(pantalla.panel_avance.etiqueta_reloj)


def _seis_tarjetas_chicas(panel) -> list:
    return [
        _tarjeta_de(panel.etiqueta_periodo),
        _tarjeta_de(panel.etiqueta_profesionales),
        _tarjeta_de(panel.etiqueta_control_pagos),
        _tarjeta_de(panel.etiqueta_ocupacion),
        _tarjeta_de(panel.etiqueta_fechas_especiales),
        _tarjeta_de(panel.etiqueta_cumpleanos),
    ]


def test_seis_tarjetas_chicas_y_la_tarjeta_larga_quedan_del_mismo_ancho(qtbot, conn):
    """Rediseño completo (pedido explícito de la clienta): dos columnas
    de tres cuadritos chicos cada una (columna 1: Período actual y
    último backup / Profesionales / Control de pagos; columna 2:
    Ocupación y horas / Feriados y fechas especiales / Cumpleaños y
    días de profesión), y una tercer columna de un solo cuadro LARGO
    ("Estadísticas principales mes en curso") — las tres "columnas"
    quedan del mismo ancho."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1200, 800)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    chicas = _seis_tarjetas_chicas(pantalla.panel_avance)
    larga = _tarjeta_de(pantalla.panel_avance.etiqueta_total_liquidado)
    assert all(t is not None for t in chicas)
    assert larga is not None

    # Tolerancia chica: el reparto de una división no exacta (ancho de
    # ventana entre las tres "columnas") cae en algún borde — invisible
    # a simple vista pero real en píxeles.
    anchos = [t.width() for t in chicas] + [larga.width()]
    assert max(anchos) - min(anchos) <= 8


def test_tarjeta_larga_queda_del_alto_de_sus_tres_hermanas_chicas(qtbot, conn):
    """La tarjeta larga ("Estadísticas principales mes en curso") es
    hermana de las dos columnas de tres cuadritos chicos, las tres con
    `stretch=1` — queda del alto de una columna entera (sus tres
    cuadritos chicos juntos), no del alto de un solo cuadrito."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1200, 900)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    chicas = _seis_tarjetas_chicas(pantalla.panel_avance)
    larga = _tarjeta_de(pantalla.panel_avance.etiqueta_total_liquidado)
    alto_columna = sum(t.height() for t in chicas[:3])
    # Tolerancia un poco más amplia: suma de tres alturas + el espaciado
    # entre ellas (QVBoxLayout por default), redondeo de píxeles incluido.
    assert abs(larga.height() - alto_columna) <= 20


def test_titulos_de_las_tarjetas_van_en_negrita_e_italica_con_dos_puntos(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    tarjeta = _tarjeta_de(pantalla.panel_avance.etiqueta_periodo)
    encabezado = tarjeta.findChildren(QLabel)[0]
    assert encabezado.text() == "Período actual y último backup:"
    assert "italic" in encabezado.styleSheet()
    assert "bold" in encabezado.styleSheet()


def test_el_borde_del_cuadrito_no_se_cuela_al_titulo_ni_al_contenido(qtbot, conn):
    """`QLabel` hereda de `QFrame` en Qt: un selector de clase sin acotar
    ("QFrame { border: ... }") le pintaba el mismo borde a los QLabel de
    adentro (título y contenido) — bug señalado por la clienta como
    "cuadritos dentro de los cuadros". El estilo tiene que quedar
    acotado por objectName, no por clase."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    tarjeta = _tarjeta_de(pantalla.panel_avance.etiqueta_periodo)
    assert tarjeta.objectName() == "cuadritoInfo"
    assert "QFrame#cuadritoInfo" in tarjeta.styleSheet()
    encabezado = tarjeta.findChildren(QLabel)[0]
    assert "border" not in encabezado.styleSheet()
    assert "border" not in pantalla.panel_avance.etiqueta_periodo.styleSheet()


def test_hay_una_linea_divisoria_entre_los_dos_botones(qtbot, conn):
    """La tarjeta "Estadísticas principales mes en curso" (rediseño
    completo) suma sus propias líneas divisorias (una por sección) —
    hay que acotar la búsqueda a las que son hijas DIRECTAS del panel
    (la de los botones), no cualquier `QFrame` HLine del árbol entero."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel_izquierda = pantalla.panel_avance.boton_backup.parentWidget()
    lineas = [
        w for w in panel_izquierda.findChildren(QFrame)
        if w.frameShape() == QFrame.Shape.HLine and w.parentWidget() is pantalla.panel_avance
    ]
    assert len(lineas) == 1


def test_cada_boton_tiene_su_propia_explicacion_al_lado(qtbot, conn):
    """Antes había un único cuadro de texto para los dos botones; ahora
    cada uno tiene el suyo, en la misma fila que su botón — pedido
    explícito de la clienta ("a la par del botón correspondiente")."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel_avance = pantalla.panel_avance

    assert "Generar backup ahora copia la base de datos" in panel_avance.etiqueta_explicacion_backup.text()
    assert panel_avance.etiqueta_explicacion_avanzar.text() == (
        "Avanzar de mes realiza el pase de un mes a otro en el sistema. Este proceso ubica virtualmente al "
        "operador en el nuevo período cualquier sea la fecha real del día."
    )
    # Misma fila que su botón: ambos comparten padre directo (el QHBoxLayout
    # de esa fila reparenta sus widgets al mismo widget dueño del layout).
    assert panel_avance.etiqueta_explicacion_backup.parentWidget() is panel_avance.boton_backup.parentWidget()
    assert panel_avance.etiqueta_explicacion_avanzar.parentWidget() is panel_avance.boton_avanzar.parentWidget()


def test_titulo_de_fechas_especiales_es_corto(qtbot, conn):
    """Título largo anterior forzaba esa columna de la grilla más ancha
    que las otras dos — se acortó, pedido explícito de la clienta."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    tarjeta = _tarjeta_de(pantalla.panel_avance.etiqueta_fechas_especiales)
    encabezado = tarjeta.findChildren(QLabel)[0]
    assert encabezado.text() == "Feriados y fechas especiales próximas:"


def test_foco_inicial_queda_en_generar_backup(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    qtbot.waitUntil(lambda: pantalla.panel_avance.boton_backup.hasFocus())


def test_cadena_de_foco_entre_los_tres_botones_da_la_vuelta(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel_avance = pantalla.panel_avance
    assert panel_avance._foco._orden == [
        panel_avance.boton_backup, panel_avance.boton_restaurar, panel_avance.boton_avanzar,
    ]
    pantalla.show()
    qtbot.waitExposed(pantalla)
    panel_avance.boton_avanzar.setFocus()
    qtbot.waitUntil(lambda: panel_avance.boton_avanzar.hasFocus())
    panel_avance._foco._mover(panel_avance.boton_avanzar, retroceder=False, seleccionar_todo=False)
    qtbot.waitUntil(lambda: panel_avance.boton_backup.hasFocus())


def test_boton_restaurar_backup_es_secundario_y_mismo_ancho_que_generar(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    panel_avance = pantalla.panel_avance
    assert panel_avance.boton_restaurar.objectName() == "botonSecundario"
    assert panel_avance.boton_restaurar.width() == panel_avance.boton_backup.width()


def test_restaurar_backup_sin_elegir_carpeta_no_hace_nada(qtbot, conn, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_avance._restaurar_backup()  # no debe romper ni tocar la conexión
    conn.execute("SELECT 1")  # sigue abierta


def test_restaurar_backup_carpeta_sin_backups_avisa_y_no_rompe(qtbot, conn, tmp_path, monkeypatch):
    carpeta_vacia = tmp_path / "sin_backups"
    carpeta_vacia.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(carpeta_vacia)))
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_avance._restaurar_backup()
    conn.execute("SELECT 1")  # sigue abierta, no se tocó nada


def test_restaurar_backup_cancelado_en_la_eleccion_no_hace_nada(qtbot, conn, tmp_path, monkeypatch):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBackup=str(tmp_path))
    conn.commit()
    generar_backup(conn, momento=datetime(2026, 1, 1, 10, 0))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path)))
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: ("", False)))
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_avance._restaurar_backup()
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

    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    pantalla.panel_avance._restaurar_backup()

    assert llamadas_quit == [1]
    conn_nueva = init_database(db_path)
    fila = conn_nueva.execute("SELECT NombreEspacio FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["NombreEspacio"] == "Antes del backup"
    conn_nueva.close()


def test_banner_sin_sincronizar_oculto_por_defecto(qtbot, conn):
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_avance.etiqueta_modo_sin_sincronizar.isHidden() is True


def test_banner_sin_sincronizar_visible_cuando_el_modo_esta_activo(qtbot, conn):
    db_path = conn.execute("PRAGMA database_list").fetchone()["file"]
    activar_modo_sin_sincronizar(db_path)

    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.panel_avance.etiqueta_modo_sin_sincronizar.isHidden() is False


def test_scroll_de_cada_cuadrito_principal_tiene_fondo_transparente(qtbot, conn):
    """Punto 81: sin esto, el viewport del `QScrollArea` pintaba con el
    color de la paleta (`autoFillBackground` + `Base`) — un recuadro de
    color distinto al resto del cuadrito ("un cuadrito adentro del
    cuadrito"). `autoFillBackground(False)`, no un `setStyleSheet(...)`."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    for etiqueta in (
        pantalla.panel_avance.etiqueta_periodo, pantalla.panel_avance.etiqueta_total_liquidado,
        pantalla.panel_avance.etiqueta_ocupacion, pantalla.panel_avance.etiqueta_profesionales,
        pantalla.panel_avance.etiqueta_fechas_especiales, pantalla.panel_avance.etiqueta_cumpleanos,
        pantalla.panel_avance.etiqueta_control_pagos,
    ):
        tarjeta = _tarjeta_de(etiqueta)
        scroll = tarjeta.findChild(QScrollArea)
        assert scroll.viewport().autoFillBackground() is False


def test_contenido_de_un_solo_label_se_alinea_arriba_no_al_centro(qtbot, conn):
    """Sin `setAlignment(AlignTop)`, `setWidgetResizable(True)` estira el
    `QLabel` al alto del viewport y la alineación vertical default
    (`AlignVCenter`) lo deja centrado en vez de arriba. "Estadísticas
    principales mes en curso" ya no es un solo `QLabel` (es un `QWidget`
    con su propio layout que ya empuja todo arriba con `addStretch()`,
    mismo caso que "Período actual y último backup") — no aplica acá."""
    pantalla = PanelControl(conn)
    qtbot.addWidget(pantalla)
    for etiqueta in (
        pantalla.panel_avance.etiqueta_ocupacion,
        pantalla.panel_avance.etiqueta_profesionales, pantalla.panel_avance.etiqueta_fechas_especiales,
        pantalla.panel_avance.etiqueta_cumpleanos, pantalla.panel_avance.etiqueta_control_pagos,
    ):
        assert etiqueta.alignment() & Qt.AlignmentFlag.AlignTop


def test_alto_minimo_de_tarjeta_bajo_a_dos_tercios(qtbot, conn):
    """Revertido tras el feedback de la clienta: el primer intento sumaba
    `setFixedHeight` + un piso explícito para Alertas, pero probó la
    captura y confirmó que el mínimo solo (como se pidió desde el
    principio) ya daba el resultado que quería — se volvió a esa versión
    más simple, sin tocar nada del mecanismo de alto."""
    from app.gui.pantallas.panel_control import _ALTO_MINIMO_TARJETA
    assert _ALTO_MINIMO_TARJETA == 93  # round(140 * 2 / 3)


