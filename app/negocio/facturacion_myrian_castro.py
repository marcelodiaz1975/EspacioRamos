"""Facturación mensual: caso especial "Myrian Castro". Pedido explícito de
la clienta (ver CLAUDE.md, "Facturación mensual: nueva solapa 'Myrian
Castro'" para la cita completa):

> "A Myrian le hago dos facturas por mes, entre las dos suman el importe
> liquidado del mes anterior... La primera con este concepto: 'Servicios
> por módulo {Dirección edificio}, {Localidad Edificio}, período
> {mm-yyyy}, por un total de {cantidad de lunes x 12 que tiene el mes
> anterior incluyendo los feriados} horas en dicho período, a razón de
> ${Valor hora para la factura} cada una.'... La segunda factura...
> 'Servicios período {mm-yyyy} - saldo restante'. El importe es la
> diferencia entre lo liquidado en el período anterior menos el importe
> generado en la primer factura... También... un cuadro informativo...
> 'Lo correspondiente al Dr por el período {mm-yyyy} es de {cuenta}'...
> cantidad de lunes de mes anterior x 4 x {valor hora regular del mes
> anterior del consultorio... * 0.82}... Todas esas posibilidades...
> cambiar la cantidad de horas, el valor de referencia... se puede
> setear con distintos checks dentro de la misma solapa."

`ConfiguracionMyrianCastro` (singleton, un solo registro) guarda las
variables que la clienta pidió poder ajustar: a qué Profesional aplica,
qué día de la semana se cuenta (default Lunes — "incluyendo los
feriados" significa contar TODOS los días de esa semana del calendario,
sin excluir ninguno, a diferencia de `es_feriado_relevante`), el
multiplicador del primer concepto (default 12), el valor hora
independiente ("sin relación real con el costo de las horas"), el
Consultorio de referencia (resuelve `ValorHoraRegularAnterior` +
Dirección/Localidad de su Edificio para el texto del primer concepto),
el multiplicador del cuadro informativo (default 4, "son las horas que
tiene ese profesional ese día") y el % de descuento (default 18, "para
aplicarle el... descuento... por la cantidad de horas que tiene
reservada").

"Generar facturas" (`generar_facturas`) crea/actualiza DOS
`RegistroFacturacionMensual` por período (rastreados por
`InstanciaFacturacionMyrianCastro`, idempotente — un segundo click para
el mismo período actualiza esas dos filas en vez de duplicarlas) con el
mismo tratamiento que cualquier otro ítem de "Facturas para emitir"."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from app.negocio.dias import (
    DIAS_SEMANA, fecha_a_dia_semana, mes_anio, periodo_actual, parsear_periodo, ultimo_dia_mes,
)
from app.negocio.facturacion_mensual import nombre_profesional_facturacion
from app.negocio.formato import decimales_total_liquidacion
from app.negocio.liquidaciones import calcular_liquidacion
from app.negocio.plantillas_texto import resolver_plantilla, sustituir_variables
from app.repositorio.registro import obtener_repositorio

# Pedido explícito de la clienta (ronda de "Textos del sistema"): "Todos
# los textos prefijados que estamos trabajando en estas solapas si se
# puede incluílos dentro de los textos de sistema para que el operador
# los pueda editar en algún momento" — estas tres plantillas siguen
# siendo el texto de FÁBRICA (y el valor que usa `calcular_datos` si
# nadie las personalizó), pero ahora pasan por `resolver_plantilla`/
# `sustituir_variables` (mismo mecanismo que los mensajes automáticos de
# Mensajería) en vez de un `.format()` directo — el registro de estas
# tres claves para la pantalla "Textos del sistema" vive en
# `app.gui.pantallas.textos_sistema` (GUI), no acá, para no crear un
# import circular con `app.negocio.plantillas_texto`.
CONCEPTO_1_PLANTILLA = (
    "Servicios por módulo {direccion}, {localidad}, período {mes_anio}, por un total de "
    "{horas} horas en dicho período, a razón de ${valor_hora} cada una."
)
CONCEPTO_2_PLANTILLA = "Servicios período {mes_anio} - saldo restante"
TEXTO_CUADRO_INFORMATIVO_PLANTILLA = "Lo correspondiente al Dr por el período {mes_anio} es de ${cuenta}"


def contar_dias_semana_en_periodo(periodo: str, dia_semana: str) -> int:
    """Cuántos `dia_semana` (ej. "Lunes") hay en el período "yyyy-mm" —
    cuenta TODOS los días de esa semana del calendario sin excluir
    ningún feriado ("incluyendo los feriados", pedido explícito)."""
    anio, mes = parsear_periodo(periodo)
    dia_actual = date(anio, mes, 1)
    dia_final = ultimo_dia_mes(anio, mes)
    total = 0
    while dia_actual <= dia_final:
        if fecha_a_dia_semana(dia_actual) == dia_semana:
            total += 1
        dia_actual += timedelta(days=1)
    return total


def obtener_configuracion(conn: sqlite3.Connection) -> sqlite3.Row:
    """Asegura que exista la única fila de configuración (con los
    defaults de esquema) y la devuelve.

    Pedido explícito de la clienta: "Por defecto queda R54 Myrian Castro
    como profesional seleccionada" — solo en el INSERT inicial (primera
    vez que se abre la solapa en esta base), vía subconsulta; si R54 no
    existe todavía en esta base (ej. un test que no la siembra), queda en
    NULL como hasta ahora. Una vez guardada la configuración (aunque sea
    sin tocar el profesional), este default no se vuelve a aplicar — es
    un punto de partida, no algo que se imponga en cada lectura."""
    conn.execute(
        "INSERT OR IGNORE INTO ConfiguracionMyrianCastro (IdConfiguracionMyrianCastro, IdProfesional) "
        "VALUES (1, (SELECT IdProfesional FROM Profesional WHERE IdCodigo = 'R54'))"
    )
    conn.commit()
    return conn.execute("SELECT * FROM ConfiguracionMyrianCastro WHERE IdConfiguracionMyrianCastro = 1").fetchone()


def guardar_configuracion(conn: sqlite3.Connection, **cambios) -> None:
    obtener_configuracion(conn)  # asegura que exista la fila antes de actualizarla
    columnas = ", ".join(f"{columna} = ?" for columna in cambios)
    conn.execute(
        f"UPDATE ConfiguracionMyrianCastro SET {columnas} WHERE IdConfiguracionMyrianCastro = 1",  # noqa: S608
        tuple(cambios.values()),
    )
    conn.commit()


def monto_liquidado_periodo(conn: sqlite3.Connection, id_profesional: int, periodo: str) -> float:
    """Lo que el profesional debía abonar en total por `periodo` (el
    "Liquidación a abonar" impreso en el PDF de esa liquidación), NO el
    `LiquidacionEmitida.MontoGenerado` de ese período — ese campo guarda
    a propósito SOLO lo generado por el período en sí
    (`Liquidacion.monto_generado`, ver `app.negocio.liquidaciones`),
    excluyendo cualquier saldo arrastrado de un período anterior
    (`Liquidacion.saldo_anterior`, que sí se suma en `Liquidacion.total`
    pero nunca se persiste en ninguna columna).

    Bug real reportado por la clienta (caso testigo R54 Myrian Castro,
    BD real adjuntada): usar `MontoGenerado` directo daba $513.670 en vez
    de los $514.782 reales de la liquidación de noviembre (PDF
    adjuntado), una diferencia de exactamente $1.112 — el "Saldo
    pendiente de la liquidación anterior" que ese PDF menciona aparte,
    sumado adentro del total pero nunca guardado.

    Ese total tampoco queda guardado en ningún lado tal cual — se
    reconstruye a partir de `Profesional.SaldoCuentaAnterior`/
    `SaldoCuentaActual` (que si SIGUEN acumulando lo de `periodo`, hoy
    valen exactamente lo que se le debía por ese período) MÁS cualquier
    pago que ya se le haya imputado a `periodo` desde entonces (que lo
    fueron reduciendo) — revertir esos pagos devuelve el bruto original.
    Funciona para los dos únicos períodos que ofrece esta solapa (ver
    `_PanelMyrianCastro`, combo con solo "Actual"/"Anterior"): mientras
    `periodo` sea el que se acaba de cerrar (o el que está en curso), el
    campo correspondiente todavía no mezcla la deuda de NINGÚN otro
    período por encima — si el profesional arrastrara deuda de DOS o más
    períodos sin pagar, esta función podría sobreestimar (no es el caso
    real de la clienta, documentado como límite conocido)."""
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is None:
        return 0.0
    es_periodo_actual = periodo == periodo_actual(conn)
    columna_saldo = "SaldoCuentaActual" if es_periodo_actual else "SaldoCuentaAnterior"
    columna_impacto = "ImpactoSaldoActual" if es_periodo_actual else "ImpactoSaldoAnterior"
    saldo_vigente = profesional[columna_saldo] or 0.0
    fila = conn.execute(
        f"SELECT COALESCE(SUM({columna_impacto}), 0) AS total FROM HistorialPagos "  # noqa: S608
        "WHERE IdProfesional = ? AND PeriodoImputado = ?",
        (id_profesional, periodo),
    ).fetchone()
    pagos_imputados = fila["total"] if fila else 0.0
    return saldo_vigente - pagos_imputados


def _porcentaje_descuento_vigente(conn: sqlite3.Connection, id_profesional: int | None, periodo: str) -> float:
    """El % de descuento por cantidad de horas semanales reservadas, tal
    cual lo calcula la liquidación REAL de ese profesional para
    `periodo` (`Liquidacion.descuento_horas_pct`) — pedido explícito de
    la clienta: "El porcentaje lo trae solo de la liquidación a la que
    hace referencia el período seleccionado, eso va cambiando si hay
    cambio en la cantidad de horas que reserva la profesional" (antes
    era un % fijo configurable a mano en esta misma solapa, ya no). Si
    el profesional elegido no es categoría R (sin liquidación mensual
    propia) o no se pudo calcular por otro motivo, cae a 0 — mismo
    criterio defensivo que `_datos_consultorio`."""
    if not id_profesional:
        return 0.0
    try:
        liquidacion = calcular_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    except ValueError:
        return 0.0
    return liquidacion.descuento_horas_pct


def _valor_regular_vigente_en_periodo(conn: sqlite3.Connection, id_consultorio: int, periodo: str) -> float:
    """El valor hora regular que estuvo VIGENTE durante `periodo`
    (formato "AAAA-MM") — no necesariamente `Consultorio.
    ValorHoraRegularAnterior`, que solo representa "el valor de antes
    del último aumento corrido", sin relación con ningún mes calendario
    en particular (`confirmar_aumento`, `app/negocio/aumentos.py`: ese
    campo se congela SOLO cuando corre un aumento, y `avanzar_mes`
    nunca lo toca — confirmado leyendo las dos funciones).

    Bug real reportado por la clienta (solapa "Myrian Castro", cuadro
    informativo): "Yo hice la cuenta... del consul 4 del EP 'K' a
    valores del mes pasado, de $4352 baja a $3568.64... me da la cuenta
    $57.098.24" — el sistema daba $54.894, calculado con el `Anterior`
    congelado de un aumento viejo (varios meses atrás), mientras el
    valor real vigente durante el mes invocado (sin ningún aumento más
    nuevo de por medio) ya era el `Actual` de hoy ($4352) hacía rato —
    `Anterior` deja de significar "el mes pasado" apenas pasa un mes sin
    que se corra un aumento nuevo, queda pegado al aumento anterior por
    más viejo que sea.

    Corregido comparando `periodo` contra el último `AumentoAplicado`
    registrado (igual criterio que `rango_actualizacion`, `app/pdf/
    valores_pdf.py`, para el mismo tipo de problema): si no hubo ningún
    aumento más nuevo que `periodo` (o directamente nunca hubo ninguno),
    el valor vigente durante `periodo` es el mismo `Actual` de hoy —
    nada cambió desde entonces. Si sí lo hubo, `periodo` quedó "antes"
    del último aumento, así que corresponde `Anterior` (el valor
    congelado justo antes de ESE aumento, asumiendo que no hubo más de
    uno entre `periodo` y hoy — la única "foto" que guarda el esquema)."""
    fila = conn.execute(
        "SELECT ValorHoraRegularActual, ValorHoraRegularAnterior FROM Consultorio WHERE IdConsultorio = ?",
        (id_consultorio,),
    ).fetchone()
    if fila is None:
        return 0.0
    ultimo = conn.execute("SELECT MAX(Periodo) AS p FROM AumentoAplicado").fetchone()
    ultimo_periodo = ultimo["p"] if ultimo else None
    if ultimo_periodo is None or periodo >= ultimo_periodo:
        return fila["ValorHoraRegularActual"]
    return fila["ValorHoraRegularAnterior"]


def _datos_consultorio(conn: sqlite3.Connection, id_consultorio: int | None, periodo: str) -> dict:
    if id_consultorio is None:
        return {"direccion": "", "localidad": "", "valor_hora_regular_anterior": 0.0}
    fila = conn.execute(
        """
        SELECT e.Domicilio, l.Localidad
        FROM Consultorio c
        JOIN Unidad u ON u.IdUnidad = c.IdUnidad
        JOIN Edificio e ON e.IdEdificio = u.IdEdificio
        LEFT JOIN Localidad l ON l.IdLocalidad = e.IdLocalidad
        WHERE c.IdConsultorio = ?
        """,
        (id_consultorio,),
    ).fetchone()
    if fila is None:
        return {"direccion": "", "localidad": "", "valor_hora_regular_anterior": 0.0}
    return {
        "direccion": fila["Domicilio"] or "", "localidad": fila["Localidad"] or "",
        "valor_hora_regular_anterior": _valor_regular_vigente_en_periodo(conn, id_consultorio, periodo),
    }


@dataclass
class DatosMyrianCastro:
    cantidad_dias: int
    importe_concepto1: float
    texto_concepto1: str
    importe_concepto2: float
    texto_concepto2: str
    texto_cuadro_informativo: str


def calcular_datos(conn: sqlite3.Connection, periodo: str) -> DatosMyrianCastro:
    """Deriva los dos conceptos a facturar + el texto del cuadro
    informativo para `periodo`, a partir de `ConfiguracionMyrianCastro`
    — no toca la base, es puro cálculo (la pantalla llama a esto para
    PRECARGAR los campos editables, que la clienta puede corregir antes
    de "Generar facturas")."""
    config = obtener_configuracion(conn)
    cantidad_dias = contar_dias_semana_en_periodo(periodo, config["DiaSemana"])
    texto_mes_anio = mes_anio(periodo)

    importe_concepto1 = cantidad_dias * config["MultiplicadorConcepto1"] * config["ValorHoraFactura"]
    datos_consultorio = _datos_consultorio(conn, config["IdConsultorioReferencia"], periodo)
    plantilla_concepto1 = resolver_plantilla(conn, "myrian_castro_concepto1", CONCEPTO_1_PLANTILLA)
    texto_concepto1 = sustituir_variables(plantilla_concepto1, {
        "direccion": datos_consultorio["direccion"], "localidad": datos_consultorio["localidad"],
        "mes_anio": texto_mes_anio, "horas": cantidad_dias * config["MultiplicadorConcepto1"],
        "valor_hora": config["ValorHoraFactura"],
    })

    liquidado = monto_liquidado_periodo(conn, config["IdProfesional"], periodo) if config["IdProfesional"] else 0.0
    importe_concepto2 = liquidado - importe_concepto1
    plantilla_concepto2 = resolver_plantilla(conn, "myrian_castro_concepto2", CONCEPTO_2_PLANTILLA)
    texto_concepto2 = sustituir_variables(plantilla_concepto2, {"mes_anio": texto_mes_anio})

    porcentaje_descuento = _porcentaje_descuento_vigente(conn, config["IdProfesional"], periodo)
    valor_con_descuento = datos_consultorio["valor_hora_regular_anterior"] * (1 - porcentaje_descuento / 100)
    cuenta = cantidad_dias * config["MultiplicadorCuadroInformativo"] * valor_con_descuento
    # Pedido explícito de la clienta: "que redondee el importe sin
    # centavos de la misma manera y con el mismo criterio que se
    # redondean las liquidaciones" — mismo criterio exacto que
    # `Liquidacion.ajuste_redondeo` (round() a un peso entero, solo
    # cuando `Configuracion.DecimalesTotalLiquidacion = 0`).
    if decimales_total_liquidacion(conn) == 0:
        cuenta = round(cuenta)
        texto_cuenta = f"{cuenta:.0f}"
    else:
        texto_cuenta = f"{cuenta:.2f}"
    plantilla_cuadro = resolver_plantilla(
        conn, "myrian_castro_cuadro_informativo", TEXTO_CUADRO_INFORMATIVO_PLANTILLA
    )
    texto_cuadro_informativo = sustituir_variables(plantilla_cuadro, {"mes_anio": texto_mes_anio, "cuenta": texto_cuenta})

    return DatosMyrianCastro(
        cantidad_dias=cantidad_dias, importe_concepto1=importe_concepto1, texto_concepto1=texto_concepto1,
        importe_concepto2=importe_concepto2, texto_concepto2=texto_concepto2,
        texto_cuadro_informativo=texto_cuadro_informativo,
    )


def generar_facturas(
    conn: sqlite3.Connection, periodo: str, *, importe_concepto1: float, importe_concepto2: float,
) -> None:
    """Crea (o actualiza, si ya se había generado antes para este mismo
    período — `InstanciaFacturacionMyrianCastro`) los dos
    `RegistroFacturacionMensual` de "Facturas para emitir", "con el
    mismo tratamiento que los otros ítems" (Fecha = último día del
    período, Relación fija "Profesional del espacio", CUIT/Condición
    fiscal/Nombre del Profesional configurado, Titular cuenta receptora
    de `ConfiguracionMyrianCastro`).

    El TEXTO de cada concepto no se guarda acá — a diferencia de un
    Profesional/PersonaFamilia común, que resuelve su concepto en vivo
    contra `ConceptoAFacturar` de su propia ficha
    (`_concepto_desde_origen_por_cuit`), estos dos textos son
    demasiado específicos de este caso (dirección del consultorio,
    cantidad de horas, saldo restante) para forzarlos en ese mecanismo
    compartido — la pantalla "Myrian Castro" ya los muestra con su
    propio botón de copiar, igual criterio que el "cuadro informativo".

    Bug real reportado por la clienta ("Veo un registro en la tabla de
    Myrian Castro por $720.000, el doble de $360.000, una de las
    facturas, revisar"): causa raíz en `_ampliar_estado_registro_
    facturacion_a_invalido` (`app.db.migraciones`, ya corregida) — cada
    click de "Generar facturas" creaba el `RegistroFacturacionMensual`
    del concepto 1 y SE QUEDABA TRABADO al intentar rastrearlo en
    `InstanciaFacturacionMyrianCastro` (FK rota hacia una tabla
    "_vieja" que ya no existe), así que nunca llegaba ni a generar el
    concepto 2 ni a registrar el rastreo del 1 — el chequeo de
    idempotencia de arriba (`existente`), al no encontrar nunca nada
    rastreado, creaba OTRO concepto 1 en cada click siguiente.
    "Facturas para emitir" fusionaba esos duplicados sin rastro
    (`_acumular_manuales`, por CUIT+Estado) en una sola fila con el
    importe sumado — el síntoma reportado. Con la FK ya arreglada,
    mismo criterio de "adoptar un huérfano" ya usado en Inquilinos
    (`facturacion_inquilinos.generar_facturas`, mismo bug de origen):
    antes de crear un registro nuevo para un concepto, se busca primero
    un `RegistroFacturacionMensual` huérfano (mismo Fecha/CUIT/Relación,
    sin ninguna instancia que lo rastree todavía) y se lo ADOPTA — la
    exclusión por subconsulta ve, dentro de la misma conexión/
    transacción, el rastreo que recién se insertó para el concepto 1,
    así que el concepto 2 adopta el OTRO huérfano en vez de repetir el
    mismo. Con dos huérfanos preexistentes (el caso real de la
    clienta), un solo llamado a "Generar facturas" los adopta a los
    dos, uno por concepto, sin dejar ningún duplicado nuevo."""
    config = obtener_configuracion(conn)
    if not config["IdProfesional"]:
        raise ValueError("Elegí primero a qué profesional aplica esta solapa.")
    profesional = obtener_repositorio(conn, "Profesional").obtener(config["IdProfesional"])
    nombre = nombre_profesional_facturacion(profesional)
    anio, mes = parsear_periodo(periodo)
    fecha = ultimo_dia_mes(anio, mes).isoformat()
    repo_registros = obtener_repositorio(conn, "RegistroFacturacionMensual")

    for numero_concepto, importe in ((1, importe_concepto1), (2, importe_concepto2)):
        valores = {
            "Fecha": fecha, "NombreCompleto": nombre, "CUIT": profesional["CUIT"],
            "CondicionFiscal": profesional["CondicionFiscal"], "Relacion": "Profesional del espacio",
            "TitularCuentaReceptora": config["CuentaReceptora"], "Importe": importe,
        }
        existente = conn.execute(
            "SELECT IdRegistroFacturacion FROM InstanciaFacturacionMyrianCastro "
            "WHERE Periodo = ? AND NumeroConcepto = ?",
            (periodo, numero_concepto),
        ).fetchone()
        if existente is not None:
            repo_registros.actualizar(existente["IdRegistroFacturacion"], **valores)
            continue
        huerfano = conn.execute(
            "SELECT IdRegistroFacturacion FROM RegistroFacturacionMensual "
            "WHERE Fecha = ? AND CUIT = ? AND Relacion = 'Profesional del espacio' "
            "AND IdRegistroFacturacion NOT IN (SELECT IdRegistroFacturacion FROM InstanciaFacturacionMyrianCastro) "
            "ORDER BY IdRegistroFacturacion DESC LIMIT 1",
            (fecha, profesional["CUIT"]),
        ).fetchone()
        if huerfano is not None:
            repo_registros.actualizar(huerfano["IdRegistroFacturacion"], **valores)
            id_registro = huerfano["IdRegistroFacturacion"]
        else:
            id_registro = repo_registros.crear(**valores)
        conn.execute(
            "INSERT INTO InstanciaFacturacionMyrianCastro (Periodo, NumeroConcepto, IdRegistroFacturacion) "
            "VALUES (?, ?, ?)",
            (periodo, numero_concepto, id_registro),
        )
    conn.commit()


def opciones_dia_semana() -> list[str]:
    return list(DIAS_SEMANA)


def opciones_consultorio(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    """(IdConsultorio, etiqueta) de todos los consultorios, para el
    combo "Consultorio de referencia" — etiqueta armada con el mismo
    criterio informativo que el resto del sistema (Edificio/Unidad/
    Número)."""
    filas = conn.execute(
        """
        SELECT c.IdConsultorio, c.NumeroConsultorio, u.Departamento, e.Nombre AS Edificio
        FROM Consultorio c
        JOIN Unidad u ON u.IdUnidad = c.IdUnidad
        JOIN Edificio e ON e.IdEdificio = u.IdEdificio
        ORDER BY e.Nombre, u.Departamento, c.NumeroConsultorio
        """
    ).fetchall()
    return [
        (f["IdConsultorio"], f"{f['Edificio']} - {f['Departamento']} - Consultorio {f['NumeroConsultorio']}")
        for f in filas
    ]
