from datetime import date

import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
from app.negocio.mensajeria import (
    color_profesional,
    fue_violeta_este_periodo,
    limpiar_plazos_vencidos_o_regularizados,
    marcar_fue_violeta_este_periodo,
    marcar_mensaje_aislada_generado,
    marcar_recordatorio_deuda_x_generado,
    marcar_recordatorio_mensajeria_generado,
    recordatorio_mensajeria_ya_generado,
)
from app.negocio.pagos import crear_plan_pago_historico
from app.repositorio.registro import obtener_repositorio

PERIODO = "2026-08"


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    connection.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = ?, ToleranciaDeudaDescuento = 100 "
        "WHERE IdConfiguracion = 1",
        ("2026-08-15",),
    )
    connection.commit()
    yield connection
    connection.close()


def _fijar_fecha(conn, fecha):
    conn.execute("UPDATE Configuracion SET FechaFicticia = ? WHERE IdConfiguracion = 1", (fecha,))
    conn.commit()


def _crear_r(conn, saldo_anterior=0.0, saldo_actual=0.0):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", Apellido="Test",
        SaldoCuentaAnterior=saldo_anterior, SaldoCuentaActual=saldo_actual,
    )
    return obtener_repositorio(conn, "Profesional").obtener(id_prof)


def _crear_a(conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Aislada")
    return obtener_repositorio(conn, "Profesional").obtener(id_prof)


def _dar_reserva_regular_activa(conn, id_profesional):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento="1")
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_unidad, NumeroConsultorio=1)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2026-01-01", VigenciaFin=None,
    )


def test_saldo_cero_es_verde(conn):
    p = _crear_r(conn, saldo_anterior=0)
    assert color_profesional(conn, p, PERIODO) == "verde"


def test_saldo_negativo_es_verde(conn):
    p = _crear_r(conn, saldo_anterior=-500)
    assert color_profesional(conn, p, PERIODO) == "verde"


def test_saldo_dentro_de_tolerancia_es_amarillo(conn):
    """Corrección de la clienta: "marrón" (R dentro de tolerancia) se
    unificó con amarillo, sin ningún sub-estado — ver docstring del
    módulo. El viejo flag MensajePrevioGenerado ya no tiene efecto."""
    p = _crear_r(conn, saldo_anterior=1)
    assert color_profesional(conn, p, PERIODO) == "amarillo"


def test_saldo_fuera_de_tolerancia_sin_plan_es_naranja(conn):
    p = _crear_r(conn, saldo_anterior=999999)
    assert color_profesional(conn, p, PERIODO) == "naranja"


def test_saldo_fuera_de_tolerancia_con_plan_es_rojo(conn):
    p = _crear_r(conn, saldo_anterior=10000)
    crear_plan_pago_historico(
        conn, id_profesional=p["IdProfesional"], monto_refinanciado=10000,
        cantidad_cuotas=2, mes_ano_inicio=PERIODO,
    )
    assert color_profesional(conn, p, PERIODO) == "rojo"


def test_liquidacion_enviada_es_gris(conn):
    p = _crear_r(conn, saldo_anterior=0)
    id_liq, _ = emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    assert color_profesional(conn, p, PERIODO) == "gris"


def test_gris_pasa_a_bordo_cerca_de_fin_de_mes_con_reserva_regular_activa(conn):
    p = _crear_r(conn, saldo_anterior=0)
    _dar_reserva_regular_activa(conn, p["IdProfesional"])
    emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    _fijar_fecha(conn, "2026-08-28")  # a 3 días de fin de mes, default del parámetro = 5
    assert color_profesional(conn, p, PERIODO) == "bordo"


def test_bordo_no_depende_de_deuda_ni_de_plan(conn):
    """Pedido explícito de la clienta al descartar la vieja reactivación a
    rojo: bordó aplica a CUALQUIER profesional R, aunque tenga deuda y
    un plan de pago vigente (acá además con reserva regular activa,
    para confirmar que esa condición tampoco cambia nada)."""
    p = _crear_r(conn, saldo_anterior=0, saldo_actual=10000)
    _dar_reserva_regular_activa(conn, p["IdProfesional"])
    crear_plan_pago_historico(
        conn, id_profesional=p["IdProfesional"], monto_refinanciado=10000,
        cantidad_cuotas=2, mes_ano_inicio=PERIODO,
    )
    emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    _fijar_fecha(conn, "2026-08-28")
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert color_profesional(conn, p, PERIODO) == "bordo"


def test_gris_no_pasa_a_bordo_lejos_de_fin_de_mes(conn):
    p = _crear_r(conn, saldo_anterior=0)
    _dar_reserva_regular_activa(conn, p["IdProfesional"])
    emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    _fijar_fecha(conn, "2026-08-10")  # lejos de fin de mes
    assert color_profesional(conn, p, PERIODO) == "gris"


def test_gris_pasa_a_bordo_sin_reserva_regular_activa(conn):
    """Pedido explícito de la clienta, ronda posterior a la que agregó
    bordó: "la idea es que se active el recordatorio en bordó para
    todos los profesionales de esa categoría" — se sacó la condición de
    "reserva regular activa" con la que se armó la primera vez, bordó
    ya no depende de si el profesional sigue reservando o no."""
    p = _crear_r(conn, saldo_anterior=0)
    emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    _fijar_fecha(conn, "2026-08-28")
    assert color_profesional(conn, p, PERIODO) == "bordo"


def test_bordo_vuelve_a_gris_tras_generar_el_recordatorio(conn):
    p = _crear_r(conn, saldo_anterior=0)
    _dar_reserva_regular_activa(conn, p["IdProfesional"])
    emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    _fijar_fecha(conn, "2026-08-28")
    assert color_profesional(conn, p, PERIODO) == "bordo"
    marcar_recordatorio_mensajeria_generado(conn, p["IdProfesional"], PERIODO)
    assert color_profesional(conn, p, PERIODO) == "gris"


def test_recordatorio_mensajeria_ya_generado_distingue_gris_que_fue_bordo(conn):
    """Pedido explícito de la clienta: un reenvío manual (botón "Generar
    texto") sobre un gris que ya pasó por bordó este período tiene que
    seguir generando el mensaje de recordatorio de fin de mes, no el de
    envío de liquidación que usa el resto de los grises — este helper es
    lo que distingue un caso del otro."""
    p = _crear_r(conn, saldo_anterior=0)
    emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    _fijar_fecha(conn, "2026-08-28")
    assert color_profesional(conn, p, PERIODO) == "bordo"
    assert recordatorio_mensajeria_ya_generado(conn, p["IdProfesional"], PERIODO) is False

    marcar_recordatorio_mensajeria_generado(conn, p["IdProfesional"], PERIODO)
    assert color_profesional(conn, p, PERIODO) == "gris"
    assert recordatorio_mensajeria_ya_generado(conn, p["IdProfesional"], PERIODO) is True


def test_recordatorio_mensajeria_ya_generado_falso_para_un_gris_que_nunca_fue_bordo(conn):
    p = _crear_r(conn, saldo_anterior=0)
    emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    _fijar_fecha(conn, "2026-08-01")  # lejos de fin de mes: gris, nunca pasó por bordó
    assert color_profesional(conn, p, PERIODO) == "gris"
    assert recordatorio_mensajeria_ya_generado(conn, p["IdProfesional"], PERIODO) is False


def test_recordatorio_mensajeria_ya_generado_falso_sin_ningun_estado_del_periodo(conn):
    p = _crear_r(conn, saldo_anterior=0)
    assert recordatorio_mensajeria_ya_generado(conn, p["IdProfesional"], PERIODO) is False


def test_plazo_extendido_vigente_con_deuda_es_violeta(conn):
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(
        p["IdProfesional"], PlazoPagoExtendido="2026-09-01", MotivoPlazoExtra="Se lo prometí",
    )
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert color_profesional(conn, p, PERIODO) == "violeta"


def test_dia_plazo_extendido_automatico_con_deuda_es_violeta(conn):
    """Bug real reportado por la clienta, casos testigo R26 Amato/R38/R54:
    `_plazo_vigente` (ahora `plazo_extendido_vigente`, compartida con
    `calcular_liquidacion`) solo miraba `PlazoPagoExtendido`
    materializado — un profesional con `DiaPlazoExtendidoAutomatico`
    configurado en la ficha (día 15, "hoy operativo" 2026-08-05, dentro
    del plazo) pero sin ese campo materializado para el período vigente
    seguía viéndose naranja en vez de violeta."""
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(p["IdProfesional"], DiaPlazoExtendidoAutomatico=15)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    _fijar_fecha(conn, "2026-08-05")
    assert color_profesional(conn, p, PERIODO) == "violeta"


def test_dia_plazo_extendido_automatico_vencido_no_es_violeta(conn):
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(p["IdProfesional"], DiaPlazoExtendidoAutomatico=15)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    _fijar_fecha(conn, "2026-08-20")
    assert color_profesional(conn, p, PERIODO) == "naranja"


def test_plazo_extendido_con_saldo_regularizado_no_es_violeta(conn):
    p = _crear_r(conn, saldo_anterior=0)
    obtener_repositorio(conn, "Profesional").actualizar(
        p["IdProfesional"], PlazoPagoExtendido="2026-09-01", MotivoPlazoExtra="Se lo prometí",
    )
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert color_profesional(conn, p, PERIODO) == "verde"


def test_limpiar_plazos_borra_el_de_saldo_regularizado(conn):
    p = _crear_r(conn, saldo_anterior=0)
    obtener_repositorio(conn, "Profesional").actualizar(
        p["IdProfesional"], PlazoPagoExtendido="2026-09-01", MotivoPlazoExtra="Se lo prometí",
    )
    limpiar_plazos_vencidos_o_regularizados(conn)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert p["PlazoPagoExtendido"] is None
    assert p["MotivoPlazoExtra"] is None


def test_limpiar_plazos_borra_el_vencido_aunque_siga_con_deuda(conn):
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(
        p["IdProfesional"], PlazoPagoExtendido="2026-08-01", MotivoPlazoExtra="Venció",
    )
    limpiar_plazos_vencidos_o_regularizados(conn)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert p["PlazoPagoExtendido"] is None
    assert color_profesional(conn, p, PERIODO) == "naranja"


def test_limpiar_plazos_no_toca_el_vigente_con_deuda(conn):
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(
        p["IdProfesional"], PlazoPagoExtendido="2026-09-01", MotivoPlazoExtra="Vigente",
    )
    limpiar_plazos_vencidos_o_regularizados(conn)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert p["PlazoPagoExtendido"] == "2026-09-01"


def test_marcar_fue_violeta_este_periodo_y_consultarlo(conn):
    p = _crear_r(conn)
    assert fue_violeta_este_periodo(conn, p["IdProfesional"], PERIODO) is False
    marcar_fue_violeta_este_periodo(conn, p["IdProfesional"], PERIODO)
    assert fue_violeta_este_periodo(conn, p["IdProfesional"], PERIODO) is True


def test_marron_r_cuando_el_plazo_vence_sin_regularizar(conn):
    """Pedido explícito de la clienta, caso testigo R26 Amato: una vez
    violeta, si el plazo vence SIN que el saldo se regularice, pasa a
    marrón (no directo a naranja/rojo como si nunca hubiera estado en
    violeta) — "ya tengo la liquidación lista para enviar... porque se
    les venció el plazo". El plazo excepcional se borra solo en esta
    transición (ya lo hacía antes de esta ronda)."""
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(
        p["IdProfesional"], PlazoPagoExtendido="2026-08-20", MotivoPlazoExtra="Acordado",
    )
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    limpiar_plazos_vencidos_o_regularizados(conn)
    assert color_profesional(conn, p, PERIODO) == "violeta"

    _fijar_fecha(conn, "2026-08-25")  # plazo vencido, saldo sigue en 10000
    limpiar_plazos_vencidos_o_regularizados(conn)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert p["PlazoPagoExtendido"] is None
    assert color_profesional(conn, p, PERIODO) == "marron"


def test_marron_r_cuando_el_saldo_se_regulariza_antes_de_vencer_el_plazo(conn):
    """Mismo pedido, el otro camino: "ya pagaron y regularizaron" —
    mientras el plazo todavía estaría vigente, pasa a marrón igual (no
    silenciosamente a amarillo/verde) apenas el saldo entra en
    tolerancia."""
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(
        p["IdProfesional"], PlazoPagoExtendido="2026-09-01", MotivoPlazoExtra="Acordado",
    )
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    limpiar_plazos_vencidos_o_regularizados(conn)
    assert color_profesional(conn, p, PERIODO) == "violeta"

    obtener_repositorio(conn, "Profesional").actualizar(p["IdProfesional"], SaldoCuentaAnterior=0)
    limpiar_plazos_vencidos_o_regularizados(conn)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert p["PlazoPagoExtendido"] is None
    assert color_profesional(conn, p, PERIODO) == "marron"


def test_dia_automatico_vencido_pasa_a_marron_sin_borrar_el_permanente(conn):
    """El plazo PERMANENTE (`DiaPlazoExtendidoAutomatico`) nunca se
    borra solo — pedido explícito de la clienta ("salvo que lo haga yo
    fehacientemente") — a diferencia del excepcional, que sí se borra en
    la transición a marrón."""
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(p["IdProfesional"], DiaPlazoExtendidoAutomatico=15)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    _fijar_fecha(conn, "2026-08-05")
    limpiar_plazos_vencidos_o_regularizados(conn)
    assert color_profesional(conn, p, PERIODO) == "violeta"

    _fijar_fecha(conn, "2026-08-20")  # día 15 ya vencido para este período
    limpiar_plazos_vencidos_o_regularizados(conn)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert p["DiaPlazoExtendidoAutomatico"] == 15
    assert color_profesional(conn, p, PERIODO) == "marron"


def test_naranja_sin_haber_estado_nunca_en_violeta_no_pasa_a_marron(conn):
    p = _crear_r(conn, saldo_anterior=10000)
    limpiar_plazos_vencidos_o_regularizados(conn)
    assert color_profesional(conn, p, PERIODO) == "naranja"


def test_marron_r_vuelve_a_gris_al_marcar_enviada(conn):
    p = _crear_r(conn, saldo_anterior=10000)
    obtener_repositorio(conn, "Profesional").actualizar(p["IdProfesional"], PlazoPagoExtendido="2026-08-20")
    limpiar_plazos_vencidos_o_regularizados(conn)
    _fijar_fecha(conn, "2026-08-25")
    limpiar_plazos_vencidos_o_regularizados(conn)
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert color_profesional(conn, p, PERIODO) == "marron"

    emitir_liquidacion(conn, id_profesional=p["IdProfesional"], periodo=PERIODO)
    marcar_estado_envio(conn, id_profesional=p["IdProfesional"], periodo=PERIODO, enviada=True)
    assert color_profesional(conn, p, PERIODO) == "gris"


def test_categoria_a_sin_mensaje_generado_es_celeste(conn):
    p = _crear_a(conn)
    assert color_profesional(conn, p, PERIODO) == "celeste"


def test_categoria_a_con_mensaje_generado_es_azul(conn):
    p = _crear_a(conn)
    marcar_mensaje_aislada_generado(conn, p["IdProfesional"], PERIODO)
    assert color_profesional(conn, p, PERIODO) == "azul"


def test_categoria_desconocida_no_tiene_color(conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="C", Apellido="Inactivo")
    p = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert color_profesional(conn, p, PERIODO) is None


def _crear_x(conn, saldo_anterior=0.0):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="X", Apellido="DejoElEspacio", SaldoCuentaAnterior=saldo_anterior,
    )
    return obtener_repositorio(conn, "Profesional").obtener(id_prof)


def test_categoria_x_sin_deuda_no_tiene_color(conn):
    p = _crear_x(conn, saldo_anterior=0)
    assert color_profesional(conn, p, PERIODO) is None


def test_categoria_x_con_deuda_chica_es_marron(conn):
    """Pedido de la clienta: la tolerancia no aplica a X — cualquier
    deuda, por chica que sea, cuenta (acá menor que ToleranciaDeuda
    Descuento=100, que SÍ aplicaría a un R)."""
    p = _crear_x(conn, saldo_anterior=1)
    assert color_profesional(conn, p, PERIODO) == "marron"


def test_categoria_x_con_deuda_pasa_a_gris_al_generar_el_recordatorio(conn):
    p = _crear_x(conn, saldo_anterior=5000)
    assert color_profesional(conn, p, PERIODO) == "marron"
    marcar_recordatorio_deuda_x_generado(conn, p["IdProfesional"], date.fromisoformat("2026-08-15"))
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])
    assert color_profesional(conn, p, PERIODO) == "gris"


def test_categoria_x_vuelve_a_marron_pasados_los_dias_del_parametro(conn):
    conn.execute(
        "UPDATE Configuracion SET DiasRecordatorioProfesionalXDejoEspacio = 30 WHERE IdConfiguracion = 1"
    )
    p = _crear_x(conn, saldo_anterior=5000)
    marcar_recordatorio_deuda_x_generado(conn, p["IdProfesional"], date.fromisoformat("2026-08-01"))
    p = obtener_repositorio(conn, "Profesional").obtener(p["IdProfesional"])

    _fijar_fecha(conn, "2026-08-20")  # 19 días después, todavía no
    assert color_profesional(conn, p, PERIODO) == "gris"

    _fijar_fecha(conn, "2026-08-31")  # 30 días después, justo en el límite
    assert color_profesional(conn, p, PERIODO) == "marron"
