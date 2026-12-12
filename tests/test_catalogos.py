import pytest
from PySide6.QtWidgets import QDialog, QMessageBox, QTextEdit

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.crud_generico import _DialogoRegistro
from app.gui.pantallas import catalogos
from app.negocio.dias import periodo_actual
from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


_FABRICAS = [
    catalogos.pantalla_localidades,
    catalogos.pantalla_edificios,
    catalogos.pantalla_unidades,
    catalogos.pantalla_consultorios,
    catalogos.pantalla_responsables,
    catalogos.pantalla_tipos_licencia,
    catalogos.pantalla_listas_editables,
    catalogos.pantalla_condiciones_normas,
    catalogos.pantalla_detalles_complementarios_propuesta,
    catalogos.pantalla_profesiones,
    catalogos.pantalla_fechas_especiales,
]


@pytest.mark.parametrize("fabrica", _FABRICAS)
def test_pantalla_catalogo_se_arma_sin_error(qtbot, conn, fabrica):
    pantalla = fabrica(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.tabla_widget.rowCount() == len(pantalla.repositorio.listar())


def test_pantalla_unidades_muestra_nombre_de_edificio(qtbot, conn):
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,))
    conn.commit()

    pantalla = catalogos.pantalla_unidades(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.tabla_widget.item(0, 0).text() == "Torre Norte"
    assert pantalla.tabla_widget.item(0, 1).text() == "1A"


def test_pantalla_unidades_banos_es_cantidad_no_booleano(qtbot, conn):
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento, Banos) VALUES (?, '1A', 2)", (id_edificio,))
    conn.commit()

    pantalla = catalogos.pantalla_unidades(conn)
    qtbot.addWidget(pantalla)
    columna_banos = next(i for i, c in enumerate(pantalla.campos) if c.nombre == "Banos")
    assert pantalla.campos[columna_banos].tipo == "numero"
    assert pantalla.tabla_widget.item(0, columna_banos).text() == "2"


def test_pantalla_unidades_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_unidades(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_pantalla_localidades_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_localidades(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_pantalla_localidades_localidad_es_requerida(qtbot, conn):
    pantalla = catalogos.pantalla_localidades(conn)
    qtbot.addWidget(pantalla)
    campo = next(c for c in pantalla.campos if c.nombre == "Localidad")
    assert campo.requerido is True


def test_pantalla_edificios_usa_combo_de_localidad(qtbot, conn):
    conn.execute(
        "INSERT INTO Localidad (Localidad, Partido, Provincia, Pais) VALUES (?, ?, ?, ?)",
        ("Ramos Mejía", "La Matanza", "Buenos Aires", "Argentina"),
    )
    conn.commit()
    pantalla = catalogos.pantalla_edificios(conn)
    qtbot.addWidget(pantalla)
    campo = next(c for c in pantalla.campos if c.nombre == "IdLocalidad")
    assert campo.tipo == "combo"
    assert "Ramos Mejía" in dict(campo.opciones(conn)).values()


def test_pantalla_edificios_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_edificios(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_pantalla_edificios_campo_libre_se_guarda_y_se_ve_en_la_tabla(qtbot, conn):
    pantalla = catalogos.pantalla_edificios(conn)
    qtbot.addWidget(pantalla)

    def _dialogo_con_nombre_y_campo_libre(self, *a, **k):
        self._entradas["Nombre"].setText("Torre Norte")
        self._entradas["CampoLibre1"].setText("Dato extra")
        return QDialog.DialogCode.Accepted

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _dialogo_con_nombre_y_campo_libre)
    pantalla._nuevo()
    monkeypatch.undo()

    columna_campo_libre = next(i for i, c in enumerate(pantalla.campos) if c.nombre == "CampoLibre1")
    assert pantalla.tabla_widget.item(0, columna_campo_libre).text() == "Dato extra"


def test_pantalla_consultorios_muestra_edificio_y_unidad(qtbot, conn):
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,))
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    conn.execute("INSERT INTO Consultorio (IdUnidad, NumeroConsultorio) VALUES (?, 3)", (id_unidad,))
    conn.commit()

    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)
    assert "Torre Norte" in pantalla.tabla_widget.item(0, 0).text()
    assert pantalla.tabla_widget.item(0, 1).text() == "3"


def test_pantalla_consultorios_numero_no_numerico_no_persiste(qtbot, conn, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,))
    conn.commit()

    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)

    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    dialogo._entradas["IdUnidad"].setCurrentIndex(0)
    dialogo._entradas["NumeroConsultorio"].setText("uno")
    dialogo._validar_y_aceptar()

    assert dialogo.result() != QDialog.DialogCode.Accepted
    assert conn.execute("SELECT COUNT(*) c FROM Consultorio").fetchone()["c"] == 0


def test_pantalla_consultorios_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_editar_consultorio_cambia_numero_renombra_carpeta_de_imagenes(qtbot, conn, tmp_path, monkeypatch):
    """Pedido explícito de la clienta: la carpeta de imágenes del
    consultorio usa un nombre descriptivo ("Consultorio_{Localidad}_
    {Edificio}_{Departamento}_C{Número}") en vez del ID interno — al
    cambiar el Número desde esta pantalla, la carpeta se renombra sola,
    sin perder los archivos ya cargados (ver `_al_actualizar_
    consultorio`). Este edificio no tiene Localidad asignada, así que
    el nombre de carpeta cae al placeholder "?" saneado ("_") para ese
    tramo, como cualquier otro dato faltante."""
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,))
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    conn.execute("INSERT INTO Consultorio (IdUnidad, NumeroConsultorio) VALUES (?, 1)", (id_unidad,))
    conn.commit()

    carpeta_vieja = tmp_path / "Sistema DF" / "Imagenes" / "Consultorio___Torre Norte_1A_C1"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_widget.selectRow(0)

    def _cambia_numero(self, *a, **k):
        self._entradas["NumeroConsultorio"].setText("2")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _cambia_numero)
    pantalla._editar()

    assert conn.execute("SELECT NumeroConsultorio FROM Consultorio").fetchone()["NumeroConsultorio"] == 2
    carpeta_nueva = tmp_path / "Sistema DF" / "Imagenes" / "Consultorio___Torre Norte_1A_C2"
    assert (carpeta_nueva / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_editar_valor_hora_regular_consultorio_recalcula_vacaciones_agendadas(qtbot, conn, monkeypatch):
    """Aclaración explícita de la clienta sobre Vacaciones: "no se tiene
    que congelar el valor ya que puede haber cambios en los valores de
    los consultorios para el momento de las vacaciones" — acá el
    cambio viene de una edición DIRECTA del catálogo (no de un
    aumento, ver `test_aumentos.py` para ese otro camino), mismo
    criterio exacto (`_al_actualizar_consultorio` llama a `recalcular_
    vacaciones_consultorio`)."""
    from app.negocio.vacaciones import crear_vacacion

    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre Norte")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Lo Veci")
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2026-01-01",
    )
    id_vacacion, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2027-01-04", fecha_hasta="2027-01-04")
    vacacion_antes = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_widget.selectRow(0)

    def _duplica_el_valor(self, *a, **k):
        self._entradas["ValorHoraRegularActual"].setText("2000")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _duplica_el_valor)
    pantalla._editar()

    vacacion_despues = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert vacacion_despues["ValorBonificado"] == pytest.approx(vacacion_antes["ValorBonificado"] * 2)


def test_editar_valor_hora_regular_consultorio_recalcula_licencias_agendadas(qtbot, conn, monkeypatch):
    """Ronda "todo lo que hoy por hoy congele un valor para el
    futuro... vacación, licencia, hora aislada, etc": mismo criterio
    exacto que el test de arriba (Vacaciones), acá para Licencias
    (`_al_actualizar_consultorio` llama también a `recalcular_
    licencias_consultorio`)."""
    from app.negocio.licencias import crear_licencia

    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre Norte")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Lo Veci")
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2026-01-01",
    )
    id_tipo = obtener_repositorio(conn, "TipoLicencia").listar(Nombre="Licencia médica")[0]["IdTipoLicencia"]
    id_licencia, _ = crear_licencia(
        conn, id_profesional=id_prof, id_tipo_licencia=id_tipo,
        fecha_desde="2027-01-04", fecha_hasta="2027-01-04",
    )
    licencia_antes = obtener_repositorio(conn, "Licencia").obtener(id_licencia)

    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_widget.selectRow(0)

    def _duplica_el_valor(self, *a, **k):
        self._entradas["ValorHoraRegularActual"].setText("2000")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _duplica_el_valor)
    pantalla._editar()

    licencia_despues = obtener_repositorio(conn, "Licencia").obtener(id_licencia)
    assert licencia_despues["ValorBonificado"] == pytest.approx(licencia_antes["ValorBonificado"] * 2)


def test_editar_valor_hora_aislada_consultorio_actualiza_tarifa_congelada_de_aisladas_agendadas(
    qtbot, conn, monkeypatch,
):
    """Mismo gap, para `ReservaAislada.ValorHoraAlMomentoDeLaReserva`:
    antes de esta ronda, solo un aumento (`confirmar_aumento`)
    actualizaba la tarifa congelada de una aislada agendada — una
    edición DIRECTA del catálogo nunca las tocaba. Se trata como "un
    aumento que rige desde el período actual en adelante", ya que una
    edición de catálogo no tiene ningún período propio."""
    from app.negocio.dias import periodo_actual
    from app.negocio.reservas import crear_reserva_aislada

    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Torre Norte")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1A")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraAisladaActual=500,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Lo Veci")
    periodo = periodo_actual(conn)
    id_aislada_del_periodo, _ = crear_reserva_aislada(
        conn, id_profesional=id_prof, id_consultorio=id_consultorio,
        fecha=f"{periodo}-28", hora_inicio=9, hora_fin=10,
    )
    id_aislada_mes_anterior, _ = crear_reserva_aislada(
        conn, id_profesional=id_prof, id_consultorio=id_consultorio,
        fecha="2026-01-05", hora_inicio=9, hora_fin=10, periodo_imputado=periodo,
    )

    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_widget.selectRow(0)

    def _duplica_el_valor(self, *a, **k):
        self._entradas["ValorHoraAisladaActual"].setText("1000")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _duplica_el_valor)
    pantalla._editar()

    repo = obtener_repositorio(conn, "ReservaAislada")
    assert repo.obtener(id_aislada_del_periodo)["ValorHoraAlMomentoDeLaReserva"] == pytest.approx(1000)
    assert repo.obtener(id_aislada_mes_anterior)["ValorHoraAlMomentoDeLaReserva"] == pytest.approx(500)


def test_editar_localidad_cambia_nombre_renombra_carpeta_de_imagenes(qtbot, conn, tmp_path, monkeypatch):
    """Mismo pedido que el test de arriba, extendido a Localidad/
    Edificio/Unidad ("la idea es que se replique el formato de ruta
    para otros elementos")."""
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.execute("INSERT INTO Localidad (Localidad) VALUES ('Ramos Mejia')")
    conn.commit()

    carpeta_vieja = tmp_path / "Sistema DF" / "Imagenes" / "Localidad_Ramos Mejia"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    pantalla = catalogos.pantalla_localidades(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_widget.selectRow(0)

    def _cambia_nombre(self, *a, **k):
        self._entradas["Localidad"].setText("Haedo")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _cambia_nombre)
    pantalla._editar()

    carpeta_nueva = tmp_path / "Sistema DF" / "Imagenes" / "Localidad_Haedo"
    assert (carpeta_nueva / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_editar_edificio_cambia_nombre_renombra_carpeta_de_imagenes(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.execute("INSERT INTO Localidad (Localidad) VALUES ('Ramos Mejia')")
    id_localidad = conn.execute("SELECT IdLocalidad FROM Localidad").fetchone()["IdLocalidad"]
    conn.execute("INSERT INTO Edificio (Nombre, IdLocalidad) VALUES ('Imperio', ?)", (id_localidad,))
    conn.commit()

    carpeta_vieja = tmp_path / "Sistema DF" / "Imagenes" / "Edificio_Ramos Mejia_Imperio"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    pantalla = catalogos.pantalla_edificios(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_widget.selectRow(0)

    def _cambia_nombre(self, *a, **k):
        self._entradas["Nombre"].setText("Torre Norte")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _cambia_nombre)
    pantalla._editar()

    carpeta_nueva = tmp_path / "Sistema DF" / "Imagenes" / "Edificio_Ramos Mejia_Torre Norte"
    assert (carpeta_nueva / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_editar_unidad_cambia_departamento_renombra_carpeta_de_imagenes(qtbot, conn, tmp_path, monkeypatch):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = ? WHERE IdConfiguracion = 1", (str(tmp_path),))
    conn.execute("INSERT INTO Localidad (Localidad) VALUES ('Ramos Mejia')")
    id_localidad = conn.execute("SELECT IdLocalidad FROM Localidad").fetchone()["IdLocalidad"]
    conn.execute("INSERT INTO Edificio (Nombre, IdLocalidad) VALUES ('Imperio', ?)", (id_localidad,))
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '7mo L')", (id_edificio,))
    conn.commit()

    carpeta_vieja = tmp_path / "Sistema DF" / "Imagenes" / "Unidad_Ramos Mejia_Imperio_7mo L"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    pantalla = catalogos.pantalla_unidades(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla_widget.selectRow(0)

    def _cambia_departamento(self, *a, **k):
        self._entradas["Departamento"].setText("1A")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _cambia_departamento)
    pantalla._editar()

    carpeta_nueva = tmp_path / "Sistema DF" / "Imagenes" / "Unidad_Ramos Mejia_Imperio_1A"
    assert (carpeta_nueva / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_fechas_especiales_tipo_es_combo_cerrado(qtbot, conn):
    """Sección 3.17 + 8.2: el Tipo tiene que salir de ListasEditables, no
    ser texto libre — feriados.py compara por string exacto, un typo acá
    rompe en silencio el descuento del 100% (hallazgo de la auditoría)."""
    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    combo_tipo = dialogo._entradas["Tipo"]
    assert combo_tipo.isEditable() is False
    textos = [combo_tipo.itemText(i) for i in range(combo_tipo.count())]
    assert "Feriado nacional" in textos
    assert textos[0] == "Feriado nacional"


def test_fechas_especiales_activo_queda_centralizado(qtbot, conn):
    """Pedido explícito de la clienta: "Activo" centralizado."""
    from PySide6.QtCore import Qt

    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-12-25", Descripcion="Navidad", Activo=1)
    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)

    # Columnas: Fecha(0), Descripción(1), Tipo(2), "% especial"(3), Activo(4).
    assert pantalla.tabla_widget.item(0, 4).textAlignment() == Qt.AlignmentFlag.AlignCenter


def test_fechas_especiales_descripcion_y_tipo_se_llevan_el_ancho_sobrante(qtbot, conn):
    """Pedido explícito de la clienta: "dale mas ancho a las columnas
    Descripción y Tipo" — "Descripcion" es `columna_prioritaria` (mitad
    del sobrante); "Fecha"/"Activo"/campos libres quedan `ancho_fijo`,
    así que "Tipo" es la única columna del reparto de la otra mitad y se
    la lleva entera."""
    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(900, 800)
    qtbot.waitExposed(pantalla)

    ancho_fecha_antes = pantalla.tabla_widget.columnWidth(0)
    ancho_descripcion_antes = pantalla.tabla_widget.columnWidth(1)
    ancho_tipo_antes = pantalla.tabla_widget.columnWidth(2)
    ancho_porcentaje_antes = pantalla.tabla_widget.columnWidth(3)  # "% especial" (ancho_fijo)
    ancho_activo_antes = pantalla.tabla_widget.columnWidth(4)
    pantalla.resize(1900, 800)
    qtbot.wait(50)

    assert pantalla.tabla_widget.columnWidth(1) > ancho_descripcion_antes  # "Descripción"
    assert pantalla.tabla_widget.columnWidth(2) > ancho_tipo_antes  # "Tipo"
    assert pantalla.tabla_widget.columnWidth(0) == ancho_fecha_antes
    assert pantalla.tabla_widget.columnWidth(3) == ancho_porcentaje_antes
    assert pantalla.tabla_widget.columnWidth(4) == ancho_activo_antes


def test_consultorios_tiene_tamano_de_escritorio_ademas_del_ambiente(qtbot, conn):
    """LargoEscritorio/AnchoEscritorio son el tamaño del mueble, distinto
    de Largo/Ancho (el ambiente) — pedido puntual de la clienta, sin
    ningún filtro propio en Oferta de consultorios todavía."""
    conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Torre Norte')")
    id_edificio = conn.execute("SELECT IdEdificio FROM Edificio").fetchone()["IdEdificio"]
    conn.execute("INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,))
    id_unidad = conn.execute("SELECT IdUnidad FROM Unidad").fetchone()["IdUnidad"]
    conn.commit()

    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    dialogo._entradas["IdUnidad"].setCurrentIndex(dialogo._entradas["IdUnidad"].findData(id_unidad))
    dialogo._entradas["NumeroConsultorio"].setText("5")
    dialogo._entradas["Largo"].setText("4")
    dialogo._entradas["Ancho"].setText("3")
    dialogo._entradas["LargoEscritorio"].setText("1.2")
    dialogo._entradas["AnchoEscritorio"].setText("0.6")

    valores = dialogo.valores()
    assert valores["Largo"] == 4.0
    assert valores["Ancho"] == 3.0
    assert valores["LargoEscritorio"] == 1.2
    assert valores["AnchoEscritorio"] == 0.6


def test_consultorios_tamano_es_combo_cerrado_con_los_tres_predefinidos(qtbot, conn):
    """Antes era texto libre: el filtro de tamaño de Oferta de
    consultorios compara por igualdad exacta, un valor fuera de catálogo
    ahí (ej. "Pequeño" en vez de "Chico") rompe la coincidencia en
    silencio, mismo motivo que Tipo de fecha especial."""
    pantalla = catalogos.pantalla_consultorios(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    combo_tamano = dialogo._entradas["TamanoClasificacion"]
    assert combo_tamano.isEditable() is False
    textos = [combo_tamano.itemText(i) for i in range(combo_tamano.count())]
    assert textos == ["Sin clasificar", "Grande", "Intermedio", "Chico"]

    combo_tamano.setCurrentIndex(combo_tamano.findData("Grande"))
    assert dialogo.valores()["TamanoClasificacion"] == "Grande"


def test_listas_editables_tipo_lista_es_combo_cerrado_a_los_existentes(qtbot, conn):
    """No se pueden inventar tipos de lista nuevos acá — solo sumar
    valores a un tipo ya usado por algún combo del sistema (pedido de la
    clienta al revisar este catálogo)."""
    pantalla = catalogos.pantalla_listas_editables(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    combo_tipo = dialogo._entradas["TipoLista"]
    assert combo_tipo.isEditable() is False
    tipos = {combo_tipo.itemText(i) for i in range(combo_tipo.count())}
    assert "CondicionFiscal" in tipos
    assert "MedioPago" in tipos


def test_listas_editables_orden_y_activo_quedan_centrados(qtbot, conn):
    """Pedido explícito de la clienta: "Orden" y "Activo" centrados en
    la tabla de Listas editables (no así en el resto de los catálogos,
    que no pidieron este cambio)."""
    from PySide6.QtCore import Qt

    pantalla = catalogos.pantalla_listas_editables(conn)
    qtbot.addWidget(pantalla)
    obtener_repositorio(conn, "ListasEditables").crear(TipoLista="CondicionFiscal", Valor="Otra", Orden=1, Activo=1)
    pantalla.actualizar()

    assert pantalla.tabla_widget.item(0, 2).textAlignment() == Qt.AlignmentFlag.AlignCenter
    assert pantalla.tabla_widget.item(0, 3).textAlignment() == Qt.AlignmentFlag.AlignCenter


def test_listas_editables_valor_y_tipo_lista_ocupan_el_ancho_sobrante(qtbot, conn):
    """Pedido explícito de la clienta: la tabla ocupa todo el ancho de
    la pantalla — "Valor" se lleva la mayor parte del sobrante, "Tipo
    de lista" el resto, "Orden"/"Activo" se quedan en su ancho natural
    (no crecen)."""
    pantalla = catalogos.pantalla_listas_editables(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1600, 800)
    qtbot.waitExposed(pantalla)

    ancho_orden_antes = pantalla.tabla_widget.columnWidth(2)
    ancho_activo_antes = pantalla.tabla_widget.columnWidth(3)
    pantalla.resize(1600, 800)
    qtbot.wait(50)

    assert pantalla.tabla_widget.columnWidth(1) > 300  # "Valor"
    assert pantalla.tabla_widget.columnWidth(0) > 0  # "Tipo de lista" también crece (resto del sobrante)
    assert pantalla.tabla_widget.columnWidth(2) == ancho_orden_antes
    assert pantalla.tabla_widget.columnWidth(3) == ancho_activo_antes


def test_otros_catalogos_no_reparten_ancho_sobrante_sin_columna_prioritaria(qtbot, conn):
    """`columna_prioritaria=None` (default) deja el comportamiento de
    siempre en el resto de los catálogos genéricos — el reparto de
    sobrante es un opt-in explícito, no algo que `PantallaCRUD` les
    sume solo por existir."""
    pantalla = catalogos.pantalla_responsables(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1600, 800)
    qtbot.waitExposed(pantalla)

    ancho_justo = pantalla.tabla_widget.columnWidth(0)
    pantalla.resize(1900, 800)
    qtbot.wait(50)

    assert pantalla.tabla_widget.columnWidth(0) == ancho_justo


def test_campos_libres_apagados_los_saca_de_todos_los_catalogos(qtbot, conn):
    """Un solo parámetro (Configuracion.VisualizarCamposLibres) controla
    los tres campos libres en todos los catálogos a la vez, porque todos
    arman su lista de Campo con `crud_generico.campos_libres(conn)`."""
    obtener_repositorio(conn, "Configuracion").actualizar(1, VisualizarCamposLibres=0)
    for fabrica in [
        catalogos.pantalla_localidades, catalogos.pantalla_edificios, catalogos.pantalla_unidades,
        catalogos.pantalla_consultorios, catalogos.pantalla_responsables, catalogos.pantalla_tipos_licencia,
        catalogos.pantalla_condiciones_normas, catalogos.pantalla_detalles_complementarios_propuesta,
        catalogos.pantalla_profesiones, catalogos.pantalla_listas_editables,
    ]:
        pantalla = fabrica(conn)
        qtbot.addWidget(pantalla)
        nombres = [c.nombre for c in pantalla.campos]
        assert "CampoLibre1" not in nombres
        assert "CampoLibre2" not in nombres
        assert "CampoLibre3" not in nombres


def test_pantalla_condiciones_normas_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_condiciones_normas(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_pantalla_detalles_complementarios_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_detalles_complementarios_propuesta(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


@pytest.mark.parametrize(
    "fabrica, repositorio, campos_crear",
    [
        (catalogos.pantalla_condiciones_normas, "CondicionNorma", {"Numero": 1, "Titulo": "N1", "Texto": "x" * 500}),
        (
            catalogos.pantalla_detalles_complementarios_propuesta, "DetalleComplementarioPropuesta",
            {"Orden": 1, "Titulo": "D1", "Texto": "y" * 500},
        ),
    ],
)
def test_texto_se_achica_para_que_activo_entre_sin_escrolear(qtbot, conn, fabrica, repositorio, campos_crear):
    """Pedido explícito de la clienta: la columna "Texto" (contenido
    largo, tipo="texto_largo") se achica para que "Activo" entre en
    pantalla sin escroleo horizontal — en vez del ancho natural de
    `resizeColumnsToContents()`, que con un párrafo entero la dejaría
    enorme."""
    obtener_repositorio(conn, repositorio).crear(**campos_crear, Activo=1)
    pantalla = fabrica(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1600, 800)
    qtbot.waitExposed(pantalla)

    indice_activo = next(i for i, c in enumerate(pantalla.campos) if c.nombre == "Activo")
    ancho_tabla = pantalla.tabla_widget.viewport().width()
    suma_columnas = sum(pantalla.tabla_widget.columnWidth(c) for c in range(pantalla.tabla_widget.columnCount()))
    assert pantalla.tabla_widget.columnWidth(indice_activo) > 0
    assert suma_columnas <= ancho_tabla + 1  # +1: redondeo del reparto, no escrolea — "Activo" entra sin scroll


@pytest.mark.parametrize(
    "fabrica, repositorio, campos_crear",
    [
        (
            catalogos.pantalla_condiciones_normas, "CondicionNorma",
            {"Numero": 1, "Titulo": "N1", "Texto": "Texto completo de la condición."},
        ),
        (
            catalogos.pantalla_detalles_complementarios_propuesta, "DetalleComplementarioPropuesta",
            {"Orden": 1, "Titulo": "D1", "Texto": "Texto completo del detalle."},
        ),
    ],
)
def test_vista_previa_muestra_el_texto_completo_del_registro_seleccionado(
    qtbot, conn, fabrica, repositorio, campos_crear,
):
    """Pedido explícito de la clienta: un cuadro debajo de los botones
    muestra el texto completo del registro que se pincha en la tabla —
    sin selección, queda vacío (ver placeholder)."""
    obtener_repositorio(conn, repositorio).crear(**campos_crear, Activo=1)
    pantalla = fabrica(conn)
    qtbot.addWidget(pantalla)

    area_texto = pantalla.panel_extra_izquierda.findChild(QTextEdit)
    assert area_texto.toPlainText() == ""

    fila_nueva = pantalla.tabla_widget.rowCount() - 1  # la base ya trae registros sembrados antes de este
    pantalla.tabla_widget.selectRow(fila_nueva)
    assert area_texto.toPlainText() == campos_crear["Texto"]

    pantalla.tabla_widget.clearSelection()
    assert area_texto.toPlainText() == ""


def test_pantalla_profesiones_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_profesiones(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_pantalla_profesiones_tiene_campo_dia_profesion_validado(qtbot, conn):
    """Alimenta el cuadrito "Cumpleaños y días de profesión" de Panel de
    control — ver app.negocio.panel_control."""
    pantalla = catalogos.pantalla_profesiones(conn)
    qtbot.addWidget(pantalla)
    campo = next(c for c in pantalla.campos if c.nombre == "DiaProfesion")
    assert "dd-mm" in campo.etiqueta.lower()  # formato visible en la etiqueta, no solo en el error
    assert campo.validador is not None
    assert campo.validador("25-08") is True
    assert campo.validador("08-25") is False  # día y mes invertidos
    assert campo.validador("no es una fecha") is False


def test_pantalla_listas_editables_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_listas_editables(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_pantalla_responsables_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_responsables(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_pantalla_tipos_licencia_tiene_tres_campos_libres(qtbot, conn):
    pantalla = catalogos.pantalla_tipos_licencia(conn)
    qtbot.addWidget(pantalla)
    nombres = [c.nombre for c in pantalla.campos]
    assert nombres.count("CampoLibre1") == 1
    assert nombres.count("CampoLibre2") == 1
    assert nombres.count("CampoLibre3") == 1


def test_tipos_licencia_bonificacion_y_duracion_alineadas_a_la_derecha(qtbot, conn):
    """Pedido explícito de la clienta: "% Bonificación"/"Duración
    máxima (días)" alineadas a la derecha — campos "numero" sin
    `es_monto`, así que usan `alineado_derecha` en vez de `item_monto`."""
    from PySide6.QtCore import Qt

    obtener_repositorio(conn, "TipoLicencia").crear(
        Nombre="Licencia por estudio", PorcentajeBonificacion=100, DuracionMaximaDias=30,
    )
    conn.commit()
    pantalla = catalogos.pantalla_tipos_licencia(conn)
    qtbot.addWidget(pantalla)

    assert pantalla.tabla_widget.item(0, 1).textAlignment() == Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    assert pantalla.tabla_widget.item(0, 2).textAlignment() == Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def test_tipos_licencia_carga_manual_y_activo_centralizados(qtbot, conn):
    """Pedido explícito de la clienta: "Carga manual" y "Activo"
    centralizados."""
    from PySide6.QtCore import Qt

    obtener_repositorio(conn, "TipoLicencia").crear(Nombre="Licencia por estudio", EsManual=1, Activo=1)
    conn.commit()
    pantalla = catalogos.pantalla_tipos_licencia(conn)
    qtbot.addWidget(pantalla)

    assert pantalla.tabla_widget.item(0, 3).textAlignment() == Qt.AlignmentFlag.AlignCenter
    assert pantalla.tabla_widget.item(0, 4).textAlignment() == Qt.AlignmentFlag.AlignCenter


def test_tipos_licencia_nombre_se_lleva_el_ancho_sobrante(qtbot, conn):
    """Pedido explícito de la clienta: "amplia los anchos de las
    columnas para aprovechar el ancho de la pantalla" — "Nombre" (el
    único campo de texto libre) se lleva el sobrante, mismo mecanismo
    que ya usa Listas editables (`columna_prioritaria`)."""
    pantalla = catalogos.pantalla_tipos_licencia(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1600, 800)
    qtbot.waitExposed(pantalla)

    ancho_bonificacion_antes = pantalla.tabla_widget.columnWidth(1)
    pantalla.resize(1600, 800)
    qtbot.wait(50)

    assert pantalla.tabla_widget.columnWidth(0) > 300  # "Nombre"
    assert pantalla.tabla_widget.columnWidth(1) == ancho_bonificacion_antes  # "% Bonificación" no crece


def test_tabla_de_catalogo_generico_suma_padding_sobre_el_ancho_justo(qtbot, conn):
    """Hallazgo puntual sobre "Nombre" de Tipos de licencia (quedaba muy
    pegada al contenido, sin el padding que ya tienen las tablas de
    Novedades/Llaves) — corregido de una para los ~14 catálogos
    genéricos (`PantallaCRUD.actualizar`), no solo este."""
    obtener_repositorio(conn, "TipoLicencia").crear(
        Nombre="Licencia por estudio prolongado y capacitación profesional",
    )
    conn.commit()
    pantalla = catalogos.pantalla_tipos_licencia(conn)
    qtbot.addWidget(pantalla)
    tabla = pantalla.tabla_widget
    ancho_sin_padding = tabla.fontMetrics().boundingRect("Licencia por estudio prolongado y capacitación profesional").width()
    assert tabla.columnWidth(0) >= ancho_sin_padding + 20


def test_responsables_rol_es_combo_editable(qtbot, conn):
    """Rol es un catálogo abierto (sección 8.2): sugiere los valores
    sembrados pero admite texto libre, a diferencia de Tipo de fecha
    especial."""
    pantalla = catalogos.pantalla_responsables(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    combo_rol = dialogo._entradas["Rol"]
    assert combo_rol.isEditable() is True
    combo_rol.setEditText("Rol inventado")
    assert dialogo.valores()["Rol"] == "Rol inventado"




def _crear_profesional_r(conn, apellido="Gómez"):
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', ?)", (apellido,))
    conn.commit()
    return conn.execute("SELECT IdProfesional FROM Profesional WHERE Apellido = ?", (apellido,)).fetchone()[
        "IdProfesional"
    ]


def test_crear_fecha_especial_del_mes_en_curso_avisa_y_regenera(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: crear un feriado/fecha especial
    del período en curso dispara el mismo aviso de regeneración que ya
    tiene Aumentos.

    `SaldoCuentaAnterior` real (no $0) para que la liquidación no caiga
    en el guardarraíl de "liquidaciones en $0 no se persisten"
    (`omitir_si_cero`, ver CLAUDE.md "Liquidaciones: no generar/
    persistir liquidaciones que dan $0") — el feriado de prueba no le
    cambia nada económico a este profesional (sin reservas), así que
    sin un saldo real la regeneración sería un no-op idéntico al
    anterior y no se persistiría una segunda emisión."""
    id_profesional = _crear_profesional_r(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaAnterior=5000)
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)

    def _dialogo_aceptado(self, *a, **k):
        # la Fecha arranca sola en "hoy" (QDate.currentDate()), que cae
        # en el período en curso de una base recién creada sin fecha
        # ficticia — alcanza con no tocarla.
        self._entradas["Descripcion"].setText("Feriado de prueba")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _dialogo_aceptado)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    pantalla._nuevo()

    assert conn.execute("SELECT COUNT(*) c FROM FechasEspeciales").fetchone()["c"] == 1
    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 2
    ultima = max(emisiones, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"


def test_crear_fecha_especial_cancelando_confirmacion_no_persiste(qtbot, conn, monkeypatch):
    id_profesional = _crear_profesional_r(conn)
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    conn.commit()

    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)

    def _dialogo_aceptado(self, *a, **k):
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _dialogo_aceptado)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    pantalla._nuevo()

    assert conn.execute("SELECT COUNT(*) c FROM FechasEspeciales").fetchone()["c"] == 0


def test_crear_fecha_especial_sin_liquidaciones_emitidas_no_pregunta(qtbot, conn, monkeypatch):
    """Sin ninguna liquidación emitida para el período en curso no hay
    nada que regenerar — no corresponde preguntar nada."""
    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)

    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: preguntas.append(a) or QMessageBox.StandardButton.Yes),
    )

    def _dialogo_aceptado(self, *a, **k):
        self._entradas["Descripcion"].setText("Feriado de prueba")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _dialogo_aceptado)
    pantalla._nuevo()

    assert preguntas == []
    assert conn.execute("SELECT COUNT(*) c FROM FechasEspeciales").fetchone()["c"] == 1


def test_eliminar_fecha_especial_del_mes_en_curso_regenera_sin_preguntar_de_nuevo(qtbot, conn, monkeypatch):
    """Eliminar no pide una segunda confirmación aparte de la genérica de
    "¿Confirmás eliminar?" — regenera directo.

    `SaldoCuentaAnterior` real (no $0), mismo motivo que el test de
    arriba (crear): sin esto la regeneración es un no-op idéntico al
    anterior y el guardarraíl de `omitir_si_cero` no persiste una
    segunda emisión."""
    id_profesional = _crear_profesional_r(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaAnterior=5000)
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha=periodo + "-15", Descripcion="Feriado de prueba", Tipo="Feriado nacional", Activo=1,
    )
    conn.commit()

    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    pantalla.tabla_widget.selectRow(0)  # la tabla tiene un solo registro
    pantalla._eliminar()

    assert conn.execute("SELECT COUNT(*) c FROM FechasEspeciales").fetchone()["c"] == 0
    emisiones = obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo)
    assert len(emisiones) == 2
    ultima = max(emisiones, key=lambda f: f["IdLiquidacion"])
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"


def test_eliminar_fecha_especial_feriado_con_aisladas_confirmadas_bloquea(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta ("anular un feriado" — caso
    hipotético e improbable, pero delicado): si hay reservas aisladas
    confirmadas ese día (probablemente cargadas asumiendo que el día
    estaba libre por ser feriado — ver `verificar_conflictos_aislada`,
    que deja de chequear la reserva regular en un día feriado), el
    sistema bloquea la eliminación y obliga a cancelarlas una por una
    antes de poder anular el feriado — ni siquiera llega a preguntar
    el "¿Confirmás eliminar?" genérico."""
    fecha = "2026-08-10"
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="PB")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraAisladaActual=500,
    )
    id_profesional = _crear_profesional_r(conn)
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha=fecha, Descripcion="Feriado de prueba", Tipo="Feriado nacional", Activo=1,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, Fecha=fecha,
        HoraInicio=10, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    conn.commit()

    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)
    preguntas = []
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: preguntas.append(a) or QMessageBox.StandardButton.Yes),
    )
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: avisos.append(a) or None))
    pantalla.tabla_widget.selectRow(0)
    pantalla._eliminar()

    assert conn.execute("SELECT COUNT(*) c FROM FechasEspeciales").fetchone()["c"] == 1  # no se eliminó
    assert preguntas == []  # ni siquiera llegó a preguntar "¿Confirmás eliminar?"
    assert len(avisos) == 1
    assert "reserva(s) aislada(s)" in avisos[0][-1]


def test_eliminar_fecha_especial_feriado_con_aisladas_canceladas_no_bloquea(qtbot, conn, monkeypatch):
    """Contraparte del test anterior: una aislada CANCELADA ese mismo día
    no tiene que bloquear nada — solo cuentan las confirmadas."""
    fecha = "2026-08-10"
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="PB")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraAisladaActual=500,
    )
    id_profesional = _crear_profesional_r(conn)
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha=fecha, Descripcion="Feriado de prueba", Tipo="Feriado nacional", Activo=1,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, Fecha=fecha,
        HoraInicio=10, HoraFin=11, Estado="Cancelada", AplicaRecargo=0,
    )
    conn.commit()

    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    pantalla.tabla_widget.selectRow(0)
    pantalla._eliminar()

    assert conn.execute("SELECT COUNT(*) c FROM FechasEspeciales").fetchone()["c"] == 0


def test_eliminar_fecha_especial_muestra_cartel_de_proceso_completado(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: siempre que eliminar/crear/editar
    un feriado regenere liquidaciones, tiene que quedar un cartel final
    que lo diga explícitamente — para Eliminar, al no poder avisar ANTES
    (ver `_al_eliminar_fecha_especial`), este es la única confirmación
    visible de que el proceso terminó."""
    id_profesional = _crear_profesional_r(conn)
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha=periodo + "-15", Descripcion="Feriado de prueba", Tipo="Feriado nacional", Activo=1,
    )
    conn.commit()

    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    avisos = []
    monkeypatch.setattr(
        QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a) or None),
    )
    pantalla.tabla_widget.selectRow(0)
    pantalla._eliminar()

    mensajes_regeneracion = [a for a in avisos if "se regeneraron" in a[-1].lower()]
    assert len(mensajes_regeneracion) == 1
    assert f"1 liquidación(es) ya emitida(s) del período {periodo}" in mensajes_regeneracion[0][-1]
    assert "no enviadas" in mensajes_regeneracion[0][-1]


def test_fecha_especial_sin_regeneracion_no_muestra_cartel_de_regeneracion(qtbot, conn, monkeypatch):
    """Sin ninguna liquidación emitida para el período en curso no hay
    nada que avisar de más."""
    pantalla = catalogos.pantalla_fechas_especiales(conn)
    qtbot.addWidget(pantalla)

    def _dialogo_aceptado(self, *a, **k):
        self._entradas["Descripcion"].setText("Feriado de prueba")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr("app.gui.crud_generico._DialogoRegistro.exec", _dialogo_aceptado)
    avisos = []
    monkeypatch.setattr(
        QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a) or None),
    )
    pantalla._nuevo()

    assert not any("se regeneraron" in a[-1].lower() for a in avisos)


# ------------------------------- Inmuebles personales: lista editable TipoInmueble

def test_inmuebles_personales_tipo_inmueble_ofrece_los_tres_valores_sembrados(qtbot, conn):
    """Pedido explícito de la clienta: "Base de datos 'Inmuebles
    personales' — En la lista para marcar el tipo de inmueble poneme
    'Vivienda', 'Local comercial', 'Otro'" — el `Campo` del combo ya
    existía; solo faltaba sembrar esta lista (`app/db/seed.py`)."""
    pantalla = catalogos.pantalla_inmuebles_personales(conn)
    qtbot.addWidget(pantalla)
    campo = next(c for c in pantalla.campos if c.nombre == "TipoInmueble")
    assert [v for v, _ in campo.opciones(conn)] == ["Vivienda", "Local comercial", "Otro"]


# ------------------------------- Personas (PersonaFamilia): Facturación mensual

def test_personas_tiene_los_campos_de_facturacion_y_cuit(qtbot, conn):
    pantalla = catalogos.pantalla_personas_de_la_familia(conn)
    qtbot.addWidget(pantalla)
    nombres = {campo.nombre for campo in pantalla.campos}
    assert {"CUIT", "CondicionFiscal", "Relacion", "IncluirListadoFacturacion", "PeriodoAListar", "ConceptoAFacturar"} <= nombres


def test_personas_incluir_listado_facturacion_destildado_deshabilita_los_otros_dos(qtbot, conn):
    pantalla = catalogos.pantalla_personas_de_la_familia(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    pantalla.al_abrir_dialogo(dialogo)

    assert dialogo._entradas["PeriodoAListar"].isEnabled() is False
    assert dialogo._entradas["ConceptoAFacturar"].isEnabled() is False

    dialogo._entradas["IncluirListadoFacturacion"].setChecked(True)
    assert dialogo._entradas["PeriodoAListar"].isEnabled() is True
    assert dialogo._entradas["ConceptoAFacturar"].isEnabled() is True


def test_personas_editar_con_listado_facturacion_tildado_abre_habilitado_y_cargado(qtbot, conn):
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Paciente de Celeste", CUIT="27-12345678-3", CondicionFiscal="Monotributo",
        Relacion="Paciente de Celeste", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
        ConceptoAFacturar="Honorarios período {mm-yyyy}",
    )
    pantalla = catalogos.pantalla_personas_de_la_familia(conn)
    qtbot.addWidget(pantalla)
    registro = obtener_repositorio(conn, "PersonaFamilia").obtener(id_persona)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    pantalla.al_abrir_dialogo(dialogo)

    assert dialogo._entradas["IncluirListadoFacturacion"].isChecked() is True
    assert dialogo._entradas["PeriodoAListar"].currentData() == "Actual"
    assert dialogo._entradas["ConceptoAFacturar"].toPlainText() == "Honorarios período {mm-yyyy}"


def test_personas_tiene_el_campo_disponible_para_afectacion_destildado_por_defecto(qtbot, conn):
    """Pedido explícito de la clienta (Control de pagos): "a una
    persona que es un paciente de Celeste... no tendría que ofrecerme
    asignarle alguna afectación"."""
    pantalla = catalogos.pantalla_personas_de_la_familia(conn)
    qtbot.addWidget(pantalla)
    assert "DisponibleParaAfectacion" in {campo.nombre for campo in pantalla.campos}
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    assert dialogo._entradas["DisponibleParaAfectacion"].isChecked() is False


def _opciones_relacion(pantalla, conn) -> list[str]:
    campo = next(c for c in pantalla.campos if c.nombre == "Relacion")
    return [v for v, _ in campo.opciones(conn)]


def test_personas_de_la_familia_relacion_restringida_a_miembro_y_persona_vinculada(qtbot, conn):
    """Pedido explícito de la clienta: "Agregame una relación, 'Miembro
    de la familia' para poder asignarle a Celeste y a Marcelo, y al
    cargar en esa solapa que sea la unica relación seteada por defecto
    para evitar errores en el ingreso" + (ronda posterior, catálogo ya
    renombrado a "Familia y personas relacionadas") "Agregar una
    relación, 'Persona vinculada con la familia', aplica a este
    catálogo unicamente" — el combo ahora ofrece las dos, pero una
    fila nueva sigue cayendo en la primera ("Miembro de la familia",
    mismo default de siempre: `_opciones_relacion_restringida`
    preserva el orden pasado)."""
    pantalla = catalogos.pantalla_personas_de_la_familia(conn)
    qtbot.addWidget(pantalla)
    assert _opciones_relacion(pantalla, conn) == ["Miembro de la familia", "Persona vinculada con la familia"]
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    assert dialogo._entradas["Relacion"].currentText() == "Miembro de la familia"


def test_pacientes_de_celeste_relacion_restringida_a_paciente_de_celeste(qtbot, conn):
    pantalla = catalogos.pantalla_pacientes_de_celeste(conn)
    qtbot.addWidget(pantalla)
    assert _opciones_relacion(pantalla, conn) == ["Paciente de Celeste"]
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    assert dialogo._entradas["Relacion"].currentText() == "Paciente de Celeste"


def test_inquilinos_relacion_restringida_a_inquilino(qtbot, conn):
    """Pedido explícito de la clienta: "La relación que se tiene que
    agregar es 'Inquilino', y para cargar a esa BD sería la única
    opción válida disponible."."""
    pantalla = catalogos.pantalla_inquilinos(conn)
    qtbot.addWidget(pantalla)
    assert _opciones_relacion(pantalla, conn) == ["Inquilino"]
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    assert dialogo._entradas["Relacion"].currentText() == "Inquilino"


def test_pacientes_de_celeste_concepto_prefijado_en_un_alta_nueva(qtbot, conn):
    """Pedido explícito de la clienta: "Catálogo 'Pacientes de Celeste'
    — En el concepto prefijado que quede 'Servicios profesionales
    período {mm-yyyy}'" — un alta nueva ya lo trae precargado (sin
    necesidad de tildar "Incluír..." para verlo: el campo está
    deshabilitado pero ya muestra el texto)."""
    pantalla = catalogos.pantalla_pacientes_de_celeste(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    pantalla.al_abrir_dialogo(dialogo)
    assert dialogo._entradas["ConceptoAFacturar"].toPlainText() == "Servicios profesionales período {mm-yyyy}"


def test_pacientes_de_celeste_concepto_no_pisa_uno_ya_editado_al_reabrir(qtbot, conn):
    """El pre-llenado solo tiene que actuar sobre un campo en blanco —
    si la clienta ya borró el texto prefijado y escribió otra cosa (o
    el diálogo se reabre con ese valor, ej. tras un error de
    validación), no se lo pisa de vuelta."""
    pantalla = catalogos.pantalla_pacientes_de_celeste(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    dialogo._entradas["ConceptoAFacturar"].setPlainText("Un texto distinto")
    pantalla.al_abrir_dialogo(dialogo)
    assert dialogo._entradas["ConceptoAFacturar"].toPlainText() == "Un texto distinto"


def test_pacientes_de_celeste_concepto_no_se_precarga_al_editar_uno_existente(qtbot, conn):
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Paciente de Celeste", Relacion="Paciente de Celeste", Categoria="Pacientes de Celeste",
        ConceptoAFacturar="",
    )
    pantalla = catalogos.pantalla_pacientes_de_celeste(conn)
    qtbot.addWidget(pantalla)
    registro = obtener_repositorio(conn, "PersonaFamilia").obtener(id_persona)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Editar registro", registro=registro)
    qtbot.addWidget(dialogo)
    pantalla.al_abrir_dialogo(dialogo)
    assert dialogo._entradas["ConceptoAFacturar"].toPlainText() == ""


def test_otros_catalogos_de_persona_familia_no_precargan_el_concepto_de_pacientes(qtbot, conn):
    """`concepto_default` es propio de "Pacientes de Celeste" — el resto
    de los catálogos de `PersonaFamilia` sigue sin ningún pre-llenado
    (cae al DEFAULT general de columna, no al de esta categoría)."""
    pantalla = catalogos.pantalla_personas_de_la_familia(conn)
    qtbot.addWidget(pantalla)
    dialogo = _DialogoRegistro(conn, pantalla.campos, "Nuevo registro")
    qtbot.addWidget(dialogo)
    pantalla.al_abrir_dialogo(dialogo)
    assert dialogo._entradas["ConceptoAFacturar"].toPlainText() == ""


def test_empresas_y_comercios_relacion_restringida_a_las_dos_relaciones_propias(qtbot, conn):
    """Pedido explícito de la clienta: "Al cargar en esa solapa que sea
    'Comercio vinculado' y 'Empresa vinculada' las únicas relaciones
    seteadas por defecto para evitar errores en el ingreso"."""
    pantalla = catalogos.pantalla_empresas_y_comercios(conn)
    qtbot.addWidget(pantalla)
    assert _opciones_relacion(pantalla, conn) == ["Empresa vinculada", "Comercio vinculado"]


def test_obras_sociales_relacion_restringida_a_las_dos_relaciones_de_celeste(qtbot, conn):
    """Pedido de la clienta sobre esta pantalla (renombrada a "Obras
    sociales, prepagas y equipos terapéuticos") repetía literalmente el
    texto del pedido de "Empresas y comercios" — interpretado como un
    error de tipeo (ver el docstring de `pantalla_obras_sociales_y_
    prepagas`): usa en cambio las dos relaciones ya creadas para este
    catálogo desde su alta original."""
    pantalla = catalogos.pantalla_obras_sociales_y_prepagas(conn)
    qtbot.addWidget(pantalla)
    assert _opciones_relacion(pantalla, conn) == [
        "Obra social vinculada a Celeste", "Prepaga vinculada a Celeste",
    ]
