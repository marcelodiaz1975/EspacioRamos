from datetime import date
from pathlib import Path

import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio import avance_mes as avance_mes_modulo
from app.negocio import dias as dias_modulo
from app.negocio.avance_mes import (
    avanzar_mes, pedidos_activos_vencidos, porcentaje_aumento_del_periodo, puede_avanzarse_mes,
)
from app.negocio.dias import periodo_actual, periodo_operativo_actual
from app.negocio.lista_espera import crear_pedido, marcar_descartado, marcar_resuelto
from app.negocio.mensajes import movimiento_periodo_aislada
from app.negocio.pagos import crear_plan_pago, registrar_pago
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _crear_profesional(conn, categoria="R", saldo_actual=0.0, saldo_anterior=0.0):
    return obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional=categoria, Apellido="Lo Veci",
        SaldoCuentaActual=saldo_actual, SaldoCuentaAnterior=saldo_anterior,
    )


def _fijar_periodo_actual(conn, periodo):
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = ? WHERE IdConfiguracion = 1",
        (f"{periodo}-15",),
    )


def test_traspaso_de_saldo_suma_el_anterior_sin_pagar_en_vez_de_perderlo(conn):
    """Bug real arreglado: si el profesional no terminó de pagar
    SaldoCuentaAnterior antes de avanzar de mes, ese saldo pendiente
    tiene que SUMARSE al nuevo SaldoCuentaAnterior (junto con lo que
    había en SaldoCuentaActual), no perderse — antes el traspaso
    reemplazaba directamente SaldoCuentaAnterior por SaldoCuentaActual,
    descartando los $999 que todavía se le debían de antes."""
    id_prof = _crear_profesional(conn, saldo_actual=500, saldo_anterior=999)
    avanzar_mes(conn, periodo_cerrado="2026-08")
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["SaldoCuentaAnterior"] == pytest.approx(999 + 500)
    assert profesional["SaldoCuentaActual"] == 0


def test_traspaso_de_saldo_categoria_a_usa_el_movimiento_real_del_periodo_no_saldo_cuenta_actual(conn):
    """Bug real reportado por la clienta (caso testigo: A3 Lucía
    Morbidoni, con base real adjunta): terminó noviembre debiendo
    $44.122 (reservas aisladas del mes, netas de los pagos ya
    registrados) y el avance de mes la dejó con $43.821 A FAVOR en vez
    de con esa deuda.

    Causa real: para categoría A, `Profesional.SaldoCuentaActual`
    NUNCA se acredita con lo generado (no tiene liquidación mensual
    propia que lo haga, a diferencia de un R) — solo los pagos
    registrados lo tocan (restándolo). Sumar ese campo tal cual al
    traspasar saldos ignora por completo el bruto de las aisladas del
    período; el bucket real para un A es `mensajes.movimiento_periodo_
    aislada` (mismo que ya usa `pagos.saldo_actual_mostrado` para
    mostrarlo en pantalla), nunca el campo `SaldoCuentaActual`."""
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraAisladaActual=1000,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="A", Apellido="Morbidoni",
        # Valor deliberadamente "trampa": si el traspaso todavía mirara
        # este campo para un A, el test lo detectaría enseguida.
        SaldoCuentaActual=-999999, SaldoCuentaAnterior=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha="2026-08-10",
        HoraInicio=10, HoraFin=12, Estado="Confirmada", AplicaRecargo=0,
    )
    _fijar_periodo_actual(conn, "2026-08")
    conn.commit()
    registrar_pago(conn, id_profesional=id_prof, monto=-500, fecha="2026-08-15", periodo_imputado="2026-08")

    movimiento_esperado = movimiento_periodo_aislada(conn, id_prof, "2026-08")
    assert movimiento_esperado == pytest.approx(2 * 1000 - 500)  # 2hs x $1000 - $500 pagados

    avanzar_mes(conn, periodo_cerrado="2026-08")

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["SaldoCuentaAnterior"] == pytest.approx(movimiento_esperado)
    assert profesional["SaldoCuentaActual"] == 0


def test_plazo_extendido_automatico_se_aplica_al_avanzar_de_mes(conn):
    id_prof = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, DiaPlazoExtendidoAutomatico=15)

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["PlazoPagoExtendido"] == "2026-09-15"
    assert profesional["MotivoPlazoExtra"]
    assert resumen.plazos_extendidos_automaticos_aplicados == 1


def test_plazo_extendido_automatico_recorta_al_ultimo_dia_del_mes(conn):
    id_prof = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, DiaPlazoExtendidoAutomatico=31)

    avanzar_mes(conn, periodo_cerrado="2026-01")  # pasa a febrero, que no tiene 31

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["PlazoPagoExtendido"] == "2026-02-28"


def test_plazo_extendido_automatico_no_aplica_sin_configurar(conn):
    id_prof = _crear_profesional(conn)

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["PlazoPagoExtendido"] is None
    assert resumen.plazos_extendidos_automaticos_aplicados == 0


def test_plazo_extendido_automatico_no_aplica_a_categoria_a(conn):
    id_prof = _crear_profesional(conn, categoria="A")
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, DiaPlazoExtendidoAutomatico=15)

    avanzar_mes(conn, periodo_cerrado="2026-08")

    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["PlazoPagoExtendido"] is None


def test_cierre_de_cuotas_marca_cerrada_pagas_e_impagas(conn):
    id_prof = _crear_profesional(conn)
    _fijar_periodo_actual(conn, "2026-08")
    id_plan = crear_plan_pago(conn, id_profesional=id_prof, monto_refinanciado=300, cantidad_cuotas=3)
    cuotas = sorted(obtener_repositorio(conn, "CuotaPlan").listar(IdPlan=id_plan), key=lambda c: c["NumeroCuota"])
    obtener_repositorio(conn, "CuotaPlan").actualizar(cuotas[0]["IdCuota"], Pagado=1, Estado="Pagada")

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    cuota_agosto = obtener_repositorio(conn, "CuotaPlan").obtener(cuotas[0]["IdCuota"])
    assert cuota_agosto["Estado"] == "Cerrada"
    assert cuota_agosto["Pagado"] == 1  # no se pierde que estaba pagada
    assert resumen.cuotas_cerradas == 1  # solo la de agosto, no las de sept/oct


def test_plan_se_finaliza_si_todas_las_cuotas_quedan_cerradas(conn):
    id_prof = _crear_profesional(conn)
    _fijar_periodo_actual(conn, "2026-08")
    id_plan = crear_plan_pago(conn, id_profesional=id_prof, monto_refinanciado=100, cantidad_cuotas=1)
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    assert id_plan in resumen.planes_finalizados
    assert obtener_repositorio(conn, "PlanPago").obtener(id_plan)["Estado"] == "Finalizado"


def test_plan_no_se_finaliza_si_quedan_cuotas_futuras(conn):
    id_prof = _crear_profesional(conn)
    _fijar_periodo_actual(conn, "2026-08")
    id_plan = crear_plan_pago(conn, id_profesional=id_prof, monto_refinanciado=300, cantidad_cuotas=3)
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    assert id_plan not in resumen.planes_finalizados
    assert obtener_repositorio(conn, "PlanPago").obtener(id_plan)["Estado"] == "Activo"


def _crear_pedido(conn, id_prof, dia="Lunes", fecha_pedido=None):
    return crear_pedido(
        conn, id_profesional=id_prof,
        bloques=[{"dias": [dia], "horario_desde": 14, "horario_hasta": 16}], fecha_pedido=fecha_pedido,
    )


def test_lista_espera_elimina_resueltos_y_descartados_siempre(conn):
    id_prof = _crear_profesional(conn, categoria="C")
    id_resuelto = _crear_pedido(conn, id_prof)
    id_descartado = _crear_pedido(conn, id_prof, dia="Martes")
    id_activo = _crear_pedido(conn, id_prof, dia="Miércoles")
    marcar_resuelto(conn, id_resuelto)
    marcar_descartado(conn, id_descartado)

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    assert resumen.pedidos_lista_espera_eliminados == 2
    repo = obtener_repositorio(conn, "ListaEspera")
    assert repo.obtener(id_resuelto) is None
    assert repo.obtener(id_descartado) is None
    assert repo.obtener(id_activo) is not None


def test_lista_espera_conserva_activos_vencidos_por_defecto(conn):
    id_prof = _crear_profesional(conn, categoria="C")
    id_viejo = _crear_pedido(conn, id_prof, fecha_pedido="2015-01-01")

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    assert resumen.pedidos_activos_vencidos_eliminados == 0
    assert obtener_repositorio(conn, "ListaEspera").obtener(id_viejo) is not None


def test_lista_espera_elimina_activos_vencidos_si_se_confirma(conn):
    id_prof = _crear_profesional(conn, categoria="C")
    id_viejo = _crear_pedido(conn, id_prof, fecha_pedido="2015-01-01")
    id_reciente = _crear_pedido(conn, id_prof, dia="Martes", fecha_pedido="2026-01-01")

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08", eliminar_activos_vencidos_lista_espera=True)

    assert resumen.pedidos_activos_vencidos_eliminados == 1
    assert obtener_repositorio(conn, "ListaEspera").obtener(id_viejo) is None
    assert obtener_repositorio(conn, "ListaEspera").obtener(id_reciente) is not None


def test_pedidos_activos_vencidos_devuelve_solo_los_que_superan_la_retencion(conn):
    """Expuesta aparte de `avanzar_mes` para que la pantalla de avance de
    mes pueda avisar y pedir confirmación ANTES de ejecutar el avance."""
    id_prof = _crear_profesional(conn, categoria="C")
    id_viejo = _crear_pedido(conn, id_prof, fecha_pedido="2015-01-01")
    _crear_pedido(conn, id_prof, dia="Martes", fecha_pedido="2026-01-01")

    vencidos = pedidos_activos_vencidos(conn)

    assert [p["IdPedido"] for p in vencidos] == [id_viejo]


def test_avanzar_mes_genera_snapshot(conn):
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    snapshot = obtener_repositorio(conn, "SnapshotMensual").obtener(resumen.id_snapshot)
    assert snapshot is not None
    assert snapshot["Periodo"] == "2026-08"


def test_avanzar_mes_limpia_snapshots_de_operacion_importante_antiguos(conn):
    """DC-06 §6 (auditoría DC-01/DC-10, hallazgo #26): retención de 12
    meses para los snapshots "de operación importante" — los mensuales
    (generados por este mismo `avanzar_mes`, uno por período) no se
    tocan, se conservan para siempre."""
    from app.negocio.estadisticas import generar_snapshot_operacion_importante

    generar_snapshot_operacion_importante(conn, "2025-01")  # más de 12 meses antes de la fecha ficticia del conn
    generar_snapshot_operacion_importante(conn, "2026-07")  # dentro de la retención

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    assert resumen.snapshots_operacion_importante_eliminados == 1

    restantes = obtener_repositorio(conn, "SnapshotMensual").listar(Tipo="OperacionImportante")
    assert [f["Periodo"] for f in restantes] == ["2026-07"]


def test_avanzar_mes_genera_snapshot_al_final(conn, monkeypatch):
    """DC-06 §2 Paso 9 (auditoría DC-01/DC-10, hallazgo #29): el snapshot
    se genera como ÚLTIMO paso del proceso — antes de esta corrección se
    generaba como segundo paso, justo después del backup."""
    import app.negocio.avance_mes as avance_mes

    orden: list[str] = []
    original_snapshot = avance_mes.generar_snapshot
    original_traspaso = avance_mes._traspasar_saldos
    original_archivos = avance_mes._regenerar_archivos_varios

    def _snapshot_envuelto(*args, **kwargs):
        orden.append("snapshot")
        return original_snapshot(*args, **kwargs)

    def _traspaso_envuelto(*args, **kwargs):
        orden.append("traspaso_saldos")
        return original_traspaso(*args, **kwargs)

    def _archivos_envuelto(*args, **kwargs):
        orden.append("regenerar_archivos_varios")
        return original_archivos(*args, **kwargs)

    monkeypatch.setattr(avance_mes, "generar_snapshot", _snapshot_envuelto)
    monkeypatch.setattr(avance_mes, "_traspasar_saldos", _traspaso_envuelto)
    monkeypatch.setattr(avance_mes, "_regenerar_archivos_varios", _archivos_envuelto)

    avanzar_mes(conn, periodo_cerrado="2026-08")

    assert orden == ["traspaso_saldos", "regenerar_archivos_varios", "snapshot"]


def test_avanzar_mes_pasa_porcentaje_aumento_al_snapshot(conn):
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08", porcentaje_aumento_aplicado=12.5)
    snapshot = obtener_repositorio(conn, "SnapshotMensual").obtener(resumen.id_snapshot)
    assert snapshot["PorcentajeAumentoAplicado"] == pytest.approx(12.5)


def test_avanzar_mes_sin_pasar_porcentaje_lo_busca_en_aumento_aplicado(conn):
    obtener_repositorio(conn, "AumentoAplicado").crear(Periodo="2026-08", PorcentajeGeneral=7.0)
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    snapshot = obtener_repositorio(conn, "SnapshotMensual").obtener(resumen.id_snapshot)
    assert snapshot["PorcentajeAumentoAplicado"] == pytest.approx(7.0)


def test_avanzar_mes_sin_aumento_confirmado_snapshot_queda_sin_porcentaje(conn):
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    snapshot = obtener_repositorio(conn, "SnapshotMensual").obtener(resumen.id_snapshot)
    assert snapshot["PorcentajeAumentoAplicado"] is None


def test_avanzar_mes_toma_la_ultima_correccion_del_periodo(conn):
    obtener_repositorio(conn, "AumentoAplicado").crear(Periodo="2026-08", PorcentajeGeneral=5.0)
    obtener_repositorio(conn, "AumentoAplicado").crear(Periodo="2026-08", PorcentajeGeneral=8.0)
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    snapshot = obtener_repositorio(conn, "SnapshotMensual").obtener(resumen.id_snapshot)
    assert snapshot["PorcentajeAumentoAplicado"] == pytest.approx(8.0)


def test_avanzar_mes_ignora_aumento_de_otro_periodo(conn):
    obtener_repositorio(conn, "AumentoAplicado").crear(Periodo="2026-07", PorcentajeGeneral=5.0)
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    snapshot = obtener_repositorio(conn, "SnapshotMensual").obtener(resumen.id_snapshot)
    assert snapshot["PorcentajeAumentoAplicado"] is None


def test_porcentaje_aumento_del_periodo_sin_registros(conn):
    assert porcentaje_aumento_del_periodo(conn, "2026-08") is None


def test_porcentaje_aumento_del_periodo_devuelve_el_ultimo(conn):
    obtener_repositorio(conn, "AumentoAplicado").crear(Periodo="2026-08", PorcentajeGeneral=5.0)
    obtener_repositorio(conn, "AumentoAplicado").crear(Periodo="2026-08", PorcentajeGeneral=8.0)
    assert porcentaje_aumento_del_periodo(conn, "2026-08") == pytest.approx(8.0)


def test_avanzar_mes_sin_carpeta_base_no_regenera_archivos(conn):
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    assert resumen.archivos_varios_regenerados is False
    assert resumen.liquidaciones_antiguas_eliminadas == 0
    assert resumen.liquidaciones_simuladas_antiguas_eliminadas == 0
    assert resumen.fechas_especiales_antiguas_eliminadas == 0


def test_avanzar_mes_regenera_archivos_varios_y_limpia_liquidaciones_antiguas(conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path))
    obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_prof = _crear_profesional(conn)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, IdCodigo="R1")

    from app.negocio.archivos_generados import carpeta_archivos_varios, carpeta_profesional
    (carpeta_profesional(conn, "R1") / "2020-01 - Liquidación Vieja.pdf").write_text("x")
    (carpeta_archivos_varios(conn, "Oferta") / "Oferta de consultorios - Vieja.pdf").write_text("x")

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    assert resumen.archivos_varios_regenerados is True
    assert resumen.liquidaciones_antiguas_eliminadas == 1
    assert not (carpeta_profesional(conn, "R1") / "2020-01 - Liquidación Vieja.pdf").exists()
    assert list(carpeta_archivos_varios(conn, "Oferta").iterdir()) == []
    assert any((tmp_path / "Sistema DF" / "Archivos varios" / "Propuesta").iterdir())
    assert any((tmp_path / "Sistema DF" / "Archivos varios" / "Disponibilidad").iterdir())
    assert any((tmp_path / "Sistema DF" / "Archivos varios" / "Placas").iterdir())


def test_avanzar_mes_elimina_fechas_especiales_del_periodo_cerrado_y_anteriores(conn):
    """Pedido de la clienta: un feriado del período que se cierra (o de
    cualquiera anterior) ya no puede afectar ninguna liquidación nueva
    (ver docstring de `_limpiar_fechas_especiales_antiguas`), así que se
    borra solo al avanzar de mes — no hace falta conservarlo a mano."""
    repo = obtener_repositorio(conn, "FechasEspeciales")
    repo.crear(Fecha="2026-01-10", Descripcion="Vieja", Tipo="Feriado nacional", Activo=1)
    repo.crear(Fecha="2026-08-12", Descripcion="Del mes que cierra", Tipo="Feriado nacional", Activo=1)
    id_futura = repo.crear(Fecha="2026-09-20", Descripcion="Del mes nuevo", Tipo="Feriado nacional", Activo=1)

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    assert resumen.fechas_especiales_antiguas_eliminadas == 2
    restantes = repo.listar()
    assert [f["IdFecha"] for f in restantes] == [id_futura]


def test_avanzar_mes_no_toca_las_instancias_de_control_pagos_pendientes_del_periodo_cerrado(conn):
    """Pedido explícito de la clienta (ronda posterior a la que
    archivaba solas las no abonadas al cerrar el mes): lo Pendiente
    queda en pantalla tal cual hasta que ella decida archivarlo o
    marcarlo como abonado — avanzar de mes no lo toca."""
    from app.negocio.control_pagos import crear_concepto, generar_instancias_periodo, marcar_abonada

    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    id_pendiente = crear_concepto(conn, nombre="Edenor", categoria="Servicios", tipo_afectacion="Unidad", id_unidad=unidad)
    id_abonado = crear_concepto(conn, nombre="AYSA", categoria="Servicios", tipo_afectacion="Unidad", id_unidad=unidad)
    generar_instancias_periodo(conn, "2026-08")
    repo = obtener_repositorio(conn, "InstanciaControlPago")
    instancia_abonada = repo.listar(IdConcepto=id_abonado, Periodo="2026-08")[0]
    marcar_abonada(conn, instancia_abonada["IdInstancia"])

    avanzar_mes(conn, periodo_cerrado="2026-08")

    instancia_pendiente = repo.listar(IdConcepto=id_pendiente, Periodo="2026-08")[0]
    assert instancia_pendiente["Estado"] == "Pendiente"
    assert repo.obtener(instancia_abonada["IdInstancia"])["Estado"] == "Abonado"


def test_avanzar_mes_limpia_liquidaciones_simuladas_con_mas_de_3_meses(conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(tmp_path))
    _fijar_periodo_actual(conn, "2026-08")  # controla `fecha_actual`, de donde sale el límite de retención

    from app.negocio.archivos_generados import carpeta_liquidaciones_simuladas
    carpeta = carpeta_liquidaciones_simuladas(conn)
    (carpeta / "2026-01 - Liquidación simulada Juan Perez.pdf").write_text("x")
    (carpeta / "2026-08 - Liquidación simulada Juan Perez.pdf").write_text("x")

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    assert resumen.liquidaciones_simuladas_antiguas_eliminadas == 1
    assert not (carpeta / "2026-01 - Liquidación simulada Juan Perez.pdf").exists()
    assert (carpeta / "2026-08 - Liquidación simulada Juan Perez.pdf").exists()


def test_avanzar_mes_sin_carpeta_backup_no_falla(conn):
    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")
    assert resumen.backup_generado is False
    assert resumen.ruta_backup is None


def test_avanzar_mes_genera_backup_previo(conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBackup=str(tmp_path / "backups"))

    resumen = avanzar_mes(conn, periodo_cerrado="2026-08")

    assert resumen.backup_generado is True
    assert resumen.ruta_backup is not None
    assert list(Path(resumen.ruta_backup).glob("*.db"))


def _congelar_hoy_real(monkeypatch, anio, mes, dia):
    """Pisa `date.today()` en los dos módulos que lo usan para esta regla
    (`dias.fecha_actual`/`periodo_actual` y el tope de
    `avance_mes.puede_avanzarse_mes`) — necesario para simular la fecha
    REAL del sistema operativo, algo distinto del modo fecha ficticia
    (QA), que esta regla ignora a propósito."""
    class _FechaFija(date):
        @classmethod
        def today(cls):
            return date(anio, mes, dia)

    monkeypatch.setattr(dias_modulo, "date", _FechaFija)
    monkeypatch.setattr(avance_mes_modulo, "date", _FechaFija)


def test_avanzar_mes_mueve_el_periodo_operativo_al_mes_siguiente(conn):
    avanzar_mes(conn, periodo_cerrado="2026-08")
    assert periodo_operativo_actual(conn) == "2026-09"


def test_puede_avanzarse_mes_sin_ningun_avance_pendiente(conn, monkeypatch):
    _congelar_hoy_real(monkeypatch, 2026, 10, 25)
    assert puede_avanzarse_mes(conn) is True


def test_no_se_puede_avanzar_mas_de_un_periodo_por_delante_de_la_fecha_real(conn, monkeypatch):
    """Confirmado por la clienta: "si estoy realmente en octubre, que me
    permita avanzar a noviembre y no más de eso" — un segundo avance sin
    que la fecha real haya alcanzado noviembre tiene que quedar
    bloqueado."""
    _congelar_hoy_real(monkeypatch, 2026, 10, 25)

    avanzar_mes(conn, periodo_cerrado=periodo_actual(conn))

    assert periodo_operativo_actual(conn) == "2026-11"
    assert puede_avanzarse_mes(conn) is False


def test_vuelve_a_poder_avanzarse_cuando_la_fecha_real_alcanza_el_periodo_operativo(conn, monkeypatch):
    _congelar_hoy_real(monkeypatch, 2026, 10, 25)
    avanzar_mes(conn, periodo_cerrado=periodo_actual(conn))  # queda parado en 2026-11

    _congelar_hoy_real(monkeypatch, 2026, 11, 1)  # la realidad alcanzó a noviembre: "se rompe lo virtual"

    assert puede_avanzarse_mes(conn) is True
