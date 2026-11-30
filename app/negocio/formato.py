"""Formateo de fechas/horas/montos/períodos compartido por los PDFs y los
mensajes del sistema: fechas cortas "D/M" sin ceros a la izquierda dentro
de texto corrido, fechas largas "DD/MM/AAAA" en tablas, "Xhs"/"X:MMhs"
para horarios, y "$ X.XXX,XX" para montos."""
from __future__ import annotations

import sqlite3
from datetime import date

MESES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def mes_texto(mes: int) -> str:
    return MESES[mes]


def periodo_mm_aaaa(periodo: str) -> str:
    """'2026-07' -> '07/2026'."""
    anio, mes = periodo.split("-")
    return f"{mes}/{anio}"


def fecha_corta(fecha_iso: str) -> str:
    """'2026-07-08' -> '8/7' (sin ceros a la izquierda)."""
    d = date.fromisoformat(fecha_iso)
    return f"{d.day}/{d.month}"


def fecha_larga(fecha_iso: str | None) -> str:
    """'2026-07-08' -> '08/07/2026'."""
    if not fecha_iso:
        return "—"
    d = date.fromisoformat(fecha_iso)
    return d.strftime("%d/%m/%Y")


def hora_fmt(hora: float) -> str:
    """14 -> '14hs'; 14.5 -> '14:30hs'."""
    if hora == int(hora):
        return f"{int(hora)}hs"
    horas = int(hora)
    minutos = round((hora - horas) * 60)
    return f"{horas}:{minutos:02d}hs"


def decimales_configurados(conn: sqlite3.Connection) -> int:
    """`Configuracion.CantidadDecimales` (default 2) — parámetro que el
    usuario puede ajustar desde Configuración general sin tocar código."""
    fila = conn.execute("SELECT CantidadDecimales FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    return int(fila["CantidadDecimales"]) if fila and fila["CantidadDecimales"] is not None else 2


def decimales_total_liquidacion(conn: sqlite3.Connection) -> int:
    """`Configuracion.DecimalesTotalLiquidacion` (default 2) — DISTINTO de
    `decimales_configurados`/`CantidadDecimales`, que solo controla cuántos
    decimales se VEN en los PDFs/textos de todo el sistema sin tocar ningún
    número real. Este, en cambio, decide si el TOTAL de la liquidación se
    fuerza a un peso entero de verdad (`app.negocio.liquidaciones.
    Liquidacion.ajuste_redondeo`, un ítem más que se suma a
    `monto_generado` — no un redondeo de pantalla): en 0, sí; en cualquier
    otro valor (2 por defecto) no se toca nada."""
    fila = conn.execute(
        "SELECT DecimalesTotalLiquidacion FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    return int(fila["DecimalesTotalLiquidacion"]) if fila and fila["DecimalesTotalLiquidacion"] is not None else 2


def formatear_moneda(monto: float, decimales: int = 2) -> str:
    texto = f"{abs(monto):,.{decimales}f}"
    texto = texto.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"-$ {texto}" if monto < 0 else f"$ {texto}"


def formatear_valor(monto: float, decimales: int) -> str:
    """Como `formatear_moneda`, pero sin decimales cuando el valor es
    redondo (sin centavos) — para no mostrar "$ 1.000,00" cuando alcanza
    con "$ 1.000"."""
    return formatear_moneda(monto, 0 if monto == int(monto) else decimales)


def parsear_moneda(texto: str) -> float:
    """Inverso de `formatear_moneda`/`formatear_valor`: convierte lo que
    el operador tipeó a mano en un campo de monto a su valor numérico.

    Bug real reportado por la clienta: "cuando pongo en monto el número
    con el punto con decimales no me lo toma, si con coma" — tanto el
    `QDoubleSpinBox` plano de Cargos especiales (que delega el parseo al
    separador decimal del locale del sistema operativo) como el
    `valueFromText` propio de `_SpinMonto`/`_SpinMoneda` (que asumía
    SIEMPRE "," como decimal y "." como separador de miles) leían un
    monto tipeado con "." como decimal (ej. "150.50") como separador de
    miles, multiplicando el valor por 100 (150.50 -> 15050).

    Acá se acepta "," O "." como decimal sin esa ambigüedad: el
    separador decimal es el ÚLTIMO "," o "." tipeado, siempre que tenga
    1 o 2 dígitos después (un monto no tiene 3 o más decimales) —
    cualquier separador anterior a ese, y cualquier separador único
    seguido de 3 dígitos (ej. "1.234", de miles), se descarta como
    agrupador y no cuenta. Soporta además el signo y el "$"/"-$" que ya
    antepone `formatear_moneda` al volver a editar un valor cargado."""
    texto = texto.strip().replace("$", "").strip()
    if not texto:
        return 0.0
    negativo = texto.startswith("-")
    texto = texto.lstrip("+-").strip()
    if not texto:
        return 0.0

    pos_decimal = max(texto.rfind("."), texto.rfind(","))
    if pos_decimal == -1:
        entero, decimales = texto, ""
    else:
        resto = texto[pos_decimal + 1:]
        if resto.isdigit() and len(resto) <= 2:
            entero, decimales = texto[:pos_decimal], resto
        else:
            entero, decimales = texto, ""

    entero = entero.replace(".", "").replace(",", "")
    if not entero and not decimales:
        return 0.0
    try:
        valor = float(f"{entero or '0'}.{decimales}" if decimales else entero)
    except ValueError:
        return 0.0
    return -valor if negativo else valor
