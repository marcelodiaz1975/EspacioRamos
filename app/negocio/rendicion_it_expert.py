"""Facturación mensual: caso especial "Rendición IT Expert SRL". Pedido
explícito de la clienta (ver CLAUDE.md, "Facturación mensual: nueva
solapa 'Rendición IT Expert SRL'" para la cita completa):

> "Tengo un familiar que tiene una empresa, a la cual le hago facturas y
> también compro cosas a nombre de la empresa de él. Por cada factura
> propia que le genero el me reintegra el 3,5% del total facturado, y de
> las facturas de terceros detalladas el me devuelve el IVA y las
> distintas percepciones y retenciones que se le generan en cada
> factura... De las facturas propias, yo tendría que setear los
> importes que quiero facturar, la cantidad de facturas que quiero hacer
> y los conceptos que quiero incluír en cada uno... Los conceptos que
> sean editables y los montos a facturar también."

Replica el modelo en PDF que adjuntó la clienta (verificado a mano,
aritmética exacta contra sus propios totales impresos): dos tablas
("FACTURAS DE MARCELO A ARIEL" — facturas propias emitidas al
familiar/empresa; "FACTURAS POR COMPRAS VARIAS HECHAS POR MARCELO" —
compras de terceros a nombre de la empresa) + un "RESUMEN GENERAL" de
cinco líneas más un subtotal:

1. Porcentaje facturas Marcelo (el % configurado) × Total facturado de
   la tabla de facturas propias.
2. Total IVA en compras varias en general.
3. Total percepciones de IVA en compras varias en general.
4. Total percepciones de IB Provincia en compras varias en general.
5. Total percepciones de IB CABA en compras varias en general.
Subtotal = suma de las cinco líneas anteriores.

A diferencia de Myrian Castro/Inquilinos, esta solapa NO genera nada en
"Facturas para emitir" — es una herramienta de rendición de cuentas
aparte, con su propio PDF ("Exportar a PDF") y la posibilidad de subir
un comprobante por cada factura de terceros (ver
`app.negocio.archivos_generados.subir_comprobante_tercero_it_expert`).
"Costo envíos"/"Otros impuestos" son columnas del modelo (siempre en
$0,00 en el PDF de referencia) que se guardan por fila pero NO entran
en el "Resumen general" — el modelo adjuntado no las suma ahí, solo en
el total de su propia tabla."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from app.negocio.dias import parsear_periodo, ultimo_dia_mes
from app.repositorio.registro import obtener_repositorio


def obtener_configuracion(conn: sqlite3.Connection) -> sqlite3.Row:
    conn.execute(
        "INSERT OR IGNORE INTO ConfiguracionRendicionITExpert (IdConfiguracionRendicionITExpert) VALUES (1)"
    )
    conn.commit()
    return conn.execute(
        "SELECT * FROM ConfiguracionRendicionITExpert WHERE IdConfiguracionRendicionITExpert = 1"
    ).fetchone()


def opciones_emisor(conn: sqlite3.Connection) -> list[str]:
    """Pedido explícito de la clienta sobre el diálogo de "Facturas
    propias": "que sea una lista desplegable de las personas que
    figuran en la relación 'Miembro de la familia'" — nombres de
    `PersonaFamilia` con esa Relación exacta (catálogo "Familia y
    personas relacionadas")."""
    filas = conn.execute(
        "SELECT Nombre FROM PersonaFamilia WHERE Relacion = 'Miembro de la familia' ORDER BY Nombre"
    ).fetchall()
    return [f["Nombre"] for f in filas]


def opciones_destinatario(conn: sqlite3.Connection) -> list[str]:
    """Pedido explícito de la clienta sobre el diálogo de "Facturas
    propias" ("Destinatario (por defecto IT Expert SRL)"): lista
    desplegable de las empresas/comercios ya cargados (catálogo
    "Empresas y comercios") — "IT Expert SRL" ya está cargada ahí
    (Relación "Empresa vinculada", con su CUIT real), así que no hace
    falta ningún dato nuevo para resolver "el CUIT de la empresa" ni
    "la relación de la empresa con nosotros" pedidos para el traslado a
    "Facturas para emitir" — se resuelven en vivo contra esta misma
    fila (`generar_facturas`), igual criterio que `opciones_emisor`."""
    filas = conn.execute(
        "SELECT Nombre FROM PersonaFamilia WHERE Categoria = 'Empresas y comercios' ORDER BY Nombre"
    ).fetchall()
    return [f["Nombre"] for f in filas]


def datos_persona_familia(conn: sqlite3.Connection, nombre: str | None) -> sqlite3.Row | None:
    """CUIT/CondicionFiscal/Relacion de la `PersonaFamilia` con ese
    Nombre exacto — usada para mostrar en vivo "CUIT emisor"/"CUIT
    destinatario" en el diálogo (de solo lectura, nunca se guardan por
    separado) y para resolverlos de nuevo al generar las facturas."""
    if not nombre:
        return None
    return conn.execute(
        "SELECT CUIT, CondicionFiscal, Relacion FROM PersonaFamilia WHERE Nombre = ?", (nombre,)
    ).fetchone()


# Pedido explícito de la clienta sobre el diálogo de "Facturas propias":
# "que en el cuadro de diálogo me deje elegir en alguno de los tres
# modelos de conceptos prefijados mas uno de texto libre" — los tres
# modelos, con el token "{mm-yyyy}" resuelto contra el período de la
# factura al elegirlos (ver `_PanelRendicionITExpert`/`_DialogoFactura
# PropiaITExpert` en la GUI). Cada tupla es (clave, etiqueta, texto de
# FÁBRICA) — la clave es la que usa `resolver_plantilla` (ronda de
# "Textos del sistema": "Todos los textos prefijados... que el operador
# los pueda editar"; el registro de estas tres claves para esa pantalla
# vive en `app.gui.pantallas.textos_sistema`, no acá, para no crear un
# import circular con `app.negocio.plantillas_texto`).
MODELOS_CONCEPTO_FACTURA_PROPIA = (
    (
        "it_expert_concepto_modelo_1", "Modelo 1: adelanto a cuenta (CABA)",
        "Servicios informáticos prestados por período {mm-yyyy}, adelanto a cuenta liquidación final ( CABA ).",
    ),
    (
        "it_expert_concepto_modelo_2", "Modelo 2: 60 días (CABA)",
        "Servicios informáticos prestados por período {mm-yyyy}, pagadero en efectivo, transferencia o parte y "
        "parte dentro de un plazo de 60 días a partir de la fecha de emisión de la factura ( CABA ).",
    ),
    (
        "it_expert_concepto_modelo_3", "Modelo 3: 60 días (PBA)",
        "Servicios informáticos prestados por período {mm-yyyy}, pagadero en efectivo, transferencia o parte y "
        "parte dentro de un plazo de 60 días a partir de la fecha de emisión de la factura ( PBA ).",
    ),
)


def guardar_configuracion(conn: sqlite3.Connection, **cambios) -> None:
    obtener_configuracion(conn)
    columnas = ", ".join(f"{columna} = ?" for columna in cambios)
    conn.execute(
        f"UPDATE ConfiguracionRendicionITExpert SET {columnas} WHERE IdConfiguracionRendicionITExpert = 1",  # noqa: S608
        tuple(cambios.values()),
    )
    conn.commit()


# ------------------------------------------------------------------- Facturas propias ("FACTURAS DE MARCELO A ARIEL")


def listar_facturas_propias(conn: sqlite3.Connection, periodo: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM FacturaPropiaITExpert WHERE Periodo = ? ORDER BY Fecha, IdFacturaPropiaITExpert",
        (periodo,),
    ).fetchall()


def agregar_factura_propia(
    conn: sqlite3.Connection, periodo: str, *, fecha: str | None, comprobante: str | None,
    emisor: str | None, concepto: str | None, importe: float,
    destinatario: str | None = None, cuenta_receptora: str | None = None,
) -> int:
    cursor = conn.execute(
        "INSERT INTO FacturaPropiaITExpert "
        "(Periodo, Fecha, Comprobante, Emisor, Destinatario, Concepto, Importe, CuentaReceptora) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (periodo, fecha, comprobante, emisor, destinatario, concepto, importe, cuenta_receptora),
    )
    conn.commit()
    return cursor.lastrowid


def editar_factura_propia(
    conn: sqlite3.Connection, id_factura: int, *, fecha: str | None, comprobante: str | None,
    emisor: str | None, concepto: str | None, importe: float,
    destinatario: str | None = None, cuenta_receptora: str | None = None,
) -> None:
    conn.execute(
        "UPDATE FacturaPropiaITExpert SET Fecha = ?, Comprobante = ?, Emisor = ?, Destinatario = ?, "
        "Concepto = ?, Importe = ?, CuentaReceptora = ? WHERE IdFacturaPropiaITExpert = ?",
        (fecha, comprobante, emisor, destinatario, concepto, importe, cuenta_receptora, id_factura),
    )
    conn.commit()


def eliminar_factura_propia(conn: sqlite3.Connection, id_factura: int) -> None:
    conn.execute("DELETE FROM FacturaPropiaITExpert WHERE IdFacturaPropiaITExpert = ?", (id_factura,))
    conn.commit()


def generar_facturas(conn: sqlite3.Connection, periodo: str) -> None:
    """Pedido explícito de la clienta: "Abajo del botón 'Exportar a
    PDF' agregame un botón que diga 'Generar facturas'... Tiene que
    pasar los datos de las facturas detalladas en la tabla 'Facturas
    familiares'... a la solapa 'Facturas para emitir'. En el proceso
    que tenga las precauciones que estoy pidiendo en las solapas de
    'Myrian Castro' e 'Inquilinos', que pase todas las facturas y no
    solo una, si por un bug se pasó algo que quedó mal y luego se
    corrige que ese registro mal generado se pueda revertir."

    Traslada TODAS las facturas de "Facturas familiares" de `periodo` a
    "Facturas para emitir" (`RegistroFacturacionMensual`), idempotente
    por factura (`InstanciaFacturacionITExpert` — a diferencia de Myrian
    Castro/Inquilinos, acá no hace falta rastrear por período: cada fila
    de `FacturaPropiaITExpert` YA pertenece a un único período propio,
    así que un `IdFacturaPropiaITExpert` nunca se reusa entre períodos
    distintos). Esta misma tabla de rastreo, sumada a `_TABLAS_INSTANCIA_
    CASO_ESPECIAL` (`app.negocio.facturacion_mensual`), es lo que permite
    "revertir" un registro mal generado con el botón "Deshacer" de
    "Facturas para emitir" (mismo mecanismo ya usado por Myrian Castro/
    Inquilinos).

    Pedido explícito de la clienta, aclarando esta misma función en una
    ronda posterior: "Al pasar la info a 'Facturas para emitir' que
    pase el nombre de la empresa en lugar del mío, el cuit de la
    empresa en lugar del mío, la relación de la empresa con nosotros,
    y la cuenta receptora vinculada" — conceptualmente, estas facturas
    se emiten A la empresa (`Destinatario`, quien tiene que devolver el
    reintegro), no al familiar que las emite (`Emisor`), así que es la
    identidad del Destinatario la que tiene sentido rastrear en
    "Facturas para emitir" (a quién hay que cobrarle/reclamarle), no la
    del Emisor. Nombre/CUIT/Relación del destinatario se resuelven EN
    VIVO contra su propia `PersonaFamilia` (`datos_persona_familia`) —
    si no matchea a nadie (destinatario a nombre de alguien no cargado
    todavía en esa BD), quedan en blanco sin impedir la generación."""
    repo_registros = obtener_repositorio(conn, "RegistroFacturacionMensual")
    anio, mes = parsear_periodo(periodo)
    fecha_default = ultimo_dia_mes(anio, mes).isoformat()
    for factura in listar_facturas_propias(conn, periodo):
        destinatario = datos_persona_familia(conn, factura["Destinatario"])
        valores = {
            "Fecha": factura["Fecha"] or fecha_default, "NombreCompleto": factura["Destinatario"] or "",
            "CUIT": destinatario["CUIT"] if destinatario else None,
            "CondicionFiscal": destinatario["CondicionFiscal"] if destinatario else None,
            "Relacion": destinatario["Relacion"] if destinatario else None,
            "TitularCuentaReceptora": factura["CuentaReceptora"], "Importe": factura["Importe"],
        }
        existente = conn.execute(
            "SELECT IdRegistroFacturacion FROM InstanciaFacturacionITExpert WHERE IdFacturaPropiaITExpert = ?",
            (factura["IdFacturaPropiaITExpert"],),
        ).fetchone()
        if existente is not None:
            repo_registros.actualizar(existente["IdRegistroFacturacion"], **valores)
            continue
        id_registro = repo_registros.crear(**valores)
        conn.execute(
            "INSERT INTO InstanciaFacturacionITExpert (IdFacturaPropiaITExpert, IdRegistroFacturacion) "
            "VALUES (?, ?)",
            (factura["IdFacturaPropiaITExpert"], id_registro),
        )
    conn.commit()


# ------------------------------------------------------------------- Facturas de terceros ("FACTURAS POR COMPRAS VARIAS HECHAS POR MARCELO")


def listar_facturas_terceros(conn: sqlite3.Connection, periodo: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM FacturaTerceroITExpert WHERE Periodo = ? ORDER BY Fecha, IdFacturaTerceroITExpert",
        (periodo,),
    ).fetchall()


def agregar_factura_tercero(
    conn: sqlite3.Connection, periodo: str, *, fecha: str | None, comprobante: str | None, emisor: str | None,
    detalle: str | None, total_facturado: float, iva: float, percepcion_iva: float, perc_ib_pcia: float,
    perc_ib_caba: float, costo_envios: float, otros_impuestos: float,
) -> int:
    cursor = conn.execute(
        "INSERT INTO FacturaTerceroITExpert "
        "(Periodo, Fecha, Comprobante, Emisor, Detalle, TotalFacturado, IVA, PercepcionIVA, PercIBPcia, "
        "PercIBCABA, CostoEnvios, OtrosImpuestos) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            periodo, fecha, comprobante, emisor, detalle, total_facturado, iva, percepcion_iva, perc_ib_pcia,
            perc_ib_caba, costo_envios, otros_impuestos,
        ),
    )
    conn.commit()
    return cursor.lastrowid


def editar_factura_tercero(
    conn: sqlite3.Connection, id_factura: int, *, fecha: str | None, comprobante: str | None, emisor: str | None,
    detalle: str | None, total_facturado: float, iva: float, percepcion_iva: float, perc_ib_pcia: float,
    perc_ib_caba: float, costo_envios: float, otros_impuestos: float,
) -> None:
    conn.execute(
        "UPDATE FacturaTerceroITExpert SET Fecha = ?, Comprobante = ?, Emisor = ?, Detalle = ?, "
        "TotalFacturado = ?, IVA = ?, PercepcionIVA = ?, PercIBPcia = ?, PercIBCABA = ?, CostoEnvios = ?, "
        "OtrosImpuestos = ? WHERE IdFacturaTerceroITExpert = ?",
        (
            fecha, comprobante, emisor, detalle, total_facturado, iva, percepcion_iva, perc_ib_pcia, perc_ib_caba,
            costo_envios, otros_impuestos, id_factura,
        ),
    )
    conn.commit()


def eliminar_factura_tercero(conn: sqlite3.Connection, id_factura: int) -> None:
    conn.execute("DELETE FROM FacturaTerceroITExpert WHERE IdFacturaTerceroITExpert = ?", (id_factura,))
    conn.commit()


# ------------------------------------------------------------------- Resumen general


@dataclass
class ResumenITExpert:
    total_facturas_propias: float
    porcentaje_reintegro: float
    monto_reintegro_propias: float
    total_iva: float
    total_percepcion_iva: float
    total_perc_ib_pcia: float
    total_perc_ib_caba: float
    subtotal: float
    # Totales propios de la tabla de terceros (no entran en el
    # "Resumen general" del modelo, pero sí en la fila de totales de
    # esa tabla en el PDF).
    total_facturado_terceros: float
    total_costo_envios: float
    total_otros_impuestos: float


def calcular_resumen(conn: sqlite3.Connection, periodo: str) -> ResumenITExpert:
    config = obtener_configuracion(conn)
    propias = listar_facturas_propias(conn, periodo)
    terceros = listar_facturas_terceros(conn, periodo)

    total_facturas_propias = sum(f["Importe"] for f in propias)
    porcentaje_reintegro = config["PorcentajeReintegro"]
    monto_reintegro_propias = total_facturas_propias * porcentaje_reintegro / 100

    total_iva = sum(f["IVA"] for f in terceros)
    total_percepcion_iva = sum(f["PercepcionIVA"] for f in terceros)
    total_perc_ib_pcia = sum(f["PercIBPcia"] for f in terceros)
    total_perc_ib_caba = sum(f["PercIBCABA"] for f in terceros)
    subtotal = monto_reintegro_propias + total_iva + total_percepcion_iva + total_perc_ib_pcia + total_perc_ib_caba

    return ResumenITExpert(
        total_facturas_propias=total_facturas_propias, porcentaje_reintegro=porcentaje_reintegro,
        monto_reintegro_propias=monto_reintegro_propias, total_iva=total_iva,
        total_percepcion_iva=total_percepcion_iva, total_perc_ib_pcia=total_perc_ib_pcia,
        total_perc_ib_caba=total_perc_ib_caba, subtotal=subtotal,
        total_facturado_terceros=sum(f["TotalFacturado"] for f in terceros),
        total_costo_envios=sum(f["CostoEnvios"] for f in terceros),
        total_otros_impuestos=sum(f["OtrosImpuestos"] for f in terceros),
    )
