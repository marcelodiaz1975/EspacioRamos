"""PDF de "Listado por período" (Facturación mensual, módulo extendido
ME1 — ver `app.negocio.facturacion_mensual`): exporta tal cual lo que se
ve filtrado en la pantalla (período + Titular de cuenta receptora) a un
único documento, pedido explícito de la clienta:

> "en el tercer lugar un botón secundario que diga 'Exportar a PDF', en
> ese caso me genera un PDF para guardar dentro de una carpeta de esa
> sección llamada 'Facturación mensual' en el cual me va a generar un
> archivo con el formato 'yyyy-mm - Facturación mensual' tal cual lo
> tengo filtrado en la lista."

No incluye los botones de acción de la tabla (Facturado/Archivar/
Deshacer/CUIT/Concepto) — son interacción de pantalla, no datos."""
from __future__ import annotations

import os

from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from app.negocio.facturacion_mensual import FilaFacturacion
from app.pdf.estilos import COLOR_NIVEL_1, FUENTE_NEGRITA, construir_sin_saltos, encabezado, estilo_texto

_ALTO_FILA = 0.6 * cm
_COL_FECHA, _COL_NOMBRE, _COL_CUIT, _COL_RELACION = 0, 1, 2, 3
_COL_TITULAR, _COL_IMPORTE, _COL_ESTADO = 4, 5, 6
_ENCABEZADO_COLUMNAS = ["Fecha", "Nombre completo", "CUIT", "Relación", "Titular cuenta receptora", "Importe", "Estado"]
# Anchos relativos de columna (suman 1) — "Nombre completo" es la que más
# varía en longitud, mismo criterio que la pantalla (Stretch).
_ANCHOS_RELATIVOS = (0.11, 0.27, 0.13, 0.15, 0.17, 0.09, 0.08)


def nombre_archivo_facturacion_mensual(periodo: str) -> str:
    """"{yyyy-mm} - Facturación mensual.pdf" — formato pedido
    explícitamente por la clienta, el mismo período que esté filtrado en
    la pantalla al momento de exportar."""
    return f"{periodo} - Facturación mensual.pdf"


def _fila_pdf(fila: FilaFacturacion) -> list[str]:
    importe = f"$ {fila.importe:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if fila.importe else ""
    return [
        fila.fecha or "", fila.nombre_completo, fila.cuit or "", fila.relacion or "",
        fila.titular_cuenta_receptora or "", importe, fila.estado,
    ]


def generar_pdf_facturacion_mensual(periodo: str, filas: list[FilaFacturacion], directorio: str) -> str:
    """Genera el PDF con `filas` (ya filtradas por la pantalla, en el
    mismo orden en que se ven) y devuelve la ruta completa. Sobrescribe
    cualquier archivo ya generado con el mismo nombre (mismo criterio
    que el resto de los documentos únicos del sistema, ej. Propuesta/
    Disponibilidad: cada regeneración pisa la anterior)."""
    altura = (3 * cm + 2 * cm + (len(filas) + 1) * _ALTO_FILA) * 1.2

    def _construir_story(ancho: float) -> list:
        story = [
            encabezado(1, "Facturación mensual", ancho), Spacer(1, 6),
            Paragraph(f"Período: {periodo}", estilo_texto(10, negrita=True)), Spacer(1, 8),
        ]
        if not filas:
            story.append(Paragraph("Sin registros para este período/filtro.", estilo_texto(9)))
            return story
        filas_tabla = [_ENCABEZADO_COLUMNAS] + [_fila_pdf(f) for f in filas]
        anchos = [ancho * p for p in _ANCHOS_RELATIVOS]
        tabla = Table(filas_tabla, colWidths=anchos, repeatRows=1, rowHeights=[_ALTO_FILA] * len(filas_tabla))
        tabla.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, 0), FUENTE_NEGRITA), ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("GRID", (0, 0), (-1, -1), 0.5, "#000000"),
            ("BACKGROUND", (0, 0), (-1, 0), COLOR_NIVEL_1), ("TEXTCOLOR", (0, 0), (-1, 0), "#FFFFFF"),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            # Contenido de celda (sin el encabezado): texto a la
            # izquierda, Importe a la derecha, Fecha/Estado centrados —
            # mismo criterio que el resto de las tablas del sistema
            # (CLAUDE.md, "Encabezados de columna"/"Contenido de celda").
            ("ALIGN", (_COL_FECHA, 1), (_COL_FECHA, -1), "CENTER"),
            ("ALIGN", (_COL_NOMBRE, 1), (_COL_TITULAR, -1), "LEFT"),
            ("ALIGN", (_COL_IMPORTE, 1), (_COL_IMPORTE, -1), "RIGHT"),
            ("ALIGN", (_COL_ESTADO, 1), (_COL_ESTADO, -1), "CENTER"),
        ]))
        story.append(tabla)
        return story

    ruta = os.path.join(directorio, nombre_archivo_facturacion_mensual(periodo))
    construir_sin_saltos(ruta, _construir_story, altura)
    return ruta
