import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.dias import periodo_actual, periodo_anterior
from app.negocio.facturacion_mensual import (
    acumula_relacion_facturacion,
    archivar,
    campos_editables_facturacion,
    categoria_desde_relacion,
    clave_orden_facturacion,
    clave_orden_facturas_para_emitir,
    cuit_sin_guiones,
    deshacer,
    deshacer_generacion,
    duplicar_registro_manual,
    editar_registro_facturacion,
    facturar,
    fila_facturacion_manual,
    generar_instancias_facturacion,
    importe_sin_formato,
    invalidar_y_acumular_total_cf,
    listar_facturacion,
    nivel_color_facturas_para_emitir,
    nombre_profesional_facturacion,
    origen_generado_automaticamente,
    texto_concepto_facturar,
)
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


# ------------------------------------------------------------------- texto_concepto_facturar

def test_texto_concepto_facturar_sustituye_mm_yyyy():
    assert texto_concepto_facturar("Servicios profesionales período {mm-yyyy}", "2026-11") == (
        "Servicios profesionales período 11-2026"
    )


def test_texto_concepto_facturar_sin_variable_queda_igual():
    assert texto_concepto_facturar("Honorarios de noviembre", "2026-11") == "Honorarios de noviembre"


# ------------------------------------------------------------------- nombre_profesional_facturacion

def test_nombre_profesional_facturacion_usa_tratamiento_nombre_apellido(conn):
    """Bug real reportado por la clienta: el caso de R54 Myrian Castro —
    `NombreCompleto` (texto libre, cargado a mano) tenía solo "Myrian",
    mientras que Tratamiento/NombrePila/Apellido ya armaban "Lic. Myrian
    Castro" — el segundo es el que tiene que ganar."""
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Tratamiento="Lic.", NombrePila="Myrian", Apellido="Castro",
        NombreCompleto="Myrian",
    )
    fila = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert nombre_profesional_facturacion(fila) == "Lic. Myrian Castro"


def test_nombre_profesional_facturacion_sin_datos_estructurados_cae_a_nombre_completo(conn):
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", NombreCompleto="Myrian",
    )
    fila = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert nombre_profesional_facturacion(fila) == "Myrian"


def test_texto_concepto_facturar_sin_plantilla_devuelve_vacio():
    assert texto_concepto_facturar(None, "2026-11") == ""
    assert texto_concepto_facturar("", "2026-11") == ""


# ------------------------------------------------------------------------- cuit_sin_guiones

def test_cuit_sin_guiones_quita_guiones_y_espacios():
    assert cuit_sin_guiones("20-12345678-9") == "20123456789"
    assert cuit_sin_guiones("20 12345678 9") == "20123456789"


def test_cuit_sin_guiones_sin_valor_devuelve_vacio():
    assert cuit_sin_guiones(None) == ""


# ------------------------------------------------------------------------- importe_sin_formato

def test_importe_sin_formato_quita_signo_de_moneda_y_separador_de_miles():
    """Pedido explícito de la clienta sobre el botón "Importe" de
    "Facturas para emitir": "me copia el importe en números, sin signo
    de moneda ni separadores de miles" — ronda posterior: "en lugar de
    la separación decimal con una coma que la haga con un punto, es la
    forma en que la toma la página de ARCA" — a diferencia del criterio
    argentino de `formatear_moneda` (usado en todo el resto del
    sistema), acá el decimal va con punto."""
    assert importe_sin_formato(150000) == "150000.00"
    assert importe_sin_formato(1234567.5) == "1234567.50"


def test_importe_sin_formato_sin_valor_devuelve_cero():
    assert importe_sin_formato(None) == "0.00"


# --------------------------------------------------------------- generar_instancias_facturacion

def test_generar_instancias_facturacion_crea_para_profesional_con_periodo_actual(conn):
    periodo = periodo_actual(conn)
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )

    creadas = generar_instancias_facturacion(conn, periodo)

    assert creadas == 1
    instancias = obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo)
    assert len(instancias) == 1
    assert instancias[0]["OrigenTipo"] == "Profesional"
    assert instancias[0]["IdOrigen"] == id_prof
    assert instancias[0]["Estado"] == "Pendiente"


def test_generar_instancias_facturacion_crea_para_periodo_anterior(conn):
    periodo_anterior_real = periodo_anterior(periodo_actual(conn))
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Anterior",
    )

    creadas_en_actual = generar_instancias_facturacion(conn, periodo_actual(conn))
    creadas_en_anterior = generar_instancias_facturacion(conn, periodo_anterior_real)

    assert creadas_en_actual == 0
    assert creadas_en_anterior == 1


def test_generar_instancias_facturacion_ignora_sin_el_check_tildado(conn):
    obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")

    creadas = generar_instancias_facturacion(conn, periodo_actual(conn))

    assert creadas == 0


def test_generar_instancias_facturacion_es_idempotente(conn):
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    periodo = periodo_actual(conn)

    generar_instancias_facturacion(conn, periodo)
    creadas_segunda_vez = generar_instancias_facturacion(conn, periodo)

    assert creadas_segunda_vez == 0
    assert len(obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo)) == 1


def test_generar_instancias_facturacion_crea_tambien_para_persona_familia(conn):
    periodo = periodo_actual(conn)
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Paciente de Celeste", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )

    creadas = generar_instancias_facturacion(conn, periodo)

    assert creadas == 1
    instancias = obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo)
    assert instancias[0]["OrigenTipo"] == "PersonaFamilia"
    assert instancias[0]["IdOrigen"] == id_persona


# -------------------------------------------------------------------------- listar_facturacion

def test_listar_facturacion_incluye_registro_manual_del_periodo(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-15", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=15000,
    )

    filas = listar_facturacion(conn, periodo)

    assert len(filas) == 1
    assert filas[0].tipo == "manual"
    assert filas[0].nombre_completo == "Juan Pérez"
    assert filas[0].importe == 15000
    assert filas[0].estado == "Pendiente"


def test_listar_facturacion_no_incluye_registro_manual_de_otro_periodo(conn):
    periodo = periodo_actual(conn)
    otro_periodo = periodo_anterior(periodo)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{otro_periodo}-15", NombreCompleto="Juan Pérez", Importe=15000,
    )

    assert listar_facturacion(conn, periodo) == []


def test_listar_facturacion_incluye_instancia_auto_resuelta_en_vivo_desde_profesional(conn):
    """El nombre se arma desde Tratamiento/NombrePila/Apellido, NO desde
    `NombreCompleto` (campo de texto libre que puede quedar incompleto,
    ver `nombre_profesional_facturacion`) — `NombreCompleto` queda
    puesto a un valor DISTINTO a propósito para confirmar que no es el
    que gana."""
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Tratamiento="Lic.", NombrePila="Ana", Apellido="Gómez",
        NombreCompleto="Ana", CUIT="27123456783",
        IncluirListadoFacturacion=1, PeriodoAListar="Actual",
        ConceptoAFacturar="Servicios profesionales período {mm-yyyy}",
    )
    generar_instancias_facturacion(conn, periodo)

    filas = listar_facturacion(conn, periodo)

    assert len(filas) == 1
    fila = filas[0]
    assert fila.tipo == "auto"
    assert fila.nombre_completo == "Lic. Ana Gómez"
    assert fila.cuit == "27123456783"
    assert fila.relacion == "Profesional del espacio"
    assert fila.importe is None
    assert fila.fecha is None
    anio, mes = periodo.split("-")
    assert fila.concepto_a_facturar == f"Servicios profesionales período {mes}-{anio}"


def test_listar_facturacion_instancia_auto_desde_persona_usa_su_propia_relacion(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Paciente de Celeste", CUIT="27123456783", Relacion="Paciente de Celeste",
        IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)

    filas = listar_facturacion(conn, periodo)

    assert filas[0].relacion == "Paciente de Celeste"
    assert filas[0].nombre_completo == "Paciente de Celeste"


def test_listar_facturacion_omite_instancia_cuyo_origen_ya_no_existe(conn):
    periodo = periodo_actual(conn)
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)
    conn.execute("DELETE FROM Profesional WHERE IdProfesional = ?", (id_prof,))
    conn.commit()

    assert listar_facturacion(conn, periodo) == []


def test_listar_facturacion_filtra_por_titular_y_excluye_las_automaticas(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Juan Pérez", TitularCuentaReceptora="Celeste - CA Banco Macro",
        Importe=1000,
    )
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-11", NombreCompleto="Ana López", TitularCuentaReceptora="Marcelo - CA Banco Hipotecario",
        Importe=2000,
    )
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)

    filas = listar_facturacion(conn, periodo, titular_cuenta_receptora="Celeste - CA Banco Macro")

    assert len(filas) == 1
    assert filas[0].nombre_completo == "Juan Pérez"


# ---------------------------------------------------------------- facturar / archivar / deshacer

def test_facturar_registro_manual_cambia_estado(conn):
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    facturar(conn, "manual", id_registro)
    registro = obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)
    assert registro["Estado"] == "Facturado"


def test_archivar_registro_manual_guarda_el_motivo(conn):
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    archivar(conn, "manual", id_registro, "No corresponde facturar este mes")
    registro = obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)
    assert registro["Estado"] == "Archivado"
    assert registro["MotivoArchivado"] == "No corresponde facturar este mes"


def test_deshacer_registro_manual_vuelve_a_pendiente_y_borra_el_motivo(conn):
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    archivar(conn, "manual", id_registro, "Motivo de prueba")
    deshacer(conn, "manual", id_registro)
    registro = obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)
    assert registro["Estado"] == "Pendiente"
    assert registro["MotivoArchivado"] is None


def test_origen_generado_automaticamente_false_para_una_transferencia_manual(conn):
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    fila = fila_facturacion_manual(conn, id_registro)
    assert not origen_generado_automaticamente(conn, fila)


def test_origen_generado_automaticamente_false_para_instancia_auto(conn):
    """Una fila "auto" (listado general) vuelve a generarse sola en el
    próximo refresco, así que no entra en este mecanismo (ver docstring
    de `origen_generado_automaticamente`)."""
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)
    filas = listar_facturacion(conn, periodo)
    fila_auto = next(f for f in filas if f.tipo == "auto")
    assert not origen_generado_automaticamente(conn, fila_auto)


def test_origen_generado_automaticamente_true_para_fila_de_myrian_castro_o_inquilinos(conn):
    """Caso real: un registro creado por "Generar facturas" de Myrian
    Castro o Inquilinos queda rastreado por su propia tabla de
    instancia — `origen_generado_automaticamente` tiene que reconocerlo
    sin importar de cuál de las dos venga."""
    id_registro_myrian = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-30", NombreCompleto="Lic. Myrian Castro", Importe=60000, Estado="Pendiente",
    )
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES (?, ?, ?)",
        ("2026-11", 1, id_registro_myrian),
    )
    id_registro_inquilino = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-30", NombreCompleto="Edgar Morales Huaman", Importe=406000, Estado="Pendiente",
    )
    id_inmueble = obtener_repositorio(conn, "InmueblePersonal").crear(Direccion="Thames 706")
    id_config_inquilino = conn.execute(
        "INSERT INTO ConfiguracionInquilino (IdInmueble, Importe) VALUES (?, ?)", (id_inmueble, 406000),
    ).lastrowid
    conn.execute(
        "INSERT INTO InstanciaFacturacionInquilino (Periodo, IdConfiguracionInquilino, IdRegistroFacturacion) "
        "VALUES (?, ?, ?)",
        ("2026-11", id_config_inquilino, id_registro_inquilino),
    )
    conn.commit()
    fila_myrian = fila_facturacion_manual(conn, id_registro_myrian)
    fila_inquilino = fila_facturacion_manual(conn, id_registro_inquilino)
    assert origen_generado_automaticamente(conn, fila_myrian)
    assert origen_generado_automaticamente(conn, fila_inquilino)


def test_origen_generado_automaticamente_false_para_fila_acumulada(conn):
    """Una fila acumulada (`id` es una lista) queda afuera a propósito —
    no tiene sentido "ungenerar" un grupo de movimientos distintos."""
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-30", NombreCompleto="x", Importe=1, Estado="Pendiente",
    )
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES ('2026-11', 1, ?)",
        (id_registro,),
    )
    conn.commit()
    fila = fila_facturacion_manual(conn, id_registro)
    fila.id = [id_registro, 9999]
    assert not origen_generado_automaticamente(conn, fila)


def test_deshacer_generacion_elimina_el_registro_y_su_instancia(conn):
    """Caso real pedido por la clienta: Deshacer sobre una fila Pendiente
    generada por Myrian Castro/Inquilinos la elimina del todo."""
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-30", NombreCompleto="Lic. Myrian Castro", Importe=60000, Estado="Pendiente",
    )
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES ('2026-11', 1, ?)",
        (id_registro,),
    )
    conn.commit()

    deshacer_generacion(conn, id_registro)

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro) is None
    instancias = conn.execute(
        "SELECT * FROM InstanciaFacturacionMyrianCastro WHERE IdRegistroFacturacion = ?", (id_registro,)
    ).fetchall()
    assert instancias == []


def test_facturar_archivar_deshacer_instancia_automatica(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)
    id_instancia = obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo)[0][
        "IdInstanciaFacturacion"
    ]

    facturar(conn, "auto", id_instancia)
    assert obtener_repositorio(conn, "InstanciaFacturacionMensual").obtener(id_instancia)["Estado"] == "Facturado"

    archivar(conn, "auto", id_instancia, "Todavía no corresponde")
    instancia = obtener_repositorio(conn, "InstanciaFacturacionMensual").obtener(id_instancia)
    assert instancia["Estado"] == "Archivado"
    assert instancia["MotivoArchivado"] == "Todavía no corresponde"


@pytest.mark.parametrize("tipo", ["manual", "auto"])
@pytest.mark.parametrize("accion_previa", ["facturar", "archivar"])
def test_deshacer_funciona_desde_facturado_y_archivado(conn, tipo, accion_previa):
    """Pedido explícito de la clienta: "Quiero que un registro que esté
    facturado o archivado se pueda revertir para volverlo a poner en
    lista con la flecha deshacer" — ya era el comportamiento
    (`deshacer` escribe Estado='Pendiente' sin mirar el estado previo),
    confirmado acá explícitamente para los dos tipos de fila y los dos
    estados de origen."""
    if tipo == "manual":
        id_fila = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
            Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000,
        )
    else:
        periodo = periodo_actual(conn)
        obtener_repositorio(conn, "Profesional").crear(
            CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
        )
        generar_instancias_facturacion(conn, periodo)
        id_fila = obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo)[0][
            "IdInstanciaFacturacion"
        ]

    if accion_previa == "facturar":
        facturar(conn, tipo, id_fila)
    else:
        archivar(conn, tipo, id_fila, "Motivo de prueba")

    deshacer(conn, tipo, id_fila)

    tabla = "RegistroFacturacionMensual" if tipo == "manual" else "InstanciaFacturacionMensual"
    fila = obtener_repositorio(conn, tabla).obtener(id_fila)
    assert fila["Estado"] == "Pendiente"
    assert fila["MotivoArchivado"] is None


# ------------------------------------------------------------- editar_registro_facturacion

def test_editar_registro_facturacion_registro_manual(conn):
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000,
    )
    editar_registro_facturacion(
        conn, "manual", id_registro, {"cuit": "20-12345678-9", "condicion_fiscal": "Monotributo", "importe": 2000},
    )
    registro = obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)
    assert registro["CUIT"] == "20-12345678-9"
    assert registro["CondicionFiscal"] == "Monotributo"
    assert registro["Importe"] == 2000


def test_editar_registro_facturacion_registro_manual_acumulado_actualiza_todos_los_ids(conn):
    """Pedido explícito de la clienta: la posibilidad de editar CUIT y
    Condición Fiscal desde "Facturas para emitir" — una fila acumulada
    (`id` es una lista, ver `_acumular_manuales`) tiene que actualizar
    TODOS los movimientos agrupados, no solo el primero."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_1 = repo.crear(Fecha="2026-11-10", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=1000)
    id_2 = repo.crear(Fecha="2026-11-11", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=500)

    editar_registro_facturacion(conn, "manual", [id_1, id_2], {"cuit": "20-12345678-9", "condicion_fiscal": "Exento"})

    assert repo.obtener(id_1)["CondicionFiscal"] == "Exento"
    assert repo.obtener(id_2)["CondicionFiscal"] == "Exento"


def test_editar_registro_facturacion_instancia_automatica_de_profesional_edita_el_profesional(conn):
    """Para una fila "auto", CUIT/Condición fiscal no viven en
    `InstanciaFacturacionMensual` — se resuelven en vivo contra el
    origen (`_fila_desde_instancia`), así que editar acá tiene que
    escribir en el Profesional real. Nombre/Relación no aplican para un
    Profesional (`campos_editables_facturacion`) — si igual se mandan,
    `editar_registro_facturacion` las ignora en silencio."""
    periodo = periodo_actual(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)
    id_instancia = obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo)[0][
        "IdInstanciaFacturacion"
    ]

    editar_registro_facturacion(
        conn, "auto", id_instancia,
        {"cuit": "27-36070691-0", "condicion_fiscal": "Responsable Inscripto", "nombre": "Otro nombre"},
    )

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert profesional["CUIT"] == "27-36070691-0"
    assert profesional["CondicionFiscal"] == "Responsable Inscripto"
    assert profesional["Apellido"] == "Gómez"  # Nombre no aplica para un Profesional, se ignora


def test_editar_registro_facturacion_instancia_automatica_de_persona_familia_edita_la_persona(conn):
    periodo = periodo_actual(conn)
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Noelia Bagnato", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)
    id_instancia = obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo)[0][
        "IdInstanciaFacturacion"
    ]

    editar_registro_facturacion(
        conn, "auto", id_instancia,
        {
            "cuit": "27-12345678-3", "condicion_fiscal": "Monotributo",
            "nombre": "Noelia V. Bagnato", "relacion": "Paciente de Celeste",
        },
    )

    persona = obtener_repositorio(conn, "PersonaFamilia").obtener(id_persona)
    assert persona["CUIT"] == "27-12345678-3"
    assert persona["CondicionFiscal"] == "Monotributo"
    assert persona["Nombre"] == "Noelia V. Bagnato"
    assert persona["Relacion"] == "Paciente de Celeste"


# ------------------------------------------------------------------- campos_editables_facturacion

def test_campos_editables_manual_simple_tiene_los_siete(conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_registro = repo.crear(Fecha="2026-11-10", NombreCompleto="Juan Pérez", Importe=1000)
    filas = listar_facturacion(conn, "2026-11")
    fila = next(f for f in filas if f.id == id_registro)
    assert campos_editables_facturacion(fila) == {
        "fecha", "nombre", "cuit", "condicion_fiscal", "relacion", "titular_cuenta_receptora", "importe",
    }


def test_campos_editables_manual_acumulada_no_incluye_fecha_titular_importe(conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-11-10", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=1000)
    repo.crear(Fecha="2026-11-11", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=500)
    fila = listar_facturacion(conn, "2026-11")[0]
    assert isinstance(fila.id, list)
    assert campos_editables_facturacion(fila) == {"nombre", "cuit", "condicion_fiscal", "relacion"}


def test_campos_editables_auto_profesional_no_incluye_nombre_ni_relacion(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)
    fila = listar_facturacion(conn, periodo)[0]
    assert campos_editables_facturacion(fila) == {"cuit", "condicion_fiscal"}


def test_campos_editables_auto_persona_familia_incluye_nombre_y_relacion(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Noelia Bagnato", IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)
    fila = listar_facturacion(conn, periodo)[0]
    assert campos_editables_facturacion(fila) == {"cuit", "condicion_fiscal", "nombre", "relacion"}


# ------------------------------------------------------------------- duplicar_registro_manual

def test_duplicar_registro_manual_copia_los_campos_en_estado_pendiente(conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_original = repo.crear(
        Fecha="2026-11-10", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", CondicionFiscal="Monotributo",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Marcelo - CA Banco Hipotecario",
        Importe=1000, Estado="Facturado",
    )

    id_nuevo = duplicar_registro_manual(conn, id_original)

    nuevo = repo.obtener(id_nuevo)
    assert nuevo["Fecha"] == "2026-11-10"
    assert nuevo["NombreCompleto"] == "Juan Pérez"
    assert nuevo["CUIT"] == "20-12345678-9"
    assert nuevo["Importe"] == 1000
    assert nuevo["Estado"] == "Pendiente"
    assert nuevo["MotivoArchivado"] is None
    assert id_nuevo != id_original


def test_duplicar_registro_manual_inexistente_devuelve_none(conn):
    assert duplicar_registro_manual(conn, 99999) is None


# ------------------------------------------------------------------- fila_facturacion_manual

def test_fila_facturacion_manual_no_se_acumula_con_otro_movimiento_del_mismo_cuit(conn):
    """`fila_facturacion_manual` usa "Duplicar registro" para poder
    editar Fecha/Importe/Titular de la fila recién duplicada aunque
    comparta CUIT/Estado con otro movimiento (que `listar_facturacion`
    sí acumularía en una sola fila para la vista agregada)."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-11-10", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=1000)
    id_2 = repo.crear(Fecha="2026-11-11", NombreCompleto="Juan Pérez", CUIT="20-12345678-9", Importe=500)

    acumulada = listar_facturacion(conn, "2026-11")[0]
    assert isinstance(acumulada.id, list)

    fila = fila_facturacion_manual(conn, id_2)
    assert fila.id == id_2
    assert fila.importe == 500
    assert campos_editables_facturacion(fila) == {
        "fecha", "nombre", "cuit", "condicion_fiscal", "relacion", "titular_cuenta_receptora", "importe",
    }


def test_fila_facturacion_manual_inexistente_devuelve_none(conn):
    assert fila_facturacion_manual(conn, 99999) is None


# ------------------------------------------------------------------- listar_facturacion: incluir_anteriores

def test_listar_facturacion_incluir_anteriores_suma_periodos_previos(conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-10-05", NombreCompleto="Registro viejo", Importe=500)
    repo.crear(Fecha="2026-11-05", NombreCompleto="Registro del período", Importe=1000)

    sin_anteriores = listar_facturacion(conn, "2026-11")
    assert {f.nombre_completo for f in sin_anteriores} == {"Registro del período"}

    con_anteriores = listar_facturacion(conn, "2026-11", incluir_anteriores=True)
    assert {f.nombre_completo for f in con_anteriores} == {"Registro viejo", "Registro del período"}


def test_listar_facturacion_incluir_anteriores_no_trae_periodos_posteriores(conn):
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha="2026-12-05", NombreCompleto="Registro futuro", Importe=500)

    con_anteriores = listar_facturacion(conn, "2026-11", incluir_anteriores=True)

    assert con_anteriores == []


# ------------------------------------------------------------------- Concepto siempre disponible (manual)

def test_concepto_disponible_para_fila_manual_aunque_el_check_este_destildado(conn):
    """Pedido explícito de la clienta: "quiero que los conceptos
    cargados en las fichas de los profesionales o bien en las
    empresas, pacientes y todo eso estén siempre disponibles en el
    botón mas allá de que esté el check seleccionado o no de 'Incluir
    dentro del listado de facturación'"."""
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", CUIT="27-36070691-0",
        IncluirListadoFacturacion=0, ConceptoAFacturar="Servicios período {mm-yyyy}",
    )
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Lic. Gómez", CUIT="27-36070691-0", Importe=1000,
    )

    fila = listar_facturacion(conn, "2026-11")[0]

    assert fila.concepto_a_facturar == "Servicios período 11-2026"


def test_concepto_no_disponible_si_el_cuit_no_matchea_ningun_origen(conn):
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-10", NombreCompleto="Sin origen", CUIT="20-99999999-9", Importe=1000,
    )
    fila = listar_facturacion(conn, "2026-11")[0]
    assert fila.concepto_a_facturar is None


# ------------------------------------------------------------------- Condición fiscal (siete ajustes)

def test_listar_facturacion_incluye_condicion_fiscal_del_registro_manual(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-15", NombreCompleto="Juan Pérez", CondicionFiscal="Monotributo", Importe=1000,
    )
    filas = listar_facturacion(conn, periodo)
    assert filas[0].condicion_fiscal == "Monotributo"


def test_listar_facturacion_instancia_auto_resuelve_condicion_fiscal_en_vivo_desde_origen(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Gómez", CondicionFiscal="Responsable Inscripto",
        IncluirListadoFacturacion=1, PeriodoAListar="Actual",
    )
    generar_instancias_facturacion(conn, periodo)
    filas = listar_facturacion(conn, periodo)
    assert filas[0].condicion_fiscal == "Responsable Inscripto"


# ------------------------------------------------------------------------ clave_orden_facturacion

def test_clave_orden_facturacion_ordena_por_fecha_mas_reciente_primero():
    claves = sorted(
        [clave_orden_facturacion("2026-09-01", "Z", "1"), clave_orden_facturacion("2026-09-15", "A", "2")],
    )
    assert claves[0][0] < claves[1][0]  # la del 15 (más reciente) ordena primero


def test_clave_orden_facturacion_empate_de_fecha_ordena_por_titular_y_cuit():
    clave_a = clave_orden_facturacion("2026-09-10", "Celeste - CA Banco Macro", "2")
    clave_b = clave_orden_facturacion("2026-09-10", "Marcelo - CA Banco Hipotecario", "1")
    assert clave_a < clave_b


def test_clave_orden_facturacion_sin_fecha_queda_al_final():
    con_fecha = clave_orden_facturacion("2026-09-10", "A", "1")
    sin_fecha = clave_orden_facturacion(None, "A", "1")
    assert con_fecha < sin_fecha


def test_listar_facturacion_devuelve_ordenado_por_fecha_titular_cuit(conn):
    """Pedido explícito de la clienta: "Las tablas ordenadas por fecha,
    lo más reciente arriba, y luego por Titular de cuenta receptora, y
    luego por CUIT"."""
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(Fecha=f"{periodo}-05", NombreCompleto="Viejo", CUIT="3", Importe=100)
    repo.crear(Fecha=f"{periodo}-20", NombreCompleto="Reciente B", CUIT="2", Importe=100)
    repo.crear(Fecha=f"{periodo}-20", NombreCompleto="Reciente A", CUIT="1", Importe=100)

    filas = listar_facturacion(conn, periodo)

    assert [f.nombre_completo for f in filas] == ["Reciente A", "Reciente B", "Viejo"]


# -------------------------------------------------------------- acumula_relacion_facturacion / acumulado

def test_acumula_relacion_facturacion_sin_relacion_acumula():
    assert acumula_relacion_facturacion(None, None) is True  # conn no se usa en este camino


def test_acumula_relacion_facturacion_default_acumula(conn):
    assert acumula_relacion_facturacion(conn, "Profesional del espacio") is True


def test_acumula_relacion_facturacion_con_campo_libre_no_acumular_devuelve_false(conn):
    fila = obtener_repositorio(conn, "ListasEditables").listar(
        TipoLista="RelacionFacturacionMensual", Valor="Profesional del espacio",
    )[0]
    obtener_repositorio(conn, "ListasEditables").actualizar(fila["IdOpcion"], CampoLibre1="No acumular")
    assert acumula_relacion_facturacion(conn, "Profesional del espacio") is False


def test_listar_facturacion_acumula_mismo_cuit_y_relacion_acumulable(conn):
    """Pedido explícito de la clienta: "si un mismo CUIT tiene varios
    movimientos... tiene que mostrar un solo registro con el acumulado
    en el mes" — caso real: dos transferencias de un paciente de
    Celeste con el mismo CUIT."""
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=1000,
    )
    repo.crear(
        Fecha=f"{periodo}-20", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=1500,
    )

    filas = listar_facturacion(conn, periodo)

    assert len(filas) == 1
    assert filas[0].importe == 2500
    assert filas[0].fecha == f"{periodo}-20"
    assert isinstance(filas[0].id, list) and len(filas[0].id) == 2


def test_listar_facturacion_no_acumula_relacion_marcada_no_acumular(conn):
    fila_lista = obtener_repositorio(conn, "ListasEditables").listar(
        TipoLista="RelacionFacturacionMensual", Valor="Profesional del espacio",
    )[0]
    obtener_repositorio(conn, "ListasEditables").actualizar(fila_lista["IdOpcion"], CampoLibre1="No acumular")
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Ana", CUIT="20123456789",
        Relacion="Profesional del espacio", Importe=1000,
    )
    repo.crear(
        Fecha=f"{periodo}-20", NombreCompleto="Ana", CUIT="20123456789",
        Relacion="Profesional del espacio", Importe=1500,
    )

    filas = listar_facturacion(conn, periodo)

    assert len(filas) == 2


def test_listar_facturacion_no_acumula_distinto_estado(conn):
    """El acumulado agrupa por (CUIT, Estado): un movimiento ya
    Facturado y otro Pendiente del mismo CUIT quedan en dos filas (los
    botones de acción de cada fila acumulada tienen que actuar sobre
    movimientos en el mismo estado)."""
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_1 = repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", Importe=1000,
    )
    repo.crear(
        Fecha=f"{periodo}-20", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", Importe=1500,
    )
    facturar(conn, "manual", id_1)

    filas = listar_facturacion(conn, periodo)

    assert len(filas) == 2


def test_facturar_fila_acumulada_marca_todos_los_movimientos(conn):
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_1 = repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", Importe=1000,
    )
    id_2 = repo.crear(
        Fecha=f"{periodo}-20", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", Importe=1500,
    )
    fila = listar_facturacion(conn, periodo)[0]

    facturar(conn, fila.tipo, fila.id)

    assert repo.obtener(id_1)["Estado"] == "Facturado"
    assert repo.obtener(id_2)["Estado"] == "Facturado"


@pytest.mark.parametrize("accion", [facturar, lambda conn, tipo, id_fila: archivar(conn, tipo, id_fila, "motivo")])
def test_nueva_transferencia_a_cuit_ya_facturado_o_archivado_genera_concepto_aparte(conn, accion):
    """Pedido explícito de la clienta: "Si se carga una transferencia a
    un cuit que ya está marcado como facturado o archivo dentro del
    período del movimiento, ahi tiene que generar otro concepto para
    facturar esa diferencia en el caso de que el cuit esté marcado para
    acumular los montos" — ya es el comportamiento de `_acumular_
    manuales` (agrupa por (CUIT, Estado), no solo CUIT): un movimiento
    nuevo Pendiente del mismo CUIT que uno ya Facturado/Archivado cae en
    un grupo distinto (otro Estado), así que aparece como una fila
    propia con SOLO el importe nuevo — nunca mezclado con el ya
    procesado. Confirmado para los dos destinos posibles ("Facturado"/
    "Archivado", parametrizado)."""
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_viejo = repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=1000,
    )
    accion(conn, "manual", id_viejo)

    repo.crear(
        Fecha=f"{periodo}-20", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=500,
    )

    filas = listar_facturacion(conn, periodo)

    assert len(filas) == 2
    fila_pendiente = next(f for f in filas if f.estado == "Pendiente")
    fila_procesada = next(f for f in filas if f.estado != "Pendiente")
    assert fila_pendiente.importe == 500
    assert fila_procesada.importe == 1000


@pytest.mark.parametrize("accion", [facturar, lambda conn, tipo, id_fila: archivar(conn, tipo, id_fila, "motivo")])
def test_deshacer_el_viejo_lo_reacumula_con_la_nueva_transferencia_pendiente(conn, accion):
    """Pedido explícito de la clienta: "En el caso de que [se cargue]
    ese concepto y yo había marcado como facturado o archivado antes a
    ese cuit, deshago la acción, el monto viejo ahi si lo tiene que
    acumular con el nuevo que se ingresó" — también ya es el
    comportamiento existente: `deshacer` solo vuelve el Estado a
    'Pendiente', y en la siguiente lectura `_acumular_manuales` agrupa
    de nuevo por (CUIT, Estado) — con los dos movimientos otra vez en
    'Pendiente', se funden en una sola fila con el importe sumado."""
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_viejo = repo.crear(
        Fecha=f"{periodo}-05", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=1000,
    )
    accion(conn, "manual", id_viejo)
    repo.crear(
        Fecha=f"{periodo}-20", NombreCompleto="Juan Pérez", CUIT="20123456789",
        Relacion="Paciente de Celeste", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=500,
    )

    deshacer(conn, "manual", id_viejo)
    filas = listar_facturacion(conn, periodo)

    assert len(filas) == 1
    assert filas[0].estado == "Pendiente"
    assert filas[0].importe == 1500
    assert isinstance(filas[0].id, list) and len(filas[0].id) == 2


# -------------------------------------------------- casos testigo (BD real adjuntada)

def test_casos_testigo_acumulado_contra_bd_real(conn):
    """Pedido explícito de la clienta, con cuatro casos reales de su
    propia base como "casos testigo para revisar" (sin pedir un fix
    puntual — "podes revisar"): confirmado armando un script aislado
    contra una copia de su BD real adjuntada que `listar_facturacion`
    YA suma correctamente los cuatro, sin ningún cambio de código — se
    deja este test con los mismos montos reales como resguardo
    permanente contra una regresión futura en el acumulado."""
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")

    repo.crear(
        Fecha=f"{periodo}-30", NombreCompleto="Lic. Laura Garrido", CUIT="23-24855637-4",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=173000,
    )
    repo.crear(
        Fecha=f"{periodo}-30", NombreCompleto="Lic. Laura Garrido", CUIT="23-24855637-4",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=100000,
    )
    repo.crear(
        Fecha=f"{periodo}-02", NombreCompleto="Lic. Micaela Casagrande", CUIT="27-38613762-0",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=52780,
    )
    repo.crear(
        Fecha=f"{periodo}-30", NombreCompleto="Lic. Micaela Casagrande", CUIT="27-38613762-0",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=42224,
    )
    repo.crear(
        Fecha=f"{periodo}-02", NombreCompleto="Lic. Abril Rodriguez Rivero", CUIT="27-43049591-2",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=100240,
    )
    repo.crear(
        Fecha=f"{periodo}-30", NombreCompleto="Lic. Abril Rodriguez Rivero", CUIT="27-43049591-2",
        Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=60137,
    )
    for fecha, importe in ((f"{periodo}-02", 4500), (f"{periodo}-04", 4329), (f"{periodo}-30", 5278)):
        repo.crear(
            Fecha=fecha, NombreCompleto="Lic. Vanina Orsino", CUIT="27-35136426-8",
            Relacion="Profesional del espacio", TitularCuentaReceptora="Celeste - CA Banco Macro", Importe=importe,
        )

    filas = {f.nombre_completo: f for f in listar_facturacion(conn, periodo)}

    assert filas["Lic. Laura Garrido"].importe == 273000
    assert filas["Lic. Micaela Casagrande"].importe == 95004
    assert filas["Lic. Abril Rodriguez Rivero"].importe == 160377
    assert filas["Lic. Vanina Orsino"].importe == 14107


# ------------------------------------------------------------------- categoria_desde_relacion

def test_categoria_desde_relacion_paciente_de_celeste():
    assert categoria_desde_relacion("Paciente de Celeste") == "Pacientes de Celeste"


@pytest.mark.parametrize("relacion", ["Empresa vinculada", "Comercio vinculado"])
def test_categoria_desde_relacion_empresas_y_comercios(relacion):
    assert categoria_desde_relacion(relacion) == "Empresas y comercios"


@pytest.mark.parametrize("relacion", ["Obra social vinculada a Celeste", "Prepaga vinculada a Celeste"])
def test_categoria_desde_relacion_obras_sociales_y_prepagas(relacion):
    assert categoria_desde_relacion(relacion) == "Obras sociales y prepagas"


def test_categoria_desde_relacion_miembro_de_la_familia_cae_al_default():
    assert categoria_desde_relacion("Miembro de la familia") == "Personas de la familia"


def test_categoria_desde_relacion_vacia_o_desconocida_cae_al_default():
    assert categoria_desde_relacion(None) == "Personas de la familia"
    assert categoria_desde_relacion("") == "Personas de la familia"
    assert categoria_desde_relacion("Algo que no está en el mapeo") == "Personas de la familia"


# ------------------------------------------------------------------- nivel_color_facturas_para_emitir


@pytest.mark.parametrize(
    "condicion_fiscal, nivel_esperado",
    [
        ("Responsable Inscripto", "rojo"), ("Exento", "naranja"),
        ("Monotributo", "amarillo"), ("Consumidor Final", "verde"),
        (None, "verde"), ("Algo que no está en el mapeo", "verde"),
    ],
)
def test_nivel_color_pendiente_segun_condicion_fiscal(conn, condicion_fiscal, nivel_esperado):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-05", NombreCompleto="Alguien", CondicionFiscal=condicion_fiscal, Importe=100,
    )
    fila = listar_facturacion(conn, periodo)[0]
    assert fila.estado == "Pendiente"
    assert nivel_color_facturas_para_emitir(fila) == nivel_esperado


@pytest.mark.parametrize("estado", ["Facturado", "Archivado", "Invalido"])
def test_nivel_color_gris_sin_importar_condicion_fiscal(conn, estado):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-05", NombreCompleto="Alguien", CondicionFiscal="Responsable Inscripto",
        Importe=100, Estado=estado,
    )
    fila = listar_facturacion(conn, periodo)[0]
    assert nivel_color_facturas_para_emitir(fila) == "gris"


def test_nivel_color_total_para_cf_es_violeta(conn):
    periodo = periodo_actual(conn)
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-30", NombreCompleto="Total para CF", Importe=1000, Estado="Pendiente",
    )
    fila = listar_facturacion(conn, periodo)[0]
    assert nivel_color_facturas_para_emitir(fila) == "violeta"


# ------------------------------------------------------------------- clave_orden_facturas_para_emitir


def test_orden_facturas_para_emitir_periodo_mas_reciente_primero():
    from app.negocio.facturacion_mensual import FilaFacturacion

    fila_vieja = FilaFacturacion(
        tipo="manual", id=1, fecha="2026-10-05", nombre_completo="Vieja", cuit=None,
        condicion_fiscal=None, relacion=None, titular_cuenta_receptora=None, importe=100,
        estado="Pendiente", motivo_archivado=None, concepto_a_facturar=None,
    )
    fila_nueva = FilaFacturacion(
        tipo="manual", id=2, fecha="2026-11-05", nombre_completo="Nueva", cuit=None,
        condicion_fiscal=None, relacion=None, titular_cuenta_receptora=None, importe=100,
        estado="Pendiente", motivo_archivado=None, concepto_a_facturar=None,
    )
    orden = sorted(
        [fila_vieja, fila_nueva], key=lambda f: clave_orden_facturas_para_emitir(f, "2026-11"),
    )
    assert [f.nombre_completo for f in orden] == ["Nueva", "Vieja"]


# ------------------------------------------------------------------- invalidar_y_acumular_total_cf


def test_invalidar_registro_cambia_estado_a_invalido(conn):
    periodo = periodo_actual(conn)
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Pago", Importe=1000,
    )
    invalidar_y_acumular_total_cf(conn, id_registro, periodo)
    assert obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)["Estado"] == "Invalido"


def test_invalidar_registro_crea_total_para_cf_con_fecha_ultimo_dia_del_periodo(conn):
    periodo = periodo_actual(conn)
    id_registro = obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha=f"{periodo}-10", NombreCompleto="Pago", Importe=1000,
    )
    invalidar_y_acumular_total_cf(conn, id_registro, periodo)
    filas = listar_facturacion(conn, periodo)
    total = next(f for f in filas if f.nombre_completo == "Total para CF")
    assert total.importe == 1000
    assert total.estado == "Pendiente"
    assert total.fecha.startswith(periodo)
    assert int(total.fecha.split("-")[2]) >= 28  # último día del mes, cualquiera sea su cantidad de días


def test_invalidar_dos_registros_acumula_el_importe_en_la_misma_fila(conn):
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_uno = repo.crear(Fecha=f"{periodo}-10", NombreCompleto="Pago uno", Importe=45000)
    id_dos = repo.crear(Fecha=f"{periodo}-11", NombreCompleto="Pago dos", Importe=5000)

    invalidar_y_acumular_total_cf(conn, id_uno, periodo)
    invalidar_y_acumular_total_cf(conn, id_dos, periodo)

    filas = listar_facturacion(conn, periodo)
    filas_total = [f for f in filas if f.nombre_completo == "Total para CF"]
    assert len(filas_total) == 1  # no se duplica, se acumula en la misma fila
    assert filas_total[0].importe == 50000


def test_invalidar_fila_acumulada_invalida_todos_los_ids_agrupados(conn):
    """`id_fila` puede ser una lista (fila acumulada por CUIT/Estado,
    `_acumular_manuales`) — se invalida cada movimiento agrupado y se
    suma el Importe de todos a la vez."""
    periodo = periodo_actual(conn)
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_uno = repo.crear(
        Fecha=f"{periodo}-10", NombreCompleto="Paciente", CUIT="20111111112",
        Relacion="Paciente de Celeste", Importe=1000,
    )
    id_dos = repo.crear(
        Fecha=f"{periodo}-11", NombreCompleto="Paciente", CUIT="20111111112",
        Relacion="Paciente de Celeste", Importe=500,
    )
    invalidar_y_acumular_total_cf(conn, [id_uno, id_dos], periodo)
    assert repo.obtener(id_uno)["Estado"] == "Invalido"
    assert repo.obtener(id_dos)["Estado"] == "Invalido"
    total = next(f for f in listar_facturacion(conn, periodo) if f.nombre_completo == "Total para CF")
    assert total.importe == 1500


# ------------------------------------------------------------------- caso especial: no fusionar, concepto propio


def test_listar_facturacion_no_fusiona_filas_de_un_caso_especial_con_el_mismo_cuit(conn):
    """Bug real reportado por la clienta: las dos facturas de "Myrian
    Castro" (concepto 1/concepto 2) comparten CUIT/Relación/Estado —
    sin este chequeo, `_acumular_manuales` las fusionaba en una sola
    fila con el importe sumado ("me trasladó solo la del primer
    concepto, no la del segundo"), cuando en realidad las dos ya se
    habían generado bien por separado."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_concepto1 = repo.crear(
        Fecha="2026-11-30", NombreCompleto="Lic. Myrian Castro", CUIT="27-23594045-6",
        Relacion="Profesional del espacio", Importe=60000, Estado="Pendiente",
    )
    id_concepto2 = repo.crear(
        Fecha="2026-11-30", NombreCompleto="Lic. Myrian Castro", CUIT="27-23594045-6",
        Relacion="Profesional del espacio", Importe=154782, Estado="Pendiente",
    )
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES ('2026-11', 1, ?)", (id_concepto1,),
    )
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES ('2026-11', 2, ?)", (id_concepto2,),
    )
    conn.commit()
    filas = listar_facturacion(conn, "2026-11")
    assert len(filas) == 2
    assert {f.importe for f in filas} == {60000, 154782}
    assert all(not isinstance(f.id, list) for f in filas)


def test_concepto_de_fila_myrian_castro_pisa_al_de_la_ficha_del_profesional(conn):
    """Pedido explícito de la clienta: "si yo toco ese botón de copiar
    concepto me trae lo cargado en la ficha del profesional y no lo
    generado desde la solapa 'Myrian Castro'... en este caso el
    contenido de la solapa especial 'pisa' a lo cargado en la ficha del
    profesional"."""
    from app.negocio.facturacion_myrian_castro import generar_facturas, guardar_configuracion

    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", IdCodigo="R54", Tratamiento="Lic.", NombrePila="Myrian", Apellido="Castro",
        CUIT="27-23594045-6", CondicionFiscal="Responsable Inscripto",
        ConceptoAFacturar="Texto de la ficha, no debería verse acá",
    )
    guardar_configuracion(conn, IdProfesional=id_profesional)
    generar_facturas(conn, "2026-11", importe_concepto1=1000, importe_concepto2=2000)

    filas = listar_facturacion(conn, "2026-11")
    assert len(filas) == 2
    por_importe = {f.importe: f.concepto_a_facturar or "" for f in filas}
    assert "ficha" not in por_importe[1000]
    assert "Servicios por módulo" in por_importe[1000]
    assert "saldo restante" in por_importe[2000]
