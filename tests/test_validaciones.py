import pytest

from app.negocio.validaciones import (
    es_cuit_valido,
    es_dia_mes_valido,
    es_dni_valido,
    es_email_valido,
    es_fecha_valida,
    es_periodo_valido,
)


@pytest.mark.parametrize("texto", ["2026-09-15", "2000-01-01", "2026-02-28"])
def test_es_fecha_valida_acepta_fechas_reales(texto):
    assert es_fecha_valida(texto) is True


@pytest.mark.parametrize("texto", ["2026-02-30", "31-12-2026", "2026/09/15", "hola", "", "2026-13-01"])
def test_es_fecha_valida_rechaza_formatos_o_fechas_invalidas(texto):
    assert es_fecha_valida(texto) is False


@pytest.mark.parametrize("texto", ["2026-09", "2000-01", "2026-12"])
def test_es_periodo_valido_acepta_periodos_reales(texto):
    assert es_periodo_valido(texto) is True


@pytest.mark.parametrize("texto", ["2026-13", "2026-00", "09-2026", "2026", "hola", ""])
def test_es_periodo_valido_rechaza_formatos_invalidos(texto):
    assert es_periodo_valido(texto) is False


@pytest.mark.parametrize("texto", ["ana@ejemplo.com", "juan.perez@dominio.com.ar"])
def test_es_email_valido_acepta_emails_reales(texto):
    assert es_email_valido(texto) is True


@pytest.mark.parametrize("texto", ["ana@", "@dominio.com", "ana dominio.com", "ana@dominio", ""])
def test_es_email_valido_rechaza_formatos_invalidos(texto):
    assert es_email_valido(texto) is False


@pytest.mark.parametrize("texto", ["12345678", "1234567"])
def test_es_dni_valido_acepta_solo_digitos_en_rango(texto):
    assert es_dni_valido(texto) is True


@pytest.mark.parametrize("texto", ["12.345.678", "abc12345", "123", ""])
def test_es_dni_valido_rechaza_formatos_invalidos(texto):
    assert es_dni_valido(texto) is False


def test_es_cuit_valido_acepta_11_digitos():
    assert es_cuit_valido("20123456789") is True


def test_es_cuit_valido_acepta_con_guiones():
    """Pedido explícito de la clienta: el CUIT se guarda con guiones
    ("XX-XXXXXXXX-X") — `es_cuit_valido` tiene que aceptar el resultado
    YA normalizado con guiones, no solo el texto crudo tipeado."""
    assert es_cuit_valido("20-12345678-9") is True


@pytest.mark.parametrize("texto", ["2012345678", "201234567890", "abc12345678", ""])
def test_es_cuit_valido_rechaza_formatos_invalidos(texto):
    assert es_cuit_valido(texto) is False


@pytest.mark.parametrize("texto", ["13-10", "01-01", "31-12", "29-02"])
def test_es_dia_mes_valido_acepta_dia_mes_sin_anio(texto):
    """"Día del Psicólogo" (13 de octubre, todos los años) — sin año; 29
    de febrero se acepta porque se valida contra un año bisiesto de
    referencia (2024), no contra el año real. DD-MM (pedido explícito de
    la clienta: antes era MM-DD, "al revés" de como se lee el resto del
    sistema)."""
    assert es_dia_mes_valido(texto) is True


@pytest.mark.parametrize("texto", ["10-13", "15-00", "30-02", "20-8", "2026-08-20", "no es una fecha", ""])
def test_es_dia_mes_valido_rechaza_formatos_invalidos(texto):
    assert es_dia_mes_valido(texto) is False
