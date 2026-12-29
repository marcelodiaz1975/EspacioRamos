from datetime import date

import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.mensajes import (
    _fecha_cierre_y_envio,
    _lista_con_y,
    dias_desde_ultimo_pago,
    mensaje_agradecimiento_transferencia,
    mensaje_detalle_reserva_aislada,
    mensaje_envio_liquidacion,
    mensaje_grupal,
    mensaje_plazo_extendido,
    mensaje_recordatorio_deuda_profesional_x,
    mensaje_recordatorio_fin_de_mes,
    mensaje_situacion_1,
    mensaje_situacion_2,
    mensaje_situacion_3,
    mensaje_situacion_5,
    movimiento_periodo_aislada,
    nombre_para_mensaje,
    plan_activo,
    saldo_actual_aislada,
    sustituir_variables,
)
from app.negocio.pagos import crear_cargo_especial, crear_plan_pago_historico, registrar_pago
from app.negocio.placas import asignar_placa
from app.repositorio.registro import obtener_repositorio

PERIODO = "2026-08"
HOY = date(2026, 8, 15)


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    # Mismo "hoy" que HOY/PERIODO de arriba — varios tests pasan por
    # registrar_pago/crear_cargo_especial, que validan periodo_imputado
    # contra la fecha REAL del sistema si no se fija la fecha ficticia
    # (sin esto, los tests quedan atados al mes en que se escribieron).
    connection.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-15' WHERE IdConfiguracion = 1"
    )
    connection.commit()
    yield connection
    connection.close()


@pytest.fixture
def consultorio(conn):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=1, ValorHoraRegularActual=1000,
    )


def _crear_regular(conn, consultorio, **kwargs):
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Test", **kwargs)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2026-01-01",
    )
    return id_prof


def test_nombre_para_mensaje_prioriza_apodo(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, Apodo="Male", NombrePila="Marcela", Tratamiento="Lic.")
    prof = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert nombre_para_mensaje(prof) == "Male"


def test_nombre_para_mensaje_usa_nombre_pila_sin_apodo(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, NombrePila="Marcela", Tratamiento="Lic.")
    prof = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert nombre_para_mensaje(prof) == "Marcela"


def test_nombre_para_mensaje_usa_tratamiento_y_apellido_como_ultimo_recurso(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, Tratamiento="Lic.")
    prof = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert nombre_para_mensaje(prof) == "Lic. Test"


# ------------------------------------------------------------- situaciones (DC-02 §5 / DC-03)

def test_mensaje_situacion_1_incluye_saldo_y_fecha_remanente(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaAnterior=50000)
    texto = mensaje_situacion_1(conn, id_prof, HOY)
    assert "$50.000" in texto
    assert "MENSAJE AUTOMATICO" in texto


def test_mensaje_situacion_1_rechaza_categoria_no_r(conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Aislada")
    with pytest.raises(ValueError):
        mensaje_situacion_1(conn, id_prof, HOY)


def test_movimiento_periodo_aislada_no_incluye_el_saldo_anterior(conn):
    """Bug real reportado por la clienta: Pagos/Cargos especiales
    mostraban "Saldo actual" en $0 para un A con una reserva aislada ya
    ocurrida y sin pagar, porque leían directo `Profesional.
    SaldoCuentaActual` (que para A nunca se acredita). `movimiento_
    periodo_aislada` (extraída de `saldo_actual_aislada`) tiene que
    devolver SOLO el movimiento del período — sin el saldo anterior,
    que esas pantallas muestran en su propia línea aparte."""
    id_consultorio = obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=obtener_repositorio(conn, "Unidad").crear(
            IdEdificio=obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 2"), Departamento="PB",
        ),
        NumeroConsultorio=1, ValorHoraAisladaActual=35434,
    )
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="A", Apellido="Pérez", SaldoCuentaAnterior=1000,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha=f"{PERIODO}-10",
        HoraInicio=10, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )

    assert movimiento_periodo_aislada(conn, id_prof, PERIODO) == 35434
    assert saldo_actual_aislada(conn, id_prof, PERIODO) == 1000 + 35434


def test_movimiento_periodo_aislada_llave_usa_periodo_imputado_no_fecha_real(conn):
    """Bug real reportado por la clienta: una llave asignada a fin de
    noviembre con "Período a imputar" en diciembre (el default que ya
    resuelve `asignar_llave` para fin de mes, ver `llaves.py`) no se
    contaba en el movimiento de diciembre — la consulta filtraba por la
    `Fecha` real del movimiento en vez de por `LlaveMovimiento.
    PeriodoImputado`, a diferencia de `CargoEspecial`/`HistorialPagos`
    en esta misma función, que ya usan el período imputado."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Con llave")
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave", Tipo="Unidad", ValorDepositoActual=8000)
    obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Asignación", IdProfesional=id_prof, Fecha="2026-11-29",
        DepositoCobrado=1, MontoCobrado=8000, PeriodoImputado="2026-12",
    )

    assert movimiento_periodo_aislada(conn, id_prof, "2026-11") == 0
    assert movimiento_periodo_aislada(conn, id_prof, "2026-12") == 8000


def test_movimiento_periodo_aislada_llave_sin_periodo_imputado_usa_la_fecha(conn):
    """Movimientos viejos, de antes de que existiera la columna
    `PeriodoImputado` (siempre `None`): siguen contando por su `Fecha`
    real, mismo comportamiento de siempre — el fallback no les cambia
    nada."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Con llave vieja")
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave", Tipo="Unidad", ValorDepositoActual=8000)
    obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Asignación", IdProfesional=id_prof, Fecha="2026-11-29",
        DepositoCobrado=1, MontoCobrado=8000,
    )

    assert movimiento_periodo_aislada(conn, id_prof, "2026-11") == 8000
    assert movimiento_periodo_aislada(conn, id_prof, "2026-12") == 0


def test_mensaje_situacion_2_incluye_nombre_y_mes(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, Apodo="Male")
    texto = mensaje_situacion_2(conn, id_prof, PERIODO)
    assert "Male" in texto
    assert "agosto" in texto


def test_mensaje_situacion_3_incluye_saldo_y_cuando(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, Apodo="Male", SaldoCuentaAnterior=1234)
    texto = mensaje_situacion_3(conn, id_prof, PERIODO, HOY)
    assert "Male" in texto
    assert "$1.234" in texto


# ------------------------------- recordatorio de deuda a profesionales categoría X

def test_mensaje_recordatorio_deuda_profesional_x_incluye_saldo_y_nombre_del_espacio(conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="X", Apellido="DejoElEspacio", SaldoCuentaAnterior=5000,
    )
    conn.execute("UPDATE Configuracion SET NombreEspacio = 'Espacio Ramos' WHERE IdConfiguracion = 1")
    conn.commit()
    texto = mensaje_recordatorio_deuda_profesional_x(conn, id_prof)
    assert "$5.000" in texto
    assert "MENSAJE AUTOMATICO" in texto
    assert "Espacio Ramos" in texto


def test_mensaje_recordatorio_deuda_profesional_x_rechaza_categoria_no_x(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaAnterior=5000)
    with pytest.raises(ValueError):
        mensaje_recordatorio_deuda_profesional_x(conn, id_prof)


# ------------------------------------------------- recordatorio de fin de mes (bordó)

def test_recordatorio_fin_de_mes_saldo_en_cero(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=0)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "MENSAJE AUTOMATICO" in texto
    assert "Saldo en cero, sin deuda." in texto
    assert "A favor del profesional" not in texto
    assert "Pendiente de cancelación" not in texto


def test_recordatorio_fin_de_mes_saldo_a_favor_del_profesional(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=-4586)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "A favor del profesional $4.586." in texto


def test_recordatorio_fin_de_mes_saldo_pendiente_sin_fecha_de_sobres(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=4586)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "Pendiente de cancelación $4.586." in texto
    assert "sobres" not in texto


def test_recordatorio_fin_de_mes_incluye_nombre_profesional_en_negrita(conn, consultorio):
    """Pedido explícito de la clienta, con un mensaje modelo completo: el
    tratamiento + nombre + apellido del profesional en negrita, entre el
    aviso de "no es necesario responder" y "ESTADO DE CUENTA ACTUAL"."""
    id_prof = _crear_regular(conn, consultorio, Tratamiento="Lic.", NombrePila="Alejandra", SaldoCuentaActual=0)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, Apellido="Coltro")
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "*Lic. Alejandra Coltro*" in texto
    assert texto.index("*Lic. Alejandra Coltro*") < texto.index("ESTADO DE CUENTA ACTUAL")


def test_recordatorio_fin_de_mes_saldo_dentro_de_tolerancia_agrega_linea(conn, consultorio):
    """Mismo criterio que `cruza_tolerancia` de `pagos.registrar_pago`
    (`saldo <= ToleranciaDeudaDescuento`): si el saldo pendiente queda
    dentro del monto de tolerancia, se agrega una línea aclarando que se
    traslada al mes siguiente sin perder el descuento habitual."""
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=2722)
    obtener_repositorio(conn, "Configuracion").actualizar(1, ToleranciaDeudaDescuento=5000)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "Pendiente de cancelación $2.722." in texto
    assert "Saldo dentro del monto de tolerancia, se traslada al mes siguiente." in texto


def test_recordatorio_fin_de_mes_saldo_fuera_de_tolerancia_no_agrega_linea(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=4586)
    obtener_repositorio(conn, "Configuracion").actualizar(1, ToleranciaDeudaDescuento=1000)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "monto de tolerancia" not in texto


def test_recordatorio_fin_de_mes_saldo_pendiente_con_fecha_de_sobres(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=4586)
    obtener_repositorio(conn, "Configuracion").actualizar(1, FechaHoraRecogidaSobres="2026-08-25T16:00:00")
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "hasta las 16hs del martes 25/8." in texto


def test_recordatorio_fin_de_mes_estado_de_cuenta_combina_anterior_y_actual(conn, consultorio):
    """Pedido explícito de la clienta (ver CLAUDE.md, caso testigo Vanesa
    Moreno): "ESTADO DE CUENTA ACTUAL" usa siempre el saldo combinado
    (Saldo anterior + lo propio del período en curso), no el bucket
    `SaldoCuentaActual` solo."""
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaAnterior=-500, SaldoCuentaActual=4586)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "Pendiente de cancelación $4.086." in texto


def test_recordatorio_fin_de_mes_cierre_de_reservas_y_envio_de_liquidaciones(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=0)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "CIERRE DE RESERVAS" in texto
    assert "* lunes 31/8" in texto.lower()
    assert "ENVIO DE LIQUIDACIONES" in texto
    assert "* martes 1/9" in texto.lower()


def test_recordatorio_fin_de_mes_sin_feriados_no_muestra_la_seccion(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=0)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "FERIADOS" not in texto


def test_recordatorio_fin_de_mes_con_feriados_los_lista_uno_por_uno(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=0)
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-09-07", Tipo="Feriado nacional")
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-09-21", Tipo="Día no laborable")
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)
    assert "PROXIMOS FERIADOS" in texto
    assert "* Lunes 7/9" in texto
    assert "* Lunes 21/9" in texto


def test_recordatorio_fin_de_mes_en_diciembre_sin_vacaciones_informadas_muestra_vacaciones(conn, consultorio):
    """Pedido explícito de la clienta: parado en diciembre o enero (los dos
    meses de temporada alta de vacaciones) y sin ninguna `Vacacion`
    informada para el año nuevo que se le recuerda planificar, el
    recordatorio suma una sección "VACACIONES"."""
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=0)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, "2026-12")
    assert "VACACIONES" in texto
    assert "* Informar período de vacaciones con anticipación" in texto


def test_recordatorio_fin_de_mes_en_enero_sin_vacaciones_informadas_muestra_vacaciones(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=0)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, "2026-01")
    assert "VACACIONES" in texto


def test_recordatorio_fin_de_mes_fuera_de_temporada_alta_no_muestra_vacaciones(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=0)
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, PERIODO)  # PERIODO = "2026-08"
    assert "VACACIONES" not in texto


def test_recordatorio_fin_de_mes_en_diciembre_con_vacacion_ya_informada_no_muestra_vacaciones(conn, consultorio):
    """Si el profesional ya informó algo de vacaciones para el año nuevo
    que se le recordaría planificar (parado en diciembre: el año que
    sigue, 2027), se desestima la sección."""
    id_prof = _crear_regular(conn, consultorio, SaldoCuentaActual=0)
    obtener_repositorio(conn, "Vacacion").crear(
        IdProfesional=id_prof, FechaDesde="2027-01-04", FechaHasta="2027-01-10",
        FraccionSemanaConsumida=1.0,
    )
    texto = mensaje_recordatorio_fin_de_mes(conn, id_prof, "2026-12")
    assert "VACACIONES" not in texto


def test_mensaje_situacion_5_incluye_saldo_anterior(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, Apodo="Male", SaldoCuentaAnterior=8500)
    texto = mensaje_situacion_5(conn, id_prof, PERIODO)
    assert "Male" in texto
    assert "$8.500" in texto


def test_mensaje_plazo_extendido_usa_la_fecha_materializada(conn, consultorio):
    """Caso testigo R26 Amato: mensaje final de violeta, reemplaza el
    borrador anterior ("cantidad de días de extensión") por la fecha
    límite real resuelta (`fecha_limite_plazo_extendido`)."""
    id_prof = _crear_regular(
        conn, consultorio, SaldoCuentaAnterior=44122, PlazoPagoExtendido="2026-08-20",
    )
    texto = mensaje_plazo_extendido(conn, id_prof, PERIODO)
    assert "MENSAJE AUTOMATICO" in texto
    assert "AGOSTO 2026" in texto
    assert "jueves 20/08" in texto
    assert "julio" in texto
    assert "$44.122" in texto


def test_mensaje_plazo_extendido_usa_el_dia_automatico_si_no_hay_materializado(conn, consultorio):
    """R38/R54: solo `DiaPlazoExtendidoAutomatico` configurado, sin
    `PlazoPagoExtendido` materializado — mismo criterio que `fecha_
    limite_plazo_extendido`/`plazo_extendido_vigente`."""
    id_prof = _crear_regular(
        conn, consultorio, SaldoCuentaAnterior=10000, DiaPlazoExtendidoAutomatico=15,
    )
    texto = mensaje_plazo_extendido(conn, id_prof, PERIODO)
    assert "sábado 15/08" in texto


def test_mensaje_plazo_extendido_rechaza_categoria_no_r(conn):
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Aislada")
    with pytest.raises(ValueError):
        mensaje_plazo_extendido(conn, id_prof, PERIODO)


def test_mensaje_envio_liquidacion_menciona_el_mes(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio)
    texto = mensaje_envio_liquidacion(conn, id_prof, PERIODO)
    assert "AGOSTO 2026" in texto
    assert "MENSAJE AUTOMATICO" in texto


def test_mensaje_envio_liquidacion_incluye_tratamiento_y_nombre_completo(conn, consultorio):
    """Pedido explícito de la clienta: el mensaje que acompaña el PDF de
    liquidación (compartido por verde/amarillo/marrón/naranja/rojo/gris,
    ver `app.gui.pantallas.mensajeria._texto_para_boton`) suma una línea
    en negrita e itálica con el tratamiento y nombre completo del
    profesional, antes del cuerpo habitual."""
    id_prof = _crear_regular(conn, consultorio, Tratamiento="Lic.", NombrePila="Juana")
    texto = mensaje_envio_liquidacion(conn, id_prof, PERIODO)
    assert "*_Lic. Juana Test_*" in texto


def test_mensaje_agradecimiento_transferencia_usa_el_apodo(conn, consultorio):
    """Pedido explícito de la clienta: al registrar un pago por
    transferencia, el texto de agradecimiento usa el mismo criterio de
    nombre que el resto de los mensajes (Apodo -> NombrePila ->
    Tratamiento + Apellido)."""
    id_prof = _crear_regular(conn, consultorio, Apodo="Male")
    texto = mensaje_agradecimiento_transferencia(conn, id_prof)
    assert "Muchas gracias Male" in texto
    assert "Seguimos en contacto" in texto


def test_mensaje_agradecimiento_transferencia_sin_apodo_usa_nombre_pila(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio, NombrePila="Marcela")
    texto = mensaje_agradecimiento_transferencia(conn, id_prof)
    assert "Muchas gracias Marcela" in texto


def test_mensaje_agradecimiento_transferencia_no_distingue_categoria(conn):
    """A diferencia del resto de los mensajes de este módulo, no está
    acotado a categoría R — cualquier profesional puede pagar por
    transferencia."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="A", Apellido="Aislada", Apodo="Lauri",
    )
    texto = mensaje_agradecimiento_transferencia(conn, id_prof)
    assert "Muchas gracias Lauri" in texto


def test_mensaje_agradecimiento_transferencia_rechaza_profesional_inexistente(conn):
    with pytest.raises(ValueError):
        mensaje_agradecimiento_transferencia(conn, 9999)


def test_lista_con_y_gramatica():
    assert _lista_con_y([]) == ""
    assert _lista_con_y(["X"]) == "X"
    assert _lista_con_y(["X", "Z"]) == "X y Z"
    assert _lista_con_y(["X", "Z", "W"]) == "X, Z y W"


def test_mensaje_grupal_sin_feriados(conn):
    texto = mensaje_grupal(conn, PERIODO)
    assert "*_RECORDATORIOS VARIOS_*" in texto
    assert "se enviarán las liquidaciones de *septiembre*" in texto
    assert "FERIADOS" not in texto


def test_mensaje_grupal_con_un_feriado_concuerda_en_singular(conn):
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-09-07", Tipo="Feriado nacional")
    texto = mensaje_grupal(conn, PERIODO)
    assert "El *lunes 7/9* se descontará de la liquidación por ser feriado nacional" in texto


def test_mensaje_grupal_con_varios_feriados_concuerda_en_plural(conn):
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-09-07", Tipo="Feriado nacional")
    obtener_repositorio(conn, "FechasEspeciales").crear(Fecha="2026-09-21", Tipo="Día no laborable")
    texto = mensaje_grupal(conn, PERIODO)
    assert "esos días" in texto
    assert " y " in texto


def test_fecha_cierre_y_envio_clampea_al_ultimo_dia_real_del_mes(conn):
    """Pregunta explícita de la clienta: si `DiaLimiteInformarCambios`
    queda en 31 pero el mes que cierra tiene menos días, informa el
    último día real de ESE mes (no un 31 inexistente) — confirmado,
    mismo criterio de clamping que `DiaPlazoExtendidoAutomatico`."""
    obtener_repositorio(conn, "Configuracion").actualizar(
        1, DiaLimiteInformarCambios=31, DiaEnvioLiquidaciones=1,
    )
    fecha_cierre, _fecha_envio = _fecha_cierre_y_envio(conn, "2026-02")  # febrero, 28 días en 2026
    assert fecha_cierre.isoformat() == "2026-02-28"
    fecha_cierre, _fecha_envio = _fecha_cierre_y_envio(conn, "2026-04")  # abril, 30 días
    assert fecha_cierre.isoformat() == "2026-04-30"


# ------------------------------------------------------------- Mensaje 1: detalle de aisladas (DC-03)

@pytest.fixture
def profesional_aislada_con_edificios(conn):
    id_caba = obtener_repositorio(conn, "Localidad").crear(Localidad="CABA")
    id_san_justo = obtener_repositorio(conn, "Localidad").crear(Localidad="San Justo")
    id_ed1 = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1", Domicilio="Av. Rivadavia 1234", IdLocalidad=id_caba)
    id_ed2 = obtener_repositorio(conn, "Edificio").crear(Nombre="San Justo 1", Domicilio="Belgrano 500", IdLocalidad=id_san_justo)
    id_un1 = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_ed1, Departamento='7mo "L"')
    id_un2 = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_ed2, Departamento='3ro "B"')
    c1 = obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_un1, NumeroConsultorio=1, ValorHoraAisladaActual=500)
    c2 = obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_un2, NumeroConsultorio=2, ValorHoraAisladaActual=600)
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="A", Apellido="Aislada", Apodo="Lu", Tratamiento="Lic.", NombrePila="Lucia",
        SaldoCuentaAnterior=1000,
    )
    return id_prof, c1, c2, id_ed1, id_ed2


def test_detalle_aislada_encabezado_en_mayusculas(conn, profesional_aislada_con_edificios):
    id_prof, _, _, _, _ = profesional_aislada_con_edificios
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    lineas = texto.splitlines()
    assert lineas[0] == "*DETALLE RESERVA AGOSTO*"
    assert lineas[1] == "_LIC. LUCIA AISLADA_"
    assert lineas[2] == ""


def test_detalle_aislada_calcula_saldo_a_abonar(conn, profesional_aislada_con_edificios):
    id_prof, c1, c2, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    # monto negativo: un pago recibido resta de la cuenta (ver
    # `registrar_pago`) — antes este test usaba +500 (semánticamente un
    # cargo, no un pago) y el bug de signo en la fórmula lo compensaba
    # sin querer; corregido junto con el fix real.
    registrar_pago(conn, id_profesional=id_prof, monto=-500, fecha="2026-08-15", periodo_imputado="2026-08")

    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    # saldo_anterior 1000 + reserva (2hs x 500) 1000 - pago 500 = 1500
    assert "SALDO A ABONAR: $1.500" in texto
    assert "+ Saldo pendiente mes anterior $1.000" in texto
    assert "- Pagos registrados en mes en curso $500" in texto


def test_detalle_aislada_usa_el_valor_congelado_no_el_vigente_del_consultorio(conn, profesional_aislada_con_edificios):
    """Bug real reportado por la clienta: el detalle (y "SALDO A ABONAR")
    tienen que coincidir con lo que realmente se factura en la
    liquidación — una reserva tomada con un valor y luego subido el
    consultorio no puede cambiar de precio en el mensaje."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0, ValorHoraAlMomentoDeLaReserva=500,
    )
    obtener_repositorio(conn, "Consultorio").actualizar(c1, ValorHoraAisladaActual=1000)

    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    # saldo_anterior 1000 + reserva (2hs x 500, el valor congelado, no el
    # vigente de 1000) = 2000
    assert "SALDO A ABONAR: $2.000" in texto


def test_detalle_aislada_ignora_pago_imputado_a_otro_periodo(conn, profesional_aislada_con_edificios):
    """Bug real reportado por la clienta: un pago CARGADO en noviembre
    (parada en ese mes) pero IMPUTADO a octubre (mes anterior) no tiene
    que aparecer en "Pagos registrados en mes en curso" de noviembre —
    antes se filtraba por la fecha de carga del pago, no por a qué
    período se imputó, así que aparecía igual y además restaba al
    revés (ver `test_detalle_aislada_calcula_saldo_a_abonar`, mismo
    fix de signo)."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    registrar_pago(conn, id_profesional=id_prof, monto=-500, fecha="2026-08-15", periodo_imputado="2026-07")

    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "Pagos registrados en mes en curso" not in texto
    # El pago imputado a julio ya descontó esos $500 de SaldoCuentaAnterior
    # directo en la base (1000 -> 500, ver `registrar_pago`) — no aparece
    # ADEMÁS como línea de "Pagos registrados en mes en curso" de agosto.
    assert "+ Saldo pendiente mes anterior $500" in texto
    assert "SALDO A ABONAR: $1.500" in texto


def test_detalle_aislada_de_reubicacion_no_genera_cargo(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=1, EsReubicacion=1,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    # saldo_anterior 1000 sin cargo adicional por la reubicación
    assert "SALDO A ABONAR: $1.000" in texto


def test_detalle_aislada_extraordinaria_usa_el_monto_manual_y_el_item_de_texto_libre(
    conn, profesional_aislada_con_edificios,
):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0, EsExtraordinaria=1,
        ItemExtraordinario="Uso del consultorio para un taller puntual", MontoExtraordinario=12000,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    # saldo_anterior 1000 + extraordinaria 12000 = 13000 (no 2hs x 500 = 1000)
    assert "SALDO A ABONAR: $13.000" in texto
    assert "Uso del consultorio para un taller puntual $12.000" in texto


def test_detalle_aislada_extraordinaria_incluye_horario_y_consultorio(conn, profesional_aislada_con_edificios):
    """Pedido explícito de la clienta: el texto de una extraordinaria
    tiene que incluir horario y consultorio/unidad, igual que el de
    cualquier aislada común — antes solo mostraba día, fecha, ítem y
    monto, sin decir CUÁNDO ni DÓNDE."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0, EsExtraordinaria=1,
        ItemExtraordinario="Uso del consultorio para un taller puntual", MontoExtraordinario=12000,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "de 10 a 12hs" in texto
    assert "consul 1" in texto
    assert "Uso del consultorio para un taller puntual $12.000" in texto


def test_detalle_aislada_extraordinaria_y_normal_conviven_en_el_mismo_mes(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-12", HoraInicio=9, HoraFin=10,
        Estado="Confirmada", AplicaRecargo=0, EsExtraordinaria=1,
        ItemExtraordinario="Taller puntual", MontoExtraordinario=3000,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    # saldo_anterior 1000 + aislada normal (2hs x 500) 1000 + extraordinaria 3000 = 5000
    assert "SALDO A ABONAR: $5.000" in texto
    assert "Taller puntual $3.000" in texto


def test_detalle_aislada_extraordinaria_posterior_va_en_su_propia_seccion(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-09-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0, EsExtraordinaria=1,
        ItemExtraordinario="Taller de septiembre", MontoExtraordinario=4000,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "RESERVAS POSTERIORES" in texto
    assert "Taller de septiembre $4.000" in texto
    # no se suma al saldo de agosto, todavía no corresponde a este período
    assert "SALDO A ABONAR: $1.000" in texto


def test_detalle_aislada_omite_saldo_anterior_si_es_cero(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=0)
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "Saldo pendiente mes anterior" not in texto
    assert "Saldo a favor mes anterior" not in texto


def test_detalle_aislada_saldo_a_favor_se_muestra_negativo(conn, profesional_aislada_con_edificios):
    id_prof, _, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=-300)
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "- Saldo a favor mes anterior $300" in texto


def test_detalle_aislada_separa_reservas_posteriores_sin_dos_puntos(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-09-03", HoraInicio=9, HoraFin=10,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    lineas = texto.splitlines()
    assert "_RESERVAS POSTERIORES_" in lineas
    assert texto.index("RESERVAS POSTERIORES") > texto.index("SALDO A ABONAR")


# -------------------------------------------- recordatorio de reservas del mes anterior (sin importe)

def test_detalle_aislada_mes_anterior_posterior_a_fecha_real_se_muestra_sin_importe(
    conn, profesional_aislada_con_edificios,
):
    """Pedido explícito de la clienta: parada en diciembre con fecha real
    29/11, una reserva del 15/11 (ya pasada de verdad) no se menciona
    más, pero la del 29/11 (todavía no pasó) sigue figurando como
    recordatorio SIN importe (ya está incluido en "Saldo pendiente mes
    anterior"), junto con la del mes en curso (4/12), que sí lleva
    importe."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-11-29' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-11-15", HoraInicio=9, HoraFin=10,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-11-29", HoraInicio=10, HoraFin=11,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-12-04", HoraInicio=9, HoraFin=10,
        Estado="Confirmada", AplicaRecargo=0,
    )

    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-12")
    lineas = texto.splitlines()

    assert "_RESERVAS MES DE NOVIEMBRE_" in lineas
    indice_recordatorio = lineas.index("_RESERVAS MES DE NOVIEMBRE_")
    linea_29_11 = lineas[indice_recordatorio + 1]
    assert "29/11" in linea_29_11
    assert "$" not in linea_29_11

    assert "15/11" not in texto

    # Pedido explícito de la clienta: el detalle del mes en curso queda
    # bajo su propio título ("_RESERVAS MES DE {MES}_"), separado del
    # recordatorio de arriba — no se confunden entre sí.
    assert "_RESERVAS MES DE DICIEMBRE_" in lineas
    linea_4_12 = next(linea for linea in lineas if "4/12" in linea)
    assert "$" in linea_4_12

    assert texto.index("_RESERVAS MES DE NOVIEMBRE_") < texto.index("_RESERVAS MES DE DICIEMBRE_")
    assert texto.index("_RESERVAS MES DE DICIEMBRE_") < texto.index("4/12")


def test_detalle_aislada_mes_anterior_antes_de_fecha_real_no_se_menciona(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-11-29' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-11-15", HoraInicio=9, HoraFin=10,
        Estado="Confirmada", AplicaRecargo=0,
    )

    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-12")

    assert "_RESERVAS MES DE NOVIEMBRE_" not in texto
    assert "15/11" not in texto


def test_detalle_aislada_sin_recordatorio_mes_anterior_no_agrega_titulo_de_reservas_del_mes(
    conn, profesional_aislada_con_edificios,
):
    """Pedido explícito de la clienta: "cuando no haya mas reservas del
    mes anterior para recordar que el mensaje vuelva al formato
    habitual" — sin ningún recordatorio, el detalle del mes en curso
    sigue sin ningún título propio (como siempre), no aparece
    "_RESERVAS MES DE ...​_" de la nada."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )

    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")

    assert "_RESERVAS MES DE" not in texto


def test_detalle_aislada_mes_anterior_extraordinaria_tambien_sin_importe(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-11-29' WHERE IdConfiguracion = 1"
    )
    conn.commit()
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-11-29", HoraInicio=10, HoraFin=11,
        Estado="Confirmada", AplicaRecargo=0, EsExtraordinaria=1,
        ItemExtraordinario="Evento especial", MontoExtraordinario=5000,
    )

    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-12")
    lineas = texto.splitlines()

    assert "_RESERVAS MES DE NOVIEMBRE_" in lineas
    linea = next(linea for linea in lineas if "Evento especial" in linea)
    assert "$" not in linea


def test_detalle_aislada_un_solo_edificio_en_el_mensaje_no_repite_la_mencion(conn):
    """Regla propia de este mensaje (no la "regla del edificio" general
    del sistema, ligada a llaves): con un solo edificio INVOLUCRADO EN
    EL MENSAJE se agrega la dirección una vez arriba de todo, pero se
    omite la repetición en la línea de la reserva — sería redundante, no
    hay ambigüedad posible con un solo edificio."""
    id_caba = obtener_repositorio(conn, "Localidad").crear(Localidad="CABA")
    id_ed = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1", Domicilio="Rivadavia 1", IdLocalidad=id_caba)
    id_un = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_ed, Departamento='7mo "L"')
    c1 = obtener_repositorio(conn, "Consultorio").crear(IdUnidad=id_un, NumeroConsultorio=1, ValorHoraAisladaActual=500)
    id_prof = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="A", Apellido="Aislada")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08", incluir_edificio=True)
    assert texto.count("Edificio") == 1
    assert "Edificio Ramos 1: Rivadavia 1, CABA" in texto


def test_detalle_aislada_un_edificio_en_el_mensaje_aunque_el_sistema_tenga_mas(conn, profesional_aislada_con_edificios):
    """La decisión mira solo los edificios de ESTE mensaje, no los del
    sistema ni las llaves del profesional (ya no aplica la vieja "regla
    del edificio" general para este mensaje puntual): con una sola
    reserva, en un solo edificio, el mensaje lo menciona una vez arriba
    aunque el sistema tenga más de un edificio y el profesional tenga
    llaves de varios."""
    id_prof, c1, c2, id_ed1, id_ed2 = profesional_aislada_con_edificios
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave", Tipo="Unidad", ValorDepositoActual=5000)
    obtener_repositorio(conn, "LlaveAcceso").crear(IdLlave=id_llave, IdEdificio=id_ed1)
    obtener_repositorio(conn, "LlaveAcceso").crear(IdLlave=id_llave, IdEdificio=id_ed2)
    obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Asignación", IdProfesional=id_prof, Fecha="2026-07-02",
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert texto.count("Edificio") == 1
    assert "Edificio Ramos 1: Av. Rivadavia 1234, CABA" in texto


def test_detalle_aislada_sin_llaves_con_un_edificio_en_el_mensaje_lo_menciona(conn, profesional_aislada_con_edificios):
    """Un profesional sin ninguna llave todavía (recién empieza, alguien
    más le abre la puerta la primera vez) igual necesita saber la
    dirección del edificio de su reserva — ya no depende de si tiene
    llaves o no, solo de que el edificio aparezca en el mensaje."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "Edificio Ramos 1" in texto


def test_detalle_aislada_con_mas_de_un_edificio_en_el_mensaje_los_menciona_arriba_y_en_cada_linea(
    conn, profesional_aislada_con_edificios,
):
    """Con más de un edificio involucrado en el mensaje (del mes +
    posteriores) se agrega la dirección de cada uno arriba de todo Y se
    repite el edificio en la línea de cada reserva — para que el
    profesional no confunda a qué edificio corresponde cada unidad
    (pedido explícito de la clienta). Ya no depende de las llaves del
    profesional, a diferencia de la vieja "regla del edificio" general."""
    id_prof, c1, c2, id_ed1, id_ed2 = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c2, Fecha="2026-08-06", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "Edificio Ramos 1: Av. Rivadavia 1234, CABA" in texto
    assert "Edificio San Justo 1: Belgrano 500, San Justo" in texto
    assert "- Edificio Ramos 1" in texto
    assert "- Edificio San Justo 1" in texto


def test_detalle_aislada_incluir_edificio_false_suprime_todo(conn, profesional_aislada_con_edificios):
    """`incluir_edificio=False` sigue funcionando como apagado total —
    ni la línea de arriba ni la mención en cada reserva, aunque el
    mensaje tenga más de un edificio."""
    id_prof, c1, c2, id_ed1, id_ed2 = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c2, Fecha="2026-08-06", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08", incluir_edificio=False)
    assert "Edificio" not in texto


def test_detalle_aislada_un_edificio_en_dos_meses_distintos_no_repite_la_mencion(
    conn, profesional_aislada_con_edificios,
):
    """Escenario real reportado por la clienta: una reserva del mes en
    curso y otra para el mes siguiente, ambas en el mismo único edificio
    involucrado — la línea de arriba aparece una sola vez (no una por
    reserva) y ninguna de las dos líneas de detalle repite el edificio."""
    id_prof, c1, _, id_ed1, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-09-03", HoraInicio=9, HoraFin=10,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert texto.count("Edificio") == 1
    assert "Edificio Ramos 1: Av. Rivadavia 1234, CABA" in texto
    assert "RESERVAS POSTERIORES" in texto


def test_detalle_aislada_sin_placas_no_agrega_la_seccion(conn, profesional_aislada_con_edificios):
    """Pedido explícito de la clienta: si el profesional no tiene placa
    asignada en NINGUNA unidad involucrada en el mensaje, la sección
    "PLACAS PARA LOS TIMBRES" no aparece."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "PLACAS" not in texto


def test_detalle_aislada_con_placa_en_una_sola_unidad_solo_esa_linea(conn, profesional_aislada_con_edificios):
    """Con reservas en dos unidades distintas pero placa asignada en
    solo una de ellas, la sección solo menciona esa — la otra se omite
    sin avisar nada (el aviso de placa faltante ya existe aparte, al
    cargar la reserva)."""
    id_prof, c1, c2, id_ed1, id_ed2 = profesional_aislada_con_edificios
    id_un1 = obtener_repositorio(conn, "Consultorio").obtener(c1)["IdUnidad"]
    obtener_repositorio(conn, "Unidad").actualizar(id_un1, CantLimitePlacas=200)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c2, Fecha="2026-08-06", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    asignar_placa(conn, id_unidad=id_un1, posicion=75, id_profesional=id_prof)
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    seccion = texto.split("PLACAS PARA LOS TIMBRES")[1]
    assert 'Ramos 1 - 7mo "L": Posición 75' in seccion
    assert "San Justo" not in seccion


def test_detalle_aislada_con_placas_en_ambas_unidades_las_dos_lineas(conn, profesional_aislada_con_edificios):
    """Con placa asignada en las dos unidades involucradas, la sección
    lista las dos — mismo escenario que el ejemplo real dado por la
    clienta (Edificio Imperio, dos unidades, dos posiciones)."""
    id_prof, c1, c2, id_ed1, id_ed2 = profesional_aislada_con_edificios
    id_un1 = obtener_repositorio(conn, "Consultorio").obtener(c1)["IdUnidad"]
    id_un2 = obtener_repositorio(conn, "Consultorio").obtener(c2)["IdUnidad"]
    obtener_repositorio(conn, "Unidad").actualizar(id_un1, CantLimitePlacas=200)
    obtener_repositorio(conn, "Unidad").actualizar(id_un2, CantLimitePlacas=200)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c2, Fecha="2026-09-03", HoraInicio=9, HoraFin=10,
        Estado="Confirmada", AplicaRecargo=0,
    )
    asignar_placa(conn, id_unidad=id_un1, posicion=75, id_profesional=id_prof)
    asignar_placa(conn, id_unidad=id_un2, posicion=145, id_profesional=id_prof)
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "PLACAS PARA LOS TIMBRES" in texto
    assert texto.index("RESERVAS POSTERIORES") < texto.index("PLACAS PARA LOS TIMBRES")
    assert 'Ramos 1 - 7mo "L": Posición 75' in texto
    assert 'San Justo 1 - 3ro "B": Posición 145' in texto


def test_detalle_aislada_deposito_de_llave_del_mes(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, id_ed1, _ = profesional_aislada_con_edificios
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave", Tipo="Unidad", ValorDepositoActual=5000)
    obtener_repositorio(conn, "LlaveAcceso").crear(IdLlave=id_llave, IdEdificio=id_ed1, IdUnidad=None)
    obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Asignación", IdProfesional=id_prof, Fecha="2026-08-02",
        DepositoCobrado=1, MontoCobrado=5000,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "+ Depósito por llave unidad $5.000" in texto


def test_detalle_aislada_deposito_de_llave_usa_periodo_imputado_no_fecha_real(conn, profesional_aislada_con_edificios):
    """Bug real reportado por la clienta: una llave asignada a fin de
    noviembre con "Período a imputar" en diciembre no aparecía en el
    detalle de diciembre — mismo bug que `movimiento_periodo_aislada`,
    en la consulta propia de este mensaje."""
    id_prof, c1, _, id_ed1, _ = profesional_aislada_con_edificios
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave", Tipo="Unidad", ValorDepositoActual=5000)
    obtener_repositorio(conn, "LlaveAcceso").crear(IdLlave=id_llave, IdEdificio=id_ed1, IdUnidad=None)
    obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Asignación", IdProfesional=id_prof, Fecha="2026-11-29",
        DepositoCobrado=1, MontoCobrado=5000, PeriodoImputado="2026-12",
    )
    texto_noviembre = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-11")
    texto_diciembre = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-12")
    assert "Depósito por llave" not in texto_noviembre
    assert "+ Depósito por llave unidad $5.000" in texto_diciembre


def test_detalle_aislada_reintegro_de_llave_se_muestra_negativo(conn, profesional_aislada_con_edificios):
    id_prof, _, _, id_ed1, _ = profesional_aislada_con_edificios
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave", Tipo="Unidad", ValorDepositoActual=5000)
    obtener_repositorio(conn, "LlaveAcceso").crear(IdLlave=id_llave, IdEdificio=id_ed1, IdUnidad=None)
    id_asignacion = obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Asignación", IdProfesional=id_prof, Fecha="2026-07-01",
        DepositoCobrado=1, MontoCobrado=5000,
    )
    obtener_repositorio(conn, "LlaveMovimiento").crear(
        IdLlave=id_llave, Tipo="Devolución", IdProfesional=id_prof, Fecha="2026-08-02", IdAsignacion=id_asignacion,
        DepositoReintegrado=1, MontoReintegrado=5000,
    )
    # ya devuelta al momento de generar el mensaje -> no cuenta como llave "en
    # poder" del profesional, así que la regla del edificio no la suprime.
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "- Reintegro depósito llave unidad - Edificio Ramos 1 -$5.000" in texto


def test_detalle_aislada_item_libre_debito_y_credito(conn, profesional_aislada_con_edificios):
    id_prof, _, _, _, _ = profesional_aislada_con_edificios
    crear_cargo_especial(conn, id_profesional=id_prof, tipo="Débito", concepto="ajuste manual", monto=200, periodo_imputado="2026-08")
    crear_cargo_especial(conn, id_profesional=id_prof, tipo="Crédito", concepto="bonificación", monto=-100, periodo_imputado="2026-08")
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "+ Ajuste manual $200" in texto
    assert "- Bonificación $100" in texto


def test_detalle_aislada_pagos_registrados_queda_ultimo_antes_del_saldo(conn, profesional_aislada_con_edificios):
    """Pedido explícito de la clienta: "quiero que [el] item que dice
    'Pagos registrados en el mes en curso' sea el último de la cuenta,
    justo antes de la línea que informa el saldo a abonar. Todos los
    items que conforman la cuenta deben estar antes" — antes, la línea
    de pagos salía ANTES que el ítem libre (ej. "Diferencia consul..."),
    quedando intercalada en el medio de la cuenta en vez de al final."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    crear_cargo_especial(
        conn, id_profesional=id_prof, tipo="Débito", concepto="Diferencia consul 1 y consul 4 del 9no C",
        monto=200, periodo_imputado="2026-08",
    )
    registrar_pago(conn, id_profesional=id_prof, monto=-500, fecha="2026-08-15", periodo_imputado="2026-08")

    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    lineas = texto.splitlines()
    indice_diferencia = next(i for i, l in enumerate(lineas) if "Diferencia consul" in l)
    indice_pagos = next(i for i, l in enumerate(lineas) if "Pagos registrados en mes en curso" in l)
    indice_saldo = next(i for i, l in enumerate(lineas) if "SALDO A ABONAR" in l)
    assert indice_diferencia < indice_pagos < indice_saldo


def test_detalle_aislada_item_libre_no_incluye_cargos_de_llave(conn, profesional_aislada_con_edificios):
    """Los CargoEspecial ligados a IdLlave (depósito/reintegro) no se
    listan de nuevo como ítem libre — ya se muestran vía LlaveProfesional."""
    id_prof, _, _, id_ed1, _ = profesional_aislada_con_edificios
    id_llave = obtener_repositorio(conn, "Llave").crear(Nombre="Llave", Tipo="Unidad", ValorDepositoActual=5000)
    crear_cargo_especial(
        conn, id_profesional=id_prof, tipo="Débito", concepto="depósito llave", monto=5000,
        periodo_imputado="2026-08", id_llave=id_llave,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "depósito llave" not in texto.lower().replace("depósito por llave", "")


def test_detalle_aislada_pagos_en_sobres_imputados_usa_el_campo_global_de_configuracion(
    conn, profesional_aislada_con_edificios,
):
    """Pedido de la clienta, en reemplazo de "ÚLTIMA LEVANTADA DE PAGOS
    EN SOBRES": el corte que se muestra ya no sale del pago MÁS RECIENTE
    con medio "Sobre en buzón" de este profesional en este período
    (podía no existir, o variar de profesional a profesional) — sale del
    campo GLOBAL `Configuracion.FechaHoraRecogidaSobres`, que la clienta
    edita a mano cada vez que levanta los sobres, "independientemente de
    registrarse un pago o no". Ningún pago hace falta para que aparezca."""
    id_prof, _, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "Configuracion").actualizar(1, FechaHoraRecogidaSobres="2026-11-10T09:00:00")
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "_PAGOS EN SOBRES IMPUTADOS_" in texto
    assert "+ Se contemplaron en el detalle los pagos depositados hasta el martes 10-11 a las 9:00hs." in texto


def test_detalle_aislada_sin_pagos_en_sobres_imputados_si_el_campo_global_esta_vacio(
    conn, profesional_aislada_con_edificios,
):
    """Si nunca se cargó el campo global (default de `Configuracion`),
    la sección se omite — aunque haya un pago por sobre registrado:
    el corte ya no depende de los pagos de este profesional en
    particular."""
    id_prof, _, _, _, _ = profesional_aislada_con_edificios
    registrar_pago(
        conn, id_profesional=id_prof, monto=500, fecha="2026-08-15", periodo_imputado="2026-08",
        medio_pago="Sobre en buzón",
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "PAGOS EN SOBRES IMPUTADOS" not in texto


# ------------------------------------- combinar misma/distintas unidades (5.1)

def test_detalle_aislada_sin_combinar_cada_reserva_en_su_propia_linea(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=14, HoraFin=16,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "Miércoles 5/8 de 10 a 12hs" in texto
    assert "Miércoles 5/8 de 14 a 16hs" in texto
    assert "y de" not in texto


def test_detalle_aislada_sin_combinar_une_bloque_continuo_en_una_sola_linea(conn, profesional_aislada_con_edificios):
    """#44: por defecto (checks destildados), dos reservas del mismo
    consultorio sin ningún hueco entre medio (el HoraFin de una coincide
    con el HoraInicio de la siguiente) se muestran como UN solo bloque
    continuo — "10 a 14hs", no dos líneas ni un "y de"."""
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=12, HoraFin=14,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "Miércoles 5/8 de 10 a 14hs" in texto
    assert "y de" not in texto
    assert "$2.000" in texto  # 4hs x 500 = 2000, una sola línea


def test_detalle_aislada_sin_combinar_bloque_continuo_no_mezcla_consultorios(
    conn, profesional_aislada_con_edificios,
):
    """Dos reservas a la misma hora exacta pero en consultorios distintos
    no son "el mismo bloque" — cada consultorio agrupa sus propios
    bloques continuos por separado."""
    id_prof, c1, c2, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c2, Fecha="2026-08-05", HoraInicio=12, HoraFin=14,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(conn, id_profesional=id_prof, periodo="2026-08")
    assert "Miércoles 5/8 de 10 a 12hs" in texto
    assert "Miércoles 5/8 de 12 a 14hs" in texto
    assert "10 a 14" not in texto


def test_detalle_aislada_combinar_misma_unidad_funde_horarios(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=14, HoraFin=16,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(
        conn, id_profesional=id_prof, periodo="2026-08", combinar_misma_unidad=True,
    )
    assert "Miércoles 5/8 de 10 a 12hs y de 14 a 16hs" in texto
    assert "$2.000" in texto  # 4hs x 500 = 2000, una sola línea


def test_detalle_aislada_combinar_misma_unidad_no_funde_consultorios_distintos(conn, profesional_aislada_con_edificios):
    id_prof, c1, c2, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c2, Fecha="2026-08-05", HoraInicio=14, HoraFin=16,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(
        conn, id_profesional=id_prof, periodo="2026-08", combinar_misma_unidad=True,
    )
    assert "Miércoles 5/8 de 10 a 12hs" in texto
    assert "Miércoles 5/8 de 14 a 16hs" in texto
    assert "y de" not in texto


def test_detalle_aislada_combinar_distintas_unidades_agrupa_bajo_la_fecha(conn, profesional_aislada_con_edificios):
    id_prof, c1, c2, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c2, Fecha="2026-08-05", HoraInicio=14, HoraFin=15,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(
        conn, id_profesional=id_prof, periodo="2026-08", combinar_distintas_unidades=True,
    )
    # c1: 2hs x 500 = 1000; c2: 1hs x 600 = 600; total del día = 1600
    assert "Miércoles 5/8: $1.600" in texto
    assert "de 10 a 12hs consul 1" in texto
    assert "de 14 a 15hs consul 2" in texto


def test_detalle_aislada_combinar_distintas_unidades_implica_combinar_misma_unidad(
    conn, profesional_aislada_con_edificios,
):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=14, HoraFin=16,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(
        conn, id_profesional=id_prof, periodo="2026-08", combinar_distintas_unidades=True,
    )
    # un solo consultorio ese día -> no hay encabezado de día, pero sigue fundiendo los horarios
    assert "Miércoles 5/8 de 10 a 12hs y de 14 a 16hs" in texto
    assert "Miércoles 5/8: " not in texto


def test_detalle_aislada_combinar_no_afecta_reservas_de_dias_distintos(conn, profesional_aislada_con_edificios):
    id_prof, c1, _, _, _ = profesional_aislada_con_edificios
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=c1, Fecha="2026-08-06", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    texto = mensaje_detalle_reserva_aislada(
        conn, id_profesional=id_prof, periodo="2026-08",
        combinar_misma_unidad=True, combinar_distintas_unidades=True,
    )
    assert "Miércoles 5/8 de 10 a 12hs" in texto
    assert "Jueves 6/8 de 10 a 12hs" in texto
    assert "y de" not in texto


# ------------------------------------------------------------- utilitarios

def test_sustituir_variables_respeta_saltos_de_linea():
    texto = "Hola {nombre},\nTu saldo es {saldo}."
    resultado = sustituir_variables(texto, {"nombre": "Ana", "saldo": "$1000"})
    assert resultado == "Hola Ana,\nTu saldo es $1000."


def test_sustituir_variables_deja_variables_no_provistas_intactas():
    resultado = sustituir_variables("Hola {nombre}, {otra}", {"nombre": "Ana"})
    assert resultado == "Hola Ana, {otra}"


def test_dias_desde_ultimo_pago_nunca_pago_devuelve_none(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio)
    assert dias_desde_ultimo_pago(conn, id_prof, date(2026, 8, 15)) is None


def test_dias_desde_ultimo_pago_usa_el_mas_reciente(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio)
    obtener_repositorio(conn, "HistorialPagos").crear(IdProfesional=id_prof, Fecha="2026-08-01", Monto=100)
    obtener_repositorio(conn, "HistorialPagos").crear(IdProfesional=id_prof, Fecha="2026-08-10", Monto=100)
    assert dias_desde_ultimo_pago(conn, id_prof, date(2026, 8, 15)) == 5


def test_dias_desde_ultimo_pago_ignora_ajustes(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio)
    obtener_repositorio(conn, "HistorialPagos").crear(IdProfesional=id_prof, Fecha="2026-08-01", Monto=100)
    obtener_repositorio(conn, "HistorialPagos").crear(
        IdProfesional=id_prof, Fecha="2026-08-14", Monto=30, EsAjuste=1,
    )
    assert dias_desde_ultimo_pago(conn, id_prof, date(2026, 8, 15)) == 14


def test_plan_activo_devuelve_none_sin_plan(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio)
    assert plan_activo(conn, id_prof) is None


def test_plan_activo_devuelve_el_plan_activo(conn, consultorio):
    id_prof = _crear_regular(conn, consultorio)
    id_plan = crear_plan_pago_historico(
        conn, id_profesional=id_prof, monto_refinanciado=1000, porcentaje_interes_mensual=0,
        cantidad_cuotas=2, mes_ano_inicio=PERIODO,
    )
    plan = plan_activo(conn, id_prof)
    assert plan is not None
    assert plan["IdPlan"] == id_plan
