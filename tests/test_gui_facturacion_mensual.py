import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox, QTableWidget

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.facturacion_mensual import PantallaFacturacionMensual
from app.negocio.dias import periodo_actual, periodo_anterior
from app.negocio.facturacion_mensual import facturar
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


def _boton_de_fila(tabla, fila_idx, columna, posicion=0):
    """"Facturas para emitir" apila hasta dos botones por celda
    (`_armar_botones_fila`, "doble fila de botones" pedido explícito de
    la clienta) — `posicion` 0 es el de arriba, 1 el de abajo."""
    return tabla.cellWidget(fila_idx, columna).layout().itemAt(posicion).widget()


def test_pantalla_tiene_las_solapas_en_el_orden_esperado(qtbot, conn):
    """Pedido explícito de la clienta: "Le cambiamos el nombre a
    'Facturas para emitir', y la ponemos en primer lugar en el
    formulario" + "Cambiale el nombre a la solapa, que diga
    'Transferencias recibidas'". "Myrian Castro"/"Inquilinos"/
    "Rendición IT Expert SRL" se agregan después, casos especiales de
    facturación al final."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    assert [pantalla.pestanas.tabText(i) for i in range(pantalla.pestanas.count())] == [
        "Facturas para emitir", "Transferencias recibidas", "Myrian Castro", "Inquilinos",
        "Rendición IT Expert SRL",
    ]


# -------------------------------------------------------------------- Ingreso de datos

def test_agregar_a_base_queda_debajo_del_combo_de_busqueda(qtbot, conn):
    """Pedido explícito de la clienta: "Agregar nuevo a la base" pasa a
    ir debajo del campo de búsqueda (antes a su lado, en la misma
    fila)."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    assert panel.boton_agregar_a_base.y() > panel.combo_busqueda.y()


def test_agregar_y_editar_de_base_quedan_a_la_misma_altura_mitad_y_mitad(qtbot, conn):
    """Pedido explícito de la clienta: "Que el botón renombrado
    'Agregar a la base' permanezca desde el margen izquierdo hasta la
    mitad de la columna, a la par de ese botón, desde la mitad hasta el
    margen derecho agregá otro que diga 'Editar de la base'"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    assert panel.boton_agregar_a_base.text() == "Agregar a la base"
    assert panel.boton_editar_de_base.text() == "Editar de la base"
    assert panel.boton_agregar_a_base.y() == panel.boton_editar_de_base.y()
    assert panel.boton_editar_de_base.x() > panel.boton_agregar_a_base.x()
    assert panel.boton_agregar_a_base.width() == panel.boton_editar_de_base.width()


def test_tabla_de_ingreso_de_datos_queda_a_la_derecha_del_formulario(qtbot, conn):
    """Pedido explícito de la clienta: la tabla pasa a vivir a la
    derecha de la primera columna (antes quedaba abajo de todo el
    formulario)."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    assert panel.tabla.x() > panel.combo_busqueda.x() + panel.combo_busqueda.width()
    assert panel.tabla.y() <= panel.combo_busqueda.y()


def test_buscar_profesional_precarga_nombre_cuit_y_relacion(qtbot, conn):
    """El nombre mostrado en la búsqueda se arma desde Tratamiento/
    NombrePila/Apellido, no desde `NombreCompleto` (texto libre, puede
    quedar incompleto) — ver `nombre_profesional_facturacion`."""
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Tratamiento="Lic.", NombrePila="Ana", Apellido="Gómez",
        NombreCompleto="Ana", CUIT="27123456783",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    indice = panel.combo_busqueda.findText("Lic. Ana Gómez - CUIT 27123456783")
    assert indice >= 0
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    assert panel.campo_nombre.text() == "Lic. Ana Gómez"
    assert panel.campo_cuit.text() == "27123456783"
    assert panel.combo_relacion.currentText() == "Profesional del espacio"


def test_buscador_muestra_cuit_sin_guiones_pero_precarga_con_guiones(qtbot, conn):
    """Bug real reportado por la clienta: "En el cuadro de búsqueda por
    cuit... que se busque sin poner el guion, número de corrido. Hay un
    efecto visual raro al buscar que antes no lo hacía... luego cuando
    se selecciona va con guión" — el CUIT guardado (con guiones desde
    esta ronda) rompía el tipeo de dígitos corridos contra el
    desplegable buscable; la etiqueta de búsqueda lo muestra sin
    guiones, pero la precarga sigue levantando el valor real (con
    guiones) directo de la base."""
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", CUIT="27-36070691-0",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    indice = panel.combo_busqueda.findText("Gómez - CUIT 27360706910")
    assert indice >= 0
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    assert panel.campo_cuit.text() == "27-36070691-0"


def test_buscador_encuentra_personas_de_las_cuatro_categorias_de_persona_familia(qtbot, conn):
    """Pedido explícito de la clienta, al agregar los catálogos
    "Empresas y comercios"/"Obras sociales y prepagas" y dividir
    "Personas" en "Personas de la familia"/"Pacientes de Celeste": "En
    las solapas del formulario de Facturación, tiene que buscar en
    todas estas base de datos cuando arranco una búsqueda por nombre o
    CUIT" — las cuatro categorías viven en la MISMA tabla
    (`PersonaFamilia.Categoria`, ver `app.gui.pantallas.catalogos.
    _pantalla_persona_familia`), así que `_opciones_busqueda` (que ya
    lista TODA la tabla sin filtrar por categoría) las encuentra a las
    cuatro sin ningún cambio adicional."""
    repo = obtener_repositorio(conn, "PersonaFamilia")
    repo.crear(Nombre="Marcelo", Categoria="Personas de la familia")
    repo.crear(Nombre="Noelia Paciente", Categoria="Pacientes de Celeste")
    repo.crear(Nombre="Ferretería Ramos", Categoria="Empresas y comercios")
    repo.crear(Nombre="OSDE", Categoria="Obras sociales y prepagas")
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    textos = {panel.combo_busqueda.itemText(i) for i in range(panel.combo_busqueda.count())}
    assert "Marcelo" in textos
    assert "Noelia Paciente" in textos
    assert "Ferretería Ramos" in textos
    assert "OSDE" in textos


def test_buscar_persona_precarga_nombre_cuit_y_su_propia_relacion(qtbot, conn):
    obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Paciente de Celeste", CUIT="20123456789", Relacion="Paciente de Celeste",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    indice = panel.combo_busqueda.findText("Paciente de Celeste - CUIT 20123456789")
    assert indice >= 0
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    assert panel.campo_nombre.text() == "Paciente de Celeste"
    assert panel.campo_cuit.text() == "20123456789"
    assert panel.combo_relacion.currentText() == "Paciente de Celeste"


def test_agregar_a_base_crea_persona_y_la_deja_disponible_en_la_busqueda(qtbot, conn, monkeypatch):
    from app.gui.pantallas.facturacion_mensual import _DialogoPersonaRapida

    def _exec_falso(self):
        self.campo_nombre.setText("Obra Social X")
        self.campo_cuit.setText("30123456785")
        return self.DialogCode.Accepted

    monkeypatch.setattr(_DialogoPersonaRapida, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    panel._agregar_a_base()

    personas = obtener_repositorio(conn, "PersonaFamilia").listar()
    assert any(p["Nombre"] == "Obra Social X" and p["CUIT"] == "30-12345678-5" for p in personas)
    # Pedido explícito de la clienta: el buscador muestra el CUIT SIN
    # guiones (se busca "número de corrido") — con guiones solo al
    # precargar desde acá (ver `_opciones_busqueda`).
    assert panel.combo_busqueda.findText("Obra Social X - CUIT 30123456785") >= 0


def test_agregar_a_base_captura_tambien_la_relacion(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "o se carga la relación con la
    carga del registro y/o también con el botón 'Agregar a la base' se
    crea uno teniendo en cuenta el campo de la relación también"."""
    from app.gui.pantallas.facturacion_mensual import _DialogoPersonaRapida

    def _exec_falso(self):
        self.campo_nombre.setText("Obra Social Y")
        self.combo_relacion.setCurrentText("Paciente de Celeste")
        return self.DialogCode.Accepted

    monkeypatch.setattr(_DialogoPersonaRapida, "exec", _exec_falso)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    panel._agregar_a_base()

    personas = obtener_repositorio(conn, "PersonaFamilia").listar()
    assert any(p["Nombre"] == "Obra Social Y" and p["Relacion"] == "Paciente de Celeste" for p in personas)


def test_agregar_a_base_categoriza_segun_la_relacion_elegida(qtbot, conn, monkeypatch):
    """Bug real reportado por la clienta: "Lo que yo estoy cargando como
    'Pacientes de Celeste' tiene que ir al catálogo 'Pacientes de
    Celeste' y no a 'Personas de la familia'" — `guardar()` nunca seteaba
    `Categoria`, así que cualquier alta desde "Agregar a la base" quedaba
    siempre en el default de esquema sin importar la Relación elegida."""
    from app.gui.pantallas.facturacion_mensual import _DialogoPersonaRapida

    casos = [
        ("Paciente de Celeste", "Pacientes de Celeste"),
        ("Empresa vinculada", "Empresas y comercios"),
        ("Comercio vinculado", "Empresas y comercios"),
        ("Obra social vinculada a Celeste", "Obras sociales y prepagas"),
        ("Prepaga vinculada a Celeste", "Obras sociales y prepagas"),
        ("Miembro de la familia", "Personas de la familia"),
    ]
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    for i, (relacion, categoria_esperada) in enumerate(casos):
        nombre = f"Persona de prueba {i}"

        def _exec_falso(self, nombre=nombre, relacion=relacion):
            self.campo_nombre.setText(nombre)
            self.combo_relacion.setCurrentText(relacion)
            return self.DialogCode.Accepted

        monkeypatch.setattr(_DialogoPersonaRapida, "exec", _exec_falso)
        panel._agregar_a_base()

        personas = obtener_repositorio(conn, "PersonaFamilia").listar()
        persona = next(p for p in personas if p["Nombre"] == nombre)
        assert persona["Categoria"] == categoria_esperada, relacion


def test_agregar_a_base_setea_el_concepto_default_segun_la_categoria(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "Catálogo 'Pacientes de Celeste'
    — En el concepto prefijado que quede 'Servicios profesionales
    período {mm-yyyy}'" — "Agregar a la base" nunca mandaba
    `ConceptoAFacturar` al crear, así que una PersonaFamilia nueva caía
    siempre al DEFAULT general sin importar la Relación elegida."""
    from app.gui.pantallas.facturacion_mensual import _DialogoPersonaRapida

    casos = [
        ("Paciente de Celeste", "Servicios profesionales período {mm-yyyy}"),
        ("Miembro de la familia", "Servicios período {mm-yyyy}"),
    ]
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    for i, (relacion, concepto_esperado) in enumerate(casos):
        nombre = f"Persona de concepto {i}"

        def _exec_falso(self, nombre=nombre, relacion=relacion):
            self.campo_nombre.setText(nombre)
            self.combo_relacion.setCurrentText(relacion)
            return self.DialogCode.Accepted

        monkeypatch.setattr(_DialogoPersonaRapida, "exec", _exec_falso)
        panel._agregar_a_base()

        personas = obtener_repositorio(conn, "PersonaFamilia").listar()
        persona = next(p for p in personas if p["Nombre"] == nombre)
        assert persona["ConceptoAFacturar"] == concepto_esperado, relacion


def test_editar_de_base_no_pisa_el_concepto_ya_cargado(qtbot, conn, monkeypatch):
    """A diferencia de "Agregar a la base", "Editar de la base" nunca
    tiene que tocar `ConceptoAFacturar` — solo al crear se fuerza el
    default por categoría, para no pisar un concepto ya personalizado
    a mano desde "Ingreso de datos"/el catálogo."""
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Paciente con concepto propio", CUIT="27240693998", Relacion="Paciente de Celeste",
        Categoria="Pacientes de Celeste", ConceptoAFacturar="Un concepto ya personalizado",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Paciente con concepto propio - CUIT 27240693998")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    from app.gui.pantallas.facturacion_mensual import _DialogoPersonaRapida

    def _exec_falso(self):
        return self.DialogCode.Accepted

    monkeypatch.setattr(_DialogoPersonaRapida, "exec", _exec_falso)
    panel._editar_de_base()

    persona = obtener_repositorio(conn, "PersonaFamilia").obtener(id_persona)
    assert persona["ConceptoAFacturar"] == "Un concepto ya personalizado"


def test_editar_de_base_recategoriza_al_corregir_la_relacion(qtbot, conn, monkeypatch):
    """Mismo bug que arriba, pero corrigiendo una PersonaFamilia YA
    cargada (mal categorizada) desde "Editar de la base" — el fix
    recategoriza de rebote al guardar, sin pedir nada extra."""
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Natalia de prueba", CUIT="27240693998", Relacion="Paciente de Celeste",
        Categoria="Personas de la familia",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Natalia de prueba - CUIT 27240693998")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    from app.gui.pantallas.facturacion_mensual import _DialogoPersonaRapida

    def _exec_falso(self):
        self.combo_relacion.setCurrentText("Paciente de Celeste")
        return self.DialogCode.Accepted

    monkeypatch.setattr(_DialogoPersonaRapida, "exec", _exec_falso)
    panel._editar_de_base()

    persona = obtener_repositorio(conn, "PersonaFamilia").obtener(id_persona)
    assert persona["Categoria"] == "Pacientes de Celeste"


def test_editar_de_base_sin_persona_elegida_avisa(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    panel._editar_de_base()  # no debe lanzar ninguna excepción sin origen precargado


def test_editar_de_base_actualiza_la_persona_existente(qtbot, conn, monkeypatch):
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Obra Social Z", CUIT="30123456785", Relacion="Paciente de Celeste",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Obra Social Z - CUIT 30123456785")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    from app.gui.pantallas.facturacion_mensual import _DialogoPersonaRapida

    def _exec_falso(self):
        assert self._persona["IdPersonaFamilia"] == id_persona
        self.campo_nombre.setText("Obra Social Z (renombrada)")
        return self.DialogCode.Accepted

    monkeypatch.setattr(_DialogoPersonaRapida, "exec", _exec_falso)

    panel._editar_de_base()

    persona = obtener_repositorio(conn, "PersonaFamilia").obtener(id_persona)
    assert persona["Nombre"] == "Obra Social Z (renombrada)"
    assert panel.campo_nombre.text() == "Obra Social Z (renombrada)"


def test_editar_de_base_sobre_un_profesional_abre_dialogo_de_cuit_y_condicion_fiscal(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "Quiero que si selecciono a un
    profesional del espacio al pinchar en 'Editar de la base' abra un
    cuadro similar a de las personas para editar únicamente CUIT y
    condición fiscal"."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Castro", NombrePila="Myrian", CUIT="27-23594045-6",
        CondicionFiscal="Responsable Inscripto",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = next(
        i for i in range(panel.combo_busqueda.count())
        if panel.combo_busqueda.itemData(i) == ("Profesional", id_profesional)
    )
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    from app.gui.pantallas.facturacion_mensual import _DialogoEditarCuitCondicionFiscalProfesional

    def _exec_falso(self):
        assert self._profesional["IdProfesional"] == id_profesional
        self.campo_cuit.setText("27-23594045-6")
        self.combo_condicion_fiscal.setCurrentText("Monotributo")
        return self.DialogCode.Accepted

    monkeypatch.setattr(_DialogoEditarCuitCondicionFiscalProfesional, "exec", _exec_falso)

    panel._editar_de_base()

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert profesional["CondicionFiscal"] == "Monotributo"
    assert panel.campo_cuit.text() == "27-23594045-6"
    assert panel.combo_condicion_fiscal.currentText() == "Monotributo"


def test_editar_de_base_sobre_un_profesional_no_toca_nombre_ni_relacion(qtbot, conn, monkeypatch):
    """A diferencia de una PersonaFamilia, el resto de la ficha de un
    Profesional se edita desde "Profesionales", no desde acá."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Castro", NombrePila="Myrian", Tratamiento="Lic.",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = next(
        i for i in range(panel.combo_busqueda.count())
        if panel.combo_busqueda.itemData(i) == ("Profesional", id_profesional)
    )
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    from app.gui.pantallas.facturacion_mensual import _DialogoEditarCuitCondicionFiscalProfesional

    monkeypatch.setattr(
        _DialogoEditarCuitCondicionFiscalProfesional, "exec", lambda self: self.DialogCode.Accepted
    )

    panel._editar_de_base()

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert profesional["Apellido"] == "Castro"
    assert profesional["NombrePila"] == "Myrian"


def test_seleccionar_fila_lleva_el_nombre_al_combo_de_busqueda(qtbot, conn):
    """Pedido explícito de la clienta: "Quiero que al pinchar en un
    registro lleve el nombre de la persona, profesional, empresa, etc
    al campo de búsqueda en el cual se inicia el foco en la solapa"."""
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Edgar Morales Huaman", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.tabla.selectRow(0)

    panel._seleccionar_fila()

    assert panel.combo_busqueda.currentText() == "Edgar Morales Huaman"


def test_crear_registro_persiste_y_limpia_formulario(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.campo_nombre.setText("Juan Pérez")
    panel.campo_cuit.setText("20-12345678-9")
    panel.combo_relacion.setCurrentText("Paciente de Celeste")
    panel.combo_titular.setCurrentText("Celeste - CA Banco Macro")
    panel.spin_importe.setValue(15000)

    panel._crear()

    registros = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(registros) == 1
    assert registros[0]["NombreCompleto"] == "Juan Pérez"
    assert registros[0]["CUIT"] == "20-12345678-9"
    assert registros[0]["Estado"] == "Pendiente"
    assert panel.campo_nombre.text() == ""


def test_crear_devuelve_el_foco_al_campo_fecha(qtbot, conn):
    """Pedido explícito de la clienta: "Cuando creo un registro quiero
    que luego vuelva el foco al inicio de la cadena" — la cadena de
    foco de esta pantalla arranca en el campo Fecha (pedido explícito
    posterior: "que el primer campo, donde inicia el foco, sea la
    fecha")."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()
    panel.campo_nombre.setText("Juan Pérez")
    panel.spin_importe.setValue(1000)

    panel._crear()

    qtbot.waitUntil(lambda: panel.campo_fecha.hasFocus())


def test_campo_fecha_es_el_primero_de_la_cadena_de_foco(qtbot, conn):
    """Pedido explícito de la clienta: "que el primer campo, donde
    inicia el foco, sea la fecha... luego se respetan el orden de los
    siguientes elementos, todo igual, solo la fecha al inicio" — tanto
    al entrar a la solapa (`showEvent`) como con F5 (`reiniciar`)."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    panel.showEvent(None)
    qtbot.waitUntil(lambda: panel.campo_fecha.hasFocus())

    panel.combo_busqueda.setFocus()
    panel.reiniciar()
    qtbot.waitUntil(lambda: panel.campo_fecha.hasFocus())


def test_campo_fecha_selecciona_todo_su_contenido_al_enfocar_por_codigo(qtbot, conn):
    """Pedido explícito de la clienta: "que el contenido del campo Fecha
    esté todo seleccionado cuando se ingresa al formulario o cuando se
    carga un registro y reinicia la cadena de focos" — cubre el
    `.setFocus()` que ya hacían `showEvent`/`reiniciar()`."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    panel.campo_fecha.lineEdit().deselect()
    panel.showEvent(None)
    qtbot.wait(10)  # el select-all corre en un QTimer.singleShot(0, ...)

    linea = panel.campo_fecha.lineEdit()
    assert linea.selectedText() == linea.text()


def test_campo_fecha_selecciona_todo_su_contenido_al_hacer_click(qtbot, conn):
    """También con el mouse: "También cuando se pincha con el mouse en
    ese campo que quede seleccionado con el mismo efecto"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    panel.combo_busqueda.setFocus()
    panel.campo_fecha.lineEdit().deselect()

    QTest.mouseClick(panel.campo_fecha, Qt.MouseButton.LeftButton)
    qtbot.wait(10)

    linea = panel.campo_fecha.lineEdit()
    assert linea.selectedText() == linea.text()


def test_crear_sincroniza_cuit_con_profesional_de_origen(qtbot, conn):
    """Bug real reportado por la clienta: "a un profesional que no
    tenía el CUIT cargado ni la condición fiscal, creo que me memorizó
    la condición fiscal pero no el CUIT. Cuando pasa eso lo tiene que
    incorporar a la base de datos"."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Gómez")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)
    panel.campo_cuit.setText("20123456789")
    panel.combo_condicion_fiscal.setCurrentText("Monotributo")
    panel.spin_importe.setValue(1000)

    panel._crear()

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["CUIT"] == "20-12345678-9"
    assert profesional["CondicionFiscal"] == "Monotributo"


def test_crear_sincroniza_relacion_con_persona_familia_de_origen(qtbot, conn):
    """Bug real reportado por la clienta: "Empecé a cargar un paciente
    de Celeste, completé que era un paciente de Celeste pero no lo
    memorizó"."""
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(Nombre="Noelia Vanesa Bagnato")
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Noelia Vanesa Bagnato")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)
    panel.combo_relacion.setCurrentText("Paciente de Celeste")
    panel.spin_importe.setValue(1000)

    panel._crear()

    persona = obtener_repositorio(conn, "PersonaFamilia").obtener(id_persona)
    assert persona["Relacion"] == "Paciente de Celeste"


def test_crear_no_sincroniza_relacion_de_un_profesional(qtbot, conn):
    """La Relación de un Profesional es siempre fija ("Profesional del
    espacio"), nunca un dato propio de la ficha — `Profesional` ni
    siquiera tiene esa columna, así que escribirla de vuelta ahí
    rompería con un error de SQLite ("no such column")."""
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Gómez")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)
    panel.spin_importe.setValue(1000)

    panel._crear()  # no debe lanzar ninguna excepción por intentar escribir Relacion en Profesional


def test_filtros_de_ingreso_de_datos_ocultan_filas_que_no_coinciden(qtbot, conn):
    """Pedido explícito de la clienta: "Agregame tres filtros abajo de
    los botones, Nombre, Cuit, Período (en formato (yyyy-mm))"."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-10-05", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=1000)
    repo.crear(Fecha="2026-11-10", NombreCompleto="Ana López", CUIT="27-12345678-3", Importe=1000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    assert panel.tabla.rowCount() == 2

    panel.filtro_nombre.setText("juan")  # sin distinguir mayúsculas/acentos

    visibles = [not panel.tabla.isRowHidden(f) for f in range(panel.tabla.rowCount())]
    assert visibles.count(True) == 1
    assert panel.tabla.item(visibles.index(True), panel._COL_NOMBRE).text() == "Juan Pérez"

    panel.filtro_nombre.clear()
    panel.filtro_cuit.setText("20123456789")  # sin guiones, tiene que interpretarlo igual
    visibles = [not panel.tabla.isRowHidden(f) for f in range(panel.tabla.rowCount())]
    assert visibles.count(True) == 1
    assert panel.tabla.item(visibles.index(True), panel._COL_NOMBRE).text() == "Juan Pérez"

    panel.filtro_cuit.clear()
    indice = panel.filtro_periodo.findData("2026-11")
    assert indice >= 0
    panel.filtro_periodo.setCurrentIndex(indice)
    visibles = [not panel.tabla.isRowHidden(f) for f in range(panel.tabla.rowCount())]
    assert visibles.count(True) == 1
    assert panel.tabla.item(visibles.index(True), panel._COL_NOMBRE).text() == "Ana López"


def test_filtro_de_periodo_solo_ofrece_los_periodos_ya_cargados(qtbot, conn):
    """Pedido explícito de la clienta: "Que el filtro por período sea
    con selector dentro de los períodos que ya están cargados en la
    tabla, simular al selector de 'Estadísticas varias'"."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-10-05", NombreCompleto="Juan Pérez", Importe=1000)
    repo.crear(Fecha="2026-11-10", NombreCompleto="Ana López", Importe=1000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    periodos = [panel.filtro_periodo.itemText(i) for i in range(panel.filtro_periodo.count())]
    assert periodos == ["Todos", "2026-11", "2026-10"]  # más reciente arriba, sin huecos inventados


def test_filtro_de_periodo_se_actualiza_al_crear_un_registro_de_un_periodo_nuevo(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    assert panel.filtro_periodo.count() == 1  # solo "Todos"

    panel.campo_fecha.setDate(panel.campo_fecha.date().addMonths(-1))
    panel.campo_nombre.setText("Juan Pérez")
    panel.spin_importe.setValue(1000)
    panel._crear()

    assert panel.filtro_periodo.count() == 2


def test_f5_en_ingreso_de_datos_resetea_los_filtros(qtbot, conn):
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-10-05", NombreCompleto="Juan Pérez", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.filtro_nombre.setText("algo")
    panel.filtro_cuit.setText("algo")
    panel.filtro_periodo.setCurrentIndex(1)

    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.reiniciar()

    assert panel.filtro_nombre.text() == ""
    assert panel.filtro_cuit.text() == ""
    assert panel.filtro_periodo.currentIndex() == 0
    assert panel.filtro_titular.currentIndex() == 0


def test_editar_y_eliminar_registro_quedan_a_la_misma_altura_mitad_y_mitad(qtbot, conn):
    """Pedido explícito de la clienta: "los botones de 'Editar
    registro' y 'Eliminar registro' ponémelos a la par ocupando la
    mitad del ancho como los de 'Agregar a la base' y 'Editar de la
    base'"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    assert panel.boton_guardar_edicion.y() == panel.boton_eliminar.y()
    assert panel.boton_eliminar.x() > panel.boton_guardar_edicion.x()
    assert panel.boton_guardar_edicion.width() == panel.boton_eliminar.width()
    assert panel.boton_guardar_edicion.width() < panel.boton_crear.width()


def test_filtros_de_ingreso_de_datos_tienen_todos_el_mismo_ancho_apilados(qtbot, conn):
    """Pedido explícito de la clienta: "Dale el ancho del cuadro de
    filtro 'Filtrar por nombre' a los cuadros 'Filtrar por CUIT',
    'Filtrar por período' y 'Filtrar por cuenta receptora'" — reemplaza
    al pedido de una ronda anterior que los fusionaba a media columna
    en una sola fila (CUIT+Período); ahora los cuatro quedan del mismo
    ancho, uno debajo del otro."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    anchos = {
        panel.filtro_nombre.width(), panel.filtro_cuit.width(),
        panel.filtro_periodo.width(), panel.filtro_titular.width(),
    }
    assert len(anchos) == 1
    assert panel.filtro_cuit.y() > panel.filtro_nombre.y()
    assert panel.filtro_periodo.y() > panel.filtro_cuit.y()
    assert panel.filtro_titular.y() > panel.filtro_periodo.y()


def test_filtro_titular_queda_debajo_de_cuit_y_periodo(qtbot, conn):
    """Pedido explícito de la clienta: "Abajo de esos dos agregame un
    cuarto filtro por Cuenta receptora"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    assert panel.filtro_titular.y() > panel.filtro_cuit.y()
    assert [panel.filtro_titular.itemText(i) for i in range(panel.filtro_titular.count())][0] == "Todos"


def test_filtro_titular_oculta_filas_que_no_coinciden(qtbot, conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(
        Fecha="2026-10-05", NombreCompleto="Juan Pérez", Importe=1000,
        TitularCuentaReceptora="Celeste - CA Banco Macro",
    )
    repo.crear(
        Fecha="2026-10-06", NombreCompleto="Ana López", Importe=1000,
        TitularCuentaReceptora="Marcelo - CA Banco Hipotecario",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    indice = panel.filtro_titular.findText("Celeste - CA Banco Macro")
    assert indice >= 0
    panel.filtro_titular.setCurrentIndex(indice)

    visibles = [not panel.tabla.isRowHidden(f) for f in range(panel.tabla.rowCount())]
    assert visibles.count(True) == 1
    assert panel.tabla.item(visibles.index(True), panel._COL_NOMBRE).text() == "Juan Pérez"


def test_botones_de_ingreso_de_datos_mas_bajos_y_crear_alinea_con_eliminar(qtbot, conn):
    """Pedidos explícitos de la clienta: "Reducí un poquito, un 15% o
    20%, el alto de los 5 botones" y "Estirá un poco hacia la derecha
    el botón 'Crear' para que termine a la misma altura [ancho] que el
    botón inferior 'Eliminar registro'"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    for boton in (
        panel.boton_agregar_a_base, panel.boton_editar_de_base, panel.boton_crear,
        panel.boton_guardar_edicion, panel.boton_eliminar,
    ):
        assert 29 <= boton.height() <= 31  # 36px -> 30px, achicado de nuevo para los filtros anchos

    assert panel.boton_crear.x() + panel.boton_crear.width() == panel.boton_eliminar.x() + panel.boton_eliminar.width()


def test_filtros_cuit_periodo_nombre_titular_mantienen_el_mismo_alto(qtbot, conn):
    """Pedido explícito de la clienta: "dejá el alto de los filtros
    'Filtrar por CUIT' y 'Filtrar por período' [igual] que los filtros
    'Filtrar por nombre' y 'Filtrar por cuenta receptora'" — ya eran
    iguales antes de achicar los botones, tienen que seguir siéndolo."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    alturas = {
        panel.filtro_nombre.height(), panel.filtro_cuit.height(),
        panel.filtro_periodo.height(), panel.filtro_titular.height(),
    }
    assert len(alturas) == 1


def test_titular_cuenta_receptora_se_mantiene_despues_de_crear(qtbot, conn):
    """Pedido explícito de la clienta: "Al igual que la fecha, una vez
    cargado un registro tiene que retener la última cuenta receptora
    para que quede precargada para la próxima carga que se haga"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.campo_nombre.setText("Juan Pérez")
    panel.spin_importe.setValue(1000)
    panel.combo_titular.setCurrentText("Celeste - CA Banco Macro")

    panel._crear()

    assert panel.combo_titular.currentText() == "Celeste - CA Banco Macro"


def test_combo_busqueda_queda_en_blanco_despues_de_crear(qtbot, conn):
    """Pedido explícito de la clienta: "Cuando se carga un registro que
    vuelva al campo 'Buscar profesional o persona (por CUIT o
    nombre)'... y que ese campo sí esté en blanco en ese momento" — a
    diferencia de Fecha/Titular (arriba), que sí retienen su último
    valor, acá se pide explícitamente lo contrario."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", CUIT="27-36070691-0",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Gómez - CUIT 27360706910")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)
    assert panel.combo_busqueda.currentData() == ("Profesional", id_profesional)
    panel.spin_importe.setValue(1000)

    panel._crear()

    assert panel.combo_busqueda.currentData() is None
    assert panel.combo_busqueda.currentText() == "(elegir de la base)"


def test_reingresar_a_ingreso_de_datos_refresca_el_buscador(qtbot, conn):
    """Bug real reportado por la clienta: "Cargué una Obra Social en la
    BD y recién la pude ver cuando sali y volví a entrar al sistema...
    Lo mismo con una paciente de Celeste" — agregar una PersonaFamilia
    nueva desde otra pantalla (Base de datos) tiene que reflejarse acá
    con solo reingresar a la solapa, sin reiniciar el programa."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    assert panel.combo_busqueda.findText("Nueva Obra Social - CUIT") == -1

    obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Nueva Obra Social", Categoria="Obras sociales y prepagas",
    )
    panel.showEvent(None)

    assert panel.combo_busqueda.findText("Nueva Obra Social") >= 0


def test_reingresar_a_facturas_para_emitir_refresca_el_acumulado(qtbot, conn):
    """Bug real reportado por la clienta, con capturas de pantalla: "Ahi
    me di cuenta de que si cerraba el sistema y lo volvía abrir
    actualizaba lo de Garrido al menos. Se podría corregir esto para
    que se refresque la info a medida de que se carga?" — caso real:
    Laura Garrido tenía $173.000 ya facturados para emitir; se carga
    una segunda transferencia de $100.000 desde "Transferencias
    recibidas" y, al pasar a "Facturas para emitir" SIN reiniciar el
    sistema, el acumulado seguía en $173.000 — `showEvent` de ese panel
    nunca llamaba a `actualizar()`, solo ponía el foco."""
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Lic. Laura Garrido", CUIT="23-24855637-4",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=173000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel_facturas = pantalla.panel_listado_periodo
    panel_facturas.combo_periodo.setCurrentIndex(panel_facturas.combo_periodo.findData(periodo))
    panel_facturas.actualizar()
    assert panel_facturas.tabla.item(0, panel_facturas._COL_IMPORTE).text() == "$ 173.000,00"

    # Simula cargar la segunda transferencia desde "Transferencias
    # recibidas" (otro panel) y volver a "Facturas para emitir" SIN
    # reconstruir la pantalla (reiniciar el sistema).
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-20", NombreCompleto="Lic. Laura Garrido", CUIT="23-24855637-4",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=100000,
    )
    panel_facturas.showEvent(None)

    assert panel_facturas.tabla.item(0, panel_facturas._COL_IMPORTE).text() == "$ 273.000,00"


def test_reingresar_a_ingreso_de_datos_refresca_la_tabla_de_registros(qtbot, conn):
    """Mismo bug, sentido inverso: editar/facturar un registro desde
    "Facturas para emitir" tampoco se reflejaba en la tabla de
    "Transferencias recibidas" al volver a esa solapa sin reiniciar."""
    periodo = periodo_actual(conn)
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel_ingreso = pantalla.panel_ingreso_datos
    assert panel_ingreso.tabla.item(0, panel_ingreso._COL_ESTADO).text() == "Pendiente"

    facturar(conn, "manual", id_registro)
    panel_ingreso.showEvent(None)

    assert panel_ingreso.tabla.item(0, panel_ingreso._COL_ESTADO).text() == "Facturado"


def test_reingresar_a_ingreso_de_datos_preserva_la_seleccion_vigente(qtbot, conn):
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", CUIT="27-36070691-0",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Gómez - CUIT 27360706910")
    assert indice >= 0
    panel.combo_busqueda.setCurrentIndex(indice)

    panel.showEvent(None)

    assert panel.combo_busqueda.currentText() == "Gómez - CUIT 27360706910"


def test_agregar_a_base_muestra_alerta_de_exito(qtbot, conn, monkeypatch):
    from app.gui.pantallas.facturacion_mensual import _DialogoPersonaRapida

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    def _carga_nombre(self, *a, **k):
        self.campo_nombre.setText("Obra Social Nueva")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoPersonaRapida, "exec", _carga_nombre)
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a) or None))

    panel._agregar_a_base()

    assert any("éxito" in a[-1].lower() for a in avisos)


def test_listado_por_periodo_filtro_de_nombre_oculta_filas_que_no_coinciden(qtbot, conn):
    """Pedido explícito de la clienta: "Agregar el filtro por nombre
    también" en "Listado por período"."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    periodo = periodo_actual(conn)
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Juan Pérez", Importe=1000)
    repo.crear(Fecha=f"{periodo}-06", NombreCompleto="Ana López", Importe=1000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData(periodo))
    panel.actualizar()

    panel.filtro_nombre.setText("juan")  # sin distinguir mayúsculas/acentos

    visibles = [not panel.tabla.isRowHidden(f) for f in range(panel.tabla.rowCount())]
    assert visibles.count(True) == 1
    assert panel.tabla.item(visibles.index(True), panel._COL_NOMBRE).text() == "Juan Pérez"


def test_listado_por_periodo_celdas_muestran_tooltip_con_el_contenido_completo(qtbot, conn):
    """Pedido explícito de la clienta: "agregar un cuadro flotante
    cuando el cursor pasa arriba de una celda... que muestre el
    contenido completo de dicha celda, algo parecido a los comentarios
    [de Excel]... que se aplique a todas las celdas que están en dicha
    tabla" — sin tocar ningún ancho de columna (no se verifica acá, ya
    cubierto por los tests de layout existentes)."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    periodo = periodo_actual(conn)
    repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Lic. Juan Alberto Pérez Fernández", CUIT="20123456789",
        CondicionFiscal="Monotributo", Relacion="Paciente de Celeste",
        TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData(periodo))
    panel.actualizar()

    assert panel.tabla.rowCount() == 1
    for columna in range(panel._COL_FECHA, panel._COL_ESTADO + 1):
        item = panel.tabla.item(0, columna)
        assert item is not None
        if item.text():
            assert item.toolTip() == item.text()
    item_nombre = panel.tabla.item(0, panel._COL_NOMBRE)
    assert item_nombre.toolTip() == "Lic. Juan Alberto Pérez Fernández"


def test_listado_por_periodo_f5_resetea_tambien_el_filtro_de_nombre(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.filtro_nombre.setText("algo")

    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.reiniciar()

    assert panel.filtro_nombre.text() == ""


def test_listado_por_periodo_filtros_quedan_en_el_orden_pedido(qtbot, conn):
    """Pedido explícito de la clienta: "El orden de los filtros que
    quede como en la otra solapa, Nombre, CUIT, Período, Cuenta
    receptora y luego el botón de 'Exportar a PDF'"."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.show()

    orden_esperado = [
        panel.filtro_nombre, panel.filtro_cuit, panel.combo_periodo, panel.combo_titular, panel.boton_exportar_pdf,
    ]
    for anterior, siguiente in zip(orden_esperado, orden_esperado[1:]):
        assert anterior.x() < siguiente.x()


def test_crear_sin_nombre_no_crea_nada(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.spin_importe.setValue(1000)

    panel._crear()

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").listar() == []


def test_crear_con_importe_cero_no_crea_nada(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.campo_nombre.setText("Juan Pérez")

    panel._crear()

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").listar() == []


def test_botones_editar_y_eliminar_registro_tienen_nombres_acordes_a_su_funcion(qtbot, conn):
    """Pedido explícito de la clienta: los botones de "Ingreso de datos"
    pasan a llamarse "Editar registro"/"Eliminar registro" (antes
    "Guardar edición"/"Eliminar")."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    assert panel.boton_guardar_edicion.text() == "Editar registro"
    assert panel.boton_eliminar.text() == "Eliminar registro"


def test_tabla_selecciona_la_fila_entera_no_solo_la_celda_tocada(qtbot, conn):
    """Bug real reportado por la clienta: "El botón actual que dice
    'Eliminar' no hace nada, pincho en un registro de la tabla y no se
    activa... Pincho en la tabla y selecciona celdas, no la fila
    entera" — sin `SelectionBehavior.SelectRows`, un click de verdad en
    una celda del medio de la tabla solo seleccionaba esa celda, así que
    `selectedRows()` (`_seleccionar_fila`) nunca encontraba nada."""
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    panel = pantalla.panel_ingreso_datos

    assert panel.tabla.selectionBehavior() == QTableWidget.SelectionBehavior.SelectRows
    assert not panel.boton_eliminar.isEnabled()

    # Click real en una celda del medio de la fila (no la columna 0) —
    # con SelectRows, eso selecciona la fila entera.
    posicion = panel.tabla.visualItemRect(panel.tabla.item(0, panel._COL_NOMBRE)).center()
    QTest.mouseClick(panel.tabla.viewport(), Qt.MouseButton.LeftButton, pos=posicion)

    assert len(panel.tabla.selectionModel().selectedRows()) == 1
    assert panel.boton_eliminar.isEnabled()
    assert panel.boton_guardar_edicion.isEnabled()


def test_seleccionar_fila_carga_el_formulario_y_habilita_editar_eliminar(qtbot, conn):
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", CUIT="20123456789", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    assert not panel.boton_guardar_edicion.isEnabled()
    panel.tabla.selectRow(0)

    assert panel._id_seleccionado == id_registro
    assert panel.campo_nombre.text() == "Juan Pérez"
    assert panel.boton_guardar_edicion.isEnabled()
    assert panel.boton_eliminar.isEnabled()


def test_guardar_edicion_actualiza_el_registro_seleccionado(qtbot, conn):
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.tabla.selectRow(0)
    panel.campo_nombre.setText("Juan Carlos Pérez")
    panel.spin_importe.setValue(2000)

    panel._guardar_edicion()

    registro = obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)
    assert registro["NombreCompleto"] == "Juan Carlos Pérez"
    assert registro["Importe"] == 2000


def test_campo_fecha_mantiene_el_ultimo_valor_despues_de_crear(qtbot, conn):
    """Pedido explícito de la clienta: "Cuando cargo un movimiento con
    una fecha, quiero que esa fecha quede por defecto seleccionada en
    ese campo para la carga del próximo ítem"."""
    from PySide6.QtCore import QDate

    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.campo_fecha.setDate(QDate(2026, 10, 15))
    panel.campo_nombre.setText("Juan Pérez")
    panel.spin_importe.setValue(1000)

    panel._crear()

    assert panel.campo_fecha.date() == QDate(2026, 10, 15)


def test_buscar_profesional_precarga_tambien_condicion_fiscal(qtbot, conn):
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", CUIT="27123456783", CondicionFiscal="Responsable Inscripto",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    indice = panel.combo_busqueda.findText("Gómez - CUIT 27123456783")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)

    assert panel.combo_condicion_fiscal.currentText() == "Responsable Inscripto"


def test_crear_con_condicion_fiscal_la_escribe_de_vuelta_en_el_profesional_origen(qtbot, conn):
    """Pedido explícito de la clienta: "en el caso de que no [esté
    cargada la Condición fiscal] o que quiera modificar algo ahí, cuando
    pongo Crear el registro que el dato nuevo o el dato modificado
    ingrese a la base de datos correspondiente"."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", CUIT="27123456783",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    indice = panel.combo_busqueda.findText("Gómez - CUIT 27123456783")
    panel.combo_busqueda.setCurrentIndex(indice)
    panel._precargar_desde_busqueda(indice)
    panel.combo_condicion_fiscal.setCurrentText("Monotributo")
    panel.spin_importe.setValue(1000)

    panel._crear()

    assert obtener_repositorio(conn, "Profesional").obtener(id_prof)["CondicionFiscal"] == "Monotributo"


def test_crear_sin_origen_elegido_guarda_la_condicion_fiscal_sin_romper(qtbot, conn):
    """Sin ningún Profesional/PersonaFamilia elegido en la búsqueda, no
    hay origen al que escribirle de vuelta — el dato se guarda igual en
    el registro manual, sin lanzar ninguna excepción."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.campo_nombre.setText("Juan Pérez")
    panel.combo_condicion_fiscal.setCurrentText("Monotributo")
    panel.spin_importe.setValue(1000)

    panel._crear()

    registros = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert registros[0]["CondicionFiscal"] == "Monotributo"


def test_tabla_de_ingreso_de_datos_tiene_columna_condicion_fiscal(qtbot, conn):
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", CondicionFiscal="Monotributo", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    assert panel.tabla.horizontalHeaderItem(panel._COL_CONDICION_FISCAL).text() == "Condición fiscal"
    assert panel.tabla.item(0, panel._COL_CONDICION_FISCAL).text() == "Monotributo"


def test_tabla_de_ingreso_de_datos_muestra_fecha_en_formato_dd_mm_yyyy(qtbot, conn):
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    assert panel.tabla.item(0, panel._COL_FECHA).text() == "10-11-2026"


def test_tabla_de_ingreso_de_datos_queda_ordenada_por_fecha_titular_cuit(qtbot, conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-11-05", NombreCompleto="Viejo", CUIT="3", Importe=100)
    repo.crear(Fecha="2026-11-20", NombreCompleto="Reciente B", CUIT="2", Importe=100)
    repo.crear(Fecha="2026-11-20", NombreCompleto="Reciente A", CUIT="1", Importe=100)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    nombres = [panel.tabla.item(fila, panel._COL_NOMBRE).text() for fila in range(panel.tabla.rowCount())]
    assert nombres == ["Reciente A", "Reciente B", "Viejo"]


def test_tabla_de_ingreso_de_datos_es_ordenable_por_encabezado(qtbot, conn):
    """Pedido explícito de la clienta: "Al pinchar en la tabla que sea
    ordenable" — click en el encabezado de "Nombre completo" ordena
    alfabéticamente, y seleccionar una fila después de ordenar sigue
    trayendo el registro CORRECTO al formulario (no el de su posición
    original, que ya no coincide con la visual)."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-11-05", NombreCompleto="Zulema", CUIT="20111111112", Importe=100)
    repo.crear(Fecha="2026-11-06", NombreCompleto="Ana", CUIT="20222222223", Importe=200)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos

    panel.tabla.sortItems(panel._COL_NOMBRE, Qt.SortOrder.AscendingOrder)
    nombres = [panel.tabla.item(fila, panel._COL_NOMBRE).text() for fila in range(panel.tabla.rowCount())]
    assert nombres == ["Ana", "Zulema"]

    panel.tabla.selectRow(0)
    assert panel.campo_nombre.text() == "Ana"
    assert panel.campo_cuit.text() == "20222222223"


def test_f5_en_ingreso_de_datos_resetea_tambien_el_orden_de_la_tabla(qtbot, conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-11-05", NombreCompleto="Zulema", Importe=100)
    repo.crear(Fecha="2026-11-20", NombreCompleto="Ana", Importe=200)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.tabla.sortItems(panel._COL_NOMBRE, Qt.SortOrder.AscendingOrder)
    assert panel.tabla.item(0, panel._COL_NOMBRE).text() == "Ana"

    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.reiniciar()

    # Vuelve al orden natural (Fecha más reciente arriba): "Ana" (20)
    # antes que "Zulema" (05), por fecha, no por el sort alfabético
    # que se había aplicado.
    assert panel.tabla.item(0, panel._COL_NOMBRE).text() == "Ana"
    assert panel.tabla.item(1, panel._COL_NOMBRE).text() == "Zulema"
    assert panel.tabla.horizontalHeader().sortIndicatorSection() == -1


def test_crear_con_filtros_activos_los_resetea_al_terminar(qtbot, conn):
    """Pedido explícito de la clienta: "Si ingreso un concepto con un
    filtro activo, al terminar de ingresarlo quiero que resetee a su
    estado original a todos los filtros en los cuales había
    seleccionado algo"."""
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-05", NombreCompleto="Alguien Ya Cargado", Importe=100,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.filtro_nombre.setText("algo que no matchea")
    panel.filtro_cuit.setText("20111111112")

    panel.campo_nombre.setText("Juan Pérez")
    panel.spin_importe.setValue(1000)
    panel._crear()

    assert panel.filtro_nombre.text() == ""
    assert panel.filtro_cuit.text() == ""
    assert panel.filtro_periodo.currentIndex() == 0
    assert panel.filtro_titular.currentIndex() == 0


def test_eliminar_borra_el_registro_seleccionado(qtbot, conn):
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.tabla.selectRow(0)

    panel._eliminar()

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").listar() == []


def test_eliminar_sobre_registro_de_caso_especial_avisa_en_vez_de_romper(qtbot, conn, monkeypatch):
    """Bug real: un registro generado desde "Myrian Castro"/"Inquilinos"/
    "Rendición IT Expert SRL" queda referenciado por su propia tabla de
    rastreo (`InstanciaFacturacionMyrianCastro`, acá) — `PRAGMA foreign_keys
    = ON` bloquea el DELETE directo desde "Transferencias recibidas" con
    `sqlite3.IntegrityError`. Antes de este fix, esa excepción no se
    atrapaba en ningún lado (un error no manejado en un slot de Qt
    desaparece en silencio) — ahora se avisa y se indica el camino
    correcto ("Deshacer" en "Facturas para emitir")."""
    from app.negocio.facturacion_myrian_castro import generar_facturas, guardar_configuracion

    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: avisos.append(a) or None))
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Castro")
    guardar_configuracion(conn, IdProfesional=id_profesional)
    generar_facturas(conn, "2026-11", importe_concepto1=1000, importe_concepto2=2000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_ingreso_datos
    panel.actualizar()
    panel.tabla.selectRow(0)
    registros_antes = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()

    panel._eliminar()

    assert len(avisos) == 1
    assert obtener_repositorio(conn, "RegistroFacturacionMensual").listar() == registros_antes


# ----------------------------------------------------------------- Listado por período

def test_combo_periodo_arranca_en_periodo_anterior(qtbot, conn):
    """Pedido explícito de la clienta: "Quiero que por defecto el
    período seleccionado sea el anterior" — mismo criterio que el
    resto de las solapas de este formulario."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    assert panel.combo_periodo.currentData() == periodo_anterior(periodo_actual(conn))


def test_filtro_periodo_anterior_muestra_registros_de_ese_periodo(qtbot, conn):
    periodo_anterior_real = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo_anterior_real}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    # Default ya es "Período anterior" (ver test de arriba), así que el
    # registro cargado en ese período ya se ve sin tocar nada.
    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, panel._COL_NOMBRE).text() == "Juan Pérez"

    panel.combo_periodo.setCurrentIndex(0)  # "Período actual"

    assert panel.tabla.rowCount() == 0


def test_filtro_titular_oculta_las_filas_automaticas(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", TitularCuentaReceptora="Celeste - CA Banco Macro",
        Importe=1000, Estado="Pendiente",
    )
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Anterior",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.actualizar()
    assert panel.tabla.rowCount() == 2

    indice = panel.combo_titular.findText("Celeste - CA Banco Macro")
    panel.combo_titular.setCurrentIndex(indice)

    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, panel._COL_NOMBRE).text() == "Juan Pérez"


def test_boton_facturado_cambia_estado(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._facturar(panel._filas[0])

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)["Estado"] == "Facturado"
    assert panel.tabla.item(0, panel._COL_ESTADO).text() == "Facturado"


def test_boton_archivar_pide_motivo_y_lo_guarda(qtbot, conn, monkeypatch):
    periodo = periodo_anterior(periodo_actual(conn))
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("No correspondía", True)))
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._archivar(panel._filas[0])

    registro = obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)
    assert registro["Estado"] == "Archivado"
    assert registro["MotivoArchivado"] == "No correspondía"


def test_boton_archivar_cancelado_no_cambia_nada(qtbot, conn, monkeypatch):
    periodo = periodo_anterior(periodo_actual(conn))
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._archivar(panel._filas[0])

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)["Estado"] == "Pendiente"


def test_boton_deshacer_vuelve_a_pendiente(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Facturado",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._deshacer(panel._filas[0])

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)["Estado"] == "Pendiente"


def test_boton_deshacer_pendiente_generado_por_myrian_castro_lo_elimina(qtbot, conn):
    """Pedido explícito de la clienta: "Deshacer"... "deshace cuando se
    pone el ítem en la lista" — sobre una fila Pendiente generada por
    Myrian Castro, el botón queda HABILITADO (a diferencia de una
    Pendiente común) y, confirmado, elimina el registro del todo."""
    periodo = periodo_anterior(periodo_actual(conn))
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-28", NombreCompleto="Lic. Myrian Castro", Importe=60000, Estado="Pendiente",
    )
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES (?, 1, ?)",
        (periodo, id_registro),
    )
    conn.commit()
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    fila = next(f for f in panel._filas if f.nombre_completo == "Lic. Myrian Castro")
    assert fila.estado == "Pendiente"

    panel._deshacer(fila)

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro) is None


def test_boton_deshacer_pendiente_comun_queda_deshabilitado(qtbot, conn):
    """Una Pendiente manual común (nunca generada por Myrian Castro/
    Inquilinos) sigue sin ninguna opción de "Deshacer" — para eso ya
    está "Eliminar registro" en "Transferencias recibidas"."""
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    fila_idx = next(i for i, f in enumerate(panel._filas) if f.nombre_completo == "Juan Pérez")
    boton = _boton_de_fila(panel.tabla, fila_idx, panel._COL_BOTONES_3, 0)
    assert not boton.isEnabled()


def test_boton_x_invalida_el_registro_y_acumula_total_para_cf(qtbot, conn):
    """Pedido explícito de la clienta: el botón "X" "archiva el
    registro, lo manda a gris, le cambia el estado a Invalido, y genera
    un nuevo registro... 'Total para CF'... el importe va a ir
    acumulando y sumando todos los registros que se van archivando con
    la X. Ejemplo, si ponemos uno de $45000 con la X y luego ponemos
    otro de $5000 con la X, esa fila generada... va a estar en
    Violeta"."""
    from app.gui.estilos import COLOR_VIOLETA

    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_uno = repo.crear(Fecha=f"{periodo}-10", NombreCompleto="Pago uno", Importe=45000)
    id_dos = repo.crear(Fecha=f"{periodo}-11", NombreCompleto="Pago dos", Importe=5000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    fila_uno = next(f for f in panel._filas if f.nombre_completo == "Pago uno")
    panel._invalidar(fila_uno)
    assert repo.obtener(id_uno)["Estado"] == "Invalido"
    total = next(f for f in panel._filas if f.nombre_completo == "Total para CF")
    assert total.importe == 45000
    assert total.estado == "Pendiente"

    fila_dos = next(f for f in panel._filas if f.nombre_completo == "Pago dos")
    panel._invalidar(fila_dos)
    assert repo.obtener(id_dos)["Estado"] == "Invalido"
    total = next(f for f in panel._filas if f.nombre_completo == "Total para CF")
    assert total.importe == 50000  # 45000 + 5000, acumulado

    fila_total_tabla = next(
        fila for fila in range(panel.tabla.rowCount())
        if panel.tabla.item(fila, panel._COL_NOMBRE).text() == "Total para CF"
    )
    assert panel.tabla.item(fila_total_tabla, panel._COL_NOMBRE).background().color() == QColor(COLOR_VIOLETA)


def test_fuente_de_los_registros_es_negra(qtbot, conn):
    """Pedido explícito de la clienta: "que la fuente de los registros
    de la tabla sea negra, no blanca"."""
    from app.gui.estilos import COLOR_TEXTO_OSCURO

    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-05", NombreCompleto="Responsable", CondicionFiscal="Responsable Inscripto", Importe=100,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    assert panel.tabla.item(0, panel._COL_NOMBRE).foreground().color() == QColor(COLOR_TEXTO_OSCURO)


def test_fuente_de_total_para_cf_sigue_siendo_blanca(qtbot, conn):
    """La fila sintética "Total para CF" (violeta) no es un registro
    propio sino un subtotal acumulado — se mantiene en blanco para
    legibilidad sobre ese fondo oscuro, a diferencia del resto de los
    registros, que pasan a negro."""
    from app.gui.estilos import COLOR_TEXTO_CLARO

    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha=f"{periodo}-10", NombreCompleto="Pago uno", Importe=45000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    fila_uno = next(f for f in panel._filas if f.nombre_completo == "Pago uno")
    panel._invalidar(fila_uno)

    fila_total_tabla = next(
        fila for fila in range(panel.tabla.rowCount())
        if panel.tabla.item(fila, panel._COL_NOMBRE).text() == "Total para CF"
    )
    assert panel.tabla.item(fila_total_tabla, panel._COL_NOMBRE).foreground().color() == QColor(COLOR_TEXTO_CLARO)


def test_boton_x_deshabilitado_para_fila_automatica(qtbot, conn):
    """Solo tiene sentido para una fila "manual" (tiene un Importe
    propio que acumular) — una instancia automática no."""
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Anterior",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.actualizar()
    boton_invalidar = _boton_de_fila(panel.tabla, 0, panel._COL_BOTONES_2, 1)
    assert boton_invalidar.isEnabled() is False


def test_boton_x_deshabilitado_si_ya_no_esta_pendiente(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Ya facturado", Importe=1000, Estado="Facturado",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    boton_invalidar = _boton_de_fila(panel.tabla, 0, panel._COL_BOTONES_2, 1)
    assert boton_invalidar.isEnabled() is False


def test_facturar_y_archivar_dejan_el_foco_en_la_primera_fila(qtbot, conn):
    """Pedido explícito de la clienta: "Cuando un concepto de factura o
    se archiva baja como gris abajo de los verdes, estilo el centro de
    mensajería, y el foco queda en el primer registro de la tabla"."""
    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Ana", Importe=100)
    repo.crear(Fecha=f"{periodo}-06", NombreCompleto="Beto", Importe=200)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._facturar(panel._filas[0])

    assert panel.tabla.currentRow() == 0


def test_boton_cuit_copia_al_portapapeles_sin_guiones(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", CUIT="20123456789", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._copiar_cuit(panel._filas[0])

    assert QGuiApplication.clipboard().text() == "20123456789"


def test_boton_concepto_copia_el_texto_resuelto_de_la_fila_automatica(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Anterior",
        ConceptoAFacturar="Servicios profesionales período {mm-yyyy}",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.actualizar()

    panel._copiar_concepto(panel._filas[0])

    anio, mes = periodo.split("-")
    assert QGuiApplication.clipboard().text() == f"Servicios profesionales período {mes}-{anio}"


def test_boton_importe_copia_el_numero_sin_signo_de_moneda_ni_separador_de_miles(qtbot, conn):
    """Pedido explícito de la clienta: "Abajo del botón 'Concepto'
    agregame uno que diga 'Importe' con el símbolo de copiar también
    adelante... Al presionar ahí me copia el importe en números, sin
    signo de moneda ni separadores de miles" — ronda posterior: "en
    lugar de la separación decimal con una coma que la haga con un
    punto, es la forma en que la toma la página de ARCA"."""
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=150000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._copiar_importe(panel._filas[0])

    assert QGuiApplication.clipboard().text() == "150000.00"


def test_boton_importe_deshabilitado_para_fila_automatica_sin_importe_propio(qtbot, conn):
    """Una instancia "auto" no tiene `Importe` propio (no es una
    transferencia real) — el botón "Importe" no tiene nada que copiar."""
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Anterior",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.actualizar()
    boton_importe = _boton_de_fila(panel.tabla, 0, panel._COL_BOTONES_4, 1)
    assert boton_importe.isEnabled() is False


def test_botones_de_fila_quedan_en_el_orden_pedido(qtbot, conn):
    """Pedido explícito de la clienta: "Cambiamos el orden de los
    botones al final de cada registro. 'Editar' primero, 'Facturado'
    segundo, 'Archivar' tercero, Flecha Deshacer cuarto, '{ícono}CUIT'
    quinto, '{ícono}Concepto' sexto" + (ronda posterior) "Ubicame un
    botón chico... con una 'X' entre el botón 'Archivar' y el botón
    'Deshacer'" + (ronda posterior) "hacer una doble fila de botones al
    final de la línea para ganar ese espacio de ancho" + (ronda
    posterior) "La etiqueta del botón 'X' cambiala a 'Acumular'" +
    "Abajo del botón 'Concepto' agregame uno que diga 'Importe'" — el
    mismo orden de lectura de siempre, ahora leyendo cada columna de
    arriba hacia abajo antes de pasar a la siguiente."""
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo_anterior(periodo_actual(conn))}-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    textos = [
        _boton_de_fila(panel.tabla, 0, columna, posicion).text()
        for columna, posicion in (
            (panel._COL_BOTONES_1, 0), (panel._COL_BOTONES_1, 1),
            (panel._COL_BOTONES_2, 0), (panel._COL_BOTONES_2, 1),
            (panel._COL_BOTONES_3, 0), (panel._COL_BOTONES_3, 1),
            (panel._COL_BOTONES_4, 0), (panel._COL_BOTONES_4, 1),
        )
    ]
    assert textos == [
        "Editar", "Facturado", "Archivar", "Acumular", "↩", "📋 CUIT", "📋 Concepto", "📋 Importe",
    ]


def test_colores_de_fila_por_condicion_fiscal(qtbot, conn):
    """Pedido explícito de la clienta: "En la tabla dentro de los
    verdes que ordene primero por período, luego por Condición
    fiscal, poniendo arriba los que son Responsables inscriptos, esos
    registros tienen que estar en rojo... Exentos... naranja...
    Monotributo en color amarillo... Consumidor Final con color
    verde"."""
    from app.gui.estilos import COLOR_AMARILLO, COLOR_NARANJA, COLOR_ROJO, COLOR_VERDE

    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Responsable", CondicionFiscal="Responsable Inscripto", Importe=100,
    )
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Exento", CondicionFiscal="Exento", Importe=100)
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Mono", CondicionFiscal="Monotributo", Importe=100)
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="CF", CondicionFiscal="Consumidor Final", Importe=100)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    colores = {
        panel.tabla.item(fila, panel._COL_NOMBRE).text(): panel.tabla.item(fila, panel._COL_NOMBRE).background().color()
        for fila in range(panel.tabla.rowCount())
    }
    assert colores["Responsable"] == QColor(COLOR_ROJO)
    assert colores["Exento"] == QColor(COLOR_NARANJA)
    assert colores["Mono"] == QColor(COLOR_AMARILLO)
    assert colores["CF"] == QColor(COLOR_VERDE)


def test_colores_de_fila_condicion_fiscal_en_blanco_cae_a_verde(qtbot, conn):
    from app.gui.estilos import COLOR_VERDE

    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo_anterior(periodo_actual(conn))}-05", NombreCompleto="Sin condición", Importe=100,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    assert panel.tabla.item(0, panel._COL_NOMBRE).background().color() == QColor(COLOR_VERDE)


def test_orden_por_nivel_de_color_dentro_del_mismo_periodo(qtbot, conn):
    """Pedido explícito de la clienta: dentro de los pendientes de un
    mismo período, rojo arriba, luego naranja, amarillo y verde."""
    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="CF", CondicionFiscal="Consumidor Final", Importe=100)
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Mono", CondicionFiscal="Monotributo", Importe=100)
    repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Responsable", CondicionFiscal="Responsable Inscripto", Importe=100,
    )
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Exento", CondicionFiscal="Exento", Importe=100)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    nombres = [panel.tabla.item(fila, panel._COL_NOMBRE).text() for fila in range(panel.tabla.rowCount())]
    assert nombres == ["Responsable", "Exento", "Mono", "CF"]


def test_orden_por_nivel_no_lo_pisa_el_sort_nativo_de_qt_por_fecha(qtbot, conn):
    """Bug real encontrado al implementar este nivel de color:
    `setSortingEnabled(True)` deja a Qt con un indicador de orden
    DEFAULT (columna 0/Fecha, descendente) ya activo, así que
    `self._filas` quedaba bien ordenada en Python pero la tabla
    mostrada en pantalla la volvía a reordenar por el texto de Fecha —
    invisible mientras las Fechas de prueba coincidían entre sí
    (`test_orden_por_nivel_de_color_dentro_del_mismo_periodo`, que no
    lo hubiera detectado). Acá las Fechas DIFIEREN a propósito (la más
    nueva es justamente la de menor nivel, "verde") para que un sort
    nativo por Fecha descendente la pondría primero — si el bug
    reapareciera, este test lo detecta."""
    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Responsable", CondicionFiscal="Responsable Inscripto", Importe=100,
    )
    repo.crear(Fecha=f"{periodo}-20", NombreCompleto="CF", CondicionFiscal="Consumidor Final", Importe=100)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    nombres = [panel.tabla.item(fila, panel._COL_NOMBRE).text() for fila in range(panel.tabla.rowCount())]
    assert nombres == ["Responsable", "CF"]


def test_grises_quedan_al_final_despues_de_los_niveles_de_color(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_cf = repo.crear(Fecha=f"{periodo}-05", NombreCompleto="CF", CondicionFiscal="Consumidor Final", Importe=100)
    repo.actualizar(id_cf, Estado="Facturado")
    repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Responsable", CondicionFiscal="Responsable Inscripto", Importe=100,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    nombres = [panel.tabla.item(fila, panel._COL_NOMBRE).text() for fila in range(panel.tabla.rowCount())]
    assert nombres == ["Responsable", "CF"]


def test_check_mostrar_registros_anteriores_por_defecto_destildado(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    assert panel.check_mostrar_anteriores.isChecked() is False


def test_check_mostrar_registros_anteriores_trae_periodos_previos(qtbot, conn):
    """Pedido explícito de la clienta: "Si está seleccionado, muestra
    en la tabla los registros anteriores al período seleccionado; si no
    esta seleccionado solo muestra desde el período seleccionado en
    adelante"."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-10-05", NombreCompleto="Registro viejo", Importe=500)
    repo.crear(Fecha="2026-11-05", NombreCompleto="Registro del período", Importe=1000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))

    assert {f.nombre_completo for f in panel._filas} == {"Registro del período"}

    panel.check_mostrar_anteriores.setChecked(True)

    assert {f.nombre_completo for f in panel._filas} == {"Registro viejo", "Registro del período"}


def test_mostrar_anteriores_excluye_facturados_y_archivados_de_periodos_viejos(qtbot, conn):
    """Pedido explícito de la clienta, ronda posterior: "Se mantienen
    los grises a la vista mientras el período seleccionado sea igual o
    anterior al registro, si es posterior se saca de la vista. Solo se
    mantienen los registros anteriores a la vista si no están
    archivados o facturados" — con "Mostrar registros anteriores"
    tildado, de un período VIEJO solo entran los Pendientes; uno ya
    Facturado/Archivado de ese período viejo queda afuera. El período
    EXACTAMENTE seleccionado sigue mostrando sus grises como siempre."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-10-05", NombreCompleto="Viejo pendiente", Importe=100)
    id_viejo_facturado = repo.crear(Fecha="2026-10-06", NombreCompleto="Viejo facturado", Importe=200)
    repo.actualizar(id_viejo_facturado, Estado="Facturado")
    id_actual_facturado = repo.crear(Fecha="2026-11-05", NombreCompleto="Actual facturado", Importe=300)
    repo.actualizar(id_actual_facturado, Estado="Facturado")
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))
    panel.check_mostrar_anteriores.setChecked(True)

    nombres = {f.nombre_completo for f in panel._filas}
    assert nombres == {"Viejo pendiente", "Actual facturado"}


def test_f5_resetea_el_check_mostrar_registros_anteriores(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.check_mostrar_anteriores.setChecked(True)

    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.reiniciar()

    assert panel.check_mostrar_anteriores.isChecked() is False


def test_seleccionar_una_fila_entera_habilita_duplicar_registro(qtbot, conn):
    """Pedido explícito de la clienta: "Recordá que al seleccionar
    algo de la tabla aplica no a la celda sino al registro entero"."""
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo_anterior(periodo_actual(conn))}-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    assert panel.boton_duplicar.isEnabled() is False

    panel.tabla.selectRow(0)

    assert panel.boton_duplicar.isEnabled() is True


def test_tabla_de_facturas_para_emitir_es_ordenable_por_encabezado(qtbot, conn):
    """Pedido explícito de la clienta: "Al pinchar en la tabla que sea
    ordenable" — después de ordenar por "Nombre completo", seleccionar
    la fila trae el registro CORRECTO (los botones por fila, que ya
    capturan su propia `FilaFacturacion` por clausura, también siguen
    actuando sobre el registro correcto)."""
    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Zulema", CUIT="20111111112", Importe=100)
    repo.crear(Fecha=f"{periodo}-06", NombreCompleto="Ana", CUIT="20222222223", Importe=200)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel.tabla.sortItems(panel._COL_NOMBRE, Qt.SortOrder.AscendingOrder)
    nombres = [panel.tabla.item(fila, panel._COL_NOMBRE).text() for fila in range(panel.tabla.rowCount())]
    assert nombres == ["Ana", "Zulema"]

    panel.tabla.selectRow(0)
    assert panel._fila_seleccionada.nombre_completo == "Ana"


def test_f5_en_facturas_para_emitir_resetea_tambien_el_orden_de_la_tabla(qtbot, conn):
    """F5 (`reiniciar()`) vuelve el período a "Período anterior"
    (pedido explícito de la clienta: "a presionar F5... que esté
    seleccionado el período anterior, no el actual", mismo índice que
    el default de `__init__`) — los datos de este test se cargan ahí a
    propósito."""
    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Zulema", Importe=100)
    repo.crear(Fecha=f"{periodo}-20", NombreCompleto="Ana", Importe=200)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData(periodo))
    panel.actualizar()
    panel.tabla.sortItems(panel._COL_NOMBRE, Qt.SortOrder.AscendingOrder)
    assert panel.tabla.item(0, panel._COL_NOMBRE).text() == "Ana"

    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.reiniciar()

    # Orden natural (período, luego nivel de color, luego nombre — ver
    # `clave_orden_facturas_para_emitir`): las dos quedan en el mismo
    # nivel ("verde", Condición fiscal en blanco), así que el desempate
    # es por nombre — "Ana" antes que "Zulema" — no el orden alfabético
    # por ESTA razón que se había aplicado al ordenar por encabezado.
    assert panel.tabla.item(0, panel._COL_NOMBRE).text() == "Ana"
    assert panel.tabla.item(1, panel._COL_NOMBRE).text() == "Zulema"
    assert panel.tabla.horizontalHeader().sortIndicatorSection() == -1


def test_duplicar_registro_deshabilitado_para_fila_automatica(qtbot, conn):
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.actualizar()

    panel.tabla.selectRow(0)

    assert panel.boton_duplicar.isEnabled() is False


def test_duplicar_registro_crea_copia_y_abre_editar(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "Cuando duplico me genera la
    linea y me ofrecer cargar los datos necesarios para completar el
    registro"."""
    from app.gui.pantallas.facturacion_mensual import _DialogoEditarRegistroFacturacion

    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_original = repo.crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))
    panel.tabla.selectRow(0)

    dialogos_abiertos = []

    def _cargar_importe(self, *a, **k):
        dialogos_abiertos.append(self)
        self.spin_importe.setValue(500)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoEditarRegistroFacturacion, "exec", _cargar_importe)

    panel._duplicar_registro()

    assert len(dialogos_abiertos) == 1
    registros = repo.listar()
    assert len(registros) == 2
    nuevo = next(r for r in registros if r["IdRegistroFacturacion"] != id_original)
    assert nuevo["NombreCompleto"] == "Juan Pérez"
    assert nuevo["Importe"] == 500  # el valor cargado en "Editar" tras duplicar


def test_duplicar_registro_sin_seleccion_no_hace_nada(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._duplicar_registro()  # no debe romper sin ninguna fila seleccionada

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").listar() == []


def test_boton_editar_actualiza_una_fila_manual(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "al presionarlo primero quiero
    que me habilite la posibilidad de editar cualquier dato"."""
    from app.gui.pantallas.facturacion_mensual import _DialogoEditarRegistroFacturacion

    periodo = periodo_anterior(periodo_actual(conn))
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    def _carga_datos(self, *a, **k):
        self.campo_cuit.setText("20-12345678-9")
        self.combo_condicion_fiscal.setCurrentText("Monotributo")
        self.spin_importe.setValue(5000)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoEditarRegistroFacturacion, "exec", _carga_datos)
    panel._editar_registro(panel._filas[0])

    registro = obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)
    assert registro["CUIT"] == "20-12345678-9"
    assert registro["CondicionFiscal"] == "Monotributo"
    assert registro["Importe"] == 5000


def test_boton_editar_de_fila_automatica_edita_el_profesional(qtbot, conn, monkeypatch):
    from app.gui.pantallas.facturacion_mensual import _DialogoEditarRegistroFacturacion

    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Anterior",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.actualizar()

    def _carga_datos(self, *a, **k):
        self.campo_cuit.setText("27-36070691-0")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(_DialogoEditarRegistroFacturacion, "exec", _carga_datos)
    panel._editar_registro(panel._filas[0])

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert profesional["CUIT"] == "27-36070691-0"


def test_dialogo_editar_deshabilita_campos_que_no_aplican_para_profesional(qtbot, conn):
    """Pedido explícito de la clienta: "Relación (si aplica posibilidad
    de cambios)" — un Profesional no tiene Relación ni un único campo
    Nombre editables (ni Fecha/Titular/Importe, que no existen para una
    fila automática)."""
    from app.gui.pantallas.facturacion_mensual import _DialogoEditarRegistroFacturacion

    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Anterior",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.actualizar()
    fila = panel._filas[0]

    dialogo = _DialogoEditarRegistroFacturacion(conn, fila, periodo_anterior(periodo_actual(conn)), parent=panel)

    assert dialogo.campo_cuit.isEnabled() is True
    assert dialogo.combo_condicion_fiscal.isEnabled() is True
    assert dialogo.campo_nombre.isEnabled() is False
    assert dialogo.combo_relacion.isEnabled() is False
    assert dialogo.campo_fecha.isEnabled() is False
    assert dialogo.combo_titular.isEnabled() is False
    assert dialogo.spin_importe.isEnabled() is False


def test_dialogo_editar_habilita_todo_para_una_fila_manual_simple(qtbot, conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))
    panel.actualizar()
    fila = panel._filas[0]

    from app.gui.pantallas.facturacion_mensual import _DialogoEditarRegistroFacturacion
    dialogo = _DialogoEditarRegistroFacturacion(conn, fila, "2026-11", parent=panel)

    for campo in (
        dialogo.campo_fecha, dialogo.campo_nombre, dialogo.campo_cuit, dialogo.combo_condicion_fiscal,
        dialogo.combo_relacion, dialogo.combo_titular, dialogo.spin_importe,
    ):
        assert campo.isEnabled() is True


def test_dialogo_editar_subir_factura_mueve_el_archivo(qtbot, conn, tmp_path, monkeypatch):
    """Pedido explícito de la clienta: "Dentro del cuadro de diálogo
    que abre al poner editar registro agregame un botón para subir un
    comprobante o factura, cuando lo hago levanta y borra un archivo de
    la ruta que selecciono y lo guarda en una nueva carpeta..."."""
    from app.gui.pantallas.facturacion_mensual import _DialogoEditarRegistroFacturacion
    from PySide6.QtWidgets import QFileDialog

    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path))
    origen = tmp_path / "factura.pdf"
    origen.write_text("x")
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-11-10", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=1000)
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(panel.combo_periodo.findData("2026-11"))
    panel.actualizar()
    fila = panel._filas[0]

    dialogo = _DialogoEditarRegistroFacturacion(conn, fila, "2026-11", parent=panel)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(origen), "")))
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a) or None))

    dialogo._subir_factura()

    assert not origen.exists()
    assert any("Juan Pérez" in str(a) for a in avisos)


def test_exportar_pdf_genera_archivo_en_la_carpeta_de_la_seccion(qtbot, conn, tmp_path):
    """Pedido explícito de la clienta: el botón "Exportar a PDF" genera
    el documento dentro de "Módulo personal y familiar/Facturación
    mensual", con el nombre "{periodo filtrado} - Facturación
    mensual.pdf"."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path))
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000, Estado="Pendiente",
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.actualizar()

    panel._exportar_pdf()

    ruta_esperada = tmp_path / "Módulo personal y familiar" / "Facturación mensual" / f"{periodo} - Facturación mensual.pdf"
    assert ruta_esperada.exists()


def test_exportar_pdf_sin_carpeta_base_avisa_sin_romper(qtbot, conn):
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    panel._exportar_pdf()  # no debe lanzar ninguna excepción


def test_tabla_de_listado_tiene_columna_condicion_fiscal(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", CondicionFiscal="Monotributo", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    assert panel.tabla.horizontalHeaderItem(panel._COL_CONDICION_FISCAL).text() == "Condición fiscal"
    assert panel.tabla.item(0, panel._COL_CONDICION_FISCAL).text() == "Monotributo"


def test_tabla_de_listado_muestra_fecha_en_formato_dd_mm_yyyy(qtbot, conn):
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    anio, mes = periodo.split("-")
    assert panel.tabla.item(0, panel._COL_FECHA).text() == f"10-{mes}-{anio}"


def test_fila_acumulada_muestra_importe_sumado_y_facturar_marca_los_dos_movimientos(qtbot, conn):
    """Pedido explícito de la clienta: "si un mismo CUIT tiene varios
    movimientos... tiene que mostrar un solo registro con el acumulado
    en el mes"."""
    periodo = periodo_anterior(periodo_actual(conn))
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_1 = repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", Importe=1000,
    )
    id_2 = repo.crear(
        Fecha=f"{periodo}-20", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", Importe=1500,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo

    assert panel.tabla.rowCount() == 1
    assert panel.tabla.item(0, panel._COL_IMPORTE).text().endswith("2.500,00")

    panel._facturar(panel._filas[0])

    assert repo.obtener(id_1)["Estado"] == "Facturado"
    assert repo.obtener(id_2)["Estado"] == "Facturado"


def test_reiniciar_vuelve_el_filtro_a_anterior_y_todos(qtbot, conn):
    """Pedido explícito de la clienta: "a presionar F5 en 'Facturas
    para emitir' que esté seleccionado el período anterior, no el
    actual" — mismo índice que el default de `__init__`."""
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    panel.combo_periodo.setCurrentIndex(0)
    indice_celeste = panel.combo_titular.findText("Celeste - CA Banco Macro")
    panel.combo_titular.setCurrentIndex(indice_celeste)
    panel.filtro_cuit.setText("20123456789")

    # F5 solo reinicia la solapa ACTIVA (CLAUDE.md) — se para en "Listado
    # por período" antes de disparar `reiniciar()` de la pantalla entera.
    pantalla.pestanas.setCurrentWidget(panel)
    pantalla.reiniciar()

    assert panel.combo_periodo.currentIndex() == 1
    assert panel.combo_titular.currentIndex() == 0
    assert panel.filtro_cuit.text() == ""


def test_filtro_cuit_de_listado_oculta_filas_que_no_coinciden(qtbot, conn):
    """Pedido explícito de la clienta: "Agregame el filtro de CUIT
    también antes del botón en la solapa del listado"."""
    periodo = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=1000,
    )
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-11", NombreCompleto="Ana López", CUIT="27-12345678-3", Importe=1000,
    )
    pantalla = PantallaFacturacionMensual(conn)
    qtbot.addWidget(pantalla)
    panel = pantalla.panel_listado_periodo
    assert panel.tabla.rowCount() == 2

    panel.filtro_cuit.setText("20123456789")  # sin guiones, tiene que interpretarlo igual

    ocultas = [panel.tabla.isRowHidden(fila) for fila in range(panel.tabla.rowCount())]
    assert ocultas.count(False) == 1
    fila_visible = ocultas.index(False)
    assert panel.tabla.item(fila_visible, panel._COL_NOMBRE).text() == "Juan Pérez"
