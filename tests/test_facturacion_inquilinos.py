import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.avance_mes import avanzar_mes
from app.negocio.facturacion_inquilinos import (
    agregar_configuracion,
    concepto_default,
    dar_de_baja_configuracion,
    editar_configuracion,
    generar_facturas,
    listar_configuraciones,
    opciones_inmueble,
    opciones_inquilino,
    texto_concepto_resuelto,
)
from app.negocio.plantillas_texto import guardar_texto_personalizado
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _armar_inmueble_venezuela(conn):
    id_localidad = obtener_repositorio(conn, "Localidad").crear(Localidad="CABA")
    return obtener_repositorio(conn, "InmueblePersonal").crear(
        TipoInmueble="Local comercial", Direccion="Venezuela 2796", IdLocalidad=id_localidad,
    )


def _armar_inmueble_thames(conn):
    id_localidad = obtener_repositorio(conn, "Localidad").crear(Localidad="CABA")
    return obtener_repositorio(conn, "InmueblePersonal").crear(
        TipoInmueble="Local comercial", Direccion="Thames 706", IdLocalidad=id_localidad,
    )


def _armar_inquilino_guanco(conn):
    return obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Guanco Leonardo Nicolás", Categoria="Inquilinos", CUIT="20-33607864-5",
        CondicionFiscal="Responsable Inscripto", Relacion="Inquilino",
    )


def _armar_inquilino_morales(conn):
    return obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Morales Huaman Edgar", Categoria="Inquilinos", CUIT="20-94822925-1",
        CondicionFiscal="Monotributo", Relacion="Inquilino",
    )


# ------------------------------------------------------------------- concepto_default / opciones


def test_concepto_default_arma_el_texto_con_direccion_localidad_y_token_de_periodo(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    assert concepto_default(conn, id_inmueble) == (
        "Locación de inmueble de la calle Venezuela 2796, CABA, período {mm-yyyy}"
    )


def test_concepto_default_usa_el_texto_personalizado_desde_textos_del_sistema(conn):
    """Pedido explícito de la clienta: "Todos los textos prefijados que
    estamos trabajando en estas solapas... que el operador los pueda
    editar"."""
    id_inmueble = _armar_inmueble_venezuela(conn)
    guardar_texto_personalizado(
        conn, "inquilinos_concepto_default", "Alquiler de {direccion} ({localidad}) — {mm-yyyy}"
    )

    assert concepto_default(conn, id_inmueble) == "Alquiler de Venezuela 2796 (CABA) — {mm-yyyy}"


def test_opciones_inmueble_lista_ordenado_por_direccion(conn):
    _armar_inmueble_thames(conn)
    _armar_inmueble_venezuela(conn)
    opciones = opciones_inmueble(conn)
    direcciones = [etiqueta for _, etiqueta in opciones]
    assert direcciones == ["Thames 706", "Venezuela 2796"]


def test_opciones_inquilino_solo_trae_categoria_inquilinos(conn):
    _armar_inquilino_guanco(conn)
    obtener_repositorio(conn, "PersonaFamilia").crear(Nombre="Marcelo", Categoria="Personas de la familia")
    opciones = opciones_inquilino(conn)
    assert [nombre for _, nombre in opciones] == ["Guanco Leonardo Nicolás"]


# ------------------------------------------------------------------- CRUD de configuraciones


def test_agregar_configuracion_queda_activa_por_defecto(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_inquilino = _armar_inquilino_guanco(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_inquilino,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=150000, cuenta_receptora="Marcelo",
    )
    configuraciones = listar_configuraciones(conn)
    assert len(configuraciones) == 1
    config = configuraciones[0]
    assert config.activo is True
    assert config.direccion == "Venezuela 2796"
    assert config.nombre_inquilino == "Guanco Leonardo Nicolás"
    assert config.importe == 150000
    assert config.cuenta_receptora == "Marcelo"


def test_editar_configuracion_persiste_los_cambios(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_inquilino = _armar_inquilino_guanco(conn)
    id_config = agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_inquilino,
        concepto_a_facturar="texto viejo", importe=100000, cuenta_receptora="Marcelo",
    )
    editar_configuracion(
        conn, id_config, id_inmueble=id_inmueble, id_persona_familia=id_inquilino,
        concepto_a_facturar="texto nuevo", importe=200000, cuenta_receptora="Celeste",
    )
    config = listar_configuraciones(conn)[0]
    assert config.concepto_a_facturar == "texto nuevo"
    assert config.importe == 200000
    assert config.cuenta_receptora == "Celeste"


def test_dar_de_baja_configuracion_la_deja_inactiva_pero_no_la_borra(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_config = agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=None,
        concepto_a_facturar="x", importe=0, cuenta_receptora=None,
    )
    dar_de_baja_configuracion(conn, id_config)
    configuraciones = listar_configuraciones(conn)
    assert len(configuraciones) == 1
    assert configuraciones[0].activo is False


def test_configuracion_sin_inquilino_vinculado_nombre_inquilino_es_none(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=None,
        concepto_a_facturar="x", importe=0, cuenta_receptora=None,
    )
    assert listar_configuraciones(conn)[0].nombre_inquilino is None


# ------------------------------------------------------------------- texto_concepto_resuelto


def test_texto_concepto_resuelto_sustituye_el_periodo(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_inquilino = _armar_inquilino_guanco(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_inquilino,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=150000, cuenta_receptora="Marcelo",
    )
    config = listar_configuraciones(conn)[0]
    assert texto_concepto_resuelto(config, "2026-11") == (
        "Locación de inmueble de la calle Venezuela 2796, CABA, período 11-2026"
    )


# ------------------------------------------------------------------- generar_facturas


def test_generar_facturas_crea_un_registro_por_local_activo(conn):
    id_inmueble_v = _armar_inmueble_venezuela(conn)
    id_inmueble_t = _armar_inmueble_thames(conn)
    id_guanco = _armar_inquilino_guanco(conn)
    id_morales = _armar_inquilino_morales(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble_v, id_persona_familia=id_guanco,
        concepto_a_facturar=concepto_default(conn, id_inmueble_v), importe=150000, cuenta_receptora="Marcelo",
    )
    agregar_configuracion(
        conn, id_inmueble=id_inmueble_t, id_persona_familia=id_morales,
        concepto_a_facturar=concepto_default(conn, id_inmueble_t), importe=120000, cuenta_receptora="Celeste",
    )

    generar_facturas(conn, "2026-11")

    registros = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(registros) == 2
    por_nombre = {r["NombreCompleto"]: r for r in registros}
    assert por_nombre["Guanco Leonardo Nicolás"]["CUIT"] == "20-33607864-5"
    assert por_nombre["Guanco Leonardo Nicolás"]["CondicionFiscal"] == "Responsable Inscripto"
    assert por_nombre["Guanco Leonardo Nicolás"]["Relacion"] == "Inquilino"
    assert por_nombre["Guanco Leonardo Nicolás"]["TitularCuentaReceptora"] == "Marcelo"
    assert por_nombre["Guanco Leonardo Nicolás"]["Importe"] == 150000
    assert por_nombre["Guanco Leonardo Nicolás"]["Fecha"] == "2026-11-30"
    assert por_nombre["Guanco Leonardo Nicolás"]["Estado"] == "Pendiente"
    assert por_nombre["Morales Huaman Edgar"]["Importe"] == 120000


def test_generar_facturas_es_idempotente_por_periodo(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_guanco = _armar_inquilino_guanco(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_guanco,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=150000, cuenta_receptora="Marcelo",
    )
    generar_facturas(conn, "2026-11")
    generar_facturas(conn, "2026-11")
    assert len(obtener_repositorio(conn, "RegistroFacturacionMensual").listar()) == 1


def test_generar_facturas_un_segundo_click_actualiza_el_importe_cambiado(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_guanco = _armar_inquilino_guanco(conn)
    id_config = agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_guanco,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=150000, cuenta_receptora="Marcelo",
    )
    generar_facturas(conn, "2026-11")
    editar_configuracion(
        conn, id_config, id_inmueble=id_inmueble, id_persona_familia=id_guanco,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=160000, cuenta_receptora="Marcelo",
    )
    generar_facturas(conn, "2026-11")
    registros = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(registros) == 1
    assert registros[0]["Importe"] == 160000


def test_generar_facturas_adopta_un_registro_huerfano_en_vez_de_duplicar(conn):
    """Bug real reportado por la clienta, con BD real adjuntada: dos
    `RegistroFacturacionMensual` de $406.000 para el mismo inquilino
    (Edgar Morales Huaman) sin NINGUNA `InstanciaFacturacionInquilino`
    que los rastree — "Facturas para emitir" los acumulaba en una sola
    fila de $812.000. Reproduce el huérfano a mano (saltea `generar_
    facturas` para simular el registro ya existente de una corrida
    vieja) y confirma que un "Generar facturas" nuevo lo ADOPTA (lo
    actualiza) en vez de sumar otro más."""
    id_inmueble = _armar_inmueble_thames(conn)
    id_morales = _armar_inquilino_morales(conn)
    id_config = agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_morales,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=406000, cuenta_receptora="Celeste",
    )
    # Simula el huérfano: un registro ya cargado con los mismos datos,
    # pero SIN su InstanciaFacturacionInquilino (como si viniera de una
    # corrida de antes de que este rastreo existiera).
    obtener_repositorio(conn, "RegistroFacturacionMensual").crear(
        Fecha="2026-11-30", NombreCompleto="Edgar Morales Huaman", CUIT="20-94822925-1",
        CondicionFiscal="Monotributo", Relacion="Inquilino", TitularCuentaReceptora="Celeste",
        Importe=406000, Estado="Pendiente",
    )

    generar_facturas(conn, "2026-11")

    registros = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(registros) == 1  # adoptado, no duplicado
    assert registros[0]["Importe"] == 406000
    instancias = conn.execute(
        "SELECT * FROM InstanciaFacturacionInquilino WHERE IdConfiguracionInquilino = ?", (id_config,)
    ).fetchall()
    assert len(instancias) == 1

    # Un segundo click lo sigue tratando como ya generado (no crea otro).
    generar_facturas(conn, "2026-11")
    assert len(obtener_repositorio(conn, "RegistroFacturacionMensual").listar()) == 1


def test_configuraciones_sobreviven_a_un_avance_de_mes(conn):
    """Pedido explícito de la clienta: "Todos los valores seteados se
    conservan con el avance de mes, lo único que cambia es el período
    seleccionado" — `avanzar_mes` nunca toca `ConfiguracionInquilino`."""
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_guanco = _armar_inquilino_guanco(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_guanco,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=150000, cuenta_receptora="Marcelo",
    )
    avanzar_mes(conn, periodo_cerrado="2026-11")
    configuraciones = listar_configuraciones(conn)
    assert len(configuraciones) == 1
    assert configuraciones[0].importe == 150000
    assert configuraciones[0].cuenta_receptora == "Marcelo"
    assert configuraciones[0].activo


def test_generar_facturas_dos_periodos_no_se_mezclan(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_guanco = _armar_inquilino_guanco(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_guanco,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=150000, cuenta_receptora="Marcelo",
    )
    generar_facturas(conn, "2026-10")
    generar_facturas(conn, "2026-11")
    registros = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(registros) == 2
    assert {r["Fecha"] for r in registros} == {"2026-10-31", "2026-11-30"}


def test_generar_facturas_salta_locales_dados_de_baja(conn):
    id_inmueble_v = _armar_inmueble_venezuela(conn)
    id_inmueble_t = _armar_inmueble_thames(conn)
    id_guanco = _armar_inquilino_guanco(conn)
    id_morales = _armar_inquilino_morales(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble_v, id_persona_familia=id_guanco,
        concepto_a_facturar=concepto_default(conn, id_inmueble_v), importe=150000, cuenta_receptora="Marcelo",
    )
    id_config_t = agregar_configuracion(
        conn, id_inmueble=id_inmueble_t, id_persona_familia=id_morales,
        concepto_a_facturar=concepto_default(conn, id_inmueble_t), importe=120000, cuenta_receptora="Celeste",
    )
    dar_de_baja_configuracion(conn, id_config_t)

    generar_facturas(conn, "2026-11")

    registros = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(registros) == 1
    assert registros[0]["NombreCompleto"] == "Guanco Leonardo Nicolás"


def test_generar_facturas_tira_valueerror_si_un_local_activo_no_tiene_inquilino(conn):
    id_inmueble = _armar_inmueble_venezuela(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=None,
        concepto_a_facturar="x", importe=0, cuenta_receptora=None,
    )
    with pytest.raises(ValueError, match="Venezuela 2796"):
        generar_facturas(conn, "2026-11")


def test_generar_facturas_tira_valueerror_si_el_inquilino_vinculado_ya_no_existe(conn):
    """Defensivo: si el `PersonaFamilia` vinculado se borró de la base
    después de configurar el local (no debería pasar desde la GUI, pero
    sin este chequeo esto rompía con un `TypeError` sin mensaje claro en
    vez de un `ValueError` legible)."""
    id_inmueble = _armar_inmueble_venezuela(conn)
    id_guanco = _armar_inquilino_guanco(conn)
    agregar_configuracion(
        conn, id_inmueble=id_inmueble, id_persona_familia=id_guanco,
        concepto_a_facturar=concepto_default(conn, id_inmueble), importe=150000, cuenta_receptora="Marcelo",
    )
    # `IdPersonaFamilia` tiene FK propia (no debería poder quedar
    # huérfana desde la GUI) — se simula el caso límite apagando el
    # chequeo un instante, mismo patrón ya usado en `test_migraciones.
    # py` para reproducir una base con datos huérfanos preexistentes.
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("DELETE FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_guanco,))
    conn.commit()
    conn.execute("PRAGMA foreign_keys = ON")
    with pytest.raises(ValueError, match="Venezuela 2796"):
        generar_facturas(conn, "2026-11")
