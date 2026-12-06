from datetime import date

import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.placas import (
    agregar_a_cola_impresion,
    asignar_placa,
    liberar_posicion,
    listar_cola_impresion,
    listar_placas,
    nombre_estandar,
    nombre_grabado,
    personalizacion_del_profesional,
    placa_existente_en_unidad,
    placa_faltante_para_reserva,
    placa_se_podria_liberar,
    posiciones_libres,
    quitar_de_cola_impresion,
    texto_para_imprimir,
    vaciar_cola_impresion,
)
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _id_localidad(conn, nombre: str | None) -> int | None:
    if nombre is None:
        return None
    fila = conn.execute("SELECT IdLocalidad FROM Localidad WHERE Localidad = ?", (nombre,)).fetchone()
    return fila["IdLocalidad"] if fila else obtener_repositorio(conn, "Localidad").crear(Localidad=nombre)


def _crear_unidad(conn, nombre_edificio="Ramos 1", departamento="1ro A", localidad=None, limite_placas=10):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(
        Nombre=nombre_edificio, IdLocalidad=_id_localidad(conn, localidad)
    )
    id_unidad = obtener_repositorio(conn, "Unidad").crear(
        IdEdificio=id_edificio, Departamento=departamento, CantLimitePlacas=limite_placas,
    )
    return id_edificio, id_unidad


def _crear_profesional(conn, apellido="Lo Veci", nombre_pila="Virginia", tratamiento="Lic."):
    return obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido=apellido, NombrePila=nombre_pila, Tratamiento=tratamiento,
    )


def test_nombre_estandar_junta_tratamiento_nombre_apellido(conn):
    id_profesional = _crear_profesional(conn)
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert nombre_estandar(profesional) == "Lic. Virginia Lo Veci"


def test_nombre_grabado_usa_el_personalizado_si_corresponde(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    id_placa = asignar_placa(
        conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional,
        es_personalizada=True, nombre_grabado_personalizado="Virginia",
    )
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert nombre_grabado(placa, profesional) == "Virginia"


def test_nombre_grabado_no_personalizada_usa_el_estandar(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert nombre_grabado(placa, profesional) == "Lic. Virginia Lo Veci"


def test_texto_para_imprimir_sin_lineas_usa_el_estandar(conn):
    id_profesional = _crear_profesional(conn)
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert texto_para_imprimir(profesional) == "Lic. Virginia Lo Veci"


def test_texto_para_imprimir_con_una_linea(conn):
    id_profesional = _crear_profesional(conn)
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert texto_para_imprimir(profesional, linea1="Virginia") == "Virginia"


def test_texto_para_imprimir_con_dos_lineas(conn):
    id_profesional = _crear_profesional(conn)
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    texto = texto_para_imprimir(profesional, linea1="Lic. Silvina Pugliese", linea2='Equipo "Sol terapias"')
    assert texto == 'Lic. Silvina Pugliese\nEquipo "Sol terapias"'


def test_nombre_grabado_con_dos_lineas_guarda_el_salto_real(conn):
    """El diálogo de Asignar/Reasignar guarda dos líneas separadas por un
    salto real (mismo formato que texto_para_imprimir) — nombre_grabado
    devuelve ese texto tal cual, sin transformar nada (la barra " / " es
    puramente de la tabla de la GUI, ver test_gui_placas.py)."""
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    id_placa = asignar_placa(
        conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional,
        es_personalizada=True, nombre_grabado_personalizado="Lic. Agustina Viavattene\nEquipo Nutri Oeste",
    )
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    assert nombre_grabado(placa, profesional) == "Lic. Agustina Viavattene\nEquipo Nutri Oeste"


# --------------------------------------------------- personalizacion_del_profesional


def test_personalizacion_sin_placa_devuelve_none(conn):
    id_profesional = _crear_profesional(conn)
    assert personalizacion_del_profesional(conn, id_profesional) is None


def test_personalizacion_con_placa_no_personalizada_devuelve_none(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    assert personalizacion_del_profesional(conn, id_profesional) is None


def test_personalizacion_con_placa_personalizada_devuelve_el_nombre_guardado(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    asignar_placa(
        conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional,
        es_personalizada=True, nombre_grabado_personalizado="Equipo Nutri Oeste",
    )
    assert personalizacion_del_profesional(conn, id_profesional) == "Equipo Nutri Oeste"


def test_personalizacion_con_dos_lineas_devuelve_el_salto_real(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    asignar_placa(
        conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional,
        es_personalizada=True, nombre_grabado_personalizado="Lic. Agustina Viavattene\nEquipo Nutri Oeste",
    )
    assert personalizacion_del_profesional(conn, id_profesional) == "Lic. Agustina Viavattene\nEquipo Nutri Oeste"


def test_personalizacion_no_cuenta_la_de_otro_profesional(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn, apellido="Uno")
    id_otro = _crear_profesional(conn, apellido="Otro")
    asignar_placa(
        conn, id_unidad=id_unidad, posicion=1, id_profesional=id_otro,
        es_personalizada=True, nombre_grabado_personalizado="Del otro",
    )
    assert personalizacion_del_profesional(conn, id_profesional) is None


def test_asignar_placa_rechaza_posicion_fuera_de_rango(conn):
    _, id_unidad = _crear_unidad(conn, limite_placas=5)
    id_profesional = _crear_profesional(conn)
    with pytest.raises(ValueError):
        asignar_placa(conn, id_unidad=id_unidad, posicion=6, id_profesional=id_profesional)
    with pytest.raises(ValueError):
        asignar_placa(conn, id_unidad=id_unidad, posicion=0, id_profesional=id_profesional)


def test_asignar_placa_rechaza_profesional_inexistente(conn):
    _, id_unidad = _crear_unidad(conn)
    with pytest.raises(ValueError):
        asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=99999)


def test_asignar_placa_en_posicion_ocupada_pisa_el_mismo_registro(conn):
    """Coincide con lo físico: la clienta rompe la placa vieja y arma la
    nueva antes de tocar el sistema — no se guarda ningún historial."""
    _, id_unidad = _crear_unidad(conn)
    id_profesional_viejo = _crear_profesional(conn, apellido="Viejo")
    id_profesional_nuevo = _crear_profesional(conn, apellido="Nuevo")

    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional_viejo)
    id_placa_reasignada = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional_nuevo)

    assert id_placa == id_placa_reasignada
    placas = obtener_repositorio(conn, "Placa").listar(IdUnidad=id_unidad)
    assert len(placas) == 1
    assert placas[0]["IdProfesional"] == id_profesional_nuevo


def test_reasignar_sin_personalizar_borra_el_nombre_personalizado_anterior(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional_viejo = _crear_profesional(conn, apellido="Viejo")
    id_profesional_nuevo = _crear_profesional(conn, apellido="Nuevo")
    asignar_placa(
        conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional_viejo,
        es_personalizada=True, nombre_grabado_personalizado="Apodo",
    )

    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional_nuevo)

    placa = obtener_repositorio(conn, "Placa").listar(IdUnidad=id_unidad)[0]
    assert placa["EsPersonalizada"] == 0
    assert placa["NombreGrabado"] is None


def test_placa_existente_en_unidad_detecta_otra_posicion_del_mismo_profesional(conn):
    """Bug real reportado por la clienta (caso testigo R108: placas 25 y
    29 del mismo tablero, las dos a su nombre) — tener dos placas en la
    MISMA unidad nunca tuvo sentido (a diferencia de en unidades
    distintas, que sí es un caso válido)."""
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)

    duplicada = placa_existente_en_unidad(
        conn, id_unidad=id_unidad, id_profesional=id_profesional, excluir_posicion=2,
    )
    assert duplicada is not None
    assert duplicada["PosicionTablero"] == 1


def test_placa_existente_en_unidad_excluye_la_propia_posicion(conn):
    """Al reasignar la MISMA posición al mismo profesional (sin cambiar
    nada), no cuenta como duplicado."""
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)

    assert placa_existente_en_unidad(
        conn, id_unidad=id_unidad, id_profesional=id_profesional, excluir_posicion=1,
    ) is None


def test_placa_existente_en_unidad_no_cuenta_otra_unidad(conn):
    """Dos placas en unidades DISTINTAS sigue siendo válido (ej. una
    estándar en una y una personalizada en otra) — no se avisa por eso."""
    _, id_unidad_1 = _crear_unidad(conn, departamento="1ro A")
    _, id_unidad_2 = _crear_unidad(conn, departamento="2do B")
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad_1, posicion=1, id_profesional=id_profesional)

    assert placa_existente_en_unidad(
        conn, id_unidad=id_unidad_2, id_profesional=id_profesional, excluir_posicion=1,
    ) is None


def test_posiciones_libres_excluye_las_ocupadas(conn):
    _, id_unidad = _crear_unidad(conn, limite_placas=3)
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad, posicion=2, id_profesional=id_profesional)
    assert posiciones_libres(conn, id_unidad) == [1, 3]


def test_posiciones_libres_sin_capacidad_configurada_no_ofrece_nada(conn):
    _, id_unidad = _crear_unidad(conn, limite_placas=0)
    assert posiciones_libres(conn, id_unidad) == []


def test_liberar_posicion_borra_el_registro(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)

    liberar_posicion(conn, id_placa)

    assert obtener_repositorio(conn, "Placa").obtener(id_placa) is None
    assert posiciones_libres(conn, id_unidad) == list(range(1, 11))


def test_placa_sigue_figurando_aunque_el_profesional_ya_no_trabaje_ahi(conn):
    """A pedido de la clienta: no hay ningún estado de "vigente"/"no
    vigente" — el registro se deja tal cual hasta que se reasigna a
    mano, sin que el sistema avise nada."""
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)

    placas = listar_placas(conn, id_profesional=id_profesional)

    assert len(placas) == 1
    assert placas[0]["IdUnidad"] == id_unidad


def test_listar_placas_filtra_por_profesional(conn):
    _, id_unidad = _crear_unidad(conn)
    id_1 = _crear_profesional(conn, apellido="Uno")
    id_2 = _crear_profesional(conn, apellido="Dos")
    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_1)
    asignar_placa(conn, id_unidad=id_unidad, posicion=2, id_profesional=id_2)

    placas = listar_placas(conn, id_profesional=id_1)

    assert len(placas) == 1
    assert placas[0]["IdProfesional"] == id_1


def test_listar_placas_filtra_por_localidad_edificio_y_unidad(conn):
    _, id_unidad_a = _crear_unidad(conn, nombre_edificio="Torre A", departamento="1A", localidad="Ramos Mejía")
    id_edificio_b, id_unidad_b = _crear_unidad(conn, nombre_edificio="Torre B", departamento="1B", localidad="Haedo")
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad_a, posicion=1, id_profesional=id_profesional)
    asignar_placa(conn, id_unidad=id_unidad_b, posicion=1, id_profesional=id_profesional)

    assert len(listar_placas(conn, ids_localidad=[_id_localidad(conn, "Ramos Mejía")])) == 1
    assert len(listar_placas(conn, ids_edificio=[id_edificio_b])) == 1
    assert len(listar_placas(conn, ids_unidad=[id_unidad_a])) == 1
    assert len(listar_placas(conn)) == 2


def test_listar_placas_ordena_por_edificio_unidad_y_posicion(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad, posicion=2, id_profesional=id_profesional)
    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)

    placas = listar_placas(conn)

    assert [p["PosicionTablero"] for p in placas] == [1, 2]


# ------------------------------------------------- placa_faltante_para_reserva


def _crear_consultorio(conn, id_unidad):
    return obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_unidad, NumeroConsultorio=1)


def test_placa_faltante_sin_placa_asignada_la_reporta(conn):
    _, id_unidad = _crear_unidad(conn, departamento="1ro A")
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_profesional = _crear_profesional(conn)

    faltantes = placa_faltante_para_reserva(conn, id_profesional=id_profesional, id_consultorio=id_consultorio)

    assert faltantes == ["la placa de la unidad 1ro A"]


def test_placa_faltante_con_placa_asignada_no_reporta_nada(conn):
    _, id_unidad = _crear_unidad(conn)
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)

    assert placa_faltante_para_reserva(conn, id_profesional=id_profesional, id_consultorio=id_consultorio) == []


def test_placa_faltante_alcanza_con_cualquier_posicion_del_tablero(conn):
    """No importa en qué posición del tablero tenga la placa, alcanza con
    que tenga alguna en esa unidad."""
    _, id_unidad = _crear_unidad(conn, limite_placas=5)
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_profesional = _crear_profesional(conn)
    asignar_placa(conn, id_unidad=id_unidad, posicion=3, id_profesional=id_profesional)

    assert placa_faltante_para_reserva(conn, id_profesional=id_profesional, id_consultorio=id_consultorio) == []


def test_placa_faltante_no_cuenta_la_placa_de_otro_profesional(conn):
    _, id_unidad = _crear_unidad(conn, departamento="1ro A")
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_profesional = _crear_profesional(conn, apellido="Lo Veci")
    id_otro = _crear_profesional(conn, apellido="Otro")
    asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_otro)

    faltantes = placa_faltante_para_reserva(conn, id_profesional=id_profesional, id_consultorio=id_consultorio)

    assert faltantes == ["la placa de la unidad 1ro A"]


def test_placa_faltante_consultorio_inexistente_no_rompe(conn):
    id_profesional = _crear_profesional(conn)
    assert placa_faltante_para_reserva(conn, id_profesional=id_profesional, id_consultorio=99999) == []


# ------------------------------------------------------- placa_se_podria_liberar

_HOY = date(2026, 11, 16)


def _crear_reserva_regular(conn, id_profesional, id_consultorio, vigencia_fin=None):
    return obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=9, HoraFin=10, VigenciaInicio="2026-01-01", VigenciaFin=vigencia_fin,
    )


def _crear_aislada(conn, id_profesional, id_consultorio, fecha, estado="Confirmada"):
    return obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, Fecha=fecha,
        HoraInicio=9, HoraFin=10, Estado=estado,
    )


def test_placa_se_podria_liberar_r_sin_reserva_regular_en_la_unidad(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is True


def test_placa_se_podria_liberar_r_con_reserva_regular_activa_en_la_unidad_no_es_candidata(conn):
    _, id_unidad = _crear_unidad(conn)
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_profesional = _crear_profesional(conn)
    _crear_reserva_regular(conn, id_profesional, id_consultorio)
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is False


def test_placa_se_podria_liberar_r_reserva_en_otra_unidad_sigue_siendo_candidata(conn):
    """Pedido explícito de la clienta: solo importa la unidad de la
    placa — una reserva regular en otra unidad del espacio no cuenta."""
    _, id_unidad = _crear_unidad(conn, departamento="1ro A")
    _, id_unidad_otra = _crear_unidad(conn, nombre_edificio="Ramos 2", departamento="2do B")
    id_consultorio_otra = _crear_consultorio(conn, id_unidad_otra)
    id_profesional = _crear_profesional(conn)
    _crear_reserva_regular(conn, id_profesional, id_consultorio_otra)
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is True


def test_placa_se_podria_liberar_r_con_reserva_vencida_vuelve_a_ser_candidata(conn):
    _, id_unidad = _crear_unidad(conn)
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_profesional = _crear_profesional(conn)
    _crear_reserva_regular(conn, id_profesional, id_consultorio, vigencia_fin="2026-01-31")
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is True


def test_placa_se_podria_liberar_x_siempre_es_candidata(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, CategoriaProfesional="X")
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is True


def test_placa_se_podria_liberar_e_mira_la_reserva_del_cabeza_de_equipo(conn):
    _, id_unidad = _crear_unidad(conn)
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_cabeza = _crear_profesional(conn, apellido="Cabeza")
    _crear_reserva_regular(conn, id_cabeza, id_consultorio)
    id_e = _crear_profesional(conn, apellido="Equipo")
    obtener_repositorio(conn, "Profesional").actualizar(
        id_e, CategoriaProfesional="E", ProfesionalCabezaEquipo=id_cabeza,
    )
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_e)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is False


def test_placa_se_podria_liberar_e_candidata_si_el_cabeza_no_reserva_ahi(conn):
    _, id_unidad = _crear_unidad(conn)
    id_cabeza = _crear_profesional(conn, apellido="Cabeza")
    id_e = _crear_profesional(conn, apellido="Equipo")
    obtener_repositorio(conn, "Profesional").actualizar(
        id_e, CategoriaProfesional="E", ProfesionalCabezaEquipo=id_cabeza,
    )
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_e)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is True


def test_placa_se_podria_liberar_e_sin_cabeza_cargado_es_candidata(conn):
    _, id_unidad = _crear_unidad(conn)
    id_e = _crear_profesional(conn, apellido="Equipo")
    obtener_repositorio(conn, "Profesional").actualizar(id_e, CategoriaProfesional="E")
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_e)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is True


def test_placa_se_podria_liberar_a_con_aislada_reciente_no_es_candidata(conn):
    _, id_unidad = _crear_unidad(conn)
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_profesional = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, CategoriaProfesional="A")
    _crear_aislada(conn, id_profesional, id_consultorio, fecha="2026-11-01")
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is False


def test_placa_se_podria_liberar_a_con_aislada_de_mas_de_un_anio_es_candidata(conn):
    _, id_unidad = _crear_unidad(conn)
    id_consultorio = _crear_consultorio(conn, id_unidad)
    id_profesional = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, CategoriaProfesional="A")
    _crear_aislada(conn, id_profesional, id_consultorio, fecha="2025-11-01")
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is True


def test_placa_se_podria_liberar_a_mira_todo_el_espacio_no_solo_la_unidad(conn):
    """Pedido explícito de la clienta: para A, el año sin reservar se
    mira "en el espacio en general, no en la unidad solamente" — una
    aislada reciente en OTRA unidad también la saca de la lista."""
    _, id_unidad = _crear_unidad(conn, departamento="1ro A")
    _, id_unidad_otra = _crear_unidad(conn, nombre_edificio="Ramos 2", departamento="2do B")
    id_consultorio_otra = _crear_consultorio(conn, id_unidad_otra)
    id_profesional = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, CategoriaProfesional="A")
    _crear_aislada(conn, id_profesional, id_consultorio_otra, fecha="2026-11-01")
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is False


def test_placa_se_podria_liberar_a_sin_ninguna_aislada_nunca_es_candidata(conn):
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, CategoriaProfesional="A")
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is True


def test_placa_se_podria_liberar_b_nunca_es_candidata(conn):
    """La clienta no dio un criterio para B: queda siempre afuera."""
    _, id_unidad = _crear_unidad(conn)
    id_profesional = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, CategoriaProfesional="B")
    id_placa = asignar_placa(conn, id_unidad=id_unidad, posicion=1, id_profesional=id_profesional)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is False


def test_placa_se_podria_liberar_sin_profesional_asignado_no_es_candidata(conn):
    _, id_unidad = _crear_unidad(conn)
    id_placa = obtener_repositorio(conn, "Placa").crear(IdUnidad=id_unidad, PosicionTablero=1, IdProfesional=None)
    placa = obtener_repositorio(conn, "Placa").obtener(id_placa)
    assert placa_se_podria_liberar(conn, placa, hoy=_HOY) is False


# -------------------------------------------- cola de impresión persistida

def test_listar_cola_impresion_vacia_sin_nada_guardado(conn):
    assert listar_cola_impresion(conn) == []


def test_agregar_y_listar_cola_impresion_respeta_el_orden_de_carga(conn):
    id_1 = _crear_profesional(conn, apellido="Difalco")
    id_2 = _crear_profesional(conn, apellido="Franco")
    agregar_a_cola_impresion(conn, id_profesional=id_1, linea1=None, linea2=None, etiqueta_lista="Lic. Sol Difalco")
    agregar_a_cola_impresion(conn, id_profesional=id_2, linea1=None, linea2=None, etiqueta_lista="Lic. Lucía Franco")

    cola = listar_cola_impresion(conn)

    assert [f["EtiquetaLista"] for f in cola] == ["Lic. Sol Difalco", "Lic. Lucía Franco"]
    assert [f["IdProfesional"] for f in cola] == [id_1, id_2]


def test_agregar_a_cola_impresion_guarda_linea1_y_linea2(conn):
    id_profesional = _crear_profesional(conn)
    agregar_a_cola_impresion(
        conn, id_profesional=id_profesional, linea1="Equipo Sol", linea2="terapias", etiqueta_lista="Equipo Sol (personalizada)",
    )
    cola = listar_cola_impresion(conn)
    assert cola[0]["Linea1"] == "Equipo Sol"
    assert cola[0]["Linea2"] == "terapias"


def test_quitar_de_cola_impresion_borra_solo_ese_item(conn):
    id_profesional = _crear_profesional(conn)
    id_item_1 = agregar_a_cola_impresion(conn, id_profesional=id_profesional, linea1=None, linea2=None, etiqueta_lista="Uno")
    agregar_a_cola_impresion(conn, id_profesional=id_profesional, linea1=None, linea2=None, etiqueta_lista="Dos")

    quitar_de_cola_impresion(conn, id_item_1)

    cola = listar_cola_impresion(conn)
    assert [f["EtiquetaLista"] for f in cola] == ["Dos"]


def test_vaciar_cola_impresion_borra_todo(conn):
    id_profesional = _crear_profesional(conn)
    agregar_a_cola_impresion(conn, id_profesional=id_profesional, linea1=None, linea2=None, etiqueta_lista="Uno")
    agregar_a_cola_impresion(conn, id_profesional=id_profesional, linea1=None, linea2=None, etiqueta_lista="Dos")

    vaciar_cola_impresion(conn)

    assert listar_cola_impresion(conn) == []
