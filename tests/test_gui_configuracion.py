import pytest
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QDateEdit,
    QDialog,
    QFileDialog,
    QLabel,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QTabWidget,
)

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.estilos import hoja_estilos
from app.gui.main_window import Seccion, VentanaPrincipal
from app.gui.pantallas.configuracion import (
    _CAMPOS_BOOLEANOS,
    _CAMPOS_ESPECIALES,
    _CAMPOS_FECHA,
    _CAMPOS_NUMERICOS,
    _CAMPOS_TEXTO,
    _GRUPOS_ESPACIO,
    _GRUPOS_SISTEMA,
    _CampoRuta,
    _PanelSonidoEvento,
    ConfiguracionGeneral,
)
from app.negocio.secciones_activas import secciones_inactivas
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


def _indice_de_solapa(pantalla, titulo: str) -> int:
    for i in range(pantalla.pestanas.count()):
        if pantalla.pestanas.tabText(i) == titulo:
            return i
    raise AssertionError(f"No se encontró la solapa {titulo!r}")


def _panel_de_grupo(pantalla, titulo: str):
    return pantalla._paneles[_indice_de_solapa(pantalla, titulo)]


def test_carga_valores_existentes(qtbot, conn):
    conn.execute(
        "UPDATE Configuracion SET FrecuenciaBackupDrive = 'Semanal', MinutosInactividadBloqueo = 15 "
        "WHERE IdConfiguracion = 1"
    )
    conn.commit()
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert pantalla._entradas["FrecuenciaBackupDrive"].text() == "Semanal"
    assert pantalla._entradas["MinutosInactividadBloqueo"].value() == 15


def test_guardar_persiste_texto_y_numero(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["FrecuenciaBackupDrive"].setText("Mensual")
    pantalla._entradas["MinutosInactividadBloqueo"].setValue(45)
    pantalla._guardar()

    fila = conn.execute("SELECT * FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["FrecuenciaBackupDrive"] == "Mensual"
    assert fila["MinutosInactividadBloqueo"] == 45


def test_guardar_persiste_booleano(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["ModoFechaFicticia"].setChecked(True)
    pantalla._guardar()
    fila = conn.execute("SELECT ModoFechaFicticia FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["ModoFechaFicticia"] == 1


def test_guardar_persiste_decimales(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["CantidadDecimales"].setValue(0)
    pantalla._guardar()

    fila = conn.execute("SELECT CantidadDecimales FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["CantidadDecimales"] == 0.0


def test_guardar_persiste_modo_oscuro(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["ModoOscuro"].setChecked(True)
    pantalla._guardar()
    fila = conn.execute("SELECT ModoOscuro FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["ModoOscuro"] == 1


def test_guardar_modo_oscuro_aplica_el_tema_sin_reiniciar(qtbot, conn):
    """Al guardar desde la pantalla embebida en la ventana principal, el
    cambio se ve enseguida (mismo criterio que la barra de fecha
    ficticia) — no hace falta cambiar de sección para que se note."""
    ventana = VentanaPrincipal(conn, [Seccion("Configuración", lambda c: ConfiguracionGeneral(c), categoria="Principal")])
    qtbot.addWidget(ventana)
    assert ventana.styleSheet() == hoja_estilos(False)

    pantalla = ventana._pila.widget(1)  # 0 es `_pantalla_inicial`
    pantalla._entradas["ModoOscuro"].setChecked(True)
    pantalla._guardar()

    assert ventana.styleSheet() == hoja_estilos(True)


def test_cantidad_decimales_es_un_spinbox_entero(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert isinstance(pantalla._entradas["CantidadDecimales"], QSpinBox)


def test_fecha_ficticia_es_un_selector_de_calendario(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    campo = pantalla._entradas["FechaFicticia"]
    assert isinstance(campo, QDateEdit)
    assert campo.calendarPopup()


def test_fecha_ficticia_null_en_la_base_carga_la_fecha_de_hoy(qtbot, conn):
    conn.execute("UPDATE Configuracion SET FechaFicticia = NULL WHERE IdConfiguracion = 1")
    conn.commit()
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert pantalla._entradas["FechaFicticia"].date() == QDate.currentDate()


def test_guardar_con_fecha_ficticia_persiste_en_formato_iso(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["FechaFicticia"].setDate(QDate(2026, 9, 15))
    pantalla._guardar()
    fila = conn.execute("SELECT FechaFicticia FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["FechaFicticia"] == "2026-09-15"


def _campo_ruta_de(pantalla: ConfiguracionGeneral, nombre: str) -> _CampoRuta:
    entrada = pantalla._entradas[nombre]
    return next(w for w in pantalla.findChildren(_CampoRuta) if w.campo is entrada)


def test_carpeta_base_archivos_tiene_boton_elegir_que_abre_selector_de_carpeta(qtbot, conn, monkeypatch, tmp_path):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path)))
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)

    _campo_ruta_de(pantalla, "CarpetaBaseArchivos").boton.click()

    assert pantalla._entradas["CarpetaBaseArchivos"].text() == str(tmp_path)


def _panel_sonido_de(pantalla: ConfiguracionGeneral, nombre: str) -> _PanelSonidoEvento:
    return next(w for w in pantalla.findChildren(_PanelSonidoEvento) if w.columna == nombre)


def test_agregar_sonido_lo_sube_a_la_carpeta_del_evento(qtbot, conn, monkeypatch, tmp_path):
    """Pedido explícito de la clienta: "se pueden poner varios sonidos
    por evento, como para que al azar el sistema seleccione uno de los
    elegidos" — reemplaza el mecanismo viejo de un único archivo
    elegido con "Elegir" por una lista de sonidos ya subidos a la
    carpeta de ese evento, con botones Agregar/Eliminar."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path / "base"))
    archivo = tmp_path / "error.wav"
    archivo.write_bytes(b"")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(archivo), "")))
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)

    panel = _panel_sonido_de(pantalla, "SonidoError")
    assert panel.lista.count() == 0

    panel.boton_agregar.click()

    assert panel.lista.count() == 1
    assert panel.lista.item(0).text() == "error.wav"
    assert archivo.exists()  # se copia, no se mueve


def test_eliminar_sonido_seleccionado_lo_borra_de_la_carpeta(qtbot, conn, tmp_path):
    from app.negocio.archivos_generados import subir_sonido_evento

    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path / "base"))
    origen = tmp_path / "error.wav"
    origen.write_bytes(b"")
    subir_sonido_evento(conn, "SonidoError", origen)

    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    panel = _panel_sonido_de(pantalla, "SonidoError")
    assert panel.lista.count() == 1
    assert not panel.boton_eliminar.isEnabled()

    panel.lista.setCurrentRow(0)
    assert panel.boton_eliminar.isEnabled()
    panel.boton_eliminar.click()

    assert panel.lista.count() == 0


def test_los_cuatro_tipos_de_sonido_quedan_en_carpetas_separadas(qtbot, conn, monkeypatch, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path / "base"))
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)

    for nombre, nombre_archivo in (
        ("SonidoExito", "exito.wav"), ("SonidoError", "error.wav"),
        ("SonidoAdvertencia", "advertencia.wav"), ("SonidoConfirmacion", "confirmacion.wav"),
    ):
        archivo = tmp_path / nombre_archivo
        archivo.write_bytes(b"")
        monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, _r=archivo, **k: (str(_r), "")))
        panel = _panel_sonido_de(pantalla, nombre)
        panel.boton_agregar.click()
        assert panel.lista.count() == 1
        assert panel.lista.item(0).text() == nombre_archivo


def test_guardar_persiste_el_check_de_mantener_sonido_por_defecto(qtbot, conn):
    """Pedido explícito de la clienta ("Sonido de sistema"): un check por
    tipo para elegir si, además del sonido propio, se mantiene también
    el sonido por defecto — mismo mecanismo genérico de `_CAMPOS_
    BOOLEANOS`, sin lógica propia de esta pantalla."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["SonidoExitoMantenerDefault"].setChecked(True)
    pantalla._guardar()

    fila = conn.execute(
        "SELECT SonidoExitoMantenerDefault, SonidoErrorMantenerDefault FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    assert fila["SonidoExitoMantenerDefault"] == 1
    assert fila["SonidoErrorMantenerDefault"] == 0


def test_guardar_no_toca_la_columna_vieja_de_sonido_unico(qtbot, conn):
    """Los cuatro "Sonido{Tipo}" dejaron de ser campos editables del
    formulario (pasaron a la lista de `_PanelSonidoEvento`, ver arriba)
    — `_guardar()` ya no los toca para nada, así que un valor viejo ya
    configurado (antes de esta ronda, mecanismo de respaldo para quien
    nunca usó la carpeta nueva — ver `app.gui.widgets.sonidos.
    _override_configurado`) sobrevive intacto."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, SonidoError="/algo/viejo.wav")
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._guardar()

    fila = conn.execute("SELECT SonidoError FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["SonidoError"] == "/algo/viejo.wav"


# --------------------------------------------------------- formato solapa


def test_titulo_de_pantalla_es_jerarquia_1(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    titulo = pantalla.findChild(QLabel, "tituloPantalla")
    assert titulo is not None
    assert titulo.text() == "CONFIGURACIÓN GENERAL"


def test_tiene_formato_solapa_con_las_seis_pestanas(qtbot, conn):
    """Reestructuración de formularios (ver CLAUDE.md): "Configuración
    general" se recortó a lo que es de alcance general del sistema
    (`_GRUPOS_SISTEMA`) — el resto (Grilla y ocupación/Bloques rígidos/
    Valores y liquidación/Porcentajes de días especiales, más la propia
    solapa "Configuración" del espacio) se mudó a "Vista rápida y
    configuración" (Espacio Ramos Consultorios, ver `test_gui_vista_
    rapida_espacio.py`). Ninguna de las cinco solapas de `_GRUPOS_
    SISTEMA` tiene una tabla dinámica propia (Bloques rígidos/
    Porcentajes), así que no hay ninguna intercalada entre ellas —
    "Secciones activas" (pedido explícito de la clienta) se suma al
    final, sexta y última."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    solapas = pantalla.findChild(QTabWidget)
    assert solapas is not None
    titulos_esperados = [titulo for titulo, _campos in _GRUPOS_SISTEMA] + ["Secciones activas"]
    assert [solapas.tabText(i) for i in range(solapas.count())] == titulos_esperados
    assert len(pantalla.findChildren(type(pantalla._paneles[0]), "panelSolapa")) == len(_GRUPOS_SISTEMA)


def test_todos_los_campos_estan_agrupados_una_sola_vez_entre_las_dos_pantallas(qtbot, conn):
    """Ningún campo se pierde ni queda duplicado al pasar del formulario
    plano a los grupos temáticos — incluye los "campos especiales" (ej.
    Contraseña maestra), que no se guardan como el resto pero también
    tienen que aparecer agrupados una sola vez. `_GRUPOS_SISTEMA` y
    `_GRUPOS_ESPACIO` manejan subconjuntos DISJUNTOS de la misma fila de
    `Configuracion` (ver docstring de `construir_grupos_campos`) — la
    invariante de "una sola vez" se cumple entre las dos juntas, no en
    cada una por separado."""
    todos = {
        nombre
        for nombre, _ in _CAMPOS_TEXTO + _CAMPOS_NUMERICOS + _CAMPOS_BOOLEANOS + _CAMPOS_FECHA + _CAMPOS_ESPECIALES
    }
    agrupados: list[str] = [
        nombre for _titulo, campos in (_GRUPOS_SISTEMA + _GRUPOS_ESPACIO) for nombre in campos
    ]
    assert sorted(agrupados) == sorted(todos)
    assert len(agrupados) == len(set(agrupados))


def test_contenido_de_cada_solapa_tambien_tiene_panelsolapa(qtbot, conn):
    """Bug real reportado por la clienta: "el fondo de las solapas
    seleccionadas tiene que ser claro... del mismo color de fondo tiene
    que quedar" — el `objectName="panelSolapa"` del `_PanelCampos` de
    más afuera no le llegaba al contenido real porque el `QScrollArea`
    interno pinta su propio fondo (blanco/gris default de Qt) encima,
    mismo diagnóstico que "Panel izquierdo gris" (ver CLAUDE.md). El
    widget `contenido` que vive adentro del scroll también necesita el
    objectName — reusado por "Configuración general" y "Vista rápida y
    configuración", un solo fix cubre las dos pantallas."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla._paneles[0]
    scroll = panel.findChild(QScrollArea)
    assert scroll is not None
    assert scroll.widget().objectName() == "panelSolapa"


def test_cada_solapa_carga_todos_sus_campos(qtbot, conn):
    """Los campos "ruta" suman un control más a la cadena de foco (el
    botón "Elegir"), así que la comprobación es "está en algún lado de
    `orden`", no una correspondencia 1 a 1 por posición. Los "campos
    especiales" (ej. Contraseña maestra) no están en `_entradas` —
    alcanza con que su botón esté en `orden`."""
    nombres_especiales = {nombre for nombre, _ in _CAMPOS_ESPECIALES}
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    for titulo, nombres in _GRUPOS_SISTEMA:
        panel = _panel_de_grupo(pantalla, titulo)
        for nombre in nombres:
            if nombre in nombres_especiales:
                continue
            assert pantalla._entradas[nombre] in panel.orden


def test_foco_inicial_queda_en_el_primer_campo_de_la_primera_solapa(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    primer_campo = pantalla._paneles[0].orden[0]
    qtbot.waitUntil(lambda: primer_campo.hasFocus())


def test_cambiar_de_solapa_enfoca_el_primer_campo_de_la_nueva(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    pantalla.pestanas.setCurrentIndex(1)
    primer_campo_grupo = pantalla._paneles[1].orden[0]
    qtbot.waitUntil(lambda: primer_campo_grupo.hasFocus())


def test_cadena_de_foco_de_una_solapa_termina_en_guardar_y_vuelve_al_principio(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    panel = pantalla._paneles[0]
    assert pantalla._foco._orden == panel.orden + [pantalla.boton_guardar]

    pantalla.boton_guardar.setFocus()
    qtbot.waitUntil(lambda: pantalla.boton_guardar.hasFocus())
    pantalla._foco._mover(pantalla.boton_guardar, retroceder=False, seleccionar_todo=False)
    qtbot.waitUntil(lambda: panel.orden[0].hasFocus())


def test_cadena_de_foco_se_reinstala_al_cambiar_de_solapa(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    indice = _indice_de_solapa(pantalla, "Seguridad")
    pantalla.pestanas.setCurrentIndex(indice)
    panel = pantalla._paneles[indice]
    assert pantalla._foco._orden == panel.orden + [pantalla.boton_guardar]


# --------------------------------------------------------------- Seguridad


def test_minutos_inactividad_persiste(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["MinutosInactividadBloqueo"].setValue(30)
    pantalla._guardar()
    fila = conn.execute("SELECT MinutosInactividadBloqueo FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert fila["MinutosInactividadBloqueo"] == 30


def test_contrasena_maestra_no_tiene_campo_de_texto_en_entradas(qtbot, conn):
    """No debe poder leerse/editarse como un campo de texto común — solo
    se cambia a través de su propio diálogo."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    assert "ContrasenaMaestra" not in pantalla._entradas


def test_contrasena_maestra_primera_vez_no_pide_la_anterior_y_persiste(qtbot, conn, monkeypatch):
    from app.gui.pantallas.configuracion import _DialogoContrasenaMaestra
    from app.negocio.seguridad import verificar_contrasena_maestra

    def _fake_exec(self):
        assert not hasattr(self, "campo_actual")  # todavía no hay ninguna, no debería pedirla
        self.campo_nueva.setText("maestra123")
        self.campo_confirmar.setText("maestra123")
        self._validar_y_aceptar()
        return self.result()

    monkeypatch.setattr(_DialogoContrasenaMaestra, "exec", _fake_exec)

    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    panel_seguridad = _panel_de_grupo(pantalla, "Seguridad")
    boton = next(w for w in panel_seguridad.orden if w.text() == "Establecer/cambiar contraseña maestra")
    boton.click()

    assert verificar_contrasena_maestra(conn, "maestra123") is True


def test_contrasena_maestra_ya_establecida_exige_la_anterior(qtbot, conn, monkeypatch):
    from app.gui.pantallas.configuracion import _DialogoContrasenaMaestra
    from app.negocio.seguridad import establecer_contrasena_maestra, verificar_contrasena_maestra

    establecer_contrasena_maestra(conn, "maestra123")

    def _fake_exec_incorrecta(self):
        assert hasattr(self, "campo_actual")
        self.campo_actual.setText("incorrecta")
        self.campo_nueva.setText("nueva456")
        self.campo_confirmar.setText("nueva456")
        self._validar_y_aceptar()
        return self.result()

    monkeypatch.setattr(_DialogoContrasenaMaestra, "exec", _fake_exec_incorrecta)
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    panel_seguridad = _panel_de_grupo(pantalla, "Seguridad")
    boton = next(w for w in panel_seguridad.orden if w.text() == "Establecer/cambiar contraseña maestra")
    boton.click()

    assert verificar_contrasena_maestra(conn, "maestra123") is True  # no cambió

    def _fake_exec_correcta(self):
        self.campo_actual.setText("maestra123")
        self.campo_nueva.setText("nueva456")
        self.campo_confirmar.setText("nueva456")
        self._validar_y_aceptar()
        return self.result()

    monkeypatch.setattr(_DialogoContrasenaMaestra, "exec", _fake_exec_correcta)
    boton.click()

    assert verificar_contrasena_maestra(conn, "nueva456") is True


def test_contrasena_maestra_cancelar_no_cambia_nada(qtbot, conn, monkeypatch):
    from app.gui.pantallas.configuracion import _DialogoContrasenaMaestra
    from app.negocio.seguridad import verificar_contrasena_maestra

    monkeypatch.setattr(_DialogoContrasenaMaestra, "exec", lambda self: QDialog.DialogCode.Rejected)

    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    panel_seguridad = _panel_de_grupo(pantalla, "Seguridad")
    boton = next(w for w in panel_seguridad.orden if w.text() == "Establecer/cambiar contraseña maestra")
    boton.click()

    assert verificar_contrasena_maestra(conn, "cualquiera") is False


def test_dialogo_contrasena_maestra_rechaza_vacia_y_no_coincidente(qtbot, conn):
    from app.gui.pantallas.configuracion import _DialogoContrasenaMaestra
    from app.negocio.seguridad import verificar_contrasena_maestra

    dialogo = _DialogoContrasenaMaestra(conn)
    qtbot.addWidget(dialogo)
    dialogo.campo_nueva.setText("")
    dialogo.campo_confirmar.setText("")
    dialogo._validar_y_aceptar()
    assert dialogo.result() != QDialog.DialogCode.Accepted

    dialogo.campo_nueva.setText("clave1")
    dialogo.campo_confirmar.setText("clave2")
    dialogo._validar_y_aceptar()
    assert dialogo.result() != QDialog.DialogCode.Accepted

    dialogo.campo_nueva.setText("clave1")
    dialogo.campo_confirmar.setText("clave1")
    dialogo._validar_y_aceptar()
    assert dialogo.result() == QDialog.DialogCode.Accepted
    assert verificar_contrasena_maestra(conn, "clave1") is True


def test_spin_moneda_selecciona_todo_el_texto_al_recibir_foco(qtbot):
    """Pedido de la clienta ("en todos los cuadros de texto similares
    del sistema"): mismo mecanismo que `_SpinMonto` de Pagos."""
    from app.gui.pantallas.configuracion import _SpinMoneda

    spin = _SpinMoneda()
    spin.setMaximum(1_000_000)
    spin.setValue(999.5)
    qtbot.addWidget(spin)
    spin.show()
    qtbot.waitExposed(spin)
    spin.setFocus()
    qtbot.waitUntil(lambda: spin.hasFocus())
    qtbot.wait(10)
    assert spin.lineEdit().selectedText() == spin.lineEdit().text()
    assert spin.lineEdit().selectedText() != ""


def test_reiniciar_descarta_cambios_sin_guardar(qtbot, conn):
    """Punto 1.4 (SistemaDF v0.11.2026.10): al volver a entrar a la
    pantalla (o F3) se descarta cualquier campo tocado sin guardar,
    volviendo a leer los valores reales de `Configuracion`."""
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["FrecuenciaBackupDrive"].setText("Un cambio sin guardar")

    pantalla.reiniciar()

    fila = conn.execute("SELECT FrecuenciaBackupDrive FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    assert pantalla._entradas["FrecuenciaBackupDrive"].text() == (fila["FrecuenciaBackupDrive"] or "")
    assert pantalla._entradas["FrecuenciaBackupDrive"].text() != "Un cambio sin guardar"


def test_mostrar_la_pantalla_dispara_reiniciar(qtbot, conn):
    pantalla = ConfiguracionGeneral(conn)
    qtbot.addWidget(pantalla)
    pantalla._entradas["FrecuenciaBackupDrive"].setText("Un cambio sin guardar")

    pantalla.show()
    qtbot.waitExposed(pantalla)

    assert pantalla._entradas["FrecuenciaBackupDrive"].text() != "Un cambio sin guardar"


# --------------------------------------------------------- Secciones activas


def _secciones_de_prueba():
    from app.gui.main_window import Seccion

    return [
        Seccion("Configuración general", lambda c: None, categoria="Parámetros del sistema"),
        Seccion("Backup y avance de mes", lambda c: None, categoria="Parámetros del sistema"),
        Seccion("Vista rápida y configuración", lambda c: None, categoria="SISTEMA DF"),
        Seccion("Vista rápida y configuración", lambda c: None, categoria="Módulo personal y familiar"),
    ]


def _items_seccion(panel):
    """Los 4 ítems de primer nivel del árbol (uno por Seccion) — mismo
    criterio que antes tenía `panel.orden` cuando era una lista de
    checkboxes, ahora con la API de `QTreeWidgetItem`."""
    arbol = panel.arbol
    return [arbol.topLevelItem(i) for i in range(arbol.topLevelItemCount())]


def _item_por_texto(panel, texto_parcial):
    return next(item for item in _items_seccion(panel) if texto_parcial in item.text(0))


def test_arranca_con_un_check_por_seccion_todos_tildados(qtbot, conn):
    """Pedido explícito de la clienta: "en la misma [solapa] que estén
    enumeradas las secciones del sistema con un check en cada una por
    defecto activado"."""
    pantalla = ConfiguracionGeneral(conn, _secciones_de_prueba())
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_secciones_activas
    items = _items_seccion(panel)
    assert len(items) == 4
    assert all(item.checkState(0) == Qt.CheckState.Checked for item in items)


def test_desactivar_un_check_lo_persiste_sin_pasar_por_guardar(qtbot, conn):
    """Pedido explícito de la clienta: "si lo desactivo en alguna sección
    esa sección no se muestra mas en el sistema" — actúa directo, sin
    "Guardar" de por medio (mismo criterio que Contraseña maestra/
    Sonidos de alerta)."""
    pantalla = ConfiguracionGeneral(conn, _secciones_de_prueba())
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_secciones_activas
    item_backup = _item_por_texto(panel, "Backup y avance de mes")

    item_backup.setCheckState(0, Qt.CheckState.Unchecked)

    assert secciones_inactivas(conn) == {("Backup y avance de mes", "Parámetros del sistema")}


def test_nombres_repetidos_en_distinta_categoria_tienen_un_check_cada_uno(qtbot, conn):
    """"Vista rápida y configuración" existe una vez por categoría — cada
    una tiene su propio check, independiente del otro."""
    pantalla = ConfiguracionGeneral(conn, _secciones_de_prueba())
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_secciones_activas
    items_vista_rapida = [item for item in _items_seccion(panel) if "Vista rápida y configuración" in item.text(0)]
    assert len(items_vista_rapida) == 2
    assert items_vista_rapida[0].text(0) != items_vista_rapida[1].text(0)  # la categoría los distingue

    items_vista_rapida[0].setCheckState(0, Qt.CheckState.Unchecked)

    assert len(secciones_inactivas(conn)) == 1
    assert items_vista_rapida[1].checkState(0) == Qt.CheckState.Checked


def test_configuracion_general_no_se_puede_desactivar(qtbot, conn):
    """Decisión propia (no pedida explícitamente): sin esto, desactivar
    "Configuración general" por error dejaría sin forma de volver a
    activar ninguna Seccion — ver `NOMBRE_SECCION_PROTEGIDA`."""
    pantalla = ConfiguracionGeneral(conn, _secciones_de_prueba())
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_secciones_activas
    item_propio = _item_por_texto(panel, "Configuración general")

    assert item_propio.checkState(0) == Qt.CheckState.Checked
    assert not (item_propio.flags() & Qt.ItemFlag.ItemIsEnabled)


def test_mantiene_el_check_de_una_seccion_ya_desactivada_antes(qtbot, conn):
    pantalla_1 = ConfiguracionGeneral(conn, _secciones_de_prueba())
    qtbot.addWidget(pantalla_1)
    panel_1 = pantalla_1.panel_secciones_activas
    _item_por_texto(panel_1, "Backup y avance de mes").setCheckState(0, Qt.CheckState.Unchecked)

    pantalla_2 = ConfiguracionGeneral(conn, _secciones_de_prueba())
    qtbot.addWidget(pantalla_2)
    panel_2 = pantalla_2.panel_secciones_activas
    item_backup_2 = _item_por_texto(panel_2, "Backup y avance de mes")

    assert item_backup_2.checkState(0) == Qt.CheckState.Unchecked


def test_construir_secciones_filtra_las_inactivas(conn):
    """Integración completa con `gui_main.construir_secciones`: una
    Seccion desactivada acá no tiene que aparecer en el menú real."""
    from gui_main import construir_secciones

    secciones_antes = construir_secciones(conn=conn)
    nombre_a_apagar, categoria_a_apagar = next(
        (s.nombre, s.categoria) for s in secciones_antes if s.nombre == "Backup y avance de mes"
    )

    pantalla = ConfiguracionGeneral(conn, secciones_antes)
    panel = pantalla.panel_secciones_activas
    _item_por_texto(panel, f"{categoria_a_apagar} — {nombre_a_apagar}").setCheckState(0, Qt.CheckState.Unchecked)

    secciones_despues = construir_secciones(conn=conn)
    assert "Backup y avance de mes" not in [s.nombre for s in secciones_despues]


def test_desplegar_seccion_lista_sus_solapas(qtbot, conn):
    """Pedido explícito de la clienta: "al pinchar en el nombre del
    formulario que despligue todas las solapas que hay en el formulario
    y que con un check que tiene cada una poder realizar esa acción"."""
    from app.gui.main_window import Seccion
    from app.gui.pantallas.panel_control import PantallaBackupYAvanceMes

    secciones = [
        Seccion("Configuración general", lambda c: None, categoria="Parámetros del sistema"),
        Seccion("Backup y avance de mes", PantallaBackupYAvanceMes, categoria="Parámetros del sistema"),
    ]
    pantalla = ConfiguracionGeneral(conn, secciones)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_secciones_activas
    item_backup = _item_por_texto(panel, "Backup y avance de mes")
    assert item_backup.childCount() == 1  # placeholder "Cargando..."

    panel.arbol.expandItem(item_backup)

    textos_solapas = [item_backup.child(i).text(0) for i in range(item_backup.childCount())]
    assert textos_solapas == ["Backup y avance de mes", "Importación datos desde Excel"]
    assert all(
        item_backup.child(i).checkState(0) == Qt.CheckState.Checked for i in range(item_backup.childCount())
    )


def test_desactivar_una_solapa_la_persiste_y_la_oculta_al_construir_la_pantalla(qtbot, conn):
    from app.gui.main_window import Seccion
    from app.gui.pantallas.panel_control import PantallaBackupYAvanceMes
    from app.negocio.secciones_activas import solapas_inactivas

    secciones = [
        Seccion("Configuración general", lambda c: None, categoria="Parámetros del sistema"),
        Seccion("Backup y avance de mes", PantallaBackupYAvanceMes, categoria="Parámetros del sistema"),
    ]
    pantalla = ConfiguracionGeneral(conn, secciones)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_secciones_activas
    item_backup = _item_por_texto(panel, "Backup y avance de mes")
    panel.arbol.expandItem(item_backup)
    item_solapa = next(
        item_backup.child(i) for i in range(item_backup.childCount())
        if item_backup.child(i).text(0) == "Importación datos desde Excel"
    )

    item_solapa.setCheckState(0, Qt.CheckState.Unchecked)

    assert solapas_inactivas(conn, "Backup y avance de mes", "Parámetros del sistema") == {
        "Importación datos desde Excel"
    }
    # Mismo momento/mecanismo real que `VentanaPrincipal.__init__`
    # (ver `_ocultar_solapas_inactivas`): recién construido el widget de
    # la Seccion, le saca las solapas marcadas inactivas.
    from PySide6.QtWidgets import QTabWidget

    from app.gui.main_window import _ocultar_solapas_inactivas

    widget = PantallaBackupYAvanceMes(conn)
    qtbot.addWidget(widget)
    _ocultar_solapas_inactivas(conn, widget, secciones[1])
    pestanas = widget.findChild(QTabWidget)
    textos = [pestanas.tabText(i) for i in range(pestanas.count())]
    assert "Importación datos desde Excel" not in textos
    assert textos == ["Backup y avance de mes"]


def test_solapa_secciones_activas_dentro_de_configuracion_general_no_se_puede_desactivar(qtbot, conn):
    """Mismo motivo que `NOMBRE_SECCION_PROTEGIDA`, aplicado a la solapa:
    sin esto, desactivar "Secciones activas" desde sí misma dejaría sin
    forma de volver a activarla."""
    from app.gui.main_window import Seccion

    secciones = [Seccion("Configuración general", ConfiguracionGeneral, categoria="Parámetros del sistema")]
    pantalla = ConfiguracionGeneral(conn, secciones)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_secciones_activas
    item_propio = _item_por_texto(panel, "Configuración general")
    panel.arbol.expandItem(item_propio)
    item_solapa_propia = next(
        item_propio.child(i) for i in range(item_propio.childCount())
        if item_propio.child(i).text(0) == "Secciones activas"
    )

    assert item_solapa_propia.checkState(0) == Qt.CheckState.Checked
    assert not (item_solapa_propia.flags() & Qt.ItemFlag.ItemIsEnabled)
