from datetime import date

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.mensajeria import _PanelCentroMensajeria
from app.negocio.dias import fecha_actual, periodo_actual, ultimo_dia_mes
from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
from app.negocio.mensajeria import color_profesional, marcar_recordatorio_deuda_x_generado
from app.negocio.pagos import crear_plan_pago_historico
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    connection.execute(
        "UPDATE Configuracion SET CarpetaBaseArchivos = ?, ToleranciaDeudaDescuento = 100 WHERE IdConfiguracion = 1",
        (str(tmp_path / "archivos"),),
    )
    connection.commit()
    yield connection
    connection.close()


@pytest.fixture(autouse=True)
def _sin_dialogos_modales(monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))


def _set_filtro(pantalla, clave: str) -> None:
    indice = pantalla.combo_filtro.findData(clave)
    assert indice >= 0, f"filtro desconocido: {clave}"
    pantalla.combo_filtro.setCurrentIndex(indice)


def _crear_profesional(conn, categoria="R", apellido="Gómez", saldo=0.0, codigo=None, con_reserva_regular=True):
    """`con_reserva_regular` (default `True`, solo aplica a categoría
    "R"): la depuración de R sin reservas vigentes (mismo criterio que
    ya tenía A, ver `_hacer_visible_aislada`) exige que un R tenga algo
    agendado para aparecer en esta solapa — la enorme mayoría de los
    tests de este archivo no están probando esa depuración en sí, así
    que les alcanza con una reserva regular mínima siempre vigente por
    default; los tests que SÍ prueban la depuración pasan `False`."""
    id_prof = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional=categoria, Apellido=apellido, SaldoCuentaAnterior=saldo, IdCodigo=codigo,
    )
    if categoria == "R" and con_reserva_regular:
        id_consultorio = _crear_consultorio(conn)
        obtener_repositorio(conn, "ReservaRegular").crear(
            IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
            HoraInicio=10, HoraFin=11, VigenciaInicio="2020-01-01", VigenciaFin=None,
        )
    return id_prof


def _color(conn, id_profesional):
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_profesional)
    return color_profesional(conn, profesional, periodo_actual(conn))


def _hacer_visible_aislada(conn, id_profesional):
    """Una categoría A sin ninguna reserva aislada del mes en curso en
    adelante se depura de la lista (DC-02 §2.2) — los tests que necesitan
    que aparezca le cargan una reserva del período actual."""
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_profesional, IdConsultorio=id_consultorio, Fecha=f"{periodo_actual(conn)}-05",
        HoraInicio=10, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )


def test_es_un_panel_solapa(qtbot, conn):
    """Reordenamiento de formularios: dejó de ser una pantalla propia con
    su propio título/QTabWidget — ahora es la solapa "Centro de
    mensajería" de "Grilla y mensajería" (ver grilla_y_mensajeria.py)."""
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.objectName() == "panelSolapa"


def test_tab_desde_mensaje_grupal_saltea_la_vista_previa_y_vuelve_a_filtro(qtbot, conn):
    """Pedido explícito de la clienta: "Vista previa" (texto_mensaje) es
    solo visual — Tab después de "Mensaje grupal" (último botón real de
    la cadena) tiene que volver directo a "Filtro", sin pasar por ahí (y
    sin que, si cae ahí de todos modos, insertar más Tabs produzca
    tabulaciones dentro del mensaje)."""
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    qtbot.waitExposed(pantalla)

    boton_grupal = pantalla._foco._orden[-1]
    boton_grupal.setFocus()
    qtbot.waitUntil(lambda: boton_grupal.hasFocus())
    qtbot.keyClick(boton_grupal, Qt.Key.Key_Tab)

    assert pantalla.combo_filtro.hasFocus()
    assert not pantalla.texto_mensaje.hasFocus()


def test_centro_mensajeria_lista_profesionales_categoria_r(qtbot, conn):
    _crear_profesional(conn, saldo=500)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 1
    assert "Gómez" in pantalla.tabla.item(0, 1).text()


def test_saldo_anterior_y_actual_crecen_un_tercio_y_profesional_se_lleva_el_resto(qtbot, conn):
    """Pedido explícito de la clienta: "Saldo anterior"/"Saldo actual"
    al ancho natural más un tercio, y el ancho que falte para cubrir la
    pantalla (el sobrante) para "Profesional" — no para el resto de las
    columnas."""
    _crear_profesional(conn, saldo=500)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    pantalla.show()
    pantalla.resize(1600, 800)
    qtbot.waitExposed(pantalla)
    _set_filtro(pantalla, "todos")

    tabla = pantalla.tabla
    ancho_ajustado_anterior = tabla.columnWidth(3)
    ancho_ajustado_actual = tabla.columnWidth(4)

    tabla.resizeColumnsToContents()  # vuelve al ancho natural puro, sin el agregado de un tercio
    ancho_natural_anterior = tabla.columnWidth(3)
    ancho_natural_actual = tabla.columnWidth(4)
    assert ancho_ajustado_anterior == ancho_natural_anterior + ancho_natural_anterior // 3
    assert ancho_ajustado_actual == ancho_natural_actual + ancho_natural_actual // 3

    pantalla._ajustar_columnas()  # restablece el reparto real antes de verificar "Profesional"
    disponible = tabla.viewport().width()
    suma_columnas = sum(tabla.columnWidth(c) for c in range(tabla.columnCount()))
    assert suma_columnas <= disponible + 1  # no sobra ancho sin usar (ni escrolea)


def test_centro_mensajeria_regular_sin_reservas_vigentes_no_se_muestra(qtbot, conn):
    """Pedido explícito de la clienta: además de los A, los R sin ninguna
    reserva regular activa (ni propia ni de un E consolidado en su
    equipo) tampoco tienen que figurar en esta solapa — mismo criterio
    exacto que ya tenía A (DC-02 §2.2)."""
    _crear_profesional(conn, saldo=500, con_reserva_regular=False)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 0


def test_centro_mensajeria_regular_con_reserva_finalizada_no_se_muestra(qtbot, conn):
    id_prof = _crear_profesional(conn, apellido="YaTermino", con_reserva_regular=False)
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=11, VigenciaInicio="2020-01-01", VigenciaFin="2020-02-01",
    )
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 0


def test_centro_mensajeria_regular_con_vigencia_inicio_futura_no_se_muestra(qtbot, conn):
    """Bug real reportado por la clienta (caso testigo R110 Palumbo, con
    base real adjunta): un R con una reserva regular nueva, cargada con
    anticipación pero cuya `VigenciaInicio` todavía no llegó (ej. una
    profesional nueva que arranca en febrero, cargada en diciembre), no
    tiene que figurar en Centro de mensajería hasta que de verdad
    empiece a trabajar — antes contaba como "vigente" igual, apareciendo
    en verde con $0 meses antes de tiempo."""
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-12-01' WHERE IdConfiguracion = 1"
    )
    id_prof = _crear_profesional(conn, apellido="Palumbo", con_reserva_regular=False)
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Miércoles",
        HoraInicio=14, HoraFin=18, VigenciaInicio="2027-02-01", VigenciaFin=None,
    )
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 0


def test_centro_mensajeria_regular_con_vigencia_inicio_dentro_del_mes_real_se_muestra(qtbot, conn):
    """Caso borde opuesto: una reserva que ya arrancó (o arranca) dentro
    del mes real en curso sigue contando como vigente — el fix de arriba
    no le pisa nada al caso normal."""
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-12-01' WHERE IdConfiguracion = 1"
    )
    id_prof = _crear_profesional(conn, apellido="EmpiezaEsteMes", con_reserva_regular=False)
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Miércoles",
        HoraInicio=14, HoraFin=18, VigenciaInicio="2026-12-15", VigenciaFin=None,
    )
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 1


def test_centro_mensajeria_regular_con_reserva_consolidada_de_un_e_se_muestra(qtbot, conn):
    """La depuración de un R considera también las reservas de un E
    consolidado en su equipo (`ids_consolidados`), aunque el R mismo no
    tenga ninguna reserva propia."""
    id_r = _crear_profesional(conn, apellido="CabezaEquipo", con_reserva_regular=False)
    id_e = obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="E", Apellido="DelEquipo", ProfesionalCabezaEquipo=id_r,
    )
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_e, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=11, VigenciaInicio="2020-01-01", VigenciaFin=None,
    )
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 1


def test_centro_mensajeria_muestra_estado_en_columna_propia(qtbot, conn):
    _crear_profesional(conn, saldo=0)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.item(0, 2).text() == "Situación regular"


def test_centro_mensajeria_muestra_nombre_y_apellido_sin_apodo(qtbot, conn):
    id_prof = _crear_profesional(conn, apellido="Lo Veci", saldo=0)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, NombrePila="Marcela", Apodo="Male")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.item(0, 1).text() == "Marcela Lo Veci"


def test_centro_mensajeria_saldo_actual_suma_anterior_y_actual(qtbot, conn):
    id_prof = _crear_profesional(conn, saldo=1000)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaActual=500)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.item(0, 3).text() == "$ 1.000,00"
    assert pantalla.tabla.item(0, 4).text() == "$ 1.500,00"


def test_centro_mensajeria_saldo_actual_de_un_a_se_calcula_de_lo_agendado_menos_pagos(qtbot, conn):
    """Pedido explícito de la clienta: para un profesional categoría A,
    "Saldo actual" tiene que ser lo agendado en el mes en curso menos los
    pagos que va haciendo — a diferencia de un R, nada acredita nunca
    `SaldoCuentaActual` para un A (no hay liquidación propia de esa
    categoría), así que la fórmula genérica vieja (`saldo_anterior +
    SaldoCuentaActual`) daba un número que no tenía nada que ver con lo
    agendado. Mismo criterio exacto que el "SALDO A ABONAR" del mensaje de
    detalle (`saldo_actual_aislada`): acá, una reserva aislada de 1 hora a
    $500 (ver `_hacer_visible_aislada`/`_crear_consultorio`)."""
    id_prof = _crear_profesional(conn, categoria="A", apellido="Pérez", saldo=1000)
    # SaldoCuentaActual con un valor cualquiera: tiene que ser ignorado
    # por completo para un A (regresión a la fórmula genérica vieja).
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaActual=9999)
    _hacer_visible_aislada(conn, id_prof)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    assert pantalla.tabla.item(0, 3).text() == "$ 1.000,00"
    assert pantalla.tabla.item(0, 4).text() == "$ 1.500,00"


def test_centro_mensajeria_cambia_a_categoria_aislada(qtbot, conn):
    id_prof = _crear_profesional(conn, categoria="A", apellido="Pérez")
    _hacer_visible_aislada(conn, id_prof)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    assert pantalla.tabla.rowCount() == 1
    assert pantalla.tabla.item(0, 2).text() == "Con aisladas para enviar mensaje"


def test_centro_mensajeria_aislada_sin_reservas_vigentes_no_se_muestra(qtbot, conn):
    """DC-02 §2.2: se depura de la lista un A sin ninguna reserva del mes
    en curso en adelante."""
    _crear_profesional(conn, categoria="A", apellido="SinHoras")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    assert pantalla.tabla.rowCount() == 0


def test_centro_mensajeria_aislada_con_reserva_pasada_no_se_muestra(qtbot, conn):
    id_prof = _crear_profesional(conn, categoria="A", apellido="YaPaso")
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha="2020-01-05",
        HoraInicio=10, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    assert pantalla.tabla.rowCount() == 0


def test_centro_mensajeria_aislada_depende_de_la_fecha_real_no_del_periodo_operativo_atrasado(qtbot, conn, monkeypatch):
    """Pedido explícito de la clienta: "los profesionales de categoría A
    que no tengas reservas activas para el mes en curso o posteriores" se
    tienen que sacar de la lista — pero "mes en curso" tiene que ser el
    mes REAL del calendario, no el período operativo (que puede estar
    atrasado si todavía no se apretó "Avanzar de mes", mismo criterio que
    ya usa el cuadrito de cumpleaños del Panel de control, `fecha_real`).
    Antes de este fix, `_tiene_aisladas_vigentes` comparaba contra el
    primer día del período OPERATIVO (octubre, atrasado) en vez de la
    fecha real (2 de noviembre): una aislada del 15/10, ya pasada en la
    realidad, seguía contando como "vigente" y el profesional no se
    depuraba de la lista."""
    from app.negocio import dias as dias_modulo

    class _FechaFija(date):
        @classmethod
        def today(cls):
            return date(2026, 11, 2)

    monkeypatch.setattr(dias_modulo, "date", _FechaFija)
    conn.execute("UPDATE Configuracion SET PeriodoOperativoActual = '2026-10' WHERE IdConfiguracion = 1")
    conn.commit()

    id_prof = _crear_profesional(conn, categoria="A", apellido="Atrasado")
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha="2026-10-15",
        HoraInicio=10, HoraFin=11, Estado="Confirmada", AplicaRecargo=0,
    )
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    assert pantalla.tabla.rowCount() == 0


def test_centro_mensajeria_boton_grupal_llena_texto(qtbot, conn):
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    pantalla._mostrar_mensaje_grupal()
    assert "RECORDATORIOS VARIOS" in pantalla.texto_mensaje.toPlainText()


def test_centro_mensajeria_usa_periodo_actual_por_defecto(qtbot, conn):
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.campo_periodo.text() == periodo_actual(conn)


# ------------------------------------------------------------------ botón "Generar texto"

def test_generar_texto_amarillo_usa_el_mismo_mensaje_que_verde(qtbot, conn):
    """Corrección de la clienta: R dentro de tolerancia es amarillo desde
    el principio (sin marrón intermedio) y, por ahora, se trata igual
    que verde — mismo mensaje al generar texto, sin ninguna transición
    de color."""
    id_prof = _crear_profesional(conn, saldo=1)  # dentro de tolerancia -> amarillo
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "amarillo"

    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()

    assert "Se adjunta liquidación" in pantalla.texto_mensaje.toPlainText()
    assert _color(conn, id_prof) == "amarillo"


def test_generar_texto_naranja_usa_el_mismo_mensaje_que_verde(qtbot, conn):
    """Pedido explícito de la clienta: naranja pasa a compartir el mismo
    texto que verde/amarillo (antes `mensaje_situacion_1`, un texto
    distinto explicando la retención del saldo)."""
    id_prof = _crear_profesional(conn, saldo=200)  # > tolerancia (100), sin plan -> naranja
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "naranja"

    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()

    assert "Se adjunta liquidación" in pantalla.texto_mensaje.toPlainText()
    assert _color(conn, id_prof) == "naranja"


def test_generar_texto_rojo_usa_el_mismo_mensaje_que_verde(qtbot, conn):
    """Mismo pedido que naranja, para rojo (antes `mensaje_situacion_5`)."""
    id_prof = _crear_profesional(conn, saldo=200)  # > tolerancia, con plan -> rojo
    crear_plan_pago_historico(
        conn, id_profesional=id_prof, monto_refinanciado=200, cantidad_cuotas=2, mes_ano_inicio=periodo_actual(conn),
    )
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "rojo"

    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()

    assert "Se adjunta liquidación" in pantalla.texto_mensaje.toPlainText()
    assert _color(conn, id_prof) == "rojo"


def test_generar_texto_violeta_usa_el_mensaje_de_plazo_extendido(qtbot, conn):
    """Caso testigo R26 Amato: violeta ya no comparte el mensaje de
    envío de liquidación (no tiene sentido mientras se está RETENIENDO
    la liquidación) — usa `mensaje_plazo_extendido`, con su propio texto
    final acordado con la clienta."""
    id_prof = _crear_profesional(conn, saldo=200)  # > tolerancia
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, PlazoPagoExtendido="2099-01-01")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "violeta"

    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()

    texto = pantalla.texto_mensaje.toPlainText()
    assert "plazo extendido acordado" in texto
    assert "Se adjunta liquidación" not in texto
    assert _color(conn, id_prof) == "violeta"


def test_refrescar_reusa_el_boton_sin_duplicar_la_conexion(qtbot, conn):
    """Bug real: reemplazar el cellWidget de una fila que ya tenía uno
    (ej. al cambiar de filtro) podía dejar el botón viejo pintado por
    encima del nuevo hasta el próximo refresco de la tabla — se resuelve
    reusando el widget en vez de destruirlo y crear uno nuevo en su
    lugar. Acá se confirma que reusarlo no deja la conexión vieja
    sonando en paralelo (dispararía el mensaje del profesional
    equivocado, o dos veces, al hacer clic)."""
    id_uno = _crear_profesional(conn, apellido="Uno", saldo=1, codigo="R1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    fila_uno = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_uno))
    boton = pantalla.tabla.cellWidget(fila_uno, 6)

    id_dos = _crear_profesional(conn, apellido="Dos", saldo=1, codigo="R2")
    pantalla.actualizar()
    assert pantalla.tabla.cellWidget(fila_uno, 6) is boton  # se reusa, no se recrea

    llamadas = []
    pantalla._generar_y_mostrar = lambda p: llamadas.append(p["IdProfesional"])
    fila_dos = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_dos))
    pantalla.tabla.cellWidget(fila_dos, 6).click()

    assert llamadas == [id_dos]  # una sola vez, y por el profesional que hoy ocupa esa fila


def test_generar_texto_aislada_pasa_a_azul(qtbot, conn):
    id_prof = _crear_profesional(conn, categoria="A", apellido="Aislada")
    _hacer_visible_aislada(conn, id_prof)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")

    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()

    assert "DETALLE RESERVA" in pantalla.texto_mensaje.toPlainText()
    assert _color(conn, id_prof) == "azul"


def test_generar_texto_bordo_pasa_a_gris(qtbot, conn):
    id_prof = _crear_profesional(conn, saldo=0)
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2026-01-01", VigenciaFin=None,
    )
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_prof, periodo=periodo, enviada=True)
    anio, mes = (int(p) for p in periodo.split("-"))
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = ? WHERE IdConfiguracion = 1",
        (ultimo_dia_mes(anio, mes).isoformat(),),
    )
    conn.commit()
    assert _color(conn, id_prof) == "bordo"

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()

    assert "MENSAJE AUTOMATICO" in pantalla.texto_mensaje.toPlainText()
    assert "ESTADO DE CUENTA ACTUAL" in pantalla.texto_mensaje.toPlainText()
    assert _color(conn, id_prof) == "gris"


def test_generar_texto_reenvio_desde_gris_que_fue_bordo_repite_el_mensaje_de_recordatorio(qtbot, conn):
    """Pedido explícito de la clienta: un reenvío manual (clic en
    "Generar texto" sobre un gris que ya pasó por bordó este período)
    tiene que seguir generando el mensaje de recordatorio de fin de mes
    (con los saldos vigentes al momento del reenvío), no el mensaje de
    envío de liquidación que usa el resto de los grises."""
    id_prof = _crear_profesional(conn, saldo=0)
    id_consultorio = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2026-01-01", VigenciaFin=None,
    )
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_prof, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_prof, periodo=periodo, enviada=True)
    anio, mes = (int(p) for p in periodo.split("-"))
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = ? WHERE IdConfiguracion = 1",
        (ultimo_dia_mes(anio, mes).isoformat(),),
    )
    conn.commit()

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()
    assert _color(conn, id_prof) == "gris"

    # Saldo cambia entre el primer y el segundo "Generar texto" — el
    # reenvío tiene que reflejar el saldo vigente, no el de la primera vez.
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, SaldoCuentaAnterior=-500)

    pantalla.actualizar()
    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()

    assert "MENSAJE AUTOMATICO" in pantalla.texto_mensaje.toPlainText()
    assert "ESTADO DE CUENTA ACTUAL" in pantalla.texto_mensaje.toPlainText()
    assert "500" in pantalla.texto_mensaje.toPlainText()
    assert _color(conn, id_prof) == "gris"


def test_generar_texto_copia_al_portapapeles(qtbot, conn, monkeypatch):
    _crear_profesional(conn, saldo=0)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    copiado = []
    monkeypatch.setattr(
        "app.gui.pantallas.mensajeria.QGuiApplication.clipboard",
        staticmethod(lambda: type("_C", (), {"setText": lambda self, t: copiado.append(t)})()),
    )
    pantalla.tabla.cellWidget(0, 6).click()
    assert copiado and copiado[0] == pantalla.texto_mensaje.toPlainText()


# --------------------------------------------------------------------- check "Enviada"

def test_check_enviada_deshabilitado_para_marron_categoria_x(qtbot, conn):
    """Categoría X nunca tiene liquidación que marcar como enviada, sin
    importar el color — a diferencia del marrón NUEVO de R (mismo nombre
    de color, significado distinto: plazo extendido resuelto, pendiente
    de envío), que SÍ habilita el check (ver test siguiente)."""
    _crear_profesional(conn, categoria="X", saldo=5000)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    item = pantalla.tabla.item(0, 5)
    assert not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable)


def test_check_enviada_habilitado_para_marron_r(qtbot, conn):
    """Caso testigo R26 Amato: una vez en marrón (plazo vencido/saldo
    regularizado, sin enviar), el check de "Enviada" tiene que seguir
    disponible como para cualquier otro color pendiente de envío. Marrón
    solo aparece si el profesional CALCULÓ violeta en algún refresco
    anterior de este período — hace falta un primer refresco con el
    plazo todavía vigente antes de hacerlo vencer."""
    id_prof = _crear_profesional(conn, saldo=200)  # > tolerancia (100)
    periodo = periodo_actual(conn)
    anio, mes = (int(p) for p in periodo.split("-"))
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, PlazoPagoExtendido=date(anio, mes, 1).isoformat(),
    )
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = ? WHERE IdConfiguracion = 1",
        (date(anio, mes, 1).isoformat(),),
    )
    conn.commit()
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "violeta"

    conn.execute(
        "UPDATE Configuracion SET FechaFicticia = ? WHERE IdConfiguracion = 1", (date(anio, mes, 5).isoformat(),),
    )
    conn.commit()
    pantalla.actualizar()
    assert _color(conn, id_prof) == "marron"

    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    item = pantalla.tabla.item(fila, 5)
    assert item.flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert item.checkState() == Qt.CheckState.Unchecked


def test_check_enviada_deshabilitado_para_aislada(qtbot, conn):
    id_prof = _crear_profesional(conn, categoria="A", apellido="Pérez")
    _hacer_visible_aislada(conn, id_prof)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")

    item = pantalla.tabla.item(0, 5)
    assert not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable)


def test_check_enviada_habilitado_para_verde_sin_liquidacion_emitida(qtbot, conn):
    """A diferencia del modelo anterior, el check ya está disponible para
    verde/naranja/rojo/marrón/gris aunque todavía no se haya emitido
    ninguna liquidación — es el propio check el que la genera (DC-02 §2.3).
    Violeta es la excepción: nunca tiene check (ver `test_check_enviada_
    deshabilitado_para_violeta` más abajo)."""
    _crear_profesional(conn, saldo=0)  # verde
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    item = pantalla.tabla.item(0, 5)
    assert item.flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert item.checkState() == Qt.CheckState.Unchecked


def test_marcar_enviada_emite_liquidacion_genera_pdf_y_baja_a_gris(qtbot, conn):
    id_prof = _crear_profesional(conn, saldo=0, codigo="R1")  # verde
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    pantalla.tabla.item(0, 5).setCheckState(Qt.CheckState.Checked)

    liquidaciones = obtener_repositorio(conn, "LiquidacionEmitida").listar()
    assert len(liquidaciones) == 1
    assert liquidaciones[0]["EstadoEnvio"] == "Enviada"
    assert liquidaciones[0]["NombreArchivo"]
    assert "MENSAJE AUTOMATICO" in pantalla.texto_mensaje.toPlainText()

    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "gris"
    assert pantalla.tabla.item(0, 5).checkState() == Qt.CheckState.Checked


def test_marcar_enviada_amarillo_usa_el_mismo_mensaje_que_verde(qtbot, conn):
    """Corrección de la clienta: ya no hay un mensaje propio (la vieja
    Situación 2) para amarillo al marcar "Enviada" — usa el mismo
    mensaje que acompaña el PDF de liquidación, igual que verde."""
    id_prof = _crear_profesional(conn, saldo=1, codigo="R1")  # dentro de tolerancia -> amarillo

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "amarillo"

    pantalla.tabla.item(0, 5).setCheckState(Qt.CheckState.Checked)
    assert "Se adjunta liquidación" in pantalla.texto_mensaje.toPlainText()


def test_check_enviada_deshabilitado_para_violeta(qtbot, conn):
    """Pedido explícito de la clienta: violeta nunca puede marcarse
    Enviada — el envío se habilita solo al pasar a marrón (paga o vence
    el plazo). Reemplaza el comportamiento viejo de `test_marcar_
    enviada_violeta_borra_plazo_extendido` (marcar Enviada en violeta
    borraba el plazo y enviaba igual) — ya no es el comportamiento
    buscado."""
    id_prof = _crear_profesional(conn, saldo=10000, codigo="R1")
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, PlazoPagoExtendido="2099-01-01", MotivoPlazoExtra="Prometido",
    )
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "violeta"

    item = pantalla.tabla.item(0, 5)
    assert not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable)


def test_marcar_enviada_violeta_queda_bloqueado_aunque_se_fuerce_el_check(qtbot, conn, monkeypatch):
    """Red de protección: `_item_enviada` ya saca el check de la vista
    para violeta, pero `setCheckState` en el modelo dispara `itemChanged`
    sin importar los flags del ítem — el bloqueo real tiene que estar en
    `_marcar_como_enviada`, no solo en la vista."""
    id_prof = _crear_profesional(conn, saldo=10000, codigo="R1")
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, PlazoPagoExtendido="2099-01-01", MotivoPlazoExtra="Prometido",
    )
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: avisos.append(a)))
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "violeta"

    pantalla.tabla.item(0, 5).setCheckState(Qt.CheckState.Checked)

    assert avisos  # se avisó el bloqueo en vez de aplicarlo en silencio
    profesional = obtener_repositorio(conn, "Profesional").obtener(id_prof)
    assert profesional["PlazoPagoExtendido"] == "2099-01-01"  # no se tocó
    liquidaciones = obtener_repositorio(conn, "LiquidacionEmitida").listar(
        IdProfesional=id_prof, Periodo=periodo_actual(conn),
    )
    assert all(liq["EstadoEnvio"] != "Enviada" for liq in liquidaciones)


def test_marcar_enviada_es_reversible(qtbot, conn):
    id_profesional = _crear_profesional(conn, saldo=0, codigo="R1")
    periodo = periodo_actual(conn)
    id_liquidacion = obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=id_profesional, Periodo=periodo, EstadoEnvio="Enviada",
    )

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.item(0, 5).checkState() == Qt.CheckState.Checked

    pantalla.tabla.item(0, 5).setCheckState(Qt.CheckState.Unchecked)

    liquidacion = obtener_repositorio(conn, "LiquidacionEmitida").obtener(id_liquidacion)
    assert liquidacion["EstadoEnvio"] == "No enviada"


def test_marcar_enviada_sin_carpeta_base_avisa_y_no_rompe(qtbot, conn):
    conn.execute("UPDATE Configuracion SET CarpetaBaseArchivos = NULL WHERE IdConfiguracion = 1")
    conn.commit()
    _crear_profesional(conn, saldo=0, codigo="R1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    pantalla.tabla.item(0, 5).setCheckState(Qt.CheckState.Checked)  # no debe lanzar

    assert obtener_repositorio(conn, "LiquidacionEmitida").listar() == []


# ------------------------------------------------------------------------ filtros

def test_filtro_todos_es_el_default(qtbot, conn):
    """Corrección de la clienta: "Todos" pasa a ser el filtro por
    defecto al entrar (reemplaza a "Pendientes de envío")."""
    _crear_profesional(conn, apellido="Gris", saldo=0, codigo="R1")
    obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=1, Periodo=periodo_actual(conn), EstadoEnvio="Enviada",
    )
    _crear_profesional(conn, apellido="Verde", saldo=0, codigo="R2")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)

    assert pantalla.combo_filtro.currentData() == "todos"
    assert pantalla.tabla.rowCount() == 2


def test_filtro_enviados(qtbot, conn):
    _crear_profesional(conn, apellido="Gris", saldo=0, codigo="R1")
    obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=1, Periodo=periodo_actual(conn), EstadoEnvio="Enviada",
    )
    _crear_profesional(conn, apellido="Verde", saldo=0, codigo="R2")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "enviados")
    assert pantalla.tabla.rowCount() == 1
    assert "Gris" in pantalla.tabla.item(0, 1).text()


def test_filtro_todos_incluye_regulares_y_aisladas(qtbot, conn):
    _crear_profesional(conn, categoria="R", apellido="Regular")
    id_aislada = _crear_profesional(conn, categoria="A", apellido="Aislada")
    _hacer_visible_aislada(conn, id_aislada)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 2


def test_filtro_solo_regulares(qtbot, conn):
    _crear_profesional(conn, categoria="R", apellido="Regular")
    id_aislada = _crear_profesional(conn, categoria="A", apellido="Aislada")
    _hacer_visible_aislada(conn, id_aislada)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "regulares")
    assert pantalla.tabla.rowCount() == 1
    assert "Regular" in pantalla.tabla.item(0, 1).text()


def test_filtro_solo_aisladas(qtbot, conn):
    _crear_profesional(conn, categoria="R", apellido="Regular")
    id_aislada = _crear_profesional(conn, categoria="A", apellido="Aislada")
    _hacer_visible_aislada(conn, id_aislada)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    assert pantalla.tabla.rowCount() == 1
    assert "Aislada" in pantalla.tabla.item(0, 1).text()


# ------------------------------------------------------------- selector de profesional

def test_selector_profesional_todos_por_defecto(qtbot, conn):
    _crear_profesional(conn, apellido="Uno", saldo=0, codigo="R1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.combo_profesional_filtro.currentText() == "Todos los profesionales"
    assert pantalla.combo_profesional_filtro.currentData() is None


def test_selector_profesional_acota_la_tabla_a_uno_puntual(qtbot, conn):
    id_uno = _crear_profesional(conn, apellido="Uno", saldo=0, codigo="R1")
    _crear_profesional(conn, apellido="Dos", saldo=0, codigo="R2")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 2

    indice = pantalla.combo_profesional_filtro.findData(id_uno)
    pantalla.combo_profesional_filtro.setCurrentIndex(indice)

    assert pantalla.tabla.rowCount() == 1
    assert "Uno" in pantalla.tabla.item(0, 1).text()


# ---------------------------------------------------------------------------- orden

def test_orden_por_color_y_dentro_de_cada_color_por_codigo(qtbot, conn):
    _crear_profesional(conn, apellido="RojoDos", saldo=10000, codigo="R2")
    id_rojo1 = _crear_profesional(conn, apellido="RojoUno", saldo=10000, codigo="R1")
    crear_plan_pago_historico(
        conn, id_profesional=id_rojo1, monto_refinanciado=10000, cantidad_cuotas=2,
        mes_ano_inicio=periodo_actual(conn),
    )
    id_rojo2 = obtener_repositorio(conn, "Profesional").listar(Apellido="RojoDos")[0]["IdProfesional"]
    crear_plan_pago_historico(
        conn, id_profesional=id_rojo2, monto_refinanciado=10000, cantidad_cuotas=2,
        mes_ano_inicio=periodo_actual(conn),
    )
    _crear_profesional(conn, apellido="Verde", saldo=0, codigo="R3")

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    nombres = [pantalla.tabla.item(i, 1).text() for i in range(pantalla.tabla.rowCount())]
    # verde va antes que rojo (DC-02 §2.1); entre los dos rojos, R1 antes que R2 (código
    # ascendente — corregido a pedido de la clienta, se había probado descendente).
    assert nombres.index("Verde") < nombres.index("RojoUno")
    assert nombres.index("RojoUno") < nombres.index("RojoDos")


def test_orden_marron_r_queda_arriba_de_bordo(qtbot, conn):
    """Pedido explícito de la clienta, caso testigo R26 Amato: el marrón
    NUEVO de R (plazo resuelto, sin enviar) se ubica "arriba de todo en
    la lista" — incluso antes que bordó, a diferencia del marrón de
    categoría X (deuda de quien ya dejó el espacio), que sigue yendo
    justo antes de los grises sin ningún cambio."""
    id_marron = _crear_profesional(conn, apellido="Marron", saldo=200, codigo="R1")  # > tolerancia (100)
    periodo = periodo_actual(conn)
    anio, mes = (int(p) for p in periodo.split("-"))
    obtener_repositorio(conn, "Profesional").actualizar(
        id_marron, PlazoPagoExtendido=date(anio, mes, 1).isoformat(),
    )
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = ? WHERE IdConfiguracion = 1",
        (date(anio, mes, 1).isoformat(),),
    )
    conn.commit()
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_marron) == "violeta"

    conn.execute(
        "UPDATE Configuracion SET FechaFicticia = ? WHERE IdConfiguracion = 1", (date(anio, mes, 5).isoformat(),),
    )
    conn.commit()
    _crear_profesional(conn, apellido="Bordo", saldo=0, codigo="R2")
    id_consultorio_bordo = _crear_consultorio(conn)
    obtener_repositorio(conn, "ReservaRegular").crear(
        IdProfesional=obtener_repositorio(conn, "Profesional").listar(Apellido="Bordo")[0]["IdProfesional"],
        IdConsultorio=id_consultorio_bordo, DiaSemana="Lunes",
        HoraInicio=10, HoraFin=12, VigenciaInicio="2020-01-01", VigenciaFin=None,
    )
    id_bordo = obtener_repositorio(conn, "Profesional").listar(Apellido="Bordo")[0]["IdProfesional"]
    emitir_liquidacion(conn, id_profesional=id_bordo, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_bordo, periodo=periodo, enviada=True)
    conn.execute(
        "UPDATE Configuracion SET FechaFicticia = ? WHERE IdConfiguracion = 1",
        (ultimo_dia_mes(anio, mes).isoformat(),),
    )
    conn.commit()
    assert _color(conn, id_marron) == "marron"
    assert _color(conn, id_bordo) == "bordo"

    pantalla.actualizar()
    nombres = [pantalla.tabla.item(i, 1).text() for i in range(pantalla.tabla.rowCount())]
    assert nombres.index("Marron") < nombres.index("Bordo")


def test_generar_texto_marron_r_usa_el_mismo_mensaje_que_verde(qtbot, conn):
    id_prof = _crear_profesional(conn, saldo=200, codigo="R1")  # > tolerancia (100)
    periodo = periodo_actual(conn)
    anio, mes = (int(p) for p in periodo.split("-"))
    obtener_repositorio(conn, "Profesional").actualizar(
        id_prof, PlazoPagoExtendido=date(anio, mes, 1).isoformat(),
    )
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = ? WHERE IdConfiguracion = 1",
        (date(anio, mes, 1).isoformat(),),
    )
    conn.commit()
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "violeta"

    conn.execute(
        "UPDATE Configuracion SET FechaFicticia = ? WHERE IdConfiguracion = 1", (date(anio, mes, 5).isoformat(),),
    )
    conn.commit()
    pantalla.actualizar()
    assert _color(conn, id_prof) == "marron"

    fila = pantalla._profesionales.index(next(p for p in pantalla._profesionales if p["IdProfesional"] == id_prof))
    pantalla.tabla.cellWidget(fila, 6).click()

    assert "Se adjunta liquidación" in pantalla.texto_mensaje.toPlainText()
    assert _color(conn, id_prof) == "marron"  # generar texto no dispara ninguna transición propia


def test_orden_codigo_natural_ascendente_r2_antes_de_r10(qtbot, conn):
    _crear_profesional(conn, apellido="Diez", saldo=0, codigo="R10")
    _crear_profesional(conn, apellido="Dos", saldo=0, codigo="R2")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    nombres = [pantalla.tabla.item(i, 1).text() for i in range(pantalla.tabla.rowCount())]
    assert nombres.index("Dos") < nombres.index("Diez")


def test_columna_profesional_incluye_el_tratamiento(qtbot, conn):
    id_prof = _crear_profesional(conn, apellido="Lo Veci", saldo=0)
    obtener_repositorio(conn, "Profesional").actualizar(id_prof, NombrePila="Virginia", Tratamiento="Lic.")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.item(0, 1).text() == "Lic. Virginia Lo Veci"


def test_columna_codigo_va_primero(qtbot, conn):
    _crear_profesional(conn, apellido="Lo Veci", saldo=0, codigo="R1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.tabla.horizontalHeaderItem(0).text() == "Código"
    assert pantalla.tabla.horizontalHeaderItem(1).text() == "Profesional"
    assert pantalla.tabla.item(0, 0).text() == "R1"


def test_click_en_titulo_ordena_por_esa_columna(qtbot, conn):
    _crear_profesional(conn, apellido="Bajo", saldo=100, codigo="R9")
    _crear_profesional(conn, apellido="Alto", saldo=9000, codigo="R1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    pantalla.tabla.sortByColumn(3, Qt.SortOrder.AscendingOrder)  # Saldo anterior
    saldos = [pantalla.tabla.item(i, 3).text() for i in range(pantalla.tabla.rowCount())]
    assert saldos == ["$ 100,00", "$ 9.000,00"]  # numérico, no alfabético ("100" < "9000")


def test_click_en_titulo_codigo_usa_orden_natural(qtbot, conn):
    _crear_profesional(conn, apellido="Diez", saldo=0, codigo="R10")
    _crear_profesional(conn, apellido="Dos", saldo=0, codigo="R2")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    pantalla.tabla.sortByColumn(0, Qt.SortOrder.AscendingOrder)  # Código
    codigos = [pantalla.tabla.item(i, 0).text() for i in range(pantalla.tabla.rowCount())]
    assert codigos == ["R2", "R10"]  # natural, no alfabético puro ("R10" < "R2" como texto)


def test_actualizar_despues_de_ordenar_vuelve_al_orden_por_color(qtbot, conn):
    _crear_profesional(conn, apellido="Bajo", saldo=100, codigo="R9")
    _crear_profesional(conn, apellido="Alto", saldo=9000, codigo="R1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    orden_original = [pantalla.tabla.item(i, 1).text() for i in range(pantalla.tabla.rowCount())]

    pantalla.tabla.sortByColumn(3, Qt.SortOrder.AscendingOrder)
    pantalla.actualizar()

    assert [pantalla.tabla.item(i, 1).text() for i in range(pantalla.tabla.rowCount())] == orden_original


def test_tildar_enviada_despues_de_ordenar_afecta_al_profesional_correcto(qtbot, conn):
    """Bug potencial al agregar el orden por clic: `item.row()` ya no
    identifica de forma confiable al profesional si el usuario ordenó la
    tabla — el check tiene que guiarse por el IdProfesional guardado en
    el propio ítem, no por su posición visual."""
    _crear_profesional(conn, apellido="Bajo", saldo=1, codigo="R9")  # marrón
    id_alto = _crear_profesional(conn, apellido="Alto", saldo=0, codigo="R1")  # verde
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    pantalla.tabla.sortByColumn(1, Qt.SortOrder.AscendingOrder)  # Profesional: Alto antes que Bajo
    fila_alto = next(f for f in range(pantalla.tabla.rowCount()) if pantalla.tabla.item(f, 1).text() == "Alto")
    pantalla.tabla.item(fila_alto, 5).setCheckState(Qt.CheckState.Checked)

    assert _color(conn, id_alto) == "gris"


# ------------------------------------------------- combinar reservas aisladas (5.1)

def _crear_consultorio(conn, numero=1, valor=500):
    id_edificio = obtener_repositorio(conn, "Edificio").crear(Nombre="Ramos 1")
    id_unidad = obtener_repositorio(conn, "Unidad").crear(IdEdificio=id_edificio, Departamento='7mo "L"')
    return obtener_repositorio(conn, "Consultorio").crear(
        IdUnidad=id_unidad, NumeroConsultorio=numero, ValorHoraAisladaActual=valor,
    )


def test_checks_combinar_aparecen_desmarcados_por_defecto(qtbot, conn):
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    assert pantalla.check_combinar_misma_unidad.isChecked() is False
    assert pantalla.check_combinar_distintas_unidades.isChecked() is False


def test_no_expone_checks_de_incluir(qtbot, conn):
    """"Incluir consultorio/unidad/edificio" son controles de las
    pantallas de oferta/búsqueda (Disponibilidad, Lista de espera), no
    de este formulario — confirmado por el usuario."""
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    assert not hasattr(pantalla, "check_incluir_consultorio")
    assert not hasattr(pantalla, "check_incluir_unidad")
    assert not hasattr(pantalla, "check_incluir_edificio")


def test_mensaje_aislada_siempre_incluye_consultorio_y_unidad(qtbot, conn):
    id_consultorio = _crear_consultorio(conn, numero=7)
    id_prof = _crear_profesional(conn, categoria="A", apellido="Aislada")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-05' WHERE IdConfiguracion = 1"
    )
    conn.commit()

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    pantalla.tabla.cellWidget(0, 6).click()

    assert "consul 7" in pantalla.texto_mensaje.toPlainText()
    assert '7mo "L"' in pantalla.texto_mensaje.toPlainText()


def test_mensaje_aislada_por_defecto_no_combina(qtbot, conn):
    id_consultorio = _crear_consultorio(conn)
    id_prof = _crear_profesional(conn, categoria="A", apellido="Aislada")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha="2026-08-05", HoraInicio=14, HoraFin=16,
        Estado="Confirmada", AplicaRecargo=0,
    )
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-05' WHERE IdConfiguracion = 1"
    )
    conn.commit()

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    pantalla.tabla.cellWidget(0, 6).click()

    assert "y de" not in pantalla.texto_mensaje.toPlainText()


def test_tildar_combinar_misma_unidad_actualiza_el_mensaje(qtbot, conn):
    id_consultorio = _crear_consultorio(conn)
    id_prof = _crear_profesional(conn, categoria="A", apellido="Aislada")
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha="2026-08-05", HoraInicio=10, HoraFin=12,
        Estado="Confirmada", AplicaRecargo=0,
    )
    obtener_repositorio(conn, "ReservaAislada").crear(
        IdProfesional=id_prof, IdConsultorio=id_consultorio, Fecha="2026-08-05", HoraInicio=14, HoraFin=16,
        Estado="Confirmada", AplicaRecargo=0,
    )
    conn.execute(
        "UPDATE Configuracion SET ModoFechaFicticia = 1, FechaFicticia = '2026-08-05' WHERE IdConfiguracion = 1"
    )
    conn.commit()

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    pantalla.check_combinar_misma_unidad.setChecked(True)
    pantalla.tabla.cellWidget(0, 6).click()

    assert "y de 14 a 16hs" in pantalla.texto_mensaje.toPlainText()



def test_etiqueta_filtro_dice_filtro_de_visualizacion(qtbot, conn):
    """Punto 91 (SistemaDF v0.11.2026.10)."""
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    etiquetas = [w.text() for w in pantalla.findChildren(QLabel)]
    assert "Filtro de visualización" in etiquetas
    assert "Filtro" not in etiquetas


def test_reiniciar_vuelve_el_filtro_y_periodo_a_su_default(qtbot, conn):
    """Punto 1.4: al volver a entrar (o F3) se resetean los filtros
    propios de esta solapa."""
    id_prof = _crear_profesional(conn, saldo=0, codigo="R1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "aisladas")
    pantalla.combo_profesional_filtro.setCurrentIndex(
        pantalla.combo_profesional_filtro.findData(id_prof)
    )
    pantalla.campo_periodo.setText("2020-01")
    pantalla.check_combinar_misma_unidad.setChecked(True)

    pantalla.reiniciar()

    assert pantalla.combo_filtro.currentData() == "todos"
    assert pantalla.combo_profesional_filtro.currentIndex() == 0
    assert pantalla.campo_periodo.text() != "2020-01"
    assert pantalla.check_combinar_misma_unidad.isChecked() is False


def test_marcar_enviada_vuelve_el_scroll_al_principio(qtbot, conn):
    """Punto 90: el refresco al marcar "Enviada" tiene que dejar la
    parte de arriba de la tabla a la vista."""
    for codigo in ("R1", "R2"):
        _crear_profesional(conn, codigo=codigo, apellido=f"Prof{codigo}")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    pantalla.tabla.verticalScrollBar().setValue(pantalla.tabla.verticalScrollBar().maximum())

    item = pantalla.tabla.item(0, 5)
    if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
        item.setCheckState(Qt.CheckState.Checked)

    assert pantalla.tabla.verticalScrollBar().value() == 0


# --------------------------------------------- categoría X con deuda (marrón/gris)

def test_categoria_x_sin_deuda_no_aparece(qtbot, conn):
    _crear_profesional(conn, categoria="X", apellido="SinDeuda", saldo=0)
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 0


def test_categoria_x_con_deuda_aparece_marron(qtbot, conn):
    _crear_profesional(conn, categoria="X", apellido="ConDeuda", saldo=5000, codigo="X1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert pantalla.tabla.rowCount() == 1
    assert "dejó el espacio" in pantalla.tabla.item(0, 2).text().lower()


def test_generar_texto_marron_x_copia_mensaje_y_pasa_a_gris(qtbot, conn):
    id_prof = _crear_profesional(conn, categoria="X", apellido="ConDeuda", saldo=5000, codigo="X1")
    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")
    assert _color(conn, id_prof) == "marron"

    pantalla.tabla.cellWidget(0, 6).click()

    assert "MENSAJE AUTOMATICO" in pantalla.texto_mensaje.toPlainText()
    assert "pendiente de cancelación" in pantalla.texto_mensaje.toPlainText()
    assert _color(conn, id_prof) == "gris"


def test_categoria_x_gris_queda_al_final_del_grupo_gris(qtbot, conn):
    """Pedido de la clienta: primero los grises de siempre (R/A), al
    final los grises de categoría X, ordenados por código."""
    id_x = _crear_profesional(conn, categoria="X", apellido="ConDeuda", saldo=5000, codigo="X1")
    marcar_recordatorio_deuda_x_generado(conn, id_x, fecha_actual(conn))

    id_r = _crear_profesional(conn, categoria="R", apellido="Gris", saldo=0, codigo="R9")
    obtener_repositorio(conn, "LiquidacionEmitida").crear(
        IdProfesional=id_r, Periodo=periodo_actual(conn), EstadoEnvio="Enviada",
    )

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)
    _set_filtro(pantalla, "todos")

    assert _color(conn, id_r) == "gris"
    assert _color(conn, id_x) == "gris"
    assert pantalla.tabla.rowCount() == 2
    assert "Gris" in pantalla.tabla.item(0, 1).text()  # gris de R primero
    assert "ConDeuda" in pantalla.tabla.item(1, 1).text()  # gris de X al final


def test_combo_profesional_filtro_se_actualiza_al_volver_a_la_solapa(qtbot, conn):
    """Bug real reportado por la clienta: un profesional recién creado
    no aparecía acá hasta reiniciar TODO el sistema — el combo se
    poblaba una sola vez, al construirse la pantalla."""
    from PySide6.QtGui import QShowEvent

    pantalla = _PanelCentroMensajeria(conn)
    qtbot.addWidget(pantalla)

    id_nuevo = _crear_profesional(conn, apellido="Nuevo")
    pantalla.showEvent(QShowEvent())

    assert pantalla.combo_profesional_filtro.findData(id_nuevo) >= 0
