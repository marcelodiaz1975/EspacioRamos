import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.secciones_activas import (
    asegurar_secciones_activas,
    asegurar_solapas_activas,
    establecer_seccion_activa,
    establecer_solapa_activa,
    estado_solapas,
    secciones_inactivas,
    solapas_inactivas,
)


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def test_asegurar_secciones_activas_no_marca_ninguna_inactiva(conn):
    asegurar_secciones_activas(conn, [("Backup y avance de mes", "Parámetros del sistema")])
    assert secciones_inactivas(conn) == set()


def test_asegurar_secciones_activas_es_idempotente(conn):
    secciones = [("Backup y avance de mes", "Parámetros del sistema")]
    asegurar_secciones_activas(conn, secciones)
    establecer_seccion_activa(conn, "Backup y avance de mes", "Parámetros del sistema", False)

    asegurar_secciones_activas(conn, secciones)  # no debe resetear el check ya tocado

    assert secciones_inactivas(conn) == {("Backup y avance de mes", "Parámetros del sistema")}


def test_establecer_seccion_activa_en_false_la_suma_a_inactivas(conn):
    asegurar_secciones_activas(conn, [("Backup y avance de mes", "Parámetros del sistema")])
    establecer_seccion_activa(conn, "Backup y avance de mes", "Parámetros del sistema", False)
    assert secciones_inactivas(conn) == {("Backup y avance de mes", "Parámetros del sistema")}

    establecer_seccion_activa(conn, "Backup y avance de mes", "Parámetros del sistema", True)
    assert secciones_inactivas(conn) == set()


def test_nombres_repetidos_en_distinta_categoria_se_activan_por_separado(conn):
    """Pedido explícito de la clienta, confirmado por la reestructuración
    de formularios: "Vista rápida y configuración" existe una vez por
    categoría — desactivar una no tiene que afectar a la otra."""
    secciones = [
        ("Vista rápida y configuración", "SISTEMA DF"),
        ("Vista rápida y configuración", "Módulo personal y familiar"),
    ]
    asegurar_secciones_activas(conn, secciones)

    establecer_seccion_activa(conn, "Vista rápida y configuración", "SISTEMA DF", False)

    assert secciones_inactivas(conn) == {("Vista rápida y configuración", "SISTEMA DF")}


# --------------------------------------------------------------------------------------------------- solapas


def test_asegurar_solapas_activas_no_marca_ninguna_inactiva(conn):
    asegurar_solapas_activas(conn, "Backup y avance de mes", "Parámetros del sistema", ["Uno", "Dos"])
    assert solapas_inactivas(conn, "Backup y avance de mes", "Parámetros del sistema") == set()


def test_asegurar_solapas_activas_es_idempotente(conn):
    asegurar_solapas_activas(conn, "Backup y avance de mes", "Parámetros del sistema", ["Uno", "Dos"])
    establecer_solapa_activa(conn, "Backup y avance de mes", "Parámetros del sistema", "Dos", False)

    asegurar_solapas_activas(conn, "Backup y avance de mes", "Parámetros del sistema", ["Uno", "Dos"])

    assert solapas_inactivas(conn, "Backup y avance de mes", "Parámetros del sistema") == {"Dos"}


def test_asegurar_solapas_activas_ignora_nombres_repetidos(conn):
    """`dict.fromkeys` deduplica sin perder el orden — dos solapas con
    el mismo nombre (no debería pasar, pero no tiene por qué romper) no
    generan un error de clave primaria duplicada."""
    asegurar_solapas_activas(conn, "Seccion", "Cat", ["Uno", "Uno", "Dos"])
    assert solapas_inactivas(conn, "Seccion", "Cat") == set()


def test_establecer_solapa_activa_en_false_la_suma_a_inactivas(conn):
    asegurar_solapas_activas(conn, "Backup y avance de mes", "Parámetros del sistema", ["Uno", "Dos"])
    establecer_solapa_activa(conn, "Backup y avance de mes", "Parámetros del sistema", "Dos", False)
    assert solapas_inactivas(conn, "Backup y avance de mes", "Parámetros del sistema") == {"Dos"}

    establecer_solapa_activa(conn, "Backup y avance de mes", "Parámetros del sistema", "Dos", True)
    assert solapas_inactivas(conn, "Backup y avance de mes", "Parámetros del sistema") == set()


def test_estado_solapas_devuelve_un_diccionario_nombre_a_activa(conn):
    asegurar_solapas_activas(conn, "Backup y avance de mes", "Parámetros del sistema", ["Uno", "Dos"])
    establecer_solapa_activa(conn, "Backup y avance de mes", "Parámetros del sistema", "Dos", False)

    assert estado_solapas(conn, "Backup y avance de mes", "Parámetros del sistema") == {
        "Uno": True, "Dos": False,
    }


def test_mismo_nombre_de_solapa_en_distinta_seccion_no_se_mezcla(conn):
    asegurar_solapas_activas(conn, "Seccion A", "Cat", ["Listado"])
    asegurar_solapas_activas(conn, "Seccion B", "Cat", ["Listado"])

    establecer_solapa_activa(conn, "Seccion A", "Cat", "Listado", False)

    assert solapas_inactivas(conn, "Seccion A", "Cat") == {"Listado"}
    assert solapas_inactivas(conn, "Seccion B", "Cat") == set()
