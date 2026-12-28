import sqlite3

import pytest

from app.db.init_db import init_database
from app.db.migraciones import aplicar_migraciones
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.control_pagos import crear_concepto, generar_instancias_periodo
from app.repositorio.registro import obtener_repositorio


def test_base_nueva_ya_tiene_las_columnas_migradas(tmp_path):
    conn = init_database(tmp_path / "test.db")
    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(Ausencia)").fetchall()}
    assert "IdReservaAislada" in columnas
    assert "HoraInicio" in columnas
    assert "HoraFin" in columnas
    columnas_pagos = {f["name"] for f in conn.execute("PRAGMA table_info(HistorialPagos)").fetchall()}
    assert "SaldoAnterior" in columnas_pagos
    assert "SaldoNuevo" in columnas_pagos
    assert "RegistroModificado" in columnas_pagos
    assert "ImpactoSaldoAnterior" in columnas_pagos
    assert "ImpactoSaldoActual" in columnas_pagos
    columnas_aislada = {f["name"] for f in conn.execute("PRAGMA table_info(ReservaAislada)").fetchall()}
    assert "ValorHoraAlMomentoDeLaReserva" in columnas_aislada
    conn.close()


def test_aplicar_migraciones_backfillea_impacto_de_pagos_viejos_segun_el_campo_unico_que_ya_tocaban(tmp_path):
    """Bug real (ver CLAUDE.md): antes del fix, un pago nunca repartía su
    efecto entre SaldoCuentaAnterior y SaldoCuentaActual — tocaba uno
    solo. Una fila de HistorialPagos ya cargada antes de este fix recibe
    las dos columnas nuevas (ver `_COLUMNAS_NUEVAS`) en NULL con el
    `ALTER TABLE`; `aplicar_migraciones` las backfillea con ese mismo
    campo único, calculado igual que `app.negocio.pagos._campo_saldo`
    (según PeriodoImputado contra el período actual), para que
    `modificar_pago`/`eliminar_pago` sigan revirtiéndolas exactamente
    igual que antes de este fix."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    id_profesional = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Lo Veci')"
    ).lastrowid
    # un pago contra el mes en curso y otro contra el mes anterior, ambos
    # cargados como quedaban ANTES de este fix (columnas nuevas en NULL)
    conn.execute(
        "INSERT INTO HistorialPagos (IdProfesional, Monto, PeriodoImputado) VALUES (?, -100, NULL)",
        (id_profesional,),
    )
    conn.execute(
        "INSERT INTO HistorialPagos (IdProfesional, Monto, PeriodoImputado) VALUES (?, -200, '2026-07')",
        (id_profesional,),
    )
    conn.commit()

    aplicar_migraciones(conn)

    pago_actual = conn.execute("SELECT * FROM HistorialPagos WHERE Monto = -100").fetchone()
    assert pago_actual["ImpactoSaldoAnterior"] == 0.0
    assert pago_actual["ImpactoSaldoActual"] == -100.0
    pago_anterior = conn.execute("SELECT * FROM HistorialPagos WHERE Monto = -200").fetchone()
    assert pago_anterior["ImpactoSaldoAnterior"] == -200.0
    assert pago_anterior["ImpactoSaldoActual"] == 0.0
    conn.close()


def test_aplicar_migraciones_backfillea_valor_aislada_con_el_del_consultorio_hoy(tmp_path):
    """Bug real (ver CLAUDE.md, "generación prematura de liquidación"):
    el monto de una aislada usaba siempre `Consultorio.ValorHoraAislada
    Actual` en vivo en vez de un valor congelado al tomarla. Una fila de
    ReservaAislada ya cargada antes de este fix recibe la columna nueva
    (ver `_COLUMNAS_NUEVAS`) en NULL con el `ALTER TABLE`; `aplicar_
    migraciones` la backfillea con el `ValorHoraAisladaActual` de HOY
    del consultorio — lo más parecido disponible (no hay forma de
    recuperar el valor histórico real), el mismo que ya venía usando el
    cálculo para esa fila hasta ahora, así que no le cambia el resultado
    a nada ya calculado."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Ramos 1')").lastrowid
    id_unidad = conn.execute(
        "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,)
    ).lastrowid
    id_consultorio = conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraAisladaActual) VALUES (?, 1, 750)",
        (id_unidad,),
    ).lastrowid
    id_profesional = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Lo Veci')"
    ).lastrowid
    id_reserva = conn.execute(
        "INSERT INTO ReservaAislada (IdProfesional, IdConsultorio, Fecha, HoraInicio, HoraFin) "
        "VALUES (?, ?, '2026-08-05', 9, 11)",
        (id_profesional, id_consultorio),
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)

    reserva = conn.execute("SELECT * FROM ReservaAislada WHERE IdReservaAislada = ?", (id_reserva,)).fetchone()
    assert reserva["ValorHoraAlMomentoDeLaReserva"] == 750.0
    conn.close()


def test_aplicar_migraciones_recalcula_valor_aislada_de_un_aumento_ya_aplicado(tmp_path):
    """Bug real reportado por la clienta (caso testigo A14, ver CLAUDE.md
    "Horas aisladas: bug real — una reserva agendada con anticipación
    no actualizaba su tarifa congelada al aplicar un aumento"): antes de
    que `confirmar_aumento` llamara a `recalcular_valor_aisladas_
    agendadas` en el momento, un aumento ya confirmado dejaba sus
    reservas aisladas agendadas con la tarifa vieja para siempre. Esta
    migración reconstruye la tarifa nueva (acá, como este es el ÚLTIMO
    aumento del consultorio, es la `ValorHoraAisladaActual` vigente HOY)
    y la aplica a toda reserva confirmada dentro del período del
    aumento o posterior."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Ramos 1')").lastrowid
    id_unidad = conn.execute(
        "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,)
    ).lastrowid
    id_consultorio = conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraAisladaActual) VALUES (?, 1, 5484)",
        (id_unidad,),
    ).lastrowid
    id_profesional = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('A', 'Suelves')"
    ).lastrowid
    # la reserva quedó con la tarifa VIEJA (la que tenía el consultorio
    # antes del aumento) congelada al crearla, antes de este fix
    id_reserva_diciembre = conn.execute(
        "INSERT INTO ReservaAislada (IdProfesional, IdConsultorio, Fecha, HoraInicio, HoraFin, "
        "ValorHoraAlMomentoDeLaReserva) VALUES (?, ?, '2026-12-01', 9, 11, 5273)",
        (id_profesional, id_consultorio),
    ).lastrowid
    id_reserva_octubre = conn.execute(
        "INSERT INTO ReservaAislada (IdProfesional, IdConsultorio, Fecha, HoraInicio, HoraFin, "
        "ValorHoraAlMomentoDeLaReserva) VALUES (?, ?, '2026-10-15', 9, 11, 5000)",
        (id_profesional, id_consultorio),
    ).lastrowid
    id_aumento = conn.execute(
        "INSERT INTO AumentoAplicado (Periodo, PorcentajeGeneral) VALUES ('2026-11', 4)"
    ).lastrowid
    conn.execute(
        "INSERT INTO AumentoAplicadoDetalle "
        "(IdAumento, IdConsultorio, ValorRegularActualPrevio, ValorRegularAnteriorPrevio, "
        "ValorAisladaActualPrevio, ValorAisladaAnteriorPrevio) VALUES (?, ?, 5273, 0, 5273, 0)",
        (id_aumento, id_consultorio),
    )
    conn.commit()

    aplicar_migraciones(conn)

    reserva_diciembre = conn.execute(
        "SELECT * FROM ReservaAislada WHERE IdReservaAislada = ?", (id_reserva_diciembre,)
    ).fetchone()
    assert reserva_diciembre["ValorHoraAlMomentoDeLaReserva"] == 5484.0
    # la de octubre es anterior al período del aumento (2026-11) — sigue
    # reflejando la tarifa vigente cuando efectivamente ocurrió
    reserva_octubre = conn.execute(
        "SELECT * FROM ReservaAislada WHERE IdReservaAislada = ?", (id_reserva_octubre,)
    ).fetchone()
    assert reserva_octubre["ValorHoraAlMomentoDeLaReserva"] == 5000.0
    conn.close()


def test_aplicar_migraciones_corrige_tambien_el_monto_de_la_liquidacion_de_un_r(tmp_path):
    """Bug real reportado por la clienta (caso testigo R2 Portillo, mismo
    hilo que A14): el PDF de la liquidación de un profesional R con
    reservas aisladas agendadas sufría EL MISMO bug — `calcular_
    liquidacion` lee el mismo `ValorHoraAlMomentoDeLaReserva` que
    `mensaje_detalle_reserva_aislada` (ambos vía `COALESCE(...,
    Consultorio.ValorHoraAisladaActual)`), así que una vez que la
    migración corrige esa columna, el monto de la liquidación también
    queda bien — no hace falta ningún cambio aparte en `liquidaciones.
    py`."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-12-15' WHERE IdConfiguracion = 1"
    )
    id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Ramos 1')").lastrowid
    id_unidad = conn.execute(
        "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,)
    ).lastrowid
    id_consultorio = conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraAisladaActual) VALUES (?, 1, 600)",
        (id_unidad,),
    ).lastrowid
    id_profesional = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Portillo')"
    ).lastrowid
    conn.execute(
        "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, VigenciaInicio) "
        "VALUES (?, ?, 'Lunes', 9, 11, '2026-01-01')",
        (id_profesional, id_consultorio),
    )
    conn.execute(
        "INSERT INTO ReservaAislada (IdProfesional, IdConsultorio, Fecha, HoraInicio, HoraFin, "
        "ValorHoraAlMomentoDeLaReserva) VALUES (?, ?, '2026-12-05', 9, 11, 500)",
        (id_profesional, id_consultorio),
    )
    id_aumento = conn.execute(
        "INSERT INTO AumentoAplicado (Periodo, PorcentajeGeneral) VALUES ('2026-12', 20)"
    ).lastrowid
    conn.execute(
        "INSERT INTO AumentoAplicadoDetalle "
        "(IdAumento, IdConsultorio, ValorRegularActualPrevio, ValorRegularAnteriorPrevio, "
        "ValorAisladaActualPrevio, ValorAisladaAnteriorPrevio) VALUES (?, ?, 500, 0, 500, 0)",
        (id_aumento, id_consultorio),
    )
    conn.commit()

    aplicar_migraciones(conn)

    from app.negocio.liquidaciones import calcular_liquidacion
    liquidacion = calcular_liquidacion(conn, id_profesional=id_profesional, periodo="2026-12")
    assert liquidacion.total_aisladas_mes_en_curso == pytest.approx(2 * 600)
    conn.close()


def test_aplicar_migraciones_con_dos_aumentos_usa_la_tarifa_intermedia_correcta(tmp_path):
    """Si hubo DOS aumentos sobre el mismo consultorio, una reserva
    fechada entre el primero y el segundo tiene que quedar con la
    tarifa que dejó el PRIMERO (no la del segundo, que todavía no
    estaba vigente en esa fecha) — se reconstruye a partir del `Valor
    AisladaActualPrevio` que guardó el segundo aumento (la tarifa que
    tenía el consultorio justo antes de aplicarse)."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Ramos 1')").lastrowid
    id_unidad = conn.execute(
        "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,)
    ).lastrowid
    id_consultorio = conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraAisladaActual) VALUES (?, 1, 600)",
        (id_unidad,),
    ).lastrowid
    id_profesional = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('A', 'Testigo')"
    ).lastrowid
    # la reserva de noviembre (entre el aumento de octubre y el de
    # diciembre) quedó congelada con 500 (la tarifa de antes de ambos)
    id_reserva_noviembre = conn.execute(
        "INSERT INTO ReservaAislada (IdProfesional, IdConsultorio, Fecha, HoraInicio, HoraFin, "
        "ValorHoraAlMomentoDeLaReserva) VALUES (?, ?, '2026-11-15', 9, 11, 500)",
        (id_profesional, id_consultorio),
    ).lastrowid
    id_aumento_octubre = conn.execute(
        "INSERT INTO AumentoAplicado (Periodo, PorcentajeGeneral) VALUES ('2026-10', 10)"
    ).lastrowid
    conn.execute(
        "INSERT INTO AumentoAplicadoDetalle "
        "(IdAumento, IdConsultorio, ValorRegularActualPrevio, ValorRegularAnteriorPrevio, "
        "ValorAisladaActualPrevio, ValorAisladaAnteriorPrevio) VALUES (?, ?, 500, 0, 500, 0)",
        (id_aumento_octubre, id_consultorio),
    )
    id_aumento_diciembre = conn.execute(
        "INSERT INTO AumentoAplicado (Periodo, PorcentajeGeneral) VALUES ('2026-12', 10)"
    ).lastrowid
    conn.execute(
        "INSERT INTO AumentoAplicadoDetalle "
        "(IdAumento, IdConsultorio, ValorRegularActualPrevio, ValorRegularAnteriorPrevio, "
        "ValorAisladaActualPrevio, ValorAisladaAnteriorPrevio) VALUES (?, ?, 550, 500, 550, 500)",
        (id_aumento_diciembre, id_consultorio),
    )
    conn.commit()

    aplicar_migraciones(conn)

    reserva = conn.execute(
        "SELECT * FROM ReservaAislada WHERE IdReservaAislada = ?", (id_reserva_noviembre,)
    ).fetchone()
    # la tarifa que dejó el aumento de octubre es 550 (el "previo" del
    # aumento de diciembre) — no 600 (la actual, de después de diciembre)
    assert reserva["ValorHoraAlMomentoDeLaReserva"] == 550.0
    conn.close()


def test_aplicar_migraciones_recalcula_valor_aislada_es_idempotente(tmp_path):
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Ramos 1')").lastrowid
    id_unidad = conn.execute(
        "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,)
    ).lastrowid
    id_consultorio = conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraAisladaActual) VALUES (?, 1, 5484)",
        (id_unidad,),
    ).lastrowid
    id_profesional = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('A', 'Suelves')"
    ).lastrowid
    id_reserva = conn.execute(
        "INSERT INTO ReservaAislada (IdProfesional, IdConsultorio, Fecha, HoraInicio, HoraFin, "
        "ValorHoraAlMomentoDeLaReserva) VALUES (?, ?, '2026-12-01', 9, 11, 5273)",
        (id_profesional, id_consultorio),
    ).lastrowid
    id_aumento = conn.execute(
        "INSERT INTO AumentoAplicado (Periodo, PorcentajeGeneral) VALUES ('2026-11', 4)"
    ).lastrowid
    conn.execute(
        "INSERT INTO AumentoAplicadoDetalle "
        "(IdAumento, IdConsultorio, ValorRegularActualPrevio, ValorRegularAnteriorPrevio, "
        "ValorAisladaActualPrevio, ValorAisladaAnteriorPrevio) VALUES (?, ?, 5273, 0, 5273, 0)",
        (id_aumento, id_consultorio),
    )
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    reserva = conn.execute("SELECT * FROM ReservaAislada WHERE IdReservaAislada = ?", (id_reserva,)).fetchone()
    assert reserva["ValorHoraAlMomentoDeLaReserva"] == 5484.0
    conn.close()


def test_aplicar_migraciones_no_backfillea_de_nuevo_un_pago_ya_migrado(tmp_path):
    """Idempotente: una fila que YA tiene sus columnas de impacto
    cargadas (ej. porque se creó después del fix, con un reparto real
    entre los dos campos) no se vuelve a tocar en el próximo arranque."""
    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)
    id_profesional = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Lo Veci')"
    ).lastrowid
    conn.execute(
        "INSERT INTO HistorialPagos (IdProfesional, Monto, ImpactoSaldoAnterior, ImpactoSaldoActual) "
        "VALUES (?, -3500, -1000, -2500)",
        (id_profesional,),
    )
    conn.commit()

    aplicar_migraciones(conn)

    pago = conn.execute("SELECT * FROM HistorialPagos WHERE Monto = -3500").fetchone()
    assert pago["ImpactoSaldoAnterior"] == -1000.0
    assert pago["ImpactoSaldoActual"] == -2500.0
    conn.close()


def test_aplicar_migraciones_agrega_recordatorio_mensajeria_a_base_vieja(tmp_path):
    """Simula una base creada antes del color bordó: EstadoMensajeriaPeriodo
    sin esa columna — confirma que aplicar_migraciones la agrega sola."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE EstadoMensajeriaPeriodo (IdEstadoMensajeria INTEGER PRIMARY KEY, "
        "IdProfesional INTEGER NOT NULL, Periodo TEXT NOT NULL, "
        "MensajePrevioGenerado INTEGER NOT NULL DEFAULT 0, MensajeAisladaGenerado INTEGER NOT NULL DEFAULT 0)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(EstadoMensajeriaPeriodo)").fetchall()}
    assert "RecordatorioMensajeriaGenerado" in columnas
    conn.close()


def test_aplicar_migraciones_agrega_fue_violeta_este_periodo_a_base_vieja(tmp_path):
    """Simula una base creada antes del marrón nuevo de R (plazo
    extendido resuelto, caso testigo R26 Amato): EstadoMensajeriaPeriodo
    sin esa columna — confirma que aplicar_migraciones la agrega sola."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE EstadoMensajeriaPeriodo (IdEstadoMensajeria INTEGER PRIMARY KEY, "
        "IdProfesional INTEGER NOT NULL, Periodo TEXT NOT NULL, "
        "MensajePrevioGenerado INTEGER NOT NULL DEFAULT 0, MensajeAisladaGenerado INTEGER NOT NULL DEFAULT 0, "
        "RecordatorioMensajeriaGenerado INTEGER NOT NULL DEFAULT 0)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(EstadoMensajeriaPeriodo)").fetchall()}
    assert "FueVioletaEstePeriodo" in columnas
    conn.close()


def test_aplicar_migraciones_agrega_tamano_de_escritorio_a_consultorio_viejo(tmp_path):
    """Simula una base creada antes de que existiera el tamaño del
    escritorio: Consultorio sin esas dos columnas — confirma que
    aplicar_migraciones las agrega solas."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE Consultorio (IdConsultorio INTEGER PRIMARY KEY, IdUnidad INTEGER NOT NULL, "
        "NumeroConsultorio INTEGER NOT NULL, TamanoClasificacion TEXT)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(Consultorio)").fetchall()}
    assert {"LargoEscritorio", "AnchoEscritorio"} <= columnas
    conn.close()


def test_aplicar_migraciones_agrega_columnas_de_reserva_extraordinaria_a_reserva_aislada_vieja(tmp_path):
    """Reserva extraordinaria (categoría A): una base vieja de
    ReservaAislada (sin EsExtraordinaria/ItemExtraordinario/
    MontoExtraordinario) gana las tres columnas solas, sin perder las
    filas ya cargadas."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE ReservaAislada (IdReservaAislada INTEGER PRIMARY KEY AUTOINCREMENT, "
        "IdProfesional INTEGER NOT NULL, IdConsultorio INTEGER NOT NULL, Fecha TEXT NOT NULL, "
        "HoraInicio REAL NOT NULL, HoraFin REAL NOT NULL, Estado TEXT NOT NULL DEFAULT 'Confirmada', "
        "AplicaRecargo INTEGER NOT NULL DEFAULT 0, EsReubicacion INTEGER NOT NULL DEFAULT 0, Observacion TEXT)"
    )
    conn.execute(
        "INSERT INTO ReservaAislada (IdProfesional, IdConsultorio, Fecha, HoraInicio, HoraFin) "
        "VALUES (1, 1, '2026-08-10', 10, 12)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(ReservaAislada)").fetchall()}
    assert {"EsExtraordinaria", "ItemExtraordinario", "MontoExtraordinario"} <= columnas
    fila = conn.execute("SELECT * FROM ReservaAislada").fetchone()
    assert fila["EsExtraordinaria"] == 0
    assert fila["Fecha"] == "2026-08-10"
    conn.close()


def test_base_nueva_tiene_las_tablas_de_seguridad(tmp_path):
    conn = init_database(tmp_path / "test.db")
    tablas = {
        f["name"] for f in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    }
    assert {"NivelAcceso", "Usuario", "HistorialContrasenas", "PermisoPantalla"} <= tablas
    conn.close()


def test_aplicar_migraciones_agrega_columnas_de_seguridad_a_configuracion_vieja(tmp_path):
    """Simula una base creada antes de la solapa Seguridad: Configuracion
    sin sus tres columnas nuevas — confirma que aplicar_migraciones las
    agrega solas."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE Configuracion (IdConfiguracion INTEGER PRIMARY KEY CHECK (IdConfiguracion = 1))")
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(Configuracion)").fetchall()}
    assert {"MinutosInactividadBloqueo", "ContrasenaMaestraHash", "ContrasenaMaestraSalt"} <= columnas
    conn.close()


def test_aplicar_migraciones_agrega_decimales_total_liquidacion_con_default_2(tmp_path):
    """Base vieja sin la columna: la recibe con el mismo default (2, "sin
    redondear") que ya traía CantidadDecimales, sin tocar el comportamiento
    de ninguna liquidación ya en uso."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE Configuracion (IdConfiguracion INTEGER PRIMARY KEY CHECK (IdConfiguracion = 1))")
    conn.execute("INSERT INTO Configuracion (IdConfiguracion) VALUES (1)")
    conn.commit()

    aplicar_migraciones(conn)

    valor = conn.execute(
        "SELECT DecimalesTotalLiquidacion FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()["DecimalesTotalLiquidacion"]
    assert valor == 2
    conn.close()


def test_aplicar_migraciones_ignora_tabla_que_no_existe_todavia(tmp_path):
    """Una base vieja de verdad puede no tener ni siquiera alguna de las
    tablas que ganaron columnas nuevas más adelante — no debería romper,
    solo salteársela (nada que migrarle todavía)."""
    conn = sqlite3.connect(tmp_path / "sin_tabla.db")
    conn.row_factory = sqlite3.Row
    aplicar_migraciones(conn)  # no debe lanzar excepción
    conn.close()


def test_aplicar_migraciones_agrega_la_columna_a_una_base_vieja(tmp_path):
    """Simula una base creada antes de que existiera la columna: la crea
    a mano sin ella (como si viniera de un schema.sql viejo) y confirma
    que aplicar_migraciones la agrega sola."""
    db_path = tmp_path / "vieja.db"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE Ausencia (IdAusencia INTEGER PRIMARY KEY, IdProfesional INTEGER NOT NULL, "
        "IdConsultorio INTEGER, FechaDesde TEXT NOT NULL, FechaHasta TEXT NOT NULL, Motivo TEXT, Observacion TEXT)"
    )
    conn.commit()
    columnas_antes = {f["name"] for f in conn.execute("PRAGMA table_info(Ausencia)").fetchall()}
    assert "IdReservaAislada" not in columnas_antes

    aplicar_migraciones(conn)

    columnas_despues = {f["name"] for f in conn.execute("PRAGMA table_info(Ausencia)").fetchall()}
    assert "IdReservaAislada" in columnas_despues
    conn.close()


def test_aplicar_migraciones_agrega_subtipo_a_cargo_especial_viejo_y_reclasifica_llave(tmp_path):
    """#42: una base vieja de CargoEspecial (sin Subtipo) gana la columna
    nueva, con el default 'Ítem libre' en TODAS las filas — pero la fila
    ligada a una llave (IdLlave no nulo) se reclasifica sola a 'Depósito
    de llave', la única reclasificación retroactiva posible con certeza."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE CargoEspecial (IdCargo INTEGER PRIMARY KEY, IdProfesional INTEGER NOT NULL, "
        "Tipo TEXT NOT NULL, Concepto TEXT NOT NULL, Monto REAL NOT NULL, Fecha TEXT, "
        "PeriodoImputado TEXT, IdLlave INTEGER, IdUnidad INTEGER, Observacion TEXT)"
    )
    conn.execute(
        "INSERT INTO CargoEspecial (IdProfesional, Tipo, Concepto, Monto, IdLlave) "
        "VALUES (1, 'Débito', 'Depósito llave 3', 5000, 7)"
    )
    conn.execute(
        "INSERT INTO CargoEspecial (IdProfesional, Tipo, Concepto, Monto, IdLlave) "
        "VALUES (1, 'Débito', 'Ajuste manual', 1000, NULL)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    filas = {r["Concepto"]: r["Subtipo"] for r in conn.execute("SELECT Concepto, Subtipo FROM CargoEspecial")}
    assert filas["Depósito llave 3"] == "Depósito de llave"
    assert filas["Ajuste manual"] == "Ítem libre"
    conn.close()


def test_aplicar_migraciones_agrega_consultorio_y_amplia_alcance_de_gasto_operativo_viejo(tmp_path):
    """Identificación de gasto por consultorio: una base vieja de
    GastoOperativo (CHECK de Alcance fijo a los tres valores originales,
    sin IdConsultorio) gana la columna nueva Y el CHECK ensanchado —
    SQLite no permite ensanchar un CHECK con ALTER TABLE, así que esto
    necesita el patrón de recrear la tabla (ver
    `_ampliar_alcance_gasto_a_consultorio`), no un simple ADD COLUMN."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE GastoOperativo (IdGasto INTEGER PRIMARY KEY AUTOINCREMENT, Periodo TEXT NOT NULL, "
        "Categoria TEXT, Concepto TEXT, Monto REAL NOT NULL, "
        "Alcance TEXT CHECK (Alcance IN ('Espacio general','Edificio','Unidad')), "
        "IdEdificio INTEGER, IdUnidad INTEGER, Origen TEXT, Observacion TEXT, "
        "CampoLibre1 TEXT, CampoLibre2 TEXT, CampoLibre3 TEXT)"
    )
    conn.execute(
        "INSERT INTO GastoOperativo (Periodo, Categoria, Concepto, Monto, Alcance, IdEdificio) "
        "VALUES ('2026-08', 'Limpieza', 'Limpieza edificio', 1000, 'Edificio', 3)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(GastoOperativo)").fetchall()}
    assert "IdConsultorio" in columnas
    fila = conn.execute("SELECT * FROM GastoOperativo WHERE Concepto = 'Limpieza edificio'").fetchone()
    assert fila["Monto"] == 1000
    assert fila["Alcance"] == "Edificio"
    assert fila["IdEdificio"] == 3
    assert fila["IdConsultorio"] is None
    # el CHECK ya admite 'Consultorio' — antes de la migración esto fallaba
    conn.execute(
        "INSERT INTO GastoOperativo (Periodo, Concepto, Monto, Alcance, IdConsultorio) "
        "VALUES ('2026-08', 'Pintura', 500, 'Consultorio', 9)"
    )
    conn.close()


def test_aplicar_migraciones_agrega_localidad_y_amplia_alcance_de_gasto_operativo_viejo(tmp_path):
    """"Gastos" de Balance del negocio (pedido explícito de la clienta):
    una base vieja de GastoOperativo (CHECK de Alcance con los cuatro
    valores de ANTES de sumar Localidad, sin IdLocalidad) gana la
    columna nueva Y el CHECK ensanchado — mismo patrón que la migración
    de Consultorio (`_ampliar_alcance_gasto_a_localidad`)."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE GastoOperativo (IdGasto INTEGER PRIMARY KEY AUTOINCREMENT, Periodo TEXT NOT NULL, "
        "Categoria TEXT, Concepto TEXT, Monto REAL NOT NULL, "
        "Alcance TEXT CHECK (Alcance IN ('Espacio general','Edificio','Unidad','Consultorio')), "
        "IdEdificio INTEGER, IdUnidad INTEGER, IdConsultorio INTEGER, Origen TEXT, Observacion TEXT, "
        "CampoLibre1 TEXT, CampoLibre2 TEXT, CampoLibre3 TEXT)"
    )
    conn.execute(
        "INSERT INTO GastoOperativo (Periodo, Categoria, Concepto, Monto, Alcance, IdEdificio) "
        "VALUES ('2026-08', 'Limpieza', 'Limpieza edificio', 1000, 'Edificio', 3)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(GastoOperativo)").fetchall()}
    assert "IdLocalidad" in columnas
    fila = conn.execute("SELECT * FROM GastoOperativo WHERE Concepto = 'Limpieza edificio'").fetchone()
    assert fila["Monto"] == 1000
    assert fila["Alcance"] == "Edificio"
    assert fila["IdEdificio"] == 3
    assert fila["IdLocalidad"] is None
    # el CHECK ya admite 'Localidad' — antes de la migración esto fallaba
    conn.execute(
        "INSERT INTO GastoOperativo (Periodo, Concepto, Monto, Alcance, IdLocalidad) "
        "VALUES ('2026-08', 'Publicidad', 500, 'Localidad', 7)"
    )
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_gasto_operativo(tmp_path):
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE GastoOperativo (IdGasto INTEGER PRIMARY KEY AUTOINCREMENT, Periodo TEXT NOT NULL, "
        "Categoria TEXT, Concepto TEXT, Monto REAL NOT NULL, "
        "Alcance TEXT CHECK (Alcance IN ('Espacio general','Edificio','Unidad')), "
        "IdEdificio INTEGER, IdUnidad INTEGER, Origen TEXT, Observacion TEXT, "
        "CampoLibre1 TEXT, CampoLibre2 TEXT, CampoLibre3 TEXT)"
    )
    conn.execute(
        "INSERT INTO GastoOperativo (Periodo, Concepto, Monto, Alcance) VALUES ('2026-08', 'Alquiler', 2000, "
        "'Espacio general')"
    )
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    filas = conn.execute("SELECT * FROM GastoOperativo").fetchall()
    assert len(filas) == 1
    assert filas[0]["Monto"] == 2000
    conn.close()


def test_aplicar_migraciones_repara_gastos_importados_huerfanos_de_concepto_duplicado_por_nombre(tmp_path):
    """Repara el daño real que hacía el bug de `sincronizar_gasto_
    operativo` antes de `IdConceptoControlPago` (ver CLAUDE.md, "Gastos"
    de Balance del negocio): dos conceptos con el mismo nombre
    ("Alquiler" del 9no "C" y del 15 "H") quedaban pisados en una sola
    fila de `GastoOperativo`. Simula ese estado ya dañado (una fila
    Importado sin la identidad nueva, como quedaba justo después del
    `ALTER TABLE` que la suma — ver `_agregar_id_concepto_control_pago_
    a_gasto`/`_corregir_gastos_importados_sin_identidad_de_concepto`) y
    confirma que `aplicar_migraciones` la borra y vuelve a sincronizar
    TODAS las instancias con importe cargado, una fila separada por
    concepto, con el Monto ACTUAL de cada instancia."""
    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad_1 = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='9no "C"')
    id_unidad_2 = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='15 "H"')
    id_concepto_1 = crear_concepto(conn, nombre="Alquiler", categoria="Ingresos", tipo_afectacion="Unidad", id_unidad=id_unidad_1)
    id_concepto_2 = crear_concepto(conn, nombre="Alquiler", categoria="Ingresos", tipo_afectacion="Unidad", id_unidad=id_unidad_2)
    generar_instancias_periodo(conn, "2026-11")
    repo_instancia = obtener_repositorio(conn, "InstanciaControlPago")
    instancia_1 = repo_instancia.listar(IdConcepto=id_concepto_1, Periodo="2026-11")[0]
    instancia_2 = repo_instancia.listar(IdConcepto=id_concepto_2, Periodo="2026-11")[0]
    # Carga el importe directo en la instancia (sin sincronizar todavía,
    # para simular el estado "ya dañado" a mano más abajo).
    repo_instancia.actualizar(instancia_1["IdInstancia"], Importe=1000)
    repo_instancia.actualizar(instancia_2["IdInstancia"], Importe=2000)
    conn.execute(
        "INSERT INTO GastoOperativo (Periodo, Categoria, Concepto, Monto, Alcance, IdUnidad, Origen) "
        "VALUES ('2026-11', 'Ingresos', 'Alquiler', 2000, 'Unidad', ?, 'Importado')",
        (id_unidad_2,),
    )
    conn.commit()
    assert len(obtener_repositorio(conn, "GastoOperativo").listar(Periodo="2026-11", Concepto="Alquiler")) == 1

    aplicar_migraciones(conn)

    gastos = obtener_repositorio(conn, "GastoOperativo").listar(Periodo="2026-11", Concepto="Alquiler")
    assert len(gastos) == 2
    montos_por_unidad = {g["IdUnidad"]: g["Monto"] for g in gastos}
    assert montos_por_unidad[id_unidad_1] == 1000
    assert montos_por_unidad[id_unidad_2] == 2000
    for g in gastos:
        assert g["IdConceptoControlPago"] is not None

    # Idempotente: ya no hay huérfanos, una segunda corrida no vuelve a tocar nada.
    aplicar_migraciones(conn)
    assert len(obtener_repositorio(conn, "GastoOperativo").listar(Periodo="2026-11", Concepto="Alquiler")) == 2
    conn.close()


def test_aplicar_migraciones_es_idempotente(tmp_path):
    conn = init_database(tmp_path / "test.db")
    aplicar_migraciones(conn)  # segunda vez, no debería fallar ni duplicar la columna
    columnas = [f["name"] for f in conn.execute("PRAGMA table_info(Ausencia)").fetchall()]
    assert columnas.count("IdReservaAislada") == 1
    conn.close()


def test_aplicar_migraciones_borra_historial_oferta_de_una_base_vieja(tmp_path):
    """Decisión de la clienta: no se guarda ningún historial de búsquedas
    de Oferta de consultorios — una base vieja que todavía tenga la
    tabla la pierde al abrirse con esta versión."""
    conn = init_database(tmp_path / "test.db")
    conn.execute(
        "CREATE TABLE HistorialOferta (IdHistorialOferta INTEGER PRIMARY KEY, "
        "IdProfesional INTEGER NOT NULL, FechaGeneracion TEXT NOT NULL, CriteriosJSON TEXT NOT NULL)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    tabla = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'HistorialOferta'"
    ).fetchone()
    assert tabla is None
    conn.close()


def test_aplicar_migraciones_reemplaza_panel_de_vidrio_por_placard(tmp_path):
    """Panel de vidrio/luz natural se saca como característica a cargar
    del consultorio; Placard ocupa su lugar (decisión de la clienta) —
    no es un simple cambio de nombre, así que el valor viejo no se
    traslada a la columna nueva."""
    conn = init_database(tmp_path / "test.db")
    conn.execute("ALTER TABLE Consultorio ADD COLUMN PanelVidrioLuzNatural INTEGER NOT NULL DEFAULT 0")
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(Consultorio)").fetchall()}
    assert "Placard" in columnas
    assert "PanelVidrioLuzNatural" not in columnas
    conn.close()


def test_aplicar_migraciones_saca_dias_antes_fin_mes_recordatorio_plan(tmp_path):
    """Quedó sin ningún lector al descartarse la vieja reactivación
    gris->rojo del Centro de mensajería — se saca de la base, sin tocar
    DiasAntesFinMesRecordatorioGeneral, la columna que sí se usa hoy."""
    conn = init_database(tmp_path / "test.db")
    conn.execute(
        "ALTER TABLE Configuracion ADD COLUMN DiasAntesFinMesRecordatorioPlan INTEGER NOT NULL DEFAULT 5"
    )
    conn.commit()

    aplicar_migraciones(conn)

    columnas = {f["name"] for f in conn.execute("PRAGMA table_info(Configuracion)").fetchall()}
    assert "DiasAntesFinMesRecordatorioPlan" not in columnas
    assert "DiasAntesFinMesRecordatorioGeneral" in columnas
    conn.close()


def test_aplicar_migraciones_normaliza_tamano_de_consultorio(tmp_path):
    """Consultorio.TamanoClasificacion pasó de texto libre a catálogo
    cerrado (Grande/Intermedio/Chico): una base vieja con mayúsculas
    distintas se corrige, y cualquier otro valor viejo se vacía — si no,
    el filtro de tamaño de Oferta de consultorios (que compara por
    igualdad exacta) nunca encontraría coincidencia con esos registros."""
    conn = init_database(tmp_path / "test.db")
    id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Ramos 1')").lastrowid
    id_unidad = conn.execute(
        "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,)
    ).lastrowid
    conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, TamanoClasificacion) VALUES (?, 1, 'grande')",
        (id_unidad,),
    )
    conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, TamanoClasificacion) VALUES (?, 2, 'Pequeño')",
        (id_unidad,),
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores = {
        f["NumeroConsultorio"]: f["TamanoClasificacion"]
        for f in conn.execute("SELECT NumeroConsultorio, TamanoClasificacion FROM Consultorio").fetchall()
    }
    assert valores[1] == "Grande"
    assert valores[2] is None
    conn.close()


def test_base_nueva_siembra_supervisor_general_via_seed_no_via_migracion(tmp_path):
    """Una base recién creada (sin `sembrar_valores_por_defecto` todavía)
    no debería recibir "Supervisor general" desde `aplicar_migraciones` —
    eso lo hace `app.db.seed.sembrar_niveles_acceso` más adelante. Si la
    migración insertara la fila acá, `NivelAcceso` dejaría de estar vacía
    y `sembrar_niveles_acceso` (que solo siembra si la tabla está vacía)
    nunca llegaría a cargar Administrador/Operador."""
    conn = init_database(tmp_path / "test.db")
    filas = conn.execute("SELECT Nombre FROM NivelAcceso").fetchall()
    assert filas == []
    conn.close()


def test_aplicar_migraciones_agrega_supervisor_general_a_base_ya_sembrada(tmp_path):
    """Simula una base ya en uso, con Administrador/Operador cargados
    (como si viniera de antes de sumar el tercer nivel) — confirma que
    aplicar_migraciones agrega la fila que falta."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE NivelAcceso (IdNivelAcceso INTEGER PRIMARY KEY, Nombre TEXT UNIQUE NOT NULL, "
        "Orden INTEGER NOT NULL, Activo INTEGER NOT NULL DEFAULT 1)"
    )
    conn.executemany(
        "INSERT INTO NivelAcceso (Nombre, Orden, Activo) VALUES (?, ?, 1)",
        [("Administrador", 100), ("Operador", 10)],
    )
    conn.commit()

    aplicar_migraciones(conn)

    filas = {f["Nombre"]: f["Orden"] for f in conn.execute("SELECT Nombre, Orden FROM NivelAcceso").fetchall()}
    assert filas == {"Supervisor general": 1000, "Administrador": 100, "Operador": 10}
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_supervisor_general(tmp_path):
    """Correr aplicar_migraciones dos veces sobre la misma base no debería
    duplicar la fila de Supervisor general."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE NivelAcceso (IdNivelAcceso INTEGER PRIMARY KEY, Nombre TEXT UNIQUE NOT NULL, "
        "Orden INTEGER NOT NULL, Activo INTEGER NOT NULL DEFAULT 1)"
    )
    conn.executemany(
        "INSERT INTO NivelAcceso (Nombre, Orden, Activo) VALUES (?, ?, 1)",
        [("Administrador", 100), ("Operador", 10)],
    )
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    cantidad = conn.execute(
        "SELECT COUNT(*) AS c FROM NivelAcceso WHERE Nombre = 'Supervisor general'"
    ).fetchone()["c"]
    assert cantidad == 1
    conn.close()


def test_base_nueva_siembra_listas_control_pagos_via_seed_no_via_migracion(tmp_path):
    """Bug real encontrado al revisar esto: `_precargar_listas_control_
    pagos` insertaba directo en una base RECIÉN creada (sin `sembrar_
    valores_por_defecto` todavía) — eso dejaba `ListasEditables` de
    estar vacía, y `sembrar_listas_editables` (que solo siembra con la
    tabla ENTERA vacía) se salteaba TODOS los demás tipos
    (`CondicionFiscal`, `MedioPago`, etc.), no solo los de este módulo.
    Confirmado acá que una base recién creada no recibe nada de la
    migración — eso lo hace `app.db.seed.sembrar_listas_editables` más
    adelante, con el resto de los tipos."""
    conn = init_database(tmp_path / "test.db")
    filas = conn.execute("SELECT * FROM ListasEditables").fetchall()
    assert filas == []
    conn.close()


def test_aplicar_migraciones_agrega_listas_control_pagos_a_base_ya_sembrada(tmp_path):
    """Simula una base ya en uso (con algo sembrado de antes, de
    cualquier tipo) — confirma que `aplicar_migraciones` agrega las
    categorías y medios de pago de Control de pagos que todavía no
    tenía, sin tocar lo que ya había."""
    conn = init_database(tmp_path / "vieja.db")
    conn.execute(
        "INSERT INTO ListasEditables (TipoLista, Valor, Activo, Orden) VALUES ('CondicionFiscal', 'Monotributo', 1, 0)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    categorias = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'CategoriaControlPagos'"
        ).fetchall()
    }
    medios = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'MedioPagoControlPagos'"
        ).fetchall()
    }
    assert "Servicios" in categorias and len(categorias) == 13
    assert "Pago manual" in medios and len(medios) == 9
    assert conn.execute(
        "SELECT COUNT(*) AS c FROM ListasEditables WHERE TipoLista = 'CondicionFiscal'"
    ).fetchone()["c"] == 1
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_listas_control_pagos(tmp_path):
    conn = init_database(tmp_path / "vieja.db")
    conn.execute(
        "INSERT INTO ListasEditables (TipoLista, Valor, Activo, Orden) VALUES ('CondicionFiscal', 'Monotributo', 1, 0)"
    )
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    cantidad = conn.execute(
        "SELECT COUNT(*) AS c FROM ListasEditables WHERE TipoLista = 'CategoriaControlPagos'"
    ).fetchone()["c"]
    assert cantidad == 13
    conn.close()


def test_aplicar_migraciones_agrega_relacion_facturacion_mensual_a_base_ya_sembrada(tmp_path):
    """Mismo criterio que las listas de Control de pagos: una base YA en
    uso (`ListasEditables` con algo sembrado de antes) recibe también la
    lista nueva "RelacionFacturacionMensual" (pedido explícito de la
    clienta: "Relación... o algo mas que surja de una lista editable")."""
    conn = init_database(tmp_path / "vieja.db")
    conn.execute(
        "INSERT INTO ListasEditables (TipoLista, Valor, Activo, Orden) VALUES ('CondicionFiscal', 'Monotributo', 1, 0)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'RelacionFacturacionMensual'"
        ).fetchall()
    }
    # Valores de la ronda original de "Facturación mensual" + los cuatro
    # agregados después para "Empresas y comercios"/"Obras sociales y
    # prepagas" (ver test_aplicar_migraciones_agrega_las_cuatro_
    # relaciones_nuevas_a_base_ya_sembrada, mismo mecanismo genérico) +
    # "Miembro de la familia" (ronda de "Personas de la familia") +
    # "Persona vinculada con la familia" (ronda de "Familia y personas
    # relacionadas") + "Inquilino" (ronda de la solapa "Inquilinos").
    assert valores == {
        "Profesional del espacio", "Paciente de Celeste", "Empresa vinculada", "Comercio vinculado",
        "Obra social vinculada a Celeste", "Prepaga vinculada a Celeste", "Miembro de la familia",
        "Persona vinculada con la familia", "Inquilino",
    }
    conn.close()


def test_aplicar_migraciones_agrega_tipo_inmueble_a_base_ya_sembrada(tmp_path):
    """Pedido explícito de la clienta: "Base de datos 'Inmuebles
    personales' — En la lista para marcar el tipo de inmueble poneme
    'Vivienda', 'Local comercial', 'Otro'" — mismo criterio que
    "RelacionFacturacionMensual" acá arriba: una base YA en uso recibe
    también esta lista nueva."""
    conn = init_database(tmp_path / "vieja.db")
    conn.execute(
        "INSERT INTO ListasEditables (TipoLista, Valor, Activo, Orden) VALUES ('CondicionFiscal', 'Monotributo', 1, 0)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'TipoInmueble'"
        ).fetchall()
    }
    assert valores == {"Vivienda", "Local comercial", "Otro"}
    conn.close()


def test_aplicar_migraciones_agrega_marcelo_banco_provincia_a_base_ya_sembrada(tmp_path):
    """Pedido explícito de la clienta: 'Agregar "Marcelo - CA Banco
    Provincia" como cuenta receptora' — mismo criterio que
    "RelacionFacturacionMensual"/"TipoInmueble": una base YA en uso
    recibe el valor nuevo sin perder los que ya tenía cargados."""
    conn = init_database(tmp_path / "vieja.db")
    conn.execute(
        "INSERT INTO ListasEditables (TipoLista, Valor, Activo, Orden) VALUES "
        "('CuentaReceptora', 'Celeste - CA Banco Macro', 1, 0)"
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'CuentaReceptora'"
        ).fetchall()
    }
    assert "Marcelo - CA Banco Provincia" in valores
    assert "Celeste - CA Banco Macro" in valores  # lo que ya tenía cargado no se pierde
    conn.close()


def test_aplicar_migraciones_ignora_nivel_acceso_que_no_existe_todavia(tmp_path):
    """Una base sin la tabla NivelAcceso (de antes de la solapa Seguridad)
    no debería romper — solo salteársela."""
    conn = sqlite3.connect(tmp_path / "sin_seguridad.db")
    conn.row_factory = sqlite3.Row
    aplicar_migraciones(conn)  # no debe lanzar excepción
    conn.close()


def test_base_nueva_tiene_ultimo_backup_propio_inicializado_en_el_siguiente_arranque(tmp_path):
    """Detección de base desactualizada (ver app.negocio.backup): la
    primera vez que corren las migraciones sobre una base recién creada,
    Configuracion todavía no tiene ninguna fila (la siembra default
    corre después, en app.db.seed) — no hay nada que inicializar
    todavía. En el siguiente arranque (próxima vez que se llama a
    aplicar_migraciones, ya con la fila sembrada) sí queda con un valor,
    no en NULL — "hasta donde se sabe, no hay ningún backup más nuevo
    que yo misma"."""
    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)
    aplicar_migraciones(conn)  # simula el siguiente arranque del programa

    valor = conn.execute(
        "SELECT UltimoBackupPropio FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()["UltimoBackupPropio"]
    assert valor is not None
    conn.close()


def test_aplicar_migraciones_inicializa_ultimo_backup_propio_en_base_vieja(tmp_path):
    """Una base de antes de este chequeo (sin la columna todavía) la
    recibe en NULL por el ALTER TABLE genérico — se inicializa sola a
    "ahora" en vez de quedar en blanco, para no disparar una alarma
    falsa el día de la actualización contra backups que ya estaban
    sincronizados de antes de que existiera este chequeo."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE Configuracion (IdConfiguracion INTEGER PRIMARY KEY)")
    conn.execute("INSERT INTO Configuracion (IdConfiguracion) VALUES (1)")
    conn.commit()

    aplicar_migraciones(conn)

    valor = conn.execute(
        "SELECT UltimoBackupPropio FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()["UltimoBackupPropio"]
    assert valor is not None
    conn.close()


def test_aplicar_migraciones_no_pisa_un_ultimo_backup_propio_ya_registrado(tmp_path):
    """Idempotencia: una vez que la columna tiene un valor real (un
    backup genuino ya generado o restaurado), correr las migraciones de
    nuevo no lo tiene que reemplazar por "ahora"."""
    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)
    conn.execute("UPDATE Configuracion SET UltimoBackupPropio = '2026-08-15T10:30:00' WHERE IdConfiguracion = 1")
    conn.commit()

    aplicar_migraciones(conn)

    valor = conn.execute(
        "SELECT UltimoBackupPropio FROM Configuracion WHERE IdConfiguracion = 1"
    ).fetchone()["UltimoBackupPropio"]
    assert valor == "2026-08-15T10:30:00"
    conn.close()


def test_aplicar_migraciones_quita_not_null_de_apellido_y_preserva_datos_y_fks(tmp_path):
    """Ronda "Ingreso de profesionales": una base vieja con `Apellido TEXT
    NOT NULL` (como quedó desde que se creó la tabla) pierde esa
    restricción sola — sin esto, la categoría "C" (que no exige
    Apellido del lado de la UI) tiraba un error de SQLite al guardar.
    Confirma además que los datos existentes, el autorreferenciado
    ProfesionalCabezaEquipo y una FK de OTRA tabla (HistorialCodigo)
    sobreviven intactos al recrear la tabla (ver
    `_permitir_profesional_sin_apellido`)."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        "CREATE TABLE Profesional (IdProfesional INTEGER PRIMARY KEY AUTOINCREMENT, "
        "CategoriaProfesional TEXT NOT NULL CHECK (CategoriaProfesional IN ('R','A','B','E','X','C')), "
        "IdCodigo TEXT, Apellido TEXT NOT NULL, NombrePila TEXT, "
        "ProfesionalCabezaEquipo INTEGER REFERENCES Profesional(IdProfesional), "
        "SaldoCuentaActual REAL NOT NULL DEFAULT 0, SaldoCuentaAnterior REAL NOT NULL DEFAULT 0)"
    )
    conn.execute(
        "CREATE TABLE HistorialCodigo (IdHistorialCodigo INTEGER PRIMARY KEY AUTOINCREMENT, "
        "IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional), "
        "CodigoAnterior TEXT, CodigoNuevo TEXT)"
    )
    id_r = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, IdCodigo, Apellido) VALUES ('R', 'R1', 'Cabeza')"
    ).lastrowid
    id_e = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, IdCodigo, Apellido, ProfesionalCabezaEquipo) "
        "VALUES ('E', 'E1', 'Del equipo', ?)", (id_r,),
    ).lastrowid
    conn.execute(
        "INSERT INTO HistorialCodigo (IdProfesional, CodigoAnterior, CodigoNuevo) VALUES (?, 'R7', 'R1')", (id_r,),
    )
    conn.commit()

    aplicar_migraciones(conn)

    # Ya no hace falta Apellido para guardar (el caso real: categoría "C").
    id_c = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, NombrePila) VALUES ('C', 'Juan')"
    ).lastrowid
    conn.commit()
    assert conn.execute(
        "SELECT Apellido FROM Profesional WHERE IdProfesional = ?", (id_c,)
    ).fetchone()["Apellido"] is None

    # Los datos y las dos FK (la autorreferenciada y la de HistorialCodigo) siguen intactos.
    cabeza = conn.execute("SELECT * FROM Profesional WHERE IdProfesional = ?", (id_r,)).fetchone()
    equipo = conn.execute("SELECT * FROM Profesional WHERE IdProfesional = ?", (id_e,)).fetchone()
    assert cabeza["Apellido"] == "Cabeza"
    assert equipo["ProfesionalCabezaEquipo"] == id_r
    historial = conn.execute("SELECT * FROM HistorialCodigo WHERE IdProfesional = ?", (id_r,)).fetchone()
    assert historial["CodigoNuevo"] == "R1"

    # La FK de HistorialCodigo sigue realmente activa contra la tabla nueva
    # (no apunta a una "Profesional_viejo" ya borrada) — intentar referenciar
    # un IdProfesional inexistente tiene que seguir rechazándose.
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO HistorialCodigo (IdProfesional, CodigoNuevo) VALUES (9999, 'X1')")
    conn.rollback()
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_apellido_de_profesional(tmp_path):
    conn = init_database(tmp_path / "test.db")
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, NombrePila) VALUES ('C', 'Juan')")
    conn.commit()

    aplicar_migraciones(conn)  # segunda vez, no debería fallar ni perder la fila

    filas = conn.execute("SELECT * FROM Profesional").fetchall()
    assert len(filas) == 1
    conn.close()


def test_aplicar_migraciones_no_rompe_con_datos_reales_y_transaccion_abierta(tmp_path):
    """Bug real reportado por la clienta al arrancar la última versión:
    "sqlite3.IntegrityError: FOREIGN KEY constraint failed" en
    `_permitir_profesional_sin_apellido`. Causa: `PRAGMA foreign_keys`
    es un no-op si se cambia en medio de una transacción, y a esta
    altura de `aplicar_migraciones` casi siempre HAY una transacción
    implícita abierta por algún `UPDATE`/`INSERT` anterior sin su
    propio `commit()` (ej. `_clasificar_subtipo_deposito_llave`) — en
    una base de prueba vacía nunca se notaba (sin filas, ninguna
    referencia rota llega a violar nada), pero con datos reales
    (HistorialCodigo, CargoEspecial, el autorreferenciado
    ProfesionalCabezaEquipo) sí. Este test reproduce el escenario real:
    base sembrada (`sembrar_valores_por_defecto`, que deja varias
    transacciones implícitas sin commitear antes de llegar a la
    migración) con el esquema viejo (`Apellido NOT NULL`) y datos
    reales entrelazados entre varias tablas."""
    from app.repositorio.registro import obtener_repositorio

    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)

    # Simula una base ya en uso, de antes de este cambio (Apellido NOT
    # NULL) — mismo patrón de recrear la tabla que usa la migración real.
    definicion = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'Profesional'").fetchone()["sql"]
    columnas = [f["name"] for f in conn.execute("PRAGMA table_info(Profesional)").fetchall()]
    columnas_sql = ", ".join(columnas)
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")
    conn.execute("ALTER TABLE Profesional RENAME TO Profesional_viejo")
    conn.execute(definicion.replace("Apellido TEXT", "Apellido TEXT NOT NULL", 1))
    conn.execute(f"INSERT INTO Profesional ({columnas_sql}) SELECT {columnas_sql} FROM Profesional_viejo")
    conn.execute("DROP TABLE Profesional_viejo")
    conn.commit()
    conn.execute("PRAGMA legacy_alter_table = OFF")
    conn.execute("PRAGMA foreign_keys = ON")

    repo = obtener_repositorio(conn, "Profesional")
    id_r = repo.crear(CategoriaProfesional="R", Apellido="Cabeza", IdCodigo="R1")
    id_e = repo.crear(CategoriaProfesional="E", Apellido="Equipo", ProfesionalCabezaEquipo=id_r, IdCodigo="E1")
    conn.execute(
        "INSERT INTO HistorialCodigo (IdProfesional, CodigoAnterior, CodigoNuevo, FechaCambio) "
        "VALUES (?, 'R0', 'R1', '2026-01-01')", (id_r,),
    )
    conn.execute(
        "INSERT INTO CargoEspecial (IdProfesional, Tipo, Concepto, Monto, Subtipo) "
        "VALUES (?, 'Débito', 'test', 100, 'Ítem libre')", (id_r,),
    )
    conn.commit()

    aplicar_migraciones(conn)  # tal cual arranca la app real — no debería lanzar IntegrityError

    assert "NOT NULL" not in conn.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'Profesional'"
    ).fetchone()["sql"].split("Apellido")[1].split(",")[0]
    assert conn.execute(
        "SELECT ProfesionalCabezaEquipo FROM Profesional WHERE IdProfesional = ?", (id_e,)
    ).fetchone()["ProfesionalCabezaEquipo"] == id_r
    assert conn.execute("SELECT COUNT(*) AS c FROM HistorialCodigo").fetchone()["c"] == 1
    assert conn.execute("SELECT COUNT(*) AS c FROM CargoEspecial").fetchone()["c"] == 1
    id_c = repo.crear(CategoriaProfesional="C", NombrePila="Juan")
    assert repo.obtener(id_c)["Apellido"] is None
    conn.close()


def test_base_nueva_no_invierte_dia_profesion(tmp_path):
    """Pedido de la clienta: `Profesion.DiaProfesion` pasa de MM-DD a
    DD-MM — una base nueva ya nace con `FormatoDiaProfesionInvertido=1`
    (ver schema.sql), nunca tuvo el formato viejo, así que no hay nada
    para invertir."""
    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)
    assert (
        conn.execute(
            "SELECT FormatoDiaProfesionInvertido FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()["FormatoDiaProfesionInvertido"]
        == 1
    )
    conn.close()


def test_aplicar_migraciones_invierte_dia_profesion_de_mm_dd_a_dd_mm_en_base_vieja(tmp_path):
    """Simula una base ya en uso con `Profesion.DiaProfesion` cargado en
    el formato VIEJO (MM-DD, ej. "10-13" para el 13 de octubre) —
    confirma que aplicar_migraciones lo invierte a DD-MM una sola vez,
    preservando el None de una profesión sin el dato cargado."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE Configuracion (IdConfiguracion INTEGER PRIMARY KEY CHECK (IdConfiguracion = 1))")
    conn.execute("INSERT INTO Configuracion (IdConfiguracion) VALUES (1)")
    conn.execute("CREATE TABLE Profesion (IdProfesion INTEGER PRIMARY KEY, Nombre TEXT NOT NULL, DiaProfesion TEXT)")
    conn.executemany(
        "INSERT INTO Profesion (Nombre, DiaProfesion) VALUES (?, ?)",
        [("Psicología", "10-13"), ("Nutrición", "06-20"), ("Coaching", None)],
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores = {f["Nombre"]: f["DiaProfesion"] for f in conn.execute("SELECT Nombre, DiaProfesion FROM Profesion")}
    assert valores == {"Psicología": "13-10", "Nutrición": "20-06", "Coaching": None}
    assert (
        conn.execute(
            "SELECT FormatoDiaProfesionInvertido FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()["FormatoDiaProfesionInvertido"]
        == 1
    )
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_dia_profesion(tmp_path):
    """Correr aplicar_migraciones dos veces no debe volver a invertir (y
    así deshacer la corrección) un valor ya migrado."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE Configuracion (IdConfiguracion INTEGER PRIMARY KEY CHECK (IdConfiguracion = 1))")
    conn.execute("INSERT INTO Configuracion (IdConfiguracion) VALUES (1)")
    conn.execute("CREATE TABLE Profesion (IdProfesion INTEGER PRIMARY KEY, Nombre TEXT NOT NULL, DiaProfesion TEXT)")
    conn.execute("INSERT INTO Profesion (Nombre, DiaProfesion) VALUES ('Psicología', '10-13')")
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    assert (
        conn.execute("SELECT DiaProfesion FROM Profesion WHERE Nombre = 'Psicología'").fetchone()["DiaProfesion"]
        == "13-10"
    )
    conn.close()


def test_aplicar_migraciones_sin_tabla_configuracion_no_rompe(tmp_path):
    conn = sqlite3.connect(tmp_path / "sin_configuracion.db")
    conn.row_factory = sqlite3.Row
    aplicar_migraciones(conn)  # no debe lanzar excepción
    conn.close()


def test_aplicar_migraciones_renombra_medio_pago_y_cuenta_receptora_en_base_vieja(tmp_path):
    """Pedido explícito de la clienta ("Listas editables"): los valores
    de Medio de pago/Cuenta receptora pasan a empezar con el nombre de
    la persona. Una base vieja tiene los valores ANTERIORES tanto en
    `ListasEditables` (lo que ofrece el combo) como ya escritos en
    `HistorialPagos` de pagos reales ya registrados (texto plano, no una
    referencia a `ListasEditables`) — las dos tienen que quedar
    actualizadas, si no un pago viejo mostraría un medio de pago/cuenta
    que ya no existe en el catálogo."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    # Deshace el seed (ya con los valores nuevos) para simular una base
    # vieja, todavía con los valores ANTERIORES.
    for valor_nuevo, valor_viejo in (
        ("Celeste - Transferencia a cta propia", "Transferencia a cta Celeste"),
        ("Marcelo - Transferencia a cta propia", "Transferencia a cta Marcelo"),
        ("Celeste - CA Banco Macro", "CA Banco Macro - Celeste"),
        ("Marcelo - CA Banco Hipotecario", "CA Banco Hipotecario - Marcelo"),
        ("Marcelo - CA Banco Patagonia", "CA Banco Patagonia - Marcelo"),
    ):
        conn.execute("UPDATE ListasEditables SET Valor = ? WHERE Valor = ?", (valor_viejo, valor_nuevo))
    id_profesional = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Lo Veci')"
    ).lastrowid
    conn.execute(
        "INSERT INTO HistorialPagos (IdProfesional, Monto, MedioPago, CuentaReceptora) VALUES (?, -100, "
        "'Transferencia a cta Celeste', 'CA Banco Macro - Celeste')",
        (id_profesional,),
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores_lista = {
        (f["TipoLista"], f["Valor"])
        for f in conn.execute(
            "SELECT TipoLista, Valor FROM ListasEditables WHERE TipoLista IN ('MedioPago', 'CuentaReceptora')"
        ).fetchall()
    }
    assert ("MedioPago", "Celeste - Transferencia a cta propia") in valores_lista
    assert ("MedioPago", "Marcelo - Transferencia a cta propia") in valores_lista
    assert ("CuentaReceptora", "Celeste - CA Banco Macro") in valores_lista
    assert ("CuentaReceptora", "Marcelo - CA Banco Hipotecario") in valores_lista
    assert ("CuentaReceptora", "Marcelo - CA Banco Patagonia") in valores_lista
    assert not any(valor.startswith("Transferencia a cta") or valor.startswith("CA Banco") for _, valor in valores_lista)

    pago = conn.execute("SELECT MedioPago, CuentaReceptora FROM HistorialPagos WHERE Monto = -100").fetchone()
    assert pago["MedioPago"] == "Celeste - Transferencia a cta propia"
    assert pago["CuentaReceptora"] == "Celeste - CA Banco Macro"
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_medio_pago_y_cuenta_receptora(tmp_path):
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "UPDATE ListasEditables SET Valor = 'Transferencia a cta Celeste' "
        "WHERE Valor = 'Celeste - Transferencia a cta propia'"
    )
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    valores = {
        f["Valor"] for f in conn.execute("SELECT Valor FROM ListasEditables WHERE TipoLista = 'MedioPago'").fetchall()
    }
    assert "Celeste - Transferencia a cta propia" in valores
    assert "Transferencia a cta Celeste" not in valores
    conn.close()


def test_aplicar_migraciones_renombra_relacion_paciente_de_celeste_en_base_vieja(tmp_path):
    """Pedido explícito de la clienta: la Relación "Paciente de mi
    mujer" pasa a llamarse "Paciente de Celeste" — una base vieja tiene
    el valor ANTERIOR tanto en `ListasEditables` (lo que ofrece el
    combo) como ya escrito en `PersonaFamilia.Relacion`/`RegistroFactura
    cionMensual.Relacion` de registros reales ya cargados (texto plano,
    ninguna de las dos es una referencia a `ListasEditables`) — las tres
    tienen que quedar actualizadas."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "UPDATE ListasEditables SET Valor = 'Paciente de mi mujer' WHERE Valor = 'Paciente de Celeste'"
    )
    id_persona = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Myrian Castro', 'Paciente de mi mujer')"
    ).lastrowid
    conn.execute(
        "INSERT INTO RegistroFacturacionMensual "
        "(Fecha, NombreCompleto, Relacion, Importe, Estado) VALUES "
        "('2026-09-10', 'Myrian Castro', 'Paciente de mi mujer', 15000, 'Pendiente')"
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores_lista = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'RelacionFacturacionMensual'"
        ).fetchall()
    }
    assert valores_lista == {
        "Profesional del espacio", "Paciente de Celeste", "Empresa vinculada", "Comercio vinculado",
        "Obra social vinculada a Celeste", "Prepaga vinculada a Celeste", "Miembro de la familia",
        "Persona vinculada con la familia", "Inquilino",
    }
    persona = conn.execute("SELECT Relacion FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_persona,)).fetchone()
    assert persona["Relacion"] == "Paciente de Celeste"
    registro = conn.execute("SELECT Relacion FROM RegistroFacturacionMensual").fetchone()
    assert registro["Relacion"] == "Paciente de Celeste"
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_relacion_paciente_de_celeste(tmp_path):
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "UPDATE ListasEditables SET Valor = 'Paciente de mi mujer' WHERE Valor = 'Paciente de Celeste'"
    )
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    valores = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'RelacionFacturacionMensual'"
        ).fetchall()
    }
    assert "Paciente de Celeste" in valores
    assert "Paciente de mi mujer" not in valores
    conn.close()


# ------------------------------------------------------- CUIT con guiones

def test_aplicar_migraciones_formatea_cuits_ya_guardados_sin_guiones(tmp_path):
    """Pedido explícito de la clienta: el CUIT pasa a guardarse con
    guiones ("XX-XXXXXXXX-X") — cualquiera ya guardado SIN guiones (el
    criterio de antes de esta ronda) se reformatea una sola vez."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_prof = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido, CUIT) VALUES ('R', 'Gómez', '20123456789')"
    ).lastrowid
    id_persona = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, CUIT) VALUES ('Obra Social X', '27123456783')"
    ).lastrowid
    conn.execute(
        "INSERT INTO RegistroFacturacionMensual (Fecha, NombreCompleto, CUIT, Importe, Estado) "
        "VALUES ('2026-09-10', 'Juan Pérez', '30123456785', 1000, 'Pendiente')"
    )
    conn.commit()

    aplicar_migraciones(conn)

    assert conn.execute(
        "SELECT CUIT FROM Profesional WHERE IdProfesional = ?", (id_prof,),
    ).fetchone()["CUIT"] == "20-12345678-9"
    assert conn.execute(
        "SELECT CUIT FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_persona,),
    ).fetchone()["CUIT"] == "27-12345678-3"
    assert conn.execute(
        "SELECT CUIT FROM RegistroFacturacionMensual",
    ).fetchone()["CUIT"] == "30-12345678-5"
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_cuit_con_guiones(tmp_path):
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_prof = conn.execute(
        "INSERT INTO Profesional (CategoriaProfesional, Apellido, CUIT) VALUES ('R', 'Gómez', '20123456789')"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    assert conn.execute(
        "SELECT CUIT FROM Profesional WHERE IdProfesional = ?", (id_prof,),
    ).fetchone()["CUIT"] == "20-12345678-9"
    conn.close()


# ----------------------------------------------- Control de pagos: "Disponible para afectación"

def test_aplicar_migraciones_marca_disponible_para_afectacion_a_personas_ya_usadas(tmp_path):
    """Pedido explícito de la clienta: "a una persona que es un
    paciente de Celeste... no tendría que ofrecerme asignarle alguna
    afectación" — una base vieja con un Concepto YA apuntando a una
    PersonaFamilia (típicamente Marcelo/Celeste) no puede perder esa
    Afectación ya cargada."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_marcelo = conn.execute("INSERT INTO PersonaFamilia (Nombre) VALUES ('Marcelo')").lastrowid
    id_paciente = conn.execute("INSERT INTO PersonaFamilia (Nombre) VALUES ('Paciente de Celeste')").lastrowid
    conn.execute(
        "INSERT INTO ConceptoControlPago (Nombre, TipoAfectacion, IdPersonaFamilia) "
        "VALUES ('Monotributo Marcelo', 'Persona', ?)", (id_marcelo,),
    )
    conn.commit()

    aplicar_migraciones(conn)

    marcelo = conn.execute(
        "SELECT DisponibleParaAfectacion FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_marcelo,),
    ).fetchone()
    paciente = conn.execute(
        "SELECT DisponibleParaAfectacion FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_paciente,),
    ).fetchone()
    assert marcelo["DisponibleParaAfectacion"] == 1
    assert paciente["DisponibleParaAfectacion"] == 0
    conn.close()


# ----------------------------------------- PersonaFamilia.Categoria (nuevos catálogos)

def test_aplicar_migraciones_clasifica_pacientes_de_celeste_por_relacion(tmp_path):
    """Pedido explícito de la clienta: "Me gustaría dividir el catalogo
    de personas en dos... A donde quedan 'Marcelo' y 'Celeste' vamos a
    dejarlo como 'Personas de la familia', y adonde están los pacientes
    de Celeste otro catálogo que diga 'Pacientes de Celeste'" — una
    base vieja con filas ya cargadas no tiene ninguna columna
    `Categoria` todavía (nace con el default 'Personas de la familia',
    ver `_COLUMNAS_NUEVAS`); el único criterio real disponible para
    reclasificar las que son pacientes de Celeste es su `Relacion` ya
    guardada."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_marcelo = conn.execute("INSERT INTO PersonaFamilia (Nombre) VALUES ('Marcelo')").lastrowid
    id_celeste = conn.execute("INSERT INTO PersonaFamilia (Nombre) VALUES ('Celeste')").lastrowid
    id_paciente = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Noelia Bagnato', 'Paciente de Celeste')"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)

    assert conn.execute(
        "SELECT Categoria FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_marcelo,),
    ).fetchone()["Categoria"] == "Personas de la familia"
    assert conn.execute(
        "SELECT Categoria FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_celeste,),
    ).fetchone()["Categoria"] == "Personas de la familia"
    assert conn.execute(
        "SELECT Categoria FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_paciente,),
    ).fetchone()["Categoria"] == "Pacientes de Celeste"
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_categoria_persona_familia(tmp_path):
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_paciente = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Noelia Bagnato', 'Paciente de Celeste')"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    assert conn.execute(
        "SELECT Categoria FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_paciente,),
    ).fetchone()["Categoria"] == "Pacientes de Celeste"
    conn.close()


def test_aplicar_migraciones_clasifica_las_otras_tres_categorias_por_relacion(tmp_path):
    """Generalización de la migración de arriba (ronda posterior, al
    corregir el bug real de "Agregar a la base" nunca seteando
    `Categoria`): antes solo reclasificaba 'Paciente de Celeste' — una
    fila con Relacion='Empresa vinculada'/'Comercio vinculado'/'Obra
    social vinculada a Celeste'/'Prepaga vinculada a Celeste' cargada
    ANTES del fix del diálogo (o directamente a mano en la base) se
    hubiera quedado en 'Personas de la familia' para siempre."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_empresa = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Comercio X', 'Empresa vinculada')"
    ).lastrowid
    id_comercio = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Comercio Y', 'Comercio vinculado')"
    ).lastrowid
    id_obra_social = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Obra Social Z', 'Obra social vinculada a Celeste')"
    ).lastrowid
    id_prepaga = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Prepaga W', 'Prepaga vinculada a Celeste')"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)

    categorias = {
        fila["IdPersonaFamilia"]: fila["Categoria"]
        for fila in conn.execute("SELECT IdPersonaFamilia, Categoria FROM PersonaFamilia").fetchall()
    }
    assert categorias[id_empresa] == "Empresas y comercios"
    assert categorias[id_comercio] == "Empresas y comercios"
    assert categorias[id_obra_social] == "Obras sociales y prepagas"
    assert categorias[id_prepaga] == "Obras sociales y prepagas"
    conn.close()


def test_aplicar_migraciones_clasifica_inquilinos_por_relacion(tmp_path):
    """Pedido explícito de la clienta (Base de datos, nueva solapa
    "Inquilinos"): "La relación que se tiene que agregar es
    'Inquilino'" — sumar `"Inquilino": "Inquilinos"` a `CATEGORIAS_
    POR_RELACION` (`app/negocio/facturacion_mensual.py`) extiende esta
    migración, ya generalizada, sin ningún código nuevo acá."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_inquilino = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Guanco Leonardo Nicolás', 'Inquilino')"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)

    categoria = conn.execute(
        "SELECT Categoria FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_inquilino,),
    ).fetchone()["Categoria"]
    assert categoria == "Inquilinos"
    conn.close()


def test_aplicar_migraciones_no_pisa_la_relacion_de_una_fila_ya_reclasificada(tmp_path):
    """Bug latente ya corregido: `_agregar_relacion_miembro_de_la_
    familia` pisaba Relacion='Miembro de la familia' en CUALQUIER fila
    que siguiera viendo Categoria='Personas de la familia' en el momento
    en que corre — antes de generalizar la reclasificación de arriba,
    una fila con Relacion='Empresa vinculada' (que no tenía ninguna
    migración que la sacara de 'Personas de la familia') se la hubiera
    pisado por error. Generalizar `_clasificar_categoria_persona_
    familia` (que corre ANTES, mismo `aplicar_migraciones`) para las
    cuatro relaciones cierra ese hueco: para cuando corre la de
    "Miembro de la familia", esta fila ya se movió de categoría y
    queda afuera de su WHERE."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_empresa = conn.execute(
        "INSERT INTO PersonaFamilia (Nombre, Relacion) VALUES ('Comercio X', 'Empresa vinculada')"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)

    fila = conn.execute(
        "SELECT Categoria, Relacion FROM PersonaFamilia WHERE IdPersonaFamilia = ?", (id_empresa,),
    ).fetchone()
    assert fila["Categoria"] == "Empresas y comercios"
    assert fila["Relacion"] == "Empresa vinculada"
    conn.close()


def test_aplicar_migraciones_agrega_las_cuatro_relaciones_nuevas_a_base_ya_sembrada(tmp_path):
    """Pedido explícito de la clienta, al agregar "Empresas y
    comercios"/"Obras sociales y prepagas": "Se agregan cuatro nuevas
    relaciones, 'Empresa vinculada', 'Comercio vinculado', 'Obra social
    vinculada a Celeste', 'Prepaga vinculada a Celeste'" — mismo
    mecanismo genérico ya existente (`_precargar_listas_control_pagos`)
    que sincroniza `LISTAS_EDITABLES["RelacionFacturacionMensual"]`
    contra una base ya sembrada."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "DELETE FROM ListasEditables WHERE TipoLista = 'RelacionFacturacionMensual' AND Valor IN "
        "('Empresa vinculada', 'Comercio vinculado', 'Obra social vinculada a Celeste', 'Prepaga vinculada a Celeste')"
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'RelacionFacturacionMensual'"
        ).fetchall()
    }
    assert {
        "Empresa vinculada", "Comercio vinculado", "Obra social vinculada a Celeste", "Prepaga vinculada a Celeste",
    } <= valores
    conn.close()


def test_aplicar_migraciones_agrega_persona_vinculada_con_la_familia_a_base_ya_sembrada(tmp_path):
    """Pedido explícito de la clienta: "Agregar una relación, 'Persona
    vinculada con la familia', aplica a este catálogo unicamente"
    (catálogo "Familia y personas relacionadas", ex "Personas de la
    familia") — mismo mecanismo genérico que el resto de las
    relaciones nuevas."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "DELETE FROM ListasEditables WHERE TipoLista = 'RelacionFacturacionMensual' "
        "AND Valor = 'Persona vinculada con la familia'"
    )
    conn.commit()

    aplicar_migraciones(conn)

    valores = {
        f["Valor"] for f in conn.execute(
            "SELECT Valor FROM ListasEditables WHERE TipoLista = 'RelacionFacturacionMensual'"
        ).fetchall()
    }
    assert "Persona vinculada con la familia" in valores
    conn.close()


# --------------------------------------------------------------- reversión de "saldos cruzados"
#
# Pedido explícito de la clienta (ver CLAUDE.md, caso Vanesa Moreno): la
# corrección retroactiva `reconciliar_saldos_cruzados` de una ronda
# anterior (que fusionaba Anterior/Actual cuando un campo en deuda tenía
# en el OTRO un crédito que ya la cubría) quedó mal — destruía la
# separación real entre "lo que se arrastra de antes" y "lo que pasó
# este período". `_revertir_correccion_saldos_cruzados` deshace, en cada
# arranque, cualquier ajuste sintético que esa corrección ya haya
# generado.

def test_aplicar_migraciones_revierte_un_ajuste_de_saldos_cruzados_ya_generado(tmp_path):
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Moreno", SaldoCuentaAnterior=-396, SaldoCuentaActual=207,
    )
    # Simula el ajuste sintético que generaba `reconciliar_saldos_cruzados`
    # en una ronda anterior: neteó el crédito de Actual (207) contra la
    # deuda de Anterior (-396 era en rigor un crédito en este caso — se
    # arma el escenario real, deuda en Anterior y crédito en Actual que
    # la cubre por completo) y dejó su movimiento con los deltas exactos.
    obtener_repositorio(conn, "Profesional").actualizar(
        id_profesional, SaldoCuentaAnterior=0, SaldoCuentaActual=-189,
    )
    conn.execute(
        "INSERT INTO HistorialPagos "
        "(IdProfesional, Fecha, Monto, FechaHoraCarga, EsAjuste, Observacion, "
        "SaldoAnterior, SaldoNuevo, RegistroModificado, ImpactoSaldoAnterior, ImpactoSaldoActual) "
        "VALUES (?, '2026-11-01', 0.0, '2026-11-01T00:00:00', 1, "
        "'Corrección automática de saldos cruzados entre período anterior y actual (bug ya corregido): "
        "saldo período anterior -396.00 -> 0.00, saldo período actual 207.00 -> -189.00.', "
        "-189, -189, 0, 396, -396)",
        (id_profesional,),
    )
    conn.commit()

    aplicar_migraciones(conn)

    actualizado = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert actualizado["SaldoCuentaAnterior"] == pytest.approx(-396)
    assert actualizado["SaldoCuentaActual"] == pytest.approx(207)
    assert obtener_repositorio(conn, "HistorialPagos").listar(IdProfesional=id_profesional) == []
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_reversion_de_saldos_cruzados(tmp_path):
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Moreno", SaldoCuentaAnterior=0, SaldoCuentaActual=-189,
    )
    conn.execute(
        "INSERT INTO HistorialPagos "
        "(IdProfesional, Fecha, Monto, FechaHoraCarga, EsAjuste, Observacion, "
        "SaldoAnterior, SaldoNuevo, RegistroModificado, ImpactoSaldoAnterior, ImpactoSaldoActual) "
        "VALUES (?, '2026-11-01', 0.0, '2026-11-01T00:00:00', 1, "
        "'Corrección automática de saldos cruzados entre período anterior y actual (bug ya corregido): x', "
        "-189, -189, 0, 396, -396)",
        (id_profesional,),
    )
    conn.commit()

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)  # segunda vuelta: ya no queda ningún ajuste para revertir, no rompe nada

    actualizado = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert actualizado["SaldoCuentaAnterior"] == pytest.approx(-396)
    assert actualizado["SaldoCuentaActual"] == pytest.approx(207)
    conn.close()


def test_aplicar_migraciones_no_toca_un_ajuste_manual_que_no_es_de_saldos_cruzados(tmp_path):
    """Solo se revierten los ajustes sintéticos que generaba la
    reconciliación retirada (identificados por su `Observacion` exacta)
    — un ajuste manual cualquiera, aunque tenga `EsAjuste=1`, no se
    toca."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Moreno", SaldoCuentaAnterior=100, SaldoCuentaActual=200,
    )
    conn.execute(
        "INSERT INTO HistorialPagos "
        "(IdProfesional, Fecha, Monto, FechaHoraCarga, EsAjuste, Observacion, "
        "SaldoAnterior, SaldoNuevo, RegistroModificado, ImpactoSaldoAnterior, ImpactoSaldoActual) "
        "VALUES (?, '2026-11-01', 50.0, '2026-11-01T00:00:00', 1, 'Ajuste manual cualquiera', "
        "300, 350, 0, 0, 50)",
        (id_profesional,),
    )
    conn.commit()

    aplicar_migraciones(conn)

    actualizado = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert actualizado["SaldoCuentaAnterior"] == pytest.approx(100)
    assert actualizado["SaldoCuentaActual"] == pytest.approx(200)
    assert len(obtener_repositorio(conn, "HistorialPagos").listar(IdProfesional=id_profesional)) == 1
    conn.close()


# ----------------------------- ConceptoAFacturar default ('Servicios período {mm-yyyy}')

def test_aplicar_migraciones_fija_concepto_a_facturar_default_para_todos(tmp_path):
    """Pedido explícito de la clienta: "Los conceptos a facturar en
    todos los profesionales del sistema, los que ya están y los que se
    van a agregar, tienen que tener el siguiente texto: 'Servicios
    período {mm-yyyy}'... Para los pacientes de Celeste 'Servicios
    período {mm-yyyy}'" — confirmado contra la base real adjuntada: se
    pisa cualquier valor ya cargado (incluido uno de prueba tipo "Hola
    a todos"), no solo los que están en blanco."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_sin_concepto = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Sin concepto")
    id_con_concepto = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Con concepto", ConceptoAFacturar="Hola a todos",
    )
    id_persona = obtener_repositorio(conn, "PersonaFamilia").crear(Nombre="Alguien")

    aplicar_migraciones(conn)

    for id_profesional in (id_sin_concepto, id_con_concepto):
        profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
        assert profesional["ConceptoAFacturar"] == "Servicios período {mm-yyyy}"
    persona = obtener_repositorio(conn, "PersonaFamilia").obtener(id_persona)
    assert persona["ConceptoAFacturar"] == "Servicios período {mm-yyyy}"
    conn.close()


def test_aplicar_migraciones_no_pisa_una_personalizacion_posterior_del_concepto(tmp_path):
    """Bug evitado a propósito: a diferencia de `PeriodoAListar`
    (todavía nadie pidió variarlo por fila, así que se re-aplica en
    cada arranque sin problema), la clienta documentó explícitamente
    que de acá en más va a personalizar el concepto caso por caso
    ("Luego obviamente voy haciendo los cambios puntuales caso por
    caso") — esa personalización tiene que sobrevivir a que vuelva a
    cerrar y abrir el sistema. `Configuracion.ConceptoAFacturarInicializado`
    gatilla que la carga pareja corra UNA SOLA VEZ."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Alguien")

    aplicar_migraciones(conn)  # primer arranque: carga pareja
    obtener_repositorio(conn, "Profesional").actualizar(
        id_profesional, ConceptoAFacturar="Concepto personalizado para este profesional",
    )
    aplicar_migraciones(conn)  # segundo arranque: ya no debe tocar nada

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert profesional["ConceptoAFacturar"] == "Concepto personalizado para este profesional"
    conn.close()


def test_aplicar_migraciones_sin_tabla_configuracion_no_rompe_el_concepto_a_facturar(tmp_path):
    """Mismo criterio de robustez que el resto de las migraciones de
    este módulo contra una base MUY vieja sin la tabla `Configuracion`
    todavía — no tiene sentido gatillar nada sin ella (no hay dónde
    guardar la marca de "ya corrió una vez"), así que se omite en vez
    de romper el resto de `aplicar_migraciones`."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE Profesional (IdProfesional INTEGER PRIMARY KEY, CategoriaProfesional TEXT, "
        "Apellido TEXT, ConceptoAFacturar TEXT)"
    )
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Alguien')")
    conn.commit()

    aplicar_migraciones(conn)  # no debe lanzar ninguna excepción

    assert conn.execute("SELECT ConceptoAFacturar FROM Profesional").fetchone()["ConceptoAFacturar"] is None
    conn.close()


# ------------------------- ConceptoAFacturar propio de "Pacientes de Celeste"

def test_aplicar_migraciones_fija_concepto_propio_de_pacientes_de_celeste(tmp_path):
    """Pedido explícito de la clienta: "Catálogo 'Pacientes de Celeste'
    — En el concepto prefijado que quede 'Servicios profesionales
    período {mm-yyyy}'" — una PersonaFamilia de esa categoría que haya
    quedado con el texto GENERAL (`_fijar_concepto_a_facturar_default_
    para_todos`, que corre antes y no distingue por categoría) se
    corrige al texto propio."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_paciente = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Paciente de prueba", Relacion="Paciente de Celeste", Categoria="Pacientes de Celeste",
    )
    id_otro = obtener_repositorio(conn, "PersonaFamilia").crear(Nombre="Alguien de la familia")

    aplicar_migraciones(conn)

    paciente = obtener_repositorio(conn, "PersonaFamilia").obtener(id_paciente)
    assert paciente["ConceptoAFacturar"] == "Servicios profesionales período {mm-yyyy}"
    otro = obtener_repositorio(conn, "PersonaFamilia").obtener(id_otro)
    assert otro["ConceptoAFacturar"] == "Servicios período {mm-yyyy}"
    conn.close()


def test_aplicar_migraciones_no_pisa_una_personalizacion_de_pacientes_de_celeste(tmp_path):
    """A diferencia de `_fijar_concepto_a_facturar_default_para_todos`
    (que necesita un flag de "una sola vez" en `Configuracion`), esta
    migración no toca una fila que ya dejó de tener el texto GENERAL —
    sea porque esta misma migración ya la corrigió en un arranque
    anterior, sea porque la clienta la personalizó a otro texto
    distinto — así que no hace falta ningún flag nuevo."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_paciente = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Paciente de prueba", Relacion="Paciente de Celeste", Categoria="Pacientes de Celeste",
    )

    aplicar_migraciones(conn)  # primer arranque: queda con el texto propio
    obtener_repositorio(conn, "PersonaFamilia").actualizar(
        id_paciente, ConceptoAFacturar="Un concepto personalizado para este paciente",
    )
    aplicar_migraciones(conn)  # segundo arranque: ya no debe tocar nada

    paciente = obtener_repositorio(conn, "PersonaFamilia").obtener(id_paciente)
    assert paciente["ConceptoAFacturar"] == "Un concepto personalizado para este paciente"
    conn.close()


def test_aplicar_migraciones_concepto_pacientes_de_celeste_no_toca_otras_categorias(tmp_path):
    """El `WHERE` pisa solo `Categoria = 'Pacientes de Celeste'` — una
    PersonaFamilia de otra categoría que por lo que sea comparta el
    texto general se deja sin tocar."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_empresa = obtener_repositorio(conn, "PersonaFamilia").crear(
        Nombre="Empresa de prueba", Relacion="Empresa vinculada", Categoria="Empresas y comercios",
    )

    aplicar_migraciones(conn)

    empresa = obtener_repositorio(conn, "PersonaFamilia").obtener(id_empresa)
    assert empresa["ConceptoAFacturar"] == "Servicios período {mm-yyyy}"
    conn.close()


def test_aplicar_migraciones_sin_tabla_persona_familia_no_rompe_concepto_pacientes_de_celeste(tmp_path):
    """Mismo criterio de robustez que el resto de las migraciones de
    este módulo contra una base MUY vieja sin la tabla `PersonaFamilia`
    todavía."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE Profesional (IdProfesional INTEGER PRIMARY KEY, CategoriaProfesional TEXT, "
        "Apellido TEXT, ConceptoAFacturar TEXT)"
    )
    conn.execute("INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Alguien')")
    conn.commit()

    aplicar_migraciones(conn)  # no debe lanzar ninguna excepción


def test_aplicar_migraciones_actualiza_el_texto_viejo_de_vacaciones_en_condiciones_y_normas(tmp_path):
    """Pedido explícito de la clienta: nuevo texto para el punto 3)
    VACACIONES de Condiciones y normas, de la mano de la nueva sección
    "Cupo anual por vacaciones" del PDF de Liquidación — una base vieja
    sembrada con el texto de fábrica anterior lo recibe solo al aplicar
    migraciones (el seed de una base nueva ya nace con el texto nuevo,
    así que no hay nada para `aplicar_migraciones` corrigir ahí)."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    texto_viejo = (
        "Se reconocerá al profesional un máximo de dos semanas por año calendario en concepto de vacaciones. "
        "Dicho período no será abonado y el profesional conservará la reserva del espacio."
    )
    obtener_repositorio(conn, "CondicionNorma").actualizar(
        obtener_repositorio(conn, "CondicionNorma").listar(Numero=3)[0]["IdCondicion"], Texto=texto_viejo,
    )
    conn.commit()

    aplicar_migraciones(conn)

    condicion = obtener_repositorio(conn, "CondicionNorma").listar(Numero=3)[0]
    assert condicion["Texto"] != texto_viejo
    assert "Se reconocerá a cada profesional un máximo de dos semanas de vacaciones" in condicion["Texto"]
    assert "a criterio del profesional" in condicion["Texto"]
    conn.close()


def test_aplicar_migraciones_no_pisa_una_personalizacion_del_texto_de_vacaciones(tmp_path):
    """Mismo criterio que la migración análoga de Pacientes de Celeste:
    el `WHERE` pisa específicamente el texto VIEJO de fábrica, nunca
    "cualquier valor actual" — una personalización de la clienta (a
    mano, en el catálogo) queda intacta."""
    conn = init_database(tmp_path / "vieja.db")
    sembrar_valores_por_defecto(conn)
    id_condicion = obtener_repositorio(conn, "CondicionNorma").listar(Numero=3)[0]["IdCondicion"]
    obtener_repositorio(conn, "CondicionNorma").actualizar(
        id_condicion, Texto="Un texto personalizado por la clienta para este punto.",
    )
    conn.commit()

    aplicar_migraciones(conn)

    condicion = obtener_repositorio(conn, "CondicionNorma").obtener(id_condicion)
    assert condicion["Texto"] == "Un texto personalizado por la clienta para este punto."
    conn.close()

    conn.close()


def test_aplicar_migraciones_ensancha_estado_registro_facturacion_sin_romper_fk_de_instancias(tmp_path):
    """Bug real reportado por la clienta ("No se pudieron generar las
    facturas . No such table: RegistroFacturacionMensual_vieja" al
    usar "Generar facturas" de Myrian Castro/Inquilinos): simula una
    base vieja con `InstanciaFacturacionMyrianCastro` YA creada (con su
    FK hacia `RegistroFacturacionMensual`) desde ANTES de que el CHECK
    de `Estado` se ensanche a incluir 'Invalido' — exactamente el orden
    real en que se fueron agregando estas tablas. Confirma que
    `_ampliar_estado_registro_facturacion_a_invalido` (ya con el mismo
    resguardo `legacy_alter_table`/`foreign_keys` que
    `_permitir_profesional_sin_apellido`) NO deja la FK de esa tabla
    apuntando a "RegistroFacturacionMensual_vieja"."""
    conn = sqlite3.connect(tmp_path / "vieja.db")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        "CREATE TABLE RegistroFacturacionMensual ("
        "IdRegistroFacturacion INTEGER PRIMARY KEY AUTOINCREMENT, Fecha TEXT NOT NULL, "
        "NombreCompleto TEXT NOT NULL, CUIT TEXT, Relacion TEXT, TitularCuentaReceptora TEXT, "
        "Importe REAL NOT NULL, "
        "Estado TEXT NOT NULL DEFAULT 'Pendiente' CHECK (Estado IN ('Pendiente', 'Facturado', 'Archivado')), "
        "MotivoArchivado TEXT, CondicionFiscal TEXT)"
    )
    conn.execute(
        "CREATE TABLE InstanciaFacturacionMyrianCastro ("
        "IdInstancia INTEGER PRIMARY KEY AUTOINCREMENT, Periodo TEXT NOT NULL, "
        "NumeroConcepto INTEGER NOT NULL CHECK (NumeroConcepto IN (1, 2)), "
        "IdRegistroFacturacion INTEGER NOT NULL REFERENCES RegistroFacturacionMensual(IdRegistroFacturacion), "
        "UNIQUE (Periodo, NumeroConcepto))"
    )
    id_registro = conn.execute(
        "INSERT INTO RegistroFacturacionMensual (Fecha, NombreCompleto, Importe) "
        "VALUES ('2026-11-30', 'Lic. Myrian Castro', 360000)"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)

    definicion = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'InstanciaFacturacionMyrianCastro'"
    ).fetchone()["sql"]
    assert "RegistroFacturacionMensual_vieja" not in definicion
    # La FK sigue activa de verdad (no quedó rota ni se desactivó para siempre).
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES ('2026-11', 1, ?)", (id_registro,),
    )
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
            "VALUES ('2026-11', 2, 9999)"
        )
    conn.rollback()
    conn.close()


def test_aplicar_migraciones_corrige_fk_ya_rota_hacia_registro_facturacion_mensual_vieja(tmp_path):
    """Repara una base que YA corrió la versión rota de la migración
    anterior (el estado real en que llegó la BD adjuntada por la
    clienta): `InstanciaFacturacionMyrianCastro`/`InstanciaFacturacion
    Inquilino` con su FK apuntando a "RegistroFacturacionMensual_vieja"
    (que ya no existe) — confirma que `_corregir_fk_hacia_registro_
    facturacion_mensual_vieja` las deja insertables de nuevo, sin
    perder los datos ya cargados."""
    conn = init_database(tmp_path / "test.db")
    id_registro = conn.execute(
        "INSERT INTO RegistroFacturacionMensual (Fecha, NombreCompleto, Importe) "
        "VALUES ('2026-11-30', 'Lic. Myrian Castro', 360000)"
    ).lastrowid
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES ('2026-10', 1, ?)", (id_registro,),
    )
    conn.commit()
    # Simula el daño ya hecho por la versión rota: reescribe a mano la FK
    # de la tabla de instancia hacia el nombre que ya no existe.
    definicion = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'InstanciaFacturacionMyrianCastro'"
    ).fetchone()["sql"]
    columnas = [f["name"] for f in conn.execute("PRAGMA table_info(InstanciaFacturacionMyrianCastro)").fetchall()]
    columnas_sql = ", ".join(columnas)
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")
    conn.execute("ALTER TABLE InstanciaFacturacionMyrianCastro RENAME TO InstanciaFacturacionMyrianCastro_viejo")
    conn.execute(definicion.replace("RegistroFacturacionMensual", "RegistroFacturacionMensual_vieja"))
    conn.execute(
        f"INSERT INTO InstanciaFacturacionMyrianCastro ({columnas_sql}) "
        f"SELECT {columnas_sql} FROM InstanciaFacturacionMyrianCastro_viejo"
    )
    conn.execute("DROP TABLE InstanciaFacturacionMyrianCastro_viejo")
    conn.commit()
    conn.execute("PRAGMA legacy_alter_table = OFF")
    conn.execute("PRAGMA foreign_keys = ON")
    assert "RegistroFacturacionMensual_vieja" in conn.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'InstanciaFacturacionMyrianCastro'"
    ).fetchone()["sql"]

    aplicar_migraciones(conn)

    definicion_reparada = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'InstanciaFacturacionMyrianCastro'"
    ).fetchone()["sql"]
    assert "RegistroFacturacionMensual_vieja" not in definicion_reparada
    # El dato ya cargado antes de la reparación sigue intacto.
    assert conn.execute("SELECT COUNT(*) AS c FROM InstanciaFacturacionMyrianCastro").fetchone()["c"] == 1
    # Y ahora SÍ se puede insertar una fila de rastreo nueva sin "no such table".
    conn.execute(
        "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
        "VALUES ('2026-11', 1, ?)", (id_registro,),
    )
    conn.commit()
    conn.close()


def test_aplicar_migraciones_es_idempotente_para_fk_de_instancia_facturacion_ya_corregida(tmp_path):
    conn = init_database(tmp_path / "test.db")
    conn.execute(
        "INSERT INTO RegistroFacturacionMensual (Fecha, NombreCompleto, Importe) "
        "VALUES ('2026-11-30', 'Lic. Myrian Castro', 360000)"
    )
    conn.commit()

    aplicar_migraciones(conn)  # segunda vez, no debería fallar ni tocar nada

    assert conn.execute("SELECT COUNT(*) AS c FROM RegistroFacturacionMensual").fetchone()["c"] == 1
    conn.close()


def test_aplicar_migraciones_fija_destinatario_it_expert_en_facturas_sin_ese_dato(tmp_path):
    """Bug real reportado por la clienta: "los registros que vienen de
    la solapa 'Rendición IT Expert SRL' se pasan bien en importe y
    fecha, pero quedan los campos vacíos de Nombre, CUIT, Condición
    fiscal y Relación" — causa raíz: una factura propia cargada antes de
    que existiera la columna `Destinatario` quedó con ese campo en
    NULL, y `generar_facturas` resuelve esos cuatro campos en vivo
    contra `Destinatario`."""
    conn = init_database(tmp_path / "test.db")
    id_sin_destinatario = conn.execute(
        "INSERT INTO FacturaPropiaITExpert (Periodo, Fecha, Emisor, Concepto, Importe) "
        "VALUES ('2026-11', '2026-11-30', 'Marcelo Díaz', 'Servicios', 100000)"
    ).lastrowid
    id_con_destinatario_vacio = conn.execute(
        "INSERT INTO FacturaPropiaITExpert (Periodo, Fecha, Emisor, Destinatario, Concepto, Importe) "
        "VALUES ('2026-11', '2026-11-30', 'Marcelo Díaz', '', 'Servicios', 50000)"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)

    for id_factura in (id_sin_destinatario, id_con_destinatario_vacio):
        fila = conn.execute(
            "SELECT Destinatario FROM FacturaPropiaITExpert WHERE IdFacturaPropiaITExpert = ?", (id_factura,)
        ).fetchone()
        assert fila["Destinatario"] == "IT Expert SRL"
    conn.close()


def test_aplicar_migraciones_no_pisa_un_destinatario_ya_cargado(tmp_path):
    conn = init_database(tmp_path / "test.db")
    id_factura = conn.execute(
        "INSERT INTO FacturaPropiaITExpert (Periodo, Fecha, Emisor, Destinatario, Concepto, Importe) "
        "VALUES ('2026-11', '2026-11-30', 'Marcelo Díaz', 'Otra Empresa SA', 'Servicios', 100000)"
    ).lastrowid
    conn.commit()

    aplicar_migraciones(conn)

    fila = conn.execute(
        "SELECT Destinatario FROM FacturaPropiaITExpert WHERE IdFacturaPropiaITExpert = ?", (id_factura,)
    ).fetchone()
    assert fila["Destinatario"] == "Otra Empresa SA"
    conn.close()


def _armar_profesional_con_licencia_y_feriado_duplicado(conn, *, id_profesional=None):
    """Reproduce el caso real adjuntado (Lic. Gabriela Icutza, 12/2026):
    una `Licencia`/`Vacacion` ya guardada con un `ValorBonificado`
    congelado ANTES del fix de `valor_regular_por_rango_dias` (ver
    `app.negocio.valores`) — cuenta dos veces el mismo lunes feriado
    (una vez de más, "del bug"), simulando lo que ya quedó grabado en
    una base real."""
    if id_profesional is None:
        id_edificio = conn.execute("INSERT INTO Edificio (Nombre) VALUES ('Ramos 1')").lastrowid
        id_unidad = conn.execute(
            "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, '1A')", (id_edificio,)
        ).lastrowid
        id_consultorio = conn.execute(
            "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio, ValorHoraRegularActual) VALUES (?, 1, 600)",
            (id_unidad,),
        ).lastrowid
        id_profesional = conn.execute(
            "INSERT INTO Profesional (CategoriaProfesional, Apellido) VALUES ('R', 'Icutza')"
        ).lastrowid
        conn.execute(
            "INSERT INTO ReservaRegular (IdProfesional, IdConsultorio, DiaSemana, HoraInicio, HoraFin, "
            "VigenciaInicio) VALUES (?, ?, 'Lunes', 9, 11, '2026-01-01')",
            (id_profesional, id_consultorio),
        )
    # 2026-08-03 es lunes: el único día con reserva regular dentro del
    # rango que además cae feriado.
    conn.execute(
        "INSERT INTO FechasEspeciales (Fecha, Descripcion, Tipo) "
        "VALUES ('2026-08-03', 'Feriado de prueba', 'Feriado nacional')"
    )
    id_tipo_licencia = conn.execute(
        "SELECT IdTipoLicencia FROM TipoLicencia WHERE Nombre = 'Licencia médica'"
    ).fetchone()["IdTipoLicencia"]
    id_licencia = conn.execute(
        "INSERT INTO Licencia (IdProfesional, IdTipoLicencia, FechaDesde, FechaHasta, "
        "PorcentajeBonificacionAplicado, ValorSemanalAlMomentoDelRegistro, ValorBonificado) "
        "VALUES (?, ?, '2026-08-03', '2026-08-10', 100, 1200, 2400)",
        (id_profesional, id_tipo_licencia),
    ).lastrowid
    id_vacacion = conn.execute(
        "INSERT INTO Vacacion (IdProfesional, FechaDesde, FechaHasta, "
        "ValorSemanalAlMomentoDelRegistro, ValorBonificado) "
        "VALUES (?, '2026-08-03', '2026-08-10', 1200, 2400)",
        (id_profesional,),
    ).lastrowid
    conn.commit()
    return id_profesional, id_licencia, id_vacacion


def test_aplicar_migraciones_recalcula_licencia_y_vacacion_con_feriado_duplicado(tmp_path):
    """Bug real reportado por la clienta, con PDF de liquidación
    adjuntado: una licencia/vacación que incluye un feriado dentro de
    su rango quedó, antes del fix, con el valor de ese feriado sumado
    DOS VECES al `ValorBonificado` (una por el descuento de feriado en
    sí, otra de más dentro de la licencia/vacación). La migración
    recalcula una sola vez, con la fórmula ya corregida, toda
    Vacacion/Licencia todavía agendada — acá, 1200 (un solo lunes
    bonificado) en vez de los 2400 que había quedado guardados."""
    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-07-01' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    _, id_licencia, id_vacacion = _armar_profesional_con_licencia_y_feriado_duplicado(conn)

    aplicar_migraciones(conn)

    licencia = conn.execute(
        "SELECT ValorBonificado FROM Licencia WHERE IdLicencia = ?", (id_licencia,)
    ).fetchone()
    vacacion = conn.execute(
        "SELECT ValorBonificado FROM Vacacion WHERE IdVacacion = ?", (id_vacacion,)
    ).fetchone()
    assert licencia["ValorBonificado"] == pytest.approx(1200.0)
    assert vacacion["ValorBonificado"] == pytest.approx(1200.0)
    conn.close()


def test_aplicar_migraciones_no_toca_licencia_ya_finalizada(tmp_path):
    """Una Licencia/Vacacion que ya terminó (según la fecha real de hoy)
    ya se usó para liquidar un período cerrado — no se recalcula
    retroactivamente, mismo criterio que `recalcular_licencias_
    profesional`/`recalcular_vacaciones_profesional` (que ya filtran
    por "agendada")."""
    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-12-01' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    _, id_licencia, id_vacacion = _armar_profesional_con_licencia_y_feriado_duplicado(conn)

    aplicar_migraciones(conn)

    licencia = conn.execute(
        "SELECT ValorBonificado FROM Licencia WHERE IdLicencia = ?", (id_licencia,)
    ).fetchone()
    vacacion = conn.execute(
        "SELECT ValorBonificado FROM Vacacion WHERE IdVacacion = ?", (id_vacacion,)
    ).fetchone()
    assert licencia["ValorBonificado"] == pytest.approx(2400.0)  # sin tocar, ya terminada
    assert vacacion["ValorBonificado"] == pytest.approx(2400.0)
    conn.close()


def test_aplicar_migraciones_recalcula_licencia_es_idempotente(tmp_path):
    conn = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(conn)
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-07-01' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    _, id_licencia, _ = _armar_profesional_con_licencia_y_feriado_duplicado(conn)

    aplicar_migraciones(conn)
    aplicar_migraciones(conn)

    licencia = conn.execute(
        "SELECT ValorBonificado FROM Licencia WHERE IdLicencia = ?", (id_licencia,)
    ).fetchone()
    assert licencia["ValorBonificado"] == pytest.approx(1200.0)
    conn.close()
