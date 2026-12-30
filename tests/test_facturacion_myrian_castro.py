import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.avance_mes import avanzar_mes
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
from app.negocio.plantillas_texto import guardar_texto_personalizado
from app.repositorio.registro import obtener_repositorio

PERIODO = "2026-11"
PERIODO_ACTUAL = "2026-12"


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    # Ancla "hoy" en diciembre de 2026 (periodo_actual(conn) -> "2026-12")
    # para que PERIODO ("2026-11") sea siempre el período ANTERIOR real,
    # sin depender del reloj del sandbox — mismo criterio que
    # test_liquidaciones.py.
    connection.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-12-10' WHERE IdConfiguracion = 1"
    )
    connection.commit()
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
        ValorHoraRegularActual=valor_hora_regular_anterior,
    )


def _armar_profesional_myrian(conn, *, id_codigo=None):
    return obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", IdCodigo=id_codigo, Tratamiento="Lic.", NombrePila="Myrian", Apellido="Castro",
        CUIT="27-23594045-6", CondicionFiscal="Responsable Inscripto",
    )


def _reservar_horas_semanales(conn, id_profesional, id_consultorio, *, horas_semanales, periodo=PERIODO):
    """Arma una única `ReservaRegular` que totaliza `horas_semanales` horas
    por semana — alcanza con un solo bloque (`horas_semanales_vigentes`
    solo suma `HoraFin - HoraInicio`, sin importar en cuántos días reales
    se reparten) para que `obtener_porcentaje_descuento` (y, con eso, el
    % que usa el cuadro informativo de Myrian Castro) dé el tramo
    esperado del esquema sembrado por defecto (`generar_tramos_esquema`,
    mismos tramos que "Esquema de descuentos" del PDF real: 38hs -> 18%)."""
    anio, mes = (int(p) for p in periodo.split("-"))
    vigencia_inicio = f"{anio:04d}-{mes:02d}-01"
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, DiaSemana="Viernes",
        HoraInicio=8, HoraFin=8 + horas_semanales, VigenciaInicio=vigencia_inicio, FechaCarga=vigencia_inicio,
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
    assert config["IdProfesional"] is None  # sin R54 cargado en esta base, no hay a quién elegir


def test_obtener_configuracion_selecciona_r54_por_defecto_si_existe(conn):
    """Pedido explícito de la clienta: "Por defecto queda R54 Myrian
    Castro como profesional seleccionada"."""
    id_r54 = _armar_profesional_myrian(conn, id_codigo="R54")
    config = obtener_configuracion(conn)
    assert config["IdProfesional"] == id_r54


def test_el_default_r54_no_se_reimpone_despues_de_elegir_otro_profesional(conn):
    _armar_profesional_myrian(conn, id_codigo="R54")
    otro = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Otro")
    guardar_configuracion(conn, IdProfesional=otro)
    config = obtener_configuracion(conn)
    assert config["IdProfesional"] == otro


def test_obtener_configuracion_es_idempotente(conn):
    obtener_configuracion(conn)
    obtener_configuracion(conn)
    assert conn.execute("SELECT COUNT(*) AS c FROM ConfiguracionMyrianCastro").fetchone()["c"] == 1


def test_configuracion_sobrevive_a_un_avance_de_mes(conn):
    """Pedido explícito de la clienta: "Todos los valores seteados se
    conservan con el avance de mes, lo único que cambia es el período
    seleccionado" — `avanzar_mes` nunca toca `ConfiguracionMyrianCastro`
    (tabla aparte, singleton propio de esta solapa), así que esto ya
    funcionaba; el test lo deja confirmado explícitamente."""
    id_consultorio = _armar_consultorio_myrian(conn)
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(
        conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio,
        DiaSemana="Martes", MultiplicadorConcepto1=20, ValorHoraFactura=2500,
        MultiplicadorCuadroInformativo=5, CuentaReceptora="Celeste - CA Banco Macro",
    )
    avanzar_mes(conn, periodo_cerrado="2026-11")
    config = obtener_configuracion(conn)
    assert config["IdProfesional"] == id_profesional
    assert config["IdConsultorioReferencia"] == id_consultorio
    assert config["DiaSemana"] == "Martes"
    assert config["MultiplicadorConcepto1"] == 20
    assert config["ValorHoraFactura"] == 2500
    assert config["MultiplicadorCuadroInformativo"] == 5
    assert config["CuentaReceptora"] == "Celeste - CA Banco Macro"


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
#
# Caso testigo real (ver CLAUDE.md): BD real de la clienta, R54 Myrian
# Castro, liquidación de noviembre/2026 por $514.782,00 (PDF adjuntado).
# El viejo `monto_liquidado_periodo` (leía `LiquidacionEmitida.
# MontoGenerado` directo) daba $513.670 — exactamente $1.112 menos, el
# "Saldo pendiente de la liquidación anterior" que ese PDF SUMA adentro
# del total pero nunca persiste en ninguna columna.


def test_monto_liquidado_periodo_sin_profesional_da_cero(conn):
    assert monto_liquidado_periodo(conn, 99999, PERIODO) == 0.0


def test_monto_liquidado_periodo_periodo_anterior_usa_saldo_cuenta_anterior(conn):
    id_profesional = _armar_profesional_myrian(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaAnterior=514782.0)
    assert monto_liquidado_periodo(conn, id_profesional, PERIODO) == 514782.0


def test_monto_liquidado_periodo_periodo_actual_usa_saldo_cuenta_actual(conn):
    id_profesional = _armar_profesional_myrian(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaActual=300000.0)
    assert monto_liquidado_periodo(conn, id_profesional, PERIODO_ACTUAL) == 300000.0


def test_monto_liquidado_periodo_revierte_pagos_ya_imputados_al_periodo(conn):
    """Caso real exacto de R54 Myrian Castro: debía $514.782 de noviembre,
    se le imputó un pago de $360.000 a ese período (quedó
    `SaldoCuentaAnterior` en $154.782) — la función tiene que devolver
    el bruto original ($514.782), no lo que queda pendiente hoy."""
    id_profesional = _armar_profesional_myrian(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaAnterior=154782.0)
    obtener_repositorio(conn, "HistorialPagos").crear(
        IdProfesional=id_profesional, Fecha="2026-12-09", Monto=-360000.0,
        PeriodoImputado=PERIODO, ImpactoSaldoAnterior=-360000.0, ImpactoSaldoActual=0.0,
    )
    assert monto_liquidado_periodo(conn, id_profesional, PERIODO) == pytest.approx(514782.0)


def test_monto_liquidado_periodo_no_cuenta_pagos_de_otro_periodo(conn):
    id_profesional = _armar_profesional_myrian(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaAnterior=200000.0)
    obtener_repositorio(conn, "HistorialPagos").crear(
        IdProfesional=id_profesional, Fecha="2026-11-05", Monto=-50000.0,
        PeriodoImputado="2026-10", ImpactoSaldoAnterior=-50000.0, ImpactoSaldoActual=0.0,
    )
    assert monto_liquidado_periodo(conn, id_profesional, PERIODO) == 200000.0


# ------------------------------------------------------------------- calcular_datos


def test_calcular_datos_caso_real_myrian_castro(conn):
    """Caso testigo verificado contra la BD y el PDF reales de la clienta
    (ver CLAUDE.md): R54 Myrian Castro, consultorio 4 de la unidad
    "EP K" del edificio Imperio, 38hs semanales reservadas (18% de
    descuento, mismo tramo del esquema del PDF real), liquidación de
    noviembre $514.782 ya con $360.000 de pago imputado (saldo
    remanente real $154.782 — ver `monto_liquidado_periodo` arriba)."""
    id_consultorio = _armar_consultorio_myrian(conn)
    id_profesional = _armar_profesional_myrian(conn)
    _reservar_horas_semanales(conn, id_profesional, id_consultorio, horas_semanales=38)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaAnterior=514782.0)
    guardar_configuracion(
        conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio, ValorHoraFactura=1000,
    )

    datos = calcular_datos(conn, PERIODO)

    assert datos.cantidad_dias == 5
    assert datos.importe_concepto1 == 5 * 12 * 1000  # 60000
    assert datos.texto_concepto1 == (
        "Servicios por módulo Av. Siempreviva 123, CABA, período 11-2026, por un total de "
        "60.0 horas en dicho período, a razón de $1000.0 cada una."
    )
    assert datos.importe_concepto2 == pytest.approx(514782.0 - 60000)
    assert datos.texto_concepto2 == "Servicios período 11-2026 - saldo restante"
    # 5 lunes * 4 horas * (4184 * (1 - 0.18)) = 5*4*3430.88 = 68617.60
    assert "68617.60" in datos.texto_cuadro_informativo


def test_calcular_datos_sin_profesional_ni_consultorio_configurados_no_rompe(conn):
    datos = calcular_datos(conn, PERIODO)
    assert datos.importe_concepto1 == 0
    assert datos.importe_concepto2 == 0
    assert datos.texto_cuadro_informativo  # no explota, aunque el valor sea 0


def test_calcular_datos_multiplicador_configurable(conn):
    """Pedido explícito de la clienta: "la posibilidad de agregar mas
    días a la cuenta del primer concepto o de cambiar de día, de
    cambiar la cantidad de horas, el valor de referencia del segundo
    concepto, etc, todo eso si se puede setear con distintos checks"."""
    id_consultorio = _armar_consultorio_myrian(conn, valor_hora_regular_anterior=1000.0)
    id_profesional = _armar_profesional_myrian(conn)
    # Sin ninguna reserva (0hs semanales): obtener_porcentaje_descuento
    # da 0%, por lo tanto el cuadro informativo no tiene descuento.
    guardar_configuracion(
        conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio,
        DiaSemana="Martes", MultiplicadorConcepto1=10, ValorHoraFactura=500,
        MultiplicadorCuadroInformativo=2,
    )
    datos = calcular_datos(conn, PERIODO)
    assert datos.cantidad_dias == 4  # martes de noviembre 2026
    assert datos.importe_concepto1 == 4 * 10 * 500
    # sin descuento (0%): 4 * 2 * 1000 = 8000
    assert "8000.00" in datos.texto_cuadro_informativo


def test_calcular_datos_porcentaje_descuento_cambia_con_las_horas_reservadas(conn):
    """Pedido explícito de la clienta: "El porcentaje lo trae solo de la
    liquidación a la que hace referencia el período seleccionado, eso va
    cambiando si hay cambio en la cantidad de horas que reserva la
    profesional" — ya no es un % fijo configurable."""
    id_consultorio = _armar_consultorio_myrian(conn, valor_hora_regular_anterior=1000.0)
    id_profesional = _armar_profesional_myrian(conn)
    _reservar_horas_semanales(conn, id_profesional, id_consultorio, horas_semanales=10)  # tramo "Hasta 10hs" -> 4%
    guardar_configuracion(
        conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio,
        DiaSemana="Lunes", MultiplicadorCuadroInformativo=1,
    )
    datos = calcular_datos(conn, PERIODO)
    # 5 lunes * 1 * (1000 * (1 - 0.04)) = 5 * 960 = 4800
    assert "4800.00" in datos.texto_cuadro_informativo


def test_calcular_datos_redondea_cuadro_informativo_igual_que_las_liquidaciones(conn):
    """Pedido explícito de la clienta: "que redondee el importe sin
    centavos de la misma manera y con el mismo criterio que se
    redondean las liquidaciones" — mismo criterio que
    `Liquidacion.ajuste_redondeo` (round() a un peso entero, solo con
    `Configuracion.DecimalesTotalLiquidacion = 0`, tal cual está
    configurada la BD real de la clienta)."""
    conn.execute("UPDATE Configuracion SET DecimalesTotalLiquidacion = 0 WHERE IdConfiguracion = 1")
    id_consultorio = _armar_consultorio_myrian(conn)
    id_profesional = _armar_profesional_myrian(conn)
    _reservar_horas_semanales(conn, id_profesional, id_consultorio, horas_semanales=38)
    guardar_configuracion(conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio)
    datos = calcular_datos(conn, PERIODO)
    # 68617.60 redondeado a entero: 68618
    assert "68618" in datos.texto_cuadro_informativo
    assert "68617.60" not in datos.texto_cuadro_informativo
    assert "68617,60" not in datos.texto_cuadro_informativo


def test_calcular_datos_sin_aumento_mas_nuevo_usa_el_valor_actual_no_el_anterior_congelado(conn):
    """Bug real reportado por la clienta: "Yo hice la cuenta por
    diciembre, cuatro lunes, cuatro horas, del consul 4 del EP 'K' a
    valores del mes pasado, de $4352 baja a $3568.64... me da la cuenta
    $57.098.24" — el sistema daba $54.894 (calculado con `Anterior`,
    congelado en un aumento viejo de varios meses atrás, en vez de
    `Actual`, el valor realmente vigente desde entonces al no haber
    corrido ningún aumento más nuevo). Reproducido con un
    `AumentoAplicado` de un período bien anterior al invocado (ningún
    aumento más nuevo de por medio) — `Actual` ($4352) es el valor
    correcto a usar, no `Anterior` ($4184, la foto vieja). Calcado con
    el `PERIODO`/fixtures ya existentes de este archivo (noviembre
    2026, 5 lunes) en vez de "diciembre, 4 lunes" del ejemplo textual de
    la clienta — el bug y el fix son los mismos, solo cambia la
    cantidad de lunes del mes elegido."""
    id_consultorio = _armar_consultorio_myrian(conn, valor_hora_regular_anterior=4184.0)
    obtener_repositorio(conn, "Consultorio").actualizar(id_consultorio, ValorHoraRegularActual=4352.0)
    obtener_repositorio(conn, "AumentoAplicado").crear(Periodo="2026-06", PorcentajeGeneral=10.0)
    id_profesional = _armar_profesional_myrian(conn)
    _reservar_horas_semanales(conn, id_profesional, id_consultorio, horas_semanales=38)  # tramo 18%
    guardar_configuracion(conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio)

    datos = calcular_datos(conn, PERIODO)

    # 5 lunes (noviembre 2026) * 4 horas * (4352 * (1 - 0.18)) = 20*3568.64 = 71372.80
    assert "71372.80" in datos.texto_cuadro_informativo


def test_calcular_datos_invoca_un_periodo_anterior_al_ultimo_aumento_usa_el_valor_anterior_congelado(conn):
    """Caso complementario del anterior: si DESPUÉS del período que se
    está invocando corrió un aumento más nuevo (ej. se factura
    noviembre recién en diciembre, cuando ya se aplicó el aumento de
    diciembre), el valor vigente DURANTE noviembre seguía siendo el de
    ANTES de ese aumento — acá sí corresponde `Anterior`, no `Actual`
    (ya subido por un aumento que entró a regir un período después del
    que se está facturando)."""
    id_consultorio = _armar_consultorio_myrian(conn, valor_hora_regular_anterior=4184.0)
    obtener_repositorio(conn, "Consultorio").actualizar(id_consultorio, ValorHoraRegularActual=4352.0)
    obtener_repositorio(conn, "AumentoAplicado").crear(Periodo=PERIODO_ACTUAL, PorcentajeGeneral=4.0)
    id_profesional = _armar_profesional_myrian(conn)
    _reservar_horas_semanales(conn, id_profesional, id_consultorio, horas_semanales=38)  # tramo 18%
    guardar_configuracion(conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio)

    datos = calcular_datos(conn, PERIODO)

    # 5 lunes (noviembre 2026) * 4 horas * (4184 * (1 - 0.18)) = 20*3430.88 = 68617.60
    assert "68617.60" in datos.texto_cuadro_informativo


# ------------------------------------------------------------------- generar_facturas


def test_generar_facturas_sin_profesional_configurado_lanza_error(conn):
    with pytest.raises(ValueError):
        generar_facturas(conn, PERIODO, importe_concepto1=100, importe_concepto2=200)


def test_generar_facturas_crea_dos_registros_pendientes(conn):
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(conn, IdProfesional=id_profesional, CuentaReceptora="Marcelo - CA Banco Hipotecario")

    generar_facturas(conn, PERIODO, importe_concepto1=60000, importe_concepto2=582688.56)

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

    generar_facturas(conn, PERIODO, importe_concepto1=60000, importe_concepto2=100000)
    generar_facturas(conn, PERIODO, importe_concepto1=70000, importe_concepto2=110000)

    filas = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(filas) == 2  # no se duplican
    importes = sorted(f["Importe"] for f in filas)
    assert importes == [70000, 110000]  # con los valores de la segunda corrida


def test_generar_facturas_de_dos_periodos_distintos_no_se_mezclan(conn):
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(conn, IdProfesional=id_profesional)

    generar_facturas(conn, PERIODO, importe_concepto1=60000, importe_concepto2=100000)
    generar_facturas(conn, "2026-12", importe_concepto1=65000, importe_concepto2=105000)

    filas = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(filas) == 4
    fechas = {f["Fecha"] for f in filas}
    assert fechas == {"2026-11-30", "2026-12-31"}


def test_generar_facturas_adopta_huerfanos_en_vez_de_duplicar(conn):
    """Bug real reportado por la clienta ("Veo un registro en la tabla
    de Myrian Castro por $720.000, el doble de $360.000, una de las
    facturas, revisar"): causa raíz en `_ampliar_estado_registro_
    facturacion_a_invalido` (`app.db.migraciones`, ya corregida) —
    antes del fix, cada click de "Generar facturas" creaba el
    `RegistroFacturacionMensual` del concepto 1 pero nunca llegaba a
    rastrearlo (FK rota), así que el chequeo de idempotencia nunca lo
    encontraba y el siguiente click creaba OTRO más, sin que ninguno
    llegara a generar el concepto 2. Reproduce el caso real: dos
    `RegistroFacturacionMensual` huérfanos (sin ninguna fila en
    `InstanciaFacturacionMyrianCastro` que los rastree) con el mismo
    Fecha/CUIT/Relación de Myrian Castro, y confirma que un solo
    llamado a `generar_facturas` los ADOPTA (uno por concepto) en vez
    de crear filas nuevas — "Facturas para emitir" deja de verlos como
    manuales sueltos (que `_acumular_manuales` fusionaría) apenas
    quedan rastreados."""
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(conn, IdProfesional=id_profesional, CuentaReceptora="Marcelo - CA Banco Hipotecario")
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    id_huerfano_1 = repo.crear(
        Fecha="2026-11-30", NombreCompleto="Lic. Myrian Castro", CUIT="27-23594045-6",
        CondicionFiscal="Responsable Inscripto", Relacion="Profesional del espacio",
        TitularCuentaReceptora="Marcelo - CA Banco Hipotecario", Importe=360000,
    )
    id_huerfano_2 = repo.crear(
        Fecha="2026-11-30", NombreCompleto="Lic. Myrian Castro", CUIT="27-23594045-6",
        CondicionFiscal="Responsable Inscripto", Relacion="Profesional del espacio",
        TitularCuentaReceptora="Marcelo - CA Banco Hipotecario", Importe=360000,
    )

    generar_facturas(conn, PERIODO, importe_concepto1=360000, importe_concepto2=154782)

    filas = repo.listar()
    assert len(filas) == 2  # no se crea ninguna fila nueva, los dos huérfanos se adoptan
    ids = {f["IdRegistroFacturacion"] for f in filas}
    assert ids == {id_huerfano_1, id_huerfano_2}
    importes = sorted(f["Importe"] for f in filas)
    assert importes == [154782, 360000]
    instancias = conn.execute("SELECT * FROM InstanciaFacturacionMyrianCastro").fetchall()
    assert len(instancias) == 2
    assert {i["IdRegistroFacturacion"] for i in instancias} == {id_huerfano_1, id_huerfano_2}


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


# --------------------------------------------------------------- Textos del sistema (conceptos personalizables)


def test_calcular_datos_usa_el_texto_personalizado_desde_textos_del_sistema(conn):
    """Pedido explícito de la clienta: "Todos los textos prefijados que
    estamos trabajando en estas solapas... que el operador los pueda
    editar" — una personalización guardada vía `guardar_texto_
    personalizado` (el mismo mecanismo de "Textos del sistema") tiene
    que reflejarse en `calcular_datos`, en vez del texto de fábrica."""
    id_consultorio = _armar_consultorio_myrian(conn)
    id_profesional = _armar_profesional_myrian(conn)
    guardar_configuracion(conn, IdProfesional=id_profesional, IdConsultorioReferencia=id_consultorio)
    guardar_texto_personalizado(conn, "myrian_castro_concepto2", "Saldo del período {mes_anio}, personalizado.")

    datos = calcular_datos(conn, PERIODO)

    assert datos.texto_concepto2 == "Saldo del período 11-2026, personalizado."
