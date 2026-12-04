import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QLabel, QMessageBox, QWidget

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas import llaves as llaves_modulo
from app.gui.pantallas.llaves import (
    _PanelLlaves,
    _DialogoAcceso,
    _DialogoAsignar,
    _DialogoDevolucion,
    _DialogoIngreso,
    _DialogoPerdida,
    _DialogoPerdidaStock,
    _DialogoTipo,
    _FILAS_VISIBLES_ACCESOS,
    _PADDING_COLUMNA,
)
from app.gui.widgets.selector_profesional import _ProxyBusquedaSinAcentos
from app.negocio.dias import periodo_actual, sumar_meses
from app.negocio.llaves import asignar_llave, crear_llave, devolver_llave, ingresar_copias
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


def _monkeypatch_clipboard(monkeypatch):
    copiado = []
    monkeypatch.setattr(
        llaves_modulo.QGuiApplication, "clipboard",
        staticmethod(lambda: type("_C", (), {"setText": lambda self, t: copiado.append(t)})()),
    )
    return copiado


def _crear_tipo_con_copia(conn, tipo="Unidad", valor_deposito_actual=3000):
    id_llave = crear_llave(conn, tipo=tipo, valor_deposito_actual=valor_deposito_actual)
    ingresar_copias(conn, id_llave=id_llave, cantidad=1)
    conn.commit()
    return id_llave


def test_solo_asignar_es_primario_resto_secundarios(qtbot, conn):
    """"Asignar copia a profesional" es la única acción más definitiva
    de la pantalla (jerarquía 1); el resto, incluido "Nuevo tipo de
    llave", pasa a botonSecundario — pedido explícito de la clienta al
    revisar esta pantalla."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.boton_asignar.objectName() == "botonPrimario"
    for boton in (
        pantalla.boton_nuevo_tipo, pantalla.boton_editar_tipo, pantalla.boton_eliminar_tipo,
        pantalla.boton_agregar_acceso, pantalla.boton_eliminar_acceso,
        pantalla.boton_ingresar, pantalla.boton_devolver, pantalla.boton_perdida,
    ):
        assert boton.objectName() == "botonSecundario"


def test_columna_profesional_de_movimientos_tiene_ancho_minimo(qtbot, conn):
    _crear_tipo_con_copia(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    assert pantalla.tabla_movimientos.columnWidth(2) >= 180


def test_columnas_de_tipos_son_mas_anchas_que_antes(qtbot, conn):
    """Pedido explícito de la clienta: más ancho para las columnas de
    las dos primeras tablas (Tipos y Accesos)."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    anchos_anteriores = [200, 70, 120, 90, 95, 65]
    for columna, ancho_anterior in enumerate(anchos_anteriores):
        assert pantalla.tabla_tipos.columnWidth(columna) > ancho_anterior


def test_columnas_de_accesos_tienen_el_ancho_justo_con_padding(qtbot, conn, monkeypatch):
    """El doble de ancho que pedía la clienta en una ronda anterior
    ("Accesos pide directamente el DOBLE de ancho") queda superado por
    el punto 5 del documento de correcciones ("la tabla del medio la
    podés acortar hasta el borde donde termina la columna 'Nombre'") —
    vuelve al padding simple, para dejarle más ancho libre a "Stock de
    llaves por profesional" de al lado."""
    crear_llave(conn)
    _crear_edificio_con_unidad(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    monkeypatch.setattr(_DialogoAcceso, "exec", lambda self: QDialog.DialogCode.Accepted)
    pantalla._agregar_acceso()

    tabla = pantalla.tabla_accesos
    anchos_actuales = [tabla.columnWidth(c) for c in range(tabla.columnCount())]
    tabla.resizeColumnsToContents()
    anchos_justos = [tabla.columnWidth(c) for c in range(tabla.columnCount())]

    assert anchos_actuales == [justo + _PADDING_COLUMNA for justo in anchos_justos]


def test_columnas_de_deposito_cobrado_y_reintegrado_tienen_el_mismo_ancho(qtbot, conn):
    """Pedido de la clienta: "Depósito cobrado"/"Depósito reintegrado" con
    título en dos líneas (una palabra arriba de la otra) y mismo ancho
    para las dos — el de la más angosta ("cobrado") igualado al de la más
    ancha ("reintegrado"), sin apelmazar ninguna de las dos palabras."""
    _crear_tipo_con_copia(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    assert pantalla.tabla_movimientos.horizontalHeaderItem(5).text() == "Depósito\ncobrado"
    assert pantalla.tabla_movimientos.horizontalHeaderItem(6).text() == "Depósito\nreintegrado"
    ancho_cobrado = pantalla.tabla_movimientos.columnWidth(5)
    ancho_reintegrado = pantalla.tabla_movimientos.columnWidth(6)
    assert ancho_cobrado == ancho_reintegrado
    header = pantalla.tabla_movimientos.horizontalHeader()
    ancho_minimo_palabra = max(
        header.fontMetrics().horizontalAdvance(palabra)
        for palabra in ("Depósito", "cobrado", "reintegrado")
    )
    assert ancho_cobrado >= ancho_minimo_palabra


def test_encabezado_de_deposito_cobrado_y_reintegrado_duplica_el_alto(qtbot, conn):
    """El título en dos líneas tiene que hacer que el encabezado entero
    (todas las columnas comparten una sola fila de título) quede más alto
    que si fuera una sola línea — mismo mecanismo ya usado en Pagos."""
    _crear_tipo_con_copia(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    header = pantalla.tabla_movimientos.horizontalHeader()
    alto_una_linea = header.fontMetrics().height()
    assert header.height() > alto_una_linea


def test_combo_profesional_asignar_es_buscable_por_codigo_o_nombre(qtbot, conn):
    """Confirmado por la clienta: el selector de profesional buscable
    corre en todos los formularios del sistema, Llaves incluido."""
    id_llave = _crear_tipo_con_copia(conn)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)
    completador = dialogo.combo_profesional.completer()
    assert isinstance(completador.model(), _ProxyBusquedaSinAcentos)


def test_dialogo_asignar_fuerza_bonificado_para_categoria_b(qtbot, conn):
    """Confirmado por la clienta: un B nunca paga depósito — "todo lo que
    se les carge queda bonificado". En vez de dejar elegir "Abonado" y
    chocar después con el error de `crear_cargo_especial`, el combo
    "Depósito" se fuerza y se deshabilita mientras el profesional
    elegido sea un B."""
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="B", Apellido="Bonificado")
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Lo Veci")
    id_llave = _crear_tipo_con_copia(conn)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)

    # el combo arranca en B (jerarquía de categoría, ver test de
    # "arranca en abonado aunque el default sea B" más abajo) — se
    # pasa primero por R para ejercitar un cambio real de selección.
    dialogo.combo_profesional.setCurrentIndex(dialogo.combo_profesional.findData(id_r))
    assert dialogo.combo_deposito.isEnabled()

    dialogo.combo_profesional.setCurrentIndex(dialogo.combo_profesional.findData(id_b))
    assert dialogo.combo_deposito.currentData() == "bonificado"
    assert not dialogo.combo_deposito.isEnabled()


def test_dialogo_asignar_arranca_en_abonado_aunque_el_default_profesional_sea_categoria_b(qtbot, conn):
    """Bug real reportado por la clienta: "que en el cuadro de diálogo
    de asignar copia al profesional por defecto depósito esté siempre
    como Depósito abonado". `_opciones_profesional` ordena por
    jerarquía de categoría (B primero), así que con un B en el sistema
    el combo "Profesional" arranca seleccionándolo a ÉL — forzar
    "Bonificado" en ese momento (antes de que el operador elija nada)
    hacía que el diálogo pareciera arrancar siempre en "Bonificado" en
    vez de "Abonado"."""
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="B", Apellido="Aaa Bonificado")
    id_llave = _crear_tipo_con_copia(conn)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)

    # el profesional B queda efectivamente preseleccionado (jerarquía
    # B primero), pero el depósito arranca en "Abonado" igual
    assert dialogo.combo_profesional.currentData() == id_b
    assert dialogo.combo_deposito.currentData() == "abonado"
    assert dialogo.combo_deposito.isEnabled()


def test_dialogo_asignar_corrige_a_bonificado_al_confirmar_sin_tocar_el_combo(qtbot, conn):
    """Red de protección: si el operador deja el profesional default (un
    B, por la jerarquía de categoría) sin tocar el combo "Profesional" y
    confirma directo, `accept()` corrige el depósito a "Bonificado"
    antes de cerrar — Qt no dispara `currentIndexChanged` si el índice
    nunca cambió, así que sin esto `valores()` devolvería "Abonado" para
    un B."""
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="B", Apellido="Aaa Bonificado")
    id_llave = _crear_tipo_con_copia(conn)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)
    assert dialogo.combo_profesional.currentData() == id_b
    assert dialogo.combo_deposito.currentData() == "abonado"

    dialogo.accept()

    assert dialogo.combo_deposito.currentData() == "bonificado"
    assert dialogo.valores()["cobrar_deposito"] is False


def _crear_edificio_con_unidad(conn, nombre="Ramos 1", departamento="1ro A"):
    id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES (?)", (nombre,)).lastrowid
    id_unidad = conn.execute(
        "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, ?)", (id_edificio, departamento)
    ).lastrowid
    conn.commit()
    return id_edificio, id_unidad


def test_tipo_combo_lee_valores_de_listas_editables(qtbot, conn):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoTipo(conn, pantalla)
    qtbot.addWidget(dialogo)
    textos = [dialogo.combo_tipo.itemText(i) for i in range(dialogo.combo_tipo.count())]
    assert textos == ["Unidad", "Edificio", "No especificada"]


def test_nuevo_tipo_arma_nombre_automatico(qtbot, conn, monkeypatch):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)

    def _crear_edificio(self, *a, **k):
        indice = self.combo_tipo.findData("Edificio")
        self.combo_tipo.setCurrentIndex(indice)
        self.spin_deposito.setValue(5000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoTipo, "exec", _crear_edificio)
    pantalla._nuevo_tipo()

    assert pantalla.tabla_tipos.rowCount() == 1
    assert pantalla.tabla_tipos.item(0, 0).text() == "Tipo llave E1"
    assert pantalla.tabla_tipos.item(0, 1).text() == "Edificio"


def test_dialogo_tipo_suma_combo_edificio_habilitado_solo_para_edificio_nuevo(qtbot, conn):
    _crear_edificio_con_unidad(conn, nombre="Ramos 1")
    conn.commit()
    dialogo = _DialogoTipo(conn, None)
    qtbot.addWidget(dialogo)
    assert not dialogo.combo_edificio.isEnabled()
    indice = dialogo.combo_tipo.findData("Edificio")
    dialogo.combo_tipo.setCurrentIndex(indice)
    assert dialogo.combo_edificio.isEnabled()
    indice_unidad = dialogo.combo_tipo.findData("Unidad")
    dialogo.combo_tipo.setCurrentIndex(indice_unidad)
    assert not dialogo.combo_edificio.isEnabled()


def test_dialogo_tipo_edificio_sin_elegir_edificio_bloquea_el_alta(qtbot, conn):
    _crear_edificio_con_unidad(conn, nombre="Ramos 1")
    conn.commit()
    dialogo = _DialogoTipo(conn, None)
    qtbot.addWidget(dialogo)
    indice = dialogo.combo_tipo.findData("Edificio")
    dialogo.combo_tipo.setCurrentIndex(indice)
    dialogo.accept()
    assert dialogo.result() != QDialog.DialogCode.Accepted


def test_dialogo_tipo_edificio_con_edificio_elegido_permite_el_alta(qtbot, conn):
    id_edificio, _ = _crear_edificio_con_unidad(conn, nombre="Ramos 1")
    dialogo = _DialogoTipo(conn, None)
    qtbot.addWidget(dialogo)
    indice = dialogo.combo_tipo.findData("Edificio")
    dialogo.combo_tipo.setCurrentIndex(indice)
    indice_edificio = dialogo.combo_edificio.findData(id_edificio)
    dialogo.combo_edificio.setCurrentIndex(indice_edificio)
    dialogo.accept()
    assert dialogo.result() == QDialog.DialogCode.Accepted
    assert dialogo.valores()["id_edificio"] == id_edificio


def test_nuevo_tipo_edificio_con_edificio_elegido_suma_el_nombre(qtbot, conn, monkeypatch):
    id_edificio, _ = _crear_edificio_con_unidad(conn, nombre="Ramos 1")
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)

    def _crear_edificio(self, *a, **k):
        self.combo_tipo.setCurrentIndex(self.combo_tipo.findData("Edificio"))
        self.combo_edificio.setCurrentIndex(self.combo_edificio.findData(id_edificio))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoTipo, "exec", _crear_edificio)
    pantalla._nuevo_tipo()

    assert pantalla.tabla_tipos.item(0, 0).text() == "Tipo llave E1 - Ramos 1"


def test_nuevo_tipo_con_exito_muestra_alerta(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: cartel de proceso exitoso en TODOS
    los casos de este formulario — antes solo "Asignar" lo tenía."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    monkeypatch.setattr(_DialogoTipo, "exec", lambda self, *a, **k: QDialog.DialogCode.Accepted)
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))
    pantalla._nuevo_tipo()
    assert llamadas


def test_editar_tipo_con_exito_muestra_alerta(qtbot, conn, monkeypatch):
    _crear_tipo_con_copia(conn)
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    monkeypatch.setattr(_DialogoTipo, "exec", lambda self, *a, **k: QDialog.DialogCode.Accepted)
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))
    pantalla._editar_tipo()
    assert llamadas


def test_eliminar_tipo_con_exito_muestra_alerta(qtbot, conn, monkeypatch):
    crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))
    pantalla._eliminar_tipo()
    assert llamadas


def test_editar_tipo_no_permite_cambiar_el_edificio(qtbot, conn):
    _crear_edificio_con_unidad(conn, nombre="Ramos 1")
    id_llave = crear_llave(conn, tipo="Edificio")
    conn.commit()
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoTipo(conn, None, registro=tipo)
    qtbot.addWidget(dialogo)
    assert not dialogo.combo_edificio.isEnabled()


def test_dialogo_acceso_unidades_en_orden_pb_ep_piso(qtbot, conn):
    id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Ramos 1')").lastrowid
    for departamento in ['2do "A"', 'PB "A"', 'EP "A"', '10mo "A"', '1ro "A"']:
        conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, ?)", (id_edificio, departamento))
    conn.commit()
    dialogo = _DialogoAcceso(conn, None)
    qtbot.addWidget(dialogo)
    indice = dialogo.combo_edificio.findData(id_edificio)
    dialogo.combo_edificio.setCurrentIndex(indice)
    textos = [dialogo.combo_unidad.itemText(i) for i in range(1, dialogo.combo_unidad.count())]
    assert textos == ['PB "A"', 'EP "A"', '1ro "A"', '2do "A"', '10mo "A"']


def test_panel_llaves_botones_editar_eliminar_tipo_deshabilitados_sin_seleccion(qtbot, conn):
    crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert not pantalla.boton_editar_tipo.isEnabled()
    assert not pantalla.boton_eliminar_tipo.isEnabled()
    pantalla.tabla_tipos.selectRow(0)
    assert pantalla.boton_editar_tipo.isEnabled()
    assert pantalla.boton_eliminar_tipo.isEnabled()
    pantalla.tabla_tipos.clearSelection()
    assert not pantalla.boton_editar_tipo.isEnabled()
    assert not pantalla.boton_eliminar_tipo.isEnabled()


def test_panel_llaves_boton_eliminar_acceso_deshabilitado_sin_seleccion(qtbot, conn, monkeypatch):
    crear_llave(conn)
    _crear_edificio_con_unidad(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    monkeypatch.setattr(_DialogoAcceso, "exec", lambda self: QDialog.DialogCode.Accepted)
    pantalla._agregar_acceso()

    assert not pantalla.boton_eliminar_acceso.isEnabled()
    pantalla.tabla_accesos.selectRow(0)
    assert pantalla.boton_eliminar_acceso.isEnabled()


def test_panel_llaves_botones_ingresar_y_asignar_deshabilitados_sin_tipo_seleccionado(qtbot, conn):
    crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert not pantalla.boton_ingresar.isEnabled()
    assert not pantalla.boton_asignar.isEnabled()
    pantalla.tabla_tipos.selectRow(0)
    assert pantalla.boton_ingresar.isEnabled()
    assert pantalla.boton_asignar.isEnabled()


def test_tabla_movimientos_suma_columna_observacion(qtbot, conn):
    id_llave = crear_llave(conn)
    ingresar_copias(conn, id_llave=id_llave, cantidad=1, fecha="2026-01-10", observacion="Nota del ingreso")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.tabla_movimientos.horizontalHeaderItem(8).text() == "Observación"
    assert pantalla.tabla_movimientos.item(0, 8).text() == "Nota del ingreso"


def test_tabla_movimientos_suma_columna_periodo_imputado(qtbot, conn, monkeypatch):
    """Pedido de la clienta: columna nueva "Período imputado" (formato
    "yyyy-mm", título en dos líneas) después de "Depósito reintegrado" y
    antes de "Observación", con el período guardado en el movimiento."""
    _crear_tipo_con_copia(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()

    assert pantalla.tabla_movimientos.horizontalHeaderItem(7).text() == "Período\nimputado"
    assert pantalla.tabla_movimientos.item(0, 7).text() == periodo_actual(conn)


def test_tipos_ordenados_alfabeticamente_por_defecto(qtbot, conn):
    crear_llave(conn, tipo="Unidad")
    crear_llave(conn, tipo="Edificio")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)

    nombres = [pantalla.tabla_tipos.item(f, 0).text() for f in range(pantalla.tabla_tipos.rowCount())]
    assert nombres == sorted(nombres)


def test_seleccionar_tipo_muestra_asignadas_disponibles_y_total(qtbot, conn):
    id_llave = _crear_tipo_con_copia(conn)
    ingresar_copias(conn, id_llave=id_llave, cantidad=1)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    assert pantalla.tabla_tipos.item(0, 3).text() == "0"  # Asignadas
    assert pantalla.tabla_tipos.item(0, 4).text() == "2"  # Disponibles
    assert pantalla.tabla_tipos.item(0, 5).text() == "2"  # Total


def test_editar_tipo_bloquea_combo_y_no_cambia_nombre(qtbot, conn, monkeypatch):
    id_llave = _crear_tipo_con_copia(conn, tipo="Unidad")
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _editar(self, *a, **k):
        assert self.combo_tipo.isEnabled() is False
        self.spin_deposito.setValue(4000)
        self.campo_observacion.setText("nota")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoTipo, "exec", _editar)
    pantalla._editar_tipo()

    llave = obtener_repositorio(conn, "Llave").obtener(id_llave)
    assert llave["Nombre"] == "Tipo llave U1"
    assert llave["ValorDepositoActual"] == pytest.approx(4000)
    assert llave["Observacion"] == "nota"


def test_eliminar_tipo_sin_dependientes(qtbot, conn):
    crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    pantalla._eliminar_tipo()
    assert pantalla.tabla_tipos.rowCount() == 0


def test_tecla_delete_en_tabla_tipos_elimina_igual_que_el_boton(qtbot, conn):
    crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    qtbot.keyClick(pantalla.tabla_tipos, Qt.Key.Key_Delete)
    assert pantalla.tabla_tipos.rowCount() == 0


def test_eliminar_tipo_con_copias_no_se_puede(qtbot, conn):
    _crear_tipo_con_copia(conn)
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    pantalla._eliminar_tipo()
    assert pantalla.tabla_tipos.rowCount() == 1


def test_observacion_tipo_se_guarda_al_perder_foco(qtbot, conn):
    id_llave = crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    pantalla.campo_observacion_tipo.setText("una nota")
    pantalla.campo_observacion_tipo.editingFinished.emit()

    llave = obtener_repositorio(conn, "Llave").obtener(id_llave)
    assert llave["Observacion"] == "una nota"


def test_agregar_acceso_completa_localidad_desde_edificio(qtbot, conn, monkeypatch):
    crear_llave(conn)
    conn.execute("INSERT INTO Localidad (Localidad) VALUES ('CABA')")
    id_caba = conn.execute("SELECT IdLocalidad FROM Localidad WHERE Localidad = 'CABA'").fetchone()["IdLocalidad"]
    conn.execute("INSERT INTO Edificio (Nombre, IdLocalidad) VALUES ('Ramos 1', ?)", (id_caba,))
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    monkeypatch.setattr(_DialogoAcceso, "exec", lambda self: QDialog.DialogCode.Accepted)
    pantalla._agregar_acceso()

    assert pantalla.tabla_accesos.rowCount() == 1
    assert pantalla.tabla_accesos.item(0, 0).text() == "CABA"
    assert pantalla.tabla_accesos.item(0, 1).text() == "Ramos 1"
    assert pantalla.tabla_accesos.item(0, 2).text() == "Todas"


def test_eliminar_acceso(qtbot, conn, monkeypatch):
    crear_llave(conn)
    conn.commit()
    _crear_edificio_con_unidad(conn)
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    monkeypatch.setattr(_DialogoAcceso, "exec", lambda self: QDialog.DialogCode.Accepted)
    pantalla._agregar_acceso()
    assert pantalla.tabla_accesos.rowCount() == 1

    pantalla.tabla_accesos.selectRow(0)
    pantalla._eliminar_acceso()
    assert pantalla.tabla_accesos.rowCount() == 0


def test_agregar_acceso_con_exito_muestra_alerta(qtbot, conn, monkeypatch):
    crear_llave(conn)
    _crear_edificio_con_unidad(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    monkeypatch.setattr(_DialogoAcceso, "exec", lambda self: QDialog.DialogCode.Accepted)
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))
    pantalla._agregar_acceso()
    assert llamadas


def test_eliminar_acceso_con_exito_muestra_alerta(qtbot, conn, monkeypatch):
    crear_llave(conn)
    _crear_edificio_con_unidad(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    monkeypatch.setattr(_DialogoAcceso, "exec", lambda self: QDialog.DialogCode.Accepted)
    pantalla._agregar_acceso()
    pantalla.tabla_accesos.selectRow(0)
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))
    pantalla._eliminar_acceso()
    assert llamadas


def test_ingresar_copia_actualiza_total_y_disponibles(qtbot, conn, monkeypatch):
    crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _cargar_tres(self, *a, **k):
        self.spin_cantidad.setValue(3)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoIngreso, "exec", _cargar_tres)
    pantalla._ingresar_copia()

    assert pantalla.tabla_tipos.item(0, 4).text() == "3"
    assert pantalla.tabla_tipos.item(0, 5).text() == "3"


def test_ingresar_copia_con_exito_muestra_alerta(qtbot, conn, monkeypatch):
    crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    monkeypatch.setattr(_DialogoIngreso, "exec", lambda self, *a, **k: QDialog.DialogCode.Accepted)
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))
    pantalla._ingresar_copia()
    assert llamadas


def test_asignar_con_filtro_de_movimientos_activo_precarga_ese_profesional(qtbot, conn):
    """Pedido explícito de la clienta: si la tabla de abajo ("Movimientos
    de llaves") está filtrada por un profesional puntual, abrir "Asignar"
    tiene que arrancar con ese mismo profesional ya elegido en el
    diálogo."""
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    pantalla.combo_filtro_movimientos.setCurrentIndex(pantalla.combo_filtro_movimientos.findData(id_profesional))

    dialogo = _DialogoAsignar(
        pantalla.conn, pantalla._tipo_seleccionado(), 1, pantalla,
        id_profesional_default=pantalla.combo_filtro_movimientos.currentData(),
    )
    qtbot.addWidget(dialogo)

    assert dialogo.combo_profesional.currentData() == id_profesional


def test_asignar_sin_filtro_de_movimientos_no_precarga_ningun_profesional(qtbot, conn):
    """Sin filtro activo ("Todos los profesionales"), el diálogo se
    queda con su comportamiento de siempre — el default de `_opciones_
    profesional` (jerarquía de categoría), sin forzar ninguno."""
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    assert pantalla.combo_filtro_movimientos.currentData() is None

    dialogo_sin_default = _DialogoAsignar(pantalla.conn, pantalla._tipo_seleccionado(), 1, pantalla)
    qtbot.addWidget(dialogo_sin_default)
    indice_primero = dialogo_sin_default.combo_profesional.currentIndex()

    dialogo_con_none = _DialogoAsignar(
        pantalla.conn, pantalla._tipo_seleccionado(), 1, pantalla, id_profesional_default=None,
    )
    qtbot.addWidget(dialogo_con_none)
    assert dialogo_con_none.combo_profesional.currentIndex() == indice_primero


def test_asignar_sin_disponibles_avisa_y_no_hace_nada(qtbot, conn):
    crear_llave(conn)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    pantalla._asignar()  # no debe lanzar excepción
    assert obtener_repositorio(conn, "LlaveMovimiento").listar() == []


def test_asignar_crea_movimiento_y_cargo_especial(qtbot, conn, monkeypatch):
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()

    assert pantalla.tabla_tipos.item(0, 3).text() == "1"  # Asignadas
    assert pantalla.tabla_movimientos.rowCount() == 2  # el Ingreso original + esta Asignación
    cargo = conn.execute("SELECT * FROM CargoEspecial WHERE IdProfesional = ?", (id_profesional,)).fetchone()
    assert cargo is not None
    assert cargo["IdLlave"] == id_llave
    assert cargo["PeriodoImputado"] == periodo_actual(conn)  # combo "Período a imputar" arranca en "Período actual"


def test_dialogo_asignar_periodo_siguiente_imputa_al_mes_que_viene(qtbot, conn, monkeypatch):
    """Punto propio de esta vuelta: `asignar_llave` ya soportaba
    `periodo_imputado`, sin ningún control en la GUI para elegir "el
    siguiente" — mismo combo que ya usa Reservas para esta decisión."""
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_periodo_siguiente(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        self.combo_periodo.setCurrentIndex(self.combo_periodo.findData("siguiente"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_periodo_siguiente)
    pantalla._asignar()

    cargo = conn.execute("SELECT * FROM CargoEspecial WHERE IdLlave = ?", (id_llave,)).fetchone()
    assert cargo["PeriodoImputado"] == sumar_meses(periodo_actual(conn), 1)


def test_asignar_con_deposito_al_mes_actual_regenera_liquidacion_no_enviada(qtbot, conn, monkeypatch):
    """Punto #1.9: mismo criterio que Cargos especiales — un depósito
    cobrado, imputado al período en curso, regenera y marca no enviada
    la liquidación de ese profesional si ya estaba emitida."""
    from app.negocio.liquidaciones import emitir_liquidacion

    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    id_liquidacion, _ = emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo_actual(conn))
    obtener_repositorio(conn, "LiquidacionEmitida").actualizar(id_liquidacion, EstadoEnvio="Enviada")
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()

    liquidaciones = obtener_repositorio(conn, "LiquidacionEmitida").listar(
        IdProfesional=id_profesional, Periodo=periodo_actual(conn),
    )
    ultima = max(liquidaciones, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"


def test_dialogo_asignar_fecha_muestra_dia_de_la_semana(qtbot, conn):
    """Punto #1.10: mismo formato "ddd dd-MM-yyyy" que el resto del
    sistema — antes "dd-MM-yyyy" nomás, sin el día."""
    id_llave = _crear_tipo_con_copia(conn)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)
    assert dialogo.campo_fecha.displayFormat() == "ddd dd-MM-yyyy"


def test_asignar_con_exito_muestra_alerta(qtbot, conn, monkeypatch):
    """Punto #1.11: alerta de éxito al confirmar — antes no se avisaba
    nada, mismo criterio que el resto del sistema."""
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Lo Veci")
    _crear_tipo_con_copia(conn)
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    monkeypatch.setattr(_DialogoAsignar, "exec", lambda self, *a, **k: QDialog.DialogCode.Accepted)
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))
    pantalla._asignar()

    assert llamadas


def test_asignar_llave_a_categoria_a_actualiza_el_portapapeles(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: cargar una llave a un profesional
    categoría A tiene que dejar el "Detalle reserva" del período en
    curso copiado en el portapapeles, incluyendo el depósito que se
    acaba de registrar — mismo mecanismo que Registrar pagos/Cargos
    especiales."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="La Regina")
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    conn.commit()
    copiado = _monkeypatch_clipboard(monkeypatch)
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()

    assert len(copiado) == 1
    assert "DETALLE RESERVA" in copiado[0]
    assert "Depósito por llave" in copiado[0]


def test_asignar_llave_a_categoria_r_no_toca_el_portapapeles(qtbot, conn, monkeypatch):
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    conn.commit()
    copiado = _monkeypatch_clipboard(monkeypatch)
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()

    assert copiado == []


def test_registrar_devolucion_a_categoria_a_actualiza_el_portapapeles(qtbot, conn, monkeypatch):
    """Mismo mecanismo que al asignar: devolver una llave de un
    profesional categoría A también deja el mensaje recién actualizado
    (con el reintegro) en el portapapeles."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="La Regina")
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()
    pantalla.tabla_movimientos.selectRow(0)

    copiado = _monkeypatch_clipboard(monkeypatch)
    monkeypatch.setattr(_DialogoDevolucion, "exec", lambda self: QDialog.DialogCode.Accepted)
    pantalla._registrar_devolucion()

    assert len(copiado) == 1
    assert "DETALLE RESERVA" in copiado[0]


def test_registrar_devolucion_deshabilitado_sin_asignacion_abierta(qtbot, conn):
    _crear_tipo_con_copia(conn)
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    assert pantalla.tabla_movimientos.rowCount() == 1  # el Ingreso, sin ninguna Asignación todavía
    assert pantalla.boton_devolver.isEnabled() is False
    pantalla._registrar_devolucion()  # nada seleccionado, no debe fallar


def test_perdida_habilitado_con_stock_disponible_sin_asignacion(qtbot, conn):
    """Con un Tipo seleccionado que tiene copias disponibles (pero
    ninguna asignación abierta), Registrar pérdida se habilita para dar
    de baja stock sin asignar — Registrar devolución no tiene sentido en
    ese caso y sigue deshabilitado."""
    _crear_tipo_con_copia(conn)
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    assert pantalla.boton_perdida.isEnabled() is True
    assert pantalla.boton_devolver.isEnabled() is False


def test_perdida_deshabilitado_sin_seleccion(qtbot, conn):
    crear_llave(conn)  # sin stock ingresado
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    assert pantalla.boton_perdida.isEnabled() is False
    pantalla._registrar_perdida()  # nada que hacer, no debe fallar


def test_registrar_perdida_de_stock_sin_asignar_via_boton(qtbot, conn, monkeypatch):
    id_llave = _crear_tipo_con_copia(conn)
    ingresar_copias(conn, id_llave=id_llave, cantidad=1)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)
    assert pantalla.tabla_tipos.item(0, 4).text() == "2"  # Disponibles

    def _perder_una(self, *a, **k):
        self.spin_cantidad.setValue(1)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoPerdidaStock, "exec", _perder_una)
    pantalla._registrar_perdida()

    assert pantalla.tabla_tipos.item(0, 4).text() == "1"  # Disponibles bajó
    assert pantalla.tabla_tipos.item(0, 3).text() == "0"  # Asignadas sin cambios
    assert obtener_repositorio(conn, "CargoEspecial").listar() == []


def test_flujo_completo_asignar_y_devolver(qtbot, conn, monkeypatch):
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()
    assert pantalla.tabla_tipos.item(0, 3).text() == "1"

    pantalla.tabla_movimientos.selectRow(0)
    assert pantalla.boton_devolver.isEnabled() is True
    assert pantalla.boton_perdida.isEnabled() is True

    monkeypatch.setattr(_DialogoDevolucion, "exec", lambda self: QDialog.DialogCode.Accepted)
    pantalla._registrar_devolucion()

    assert pantalla.tabla_tipos.item(0, 3).text() == "0"
    assert pantalla.tabla_tipos.item(0, 4).text() == "1"
    assert pantalla.tabla_movimientos.rowCount() == 3  # Ingreso + Asignación + Devolución


def test_dialogo_devolucion_periodo_siguiente_imputa_al_mes_que_viene(qtbot, conn, monkeypatch):
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()
    pantalla.tabla_movimientos.selectRow(0)

    def _devolver_periodo_siguiente(self, *a, **k):
        self.combo_periodo.setCurrentIndex(self.combo_periodo.findData("siguiente"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoDevolucion, "exec", _devolver_periodo_siguiente)
    pantalla._registrar_devolucion()

    reintegro = conn.execute(
        "SELECT * FROM CargoEspecial WHERE IdProfesional = ? AND Monto < 0", (id_profesional,),
    ).fetchone()
    assert reintegro["PeriodoImputado"] == sumar_meses(periodo_actual(conn), 1)


def test_dialogo_devolucion_fecha_muestra_dia_de_la_semana(qtbot, conn):
    """Punto #1.10, mismo criterio que `_DialogoAsignar`."""
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    from app.negocio.llaves import asignar_llave

    id_llave = conn.execute("SELECT IdLlave FROM Llave").fetchone()["IdLlave"]
    id_movimiento = asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional)
    conn.commit()
    movimiento = obtener_repositorio(conn, "LlaveMovimiento").obtener(id_movimiento)
    dialogo = _DialogoDevolucion(conn, {**movimiento, "_nombre_llave": "x", "_texto_profesional": "y"})
    qtbot.addWidget(dialogo)
    assert dialogo.campo_fecha.displayFormat() == "ddd dd-MM-yyyy"


def test_flujo_perdida_no_reintegra(qtbot, conn, monkeypatch):
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_deposito(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("abonado"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_deposito)
    pantalla._asignar()

    pantalla.tabla_movimientos.selectRow(0)
    monkeypatch.setattr(_DialogoPerdida, "exec", lambda self: QDialog.DialogCode.Accepted)
    pantalla._registrar_perdida()

    assert pantalla.tabla_tipos.item(0, 3).text() == "0"  # Asignadas
    assert pantalla.tabla_tipos.item(0, 4).text() == "0"  # Disponibles: no vuelve al stock
    assert pantalla.tabla_tipos.item(0, 5).text() == "0"  # Total baja
    cargos = conn.execute("SELECT * FROM CargoEspecial WHERE IdProfesional = ?", (id_profesional,)).fetchall()
    assert len(cargos) == 1
    assert cargos[0]["Tipo"] == "Débito"




# ---------------------------------------- formato solapa (revisión "uno por uno")


def test_usa_el_fondo_claro_de_la_solapa(qtbot, conn):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.objectName() == "panelSolapa"


def test_contenido_dentro_del_scroll_tiene_fondo_claro(qtbot, conn):
    """Bug detectado al revisar capturas: `self` tenía `panelSolapa` pero
    `contenido` (el widget que se pasa a `scroll.setWidget(...)`) no —
    los botones y las tres tablas quedaban con el gris default de Qt en
    vez del blanco de `self`. Confirmado por muestreo de píxeles antes/
    después del arreglo."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    descendientes = [w for w in pantalla.findChildren(QWidget) if w.objectName() == "panelSolapa"]
    assert len(descendientes) == 1  # `contenido`, el único descendiente (self no cuenta)


def test_no_queda_boton_deshacer(qtbot, conn):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert not hasattr(pantalla, "boton_deshacer")


def test_etiquetas_de_los_botones(qtbot, conn):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.boton_nuevo_tipo.text() == "Nuevo tipo de llave"
    assert pantalla.boton_editar_tipo.text() == "Editar tipo de llave"
    assert pantalla.boton_eliminar_tipo.text() == "Eliminar tipo de llave"
    assert pantalla.boton_agregar_acceso.text() == "Agregar acceso de llave"
    assert pantalla.boton_eliminar_acceso.text() == "Eliminar acceso de llave"
    assert pantalla.boton_ingresar.text() == "Ingresar copia al stock"
    assert pantalla.boton_perdida.text() == "Registrar pérdida"
    assert pantalla.boton_devolver.text() == "Devolución copia del profesional"
    assert pantalla.boton_asignar.text() == "Asignar copia a profesional"


def test_orden_de_foco_sigue_el_orden_visual_de_los_botones(qtbot, conn):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla._foco._orden == [
        pantalla.campo_observacion_tipo, pantalla.boton_nuevo_tipo, pantalla.boton_editar_tipo,
        pantalla.boton_eliminar_tipo, pantalla.boton_agregar_acceso,
        pantalla.boton_eliminar_acceso, pantalla.combo_filtro_stock,
        pantalla.combo_filtro_movimientos, pantalla.campo_observacion_movimiento,
        pantalla.boton_ingresar, pantalla.boton_perdida, pantalla.boton_devolver, pantalla.boton_asignar,
    ]


def test_todos_los_botones_comparten_el_mismo_ancho_fijo(qtbot, conn):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    anchos = {
        pantalla.boton_nuevo_tipo.width(), pantalla.boton_editar_tipo.width(), pantalla.boton_eliminar_tipo.width(),
        pantalla.boton_agregar_acceso.width(), pantalla.boton_eliminar_acceso.width(),
        pantalla.boton_ingresar.width(), pantalla.boton_perdida.width(), pantalla.boton_devolver.width(),
        pantalla.boton_asignar.width(),
    }
    assert len(anchos) == 1


def test_tabla_tipos_y_accesos_tienen_alto_fijo_movimientos_no(qtbot, conn):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.tabla_tipos.maximumHeight() == pantalla.tabla_tipos.minimumHeight()
    assert pantalla.tabla_accesos.maximumHeight() == pantalla.tabla_accesos.minimumHeight()
    assert pantalla.tabla_movimientos.maximumHeight() > pantalla.tabla_movimientos.minimumHeight()


# ---------------------------------------- ronda 2: títulos normales, alineación, sin divisorias


def test_titulos_de_seccion_mismo_tamano_normal_pero_en_negrita(qtbot, conn):
    """Pedido explícito de la clienta: "Tipos de llaves"/"Accesos
    habilitados con la llave"/"Movimientos de llaves" no son solapas
    reales, van con el mismo tamaño que el texto normal (subtituloCampo,
    no subtituloSeccion) pero en negrita — a diferencia del resto de los
    `subtituloCampo` del sistema, que van sin negrita."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    textos = {"Tipos de llaves", "Accesos habilitados con la llave", "Movimientos de llaves"}
    etiquetas = [
        etiqueta for etiqueta in pantalla.findChildren(QLabel, "subtituloCampo")
        if etiqueta.text() in textos
    ]
    assert {e.text() for e in etiquetas} == textos
    assert pantalla.findChildren(QLabel, "subtituloSeccion") == []
    assert all(e.font().bold() for e in etiquetas)


def test_no_quedan_lineas_divisorias_entre_grupos_de_botones(qtbot, conn):
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    lineas = [f for f in pantalla.findChildren(QFrame) if f.frameShape() == QFrame.Shape.HLine]
    assert lineas == []


def test_cada_grupo_de_botones_arranca_a_la_altura_del_primer_registro(qtbot, conn):
    """"Los botones que queden alineados al primer registro de cada
    tabla": el primer botón de cada grupo tiene que empezar (en Y) a la
    misma altura que el comienzo de la primera fila de datos de su
    tabla correspondiente (después del encabezado), no a la altura del
    título — salvo Accesos (punto 5), donde la clienta pidió
    explícitamente alinear contra el INICIO de la tabla (su borde de
    arriba, sin saltear el encabezado), no contra el primer registro."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1300, 900)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    def _y_global(widget):
        return widget.mapToGlobal(widget.rect().topLeft()).y()

    def _y_primera_fila(tabla):
        header = tabla.horizontalHeader()
        return header.mapToGlobal(header.rect().bottomLeft()).y()

    def _y_inicio_tabla(tabla):
        return tabla.mapToGlobal(tabla.rect().topLeft()).y()

    assert abs(_y_global(pantalla.boton_nuevo_tipo) - _y_primera_fila(pantalla.tabla_tipos)) <= 2
    assert abs(_y_global(pantalla.boton_agregar_acceso) - _y_inicio_tabla(pantalla.tabla_accesos)) <= 2
    assert abs(_y_global(pantalla.boton_ingresar) - _y_primera_fila(pantalla.tabla_movimientos)) <= 2


def test_tabla_tipos_escrolea_internamente_con_mas_filas_de_las_que_entran(qtbot, conn):
    for _ in range(10):
        crear_llave(conn, tipo="Unidad")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1300, 900)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    assert pantalla.tabla_tipos.rowCount() == 10
    assert pantalla.tabla_tipos.verticalScrollBar().maximum() > 0


def test_tabla_accesos_escrolea_internamente_con_mas_filas_de_las_que_entran(qtbot, conn):
    crear_llave(conn)
    id_edificio, _ = _crear_edificio_con_unidad(conn)
    for i in range(6):
        conn.execute(
            "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, ?)", (id_edificio, f"Depto {i}")
        )
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1300, 900)
    pantalla.show()
    qtbot.waitExposed(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    for id_unidad in [row["IdUnidad"] for row in conn.execute("SELECT IdUnidad FROM Unidad")]:
        obtener_repositorio(conn, "LlaveAcceso").crear(
            IdLlave=obtener_repositorio(conn, "Llave").listar()[0]["IdLlave"],
            IdEdificio=id_edificio, IdUnidad=id_unidad,
        )
    pantalla._actualizar_accesos()
    qtbot.wait(10)

    assert pantalla.tabla_accesos.rowCount() > _FILAS_VISIBLES_ACCESOS
    assert pantalla.tabla_accesos.verticalScrollBar().maximum() > 0


def test_tabla_movimientos_escrolea_internamente_con_mas_filas_de_las_que_entran(qtbot, conn):
    id_llave = crear_llave(conn)
    for _ in range(20):
        ingresar_copias(conn, id_llave=id_llave, cantidad=1)
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1300, 700)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    assert pantalla.tabla_movimientos.rowCount() == 20
    assert pantalla.tabla_movimientos.verticalScrollBar().maximum() > 0


def test_campos_de_deposito_usan_spinmonto_con_formato_y_select_all(qtbot):
    """Pedido de la clienta ("en todos los cuadros de texto similares
    del sistema"): "Depósito actual"/"Monto cobrado"/"Monto a
    reintegrar" pasan a mostrarse como moneda y seleccionar todo el
    texto al enfocar — mismo `_SpinMonto` que ya usa Reservas/Pagos
    (import cruzado, mismo criterio que `_opciones_profesional`)."""
    from app.gui.pantallas.reservas import _SpinMonto

    spin = _SpinMonto()
    spin.setMaximum(10_000_000)
    spin.setValue(1234.5)
    qtbot.addWidget(spin)
    assert "$" in spin.text()
    spin.show()
    qtbot.waitExposed(spin)
    spin.setFocus()
    qtbot.waitUntil(lambda: spin.hasFocus())
    qtbot.wait(10)
    assert spin.lineEdit().selectedText() == spin.lineEdit().text()
    assert spin.lineEdit().selectedText() != ""


# ------------------------------------------------- punto 4: bonificado/abonado

def test_dialogo_asignar_arranca_en_abonado_con_monto_habilitado(qtbot, conn):
    """Punto 4: selector explícito "Depósito bonificado"/"Depósito
    abonado" en vez del checkbox "Cobrar depósito" de antes. Arrancaba en
    "Bonificado" (mismo default que tenía el checkbox sin tildar) — pedido
    explícito posterior de la clienta: "cuando asigno una llave por
    defecto que el depósito sea Depósito abonado"."""
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)
    assert dialogo.combo_deposito.currentData() == "abonado"
    assert dialogo.spin_monto.isEnabled()
    valores = dialogo.valores()
    assert valores["cobrar_deposito"] is True
    assert valores["monto_cobrado"] == 3000


# ------------------------------------------------- punto nuevo: Ajuste (no se cobra pero se devuelve)

def test_dialogo_asignar_ofrece_ajuste_con_monto_habilitado_y_sin_cobrar(qtbot, conn):
    """Pedido explícito de la clienta: tercera opción "Ajuste (no se
    cobra pero se devuelve)" — mix entre Abonado y Bonificado, para
    corregir fácil llaves mal asignadas desde antes."""
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)
    dialogo.combo_deposito.setCurrentIndex(dialogo.combo_deposito.findData("ajuste"))

    assert dialogo.spin_monto.isEnabled()
    valores = dialogo.valores()
    assert valores["cobrar_deposito"] is False
    assert valores["ajuste_sin_cobro"] is True
    assert valores["monto_cobrado"] == 3000


def test_asignar_con_ajuste_no_genera_cargo_especial(qtbot, conn, monkeypatch):
    _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    def _asignar_con_ajuste(self, *a, **k):
        indice = self.combo_profesional.findData(id_profesional)
        self.combo_profesional.setCurrentIndex(indice)
        self.combo_deposito.setCurrentIndex(self.combo_deposito.findData("ajuste"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoAsignar, "exec", _asignar_con_ajuste)
    pantalla._asignar()

    assert pantalla.tabla_tipos.item(0, 3).text() == "1"  # Asignadas
    assert obtener_repositorio(conn, "CargoEspecial").listar() == []
    movimiento = conn.execute(
        "SELECT * FROM LlaveMovimiento WHERE Tipo = 'Asignación'"
    ).fetchone()
    assert movimiento["AjusteSinCobro"] == 1
    assert movimiento["MontoCobrado"] == pytest.approx(3000)


def test_dialogo_devolucion_muestra_ajuste_y_pretilda_reintegro(qtbot, conn, monkeypatch):
    """Una llave asignada con Ajuste nunca cobró nada
    (`DepositoCobrado=0`) pero sí corresponde reintegrarla al devolver
    — la casilla "Reintegrar depósito" tiene que arrancar tildada igual
    que para una Abonado, y el texto informativo distinguirla de una
    Bonificado de verdad."""
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    id_asignacion = asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional, ajuste_sin_cobro=True)
    conn.commit()
    movimiento = obtener_repositorio(conn, "LlaveMovimiento").obtener(id_asignacion)

    dialogo = _DialogoDevolucion(conn, {**movimiento, "_nombre_llave": "x", "_texto_profesional": "y"})
    qtbot.addWidget(dialogo)

    assert dialogo.casilla_reintegro.isChecked() is True
    assert any("Ajuste" in w.text() for w in dialogo.findChildren(QLabel))


def test_dialogo_asignar_elegir_bonificado_deshabilita_el_monto(qtbot, conn):
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)
    dialogo.combo_deposito.setCurrentIndex(dialogo.combo_deposito.findData("bonificado"))
    assert not dialogo.spin_monto.isEnabled()
    valores = dialogo.valores()
    assert valores["cobrar_deposito"] is False
    assert valores["monto_cobrado"] is None


@pytest.mark.parametrize("categoria", ["R", "A", "E", "X"])
def test_dialogo_asignar_permite_bonificado_para_cualquier_categoria_no_b(qtbot, conn, categoria):
    """Pedido explícito de la clienta: "que se pueda setear como
    depósito bonificado al resto de las categorías de profesionales" —
    solo B lo fuerza/bloquea en "Bonificado"; el resto arranca en
    "Abonado" pero el combo queda habilitado para elegir "Bonificado"
    manualmente, y la elección se respeta en `valores()`."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional=categoria, Apellido="Test")
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    tipo = obtener_repositorio(conn, "Llave").obtener(id_llave)
    dialogo = _DialogoAsignar(conn, tipo, 1)
    qtbot.addWidget(dialogo)
    dialogo.combo_profesional.setCurrentIndex(dialogo.combo_profesional.findData(id_profesional))
    assert dialogo.combo_deposito.currentData() == "abonado"  # default para todos salvo B
    assert dialogo.combo_deposito.isEnabled()

    dialogo.combo_deposito.setCurrentIndex(dialogo.combo_deposito.findData("bonificado"))
    assert dialogo.combo_deposito.currentData() == "bonificado"
    assert dialogo.valores()["cobrar_deposito"] is False


def test_dialogo_devolucion_muestra_abonado_y_pretilda_reintegrar(qtbot, conn):
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    id_asignacion = asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional, cobrar_deposito=True)
    conn.commit()
    movimiento = dict(obtener_repositorio(conn, "LlaveMovimiento").obtener(id_asignacion))
    movimiento.update(_nombre_llave="Tipo de prueba", _texto_profesional="Gómez")
    dialogo = _DialogoDevolucion(conn, movimiento)
    qtbot.addWidget(dialogo)
    etiquetas = [w.text() for w in dialogo.findChildren(QLabel)]
    assert any("Depósito original: Abonado" in t for t in etiquetas)
    assert dialogo.casilla_reintegro.isChecked()


def test_dialogo_devolucion_bonificado_no_pretilda_reintegrar(qtbot, conn):
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Pérez")
    conn.commit()
    id_asignacion = asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional, cobrar_deposito=False)
    conn.commit()
    movimiento = dict(obtener_repositorio(conn, "LlaveMovimiento").obtener(id_asignacion))
    movimiento.update(_nombre_llave="Tipo de prueba", _texto_profesional="Pérez")
    dialogo = _DialogoDevolucion(conn, movimiento)
    qtbot.addWidget(dialogo)
    etiquetas = [w.text() for w in dialogo.findChildren(QLabel)]
    assert any("Depósito original: Bonificado" in t for t in etiquetas)
    assert not dialogo.casilla_reintegro.isChecked()


def test_dialogo_devolucion_monto_arranca_en_el_deposito_actual_de_la_llave(qtbot, conn):
    """Pedido explícito de la clienta: "que se ofrezca por defecto como
    monto a reintegrar el importe del depósito actual de la llave en
    cuestión" — distinto de lo que se cobró en su momento
    (`MontoCobrado`), que puede haber quedado desactualizado si el
    depósito del Tipo cambió después de esa asignación."""
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=3000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    conn.commit()
    id_asignacion = asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional, cobrar_deposito=True)
    conn.commit()
    obtener_repositorio(conn, "Llave").actualizar(id_llave, ValorDepositoActual=5000)
    conn.commit()
    movimiento = dict(obtener_repositorio(conn, "LlaveMovimiento").obtener(id_asignacion))
    movimiento.update(_nombre_llave="Tipo de prueba", _texto_profesional="Gómez")
    dialogo = _DialogoDevolucion(conn, movimiento)
    qtbot.addWidget(dialogo)
    assert dialogo.spin_monto.value() == 5000


def _movimiento_asignacion_sin_deposito(conn, id_profesional, id_llave):
    id_asignacion = asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional, cobrar_deposito=False)
    conn.commit()
    movimiento = dict(obtener_repositorio(conn, "LlaveMovimiento").obtener(id_asignacion))
    movimiento.update(_nombre_llave="Tipo de prueba", _texto_profesional="Test")
    return movimiento


def test_dialogo_devolucion_periodo_arranca_en_siguiente_por_defecto(qtbot, conn):
    """Pedido explícito de la clienta: "que aparezca por defecto que el
    período a imputar es el siguiente, no el actual"."""
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1"
    )
    id_llave = _crear_tipo_con_copia(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Test")
    conn.commit()
    movimiento = _movimiento_asignacion_sin_deposito(conn, id_profesional, id_llave)
    dialogo = _DialogoDevolucion(conn, movimiento)
    qtbot.addWidget(dialogo)
    assert dialogo.combo_periodo.currentData() == "siguiente"


def test_dialogo_devolucion_periodo_arranca_en_actual_si_es_comienzo_de_mes_sin_liquidacion_emitida(qtbot, conn):
    """Pedido explícito de la clienta: "la única excepción, que marque
    por defecto período actual si es comienzo de mes y la liquidación
    aún no se emitió"."""
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-01' WHERE IdConfiguracion = 1"
    )
    id_llave = _crear_tipo_con_copia(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Test")
    conn.commit()
    movimiento = _movimiento_asignacion_sin_deposito(conn, id_profesional, id_llave)
    dialogo = _DialogoDevolucion(conn, movimiento)
    qtbot.addWidget(dialogo)
    assert dialogo.combo_periodo.currentData() == "actual"


def test_dialogo_devolucion_periodo_sigue_en_siguiente_si_la_liquidacion_ya_se_emitio(qtbot, conn):
    """Comienzo de mes, pero la liquidación de este profesional para el
    período actual ya se emitió — la excepción no aplica, se queda en
    el default general "Período siguiente"."""
    from app.negocio.liquidaciones import emitir_liquidacion

    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-01' WHERE IdConfiguracion = 1"
    )
    id_llave = _crear_tipo_con_copia(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Test")
    conn.commit()
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo_actual(conn))
    conn.commit()
    movimiento = _movimiento_asignacion_sin_deposito(conn, id_profesional, id_llave)
    dialogo = _DialogoDevolucion(conn, movimiento)
    qtbot.addWidget(dialogo)
    assert dialogo.combo_periodo.currentData() == "siguiente"


# -------------------------------------- punto 5: Stock de llaves por profesional

def test_stock_lista_solo_asignaciones_abiertas_ordenadas_por_categoria_y_codigo(qtbot, conn):
    """Punto 5: "Stock de llaves por profesional" muestra una fila por
    Asignación abierta, ordenada por categoría B,R,E,A,X (DISTINTO de la
    jerarquía B,R,A,E,X,C del resto del sistema) y, dentro de cada una,
    por código natural."""
    id_llave_r = _crear_tipo_con_copia(conn, valor_deposito_actual=1000)
    id_llave_b = _crear_tipo_con_copia(conn, valor_deposito_actual=500)
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Dos", IdCodigo="R2")
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="B", Apellido="Uno", IdCodigo="B1")
    conn.commit()
    asignar_llave(conn, id_llave=id_llave_r, id_profesional=id_r, cobrar_deposito=True)
    asignar_llave(conn, id_llave=id_llave_b, id_profesional=id_b, cobrar_deposito=False)
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)

    assert pantalla.tabla_stock.rowCount() == 2
    assert pantalla.tabla_stock.item(0, 0).text().startswith("B1")
    assert pantalla.tabla_stock.item(0, 2).text() == "Bonificado"
    assert pantalla.tabla_stock.item(1, 0).text().startswith("R2")
    assert pantalla.tabla_stock.item(1, 2).text() == "Abonado"


def test_stock_no_lista_asignaciones_ya_devueltas(qtbot, conn):
    id_llave = _crear_tipo_con_copia(conn, valor_deposito_actual=1000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Dos")
    conn.commit()
    id_asignacion = asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional, cobrar_deposito=False)
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.tabla_stock.rowCount() == 1

    devolver_llave(conn, id_asignacion)
    conn.commit()
    pantalla._actualizar_movimientos()
    assert pantalla.tabla_stock.rowCount() == 0


def test_stock_se_filtra_por_el_buscador_de_profesional(qtbot, conn):
    id_llave_r = _crear_tipo_con_copia(conn, valor_deposito_actual=1000)
    id_llave_b = _crear_tipo_con_copia(conn, valor_deposito_actual=500)
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Dos")
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="B", Apellido="Uno")
    conn.commit()
    asignar_llave(conn, id_llave=id_llave_r, id_profesional=id_r, cobrar_deposito=False)
    asignar_llave(conn, id_llave=id_llave_b, id_profesional=id_b, cobrar_deposito=False)
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.tabla_stock.rowCount() == 2

    indice = pantalla.combo_filtro_stock.findData(id_r)
    pantalla.combo_filtro_stock.setCurrentIndex(indice)
    assert pantalla.tabla_stock.rowCount() == 1
    assert "Dos" in pantalla.tabla_stock.item(0, 0).text()


def test_movimientos_se_filtra_por_el_buscador_de_profesional(qtbot, conn):
    """Pedido explícito de la clienta: un buscador de profesionales
    arriba de "Ingresar copia al stock" que filtre la tabla de
    Movimientos de llaves (la última de esta pantalla) — mismo criterio
    que `combo_filtro_stock`, pero sin afectar a ese otro combo ni a su
    tabla derivada (`self._movimientos_actuales` se queda completo)."""
    id_llave_r = _crear_tipo_con_copia(conn, valor_deposito_actual=1000)
    id_llave_b = _crear_tipo_con_copia(conn, valor_deposito_actual=500)
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Dos")
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="B", Apellido="Uno")
    conn.commit()
    asignar_llave(conn, id_llave=id_llave_r, id_profesional=id_r, cobrar_deposito=False)
    asignar_llave(conn, id_llave=id_llave_b, id_profesional=id_b, cobrar_deposito=False)
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    # 4 movimientos en total: un "Ingreso" (sin profesional) y una
    # "Asignación" por cada una de las dos llaves creadas.
    assert pantalla.tabla_movimientos.rowCount() == 4
    assert pantalla.tabla_stock.rowCount() == 2  # sin filtrar, intacto

    indice = pantalla.combo_filtro_movimientos.findData(id_r)
    pantalla.combo_filtro_movimientos.setCurrentIndex(indice)
    assert pantalla.tabla_movimientos.rowCount() == 1
    assert "Dos" in pantalla.tabla_movimientos.item(0, 2).text()
    assert pantalla.tabla_stock.rowCount() == 2  # combo_filtro_stock, sin tocar, sigue mostrando los dos


def test_movimiento_seleccionado_respeta_el_filtro_de_profesional(qtbot, conn):
    """Bug real reportado por la clienta: "Cuando filtro en la tabla de
    abajo por profesional, selecciono la llave por la cual quiero hacer
    una devolución, pero al pinchar en el botón 'Devolución copia del
    profesional' me ofrece devolver otra llave, la que tenía marcada
    con la tabla sin filtrar." La fila seleccionada en `tabla_
    movimientos` es un índice sobre lo que se ve FILTRADO — indexar
    contra `self._movimientos_actuales` (la lista completa, que sigue
    necesitando `_actualizar_stock` sin filtrar) devolvía el movimiento
    equivocado en cuanto el filtro escondía alguna fila anterior."""
    id_llave_uno = _crear_tipo_con_copia(conn, valor_deposito_actual=1000)
    id_llave_dos = _crear_tipo_con_copia(conn, valor_deposito_actual=2000)
    id_uno = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Uno")
    id_dos = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Dos")
    conn.commit()
    asignar_llave(conn, id_llave=id_llave_uno, id_profesional=id_uno, cobrar_deposito=False)
    asignar_llave(conn, id_llave=id_llave_dos, id_profesional=id_dos, cobrar_deposito=False)
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.tabla_movimientos.rowCount() == 4  # 2 Ingresos + 2 Asignaciones, sin filtrar

    # Filtra por "Uno", que en la lista completa NO queda primero
    # ("Asignación" ordena por apellido, "Dos" antes que "Uno") — así la
    # fila 0 filtrada y la fila 0 sin filtrar son dos movimientos
    # distintos, el escenario real que expone el bug.
    pantalla.combo_filtro_movimientos.setCurrentIndex(pantalla.combo_filtro_movimientos.findData(id_uno))
    assert pantalla.tabla_movimientos.rowCount() == 1
    pantalla.tabla_movimientos.selectRow(0)

    movimiento = pantalla._movimiento_seleccionado()
    assert movimiento["IdProfesional"] == id_uno
    assert movimiento["IdLlave"] == id_llave_uno


def test_reiniciar_vuelve_los_filtros_de_profesional_a_todos(qtbot, conn):
    """F5: `_PanelLlaves` no tenía ningún `reiniciar()` propio."""
    id_llave_r = _crear_tipo_con_copia(conn, valor_deposito_actual=1000)
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Dos")
    conn.commit()
    asignar_llave(conn, id_llave=id_llave_r, id_profesional=id_r, cobrar_deposito=False)
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.combo_filtro_stock.setCurrentIndex(pantalla.combo_filtro_stock.findData(id_r))
    pantalla.combo_filtro_movimientos.setCurrentIndex(pantalla.combo_filtro_movimientos.findData(id_r))
    assert pantalla.tabla_stock.rowCount() == 1
    assert pantalla.tabla_movimientos.rowCount() == 1

    pantalla.reiniciar()

    assert pantalla.combo_filtro_stock.currentIndex() == 0
    assert pantalla.combo_filtro_movimientos.currentIndex() == 0
    assert pantalla.tabla_stock.rowCount() == 1
    assert pantalla.tabla_movimientos.rowCount() == 2


def test_combo_filtro_stock_vive_a_la_par_del_titulo_sin_etiqueta_propia(qtbot, conn):
    """Pedido explícito de la clienta sobre esta vuelta: "Reubicá el
    selector de profesional, ponelo a la par de la etiqueta 'Stock de
    llaves por profesional' apenas termina la misma sin ninguna otra
    etiqueta adicional" — antes vivía debajo de "Eliminar acceso de
    llave", con una etiqueta propia ("Buscar profesional..."). Ahora
    comparte la misma fila que el título de "Stock de llaves por
    profesional", sin ninguna otra etiqueta."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)

    titulo_stock = next(
        lbl for lbl in pantalla.findChildren(QLabel) if lbl.text() == "Stock de llaves por profesional"
    )
    fila_titulo = titulo_stock.parentWidget()
    layout = fila_titulo.layout()
    assert layout.indexOf(titulo_stock) < layout.indexOf(pantalla.combo_filtro_stock)
    # Nada más en esa fila aparte del título y el combo.
    assert layout.count() == 2
    # La columna de botones de Accesos ya no tiene ninguna etiqueta
    # "Buscar profesional..." ni al combo colgando de ella.
    assert pantalla.boton_eliminar_acceso.parentWidget().layout().indexOf(pantalla.combo_filtro_stock) == -1
    assert not any(
        lbl.text().startswith("Buscar profesional") for lbl in pantalla.findChildren(QLabel)
    )


def test_tablas_de_accesos_y_stock_empiezan_y_terminan_a_la_misma_altura(qtbot, conn):
    """Pedido explícito de la clienta: "La tabla ponela bien a la par de
    la que está a la izquierda, que tengan el mismo alto... que empiecen
    y terminen en el mismo lugar de la pantalla." Medido con geometría
    real (no `sizeHint()`, nada confiable bajo la plataforma offscreen
    para este caso — ver el comentario en `llaves.py` sobre `AlignTop`):
    sin ese `AlignTop`, el campo de observación debajo de "Accesos..."
    hacía que "Stock..." se estirara con relleno repartido antes/después
    de su título y de su tabla, corriendo las dos un poco hacia abajo."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1500, 850)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    def top(w):
        return w.mapTo(pantalla, w.rect().topLeft()).y()

    def bottom(w):
        return w.mapTo(pantalla, w.rect().bottomLeft()).y()

    assert top(pantalla.tabla_stock) == top(pantalla.tabla_accesos)
    assert bottom(pantalla.tabla_stock) == bottom(pantalla.tabla_accesos)

    titulo_accesos = next(
        lbl for lbl in pantalla.findChildren(QLabel) if lbl.text() == "Accesos habilitados con la llave"
    )
    titulo_stock = next(
        lbl for lbl in pantalla.findChildren(QLabel) if lbl.text() == "Stock de llaves por profesional"
    )
    assert top(titulo_stock) == top(titulo_accesos)
    assert bottom(titulo_stock) == bottom(titulo_accesos)


def test_tabla_accesos_se_achica_al_ancho_de_sus_columnas(qtbot, conn):
    """Punto 5: "la tabla del medio la podés acortar hasta el borde
    donde termina la columna 'Nombre'" — `tabla_accesos` pasa a tener un
    ancho FIJO (en vez de estirarse con el resto de la columna de la
    grilla), dejándole el ancho libre a "Stock de llaves por
    profesional" de al lado."""
    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    ancho_esperado = sum(
        pantalla.tabla_accesos.columnWidth(c) for c in range(4)
    ) + 2 * pantalla.tabla_accesos.frameWidth()
    assert pantalla.tabla_accesos.width() == ancho_esperado
    assert pantalla.tabla_accesos.maximumWidth() == ancho_esperado


# ---------------------- ronda de ajustes sobre la captura del prototipo de Stock (2)

def test_columna_deposito_de_stock_no_se_estira_mas_alla_de_su_contenido(qtbot, conn):
    """Pedido explícito de la clienta: "Achicá la columna de Depósito en
    la tabla Stock para que se vea horizontalmente de una sin
    escrolear" — `setStretchLastSection` le daba a esta columna TODO el
    ancho que "Profesional"/"Tipo de llave" dejaban libre en
    `panel_stock` (medido con un script de geometría: hasta 233px para
    "Abonado"/"Bonificado", que con el mismo padding que las otras dos
    columnas entra de sobra en ~103px) — se sacó, así que la columna
    queda al ancho justo (`_ajustar_columnas`, igual que el resto de la
    tabla) en vez de hincharse con lo que sobra."""
    id_llave = _crear_tipo_con_copia(conn, tipo="Edificio", valor_deposito_actual=5000)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Cervellini", NombrePila="Leandro",
        Tratamiento="Lic.", IdCodigo="R12",
    )
    conn.commit()
    asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional, cobrar_deposito=True, monto_cobrado=5000)
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1200, 800)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    assert pantalla.tabla_stock.horizontalHeader().stretchLastSection() is False
    ancho_justo = pantalla.tabla_stock.fontMetrics().horizontalAdvance("Bonificado") + _PADDING_COLUMNA
    # Tope generoso: nunca más del doble del ancho justo con padding —
    # antes del arreglo llegaba a superarlo largamente (233px contra
    # ~103px justos, en el mismo escenario de prueba).
    assert pantalla.tabla_stock.columnWidth(2) <= ancho_justo * 2


def test_fecha_de_movimientos_usa_el_dia_de_la_semana_abreviado(qtbot, conn):
    """Pedido explícito de la clienta: achicar columnas de "Movimientos
    de llaves" para que entre sin escrolear horizontalmente — la
    columna "Fecha" mostraba el nombre completo del día ("Lunes..."),
    inconsistente con el resto del sistema (`ddd dd-MM-yyyy`, abreviado
    a 3 letras). Se angosta sin perder el dato del día."""
    id_llave = _crear_tipo_con_copia(conn)
    conn.commit()
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Dos", IdCodigo="R2")
    conn.commit()
    asignar_llave(conn, id_llave=id_llave, id_profesional=id_profesional)
    conn.commit()

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_tipos.selectRow(0)

    texto_fecha = pantalla.tabla_movimientos.item(0, 0).text()
    assert texto_fecha[:3] in ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
    assert "Lunes" not in texto_fecha and "Martes" not in texto_fecha
    assert len(texto_fecha.split(" ", 1)[0]) == 3


def test_llaves_combos_filtro_profesional_se_actualizan_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: un profesional recién creado
    no aparecía en `combo_filtro_stock`/`combo_filtro_movimientos`
    hasta reiniciar TODO el sistema — se poblaban una sola vez, en
    `_armar_ui`."""
    from PySide6.QtGui import QShowEvent

    pantalla = _PanelLlaves(conn)
    qtbot.addWidget(pantalla)

    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Nuevo')")
    conn.commit()
    id_nuevo = conn.execute("SELECT IdProfesional FROM Profesional WHERE Apellido = 'Nuevo'").fetchone()[
        "IdProfesional"
    ]

    pantalla.showEvent(QShowEvent())

    assert pantalla.combo_filtro_stock.findData(id_nuevo) >= 0
    assert pantalla.combo_filtro_movimientos.findData(id_nuevo) >= 0
