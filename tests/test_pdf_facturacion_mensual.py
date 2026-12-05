import fitz

from app.negocio.facturacion_mensual import FilaFacturacion
from app.pdf.facturacion_mensual_pdf import generar_pdf_facturacion_mensual, nombre_archivo_facturacion_mensual


def _fila(**kwargs) -> FilaFacturacion:
    base = dict(
        tipo="manual", id=1, fecha="2026-09-10", nombre_completo="Lic. Myrian Castro", cuit="27123456783",
        condicion_fiscal="Monotributo", relacion="Paciente de Celeste",
        titular_cuenta_receptora="Celeste - CA Banco Macro", importe=15000,
        estado="Pendiente", motivo_archivado=None, concepto_a_facturar=None,
    )
    base.update(kwargs)
    return FilaFacturacion(**base)


def test_nombre_archivo_formato_pedido():
    assert nombre_archivo_facturacion_mensual("2026-09") == "2026-09 - Facturación mensual.pdf"


def test_generar_pdf_sin_filas_avisa_y_genera_documento_valido(tmp_path):
    ruta = generar_pdf_facturacion_mensual("2026-09", [], str(tmp_path))
    assert ruta.endswith("2026-09 - Facturación mensual.pdf")
    texto = fitz.open(ruta)[0].get_text()
    assert "Sin registros para este período/filtro." in texto


def test_generar_pdf_incluye_los_datos_de_cada_fila(tmp_path):
    filas = [_fila()]
    ruta = generar_pdf_facturacion_mensual("2026-09", filas, str(tmp_path))
    texto = fitz.open(ruta)[0].get_text()
    assert "Lic. Myrian Castro" in texto
    assert "27123456783" in texto
    assert "Paciente de Celeste" in texto
    assert "Celeste - CA Banco Macro" in texto
    assert "15.000,00" in texto
    assert "Pendiente" in texto


def test_generar_pdf_sobrescribe_el_anterior(tmp_path):
    generar_pdf_facturacion_mensual("2026-09", [_fila(nombre_completo="Primero")], str(tmp_path))
    ruta = generar_pdf_facturacion_mensual("2026-09", [_fila(nombre_completo="Segundo")], str(tmp_path))
    texto = fitz.open(ruta)[0].get_text()
    assert "Primero" not in texto
    assert "Segundo" in texto
