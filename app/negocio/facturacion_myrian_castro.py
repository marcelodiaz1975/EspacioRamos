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

from app.negocio.dias import DIAS_SEMANA, fecha_a_dia_semana, parsear_periodo, ultimo_dia_mes
from app.negocio.facturacion_mensual import nombre_profesional_facturacion
from app.repositorio.registro import obtener_repositorio

CONCEPTO_1_PLANTILLA = (
    "Servicios por módulo {direccion}, {localidad}, período {mes_anio}, por un total de "
    "{horas} horas en dicho período, a razón de ${valor_hora} cada una."
)
CONCEPTO_2_PLANTILLA = "Servicios período {mes_anio} - saldo restante"
TEXTO_CUADRO_INFORMATIVO_PLANTILLA = "Lo correspondiente al Dr por el período {mes_anio} es de ${cuenta}"


def _mes_anio(periodo: str) -> str:
    anio, mes = periodo.split("-")
    return f"{mes}-{anio}"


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
    defaults de esquema) y la devuelve."""
    conn.execute(
        "INSERT OR IGNORE INTO ConfiguracionMyrianCastro (IdConfiguracionMyrianCastro) VALUES (1)"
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
    """El `MontoGenerado` de la ÚLTIMA emisión (reemitida o no) de ese
    Profesional para ese período — mismo criterio de "la reemisión más
    reciente manda" que ya usa el resto del sistema para decidir el
    monto vigente de un período."""
    fila = conn.execute(
        "SELECT MontoGenerado FROM LiquidacionEmitida WHERE IdProfesional = ? AND Periodo = ? "
        "ORDER BY FechaHoraGeneracion DESC, IdLiquidacion DESC LIMIT 1",
        (id_profesional, periodo),
    ).fetchone()
    return fila["MontoGenerado"] if fila else 0.0


def _datos_consultorio(conn: sqlite3.Connection, id_consultorio: int | None) -> dict:
    if id_consultorio is None:
        return {"direccion": "", "localidad": "", "valor_hora_regular_anterior": 0.0}
    fila = conn.execute(
        """
        SELECT c.ValorHoraRegularAnterior, e.Domicilio, l.Localidad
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
        "valor_hora_regular_anterior": fila["ValorHoraRegularAnterior"],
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
    mes_anio = _mes_anio(periodo)

    importe_concepto1 = cantidad_dias * config["MultiplicadorConcepto1"] * config["ValorHoraFactura"]
    datos_consultorio = _datos_consultorio(conn, config["IdConsultorioReferencia"])
    texto_concepto1 = CONCEPTO_1_PLANTILLA.format(
        direccion=datos_consultorio["direccion"], localidad=datos_consultorio["localidad"], mes_anio=mes_anio,
        horas=cantidad_dias * config["MultiplicadorConcepto1"], valor_hora=config["ValorHoraFactura"],
    )

    liquidado = monto_liquidado_periodo(conn, config["IdProfesional"], periodo) if config["IdProfesional"] else 0.0
    importe_concepto2 = liquidado - importe_concepto1
    texto_concepto2 = CONCEPTO_2_PLANTILLA.format(mes_anio=mes_anio)

    valor_con_descuento = datos_consultorio["valor_hora_regular_anterior"] * (
        1 - config["PorcentajeDescuentoCuadroInformativo"] / 100
    )
    cuenta = cantidad_dias * config["MultiplicadorCuadroInformativo"] * valor_con_descuento
    texto_cuadro_informativo = TEXTO_CUADRO_INFORMATIVO_PLANTILLA.format(mes_anio=mes_anio, cuenta=f"{cuenta:.2f}")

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
    propio botón de copiar, igual criterio que el "cuadro informativo"."""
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
