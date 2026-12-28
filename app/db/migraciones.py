"""Migraciones incrementales: columnas nuevas que se agregan a tablas ya
existentes, columnas viejas que se sacan, y tablas viejas que se dan de
baja. `schema.sql` solo crea tablas con `CREATE TABLE IF NOT EXISTS` —
eso no hace nada en una base que ya existe, así que un cambio de columnas
hecho ahí nunca se refleja solo en una base ya en uso. Cada entrada de
`_COLUMNAS_NUEVAS` se aplica con `ALTER TABLE ... ADD COLUMN` si la
columna todavía no existe, cada entrada de `_COLUMNAS_ELIMINADAS` con
`ALTER TABLE ... DROP COLUMN` si todavía está, y cada entrada de
`_TABLAS_ELIMINADAS` se borra con `DROP TABLE` si la tabla todavía está
— así una base vieja se pone al día la próxima vez que esta app la abre.
Al agregar una columna nueva a una tabla existente, sumarla tanto en
`schema.sql` (para que una base nueva ya nazca con ella) como en
`_COLUMNAS_NUEVAS` acá (para que una base vieja la reciba); al sacar una
columna de `schema.sql`, sumarla en `_COLUMNAS_ELIMINADAS`; al sacar una
tabla entera, sumarla en `_TABLAS_ELIMINADAS`."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from app.negocio.dias import periodo_actual
from app.negocio.facturacion_mensual import (
    CATEGORIAS_POR_RELACION,
    CONCEPTO_A_FACTURAR_DEFAULT,
    CONCEPTO_A_FACTURAR_PACIENTES_DE_CELESTE,
)
from app.db.seed import CONDICIONES_NORMAS
from app.negocio.licencias import recalcular_licencias_profesional
from app.negocio.profesionales import normalizar_cuit
from app.negocio.reservas import recalcular_valor_aisladas_agendadas
from app.negocio.vacaciones import recalcular_vacaciones_profesional

# (tabla, columna, definición SQL de la columna — tipo + constraints)
_COLUMNAS_NUEVAS: list[tuple[str, str, str]] = [
    ("PersonaFamilia", "Categoria", "TEXT NOT NULL DEFAULT 'Personas de la familia'"),
    ("Configuracion", "ConceptoAFacturarInicializado", "INTEGER NOT NULL DEFAULT 0"),
    ("Ausencia", "IdReservaAislada", "INTEGER REFERENCES ReservaAislada(IdReservaAislada)"),
    ("Ausencia", "HoraInicio", "REAL"),
    ("Ausencia", "HoraFin", "REAL"),
    ("HistorialPagos", "SaldoAnterior", "REAL"),
    ("HistorialPagos", "SaldoNuevo", "REAL"),
    ("HistorialPagos", "RegistroModificado", "INTEGER NOT NULL DEFAULT 0"),
    ("CargoEspecial", "Fecha", "TEXT"),
    ("LiquidacionEmitida", "FechaHoraGeneracion", "TEXT"),
    ("Consultorio", "Placard", "INTEGER NOT NULL DEFAULT 0"),
    ("AumentoAplicado", "EsquemaNuevosIds", "TEXT"),
    ("AumentoAplicado", "EsquemaAnterioresIds", "TEXT"),
    ("AumentoAplicado", "LiquidacionesRegeneradasJson", "TEXT"),
    ("Unidad", "CampoLibre1", "TEXT"),
    ("Unidad", "CampoLibre2", "TEXT"),
    ("Unidad", "CampoLibre3", "TEXT"),
    ("Edificio", "CampoLibre1", "TEXT"),
    ("Edificio", "CampoLibre2", "TEXT"),
    ("Edificio", "CampoLibre3", "TEXT"),
    ("Consultorio", "CampoLibre1", "TEXT"),
    ("Consultorio", "CampoLibre2", "TEXT"),
    ("Consultorio", "CampoLibre3", "TEXT"),
    ("Imagen", "Localidad", "TEXT"),
    ("Edificio", "IdLocalidad", "INTEGER REFERENCES Localidad(IdLocalidad)"),
    ("Imagen", "IdLocalidad", "INTEGER REFERENCES Localidad(IdLocalidad)"),
    ("Imagen", "EtiquetaLibre", "TEXT"),
    ("Responsable", "CampoLibre1", "TEXT"),
    ("Responsable", "CampoLibre2", "TEXT"),
    ("Responsable", "CampoLibre3", "TEXT"),
    ("TipoLicencia", "CampoLibre1", "TEXT"),
    ("TipoLicencia", "CampoLibre2", "TEXT"),
    ("TipoLicencia", "CampoLibre3", "TEXT"),
    ("Configuracion", "VisualizarCamposLibres", "INTEGER NOT NULL DEFAULT 1"),
    ("CondicionNorma", "CampoLibre1", "TEXT"),
    ("CondicionNorma", "CampoLibre2", "TEXT"),
    ("CondicionNorma", "CampoLibre3", "TEXT"),
    ("DetalleComplementarioPropuesta", "CampoLibre1", "TEXT"),
    ("DetalleComplementarioPropuesta", "CampoLibre2", "TEXT"),
    ("DetalleComplementarioPropuesta", "CampoLibre3", "TEXT"),
    ("MensajePredefinido", "CampoLibre1", "TEXT"),
    ("MensajePredefinido", "CampoLibre2", "TEXT"),
    ("MensajePredefinido", "CampoLibre3", "TEXT"),
    ("MensajePredefinido", "IdLocalidad", "INTEGER REFERENCES Localidad(IdLocalidad)"),
    ("Profesion", "CampoLibre1", "TEXT"),
    ("Profesion", "CampoLibre2", "TEXT"),
    ("Profesion", "CampoLibre3", "TEXT"),
    ("Profesion", "DiaProfesion", "TEXT"),
    ("GastoOperativo", "CampoLibre1", "TEXT"),
    ("GastoOperativo", "CampoLibre2", "TEXT"),
    ("GastoOperativo", "CampoLibre3", "TEXT"),
    ("FechasEspeciales", "CampoLibre1", "TEXT"),
    ("FechasEspeciales", "CampoLibre2", "TEXT"),
    ("FechasEspeciales", "CampoLibre3", "TEXT"),
    ("SnapshotMensual", "HorasRegularesSemanales", "REAL"),
    ("SnapshotMensual", "MontoHorasRegulares", "REAL"),
    ("SnapshotMensual", "MontoHorasAisladas", "REAL"),
    ("Configuracion", "MinutosInactividadBloqueo", "INTEGER NOT NULL DEFAULT 15"),
    ("Configuracion", "ContrasenaMaestraHash", "TEXT"),
    ("Configuracion", "ContrasenaMaestraSalt", "TEXT"),
    ("Consultorio", "LargoEscritorio", "REAL"),
    ("Consultorio", "AnchoEscritorio", "REAL"),
    ("EstadoMensajeriaPeriodo", "RecordatorioMensajeriaGenerado", "INTEGER NOT NULL DEFAULT 0"),
    ("SnapshotMensual", "Tipo", "TEXT NOT NULL DEFAULT 'Mensual'"),
    ("SnapshotMensual", "Observacion", "TEXT"),
    ("CargoEspecial", "Subtipo", "TEXT NOT NULL DEFAULT 'Ítem libre'"),
    ("ListasEditables", "CampoLibre1", "TEXT"),
    ("ListasEditables", "CampoLibre2", "TEXT"),
    ("ListasEditables", "CampoLibre3", "TEXT"),
    ("ReservaAislada", "EsExtraordinaria", "INTEGER NOT NULL DEFAULT 0"),
    ("ReservaAislada", "ItemExtraordinario", "TEXT"),
    ("ReservaAislada", "MontoExtraordinario", "REAL"),
    ("Configuracion", "UltimoBackupPropio", "TEXT"),
    ("ReservaAislada", "PeriodoImputado", "TEXT"),
    ("Configuracion", "DecimalesTotalLiquidacion", "INTEGER NOT NULL DEFAULT 2"),
    ("Configuracion", "PeriodoOperativoActual", "TEXT"),
    ("Configuracion", "DiasRecordatorioProfesionalXDejoEspacio", "INTEGER NOT NULL DEFAULT 30"),
    ("Profesional", "FechaUltimoRecordatorioDeudaX", "TEXT"),
    ("Configuracion", "FormatoDiaProfesionInvertido", "INTEGER NOT NULL DEFAULT 0"),
    ("HistorialPagos", "ImpactoSaldoAnterior", "REAL"),
    ("HistorialPagos", "ImpactoSaldoActual", "REAL"),
    ("ReservaAislada", "ValorHoraAlMomentoDeLaReserva", "REAL"),
    ("Profesional", "OcultarHoraLiberacionPdf", "INTEGER NOT NULL DEFAULT 0"),
    ("Profesional", "OcultarCondicionesVacacionesLicenciasPdf", "INTEGER NOT NULL DEFAULT 0"),
    ("CeldaPlanilla", "Alineacion", "TEXT"),
    ("LlaveMovimiento", "PeriodoImputado", "TEXT"),
    ("FechasEspeciales", "PorcentajeOverride", "REAL"),
    ("LlaveMovimiento", "AjusteSinCobro", "INTEGER NOT NULL DEFAULT 0"),
    ("EstadoMensajeriaPeriodo", "FueVioletaEstePeriodo", "INTEGER NOT NULL DEFAULT 0"),
    ("ReservaRegular", "FechaCarga", "TEXT"),
    ("Configuracion", "SonidoExito", "TEXT"),
    ("Configuracion", "SonidoError", "TEXT"),
    ("Configuracion", "SonidoAdvertencia", "TEXT"),
    ("Configuracion", "SonidoConfirmacion", "TEXT"),
    ("Configuracion", "SonidoExitoMantenerDefault", "INTEGER NOT NULL DEFAULT 0"),
    ("Configuracion", "SonidoErrorMantenerDefault", "INTEGER NOT NULL DEFAULT 0"),
    ("Configuracion", "SonidoAdvertenciaMantenerDefault", "INTEGER NOT NULL DEFAULT 0"),
    ("Configuracion", "SonidoConfirmacionMantenerDefault", "INTEGER NOT NULL DEFAULT 0"),
    ("Profesional", "IncluirListadoFacturacion", "INTEGER NOT NULL DEFAULT 0"),
    ("Profesional", "PeriodoAListar", "TEXT"),
    ("Profesional", "ConceptoAFacturar", "TEXT"),
    ("PersonaFamilia", "CUIT", "TEXT"),
    ("PersonaFamilia", "CondicionFiscal", "TEXT"),
    ("PersonaFamilia", "Relacion", "TEXT"),
    ("PersonaFamilia", "IncluirListadoFacturacion", "INTEGER NOT NULL DEFAULT 0"),
    ("PersonaFamilia", "PeriodoAListar", "TEXT"),
    ("PersonaFamilia", "ConceptoAFacturar", "TEXT"),
    ("Configuracion", "SuprimirSonidoNativoWindows", "INTEGER NOT NULL DEFAULT 0"),
    ("RegistroFacturacionMensual", "CondicionFiscal", "TEXT"),
    ("PersonaFamilia", "DisponibleParaAfectacion", "INTEGER NOT NULL DEFAULT 0"),
    ("FacturaTerceroITExpert", "Detalle", "TEXT"),
    ("FacturaPropiaITExpert", "Destinatario", "TEXT"),
    ("FacturaPropiaITExpert", "CuentaReceptora", "TEXT"),
    ("Configuracion", "DiaEnvioLiquidaciones", "INTEGER NOT NULL DEFAULT 1"),
    ("Configuracion", "DiaLimiteInformarCambios", "INTEGER NOT NULL DEFAULT 31"),
]

# (tabla, columna) que existían en versiones anteriores y se dieron de baja
# — Panel de vidrio/luz natural se reemplaza por Placard como
# característica a cargar del consultorio (decisión de la clienta):
# no es un simple cambio de nombre, así que el valor viejo no se traslada.
_COLUMNAS_ELIMINADAS: list[tuple[str, str]] = [
    ("Consultorio", "PanelVidrioLuzNatural"),
    ("Edificio", "DomicilioLocalidad"),
    ("Imagen", "Localidad"),
    # Quedó sin ningún lector al descartarse la vieja reactivación
    # gris->rojo del Centro de mensajería que la leía (ver
    # DiasAntesFinMesRecordatorioGeneral, la que sí se usa hoy).
    ("Configuracion", "DiasAntesFinMesRecordatorioPlan"),
    # Facturación mensual "Myrian Castro": el % de descuento del cuadro
    # informativo dejó de ser configurable a mano, se calcula en vivo
    # contra la liquidación real del profesional/período (pedido
    # explícito de la clienta, ver CLAUDE.md).
    ("ConfiguracionMyrianCastro", "PorcentajeDescuentoCuadroInformativo"),
]

# Tablas que existían en versiones anteriores y se dieron de baja del todo
# (decisión de la clienta sobre HistorialOferta: "búsqueda realizada es
# búsqueda terminada", no se guarda ningún historial de Oferta de
# consultorios).
_TABLAS_ELIMINADAS: list[str] = [
    "HistorialOferta",
]

# Consultorio.TamanoClasificacion pasó de texto libre a catálogo cerrado
# (mismos 3 valores que app.negocio.oferta_busqueda.TAMANOS_CONSULTORIO,
# duplicados acá en vez de importados para no hacer que la capa de base
# de datos dependa de la de negocio). Normaliza mayúsculas/espacios de lo
# que ya coincide y vacía cualquier otro valor viejo (ej. "Pequeño") que
# haya quedado cargado de cuando el campo era libre — así el filtro de
# tamaño de Oferta de consultorios, que compara por igualdad exacta,
# encuentra coincidencia con cualquier consultorio ya cargado.
_TAMANOS_CONSULTORIO = ["Grande", "Intermedio", "Chico"]

# Edificio.DomicilioLocalidad e Imagen.Localidad pasaron de texto libre a
# una referencia a la tabla Localidad (id propio — la clienta lo pidió
# para poder armar rutas de archivos estables, ver app.negocio.imagenes),
# que además suma Partido/Provincia/País como datos de referencia.
_TABLAS_LOCALIDAD_TEXTO = (
    ("Edificio", "DomicilioLocalidad", "IdLocalidad"),
    ("Imagen", "Localidad", "IdLocalidad"),
)


def _obtener_o_crear_localidad(conn: sqlite3.Connection, texto: str, cache: dict[str, int]) -> int:
    if texto in cache:
        return cache[texto]
    fila = conn.execute("SELECT IdLocalidad FROM Localidad WHERE Localidad = ?", (texto,)).fetchone()
    if fila:
        id_localidad = fila["IdLocalidad"]
    else:
        cur = conn.execute("INSERT INTO Localidad (Localidad) VALUES (?)", (texto,))
        id_localidad = cur.lastrowid
    cache[texto] = id_localidad
    return id_localidad


def _migrar_localidad_texto_a_tabla(conn: sqlite3.Connection) -> None:
    """Antes de sacar las columnas de texto viejas (ver
    `_COLUMNAS_ELIMINADAS`), crea (o reusa) una fila de Localidad por cada
    texto distinto ya cargado en Edificio.DomicilioLocalidad o
    Imagen.Localidad y apunta cada fila vieja a esa fila — mismo texto,
    misma fila de Localidad, para las dos tablas."""
    existe_localidad = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Localidad'"
    ).fetchone()
    if not existe_localidad:
        return
    cache: dict[str, int] = {}
    for tabla, columna_texto, columna_id in _TABLAS_LOCALIDAD_TEXTO:
        existe_tabla = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (tabla,)
        ).fetchone()
        if not existe_tabla:
            continue
        columnas = {f["name"] for f in conn.execute(f"PRAGMA table_info({tabla})").fetchall()}
        if columna_texto not in columnas or columna_id not in columnas:
            continue
        filas = conn.execute(
            f"SELECT DISTINCT {columna_texto} AS texto FROM {tabla} "
            f"WHERE {columna_texto} IS NOT NULL AND TRIM({columna_texto}) != '' AND {columna_id} IS NULL"
        ).fetchall()
        for f in filas:
            id_localidad = _obtener_o_crear_localidad(conn, f["texto"], cache)
            conn.execute(
                f"UPDATE {tabla} SET {columna_id} = ? WHERE {columna_texto} = ? AND {columna_id} IS NULL",
                (id_localidad, f["texto"]),
            )


def _normalizar_tamanos_consultorio(conn: sqlite3.Connection) -> None:
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Consultorio'"
    ).fetchone()
    if not existe_tabla:
        return
    for valor in _TAMANOS_CONSULTORIO:
        conn.execute(
            "UPDATE Consultorio SET TamanoClasificacion = ? "
            "WHERE TamanoClasificacion IS NOT NULL AND LOWER(TRIM(TamanoClasificacion)) = ?",
            (valor, valor.lower()),
        )
    placeholders = ", ".join("?" for _ in _TAMANOS_CONSULTORIO)
    conn.execute(
        "UPDATE Consultorio SET TamanoClasificacion = NULL "
        f"WHERE TamanoClasificacion IS NOT NULL AND TamanoClasificacion NOT IN ({placeholders})",
        _TAMANOS_CONSULTORIO,
    )


def _agregar_nivel_supervisor_general(conn: sqlite3.Connection) -> None:
    """Pedido de la clienta: sumar un tercer nivel de acceso
    ("Supervisor general"), por encima de Administrador — sin uso
    concreto inmediato, previsto para más adelante. Una base NUEVA ya lo
    recibe en `app.db.seed.sembrar_niveles_acceso`; esta migración es
    para una base YA en uso, con `NivelAcceso` ya sembrado (Administrador/
    Operador cargados) — ahí `sembrar_niveles_acceso` no vuelve a correr
    porque la tabla ya no está vacía, así que el nivel nuevo no le
    llegaría sin este paso aparte."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'NivelAcceso'"
    ).fetchone()
    if not existe_tabla:
        return
    if not conn.execute("SELECT 1 FROM NivelAcceso LIMIT 1").fetchone():
        return  # base nueva, todavía sin sembrar — lo hace seed.sembrar_niveles_acceso
    if conn.execute("SELECT 1 FROM NivelAcceso WHERE Nombre = 'Supervisor general'").fetchone():
        return
    conn.execute("INSERT INTO NivelAcceso (Nombre, Orden, Activo) VALUES ('Supervisor general', 1000, 1)")
    conn.commit()


def _clasificar_subtipo_deposito_llave(conn: sqlite3.Connection) -> None:
    """#42: una base ya en uso recibe la columna `Subtipo` (ver
    `_COLUMNAS_NUEVAS`) con el default 'Ítem libre' en TODAS las filas
    existentes de `CargoEspecial`, incluidas las ligadas a una llave
    (`IdLlave` no nulo) — esas sí se pueden reclasificar con certeza
    (a diferencia de Ajuste/Bonificación, indistinguibles
    retroactivamente entre sí, que quedan en 'Ítem libre')."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'CargoEspecial'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(CargoEspecial)").fetchall()}
    if "Subtipo" not in columnas_existentes:
        return
    conn.execute(
        "UPDATE CargoEspecial SET Subtipo = 'Depósito de llave' "
        "WHERE IdLlave IS NOT NULL AND Subtipo != 'Depósito de llave'"
    )


def _ampliar_alcance_gasto_a_consultorio(conn: sqlite3.Connection) -> None:
    """Identificación de gasto por consultorio (pedido de la clienta,
    "improbable que lo use pero tenelo preparado por las dudas"): el
    Alcance de `GastoOperativo` tenía un CHECK fijo a tres valores
    ('Espacio general'/'Edificio'/'Unidad') desde que se creó la tabla
    — SQLite no permite ensanchar un CHECK con `ALTER TABLE`, así que
    sumar 'Consultorio' (más la columna `IdConsultorio`) no entra en
    `_COLUMNAS_NUEVAS` como cualquier columna nueva: hace falta el
    patrón estándar de SQLite para esto (tabla nueva con el CHECK ya
    correcto, copiar los datos, reemplazar) en vez de un simple `ADD
    COLUMN`. Idempotente: no hace nada si la tabla ya tiene `IdConsultorio`
    (ya migrada)."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'GastoOperativo'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(GastoOperativo)").fetchall()}
    if "IdConsultorio" in columnas_existentes:
        return
    conn.execute("ALTER TABLE GastoOperativo RENAME TO GastoOperativo_viejo")
    conn.execute(
        """
        CREATE TABLE GastoOperativo (
            IdGasto INTEGER PRIMARY KEY AUTOINCREMENT,
            Periodo TEXT NOT NULL,
            Categoria TEXT,
            Concepto TEXT,
            Monto REAL NOT NULL,
            Alcance TEXT CHECK (Alcance IN ('Espacio general','Edificio','Unidad','Consultorio')),
            IdEdificio INTEGER REFERENCES Edificio(IdEdificio),
            IdUnidad INTEGER REFERENCES Unidad(IdUnidad),
            IdConsultorio INTEGER REFERENCES Consultorio(IdConsultorio),
            Origen TEXT CHECK (Origen IN ('Manual','Importado')),
            Observacion TEXT,
            CampoLibre1 TEXT,
            CampoLibre2 TEXT,
            CampoLibre3 TEXT
        )
        """
    )
    columnas_comunes = [c for c in (
        "IdGasto", "Periodo", "Categoria", "Concepto", "Monto", "Alcance", "IdEdificio", "IdUnidad",
        "Origen", "Observacion", "CampoLibre1", "CampoLibre2", "CampoLibre3",
    ) if c in columnas_existentes]
    columnas_sql = ", ".join(columnas_comunes)
    conn.execute(
        f"INSERT INTO GastoOperativo ({columnas_sql}) SELECT {columnas_sql} FROM GastoOperativo_viejo"
    )
    conn.execute("DROP TABLE GastoOperativo_viejo")


def _ampliar_alcance_gasto_a_localidad(conn: sqlite3.Connection) -> None:
    """"Gastos" de Balance del negocio (pedido explícito de la clienta):
    un gasto extraordinario puede afectar a una Localidad entera, no
    solo a Espacio general/Edificio/Unidad/Consultorio — mismo problema
    que `_ampliar_alcance_gasto_a_consultorio` (el CHECK de `Alcance` no
    admite un `ALTER TABLE` que lo ensanche), mismo patrón de solución
    (tabla nueva con el CHECK ya correcto, copiar, reemplazar).
    Idempotente: no hace nada si la tabla ya tiene `IdLocalidad` (ya
    migrada). Corre DESPUÉS de `_ampliar_alcance_gasto_a_consultorio`
    (`aplicar_migraciones`), así que una base vieja ya tiene
    `IdConsultorio` para este punto."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'GastoOperativo'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(GastoOperativo)").fetchall()}
    if "IdLocalidad" in columnas_existentes:
        return
    conn.execute("ALTER TABLE GastoOperativo RENAME TO GastoOperativo_viejo")
    conn.execute(
        """
        CREATE TABLE GastoOperativo (
            IdGasto INTEGER PRIMARY KEY AUTOINCREMENT,
            Periodo TEXT NOT NULL,
            Categoria TEXT,
            Concepto TEXT,
            Monto REAL NOT NULL,
            Alcance TEXT CHECK (Alcance IN ('Espacio general','Localidad','Edificio','Unidad','Consultorio')),
            IdLocalidad INTEGER REFERENCES Localidad(IdLocalidad),
            IdEdificio INTEGER REFERENCES Edificio(IdEdificio),
            IdUnidad INTEGER REFERENCES Unidad(IdUnidad),
            IdConsultorio INTEGER REFERENCES Consultorio(IdConsultorio),
            Origen TEXT CHECK (Origen IN ('Manual','Importado')),
            Observacion TEXT,
            CampoLibre1 TEXT,
            CampoLibre2 TEXT,
            CampoLibre3 TEXT
        )
        """
    )
    columnas_comunes = [c for c in (
        "IdGasto", "Periodo", "Categoria", "Concepto", "Monto", "Alcance", "IdEdificio", "IdUnidad",
        "IdConsultorio", "Origen", "Observacion", "CampoLibre1", "CampoLibre2", "CampoLibre3",
    ) if c in columnas_existentes]
    columnas_sql = ", ".join(columnas_comunes)
    conn.execute(
        f"INSERT INTO GastoOperativo ({columnas_sql}) SELECT {columnas_sql} FROM GastoOperativo_viejo"
    )
    conn.execute("DROP TABLE GastoOperativo_viejo")


def _agregar_id_concepto_control_pago_a_gasto(conn: sqlite3.Connection) -> None:
    """Identidad estable para `app.negocio.control_pagos.sincronizar_
    gasto_operativo` (ver su docstring y el bug real que resuelve: "un
    concepto repetido para distintas unidades pisa al anterior" —
    encontraba "el gasto ya sincronizado" por Periodo+Concepto, el
    NOMBRE, que no es único: dos conceptos distintos pueden compartir
    nombre, ej. "Alquiler" del 9no "C" y del 15 "H"). A diferencia de
    `IdConsultorio`/`IdLocalidad` (que necesitaron recrear la tabla por
    el CHECK de `Alcance`), esta columna no tiene ningún CHECK, así que
    alcanza un `ALTER TABLE ... ADD COLUMN` simple — corre DESPUÉS de
    las dos migraciones que recrean `GastoOperativo`
    (`_ampliar_alcance_gasto_a_consultorio`/`_localidad`), para este
    punto la tabla ya tiene su forma final, nada más le falta esta
    columna. Idempotente."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'GastoOperativo'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(GastoOperativo)").fetchall()}
    if "IdConceptoControlPago" in columnas_existentes:
        return
    conn.execute(
        "ALTER TABLE GastoOperativo ADD COLUMN IdConceptoControlPago "
        "INTEGER REFERENCES ConceptoControlPago(IdConcepto)"
    )


def _corregir_gastos_importados_sin_identidad_de_concepto(conn: sqlite3.Connection) -> None:
    """Repara el daño real que ya hizo el bug de `sincronizar_gasto_
    operativo` descripto arriba: borra los `GastoOperativo` Origen=
    'Importado' que quedaron sin `IdConceptoControlPago` (todos los que
    existían ANTES de que `_agregar_id_concepto_control_pago_a_gasto`
    sumara la columna — cualquiera de esos, por diseño, quedó pisado
    por o pisando a otro concepto con el mismo nombre) y vuelve a
    sincronizar TODAS las instancias con Importe cargado —
    `sincronizar_gasto_operativo`, ya con el arreglo, crea un gasto por
    cada una sin pisarse más. Se puede llamar las veces que haga falta
    (una vez reparado, no quedan Importado con el link en NULL, así que
    no hace nada de ahí en más). No hay forma de recuperar el Monto
    exacto que un gasto ya perdido tenía ANTES de perderse — el valor
    ACTUAL de cada instancia (lo que ya se ve/opera en "Carga y
    control") es lo único que queda, y es lo que se vuelca de nuevo."""
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(GastoOperativo)").fetchall()}
    if "IdConceptoControlPago" not in columnas_existentes:
        return
    hay_huerfanos = conn.execute(
        "SELECT 1 FROM GastoOperativo WHERE Origen = 'Importado' AND IdConceptoControlPago IS NULL"
    ).fetchone()
    if not hay_huerfanos:
        return
    conn.execute("DELETE FROM GastoOperativo WHERE Origen = 'Importado' AND IdConceptoControlPago IS NULL")
    from app.negocio.control_pagos import sincronizar_gasto_operativo
    for instancia in conn.execute(
        "SELECT IdInstancia FROM InstanciaControlPago WHERE Importe IS NOT NULL"
    ).fetchall():
        sincronizar_gasto_operativo(conn, instancia["IdInstancia"])


def _inicializar_ultimo_backup_propio(conn: sqlite3.Connection) -> None:
    """Detección de base local desactualizada
    (`app.negocio.backup.hay_backup_mas_reciente_sin_sincronizar`): una
    base ya en uso recibe la columna `UltimoBackupPropio` en NULL (ver
    `_COLUMNAS_NUEVAS`) — se inicializa a "ahora" en vez de dejarla en
    blanco, para que el día de la actualización no dispare una alarma
    falsa contra backups viejos que ya estaban sincronizados de antes de
    que existiera este chequeo. Una base nueva (recién creada, sin
    ningún backup propio todavía) pasa por el mismo camino con el mismo
    resultado correcto: "hasta donde se sabe, no hay ningún backup más
    nuevo que yo misma"."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Configuracion'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(Configuracion)").fetchall()}
    if "UltimoBackupPropio" not in columnas_existentes:
        return
    conn.execute(
        "UPDATE Configuracion SET UltimoBackupPropio = ? WHERE UltimoBackupPropio IS NULL",
        (datetime.now().isoformat(),),
    )


def _inicializar_periodo_operativo_actual(conn: sqlite3.Connection) -> None:
    """Avance de mes (confirmado por la clienta): una base ya en uso
    recibe la columna `PeriodoOperativoActual` en NULL (ver
    `_COLUMNAS_NUEVAS`) — se inicializa al período real de hoy, "sin
    avance pendiente", el mismo estado en que ya estaba funcionando de
    hecho (sin esta columna, el sistema siempre mostraba el período real).
    Una base nueva pasa por el mismo camino si todavía no llegó a
    `sembrar_configuracion` (que ya la inicializa explícita al crear la
    fila) por algún motivo."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Configuracion'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(Configuracion)").fetchall()}
    if "PeriodoOperativoActual" not in columnas_existentes:
        return
    hoy = datetime.now()
    conn.execute(
        "UPDATE Configuracion SET PeriodoOperativoActual = ? WHERE PeriodoOperativoActual IS NULL",
        (f"{hoy.year:04d}-{hoy.month:02d}",),
    )


def _permitir_profesional_sin_apellido(conn: sqlite3.Connection) -> None:
    """Ronda "Ingreso de profesionales": la categoría "C" no exige
    Apellido (alcanza con Nombre/Profesión/Fecha de contacto) — pero la
    columna seguía con NOT NULL en el esquema de toda base ya en uso
    (de cuando se creó la tabla, antes de que existiera ninguna
    categoría sin apellido), así que apenas se sacó la validación del
    lado de la UI empezó a tirar un error de SQLite al guardar ("NOT
    NULL constraint failed: Profesional.Apellido").

    SQLite no permite "ALTER TABLE ... ALTER COLUMN ... DROP NOT NULL"
    directo — mismo patrón que `_ampliar_alcance_gasto_a_consultorio`
    (tabla nueva con la columna ya sin la restricción, copiar los datos,
    reemplazar), pero con una vuelta extra: a diferencia de
    GastoOperativo, Profesional tiene muchas OTRAS tablas con una FK
    apuntándole (`REFERENCES Profesional(...)`) y `ALTER TABLE ...
    RENAME TO` reescribe esas referencias para que sigan apuntando a
    donde quedó la tabla renombrada (acá, "Profesional_viejo") — si lo
    dejáramos así, al borrar "Profesional_viejo" al final esas otras
    tablas quedarían con una FK apuntando a una tabla que ya no existe.
    Comprobado a mano (SQLite 3.45) que esa reescritura NO se suprime
    con un solo `PRAGMA` — hacen falta los DOS a la vez, antes del
    RENAME y sostenidos hasta después del DROP: `legacy_alter_table =
    ON` (el que en teoría debería alcanzar solo, según la documentación
    de SQLite, pero en la práctica no lo hizo) Y `foreign_keys = OFF`
    (que de paso evita que el INSERT...SELECT de la copia falle por el
    autorreferenciado `ProfesionalCabezaEquipo` sin importar en qué
    orden vengan las filas).

    Bug real (reportado por la clienta, "FOREIGN KEY constraint failed"
    al arrancar): `PRAGMA foreign_keys` es un no-op si se cambia en medio
    de una transacción — y a esta altura de `aplicar_migraciones` casi
    siempre HAY una transacción implícita abierta (alguna de las
    funciones de arriba hace un `UPDATE`/`INSERT` sin un `commit()`
    propio inmediatamente después, ej. `_clasificar_subtipo_deposito_
    llave`). Sin el `conn.commit()` de acá abajo, el `foreign_keys =
    OFF` quedaba ignorado en silencio, la reescritura de FK de las
    otras tablas pasaba igual, y el DROP final fallaba de verdad apenas
    había algún dato real (en una base vacía de pruebas nunca se nota:
    sin filas, ninguna referencia rota llega a violar nada)."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Profesional'"
    ).fetchone()
    if not existe_tabla:
        return
    fila_definicion = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'Profesional'"
    ).fetchone()
    definicion = fila_definicion["sql"] if fila_definicion else ""
    if "Apellido TEXT NOT NULL" not in definicion:
        return  # ya migrada
    columnas = [f["name"] for f in conn.execute("PRAGMA table_info(Profesional)").fetchall()]
    columnas_sql = ", ".join(columnas)
    conn.commit()  # cierra cualquier transacción implícita abierta — ver arriba
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")
    try:
        conn.execute("ALTER TABLE Profesional RENAME TO Profesional_viejo")
        conn.execute(definicion.replace("Apellido TEXT NOT NULL", "Apellido TEXT", 1))
        conn.execute(f"INSERT INTO Profesional ({columnas_sql}) SELECT {columnas_sql} FROM Profesional_viejo")
        conn.execute("DROP TABLE Profesional_viejo")
        conn.commit()
    finally:
        conn.execute("PRAGMA legacy_alter_table = OFF")
        conn.execute("PRAGMA foreign_keys = ON")


def _invertir_formato_dia_profesion_a_dd_mm(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: `Profesion.DiaProfesion` pasa de
    MM-DD a DD-MM — coherente con cómo se lee una fecha en el resto del
    sistema (`dd-mm-aaaa`), "al revés" hasta ahora (ver `FORMATO_DIA_MES`/
    `es_dia_mes_valido` en `app/negocio/validaciones.py` y el parseo en
    `app.negocio.panel_control.cumpleanos_y_dias_profesion_proximos`,
    ambos ya actualizados al nuevo orden).

    Una base ya en uso puede tener valores reales cargados en el formato
    VIEJO (ej. "10-13" para el 13 de octubre) — hay que invertirles las
    dos mitades una sola vez para que sigan representando la misma
    fecha. `Configuracion.FormatoDiaProfesionInvertido` (ver
    `_COLUMNAS_NUEVAS`/`schema.sql`) es el marcador de "ya se invirtió":
    una base NUEVA nace con este flag en 1 (nunca tuvo el formato viejo)
    y esta función no le toca nada; una base ya en uso lo recibe en 0 y
    esta función invierte sus filas de `Profesion` y lo sube a 1, para
    no volver a invertirlas (y así deshacer el fix) en el próximo
    arranque."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Configuracion'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(Configuracion)").fetchall()}
    if "FormatoDiaProfesionInvertido" not in columnas_existentes:
        return
    fila = conn.execute(
        "SELECT FormatoDiaProfesionInvertido FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    if fila is None or fila["FormatoDiaProfesionInvertido"]:
        return  # ya invertida (o base nueva, que ya nace en 1)
    existe_profesion = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Profesion'"
    ).fetchone()
    if not existe_profesion:
        conn.execute("UPDATE Configuracion SET FormatoDiaProfesionInvertido = 1 WHERE IdConfiguracion = 1")
        return
    for prof in conn.execute(
        "SELECT IdProfesion, DiaProfesion FROM Profesion WHERE DiaProfesion IS NOT NULL AND DiaProfesion != ''"
    ).fetchall():
        partes = prof["DiaProfesion"].split("-")
        if len(partes) == 2:
            conn.execute(
                "UPDATE Profesion SET DiaProfesion = ? WHERE IdProfesion = ?",
                (f"{partes[1]}-{partes[0]}", prof["IdProfesion"]),
            )
    conn.execute("UPDATE Configuracion SET FormatoDiaProfesionInvertido = 1 WHERE IdConfiguracion = 1")


def _inicializar_impacto_historial_pagos(conn: sqlite3.Connection) -> None:
    """Bug real reportado por la clienta (ver CLAUDE.md, hilo de Pagos):
    un pago que se pasaba del saldo del período al que se imputaba no
    caía en cascada sobre el otro período — `app.negocio.pagos.
    registrar_pago` ahora sí lo hace, y usa `ImpactoSaldoAnterior`/
    `ImpactoSaldoActual` (ver `_COLUMNAS_NUEVAS`) para poder revertir
    con exactitud un pago repartido entre los dos campos. Una fila de
    `HistorialPagos` ya cargada antes de este fix nunca estuvo
    repartida (el bug es justamente que nunca se repartía), así que se
    backfillea con el mismo campo único que ya usaba
    `app.negocio.pagos._campo_saldo` para saber a cuál de los dos
    imputarla — así `modificar_pago`/`eliminar_pago` siguen
    revirtiéndola exactamente igual que antes de este fix."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'HistorialPagos'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(HistorialPagos)").fetchall()}
    if "ImpactoSaldoAnterior" not in columnas_existentes:
        return
    pendientes = conn.execute(
        "SELECT IdPago, Monto, PeriodoImputado FROM HistorialPagos WHERE ImpactoSaldoAnterior IS NULL"
    ).fetchall()
    if not pendientes:
        return
    existe_configuracion = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Configuracion'"
    ).fetchone()
    if not existe_configuracion:
        return  # no se puede saber el período actual todavía — se backfillea en el próximo arranque
    periodo_hoy = periodo_actual(conn)
    for pago in pendientes:
        es_mes_anterior = bool(pago["PeriodoImputado"]) and pago["PeriodoImputado"] < periodo_hoy
        impacto_anterior = pago["Monto"] if es_mes_anterior else 0.0
        impacto_actual = 0.0 if es_mes_anterior else pago["Monto"]
        conn.execute(
            "UPDATE HistorialPagos SET ImpactoSaldoAnterior = ?, ImpactoSaldoActual = ? WHERE IdPago = ?",
            (impacto_anterior, impacto_actual, pago["IdPago"]),
        )


def _inicializar_valor_aislada_al_momento_de_la_reserva(conn: sqlite3.Connection) -> None:
    """Bug real reportado por la clienta: el monto de una reserva aislada
    se calculaba siempre con `Consultorio.ValorHoraAisladaActual` — el
    valor VIGENTE HOY del consultorio, leído recién al momento de armar
    la liquidación, nunca el que tenía la reserva cuando se tomó. Con un
    aumento de por medio entre el mes en que se tomó la reserva y el mes
    en que termina entrando en una liquidación (ej. tomada a fin de
    noviembre, imputada a diciembre), el monto terminaba usando la
    tarifa de diciembre en vez de la de noviembre, que es la que
    corresponde ("el valor que se aplica es el valor que tiene la
    reserva en noviembre, no en diciembre", confirmado por la clienta).
    `ValorHoraAlMomentoDeLaReserva` (ver `_COLUMNAS_NUEVAS`) congela ese
    valor al crear la reserva (`app.negocio.reservas.crear_reserva_
    aislada`) — mismo criterio que `Vacacion.ValorSemanalAlMomentoDel
    Registro`, ya establecido en este sistema para el mismo problema en
    otra pantalla. Una fila ya cargada antes de este fix nunca tuvo este
    valor congelado — se backfillea con el `ValorHoraAisladaActual` de
    HOY del consultorio (lo más parecido disponible; no hay forma de
    recuperar el valor histórico real de un aumento ya aplicado), igual
    que el valor que ya venía usando el cálculo hasta ahora para esa
    fila — no cambia ningún resultado ya calculado de algo viejo, solo
    corrige el cálculo de acá en adelante."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ReservaAislada'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(ReservaAislada)").fetchall()}
    if "ValorHoraAlMomentoDeLaReserva" not in columnas_existentes:
        return
    existe_consultorio = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Consultorio'"
    ).fetchone()
    if not existe_consultorio:
        return
    conn.execute(
        """
        UPDATE ReservaAislada
        SET ValorHoraAlMomentoDeLaReserva = (
            SELECT c.ValorHoraAisladaActual FROM Consultorio c WHERE c.IdConsultorio = ReservaAislada.IdConsultorio
        )
        WHERE ValorHoraAlMomentoDeLaReserva IS NULL
        """
    )


def _recalcular_valor_aislada_de_aumentos_ya_aplicados(conn: sqlite3.Connection) -> None:
    """Bug real reportado por la clienta (caso testigo A14, ver CLAUDE.md
    "Horas aisladas: bug real — una reserva agendada con anticipación no
    actualizaba su tarifa congelada al aplicar un aumento"): antes de que
    `confirmar_aumento` (`app.negocio.aumentos`) llamara a `recalcular_
    valor_aisladas_agendadas` (`app.negocio.reservas`) en el momento de
    aplicarse, cualquier aumento YA confirmado dejaba sus reservas
    aisladas agendadas con anticipación con la tarifa vieja congelada
    para siempre, sin ninguna forma de corregirse sola después. Confirmado
    contra la base real: el aumento del período 2026-11 de esa instalación
    dejó 118 reservas de noviembre/diciembre con la tarifa previa en vez
    de la nueva.

    Repite, para cada `AumentoAplicadoDetalle` histórico (del más viejo al
    más nuevo — importa el orden: un aumento posterior sobre el MISMO
    consultorio tiene que terminar ganando sobre las fechas que le
    corresponden a él), el mismo cálculo que `confirmar_aumento` ya hace
    en el momento para un aumento nuevo. La tarifa "nueva" que aplicó
    cada aumento histórico no quedó guardada directo (`AumentoAplicado
    Detalle` solo guarda el valor PREVIO, para poder deshacer el
    aumento) — se reconstruye como el `ValorAisladaActualPrevio` del
    PRÓXIMO aumento que tocó ese mismo consultorio (si hubo uno después:
    ES la tarifa que dejó este aumento, por definición), o si no la
    `ValorHoraAisladaActual` vigente HOY del consultorio (este fue el
    último aumento que lo tocó, así que su tarifa nueva es la de hoy).

    Idempotente, sin ninguna bandera de "ya corrí" — corre en cada
    arranque: una vez que una reserva ya quedó con el valor correcto
    (por este backfill o porque `confirmar_aumento` ya la cubrió en vivo,
    con el fix de esta misma ronda), recalcularla de nuevo da el mismo
    resultado, sin romper nada."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'AumentoAplicadoDetalle'"
    ).fetchone()
    if not existe_tabla:
        return
    detalles = conn.execute(
        """
        SELECT d.IdConsultorio, a.Periodo, a.IdAumento
        FROM AumentoAplicadoDetalle d JOIN AumentoAplicado a ON a.IdAumento = d.IdAumento
        ORDER BY a.IdAumento
        """
    ).fetchall()
    for detalle in detalles:
        siguiente = conn.execute(
            """
            SELECT d2.ValorAisladaActualPrevio FROM AumentoAplicadoDetalle d2
            JOIN AumentoAplicado a2 ON a2.IdAumento = d2.IdAumento
            WHERE d2.IdConsultorio = ? AND a2.IdAumento > ?
            ORDER BY a2.IdAumento LIMIT 1
            """,
            (detalle["IdConsultorio"], detalle["IdAumento"]),
        ).fetchone()
        if siguiente is not None:
            valor_nuevo = siguiente["ValorAisladaActualPrevio"]
        else:
            consultorio = conn.execute(
                "SELECT ValorHoraAisladaActual FROM Consultorio WHERE IdConsultorio = ?",
                (detalle["IdConsultorio"],),
            ).fetchone()
            if consultorio is None:
                continue
            valor_nuevo = consultorio["ValorHoraAisladaActual"]
        if valor_nuevo is None:
            continue
        recalcular_valor_aisladas_agendadas(
            conn, id_consultorio=detalle["IdConsultorio"], periodo=detalle["Periodo"], valor_hora_aislada=valor_nuevo,
        )


# Pedido explícito de la clienta: el nombre de la persona primero
# ("Celeste"/"Marcelo"), después qué es — mismos valores nuevos que
# `app.db.seed.LISTAS_EDITABLES` para una base recién creada.
_RENOMBRES_MEDIO_PAGO_CUENTA_RECEPTORA: list[tuple[str, str, str]] = [
    ("MedioPago", "Transferencia a cta Celeste", "Celeste - Transferencia a cta propia"),
    ("MedioPago", "Transferencia a cta Marcelo", "Marcelo - Transferencia a cta propia"),
    ("CuentaReceptora", "CA Banco Macro - Celeste", "Celeste - CA Banco Macro"),
    ("CuentaReceptora", "CA Banco Hipotecario - Marcelo", "Marcelo - CA Banco Hipotecario"),
    ("CuentaReceptora", "CA Banco Patagonia - Marcelo", "Marcelo - CA Banco Patagonia"),
]


def _renombrar_medio_pago_y_cuenta_receptora(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta sobre "Listas editables": los
    valores de "Medio de pago"/"Cuenta receptora" pasan a empezar con el
    nombre de la persona. `ListasEditables.Valor` es lo que ofrece el
    combo de ahí en adelante; `HistorialPagos.MedioPago`/
    `CuentaReceptora` guarda el texto plano directo (no una referencia a
    `ListasEditables`, ver schema.sql) en cada pago YA registrado — sin
    actualizar esa tabla también, los pagos viejos quedarían mostrando
    el valor anterior. Naturalmente idempotente (como `_normalizar_
    tamanos_consultorio`): una vez renombrado, el valor viejo ya no
    existe para que el UPDATE vuelva a encontrarlo."""
    existe_listas = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ListasEditables'"
    ).fetchone()
    existe_historial = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'HistorialPagos'"
    ).fetchone()
    for tipo_lista, valor_viejo, valor_nuevo in _RENOMBRES_MEDIO_PAGO_CUENTA_RECEPTORA:
        if existe_listas:
            conn.execute(
                "UPDATE ListasEditables SET Valor = ? WHERE TipoLista = ? AND Valor = ?",
                (valor_nuevo, tipo_lista, valor_viejo),
            )
        if existe_historial:
            conn.execute(
                f"UPDATE HistorialPagos SET {tipo_lista} = ? WHERE {tipo_lista} = ?", (valor_nuevo, valor_viejo),
            )


def _renombrar_relacion_paciente_de_celeste(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: la Relación "Paciente de mi mujer"
    (seed inicial de "Facturación mensual") pasa a llamarse "Paciente de
    Celeste" — mismo nombre de pila que ya usan "Medio de pago"/"Cuenta
    receptora" (`_renombrar_medio_pago_y_cuenta_receptora`). Actualiza
    `ListasEditables.Valor` (lo que ofrece el combo) y el texto plano ya
    guardado en `PersonaFamilia.Relacion`/`RegistroFacturacionMensual.
    Relacion` (ninguna de las dos es una referencia a `ListasEditables`,
    mismo motivo que esa función hermana) — sin actualizar esas dos
    columnas, un registro ya cargado con el valor viejo quedaría
    mostrando "Paciente de mi mujer" para siempre. Naturalmente
    idempotente: una vez renombrado, el valor viejo ya no existe para
    que el UPDATE vuelva a encontrarlo."""
    valor_viejo, valor_nuevo = "Paciente de mi mujer", "Paciente de Celeste"
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ListasEditables'").fetchone():
        conn.execute(
            "UPDATE ListasEditables SET Valor = ? WHERE TipoLista = 'RelacionFacturacionMensual' AND Valor = ?",
            (valor_nuevo, valor_viejo),
        )
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'PersonaFamilia'").fetchone():
        conn.execute("UPDATE PersonaFamilia SET Relacion = ? WHERE Relacion = ?", (valor_nuevo, valor_viejo))
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'RegistroFacturacionMensual'"
    ).fetchone():
        conn.execute(
            "UPDATE RegistroFacturacionMensual SET Relacion = ? WHERE Relacion = ?", (valor_nuevo, valor_viejo),
        )


def _precargar_listas_control_pagos(conn: sqlite3.Connection) -> None:
    """Módulo extendido ME1 ("Control de pagos"/"Facturación mensual"):
    las categorías/medios de pago/relaciones/tipos de inmueble/cuentas
    receptoras que pasó la clienta para precargar (`app.db.seed.
    LISTAS_EDITABLES["CategoriaControlPagos"/"MedioPagoControlPagos"/
    "RelacionFacturacionMensual"/"TipoInmueble"/"CuentaReceptora"]`) no
    llegan a una base YA en uso vía
    `sembrar_listas_editables` (que solo corre con la tabla entera
    vacía) — acá se insertan uno por uno, el valor que falte, en vez de
    depender de que la tabla completa esté vacía. Idempotente: no
    inserta un (TipoLista, Valor) que ya exista.

    Bug real encontrado al revisar esto: en una base RECIÉN creada
    (`init_database` corre `aplicar_migraciones` antes de que quien
    llama decida sembrar los valores por defecto, ver `app.db.seed.
    sembrar_valores_por_defecto`), si esta función insertara igual,
    `ListasEditables` dejaría de estar vacía y `sembrar_listas_
    editables` (que solo siembra con la tabla ENTERA vacía) se saltaría
    TODOS los demás tipos (`CondicionFiscal`, `MedioPago`, etc.), no
    solo los de este módulo — `LISTAS_EDITABLES` en `seed.py` ya incluye
    estos dos tipos, así que una base nueva los recibe por ese camino.
    Por eso acá se sale sin tocar nada si la tabla está TOTALMENTE
    vacía (base nueva, todavía sin sembrar) — esta función es solo para
    agregarlos a una base que YA tiene datos de antes."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ListasEditables'"
    ).fetchone()
    if not existe_tabla:
        return
    if conn.execute("SELECT COUNT(*) FROM ListasEditables").fetchone()[0] == 0:
        return
    # Import diferido (mismo criterio que otros import diferidos de este
    # módulo): evita que `app.db.migraciones` dependa de `app.db.seed` al
    # cargar el módulo, aunque acá no hay ciclo real — es solo para
    # mantener el mismo estilo del resto del archivo.
    from app.db.seed import LISTAS_EDITABLES

    for tipo_lista in (
        "CategoriaControlPagos", "MedioPagoControlPagos", "RelacionFacturacionMensual", "TipoInmueble",
        "CuentaReceptora",
    ):
        valores = LISTAS_EDITABLES[tipo_lista]
        existentes = {
            f["Valor"] for f in conn.execute(
                "SELECT Valor FROM ListasEditables WHERE TipoLista = ?", (tipo_lista,)
            ).fetchall()
        }
        orden_siguiente = len(existentes)
        for valor in valores:
            if valor in existentes:
                continue
            conn.execute(
                "INSERT INTO ListasEditables (TipoLista, Valor, Activo, Orden) VALUES (?, ?, 1, ?)",
                (tipo_lista, valor, orden_siguiente),
            )
            orden_siguiente += 1


def _revertir_correccion_saldos_cruzados(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta (ver CLAUDE.md): "Saldo actual"
    pasa a mostrarse siempre combinado (Anterior + lo acumulado del
    período en curso, ver `app.gui.widgets.resumen_saldo.saldo_actual_
    mostrado`) en vez de dos campos independientes con un "Saldo total"
    aparte. El problema que `reconciliar_saldos_cruzados` (ronda
    anterior) resolvía — un campo en deuda mientras el OTRO tenía un
    crédito que ya la cubría — deja de existir con ese cambio: ese
    crédito ya se ve reflejado solo con mostrar "Saldo actual"
    combinado, sin tocar los campos guardados. Peor: esa fusión
    retroactiva DESTRUÍA la separación real entre "lo que se arrastra
    de antes" (Anterior) y "lo que pasó este período" (Actual) — caso
    real reportado por la clienta (Vanesa Moreno, R4): quedó con
    Anterior -189 y Actual 0 cuando lo real era Anterior -396 y Actual
    207 (su "Saldo actual" combinado, -189, siempre estuvo bien — el
    problema era solo cómo quedaba repartido entre los dos campos).

    Revierte, una sola vez, cada ajuste sintético que `reconciliar_
    saldos_cruzados` ya haya generado en `HistorialPagos` (`EsAjuste=1`,
    `Observacion` arranca con "Corrección automática de saldos
    cruzados"): aplica el delta opuesto al que quedó guardado en
    `ImpactoSaldoAnterior`/`ImpactoSaldoActual` de esa fila y la borra
    (era un movimiento sintético, Monto=0, sin plata real detrás — no
    representa nada una vez revertido). Idempotente por construcción:
    una vez borrada, no se vuelve a encontrar en el próximo arranque."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'HistorialPagos'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(HistorialPagos)").fetchall()}
    if "ImpactoSaldoAnterior" not in columnas_existentes or "Observacion" not in columnas_existentes:
        return
    ajustes = conn.execute(
        "SELECT IdPago, IdProfesional, ImpactoSaldoAnterior, ImpactoSaldoActual FROM HistorialPagos "
        "WHERE EsAjuste = 1 AND Observacion LIKE 'Corrección automática de saldos cruzados%'"
    ).fetchall()
    for ajuste in ajustes:
        profesional = conn.execute(
            "SELECT SaldoCuentaAnterior, SaldoCuentaActual FROM Profesional WHERE IdProfesional = ?",
            (ajuste["IdProfesional"],),
        ).fetchone()
        if profesional is not None:
            nuevo_anterior = (profesional["SaldoCuentaAnterior"] or 0.0) - (ajuste["ImpactoSaldoAnterior"] or 0.0)
            nuevo_actual = (profesional["SaldoCuentaActual"] or 0.0) - (ajuste["ImpactoSaldoActual"] or 0.0)
            conn.execute(
                "UPDATE Profesional SET SaldoCuentaAnterior = ?, SaldoCuentaActual = ? WHERE IdProfesional = ?",
                (nuevo_anterior, nuevo_actual, ajuste["IdProfesional"]),
            )
        conn.execute("DELETE FROM HistorialPagos WHERE IdPago = ?", (ajuste["IdPago"],))


def _formatear_cuits_con_guiones(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: el CUIT pasa a guardarse CON
    guiones ("XX-XXXXXXXX-X", sección 3.4 lo guardaba sin ellos hasta
    esta ronda — ver `app.negocio.profesionales.normalizar_cuit`).
    Reformatea una sola vez cualquier CUIT ya cargado en las tres
    tablas que lo usan. Naturalmente idempotente: una vez con guiones,
    `normalizar_cuit` devuelve el mismo valor, así que el UPDATE deja
    de encontrar nada que cambiar."""
    for tabla, columna_id in (
        ("Profesional", "IdProfesional"),
        ("PersonaFamilia", "IdPersonaFamilia"),
        ("RegistroFacturacionMensual", "IdRegistroFacturacion"),
    ):
        existe_tabla = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (tabla,)
        ).fetchone()
        if not existe_tabla:
            continue
        columnas_existentes = {f["name"] for f in conn.execute(f"PRAGMA table_info({tabla})").fetchall()}
        if "CUIT" not in columnas_existentes:
            continue  # base vieja, todavía sin esta columna — _COLUMNAS_NUEVAS ya corrió antes que esto
        filas = conn.execute(f"SELECT {columna_id} AS Id, CUIT FROM {tabla} WHERE CUIT IS NOT NULL").fetchall()  # noqa: S608
        for fila in filas:
            nuevo = normalizar_cuit(fila["CUIT"])
            if nuevo != fila["CUIT"]:
                conn.execute(f"UPDATE {tabla} SET CUIT = ? WHERE {columna_id} = ?", (nuevo, fila["Id"]))  # noqa: S608


def _marcar_personas_ya_afectadas_como_disponibles(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta sobre Control de pagos: "a una
    persona que es un paciente de Celeste... no tendría que ofrecerme
    asignarle alguna afectación" — `PersonaFamilia.DisponibleParaAfectacion`
    nace apagada para cualquier fila nueva (`schema.sql`, default 0), pero
    una base YA en uso puede tener conceptos reales que SÍ apuntan a una
    PersonaFamilia (típicamente Marcelo/Celeste, las dos originales de
    este catálogo) — sin esto, migrar dejaría esas Afectaciones ya
    cargadas sin poder volver a elegirse en el combo. Prende el check
    para cualquier `IdPersonaFamilia` que YA tenga al menos un
    `ConceptoControlPago` con `TipoAfectacion = 'Persona'` apuntándole —
    cualquier otra (ej. un paciente de Celeste cargado después, para
    Facturación mensual) queda apagada, que es justo el comportamiento
    pedido. Idempotente: una vez prendido, el UPDATE no vuelve a hacer
    nada distinto."""
    existe_persona = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'PersonaFamilia'"
    ).fetchone()
    existe_concepto = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ConceptoControlPago'"
    ).fetchone()
    if not existe_persona or not existe_concepto:
        return
    conn.execute(
        "UPDATE PersonaFamilia SET DisponibleParaAfectacion = 1 WHERE IdPersonaFamilia IN "
        "(SELECT IdPersonaFamilia FROM ConceptoControlPago "
        "WHERE TipoAfectacion = 'Persona' AND IdPersonaFamilia IS NOT NULL)"
    )


def _clasificar_categoria_persona_familia(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: "Me gustaría dividir el catalogo
    de personas en dos... A donde quedan 'Marcelo' y 'Celeste' vamos a
    dejarlo como 'Personas de la familia', y adonde están los pacientes
    de Celeste otro catálogo que diga 'Pacientes de Celeste'" (ronda
    posterior: mismo criterio sumado para "Empresas y comercios"/"Obras
    sociales y prepagas") — `PersonaFamilia.Categoria` (ver `_COLUMNAS_
    NUEVAS`) nace en 'Personas de la familia' para TODA fila ya cargada
    (default de la columna), así que acá hace falta reclasificar las que
    son realmente de otra categoría: cualquier fila cuya `Relacion`
    aparezca en `CATEGORIAS_POR_RELACION` (`app.negocio.facturacion_
    mensual` — el mismo mapeo que usa `categoria_desde_relacion` para
    una PersonaFamilia nueva/editada desde "Agregar a la base"/"Editar de
    la base") — "Marcelo"/"Celeste" no tienen ninguna de esas Relaciones
    propias (son la familia en sí, Relacion='Miembro de la familia'), así
    que nunca entran acá. Idempotente: reclasificada una vez, el UPDATE
    no vuelve a encontrar nada que cambiar (ya no está en 'Personas de la
    familia').

    Generalizada en la misma ronda que el fix de "Agregar a la base" —
    antes solo cubría "Paciente de Celeste"; una PersonaFamilia cargada
    con, por ejemplo, Relacion='Empresa vinculada' (bug ya corregido en
    el diálogo, pero una base real puede tener filas cargadas ANTES de
    ese fix) se hubiera quedado en 'Personas de la familia' para
    siempre, y encima corría el riesgo de que `_agregar_relacion_
    miembro_de_la_familia` (acá abajo, corre después) le pisara la
    Relacion real por 'Miembro de la familia' solo por seguir viendo
    Categoria='Personas de la familia' — generalizar este UPDATE primero
    cierra ese hueco para las cuatro Relaciones, no solo una."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'PersonaFamilia'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(PersonaFamilia)").fetchall()}
    if "Categoria" not in columnas_existentes:
        return  # base vieja, todavía sin esta columna — _COLUMNAS_NUEVAS ya corrió antes que esto
    for relacion, categoria in CATEGORIAS_POR_RELACION.items():
        conn.execute(
            "UPDATE PersonaFamilia SET Categoria = ? "
            "WHERE Relacion = ? AND Categoria = 'Personas de la familia'",
            (categoria, relacion),
        )


def _agregar_relacion_miembro_de_la_familia(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: "Agregame una relación, 'Miembro
    de la familia' para poder asignarle a Celeste y a Marcelo". El
    valor en sí llega solo a una base ya sembrada vía `_precargar_
    listas_control_pagos` (que corre ANTES acá abajo y ya itera
    `LISTAS_EDITABLES["RelacionFacturacionMensual"]` de `seed.py`, que
    ahora lo incluye) — no hace falta ningún INSERT acá (repetirlo
    reproduciría el bug ya documentado en esa función: insertar en
    `ListasEditables` durante el armado de una base NUEVA, antes de
    `sembrar_valores_por_defecto`, haría que `sembrar_listas_editables`
    se salte TODOS los demás tipos por no encontrar la tabla
    completamente vacía). Acá solo queda reclasificar cualquier
    `PersonaFamilia` de la categoría "Personas de la familia" que NO
    tenga ya esta Relación (ej. "Profesional del espacio", valor
    heredado de antes de que existiera esta Relación propia — Marcelo/
    Celeste en la base real de la clienta) — "al cargar en esa solapa
    que sea la única relación seteada por defecto para evitar errores
    en el ingreso" vale también para lo ya cargado, no solo lo nuevo.
    Idempotente: una vez reclasificada, el UPDATE no vuelve a encontrar
    nada que cambiar."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'PersonaFamilia'").fetchone():
        conn.execute(
            "UPDATE PersonaFamilia SET Relacion = 'Miembro de la familia' "
            "WHERE Categoria = 'Personas de la familia' AND Relacion IS NOT 'Miembro de la familia'"
        )


def _fijar_periodo_a_listar_anterior_para_todos(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: "Por defecto, arrancamos con
    todos los períodos a facturar seteados en el período anterior, los
    check de todos los profesionales, pacientes, personas, empresas,
    etc de 'Incluir dentro del listado de facturación' deshabilitados"
    — SOLO toca `PeriodoAListar` (a 'Anterior', para TODO Profesional y
    TODA PersonaFamilia, sin importar categoría/estado); el check
    `IncluirListadoFacturacion` NO se toca acá (queda como esté, que es
    `0` para todos en la base real de la clienta — confirmado antes de
    escribir esto) ya que la clienta pidió explícitamente lo contrario
    de precargarlo tildado para nadie. Probado contra una copia de la
    base real de la clienta (adjuntada para esta ronda) antes de darla
    por buena. No hace falta ningún chequeo de idempotencia especial:
    pisar 'Anterior' con 'Anterior' de nuevo no cambia nada."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Profesional'").fetchone():
        conn.execute("UPDATE Profesional SET PeriodoAListar = 'Anterior'")
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'PersonaFamilia'").fetchone():
        conn.execute("UPDATE PersonaFamilia SET PeriodoAListar = 'Anterior'")


def _fijar_concepto_a_facturar_default_para_todos(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: "Los conceptos a facturar en
    todos los profesionales del sistema, los que ya están y los que se
    van a agregar, tienen que tener el siguiente texto: 'Servicios
    período {mm-yyyy}'... Para los pacientes de Celeste 'Servicios
    período {mm-yyyy}'" — "los que se van a agregar" ya queda cubierto
    por el DEFAULT de columna nuevo en `schema.sql`; acá se sincroniza
    a TODO Profesional/PersonaFamilia YA cargado, sin importar su valor
    actual (confirmado contra la base real adjuntada antes de escribir
    esto: 205 de 206 profesionales y las 18 PersonaFamilia ya estaban
    en `NULL`, el único con un valor puesto era un "Hola a todos" de
    prueba, no un concepto real — se pisa igual, la clienta pidió un
    texto único sin excepción, "tienen que tener").

    A diferencia del resto de las migraciones "parejas" de este módulo
    (`_fijar_periodo_a_listar_anterior_para_todos`), ESTA corre UNA
    SOLA VEZ (gatillada por `Configuracion.ConceptoAFacturarInicializado`,
    ver su comentario en `schema.sql`) — la clienta documentó
    explícitamente que de acá en más va a personalizar el concepto
    caso por caso, y esa personalización tiene que sobrevivir al
    próximo arranque del sistema; un UPDATE incondicional en cada
    arranque (el criterio que sí tiene sentido para `PeriodoAListar`,
    que todavía nadie pidió variar por fila) se la pisaría de vuelta."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Configuracion'").fetchone():
        return  # base vieja, todavía sin esta tabla — nada que marcar ni que migrar
    ya_inicializado = conn.execute(
        "SELECT ConceptoAFacturarInicializado FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()
    if ya_inicializado is None or ya_inicializado["ConceptoAFacturarInicializado"]:
        return
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Profesional'").fetchone():
        conn.execute("UPDATE Profesional SET ConceptoAFacturar = ?", (CONCEPTO_A_FACTURAR_DEFAULT,))
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'PersonaFamilia'").fetchone():
        conn.execute("UPDATE PersonaFamilia SET ConceptoAFacturar = ?", (CONCEPTO_A_FACTURAR_DEFAULT,))
    conn.execute("UPDATE Configuracion SET ConceptoAFacturarInicializado = 1 WHERE IdConfiguracion = 1")


def _fijar_concepto_pacientes_de_celeste(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: "Catálogo 'Pacientes de Celeste'
    — En el concepto prefijado que quede 'Servicios profesionales
    período {mm-yyyy}'" — "los que se van a agregar" ya queda cubierto
    por el pre-llenado del diálogo de catálogo (`_precargar_concepto_
    default`, `app/gui/pantallas/catalogos.py`) y por `_DialogoPersona
    Rapida.guardar` (ambos usan `concepto_default_desde_categoria`);
    acá se sincroniza a quien YA haya quedado con el texto GENERAL
    (`CONCEPTO_A_FACTURAR_DEFAULT`) en esta categoría puntual — ya sea
    porque `_fijar_concepto_a_facturar_default_para_todos` (acá arriba)
    ya lo dejó así, o porque nació con el DEFAULT de columna antes de
    que existiera este texto propio.

    A diferencia de esa otra migración, ESTA no necesita ningún flag de
    "una sola vez" en `Configuracion`: el `WHERE` pisa específicamente
    el texto GENERAL viejo, no "cualquier valor actual" — una vez que
    una fila ya tiene el texto propio de Pacientes de Celeste (puesto
    por esta misma migración, o porque la clienta lo escribió a mano),
    el valor ya NO es igual al texto general, así que el UPDATE deja de
    encontrarla para siempre; nunca le pisa una personalización
    posterior a otro texto distinto."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'PersonaFamilia'").fetchone():
        return
    conn.execute(
        "UPDATE PersonaFamilia SET ConceptoAFacturar = ? "
        "WHERE Categoria = 'Pacientes de Celeste' AND ConceptoAFacturar = ?",
        (CONCEPTO_A_FACTURAR_PACIENTES_DE_CELESTE, CONCEPTO_A_FACTURAR_DEFAULT),
    )


def _ampliar_estado_registro_facturacion_a_invalido(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta (botón "X" de "Facturas para
    emitir"): "Ese botón archiva el registro, lo manda a gris, le
    cambia el estado a Invalido" — `RegistroFacturacionMensual.Estado`
    tenía un CHECK fijo a tres valores ('Pendiente'/'Facturado'/
    'Archivado') desde que se creó la tabla — SQLite no permite
    ensanchar un CHECK con `ALTER TABLE`, así que hace falta el patrón
    estándar de este módulo (tabla nueva con el CHECK ya correcto,
    copiar los datos, reemplazar — ver `_ampliar_alcance_gasto_a_
    consultorio` para el mismo patrón). Se lee la definición real de
    la tabla desde `sqlite_master` (en vez de hardcodear toda la
    columna) y se reemplaza solo el CHECK viejo. Idempotente: si el
    CHECK ya incluye 'Invalido', no hace nada.

    Bug real (reportado por la clienta mucho después, al usar "Generar
    facturas" de Myrian Castro/Inquilinos: "No se pudieron generar las
    facturas . No such table: RegistroFacturacionMensual_vieja", más
    los duplicados $720.000/$812.000 que esto arrastró — ver `_corregir_
    fk_hacia_registro_facturacion_mensual_vieja` más abajo para el
    arreglo de lo que esta versión ya rota dejó): a esta función le
    faltaba el mismo resguardo que ya tiene `_permitir_profesional_sin_
    apellido` para este mismo problema (`legacy_alter_table` +
    `foreign_keys = OFF`) — sin él, el `RENAME TO ..._vieja` de abajo
    reescribe SOLO (comportamiento de SQLite, no de este código) la FK
    de cualquier OTRA tabla que ya le apuntara en ese momento
    (`InstanciaFacturacionMyrianCastro`/`InstanciaFacturacionInquilino`,
    creadas en rondas anteriores a esta migración) para que sigan
    apuntando a "RegistroFacturacionMensual_vieja" — que el DROP final
    de acá abajo borra para siempre. Cualquier INSERT posterior en esas
    tablas (el rastreo de idempotencia de "Generar facturas") pasa a
    tirar "no such table" al validar esa FK rota."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'RegistroFacturacionMensual'"
    ).fetchone()
    if not existe_tabla:
        return
    fila_definicion = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'RegistroFacturacionMensual'"
    ).fetchone()
    definicion = fila_definicion["sql"] if fila_definicion else ""
    check_viejo = "CHECK (Estado IN ('Pendiente', 'Facturado', 'Archivado'))"
    if check_viejo not in definicion:
        return  # ya migrada (o base más vieja que todavía no tiene ni la tabla)
    columnas = [f["name"] for f in conn.execute("PRAGMA table_info(RegistroFacturacionMensual)").fetchall()]
    columnas_sql = ", ".join(columnas)
    conn.commit()  # cierra cualquier transacción implícita abierta — ver _permitir_profesional_sin_apellido
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")
    try:
        conn.execute("ALTER TABLE RegistroFacturacionMensual RENAME TO RegistroFacturacionMensual_vieja")
        conn.execute(
            definicion.replace(check_viejo, "CHECK (Estado IN ('Pendiente', 'Facturado', 'Archivado', 'Invalido'))")
        )
        conn.execute(
            f"INSERT INTO RegistroFacturacionMensual ({columnas_sql}) "
            f"SELECT {columnas_sql} FROM RegistroFacturacionMensual_vieja"
        )
        conn.execute("DROP TABLE RegistroFacturacionMensual_vieja")
        conn.commit()
    finally:
        conn.execute("PRAGMA legacy_alter_table = OFF")
        conn.execute("PRAGMA foreign_keys = ON")


def _corregir_fk_hacia_registro_facturacion_mensual_vieja(conn: sqlite3.Connection) -> None:
    """Repara lo que la versión rota (ver el docstring de arriba) de
    `_ampliar_estado_registro_facturacion_a_invalido` ya dejó hecho en
    cualquier base que haya corrido esa migración antes de este fix:
    cualquier tabla con una FK reescrita hacia "RegistroFacturacion
    Mensual_vieja" (una tabla que ya no existe desde el DROP final de
    esa migración) queda incapaz de insertar una fila nueva para
    siempre ("no such table" al validar la FK) — confirmado contra la
    BD real adjuntada por la clienta: `InstanciaFacturacionMyrianCastro`/
    `InstanciaFacturacionInquilino` (las dos ya existían antes de que
    se agregara esa migración) quedaron así, completamente vacías.

    Genérica sobre QUÉ tabla esté afectada (no hardcodea los dos
    nombres ya confirmados) por si alguna otra, antes o después de
    esta ronda, terminó con el mismo problema sin que todavía se haya
    notado — busca en `sqlite_master` cualquier definición que
    mencione el nombre roto y la reconstruye con la FK corregida,
    mismo patrón rename-copiar-reemplazar con el mismo resguardo
    (`legacy_alter_table` + `foreign_keys = OFF`) que ya corrigió la
    causa. Idempotente: si ninguna tabla referencia ese nombre, no
    hace nada."""
    afectadas = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'table' "
        "AND sql LIKE '%RegistroFacturacionMensual_vieja%'"
    ).fetchall()
    if not afectadas:
        return
    conn.commit()  # cierra cualquier transacción implícita abierta — ver _permitir_profesional_sin_apellido
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")
    try:
        for fila in afectadas:
            tabla = fila["name"]
            definicion = fila["sql"]
            columnas = [f["name"] for f in conn.execute(f"PRAGMA table_info({tabla})").fetchall()]
            columnas_sql = ", ".join(columnas)
            conn.execute(f"ALTER TABLE {tabla} RENAME TO {tabla}_con_fk_rota")
            conn.execute(definicion.replace("RegistroFacturacionMensual_vieja", "RegistroFacturacionMensual"))
            conn.execute(f"INSERT INTO {tabla} ({columnas_sql}) SELECT {columnas_sql} FROM {tabla}_con_fk_rota")
            conn.execute(f"DROP TABLE {tabla}_con_fk_rota")
        conn.commit()
    finally:
        conn.execute("PRAGMA legacy_alter_table = OFF")
        conn.execute("PRAGMA foreign_keys = ON")


def _fijar_destinatario_it_expert_para_facturas_existentes(conn: sqlite3.Connection) -> None:
    """Bug real reportado por la clienta: "los registros que vienen de
    la solapa 'Rendición IT Expert SRL' se pasan bien en importe y
    fecha, pero quedan los campos vacíos de Nombre, CUIT, Condición
    fiscal y Relación".

    `FacturaPropiaITExpert.Destinatario` se agregó (`_COLUMNAS_NUEVAS`)
    en una ronda POSTERIOR a la que creó esta tabla — cualquier factura
    propia cargada ANTES de esa ronda quedó con `Destinatario` en NULL
    (`ALTER TABLE ... ADD COLUMN` sin DEFAULT). `generar_facturas`
    (`app.negocio.rendicion_it_expert`) resuelve Nombre/CUIT/Condición
    fiscal/Relación EN VIVO contra esa columna (`datos_persona_
    familia`) — sin ella, esos cuatro campos quedan en blanco al
    trasladar la factura a "Facturas para emitir" (Importe/Fecha SÍ
    viajan bien, son columnas propias de la factura, no dependen de
    `Destinatario`). "IT Expert SRL" es la única empresa de este caso
    de uso (la solapa entera se llama así, y es el único default que
    ofrece el combo "Destinatario") — se backfillea sin ambigüedad."""
    existe_tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'FacturaPropiaITExpert'"
    ).fetchone()
    if not existe_tabla:
        return
    columnas_existentes = {f["name"] for f in conn.execute("PRAGMA table_info(FacturaPropiaITExpert)").fetchall()}
    if "Destinatario" not in columnas_existentes:
        return
    conn.execute(
        "UPDATE FacturaPropiaITExpert SET Destinatario = 'IT Expert SRL' "
        "WHERE Destinatario IS NULL OR Destinatario = ''"
    )


def _recalcular_vacaciones_y_licencias_con_feriado_duplicado(conn: sqlite3.Connection) -> None:
    """Bug real reportado por la clienta, con PDF de liquidación
    adjuntado: "Recién le cargué una licencia a una profesional, puse
    desde el 23/12 hasta el 31/12, le descontó el feriado (o día
    especial) del 31/12 que tengo cargado dentro de ese mismo ítem
    cuando ya estaba descontado por otro lado."

    Caso real confirmado contra la BD adjuntada (Lic. Gabriela Icutza,
    licencia 23/12 al 31/12): su único día feriado relevante DENTRO del
    rango que además cae en un día con reserva regular es el viernes
    25/12 (Navidad) — `valor_regular_por_rango_dias` (`app.negocio.
    valores`, ver ese fix) sumaba el valor de ESE mismo día al
    `ValorBonificado` de la licencia, pese a que el viernes 25/12 YA se
    descuenta aparte en la liquidación (`_calcular_descuentos_
    feriados`) — quedaba descontado dos veces, una por feriado y otra
    (de más) dentro de la licencia.

    Con el fix ya aplicado en `valor_regular_por_rango_dias`, se
    recalcula una sola vez toda Vacacion/Licencia AGENDADA (todavía no
    terminó — una ya cerrada se usó para liquidar un período ya
    emitido, no tiene sentido tocarla retroactivamente) de cualquier
    profesional que tenga al menos una de las dos, reusando
    `recalcular_vacaciones_profesional`/`recalcular_licencias_
    profesional` (los mismos mecanismos ya existentes para "la reserva/
    tarifa cambió después de registrar la ausencia") — no hace falta
    ningún flag de "una sola vez": recalcular con la fórmula correcta
    siempre da el mismo resultado si se repite, es naturalmente
    idempotente."""
    for tabla in ("Vacacion", "Licencia"):
        existe_tabla = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (tabla,)
        ).fetchone()
        if not existe_tabla:
            return
    ids_profesional = {
        f["IdProfesional"] for f in conn.execute("SELECT DISTINCT IdProfesional FROM Vacacion").fetchall()
    } | {
        f["IdProfesional"] for f in conn.execute("SELECT DISTINCT IdProfesional FROM Licencia").fetchall()
    }
    for id_profesional in ids_profesional:
        recalcular_vacaciones_profesional(conn, id_profesional)
        recalcular_licencias_profesional(conn, id_profesional)


def _actualizar_texto_condicion_vacaciones(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta: nuevo texto para el punto 3)
    VACACIONES de "Condiciones y normas" (CondicionNorma), de la mano de
    la nueva sección "Cupo anual por vacaciones" del PDF de Liquidación,
    que remite a este punto. Mismo criterio que `_fijar_concepto_
    pacientes_de_celeste`: el `WHERE` pisa específicamente el texto
    VIEJO de fábrica, nunca "cualquier valor actual" — si la clienta ya
    personalizó este punto a mano con otro texto distinto, esta
    migración no lo encuentra y lo deja intacto."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'CondicionNorma'").fetchone():
        return
    texto_viejo = (
        "Se reconocerá al profesional un máximo de dos semanas por año calendario en concepto de vacaciones. "
        "Dicho período no será abonado y el profesional conservará la reserva del espacio."
    )
    texto_nuevo = next(texto for numero, _titulo, texto in CONDICIONES_NORMAS if numero == 3)
    conn.execute(
        "UPDATE CondicionNorma SET Texto = ? WHERE Numero = 3 AND Texto = ?", (texto_nuevo, texto_viejo),
    )


def aplicar_migraciones(conn: sqlite3.Connection) -> None:
    for tabla, columna, definicion in _COLUMNAS_NUEVAS:
        existe_tabla = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (tabla,)
        ).fetchone()
        if not existe_tabla:
            continue  # tabla nueva que todavía no existe en esta base — nada que migrarle
        columnas_existentes = {f["name"] for f in conn.execute(f"PRAGMA table_info({tabla})").fetchall()}
        if columna not in columnas_existentes:
            conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion}")
    _migrar_localidad_texto_a_tabla(conn)
    for tabla, columna in _COLUMNAS_ELIMINADAS:
        existe_tabla = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (tabla,)
        ).fetchone()
        if not existe_tabla:
            continue
        columnas_existentes = {f["name"] for f in conn.execute(f"PRAGMA table_info({tabla})").fetchall()}
        if columna in columnas_existentes:
            conn.execute(f"ALTER TABLE {tabla} DROP COLUMN {columna}")
    for tabla in _TABLAS_ELIMINADAS:
        conn.execute(f"DROP TABLE IF EXISTS {tabla}")
    _normalizar_tamanos_consultorio(conn)
    _agregar_nivel_supervisor_general(conn)
    _clasificar_subtipo_deposito_llave(conn)
    _ampliar_alcance_gasto_a_consultorio(conn)
    _ampliar_alcance_gasto_a_localidad(conn)
    _agregar_id_concepto_control_pago_a_gasto(conn)
    _corregir_gastos_importados_sin_identidad_de_concepto(conn)
    _inicializar_ultimo_backup_propio(conn)
    _inicializar_periodo_operativo_actual(conn)
    _permitir_profesional_sin_apellido(conn)
    _invertir_formato_dia_profesion_a_dd_mm(conn)
    _inicializar_impacto_historial_pagos(conn)
    _inicializar_valor_aislada_al_momento_de_la_reserva(conn)
    _recalcular_valor_aislada_de_aumentos_ya_aplicados(conn)
    _renombrar_medio_pago_y_cuenta_receptora(conn)
    _renombrar_relacion_paciente_de_celeste(conn)
    _precargar_listas_control_pagos(conn)
    _revertir_correccion_saldos_cruzados(conn)
    _formatear_cuits_con_guiones(conn)
    _marcar_personas_ya_afectadas_como_disponibles(conn)
    _clasificar_categoria_persona_familia(conn)
    _agregar_relacion_miembro_de_la_familia(conn)
    _fijar_periodo_a_listar_anterior_para_todos(conn)
    _fijar_concepto_a_facturar_default_para_todos(conn)
    _fijar_concepto_pacientes_de_celeste(conn)
    _ampliar_estado_registro_facturacion_a_invalido(conn)
    _corregir_fk_hacia_registro_facturacion_mensual_vieja(conn)
    _fijar_destinatario_it_expert_para_facturas_existentes(conn)
    _recalcular_vacaciones_y_licencias_con_feriado_duplicado(conn)
    _actualizar_texto_condicion_vacaciones(conn)
    conn.commit()
