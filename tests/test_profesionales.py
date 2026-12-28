import pytest
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QFileDialog, QFormLayout, QLabel, QMessageBox, QPushButton, QTabWidget

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.crud_generico import _DialogoRegistro
from app.gui.estilos import hoja_estilos
from app.gui.pantallas.profesionales import (
    _al_abrir_dialogo,
    _al_guardar_profesional,
    _campos_profesional,
    _DialogoCategoriaDocumento,
    _PanelProfesionales,
)
from app.negocio.dias import periodo_actual
from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
from app.repositorio.registro import obtener_repositorio


@pytest.fixture(autouse=True)
def _sin_dialogos_modales(monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    # Por defecto acepta el diálogo de "Agregar archivo" con la primera
    # categoría de la lista — los tests que necesiten otra la pisan.
    monkeypatch.setattr(_DialogoCategoriaDocumento, "exec", lambda self: QDialog.DialogCode.Accepted)


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def test_pantalla_profesionales_lista_existentes(qtbot, conn):
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Gómez')")
    conn.commit()
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.crud_profesionales.tabla_widget.rowCount() == 1
    assert pantalla.crud_profesionales.tabla_widget.item(0, 3).text() == "Gómez"


def test_reiniciar_limpia_buscar_y_deselecciona_fila(qtbot, conn):
    """F5: `_PanelProfesionales` no tenía ningún método propio (ni
    siquiera `showEvent`) — `crud_profesionales.reiniciar()` ya limpia
    "Buscar profesional" y deselecciona la fila, lo que de rebote vacía
    la documentación de la derecha."""
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Gómez')")
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Ruiz')")
    conn.commit()
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    crud = pantalla.crud_profesionales
    tabla = crud.tabla_widget

    def _filas_visibles():
        return sum(not tabla.isRowHidden(f) for f in range(tabla.rowCount()))

    crud.campo_buscar.setText("Gómez")
    assert _filas_visibles() == 1
    fila_visible = next(f for f in range(tabla.rowCount()) if not tabla.isRowHidden(f))
    tabla.selectRow(fila_visible)

    pantalla.reiniciar()

    assert crud.campo_buscar.text() == ""
    assert _filas_visibles() == 2
    assert not tabla.selectedItems()
    assert pantalla.lista_documentos.count() == 0


def test_columna_codigo_ordena_natural_no_alfabetico(qtbot, conn):
    """Pedido explícito de la clienta: click en "Código" tiene que
    ordenar "R1, R2, R3... R10, R11" (número completo) en vez de
    "R1, R10, R11, R2..." (alfabético dígito a dígito)."""
    for codigo in ("R10", "R2", "R1"):
        conn.execute(
            "INSERT INTO Profesional (CategoriaProfesional, Apellido, IdCodigo) VALUES ('R', 'Lo Veci', ?)",
            (codigo,),
        )
    conn.commit()
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    tabla = pantalla.crud_profesionales.tabla_widget
    tabla.horizontalHeader().sectionClicked.emit(0)
    assert [tabla.item(fila, 0).text() for fila in range(3)] == ["R1", "R2", "R10"]


def test_pantalla_profesionales_muestra_etiqueta_de_categoria(qtbot, conn):
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Gómez')")
    conn.commit()
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.crud_profesionales.tabla_widget.item(0, 4).text() == "R - Regular"


def test_pantalla_profesionales_muestra_cabeza_de_equipo(qtbot, conn):
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Gómez')")
    id_cabeza = conn.execute("SELECT IdProfesional FROM Profesional").fetchone()["IdProfesional"]
    conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido, ProfesionalCabezaEquipo) VALUES ('E', 'Ruiz', ?)",
        (id_cabeza,),
    )
    conn.commit()
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    fila_equipo = next(
        i for i in range(pantalla.crud_profesionales.tabla_widget.rowCount()) if pantalla.crud_profesionales.tabla_widget.item(i, 3).text() == "Ruiz"
    )
    assert "Gómez" in pantalla.crud_profesionales.tabla_widget.item(fila_equipo, 21).text()


def test_campos_libres_apagados_los_saca_de_profesionales(qtbot, conn):
    obtener_repositorio(conn, "Configuracion").actualizar(1, VisualizarCamposLibres=0)
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.crud_profesionales.campos]
    assert "CampoLibre1" not in nombres


def test_condicion_fiscal_es_combo_editable_con_default_consumidor_final(qtbot, conn):
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.crud_profesionales.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    combo = dialogo._entradas["CondicionFiscal"]
    assert combo.isEditable() is True
    assert combo.itemText(0) == "Consumidor Final"
    combo.setEditText("Otra condición")
    assert dialogo.valores()["CondicionFiscal"] == "Otra condición"


def _nuevo_dialogo_con_hook(conn, qtbot):
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Nuevo registro")
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)
    return dialogo


def test_nuevo_profesional_sugiere_codigo_de_la_categoria_por_defecto(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    assert dialogo._entradas["IdCodigo"].text() == "R1"


def test_ocultar_hora_liberacion_pdf_arranca_destildado_en_un_alta_nueva(qtbot, conn):
    """Pedido explícito de la clienta: "por defecto que se vea la hora
    real" — el checkbox nuevo arranca SIN marcar (hora real visible en
    el PDF) para un profesional recién creado."""
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    assert dialogo._entradas["OcultarHoraLiberacionPdf"].isChecked() is False
    assert dialogo.valores()["OcultarHoraLiberacionPdf"] == 0


def test_ocultar_hora_liberacion_pdf_se_guarda_al_tildarlo(qtbot, conn):
    """Pedido explícito de la clienta: "si pongo el check activo esa
    diferencia [ocultar la hora real] a aplicar en el PDF" — el valor
    tildado se persiste como cualquier otro campo del CRUD genérico."""
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    dialogo._entradas["OcultarHoraLiberacionPdf"].setChecked(True)
    assert dialogo.valores()["OcultarHoraLiberacionPdf"] == 1


def test_editar_profesional_con_ocultar_hora_liberacion_cargado_precarga_tildado(qtbot, conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", OcultarHoraLiberacionPdf=1,
    )
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, pantalla.crud_profesionales.campos, "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    assert dialogo._entradas["OcultarHoraLiberacionPdf"].isChecked() is True


def test_ocultar_condiciones_vacaciones_licencias_pdf_arranca_destildado_en_un_alta_nueva(qtbot, conn):
    """Pedido explícito de la clienta: "por defecto" los 21 puntos de
    Condiciones y normas se ven completos — el checkbox nuevo arranca
    SIN marcar para un profesional recién creado."""
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    assert dialogo._entradas["OcultarCondicionesVacacionesLicenciasPdf"].isChecked() is False
    assert dialogo.valores()["OcultarCondicionesVacacionesLicenciasPdf"] == 0


def test_ocultar_condiciones_vacaciones_licencias_pdf_se_guarda_al_tildarlo(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    dialogo._entradas["OcultarCondicionesVacacionesLicenciasPdf"].setChecked(True)
    assert dialogo.valores()["OcultarCondicionesVacacionesLicenciasPdf"] == 1


def test_editar_profesional_con_ocultar_condiciones_vacaciones_licencias_cargado_precarga_tildado(qtbot, conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", OcultarCondicionesVacacionesLicenciasPdf=1,
    )
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, pantalla.crud_profesionales.campos, "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    assert dialogo._entradas["OcultarCondicionesVacacionesLicenciasPdf"].isChecked() is True


def test_tratamiento_ofrece_los_ya_usados_aunque_la_profesion_no_tenga_desplegable(qtbot, conn):
    """Bug reportado por la clienta ("no despliega el menú de los
    tratamientos"): `opciones_tratamiento` solo devuelve algo para
    Fonoaudiología/Psicopedagogía — para el resto de las profesiones el
    desplegable quedaba vacío. Ahora siempre suma, además, cualquier
    Tratamiento ya usado en algún profesional del sistema."""
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido, Tratamiento) VALUES ('R', 'Pérez', 'Dr.')")
    conn.commit()
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    combo = dialogo._entradas["Tratamiento"]
    opciones = [combo.itemText(i) for i in range(combo.count())]
    assert "Dr." in opciones


def test_cabeza_de_equipo_tiene_busqueda_habilitada_y_formato_canonico(qtbot, conn):
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido, IdCodigo) VALUES ('R', 'Gómez', 'R1')")
    conn.commit()
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    combo = dialogo._entradas["ProfesionalCabezaEquipo"]
    assert combo.isEditable() is True
    assert combo.completer() is not None
    # Índice 0 es "(Sin cabeza de equipo)" (ver _opciones_cabeza_equipo) —
    # el combo ya no arranca con algún profesional real preseleccionado.
    assert combo.itemText(0) == "(Sin cabeza de equipo)"
    assert combo.itemText(1) == "R1 - Gómez"


# ---------------------------------------------- categoría C: requeridos distintos (pedido de la clienta)

def test_categoria_c_no_exige_apellido_pero_si_nombre_profesion_y_fecha_contacto(qtbot, conn):
    from PySide6.QtCore import QDate

    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    id_psicologia = obtener_repositorio(conn, "Profesion").listar(Nombre="Psicología")[0]["IdProfesion"]
    combo_categoria = dialogo._entradas["CategoriaProfesional"]
    combo_categoria.setCurrentIndex(combo_categoria.findData("C"))
    dialogo._entradas["NombrePila"].setText("Juan")
    dialogo._entradas["IdProfesion"].setCurrentIndex(dialogo._entradas["IdProfesion"].findData(id_psicologia))
    dialogo._entradas["FechaContacto"].setDate(QDate(2026, 10, 30))

    dialogo._validar_y_aceptar()
    assert dialogo.result() == QDialog.DialogCode.Accepted
    valores = dialogo.valores()
    assert valores["Apellido"] is None
    assert valores["NombrePila"] == "Juan"
    assert valores["FechaContacto"] == "2026-10-30"


def test_categoria_c_bloquea_si_falta_nombre(qtbot, conn):
    from PySide6.QtCore import QDate

    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    id_psicologia = obtener_repositorio(conn, "Profesion").listar(Nombre="Psicología")[0]["IdProfesion"]
    combo_categoria = dialogo._entradas["CategoriaProfesional"]
    combo_categoria.setCurrentIndex(combo_categoria.findData("C"))
    dialogo._entradas["IdProfesion"].setCurrentIndex(dialogo._entradas["IdProfesion"].findData(id_psicologia))
    dialogo._entradas["FechaContacto"].setDate(QDate(2026, 10, 30))

    dialogo._validar_y_aceptar()
    assert dialogo.result() != QDialog.DialogCode.Accepted


def test_categoria_c_bloquea_si_falta_profesion(qtbot, conn):
    from PySide6.QtCore import QDate

    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    combo_categoria = dialogo._entradas["CategoriaProfesional"]
    combo_categoria.setCurrentIndex(combo_categoria.findData("C"))
    dialogo._entradas["NombrePila"].setText("Juan")
    dialogo._entradas["FechaContacto"].setDate(QDate(2026, 10, 30))

    dialogo._validar_y_aceptar()
    assert dialogo.result() != QDialog.DialogCode.Accepted


def test_categoria_c_bloquea_si_falta_fecha_contacto(qtbot, conn):
    """Fecha de contacto arranca en la fecha de hoy (`default_hoy`,
    pedido aparte de la clienta) — para ejercitar el caso "vacío" hay
    que vaciarla a mano al sentinel "(sin fecha)", el mismo que puede
    dejar un operador que de verdad no quiera cargar ninguna."""
    from app.gui.crud_generico import _FECHA_SIN_DATO

    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    id_psicologia = obtener_repositorio(conn, "Profesion").listar(Nombre="Psicología")[0]["IdProfesion"]
    combo_categoria = dialogo._entradas["CategoriaProfesional"]
    combo_categoria.setCurrentIndex(combo_categoria.findData("C"))
    dialogo._entradas["NombrePila"].setText("Juan")
    dialogo._entradas["IdProfesion"].setCurrentIndex(dialogo._entradas["IdProfesion"].findData(id_psicologia))
    dialogo._entradas["FechaContacto"].setDate(_FECHA_SIN_DATO)

    dialogo._validar_y_aceptar()
    assert dialogo.result() != QDialog.DialogCode.Accepted


def test_categoria_distinta_de_c_sigue_exigiendo_apellido(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)  # categoría por defecto: R

    dialogo._validar_y_aceptar()
    assert dialogo.result() != QDialog.DialogCode.Accepted

    dialogo._entradas["Apellido"].setText("Gómez")
    dialogo._validar_y_aceptar()
    assert dialogo.result() == QDialog.DialogCode.Accepted


def test_asteriscos_de_requeridos_cambian_con_la_categoria(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)  # categoría por defecto: R
    assert dialogo._etiquetas["Apellido"].text() == "Apellido *"
    assert dialogo._etiquetas["NombrePila"].text() == "Nombre"
    assert dialogo._etiquetas["IdProfesion"].text() == "Profesión"
    assert dialogo._etiquetas["FechaContacto"].text() == "Fecha de contacto"
    assert dialogo._etiquetas["ProfesionalCabezaEquipo"].text() == "Cabeza de equipo"

    combo_categoria = dialogo._entradas["CategoriaProfesional"]
    combo_categoria.setCurrentIndex(combo_categoria.findData("C"))
    assert dialogo._etiquetas["Apellido"].text() == "Apellido"
    assert dialogo._etiquetas["NombrePila"].text() == "Nombre *"
    assert dialogo._etiquetas["IdProfesion"].text() == "Profesión *"
    assert dialogo._etiquetas["FechaContacto"].text() == "Fecha de contacto *"

    combo_categoria.setCurrentIndex(combo_categoria.findData("E"))
    assert dialogo._etiquetas["ProfesionalCabezaEquipo"].text() == "Cabeza de equipo *"


def test_fecha_contacto_es_date_edit_formato_sin_dia_de_semana(qtbot, conn):
    from PySide6.QtCore import QDate

    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    dialogo._entradas["FechaContacto"].setDate(QDate(2026, 10, 30))
    assert dialogo._entradas["FechaContacto"].text() == "30-10-2026"
    dialogo._entradas["Apellido"].setText("Gómez")
    assert dialogo.valores()["FechaContacto"] == "2026-10-30"


def test_fecha_contacto_arranca_en_la_fecha_de_hoy_en_un_alta_nueva(qtbot, conn):
    """Pedido explícito de la clienta: a diferencia de otros campos
    fecha opcionales (ej. Fecha de nacimiento, que arranca en "(sin
    fecha)"), Fecha de contacto arranca pre-cargada con la fecha de
    hoy — sigue siendo editable/vaciable como cualquier campo opcional,
    solo cambia el valor inicial (`Campo.default_hoy`)."""
    from PySide6.QtCore import QDate

    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    assert dialogo._entradas["FechaContacto"].date() == QDate.currentDate()
    dialogo._entradas["Apellido"].setText("Gómez")
    assert dialogo.valores()["FechaContacto"] == QDate.currentDate().toString("yyyy-MM-dd")


def test_fecha_contacto_ya_cargada_se_precarga_y_no_la_pisa_la_de_hoy(qtbot, conn):
    id_prof = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido, FechaContacto) VALUES ('R', 'Gómez', '2020-01-15')"
    ).lastrowid
    conn.commit()
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    from PySide6.QtCore import QDate

    assert dialogo._entradas["FechaContacto"].date() == QDate(2020, 1, 15)
    assert dialogo.valores()["FechaContacto"] == "2020-01-15"


def test_fecha_nacimiento_calendario_arranca_30_anios_atras_en_un_alta_nueva(qtbot, conn):
    """Reemplaza al viejo pedido de "que el año arranque en el 2000"
    (`anio_calendario_inicial`, que solo reposicionaba el popup sin
    precargar ningún valor real) — pedido más reciente y explícito de
    la clienta: "al agregar un registro... que la fecha seleccionada
    por defecto sea 30 años anterior al día en curso" — acá el campo
    YA arranca con ese valor concreto (`default_hace_anios=30`), así
    que el popup del calendario cae solo en ese mismo año, sin
    necesitar `anio_calendario_inicial` (que se saca de este campo)."""
    from PySide6.QtCore import QDate
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    entrada = dialogo._entradas["FechaNacimiento"]
    esperado = QDate.currentDate().addYears(-30)
    assert entrada.date() == esperado
    assert entrada.calendarWidget().yearShown() == esperado.year()
    assert entrada.calendarWidget().monthShown() == esperado.month()


def test_fecha_nacimiento_ya_cargada_no_usa_el_default_de_30_anios(qtbot, conn):
    id_prof = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido, FechaNacimiento) VALUES ('R', 'Gómez', '1985-06-20')"
    ).lastrowid
    conn.commit()
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    from PySide6.QtCore import QDate

    assert dialogo._entradas["FechaNacimiento"].date() == QDate(1985, 6, 20)


# ---------------------------------------------- cabeza de equipo: solo seleccionable para categoría E

def test_cabeza_de_equipo_deshabilitado_por_defecto(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)  # categoría por defecto: R
    combo = dialogo._entradas["ProfesionalCabezaEquipo"]
    assert combo.isEnabled() is False
    assert combo.currentData() is None


def test_cabeza_de_equipo_se_habilita_solo_con_categoria_e_y_se_resetea_al_salir(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    combo_categoria = dialogo._entradas["CategoriaProfesional"]
    combo = dialogo._entradas["ProfesionalCabezaEquipo"]

    combo_categoria.setCurrentIndex(combo_categoria.findData("E"))
    assert combo.isEnabled() is True

    combo_categoria.setCurrentIndex(combo_categoria.findData("C"))
    assert combo.isEnabled() is False
    assert combo.currentData() is None


def test_editar_profesional_e_existente_abre_con_cabeza_de_equipo_habilitada_y_cargada(qtbot, conn):
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Cabeza")
    id_e = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="E", Apellido="Del equipo", ProfesionalCabezaEquipo=id_r,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_e)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)

    combo = dialogo._entradas["ProfesionalCabezaEquipo"]
    assert combo.isEnabled() is True
    assert combo.currentData() == id_r


# ----------------------------------------------- Facturación mensual: 3 campos nuevos

def test_incluir_listado_facturacion_destildado_por_defecto_deshabilita_los_otros_dos(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    assert dialogo._entradas["IncluirListadoFacturacion"].isChecked() is False
    assert dialogo._entradas["PeriodoAListar"].isEnabled() is False
    assert dialogo._entradas["ConceptoAFacturar"].isEnabled() is False


def test_tildar_incluir_listado_facturacion_habilita_periodo_y_concepto(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    dialogo._entradas["IncluirListadoFacturacion"].setChecked(True)
    assert dialogo._entradas["PeriodoAListar"].isEnabled() is True
    assert dialogo._entradas["ConceptoAFacturar"].isEnabled() is True

    dialogo._entradas["IncluirListadoFacturacion"].setChecked(False)
    assert dialogo._entradas["PeriodoAListar"].isEnabled() is False
    assert dialogo._entradas["ConceptoAFacturar"].isEnabled() is False


def test_editar_profesional_con_listado_facturacion_tildado_abre_habilitado_y_cargado(qtbot, conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Anterior",
        ConceptoAFacturar="Servicios profesionales período {mm-yyyy}",
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)

    assert dialogo._entradas["IncluirListadoFacturacion"].isChecked() is True
    assert dialogo._entradas["PeriodoAListar"].isEnabled() is True
    assert dialogo._entradas["PeriodoAListar"].currentData() == "Anterior"
    assert dialogo._entradas["ConceptoAFacturar"].isEnabled() is True
    assert dialogo._entradas["ConceptoAFacturar"].toPlainText() == "Servicios profesionales período {mm-yyyy}"


def test_concepto_a_facturar_tiene_boton_de_variable_mm_yyyy(qtbot, conn):
    """Pedido explícito de la clienta: el texto "puede tener como
    variables el período, por ejemplo el texto diría 'Servicios
    profesionales período {mm-yyyy}'" — mismo mecanismo de botones de
    variable ya usado en Mensajes predefinidos (`Campo.variables`)."""
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    botones = [b for b in dialogo.findChildren(QPushButton) if b.text() == "{mm-yyyy}"]
    assert len(botones) == 1


def test_guardar_persiste_los_tres_campos_nuevos(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    dialogo._entradas["IncluirListadoFacturacion"].setChecked(True)
    dialogo._entradas["PeriodoAListar"].setCurrentIndex(dialogo._entradas["PeriodoAListar"].findData("Actual"))
    dialogo._entradas["ConceptoAFacturar"].setPlainText("Servicios profesionales período {mm-yyyy}")

    valores = dialogo.valores()
    assert valores["IncluirListadoFacturacion"] == 1
    assert valores["PeriodoAListar"] == "Actual"
    assert valores["ConceptoAFacturar"] == "Servicios profesionales período {mm-yyyy}"


def test_dialogo_saldo_actual_muestra_el_combinado_sin_fila_de_saldo_total(qtbot, conn):
    """Redefinición completa del modelo de saldos (pedido explícito de la
    clienta, caso testigo Vanesa Moreno — ver CLAUDE.md): maneja/ve DOS
    saldos nada más. "Saldo cuenta actual" pasa a MOSTRAR/EDITAR el
    combinado (anterior + lo propio del período en curso) en vez del
    bucket crudo solo — ya no hace falta la tercera fila "Saldo total"
    de solo lectura de una ronda anterior (se sacó)."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Icutza", SaldoCuentaActual=207292, SaldoCuentaAnterior=81236,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)

    assert float(dialogo._entradas["SaldoCuentaActual"].text()) == pytest.approx(288528)
    assert float(dialogo._entradas["SaldoCuentaAnterior"].text()) == pytest.approx(81236)

    formulario_layout = dialogo.findChild(QFormLayout)
    etiquetas = []
    for i in range(formulario_layout.rowCount()):
        item = formulario_layout.itemAt(i, QFormLayout.ItemRole.LabelRole)
        if item is not None:
            etiquetas.append(item.widget().text())
    assert "Saldo total" not in etiquetas


def test_al_editar_saldo_anterior_el_combinado_lo_sigue_en_vivo(qtbot, conn):
    """Bug real reportado por la clienta (casos testigo R81 Matesanz/R2
    Portillo): corregir "Saldo cuenta anterior" en el diálogo dejaba
    "Saldo cuenta actual" (el combinado) con el valor viejo, calculado
    solo al abrir — confirma que ahora lo sigue en vivo, por la misma
    diferencia, mientras el operador no toque el combinado a mano."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Matesanz", SaldoCuentaActual=207292, SaldoCuentaAnterior=81236,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)
    assert float(dialogo._entradas["SaldoCuentaActual"].text()) == pytest.approx(288528)

    dialogo._entradas["SaldoCuentaAnterior"].setText("39012")
    dialogo._entradas["SaldoCuentaAnterior"].editingFinished.emit()

    assert float(dialogo._entradas["SaldoCuentaActual"].text()) == pytest.approx(246304)


def test_editar_saldo_anterior_sin_tocar_el_combinado_preserva_el_bucket_del_periodo_en_curso(qtbot, conn):
    """Punta a punta del mismo caso: corregir solo "Saldo cuenta
    anterior" y guardar sin tocar el combinado tiene que dejar el
    bucket crudo del período en curso (`SaldoCuentaActual`) EXACTAMENTE
    como estaba — antes de este fix, esa diferencia se le sumaba de
    más por error."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Matesanz", SaldoCuentaActual=207292, SaldoCuentaAnterior=81236,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)

    dialogo._entradas["SaldoCuentaAnterior"].setText("39012")
    dialogo._entradas["SaldoCuentaAnterior"].editingFinished.emit()

    valores = _al_guardar_profesional(dialogo.valores(), registro, conn)

    assert valores["SaldoCuentaAnterior"] == pytest.approx(39012)
    assert valores["SaldoCuentaActual"] == pytest.approx(207292)  # bucket del período en curso intacto


def test_dialogo_saldo_actual_de_un_profesional_nuevo_arranca_en_cero(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    assert float(dialogo._entradas["SaldoCuentaActual"].text()) == pytest.approx(0)
    assert dialogo._entradas["SaldoCuentaAnterior"].text().strip() == ""


def test_dialogo_saldo_actual_de_un_a_muestra_el_calculo_en_vivo_no_el_bucket_crudo(qtbot, conn):
    """Bug real reportado por la clienta (caso A19 Marcela La Regina, ver
    CLAUDE.md): para categoría A nada acredita nunca el bucket crudo
    `SaldoCuentaActual` (no hay liquidación mensual propia) — el diálogo
    sumaba ese bucket crudo (obsoleto) con el Anterior, dando un número
    distinto al que mostraba Centro de mensajería (que sí usa el cálculo
    en vivo, `movimiento_periodo_aislada`). Acá se repite el mismo
    escenario con una reserva aislada pendiente y un bucket crudo
    desactualizado, y el diálogo tiene que mostrar el valor EN VIVO."""
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="PB")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraAisladaActual=163540,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="A", Apellido="La Regina",
        # Bucket crudo desactualizado (nada lo toca nunca para un A) —
        # si el diálogo lo usara, daría un combinado distinto al real.
        SaldoCuentaActual=0, SaldoCuentaAnterior=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha=f"{periodo_actual(conn)}-10",
        HoraInicio=10, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)

    assert float(dialogo._entradas["SaldoCuentaActual"].text()) == pytest.approx(163540)


def test_al_guardar_un_a_sin_tocar_nada_no_pregunta_ni_pisa_el_bucket_crudo(conn, monkeypatch):
    """Mismo caso que el anterior, pero guardando sin tocar nada: como el
    combinado mostrado (el cálculo en vivo) no coincide con el bucket
    crudo persistido, comparar "bucket derivado vs. bucket original" en
    `_al_guardar_profesional` dispararía la alerta en falso y pisaría el
    bucket crudo con el valor en vivo con solo abrir y guardar — bug real
    reportado por la clienta. La comparación correcta es "combinado
    mostrado vs. combinado ingresado", no los buckets derivados."""
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="PB")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraAisladaActual=163540,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="A", Apellido="La Regina", SaldoCuentaActual=0, SaldoCuentaAnterior=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha=f"{periodo_actual(conn)}-10",
        HoraInicio=10, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)

    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: preguntas.append(a) or QMessageBox.StandardButton.No),
    )
    # Mismo combinado que se mostraría al abrir el diálogo (163540, el
    # cálculo en vivo) — el operador no tocó nada.
    valores = {"SaldoCuentaActual": 163540.0, "SaldoCuentaAnterior": 0.0}
    resultado = _al_guardar_profesional(valores, registro, conn)

    assert preguntas == []
    assert resultado["SaldoCuentaActual"] == pytest.approx(0)  # el bucket crudo queda tal cual estaba


def test_al_guardar_profesional_de_r_a_x_revierte_el_recargo_pendiente(conn, monkeypatch):
    """Pedido explícito de la clienta (caso testigo X39 Casagrande): si
    la última liquidación emitida del período (todavía sin enviar) ya
    le acreditó un recargo por saldo atrasado, pasar el profesional de
    R a X tiene que revertir ese importe del saldo antes de guardar —
    ese recargo es exclusivo de categoría R."""
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a)))
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, ToleranciaDeudaDescuento=500, PorcentajeAjusteSaldoAtrasado=3,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Casagrande", SaldoCuentaAnterior=42224,
    )
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=periodo_actual(conn))
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    recargo_ya_acreditado = registro["SaldoCuentaActual"]
    assert recargo_ya_acreditado == pytest.approx(42224 * 0.03)
    # El combinado que vería el operador al abrir el diálogo, sin tocar
    # ningún campo de saldo a mano — solo cambia la Categoría.
    valores = {
        "CategoriaProfesional": "X",
        "SaldoCuentaActual": registro["SaldoCuentaAnterior"] + recargo_ya_acreditado,
        "SaldoCuentaAnterior": registro["SaldoCuentaAnterior"],
    }

    resultado = _al_guardar_profesional(valores, registro, conn)

    assert resultado["SaldoCuentaActual"] == pytest.approx(0, abs=0.01)
    assert avisos  # se avisó el revert


def test_al_guardar_profesional_de_r_a_x_no_toca_nada_si_la_liquidacion_ya_se_envio(conn, monkeypatch):
    """El recargo ya quedó comunicado en un documento real enviado — no
    se revierte en silencio."""
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a)))
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, ToleranciaDeudaDescuento=500, PorcentajeAjusteSaldoAtrasado=3,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Casagrande", SaldoCuentaAnterior=42224,
    )
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=periodo_actual(conn))
    marcar_estado_envio(conn, id_profesional=id_prof, periodo=periodo_actual(conn), enviada=True)
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    valores = {
        "CategoriaProfesional": "X",
        "SaldoCuentaActual": registro["SaldoCuentaAnterior"] + registro["SaldoCuentaActual"],
        "SaldoCuentaAnterior": registro["SaldoCuentaAnterior"],
    }

    resultado = _al_guardar_profesional(valores, registro, conn)

    assert resultado["SaldoCuentaActual"] == pytest.approx(registro["SaldoCuentaActual"])
    assert avisos == []


def test_sugerencia_de_codigo_se_actualiza_al_cambiar_categoria(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    combo_categoria = dialogo._entradas["CategoriaProfesional"]
    combo_categoria.setCurrentIndex(combo_categoria.findData("X"))
    assert dialogo._entradas["IdCodigo"].text() == "X1"


def test_campo_codigo_es_de_solo_lectura(qtbot, conn):
    """Ronda de validaciones de categoría, pedido explícito de la
    clienta: el código deja de ser editable a mano — lo decide
    únicamente la Categoría elegida (ver `_al_abrir_dialogo`)."""
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    assert dialogo._entradas["IdCodigo"].isReadOnly() is True


def test_editar_profesional_sin_cambiar_categoria_conserva_el_codigo_real(qtbot, conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IdCodigo="R7",
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)
    assert dialogo._entradas["IdCodigo"].text() == "R7"


def test_editar_profesional_cambiando_categoria_reasigna_el_codigo_mas_bajo_disponible(qtbot, conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IdCodigo="R7",
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)
    combo_categoria = dialogo._entradas["CategoriaProfesional"]

    combo_categoria.setCurrentIndex(combo_categoria.findData("X"))
    assert dialogo._entradas["IdCodigo"].text() == "X1"

    # Volver a la categoría original restaura el código real de antes,
    # en vez de dejar la última sugerencia pisada.
    combo_categoria.setCurrentIndex(combo_categoria.findData("R"))
    assert dialogo._entradas["IdCodigo"].text() == "R7"


# ---------------------------------------------- validaciones de categoría (al_guardar)

def test_al_guardar_rechaza_categoria_e_sin_cabeza_de_equipo(conn):
    valores = {"CategoriaProfesional": "E", "ProfesionalCabezaEquipo": None}
    assert _al_guardar_profesional(valores, None, conn) is None


def test_al_guardar_rechaza_categoria_e_con_cabeza_que_no_es_r(conn):
    id_b = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="B", Apellido="Sin liquidación")
    valores = {"CategoriaProfesional": "E", "ProfesionalCabezaEquipo": id_b}
    assert _al_guardar_profesional(valores, None, conn) is None


def test_al_guardar_acepta_categoria_e_con_cabeza_r_valida(conn):
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Cabeza")
    valores = {"CategoriaProfesional": "E", "ProfesionalCabezaEquipo": id_r}
    assert _al_guardar_profesional(valores, None, conn) == valores


def test_al_guardar_no_bloquea_categorias_distintas_de_e_ni_cambios_de_r_sin_equipo(conn):
    """Crear o editar cualquier profesional que no sea E, o un R sin
    ningún E vinculado, nunca pasa por ninguno de los dos guardarraíles
    — `al_guardar` devuelve `valores` tal cual."""
    valores = {"CategoriaProfesional": "A"}
    assert _al_guardar_profesional(valores, None, conn) == valores

    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Solo")
    registro = obtener_repositorio(conn, "Profesional").obtener(id_r)
    valores_x = {"CategoriaProfesional": "X"}
    assert _al_guardar_profesional(valores_x, registro, conn) == valores_x


def test_al_guardar_bloquea_cambiar_categoria_de_r_con_equipo_e_vinculado(conn):
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Cabeza")
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="E", Apellido="Del equipo", ProfesionalCabezaEquipo=id_r,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_r)
    valores = {"CategoriaProfesional": "X"}
    assert _al_guardar_profesional(valores, registro, conn) is None

    # El bloqueo es real: la categoría del R no se tocó.
    assert obtener_repositorio(conn, "Profesional").obtener(id_r)["CategoriaProfesional"] == "R"


def test_al_guardar_permite_guardar_el_mismo_r_sin_cambiar_su_categoria(conn):
    """Guardar cualquier otro campo de un R con equipo, SIN tocar su
    Categoría, no dispara el bloqueo — `valores["CategoriaProfesional"]`
    sigue siendo "R", igual que `registro`."""
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Cabeza")
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="E", Apellido="Del equipo", ProfesionalCabezaEquipo=id_r,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_r)
    valores = {"CategoriaProfesional": "R", "Apellido": "Cabeza de equipo"}
    assert _al_guardar_profesional(valores, registro, conn) == valores


def test_al_guardar_bloquea_cambiar_categoria_de_r_con_plan_de_pagos_activo(conn):
    """Pedido explícito de la clienta (caso real: profesional que pasa a
    X con dos cuotas pendientes de un plan de pagos): cambiarle la
    categoría a un R con un `PlanPago` Activo se bloquea — primero hay
    que cancelarlo (desde "Registrar pagos") para que las cuotas
    pendientes pasen a `SaldoCuentaAnterior`, el saldo de cuenta propia
    que sigue existiendo para cualquier categoría."""
    from app.negocio.pagos import crear_plan_pago

    id_r = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Con plan", SaldoCuentaAnterior=10000,
    )
    crear_plan_pago(conn, id_profesional=id_r, monto_refinanciado=10000, cantidad_cuotas=2)
    registro = obtener_repositorio(conn, "Profesional").obtener(id_r)
    valores = {"CategoriaProfesional": "X"}

    assert _al_guardar_profesional(valores, registro, conn) is None
    # El bloqueo es real: la categoría del R no se tocó.
    assert obtener_repositorio(conn, "Profesional").obtener(id_r)["CategoriaProfesional"] == "R"


def test_al_guardar_permite_cambiar_categoria_de_r_luego_de_cancelar_el_plan_de_pagos(conn):
    """Una vez cancelado el plan (con `pagos.cancelar_plan`, el camino ya
    existente para volcar las cuotas pendientes al saldo general), el
    cambio de categoría queda permitido sin más trámite."""
    from app.negocio.pagos import cancelar_plan, crear_plan_pago

    id_r = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Con plan", SaldoCuentaAnterior=10000,
    )
    id_plan = crear_plan_pago(conn, id_profesional=id_r, monto_refinanciado=10000, cantidad_cuotas=2)
    cancelar_plan(conn, id_plan)
    registro = obtener_repositorio(conn, "Profesional").obtener(id_r)
    valores = {"CategoriaProfesional": "X"}

    assert _al_guardar_profesional(valores, registro, conn) == valores


# ---------------------------------------------- saldo combinado (al_guardar)

def test_al_guardar_nuevo_profesional_vuelve_el_combinado_al_bucket_real(conn):
    """Alta nueva (`registro=None`): nunca hay ninguna liquidación que
    pueda verse afectada, así que no se pregunta nada — solo se hace la
    cuenta inversa (combinado - anterior) antes de guardar."""
    valores = {"SaldoCuentaActual": 1000.0, "SaldoCuentaAnterior": 200.0}
    resultado = _al_guardar_profesional(valores, None, conn)
    assert resultado["SaldoCuentaActual"] == pytest.approx(800)
    assert resultado["SaldoCuentaAnterior"] == pytest.approx(200)


def test_al_guardar_sin_cambiar_el_saldo_no_pregunta_nada(conn, monkeypatch):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Icutza", SaldoCuentaActual=207292, SaldoCuentaAnterior=81236,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: preguntas.append(a) or QMessageBox.StandardButton.No),
    )
    # Mismo combinado que ya tenía (288528 = 207292 + 81236) y el mismo
    # anterior: el bucket real resultante (288528 - 81236 = 207292) es
    # idéntico al que ya estaba guardado, así que no hay ningún ajuste
    # manual que avisar.
    valores = {"SaldoCuentaActual": 288528.0, "SaldoCuentaAnterior": 81236.0}
    resultado = _al_guardar_profesional(valores, registro, conn)
    assert preguntas == []
    assert resultado["SaldoCuentaActual"] == pytest.approx(207292)


def test_al_guardar_ajuste_manual_de_saldo_pregunta_y_cancela_si_se_rechaza(conn, monkeypatch):
    """Pedido explícito de la clienta: un ajuste manual al saldo (el
    combinado terminó distinto del que ya tenía el profesional) avisa
    que puede afectar la liquidación antes de guardar — si se rechaza,
    no se guarda nada."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Icutza", SaldoCuentaActual=207292, SaldoCuentaAnterior=81236,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: preguntas.append(a[2]) or QMessageBox.StandardButton.No),
    )
    valores = {"SaldoCuentaActual": 100000.0, "SaldoCuentaAnterior": 81236.0}
    assert _al_guardar_profesional(valores, registro, conn) is None
    assert len(preguntas) == 1
    assert "afectar" in preguntas[0].lower()


def test_al_guardar_ajuste_manual_de_saldo_confirmado_guarda_el_bucket_correcto(conn, monkeypatch):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Icutza", SaldoCuentaActual=207292, SaldoCuentaAnterior=81236,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    # Combinado nuevo 100000, mismo anterior 81236 -> bucket real 18764.
    valores = {"SaldoCuentaActual": 100000.0, "SaldoCuentaAnterior": 81236.0}
    resultado = _al_guardar_profesional(valores, registro, conn)
    assert resultado["SaldoCuentaActual"] == pytest.approx(18764)
    assert resultado["SaldoCuentaAnterior"] == pytest.approx(81236)


def test_al_guardar_ajuste_manual_del_anterior_tambien_pregunta(conn, monkeypatch):
    """El aviso dispara con un cambio real en CUALQUIERA de los dos
    campos reales, no solo en el bucket — tocar "Saldo cuenta anterior"
    sin tocar el combinado también cuenta como ajuste manual."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Icutza", SaldoCuentaActual=207292, SaldoCuentaAnterior=81236,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: preguntas.append(a) or QMessageBox.StandardButton.No),
    )
    valores = {"SaldoCuentaActual": 288528.0, "SaldoCuentaAnterior": 50000.0}
    assert _al_guardar_profesional(valores, registro, conn) is None
    assert len(preguntas) == 1


def test_al_guardar_sugiere_un_codigo_x_distinto_para_cada_e_del_equipo(conn, monkeypatch):
    """`sugerir_codigos_multiples` en una sola pasada: con dos E
    vinculados, el alerta tiene que sugerirles códigos X DISTINTOS
    (X1 y X2), no el mismo número repetido dos veces."""
    id_r = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Cabeza")
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="E", Apellido="Uno", IdCodigo="E1", ProfesionalCabezaEquipo=id_r,
    )
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="E", Apellido="Dos", IdCodigo="E2", ProfesionalCabezaEquipo=id_r,
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_r)

    mensajes = []
    monkeypatch.setattr(
        QMessageBox, "warning",
        staticmethod(lambda *a, **k: mensajes.append(a[-1]) or QMessageBox.StandardButton.Ok),
    )

    assert _al_guardar_profesional({"CategoriaProfesional": "X"}, registro, conn) is None
    assert len(mensajes) == 1
    assert "X1" in mensajes[0]
    assert "X2" in mensajes[0]


def test_nuevo_profesional_pre_completa_tratamiento(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    combo_profesion = dialogo._entradas["IdProfesion"]
    id_psicologia = obtener_repositorio(conn, "Profesion").listar(Nombre="Psicología")[0]["IdProfesion"]
    combo_profesion.setCurrentIndex(combo_profesion.findData(id_psicologia))
    combo_sexo = dialogo._entradas["Sexo"]
    combo_sexo.setCurrentIndex(combo_sexo.findData("Masculino"))
    assert dialogo._entradas["Tratamiento"].currentText() == "Lic."


def test_tratamiento_ofrece_desplegable_para_fonoaudiologia(qtbot, conn):
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    combo_profesion = dialogo._entradas["IdProfesion"]
    id_fono = obtener_repositorio(conn, "Profesion").listar(Nombre="Fonoaudiología")[0]["IdProfesion"]
    combo_profesion.setCurrentIndex(combo_profesion.findData(id_fono))
    combo_sexo = dialogo._entradas["Sexo"]
    combo_sexo.setCurrentIndex(combo_sexo.findData("Femenino"))

    combo_tratamiento = dialogo._entradas["Tratamiento"]
    opciones = [combo_tratamiento.itemText(i) for i in range(combo_tratamiento.count())]
    assert opciones == ["Fga.", "Lic."]
    assert combo_tratamiento.currentText() == "Fga."


def test_editar_profesional_repuebla_desplegable_tratamiento_sin_perder_valor(qtbot, conn):
    id_fono = obtener_repositorio(conn, "Profesion").listar(Nombre="Fonoaudiología")[0]["IdProfesion"]
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Pérez", IdProfesion=id_fono, Sexo="Femenino", Tratamiento="Lic.",
    )
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)

    combo_tratamiento = dialogo._entradas["Tratamiento"]
    opciones = [combo_tratamiento.itemText(i) for i in range(combo_tratamiento.count())]
    assert opciones == ["Fga.", "Lic."]
    assert combo_tratamiento.currentText() == "Lic."


def test_editar_desde_pantalla_invoca_al_abrir_dialogo(qtbot, conn, monkeypatch):
    """El hook de Profesionales debe engancharse también al editar (no
    solo al crear), para repoblar el desplegable de Tratamiento."""
    id_fono = obtener_repositorio(conn, "Profesion").listar(Nombre="Fonoaudiología")[0]["IdProfesion"]
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Pérez", IdProfesion=id_fono, Sexo="Femenino", Tratamiento="Lic.",
    )
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)

    opciones_vistas = []

    def _exec_falso(self, *a, **k):
        opciones_vistas.extend(
            self._entradas["Tratamiento"].itemText(i) for i in range(self._entradas["Tratamiento"].count())
        )
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _exec_falso)
    pantalla.crud_profesionales._editar()

    assert opciones_vistas == ["Fga.", "Lic."]


def test_cuit_se_normaliza_al_guardar(qtbot, conn):
    """Pedido explícito de la clienta: el CUIT se guarda con guiones,
    sin importar si se tipeó con o sin ellos."""
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Nuevo registro")
    qtbot.addWidget(dialogo)
    dialogo._entradas["Apellido"].setText("Gómez")
    dialogo._entradas["CUIT"].setText("20123456789")
    assert dialogo.valores()["CUIT"] == "20-12345678-9"


def test_nombre_completo_se_puede_cargar_y_editar_a_mano(qtbot, conn):
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Nuevo registro")
    qtbot.addWidget(dialogo)
    dialogo._entradas["Apellido"].setText("Gómez")
    dialogo._entradas["NombreCompleto"].setText("Gómez, Juan Carlos")
    assert dialogo.valores()["NombreCompleto"] == "Gómez, Juan Carlos"

    id_prof = obtener_repositorio(conn, "Profesional").crear(**dialogo.valores())
    assert obtener_repositorio(conn, "Profesional").obtener(id_prof)["NombreCompleto"] == "Gómez, Juan Carlos"

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    dialogo_edicion = _DialogoRegistro(conn, pantalla.crud_profesionales.campos, "Editar registro", registro=obtener_repositorio(conn, "Profesional").obtener(id_prof))
    qtbot.addWidget(dialogo_edicion)
    dialogo_edicion._entradas["NombreCompleto"].setText("Gómez, Juan C.")
    assert dialogo_edicion.valores()["NombreCompleto"] == "Gómez, Juan C."


def test_cambiar_codigo_registra_historial_y_renombra_carpeta(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3",
    )
    # Carpeta "{código} - {apellido}" (sin Tratamiento/NombrePila cargados
    # en este profesional de prueba) — ver `nombre_carpeta_profesional`.
    (tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos").mkdir(parents=True)
    (tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "2026-08 - Liquidación Ramos.pdf").write_text("x")
    conn.commit()

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    fila = next(i for i in range(pantalla.crud_profesionales.tabla_widget.rowCount()) if pantalla.crud_profesionales.tabla_widget.item(i, 3).text() == "Ramos")
    pantalla.crud_profesionales.tabla_widget.selectRow(fila)

    def _dialogo_cambia_codigo(self, *a, **k):
        # El código ya no se tipea a mano (pasó a solo lectura, ver
        # `_al_abrir_dialogo`) — cambiar la Categoría ya dispara sola la
        # reasignación al código más bajo disponible de la nueva
        # categoría ("X1", sin ningún otro X cargado en esta base).
        self._entradas["CategoriaProfesional"].setCurrentIndex(self._entradas["CategoriaProfesional"].findData("X"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _dialogo_cambia_codigo)
    pantalla.crud_profesionales._editar()

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["CategoriaProfesional"] == "X"
    assert profesional["IdCodigo"] == "X1"

    historial = conn.execute("SELECT * FROM HistorialCodigo WHERE IdProfesional = ?", (id_prof,)).fetchone()
    assert historial["CodigoAnterior"] == "R3"
    assert historial["CodigoNuevo"] == "X1"

    # Este profesional no tiene Profesión cargada — el combo "Profesión"
    # arranca en "(Sin profesión)" (ver `_opciones_profesion`, antes sin
    # opción en blanco: antes de ese fix quedaba con la primera profesión
    # real preseleccionada, "Coaching", y de ahí colaba un Tratamiento
    # "Coach" fantasma que el profesional nunca eligió), así que
    # "Tratamiento" no tiene nada para sugerir y la carpeta nueva queda
    # sin ese prefijo.
    assert (tmp_path / "Sistema DF" / "Profesionales" / "X1 - Ramos" / "2026-08 - Liquidación Ramos.pdf").exists()
    assert not (tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos").exists()


def test_editar_plazo_pago_extendido_regenera_liquidacion_enviada(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: modificar el plazo de pago extendido
    (o su día de reactivación automática) de un profesional tiene que
    regenerar sola la liquidación del período en curso si ya estaba
    Enviada — mismo criterio que Vacaciones/Licencias/Cargos especiales
    (`regenerar_si_corresponde`)."""
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,))
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraRegularActual) VALUES (?, 1, 1000)",
        (id_unidad,),
    )
    id_consultorio = conn.execute("SELECT IdConsultorio FROM Consultorio").fetchone()["IdConsultorio"]
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3",
    )
    conn.execute(
        "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, VigenciaInicio) "
        "VALUES (?, ?, 'Lunes', 9, 12, '2020-01-01')",
        (id_profesional, id_consultorio),
    )
    conn.commit()

    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    fila = next(
        i for i in range(pantalla.crud_profesionales.tabla_widget.rowCount())
        if pantalla.crud_profesionales.tabla_widget.item(i, 3).text() == "Ramos"
    )
    pantalla.crud_profesionales.tabla_widget.selectRow(fila)

    def _dialogo_agrega_plazo(self, *a, **k):
        from PySide6.QtCore import QDate

        self._entradas["PlazoPagoExtendido"].setDate(QDate(2026, 12, 31))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _dialogo_agrega_plazo)
    pantalla.crud_profesionales._editar()

    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 2
    ultima = max(emisiones, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"


def test_plazo_pago_extendido_es_un_selector_de_fecha(qtbot, conn):
    """Bug real reportado por la clienta (caso R26 Amato): el campo era
    texto libre — tipear "7" (pensando en "7 días") no hacía match con
    ninguna fecha real (`date.fromisoformat` tiraba `ValueError`), nunca
    activaba violeta, y el próximo refresco de Centro de mensajería
    (`limpiar_plazos_vencidos_o_regularizados`, que trata "no vigente"
    como "hay que borrar el plazo") lo vaciaba solo — daba la sensación
    de que el campo "se borraba sin motivo". Ahora es un `QDateEdit`
    (mismo widget que "Fecha de contacto") — ya no se puede cargar nada
    que no sea una fecha real. El sentinel "(sin fecha)" sigue
    disponible (se puede volver a él a mano, ver test siguiente) aunque
    `_al_abrir_dialogo` ya no deje el campo ahí por defecto (pedido
    posterior de la clienta: arranca en el día 7 del período operativo,
    ver `test_plazo_pago_extendido_arranca_en_el_dia_7_del_periodo_
    operativo`)."""
    from PySide6.QtWidgets import QDateEdit

    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    entrada = dialogo._entradas["PlazoPagoExtendido"]
    assert isinstance(entrada, QDateEdit)
    assert entrada.specialValueText() == "(sin fecha)"


def test_plazo_pago_extendido_arranca_en_el_dia_7_del_periodo_operativo(qtbot, conn):
    """Pedido explícito de la clienta: "que el selector de fecha del
    plazo extendido arranque a los 7 días del mes y año donde estoy
    parado" — mientras el campo no tenga ya una fecha real cargada
    (`_al_abrir_dialogo`).

    Bug real encontrado al investigar el caso Matesanz (ver CLAUDE.md):
    la implementación original hacía `entrada.setDate(...)`, que
    ESCRIBÍA esa fecha como valor real del campo — `dialogo.valores()`
    ya traía un plazo extendido sin que el operador tocara nada. Ahora
    solo se re-pagina el POPUP del calendario (mismo patrón que
    Licencias/Reservas regulares, `_FiltroCalendarioArrancaHoy`): el
    valor real del campo se queda en "(sin fecha)" hasta que el
    operador elija algo a mano — ver el test siguiente, que confirma
    justo eso."""
    from PySide6.QtGui import QShowEvent
    from PySide6.QtWidgets import QApplication

    anio, mes = (int(p) for p in periodo_actual(conn).split("-"))
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    entrada = dialogo._entradas["PlazoPagoExtendido"]
    calendario = entrada.calendarWidget()
    calendario.setCurrentPage(2000, 1)
    QApplication.sendEvent(calendario, QShowEvent())

    assert calendario.yearShown() == anio
    assert calendario.monthShown() == mes


def test_plazo_pago_extendido_no_se_guarda_solo_con_el_default_del_dia_7(qtbot, conn):
    """Bug real reportado por la clienta, caso testigo Matesanz: "ajusté
    el saldo anterior al real, por ende le quedó un saldo pendiente
    mayor al de la tolerancia... me regenera la liquidación pero sin
    los ajustes y la reversión de los descuentos". Investigado: abrir
    la ficha de un R sin plazo cargado (para corregir el saldo, o
    cualquier otra cosa) y guardar sin tocar "Plazo de pago extendido"
    le otorgaba, de rebote, un plazo extendido para el día 7 del
    período operativo (el default visual del test anterior, que antes
    de este fix también quedaba escrito en el campo) — un plazo
    vigente que `calcular_liquidacion`/`plazo_extendido_vigente`
    respeta sin importar la categoría ni cuánto saldo haya, así que
    tanto el recargo como la reversión del descuento se suprimían en
    silencio, exactamente el síntoma reportado. Confirma que, sin
    tocar el campo, `dialogo.valores()["PlazoPagoExtendido"]` sigue sin
    ningún plazo cargado."""
    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    assert not dialogo.valores()["PlazoPagoExtendido"]


def test_editar_profesional_sin_tocar_plazo_no_suprime_recargo_en_la_liquidacion(qtbot, conn):
    """Caso Matesanz, de punta a punta (ver CLAUDE.md): un R con saldo
    anterior por encima de la tolerancia (el "ajuste al real" que
    reportó la clienta) se edita sin tocar "Plazo de pago extendido" —
    antes del fix, el default visual del día 7 quedaba escrito en el
    campo y, al guardarse, le otorgaba un plazo extendido vigente que
    `calcular_liquidacion` respeta sin más, suprimiendo en silencio
    tanto el recargo por saldo atrasado como la reversión del
    descuento por horas semanales. Confirma que, con el fix, ninguno de
    los dos se suprime."""
    from app.negocio.liquidaciones import calcular_liquidacion

    obtener_repositorio(conn, "Configuracion").actualizar(
        1, ToleranciaDeudaDescuento=500, PorcentajeAjusteSaldoAtrasado=3,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Matesanz", SaldoCuentaAnterior=44122,
    )
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, pantalla.crud_profesionales.campos, "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    _al_abrir_dialogo(dialogo)
    # El operador no toca "Plazo de pago extendido" — solo guarda.
    valores = dialogo.valores()
    assert valores["PlazoPagoExtendido"] is None

    valores = _al_guardar_profesional(valores, registro, conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, **valores)

    liquidacion = calcular_liquidacion(conn, id_profesional=id_prof, periodo=periodo_actual(conn))
    assert liquidacion.pierde_descuento_horas is True
    assert liquidacion.ajuste_saldo_atrasado == pytest.approx(44122 * 0.03)


def test_plazo_pago_extendido_guarda_la_fecha_elegida(qtbot, conn):
    from PySide6.QtCore import QDate

    dialogo = _nuevo_dialogo_con_hook(conn, qtbot)
    dialogo._entradas["PlazoPagoExtendido"].setDate(QDate(2026, 12, 15))
    assert dialogo.valores()["PlazoPagoExtendido"] == "2026-12-15"


def test_editar_profesional_con_plazo_pago_extendido_cargado_lo_muestra(qtbot, conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Amato", PlazoPagoExtendido="2026-12-07",
    )
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, pantalla.crud_profesionales.campos, "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)

    from PySide6.QtCore import QDate

    assert dialogo._entradas["PlazoPagoExtendido"].date() == QDate(2026, 12, 7)


def test_seleccionar_profesional_muestra_su_documentacion(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    (tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "Documentación").mkdir(parents=True)
    (tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "Documentación" / "dni.pdf").write_text("x")
    conn.commit()

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)

    assert pantalla.lista_documentos.count() == 1
    assert pantalla.lista_documentos.item(0).text() == "dni.pdf"


def test_profesional_sin_codigo_no_muestra_documentacion(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="C", Apellido="Sin Codigo")
    conn.commit()

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)

    assert pantalla.lista_documentos.count() == 0


def test_agregar_documento_lo_copia_y_lo_lista(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    conn.commit()
    origen = tmp_path / "dni.pdf"
    origen.write_bytes(b"x")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)

    pantalla._agregar_documento()

    assert pantalla.lista_documentos.count() == 1
    # El archivo se guarda con el nombre de la categoría elegida (la
    # primera de la lista, "DNI completo" — mockeada por defecto), no
    # con el nombre original.
    assert pantalla.lista_documentos.item(0).text() == "DNI completo.pdf"
    assert (tmp_path / "base" / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "Documentación" / "DNI completo.pdf").exists()


def test_agregar_documento_muestra_alerta_de_exito(qtbot, conn, tmp_path, monkeypatch):
    """Pedido explícito de la clienta: cartel de proceso exitoso al
    cargar un archivo de documentación."""
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    conn.commit()
    origen = tmp_path / "dni.pdf"
    origen.write_bytes(b"x")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))
    llamadas = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: llamadas.append(a)))

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)

    pantalla._agregar_documento()

    assert len(llamadas) == 1
    assert "éxito" in llamadas[0][-1]


def test_agregar_documento_pregunta_por_defecto_si_borrar_el_original_y_lo_borra(qtbot, conn, tmp_path, monkeypatch):
    """Pedido explícito de la clienta: al subir un archivo al legajo,
    preguntar si borrarlo de donde se lo está levantando — por defecto
    tildado en "Sí" (la fixture `_sin_dialogos_modales` ya responde
    Yes a cualquier `QMessageBox.question`, que es justo el default
    pedido)."""
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    conn.commit()
    origen = tmp_path / "dni.pdf"
    origen.write_bytes(b"x")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))
    llamadas = []

    def _responder_si(*args, **kwargs):
        llamadas.append(args)
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", staticmethod(_responder_si))

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla._agregar_documento()

    assert pantalla.lista_documentos.count() == 1
    assert not origen.exists()
    assert len(llamadas) == 1
    assert llamadas[0][-1] == QMessageBox.StandardButton.Yes  # defaultButton


def test_agregar_documento_respondiendo_no_deja_el_archivo_original(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    conn.commit()
    origen = tmp_path / "dni.pdf"
    origen.write_bytes(b"x")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla._agregar_documento()

    assert pantalla.lista_documentos.count() == 1
    assert origen.is_file()


def test_eliminar_documento(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    conn.commit()
    origen = tmp_path / "dni.pdf"
    origen.write_bytes(b"x")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla._agregar_documento()

    pantalla.lista_documentos.setCurrentRow(0)
    pantalla._eliminar_documento()

    assert pantalla.lista_documentos.count() == 0
    assert not (tmp_path / "base" / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "Documentación" / "DNI completo.pdf").exists()


def test_agregar_documento_elige_categoria_del_dialogo(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    conn.commit()
    origen = tmp_path / "titulo.pdf"
    origen.write_bytes(b"x")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))

    def _elegir_titulo(self):
        self.combo_categoria.setCurrentText("Título")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoCategoriaDocumento, "exec", _elegir_titulo)

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla._agregar_documento()

    assert pantalla.lista_documentos.item(0).text() == "Título.pdf"


def test_agregar_otras_imagenes_sin_detalle_no_agrega(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    conn.commit()
    origen = tmp_path / "otra.jpg"
    origen.write_bytes(b"x")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))

    def _elegir_otras_sin_detalle(self):
        self.combo_categoria.setCurrentText("Otras imágenes")
        self.campo_detalle.setText("")
        self._validar_y_aceptar()
        return self.result()

    monkeypatch.setattr(_DialogoCategoriaDocumento, "exec", _elegir_otras_sin_detalle)

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla._agregar_documento()

    assert pantalla.lista_documentos.count() == 0


def test_agregar_otras_imagenes_con_detalle_nombra_el_archivo(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path / "base"),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    conn.commit()
    origen = tmp_path / "otra.jpg"
    origen.write_bytes(b"x")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))

    def _elegir_otras_con_detalle(self):
        self.combo_categoria.setCurrentText("Otras imágenes")
        self.campo_detalle.setText("Foto del consultorio alquilado")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoCategoriaDocumento, "exec", _elegir_otras_con_detalle)

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla._agregar_documento()

    assert pantalla.lista_documentos.item(0).text() == "Otras imágenes - Foto del consultorio alquilado.jpg"


def test_pantalla_profesionales_usa_formato_solapa(qtbot, conn):
    """Reordenamiento de formularios: `_PanelProfesionales` es ahora la
    solapa "Listado de profesionales" de "Profesionales" — el
    `PantallaCRUD` interno va en modo `anidado=True`, sin su propio
    título ni `QTabWidget` "Listado" (ver `PantallaProfesionales`,
    contenedor de afuera, para el `QTabWidget` real)."""
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.findChildren(QTabWidget) == []
    assert pantalla.crud_profesionales.anidado is True
    assert pantalla.crud_profesionales.objectName() == "panelSolapa"


def test_pantalla_profesionales_documentacion_va_bajo_los_botones_del_crud(qtbot, conn):
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    crud = pantalla.crud_profesionales
    assert crud.campo_buscar is not None
    assert crud.boton_nuevo.objectName() == "botonPrimario"
    assert crud.boton_editar.objectName() == "botonSecundario"
    # el panel de documentación queda dentro del mismo panel izquierdo del CRUD, no en un splitter aparte
    assert crud.panel_extra_izquierda is not None
    assert crud.panel_extra_izquierda.isAncestorOf(pantalla.lista_documentos)


def test_pantalla_profesionales_lista_documentos_alto_fijo_y_vista_previa_se_estira(qtbot, conn):
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.resize(1300, 700)
    pantalla.show()
    qtbot.wait(50)
    # `lista_documentos` queda a un alto fijo (~5 líneas), sin crecer con la
    # ventana — el alto de sobra se lo lleva "Vista previa" (cuadro nuevo),
    # que tiene que llegar al pie del panel, a la par de la tabla de la
    # derecha.
    assert pantalla.lista_documentos.height() == pantalla.lista_documentos.minimumHeight() == pantalla.lista_documentos.maximumHeight()
    assert pantalla.area_vista_previa.height() > 150


def test_pantalla_profesionales_botones_quedan_a_la_mitad_del_alto_default(qtbot, conn):
    """Pedido explícito de la clienta: los cinco botones de la columna
    (los tres del CRUD + "Agregar archivo"/"Eliminar archivo") bajan a
    la mitad del alto default de botonPrimario/botonSecundario, para
    ganar espacio vertical en el panel izquierdo."""
    referencia = QPushButton("Agregar archivo")
    referencia.setObjectName("botonPrimario")
    referencia.setStyleSheet(hoja_estilos(modo_oscuro=False))
    qtbot.addWidget(referencia)
    alto_default = referencia.sizeHint().height()

    pantalla = _PanelProfesionales(conn)
    pantalla.setStyleSheet(hoja_estilos(modo_oscuro=False))
    qtbot.addWidget(pantalla)
    botones = pantalla.findChildren(QPushButton)
    nombres = {"Agregar archivo", "Eliminar archivo", "Nuevo", "Editar", "Eliminar"}
    botones_relevantes = [b for b in botones if b.text() in nombres]
    assert len(botones_relevantes) == 5
    for boton in botones_relevantes:
        assert boton.sizeHint().height() == alto_default // 2


def test_pantalla_profesionales_titulo_documentacion_sin_seleccionado(qtbot, conn):
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    etiquetas = [e.text() for e in pantalla.findChildren(QLabel)]
    assert "Documentación del profesional" in etiquetas
    assert "Documentación del profesional seleccionado" not in etiquetas


def test_vista_previa_arranca_con_el_texto_de_ayuda_y_sin_seleccion_vuelve_a_el(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    (tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "Documentación").mkdir(parents=True)
    (tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "Documentación" / "notas.txt").write_text("x")
    conn.commit()

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.etiqueta_vista_previa.text() == "Seleccioná un archivo para verlo acá."

    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla.lista_documentos.setCurrentRow(0)
    # ".txt" no está entre las extensiones que esta vista previa sabe
    # renderizar (solo PDF/JPG/PNG) — cae al mensaje de "sin vista".
    assert pantalla.etiqueta_vista_previa.text() == "No hay vista disponible."

    pantalla.lista_documentos.setCurrentItem(None)
    assert pantalla.etiqueta_vista_previa.text() == "Seleccioná un archivo para verlo acá."


def test_vista_previa_de_imagen_muestra_el_pixmap(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    carpeta = tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "Documentación"
    carpeta.mkdir(parents=True)
    ruta_imagen = carpeta / "foto.png"
    QPixmap(20, 20).save(str(ruta_imagen))
    conn.commit()

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla.lista_documentos.setCurrentRow(0)

    assert pantalla.etiqueta_vista_previa.text() == ""
    assert not pantalla.etiqueta_vista_previa.pixmap().isNull()


def test_cambiar_de_profesional_actualiza_la_vista_previa(qtbot, conn, tmp_path):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Lo Veci", IdCodigo="R4")
    carpeta = tmp_path / "Sistema DF" / "Profesionales" / "R3 - Ramos" / "Documentación"
    carpeta.mkdir(parents=True)
    QPixmap(20, 20).save(str(carpeta / "foto.png"))
    conn.commit()

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    pantalla.crud_profesionales.tabla_widget.selectRow(0)
    pantalla.lista_documentos.setCurrentRow(0)
    assert not pantalla.etiqueta_vista_previa.pixmap().isNull()

    # Lo Veci (R4) no tiene ningún documento cargado — al seleccionarla,
    # la vista previa vuelve al mensaje default, sin dejar la imagen del
    # profesional anterior pegada en pantalla.
    pantalla.crud_profesionales.tabla_widget.selectRow(1)
    assert pantalla.lista_documentos.count() == 0
    assert pantalla.etiqueta_vista_previa.text() == "Seleccioná un archivo para verlo acá."


def test_pantalla_profesionales_buscar_dice_buscar_profesional(qtbot, conn):
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.crud_profesionales.etiqueta_buscar == "Buscar profesional"


def test_pantalla_profesionales_botones_de_documentacion_dicen_agregar_y_eliminar_archivo(qtbot, conn):
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    textos = [b.text() for b in pantalla.findChildren(QPushButton)]
    assert "Agregar archivo" in textos
    assert "Eliminar archivo" in textos


def test_pantalla_profesionales_tiene_linea_divisoria_arriba_de_documentacion(qtbot, conn):
    from PySide6.QtWidgets import QFrame

    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    lineas = [w for w in pantalla.crud_profesionales.panel_extra_izquierda.findChildren(QFrame)]
    assert any(w.frameShape() == QFrame.Shape.HLine for w in lineas)


def test_pantalla_profesionales_columnas_en_orden_codigo_tratamiento_nombre_apellido(qtbot, conn):
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    etiquetas = [c.etiqueta for c in pantalla.crud_profesionales.campos[:4]]
    assert etiquetas == ["Código", "Tratamiento", "Nombre", "Apellido"]


def test_categoria_queda_primero_en_el_dialogo_pero_la_tabla_no_cambia(qtbot, conn):
    """Pedido explícito de la clienta: Categoría al principio, arriba de
    Código, SOLO en el cuadro de diálogo — el listado sigue mostrando
    las columnas en el orden canónico de siempre."""
    pantalla = _PanelProfesionales(conn)
    qtbot.addWidget(pantalla)
    crud = pantalla.crud_profesionales
    assert crud.campos[0].nombre == "IdCodigo"  # tabla: sin cambios
    campos_dialogo = crud._campos_dialogo()
    assert campos_dialogo[0].nombre == "CategoriaProfesional"
    assert [c.nombre for c in campos_dialogo[1:]] == [c.nombre for c in crud.campos if c.nombre != "CategoriaProfesional"]


def test_dialogo_se_ensancha_para_que_entren_etiquetas_largas(qtbot, conn):
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Nuevo registro")
    qtbot.addWidget(dialogo)
    assert dialogo.width() > 480  # el campo de "Día del mes para plazo extendido..." no entraba en el ancho fijo viejo


def test_fecha_nacimiento_sin_cargar_arranca_30_anios_atras(qtbot, conn):
    """Pedido explícito de la clienta: "al agregar un registro, o
    mientras el campo 'Fecha de nacimiento' esté vacío, que la fecha
    seleccionada por defecto sea 30 años anterior al día en curso" —
    mismo mecanismo que `default_hoy` (Fecha de contacto), con
    `default_hace_anios=30` (`Campo`, `crud_generico.py`): el campo
    arranca en un valor REAL (no en el sentinel "(sin fecha)"), así que
    si no se toca, ese es el valor que se guarda."""
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Nuevo registro")
    qtbot.addWidget(dialogo)
    from PySide6.QtCore import QDate
    esperado = QDate.currentDate().addYears(-30)
    assert dialogo._entradas["FechaNacimiento"].date() == esperado
    dialogo._entradas["Apellido"].setText("Gómez")
    assert dialogo.valores()["FechaNacimiento"] == esperado.toString("yyyy-MM-dd")


def test_fecha_nacimiento_se_puede_vaciar_igual(qtbot, conn):
    """El default de 30 años atrás no le saca al campo la posibilidad de
    quedar realmente vacío — el sentinel "(sin fecha)" se sigue
    instalando igual (`setMinimumDate`/`setSpecialValueText`), mismo
    criterio que cualquier otro campo fecha opcional."""
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Nuevo registro")
    qtbot.addWidget(dialogo)
    from PySide6.QtCore import QDate
    dialogo._entradas["FechaNacimiento"].setDate(QDate(1900, 1, 1))  # _FECHA_SIN_DATO
    assert dialogo._entradas["FechaNacimiento"].text() == "(sin fecha)"
    dialogo._entradas["Apellido"].setText("Gómez")
    assert dialogo.valores()["FechaNacimiento"] is None


def test_fecha_nacimiento_formato_sin_dia_de_semana(qtbot, conn):
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Nuevo registro")
    qtbot.addWidget(dialogo)
    from PySide6.QtCore import QDate
    dialogo._entradas["FechaNacimiento"].setDate(QDate(1990, 5, 20))
    assert dialogo._entradas["FechaNacimiento"].text() == "20-05-1990"
    dialogo._entradas["Apellido"].setText("Gómez")
    assert dialogo.valores()["FechaNacimiento"] == "1990-05-20"


def test_fecha_nacimiento_ya_cargada_se_precarga_y_se_puede_guardar_igual(qtbot, conn):
    id_prof = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido, FechaNacimiento) VALUES ('R', 'Gómez', '1990-05-20')"
    ).lastrowid
    conn.commit()
    registro = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    dialogo = _DialogoRegistro(conn, _campos_profesional(conn), "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    assert dialogo._entradas["FechaNacimiento"].text() == "20-05-1990"
    assert dialogo.valores()["FechaNacimiento"] == "1990-05-20"
