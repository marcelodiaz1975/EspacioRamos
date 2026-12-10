"""PDF de "Rendición IT Expert SRL" (Facturación mensual, caso especial
— ver `app.negocio.rendicion_it_expert`): réplica del modelo en PDF que
adjuntó la clienta, verificado a mano contra sus propios totales
impresos antes de escribir este módulo — dos tablas (facturas propias/
facturas de terceros) con su fila de totales, más un "RESUMEN GENERAL"
de cinco líneas y un subtotal en negrita.

Pedido explícito de la clienta: "Quiero generar algo similar, algo que
me haga la cuenta, que me permita imprimirla en un archivo PDF"."""
from __future__ import annotations

import os
from datetime import date
from typing import Callable

from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from app.negocio.formato import formatear_moneda, mes_texto
from app.negocio.rendicion_it_expert import ResumenITExpert
from app.pdf.estilos import (
    COLOR_NIVEL_1,
    COLOR_NIVEL_2,
    FUENTE_NEGRITA,
    construir_sin_saltos,
    encabezado,
    estilo_texto,
)

_ALTO_FILA = 0.55 * cm
_ENCABEZADO_COLUMNAS = [
    "Fecha", "Comprobante", "Emisor", "Total facturado", "IVA", "Percepción IVA",
    "Perc. IB Pcia", "Perc. IB CABA", "Costo envíos", "Otros impuestos",
]
_ANCHOS_RELATIVOS = (0.08, 0.13, 0.17, 0.12, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1)
_COL_FECHA = 0
_COL_MONTO_DESDE = 3  # Total facturado..Otros impuestos: alineados a la derecha


def nombre_archivo_rendicion_it_expert(periodo: str) -> str:
    """"{yyyy-mm} - Rendición IT Expert SRL.pdf" — mismo formato de
    nombre que el resto de los PDFs de Facturación mensual."""
    return f"{periodo} - Rendición IT Expert SRL.pdf"


def _fecha_sin_ceros(fecha_iso: str | None) -> str:
    """'2026-11-30' -> '30/11/2026', sin ceros a la izquierda en
    día/mes — calcado del formato del modelo adjuntado por la clienta."""
    if not fecha_iso:
        return ""
    d = date.fromisoformat(fecha_iso)
    return f"{d.day}/{d.month}/{d.year}"


def _monto_o_vacio(valor: float | None) -> str:
    """Una celda en blanco en vez de "$ 0,00" para un importe que no
    aplica a esa fila — mismo criterio visual que el modelo (ej. las
    filas de facturas propias no muestran nada en las columnas de
    impuestos)."""
    if not valor:
        return ""
    return formatear_moneda(valor)


def _fila_propia(fila) -> list[str]:
    return [
        _fecha_sin_ceros(fila["Fecha"]), fila["Comprobante"] or "", fila["Emisor"] or "",
        formatear_moneda(fila["Importe"]), "", "", "", "", "", "",
    ]


def _fila_tercero(fila) -> list[str]:
    return [
        _fecha_sin_ceros(fila["Fecha"]), fila["Comprobante"] or "", fila["Emisor"] or "",
        formatear_moneda(fila["TotalFacturado"]), _monto_o_vacio(fila["IVA"]),
        _monto_o_vacio(fila["PercepcionIVA"]), _monto_o_vacio(fila["PercIBPcia"]),
        _monto_o_vacio(fila["PercIBCABA"]), _monto_o_vacio(fila["CostoEnvios"]),
        _monto_o_vacio(fila["OtrosImpuestos"]),
    ]


def _estilo_tabla(cantidad_filas: int) -> TableStyle:
    return TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), FUENTE_NEGRITA), ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("GRID", (0, 0), (-1, -1), 0.5, "#000000"),
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_NIVEL_1), ("TEXTCOLOR", (0, 0), (-1, 0), "#FFFFFF"),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("ALIGN", (_COL_FECHA, 1), (_COL_FECHA, -1), "CENTER"),
        ("ALIGN", (_COL_MONTO_DESDE, 1), (-1, -1), "RIGHT"),
        ("FONTNAME", (0, cantidad_filas - 1), (-1, cantidad_filas - 1), FUENTE_NEGRITA),
        ("BACKGROUND", (0, cantidad_filas - 1), (-1, cantidad_filas - 1), "#DCE6F1"),
    ])


def _tabla(titulo: str, filas_datos: list, fila_f: Callable[[object], list[str]], totales: list[str], ancho: float) -> list:
    filas_tabla = [_ENCABEZADO_COLUMNAS] + [fila_f(f) for f in filas_datos] + [totales]
    anchos = [ancho * p for p in _ANCHOS_RELATIVOS]
    tabla = Table(
        filas_tabla, colWidths=anchos, repeatRows=1,
        rowHeights=[_ALTO_FILA] * len(filas_tabla),
    )
    tabla.setStyle(_estilo_tabla(len(filas_tabla)))
    return [Paragraph(titulo, estilo_texto(10, negrita=True)), Spacer(1, 4), tabla, Spacer(1, 10)]


def _fila_resumen(etiqueta: str, monto: float, *, negrita: bool = False) -> list:
    estilo_izq = estilo_texto(9, negrita=negrita)
    estilo_der = estilo_texto(9, negrita=negrita)
    return [Paragraph(etiqueta, estilo_izq), Paragraph(formatear_moneda(monto), estilo_der)]


def generar_pdf_rendicion_it_expert(
    periodo: str, facturas_propias: list, facturas_terceros: list, resumen: ResumenITExpert, directorio: str,
) -> str:
    """Genera el PDF con las filas y el resumen YA calculados (la
    pantalla los pasa tal cual los tiene en pantalla en ese momento) y
    devuelve la ruta completa. Sobrescribe cualquier archivo ya
    generado con el mismo nombre, mismo criterio que el resto de los
    documentos únicos del sistema."""
    anio, mes = (int(p) for p in periodo.split("-"))
    titulo = f"RESUMEN {mes_texto(mes).upper()} {anio}"
    cantidad_filas = (len(facturas_propias) + 2) + (len(facturas_terceros) + 2) + 8
    altura = (3 * cm + cantidad_filas * _ALTO_FILA) * 1.3

    def _construir_story(ancho: float) -> list:
        story = [encabezado(1, titulo, ancho), Spacer(1, 10)]

        totales_propias = [
            "", "", "Total", formatear_moneda(resumen.total_facturas_propias), "", "", "", "", "", "",
        ]
        story += _tabla("Facturas de Marcelo a Ariel", facturas_propias, _fila_propia, totales_propias, ancho)

        totales_terceros = [
            "", "", "Total", formatear_moneda(resumen.total_facturado_terceros), formatear_moneda(resumen.total_iva),
            formatear_moneda(resumen.total_percepcion_iva), formatear_moneda(resumen.total_perc_ib_pcia),
            formatear_moneda(resumen.total_perc_ib_caba), formatear_moneda(resumen.total_costo_envios),
            formatear_moneda(resumen.total_otros_impuestos),
        ]
        story += _tabla(
            "Facturas por compras varias hechas por Marcelo", facturas_terceros, _fila_tercero,
            totales_terceros, ancho,
        )

        story.append(encabezado(2, "RESUMEN GENERAL", ancho))
        story.append(Spacer(1, 6))
        porcentaje_texto = f"{resumen.porcentaje_reintegro:g}".replace(".", ",")
        filas_resumen = [
            _fila_resumen(f"Porcentaje facturas Marcelo ({porcentaje_texto}%)", resumen.monto_reintegro_propias),
            _fila_resumen("Total IVA en compras varias en general", resumen.total_iva),
            _fila_resumen("Total percepciones de IVA en compras varias en general", resumen.total_percepcion_iva),
            _fila_resumen("Total percepciones de IB Provincia en compras varias en general",
                          resumen.total_perc_ib_pcia),
            _fila_resumen("Total percepciones de IB CABA en compras varias en general", resumen.total_perc_ib_caba),
            _fila_resumen("Subtotal items anteriores", resumen.subtotal, negrita=True),
        ]
        tabla_resumen = Table(filas_resumen, colWidths=[ancho * 0.75, ancho * 0.25])
        tabla_resumen.setStyle(TableStyle([
            ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEBELOW", (0, 0), (-1, -2), 0.3, "#CCCCCC"),
            ("LINEABOVE", (0, -1), (-1, -1), 1, "#000000"),
            ("BACKGROUND", (0, -1), (-1, -1), COLOR_NIVEL_2), ("TEXTCOLOR", (0, -1), (-1, -1), "#FFFFFF"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(tabla_resumen)
        return story

    ruta = os.path.join(directorio, nombre_archivo_rendicion_it_expert(periodo))
    construir_sin_saltos(ruta, _construir_story, altura, apaisado=True)
    return ruta
