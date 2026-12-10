import fitz
import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.rendicion_it_expert import (
    agregar_factura_propia,
    agregar_factura_tercero,
    calcular_resumen,
    listar_facturas_propias,
    listar_facturas_terceros,
)
from app.pdf.rendicion_it_expert_pdf import generar_pdf_rendicion_it_expert, nombre_archivo_rendicion_it_expert


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def test_nombre_archivo_formato_pedido():
    assert nombre_archivo_rendicion_it_expert("2026-11") == "2026-11 - Rendición IT Expert SRL.pdf"


def test_generar_pdf_sin_facturas_genera_documento_valido(conn, tmp_path):
    resumen = calcular_resumen(conn, "2026-11")
    ruta = generar_pdf_rendicion_it_expert("2026-11", [], [], resumen, str(tmp_path))
    assert ruta.endswith("2026-11 - Rendición IT Expert SRL.pdf")
    texto = fitz.open(ruta)[0].get_text()
    assert "RESUMEN NOVIEMBRE 2026" in texto
    assert "RESUMEN GENERAL" in texto


def test_generar_pdf_incluye_los_datos_del_modelo_adjuntado(conn, tmp_path):
    """Verificado a mano contra el PDF modelo que adjuntó la clienta —
    ver `tests/test_rendicion_it_expert.py` para la verificación
    completa de los totales. Acá solo se confirma que el PDF generado
    trae los mismos datos/textos, no se repite la aritmética entera."""
    agregar_factura_propia(
        conn, "2026-11", fecha="2026-11-30", comprobante="00005-00000534", emisor="Marcelo Díaz",
        concepto="", importe=2900000.00,
    )
    agregar_factura_tercero(
        conn, "2026-11", fecha="2026-10-31", comprobante="00020-00071053", emisor="DisByte",
        total_facturado=120979.65, iva=20538.18, percepcion_iva=0, perc_ib_pcia=2445.02, perc_ib_caba=195.60,
        costo_envios=0, otros_impuestos=0,
    )
    propias = listar_facturas_propias(conn, "2026-11")
    terceros = listar_facturas_terceros(conn, "2026-11")
    resumen = calcular_resumen(conn, "2026-11")

    ruta = generar_pdf_rendicion_it_expert("2026-11", propias, terceros, resumen, str(tmp_path))
    texto = fitz.open(ruta)[0].get_text()

    assert "Facturas de Marcelo a Ariel" in texto
    assert "00005-00000534" in texto
    assert "Marcelo Díaz" in texto
    assert "2.900.000,00" in texto
    assert "Facturas por compras varias hechas por Marcelo" in texto
    assert "DisByte" in texto
    assert "20.538,18" in texto
    assert "2.445,02" in texto
    assert "Porcentaje facturas Marcelo (3,5%)" in texto
    assert "Subtotal items anteriores" in texto


def test_generar_pdf_sobrescribe_el_anterior(conn, tmp_path):
    resumen = calcular_resumen(conn, "2026-11")
    ruta1 = generar_pdf_rendicion_it_expert("2026-11", [], [], resumen, str(tmp_path))
    ruta2 = generar_pdf_rendicion_it_expert("2026-11", [], [], resumen, str(tmp_path))
    assert ruta1 == ruta2
    assert len(list(tmp_path.glob("*.pdf"))) == 1
