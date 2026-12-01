import pytest

from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.negocio.documentacion_profesional import agregar_documento, eliminar_documento, listar_documentos
from app.repositorio.registro import obtener_repositorio


@pytest.fixture
def conn(tmp_path):
    connection = init_database(tmp_path / "test.db")
    sembrar_valores_por_defecto(connection)
    yield connection
    connection.close()


def _configurar_carpeta_base(conn, ruta) -> None:
    obtener_repositorio(conn, "Configuracion").actualizar(1, CarpetaBaseArchivos=str(ruta))


def test_listar_documentos_carpeta_vacia(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    assert listar_documentos(conn, "R1") == []


def test_agregar_documento_pdf_lo_copia_con_el_nombre_de_la_categoria(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "origen" / "dni.pdf"
    origen.parent.mkdir()
    origen.write_bytes(b"contenido")

    destino = agregar_documento(conn, "R1", str(origen), "DNI completo")

    assert destino.is_file()
    assert destino != origen
    assert destino.name == "DNI completo.pdf"
    assert destino.read_bytes() == b"contenido"
    assert listar_documentos(conn, "R1") == [destino]


def test_agregar_documento_con_borrar_origen_elimina_el_archivo_original(conn, tmp_path):
    """Pedido explícito de la clienta: al subir un archivo al legajo, que
    se pueda borrar el original de donde se lo está levantando."""
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "origen" / "dni.pdf"
    origen.parent.mkdir()
    origen.write_bytes(b"contenido")

    destino = agregar_documento(conn, "R1", str(origen), "DNI completo", borrar_origen=True)

    assert destino.is_file()
    assert not origen.exists()


def test_agregar_documento_sin_borrar_origen_deja_el_archivo_original(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "origen" / "dni.pdf"
    origen.parent.mkdir()
    origen.write_bytes(b"contenido")

    agregar_documento(conn, "R1", str(origen), "DNI completo", borrar_origen=False)

    assert origen.is_file()


def test_agregar_documento_con_borrar_origen_no_falla_si_no_se_puede_borrar(conn, tmp_path, monkeypatch):
    """Si el borrado del original falla (archivo en uso, permisos), la
    acción principal (ya copiado al legajo) no se deshace ni se avisa —
    es un paso secundario best-effort."""
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "origen" / "dni.pdf"
    origen.parent.mkdir()
    origen.write_bytes(b"contenido")

    import app.negocio.documentacion_profesional as modulo

    def _unlink_falla(self):
        raise OSError("archivo en uso")

    monkeypatch.setattr(modulo.Path, "unlink", _unlink_falla)

    destino = agregar_documento(conn, "R1", str(origen), "DNI completo", borrar_origen=True)

    assert destino.is_file()
    assert origen.is_file()


def test_agregar_documento_imagen_tambien_se_acepta(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "origen" / "matricula.jpg"
    origen.parent.mkdir()
    origen.write_bytes(b"x")
    destino = agregar_documento(conn, "R1", str(origen), "Matrícula nacional")
    assert destino.is_file()
    assert destino.name == "Matrícula nacional.jpg"


def test_agregar_documento_formato_no_soportado_falla(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "datos.xlsx"
    origen.write_bytes(b"x")
    with pytest.raises(ValueError):
        agregar_documento(conn, "R1", str(origen), "DNI completo")


def test_agregar_documento_inexistente_falla(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    with pytest.raises(ValueError):
        agregar_documento(conn, "R1", str(tmp_path / "no-existe.pdf"), "DNI completo")


def test_agregar_otras_imagenes_sin_detalle_falla(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    origen = tmp_path / "foto.jpg"
    origen.write_bytes(b"x")
    with pytest.raises(ValueError):
        agregar_documento(conn, "R1", str(origen), "Otras imágenes")


def test_agregar_otros_documentos_con_detalle_arma_el_nombre(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "cualquiera.pdf"
    origen.write_bytes(b"x")
    destino = agregar_documento(conn, "R1", str(origen), "Otros documentos", "Convenio de alquiler")
    assert destino.name == "Otros documentos - Convenio de alquiler.pdf"


def test_agregar_mismo_nombre_no_pisa_el_anterior(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "dni.pdf"
    origen.write_bytes(b"primero")
    d1 = agregar_documento(conn, "R1", str(origen), "DNI completo")
    origen.write_bytes(b"segundo")
    d2 = agregar_documento(conn, "R1", str(origen), "DNI completo")

    assert d1 != d2
    assert d1.read_bytes() == b"primero"
    assert d2.read_bytes() == b"segundo"
    assert set(listar_documentos(conn, "R1")) == {d1, d2}


def test_eliminar_documento(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "dni.pdf"
    origen.write_bytes(b"x")
    destino = agregar_documento(conn, "R1", str(origen), "DNI completo")

    eliminar_documento(conn, "R1", destino.name)

    assert not destino.is_file()
    assert listar_documentos(conn, "R1") == []


def test_eliminar_documento_inexistente_no_falla(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path)
    eliminar_documento(conn, "R1", "no-existe.pdf")


def test_documentos_de_distintos_profesionales_no_se_mezclan(conn, tmp_path):
    _configurar_carpeta_base(conn, tmp_path / "base")
    origen = tmp_path / "dni.pdf"
    origen.write_bytes(b"x")
    agregar_documento(conn, "R1", str(origen), "DNI completo")
    assert listar_documentos(conn, "R2") == []
