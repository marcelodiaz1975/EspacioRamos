"""Llaves (sección 3.7 del documento, replanteado en conversación con la
clienta — segunda vuelta).

Llave es el TIPO de llave (el patrón/combinación): define Tipo
(Edificio/Unidad/No especificada), a qué edificio(s)/unidad(es) abre
(LlaveAcceso) y su propio valor de depósito. Su Nombre se arma solo
("Tipo llave E1"/"U3"/...) a partir de Tipo + un correlativo por letra —
no es editable a mano.

Las copias físicas no tienen identidad individual (para la clienta son
todas iguales, se entregan sueltas). LlaveMovimiento es un libro único de
movimientos por Tipo de llave:

- Ingreso: entra stock nuevo (Cantidad puede ser > 1, para cargar varias
  copias de una sola vez).
- Asignación: se le da una copia a un profesional (requiere que haya
  copias disponibles).
- Devolución: la copia vuelve al stock — cierra una Asignación abierta
  (referenciada en IdAsignacion), con reintegro de depósito opcional.
- Pérdida: la copia se da de baja para siempre. Si tenía un profesional a
  cargo (cierra esa Asignación abierta) nunca reintegra el depósito (es
  responsabilidad del profesional cuidar su juego; si se le da una copia
  nueva, es una Asignación nueva e independiente que vuelve a cobrar
  depósito); si todavía era stock sin asignar (ej. se traspapela en el
  cajón), se da de baja directo del stock disponible, sin profesional ni
  depósito de por medio.

Una Asignación sin ninguna Devolución/Pérdida que la referencie está
"abierta" (esa copia sigue en poder del profesional). El depósito cobrado
y el reintegro se reflejan en la liquidación del profesional como
CargoEspecial (Débito/Crédito) ligado a IdLlave (el tipo, no el
movimiento puntual) — es el mismo mecanismo genérico de la sección 3.15.

`llaves_faltantes_para_reserva` (pedido de la clienta al cargar una
reserva regular o aislada) cruza este libro contra el lugar de la
reserva: si el profesional no tiene una Asignación abierta de ninguna
llave que dé acceso al edificio y/o a la unidad correspondiente, lo
reporta — pero nunca bloquea la carga (puede igual atender ahí
haciéndose abrir por otro profesional presente), solo informa.
"""
from __future__ import annotations

import sqlite3
from math import ceil

from app.negocio.dias import fecha_actual, periodo_actual
from app.negocio.pagos import crear_cargo_especial
from app.repositorio.registro import obtener_repositorio

_LETRA_POR_TIPO = {"Edificio": "E", "Unidad": "U", "No especificada": "N"}


def texto_estado_deposito(deposito_cobrado: bool, ajuste_sin_cobro: bool = False) -> str:
    """"Abonado" (se le cobró el depósito, hay que reintegrarlo al
    devolver la llave), "Ajuste" (no se cobró nada, pero igual hay que
    reintegrar al devolver — llaves mal asignadas desde antes que se
    corrigen con este modo) o "Bonificado" (se lo eximió, nada que
    reintegrar) — mismo criterio exacto que ya usa `DepositoCobrado`/
    `AjusteSinCobro` en `LlaveMovimiento` para decidir si la devolución
    pre-tilda "Reintegrar depósito", acá expuesto como texto para
    mostrarlo en pantalla (p. ej. la columna "Depósito" de "Stock de
    llaves por profesional")."""
    if ajuste_sin_cobro:
        return "Ajuste"
    return "Abonado" if deposito_cobrado else "Bonificado"


def _promedio_redondeado_arriba(valores: list[float]) -> float:
    """Promedio simple de `valores`, redondeado ARRIBA al múltiplo de
    100 más cercano, sin centavos (pedido explícito de la clienta sobre
    las variables de Mensajes predefinidos que lo usan: "en el caso de
    que haya valores distintos, se promedia y se pone un valor
    redondeando para arriba en múltiplos de 100"). 0 si la lista viene
    vacía (nada que promediar)."""
    if not valores:
        return 0.0
    return ceil((sum(valores) / len(valores)) / 100) * 100


def promedio_valor_llave(conn: sqlite3.Connection, tipo: str) -> float:
    """Promedio redondeado (ver `_promedio_redondeado_arriba`) del
    `ValorDepositoActual` de las llaves ACTIVAS de un `Tipo` puntual
    ("Edificio"/"Unidad") — variables {promedio_valor_llave_edificio}/
    {promedio_valor_llave_unidad} de Mensajes predefinidos. Sin
    distinción de localidad/edificio puntual (promedio GLOBAL de todo
    el espacio), mismo alcance que el resto de las variables fijas de
    esa pantalla (`nombre_espacio`, `nombre_administrador_principal`)."""
    valores = [f["ValorDepositoActual"] for f in obtener_repositorio(conn, "Llave").listar(Tipo=tipo, Activo=1)]
    return _promedio_redondeado_arriba(valores)


def deposito_juego_llaves(conn: sqlite3.Connection) -> float:
    """Variable {deposito_juego_llaves} de Mensajes predefinidos: "es el
    valor de la única del edificio mas el promedio del valor de las
    llaves de las unidades" — suma de los dos promedios de arriba (cada
    uno ya redondeado por separado, mismo criterio que pidió la
    clienta: "{promedio valor llave edificio} y {promedio valor llave
    unidad} con el mismo criterio que el punto anterior")."""
    return promedio_valor_llave(conn, "Edificio") + promedio_valor_llave(conn, "Unidad")


def siguiente_nombre_llave(conn: sqlite3.Connection, tipo: str, *, id_edificio: int | None = None) -> str:
    """Arma el nombre correlativo por letra ("Tipo llave E1", "Tipo llave
    U3", ...) que le va a corresponder al próximo Tipo de llave que se cree
    con ese Tipo. Expuesto aparte de crear_llave para que la pantalla
    pueda mostrarlo como previsualización antes de confirmar el alta.

    Para Tipo="Edificio", pedido explícito de la clienta: el nombre suma
    el Edificio elegido ("Tipo llave E1 - Ramos 1"), para no tener que
    abrir la pantalla de Accesos para saber a qué edificio corresponde
    cada Tipo. La nomenclatura de Unidad queda sin cambios (una llave de
    ese tipo puede abrir más de una unidad, no hay un único nombre sin
    ambigüedad que sumarle — ver `_lugar_llave_texto`)."""
    letra = _LETRA_POR_TIPO[tipo]
    cantidad = len(obtener_repositorio(conn, "Llave").listar(Tipo=tipo))
    nombre = f"Tipo llave {letra}{cantidad + 1}"
    if tipo == "Edificio" and id_edificio is not None:
        edificio = obtener_repositorio(conn, "Edificio").obtener(id_edificio)
        if edificio is not None:
            nombre += f" - {edificio['Nombre']}"
    return nombre


def _lugar_llave_texto(conn: sqlite3.Connection, llave: sqlite3.Row) -> str:
    """Texto que describe a qué abre un Tipo de llave, para el profesional
    en el concepto de depósito/reintegro de la liquidación — distinto del
    Nombre interno ("Tipo llave U1"), que es solo para uso administrativo
    en pantalla. Si el tipo abre más de una unidad a la vez (cerradura
    gemela, sea del mismo edificio o de otro) no se puede nombrar una
    sola sin ambigüedad, así que queda genérico ("unidad", sin precisar
    cuál) — confirmado por la clienta."""
    accesos = obtener_repositorio(conn, "LlaveAcceso").listar(IdLlave=llave["IdLlave"])
    if llave["Tipo"] == "Edificio":
        if not accesos:
            return "edificio"
        edificio = obtener_repositorio(conn, "Edificio").obtener(accesos[0]["IdEdificio"])
        return f"edificio {edificio['Nombre']}" if edificio else "edificio"
    if llave["Tipo"] == "Unidad":
        if len(accesos) != 1 or accesos[0]["IdUnidad"] is None:
            return "unidad"
        acceso = accesos[0]
        edificio = obtener_repositorio(conn, "Edificio").obtener(acceso["IdEdificio"])
        unidad = obtener_repositorio(conn, "Unidad").obtener(acceso["IdUnidad"])
        if unidad is None or edificio is None:
            return "unidad"
        return f"unidad del {unidad['Departamento']} del edificio {edificio['Nombre']}"
    return ""


def crear_llave(
    conn: sqlite3.Connection, *, tipo: str = "No especificada", valor_deposito_actual: float = 0.0,
    observacion: str | None = None, id_edificio: int | None = None,
) -> int:
    nombre = siguiente_nombre_llave(conn, tipo, id_edificio=id_edificio)
    repo = obtener_repositorio(conn, "Llave")
    return repo.crear(
        Nombre=nombre, Tipo=tipo, ValorDepositoActual=valor_deposito_actual, Observacion=observacion, Activo=1,
    )


def agregar_acceso_llave(
    conn: sqlite3.Connection, *, id_llave: int, id_edificio: int, id_unidad: int | None = None,
    nombre: str | None = None, observacion: str | None = None,
) -> int:
    """Sección 3.7: valida el alcance según el Tipo de la llave antes de
    agregar el acceso (LlaveAcceso). Una llave de Tipo Edificio abre un
    solo edificio — no puede tener accesos a más de uno distinto. Una de
    Tipo Unidad apunta a una unidad puntual — "todas las unidades del
    edificio" (IdUnidad NULL) no tiene sentido para ese tipo. Tipo No
    especificada no valida nada (alcance libre)."""
    llave = obtener_repositorio(conn, "Llave").obtener(id_llave)
    if llave is None:
        raise ValueError(f"No existe la llave #{id_llave}")

    if llave["Tipo"] == "Edificio":
        edificios_actuales = {a["IdEdificio"] for a in obtener_repositorio(conn, "LlaveAcceso").listar(IdLlave=id_llave)}
        if edificios_actuales and edificios_actuales != {id_edificio}:
            raise ValueError(
                "Una llave de Tipo Edificio solo puede dar acceso a un edificio; "
                "esta ya tiene un acceso configurado a otro distinto"
            )
    elif llave["Tipo"] == "Unidad" and id_unidad is None:
        raise ValueError('Una llave de Tipo Unidad necesita una unidad puntual, no "todas las unidades"')

    return obtener_repositorio(conn, "LlaveAcceso").crear(
        IdLlave=id_llave, IdEdificio=id_edificio, IdUnidad=id_unidad, Nombre=nombre, Observacion=observacion,
    )


def _asignaciones_cerradas(conn: sqlite3.Connection) -> set[int]:
    return {
        f["IdAsignacion"] for f in conn.execute(
            "SELECT IdAsignacion FROM LlaveMovimiento WHERE IdAsignacion IS NOT NULL"
        ).fetchall()
    }


def resumen_stock(conn: sqlite3.Connection, id_llave: int) -> dict:
    """Ingresadas/perdidas/existentes/asignadas/disponibles de un Tipo de
    llave, calculadas en vivo a partir del libro de movimientos (no se
    guardan como campos aparte, para que nunca puedan desincronizarse)."""
    movimientos = obtener_repositorio(conn, "LlaveMovimiento").listar(IdLlave=id_llave)
    ingresadas = sum(m["Cantidad"] for m in movimientos if m["Tipo"] == "Ingreso")
    perdidas = sum(m["Cantidad"] for m in movimientos if m["Tipo"] == "Pérdida")
    cerradas = _asignaciones_cerradas(conn)
    asignadas = sum(1 for m in movimientos if m["Tipo"] == "Asignación" and m["IdMovimiento"] not in cerradas)
    existentes = ingresadas - perdidas
    return {
        "ingresadas": ingresadas, "perdidas": perdidas, "existentes": existentes,
        "asignadas": asignadas, "disponibles": existentes - asignadas,
    }


def ingresar_copias(
    conn: sqlite3.Connection, *, id_llave: int, cantidad: int = 1, fecha: str | None = None,
    observacion: str | None = None,
) -> int:
    if cantidad < 1:
        raise ValueError("La cantidad a ingresar tiene que ser al menos 1")
    llave = obtener_repositorio(conn, "Llave").obtener(id_llave)
    if llave is None:
        raise ValueError(f"No existe la llave #{id_llave}")
    return obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Ingreso", Fecha=fecha or fecha_actual(conn).isoformat(),
        Cantidad=cantidad, Observacion=observacion,
    )


def asignar_llave(
    conn: sqlite3.Connection, *, id_llave: int, id_profesional: int, fecha: str | None = None,
    cobrar_deposito: bool = False, ajuste_sin_cobro: bool = False, monto_cobrado: float | None = None,
    periodo_imputado: str | None = None, observacion: str | None = None,
) -> int:
    """`ajuste_sin_cobro` (pedido explícito de la clienta: "un mix entre
    las otras dos opciones, no se cobra, pero recuerda que en el caso de
    reintegro de llaves hay que devolver el depósito... para hacer
    ajustes fáciles por llaves que me quedaron mal asignadas desde
    antes") no genera ningún `CargoEspecial` (igual que `cobrar_
    deposito=False`), pero sí guarda `MontoCobrado` — mismo campo que ya
    usa `devolver_llave` como default del monto a reintegrar — para que
    la devolución de esta asignación recuerde sola que corresponde
    reintegrar ese importe, aunque nunca se lo haya cobrado. Mutuamente
    excluyente con `cobrar_deposito` a nivel de GUI (el combo "Depósito"
    solo ofrece un estado a la vez); si llegaran los dos en `True` por
    código, `cobrar_deposito` gana (genera el cargo real)."""
    llave = obtener_repositorio(conn, "Llave").obtener(id_llave)
    if llave is None:
        raise ValueError(f"No existe la llave #{id_llave}")
    if resumen_stock(conn, id_llave)["disponibles"] <= 0:
        raise ValueError(f"No hay copias disponibles de {llave['Nombre']} para asignar")
    # Confirmado por la clienta: "no se puede hacer ningún otro movimiento
    # con ellos" — ya excluidos del combo de "Asignar" (defensa en
    # profundidad a nivel de negocio, mismo criterio que `reservas.
    # _validar_categoria_reserva`). El depósito (B/E) lo resuelve solo
    # `crear_cargo_especial` más abajo, vía `resolver_profesional_para_
    # cargo`, así que acá solo hace falta bloquear C — lo único que no
    # puede ni siquiera recibir la llave a nivel de stock. Si `id_
    # profesional` no corresponde a ningún registro, no es asunto de
    # este chequeo (comportamiento de siempre, sin tocar).
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    if profesional is not None and profesional["CategoriaProfesional"] == "C":
        raise ValueError("Un profesional categoría C no puede recibir ninguna llave.")

    if (cobrar_deposito or ajuste_sin_cobro) and monto_cobrado is None:
        monto_cobrado = llave["ValorDepositoActual"]

    # "Período imputado" (pedido explícito de la clienta: columna nueva
    # en "Movimientos de llaves") solo tiene sentido cuando efectivamente
    # se generó un cargo por depósito — queda en blanco para una
    # asignación bonificada o de ajuste (ninguna de las dos genera
    # `CargoEspecial`), igual que ya queda en blanco "Dep. cobrado".
    periodo_resuelto = (periodo_imputado or periodo_actual(conn)) if cobrar_deposito and monto_cobrado else None

    repo = obtener_repositorio(conn, "LlaveMovimiento")
    id_movimiento = repo.crear(
        IdLlave=id_llave, Tipo="Asignación", Fecha=fecha or fecha_actual(conn).isoformat(),
        IdProfesional=id_profesional, Cantidad=1,
        DepositoCobrado=int(cobrar_deposito), MontoCobrado=monto_cobrado, Observacion=observacion,
        AjusteSinCobro=int(ajuste_sin_cobro and not cobrar_deposito),
        PeriodoImputado=periodo_resuelto,
    )

    if cobrar_deposito and monto_cobrado:
        concepto = f"Depósito llave {_lugar_llave_texto(conn, llave)}".rstrip()
        crear_cargo_especial(
            conn, id_profesional=id_profesional, tipo="Débito",
            concepto=concepto, monto=monto_cobrado,
            periodo_imputado=periodo_resuelto, id_llave=id_llave,
        )
    return id_movimiento


def _asignacion_abierta(conn: sqlite3.Connection, id_asignacion: int) -> sqlite3.Row:
    asignacion = obtener_repositorio(conn, "LlaveMovimiento").obtener(id_asignacion)
    if asignacion is None or asignacion["Tipo"] != "Asignación":
        raise ValueError(f"No existe la asignación #{id_asignacion}")
    if id_asignacion in _asignaciones_cerradas(conn):
        raise ValueError(f"La asignación #{id_asignacion} ya tiene una devolución o pérdida registrada")
    return asignacion


def devolver_llave(
    conn: sqlite3.Connection, id_asignacion: int, *, fecha: str | None = None,
    reintegrar_deposito: bool = False, monto_reintegrado: float | None = None,
    periodo_imputado: str | None = None, observacion: str | None = None,
) -> int:
    asignacion = _asignacion_abierta(conn, id_asignacion)
    llave = obtener_repositorio(conn, "Llave").obtener(asignacion["IdLlave"])

    if reintegrar_deposito and monto_reintegrado is None:
        monto_reintegrado = asignacion["MontoCobrado"] or 0.0

    # Mismo criterio que `asignar_llave`: "Período imputado" solo tiene
    # sentido cuando efectivamente se generó un cargo, queda en blanco
    # para una devolución sin reintegro.
    periodo_resuelto = (
        (periodo_imputado or periodo_actual(conn)) if reintegrar_deposito and monto_reintegrado else None
    )

    id_movimiento = obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=asignacion["IdLlave"], Tipo="Devolución", Fecha=fecha or fecha_actual(conn).isoformat(),
        IdProfesional=asignacion["IdProfesional"], Cantidad=1, IdAsignacion=id_asignacion,
        DepositoReintegrado=int(reintegrar_deposito), MontoReintegrado=monto_reintegrado, Observacion=observacion,
        PeriodoImputado=periodo_resuelto,
    )

    if reintegrar_deposito and monto_reintegrado:
        concepto = f"Reintegro depósito llave {_lugar_llave_texto(conn, llave)}".rstrip()
        crear_cargo_especial(
            conn, id_profesional=asignacion["IdProfesional"], tipo="Crédito",
            concepto=concepto, monto=-monto_reintegrado,
            periodo_imputado=periodo_resuelto, id_llave=llave["IdLlave"],
        )
    return id_movimiento


def registrar_perdida(
    conn: sqlite3.Connection, *, id_asignacion: int | None = None, id_llave: int | None = None,
    cantidad: int = 1, fecha: str | None = None, observacion: str | None = None,
) -> int:
    """Dos formas de perder una copia:

    - `id_asignacion`: la tenía un profesional (cierra esa Asignación,
      igual que una Devolución). El depósito cobrado queda perdido, nunca
      se reintegra (responsabilidad del profesional cuidar su juego de
      llaves). Si más adelante se le da una copia nueva, es una
      asignación nueva e independiente que vuelve a cobrar depósito.
    - `id_llave` + `cantidad`: se pierde/extravía stock que todavía no se
      había asignado a nadie (ej. se traspapelan copias en el cajón) — no
      hay profesional ni depósito involucrado, solo se da de baja del
      stock disponible."""
    if id_asignacion is not None:
        asignacion = _asignacion_abierta(conn, id_asignacion)
        return obtener_repositorio(conn, "LlaveMovimiento").crear(
            IdLlave=asignacion["IdLlave"], Tipo="Pérdida", Fecha=fecha or fecha_actual(conn).isoformat(),
            IdProfesional=asignacion["IdProfesional"], Cantidad=1, IdAsignacion=id_asignacion,
            Observacion=observacion,
        )
    if id_llave is None:
        raise ValueError("Hay que indicar una asignación abierta o un Tipo de llave")
    if cantidad < 1:
        raise ValueError("La cantidad a dar de baja tiene que ser al menos 1")
    disponibles = resumen_stock(conn, id_llave)["disponibles"]
    if cantidad > disponibles:
        raise ValueError(f"Solo hay {disponibles} copias disponibles para dar de baja")
    return obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Pérdida", Fecha=fecha or fecha_actual(conn).isoformat(),
        Cantidad=cantidad, Observacion=observacion,
    )


def _tiene_asignacion_abierta_de_alguna(conn: sqlite3.Connection, id_profesional: int, ids_llave: set[int]) -> bool:
    if not ids_llave:
        return False
    cerradas = _asignaciones_cerradas(conn)
    repo_movimientos = obtener_repositorio(conn, "LlaveMovimiento")
    for id_llave in ids_llave:
        for movimiento in repo_movimientos.listar(IdLlave=id_llave, IdProfesional=id_profesional, Tipo="Asignación"):
            if movimiento["IdMovimiento"] not in cerradas:
                return True
    return False


def llaves_faltantes_para_reserva(conn: sqlite3.Connection, *, id_profesional: int, id_consultorio: int) -> list[str]:
    """Pedido explícito de la clienta: al cargar una reserva (regular o
    aislada), chequear si el profesional tiene las llaves de acceso al
    edificio y a la unidad del consultorio reservado. Devuelve una
    descripción por cada acceso que le falta (edificio y/o unidad) —
    lista vacía si tiene todo lo necesario, o si ese lugar no tiene
    ninguna Llave ACTIVA configurada (nada para chequear ahí).

    "Tener" un acceso significa: alguna Llave activa cuyo LlaveAcceso
    cubra ese edificio/unidad tiene una Asignación ABIERTA (sin
    Devolución/Pérdida) a nombre de este profesional — no importa cuál
    de las llaves que abren ese lugar sea, alcanza con una. El chequeo es
    puramente informativo: la clienta aclaró explícitamente que un
    profesional sin la llave puede igual atender ahí haciéndose abrir por
    otro profesional presente en ese momento — por eso esto nunca
    bloquea la carga, solo avisa (`_confirmar_llaves_faltantes` en
    `reservas.py` es quien arma el cartel con Confirmar/Cancelar)."""
    consultorio = obtener_repositorio(conn, "Consultorio").obtener(id_consultorio)
    if consultorio is None:
        return []
    unidad = obtener_repositorio(conn, "Unidad").obtener(consultorio["IdUnidad"])
    if unidad is None:
        return []
    edificio = obtener_repositorio(conn, "Edificio").obtener(unidad["IdEdificio"])
    if edificio is None:
        return []

    repo_llaves = obtener_repositorio(conn, "Llave")

    def _llaves_activas(accesos: list[sqlite3.Row]) -> set[int]:
        ids = set()
        for acceso in accesos:
            llave = repo_llaves.obtener(acceso["IdLlave"])
            if llave is not None and llave["Activo"]:
                ids.add(acceso["IdLlave"])
        return ids

    repo_accesos = obtener_repositorio(conn, "LlaveAcceso")
    # Acceso a nivel EDIFICIO: filas de LlaveAcceso de ese edificio sin
    # unidad puntual (IdUnidad NULL) — una llave con una unidad puntual
    # solo abre esa unidad, no el edificio entero. `.listar(IdUnidad=None)`
    # no sirve para este filtro (una comparación SQL "= NULL" nunca es
    # verdadera), por eso se filtra en Python sobre TODOS los accesos del
    # edificio en vez de pedírselo al repositorio.
    ids_llave_edificio = _llaves_activas(
        [a for a in repo_accesos.listar(IdEdificio=unidad["IdEdificio"]) if a["IdUnidad"] is None]
    )
    ids_llave_unidad = _llaves_activas(repo_accesos.listar(IdUnidad=unidad["IdUnidad"]))

    faltantes = []
    if ids_llave_edificio and not _tiene_asignacion_abierta_de_alguna(conn, id_profesional, ids_llave_edificio):
        faltantes.append(f"la llave del edificio {edificio['Nombre']}")
    if ids_llave_unidad and not _tiene_asignacion_abierta_de_alguna(conn, id_profesional, ids_llave_unidad):
        faltantes.append(f"la llave de la unidad {unidad['Departamento']}")
    return faltantes
