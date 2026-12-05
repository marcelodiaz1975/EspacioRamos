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
solapa."""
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
