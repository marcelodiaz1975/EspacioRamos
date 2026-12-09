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

# Pedido explícito de la clienta: "Los conceptos a facturar en todos
# los profesionales del sistema, los que ya están y los que se van a
# agregar, tienen que tener el siguiente texto: 'Servicios período
# {mm-yyyy}'" (+ "Para los pacientes de Celeste 'Servicios período
# {mm-yyyy}'", mismo texto) — también el DEFAULT de esquema de
# `Profesional.ConceptoAFacturar`/`PersonaFamilia.ConceptoAFacturar`
# (`app/db/schema.sql`) y lo que usa la migración que sincroniza a los
# ya cargados (`app/db/migraciones.py::_fijar_concepto_a_facturar_
# default_para_todos`) — una sola constante para no repetir el literal
# en los tres lugares.
CONCEPTO_A_FACTURAR_DEFAULT = "Servicios período {mm-yyyy}"

# Pedido explícito de la clienta, ronda posterior: "Catálogo 'Pacientes
# de Celeste' — En el concepto prefijado que quede 'Servicios
# profesionales período {mm-yyyy}'" — default propio de esa categoría
# en vez del general (`CONCEPTO_A_FACTURAR_DEFAULT`), usado por el
# pre-llenado del diálogo de catálogo (`app/gui/pantallas/catalogos.py`),
# por "Agregar a la base"/"Editar de la base" (`_DialogoPersonaRapida`,
# solo al crear) y por la migración que lo sincroniza a lo ya cargado
# (`_fijar_concepto_pacientes_de_celeste`, `app/db/migraciones.py`) — ver
# `concepto_default_desde_categoria` acá abajo.
CONCEPTO_A_FACTURAR_PACIENTES_DE_CELESTE = "Servicios profesionales período {mm-yyyy}"

# (nombre de tabla, nombre de columna Id) por tipo de origen de una
# InstanciaFacturacionMensual — mismo criterio que `_CAMPO_DB_POR_TIPO`
# de Control de pagos para resolver en vivo contra la tabla real.
_TABLA_POR_ORIGEN = {"Profesional": ("Profesional", "IdProfesional"), "PersonaFamilia": ("PersonaFamilia", "IdPersonaFamilia")}

# Qué `Categoria` de `PersonaFamilia` corresponde a cada `Relacion` — ver
# `categoria_desde_relacion` acá abajo. Espejo de los `relaciones=(...)`
# que cada catálogo restringido pasa a `_pantalla_persona_familia`
# (`app/gui/pantallas/catalogos.py`): la Relación ahí es justamente lo
# que determina en qué catálogo tiene que aparecer una PersonaFamilia.
# Público (no `_`) — lo usa también `app/db/migraciones.py`
# (`_clasificar_categoria_persona_familia`), mismo criterio ya
# establecido de esa función importando helpers de `app.negocio.*`.
CATEGORIAS_POR_RELACION = {
    "Paciente de Celeste": "Pacientes de Celeste",
    "Empresa vinculada": "Empresas y comercios",
    "Comercio vinculado": "Empresas y comercios",
    "Obra social vinculada a Celeste": "Obras sociales y prepagas",
    "Prepaga vinculada a Celeste": "Obras sociales y prepagas",
    # Pedido explícito de la clienta (Base de datos, nueva solapa
    # "Inquilinos"): "La relación que se tiene que agregar es
    # 'Inquilino', y para cargar a esa BD sería la única opción válida
    # disponible."
    "Inquilino": "Inquilinos",
}


def categoria_desde_relacion(relacion: str | None) -> str:
    """Bug real reportado por la clienta: "Agregar a la base"/"Editar de
    la base" (`_DialogoPersonaRapida`, `app/gui/pantallas/facturacion_
    mensual.py`) nunca seteaba `Categoria` en la `PersonaFamilia` nueva
    (o editada) — quedaba siempre en el default de esquema "Personas de
    la familia" sin importar qué Relación se haya elegido ahí (ej.
    "Paciente de Celeste"), así que un paciente de Celeste cargado desde
    "Transferencias recibidas" terminaba en el catálogo equivocado.
    Deriva la `Categoria` correcta a partir de la `Relacion` elegida —
    cualquier Relación no listada en `CATEGORIAS_POR_RELACION` (ej.
    "Miembro de la familia", o directamente vacía) cae al default
    "Personas de la familia", que es justamente lo correcto para ese
    caso."""
    return CATEGORIAS_POR_RELACION.get(relacion or "", "Personas de la familia")


def concepto_default_desde_categoria(categoria: str) -> str:
    """Qué texto de "Concepto a facturar" le corresponde por default a una
    `PersonaFamilia` recién creada, según su `Categoria` (ver
    `categoria_desde_relacion` acá arriba) — "Pacientes de Celeste" tiene
    el suyo propio (pedido explícito de la clienta); cualquier otra
    categoría cae al general (`CONCEPTO_A_FACTURAR_DEFAULT`, el mismo que
    ya rige para `Profesional` y para el resto de los catálogos de
    `PersonaFamilia`)."""
    if categoria == "Pacientes de Celeste":
        return CONCEPTO_A_FACTURAR_PACIENTES_DE_CELESTE
    return CONCEPTO_A_FACTURAR_DEFAULT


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


def clave_orden_facturacion(fecha: str | None, titular: str | None, cuit: str | None) -> tuple:
    """Orden pedido por la clienta para las tablas de "Ingreso de
    datos"/"Listado por período": Fecha más reciente arriba, después
    Titular cuenta receptora, después CUIT (los dos últimos
    ascendente). Una fila sin Fecha (ej. una `InstanciaFacturacionMensual`
    automática, que no tiene Fecha propia) queda al final — no hay
    ninguna fecha real con la que "empatar"."""
    if fecha:
        anio, mes, dia = fecha.split("-")
        clave_fecha = -(int(anio) * 10000 + int(mes) * 100 + int(dia))
    else:
        clave_fecha = 1
    return (clave_fecha, titular or "", cuit or "")


def acumula_relacion_facturacion(conn: sqlite3.Connection, relacion: str | None) -> bool:
    """Pedido explícito de la clienta: "en general necesito que se
    acumule, pero tengo un par de excepciones a las que prefiero que
    no, por eso quería ver si se puede setear ese diferenciación de
    alguna manera" — la excepción se marca por Relación, reusando el
    "Campo libre 1" que el catálogo genérico "Listas editables del
    sistema" ya expone sobre cada valor de "RelacionFacturacionMensual"
    (sin agregar ninguna columna ni pantalla nueva). Con el texto "No
    acumular" ahí (sin importar mayúsculas/espacios) esa Relación queda
    afuera del acumulado; cualquier otro valor — vacío incluido, que es
    el default de cualquier Relación ya cargada antes de esta ronda —
    acumula, que es el comportamiento pedido como regla general."""
    if not relacion:
        return True
    fila = conn.execute(
        "SELECT CampoLibre1 FROM ListasEditables WHERE TipoLista = 'RelacionFacturacionMensual' AND Valor = ?",
        (relacion,),
    ).fetchone()
    if fila is None:
        return True
    return (fila["CampoLibre1"] or "").strip().lower() != "no acumular"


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
    """Una fila de "Facturas para emitir" (antes "Listado por período")
    — `tipo`/`id` identifican a cuál de las dos tablas pertenece (ver
    `facturar`/`archivar`/`deshacer`). `fecha`/`importe`/`titular_
    cuenta_receptora` quedan en `None` para una fila "auto" (no es una
    transferencia, ver el docstring del módulo). `id` es una
    `list[int]` en vez de un `int` solo para una fila "manual" que
    acumuló varios movimientos del mismo CUIT/Estado (`_acumular_
    manuales`) — los tres botones de acción despachan sobre todos los
    ids de la lista a la vez. `origen_tipo` queda en `None` para una
    fila "manual" (no tiene origen propio); para una "auto" es
    "Profesional"/"PersonaFamilia" — `campos_editables_facturacion` lo
    usa para decidir qué campos tienen sentido editar desde "Editar"
    (un Profesional no tiene Relación propia ni un único campo Nombre,
    a diferencia de una PersonaFamilia)."""

    tipo: str  # "manual" | "auto"
    id: int | list[int]
    fecha: str | None
    nombre_completo: str
    cuit: str | None
    condicion_fiscal: str | None
    relacion: str | None
    titular_cuenta_receptora: str | None
    importe: float | None
    estado: str
    motivo_archivado: str | None
    concepto_a_facturar: str | None
    origen_tipo: str | None = None


def _concepto_desde_origen_por_cuit(conn: sqlite3.Connection, cuit: str | None, periodo: str) -> str | None:
    """Pedido explícito de la clienta: "quiero que los conceptos
    cargados en las fichas de los profesionales o bien en las
    empresas, pacientes y todo eso estén siempre disponibles en el
    botón mas allá de que esté el check seleccionado o no de 'Incluir
    dentro del listado de facturación'" — para una fila MANUAL (una
    transferencia ya cargada a mano en "Transferencias recibidas", sin
    ninguna referencia propia de vuelta a su origen), resuelve el
    concepto buscando por CUIT contra Profesional/PersonaFamilia — ese
    check solo gobierna si se genera una `InstanciaFacturacionMensual`
    automática, no si el concepto en sí existe en la ficha. `periodo`
    es el de la FILA (su propia Fecha), no el que esté mirando la
    pantalla."""
    if not cuit:
        return None
    for tabla in ("Profesional", "PersonaFamilia"):
        origen = conn.execute(
            f"SELECT ConceptoAFacturar FROM {tabla} WHERE CUIT = ?", (cuit,)  # noqa: S608 (tabla fija)
        ).fetchone()
        if origen is not None and origen["ConceptoAFacturar"]:
            return texto_concepto_facturar(origen["ConceptoAFacturar"], periodo)
    return None


def _fila_desde_registro(conn: sqlite3.Connection, registro: sqlite3.Row) -> FilaFacturacion:
    concepto = _concepto_desde_origen_por_cuit(conn, registro["CUIT"], registro["Fecha"][:7])
    return FilaFacturacion(
        tipo="manual", id=registro["IdRegistroFacturacion"], fecha=registro["Fecha"],
        nombre_completo=registro["NombreCompleto"], cuit=registro["CUIT"],
        condicion_fiscal=registro["CondicionFiscal"], relacion=registro["Relacion"],
        titular_cuenta_receptora=registro["TitularCuentaReceptora"], importe=registro["Importe"],
        estado=registro["Estado"], motivo_archivado=registro["MotivoArchivado"], concepto_a_facturar=concepto,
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
        nombre_completo=nombre or "?", cuit=origen["CUIT"], condicion_fiscal=origen["CondicionFiscal"],
        relacion=relacion, titular_cuenta_receptora=None, importe=None,
        estado=instancia["Estado"], motivo_archivado=instancia["MotivoArchivado"], concepto_a_facturar=concepto,
        origen_tipo=instancia["OrigenTipo"],
    )


def campos_editables_facturacion(fila: FilaFacturacion) -> set[str]:
    """Pedido explícito de la clienta ("Editar"): "se ponen todos los
    campos a disposición para ser editados, Fecha, Nombre, CUIT,
    Condición Fiscal, Relación (si aplica posibilidad de cambios),
    Cuenta receptora, Importe" — qué campos tienen sentido editar
    depende del tipo de fila:

    - manual, UN SOLO registro: los siete.
    - manual ACUMULADA (`_acumular_manuales`, varios movimientos del
      mismo CUIT/Estado): Fecha/Titular/Importe no tienen un único
      valor real que editar (el acumulado ya muestra la fecha más
      reciente/titular "(varios)" si difieren/importe sumado) — solo
      Nombre/CUIT/Condición fiscal/Relación, aplicados a TODOS los
      movimientos agrupados (ver `editar_registro_facturacion`).
    - auto (`InstanciaFacturacionMensual`, nunca es una transferencia
      real): Fecha/Titular/Importe no existen en absoluto para este
      tipo de fila. CUIT/Condición fiscal siempre aplican (escriben al
      origen real). Relación/Nombre SOLO aplican si el origen es una
      PersonaFamilia — un Profesional no tiene Relación propia (fija,
      siempre "Profesional del espacio") y su Nombre se arma de tres
      campos estructurados de su ficha, no de un único campo editable
      acá — "si aplica posibilidad de cambios", literal del pedido."""
    if fila.tipo == "manual":
        if isinstance(fila.id, list):
            return {"nombre", "cuit", "condicion_fiscal", "relacion"}
        return {"fecha", "nombre", "cuit", "condicion_fiscal", "relacion", "titular_cuenta_receptora", "importe"}
    campos = {"cuit", "condicion_fiscal"}
    if fila.origen_tipo == "PersonaFamilia":
        campos |= {"nombre", "relacion"}
    return campos


def _acumular_manuales(conn: sqlite3.Connection, filas: list[FilaFacturacion]) -> list[FilaFacturacion]:
    """Pedido explícito de la clienta: "si un mismo CUIT tiene varios
    movimientos... tiene que mostrar un solo registro con el acumulado
    en el mes" — agrupa las filas "manual" por (CUIT, Estado) cuando su
    Relación tiene la acumulación habilitada (`acumula_relacion_
    facturacion`); se agrupa también por Estado (no solo por CUIT) para
    que los botones de acción de la fila acumulada actúen siempre sobre
    movimientos en el mismo estado — si alguno ya está Facturado y otro
    sigue Pendiente, quedan en dos filas separadas, cada una accionable
    por su cuenta. Una fila sin CUIT, o cuya Relación no acumula, se deja
    tal cual (una fila por movimiento)."""
    agrupables: dict[tuple[str, str], list[FilaFacturacion]] = {}
    resultado: list[FilaFacturacion] = []
    for fila in filas:
        if fila.tipo != "manual" or not fila.cuit or not acumula_relacion_facturacion(conn, fila.relacion):
            resultado.append(fila)
            continue
        agrupables.setdefault((fila.cuit, fila.estado), []).append(fila)
    for grupo in agrupables.values():
        if len(grupo) == 1:
            resultado.append(grupo[0])
            continue
        mas_reciente = max(grupo, key=lambda f: f.fecha or "")
        titulares = {f.titular_cuenta_receptora for f in grupo}
        titular = titulares.pop() if len(titulares) == 1 else "(varios)"
        concepto = _concepto_desde_origen_por_cuit(conn, mas_reciente.cuit, (mas_reciente.fecha or "")[:7])
        resultado.append(FilaFacturacion(
            tipo="manual", id=[f.id for f in grupo], fecha=mas_reciente.fecha,
            nombre_completo=mas_reciente.nombre_completo, cuit=mas_reciente.cuit,
            condicion_fiscal=mas_reciente.condicion_fiscal, relacion=mas_reciente.relacion,
            titular_cuenta_receptora=titular, importe=sum(f.importe or 0 for f in grupo),
            estado=mas_reciente.estado, motivo_archivado=mas_reciente.motivo_archivado,
            concepto_a_facturar=concepto,
        ))
    return resultado


def listar_facturacion(
    conn: sqlite3.Connection, periodo: str, titular_cuenta_receptora: object | None = None,
    *, incluir_anteriores: bool = False,
) -> list[FilaFacturacion]:
    """Todo lo de "Facturas para emitir" para este `periodo` — la carga
    manual de "Transferencias recibidas" (filtrada por `Fecha`,
    "yyyy-mm") más las instancias automáticas ya generadas (`generar_
    instancias_facturacion`, se asume ya corrida antes de llamar a esto
    — mismo criterio que Control de pagos). `titular_cuenta_receptora`
    filtra solo las filas manuales por ese valor exacto (las
    automáticas no tienen titular propio, ver `FilaFacturacion` —
    quedan afuera de un filtro puntual, pero se ven con el sentinel de
    "Todos", `None`). Las filas manuales acumulables se agrupan
    (`_acumular_manuales`) y el resultado completo queda ordenado por
    Fecha (más reciente arriba), Titular y CUIT (`clave_orden_
    facturacion`) — pedido explícito de la clienta.

    `incluir_anteriores` (pedido explícito, check "Mostrar registros
    anteriores"): además de este `periodo` exacto, suma las filas
    MANUALES de cualquier período anterior (`Fecha[:7] < periodo`) —
    solo manuales, las automáticas están atadas 1:1 a su propio período
    por diseño (`UNIQUE (OrigenTipo, IdOrigen, Periodo)`) y no tiene
    sentido "traer" instancias de otros períodos acá."""
    filas: list[FilaFacturacion] = []
    for registro in obtener_repositorio(conn, "RegistroFacturacionMensual").listar():
        periodo_registro = registro["Fecha"][:7]
        coincide_periodo = periodo_registro == periodo or (incluir_anteriores and periodo_registro < periodo)
        if not coincide_periodo:
            continue
        if titular_cuenta_receptora is not None and registro["TitularCuentaReceptora"] != titular_cuenta_receptora:
            continue
        filas.append(_fila_desde_registro(conn, registro))
    filas = _acumular_manuales(conn, filas)
    if titular_cuenta_receptora is None:
        for instancia in obtener_repositorio(conn, "InstanciaFacturacionMensual").listar(Periodo=periodo):
            fila = _fila_desde_instancia(conn, instancia)
            if fila is not None:
                filas.append(fila)
    filas.sort(key=lambda f: clave_orden_facturacion(f.fecha, f.titular_cuenta_receptora, f.cuit))
    return filas


def _repositorio(conn: sqlite3.Connection, tipo: str):
    tabla = "RegistroFacturacionMensual" if tipo == "manual" else "InstanciaFacturacionMensual"
    return obtener_repositorio(conn, tabla)


def _ids(id_fila: int | list[int]) -> list[int]:
    return id_fila if isinstance(id_fila, list) else [id_fila]


def facturar(conn: sqlite3.Connection, tipo: str, id_fila: int | list[int]) -> None:
    """Pedido explícito de la clienta: el botón "Facturado" — "ahí lo
    baja de color verde a color gris". `id_fila` puede ser una lista
    (fila acumulada, `_acumular_manuales`) — actúa sobre todos los
    movimientos agrupados a la vez."""
    repo = _repositorio(conn, tipo)
    for id_uno in _ids(id_fila):
        repo.actualizar(id_uno, Estado="Facturado")


def archivar(conn: sqlite3.Connection, tipo: str, id_fila: int | list[int], motivo: str | None) -> None:
    """Pedido explícito de la clienta: el botón "Archivar" — "me lo baja
    pero dejando alguna constancia de estado en que ese registro por
    algo no se facturó" (a diferencia de "Archivar" en Control de pagos,
    que no pide ningún motivo)."""
    repo = _repositorio(conn, tipo)
    for id_uno in _ids(id_fila):
        repo.actualizar(id_uno, Estado="Archivado", MotivoArchivado=motivo)


def deshacer(conn: sqlite3.Connection, tipo: str, id_fila: int | list[int]) -> None:
    """Pedido explícito de la clienta: la flecha de deshacer — "eso lo
    devuelve a verde por si tuve un error al bajarlo de la lista"."""
    repo = _repositorio(conn, tipo)
    for id_uno in _ids(id_fila):
        repo.actualizar(id_uno, Estado="Pendiente", MotivoArchivado=None)


_CAMPOS_REGISTRO_MANUAL = {
    "fecha": "Fecha", "nombre": "NombreCompleto", "cuit": "CUIT", "condicion_fiscal": "CondicionFiscal",
    "relacion": "Relacion", "titular_cuenta_receptora": "TitularCuentaReceptora", "importe": "Importe",
}


def editar_registro_facturacion(conn: sqlite3.Connection, tipo: str, id_fila: int | list[int], cambios: dict) -> None:
    """Pedido explícito de la clienta sobre el botón "Editar" (antes
    "Editar CUIT/C.F."): "se ponen todos los campos a disposición para
    ser editados" — reemplaza a la vieja `editar_cuit_condicion_fiscal`
    (que solo tocaba CUIT/Condición fiscal) con la misma idea pero
    genérica sobre cualquier subconjunto de campos. `cambios` trae
    SOLO las claves que la pantalla ya filtró contra `campos_editables_
    facturacion` (no hace falta revalidar acá cuáles aplican). Para una
    fila "manual" escribe directo en `RegistroFacturacionMensual`
    (`id_fila` puede ser una lista, fila acumulada por `_acumular_
    manuales`: se aplica a TODOS los movimientos agrupados). Para una
    fila "auto" (`RegistroFacturacionMensual` no existe) escribe al
    origen real (Profesional/PersonaFamilia, vía `OrigenTipo`/`IdOrigen`
    de la instancia) — Nombre/Relación solo si el origen es una
    PersonaFamilia (mismo criterio que `campos_editables_facturacion`,
    la pantalla ya no ofrece esas claves para un Profesional, pero acá
    se vuelve a chequear por las dudas)."""
    if tipo == "manual":
        columnas = {
            _CAMPOS_REGISTRO_MANUAL[clave]: valor
            for clave, valor in cambios.items() if clave in _CAMPOS_REGISTRO_MANUAL
        }
        if not columnas:
            return
        repo = _repositorio(conn, tipo)
        for id_uno in _ids(id_fila):
            repo.actualizar(id_uno, **columnas)
        return
    instancia = _repositorio(conn, tipo).obtener(id_fila)
    if instancia is None:
        return
    tabla, _columna_id = _TABLA_POR_ORIGEN[instancia["OrigenTipo"]]
    columnas = {}
    if "cuit" in cambios:
        columnas["CUIT"] = cambios["cuit"]
    if "condicion_fiscal" in cambios:
        columnas["CondicionFiscal"] = cambios["condicion_fiscal"]
    if instancia["OrigenTipo"] == "PersonaFamilia":
        if "relacion" in cambios:
            columnas["Relacion"] = cambios["relacion"]
        if "nombre" in cambios:
            columnas["Nombre"] = cambios["nombre"]
    if columnas:
        obtener_repositorio(conn, tabla).actualizar(instancia["IdOrigen"], **columnas)


def fila_facturacion_manual(conn: sqlite3.Connection, id_registro: int) -> FilaFacturacion | None:
    """Arma una `FilaFacturacion` UNGRUPADA (nunca acumulada) para un
    único `RegistroFacturacionMensual` por su id — la usa "Duplicar
    registro" para abrir "Editar" sobre la fila recién duplicada sin
    que la acumulación por CUIT/Estado (`_acumular_manuales`, pensada
    solo para la vista agregada de "Facturas para emitir") la mezcle
    con otro movimiento del mismo CUIT y le saque, en ese momento
    puntual, la posibilidad de editar Fecha/Importe/Titular (que
    `campos_editables_facturacion` restringe para una fila acumulada)."""
    registro = obtener_repositorio(conn, "RegistroFacturacionMensual").obtener(id_registro)
    if registro is None:
        return None
    return _fila_desde_registro(conn, registro)


def duplicar_registro_manual(conn: sqlite3.Connection, id_registro: int) -> int | None:
    """Pedido explícito de la clienta: "Duplicar registro"... "por si
    tengo que hacer mas de una factura. Cuando duplico me genera la
    linea y me ofrecer cargar los datos necesarios para completar el
    registro" — copia los siete campos del registro original a uno
    nuevo, en estado "Pendiente" (sin `MotivoArchivado`) sin importar
    en qué estado estaba el original. La pantalla abre después el
    diálogo "Editar" sobre el id devuelto para completar lo que haga
    falta diferenciar (ej. un pago parcial) — solo tiene sentido para
    una fila MANUAL de un único movimiento (la pantalla ya restringe el
    botón a ese caso: nunca una fila acumulada, nunca una instancia
    automática, que no tiene ningún registro propio que duplicar)."""
    repo = obtener_repositorio(conn, "RegistroFacturacionMensual")
    original = repo.obtener(id_registro)
    if original is None:
        return None
    return repo.crear(
        Fecha=original["Fecha"], NombreCompleto=original["NombreCompleto"], CUIT=original["CUIT"],
        CondicionFiscal=original["CondicionFiscal"], Relacion=original["Relacion"],
        TitularCuentaReceptora=original["TitularCuentaReceptora"], Importe=original["Importe"],
        Estado="Pendiente",
    )
