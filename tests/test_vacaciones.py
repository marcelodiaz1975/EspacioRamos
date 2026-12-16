import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.ausencias import crear_ausencia
from app.negocio.reservas import crear_reserva_aislada, modificar_reserva_regular
from app.negocio.vacaciones import (
    cancelar_vacacion,
    crear_vacacion,
    cupo_restante_actual,
    recalcular_vacacion,
    recalcular_vacaciones_consultorio,
    recalcular_vacaciones_profesional,
)
from app.negocio.valores import obtener_porcentaje_descuento
from app.repositorio.registro import obtener_repositorio

VALOR_HORA = 1000


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


@pytest.fixture
def consultorio(conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=VALOR_HORA,
    )


def _profesional_con_reserva(conn, consultorio, categoria="R", dias=("Lunes",), horas_por_dia=2):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional=categoria, Apellido="Lo Veci",
    )
    for dia in dias:
        obtener_repositorio(conn, "ReservaRegular").crear(
            IdProfesional=id_prof, IdConsultorio=consultorio, DiaSemana=dia,
            HoraInicio=10, HoraFin=10 + horas_por_dia, VigenciaInicio="2026-01-01",
        )
    return id_prof


def _valor_semanal_esperado(conn, horas_semanales):
    descuento_pct = obtener_porcentaje_descuento(conn, horas_semanales)
    return horas_semanales * VALOR_HORA * (1 - descuento_pct / 100)


def test_categoria_a_no_tiene_derecho_a_vacaciones(conn, consultorio):
    id_prof = _profesional_con_reserva(conn, consultorio, categoria="A")
    with pytest.raises(ValueError):
        crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-01", fecha_hasta="2026-08-07")


def test_sin_reserva_regular_no_tiene_derecho(conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Sin Reserva")
    with pytest.raises(ValueError):
        crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-01", fecha_hasta="2026-08-07")


def test_crear_vacacion_bloquea_si_se_superpone_con_ausencia_ya_cargada(conn, consultorio):
    """Pedido explícito de la clienta: bloquear la carga de cualquier
    ausencia (vacación, licencia o motivo personal) que se superponga,
    total o parcialmente, con otra ya cargada al mismo profesional —
    sin importar el tipo de ninguna de las dos."""
    id_prof = _profesional_con_reserva(conn, consultorio)
    crear_ausencia(conn, id_profesional=id_prof, fecha_desde="2026-08-05", fecha_hasta="2026-08-05")

    with pytest.raises(ValueError, match="ausencia"):
        crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-01", fecha_hasta="2026-08-07")


def test_vacacion_puede_cruzar_de_un_mes_a_otro_dentro_del_mismo_anio(conn, consultorio):
    id_prof = _profesional_con_reserva(conn, consultorio)
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-25", fecha_hasta="2026-09-05")


def test_vacacion_no_puede_cruzar_de_un_anio_a_otro(conn, consultorio):
    id_prof = _profesional_con_reserva(conn, consultorio)
    with pytest.raises(ValueError):
        crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-12-28", fecha_hasta="2027-01-04")


def test_vacacion_dentro_del_mismo_mes_no_falla(conn, consultorio):
    id_prof = _profesional_con_reserva(conn, consultorio)
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-01", fecha_hasta="2026-08-31")


def test_vacacion_cubre_todos_los_dias_reservados_de_la_semana(conn, consultorio):
    # reserva los 7 días de la semana, 2hs cada uno -> 14hs/semana
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, dias=dias, horas_por_dia=2)
    valor_semanal = _valor_semanal_esperado(conn, horas_semanales=14)

    # 2026-08-03 (lunes) a 2026-08-09 (domingo): la semana completa
    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-09",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert advertencias == []
    assert vacacion["ValorSemanalAlMomentoDelRegistro"] == pytest.approx(valor_semanal)
    assert vacacion["ValorBonificado"] == pytest.approx(valor_semanal)
    assert vacacion["FraccionSemanaConsumida"] == pytest.approx(1.0)
    assert vacacion["CupoConsumidoPorcentaje"] == pytest.approx(50.0)  # 1 de 2 semanas
    assert vacacion["CupoRestantePorcentaje"] == pytest.approx(50.0)


def test_vacacion_solo_bonifica_dias_efectivamente_reservados(conn, consultorio):
    # solo reserva lunes y miércoles, 2hs cada uno -> 4hs/semana
    id_prof = _profesional_con_reserva(conn, consultorio, dias=("Lunes", "Miércoles"), horas_por_dia=2)
    valor_semanal = _valor_semanal_esperado(conn, horas_semanales=4)
    valor_por_dia_reservado = 2 * VALOR_HORA * (1 - obtener_porcentaje_descuento(conn, 4) / 100)

    # 2026-08-03 (lunes) a 2026-08-05 (miércoles): toca lunes y miércoles, no martes
    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-05",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert advertencias == []
    esperado_bonificado = 2 * valor_por_dia_reservado  # lunes + miércoles
    assert vacacion["ValorBonificado"] == pytest.approx(esperado_bonificado)
    assert vacacion["FraccionSemanaConsumida"] == pytest.approx(esperado_bonificado / valor_semanal)


def test_vacacion_no_bonifica_de_mas_un_dia_que_ya_es_feriado(conn, consultorio):
    """Bug real reportado por la clienta (con un caso de licencia, mismo
    mecanismo compartido): un feriado DENTRO del rango de la ausencia
    volvía a sumarse al ValorBonificado, pese a que ese mismo día ya se
    descuenta aparte en la liquidación como feriado — quedaba
    descontado dos veces. Acá: solo reserva lunes, y el único lunes de
    la semana de vacaciones (2026-08-03) se carga como feriado nacional
    (100% por default) — el ValorBonificado tiene que quedar en 0, no
    en el valor de ese lunes."""
    id_prof = _profesional_con_reserva(conn, consultorio, dias=("Lunes",), horas_por_dia=2)
    obtener_repositorio(conn, "FechasEspeciales").crear(
        Fecha="2026-08-03", Descripcion="Feriado de prueba", Tipo="Feriado nacional",
    )

    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-09",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert advertencias == []
    assert vacacion["ValorBonificado"] == pytest.approx(0.0)


def test_vacacion_que_excede_cupo_no_bloquea_y_prorratea(conn, consultorio):
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, dias=dias, horas_por_dia=2)

    # consume el cupo completo (2 semanas) de entrada
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-01-05", fecha_hasta="2026-01-18")

    # una semana más, ya sin cupo disponible
    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-03-02", fecha_hasta="2026-03-08",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert len(advertencias) == 1
    assert "excede el cupo" in advertencias[0]
    assert vacacion["ValorBonificado"] == pytest.approx(0.0, abs=1e-6)
    assert vacacion["FraccionSemanaConsumida"] == pytest.approx(0.0, abs=1e-9)
    assert vacacion["CupoConsumidoPorcentaje"] == pytest.approx(100.0)
    assert vacacion["CupoRestantePorcentaje"] == pytest.approx(0.0, abs=1e-6)


def test_vacacion_parcialmente_dentro_del_cupo_se_prorratea(conn, consultorio):
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, dias=dias, horas_por_dia=2)

    # consume 10/7 semanas (~1.43) del cupo de 2: reserva los 7 días, la
    # vacación cubre 10 días corridos -> 10 días reservados bonificados
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-01-05", fecha_hasta="2026-01-14")

    # pide 1 semana más (quedan 4/7 semanas de cupo, ~0.57)
    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-03-02", fecha_hasta="2026-03-08",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert len(advertencias) == 1
    assert vacacion["FraccionSemanaConsumida"] == pytest.approx(4 / 7)
    assert vacacion["CupoConsumidoPorcentaje"] == pytest.approx(100.0)
    assert vacacion["ValorBonificado"] > 0
    assert vacacion["ValorBonificado"] < vacacion["ValorSemanalAlMomentoDelRegistro"]


def test_categoria_b_no_genera_descuento_pero_consume_cupo(conn, consultorio):
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, categoria="B", dias=dias, horas_por_dia=2)

    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-09",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert advertencias == []
    assert vacacion["ValorBonificado"] == 0.0
    assert vacacion["FraccionSemanaConsumida"] == pytest.approx(1.0)
    assert vacacion["CupoConsumidoPorcentaje"] == pytest.approx(50.0)


def test_cupo_por_anio_no_se_mezcla(conn, consultorio):
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, dias=dias, horas_por_dia=2)
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-01-05", fecha_hasta="2026-01-18")  # 2 semanas 2026

    # el cupo de 2027 debería estar entero disponible
    id_vacacion, advertencias = crear_vacacion(
        conn, id_profesional=id_prof, fecha_desde="2027-01-04", fecha_hasta="2027-01-10",
    )
    vacacion = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert advertencias == []
    assert vacacion["CupoConsumidoPorcentaje"] == pytest.approx(50.0)


def test_vacacion_libera_consultorio_para_aislada_de_otro_profesional(conn, consultorio):
    """DC-05 §1.1, confirmado por el usuario: una vacación libera el
    consultorio para asignar aisladas a otro profesional, igual que una
    Ausencia."""
    id_prof = _profesional_con_reserva(conn, consultorio)  # Lunes 10-12
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Gomez")
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-10", fecha_hasta="2026-08-10")

    id_reserva, advertencias = crear_reserva_aislada(
        conn, id_profesional=otro_profesional, id_consultorio=consultorio,
        fecha="2026-08-10", hora_inicio=10, hora_fin=11,
    )
    assert id_reserva is not None
    assert advertencias == []


def test_cancelar_vacacion_sin_aisladas_se_elimina(conn, consultorio):
    id_prof = _profesional_con_reserva(conn, consultorio)
    id_vacacion, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-10", fecha_hasta="2026-08-10")
    cancelar_vacacion(conn, id_vacacion)
    assert obtener_repositorio(conn, "Vacacion").obtener(id_vacacion) is None


def test_cancelar_vacacion_bloqueada_por_aislada_ya_asignada(conn, consultorio):
    """DC-04 §3.2/§3.3, aclarado en conversación."""
    id_prof = _profesional_con_reserva(conn, consultorio)  # Lunes 10-12
    otro_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Gomez")
    id_vacacion, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-10", fecha_hasta="2026-08-10")
    crear_reserva_aislada(
        conn, id_profesional=otro_profesional, id_consultorio=consultorio,
        fecha="2026-08-10", hora_inicio=10, hora_fin=11,
    )

    with pytest.raises(ValueError):
        cancelar_vacacion(conn, id_vacacion)
    assert obtener_repositorio(conn, "Vacacion").obtener(id_vacacion) is not None


def test_cupo_restante_actual_sin_vacaciones_es_100_por_ciento(conn, consultorio):
    id_prof = _profesional_con_reserva(conn, consultorio)
    assert cupo_restante_actual(conn, id_prof, fecha_referencia="2026-08-15") == pytest.approx(100.0)


def test_cupo_restante_actual_baja_despues_de_cargar_una_vacacion(conn, consultorio):
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, dias=dias, horas_por_dia=2)
    # semana completa -> consume 1 de 2 semanas de cupo (50%)
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-09")
    assert cupo_restante_actual(conn, id_prof, fecha_referencia="2026-08-15") == pytest.approx(50.0)


def test_cupo_restante_actual_vuelve_a_subir_al_cancelar(conn, consultorio):
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, dias=dias, horas_por_dia=2)
    id_vacacion, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-09")
    assert cupo_restante_actual(conn, id_prof, fecha_referencia="2026-08-15") == pytest.approx(50.0)

    cancelar_vacacion(conn, id_vacacion)
    assert cupo_restante_actual(conn, id_prof, fecha_referencia="2026-08-15") == pytest.approx(100.0)


def test_cupo_restante_actual_no_baja_de_cero(conn, consultorio):
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, dias=dias, horas_por_dia=2)
    # dos semanas completas seguidas -> ya consume el 100% del cupo anual
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-16")
    assert cupo_restante_actual(conn, id_prof, fecha_referencia="2026-08-20") == pytest.approx(0.0)


def test_cupo_restante_actual_no_cuenta_vacaciones_de_otro_anio(conn, consultorio):
    dias = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
    id_prof = _profesional_con_reserva(conn, consultorio, dias=dias, horas_por_dia=2)
    crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2025-08-03", fecha_hasta="2025-08-09")
    assert cupo_restante_actual(conn, id_prof, fecha_referencia="2026-08-15") == pytest.approx(100.0)


def test_recalcular_vacacion_refleja_la_reserva_modificada_despues_de_registrarla(conn, consultorio):
    """Pedido explícito de la clienta: "si yo tengo a un profesional que
    me confirmó vacaciones ahora para enero, las registro, si luego ese
    profesional me modifica la reserva, el sistema debe detectar que
    hay vacaciones agendadas y debe rehacer el cálculo de las mismas en
    base a la reserva vigente al período de vacaciones" — sin
    `recalcular_vacacion`, ValorSemanalAlMomentoDelRegistro/
    ValorBonificado quedan con los valores de ANTES de la modificación
    (2hs los miércoles), ajenos a la reserva real que va a regir durante
    la vacación (3hs)."""
    id_prof = _profesional_con_reserva(conn, consultorio, dias=("Lunes", "Miércoles"), horas_por_dia=2)
    id_vacacion, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-05")
    vacacion_antes = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    reserva_miercoles = next(
        r for r in obtener_repositorio(conn, "ReservaRegular").listar(IdProfesional=id_prof)
        if r["DiaSemana"] == "Miércoles"
    )
    modificar_reserva_regular(
        conn, reserva_miercoles["IdReservaRegular"], hora_inicio=10, hora_fin=13,
        vigencia_inicio="2026-01-01", vigencia_fin=None,
    )

    recalcular_vacacion(conn, id_vacacion)
    vacacion_despues = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    valor_semanal_esperado = _valor_semanal_esperado(conn, horas_semanales=5)  # 2 (lunes) + 3 (miércoles)
    assert vacacion_despues["ValorSemanalAlMomentoDelRegistro"] == pytest.approx(valor_semanal_esperado)
    assert vacacion_despues["ValorBonificado"] > vacacion_antes["ValorBonificado"]


def test_recalcular_vacaciones_profesional_solo_toca_las_que_no_terminaron(conn, consultorio):
    """Una vacación ya pasada (respecto a la fecha real de hoy) ya se usó
    para liquidar un período cerrado — no se toca al recalcular."""
    id_prof = _profesional_con_reserva(conn, consultorio, dias=("Lunes", "Miércoles"), horas_por_dia=2)
    # fecha_desde dentro de la Vigencia de la reserva (2026-01-01 en
    # adelante) pero ya terminada respecto a la fecha real de hoy, para
    # que tenga un ValorBonificado real que recalcular tocaría si la
    # exclusión de "ya pasadas" no funcionara.
    id_pasada, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-01-05", fecha_hasta="2026-01-07")
    id_futura, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2027-01-04", fecha_hasta="2027-01-06")
    vacacion_pasada_antes = obtener_repositorio(conn, "Vacacion").obtener(id_pasada)

    reserva_miercoles = next(
        r for r in obtener_repositorio(conn, "ReservaRegular").listar(IdProfesional=id_prof)
        if r["DiaSemana"] == "Miércoles"
    )
    modificar_reserva_regular(
        conn, reserva_miercoles["IdReservaRegular"], hora_inicio=10, hora_fin=13,
        vigencia_inicio="2026-01-01", vigencia_fin=None,
    )

    cantidad = recalcular_vacaciones_profesional(conn, id_prof)
    assert cantidad == 1  # solo la futura: la pasada queda sin tocar

    vacacion_pasada_despues = obtener_repositorio(conn, "Vacacion").obtener(id_pasada)
    assert vacacion_pasada_despues["ValorBonificado"] == pytest.approx(vacacion_pasada_antes["ValorBonificado"])

    valor_semanal_esperado = _valor_semanal_esperado(conn, horas_semanales=5)
    vacacion_futura = obtener_repositorio(conn, "Vacacion").obtener(id_futura)
    assert vacacion_futura["ValorSemanalAlMomentoDelRegistro"] == pytest.approx(valor_semanal_esperado)


def test_recalcular_vacacion_no_duplica_su_propia_fraccion_en_el_cupo(conn, consultorio):
    """La fracción ya consumida por esta misma vacación no se tiene que
    volver a contar como "ya consumido" al recalcularla (si no, el cupo
    restante bajaría cada vez que se recalcula sin que haya pasado
    nada nuevo)."""
    id_prof = _profesional_con_reserva(conn, consultorio, dias=("Lunes", "Miércoles"), horas_por_dia=2)
    id_vacacion, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2026-08-03", fecha_hasta="2026-08-05")
    vacacion_antes = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    recalcular_vacacion(conn, id_vacacion)
    recalcular_vacacion(conn, id_vacacion)  # dos veces, sin ningún cambio de reserva en el medio
    vacacion_despues = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    assert vacacion_despues["FraccionSemanaConsumida"] == pytest.approx(vacacion_antes["FraccionSemanaConsumida"])
    assert vacacion_despues["CupoConsumidoPorcentaje"] == pytest.approx(vacacion_antes["CupoConsumidoPorcentaje"])


def test_recalcular_vacaciones_consultorio_refleja_el_valor_hora_nuevo(conn, consultorio):
    """Aclaración explícita de la clienta: "Esa x cantidad [el importe
    mostrado en el alerta de cupo excedido] es a ese momento, no se
    tiene que congelar el valor ya que puede haber cambios en los
    valores de los consultorios para el momento de las vacaciones" —
    si el Valor hora regular actual del consultorio cambia (un aumento,
    o una edición directa del catálogo), una vacación agendada a
    futuro tiene que reflejar el valor NUEVO, no el que regía al
    cargarla."""
    id_prof = _profesional_con_reserva(conn, consultorio, dias=("Lunes",), horas_por_dia=2)
    id_vacacion, _ = crear_vacacion(conn, id_profesional=id_prof, fecha_desde="2027-01-04", fecha_hasta="2027-01-04")
    vacacion_antes = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)

    obtener_repositorio(conn, "Consultorio").actualizar(consultorio, ValorHoraRegularActual=VALOR_HORA * 2)
    cantidad = recalcular_vacaciones_consultorio(conn, consultorio)

    vacacion_despues = obtener_repositorio(conn, "Vacacion").obtener(id_vacacion)
    assert cantidad == 1
    assert vacacion_despues["ValorBonificado"] == pytest.approx(vacacion_antes["ValorBonificado"] * 2)


def test_recalcular_vacaciones_consultorio_no_toca_profesionales_de_otro_consultorio(conn, consultorio):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Otro edificio")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1")
    otro_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=2, ValorHoraRegularActual=VALOR_HORA,
    )
    id_prof_otro = _profesional_con_reserva(conn, otro_consultorio)
    crear_vacacion(conn, id_profesional=id_prof_otro, fecha_desde="2027-01-04", fecha_hasta="2027-01-04")
    vacacion_antes = obtener_repositorio(conn, "Vacacion").listar(IdProfesional=id_prof_otro)[0]

    cantidad = recalcular_vacaciones_consultorio(conn, consultorio)

    vacacion_despues = obtener_repositorio(conn, "Vacacion").listar(IdProfesional=id_prof_otro)[0]
    assert cantidad == 0
    assert vacacion_despues["ValorBonificado"] == pytest.approx(vacacion_antes["ValorBonificado"])
