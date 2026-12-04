import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.dias import periodo_actual, periodo_anterior
from app.negocio.facturacion_mensual import (
    archivar,
    cuit_sin_guiones,
    deshacer,
    facturar,
    generar_instancias_facturacion,
    listar_facturacion,
    nombre_profesional_facturacion,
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

    deshacer(conn, "auto", id_instancia)
    instancia = obtener_repositorio(conn, "InstanciaFacturacionMensual").obtener(id_instancia)
    assert instancia["Estado"] == "Pendiente"
    assert instancia["MotivoArchivado"] is None
