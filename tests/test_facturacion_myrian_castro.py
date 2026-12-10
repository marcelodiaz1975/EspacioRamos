import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.facturacion_myrian_castro import (
    calcular_datos,
    contar_dias_semana_en_periodo,
    generar_facturas,
    guardar_configuracion,
    monto_liquidado_periodo,
    obtener_configuracion,
    opciones_consultorio,
    opciones_dia_semana,
)
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _armar_consultorio_myrian(conn, *, valor_hora_regular_anterior=4184.0):
    id_localidad = obtener_repositorio(conn, "Localidad").crear(Localidad="CABA")
    id_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre="Imperio", Domicilio="Av. Siempreviva 123", IdLocalidad=id_localidad,
    )
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='EP "K"')
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=4, ValorHoraRegularAnterior=valor_hora_regular_anterior,
    )


def _armar_profesional_myrian(conn):
    return obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Tratamiento="Lic.", NombrePila="Myrian", Apellido="Castro",
        CUIT="27-23594045-6", CondicionFiscal="Responsable Inscripto",
    )


# ------------------------------------------------------------------- contar_dias_semana_en_periodo


def test_contar_lunes_de_noviembre_2026():
    # Noviembre 2026: lunes 2, 9, 16, 23, 30 -> 5 lunes.
    assert contar_dias_semana_en_periodo("2026-11", "Lunes") == 5


def test_contar_dias_semana_distinto_de_lunes():
    # Noviembre 2026: domingos 1, 8, 15, 22, 29 -> 5 domingos también,
    # pero martes 3, 10, 17, 24 -> 4.
    assert contar_dias_semana_en_periodo("2026-11", "Martes") == 4


# ------------------------------------------------------------------- obtener_configuracion / guardar_configuracion


def test_obtener_configuracion_trae_los_defaults_de_esquema(conn):
    config = obtener_configuracion(conn)
    assert config["DiaSemana"] == "Lunes"
    assert config["MultiplicadorConcepto1"] == 12
    assert config["ValorHoraFactura"] == 0
    assert config["MultiplicadorCuadroInformativo"] == 4
    assert config["PorcentajeDescuentoCuadroInformativo"] == 18
    assert config["IdProfesional"] is None


def test_obtener_configuracion_es_idempotente(conn):
    obtener_configuracion(conn)
    obtener_configuracion(conn)
    assert conn.execute("SELECT COUNT(*) AS c FROM ConfiguracionMyrianCastro").fetchone()["c"] == 1


def test_guardar_configuracion_persiste_los_cambios(conn):
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(
        conn, IdProfesional=id_profesional, DiaSemana="Martes", ValorHoraFactura=1500,
        CuentaReceptora="Marcelo - CA Banco Hipotecario",
    )
    config = obtener_configuracion(conn)
    assert config["IdProfesional"] == id_profesional
    assert config["DiaSemana"] == "Martes"
    assert config["ValorHoraFactura"] == 1500
    assert config["CuentaReceptora"] == "Marcelo - CA Banco Hipotecario"


# ------------------------------------------------------------------- monto_liquidado_periodo


def test_monto_liquidado_periodo_sin_liquidacion_da_cero(conn):
    id_profesional = _armar_profesional_myrian(conn)
    assert monto_liquidado_periodo(conn, id_profesional, "2026-11") == 0.0


def test_monto_liquidado_periodo_usa_la_ultima_reemision(conn):
    id_profesional = _armar_profesional_myrian(conn)
    obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=id_profesional, Periodo="2026-11", MontoGenerado=500000,
        FechaHoraGeneracion="2026-11-10T10:00:00", EsReemision=0,
    )
    obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=id_profesional, Periodo="2026-11", MontoGenerado=642688.56,
        FechaHoraGeneracion="2026-11-20T10:00:00", EsReemision=1,
    )
    assert monto_liquidado_periodo(conn, id_profesional, "2026-11") == 642688.56


# ------------------------------------------------------------------- calcular_datos


def test_calcular_datos_caso_real_myrian_castro(conn):
    """Caso testigo verificado contra la BD real de la clienta (ver
    CLAUDE.md): Myrian Castro, consultorio 4 de la unidad "EP K" del
    edificio Imperio, lunes de 17 a 21hs (4 horas) — valor hora para la
    factura $1000, liquidado de noviembre $642688.56."""
    id_consultorio = _armar_consultorio_myrian(conn)
    id_profesional = _armar_profesional_myrian(conn)
    obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=id_profesional, Periodo="2026-11", MontoGenerado=642688.56,
        FechaHoraGeneracion="2026-11-20T10:00:00",
    )
    guardar_configuracion(
        conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio, ValorHoraFactura=1000,
    )

    datos = calcular_datos(conn, "2026-11")

    assert datos.cantidad_dias == 5
    assert datos.importe_concepto1 == 5 * 12 * 1000  # 60000
    assert datos.texto_concepto1 == (
        "Servicios por módulo Av. Siempreviva 123, CABA, período 11-2026, por un total de "
        "60.0 horas en dicho período, a razón de $1000.0 cada una."
    )
    assert datos.importe_concepto2 == pytest.approx(642688.56 - 60000)
    assert datos.texto_concepto2 == "Servicios período 11-2026 - saldo restante"
    # 5 lunes * 4 horas * (4184 * (1 - 0.18)) = 5*4*3430.88 = 68617.60
    assert "68617.60" in datos.texto_cuadro_informativo


def test_calcular_datos_sin_profesional_ni_consultorio_configurados_no_rompe(conn):
    datos = calcular_datos(conn, "2026-11")
    assert datos.importe_concepto1 == 0
    assert datos.importe_concepto2 == 0
    assert datos.texto_cuadro_informativo  # no explota, aunque el valor sea 0


def test_calcular_datos_multiplicador_y_descuento_configurables(conn):
    """Pedido explícito de la clienta: "la posibilidad de agregar mas
    días a la cuenta del primer concepto o de cambiar de día, de
    cambiar la cantidad de horas, el valor de referencia del segundo
    concepto, etc, todo eso si se puede setear con distintos checks"."""
    id_consultorio = _armar_consultorio_myrian(conn, valor_hora_regular_anterior=1000.0)
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(
        conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio,
        DiaSemana="Martes", MultiplicadorConcepto1=10, ValorHoraFactura=500,
        MultiplicadorCuadroInformativo=2, PorcentajeDescuentoCuadroInformativo=0,
    )
    datos = calcular_datos(conn, "2026-11")
    assert datos.cantidad_dias == 4  # martes de noviembre 2026
    assert datos.importe_concepto1 == 4 * 10 * 500
    # sin descuento (0%): 4 * 2 * 1000 = 8000
    assert "8000.00" in datos.texto_cuadro_informativo


# ------------------------------------------------------------------- generar_facturas


def test_generar_facturas_sin_profesional_configurado_lanza_error(conn):
    with pytest.raises(ValueError):
        generar_facturas(conn, "2026-11", importe_concepto1=100, importe_concepto2=200)


def test_generar_facturas_crea_dos_registros_pendientes(conn):
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(conn, IdProfesional=id_profesional, CuentaReceptora="Marcelo - CA Banco Hipotecario")

    generar_facturas(conn, "2026-11", importe_concepto1=60000, importe_concepto2=582688.56)

    filas = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(filas) == 2
    importes = sorted(f["Importe"] for f in filas)
    assert importes == [60000, 582688.56]
    for fila in filas:
        assert fila["Fecha"] == "2026-11-30"
        assert fila["NombreCompleto"] == "Lic. Myrian Castro"
        assert fila["CUIT"] == "27-23594045-6"
        assert fila["CondicionFiscal"] == "Responsable Inscripto"
        assert fila["Relacion"] == "Profesional del espacio"
        assert fila["TitularCuentaReceptora"] == "Marcelo - CA Banco Hipotecario"
        assert fila["Estado"] == "Pendiente"


def test_generar_facturas_dos_veces_actualiza_en_vez_de_duplicar(conn):
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(conn, IdProfesional=id_profesional)

    generar_facturas(conn, "2026-11", importe_concepto1=60000, importe_concepto2=100000)
    generar_facturas(conn, "2026-11", importe_concepto1=70000, importe_concepto2=110000)

    filas = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(filas) == 2  # no se duplican
    importes = sorted(f["Importe"] for f in filas)
    assert importes == [70000, 110000]  # con los valores de la segunda corrida


def test_generar_facturas_de_dos_periodos_distintos_no_se_mezclan(conn):
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(conn, IdProfesional=id_profesional)

    generar_facturas(conn, "2026-11", importe_concepto1=60000, importe_concepto2=100000)
    generar_facturas(conn, "2026-12", importe_concepto1=65000, importe_concepto2=105000)

    filas = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(filas) == 4
    fechas = {f["Fecha"] for f in filas}
    assert fechas == {"2026-11-30", "2026-12-31"}


# ------------------------------------------------------------------- opciones_dia_semana / opciones_consultorio


def test_opciones_dia_semana_tiene_los_siete_dias():
    assert opciones_dia_semana() == [
        "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo",
    ]


def test_opciones_consultorio_arma_etiqueta_con_edificio_unidad_numero(conn):
    id_consultorio = _armar_consultorio_myrian(conn)
    opciones = opciones_consultorio(conn)
    etiquetas = dict(opciones)
    assert etiquetas[id_consultorio] == 'Imperio - EP "K" - Consultorio 4'
