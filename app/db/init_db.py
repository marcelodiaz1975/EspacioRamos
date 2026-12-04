"""Inicialización del esquema de base de datos."""
import sqlite3
from pathlib import Path

from app.db.connection import DB_PATH_DEFAULT, get_connection
from app.db.migraciones import aplicar_migraciones

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def init_database(db_path: Path | str = DB_PATH_DEFAULT) -> sqlite3.Connection:
    """Crea (si no existen) todas las tablas del modelo de datos, aplica
    las migraciones de columnas pendientes sobre una base ya existente
    y devuelve una conexión abierta a la base."""
    conn = get_connection(db_path)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    conn.commit()
    aplicar_migraciones(conn)
    # Pedido explícito de la clienta: migra sola, en cada arranque, lo que
    # ya estaba generado bajo la carpeta base a la estructura nueva
    # "{Espacio}/..." (ver el docstring de `migrar_estructura_espacio`) —
    # tiene que correr ANTES de `resincronizar_carpetas_imagenes`, que ya
    # busca "Archivos varios/Imagenes" dentro de "{Espacio}".
    from app.negocio.archivos_generados import migrar_estructura_espacio, resincronizar_carpetas_imagenes
    migrar_estructura_espacio(conn)
    # Pedido explícito de la clienta: migra sola, en cada arranque, las
    # carpetas de imágenes de Localidad/Edificio/Unidad/Consultorio que
    # hayan quedado con un formato de nombre anterior — ver el docstring
    # de `resincronizar_carpetas_imagenes` para el porqué completo.
    resincronizar_carpetas_imagenes(conn)
    conn.commit()
    return conn
