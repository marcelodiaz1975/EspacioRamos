import json

import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.pdf.estilos import COLOR_NIVEL_1
from app.pdf.valores_pdf import (
    _hasta_por_frecuencia,
    _sustituciones_detalles_complementarios,
    bloques_esquema_descuentos,
    condiciones_normas,
    matriz_valores_edificio,
    rango_actualizacion,
)
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def test_hasta_por_frecuencia_bimestral_meses_pares():
    # actualización en agosto (un mes par); vigente hasta septiembre (mes
    # antes de la próxima actualización, octubre)
    assert _hasta_por_frecuencia("2026-08", [2, 4, 6, 8, 10, 12]) == "2026-09"


def test_hasta_por_frecuencia_envuelve_al_anio_siguiente():
    # actualización en julio (semestral enero/julio); vigente hasta
    # diciembre — la próxima actualización es en enero del año siguiente
    assert _hasta_por_frecuencia("2026-07", [1, 7]) == "2026-12"


def test_hasta_por_frecuencia_ultimo_mes_configurado():
    assert _hasta_por_frecuencia("2026-12", [2, 4, 6, 8, 10, 12]) == "2027-01"


def test_rango_actualizacion_usa_la_frecuencia_configurada(conn):
    desde, hasta = rango_actualizacion(conn, "2026-08")
    assert desde == "2026-08"
    assert hasta == "2026-09"  # default sembrado: bimestral, meses pares


def test_rango_actualizacion_sin_frecuencia_configurada_no_inventa_rango(conn):
    obtener_repositorio(conn, "Configuracion").actualizar(1, MesesPeriodoActualizacion=None)
    desde, hasta = rango_actualizacion(conn, "2026-08")
    assert desde == hasta == "2026-08"


def test_rango_actualizacion_semestral_configurable(conn):
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, MesesPeriodoActualizacion=json.dumps([1, 7]),
    )
    conn.execute(
        "INSERT INTO AumentoAplicado (Periodo, PorcentajeGeneral, FechaAplicacion) VALUES ('2026-07', 5, '2026-07-01')"
    )
    conn.commit()
    desde, hasta = rango_actualizacion(conn, "2026-08")
    assert desde == "2026-07"
    assert hasta == "2026-12"


def test_rango_actualizacion_aumento_fuera_de_ciclo_no_da_rango_de_ancho_cero(conn):
    """Bug real reportado por la clienta: un aumento aplicado en un mes
    que no está en `MesesPeriodoActualizacion` (noviembre, con la
    frecuencia bimestral sembrada por defecto en meses pares) hacía que
    "hasta" quedara igual a "desde" — acá el aumento de noviembre
    liquidando enero no tiene ningún aumento más nuevo que lo reemplace,
    así que sigue vigente hasta el propio período que se liquida."""
    conn.execute(
        "INSERT INTO AumentoAplicado (Periodo, PorcentajeGeneral, FechaAplicacion) VALUES ('2026-11', 4, '2026-12-01')"
    )
    conn.commit()
    desde, hasta = rango_actualizacion(conn, "2027-01")
    assert desde == "2026-11"
    assert hasta == "2027-01"


def _limpiar_esquema(conn):
    conn.execute("DELETE FROM EsquemaDescuentos")
    conn.commit()


def _cargar_tramos(conn, tramos):
    repo = obtener_repositorio(conn, "EsquemaDescuentos")
    for desde, hasta, pct in tramos:
        repo.crear(HorasSemanalesDesde=desde, HorasSemanalesHasta=hasta, PorcentajeDescuento=pct, Activo=1)


def test_completa_la_ultima_fila_repitiendo_el_tope(conn):
    """26 tramos (el default sembrado) -> filas de 9+9+8; la última fila
    tiene que completarse con un tramo de relleno (Hasta 54hs, mismo tope
    25%) para llegar a 9 columnas también."""
    _limpiar_esquema(conn)
    tramos = [(h - 2, h, min(h // 2, 25)) for h in range(2, 53, 2)]  # 26 tramos, tope en 25%
    _cargar_tramos(conn, tramos)

    tablas = bloques_esquema_descuentos(conn, ancho=500)
    ultima_tabla = tablas[-2]  # las tablas van intercaladas con Spacer(1,4)
    fila_horas, fila_desc = ultima_tabla._cellvalues
    assert len(fila_horas) == 10  # "Hs. semanales" + 9 columnas
    assert fila_horas[-1] == "Hasta 54hs"
    assert fila_desc[-1] == "25%"


def test_no_agrega_relleno_si_ya_es_multiplo_de_9(conn):
    _limpiar_esquema(conn)
    tramos = [(h - 2, h, 5) for h in range(2, 20, 2)]  # 9 tramos exactos
    _cargar_tramos(conn, tramos)

    tablas = bloques_esquema_descuentos(conn, ancho=500)
    fila_horas, _ = tablas[0]._cellvalues
    assert len(fila_horas) == 10
    assert fila_horas[-1] == "Hasta 18hs"


def test_relleno_respeta_el_paso_de_los_tramos_reales(conn):
    _limpiar_esquema(conn)
    tramos = [(0, 3, 10), (3, 6, 20)]  # paso de 3hs, 2 tramos
    _cargar_tramos(conn, tramos)

    tablas = bloques_esquema_descuentos(conn, ancho=500)
    fila_horas, fila_desc = tablas[0]._cellvalues
    assert fila_horas == ["Hs. semanales"] + [f"Hasta {h}hs" for h in (3, 6, 9, 12, 15, 18, 21, 24, 27)]
    assert fila_desc[1:] == ["10%", "20%"] + ["20%"] * 7


def test_fondo_azul_en_vez_de_bordo(conn):
    tablas = bloques_esquema_descuentos(conn, ancho=500)
    colores_fondo = {cmd[3] for cmd in tablas[0]._bkgrndcmds}
    assert colores_fondo == {COLOR_NIVEL_1}


def test_sin_tramos_muestra_mensaje(conn):
    _limpiar_esquema(conn)
    resultado = bloques_esquema_descuentos(conn, ancho=500)
    assert len(resultado) == 1


def test_contacto_exige_apto_pdf_ademas_de_contacto_principal(conn):
    """Sección 3.22: EsContactoPrincipal no alcanza si esa persona está
    marcada como no apta para figurar en documentos impresos (AptoPDF=0,
    el default)."""
    obtener_repositorio(conn, "Responsable").crear(
        Nombre="Marcelo", Celular="1111", Email="marcelo@x.com", EsContactoPrincipal=1, AptoPDF=0, Activo=1,
    )
    sustituciones = _sustituciones_detalles_complementarios(conn)
    assert sustituciones["{contacto}"] == "Sin datos de contacto cargados."


def test_contacto_se_arma_cuando_es_principal_y_apto_pdf(conn):
    obtener_repositorio(conn, "Responsable").crear(
        Nombre="Marcelo", Celular="1111", Email="marcelo@x.com", EsContactoPrincipal=1, AptoPDF=1, Activo=1,
    )
    sustituciones = _sustituciones_detalles_complementarios(conn)
    assert sustituciones["{contacto}"] == "Marcelo - 1111 - marcelo@x.com"


def test_matriz_valores_ordena_unidades_por_piso_y_letra(conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    for nombre in ['15 "H"', '7mo "L"', '9no "C"', 'EP "K"']:
        id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento=nombre)
        obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000)

    [tabla] = matriz_valores_edificio(conn, id_edificio, ancho=500)
    unidades = [fila[0] for fila in tabla._cellvalues[1:]]
    assert unidades == ['EP "K"', '7mo "L"', '9no "C"', '15 "H"']


def test_condiciones_normas_sin_excluir_usa_el_numero_real_con_huecos(conn):
    """Comportamiento de siempre (checkbox destildado): cada punto se
    numera con su `Numero` real de la base, no una posición secuencial
    — si un punto queda inactivo, el resto conserva su número real."""
    obtener_repositorio(conn, "CondicionNorma").actualizar(11, Activo=0)
    flowables = condiciones_normas(conn)
    numeros = [f.text.split(")")[0].replace("<b>", "") for f in flowables]
    assert "11" not in numeros
    assert "12" in numeros  # el siguiente activo conserva SU número real, no se corre


def test_condiciones_normas_excluyendo_vacaciones_licencias_omite_los_tres_puntos(conn):
    """Pedido explícito de la clienta: tildado, se omiten "Vacaciones"
    (3), "Licencia por maternidad" (11) y "Licencia por matrimonio"
    (12)."""
    flowables = condiciones_normas(conn, excluir_vacaciones_licencias=True)
    textos = [f.text for f in flowables]
    assert not any("VACACIONES" in t for t in textos)
    assert not any("LICENCIA POR MATERNIDAD" in t for t in textos)
    assert not any("LICENCIA POR MATRIMONIO" in t for t in textos)


def test_condiciones_normas_excluyendo_vacaciones_licencias_renumera_sin_saltear(conn):
    """"El resto igual, renumerado desde 1 en adelante sin saltear
    ningún número" — con 21 puntos sembrados y 3 excluidos quedan 18,
    numerados 1..18 sin huecos."""
    flowables = condiciones_normas(conn, excluir_vacaciones_licencias=True)
    numeros = [int(f.text.split(")")[0].replace("<b>", "")) for f in flowables]
    assert numeros == list(range(1, len(numeros) + 1))
    assert len(numeros) == 18  # 21 sembrados - 3 excluidos


def test_condiciones_normas_sin_vacaciones_licencias_no_cambia_el_texto_de_los_que_quedan(conn):
    """El contenido de los puntos que SÍ quedan no se toca — solo
    cambia a qué número le toca a cada uno. "Forma de pago" es el
    punto 1 en los dos casos (nada excluido va antes), así que su
    texto completo tiene que salir idéntico."""
    [primero_sin_excluir] = [f.text for f in condiciones_normas(conn) if "FORMA DE PAGO" in f.text]
    [primero_con_excluir] = [
        f.text for f in condiciones_normas(conn, excluir_vacaciones_licencias=True) if "FORMA DE PAGO" in f.text
    ]
    assert primero_con_excluir == primero_sin_excluir
