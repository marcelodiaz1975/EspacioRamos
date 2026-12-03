import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.feriados import (
    es_feriado_relevante,
    feriados_relevantes_periodo,
    guardar_porcentaje_tipo_fecha_especial,
    hay_fecha_especial_activa,
    porcentaje_efectivo_fecha_especial,
    porcentajes_tipo_fecha_especial,
)
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def test_feriados_relevantes_excluye_domingos_y_puentes(conn):
    """Un "Puente turístico" sin % configurado sigue sin descontar
    (0% por defecto, mismo comportamiento que antes de esta ronda) —
    ver `test_feriados_relevantes_incluye_tipo_con_porcentaje_configurado`
    para el caso en que SÍ se le configura un %."""
    repo = obtener_repositorio(conn, "FechasEspeciales")
    repo.crear(Fecha="2026-08-17", Descripcion="Feriado lunes", Tipo="Feriado nacional")  # lunes
    repo.crear(Fecha="2026-08-16", Descripcion="Feriado domingo", Tipo="Feriado nacional")  # domingo
    repo.crear(Fecha="2026-08-18", Descripcion="Puente", Tipo="Puente turístico")  # 0% por defecto

    relevantes = feriados_relevantes_periodo(conn, 2026, 8)
    fechas = {f["Fecha"] for f in relevantes}
    assert fechas == {"2026-08-17"}


def test_feriados_relevantes_incluye_tipo_con_porcentaje_configurado(conn):
    """Bug real reportado por la clienta: un "Puente turístico" no se
    descontaba en la liquidación porque el Tipo no estaba entre los dos
    hardcodeados (antes de esta ronda) — ahora, con un % > 0 configurado
    para ese Tipo (vía "Porcentajes de días especiales"), SÍ cuenta como
    relevante, igual que un feriado nacional."""
    guardar_porcentaje_tipo_fecha_especial(conn, "Puente turístico", 100.0)
    conn.commit()
    repo = obtener_repositorio(conn, "FechasEspeciales")
    repo.crear(Fecha="2026-12-07", Descripcion="Puente turístico", Tipo="Puente turístico")  # lunes

    relevantes = feriados_relevantes_periodo(conn, 2026, 12)
    fechas = {f["Fecha"] for f in relevantes}
    assert fechas == {"2026-12-07"}
    assert es_feriado_relevante(conn, "2026-12-07") is True


def test_porcentaje_override_pisa_el_porcentaje_del_tipo(conn):
    """Pedido explícito de la clienta: "un porcentaje raro a un día raro"
    — un % cargado directo en la fila de Fechas especiales pisa, para
    ESA fecha puntual, el % general configurado para su Tipo."""
    guardar_porcentaje_tipo_fecha_especial(conn, "Puente turístico", 100.0)
    conn.commit()
    fila = obtener_repositorio(conn, "FechasEspeciales").obtener(
        obtener_repositorio(conn, "FechasEspeciales").crear(
            Fecha="2026-12-07", Descripcion="Puente a medias", Tipo="Puente turístico", PorcentajeOverride=50.0,
        )
    )
    assert porcentaje_efectivo_fecha_especial(conn, fila) == 50.0


def test_porcentaje_sin_override_usa_el_del_tipo(conn):
    guardar_porcentaje_tipo_fecha_especial(conn, "Puente turístico", 100.0)
    conn.commit()
    fila = obtener_repositorio(conn, "FechasEspeciales").obtener(
        obtener_repositorio(conn, "FechasEspeciales").crear(
            Fecha="2026-12-07", Descripcion="Puente", Tipo="Puente turístico",
        )
    )
    assert porcentaje_efectivo_fecha_especial(conn, fila) == 100.0


def test_porcentajes_tipo_fecha_especial_incluye_todos_los_tipos_de_la_lista(conn):
    """0% para cualquier Tipo de la lista editable "TipoFechaEspecial"
    que todavía no tenga una fila guardada en `PorcentajeTipoFechaEspecial`
    — el seed (`sembrar_porcentajes_tipo_fecha_especial`) ya cubre los
    seis tipos default, así que acá se confirma que un tipo agregado
    DESPUÉS del seed también aparece (con 0%, sin romper)."""
    obtener_repositorio(conn, "ListasEditables").crear(TipoLista="TipoFechaEspecial", Valor="Corte de luz", Orden=99)
    conn.commit()
    porcentajes = porcentajes_tipo_fecha_especial(conn)
    assert porcentajes["Feriado nacional"] == 100.0
    assert porcentajes["Día no laborable"] == 100.0
    assert porcentajes["Puente turístico"] == 0.0
    assert porcentajes["Corte de luz"] == 0.0


def test_hay_fecha_especial_activa_no_depende_del_porcentaje(conn):
    """Bug real reportado por la clienta (caso R39 Camila Altese): un
    "Puente turístico" sin ningún % general configurado (0% por default)
    seguía avisando conflictos de agenda como si fuera un día laboral
    normal — `hay_fecha_especial_activa` (a diferencia de `es_feriado_
    relevante`, que exige % > 0) solo mira si hay una fecha especial
    ACTIVA, sin importar el %."""
    repo = obtener_repositorio(conn, "FechasEspeciales")
    id_fila = repo.crear(Fecha="2026-12-24", Descripcion="Puente", Tipo="Puente turístico", Activo=1)
    assert es_feriado_relevante(conn, "2026-12-24") is False  # 0% por default: sigue sin descontar
    assert hay_fecha_especial_activa(conn, "2026-12-24") is True  # pero sí cuenta como "no laborable"

    repo.actualizar(id_fila, Activo=0)
    assert hay_fecha_especial_activa(conn, "2026-12-24") is False  # inactiva: no cuenta más

    assert hay_fecha_especial_activa(conn, "2026-01-01") is False  # sin ninguna fila: tampoco
