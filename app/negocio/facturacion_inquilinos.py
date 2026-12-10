"""Facturación mensual: caso especial "Inquilinos". Pedido explícito de
la clienta (ver CLAUDE.md, "Facturación mensual: nueva solapa
'Inquilinos'" para la cita completa):

> "Le tengo que hacer dos facturas por mes a dos inquilinos, uno por
> cada local comercial que tengo cargado en el base. Se pueden agregar
> y sacar locales comerciales, en este caso quiero que los dos que
> estan cargados se los considere para el pedido... El valor de los
> montos que se trasladan la solapa de facturación se definen en esta
> nueva solapa. Los conceptos que sean editables dentro de la misma
> también... A ambas solapas también tengo que setear la cuenta
> receptora para que llegue la info completa a la solapa de
> facturación."

A diferencia de Myrian Castro (un solo profesional fijo, singleton),
acá la clienta pidió un CONJUNTO configurable de locales a facturar —
`ConfiguracionInquilino` guarda una fila por local (InmueblePersonal +
el inquilino vinculado de la BD "Inquilinos" + concepto/importe/cuenta
receptora, todos editables) en vez de una fila única. "Agregar"/"Dar de
baja" (permanente, mismo criterio que `dar_de_baja_concepto` de Control
de pagos — conserva el historial de facturas ya generadas, no vuelve a
considerarse para períodos futuros) resuelven "se pueden agregar y
sacar locales".

El concepto se guarda como PLANTILLA con el token literal "{mm-yyyy}"
(mismo mecanismo ya establecido para `Profesional.ConceptoAFacturar`/
`PersonaFamilia.ConceptoAFacturar` — `texto_concepto_facturar`, acá
reusada tal cual) en vez de ya resuelto, así sigue sirviendo mes a mes
sin que la clienta tenga que reescribirlo — default armado a partir de
Dirección/Localidad del inmueble elegido ("Locación de inmueble de la
calle {dirección}, {localidad}, período {mm-yyyy}", calcado del propio
ejemplo de la clienta), pero queda libre para reescribirlo entero.

"Generar facturas" (`generar_facturas`) crea/actualiza UN
`RegistroFacturacionMensual` por local ACTIVO configurado y período
(rastreado por `InstanciaFacturacionInquilino`, idempotente — un
segundo click para el mismo período actualiza esas filas en vez de
duplicarlas), resolviendo Nombre/CUIT/Condición fiscal/Relación EN VIVO
contra la `PersonaFamilia` vinculada (mismo criterio que una fila
automática de la Facturación mensual general)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from app.negocio.dias import parsear_periodo, ultimo_dia_mes
from app.negocio.facturacion_mensual import texto_concepto_facturar
from app.repositorio.registro import obtener_repositorio

CONCEPTO_PLANTILLA = "Locación de inmueble de la calle {direccion}, {localidad}, período {{mm-yyyy}}"


@dataclass
class ConfiguracionInquilino:
    id_configuracion: int
    id_inmueble: int
    id_persona_familia: int | None
    direccion: str
    localidad: str
    nombre_inquilino: str | None
    concepto_a_facturar: str
    importe: float
    cuenta_receptora: str | None
    activo: bool


def _datos_inmueble(conn: sqlite3.Connection, id_inmueble: int) -> dict:
    fila = conn.execute(
        """
        SELECT i.Direccion, l.Localidad
        FROM InmueblePersonal i
        LEFT JOIN Localidad l ON l.IdLocalidad = i.IdLocalidad
        WHERE i.IdInmueblePersonal = ?
        """,
        (id_inmueble,),
    ).fetchone()
    if fila is None:
        return {"direccion": "", "localidad": ""}
    return {"direccion": fila["Direccion"] or "", "localidad": fila["Localidad"] or ""}


def concepto_default(conn: sqlite3.Connection, id_inmueble: int) -> str:
    """Concepto por defecto al elegir un inmueble en "Agregar local" —
    editable después, nunca se recalcula solo."""
    datos = _datos_inmueble(conn, id_inmueble)
    return CONCEPTO_PLANTILLA.format(direccion=datos["direccion"], localidad=datos["localidad"])


def opciones_inmueble(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    filas = conn.execute("SELECT IdInmueblePersonal, Direccion FROM InmueblePersonal ORDER BY Direccion").fetchall()
    return [(f["IdInmueblePersonal"], f["Direccion"]) for f in filas]


def opciones_inquilino(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    """Solo `PersonaFamilia` de la categoría "Inquilinos" (ver
    CATEGORIAS_POR_RELACION/"Inquilino" — tarea de la BD nueva)."""
    filas = conn.execute(
        "SELECT IdPersonaFamilia, Nombre FROM PersonaFamilia WHERE Categoria = 'Inquilinos' ORDER BY Nombre"
    ).fetchall()
    return [(f["IdPersonaFamilia"], f["Nombre"]) for f in filas]


def _fila_a_configuracion(conn: sqlite3.Connection, fila: sqlite3.Row) -> ConfiguracionInquilino:
    datos_inmueble = _datos_inmueble(conn, fila["IdInmueble"])
    nombre_inquilino = None
    if fila["IdPersonaFamilia"]:
        persona = conn.execute(
            "SELECT Nombre FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (fila["IdPersonaFamilia"],)
        ).fetchone()
        nombre_inquilino = persona["Nombre"] if persona else None
    return ConfiguracionInquilino(
        id_configuracion=fila["IdConfiguracionInquilino"], id_inmueble=fila["IdInmueble"],
        id_persona_familia=fila["IdPersonaFamilia"], direccion=datos_inmueble["direccion"],
        localidad=datos_inmueble["localidad"], nombre_inquilino=nombre_inquilino,
        concepto_a_facturar=fila["ConceptoAFacturar"] or "", importe=fila["Importe"],
        cuenta_receptora=fila["CuentaReceptora"], activo=bool(fila["Activo"]),
    )


def listar_configuraciones(conn: sqlite3.Connection) -> list[ConfiguracionInquilino]:
    """TODAS las configuraciones (activas e inactivas — una dada de baja
    conserva su historial a la vista, mismo criterio que
    `ConceptoControlPago.Activo`), ordenadas por dirección."""
    filas = conn.execute(
        "SELECT ci.*, i.Direccion FROM ConfiguracionInquilino ci "
        "JOIN InmueblePersonal i ON i.IdInmueblePersonal = ci.IdInmueble "
        "ORDER BY i.Direccion"
    ).fetchall()
    return [_fila_a_configuracion(conn, f) for f in filas]


def agregar_configuracion(
    conn: sqlite3.Connection, *, id_inmueble: int, id_persona_familia: int | None,
    concepto_a_facturar: str, importe: float, cuenta_receptora: str | None,
) -> int:
    cursor = conn.execute(
        "INSERT INTO ConfiguracionInquilino "
        "(IdInmueble, IdPersonaFamilia, ConceptoAFacturar, Importe, CuentaReceptora, Activo) "
        "VALUES (?, ?, ?, ?, ?, 1)",
        (id_inmueble, id_persona_familia, concepto_a_facturar, importe, cuenta_receptora),
    )
    conn.commit()
    return cursor.lastrowid


def editar_configuracion(
    conn: sqlite3.Connection, id_configuracion: int, *, id_inmueble: int, id_persona_familia: int | None,
    concepto_a_facturar: str, importe: float, cuenta_receptora: str | None,
) -> None:
    conn.execute(
        "UPDATE ConfiguracionInquilino SET IdInmueble = ?, IdPersonaFamilia = ?, ConceptoAFacturar = ?, "
        "Importe = ?, CuentaReceptora = ? WHERE IdConfiguracionInquilino = ?",
        (id_inmueble, id_persona_familia, concepto_a_facturar, importe, cuenta_receptora, id_configuracion),
    )
    conn.commit()


def dar_de_baja_configuracion(conn: sqlite3.Connection, id_configuracion: int) -> None:
    """Baja DEFINITIVA (mismo criterio que `dar_de_baja_concepto` de
    Control de pagos) — deja de generar facturas nuevas pero conserva
    las ya generadas."""
    conn.execute(
        "UPDATE ConfiguracionInquilino SET Activo = 0 WHERE IdConfiguracionInquilino = ?", (id_configuracion,)
    )
    conn.commit()


def generar_facturas(conn: sqlite3.Connection, periodo: str) -> None:
    """Crea/actualiza un `RegistroFacturacionMensual` por cada local
    ACTIVO configurado, idempotente por período vía
    `InstanciaFacturacionInquilino`. Tira `ValueError` (nombrando el
    local) si algún local activo todavía no tiene un inquilino
    vinculado — no hay nada que facturar sin eso."""
    repo_registros = obtener_repositorio(conn, "RegistroFacturacionMensual")
    anio, mes = parsear_periodo(periodo)
    fecha = ultimo_dia_mes(anio, mes).isoformat()

    for config in listar_configuraciones(conn):
        if not config.activo:
            continue
        if not config.id_persona_familia:
            raise ValueError(f"Falta vincular un inquilino al local «{config.direccion}».")
        persona = conn.execute(
            "SELECT Nombre, CUIT, CondicionFiscal, Relacion FROM PersonaFamilia WHERE IdPersonaFamilia = ?",
            (config.id_persona_familia,),
        ).fetchone()
        valores = {
            "Fecha": fecha, "NombreCompleto": persona["Nombre"], "CUIT": persona["CUIT"],
            "CondicionFiscal": persona["CondicionFiscal"], "Relacion": persona["Relacion"],
            "TitularCuentaReceptora": config.cuenta_receptora,
            "Importe": config.importe,
        }
        existente = conn.execute(
            "SELECT IdRegistroFacturacion FROM InstanciaFacturacionInquilino "
            "WHERE Periodo = ? AND IdConfiguracionInquilino = ?",
            (periodo, config.id_configuracion),
        ).fetchone()
        if existente is not None:
            repo_registros.actualizar(existente["IdRegistroFacturacion"], **valores)
        else:
            id_registro = repo_registros.crear(**valores)
            conn.execute(
                "INSERT INTO InstanciaFacturacionInquilino "
                "(Periodo, IdConfiguracionInquilino, IdRegistroFacturacion) VALUES (?, ?, ?)",
                (periodo, config.id_configuracion, id_registro),
            )
    conn.commit()


def texto_concepto_resuelto(configuracion: ConfiguracionInquilino, periodo: str) -> str:
    """Concepto final, con "{mm-yyyy}" ya sustituido por `periodo` — lo
    que de verdad se guarda en `RegistroFacturacionMensual` no persiste
    este texto (solo el importe/titular, igual que Myrian Castro: el
    concepto nunca viaja por `_concepto_desde_origen_por_cuit`), así que
    esto es solo para previsualizar/copiar desde la pantalla."""
    return texto_concepto_facturar(configuracion.concepto_a_facturar, periodo)


__all__ = [
    "ConfiguracionInquilino",
    "agregar_configuracion",
    "concepto_default",
    "dar_de_baja_configuracion",
    "editar_configuracion",
    "generar_facturas",
    "listar_configuraciones",
    "opciones_inmueble",
    "opciones_inquilino",
    "texto_concepto_resuelto",
]
