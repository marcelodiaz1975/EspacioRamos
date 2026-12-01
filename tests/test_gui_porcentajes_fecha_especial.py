import pytest
from PySide6.QtWidgets import QMessageBox

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.pantallas.porcentajes_fecha_especial import _PanelPorcentajesTipoFechaEspecial
from app.negocio.dias import periodo_actual
from app.negocio.feriados import porcentajes_tipo_fecha_especial
from app.negocio.liquidaciones import emitir_liquidacion, marcar_estado_envio
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


@pytest.fixture(autouse=True)
def _sin_dialogos_modales(monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))


def test_muestra_un_campo_por_cada_tipo_de_la_lista_con_su_porcentaje_guardado(qtbot, conn):
    pantalla = _PanelPorcentajesTipoFechaEspecial(conn)
    qtbot.addWidget(pantalla)
    assert set(pantalla._spines.keys()) == {
        "Feriado nacional", "Día no laborable", "Paro general", "Paro de transporte",
        "Asueto extraordinario", "Puente turístico",
    }
    assert pantalla._spines["Feriado nacional"].value() == 100.0
    assert pantalla._spines["Día no laborable"].value() == 100.0
    assert pantalla._spines["Puente turístico"].value() == 0.0


def test_guardar_persiste_los_porcentajes_nuevos(qtbot, conn):
    pantalla = _PanelPorcentajesTipoFechaEspecial(conn)
    qtbot.addWidget(pantalla)
    pantalla._spines["Puente turístico"].setValue(75)

    pantalla._guardar()

    assert porcentajes_tipo_fecha_especial(conn)["Puente turístico"] == 75.0


def test_un_tipo_nuevo_en_listas_editables_aparece_al_reiniciar(qtbot, conn):
    """Pedido explícito de la clienta: cualquier Tipo que se agregue a la
    lista editable "TipoFechaEspecial" aparece acá solo, sin tocar
    código."""
    pantalla = _PanelPorcentajesTipoFechaEspecial(conn)
    qtbot.addWidget(pantalla)
    obtener_repositorio(conn, "ListasEditables").crear(TipoLista="TipoFechaEspecial", Valor="Corte de luz", Orden=99)
    conn.commit()

    pantalla.reiniciar()

    assert "Corte de luz" in pantalla._spines
    assert pantalla._spines["Corte de luz"].value() == 0.0


def test_guardar_sin_cambios_no_regenera_liquidaciones(qtbot, conn):
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = _PanelPorcentajesTipoFechaEspecial(conn)
    qtbot.addWidget(pantalla)
    pantalla._guardar()

    ultima = max(
        obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo),
        key=lambda f: f["IdLiquidacion"],
    )
    assert ultima["EstadoEnvio"] == "Enviada"  # no se regeneró nada


def test_guardar_con_cambios_regenera_liquidaciones_ya_emitidas(qtbot, conn):
    id_profesional = obtener_repositorio(conn, "Profesional").crear(CategoriaProfesional="R", Apellido="Gómez")
    # Una reserva real (saldo_anterior/monto_generado > 0) — sin esto la
    # liquidación da $0 antes y después de guardar el % nuevo, y
    # `emitir_liquidacion` ya no persiste una regeneración que no cambia
    # nada ("que las liquidaciones que dan cero no se generen").
    obtener_repositorio(conn, "Profesional").actualizar(id_profesional, SaldoCuentaAnterior=5000)
    periodo = periodo_actual(conn)
    emitir_liquidacion(conn, id_profesional=id_profesional, periodo=periodo)
    marcar_estado_envio(conn, id_profesional=id_profesional, periodo=periodo, enviada=True)
    conn.commit()

    pantalla = _PanelPorcentajesTipoFechaEspecial(conn)
    qtbot.addWidget(pantalla)
    pantalla._spines["Puente turístico"].setValue(50)
    pantalla._guardar()

    ultima = max(
        obtener_repositorio(conn, "LiquidacionEmitida").listar(IdProfesional=id_profesional, Periodo=periodo),
        key=lambda f: f["IdLiquidacion"],
    )
    assert ultima["EstadoEnvio"] == "Regenerada no enviada"
