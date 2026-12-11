import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.rendicion_it_expert import (
    MODELOS_CONCEPTO_FACTURA_PROPIA,
    agregar_factura_propia,
    agregar_factura_tercero,
    calcular_resumen,
    editar_factura_propia,
    editar_factura_tercero,
    eliminar_factura_propia,
    eliminar_factura_tercero,
    generar_facturas,
    guardar_configuracion,
    listar_facturas_propias,
    listar_facturas_terceros,
    obtener_configuracion,
    opciones_emisor,
)
from app.negocio.facturacion_mensual import deshacer_generacion, listar_facturacion, origen_generado_automaticamente
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


# ------------------------------------------------------------------- configuración


def test_obtener_configuracion_trae_el_default_de_esquema(conn):
    config = obtener_configuracion(conn)
    assert config["PorcentajeReintegro"] == 3.5


def test_guardar_configuracion_persiste_el_cambio(conn):
    guardar_configuracion(conn, PorcentajeReintegro=5.0)
    assert obtener_configuracion(conn)["PorcentajeReintegro"] == 5.0


def test_opciones_emisor_trae_solo_miembros_de_la_familia(conn):
    conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Categoria, Relacion) VALUES "
        "('Marcelo Díaz', 'Personas de la familia', 'Miembro de la familia'), "
        "('Celeste', 'Personas de la familia', 'Miembro de la familia'), "
        "('Noelia Bagnato', 'Pacientes de Celeste', 'Paciente de Celeste')"
    )
    conn.commit()
    assert opciones_emisor(conn) == ["Celeste", "Marcelo Díaz"]


def test_modelos_concepto_factura_propia_resuelven_mm_yyyy():
    assert len(MODELOS_CONCEPTO_FACTURA_PROPIA) == 3
    claves = set()
    for clave, _etiqueta, plantilla in MODELOS_CONCEPTO_FACTURA_PROPIA:
        assert "{mm-yyyy}" in plantilla
        claves.add(clave)
    assert len(claves) == 3  # cada modelo tiene su propia clave para "Textos del sistema"


# ------------------------------------------------------------------- facturas propias


def test_agregar_factura_propia_y_listar(conn):
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-30", comprobante="00005-00000534", emisor="Marcelo Díaz",
        concepto="Servicios informáticos", importe=2900000.00,
    )
    filas = listar_facturas_propias(conn, "2026-11")
    assert len(filas) == 1
    assert filas[0]["Comprobante"] == "00005-00000534"
    assert filas[0]["Importe"] == 2900000.00


def test_editar_factura_propia_persiste_los_cambios(conn):
    id_factura = agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-30", comprobante="x", emisor="y", concepto="z", importe=100,
    )
    editar_factura_propia(
        conn, id_factura, fecha="2026-11-29", comprobante="00005-00000999", emisor="Marcelo Díaz",
        concepto="nuevo concepto", importe=500,
    )
    fila = listar_facturas_propias(conn, "2026-11")[0]
    assert fila["Comprobante"] == "00005-00000999"
    assert fila["Importe"] == 500


def test_eliminar_factura_propia_la_borra(conn):
    id_factura = agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-30", comprobante="x", emisor="y", concepto="z", importe=100,
    )
    eliminar_factura_propia(conn, id_factura)
    assert listar_facturas_propias(conn, "2026-11") == []


def test_facturas_propias_de_otro_periodo_no_se_mezclan(conn):
    agregar_factura_propia(conn, "2026-10", fecha="2026-10-31", comprobante="a", emisor="x", concepto="c", importe=1)
    agregar_factura_propia(conn, "2026-11", fecha="2026-11-30", comprobante="b", emisor="x", concepto="c", importe=2)
    assert len(listar_facturas_propias(conn, "2026-11")) == 1


# ------------------------------------------------------------------- facturas de terceros


def test_agregar_factura_tercero_y_listar(conn):
    agregar_factura_tercero(
        conn, "2026-11", fecha="2026-10-31", comprobante="00020-00071053", emisor="DisByte",
        detalle="Insumos de oficina", total_facturado=120979.65, iva=20538.18, percepcion_iva=0,
        perc_ib_pcia=2445.02, perc_ib_caba=195.60, costo_envios=0, otros_impuestos=0,
    )
    filas = listar_facturas_terceros(conn, "2026-11")
    assert len(filas) == 1
    assert filas[0]["Emisor"] == "DisByte"
    assert filas[0]["Detalle"] == "Insumos de oficina"
    assert filas[0]["IVA"] == 20538.18
    assert filas[0]["PercIBPcia"] == 2445.02


def test_editar_factura_tercero_persiste_los_cambios(conn):
    id_factura = agregar_factura_tercero(
        conn, "2026-11", fecha="2026-10-31", comprobante="x", emisor="y", detalle="z", total_facturado=1, iva=0,
        percepcion_iva=0, perc_ib_pcia=0, perc_ib_caba=0, costo_envios=0, otros_impuestos=0,
    )
    editar_factura_tercero(
        conn, id_factura, fecha="2026-11-01", comprobante="nuevo", emisor="Solbris SRL", detalle="Papelería",
        total_facturado=1000, iva=200, percepcion_iva=0, perc_ib_pcia=0, perc_ib_caba=0, costo_envios=0,
        otros_impuestos=0,
    )
    fila = listar_facturas_terceros(conn, "2026-11")[0]
    assert fila["Emisor"] == "Solbris SRL"
    assert fila["Detalle"] == "Papelería"
    assert fila["TotalFacturado"] == 1000
    assert fila["IVA"] == 200


def test_eliminar_factura_tercero_la_borra(conn):
    id_factura = agregar_factura_tercero(
        conn, "2026-11", fecha="2026-10-31", comprobante="x", emisor="y", detalle="z", total_facturado=1, iva=0,
        percepcion_iva=0, perc_ib_pcia=0, perc_ib_caba=0, costo_envios=0, otros_impuestos=0,
    )
    eliminar_factura_tercero(conn, id_factura)
    assert listar_facturas_terceros(conn, "2026-11") == []


# ------------------------------------------------------------------- calcular_resumen (caso real contra el modelo adjuntado)


_FACTURAS_PROPIAS_MODELO = [
    ("2026-11-30", "00005-00000534", "Marcelo Díaz", 2900000.00),
    ("2026-11-30", "00005-00000535", "Marcelo Díaz", 1150000.00),
]

_FACTURAS_TERCEROS_MODELO = [
    ("2026-10-31", "00020-00071053", "DisByte", 120979.65, 20538.18, 0, 2445.02, 195.60, 0, 0),
    ("2026-09-28", "00014-00222987", "Bidcom SRL", 98898.00, 9397.55, 0, 0, 0, 0, 0),
    ("2026-10-02", "00003-00119970", "Newton Station SRL", 3485553.33, 329632.45, 0, 76823.78, 6145.90, 0, 0),
    ("2026-11-14", "00102-00006638", "Solbris SRL", 67999.60, 11801.58, 0, 0, 0, 0, 0),
    ("2026-10-24", "00102-00006473", "Solbris SRL", 96999.80, 16834.68, 0, 0, 0, 0, 0),
    ("2026-08-08", "00102-00005853", "Solbris SRL", 157199.56, 27282.56, 0, 0, 0, 0, 0),
    ("2026-11-06", "00004-00011667", "Casa Leo", 29093.85, 5049.35, 0, 0, 0, 0, 0),
    ("2026-11-21", "00102-00006717", "Solbris SRL", 54699.94, 9493.38, 0, 0, 0, 0, 0),
    ("2026-09-21", "00012-00038037", "La Rotonda", 165000.00, 28636.36, 0, 0, 0, 0, 0),
    ("2026-10-05", "00008-00055571", "Degacor", 167455.04, 29014.49, 0, 0, 276.33, 0, 0),
    ("2026-11-25", "00004-00003757", "Dzero", 79960.00, 13877.36, 0, 0, 0, 0, 0),
    ("2026-10-06", "00004-00010801", "Que sillas", 793193.02, 134656.86, 0, 16030.58, 1282.45, 0, 0),
    ("2026-10-05", "00005-00054488", "Fumi-Line", 395300.01, 68605.79, 0, 0, 0, 0, 0),
]


def _cargar_caso_real_del_modelo(conn):
    for fecha, comprobante, emisor, importe in _FACTURAS_PROPIAS_MODELO:
        agregar_factura_propia(
            conn, "2026-11", fecha=fecha, comprobante=comprobante, emisor=emisor, concepto="", importe=importe,
        )
    for fecha, comprobante, emisor, total, iva, periva, pib_pcia, pib_caba, ce, oi in _FACTURAS_TERCEROS_MODELO:
        agregar_factura_tercero(
            conn, "2026-11", fecha=fecha, comprobante=comprobante, emisor=emisor, detalle=None,
            total_facturado=total, iva=iva, percepcion_iva=periva, perc_ib_pcia=pib_pcia, perc_ib_caba=pib_caba,
            costo_envios=ce, otros_impuestos=oi,
        )


def test_calcular_resumen_contra_el_modelo_adjuntado_por_la_clienta(conn):
    """Verificado a mano contra el PDF modelo que adjuntó la clienta
    ("RESUMEN NOVIEMBRE 2026") antes de escribir el módulo — todos los
    totales coinciden exactamente con los suyos, salvo el subtotal
    final: su propio PDF imprime "$ 949.770,00", pero la suma exacta de
    las cinco líneas de arriba (verificada acá, línea por línea) da
    "$ 949.770,25" — un desvío de $0,25 que ya existía en su planilla
    vieja (probablemente un redondeo manual al tipear el subtotal), no
    un bug de este cálculo. Se deja constancia acá en vez de "ajustar"
    el resultado para que coincida con el PDF viejo."""
    _cargar_caso_real_del_modelo(conn)
    resumen = calcular_resumen(conn, "2026-11")

    assert resumen.total_facturas_propias == pytest.approx(4050000.00)
    assert resumen.monto_reintegro_propias == pytest.approx(141750.00)
    assert resumen.total_iva == pytest.approx(704820.59)
    assert resumen.total_percepcion_iva == pytest.approx(0.00)
    assert resumen.total_perc_ib_pcia == pytest.approx(95299.38)
    assert resumen.total_perc_ib_caba == pytest.approx(7900.28)
    assert resumen.total_facturado_terceros == pytest.approx(5712331.80)
    assert resumen.total_costo_envios == pytest.approx(0.00)
    assert resumen.total_otros_impuestos == pytest.approx(0.00)
    # Suma exacta de las cinco líneas — confirmado el desvío de $0,25
    # contra el PDF viejo de la clienta, ver el docstring de arriba.
    assert resumen.subtotal == pytest.approx(949770.25)


def test_calcular_resumen_usa_el_porcentaje_configurado(conn):
    guardar_configuracion(conn, PorcentajeReintegro=10.0)
    agregar_factura_propia(conn, "2026-11", fecha="2026-11-30", comprobante="x", emisor="y", concepto="z", importe=1000)
    resumen = calcular_resumen(conn, "2026-11")
    assert resumen.monto_reintegro_propias == pytest.approx(100.0)


def test_calcular_resumen_sin_datos_da_todo_cero(conn):
    resumen = calcular_resumen(conn, "2026-11")
    assert resumen.total_facturas_propias == 0
    assert resumen.monto_reintegro_propias == 0
    assert resumen.subtotal == 0


# ------------------------------------------------------------------- generar_facturas


def _armar_marcelo(conn, *, cuit="20-11111111-1", condicion_fiscal="Responsable Inscripto"):
    return obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Marcelo Díaz", Categoria="Personas de la familia", Relacion="Miembro de la familia",
        CUIT=cuit, CondicionFiscal=condicion_fiscal,
    )


def _armar_it_expert(conn, *, cuit="30-71180511-3", condicion_fiscal="Responsable Inscripto"):
    """Pedido explícito de la clienta (ronda de "Destinatario/CUIT
    destinatario/Cuenta receptora"): "Al pasar la info a 'Facturas para
    emitir' que pase el nombre de la empresa en lugar del mío, el cuit
    de la empresa en lugar del mío, la relación de la empresa con
    nosotros" — "IT Expert SRL" ya está cargada como `PersonaFamilia`
    del catálogo "Empresas y comercios"."""
    return obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="IT Expert SRL", Categoria="Empresas y comercios", Relacion="Empresa vinculada",
        CUIT=cuit, CondicionFiscal=condicion_fiscal,
    )


def test_generar_facturas_crea_un_registro_por_factura_propia(conn):
    """Pedido explícito de la clienta: "Tiene que pasar los datos de
    las facturas detalladas en la tabla 'Facturas familiares'... a la
    solapa 'Facturas para emitir'... que pase todas las facturas y no
    solo una". Ronda posterior: el Nombre/CUIT/Relación trasladados son
    los del DESTINATARIO (la empresa), no los del Emisor (el familiar)
    — "que pase el nombre de la empresa en lugar del mío, el cuit de la
    empresa en lugar del mío, la relación de la empresa con nosotros"."""
    _armar_marcelo(conn)
    _armar_it_expert(conn)
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-10", comprobante="A-1", emisor="Marcelo Díaz",
        destinatario="IT Expert SRL", concepto="x", importe=1000,
    )
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-20", comprobante="A-2", emisor="Marcelo Díaz",
        destinatario="IT Expert SRL", concepto="y", importe=2000,
    )

    generar_facturas(conn, "2026-11")

    filas = listar_facturacion(conn, "2026-11")
    assert len(filas) == 2
    importes = sorted(f.importe for f in filas)
    assert importes == [1000, 2000]
    assert all(f.nombre_completo == "IT Expert SRL" for f in filas)
    assert all(f.cuit == "30-71180511-3" for f in filas)
    assert all(f.condicion_fiscal == "Responsable Inscripto" for f in filas)
    assert all(f.relacion == "Empresa vinculada" for f in filas)


def test_generar_facturas_sin_match_de_destinatario_deja_cuit_en_blanco(conn):
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-10", comprobante="A-1", emisor="Marcelo Díaz",
        destinatario="Alguien no cargado", concepto="x", importe=1000,
    )
    generar_facturas(conn, "2026-11")
    fila = listar_facturacion(conn, "2026-11")[0]
    assert fila.cuit is None
    assert fila.nombre_completo == "Alguien no cargado"


def test_generar_facturas_un_segundo_click_actualiza_en_vez_de_duplicar(conn):
    _armar_marcelo(conn)
    _armar_it_expert(conn)
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-10", comprobante="A-1", emisor="Marcelo Díaz",
        destinatario="IT Expert SRL", concepto="x", importe=1000,
    )
    generar_facturas(conn, "2026-11")
    assert len(obtener_repositorio(conn, "RegistroFacturacionMensual").listar()) == 1

    generar_facturas(conn, "2026-11")
    registros = obtener_repositorio(conn, "RegistroFacturacionMensual").listar()
    assert len(registros) == 1
    assert registros[0]["Importe"] == 1000


def test_generar_facturas_dos_periodos_no_se_mezclan(conn):
    _armar_marcelo(conn)
    _armar_it_expert(conn)
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-10", comprobante="A-1", emisor="Marcelo Díaz",
        destinatario="IT Expert SRL", concepto="x", importe=1000,
    )
    agregar_factura_propia(
        conn, "2026-12", fecha="2026-12-10", comprobante="A-2", emisor="Marcelo Díaz",
        destinatario="IT Expert SRL", concepto="x", importe=2000,
    )

    generar_facturas(conn, "2026-11")

    assert len(obtener_repositorio(conn, "RegistroFacturacionMensual").listar()) == 1
    assert len(listar_facturacion(conn, "2026-12")) == 0

    generar_facturas(conn, "2026-12")
    assert len(obtener_repositorio(conn, "RegistroFacturacionMensual").listar()) == 2


def test_generar_facturas_concepto_proviene_de_la_factura_propia_no_de_la_ficha(conn):
    """Mismo criterio que Myrian Castro/Inquilinos — el contenido de la
    solapa especial "pisa" a lo cargado en la ficha de PersonaFamilia."""
    obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="IT Expert SRL", Categoria="Empresas y comercios", Relacion="Empresa vinculada",
        CUIT="30-71180511-3", ConceptoAFacturar="Texto de la ficha, no debería verse",
    )
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-10", comprobante="A-1", emisor="Marcelo Díaz",
        destinatario="IT Expert SRL", concepto="Concepto propio de la factura", importe=1000,
    )
    generar_facturas(conn, "2026-11")
    fila = listar_facturacion(conn, "2026-11")[0]
    assert fila.concepto_a_facturar == "Concepto propio de la factura"


def test_generar_facturas_registro_se_puede_revertir_con_deshacer(conn):
    """Pedido explícito de la clienta: "si por un bug se pasó algo que
    quedó mal y luego se corrige que ese registro mal generado se
    pueda revertir" — mismo mecanismo de Deshacer ya usado por Myrian
    Castro/Inquilinos (`origen_generado_automaticamente`/`deshacer_
    generacion`, `app.negocio.facturacion_mensual`)."""
    _armar_marcelo(conn)
    _armar_it_expert(conn)
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-10", comprobante="A-1", emisor="Marcelo Díaz",
        destinatario="IT Expert SRL", concepto="x", importe=1000,
    )
    generar_facturas(conn, "2026-11")
    fila = listar_facturacion(conn, "2026-11")[0]

    assert origen_generado_automaticamente(conn, fila)
    deshacer_generacion(conn, fila.id)

    assert obtener_repositorio(conn, "RegistroFacturacionMensual").listar() == []
    assert conn.execute("SELECT * FROM InstanciaFacturacionITExpert").fetchall() == []
