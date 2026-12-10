import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QLabel, QMessageBox, QTabWidget, QVBoxLayout, QWidget

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.estilos import hoja_estilos
from app.gui import main_window as main_window_modulo
from app.gui.main_window import Seccion, VentanaPrincipal
from app.negocio.seguridad import asegurar_permisos_pantalla
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _pantalla_con_titulo(nombre: str) -> QWidget:
    """Mismo mínimo que cualquier pantalla real del sistema (objectName
    `tituloPantalla`, Nivel 1 — ver CLAUDE.md): `_reposicionar_barra_
    fecha_ficticia` se alinea contra ese título, así que un `QWidget()`
    pelado (sin ninguno) la deja sin dónde ubicarse."""
    widget = QWidget()
    layout = QVBoxLayout(widget)
    titulo = QLabel(nombre.upper())
    titulo.setObjectName("tituloPantalla")
    layout.addWidget(titulo)
    return widget


def _secciones():
    return [
        Seccion("Uno", lambda c: _pantalla_con_titulo("Uno"), categoria="Principal", ayuda="Ayuda de Uno."),
        Seccion("Dos", lambda c: _pantalla_con_titulo("Dos"), categoria="Principal"),
    ]


def test_barra_fecha_ficticia_oculta_por_defecto(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._barra_fecha_ficticia.isHidden() is True


def _texto_completo_barra_fecha_ficticia(ventana) -> str:
    """El texto visible de `_barra_fecha_ficticia` puede venir elidido
    (`QFontMetrics.elidedText`, si no entra en la mitad derecha
    disponible — ver `_reposicionar_barra_fecha_ficticia`); el texto
    SIN elidir queda siempre como *tooltip* en ese caso."""
    etiqueta = ventana._barra_fecha_ficticia
    return etiqueta.toolTip() or etiqueta.text()


def test_barra_fecha_ficticia_visible_cuando_esta_activo(qtbot, conn):
    obtener_repositorio(conn, "Configuracion").actualizar(1, ModoFechaFicticia=1, FechaFicticia="2026-03-15")
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._barra_fecha_ficticia.isHidden() is False
    assert "2026-03-15" in _texto_completo_barra_fecha_ficticia(ventana)


def test_barra_fecha_ficticia_se_actualiza_al_cambiar_de_pantalla(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._barra_fecha_ficticia.isHidden() is True

    obtener_repositorio(conn, "Configuracion").actualizar(1, ModoFechaFicticia=1, FechaFicticia="2026-03-15")
    ventana._navegacion.setCurrentRow(2)  # 0 = separador, 1 = "Uno", 2 = "Dos"

    assert ventana._barra_fecha_ficticia.isHidden() is False


def test_barra_fecha_ficticia_queda_a_la_altura_del_titulo_y_ocupa_la_mitad_derecha(qtbot, conn):
    """Pedido explícito de la clienta: la barra no va en una fila propia
    arriba de todo (eso agrega una línea extra que empuja el contenido
    de la solapa hacia abajo) — flota a la altura del título Nivel 1
    de la pantalla mostrada, "desde la mitad hasta la punta derecha"."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, ModoFechaFicticia=1, FechaFicticia="2026-03-15")
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    ventana.show()
    qtbot.waitExposed(ventana)
    ventana._navegacion.setCurrentRow(1)  # 0 = separador, 1 = "Uno"

    barra = ventana._barra_fecha_ficticia
    pantalla = ventana._pila.currentWidget()
    titulo = pantalla.findChild(QLabel, "tituloPantalla")

    assert barra.isHidden() is False
    # No vive en ningún layout — flota con geometría puesta a mano.
    assert ventana.centralWidget().layout().indexOf(barra) == -1
    assert barra.y() == titulo.mapTo(ventana, QPoint(0, 0)).y()
    assert barra.height() == titulo.height()
    mitad_pantalla = pantalla.mapTo(ventana, QPoint(0, 0)).x() + pantalla.width() // 2
    assert barra.x() == mitad_pantalla
    assert barra.x() + barra.width() == pantalla.mapTo(ventana, QPoint(0, 0)).x() + pantalla.width()


def test_barra_fecha_ficticia_activada_sin_fecha_no_se_muestra(qtbot, conn):
    """ModoFechaFicticia=1 sin FechaFicticia cargada: no hay nada que
    simular, no tiene sentido mostrar la barra."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, ModoFechaFicticia=1, FechaFicticia=None)
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._barra_fecha_ficticia.isHidden() is True


def test_barra_fecha_ficticia_avisa_de_avance_adelantado_sin_modo_qa(qtbot, conn, monkeypatch):
    """Pedido de la clienta ("no lo necesitaría, pero tampoco me molesta,
    agregalo por si acaso"): si "Avanzar de mes" dejó al sistema parado
    un período por delante de la fecha real, la misma barra avisa — sin
    que el modo fecha ficticia (QA) esté activo."""
    from datetime import date

    from app.negocio import avance_mes as avance_mes_modulo
    from app.negocio import dias as dias_modulo

    class _FechaFija(date):
        @classmethod
        def today(cls):
            return date(2026, 10, 25)

    monkeypatch.setattr(dias_modulo, "date", _FechaFija)
    monkeypatch.setattr(avance_mes_modulo, "date", _FechaFija)
    from app.negocio.avance_mes import avanzar_mes
    avanzar_mes(conn, periodo_cerrado="2026-10")
    conn.commit()

    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)

    assert ventana._barra_fecha_ficticia.isHidden() is False
    texto = _texto_completo_barra_fecha_ficticia(ventana)
    assert "AVANCE DE MES ADELANTADO" in texto
    assert "11/2026" in texto


def test_sin_secciones_no_falla(qtbot, conn):
    ventana = VentanaPrincipal(conn, [])
    qtbot.addWidget(ventana)
    assert ventana._barra_fecha_ficticia.isHidden() is True


def test_barra_fecha_ficticia_es_un_qlabel(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert isinstance(ventana._barra_fecha_ficticia, QLabel)


def test_f1_muestra_ayuda_de_la_seccion_actual(qtbot, conn, monkeypatch):
    llamada = {}
    monkeypatch.setattr(
        QMessageBox, "information",
        staticmethod(lambda parent, titulo, texto: llamada.update(titulo=titulo, texto=texto)),
    )
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    ventana._navegacion.setCurrentRow(1)  # "Uno" — nada queda seleccionado al abrir

    ventana._mostrar_ayuda()

    assert "Uno" in llamada["titulo"]
    assert llamada["texto"] == "Ayuda de Uno."


def test_f1_sin_ayuda_cargada_muestra_mensaje_generico(qtbot, conn, monkeypatch):
    llamada = {}
    monkeypatch.setattr(
        QMessageBox, "information",
        staticmethod(lambda parent, titulo, texto: llamada.update(titulo=titulo, texto=texto)),
    )
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    ventana._navegacion.setCurrentRow(2)  # "Dos", sin ayuda cargada

    ventana._mostrar_ayuda()

    assert llamada["texto"]


# --------------------------------------------------------------- modo oscuro/claro

def test_tema_claro_por_defecto(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana.styleSheet() == hoja_estilos(False)


def test_tema_oscuro_cuando_esta_activado(qtbot, conn):
    obtener_repositorio(conn, "Configuracion").actualizar(1, ModoOscuro=1)
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana.styleSheet() == hoja_estilos(True)


def test_tema_se_actualiza_al_cambiar_de_pantalla(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana.styleSheet() == hoja_estilos(False)

    obtener_repositorio(conn, "Configuracion").actualizar(1, ModoOscuro=1)
    ventana._navegacion.setCurrentRow(2)

    assert ventana.styleSheet() == hoja_estilos(True)


# --------------------------------------------------------- badge de período

def test_badge_periodo_muestra_el_periodo_actual(qtbot, conn):
    """Pedido de la clienta (hilo "saldo actual"/atajos de teclado): el
    badge va en mayúscula — el color azul y la negrita son QSS
    (`estilos.py#badgePeriodo`), no se pueden chequear desde el texto."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, ModoFechaFicticia=1, FechaFicticia="2026-08-10")
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._badge_periodo.text() == "PERÍODO 08/2026"
    assert ventana._badge_periodo.objectName() == "badgePeriodo"


def test_badge_periodo_se_actualiza_al_cambiar_de_pantalla(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    obtener_repositorio(conn, "Configuracion").actualizar(1, ModoFechaFicticia=1, FechaFicticia="2026-03-15")
    ventana._navegacion.setCurrentRow(2)
    assert ventana._badge_periodo.text() == "PERÍODO 03/2026"


def test_f1_sin_secciones_no_falla(qtbot, conn, monkeypatch):
    llamado = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamado.append(1)))
    ventana = VentanaPrincipal(conn, [])
    qtbot.addWidget(ventana)

    ventana._mostrar_ayuda()

    assert llamado == []


# --------------------------------------------------- filtrado por nivel de acceso


def _id_nivel(conn, nombre):
    return conn.execute("SELECT IdNivelAcceso FROM NivelAcceso WHERE Nombre = ?", (nombre,)).fetchone()["IdNivelAcceso"]


def test_sin_nivel_de_usuario_no_filtra_nada(qtbot, conn):
    """El default (`id_nivel_usuario=None`, el que usan todos los tests
    que no tienen nada que ver con Seguridad) muestra todas las
    secciones, sin necesitar login."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._navegacion.count() == 3  # separador + Uno + Dos


def test_nivel_operador_no_ve_pantalla_restringida_a_administrador(qtbot, conn):
    asegurar_permisos_pantalla(conn, ["Uno", "Dos"])
    conn.execute(
        "UPDATE PermisoPantalla SET IdNivelAcceso = ? WHERE NombrePantalla = 'Dos'", (_id_nivel(conn, "Administrador"),)
    )
    conn.commit()

    ventana = VentanaPrincipal(conn, _secciones(), id_nivel_usuario=_id_nivel(conn, "Operador"))
    qtbot.addWidget(ventana)

    nombres = [ventana._navegacion.item(i).text() for i in range(ventana._navegacion.count())]
    assert "Uno" in nombres
    assert "Dos" not in nombres


def test_nivel_administrador_ve_todas_las_pantallas(qtbot, conn):
    asegurar_permisos_pantalla(conn, ["Uno", "Dos"])
    conn.execute(
        "UPDATE PermisoPantalla SET IdNivelAcceso = ? WHERE NombrePantalla = 'Dos'", (_id_nivel(conn, "Administrador"),)
    )
    conn.commit()

    ventana = VentanaPrincipal(conn, _secciones(), id_nivel_usuario=_id_nivel(conn, "Administrador"))
    qtbot.addWidget(ventana)

    nombres = [ventana._navegacion.item(i).text() for i in range(ventana._navegacion.count())]
    assert "Uno" in nombres
    assert "Dos" in nombres


def test_ir_a_seccion_selecciona_la_fila_y_devuelve_el_widget(qtbot, conn):
    """#22: mecanismo genérico para que una pantalla salte a otra (ej.
    "Confirmar reserva" de Lista de espera -> Reservas)."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    ventana._navegacion.setCurrentRow(1)  # arranca en "Uno"

    widget = ventana.ir_a_seccion("Dos")

    assert isinstance(widget, QWidget)
    assert ventana._pila.currentWidget() is widget
    assert ventana._navegacion.currentItem().text() == "Dos"


def test_ir_a_seccion_inexistente_devuelve_none_sin_romper(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    ventana._navegacion.setCurrentRow(1)

    assert ventana.ir_a_seccion("No existe") is None
    assert ventana._navegacion.currentItem().text() == "Uno"  # no se movió


def test_al_abrir_no_hay_ninguna_fila_seleccionada_ni_panel_de_control(qtbot, conn):
    """Pedido de la clienta (reemplaza la regla anterior, "siempre arranca
    en Panel de control"): al abrir, ninguna fila del menú queda
    seleccionada todavía — ni "Panel de control" — y se ve la pantalla
    inicial (ícono centrado) hasta el primer click."""
    secciones = [
        Seccion("Otra pantalla", lambda c: QWidget(), categoria="X"),
        Seccion("Panel de control", lambda c: QWidget(), categoria="Y"),
        Seccion("Y otra más", lambda c: QWidget(), categoria="Y"),
    ]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    assert ventana._navegacion.currentRow() == -1
    assert ventana._navegacion.currentItem() is None
    assert ventana._pila.currentWidget() is ventana._pantalla_inicial


def test_pantalla_inicial_muestra_el_icono_del_programa(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    etiquetas = ventana._pantalla_inicial.findChildren(QLabel)
    assert len(etiquetas) == 1
    assert not etiquetas[0].pixmap().isNull()


def test_al_hacer_click_en_una_solapa_reemplaza_la_pantalla_inicial(qtbot, conn):
    secciones = [Seccion("Panel de control", lambda c: QWidget(), categoria="Y")]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    assert ventana._pila.currentWidget() is ventana._pantalla_inicial

    ventana._navegacion.setCurrentRow(1)  # 0 es el separador de categoría

    assert ventana._pila.currentWidget() is not ventana._pantalla_inicial
    assert ventana._navegacion.currentItem().text() == "Panel de control"


def test_categorias_arrancan_colapsadas_incluyendo_panel_de_control(qtbot, conn):
    """Punto 20, corrección de la clienta: las dos categorías arrancan
    COLAPSADAS, "Panel de control" incluido — la excepción que lo dejaba
    siempre visible era porque el sistema arrancaba abriéndolo solo; ya
    no hace falta (ver `_pantalla_inicial`), así que se colapsa/expande
    con el resto de los ítems de su categoría, como cualquier otro."""
    secciones = [
        Seccion("Panel de control", lambda c: QWidget(), categoria="Y"),
        Seccion("Y otra más", lambda c: QWidget(), categoria="Y"),
    ]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)

    item_panel = next(
        ventana._navegacion.item(i) for i in range(ventana._navegacion.count()) if ventana._navegacion.item(i).text() == "Panel de control"
    )
    item_otra = next(
        ventana._navegacion.item(i) for i in range(ventana._navegacion.count()) if ventana._navegacion.item(i).text() == "Y otra más"
    )
    assert item_panel.isHidden() is True
    assert item_otra.isHidden() is True


def test_separador_de_categoria_sin_guiones_y_en_negrita(qtbot, conn):
    """Pedido de la clienta: sin los guiones decorativos alrededor del
    nombre de categoría, y la fuente en negrita."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    separador = ventana._navegacion.item(0)
    assert separador.text() == "▸ PRINCIPAL"
    assert separador.font().bold() is True


def test_click_en_separador_despliega_y_vuelve_a_colapsar(qtbot, conn):
    """Punto 20: clickear el separador de una categoría la despliega; un
    segundo click la vuelve a colapsar."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    separador = ventana._navegacion.item(0)
    item_uno = ventana._navegacion.item(1)
    assert item_uno.isHidden() is True

    ventana._al_click_item_navegacion(separador)
    assert item_uno.isHidden() is False
    assert ventana._navegacion.item(0).text().startswith("▾")

    ventana._al_click_item_navegacion(separador)
    assert item_uno.isHidden() is True
    assert ventana._navegacion.item(0).text().startswith("▸")


def test_click_en_item_normal_no_toca_el_colapso(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    item_uno = ventana._navegacion.item(1)

    ventana._al_click_item_navegacion(item_uno)  # no es un separador

    assert item_uno.isHidden() is True  # sigue colapsado, no rompió nada


def test_ir_a_seccion_expande_la_categoria_si_estaba_colapsada(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    item_dos = next(ventana._navegacion.item(i) for i in range(ventana._navegacion.count()) if ventana._navegacion.item(i).text() == "Dos")
    assert item_dos.isHidden() is True

    widget = ventana.ir_a_seccion("Dos")

    assert widget is not None
    assert item_dos.isHidden() is False


def test_etiqueta_de_funciones_f1_a_f12(qtbot, conn):
    """Pedido explícito de la clienta (hilo "saldo actual"/atajos de
    teclado): leyenda completa F1-F12, F5 pasa a ser "Refrescar" (antes
    F3 "Reiniciar solapa") y el resto son saltos directos a una solapa."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._etiqueta_funciones.text() == (
        "F1 – Ayuda / F2 – Planilla auxiliar / F3 – Regulares / F4 – Aisladas / F5 – Refrescar / "
        "F6 – Grilla / F7 – Mensajería / F8 – Predefinidos / F9 – Oferta / F10 – Profesionales / "
        "F11 – Pagos / F12 – Vista rápida"
    )


def test_f2_abre_la_planilla_y_f2_de_nuevo_la_oculta(qtbot, conn):
    """Pedido de la clienta: F2 alterna la planilla flotante (reemplaza a
    la vieja calculadora) — la muestra la primera vez, la oculta si se
    vuelve a apretar mientras ya está visible. A diferencia de la vieja
    calculadora, la instancia NUNCA se destruye (bug de PySide6/shiboken
    al crear y destruir repetidas veces un `QTableWidget` de muchas
    celdas, ver `PlanillaFlotante`) — siempre es la MISMA instancia."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._planilla is None

    ventana._abrir_calculadora()
    primera = ventana._planilla
    assert primera is not None
    assert primera.isVisible()

    ventana._abrir_calculadora()
    assert ventana._planilla is primera  # misma instancia, solo se ocultó
    assert not primera.isVisible()

    ventana._abrir_calculadora()
    assert ventana._planilla is primera  # F2 de nuevo la vuelve a mostrar
    assert primera.isVisible()

    primera.close()  # la cruz de la ventana solo esconde, no destruye
    assert ventana._planilla is primera


def test_f2_abre_la_planilla_maximizada_y_activa(qtbot, conn, monkeypatch):
    """Pedido explícito: "que la planilla se abra maximizada, y con la
    planilla activa"."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    llamadas = []

    ventana._abrir_calculadora()  # crea la instancia
    monkeypatch.setattr(ventana._planilla, "showMaximized", lambda: llamadas.append("maximizar"))
    monkeypatch.setattr(ventana._planilla, "activateWindow", lambda: llamadas.append("activar"))
    ventana._abrir_calculadora()  # la oculta (no pasa por el mock, visible ya era True)
    ventana._abrir_calculadora()  # la vuelve a abrir — acá sí corren los mocks

    assert llamadas == ["maximizar", "activar"]


def test_atajo_f2_usa_contexto_de_aplicacion_no_de_ventana(qtbot, conn):
    """Bug real reportado por la clienta: "con F2 de nuevo con la
    planilla activa no cierra la pantalla". Causa: `QShortcut` por
    default usa `WindowShortcut` (solo dispara si la ventana DUEÑA del
    atajo tiene el foco) — una vez que la planilla (otra ventana de
    nivel superior) pasa a tener el foco, F2 registrado en
    `VentanaPrincipal` deja de verse. No se simula el foco real entre
    dos ventanas top-level bajo Qt offscreen (frágil, poco confiable) —
    se confirma directamente que el atajo quedó configurado con
    `ApplicationShortcut`, que dispara sin importar qué ventana de la
    MISMA aplicación esté activa."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._atajo_calculadora.context() == Qt.ShortcutContext.ApplicationShortcut


def test_panel_mas_interno_baja_por_tabwidgets_anidados(qtbot, conn):
    from PySide6.QtWidgets import QTabWidget

    hoja_interna = QWidget()
    tab_interno = QTabWidget()
    tab_interno.addTab(hoja_interna, "Interna")

    tab_externo = QTabWidget()
    tab_externo.addTab(tab_interno, "Externa")

    secciones = [Seccion("Compuesta", lambda c: tab_externo, categoria="X")]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    ventana._navegacion.setCurrentRow(1)  # "Compuesta" — nada queda seleccionado al abrir

    assert ventana._panel_mas_interno() is hoja_interna


def test_f5_llama_reiniciar_del_panel_activo_si_lo_tiene(qtbot, conn):
    """F5 ("Refrescar") es el nuevo nombre de tecla del viejo F3
    ("Reiniciar solapa") — el método sigue siendo el mismo."""
    llamadas = []

    class _PanelConReset(QWidget):
        def reiniciar(self):
            llamadas.append(True)

    panel = _PanelConReset()
    secciones = [Seccion("Con reset", lambda c: panel, categoria="X")]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    ventana._navegacion.setCurrentRow(1)  # "Con reset" — nada queda seleccionado al abrir

    ventana._reiniciar_solapa_activa()

    assert llamadas == [True]


def test_f5_llama_reiniciar_del_panel_activo_en_pantalla_compuesta_con_solapas(qtbot, conn):
    """Bug real reportado por la clienta ("no logro trasmitirte lo que
    busco con F5"): TODAS las pantallas compuestas del sistema (Reservas,
    Grilla y mensajería, Llaves y otros conceptos, etc.) son un `QWidget`
    con TÍTULO que contiene un `QTabWidget` propio como atributo
    (`self.pestanas`) — nunca son, ellas mismas, un `QTabWidget`. El
    `_PanelConReset` sintético de `test_f5_llama_reiniciar_del_panel_
    activo_si_lo_tiene` no reproducía ese caso real (es un panel liso,
    sin solapas propias): con la versión vieja de `_panel_mas_interno`
    (que solo bajaba un nivel si el widget de la Seccion YA era un
    `QTabWidget`), F5 nunca llegaba al panel de la solapa activa en
    ninguna pantalla compuesta real — se quedaba en el `QWidget`
    envolvente, que no tiene su propio `reiniciar()`, así que no hacía
    nada en absoluto. Reproduce la forma real (envoltorio + `pestanas` +
    dos paneles con su propio `reiniciar()`) y confirma que F5 llama al
    de la solapa ACTIVA (la segunda, no la primera)."""
    llamadas = []

    class _PanelUno(QWidget):
        def reiniciar(self):
            llamadas.append("uno")

    class _PanelDos(QWidget):
        def reiniciar(self):
            llamadas.append("dos")

    class _PantallaCompuesta(QWidget):
        def __init__(self):
            super().__init__()
            layout = QVBoxLayout(self)
            titulo = QLabel("Compuesta")
            layout.addWidget(titulo)
            self.pestanas = QTabWidget()
            self.pestanas.addTab(_PanelUno(), "Uno")
            self.pestanas.addTab(_PanelDos(), "Dos")
            layout.addWidget(self.pestanas)

    pantalla = _PantallaCompuesta()
    secciones = [Seccion("Compuesta", lambda c: pantalla, categoria="X")]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    ventana._navegacion.setCurrentRow(1)
    pantalla.pestanas.setCurrentIndex(1)  # el operador está parado en "Dos"

    ventana._reiniciar_solapa_activa()

    assert llamadas == ["dos"]


def test_f5_sin_metodo_reiniciar_no_rompe(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())  # QWidget liso, sin reiniciar()
    qtbot.addWidget(ventana)
    ventana._reiniciar_solapa_activa()  # no debe lanzar


def test_atajo_reiniciar_quedo_en_f5_no_en_f3(qtbot, conn):
    """La tecla F3 queda libre para el nuevo atajo "Regulares" — el de
    "Refrescar" (antes en F3) se corrió a F5."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana._atajo_reiniciar.key() == Qt.Key.Key_F5


def test_ir_a_solapa_selecciona_la_seccion_y_la_solapa_por_texto(qtbot, conn):
    """F3-F12 (salvo F5): además de saltar a la Seccion (`ir_a_seccion`),
    se tienen que parar en la solapa puntual pedida por la clienta."""
    from PySide6.QtWidgets import QTabWidget

    panel_uno = QWidget()
    panel_dos = QWidget()
    compuesta = QWidget()
    pestanas = QTabWidget(compuesta)
    pestanas.addTab(panel_uno, "Solapa uno")
    pestanas.addTab(panel_dos, "Solapa dos")

    secciones = [Seccion("Compuesta", lambda c: compuesta, categoria="X")]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)

    widget = ventana.ir_a_solapa("Compuesta", "Solapa dos")

    assert widget is panel_dos
    assert ventana._navegacion.currentItem().text() == "Compuesta"
    assert pestanas.currentWidget() is panel_dos


def test_ir_a_solapa_sin_solapas_propias_no_rompe(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())  # "Dos" es un QWidget liso
    qtbot.addWidget(ventana)

    widget = ventana.ir_a_solapa("Dos", "Lo que sea")

    assert isinstance(widget, QWidget)
    assert ventana._navegacion.currentItem().text() == "Dos"


def test_ir_a_solapa_seccion_inexistente_devuelve_none(qtbot, conn):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    assert ventana.ir_a_solapa("No existe", "Lo que sea") is None


def test_categoria_de_nombre_largo_no_dispara_scroll_horizontal_del_menu(qtbot, conn):
    """Bug real reportado por la clienta: el nombre del espacio (la
    categoría del segundo grupo de secciones, personalizable en
    Configuración general) en mayúscula y negrita podía superar el
    ancho fijo del menú lateral (240px, con 14px de padding a cada lado
    de QListWidget#navegacion en estilos.py), disparando la barra de
    scroll horizontal nativa de QListWidget. Confirmado midiendo con
    QFontMetrics: "ESPACIO RAMOS CONSULTORIOS" a 13px negrita (el
    tamaño que tenían antes las categorías) da 214px, por encima de los
    212px disponibles. Arreglo con dos capas: la categoría pasa a 11px
    (181px, con margen de sobra) y, defensivo, `_navegacion` fija su
    política de scroll horizontal en "siempre apagada" (un nombre
    todavía más largo se recorta contra el borde en vez de mostrar una
    barra nueva)."""
    secciones = [
        Seccion("Reservas", lambda c: QWidget(), categoria="ESPACIO RAMOS CONSULTORIOS"),
        Seccion("Pagos", lambda c: QWidget(), categoria="ESPACIO RAMOS CONSULTORIOS"),
    ]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    ventana.setStyleSheet(hoja_estilos(modo_oscuro=False))
    ventana.show()
    qtbot.waitExposed(ventana)
    assert ventana._navegacion.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert ventana._navegacion.horizontalScrollBar().maximum() == 0


class _EventoCierre(QCloseEvent):
    """Simula un `QCloseEvent` espontáneo (click real en la cruz) o no
    (`widget.close()` desde código, como el `qtbot.addWidget` de todos
    los tests de este módulo), para poder probar `closeEvent` sin
    depender de un evento real del sistema de ventanas."""

    def __init__(self, espontaneo: bool):
        super().__init__()
        self._espontaneo = espontaneo

    def spontaneous(self) -> bool:
        return self._espontaneo


def test_cerrar_programaticamente_no_pide_confirmacion(qtbot, conn, monkeypatch):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    llamadas = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: llamadas.append(1))
    evento = _EventoCierre(espontaneo=False)
    ventana.closeEvent(evento)
    assert evento.isAccepted()
    assert llamadas == []


def test_cerrar_con_la_cruz_pide_confirmacion_y_confirma_cierra(qtbot, conn, monkeypatch):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    monkeypatch.setattr(main_window_modulo, "preguntar_si_no", lambda *a, **k: True)
    evento = _EventoCierre(espontaneo=True)
    ventana.closeEvent(evento)
    assert evento.isAccepted()


def test_cerrar_con_la_cruz_y_cancelar_no_cierra(qtbot, conn, monkeypatch):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    monkeypatch.setattr(main_window_modulo, "preguntar_si_no", lambda *a, **k: False)
    evento = _EventoCierre(espontaneo=True)
    ventana.closeEvent(evento)
    assert not evento.isAccepted()


def test_cerrar_con_la_cruz_usa_botones_en_espanol_no_yes_no(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: los botones del cartel de salida
    tienen que decir "Sí"/"No", no "Yes"/"No" como mostraba `QMessageBox.
    question` sin traducción instalada."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    llamadas = []
    monkeypatch.setattr(
        main_window_modulo, "preguntar_si_no",
        lambda *a, default_si=True, **k: llamadas.append((a, default_si)) or False,
    )
    evento = _EventoCierre(espontaneo=True)
    ventana.closeEvent(evento)
    assert len(llamadas) == 1
    args, default_si = llamadas[0]
    assert args[2] == "¿Seguro que querés salir del sistema?"
    assert default_si is False


def _espiar_reafirmado(ventana, monkeypatch, *, maximizada: bool):
    """Mockea `isMaximized`/`showNormal`/`showMaximized` de la instancia
    para poder contar cuántas veces se llama cada una sin depender de un
    maximizado real (no disponible con Qt offscreen)."""
    llamadas = []
    monkeypatch.setattr(ventana, "isMaximized", lambda: maximizada)
    monkeypatch.setattr(ventana, "showNormal", lambda: llamadas.append("normal"))
    monkeypatch.setattr(ventana, "showMaximized", lambda: llamadas.append("maximizar"))
    return llamadas


def test_entrar_a_la_primera_solapa_reafirma_el_maximizado_dos_veces(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: una variable que identifique que
    recién se ingresó al sistema, consultada al entrar a la primera
    solapa real, dispara el reafirmado de maximizado DOS veces (restaurar
    y volver a maximizar, dos veces seguidas)."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    llamadas = _espiar_reafirmado(ventana, monkeypatch, maximizada=True)

    ventana._navegacion.setCurrentRow(1)  # "Uno" — primera solapa real
    qtbot.wait(50)  # deja correr los QTimer.singleShot(0, ...) encadenados

    assert llamadas == ["normal", "maximizar", "normal", "maximizar"]


def test_recien_ingresado_solo_dispara_una_vez(qtbot, conn, monkeypatch):
    """Pasado el primer cambio de solapa, la variable ya se apagó — no se
    vuelve a tocar mientras el sistema siga abierto, aunque se siga
    navegando entre solapas."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    llamadas = _espiar_reafirmado(ventana, monkeypatch, maximizada=True)

    ventana._navegacion.setCurrentRow(1)  # "Uno"
    qtbot.wait(50)
    ventana._navegacion.setCurrentRow(2)  # "Dos"
    qtbot.wait(50)

    assert llamadas == ["normal", "maximizar", "normal", "maximizar"]


def test_reafirmar_maximizado_no_hace_nada_si_no_esta_maximizada(qtbot, conn, monkeypatch):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    llamadas = _espiar_reafirmado(ventana, monkeypatch, maximizada=False)

    ventana._navegacion.setCurrentRow(1)
    qtbot.wait(50)

    assert llamadas == []
    assert ventana._recien_ingresado is False  # se consume igual, esté o no maximizada


def test_f5_tambien_reafirma_el_maximizado_dos_veces(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta (vuelve sobre una decisión de una
    ronda anterior, que lo había sacado de F5): "al presionar F5 en todas
    las pantallas, aparte de sus comportamientos propios, me haga el
    efecto de presionar maximizar dos veces" — ahora en TODA pantalla,
    no solo al entrar al sistema."""
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    ventana._recien_ingresado = False  # ya se consumió, como en una sesión avanzada
    llamadas = _espiar_reafirmado(ventana, monkeypatch, maximizada=True)

    ventana._reiniciar_solapa_activa()
    qtbot.wait(50)

    assert llamadas == ["normal", "maximizar", "normal", "maximizar"]


def test_f5_no_reafirma_el_maximizado_si_la_ventana_no_esta_maximizada(qtbot, conn, monkeypatch):
    ventana = VentanaPrincipal(conn, _secciones())
    qtbot.addWidget(ventana)
    ventana._recien_ingresado = False
    llamadas = _espiar_reafirmado(ventana, monkeypatch, maximizada=False)

    ventana._reiniciar_solapa_activa()
    qtbot.wait(50)

    assert llamadas == []


def test_f5_reafirma_el_maximizado_ademas_del_reiniciar_propio_del_panel(qtbot, conn, monkeypatch):
    """El reafirmado se suma al comportamiento propio de cada pantalla
    (`reiniciar()`), no lo reemplaza — mismo caso que `test_f5_llama_
    reiniciar_del_panel_activo_si_lo_tiene`, confirmando que los dos
    efectos de F5 conviven."""
    llamadas_panel = []

    class _PanelConReset(QWidget):
        def reiniciar(self):
            llamadas_panel.append(True)

    panel = _PanelConReset()
    secciones = [Seccion("Con reset", lambda c: panel, categoria="X")]
    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)
    ventana._navegacion.setCurrentRow(1)  # "Con reset"
    ventana._recien_ingresado = False
    llamadas_maximizado = _espiar_reafirmado(ventana, monkeypatch, maximizada=True)

    ventana._reiniciar_solapa_activa()
    qtbot.wait(50)

    assert llamadas_panel == [True]
    assert llamadas_maximizado == ["normal", "maximizar", "normal", "maximizar"]


def test_ventana_principal_oculta_las_solapas_marcadas_inactivas(qtbot, conn):
    """Integración completa: una solapa marcada inactiva en "Secciones
    activas" (`SolapaActiva`) no tiene que aparecer en el `QTabWidget`
    real de su Seccion al construir `VentanaPrincipal` — mismo alcance
    que una Seccion entera oculta (ningún atajo F-key la vuelve a
    encontrar)."""
    from app.negocio.secciones_activas import asegurar_solapas_activas, establecer_solapa_activa

    class _PantallaConSolapas(QWidget):
        def __init__(self, conn):
            super().__init__()
            self.pestanas = QTabWidget()
            self.pestanas.addTab(QWidget(), "Uno")
            self.pestanas.addTab(QWidget(), "Dos")
            layout = QVBoxLayout(self)
            layout.addWidget(self.pestanas)

    asegurar_solapas_activas(conn, "Con solapas", "X", ["Uno", "Dos"])
    establecer_solapa_activa(conn, "Con solapas", "X", "Dos", False)
    secciones = [Seccion("Con solapas", _PantallaConSolapas, categoria="X")]

    ventana = VentanaPrincipal(conn, secciones)
    qtbot.addWidget(ventana)

    widget = ventana._pila.widget(1)
    textos = [widget.pestanas.tabText(i) for i in range(widget.pestanas.count())]
    assert textos == ["Uno"]
