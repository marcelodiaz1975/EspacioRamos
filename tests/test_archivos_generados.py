import shutil
from datetime import date
from pathlib import Path

import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.archivos_generados import (
    aplicar_cambio_codigo,
    carpeta_archivos_varios,
    carpeta_base,
    carpeta_comprobantes_pago,
    carpeta_documentacion_profesional,
    carpeta_espacio,
    carpeta_imagenes,
    carpeta_liquidaciones_simuladas,
    carpeta_modulo_personal,
    carpeta_profesional,
    carpeta_sonidos_evento,
    descargar_comprobantes_pago,
    destino_sin_colision,
    elegir_sonido_al_azar,
    eliminar_comprobantes_pago,
    eliminar_sonido_evento,
    limpiar_liquidaciones_antiguas,
    limpiar_liquidaciones_simuladas_antiguas,
    listar_comprobantes_pago,
    listar_sonidos_evento,
    migrar_estructura_espacio,
    nombre_carpeta_consultorio,
    nombre_carpeta_edificio,
    nombre_carpeta_espacio,
    nombre_carpeta_localidad,
    nombre_carpeta_profesional,
    nombre_carpeta_unidad,
    renombrar_carpeta_espacio,
    renombrar_carpeta_imagenes_consultorio,
    renombrar_carpeta_imagenes_edificio,
    renombrar_carpeta_imagenes_localidad,
    renombrar_carpeta_imagenes_unidad,
    renombrar_carpeta_profesional,
    resincronizar_carpetas_imagenes,
    ruta_comprobante_propia_it_expert,
    ruta_comprobante_tercero_it_expert,
    ruta_factura_emitida,
    ruta_factura_maestra,
    subir_comprobante_pago,
    subir_comprobante_propia_it_expert,
    subir_comprobante_tercero_it_expert,
    subir_factura_emitida,
    subir_factura_maestra,
    subir_sonido_evento,
    vaciar_carpeta,
)
from app.repositorio.registro import obtener_repositorio

# Ninguno de los fixtures/tests de este archivo configura `NombreEspacio`
# (ver "Rutas de los archivos" en CLAUDE.md) — así que, para cualquier
# función que viva bajo "{Espacio}", el nombre real de esa carpeta siempre
# cae al mismo fallback que usa el propio menú (`gui_main.construir_
# secciones`) cuando no está configurado: "Sistema DF".
_ESPACIO_DEFAULT = "Sistema DF"


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _configurar_carpeta_base(conn, ruta) -> None:
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(ruta))


def test_carpeta_base_none_sin_configurar(conn):
    assert carpeta_base(conn) is None


def test_carpeta_archivos_varios_falla_sin_carpeta_base(conn):
    with pytest.raises(ValueError):
        carpeta_archivos_varios(conn, "Propuesta")


def test_carpeta_archivos_varios_crea_subcarpeta(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_archivos_varios(conn, "Propuesta")
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Propuesta"
    assert carpeta.is_dir()


def test_carpeta_profesional_crea_subcarpeta(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_profesional(conn, "R1")
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R1"
    assert carpeta.is_dir()


def test_carpeta_profesional_sin_codigo_falla(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    with pytest.raises(ValueError):
        carpeta_profesional(conn, "")


def test_carpeta_profesional_incluye_el_nombre_cuando_existe_el_registro(conn, tmp_path):
    """Pedido explícito de la clienta: la carpeta pasa de nombrarse solo
    con el código a "{código} - {tratamiento} {nombre} {apellido}", igual
    al formato que ya muestran los selectores de profesional."""
    _configurar_carpeta_base(conn, tmp_path)
    obtener_repositorio(conn, "Profesional").crear(
        CategoriaProfesional="R", IdCodigo="R1", Tratamiento="Lic.", NombrePila="Virginia", Apellido="Lo Veci",
    )
    carpeta = carpeta_profesional(conn, "R1")
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R1 - Lic. Virginia Lo Veci"
    assert carpeta.is_dir()


def test_nombre_carpeta_profesional_sin_ningun_dato_de_nombre():
    assert nombre_carpeta_profesional("R1", None, None, None) == "R1"


def test_nombre_carpeta_profesional_solo_apellido():
    assert nombre_carpeta_profesional("R1", None, None, "Ramos") == "R1 - Ramos"


def test_nombre_carpeta_profesional_sanea_caracteres_invalidos():
    assert nombre_carpeta_profesional("R1", None, None, 'Pérez / López "Jr"') == "R1 - Pérez _ López _Jr_"


def test_vaciar_carpeta_borra_solo_archivos_sueltos(tmp_path):
    (tmp_path / "a.pdf").write_text("x")
    (tmp_path / "b.pdf").write_text("x")
    subcarpeta = tmp_path / "sub"
    subcarpeta.mkdir()

    borrados = vaciar_carpeta(tmp_path)

    assert borrados == 2
    assert not (tmp_path / "a.pdf").exists()
    assert subcarpeta.exists()


def test_vaciar_carpeta_inexistente_no_falla(tmp_path):
    assert vaciar_carpeta(tmp_path / "no-existe") == 0


def test_limpiar_liquidaciones_antiguas_borra_mas_de_un_anio(tmp_path):
    (tmp_path / "2025-01 - Liquidación Juan Perez.pdf").write_text("x")
    (tmp_path / "2026-08 - Liquidación Juan Perez.pdf").write_text("x")

    borrados = limpiar_liquidaciones_antiguas(tmp_path, date(2026, 8, 15))

    assert borrados == 1
    assert not (tmp_path / "2025-01 - Liquidación Juan Perez.pdf").exists()
    assert (tmp_path / "2026-08 - Liquidación Juan Perez.pdf").exists()


def test_carpeta_liquidaciones_simuladas_crea_subcarpeta_unica(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_liquidaciones_simuladas(conn)
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Liquidaciones simuladas"
    assert carpeta.is_dir()


def test_limpiar_liquidaciones_simuladas_antiguas_retiene_solo_3_meses(tmp_path):
    (tmp_path / "2026-05 - Liquidación simulada Juan Perez.pdf").write_text("x")
    (tmp_path / "2026-06 - Liquidación simulada Juan Perez.pdf").write_text("x")
    (tmp_path / "2026-09 - Liquidación simulada Juan Perez.pdf").write_text("x")

    borrados = limpiar_liquidaciones_simuladas_antiguas(tmp_path, date(2026, 9, 15))

    assert borrados == 1
    assert not (tmp_path / "2026-05 - Liquidación simulada Juan Perez.pdf").exists()
    assert (tmp_path / "2026-06 - Liquidación simulada Juan Perez.pdf").exists()
    assert (tmp_path / "2026-09 - Liquidación simulada Juan Perez.pdf").exists()


def test_limpiar_liquidaciones_simuladas_antiguas_carpeta_inexistente_no_rompe(tmp_path):
    assert limpiar_liquidaciones_simuladas_antiguas(tmp_path / "no existe", date(2026, 9, 15)) == 0


def test_renombrar_carpeta_profesional_conserva_archivos(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta_r1 = carpeta_profesional(conn, "R1")
    (carpeta_r1 / "2026-08 - Liquidación Juan Perez.pdf").write_text("x")

    renombrar_carpeta_profesional(conn, "R1", "X34")

    carpeta_x34 = tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "X34"
    assert carpeta_x34.is_dir()
    assert (carpeta_x34 / "2026-08 - Liquidación Juan Perez.pdf").exists()
    assert not carpeta_r1.exists()


def test_aplicar_cambio_codigo_registra_historial_y_renombra_carpeta(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    repo = obtener_repositorio(conn, "Profesional")
    id_prof = repo.crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    carpeta_r3 = carpeta_profesional(conn, "R3")
    (carpeta_r3 / "2026-08 - Liquidación Ramos.pdf").write_text("x")  # reciente: se conserva
    (carpeta_r3 / "2025-01 - Liquidación Ramos.pdf").write_text("x")  # +1 año: se limpia en el mismo proceso
    registro_anterior = repo.obtener(id_prof)

    repo.actualizar(id_prof, CategoriaProfesional="X", IdCodigo="X34")
    aplicar_cambio_codigo(
        conn, registro_anterior, {"CategoriaProfesional": "X", "IdCodigo": "X34"}, date(2026, 8, 15),
    )

    historial = conn.execute("SELECT * FROM HistorialCodigo WHERE IdProfesional = ?", (id_prof,)).fetchone()
    assert historial["CategoriaAnterior"] == "R"
    assert historial["CodigoAnterior"] == "R3"
    assert historial["CategoriaNueva"] == "X"
    assert historial["CodigoNuevo"] == "X34"

    # Apellido ("Ramos") no cambió en este caso — solo categoría/código —
    # así que la carpeta nueva conserva ese mismo nombre, con el código
    # nuevo (pedido general: "Profesionales/{código} - {tratamiento
    # nombre apellido}", ver `nombre_carpeta_profesional`).
    carpeta_nueva = tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "X34 - Ramos"
    assert (carpeta_nueva / "2026-08 - Liquidación Ramos.pdf").exists()
    assert not (carpeta_nueva / "2025-01 - Liquidación Ramos.pdf").exists()
    assert not (tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R3 - Ramos").exists()


def test_aplicar_cambio_codigo_sin_cambios_no_hace_nada(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    repo = obtener_repositorio(conn, "Profesional")
    id_prof = repo.crear(CategoriaProfesional="R", Apellido="Ramos", IdCodigo="R3")
    registro = repo.obtener(id_prof)

    aplicar_cambio_codigo(conn, registro, {"CategoriaProfesional": "R", "IdCodigo": "R3"}, date(2026, 8, 15))

    assert conn.execute("SELECT COUNT(*) FROM HistorialCodigo").fetchone()[0] == 0


def test_carpeta_documentacion_profesional_crea_subcarpeta(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_documentacion_profesional(conn, "R1")
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R1" / "Documentación"
    assert carpeta.is_dir()


def test_carpeta_imagenes_crea_subcarpeta_por_id(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_imagenes(conn, "Consultorio", 7)
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_7"
    assert carpeta.is_dir()


def _crear_localidad(conn, localidad="Ramos Mejia") -> int:
    id_localidad = conn.execute("INSERT INTO Localidad (Localidad) VALUES (?)", (localidad,)).lastrowid
    conn.commit()
    return id_localidad


def _crear_edificio(conn, edificio="Imperio", localidad="Ramos Mejia") -> int:
    id_localidad = _crear_localidad(conn, localidad) if localidad is not None else None
    id_edificio = conn.execute(
        "INSERT INTO Edificio (Nombre, IdLocalidad) VALUES (?, ?)", (edificio, id_localidad),
    ).lastrowid
    conn.commit()
    return id_edificio


def _crear_unidad(conn, edificio="Imperio", unidad="7mo L", localidad="Ramos Mejia") -> int:
    id_edificio = _crear_edificio(conn, edificio, localidad)
    id_unidad = conn.execute(
        "INSERT INTO Unidad (IdEdificio, Departamento) VALUES (?, ?)", (id_edificio, unidad),
    ).lastrowid
    conn.commit()
    return id_unidad


def _crear_consultorio(conn, edificio="Imperio", unidad="7mo L", numero=3, localidad="Ramos Mejia") -> int:
    id_unidad = _crear_unidad(conn, edificio, unidad, localidad)
    id_consultorio = conn.execute(
        "INSERT INTO Consultorio (IdUnidad, NumeroConsultorio) VALUES (?, ?)", (id_unidad, numero),
    ).lastrowid
    conn.commit()
    return id_consultorio


def test_nombre_carpeta_localidad_formato():
    assert nombre_carpeta_localidad("Ramos Mejia") == "Localidad_Ramos Mejia"


def test_nombre_carpeta_edificio_formato():
    assert nombre_carpeta_edificio("Ramos Mejia", "Imperio") == "Edificio_Ramos Mejia_Imperio"


def test_nombre_carpeta_unidad_formato():
    assert nombre_carpeta_unidad("Ramos Mejia", "Imperio", "7mo L") == "Unidad_Ramos Mejia_Imperio_7mo L"


def test_nombre_carpeta_consultorio_formato():
    """Pedido explícito de la clienta: "Consultorio_{Localidad}_
    {Edificio}_{Departamento}_C{Nro de consultorio}", ej.
    "Consultorio_Ramos Mejia_Imperio_7mo L_C3" — cambia el formato con
    guiones de la ronda anterior (sin Localidad) a este, con guion bajo
    y Localidad incluida, para que las cuatro carpetas descriptivas
    sigan el mismo patrón."""
    assert nombre_carpeta_consultorio("Ramos Mejia", "Imperio", "7mo L", 3) == "Consultorio_Ramos Mejia_Imperio_7mo L_C3"


def test_carpeta_imagenes_de_localidad_real_usa_nombre_descriptivo(conn, tmp_path):
    """Pedido explícito de la clienta: "la idea es que se replique el
    formato de ruta [de Consultorio] para otros elementos" —
    Localidad/Edificio/Unidad pasan de usar el ID interno a un nombre
    descriptivo, igual que ya tenía Consultorio."""
    _configurar_carpeta_base(conn, tmp_path)
    id_localidad = _crear_localidad(conn)
    carpeta = carpeta_imagenes(conn, "Localidad", id_localidad)
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Localidad_Ramos Mejia"
    assert carpeta.is_dir()


def test_carpeta_imagenes_de_edificio_real_usa_nombre_descriptivo(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    id_edificio = _crear_edificio(conn)
    carpeta = carpeta_imagenes(conn, "Edificio", id_edificio)
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Edificio_Ramos Mejia_Imperio"
    assert carpeta.is_dir()


def test_carpeta_imagenes_de_edificio_sin_localidad_usa_signo_de_pregunta(conn, tmp_path):
    """"Sin localidad" es una opción válida del catálogo de Edificios
    (`_opciones_localidad`) — sin Localidad de dónde sacar el nombre, el
    nombre de carpeta cae al mismo placeholder "?" que ya usa el resto
    de estos nombres descriptivos para un dato faltante, saneado como
    cualquier otro carácter inválido de carpeta ("?" -> "_", mismo
    criterio que `_CARACTERES_INVALIDOS_CARPETA`)."""
    _configurar_carpeta_base(conn, tmp_path)
    id_edificio = _crear_edificio(conn, localidad=None)
    carpeta = carpeta_imagenes(conn, "Edificio", id_edificio)
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Edificio___Imperio"


def test_carpeta_imagenes_de_unidad_real_usa_nombre_descriptivo(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    id_unidad = _crear_unidad(conn)
    carpeta = carpeta_imagenes(conn, "Unidad", id_unidad)
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Unidad_Ramos Mejia_Imperio_7mo L"
    assert carpeta.is_dir()


def test_carpeta_imagenes_de_consultorio_real_usa_nombre_descriptivo(conn, tmp_path):
    """Pedido explícito de la clienta: la carpeta de imágenes de un
    consultorio se identifica por Localidad/Edificio/Unidad/Número en
    vez de solo el ID interno."""
    _configurar_carpeta_base(conn, tmp_path)
    id_consultorio = _crear_consultorio(conn)
    carpeta = carpeta_imagenes(conn, "Consultorio", id_consultorio)
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3"
    assert carpeta.is_dir()


@pytest.mark.parametrize(
    "alcance, crear, nombre_nuevo",
    [
        ("Localidad", lambda conn: _crear_localidad(conn), "Localidad_Ramos Mejia"),
        ("Edificio", lambda conn: _crear_edificio(conn), "Edificio_Ramos Mejia_Imperio"),
        ("Unidad", lambda conn: _crear_unidad(conn), "Unidad_Ramos Mejia_Imperio_7mo L"),
        ("Consultorio", lambda conn: _crear_consultorio(conn), "Consultorio_Ramos Mejia_Imperio_7mo L_C3"),
    ],
)
def test_carpeta_imagenes_migra_sola_la_carpeta_vieja_basada_en_id(conn, tmp_path, alcance, crear, nombre_nuevo):
    """Responde la consulta de la clienta ("¿el sistema puede renombrar
    lo existente o lo tengo que hacer manualmente?"): sí, solo —
    cualquier acceso a las imágenes de un registro que todavía tenga la
    carpeta vieja "{Alcance}_{id}" (de antes de este cambio) la migra
    sola al nombre descriptivo, sin perder los archivos ya cargados —
    para los cuatro alcances, no solo Consultorio."""
    _configurar_carpeta_base(conn, tmp_path)
    id_valor = crear(conn)
    carpeta_vieja = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / f"{alcance}_{id_valor}"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    carpeta = carpeta_imagenes(conn, alcance, id_valor)

    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / nombre_nuevo
    assert (carpeta / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_carpeta_imagenes_consultorio_migra_sola_el_formato_anterior_con_guiones(conn, tmp_path):
    """El formato descriptivo de Consultorio ya había cambiado una vez
    antes (de "Consultorio_{id}" a "Consultorio - {Edificio} - {Unidad}
    - {Número}", sin Localidad) — un acceso a las imágenes de un
    consultorio que todavía tenga esa carpeta INTERMEDIA (no la más
    vieja basada en ID) también se migra sola al nombre nuevo."""
    _configurar_carpeta_base(conn, tmp_path)
    id_consultorio = _crear_consultorio(conn)
    carpeta_vieja = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio - Imperio - 7mo L - 3"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    carpeta = carpeta_imagenes(conn, "Consultorio", id_consultorio)

    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3"
    assert (carpeta / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_carpeta_imagenes_consultorio_sin_registro_sigue_usando_el_id(conn, tmp_path):
    """Un consultorio que ya no existe en la base (eliminado) no tiene
    Localidad/Edificio/Unidad de dónde sacar un nombre descriptivo —
    cae al esquema viejo por ID en vez de romper."""
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_imagenes(conn, "Consultorio", 999)
    assert carpeta == tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_999"


def test_resincronizar_carpetas_imagenes_migra_los_cuatro_alcances_de_una(conn, tmp_path):
    """Pedido explícito de la clienta ("tengo las carpetas de imágenes de
    los consultorios con el formato viejo, ¿cómo hago para pasarlas al
    nuevo formato de una manera sencilla?"): no hace falta entrar
    registro por registro — `resincronizar_carpetas_imagenes` encuentra
    y migra sola todas las carpetas viejas basadas en ID, para los cuatro
    alcances a la vez."""
    _configurar_carpeta_base(conn, tmp_path)
    id_localidad = _crear_localidad(conn)
    id_edificio = _crear_edificio(conn)
    id_unidad = _crear_unidad(conn)
    id_consultorio = _crear_consultorio(conn)
    carpetas_viejas = {
        "Localidad": tmp_path / _ESPACIO_DEFAULT / "Imagenes" / f"Localidad_{id_localidad}",
        "Edificio": tmp_path / _ESPACIO_DEFAULT / "Imagenes" / f"Edificio_{id_edificio}",
        "Unidad": tmp_path / _ESPACIO_DEFAULT / "Imagenes" / f"Unidad_{id_unidad}",
        "Consultorio": tmp_path / _ESPACIO_DEFAULT / "Imagenes" / f"Consultorio_{id_consultorio}",
    }
    for carpeta_vieja in carpetas_viejas.values():
        carpeta_vieja.mkdir(parents=True)
        (carpeta_vieja / "foto.jpg").write_text("x")

    migradas = resincronizar_carpetas_imagenes(conn)

    assert migradas == 4
    base = tmp_path / _ESPACIO_DEFAULT / "Imagenes"
    assert (base / "Localidad_Ramos Mejia" / "foto.jpg").exists()
    assert (base / "Edificio_Ramos Mejia_Imperio" / "foto.jpg").exists()
    assert (base / "Unidad_Ramos Mejia_Imperio_7mo L" / "foto.jpg").exists()
    assert (base / "Consultorio_Ramos Mejia_Imperio_7mo L_C3" / "foto.jpg").exists()
    for carpeta_vieja in carpetas_viejas.values():
        assert not carpeta_vieja.exists()


def test_resincronizar_carpetas_imagenes_migra_el_formato_anterior_con_guiones(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    id_consultorio = _crear_consultorio(conn)
    carpeta_vieja = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio - Imperio - 7mo L - 3"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    migradas = resincronizar_carpetas_imagenes(conn)

    assert migradas == 1
    assert (tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3" / "foto.jpg").exists()
    assert not carpeta_vieja.exists()
    assert id_consultorio  # usado solo para crear el registro


def test_resincronizar_carpetas_imagenes_no_crea_carpetas_vacias(conn, tmp_path):
    """Un registro que nunca tuvo imágenes cargadas no tiene ninguna
    carpeta vieja en disco — no tiene que terminar con una carpeta nueva
    vacía creada de la nada (a diferencia de llamar a `carpeta_imagenes`
    directo, que siempre crea la carpeta)."""
    _configurar_carpeta_base(conn, tmp_path)
    _crear_consultorio(conn)
    (tmp_path / _ESPACIO_DEFAULT / "Imagenes").mkdir(parents=True)  # existe la carpeta base de Imagenes, pero vacía

    migradas = resincronizar_carpetas_imagenes(conn)

    assert migradas == 0
    assert list((tmp_path / _ESPACIO_DEFAULT / "Imagenes").iterdir()) == []


def test_resincronizar_carpetas_imagenes_sin_carpeta_base_no_hace_nada(conn):
    assert resincronizar_carpetas_imagenes(conn) == 0


def test_init_database_resincroniza_carpetas_de_imagenes_al_reabrir_la_base(tmp_path):
    """Mismo criterio que `test_pagos.test_init_database_reconcilia_
    saldos_cruzados_ya_cargados_al_reabrir_la_base`: alcanza con reabrir
    la base (sin tocar nada a mano) para que las carpetas viejas queden
    migradas — `init_database` corre la resincronización sola en cada
    arranque."""
    db_path = tmp_path / "test.db"
    conn = init_database(db_path)
    sembrar_valores_por_defecto(conn)
    _configurar_carpeta_base(conn, tmp_path / "base")
    id_consultorio = _crear_consultorio(conn)
    carpeta_vieja = tmp_path / "base" / _ESPACIO_DEFAULT / "Imagenes" / f"Consultorio_{id_consultorio}"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")
    conn.commit()
    conn.close()

    conn = init_database(db_path)  # simula el próximo arranque de la app

    assert (tmp_path / "base" / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3" / "foto.jpg").exists()
    assert not carpeta_vieja.exists()
    conn.close()


def test_renombrar_carpeta_imagenes_localidad_conserva_archivos(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    id_localidad = _crear_localidad(conn, "Ramos Mejia")
    carpeta_vieja = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Localidad_Ramos Mejia"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    conn.execute("UPDATE Localidad SET Localidad = ? WHERE IdLocalidad = ?", ("Haedo", id_localidad))
    conn.commit()
    renombrar_carpeta_imagenes_localidad(conn, id_localidad, "Localidad_Ramos Mejia")

    carpeta_nueva = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Localidad_Haedo"
    assert (carpeta_nueva / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_renombrar_carpeta_imagenes_edificio_conserva_archivos(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    id_edificio = _crear_edificio(conn, "Imperio")
    carpeta_vieja = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Edificio_Ramos Mejia_Imperio"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    conn.execute("UPDATE Edificio SET Nombre = ? WHERE IdEdificio = ?", ("Torre Norte", id_edificio))
    conn.commit()
    renombrar_carpeta_imagenes_edificio(conn, id_edificio, "Edificio_Ramos Mejia_Imperio")

    carpeta_nueva = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Edificio_Ramos Mejia_Torre Norte"
    assert (carpeta_nueva / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_renombrar_carpeta_imagenes_unidad_conserva_archivos(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    id_unidad = _crear_unidad(conn, unidad="7mo L")
    carpeta_vieja = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Unidad_Ramos Mejia_Imperio_7mo L"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    conn.execute("UPDATE Unidad SET Departamento = ? WHERE IdUnidad = ?", ("1A", id_unidad))
    conn.commit()
    renombrar_carpeta_imagenes_unidad(conn, id_unidad, "Unidad_Ramos Mejia_Imperio_7mo L")

    carpeta_nueva = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Unidad_Ramos Mejia_Imperio_1A"
    assert (carpeta_nueva / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_renombrar_carpeta_imagenes_consultorio_conserva_archivos(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    id_consultorio = _crear_consultorio(conn, numero=3)
    carpeta_vieja = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")

    conn.execute("UPDATE Consultorio SET NumeroConsultorio = 4 WHERE IdConsultorio = ?", (id_consultorio,))
    conn.commit()
    renombrar_carpeta_imagenes_consultorio(conn, id_consultorio, "Consultorio_Ramos Mejia_Imperio_7mo L_C3")

    carpeta_nueva = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C4"
    assert (carpeta_nueva / "foto.jpg").exists()
    assert not carpeta_vieja.exists()


def test_renombrar_carpeta_imagenes_consultorio_actualiza_ruta_archivo_de_la_imagen(conn, tmp_path):
    """Bug real reportado por la clienta (consultando antes de probar,
    por las dudas, al ver que la ronda de "{Espacio}" movía carpetas):
    `Imagen.RutaArchivo` guarda la ruta ABSOLUTA completa del archivo —
    mover/renombrar la carpeta que lo contiene sin actualizar esta
    columna deja la imagen "rota" (el archivo se movió bien, pero la
    app sigue buscándolo en la ubicación anterior)."""
    _configurar_carpeta_base(conn, tmp_path)
    id_consultorio = _crear_consultorio(conn, numero=3)
    carpeta_vieja = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3"
    carpeta_vieja.mkdir(parents=True)
    (carpeta_vieja / "foto.jpg").write_text("x")
    ruta_vieja = str(carpeta_vieja / "foto.jpg")
    id_imagen = conn.execute(
        "INSERT INTO Imagen (IdConsultorio, RutaArchivo, Activo) VALUES (?, ?, 1)", (id_consultorio, ruta_vieja),
    ).lastrowid
    conn.commit()

    conn.execute("UPDATE Consultorio SET NumeroConsultorio = 4 WHERE IdConsultorio = ?", (id_consultorio,))
    conn.commit()
    renombrar_carpeta_imagenes_consultorio(conn, id_consultorio, "Consultorio_Ramos Mejia_Imperio_7mo L_C3")

    carpeta_nueva = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C4"
    ruta_guardada = conn.execute("SELECT RutaArchivo FROM Imagen WHERE IdImagen = ?", (id_imagen,)).fetchone()["RutaArchivo"]
    assert ruta_guardada == str(carpeta_nueva / "foto.jpg")


def test_renombrar_carpeta_imagenes_consultorio_sin_cambios_no_hace_nada(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    id_consultorio = _crear_consultorio(conn, numero=3)
    carpeta = tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3"
    carpeta.mkdir(parents=True)
    (carpeta / "foto.jpg").write_text("x")

    renombrar_carpeta_imagenes_consultorio(conn, id_consultorio, "Consultorio_Ramos Mejia_Imperio_7mo L_C3")

    assert (carpeta / "foto.jpg").exists()


def test_destino_sin_colision_devuelve_nombre_original_si_no_existe(tmp_path):
    assert destino_sin_colision(tmp_path, "foto.jpg") == tmp_path / "foto.jpg"


def test_destino_sin_colision_agrega_sufijo_si_ya_existe(tmp_path):
    (tmp_path / "foto.jpg").write_text("x")
    assert destino_sin_colision(tmp_path, "foto.jpg") == tmp_path / "foto (2).jpg"
    (tmp_path / "foto (2).jpg").write_text("x")
    assert destino_sin_colision(tmp_path, "foto.jpg") == tmp_path / "foto (3).jpg"


def test_renombrar_carpeta_profesional_conserva_la_subcarpeta_documentacion(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta_documentacion_profesional(conn, "R3")  # crea Profesionales/R3/Documentación
    (tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R3" / "Documentación" / "dni.pdf").write_text("x")

    renombrar_carpeta_profesional(conn, "R3", "X34")

    assert (tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "X34" / "Documentación" / "dni.pdf").exists()
    assert not (tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R3").exists()


# ----------------------------------------------------------------------------------- "{Espacio}"
# Pedido explícito de la clienta ("Rutas de los archivos"): separar los
# archivos propios del espacio ("{NombreEspacio}") de los del "Módulo
# personal y familiar" — ver el docstring del módulo y la sección
# correspondiente de CLAUDE.md.


def test_nombre_carpeta_espacio_sin_configurar_cae_al_default(conn):
    assert nombre_carpeta_espacio(conn) == _ESPACIO_DEFAULT


def test_nombre_carpeta_espacio_usa_el_configurado(conn):
    obtener_repositorio(conn, "Configuracion").actualizar(1, NombreEspacio="Espacio Ramos")
    assert nombre_carpeta_espacio(conn) == "Espacio Ramos"


def test_nombre_carpeta_espacio_sanea_caracteres_invalidos(conn):
    obtener_repositorio(conn, "Configuracion").actualizar(1, NombreEspacio="Mi/Espacio")
    assert nombre_carpeta_espacio(conn) == "Mi_Espacio"


def test_carpeta_espacio_falla_sin_carpeta_base(conn):
    with pytest.raises(ValueError):
        carpeta_espacio(conn)


def test_carpeta_espacio_usa_el_nombre_configurado(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    obtener_repositorio(conn, "Configuracion").actualizar(1, NombreEspacio="Espacio Ramos")
    carpeta = carpeta_espacio(conn)
    assert carpeta == tmp_path / "Espacio Ramos"
    assert carpeta.is_dir()


def test_carpeta_modulo_personal_crea_subcarpeta(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_modulo_personal(conn, "Comprobantes de pagos")
    assert carpeta == tmp_path / "Módulo personal y familiar" / "Comprobantes de pagos"
    assert carpeta.is_dir()


def test_carpeta_modulo_personal_sin_subcarpeta(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_modulo_personal(conn)
    assert carpeta == tmp_path / "Módulo personal y familiar"
    assert carpeta.is_dir()


def test_migrar_estructura_espacio_sin_carpeta_base_no_rompe(conn):
    migrar_estructura_espacio(conn)  # no debe lanzar ninguna excepción


def test_migrar_estructura_espacio_mueve_profesionales_y_archivos_varios(conn, tmp_path):
    """Pedido explícito de la clienta: al abrir el sistema después de esta
    ronda, lo que ya estaba generado bajo la carpeta base ("Profesionales",
    "Archivos varios") pasa a vivir dentro de "{Espacio}" sin que haga
    falta mover nada a mano — y, con "aplanar Archivos varios" (ronda
    siguiente: arrepentimiento de la clienta sobre esta misma ronda), el
    contenido de "Archivos varios" (acá, "Propuesta") termina directo a la
    par de "Profesionales", sin esa carpeta intermedia."""
    _configurar_carpeta_base(conn, tmp_path)
    (tmp_path / "Profesionales" / "R1").mkdir(parents=True)
    (tmp_path / "Profesionales" / "R1" / "liquidacion.pdf").write_text("x")
    (tmp_path / "Archivos varios" / "Propuesta").mkdir(parents=True)
    (tmp_path / "Archivos varios" / "Propuesta" / "propuesta.pdf").write_text("x")

    migrar_estructura_espacio(conn)

    assert (tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R1" / "liquidacion.pdf").exists()
    assert (tmp_path / _ESPACIO_DEFAULT / "Propuesta" / "propuesta.pdf").exists()
    assert not (tmp_path / "Profesionales").exists()
    assert not (tmp_path / "Archivos varios").exists()
    assert not (tmp_path / _ESPACIO_DEFAULT / "Archivos varios").exists()


def test_migrar_estructura_espacio_actualiza_ruta_archivo_de_imagenes_ya_cargadas(conn, tmp_path):
    """El caso real de la clienta: 24 imágenes ya cargadas bajo
    "Archivos varios/Imagenes/..." (fotos de consultorios, planos de
    unidades, el logo) con `RutaArchivo` apuntando a esa ubicación —
    migrar "Archivos varios" entero a "{Espacio}" Y aplanarlo ahí mismo
    (ver `_aplanar_archivos_varios`) tiene que dejar esas rutas
    actualizadas al destino FINAL ("{Espacio}/Imagenes/...", sin
    "Archivos varios" en el medio), no solo mover los archivos."""
    _configurar_carpeta_base(conn, tmp_path)
    carpeta_imagen = tmp_path / "Archivos varios" / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3"
    carpeta_imagen.mkdir(parents=True)
    (carpeta_imagen / "Consultorio - Foto general - 1.jpg").write_text("x")
    ruta_vieja = str(carpeta_imagen / "Consultorio - Foto general - 1.jpg")
    id_imagen = conn.execute(
        "INSERT INTO Imagen (RutaArchivo, Activo) VALUES (?, 1)", (ruta_vieja,),
    ).lastrowid
    conn.commit()

    migrar_estructura_espacio(conn)

    ruta_nueva = str(
        tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_Ramos Mejia_Imperio_7mo L_C3"
        / "Consultorio - Foto general - 1.jpg"
    )
    assert Path(ruta_nueva).exists()
    ruta_guardada = conn.execute("SELECT RutaArchivo FROM Imagen WHERE IdImagen = ?", (id_imagen,)).fetchone()["RutaArchivo"]
    assert ruta_guardada == ruta_nueva


def test_migrar_estructura_espacio_no_toca_una_imagen_tipo_enlace(conn, tmp_path):
    """Una imagen "Enlace" guarda una URL en `RutaArchivo`, no una ruta
    de archivo — nunca cae bajo ningún prefijo de carpeta real, así que
    tiene que quedar intacta."""
    _configurar_carpeta_base(conn, tmp_path)
    (tmp_path / "Archivos varios" / "Imagenes" / "Espacio").mkdir(parents=True)
    id_imagen = conn.execute(
        "INSERT INTO Imagen (RutaArchivo, Activo) VALUES (?, 1)", ("https://ejemplo.com/foto.jpg",),
    ).lastrowid
    conn.commit()

    migrar_estructura_espacio(conn)

    ruta_guardada = conn.execute("SELECT RutaArchivo FROM Imagen WHERE IdImagen = ?", (id_imagen,)).fetchone()["RutaArchivo"]
    assert ruta_guardada == "https://ejemplo.com/foto.jpg"


def test_migrar_estructura_espacio_no_rompe_si_el_rename_de_carpeta_da_permission_error(
    conn, tmp_path, monkeypatch,
):
    """Bug real reportado por la clienta (Windows, con traceback): al
    abrir el sistema por primera vez después de esta ronda, `rename` de
    "Profesionales" completa tiró `PermissionError: [WinError 5] Acceso
    denegado` (Windows/Explorador/antivirus con la carpeta abierta en
    ese instante) — como `migrar_estructura_espacio` corre en CADA
    arranque (`init_database`), eso tiraba abajo el arranque entero de
    la aplicación con una excepción sin atrapar. El contenido tiene que
    poder migrarse igual (archivo por archivo, ver `_mover_contenido_
    carpeta`) y una carpeta que sigue sin poder migrarse (ej. "Archivos
    varios" acá) no tiene que impedir que las demás sí lo hagan."""
    _configurar_carpeta_base(conn, tmp_path)
    (tmp_path / "Profesionales" / "R1").mkdir(parents=True)
    (tmp_path / "Profesionales" / "R1" / "liquidacion.pdf").write_text("x")
    (tmp_path / "Archivos varios" / "Propuesta").mkdir(parents=True)
    (tmp_path / "Archivos varios" / "Propuesta" / "propuesta.pdf").write_text("x")

    rename_original = Path.rename

    def _rename_que_falla(self, destino):
        if self.name == "Profesionales":
            raise PermissionError("[WinError 5] Acceso denegado")
        return rename_original(self, destino)

    monkeypatch.setattr(Path, "rename", _rename_que_falla)

    migrar_estructura_espacio(conn)  # no debe lanzar ninguna excepción

    # "Profesionales" (el rename bloqueado) igual migra su contenido,
    # archivo por archivo, en vez de quedar sin migrar.
    assert (tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R1" / "liquidacion.pdf").exists()
    # "Archivos varios" (sin ningún bloqueo) migra por el camino normal, y
    # queda aplanado (sin esa carpeta intermedia) en el mismo proceso.
    assert (tmp_path / _ESPACIO_DEFAULT / "Propuesta" / "propuesta.pdf").exists()
    assert not (tmp_path / _ESPACIO_DEFAULT / "Archivos varios").exists()


def test_aplanar_archivos_varios_no_rompe_si_una_subcarpeta_no_se_mueve(conn, tmp_path, monkeypatch):
    """Mismo criterio de resiliencia que el resto de este módulo, acá
    para el propio paso de aplanado: si una subcarpeta puntual de
    "Archivos varios" (ej. "Oferta", bloqueada por Windows por completo
    en ese instante — ni el rename directo ni, como último recurso,
    mover sus archivos uno por uno) no llega a moverse, las demás (ej.
    "Propuesta") se aplanan igual, y "Archivos varios" NO se borra
    todavía (sigue teniendo la entrada bloqueada adentro) — se reintenta
    sola en el próximo arranque."""
    _configurar_carpeta_base(conn, tmp_path)
    destino = tmp_path / _ESPACIO_DEFAULT
    (destino / "Archivos varios" / "Propuesta").mkdir(parents=True)
    (destino / "Archivos varios" / "Propuesta" / "propuesta.pdf").write_text("x")
    (destino / "Archivos varios" / "Oferta").mkdir(parents=True)
    (destino / "Archivos varios" / "Oferta" / "oferta.pdf").write_text("x")

    rename_original = Path.rename
    move_original = shutil.move

    def _rename_que_falla(self, destino_rename):
        if self.name == "Oferta":
            raise PermissionError("[WinError 5] Acceso denegado")
        return rename_original(self, destino_rename)

    def _move_que_falla_para_oferta(origen, destino_move):
        if Path(origen).name == "oferta.pdf":
            raise PermissionError("[WinError 5] Acceso denegado")
        return move_original(origen, destino_move)

    monkeypatch.setattr(Path, "rename", _rename_que_falla)
    monkeypatch.setattr(shutil, "move", _move_que_falla_para_oferta)

    migrar_estructura_espacio(conn)

    assert (destino / "Propuesta" / "propuesta.pdf").exists()
    assert (destino / "Archivos varios" / "Oferta" / "oferta.pdf").exists()
    assert (destino / "Archivos varios").is_dir()


def test_migrar_estructura_espacio_usa_el_nombre_ya_configurado(conn, tmp_path):
    obtener_repositorio(conn, "Configuracion").actualizar(1, NombreEspacio="Consultorio Ramos")
    _configurar_carpeta_base(conn, tmp_path)
    (tmp_path / "Profesionales" / "R1").mkdir(parents=True)
    (tmp_path / "Profesionales" / "R1" / "liquidacion.pdf").write_text("x")

    migrar_estructura_espacio(conn)

    assert (tmp_path / "Consultorio Ramos" / "Profesionales" / "R1" / "liquidacion.pdf").exists()


def test_migrar_estructura_espacio_mueve_tambien_restos_mas_viejos(conn, tmp_path):
    """"Imagenes" y "Liquidaciones simuladas" sueltas directo bajo la
    carpeta base (de rondas más viejas todavía, previas a que existiera
    "Archivos varios") también se migran dentro de "{Espacio}" — y
    quedan ahí en su ubicación FINAL, a la par de "Profesionales" (con
    "aplanar Archivos varios" ya no hay una segunda migración pendiente
    hacia ninguna carpeta intermedia)."""
    _configurar_carpeta_base(conn, tmp_path)
    (tmp_path / "Imagenes" / "Consultorio_7").mkdir(parents=True)
    (tmp_path / "Imagenes" / "Consultorio_7" / "foto.jpg").write_text("x")
    (tmp_path / "Liquidaciones simuladas").mkdir(parents=True)
    (tmp_path / "Liquidaciones simuladas" / "2026-09 - Liquidación simulada Juan Perez.pdf").write_text("x")

    migrar_estructura_espacio(conn)

    assert (tmp_path / _ESPACIO_DEFAULT / "Imagenes" / "Consultorio_7" / "foto.jpg").exists()
    assert (tmp_path / _ESPACIO_DEFAULT / "Liquidaciones simuladas" / "2026-09 - Liquidación simulada Juan Perez.pdf").exists()
    assert not (tmp_path / "Imagenes").exists()
    assert not (tmp_path / "Liquidaciones simuladas").exists()


def test_migrar_estructura_espacio_no_rompe_si_ya_no_hay_nada_para_migrar(conn, tmp_path):
    """Una base recién configurada (o ya migrada en un arranque anterior)
    no tiene ninguna de las carpetas viejas — no debe fallar ni crear
    "{Espacio}" de la nada."""
    _configurar_carpeta_base(conn, tmp_path)

    migrar_estructura_espacio(conn)

    assert not (tmp_path / _ESPACIO_DEFAULT).exists()


def test_init_database_migra_la_estructura_del_espacio_al_reabrir_la_base(tmp_path):
    """Mismo criterio que `test_init_database_resincroniza_carpetas_de_
    imagenes_al_reabrir_la_base`: alcanza con reabrir la base (sin tocar
    nada a mano) para que lo generado antes de esta ronda quede migrado
    dentro de "{Espacio}" — `init_database` corre `migrar_estructura_
    espacio` sola en cada arranque, ANTES de `resincronizar_carpetas_
    imagenes` (ver el docstring de esa función)."""
    db_path = tmp_path / "test.db"
    conn = init_database(db_path)
    sembrar_valores_por_defecto(conn)
    _configurar_carpeta_base(conn, tmp_path / "base")
    (tmp_path / "base" / "Profesionales" / "R1").mkdir(parents=True)
    (tmp_path / "base" / "Profesionales" / "R1" / "liquidacion.pdf").write_text("x")
    conn.commit()
    conn.close()

    conn = init_database(db_path)  # simula el próximo arranque de la app

    assert (tmp_path / "base" / _ESPACIO_DEFAULT / "Profesionales" / "R1" / "liquidacion.pdf").exists()
    assert not (tmp_path / "base" / "Profesionales").exists()
    conn.close()


def test_renombrar_carpeta_espacio_sin_carpeta_base_no_hace_nada(conn):
    renombrar_carpeta_espacio(conn, "Antes", "Después")  # no debe lanzar ninguna excepción


def test_renombrar_carpeta_espacio_conserva_archivos(conn, tmp_path):
    """Al cambiar `Configuracion.NombreEspacio` desde Configuración
    general, la carpeta "{Espacio}" se renombra conservando todo lo ya
    generado — mismo criterio que `renombrar_carpeta_profesional`."""
    _configurar_carpeta_base(conn, tmp_path)
    carpeta_anterior = tmp_path / _ESPACIO_DEFAULT
    carpeta_anterior.mkdir(parents=True)
    (carpeta_anterior / "Profesionales").mkdir()
    (carpeta_anterior / "Profesionales" / "R1.pdf").write_text("x")

    renombrar_carpeta_espacio(conn, None, "Espacio Ramos")

    assert (tmp_path / "Espacio Ramos" / "Profesionales" / "R1.pdf").exists()
    assert not carpeta_anterior.exists()


def test_renombrar_carpeta_espacio_actualiza_ruta_archivo_de_imagenes_ya_cargadas(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta_anterior = tmp_path / _ESPACIO_DEFAULT
    (carpeta_anterior / "Imagenes" / "Espacio").mkdir(parents=True)
    (carpeta_anterior / "Imagenes" / "Espacio" / "logo.png").write_text("x")
    ruta_vieja = str(carpeta_anterior / "Imagenes" / "Espacio" / "logo.png")
    id_imagen = conn.execute("INSERT INTO Imagen (RutaArchivo, Activo) VALUES (?, 1)", (ruta_vieja,)).lastrowid
    conn.commit()

    renombrar_carpeta_espacio(conn, None, "Espacio Ramos")

    ruta_nueva = str(tmp_path / "Espacio Ramos" / "Imagenes" / "Espacio" / "logo.png")
    assert Path(ruta_nueva).exists()
    ruta_guardada = conn.execute("SELECT RutaArchivo FROM Imagen WHERE IdImagen = ?", (id_imagen,)).fetchone()["RutaArchivo"]
    assert ruta_guardada == ruta_nueva


def test_mover_contenido_carpeta_si_un_archivo_no_se_mueve_su_imagen_sigue_apuntando_al_origen(
    conn, tmp_path, monkeypatch,
):
    """Si `migrar_estructura_espacio` cae al camino de "mover archivo por
    archivo" (ver el test de `PermissionError` más abajo) y alguna
    entrada puntual no llega a moverse, la imagen que vivía ahí tiene
    que seguir apuntando a `origen` — reescribirla a `destino` sin que
    el archivo real haya llegado ahí dejaría la ruta guardada apuntando
    a algo que no existe en ningún lado."""
    _configurar_carpeta_base(conn, tmp_path)
    (tmp_path / "Profesionales" / "R1").mkdir(parents=True)
    (tmp_path / "Profesionales" / "R1" / "liquidacion.pdf").write_text("x")
    (tmp_path / "Profesionales" / "R2").mkdir(parents=True)
    (tmp_path / "Profesionales" / "R2" / "foto.jpg").write_text("x")
    ruta_vieja_r2 = str(tmp_path / "Profesionales" / "R2" / "foto.jpg")
    id_imagen = conn.execute("INSERT INTO Imagen (RutaArchivo, Activo) VALUES (?, 1)", (ruta_vieja_r2,)).lastrowid
    conn.commit()

    rename_original = Path.rename
    move_original = shutil.move

    def _rename_que_falla(self, destino):
        if self.name == "Profesionales":
            raise PermissionError("[WinError 5] Acceso denegado")
        return rename_original(self, destino)

    def _move_que_falla_para_r2(origen, destino):
        if Path(origen).name == "R2":
            raise PermissionError("[WinError 5] Acceso denegado")
        return move_original(origen, destino)

    monkeypatch.setattr(Path, "rename", _rename_que_falla)
    monkeypatch.setattr(shutil, "move", _move_que_falla_para_r2)

    migrar_estructura_espacio(conn)

    # R1 migró bien; R2 quedó sin poder moverse (bloqueado) y su imagen
    # sigue apuntando a la ruta vieja, no a una que nunca se creó.
    assert (tmp_path / _ESPACIO_DEFAULT / "Profesionales" / "R1" / "liquidacion.pdf").exists()
    assert (tmp_path / "Profesionales" / "R2" / "foto.jpg").exists()
    ruta_guardada = conn.execute("SELECT RutaArchivo FROM Imagen WHERE IdImagen = ?", (id_imagen,)).fetchone()["RutaArchivo"]
    assert ruta_guardada == ruta_vieja_r2


def test_renombrar_carpeta_espacio_sin_cambio_real_no_hace_nada(conn, tmp_path):
    """Si el nombre saneado no cambió en los hechos (acá, literalmente
    el mismo nombre), no se crea ni se toca ninguna carpeta."""
    _configurar_carpeta_base(conn, tmp_path)

    renombrar_carpeta_espacio(conn, "Mi Espacio", "Mi Espacio")

    assert not (tmp_path / "Mi Espacio").exists()


# ------------------------------------------------------------- comprobantes de pago
# Pedido explícito de la clienta ("Carpeta para comprobantes de pagos" —
# módulo extendido ME1 "Control de pagos"): subir/descargar/eliminar el o
# los comprobantes de pago de un período puntual. Ninguno persiste en la
# base — se resuelven siempre escaneando la carpeta.


def test_carpeta_comprobantes_pago_crea_subcarpeta_por_periodo(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_comprobantes_pago(conn, "2026-09")
    assert carpeta == tmp_path / "Módulo personal y familiar" / "Comprobantes de pagos" / "2026" / "2026-09"
    assert carpeta.is_dir()


def test_listar_comprobantes_pago_sin_carpeta_base_devuelve_vacio(conn):
    assert listar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3") == []


def test_listar_comprobantes_pago_sin_nada_subido_devuelve_vacio(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert listar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3") == []


def test_subir_comprobante_pago_lo_deja_con_el_formato_pedido_y_borra_el_origen(conn, tmp_path):
    """Pedido explícito de la clienta: "cuando se sube el archivo al
    completar el proceso lo borra desde la carpeta original desde donde
    se está levantando, y lo guarda donde corresponde con el formato
    'yyyy-mm - {Nombre} - {Afectación}'"."""
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "recibo.pdf"
    origen.write_text("x")

    destino = subir_comprobante_pago(conn, "2026-09", "Expensas", "Depto 3", origen)

    assert destino.name == "2026-09 - Expensas - Depto 3.pdf"
    assert destino.exists()
    assert not origen.exists()
    assert listar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3") == [destino]


def test_subir_comprobante_pago_numera_los_pagos_parciales(conn, tmp_path):
    """Pedido explícito de la clienta: "se puede subir mas de un
    comprobante en el caso de hacer algún pago parcial, diferencia uno y
    otro con un número al final del nombre" — el primero sin numerar."""
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "recibo1.pdf"
    origen_1.write_text("x")
    origen_2 = tmp_path / "recibo2.pdf"
    origen_2.write_text("x")

    destino_1 = subir_comprobante_pago(conn, "2026-09", "Expensas", "Depto 3", origen_1)
    destino_2 = subir_comprobante_pago(conn, "2026-09", "Expensas", "Depto 3", origen_2)

    assert destino_1.name == "2026-09 - Expensas - Depto 3.pdf"
    assert destino_2.name == "2026-09 - Expensas - Depto 3 (2).pdf"
    assert len(listar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3")) == 2


def test_subir_comprobante_pago_recalcula_la_numeracion_sola(conn, tmp_path):
    """Borrar el primero y volver a subir uno nuevo lo deja otra vez sin
    numerar, sin que haga falta ningún contador aparte."""
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "recibo1.pdf"
    origen_1.write_text("x")
    subir_comprobante_pago(conn, "2026-09", "Expensas", "Depto 3", origen_1)
    eliminar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3")

    origen_2 = tmp_path / "recibo2.pdf"
    origen_2.write_text("x")
    destino_2 = subir_comprobante_pago(conn, "2026-09", "Expensas", "Depto 3", origen_2)

    assert destino_2.name == "2026-09 - Expensas - Depto 3.pdf"


def test_listar_comprobantes_pago_no_confunde_conceptos_con_nombres_parecidos(conn, tmp_path):
    """No un `startswith` suelto — "Edenor" no debe confundirse con un
    archivo de "Edenor 2", ver `_coincide_comprobante`."""
    _configurar_carpeta_base(conn, tmp_path)
    carpeta = carpeta_comprobantes_pago(conn, "2026-09")
    (carpeta / "2026-09 - Edenor - Depto 3.pdf").write_text("x")
    (carpeta / "2026-09 - Edenor 2 - Depto 3.pdf").write_text("x")

    assert len(listar_comprobantes_pago(conn, "2026-09", "Edenor", "Depto 3")) == 1


def test_descargar_comprobantes_pago_copia_sin_borrar_el_original(conn, tmp_path):
    """Pedido explícito de la clienta: "Descargar comprobante de pago...
    si hay mas de uno descarga todos los que haya en ese período" —
    copia, no mueve."""
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "recibo.pdf"
    origen.write_text("x")
    subir_comprobante_pago(conn, "2026-09", "Expensas", "Depto 3", origen)
    destino = tmp_path / "descargas"
    destino.mkdir()

    descargados = descargar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3", destino)

    assert len(descargados) == 1
    assert descargados[0].parent == destino
    assert descargados[0].exists()
    assert len(listar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3")) == 1


def test_descargar_comprobantes_pago_sin_nada_subido_devuelve_vacio(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert descargar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3", tmp_path) == []


def test_eliminar_comprobantes_pago_borra_todos_y_devuelve_la_cantidad(conn, tmp_path):
    """Pedido explícito de la clienta: "Eliminar comprobante de pago...
    si hay mas de uno elimina todos los que haya en ese período"."""
    _configurar_carpeta_base(conn, tmp_path)
    for nombre in ("recibo1.pdf", "recibo2.pdf"):
        origen = tmp_path / nombre
        origen.write_text("x")
        subir_comprobante_pago(conn, "2026-09", "Expensas", "Depto 3", origen)

    borrados = eliminar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3")

    assert borrados == 2
    assert listar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3") == []


def test_eliminar_comprobantes_pago_sin_nada_subido_devuelve_cero(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert eliminar_comprobantes_pago(conn, "2026-09", "Expensas", "Depto 3") == 0


# ---------------------------------------------------------------------- factura maestra


def test_ruta_factura_maestra_sin_carpeta_base_devuelve_none(conn):
    assert ruta_factura_maestra(conn, 1, "Luz") is None


def test_ruta_factura_maestra_sin_nada_subido_devuelve_none(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert ruta_factura_maestra(conn, 1, "Luz") is None


def test_subir_factura_maestra_y_leerla(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "factura.pdf"
    origen.write_text("x")

    destino = subir_factura_maestra(conn, 5, "Luz", origen)

    assert destino.name == "Luz (ID 5).pdf"
    assert not origen.exists()
    assert ruta_factura_maestra(conn, 5, "Luz") == destino


def test_subir_factura_maestra_reemplaza_la_anterior(conn, tmp_path):
    """Pedido explícito de la clienta: "no hace falta guardar todos, solo
    con una es suficiente. Puedo reemplazar archivos subidos con alguno
    nuevo" — borra la anterior (sea la extensión que sea) antes de
    guardar la nueva."""
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "factura.pdf"
    origen_1.write_text("x")
    primera = subir_factura_maestra(conn, 5, "Luz", origen_1)

    origen_2 = tmp_path / "factura.jpg"
    origen_2.write_text("x")
    segunda = subir_factura_maestra(conn, 5, "Luz", origen_2)

    assert not primera.exists()
    assert segunda.suffix == ".jpg"
    assert ruta_factura_maestra(conn, 5, "Luz") == segunda
    carpeta = carpeta_modulo_personal(conn, "Factura maestra")
    assert len(list(carpeta.iterdir())) == 1


def test_dos_conceptos_con_el_mismo_nombre_no_comparten_factura_maestra(conn, tmp_path):
    """A diferencia de Comprobantes de pago, Factura maestra suma
    `IdConcepto` al nombre de archivo — dos conceptos con el mismo
    Nombre (bug real ya documentado en `sincronizar_gasto_operativo`)
    nunca se pisan el archivo."""
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "factura1.pdf"
    origen_1.write_text("x")
    origen_2 = tmp_path / "factura2.pdf"
    origen_2.write_text("x")

    destino_1 = subir_factura_maestra(conn, 1, "Luz", origen_1)
    destino_2 = subir_factura_maestra(conn, 2, "Luz", origen_2)

    assert destino_1 != destino_2
    assert destino_1.exists() and destino_2.exists()
    assert ruta_factura_maestra(conn, 1, "Luz") == destino_1
    assert ruta_factura_maestra(conn, 2, "Luz") == destino_2


# ---------------------------------------------------------------------- facturas emitidas (Facturación mensual)


def test_ruta_factura_emitida_sin_carpeta_base_devuelve_none(conn):
    assert ruta_factura_emitida(conn, "2026-11", "Juan Pérez", "20-12345678-9") is None


def test_ruta_factura_emitida_sin_nada_subido_devuelve_none(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert ruta_factura_emitida(conn, "2026-11", "Juan Pérez", "20-12345678-9") is None


def test_subir_factura_emitida_y_leerla(conn, tmp_path):
    """Pedido explícito de la clienta: "agregame un botón para subir un
    comprobante o factura, cuando lo hago levanta y borra un archivo de
    la ruta que selecciono y lo guarda en una nueva carpeta dentro de
    la carpeta madre de archivos, adentro de 'Módulo personal y
    familiar', dentro de 'Facturas emitidas', dentro de '{yyyy}',
    dentro de '{yyyy-mm}'"."""
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "factura.pdf"
    origen.write_text("x")

    destino = subir_factura_emitida(conn, "2026-11", "Juan Pérez", "20-12345678-9", origen)

    assert destino.name == "Juan Pérez - CUIT 20123456789.pdf"
    assert destino.parent == carpeta_modulo_personal(conn, "Facturas emitidas") / "2026" / "2026-11"
    assert not origen.exists()
    assert ruta_factura_emitida(conn, "2026-11", "Juan Pérez", "20-12345678-9") == destino


def test_subir_factura_emitida_reemplaza_la_anterior(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "factura.pdf"
    origen_1.write_text("x")
    primera = subir_factura_emitida(conn, "2026-11", "Juan Pérez", "20-12345678-9", origen_1)

    origen_2 = tmp_path / "factura.jpg"
    origen_2.write_text("x")
    segunda = subir_factura_emitida(conn, "2026-11", "Juan Pérez", "20-12345678-9", origen_2)

    assert not primera.exists()
    assert segunda.suffix == ".jpg"
    assert ruta_factura_emitida(conn, "2026-11", "Juan Pérez", "20-12345678-9") == segunda


# ---------------------------------------------------------------------- comprobantes de facturas de terceros (IT Expert)


def test_ruta_comprobante_tercero_it_expert_sin_carpeta_base_devuelve_none(conn):
    assert ruta_comprobante_tercero_it_expert(conn, "2026-11", "Insumos", "DisByte") is None


def test_ruta_comprobante_tercero_it_expert_sin_nada_subido_devuelve_none(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert ruta_comprobante_tercero_it_expert(conn, "2026-11", "Insumos", "DisByte") is None


def test_subir_comprobante_tercero_it_expert_y_leerlo(conn, tmp_path):
    """Pedido explícito de la clienta: "Al subir el comprobante, que le
    cambie el nombre al archivo, que tenga este formato 'yyyy-mm -
    {Detalle} - {Emisor}.PDF'"."""
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "comprobante.pdf"
    origen.write_text("x")

    destino = subir_comprobante_tercero_it_expert(conn, "2026-11", "Insumos", "DisByte", origen)

    assert destino.name == "2026-11 - Insumos - DisByte.pdf"
    assert destino.parent == carpeta_modulo_personal(conn, "Rendición IT Expert SRL") / "2026" / "2026-11"
    assert not origen.exists()
    assert ruta_comprobante_tercero_it_expert(conn, "2026-11", "Insumos", "DisByte") == destino


def test_subir_comprobante_tercero_it_expert_reemplaza_el_anterior(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "comprobante.pdf"
    origen_1.write_text("x")
    primero = subir_comprobante_tercero_it_expert(conn, "2026-11", "Insumos", "DisByte", origen_1)

    origen_2 = tmp_path / "comprobante.jpg"
    origen_2.write_text("x")
    segundo = subir_comprobante_tercero_it_expert(conn, "2026-11", "Insumos", "DisByte", origen_2)

    assert not primero.exists()
    assert segundo.suffix == ".jpg"
    assert ruta_comprobante_tercero_it_expert(conn, "2026-11", "Insumos", "DisByte") == segundo


def test_ruta_comprobante_tercero_it_expert_sin_detalle_usa_solo_periodo_y_emisor(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "comprobante.pdf"
    origen.write_text("x")

    destino = subir_comprobante_tercero_it_expert(conn, "2026-11", None, "DisByte", origen)

    assert destino.name == "2026-11 - DisByte.pdf"
    assert ruta_comprobante_tercero_it_expert(conn, "2026-11", None, "DisByte") == destino


# ----------------------------------------------------------------------- comprobantes de facturas propias (IT Expert)


def test_ruta_comprobante_propia_it_expert_sin_carpeta_base_devuelve_none(conn):
    assert ruta_comprobante_propia_it_expert(conn, "2026-11", "00005-00000534", "Marcelo Díaz") is None


def test_ruta_comprobante_propia_it_expert_sin_nada_subido_devuelve_none(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert ruta_comprobante_propia_it_expert(conn, "2026-11", "00005-00000534", "Marcelo Díaz") is None


def test_subir_comprobante_propia_it_expert_y_leerlo(conn, tmp_path):
    """Pedido explícito de la clienta: "que los botones de arriba de la
    tabla 'Facturas familiares'... agregá el botón de 'Subir
    comprobante' con el mismo comportamiento arriba de la primer
    tabla" — mismo formato de nombre que el de "Facturas de terceros",
    identificado acá por Comprobante (el número de factura) + Emisor."""
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "comprobante.pdf"
    origen.write_text("x")

    destino = subir_comprobante_propia_it_expert(conn, "2026-11", "00005-00000534", "Marcelo Díaz", origen)

    assert destino.name == "2026-11 - 00005-00000534 - Marcelo Díaz.pdf"
    assert destino.parent == carpeta_modulo_personal(conn, "Rendición IT Expert SRL") / "2026" / "2026-11"
    assert not origen.exists()
    assert ruta_comprobante_propia_it_expert(conn, "2026-11", "00005-00000534", "Marcelo Díaz") == destino


def test_subir_comprobante_propia_it_expert_reemplaza_el_anterior(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "comprobante.pdf"
    origen_1.write_text("x")
    primero = subir_comprobante_propia_it_expert(conn, "2026-11", "00005-00000534", "Marcelo Díaz", origen_1)

    origen_2 = tmp_path / "comprobante.jpg"
    origen_2.write_text("x")
    segundo = subir_comprobante_propia_it_expert(conn, "2026-11", "00005-00000534", "Marcelo Díaz", origen_2)

    assert not primero.exists()
    assert segundo.suffix == ".jpg"
    assert ruta_comprobante_propia_it_expert(conn, "2026-11", "00005-00000534", "Marcelo Díaz") == segundo


# ------------------------------------------------------------------ sonidos de alerta


def test_listar_sonidos_evento_sin_carpeta_base_devuelve_vacio(conn):
    assert listar_sonidos_evento(conn, "SonidoExito") == []


def test_listar_sonidos_evento_sin_nada_subido_devuelve_vacio(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert listar_sonidos_evento(conn, "SonidoExito") == []


def test_subir_sonido_evento_copia_sin_borrar_el_origen(conn, tmp_path):
    """A diferencia de un comprobante de pago (que se mueve), un sonido
    se copia — puede ser un archivo de referencia que la clienta quiera
    conservar donde ya estaba."""
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "campanita.wav"
    origen.write_bytes(b"x")

    destino = subir_sonido_evento(conn, "SonidoExito", origen)

    assert destino.exists()
    assert origen.exists()  # no se borra el original
    assert destino.parent == carpeta_sonidos_evento(conn, "SonidoExito")
    assert listar_sonidos_evento(conn, "SonidoExito") == [destino]


def test_subir_varios_sonidos_al_mismo_evento_no_se_pisan(conn, tmp_path):
    """Pedido explícito de la clienta: "se pueden poner varios sonidos
    por evento"."""
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "campanita.wav"
    origen_1.write_bytes(b"x")
    origen_2 = tmp_path / "campanita2" / "campanita.wav"
    origen_2.parent.mkdir()
    origen_2.write_bytes(b"y")

    destino_1 = subir_sonido_evento(conn, "SonidoExito", origen_1)
    destino_2 = subir_sonido_evento(conn, "SonidoExito", origen_2)

    assert destino_1 != destino_2
    assert destino_1.exists() and destino_2.exists()
    assert len(listar_sonidos_evento(conn, "SonidoExito")) == 2


def test_sonidos_de_distintos_eventos_quedan_en_carpetas_separadas(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "sonido.wav"
    origen.write_bytes(b"x")
    subir_sonido_evento(conn, "SonidoExito", origen)
    origen.write_bytes(b"x")

    assert listar_sonidos_evento(conn, "SonidoExito") != []
    assert listar_sonidos_evento(conn, "SonidoError") == []
    assert carpeta_sonidos_evento(conn, "SonidoExito") != carpeta_sonidos_evento(conn, "SonidoError")


def test_eliminar_sonido_evento_borra_solo_el_elegido(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen_1 = tmp_path / "uno.wav"
    origen_1.write_bytes(b"x")
    origen_2 = tmp_path / "dos.wav"
    origen_2.write_bytes(b"y")
    subir_sonido_evento(conn, "SonidoExito", origen_1)
    destino_2 = subir_sonido_evento(conn, "SonidoExito", origen_2)

    eliminar_sonido_evento(conn, "SonidoExito", "uno.wav")

    assert listar_sonidos_evento(conn, "SonidoExito") == [destino_2]


def test_elegir_sonido_al_azar_sin_nada_subido_devuelve_none(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert elegir_sonido_al_azar(conn, "SonidoExito") is None


def test_elegir_sonido_al_azar_elige_entre_los_subidos(conn, tmp_path):
    """Pedido explícito de la clienta: "si tengo 10 cargados por proceso
    exitoso va ejecutando al azar uno de ellos cada vez"."""
    _configurar_carpeta_base(conn, tmp_path)
    for nombre in ("uno.wav", "dos.wav", "tres.wav"):
        origen = tmp_path / nombre
        origen.write_bytes(b"x")
        subir_sonido_evento(conn, "SonidoExito", origen)

    elegidos = {elegir_sonido_al_azar(conn, "SonidoExito").name for _ in range(30)}

    assert elegidos == {"uno.wav", "dos.wav", "tres.wav"}
