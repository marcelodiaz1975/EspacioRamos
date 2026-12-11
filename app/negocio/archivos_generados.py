"""Carpetas y limpieza de los documentos que el sistema genera o administra
(Propuesta, Disponibilidad, Oferta de consultorios, Liquidación, fotos de
edificios/unidades/consultorios, documentación de profesionales): todos se
guardan bajo una única carpeta base configurada una sola vez (Configuracion.
CarpetaBaseArchivos), en subcarpetas fijas:

    {base}/{Espacio}/Propuesta/
    {base}/{Espacio}/Disponibilidad/
    {base}/{Espacio}/Oferta/
    {base}/{Espacio}/Placas/
    {base}/{Espacio}/Profesionales/{IdCodigo}/
    {base}/{Espacio}/Profesionales/{IdCodigo}/Documentación/
    {base}/{Espacio}/Imagenes/Espacio/
    {base}/{Espacio}/Imagenes/Localidad_{Localidad}/
    {base}/{Espacio}/Imagenes/Edificio_{Localidad}_{Edificio}/
    {base}/{Espacio}/Imagenes/Unidad_{Localidad}_{Edificio}_{Departamento}/
    {base}/{Espacio}/Imagenes/Consultorio_{Localidad}_{Edificio}_{Departamento}_C{Número}/
    {base}/{Espacio}/Liquidaciones simuladas/
    {base}/Módulo personal y familiar/Comprobantes de pagos/{yyyy}/{yyyy-mm}/
    {base}/Módulo personal y familiar/Factura maestra/
    {base}/Módulo personal y familiar/Facturación mensual/

"Aplanar Archivos varios" (pedido explícito de la clienta, arrepentimiento
sobre la ronda anterior — "Rutas de los archivos"): hasta esta ronda, todo lo
de arriba salvo "Profesionales" vivía un nivel más abajo, dentro de
"{Espacio}/Archivos varios/...". La clienta pidió que ese nivel intermedio
desaparezca y todo quede a la par de "Profesionales", directo bajo
"{Espacio}/" — ver `_aplanar_archivos_varios`, que hace esa migración (mismas
precauciones que el resto de este módulo: resiliente a bloqueos de Windows,
actualiza `Imagen.RutaArchivo`) desde `migrar_estructura_espacio`, en cada
arranque.

`{Espacio}` (pedido explícito de la clienta — ver "Rutas de los archivos":
"tendría en principio dos carpetas con los nombres de las secciones que
tengo en el menú lateral actualmente... 'Espacio Ramos Consultorios' y
'Módulo personal y familiar'... el del espacio puede llegar a cambiar si
dentro de parámetros cambio el nombre del espacio en algún momento. En
ese momento habría que renombrar la carpeta") es `Configuracion.
NombreEspacio` tal cual lo tipeó la clienta (sin mayúsculas forzadas —
eso es solo cosmético del menú lateral, ver `gui_main.construir_
secciones`), saneado para nombre de carpeta; sin configurar todavía, cae
al mismo fallback que usa el menú ("Sistema DF", ver `nombre_carpeta_
espacio`). Mudarse a esta carpeta nueva es automático la primera vez que
se abre el sistema después de esta ronda (`migrar_estructura_espacio`,
corre en cada arranque igual que el resto de las migraciones de este
módulo) y vuelve a renombrarse sola si se cambia `NombreEspacio` desde
Configuración general (`renombrar_carpeta_espacio`, hook de `app.gui.
pantallas.configuracion`). "Módulo personal y familiar" (`carpeta_modulo_
personal`) es, en cambio, un nombre FIJO — coincide con el literal de
`gui_main.categoria_modulos_extendidos`, no con ningún dato editable.

Los tres primeros son documentos únicos del espacio en general: cada
regeneración sobrescribe el anterior, no se acumula historial de archivos.
Profesionales/{IdCodigo} en cambio acumula las liquidaciones mensuales (y,
en su subcarpeta Documentación, cualquier archivo del profesional) de ese
profesional en particular — todo bajo el mismo código, así que se muda
entero cuando el código cambia (ver `renombrar_carpeta_profesional`).
Imagenes/{Alcance}_... (Localidad, Edificio, Unidad, Consultorio) usa el
nombre descriptivo de cada nivel, encadenando los de arriba (pedido
explícito de la clienta: "la idea es que se replique el formato de ruta
para otros elementos" — antes solo Consultorio era descriptivo,
Localidad/Edificio/Unidad usaban el ID interno; ver `nombre_carpeta_
localidad`/`nombre_carpeta_edificio`/`nombre_carpeta_unidad`/`nombre_
carpeta_consultorio`). Cada nivel migra solo su carpeta vieja (la
basada en ID, de antes de este cambio — y, Consultorio además, la
intermedia "Consultorio - {Edificio} - {Unidad} - {Número}" de la
ronda anterior) la primera vez que se accede a sus imágenes
(`carpeta_imagenes`), y se renombra de nuevo si cambia alguno de los
campos que componen su propio nombre, desde SU PROPIA pantalla
(`renombrar_carpeta_imagenes_localidad`/`..._edificio`/`..._unidad`/
`..._consultorio`, hooks de `pantalla_localidades`/`pantalla_edificios`/
`pantalla_unidades`/`pantalla_consultorios`) — pero NO cuando el cambio
viene de un nivel SUPERIOR del que depende (ej. la carpeta de un
Edificio no se renombra sola si la Localidad a la que pertenece cambia
de nombre desde la pantalla de Localidades): cada nivel queda con el
nombre viejo hasta que se lo vuelva a guardar (editarlo sin cambiar
nada alcanza para que su propio hook lo reconcilie) — limitación
conocida, no resuelta en esta ronda, mismo criterio documentado desde
siempre para Consultorio.
Liquidaciones simuladas (pedido de la clienta, ver `app.negocio.
liquidacion_simulada`) es una carpeta ÚNICA compartida por todos los
profesionales (a diferencia de Profesionales/{IdCodigo}) porque su
retención es corta (3 meses, ver `limpiar_liquidaciones_simuladas_
antiguas`) — son ejemplos descartables, no un historial por profesional
que haya que conservar ni mudar si cambia el código.

"Comprobantes de pagos" y "Factura maestra" (pedido explícito de la
clienta, ver "Carpeta para comprobantes de pagos" — módulo extendido ME1
"Control de pagos", `app.negocio.control_pagos`) son las dos primeras
carpetas de "Módulo personal y familiar". Comprobantes de pago es por
PERÍODO (una fila de `InstanciaControlPago`) y admite VARIOS archivos
(pagos parciales, cada uno con un número al final del nombre — ver
`subir_comprobante_pago`); Factura maestra es por CONCEPTO (`Concepto
ControlPago`, no por período) y admite un ÚNICO archivo que se
reemplaza al subir uno nuevo (ver `subir_factura_maestra`). Ninguna de
las dos persiste nada en la base más allá del propio archivo en disco
— "hay comprobante" se resuelve siempre escaneando la carpeta en el
momento (por el nombre armado, nunca por un registro aparte), mismo
criterio de "la carpeta es la fuente de verdad" que el resto de este
módulo. Las dos tienen un identificador textual (Nombre del concepto,
más su Afectación en Comprobantes de pago) que en teoría no es único al
100% (dos conceptos pueden compartir Nombre — bug real ya documentado en
`app.negocio.control_pagos.sincronizar_gasto_operativo`) — Comprobantes
de pago se arriesga a eso (dos conceptos con el mismo Nombre+Afectación
comparten slot, caso extremo); Factura maestra lo evita sumando
`IdConcepto` al nombre de archivo, que sí es estable y único.
"""
from __future__ import annotations

import random
import re
import shutil
import sqlite3
from datetime import date
from pathlib import Path

from app.negocio.dias import sumar_meses

# Windows (donde se empaqueta con PyInstaller) no admite \/:*?"<>| en un
# nombre de archivo/carpeta — mismo criterio que `app.negocio.imagenes.
# _nombre_archivo_valido`, duplicado acá (capa de negocio distinta, sin
# importar entre sí).
_CARACTERES_INVALIDOS_CARPETA = re.compile(r'[\\/:*?"<>|]')

SUBCARPETA_PROPUESTA = "Propuesta"
SUBCARPETA_DISPONIBILIDAD = "Disponibilidad"
SUBCARPETA_OFERTA = "Oferta"
SUBCARPETA_PLACAS = "Placas"
# Distinta de SUBCARPETA_PLACAS (el tablero completo de referencia, que
# regenera solo `avance_mes` con `generar_pdf_placas`) — esta es para el
# PDF puntual de "Agregar a impresión" / "Generar PDF" de la solapa
# "Impresión de placas en papel" (pedido explícito de la clienta sobre
# ESE botón nomás, no sobre el tablero de referencia).
SUBCARPETA_PLACAS_PARA_IMPRIMIR = "Placas para imprimir"
SUBCARPETA_MANUAL = "Manual"
SUBCARPETA_LIQUIDACIONES_SIMULADAS = "Liquidaciones simuladas"

_RETENCION_LIQUIDACIONES_ANIOS = 1
_RETENCION_LIQUIDACIONES_SIMULADAS_MESES = 3


_NOMBRE_ESPACIO_DEFAULT = "Sistema DF"  # mismo fallback que gui_main.construir_secciones
SUBCARPETA_MODULO_PERSONAL = "Módulo personal y familiar"  # literal, coincide con gui_main.categoria_modulos_extendidos


def carpeta_base(conn: sqlite3.Connection) -> Path | None:
    fila = conn.execute("SELECT CarpetaBaseArchivos FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    ruta = fila["CarpetaBaseArchivos"] if fila else None
    return Path(ruta) if ruta else None


def _requerir_carpeta_base(conn: sqlite3.Connection) -> Path:
    base = carpeta_base(conn)
    if base is None:
        raise ValueError(
            "Configurá primero la carpeta base de archivos en Configuración general."
        )
    return base


def _nombre_carpeta_espacio_desde(nombre_espacio: str | None) -> str:
    texto = nombre_espacio or _NOMBRE_ESPACIO_DEFAULT
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def nombre_carpeta_espacio(conn: sqlite3.Connection) -> str:
    fila = conn.execute("SELECT NombreEspacio FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
    return _nombre_carpeta_espacio_desde(fila["NombreEspacio"] if fila else None)


def carpeta_espacio(conn: sqlite3.Connection) -> Path:
    """"{Espacio}" bajo la carpeta base (ver el docstring del módulo). La
    crea si hace falta — mismo criterio que el resto de las `carpeta_*`
    de este módulo (falla con `ValueError` si la carpeta base todavía no
    está configurada)."""
    carpeta = _requerir_carpeta_base(conn) / nombre_carpeta_espacio(conn)
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _carpeta_espacio_opcional(conn: sqlite3.Connection) -> Path | None:
    """Mismo resultado que `carpeta_espacio`, pero sin crear la carpeta
    ni fallar si la carpeta base todavía no está configurada — para los
    hooks de renombrado (`renombrar_carpeta_imagenes_*`) que ya tienen su
    propio criterio de "sin base configurada, no hay nada para hacer"."""
    base = carpeta_base(conn)
    return None if base is None else base / nombre_carpeta_espacio(conn)


def carpeta_modulo_personal(conn: sqlite3.Connection, subcarpeta: str | None = None) -> Path:
    """"Módulo personal y familiar[/{subcarpeta}]" bajo la carpeta base
    (nombre fijo, ver el docstring del módulo). La crea si hace falta."""
    carpeta = _requerir_carpeta_base(conn) / SUBCARPETA_MODULO_PERSONAL
    if subcarpeta:
        carpeta = carpeta / subcarpeta
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def migrar_estructura_espacio(conn: sqlite3.Connection) -> None:
    """Pedido explícito de la clienta ("Rutas de los archivos"): separar
    los archivos del espacio de los del "Módulo personal y familiar" bajo
    carpetas propias — "Profesionales" y "Archivos varios" (y, de rondas
    más viejas todavía sin migrar, "Imagenes"/"Liquidaciones simuladas"
    sueltas directo bajo la carpeta base, de antes de que existiera
    "Archivos varios") pasan a vivir dentro de "{base}/{Espacio}/". Corre
    en cada arranque (`init_database`), igual que el resto de las
    migraciones de este módulo — sin efecto una vez migrado
    (`_mover_contenido_carpeta` no hace nada si el origen no existe), así
    que tampoco rompe nada en una base que ya se abrió por primera vez
    después de esta ronda. "Pedido explícito: que esto no haga explotar
    el sistema la primera vez que se abre" — por eso corre ANTES que
    cualquier otra función de este módulo que construya una ruta bajo
    `carpeta_espacio`, nunca a pedido de una pantalla puntual.

    Bug real reportado por la clienta (Windows): además de la
    resiliencia ya sumada dentro de `_mover_contenido_carpeta` (ver su
    docstring), cada carpeta del loop se intenta por separado — si una
    sigue fallando igual (ej. "Profesionales" bloqueada por completo en
    ese instante), no tiene que impedir que las demás ("Archivos
    varios", etc.) se migren igual, ni tirar abajo el arranque."""
    base = carpeta_base(conn)
    if base is None:
        return
    destino = base / nombre_carpeta_espacio(conn)
    for nombre in ("Profesionales", "Archivos varios", "Imagenes", SUBCARPETA_LIQUIDACIONES_SIMULADAS):
        origen = base / nombre
        if origen.is_dir() and origen != destino:
            try:
                destino.mkdir(parents=True, exist_ok=True)
                _mover_contenido_carpeta(conn, origen, destino / nombre)
            except OSError:
                continue
    _aplanar_archivos_varios(conn, destino)


def _aplanar_archivos_varios(conn: sqlite3.Connection, base_espacio: Path) -> None:
    """Pedido explícito de la clienta ("Cambio de rutas", arrepentimiento
    sobre "Rutas de los archivos"): el contenido de "{Espacio}/Archivos
    varios/*" (Propuesta/Disponibilidad/Oferta/Placas/Manual/Imagenes/
    Liquidaciones simuladas) pasa a vivir directo bajo "{Espacio}/", a la
    par de "Profesionales" — se elimina la carpeta intermedia "Archivos
    varios". Mismo patrón que `migrar_estructura_espacio` de arriba: cada
    subcarpeta se mueve con `_mover_contenido_carpeta` (conserva lo ya
    generado, resiliente a bloqueos de Windows, actualiza `Imagen.
    RutaArchivo` de rebote) y "Archivos varios" se borra al final si quedó
    vacía. Se llama en cada arranque, DESPUÉS de mover "Archivos varios"
    entero a "{Espacio}/" (de ahí recién está en condiciones de aplanarse)
    — sin efecto una vez aplanado."""
    origen = base_espacio / "Archivos varios"
    if not origen.is_dir():
        return
    for entrada in list(origen.iterdir()):
        try:
            _mover_contenido_carpeta(conn, entrada, base_espacio / entrada.name)
        except OSError:
            continue
    try:
        if not any(origen.iterdir()):
            origen.rmdir()
    except OSError:
        pass


def renombrar_carpeta_espacio(
    conn: sqlite3.Connection, nombre_espacio_anterior: str | None, nombre_espacio_nuevo: str | None,
) -> None:
    """Al cambiar `Configuracion.NombreEspacio` desde Configuración
    general, la carpeta "{Espacio}" se renombra para seguir el nombre
    actual (conserva todo lo ya generado) — mismo criterio que
    `renombrar_carpeta_profesional`. Sin efecto si la carpeta base
    todavía no está configurada, o si el nombre saneado no cambió en los
    hechos (ej. solo cambió un espacio o un carácter inválido que de
    todas formas se reemplaza igual)."""
    base = carpeta_base(conn)
    if base is None:
        return
    anterior = _nombre_carpeta_espacio_desde(nombre_espacio_anterior)
    nuevo = _nombre_carpeta_espacio_desde(nombre_espacio_nuevo)
    if anterior == nuevo:
        return
    carpeta_anterior = base / anterior
    carpeta_nueva = base / nuevo
    if carpeta_anterior.is_dir():
        carpeta_nueva.parent.mkdir(parents=True, exist_ok=True)
        _mover_contenido_carpeta(conn, carpeta_anterior, carpeta_nueva)
    else:
        carpeta_nueva.mkdir(parents=True, exist_ok=True)


def carpeta_archivos_varios(conn: sqlite3.Connection, subcarpeta: str) -> Path:
    """"{Espacio}/{subcarpeta}" bajo la carpeta base (antes "{Espacio}/
    Archivos varios/{subcarpeta}" — ver "aplanar Archivos varios" en el
    docstring del módulo). La crea si hace falta. El nombre de la función
    se deja sin cambiar (menos ruido en el resto del código, que ya la
    llama así en media docena de lugares) aunque ya no construya nada
    dentro de ninguna carpeta "Archivos varios"."""
    carpeta = carpeta_espacio(conn) / subcarpeta
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def nombre_carpeta_profesional(
    codigo: str | None, tratamiento: str | None, nombre_pila: str | None, apellido: str | None,
) -> str:
    """"{código} - {tratamiento} {nombre} {apellido}" — mismo formato
    canónico que ya muestran los selectores de profesional de todo el
    sistema (ej. "R1 - Lic. Virginia Lo Veci"), saneado para nombre de
    carpeta. Pedido explícito de la clienta: antes la carpeta se nombraba
    solo con el código ("R1"), sin forma de identificar de quién es sin
    abrir el sistema."""
    partes = [p for p in (tratamiento, nombre_pila, apellido) if p]
    nombre = " ".join(partes) if partes else (apellido or "")
    if codigo and nombre:
        texto = f"{codigo} - {nombre}"
    else:
        texto = codigo or nombre or "Profesional"
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def carpeta_profesional(conn: sqlite3.Connection, codigo: str) -> Path:
    """"{Espacio}/Profesionales/{código} - {tratamiento nombre apellido}"
    bajo la carpeta base. La crea si hace falta. El nombre completo es
    puramente descriptivo (para que el operador identifique la carpeta a
    simple vista en el explorador de archivos) — toda la lógica de
    negocio sigue resolviendo siempre por código, nunca por este nombre."""
    if not codigo:
        raise ValueError("El profesional no tiene código cargado: no se puede determinar su carpeta.")
    fila = conn.execute(
        "SELECT Tratamiento, NombrePila, Apellido FROM Profesional WHERE IdCodigo = ?", (codigo,)
    ).fetchone()
    nombre_carpeta = nombre_carpeta_profesional(
        codigo, fila["Tratamiento"] if fila else None, fila["NombrePila"] if fila else None,
        fila["Apellido"] if fila else None,
    )
    carpeta = carpeta_espacio(conn) / "Profesionales" / nombre_carpeta
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def carpeta_documentacion_profesional(conn: sqlite3.Connection, codigo: str) -> Path:
    """"Profesionales/{codigo}/Documentación" bajo la carpeta base. La crea si hace falta."""
    carpeta = carpeta_profesional(conn, codigo) / "Documentación"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def nombre_carpeta_localidad(localidad: str | None) -> str:
    """"Localidad_{Localidad}" — pedido explícito de la clienta: "la idea
    es que se replique el formato de ruta [descriptivo de Consultorio]
    para otros elementos" — antes esta carpeta se nombraba solo con el
    ID interno (`Localidad_{id}`), sin forma de identificar de cuál se
    trata sin abrir el sistema."""
    texto = f"Localidad_{localidad or '?'}"
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def nombre_carpeta_edificio(localidad: str | None, edificio: str | None) -> str:
    """"Edificio_{Localidad}_{Edificio}" — mismo pedido que `nombre_
    carpeta_localidad`, encadenando el nombre de la Localidad a la que
    pertenece (puede no tener: "Sin localidad" es una opción válida del
    catálogo de Edificios, de ahí el `or '?'`)."""
    texto = f"Edificio_{localidad or '?'}_{edificio or '?'}"
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def nombre_carpeta_unidad(localidad: str | None, edificio: str | None, departamento: str | None) -> str:
    """"Unidad_{Localidad}_{Edificio}_{Departamento}" — mismo pedido que
    `nombre_carpeta_localidad`, encadenando Localidad y Edificio."""
    texto = f"Unidad_{localidad or '?'}_{edificio or '?'}_{departamento or '?'}"
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def nombre_carpeta_consultorio(
    localidad: str | None, edificio: str | None, unidad: str | None, numero_consultorio,
) -> str:
    """"Consultorio_{Localidad}_{Edificio}_{Unidad}_C{Consultorio}" —
    pedido explícito de la clienta, ronda "Ingreso de profesionales":
    antes se nombraba solo "Consultorio_{id}", sin forma de identificar
    de cuál se trata sin abrir el sistema. Formato cambiado de nuevo
    ("Consultorio - {Edificio} - {Unidad} - {Número}", con guiones y sin
    Localidad) a este, con guion bajo y Localidad incluida, pedido
    explícito de la clienta en la ronda siguiente, para que las cuatro
    carpetas descriptivas (Localidad/Edificio/Unidad/Consultorio) sigan
    el mismo patrón de armado."""
    texto = f"Consultorio_{localidad or '?'}_{edificio or '?'}_{unidad or '?'}_C{numero_consultorio}"
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def _datos_localidad_para_carpeta(conn: sqlite3.Connection, id_localidad: int) -> sqlite3.Row | None:
    return conn.execute("SELECT Localidad FROM Localidad WHERE IdLocalidad = ?", (id_localidad,)).fetchone()


def _datos_edificio_para_carpeta(conn: sqlite3.Connection, id_edificio: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT e.Nombre AS Edificio, l.Localidad FROM Edificio e "
        "LEFT JOIN Localidad l ON l.IdLocalidad = e.IdLocalidad WHERE e.IdEdificio = ?",
        (id_edificio,),
    ).fetchone()


def _datos_unidad_para_carpeta(conn: sqlite3.Connection, id_unidad: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT u.Departamento, e.Nombre AS Edificio, l.Localidad FROM Unidad u "
        "JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
        "LEFT JOIN Localidad l ON l.IdLocalidad = e.IdLocalidad WHERE u.IdUnidad = ?",
        (id_unidad,),
    ).fetchone()


def _datos_consultorio_para_carpeta(conn: sqlite3.Connection, id_consultorio: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT c.NumeroConsultorio, u.Departamento, e.Nombre AS Edificio, l.Localidad "
        "FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad "
        "JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
        "LEFT JOIN Localidad l ON l.IdLocalidad = e.IdLocalidad WHERE c.IdConsultorio = ?",
        (id_consultorio,),
    ).fetchone()


def _actualizar_rutas_imagenes_bajo_prefijo(conn: sqlite3.Connection, prefijo_anterior: Path, prefijo_nuevo: Path) -> None:
    """`Imagen.RutaArchivo` guarda la ruta ABSOLUTA completa del archivo
    en disco (a diferencia de `LiquidacionEmitida.NombreArchivo`, que
    guarda solo el nombre y deriva la carpeta en el momento vía
    `carpeta_profesional`) — mover una carpeta que podía contener
    imágenes deja esa ruta guardada apuntando al lugar VIEJO si no se
    la actualiza acá. Bug real reportado por la clienta (consultando
    ANTES de actualizar su sistema, por las dudas): sin esto, cualquier
    imagen ya cargada bajo la carpeta que se mueve (ej. "Archivos
    varios" entero al migrar a "{Espacio}") queda con un `RutaArchivo`
    que ya no existe — el archivo se movió bien, pero la app sigue
    buscándolo en la ubicación anterior.

    Reescribe cualquier fila cuyo valor caiga bajo `prefijo_anterior`
    (`Path.relative_to` tira `ValueError` para cualquier otra cosa —
    una fila "Enlace", que guarda una URL en vez de una ruta real,
    nunca cae bajo ningún prefijo de carpeta real, así que queda afuera
    sin necesidad de chequear `es_enlace` a mano)."""
    if prefijo_anterior == prefijo_nuevo:
        return
    filas = conn.execute("SELECT IdImagen, RutaArchivo FROM Imagen WHERE RutaArchivo IS NOT NULL").fetchall()
    for fila in filas:
        try:
            relativa = Path(fila["RutaArchivo"]).relative_to(prefijo_anterior)
        except ValueError:
            continue
        conn.execute(
            "UPDATE Imagen SET RutaArchivo = ? WHERE IdImagen = ?", (str(prefijo_nuevo / relativa), fila["IdImagen"]),
        )
    conn.commit()


def _mover_contenido_carpeta(conn: sqlite3.Connection, origen: Path, destino: Path) -> None:
    """Mueve TODO el contenido de `origen` a `destino` (creándola si hace
    falta), actualiza `Imagen.RutaArchivo` de cualquier imagen que
    cayera bajo `origen` (ver `_actualizar_rutas_imagenes_bajo_
    prefijo`) y borra `origen` — a diferencia de un simple `rename`,
    sirve tanto si `destino` todavía no existe como si ya existe (ej.
    ya se había migrado antes a mano, o dos consultorios distintos
    terminan apuntando al mismo nombre por datos repetidos).

    Bug real reportado por la clienta (Windows, `migrar_estructura_
    espacio` en el primer arranque después de esta ronda): un `rename`
    de la carpeta COMPLETA puede tirar `PermissionError` ("Acceso
    denegado") si Windows —el Explorador, un antivirus, OneDrive, etc.—
    tiene esa carpeta abierta/bloqueada justo en ese instante, y como
    esto corre en CADA arranque (`init_database`), eso tiraba abajo el
    arranque entero de la aplicación con una excepción sin atrapar —
    mismo tipo de bloqueo ya documentado para `rmdir()` en
    `_migrar_carpeta_imagenes_al_nivel_viejo`, pero acá en el rename en
    sí, antes de que el contenido llegara a moverse. Si el rename
    directo falla, en vez de propagar el error se cae al mismo camino
    que "destino ya existe" (mover archivo por archivo) — un lock sobre
    la carpeta entera no necesariamente bloquea cada archivo individual
    uno por uno. Si ALGÚN archivo puntual sigue bloqueado incluso así,
    se lo deja en `origen` (se reintenta solo en el próximo arranque,
    mismo criterio que el resto de las migraciones de este módulo) en
    vez de interrumpir el resto del proceso."""
    if not origen.exists():
        return
    if not destino.exists():
        try:
            origen.rename(destino)
            _actualizar_rutas_imagenes_bajo_prefijo(conn, origen, destino)
            return
        except OSError:
            destino.mkdir(parents=True, exist_ok=True)
    # Actualiza el prefijo de imágenes POR ENTRADA (no de una sola vez
    # sobre toda `origen`): si alguna entrada puntual no llega a
    # moverse (`continue` abajo), su/s imagen/es tienen que seguir
    # apuntando a `origen`, no a un `destino` donde el archivo real
    # nunca llegó.
    for archivo in origen.iterdir():
        try:
            shutil.move(str(archivo), str(destino / archivo.name))
        except OSError:
            continue
        _actualizar_rutas_imagenes_bajo_prefijo(conn, archivo, destino / archivo.name)
    try:
        origen.rmdir()
    except OSError:
        pass


def _renombrar_carpeta_imagenes_si_cambio(
    conn: sqlite3.Connection, base: Path, nombre_anterior: str, nombre_nuevo: str,
) -> None:
    """Helper compartido por los cuatro `renombrar_carpeta_imagenes_*`
    de abajo: si el nombre no cambió, no toca nada; si cambió, mueve el
    contenido de la carpeta vieja a la nueva (`_mover_contenido_
    carpeta`, conserva los archivos ya cargados, no crea una carpeta
    nueva vacía)."""
    if nombre_nuevo == nombre_anterior:
        return
    carpeta_base_imagenes = base / "Imagenes"
    _mover_contenido_carpeta(conn, carpeta_base_imagenes / nombre_anterior, carpeta_base_imagenes / nombre_nuevo)


def renombrar_carpeta_imagenes_localidad(conn: sqlite3.Connection, id_localidad: int, nombre_anterior: str) -> None:
    """Al cambiar el nombre de una Localidad (`pantalla_localidades`,
    `al_actualizar`), la carpeta de sus imágenes se renombra para
    seguir el nombre descriptivo actual. `nombre_anterior` es el nombre
    de carpeta COMPLETO (`nombre_carpeta_localidad`) con los datos de
    ANTES de guardar.

    No cubre un cambio en cascada de los Edificios/Unidades/
    Consultorios que dependen de esta Localidad (sus carpetas incluyen
    el nombre de la Localidad, pero esas pantallas no saben que la
    Localidad de la que dependen cambió) — limitación conocida, mismo
    criterio documentado desde siempre para Consultorio, no resuelta en
    esta ronda."""
    base = _carpeta_espacio_opcional(conn)
    if base is None:
        return
    fila = _datos_localidad_para_carpeta(conn, id_localidad)
    if fila is None:
        return
    _renombrar_carpeta_imagenes_si_cambio(conn, base, nombre_anterior, nombre_carpeta_localidad(fila["Localidad"]))


def renombrar_carpeta_imagenes_edificio(conn: sqlite3.Connection, id_edificio: int, nombre_anterior: str) -> None:
    """Al cambiar el nombre o la Localidad de un Edificio
    (`pantalla_edificios`, `al_actualizar`), la carpeta de sus imágenes
    se renombra para seguir el nombre descriptivo actual. `nombre_
    anterior` es el nombre de carpeta COMPLETO (`nombre_carpeta_
    edificio`) con los datos de ANTES de guardar — mismas limitaciones
    que `renombrar_carpeta_imagenes_localidad` (no cascada hacia
    Unidad/Consultorio, ni hacia atrás si cambia el nombre de la
    Localidad desde SU pantalla)."""
    base = _carpeta_espacio_opcional(conn)
    if base is None:
        return
    fila = _datos_edificio_para_carpeta(conn, id_edificio)
    if fila is None:
        return
    nombre_nuevo = nombre_carpeta_edificio(fila["Localidad"], fila["Edificio"])
    _renombrar_carpeta_imagenes_si_cambio(conn, base, nombre_anterior, nombre_nuevo)


def renombrar_carpeta_imagenes_unidad(conn: sqlite3.Connection, id_unidad: int, nombre_anterior: str) -> None:
    """Al cambiar el Departamento o el Edificio de una Unidad
    (`pantalla_unidades`, `al_actualizar`), la carpeta de sus imágenes
    se renombra para seguir el nombre descriptivo actual. `nombre_
    anterior` es el nombre de carpeta COMPLETO (`nombre_carpeta_
    unidad`) con los datos de ANTES de guardar — mismas limitaciones
    que `renombrar_carpeta_imagenes_localidad` (no cascada hacia
    Consultorio, ni hacia atrás si cambia el nombre del Edificio o la
    Localidad desde SU pantalla)."""
    base = _carpeta_espacio_opcional(conn)
    if base is None:
        return
    fila = _datos_unidad_para_carpeta(conn, id_unidad)
    if fila is None:
        return
    nombre_nuevo = nombre_carpeta_unidad(fila["Localidad"], fila["Edificio"], fila["Departamento"])
    _renombrar_carpeta_imagenes_si_cambio(conn, base, nombre_anterior, nombre_nuevo)


def renombrar_carpeta_imagenes_consultorio(conn: sqlite3.Connection, id_consultorio: int, nombre_anterior: str) -> None:
    """Al cambiar la Unidad o el Número de un consultorio
    (`pantalla_consultorios`, `al_actualizar`), la carpeta de sus
    imágenes se renombra para seguir el nombre descriptivo actual.
    `nombre_anterior` es el nombre de carpeta COMPLETO (`nombre_carpeta_
    consultorio`) con los datos de ANTES de guardar — mismas
    limitaciones que `renombrar_carpeta_imagenes_localidad` (no cascada
    hacia atrás si cambia el nombre de la Unidad/Edificio/Localidad
    desde SU propia pantalla — editar el consultorio sin cambiar nada
    alcanza para que esta misma función lo reconcilie)."""
    base = _carpeta_espacio_opcional(conn)
    if base is None:
        return
    fila = _datos_consultorio_para_carpeta(conn, id_consultorio)
    if fila is None:
        return
    nombre_nuevo = nombre_carpeta_consultorio(
        fila["Localidad"], fila["Edificio"], fila["Departamento"], fila["NumeroConsultorio"],
    )
    _renombrar_carpeta_imagenes_si_cambio(conn, base, nombre_anterior, nombre_nuevo)


# (alcance, columna_de_id, dato_descriptivo). `dato_descriptivo` recibe la
# fila de `_datos_*_para_carpeta` y devuelve el nombre de carpeta —
# usado por `carpeta_imagenes` para no repetir cuatro veces el mismo
# "buscar datos, armar nombre, migrar lo viejo si hace falta".
_DATOS_PARA_CARPETA: dict = {
    "Localidad": (_datos_localidad_para_carpeta, lambda f: nombre_carpeta_localidad(f["Localidad"])),
    "Edificio": (_datos_edificio_para_carpeta, lambda f: nombre_carpeta_edificio(f["Localidad"], f["Edificio"])),
    "Unidad": (
        _datos_unidad_para_carpeta,
        lambda f: nombre_carpeta_unidad(f["Localidad"], f["Edificio"], f["Departamento"]),
    ),
    "Consultorio": (
        _datos_consultorio_para_carpeta,
        lambda f: nombre_carpeta_consultorio(f["Localidad"], f["Edificio"], f["Departamento"], f["NumeroConsultorio"]),
    ),
}
# Antes de este cambio, Consultorio ya tenía un nombre descriptivo
# propio, pero con guiones y sin Localidad ("Consultorio - {Edificio} -
# {Unidad} - {Número}") — una carpeta armada con esa fórmula vieja
# también se migra sola al nombre nuevo la primera vez que se accede a
# ese consultorio, además de la migración desde el esquema por ID que
# ya tenían los cuatro alcances (ver `carpeta_imagenes`).
_FORMATO_CONSULTORIO_ANTERIOR = (
    lambda f: _CARACTERES_INVALIDOS_CARPETA.sub(
        "_", f"Consultorio - {f['Edificio'] or '?'} - {f['Departamento'] or '?'} - {f['NumeroConsultorio']}"
    ).strip()
)


def carpeta_imagenes(conn: sqlite3.Connection, alcance: str, id_valor: int | None = None) -> Path:
    """"{Espacio}/Imagenes/{Alcance}" (alcance "Espacio", sin id: imágenes
    generales del sistema) bajo la carpeta base. La crea si hace falta —
    directo a la par de "Profesionales" (antes dentro de "Archivos
    varios", ver "aplanar Archivos varios" en el docstring del módulo;
    `migrar_estructura_espacio`/`_aplanar_archivos_varios` ya corrieron
    para entonces, en cada arranque, así que acá no hace falta ninguna
    migración propia).

    Para "Localidad", "Edificio", "Unidad" y "Consultorio" usa en
    cambio el nombre descriptivo de cada nivel (`nombre_carpeta_
    localidad`/`..._edificio`/`..._unidad`/`..._consultorio`, pedido
    explícito de la clienta) — y, si todavía existe la carpeta vieja
    basada en ID ("{Alcance}_{id}", de antes de este cambio) sin la
    nueva, la migra sola la primera vez que se accede a las imágenes de
    ese registro, sin que haga falta renombrar nada a mano. Consultorio
    además migra, de la misma forma, desde su formato descriptivo
    anterior con guiones (ver `_FORMATO_CONSULTORIO_ANTERIOR`)."""
    base = carpeta_espacio(conn)
    carpeta_base_imagenes = base / "Imagenes"
    datos = _DATOS_PARA_CARPETA.get(alcance)
    if datos is not None and id_valor is not None:
        buscar_fila, armar_nombre = datos
        fila = buscar_fila(conn, id_valor)
        nombre = armar_nombre(fila) if fila is not None else f"{alcance}_{id_valor}"
        carpeta = carpeta_base_imagenes / nombre
        carpeta_vieja_por_id = carpeta_base_imagenes / f"{alcance}_{id_valor}"
        if carpeta_vieja_por_id != carpeta:
            _mover_contenido_carpeta(conn, carpeta_vieja_por_id, carpeta)
        if alcance == "Consultorio" and fila is not None:
            carpeta_vieja_con_guiones = carpeta_base_imagenes / _FORMATO_CONSULTORIO_ANTERIOR(fila)
            if carpeta_vieja_con_guiones != carpeta:
                _mover_contenido_carpeta(conn, carpeta_vieja_con_guiones, carpeta)
    else:
        nombre = alcance if id_valor is None else f"{alcance}_{id_valor}"
        carpeta = carpeta_base_imagenes / nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def resincronizar_carpetas_imagenes(conn: sqlite3.Connection) -> int:
    """Pedido explícito de la clienta ("tengo las carpetas de imágenes de
    los consultorios con el formato viejo, ¿cómo hago para pasarlas al
    nuevo formato de una manera sencilla?"): `carpeta_imagenes` ya migra
    sola la carpeta de UN registro puntual cada vez que se accede a sus
    imágenes (ver su docstring), pero eso significaba, en la práctica,
    tener que entrar uno por uno a cada Localidad/Edificio/Unidad/
    Consultorio para que se renombrara. Esta función recorre TODOS los
    registros existentes de los cuatro alcances y dispara esa misma
    migración para cada uno que todavía tenga una carpeta vieja en
    disco — se llama sola en cada arranque (`app.db.init_db.
    init_database`, mismo criterio que `app.negocio.pagos.
    reconciliar_saldos_cruzados`), así que no hace falta ningún paso
    manual: la próxima vez que se abra el sistema, ya están todas al día.

    Solo toca un registro si encuentra, en disco, su carpeta vieja
    (basada en ID, o — para Consultorio — el formato descriptivo anterior
    con guiones): un registro que nunca tuvo imágenes cargadas no tiene
    ninguna carpeta vieja que migrar, así que no se le crea una carpeta
    nueva vacía de la nada (a diferencia de llamar a `carpeta_imagenes`
    directo, que SIEMPRE crea la carpeta si no existe). Sin efecto si la
    carpeta base de archivos todavía no está configurada. Devuelve la
    cantidad de carpetas migradas, para quien quiera loguearlo — el
    llamador de `init_database` no hace nada con el valor. Corre
    DESPUÉS de `migrar_estructura_espacio` (ver `init_database`) — si no,
    buscaría "Imagenes" en una ruta que todavía no existe la primera vez
    que se abre el sistema después de esa ronda."""
    base_raw = carpeta_base(conn)
    if base_raw is None:
        return 0
    base = base_raw / nombre_carpeta_espacio(conn)
    carpeta_base_imagenes = base / "Imagenes"
    if not carpeta_base_imagenes.is_dir():
        return 0

    migradas = 0
    for alcance, (buscar_fila, armar_nombre) in _DATOS_PARA_CARPETA.items():
        ids = [f[0] for f in conn.execute(f"SELECT Id{alcance} FROM {alcance}").fetchall()]
        for id_valor in ids:
            fila = buscar_fila(conn, id_valor)
            if fila is None:
                continue
            nombre_nuevo = armar_nombre(fila)
            carpeta_vieja_por_id = carpeta_base_imagenes / f"{alcance}_{id_valor}"
            necesita_migrar = carpeta_vieja_por_id.is_dir() and carpeta_vieja_por_id.name != nombre_nuevo
            if not necesita_migrar and alcance == "Consultorio":
                carpeta_vieja_guiones = carpeta_base_imagenes / _FORMATO_CONSULTORIO_ANTERIOR(fila)
                necesita_migrar = carpeta_vieja_guiones.is_dir() and carpeta_vieja_guiones.name != nombre_nuevo
            if necesita_migrar:
                carpeta_imagenes(conn, alcance, id_valor)
                migradas += 1
    return migradas


def carpeta_liquidaciones_simuladas(conn: sqlite3.Connection) -> Path:
    """"{Espacio}/Liquidaciones simuladas" bajo la carpeta base — carpeta
    ÚNICA compartida por todos los profesionales (a diferencia de
    `carpeta_profesional`, una por código): la retención acá es corta
    (`limpiar_liquidaciones_simuladas_antiguas`), no hace falta separar
    por profesional. La crea si hace falta. Directo a la par de
    "Profesionales" (antes dentro de "Archivos varios" — ver "aplanar
    Archivos varios" en el docstring del módulo; `migrar_estructura_
    espacio`/`_aplanar_archivos_varios` ya corrieron para entonces, en
    cada arranque, así que acá no hace falta ninguna migración propia)."""
    carpeta = carpeta_espacio(conn) / SUBCARPETA_LIQUIDACIONES_SIMULADAS
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def destino_sin_colision(carpeta: Path, nombre: str) -> Path:
    """Ruta de destino para copiar `nombre` a `carpeta` sin pisar un
    archivo existente: si ya hay uno con ese nombre, agrega " (2)", " (3)"
    etc. antes de la extensión."""
    destino = carpeta / nombre
    if not destino.exists():
        return destino
    base, ext = destino.stem, destino.suffix
    i = 2
    while (carpeta / f"{base} ({i}){ext}").exists():
        i += 1
    return carpeta / f"{base} ({i}){ext}"


def vaciar_carpeta(carpeta: Path) -> int:
    """Elimina todos los archivos sueltos de `carpeta` (no subcarpetas).
    Devuelve la cantidad borrada. No falla si la carpeta no existe."""
    if not carpeta.exists():
        return 0
    borrados = 0
    for archivo in carpeta.iterdir():
        if archivo.is_file():
            archivo.unlink()
            borrados += 1
    return borrados


def limpiar_liquidaciones_antiguas(carpeta: Path, hoy: date) -> int:
    """Borra, dentro de `carpeta` (Profesionales/{codigo}), los PDF de
    liquidación de períodos con más de un año de antigüedad respecto de
    `hoy`. El nombre de archivo empieza siempre con "AAAA-MM - Liquidación
    ..." (ver `app.pdf.liquidacion_pdf._nombre_archivo`), así que alcanza
    con comparar el prefijo de 7 caracteres."""
    if not carpeta.exists():
        return 0
    limite_anio = hoy.year - _RETENCION_LIQUIDACIONES_ANIOS
    periodo_limite = f"{limite_anio:04d}-{hoy.month:02d}"
    borrados = 0
    for archivo in carpeta.iterdir():
        if not archivo.is_file() or not archivo.name.endswith(".pdf"):
            continue
        periodo = archivo.name[:7]
        if len(periodo) == 7 and periodo[4] == "-" and periodo < periodo_limite:
            archivo.unlink()
            borrados += 1
    return borrados


def limpiar_liquidaciones_simuladas_antiguas(carpeta: Path, hoy: date) -> int:
    """Pedido explícito de la clienta: "que se vayan conservando las
    liquidaciones [simuladas] de los últimos 3 meses y que luego se
    vayan eliminando a través de un proceso con el avance de mes" — mismo
    mecanismo que `limpiar_liquidaciones_antiguas` (compara el prefijo
    "AAAA-MM" del nombre de archivo, ver `app.pdf.liquidacion_simulada_
    pdf.nombre_archivo_liquidacion_simulada`), pero con una retención en
    MESES en vez de años, sobre la carpeta única `carpeta_liquidaciones_
    simuladas` (no una por profesional)."""
    if not carpeta.exists():
        return 0
    periodo_limite = sumar_meses(f"{hoy.year:04d}-{hoy.month:02d}", -_RETENCION_LIQUIDACIONES_SIMULADAS_MESES)
    borrados = 0
    for archivo in carpeta.iterdir():
        if not archivo.is_file() or not archivo.name.endswith(".pdf"):
            continue
        periodo = archivo.name[:7]
        if len(periodo) == 7 and periodo[4] == "-" and periodo < periodo_limite:
            archivo.unlink()
            borrados += 1
    return borrados


def aplicar_cambio_codigo(conn: sqlite3.Connection, registro_anterior: sqlite3.Row, valores_nuevos: dict, hoy: date) -> None:
    """Hook llamado por la pantalla de Profesionales después de guardar una
    edición: si cambió la categoría y/o el código, registra el cambio en
    HistorialCodigo. Si cambió el código, el tratamiento, el nombre o el
    apellido (cualquiera de los cuatro que componen el nombre de la
    carpeta, ver `nombre_carpeta_profesional`), renombra en disco la
    carpeta Profesionales/{...} conservando los archivos y aplica en el
    mismo proceso la limpieza de liquidaciones con más de un año.

    `valores_nuevos` llega con el valor YA actualizado en la base (este
    hook corre después de `repositorio.actualizar`, que ya hizo commit)
    — por eso el nombre de carpeta ANTERIOR se calcula a partir de
    `registro_anterior` (la fila de antes de guardar) en vez de volver a
    consultar la base por el código viejo, que ya no existe ahí."""
    categoria_anterior = registro_anterior["CategoriaProfesional"]
    codigo_anterior = registro_anterior["IdCodigo"]
    categoria_nueva = valores_nuevos.get("CategoriaProfesional", categoria_anterior)
    codigo_nuevo = valores_nuevos.get("IdCodigo", codigo_anterior)

    if categoria_nueva != categoria_anterior or codigo_nuevo != codigo_anterior:
        conn.execute(
            "INSERT INTO HistorialCodigo "
            "(IdProfesional, CategoriaAnterior, CodigoAnterior, CategoriaNueva, CodigoNuevo, FechaCambio) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                registro_anterior["IdProfesional"], categoria_anterior, codigo_anterior,
                categoria_nueva, codigo_nuevo, hoy.isoformat(),
            ),
        )
        conn.commit()

    nombre_carpeta_anterior = nombre_carpeta_profesional(
        codigo_anterior, registro_anterior["Tratamiento"], registro_anterior["NombrePila"], registro_anterior["Apellido"],
    )
    nombre_carpeta_nuevo = nombre_carpeta_profesional(
        codigo_nuevo,
        valores_nuevos.get("Tratamiento", registro_anterior["Tratamiento"]),
        valores_nuevos.get("NombrePila", registro_anterior["NombrePila"]),
        valores_nuevos.get("Apellido", registro_anterior["Apellido"]),
    )
    if nombre_carpeta_nuevo != nombre_carpeta_anterior and carpeta_base(conn) is not None:
        renombrar_carpeta_profesional(conn, nombre_carpeta_anterior, nombre_carpeta_nuevo)
        if codigo_nuevo:
            limpiar_liquidaciones_antiguas(carpeta_profesional(conn, codigo_nuevo), hoy)


def renombrar_carpeta_profesional(conn: sqlite3.Connection, nombre_carpeta_anterior: str | None, nombre_carpeta_nuevo: str | None) -> None:
    """Al cambiar el código, tratamiento, nombre o apellido de un
    profesional, la carpeta con sus archivos se renombra (no se crea una
    nueva vacía): se conservan todas las liquidaciones ya generadas bajo
    el nombre anterior. Los parámetros son el nombre de carpeta COMPLETO
    (`nombre_carpeta_profesional`), no solo el código."""
    if not nombre_carpeta_nuevo or nombre_carpeta_anterior == nombre_carpeta_nuevo:
        return
    base = _carpeta_espacio_opcional(conn)
    if base is None:
        return
    carpeta_anterior = base / "Profesionales" / nombre_carpeta_anterior if nombre_carpeta_anterior else None
    carpeta_nueva = base / "Profesionales" / nombre_carpeta_nuevo
    if carpeta_anterior and carpeta_anterior.exists():
        carpeta_nueva.parent.mkdir(parents=True, exist_ok=True)
        if carpeta_nueva.exists():
            for archivo in carpeta_anterior.iterdir():
                shutil.move(str(archivo), str(carpeta_nueva / archivo.name))
            carpeta_anterior.rmdir()
        else:
            shutil.move(str(carpeta_anterior), str(carpeta_nueva))
    else:
        carpeta_nueva.mkdir(parents=True, exist_ok=True)


def carpeta_facturacion_mensual(conn: sqlite3.Connection) -> Path:
    """"Módulo personal y familiar/Facturación mensual" bajo la carpeta
    base — pedido explícito de la clienta ("Exportar a PDF" de "Listado
    por período"), carpeta ÚNICA (no por período: el nombre de archivo
    ya identifica el período, ver `app.pdf.facturacion_mensual_pdf.
    nombre_archivo_facturacion_mensual`). La crea si hace falta."""
    return carpeta_modulo_personal(conn, "Facturación mensual")


# --------------------------------------------------------- comprobantes de pago (Control de pagos)


def carpeta_comprobantes_pago(conn: sqlite3.Connection, periodo: str) -> Path:
    """"Módulo personal y familiar/Comprobantes de pagos/{yyyy}/{yyyy-mm}"
    bajo la carpeta base — una por cada Período de `InstanciaControlPago`
    (ya en formato "yyyy-mm"). La crea si hace falta."""
    anio = periodo.split("-")[0]
    carpeta = carpeta_modulo_personal(conn, "Comprobantes de pagos") / anio / periodo
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _nombre_base_comprobante_pago(periodo: str, nombre_concepto: str, texto_afectacion: str) -> str:
    texto = f"{periodo} - {nombre_concepto} - {texto_afectacion}"
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def _coincide_comprobante(archivo: Path, prefijo: str) -> bool:
    """`archivo` es UN comprobante de ese período/concepto/afectación si
    su nombre (sin extensión) es exactamente el prefijo armado, o el
    prefijo + " (n)" (el numerador de pagos parciales, ver `subir_
    comprobante_pago`) — no un `startswith` suelto, para no confundir
    "Edenor" con "Edenor 2" si dos conceptos tuvieran nombres parecidos."""
    return archivo.stem == prefijo or archivo.stem.startswith(f"{prefijo} (")


def listar_comprobantes_pago(
    conn: sqlite3.Connection, periodo: str, nombre_concepto: str, texto_afectacion: str,
) -> list[Path]:
    """Todos los comprobantes ya subidos para este período/concepto —
    ninguno persiste en la base, se resuelven siempre escaneando la
    carpeta (ver el docstring del módulo). Lista vacía si no hay
    ninguno (o si la carpeta base todavía no está configurada — a
    diferencia de `carpeta_comprobantes_pago`, listar nunca falla ni
    crea ninguna carpeta de la nada)."""
    base = carpeta_base(conn)
    if base is None:
        return []
    carpeta = base / SUBCARPETA_MODULO_PERSONAL / "Comprobantes de pagos" / periodo.split("-")[0] / periodo
    if not carpeta.is_dir():
        return []
    prefijo = _nombre_base_comprobante_pago(periodo, nombre_concepto, texto_afectacion)
    return sorted(a for a in carpeta.iterdir() if a.is_file() and _coincide_comprobante(a, prefijo))


def subir_comprobante_pago(
    conn: sqlite3.Connection, periodo: str, nombre_concepto: str, texto_afectacion: str, ruta_origen: Path,
) -> Path:
    """Pedido explícito de la clienta: "cuando se sube el archivo al
    completar el proceso lo borra desde la carpeta original desde donde
    se está levantando, y lo guarda donde corresponde con el formato
    'yyyy-mm - {Nombre} - {Afectación}'... se puede subir mas de un
    comprobante en el caso de hacer algún pago parcial, diferencia uno y
    otro con un número al final del nombre" — el primero sin numerar, el
    segundo "(2)", etc., según cuántos haya ya subidos (se recalcula
    solo: borrar el primero y volver a subir uno nuevo lo deja otra vez
    sin numerar, sin que haga falta ningún contador aparte)."""
    existentes = listar_comprobantes_pago(conn, periodo, nombre_concepto, texto_afectacion)
    numero = len(existentes) + 1
    sufijo = "" if numero == 1 else f" ({numero})"
    prefijo = _nombre_base_comprobante_pago(periodo, nombre_concepto, texto_afectacion)
    destino = carpeta_comprobantes_pago(conn, periodo) / f"{prefijo}{sufijo}{ruta_origen.suffix}"
    shutil.move(str(ruta_origen), str(destino))
    return destino


def descargar_comprobantes_pago(
    conn: sqlite3.Connection, periodo: str, nombre_concepto: str, texto_afectacion: str, carpeta_destino: Path,
) -> list[Path]:
    """Pedido explícito de la clienta: "Descargar comprobante de pago"...
    si hay mas de uno descarga todos los que haya en ese período" — copia
    (no mueve) cada comprobante a `carpeta_destino`, sin pisar un archivo
    que ya esté ahí con el mismo nombre (`destino_sin_colision`)."""
    destinos = []
    for archivo in listar_comprobantes_pago(conn, periodo, nombre_concepto, texto_afectacion):
        destino = destino_sin_colision(carpeta_destino, archivo.name)
        shutil.copy2(str(archivo), str(destino))
        destinos.append(destino)
    return destinos


def eliminar_comprobantes_pago(
    conn: sqlite3.Connection, periodo: str, nombre_concepto: str, texto_afectacion: str,
) -> int:
    """Pedido explícito de la clienta: "Eliminar comprobante de pago"...
    si hay mas de uno elimina todos los que haya en ese período" —
    devuelve la cantidad borrada."""
    archivos = listar_comprobantes_pago(conn, periodo, nombre_concepto, texto_afectacion)
    for archivo in archivos:
        archivo.unlink()
    return len(archivos)


# ------------------------------------------------------------------- factura maestra (Control de pagos)


def _nombre_base_factura_maestra(id_concepto: int, nombre_concepto: str) -> str:
    """A diferencia de los comprobantes de pago (que arriesgan compartir
    slot si dos conceptos comparten Nombre+Afectación, caso extremo), la
    factura maestra es UN único archivo por concepto — suma `IdConcepto`
    (identidad real y estable, mismo criterio que `sincronizar_gasto_
    operativo`) para que dos conceptos con el mismo Nombre nunca
    compartan ni se pisen el archivo."""
    texto = f"{nombre_concepto} (ID {id_concepto})"
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def ruta_factura_maestra(conn: sqlite3.Connection, id_concepto: int, nombre_concepto: str) -> Path | None:
    """La factura maestra ya subida de este concepto, o `None` si todavía
    no se subió ninguna (o si la carpeta base todavía no está
    configurada, o la carpeta "Factura maestra" todavía no existe) — no
    persiste en la base, se resuelve siempre escaneando la carpeta (ver
    el docstring del módulo); nunca falla ni crea ninguna carpeta de la
    nada."""
    base = carpeta_base(conn)
    if base is None:
        return None
    carpeta = base / SUBCARPETA_MODULO_PERSONAL / "Factura maestra"
    if not carpeta.is_dir():
        return None
    prefijo = _nombre_base_factura_maestra(id_concepto, nombre_concepto)
    return next((a for a in carpeta.iterdir() if a.is_file() and a.stem == prefijo), None)


def subir_factura_maestra(conn: sqlite3.Connection, id_concepto: int, nombre_concepto: str, ruta_origen: Path) -> Path:
    """Pedido explícito de la clienta: "vamos a subir un único archivo
    que va a servir de referencia del servicio o cargo que se esta
    abonando, no hace falta guardar todos, solo con una es suficiente.
    Puedo reemplazar archivos subidos con alguno nuevo" — borra la
    anterior (si había, sea la extensión que sea) antes de mover la
    nueva, igual que "borra desde la carpeta original" de los
    comprobantes de pago."""
    anterior = ruta_factura_maestra(conn, id_concepto, nombre_concepto)
    if anterior is not None:
        anterior.unlink()
    carpeta = carpeta_modulo_personal(conn, "Factura maestra")
    prefijo = _nombre_base_factura_maestra(id_concepto, nombre_concepto)
    destino = carpeta / f"{prefijo}{ruta_origen.suffix}"
    shutil.move(str(ruta_origen), str(destino))
    return destino


# ------------------------------------------------------------------- facturas emitidas (Facturación mensual)


def carpeta_facturas_emitidas(conn: sqlite3.Connection, periodo: str) -> Path:
    """"Módulo personal y familiar/Facturas emitidas/{yyyy}/{yyyy-mm}"
    bajo la carpeta base — pedido explícito de la clienta: "agregame un
    botón para subir un comprobante o factura, cuando lo hago levanta y
    borra un archivo de la ruta que selecciono y lo guarda en una nueva
    carpeta dentro de la carpeta madre de archivos... dentro de
    'Facturas emitidas', dentro de '{yyyy}', dentro de '{yyyy-mm}'" —
    mismo patrón de carpetas que Comprobantes de pago. La crea si hace
    falta."""
    anio = periodo.split("-")[0]
    carpeta = carpeta_modulo_personal(conn, "Facturas emitidas") / anio / periodo
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _nombre_base_factura_emitida(nombre: str, cuit: str | None) -> str:
    cuit_plano = (cuit or "").replace("-", "").replace(" ", "")
    texto = f"{nombre} - CUIT {cuit_plano}" if cuit_plano else nombre
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def ruta_factura_emitida(conn: sqlite3.Connection, periodo: str, nombre: str, cuit: str | None) -> Path | None:
    """La factura/comprobante ya subido para esta fila de "Facturas
    para emitir" (identificada por Nombre + CUIT, dentro del período),
    o `None` si todavía no se subió ninguno — no persiste en la base,
    se resuelve siempre escaneando la carpeta (mismo criterio que
    Factura maestra/Comprobantes de pago). Nunca falla ni crea ninguna
    carpeta de la nada."""
    base = carpeta_base(conn)
    if base is None:
        return None
    carpeta = base / SUBCARPETA_MODULO_PERSONAL / "Facturas emitidas" / periodo.split("-")[0] / periodo
    if not carpeta.is_dir():
        return None
    prefijo = _nombre_base_factura_emitida(nombre, cuit)
    return next((a for a in carpeta.iterdir() if a.is_file() and a.stem == prefijo), None)


def subir_factura_emitida(
    conn: sqlite3.Connection, periodo: str, nombre: str, cuit: str | None, ruta_origen: Path,
) -> Path:
    """Pedido explícito de la clienta — ver `carpeta_facturas_
    emitidas`. Un único archivo por fila (mismo criterio que Factura
    maestra: "Puedo reemplazar archivos subidos con alguno nuevo" —
    subir uno nuevo borra el anterior, sea la extensión que sea, antes
    de mover el nuevo)."""
    anterior = ruta_factura_emitida(conn, periodo, nombre, cuit)
    if anterior is not None:
        anterior.unlink()
    carpeta = carpeta_facturas_emitidas(conn, periodo)
    prefijo = _nombre_base_factura_emitida(nombre, cuit)
    destino = carpeta / f"{prefijo}{ruta_origen.suffix}"
    shutil.move(str(ruta_origen), str(destino))
    return destino


# ------------------------------------------------------------------- Rendición IT Expert SRL (Facturación mensual)


def carpeta_rendicion_it_expert(conn: sqlite3.Connection, periodo: str) -> Path:
    """"Módulo personal y familiar/Rendición IT Expert SRL/{yyyy}/
    {yyyy-mm}" bajo la carpeta base — pedido explícito de la clienta
    sobre las facturas de terceros de esta solapa: "cargar comprobantes
    si es necesario para que queden guardados". Mismo patrón de
    carpetas que Facturas emitidas/Comprobantes de pago. La crea si
    hace falta."""
    anio = periodo.split("-")[0]
    carpeta = carpeta_modulo_personal(conn, "Rendición IT Expert SRL") / anio / periodo
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _nombre_base_comprobante_tercero_it_expert(periodo: str, detalle: str | None, emisor: str | None) -> str:
    """Pedido explícito de la clienta: "Al subir el comprobante, que le
    cambie el nombre al archivo, que tenga este formato 'yyyy-mm -
    {Detalle} - {Emisor}.PDF'" — igual que `_nombre_base_factura_
    emitida`, se arriesga a que dos filas con el mismo Detalle+Emisor
    en el mismo período compartan nombre (mismo criterio ya aceptado en
    ese otro caso: "dos conceptos pueden compartir Nombre")."""
    partes = [periodo] + [parte for parte in (detalle, emisor) if parte]
    texto = " - ".join(partes)
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def ruta_comprobante_tercero_it_expert(
    conn: sqlite3.Connection, periodo: str, detalle: str | None, emisor: str | None,
) -> Path | None:
    """El comprobante ya subido para esta fila de "facturas de
    terceros" (identificada por Período+Detalle+Emisor, el mismo texto
    con el que se nombra el archivo — ver `_nombre_base_comprobante_
    tercero_it_expert`), o `None` si todavía no se subió ninguno. No
    persiste en la base, se resuelve siempre escaneando la carpeta
    (mismo criterio que el resto de los comprobantes del sistema).
    Nunca falla ni crea ninguna carpeta de la nada."""
    base = carpeta_base(conn)
    if base is None:
        return None
    carpeta = base / SUBCARPETA_MODULO_PERSONAL / "Rendición IT Expert SRL" / periodo.split("-")[0] / periodo
    if not carpeta.is_dir():
        return None
    prefijo = _nombre_base_comprobante_tercero_it_expert(periodo, detalle, emisor)
    return next((a for a in carpeta.iterdir() if a.is_file() and a.stem == prefijo), None)


def subir_comprobante_tercero_it_expert(
    conn: sqlite3.Connection, periodo: str, detalle: str | None, emisor: str | None, ruta_origen: Path,
) -> Path:
    """Sube/reemplaza el comprobante de una fila de "facturas de
    terceros" — un único archivo por fila (mismo criterio que Factura
    maestra/Facturas emitidas: subir uno nuevo borra el anterior antes
    de mover el nuevo)."""
    anterior = ruta_comprobante_tercero_it_expert(conn, periodo, detalle, emisor)
    if anterior is not None:
        anterior.unlink()
    carpeta = carpeta_rendicion_it_expert(conn, periodo)
    prefijo = _nombre_base_comprobante_tercero_it_expert(periodo, detalle, emisor)
    destino = carpeta / f"{prefijo}{ruta_origen.suffix}"
    shutil.move(str(ruta_origen), str(destino))
    return destino


def _nombre_base_comprobante_propia_it_expert(periodo: str, comprobante: str | None, emisor: str | None) -> str:
    """Pedido explícito de la clienta: "que los botones de arriba de la
    tabla 'Facturas familiares' sean los mismos e iguales que los que
    están arriba de 'Facturas de terceros'... agregá el botón de
    'Subir comprobante' con el mismo comportamiento arriba de la
    primer tabla" — mismo criterio que `_nombre_base_comprobante_
    tercero_it_expert`, pero identificando la fila por Comprobante+
    Emisor (esta tabla no tiene columna "Detalle", "Comprobante" ya es
    el número de factura que distingue una fila de otra)."""
    partes = [periodo] + [parte for parte in (comprobante, emisor) if parte]
    texto = " - ".join(partes)
    return _CARACTERES_INVALIDOS_CARPETA.sub("_", texto).strip()


def ruta_comprobante_propia_it_expert(
    conn: sqlite3.Connection, periodo: str, comprobante: str | None, emisor: str | None,
) -> Path | None:
    """El comprobante ya subido para esta fila de "Facturas familiares"
    (identificada por Período+Comprobante+Emisor), o `None` si todavía
    no se subió ninguno — mismo criterio que `ruta_comprobante_tercero_
    it_expert`: nunca falla ni crea ninguna carpeta de la nada."""
    base = carpeta_base(conn)
    if base is None:
        return None
    carpeta = base / SUBCARPETA_MODULO_PERSONAL / "Rendición IT Expert SRL" / periodo.split("-")[0] / periodo
    if not carpeta.is_dir():
        return None
    prefijo = _nombre_base_comprobante_propia_it_expert(periodo, comprobante, emisor)
    return next((a for a in carpeta.iterdir() if a.is_file() and a.stem == prefijo), None)


def subir_comprobante_propia_it_expert(
    conn: sqlite3.Connection, periodo: str, comprobante: str | None, emisor: str | None, ruta_origen: Path,
) -> Path:
    """Sube/reemplaza el comprobante de una fila de "Facturas
    familiares" — mismo criterio que `subir_comprobante_tercero_it_
    expert` (un único archivo por fila, reemplaza al anterior)."""
    anterior = ruta_comprobante_propia_it_expert(conn, periodo, comprobante, emisor)
    if anterior is not None:
        anterior.unlink()
    carpeta = carpeta_rendicion_it_expert(conn, periodo)
    prefijo = _nombre_base_comprobante_propia_it_expert(periodo, comprobante, emisor)
    destino = carpeta / f"{prefijo}{ruta_origen.suffix}"
    shutil.move(str(ruta_origen), str(destino))
    return destino


# ------------------------------------------------------------------- sonidos de alerta (Configuración general)

# Literal, coincide con `gui_main.categoria_sistema` — mismo criterio que
# `SUBCARPETA_MODULO_PERSONAL` (coincide con `gui_main.categoria_modulos_
# extendidos`), ninguna de las dos se deriva en vivo porque esta carpeta no
# tiene por qué renombrarse si la clienta cambia el nombre del espacio (a
# diferencia de "{Espacio}", esta sección no es específica de un espacio).
SUBCARPETA_PARAMETROS_SISTEMA = "Parámetros del sistema"
_SUBCARPETA_SONIDOS_SISTEMA = "Sonidos de sistema"
# Pedido explícito de la clienta: "no se si los sonidos conviene
# cargarlos en una carpeta con el nombre de la sección como los otras, y
# dentro de esa carpeta una carpeta que diga 'Sonidos de sistema' y
# adentro de ella otras subcarpetas por cada evento" — una subcarpeta por
# cada uno de los cuatro tipos de alerta (columna de `Configuracion` →
# nombre de carpeta).
_NOMBRES_CARPETA_EVENTO_SONIDO: dict[str, str] = {
    "SonidoExito": "Éxito",
    "SonidoError": "Error",
    "SonidoAdvertencia": "Advertencia",
    "SonidoConfirmacion": "Confirmación",
}


def carpeta_sonidos_evento(conn: sqlite3.Connection, columna: str) -> Path:
    """""Parámetros del sistema/Sonidos de sistema/{Evento}"" bajo la
    carpeta base (ver el docstring de arriba). La crea si hace falta."""
    carpeta = (
        _requerir_carpeta_base(conn) / SUBCARPETA_PARAMETROS_SISTEMA
        / _SUBCARPETA_SONIDOS_SISTEMA / _NOMBRES_CARPETA_EVENTO_SONIDO[columna]
    )
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def listar_sonidos_evento(conn: sqlite3.Connection, columna: str) -> list[Path]:
    """Todos los sonidos ya subidos para este tipo de alerta — ninguno
    persiste en la base, se resuelven siempre escaneando la carpeta
    (mismo criterio que Comprobantes de pago/Factura maestra, ver más
    arriba). Lista vacía si no hay ninguno (o si la carpeta base todavía
    no está configurada) — a diferencia de `carpeta_sonidos_evento`,
    listar nunca falla ni crea ninguna carpeta de la nada."""
    base = carpeta_base(conn)
    if base is None:
        return []
    carpeta = base / SUBCARPETA_PARAMETROS_SISTEMA / _SUBCARPETA_SONIDOS_SISTEMA / _NOMBRES_CARPETA_EVENTO_SONIDO[columna]
    if not carpeta.is_dir():
        return []
    return sorted(a for a in carpeta.iterdir() if a.is_file())


def subir_sonido_evento(conn: sqlite3.Connection, columna: str, ruta_origen: Path) -> Path:
    """Pedido explícito de la clienta: "se pueden poner varios sonidos
    por evento, como para que al azar el sistema seleccione uno de los
    elegidos" — copia (no mueve: a diferencia de un comprobante de pago,
    que es un documento de una sola vez, un sonido puede ser un archivo
    de referencia que la clienta quiera conservar donde ya estaba)
    `ruta_origen` a la carpeta de este evento, sin pisar un archivo que
    ya esté ahí con el mismo nombre (`destino_sin_colision`)."""
    destino = destino_sin_colision(carpeta_sonidos_evento(conn, columna), ruta_origen.name)
    shutil.copy2(str(ruta_origen), str(destino))
    return destino


def eliminar_sonido_evento(conn: sqlite3.Connection, columna: str, nombre_archivo: str) -> None:
    """Elimina un sonido puntual (por nombre de archivo, ver `listar_
    sonidos_evento`) de la carpeta de este evento."""
    archivo = carpeta_sonidos_evento(conn, columna) / nombre_archivo
    if archivo.is_file():
        archivo.unlink()


def elegir_sonido_al_azar(conn: sqlite3.Connection, columna: str) -> Path | None:
    """Pedido explícito de la clienta: "por ejemplo si tengo 10 cargados
    por proceso exitoso va ejecutando al azar uno de ellos cada vez" —
    `None` si todavía no se cargó ningún sonido para este tipo (el
    llamador cae entonces al mecanismo viejo de un único archivo, ver
    `app.gui.widgets.sonidos`)."""
    sonidos = listar_sonidos_evento(conn, columna)
    return random.choice(sonidos) if sonidos else None
