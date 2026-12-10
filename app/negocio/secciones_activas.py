"""Secciones activas (pedido explícito de la clienta, solapa nueva en
"Configuración general" de "Parámetros del sistema"):

> "Agregar una solapa mas que diga 'Secciones activas', en la misma que
> estén enumeradas las secciones del sistema con un check en cada una
> por defecto activado. Si lo desactivo en alguna sección ese sección
> no se muestra mas en el sistema."

Un check por cada `Seccion` real del menú (`gui_main.construir_
secciones`), activado por defecto — desactivarlo oculta esa Seccion de
`VentanaPrincipal` por completo (ni aparece en el menú lateral, ni la
alcanza ningún atajo F1-F12, ni el Manual del usuario/la ayuda
contextual, ver `gui_main.construir_secciones`).

Clave `(NombreSeccion, Categoria)`, no `NombreSeccion` solo (a
diferencia de `PermisoPantalla`, que sí colisiona en esto — ver su
docstring en `schema.sql`): desde la reestructuración de formularios
hay nombres repetidos entre categorías ("Vista rápida y
configuración"/"Base de datos", una Seccion por categoría) que tienen
que poder activarse/desactivarse de forma independiente.

"Configuración general" (la Seccion que aloja este mismo check) nunca
se puede desactivar desde acá — ver `NOMBRE_SECCION_PROTEGIDA`,
decisión propia (no pedida explícitamente) para que nadie se quede sin
forma de volver a activar una Seccion que desactivó por error: sin
"Configuración general" visible, no habría cómo volver a esta misma
solapa.

Segunda vuelta, pedido explícito de la clienta: "Aparte del formulario
me gustaría tener el control de solapas por solapas para habilitar y
deshabilitar, se se puede que al pinchar en el nombre del formulario
que despligue todas las solapas que hay en el formulario y que con un
check que tiene cada una poder realizar esa acción." — `SolapaActiva`
(mismo criterio de clave que `SeccionActiva`, más `NombreSolapa`) suma
un check por SOLAPA dentro de cada Seccion compuesta (`QTabWidget`
propio). A diferencia de las Secciones (nombres conocidos de antemano
desde `gui_main.construir_secciones`, sin construir ninguna pantalla),
los nombres de solapa solo se conocen construyendo la pantalla real de
esa Seccion — por eso `asegurar_solapas_activas` no corre al arrancar
como su par de Secciones, sino recién al desplegar esa fila en la GUI
(`_PanelSeccionesActivas`, construcción perezosa de una instancia
descartable solo para leer `QTabWidget.tabText(i)`). La ocultación real
de una solapa inactiva (`VentanaPrincipal.__init__`, mismo momento en
que ya se oculta una Seccion entera) le saca la pestaña al `QTabWidget`
real con `removeTab` — mismo alcance que una Seccion oculta: no la
alcanza ningún atajo F-key que apunte a esa solapa (`ir_a_solapa` ya
fallaba en silencio si no encuentra el texto pedido, sin romper).
`NOMBRE_SOLAPA_PROTEGIDA` protege, dentro de "Configuración general",
a la solapa "Secciones activas" en sí misma — mismo motivo que
`NOMBRE_SECCION_PROTEGIDA`."""
from __future__ import annotations

import sqlite3

NOMBRE_SECCION_PROTEGIDA = "Configuración general"


def asegurar_secciones_activas(conn: sqlite3.Connection, secciones: list[tuple[str, str]]) -> None:
    """Le crea una fila (Activa=1) a toda Seccion de `secciones`
    (tuplas `(nombre, categoria)`) que todavía no tenga una — se llama
    al arrancar la GUI con las Secciones reales de `gui_main.
    construir_secciones()`, mismo criterio que `app.negocio.seguridad.
    asegurar_permisos_pantalla` pero sin deduplicar por nombre solo
    (acá la categoría también es parte de la identidad)."""
    filas = sorted(set(secciones))
    conn.executemany(
        "INSERT OR IGNORE INTO SeccionActiva (NombreSeccion, Categoria, Activa) VALUES (?, ?, 1)",
        filas,
    )
    conn.commit()


def secciones_inactivas(conn: sqlite3.Connection) -> set[tuple[str, str]]:
    """`(nombre, categoria)` de toda Seccion marcada inactiva — usado
    para filtrar el menú real (`gui_main.construir_secciones`)."""
    filas = conn.execute("SELECT NombreSeccion, Categoria FROM SeccionActiva WHERE Activa = 0").fetchall()
    return {(f["NombreSeccion"], f["Categoria"]) for f in filas}


def establecer_seccion_activa(conn: sqlite3.Connection, nombre: str, categoria: str, activa: bool) -> None:
    """Pisa el check de una Seccion puntual — actúa directo sobre la
    base apenas se toca el checkbox, sin pasar por "Guardar" (mismo
    criterio que Contraseña maestra/Sonidos de alerta: cada click ya es
    una acción completa en sí misma)."""
    conn.execute(
        "UPDATE SeccionActiva SET Activa = ? WHERE NombreSeccion = ? AND Categoria = ?",
        (1 if activa else 0, nombre, categoria),
    )
    conn.commit()


# ---------------------------------------------------------------------------------------------------------- solapas

NOMBRE_SOLAPA_PROTEGIDA = "Secciones activas"


def asegurar_solapas_activas(conn: sqlite3.Connection, nombre: str, categoria: str, solapas: list[str]) -> None:
    """Le crea una fila (Activa=1) a toda solapa de `solapas` que
    todavía no tenga una, para esta Seccion puntual — a diferencia de
    `asegurar_secciones_activas` (todas las Secciones se conocen de
    antemano), acá hace falta CONSTRUIR la pantalla de esta Seccion para
    enumerar sus solapas reales (`QTabWidget.tabText`), así que esto se
    llama recién al desplegar esa fila en la GUI, no al arrancar."""
    filas = [(nombre, categoria, solapa) for solapa in dict.fromkeys(solapas)]
    conn.executemany(
        "INSERT OR IGNORE INTO SolapaActiva (NombreSeccion, Categoria, NombreSolapa, Activa) VALUES (?, ?, ?, 1)",
        filas,
    )
    conn.commit()


def solapas_inactivas(conn: sqlite3.Connection, nombre: str, categoria: str) -> set[str]:
    """Nombres de solapa marcados inactivos para esta Seccion — usado
    para ocultar esas pestañas al construir la pantalla real
    (`VentanaPrincipal.__init__`)."""
    filas = conn.execute(
        "SELECT NombreSolapa FROM SolapaActiva WHERE NombreSeccion = ? AND Categoria = ? AND Activa = 0",
        (nombre, categoria),
    ).fetchall()
    return {f["NombreSolapa"] for f in filas}


def estado_solapas(conn: sqlite3.Connection, nombre: str, categoria: str) -> dict[str, bool]:
    """`{NombreSolapa: activa}` de toda solapa YA registrada para esta
    Seccion — usado por la GUI para precargar los checks al desplegar
    una fila (si una solapa todavía no tiene fila, `asegurar_solapas_
    activas` ya la creó activa, así que no hace falta un default acá)."""
    filas = conn.execute(
        "SELECT NombreSolapa, Activa FROM SolapaActiva WHERE NombreSeccion = ? AND Categoria = ?",
        (nombre, categoria),
    ).fetchall()
    return {f["NombreSolapa"]: bool(f["Activa"]) for f in filas}


def establecer_solapa_activa(
    conn: sqlite3.Connection, nombre: str, categoria: str, solapa: str, activa: bool,
) -> None:
    """Pisa el check de una solapa puntual — mismo criterio que
    `establecer_seccion_activa` (actúa directo, sin "Guardar")."""
    conn.execute(
        "UPDATE SolapaActiva SET Activa = ? WHERE NombreSeccion = ? AND Categoria = ? AND NombreSolapa = ?",
        (1 if activa else 0, nombre, categoria, solapa),
    )
    conn.commit()
