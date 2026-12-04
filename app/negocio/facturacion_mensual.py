"""Módulo extendido ME1 — "Facturación mensual" (dentro de "Módulo
personal y familiar", debajo de "Control de pagos"): organiza lo que la
clienta tiene que facturar (a su nombre o al de un integrante de su
familia) por las transferencias recibidas en sus cuentas bancarias y las
de su familia. Pedido explícito de la clienta — ver CLAUDE.md
("Facturación mensual") para la cita completa.

Dos niveles, mismo criterio "a mano" vs. "automático por período" que ya
separa `ConceptoControlPago`/`InstanciaControlPago` en Control de pagos:

- `RegistroFacturacionMensual`: una transferencia ya identificada,
  cargada a mano desde "Ingreso de datos" — Fecha/NombreCompleto/CUIT/
  Relacion/TitularCuentaReceptora/Importe en texto plano (el buscador por
  CUIT/nombre contra Profesional/PersonaFamilia solo PRECARGA estos
  campos al elegir uno existente; el registro queda independiente de ahí
  en más, no hay ninguna FK de vuelta).
- `InstanciaFacturacionMensual`: generada sola, por período, para cada
  Profesional/PersonaFamilia con `IncluirListadoFacturacion` tildado
  (`generar_instancias_facturacion`) — sin Fecha/Importe/Titular propios
  (no es una transferencia, es un recordatorio recurrente de que hay que
  facturarle a esa persona ese período): Nombre/CUIT/Concepto se
  resuelven siempre EN VIVO contra el Profesional/PersonaFamilia de
  origen (`OrigenTipo`/`IdOrigen`), mismo criterio que `texto_afectacion`
  en Control de pagos.

"Listado por período" (`listar_facturacion`) combina los dos en una
sola lista de `FilaFacturacion`, con un `tipo`/`id` que identifica a cuál
de las dos tablas pertenece cada fila — los tres botones de acción
(Facturado/Archivar/Deshacer) despachan por ese `tipo` (ver `facturar`/
`archivar`/`deshacer` acá abajo), para que la pantalla no tenga que saber
de qué tabla viene cada fila."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from app.negocio.dias import periodo_actual, periodo_anterior
from app.repositorio.registro import obtener_repositorio

ESTADOS_FACTURACION = ("Pendiente", "Facturado", "Archivado")

# (nombre de tabla, nombre de columna Id) por tipo de origen de una
# InstanciaFacturacionMensual — mismo criterio que `_CAMPO_DB_POR_TIPO`
# de Control de pagos para resolver en vivo contra la tabla real.
_TABLA_POR_ORIGEN = {"Profesional": ("Profesional", "IdProfesional"), "PersonaFamilia": ("PersonaFamilia", "IdPersonaFamilia")}


def texto_concepto_facturar(plantilla: str | None, periodo: str) -> str:
    """Sustituye la variable "{mm-yyyy}" (pedido explícito de la clienta,
    ej. "Servicios profesionales período {mm-yyyy}") por el período en
    formato mes-año a partir del "yyyy-mm" interno — cualquier otro
    "{token}" desconocido queda tal cual, mismo criterio no estricto que
    `sustituir_variables` de Mensajes predefinidos."""
    if not plantilla:
        return ""
    anio, mes = periodo.split("-")
    return plantilla.replace("{mm-yyyy}", f"{mes}-{anio}")


def nombre_profesional_facturacion(fila: sqlite3.Row) -> str:
    """Bug real reportado por la clienta: tanto la búsqueda de "Ingreso de
    datos" como una fila automática de "Listado por período" mostraban
    `Profesional.NombreCompleto` tal cual — un campo de texto libre que la
    clienta llena a mano en la ficha y que puede quedar incompleto (ej.
    "Myrian" para R54, en vez de "Lic. Myrian Castro"). El resto del
    sistema (selectores de profesional, `_texto_profesional` en
    `reservas.py`) nunca usa ese campo para mostrar un nombre — siempre
    arma "{Tratamiento} {NombrePila} {Apellido}". Esta función aplica el
    mismo criterio acá, cayendo a `NombreCompleto` solo si los tres campos
    estructurados están vacíos (ficha todavía incompleta)."""
    partes = [p for p in (fila["Tratamiento"], fila["NombrePila"], fila["Apellido"]) if p]
    return " ".join(partes) if partes else (fila["NombreCompleto"] or "")


def cuit_sin_guiones(cuit: str | None) -> str:
    """El botón "CUIT" copia el valor al portapapeles sin guiones —
    `normalizar_cuit` (sección 3.4) ya lo guarda así en la base, esto es
    solo una defensa por si de cualquier forma llegara con guiones."""
    return (cuit or "").replace("-", "").replace(" ", "")


def _periodo_efectivo(conn: sqlite3.Connection, periodo_a_listar: str | None) -> str | None:
    """A qué período pertenece, HOY, un origen con ese `PeriodoAListar` —
    relativo al período actual real (`periodo_actual`), no al período que
    esté mirando la pantalla en este momento (ver el docstring del
    módulo: "Período a listar" es una propiedad del origen, no del
    filtro). `None` (sin check tildado, o valor fuera de catálogo) no
    pertenece a ningún período."""
    if periodo_a_listar == "Actual":
        return periodo_actual(conn)
    if periodo_a_listar == "Anterior":
        return periodo_anterior(periodo_actual(conn))
    return None


def generar_instancias_facturacion(conn: sqlite3.Connection, periodo: str) -> int:
    """Genera una `InstanciaFacturacionMensual` para cada Profesional/
    PersonaFamilia con `IncluirListadoFacturacion` tildado cuyo período
    efectivo (`_periodo_efectivo`, según su propio `PeriodoAListar`) sea
    este `periodo` — se puede llamar las veces que haga falta (ej. cada
    vez que se entra a la solapa "Listado por período"), es naturalmente
    idempotente (`UNIQUE (OrigenTipo, IdOrigen, Periodo)`, ver
    schema.sql). Devuelve la cantidad de instancias nuevas creadas."""
    creadas = 0
    repo_instancia = obtener_repositorio(conn, "InstanciaFacturacionMensual")
    for origen_tipo, (tabla, columna_id) in _TABLA_POR_ORIGEN.items():
        filas = conn.execute(
            f"SELECT {columna_id} AS IdOrigen, PeriodoAListar FROM {tabla} WHERE IncluirListadoFacturacion = 1"  # noqa: S608 (tabla/columna fijas, no input de usuario)
        ).fetchall()
        for fila in filas:
            if _periodo_efectivo(conn, fila["PeriodoAListar"]) != periodo:
                continue
            ya_existe = conn.execute(
                "SELECT 1 FROM InstanciaFacturacionMensual WHERE OrigenTipo = ? AND IdOrigen = ? AND Periodo = ?",
                (origen_tipo, fila["IdOrigen"], periodo),
            ).fetchone()
            if ya_existe:
                continue
            repo_instancia.crear(
                OrigenTipo=origen_tipo, IdOrigen=fila["IdOrigen"], Periodo=periodo, Estado="Pendiente",
            )
            creadas += 1
    return creadas


@dataclass
class FilaFacturacion:
    """Una fila de "Listado por período" — `tipo`/`id` identifican a cuál
    de las dos tablas pertenece (ver `facturar`/`archivar`/`deshacer`).
    `fecha`/`importe`/`titular_cuenta_receptora` quedan en `None` para
    una fila "auto" (no es una transferencia, ver el docstring del
    módulo); `concepto_a_facturar` queda en `None` para una fila
    "manual" (no tiene ese campo propio)."""

    tipo: str  # "manual" | "auto"
    id: int
    fecha: str | None
    nombre_completo: str
    cuit: str | None
    relacion: str | None
    titular_cuenta_receptora: str | None
    importe: float | None
    estado: str
    motivo_archivado: str | None
    concepto_a_facturar: str | None


def _fila_desde_registro(registro: sqlite3.Row) -> FilaFacturacion:
    return FilaFacturacion(
        tipo="manual", id=registro["IdRegistroFacturacion"], fecha=registro["Fecha"],
        nombre_completo=registro["NombreCompleto"], cuit=registro["CUIT"], relacion=registro["Relacion"],
        titular_cuenta_receptora=registro["TitularCuentaReceptora"], importe=registro["Importe"],
        estado=registro["Estado"], motivo_archivado=registro["MotivoArchivado"], concepto_a_facturar=None,
    )


def _fila_desde_instancia(conn: sqlite3.Connection, instancia: sqlite3.Row) -> FilaFacturacion | None:
    tabla, columna_id = _TABLA_POR_ORIGEN[instancia["OrigenTipo"]]
    origen = conn.execute(f"SELECT * FROM {tabla} WHERE {columna_id} = ?", (instancia["IdOrigen"],)).fetchone()  # noqa: S608
    if origen is None:
        return None
    relacion = "Profesional del espacio" if instancia["OrigenTipo"] == "Profesional" else origen["Relacion"]
    concepto = texto_concepto_facturar(origen["ConceptoAFacturar"], instancia["Periodo"])
    nombre = nombre_profesional_facturacion(origen) if instancia["OrigenTipo"] == "Profesional" else origen["Nombre"]
    return FilaFacturacion(
        tipo="auto", id=instancia["IdInstanciaFacturacion"], fecha=None,
        nombre_completo=nombre or "?", cuit=origen["CUIT"], relacion=relacion,
        titular_cuenta_receptora=None, importe=None,
        estado=instancia["Estado"], motivo_archivado=instancia["MotivoArchivado"], concepto_a_facturar=concepto,
    )


def listar_facturacion(
    conn: sqlite3.Connection, periodo: str, titular_cuenta_receptora: object | None = None,
) -> list[FilaFacturacion]:
    """Todo lo de "Listado por período" para este `periodo` — la carga
    manual de "Ingreso de datos" (filtrada por `Fecha`, "yyyy-mm") más las
    instancias automáticas ya generadas (`generar_instancias_
    facturacion`, se asume ya corrida antes de llamar a esto — mismo
    criterio que Control de pagos). `titular_cuenta_receptora` filtra
    solo las filas manuales por ese valor exacto (las automáticas no
    tienen titular propio, ver `FilaFacturacion` — quedan afuera de un
    filtro puntual, pero se ven con el sentinel de "Todos", `None`)."""
    filas: list[FilaFacturacion] = []
    for registro in obtener_repositorio(conn, "RegistroFacturacionMensual").listar():
        if registro["Fecha"][:7] != periodo:
            continue
        if titular_cuenta_receptora is not None and registro["TitularCuentaReceptora"] != titular_cuenta_receptora:
            continue
        filas.append(_fila_desde_registro(registro))
    if titular_cuenta_receptora is None:
        for instancia in obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo):
            fila = _fila_desde_instancia(conn, instancia)
            if fila is not None:
                filas.append(fila)
    return filas


def _repositorio(conn: sqlite3.Connection, tipo: str):
    tabla = "RegistroFacturacionMensual" if tipo == "manual" else "InstanciaFacturacionMensual"
    return obtener_repositorio(conn, tabla)


def facturar(conn: sqlite3.Connection, tipo: str, id_fila: int) -> None:
    """Pedido explícito de la clienta: el botón "Facturado" — "ahí lo
    baja de color verde a color gris"."""
    _repositorio(conn, tipo).actualizar(id_fila, Estado="Facturado")


def archivar(conn: sqlite3.Connection, tipo: str, id_fila: int, motivo: str | None) -> None:
    """Pedido explícito de la clienta: el botón "Archivar" — "me lo baja
    pero dejando alguna constancia de estado en que ese registro por
    algo no se facturó" (a diferencia de "Archivar" en Control de pagos,
    que no pide ningún motivo)."""
    _repositorio(conn, tipo).actualizar(id_fila, Estado="Archivado", MotivoArchivado=motivo)


def deshacer(conn: sqlite3.Connection, tipo: str, id_fila: int) -> None:
    """Pedido explícito de la clienta: la flecha de deshacer — "eso lo
    devuelve a verde por si tuve un error al bajarlo de la lista"."""
    _repositorio(conn, tipo).actualizar(id_fila, Estado="Pendiente", MotivoArchivado=None)
