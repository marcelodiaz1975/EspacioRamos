"""Pantallas de catálogo (Localidades, Edificios, Unidades, Consultorios,
Responsables, Tipos de licencia, Listas editables, Condiciones y normas,
Profesiones, Placas, Fechas especiales) — todas construidas sobre
PantallaCRUD, sin código bespoke por tabla. ("Gastos operativos" tenía
su propia pantalla acá, armada con este mismo mecanismo genérico —
rediseño completo a pedido de la clienta, ahora vive como panel
bespoke en `app.gui.pantallas.balance._PanelGastos`, la solapa "Gastos"
de "Balance del negocio".)
("Mensajes predefinidos" vive aparte, en mensajes_predefinidos.py — tiene
filtro y vista previa propios, sección 5.5. El esquema de descuentos NO
tiene pantalla de catálogo propia — se maneja y se visualiza únicamente
desde la solapa "Esquema de descuentos" de Aumentos y descuentos, ver
app/gui/pantallas/aumentos.py.)"""
from __future__ import annotations

import sqlite3

from PySide6.QtWidgets import QFrame, QLabel, QMessageBox, QTextEdit, QVBoxLayout, QWidget

from app.gui.crud_generico import Campo, PantallaCRUD, campos_libres
from app.gui.widgets.campos_facturacion_mensual import campos_incluir_listado_facturacion, habilitar_segun_incluir_listado
from app.negocio.facturacion_mensual import CONCEPTO_A_FACTURAR_PACIENTES_DE_CELESTE
from app.gui.widgets.procesando import Procesando
from app.negocio.archivos_generados import (
    nombre_carpeta_consultorio,
    nombre_carpeta_edificio,
    nombre_carpeta_localidad,
    nombre_carpeta_unidad,
    renombrar_carpeta_imagenes_consultorio,
    renombrar_carpeta_imagenes_edificio,
    renombrar_carpeta_imagenes_localidad,
    renombrar_carpeta_imagenes_unidad,
)
from app.negocio.dias import periodo_actual
from app.negocio.feriados import porcentaje_efectivo_fecha_especial
from app.negocio.aumentos import cantidad_liquidaciones_a_regenerar
from app.negocio.condiciones_normas import reordenar_al_guardar as reordenar_condiciones_al_guardar
from app.negocio.detalles_complementarios import reordenar_al_guardar as reordenar_detalles_al_guardar
from app.negocio.licencias import recalcular_licencias_consultorio
from app.negocio.liquidaciones import regenerar_si_corresponde
from app.negocio.listas_editables import opciones_lista, reordenar_al_guardar
from app.negocio.oferta_busqueda import TAMANOS_CONSULTORIO
from app.negocio.profesionales import normalizar_cuit
from app.negocio.reservas import recalcular_valor_aisladas_agendadas
from app.negocio.vacaciones import recalcular_vacaciones_consultorio
from app.negocio.validaciones import FORMATO_CUIT, es_cuit_valido
from app.pdf.estilos import clave_orden_unidad
from app.negocio.validaciones import (
    FORMATO_DIA_MES,
    FORMATO_EMAIL,
    es_dia_mes_valido,
    es_email_valido,
)
from app.repositorio.registro import obtener_repositorio


def _titulo_campo(texto: str) -> QLabel:
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("subtituloCampo")
    return etiqueta


def _linea_divisoria() -> QFrame:
    linea = QFrame()
    linea.setFrameShape(QFrame.Shape.HLine)
    linea.setFrameShadow(QFrame.Shadow.Sunken)
    return linea


def _armar_vista_previa_texto(etiqueta: str = "Vista previa") -> tuple[QWidget, QTextEdit]:
    """Cuadro de vista previa debajo de Nuevo/Editar/Eliminar
    (`panel_extra_izquierda` de `PantallaCRUD`, mismo criterio que la
    documentación de Profesionales: línea divisoria propia arriba,
    separándolo de los tres botones del CRUD) — pedido explícito de la
    clienta sobre Condiciones y normas/Detalles complementarios: un
    cuadro escroleable que llega hasta el pie del panel (`stretch=1`)
    con el texto completo del registro seleccionado en la tabla, visible
    aunque la columna "Texto" lo muestre cortado (ver `columna_flexible`
    en `crud_generico.py`). Devuelve el panel (para `panel_extra_
    izquierda`) y el área de texto en sí (para que cada pantalla la
    conecte a su propia tabla, que todavía no existe en este punto)."""
    panel = QWidget()
    layout_panel = QVBoxLayout(panel)
    layout_panel.setContentsMargins(0, 0, 0, 0)
    layout_panel.addWidget(_linea_divisoria())
    layout_panel.addWidget(_titulo_campo(etiqueta))
    area_texto = QTextEdit()
    area_texto.setReadOnly(True)
    area_texto.setPlaceholderText("Seleccioná un registro para ver el texto completo acá.")
    layout_panel.addWidget(area_texto, stretch=1)
    return panel, area_texto


def _conectar_vista_previa_texto(pantalla: PantallaCRUD, area_texto: QTextEdit, campo_texto: str) -> None:
    def _actualizar() -> None:
        id_valor = pantalla.fila_seleccionada_id()
        registro = pantalla.repositorio.obtener(id_valor) if id_valor is not None else None
        area_texto.setPlainText(registro[campo_texto] if registro is not None else "")

    pantalla.tabla_widget.itemSelectionChanged.connect(_actualizar)


def _opciones_tamano(conn: sqlite3.Connection) -> list[tuple[str | None, str]]:
    return [(None, "Sin clasificar")] + [(t, t) for t in TAMANOS_CONSULTORIO]


def _opciones_localidad(conn: sqlite3.Connection) -> list[tuple[int | None, str]]:
    filas = conn.execute("SELECT IdLocalidad, Localidad FROM Localidad ORDER BY Localidad").fetchall()
    return [(None, "Sin localidad")] + [(f["IdLocalidad"], f["Localidad"]) for f in filas]


def _opciones_edificio(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    filas = conn.execute("SELECT IdEdificio, Nombre FROM Edificio ORDER BY Nombre").fetchall()
    return [(f["IdEdificio"], f["Nombre"]) for f in filas]


def _opciones_unidad(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    # Orden por edificio (alfabético, ya lo hace SQL) y, dentro de cada
    # uno, por piso (PB, EP, después ascendente numérico —
    # `clave_orden_unidad`, pedido explícito de la clienta sobre "todos
    # los selectores similares del sistema", no expresable en el ORDER
    # BY de SQL).
    filas = conn.execute(
        "SELECT u.IdUnidad, u.Departamento, e.Nombre AS Edificio FROM Unidad u "
        "JOIN Edificio e ON e.IdEdificio = u.IdEdificio"
    ).fetchall()
    filas = sorted(filas, key=lambda f: (f["Edificio"], clave_orden_unidad(f["Departamento"])))
    return [(f["IdUnidad"], f"{f['Edificio']} — {f['Departamento']}") for f in filas]


def _opciones_consultorio(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    filas = conn.execute(
        "SELECT c.IdConsultorio, c.NumeroConsultorio, u.Departamento, e.Nombre AS Edificio "
        "FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad "
        "JOIN Edificio e ON e.IdEdificio = u.IdEdificio"
    ).fetchall()
    filas = sorted(filas, key=lambda f: (f["Edificio"], clave_orden_unidad(f["Departamento"]), f["NumeroConsultorio"]))
    return [
        (f["IdConsultorio"], f"{f['Edificio']} — {f['Departamento']} — Consultorio {f['NumeroConsultorio']}")
        for f in filas
    ]


def _al_actualizar_localidad(conn: sqlite3.Connection, registro_anterior, valores_nuevos: dict) -> None:
    """Al cambiar el nombre de una Localidad, la carpeta de sus
    imágenes se renombra sola para seguir el nombre descriptivo (pedido
    explícito de la clienta: "la idea es que se replique el formato de
    ruta [de Consultorio] para otros elementos", ver `nombre_carpeta_
    localidad`) — `registro_anterior` ya trae el nombre de ANTES de
    guardar directo (no hace falta ningún JOIN, a diferencia de
    Edificio/Unidad/Consultorio, que dependen de un nivel de arriba)."""
    nombre_anterior = nombre_carpeta_localidad(registro_anterior["Localidad"])
    renombrar_carpeta_imagenes_localidad(conn, registro_anterior["IdLocalidad"], nombre_anterior)


def pantalla_localidades(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("Localidad", "Localidad", requerido=True),
        Campo("Partido", "Partido"),
        Campo("Provincia", "Provincia"),
        Campo("Pais", "País"),
        *campos_libres(conn),
    ]
    al_actualizar = lambda registro, valores: _al_actualizar_localidad(conn, registro, valores)  # noqa: E731
    pantalla = PantallaCRUD(
        conn, "Localidad", "Localidades", campos, anidado=anidado, al_actualizar=al_actualizar,
    )
    # al_actualizar queda como weakref dentro de PantallaCRUD (mismo motivo
    # que Fechas especiales, más abajo): hay que anclar la lambda a mano
    # para que no la recolecte el GC apenas retorna esta función.
    pantalla._hook_renombrar_carpeta = al_actualizar
    return pantalla


def _nombre_carpeta_edificio_de_registro(conn: sqlite3.Connection, registro) -> str | None:
    fila_localidad = (
        conn.execute(
            "SELECT Localidad FROM Localidad WHERE IdLocalidad = ?", (registro["IdLocalidad"],),
        ).fetchone()
        if registro["IdLocalidad"] is not None else None
    )
    localidad = fila_localidad["Localidad"] if fila_localidad is not None else None
    return nombre_carpeta_edificio(localidad, registro["Nombre"])


def _al_actualizar_edificio(conn: sqlite3.Connection, registro_anterior, valores_nuevos: dict) -> None:
    """Al cambiar el nombre o la Localidad de un Edificio, la carpeta de
    sus imágenes se renombra sola para seguir el nombre descriptivo
    (mismo criterio que `_al_actualizar_localidad`) — `registro_
    anterior` da los datos de ANTES de guardar; el nombre después se
    recalcula solo, ya con los datos nuevos ya escritos en la base
    (`renombrar_carpeta_imagenes_edificio`)."""
    nombre_anterior = _nombre_carpeta_edificio_de_registro(conn, registro_anterior)
    renombrar_carpeta_imagenes_edificio(conn, registro_anterior["IdEdificio"], nombre_anterior)


def pantalla_edificios(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("Nombre", "Nombre", requerido=True),
        Campo("Domicilio", "Domicilio"),
        Campo("IdLocalidad", "Localidad", tipo="combo", opciones=_opciones_localidad),
        *campos_libres(conn),
    ]
    al_actualizar = lambda registro, valores: _al_actualizar_edificio(conn, registro, valores)  # noqa: E731
    pantalla = PantallaCRUD(
        conn, "Edificio", "Edificios", campos, anidado=anidado, al_actualizar=al_actualizar,
    )
    pantalla._hook_renombrar_carpeta = al_actualizar  # ver comentario análogo en pantalla_localidades
    return pantalla


def _nombre_carpeta_unidad_de_registro(conn: sqlite3.Connection, registro) -> str | None:
    fila_edificio = conn.execute(
        "SELECT e.Nombre AS Edificio, l.Localidad FROM Edificio e "
        "LEFT JOIN Localidad l ON l.IdLocalidad = e.IdLocalidad WHERE e.IdEdificio = ?",
        (registro["IdEdificio"],),
    ).fetchone()
    if fila_edificio is None:
        return None
    return nombre_carpeta_unidad(fila_edificio["Localidad"], fila_edificio["Edificio"], registro["Departamento"])


def _al_actualizar_unidad(conn: sqlite3.Connection, registro_anterior, valores_nuevos: dict) -> None:
    """Al cambiar el Departamento o el Edificio de una Unidad, la
    carpeta de sus imágenes se renombra sola para seguir el nombre
    descriptivo (mismo criterio que `_al_actualizar_localidad`) —
    `registro_anterior` da los datos de ANTES de guardar; el nombre
    después se recalcula solo, ya con los datos nuevos ya escritos en
    la base (`renombrar_carpeta_imagenes_unidad`)."""
    nombre_anterior = _nombre_carpeta_unidad_de_registro(conn, registro_anterior)
    if nombre_anterior is not None:
        renombrar_carpeta_imagenes_unidad(conn, registro_anterior["IdUnidad"], nombre_anterior)


def pantalla_unidades(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("IdEdificio", "Edificio", tipo="combo", opciones=_opciones_edificio, requerido=True),
        Campo("Departamento", "Departamento", requerido=True),
        Campo("Cocina", "Cocina", tipo="booleano"),
        Campo("SalaDeEspera", "Sala de espera", tipo="booleano"),
        # Cantidad, no Sí/No: una unidad puede tener más de un baño
        # (pedido puntual de la clienta al revisar este catálogo).
        Campo("Banos", "Cantidad de baños", tipo="numero"),
        Campo("AreaGuardado", "Área de guardado", tipo="booleano"),
        Campo("AreaDescanso", "Área de descanso", tipo="booleano"),
        Campo("AreaFumadores", "Área de fumadores", tipo="booleano"),
        Campo("Recepcionista", "Recepcionista", tipo="booleano"),
        Campo("BalconComun", "Balcón común", tipo="booleano"),
        Campo("EntradaProfesionalExclusiva", "Entrada exclusiva", tipo="booleano"),
        Campo("WiFi", "WiFi", tipo="booleano"),
        Campo("CantLimitePlacas", "Límite de placas", tipo="numero"),
        *campos_libres(conn),
    ]
    al_actualizar = lambda registro, valores: _al_actualizar_unidad(conn, registro, valores)  # noqa: E731
    pantalla = PantallaCRUD(
        conn, "Unidad", "Unidades", campos, anidado=anidado, al_actualizar=al_actualizar,
    )
    pantalla._hook_renombrar_carpeta = al_actualizar  # ver comentario análogo en pantalla_localidades
    return pantalla


def _nombre_carpeta_consultorio_de_registro(conn: sqlite3.Connection, registro) -> str | None:
    fila_unidad = conn.execute(
        "SELECT u.Departamento, e.Nombre AS Edificio, l.Localidad FROM Unidad u "
        "JOIN Edificio e ON e.IdEdificio = u.IdEdificio "
        "LEFT JOIN Localidad l ON l.IdLocalidad = e.IdLocalidad WHERE u.IdUnidad = ?",
        (registro["IdUnidad"],),
    ).fetchone()
    if fila_unidad is None:
        return None
    return nombre_carpeta_consultorio(
        fila_unidad["Localidad"], fila_unidad["Edificio"], fila_unidad["Departamento"], registro["NumeroConsultorio"],
    )


def _al_actualizar_consultorio(conn: sqlite3.Connection, registro_anterior, valores_nuevos: dict) -> None:
    """Al cambiar la Unidad o el Número de un consultorio, la carpeta de
    sus imágenes se renombra sola para seguir el nombre descriptivo
    (pedido explícito de la clienta, ver `nombre_carpeta_consultorio`) —
    `registro_anterior` da el nombre ANTES de guardar; el nombre después
    se recalcula solo, ya con los datos nuevos ya escritos en la base
    (`renombrar_carpeta_imagenes_consultorio`).

    Aclaración explícita de la clienta sobre Vacaciones ("no se tiene
    que congelar el valor ya que puede haber cambios en los valores de
    los consultorios"), extendida después a "todo lo que hoy por hoy
    congele un valor para el futuro... vacación, licencia, hora
    aislada, etc": si "Valor hora regular actual" cambia desde ACÁ
    (edición directa del catálogo, no un aumento — ver
    `app.negocio.aumentos.confirmar_aumento` para el otro camino que
    puede cambiar este mismo valor), cualquier vacación/licencia
    agendada de un profesional con reserva en este consultorio tiene
    que recalcularse con el valor nuevo, mismo criterio exacto que ya
    existía para "se modifica la reserva regular"
    (`recalcular_vacaciones_profesional`/`recalcular_licencias_
    profesional`). Mismo gap para "Valor hora aislada actual": antes
    solo se actualizaba la tarifa congelada de una aislada agendada
    (`ReservaAislada.ValorHoraAlMomentoDeLaReserva`) si el cambio venía
    de un aumento — una edición directa acá nunca las tocaba. Se trata
    como "un aumento que rige desde el período actual en adelante"
    (`periodo_actual`, no hay ningún período propio en una edición de
    catálogo)."""
    nombre_anterior = _nombre_carpeta_consultorio_de_registro(conn, registro_anterior)
    if nombre_anterior is not None:
        renombrar_carpeta_imagenes_consultorio(conn, registro_anterior["IdConsultorio"], nombre_anterior)
    valor_regular_nuevo = valores_nuevos.get("ValorHoraRegularActual")
    if valor_regular_nuevo is not None and valor_regular_nuevo != registro_anterior["ValorHoraRegularActual"]:
        recalcular_vacaciones_consultorio(conn, registro_anterior["IdConsultorio"])
        recalcular_licencias_consultorio(conn, registro_anterior["IdConsultorio"])
    valor_aislada_nuevo = valores_nuevos.get("ValorHoraAisladaActual")
    if valor_aislada_nuevo is not None and valor_aislada_nuevo != registro_anterior["ValorHoraAisladaActual"]:
        recalcular_valor_aisladas_agendadas(
            conn, id_consultorio=registro_anterior["IdConsultorio"], periodo=periodo_actual(conn),
            valor_hora_aislada=valor_aislada_nuevo,
        )


def pantalla_consultorios(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("IdUnidad", "Unidad", tipo="combo", opciones=_opciones_unidad, requerido=True),
        Campo("NumeroConsultorio", "Número", tipo="numero", requerido=True),
        Campo("Largo", "Largo (m)", tipo="numero"),
        Campo("Ancho", "Ancho (m)", tipo="numero"),
        # Tamaño del escritorio (mueble), distinto del Largo/Ancho de
        # arriba (que son del ambiente) — pedido puntual de la clienta,
        # puramente informativo por ahora.
        Campo("LargoEscritorio", "Largo escritorio (m)", tipo="numero"),
        Campo("AnchoEscritorio", "Ancho escritorio (m)", tipo="numero"),
        Campo("TamanoClasificacion", "Clasificación", tipo="combo", opciones=_opciones_tamano),
        Campo("Ventana", "Ventana", tipo="booleano"),
        Campo("Placard", "Placard", tipo="booleano"),
        Campo("AireAcondicionado", "Aire acondicionado", tipo="booleano"),
        Campo("VentiladorTecho", "Ventilador de techo", tipo="booleano"),
        Campo("Sillones", "Sillones", tipo="booleano"),
        Campo("AptoCamilla", "Apto camilla", tipo="booleano"),
        Campo("Balcon", "Balcón", tipo="booleano"),
        Campo("ValorHoraRegularActual", "Valor hora regular actual", tipo="numero", es_monto=True),
        Campo("ValorHoraRegularAnterior", "Valor hora regular anterior", tipo="numero", es_monto=True),
        Campo("ValorHoraAisladaActual", "Valor hora aislada actual", tipo="numero", es_monto=True),
        Campo("ValorHoraAisladaAnterior", "Valor hora aislada anterior", tipo="numero", es_monto=True),
        *campos_libres(conn),
    ]
    al_actualizar = lambda registro, valores: _al_actualizar_consultorio(conn, registro, valores)  # noqa: E731
    pantalla = PantallaCRUD(
        conn, "Consultorio", "Consultorios", campos, anidado=anidado, al_actualizar=al_actualizar,
    )
    # al_actualizar queda como weakref dentro de PantallaCRUD (mismo motivo
    # que Fechas especiales, más abajo): hay que anclar la lambda a mano
    # para que no la recolecte el GC apenas retorna esta función.
    pantalla._hook_renombrar_carpeta = al_actualizar
    return pantalla


def pantalla_responsables(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("Nombre", "Nombre", requerido=True),
        Campo("Celular", "Celular"),
        Campo("Email", "Email", validador=es_email_valido, formato_esperado=FORMATO_EMAIL),
        Campo("Rol", "Rol", tipo="combo", opciones=opciones_lista("RolResponsable"), combo_editable=True),
        Campo("EsContactoPrincipal", "Contacto principal", tipo="booleano"),
        Campo("AptoPDF", "Apto para figurar en PDF", tipo="booleano"),
        Campo("Activo", "Activo", tipo="booleano"),
        *campos_libres(conn),
    ]
    return PantallaCRUD(conn, "Responsable", "Responsables", campos, anidado=anidado)


def pantalla_tipos_licencia(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("Nombre", "Nombre", requerido=True),
        # Pedido explícito de la clienta: "% Bonificación"/"Duración
        # máxima (días)" alineados a la derecha (número crudo, no
        # importe — `alineado_derecha`, no `es_monto`).
        Campo("PorcentajeBonificacion", "% Bonificación", tipo="numero", alineado_derecha=True),
        Campo("DuracionMaximaDias", "Duración máxima (días)", tipo="numero", alineado_derecha=True),
        # Pedido explícito de la clienta: "Carga manual"/"Activo"
        # centralizados.
        Campo("EsManual", "Carga manual", tipo="booleano", centrado=True),
        Campo("Activo", "Activo", tipo="booleano", centrado=True),
        *campos_libres(conn),
    ]
    # Pedido explícito de la clienta: "amplia los anchos de las columnas
    # para aprovechar el ancho de la pantalla" — "Nombre" (el único
    # campo de texto libre) se lleva el ancho sobrante, mismo mecanismo
    # que ya usa Listas editables (`columna_prioritaria`).
    return PantallaCRUD(
        conn, "TipoLicencia", "Tipos de licencia", campos, anidado=anidado, columna_prioritaria="Nombre",
    )


def _opciones_tipo_lista(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """Solo los tipos que ya existen — esta pantalla es para sumar
    valores a una lista ya usada por otro formulario (CondicionFiscal,
    MedioPago, etc.), no para inventar un tipo nuevo que ningún combo del
    sistema vaya a leer (pedido de la clienta al revisar este catálogo)."""
    filas = conn.execute("SELECT DISTINCT TipoLista FROM ListasEditables ORDER BY TipoLista").fetchall()
    return [(f["TipoLista"], f["TipoLista"]) for f in filas]


def pantalla_listas_editables(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    # Campos libres a ancho fijo (igual que "Orden"/"Activo"): pedido
    # explícito de la clienta sobre ESTE catálogo, "Tipo de lista" se
    # lleva TODO el ancho sobrante que no se lleva "Valor" — si los
    # campos libres participaran del reparto (son `Campo` genéricos, no
    # pensados para esto), le estarían sacando parte de ese sobrante.
    campos_libres_ancho_fijo = campos_libres(conn)
    for campo in campos_libres_ancho_fijo:
        campo.ancho_fijo = True
    campos = [
        Campo("TipoLista", "Tipo de lista", tipo="combo", opciones=_opciones_tipo_lista, requerido=True),
        Campo("Valor", "Valor", requerido=True),
        # "Orden"/"Activo" centrados y a ancho fijo (pedido explícito de
        # la clienta): "Valor" se lleva la mitad del ancho sobrante de
        # la tabla, "Tipo de lista" (la única columna que no es ni
        # prioritaria ni de ancho fijo) se lleva la otra mitad — ver
        # `PantallaCRUD.columna_prioritaria`.
        Campo("Orden", "Orden", tipo="numero", centrado=True, ancho_fijo=True),
        Campo("Activo", "Activo", tipo="booleano", centrado=True, ancho_fijo=True),
        *campos_libres_ancho_fijo,
    ]
    pantalla = PantallaCRUD(
        conn, "ListasEditables", "Listas editables", campos, anidado=anidado, columna_prioritaria="Valor",
    )
    pantalla.al_guardar = lambda valores, registro: reordenar_al_guardar(conn, valores, registro)
    return pantalla


def pantalla_condiciones_normas(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("Numero", "N°", requerido=True),
        Campo("Titulo", "Título", requerido=True),
        Campo("Texto", "Texto", tipo="texto_largo", requerido=True),
        Campo("Activo", "Activo", tipo="booleano"),
        *campos_libres(conn),
    ]
    # Pedido explícito de la clienta: "Texto" se achica para que
    # "Activo" entre siempre en pantalla sin escroleo horizontal (ver
    # `columna_flexible`), y un cuadro de vista previa debajo de los
    # botones muestra el texto completo del registro seleccionado.
    panel_preview, area_preview = _armar_vista_previa_texto()
    pantalla = PantallaCRUD(
        conn, "CondicionNorma", "Condiciones y normas", campos, anidado=anidado,
        panel_extra_izquierda=panel_preview, columna_flexible="Texto",
    )
    pantalla.al_guardar = lambda valores, registro: reordenar_condiciones_al_guardar(conn, valores, registro)
    _conectar_vista_previa_texto(pantalla, area_preview, "Texto")
    return pantalla


def pantalla_detalles_complementarios_propuesta(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("Orden", "Orden", tipo="numero", requerido=True),
        Campo("Titulo", "Título", requerido=True),
        Campo("Texto", "Texto", tipo="texto_largo", requerido=True),
        Campo("Activo", "Activo", tipo="booleano"),
        *campos_libres(conn),
    ]
    # Mismo pedido que Condiciones y normas, sobre este catálogo.
    panel_preview, area_preview = _armar_vista_previa_texto()
    pantalla = PantallaCRUD(
        conn, "DetalleComplementarioPropuesta", "Detalles complementarios (Propuesta)", campos, anidado=anidado,
        panel_extra_izquierda=panel_preview, columna_flexible="Texto",
    )
    pantalla.al_guardar = lambda valores, registro: reordenar_detalles_al_guardar(conn, valores, registro)
    _conectar_vista_previa_texto(pantalla, area_preview, "Texto")
    return pantalla


def pantalla_profesiones(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("Nombre", "Nombre", requerido=True),
        Campo("NombreMasculino", "Nombre (masculino)"),
        Campo("NombreFemenino", "Nombre (femenino)"),
        Campo("NombreNeutro", "Nombre (neutro)"),
        Campo("TratamientoDefaultMasculino", "Tratamiento por defecto (masculino)"),
        Campo("TratamientoDefaultFemenino", "Tratamiento por defecto (femenino)"),
        Campo("TieneMultiplesTratamientos", "Tiene múltiples tratamientos", tipo="booleano"),
        Campo("OpcionesTratamientoMasculino", "Opciones de tratamiento (masculino, separadas por coma)"),
        Campo("OpcionesTratamientoFemenino", "Opciones de tratamiento (femenino, separadas por coma)"),
        # Fecha fija anual (sin año) del "día de la profesión" — ej.
        # "13-10" para el 13 de octubre, todos los años. Alimenta el
        # cuadrito "Cumpleaños y días de profesión" de Panel de control.
        # Opcional: dejarlo vacío simplemente no suma nada a ese cuadrito.
        # Formato DD-MM (pedido explícito de la clienta, antes era al
        # revés) agregado directamente al texto de la etiqueta — no solo
        # al mensaje de error de formato_esperado — para que el operador
        # sepa cómo escribirlo sin tener que fallar la validación primero.
        Campo(
            "DiaProfesion", "Día de la profesión (dd-mm)",
            validador=es_dia_mes_valido, formato_esperado=FORMATO_DIA_MES,
        ),
        *campos_libres(conn),
    ]
    return PantallaCRUD(conn, "Profesion", "Profesiones", campos, anidado=anidado)


def _afecta_periodo_actual(conn: sqlite3.Connection, fecha: str | None) -> bool:
    return bool(fecha) and fecha[:7] == periodo_actual(conn)


def _regenerar_liquidaciones_del_periodo_actual(conn: sqlite3.Connection) -> None:
    periodo = periodo_actual(conn)
    ids_profesional = {f["IdProfesional"] for f in obtener_repositorio(conn, "LiquidacionEmitida").listar(Periodo=periodo)}
    with Procesando(None, "Regenerando liquidaciones...") as procesando:
        for id_profesional in ids_profesional:
            regenerar_si_corresponde(conn, id_profesional=id_profesional, periodo=periodo)
            procesando.tick()
    # Pedido explícito de la clienta: que SIEMPRE quede claro que esto
    # regeneró archivos y los marcó como no enviados, con un "proceso
    # completado" al terminar — mismo criterio que ya usan Aumentos y
    # Esquema de descuentos (cartel de éxito con la cantidad real
    # regenerada, después de que ya se hizo). Antes de esto no había
    # ningún cartel para el caso de Eliminar (no se puede avisar ANTES,
    # ver `_al_eliminar_fecha_especial`), así que esta es la única
    # confirmación visible de que el proceso terminó.
    if ids_profesional:
        QMessageBox.information(
            None, "Fechas especiales",
            f"Se regeneraron {len(ids_profesional)} liquidación(es) ya emitida(s) del período {periodo}: "
            "quedaron marcadas como no enviadas.",
        )


def _al_guardar_fecha_especial(valores: dict, registro, conn: sqlite3.Connection) -> dict | None:
    """Pedido explícito de la clienta: crear/editar un feriado o fecha
    especial del período en curso dispara el mismo aviso de
    regeneración que ya tiene Aumentos ("Hay N liquidación(es) ya
    emitida(s)... ¿Confirmás?") — antes de guardar, no solo después.
    Mira tanto la fecha nueva como la que tenía antes de editar (si se
    la corre fuera del período en curso, también hay que avisar)."""
    fecha_nueva = valores.get("Fecha")
    fecha_vieja = registro["Fecha"] if registro is not None else None
    if not (_afecta_periodo_actual(conn, fecha_nueva) or _afecta_periodo_actual(conn, fecha_vieja)):
        return valores
    cantidad = cantidad_liquidaciones_a_regenerar(conn, periodo_actual(conn))
    if cantidad == 0:
        return valores
    respuesta = QMessageBox.question(
        None, "Fechas especiales",
        f"Hay {cantidad} liquidación(es) ya emitida(s) para el período en curso ({periodo_actual(conn)}): "
        "este cambio las va a regenerar y van a quedar marcadas como no enviadas. ¿Confirmás?",
    )
    return valores if respuesta == QMessageBox.StandardButton.Yes else None


def _al_crear_fecha_especial(conn: sqlite3.Connection, _id_nuevo: int, valores: dict) -> None:
    if _afecta_periodo_actual(conn, valores.get("Fecha")):
        _regenerar_liquidaciones_del_periodo_actual(conn)


def _al_actualizar_fecha_especial(conn: sqlite3.Connection, registro, valores: dict) -> None:
    if _afecta_periodo_actual(conn, valores.get("Fecha")) or _afecta_periodo_actual(conn, registro["Fecha"]):
        _regenerar_liquidaciones_del_periodo_actual(conn)


def _al_eliminar_fecha_especial(conn: sqlite3.Connection, registro) -> None:
    """A diferencia de crear/editar, acá no hay forma de preguntar ANTES
    de eliminar (`al_eliminar` corre después del borrado — el cartel
    genérico de "¿Confirmás eliminar?" de `PantallaCRUD` ya sirvió de
    confirmación para la acción en sí): se regenera directo, sin pedir
    una segunda confirmación."""
    if _afecta_periodo_actual(conn, registro["Fecha"]):
        _regenerar_liquidaciones_del_periodo_actual(conn)


def _antes_de_eliminar_fecha_especial(conn: sqlite3.Connection, registro) -> str | None:
    """Pedido explícito de la clienta ("anular un feriado" — caso
    hipotético e improbable, pero delicado): a diferencia de `al_
    eliminar` (corre DESPUÉS del borrado, solo para reaccionar), esto
    usa el hook `antes_de_eliminar` de `PantallaCRUD` para BLOQUEAR la
    eliminación cuando haga falta — sin forma automática segura de
    resolverlo, el sistema obliga a revisar caso por caso: hay que
    cancelar a mano, una por una, las reservas aisladas confirmadas ese
    día (probablemente cargadas asumiendo que el día estaba libre por
    ser feriado — ver `verificar_conflictos_aislada`, que deja de
    chequear la reserva regular en un día feriado) antes de poder
    anular el feriado en sí."""
    if porcentaje_efectivo_fecha_especial(conn, registro) <= 0:
        return None
    aisladas = obtener_repositorio(conn, "ReservaAislada").listar(Fecha=registro["Fecha"], Estado="Confirmada")
    if not aisladas:
        return None
    return (
        f"No se puede eliminar: hay {len(aisladas)} reserva(s) aislada(s) confirmada(s) el "
        f"{registro['Fecha']}, probablemente cargada(s) asumiendo que ese día era feriado. "
        "Cancelá esas reservas una por una antes de anular el feriado."
    )


def pantalla_fechas_especiales(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    # Pedido explícito de la clienta: "Descripción" y "Tipo" se llevan el
    # ancho sobrante de la pantalla ("Fecha" es un `QDateEdit`, ancho
    # fijo de por sí; "Activo" ya queda centralizado más abajo y no
    # necesita crecer; campos libres se quedan en su ancho natural,
    # mismo criterio que el resto de los catálogos). `columna_
    # prioritaria="Descripcion"` se lleva la mitad del sobrante; al
    # marcar el resto de las columnas `ancho_fijo=True`, "Tipo" queda
    # como la única columna del reparto de la otra mitad y se la lleva
    # entera (ver `PantallaCRUD._repartir_ancho_sobrante`).
    campos_libres_fechas = campos_libres(conn)
    for campo in campos_libres_fechas:
        campo.ancho_fijo = True
    campos = [
        # requerido=True: la columna es NOT NULL en el schema — sin esto,
        # "Nuevo" sin tocar el campo deja la fecha en el sentinel "(sin
        # fecha)" (ver `_FECHA_SIN_DATO`) y el guardado revienta con un
        # IntegrityError (bug real, encontrado al revisar esta pantalla).
        Campo("Fecha", "Fecha", tipo="fecha", requerido=True, ancho_fijo=True),
        Campo("Descripcion", "Descripción"),
        Campo("Tipo", "Tipo", tipo="combo", opciones=opciones_lista("TipoFechaEspecial")),
        # Pedido explícito de la clienta ("un campo extra genérico... un
        # porcentaje raro a un día raro"): opcional — si se completa,
        # pisa para ESTA fecha puntual el % general configurado para su
        # Tipo (ver `app.negocio.feriados.porcentaje_efectivo_fecha_
        # especial`); vacío usa el % del Tipo como siempre.
        Campo("PorcentajeOverride", "% especial (opcional)", tipo="numero", alineado_derecha=True, ancho_fijo=True),
        # Pedido explícito de la clienta: "Activo" centralizado.
        Campo("Activo", "Activo", tipo="booleano", centrado=True, ancho_fijo=True),
        *campos_libres_fechas,
    ]
    al_crear = lambda id_nuevo, valores: _al_crear_fecha_especial(conn, id_nuevo, valores)  # noqa: E731
    al_actualizar = lambda registro, valores: _al_actualizar_fecha_especial(conn, registro, valores)  # noqa: E731
    al_eliminar = lambda registro: _al_eliminar_fecha_especial(conn, registro)  # noqa: E731
    antes_de_eliminar = lambda registro: _antes_de_eliminar_fecha_especial(conn, registro)  # noqa: E731
    pantalla = PantallaCRUD(
        conn, "FechasEspeciales", "Fechas especiales", campos, anidado=anidado,
        al_guardar=lambda valores, registro: _al_guardar_fecha_especial(valores, registro, conn),
        al_crear=al_crear, al_actualizar=al_actualizar, al_eliminar=al_eliminar,
        antes_de_eliminar=antes_de_eliminar, columna_prioritaria="Descripcion",
    )
    # `al_crear`/`al_actualizar`/`al_eliminar`/`antes_de_eliminar` quedan
    # como weakref dentro de `PantallaCRUD` (mismo motivo que Llaves:
    # evitar un ciclo pantalla -> PantallaCRUD -> pantalla) — acá son
    # lambdas sueltas, sin ninguna pantalla compuesta que las sostenga,
    # así que hay que anclarlas a mano para que no las recolecte el GC
    # apenas retorna esta función.
    pantalla._hooks_regeneracion = (al_crear, al_actualizar, al_eliminar, antes_de_eliminar)
    return pantalla


# Módulo extendido ME1 ("Control de pagos"): tres catálogos livianos para
# que "Afectación" (ver app.negocio.control_pagos) pueda apuntar a algo
# que no es del espacio — ver ConceptoControlPago/InstanciaControlPago.


def pantalla_inmuebles_personales(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("TipoInmueble", "Tipo de inmueble", tipo="combo", opciones=opciones_lista("TipoInmueble"), combo_editable=True),
        Campo("Direccion", "Dirección", requerido=True),
        Campo("IdLocalidad", "Localidad", tipo="combo", opciones=_opciones_localidad),
        *campos_libres(conn),
    ]
    return PantallaCRUD(
        conn, "InmueblePersonal", "Inmuebles personales", campos, anidado=anidado, columna_prioritaria="Direccion",
    )


def pantalla_rodados(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    campos = [
        Campo("Marca", "Marca"),
        Campo("Modelo", "Modelo"),
        Campo("Dominio", "Dominio", requerido=True),
        *campos_libres(conn),
    ]
    return PantallaCRUD(conn, "Rodado", "Rodados", campos, anidado=anidado, columna_prioritaria="Modelo")


def _opciones_relacion_restringida(*valores: str):
    """Pedido explícito de la clienta, en las cuatro pantallas de
    catálogo de `PersonaFamilia` (ver las funciones públicas debajo):
    "que sea la única relación seteada por defecto para evitar errores
    en el ingreso" (Personas de la familia/Pacientes de Celeste, un solo
    valor) / "que sean las únicas relaciones seteadas por defecto"
    (Empresas y comercios/Obras sociales..., dos valores) — en vez de
    ofrecer las 7 relaciones completas de "RelacionFacturacionMensual"
    (pensada para TODO el catálogo compartido), cada pantalla restringe
    el combo a solo las que tienen sentido ahí. Con una sola opción, un
    alta nueva la deja sola y ya seleccionada (`_crear_entrada` de
    `crud_generico.py` no fija ningún valor cuando `registro is None`,
    así que el combo cae solo en su primer ítem — eso es "la única...
    seteada por defecto")."""
    def _opciones(conn: sqlite3.Connection) -> list[tuple[str, str]]:
        return [(v, v) for v in valores]
    return _opciones


def _precargar_concepto_default(dialogo, texto: str) -> None:
    """Composición con `habilitar_segun_incluir_listado` (se llama
    siempre DESPUÉS de esa, desde `_pantalla_persona_familia` acá abajo):
    pre-llena "Concepto a facturar" con `texto` SOLO en un alta nueva
    (`dialogo.registro is None`) y SOLO si el campo está en blanco —
    nunca pisa lo que ya haya cargado o editado la clienta en un
    registro existente. Hace falta este pre-llenado explícito porque
    `_DialogoRegistro.valores()` (`crud_generico.py`) siempre manda el
    valor actual del widget al crear, así que el DEFAULT de columna de
    `schema.sql` nunca llega a aplicarse vía este diálogo completo (a
    diferencia de "Agregar a la base", que sí lo deja al DEFAULT salvo
    que se le pida lo contrario — ver `_DialogoPersonaRapida.guardar`)."""
    if dialogo.registro is not None:
        return
    campo_concepto = dialogo._entradas["ConceptoAFacturar"]
    if not campo_concepto.toPlainText().strip():
        campo_concepto.setPlainText(texto)


def _pantalla_persona_familia(
    conn: sqlite3.Connection, *, categoria: str, titulo: str, etiqueta_buscar: str,
    relaciones: tuple[str, ...], anidado: bool = False, concepto_default: str | None = None,
) -> PantallaCRUD:
    """Pedido explícito de la clienta: "Me gustaría dividir el catalogo
    de personas en dos para que quede mas claro y prolijo el tema de la
    afectación y los listados" + "Quiero agregar un catálogo llamado
    'Empresas y comercios' y otro que diga 'Obras sociales y prepagas'
    con el mismo diseño, campos y comportamientos que el de personas
    también" — las cuatro pantallas de catálogo (ver las funciones
    públicas debajo) comparten esta misma base: MISMA tabla
    (`PersonaFamilia`, ver su comentario en `schema.sql`) y mismos
    campos, discriminadas por `Categoria` (`PantallaCRUD.filtro_fijo` —
    cada pantalla solo ve/crea filas de su propia categoría, sin que la
    clienta tenga que elegirla a mano: no es un `Campo` del
    formulario). Así toda la lógica ya existente de Facturación
    mensual/Control de pagos que opera sobre `PersonaFamilia` sigue
    funcionando igual para las cuatro, sin duplicarla. `relaciones`
    restringe el combo "Relación" a las que tienen sentido en esta
    pantalla puntual (ver `_opciones_relacion_restringida`).
    `concepto_default`, si se pasa, pre-llena "Concepto a facturar" con
    ese texto en cada alta nueva de esta pantalla puntual (ver
    `_precargar_concepto_default`) — sin esto, una nueva entrada cae al
    DEFAULT general de columna (`CONCEPTO_A_FACTURAR_DEFAULT`), que es
    lo correcto para todas las pantallas salvo "Pacientes de Celeste"."""
    campos = [
        Campo("Nombre", "Nombre", requerido=True),
        # Facturación mensual (pedido explícito de la clienta): "esa BD
        # paralela que habría que crear con los pacientes de Celeste,
        # Obras Sociales, etc" reusa este catálogo YA existente (ver
        # schema.sql, comentario de PersonaFamilia) — CUIT/Condición
        # fiscal con el mismo criterio que Profesional; Relación, a
        # diferencia de un Profesional (siempre "Profesional del
        # espacio"), se elige una vez por registro.
        Campo("CUIT", "CUIT", normalizar=normalizar_cuit, validador=es_cuit_valido, formato_esperado=FORMATO_CUIT),
        Campo(
            "CondicionFiscal", "Condición fiscal", tipo="combo",
            opciones=opciones_lista("CondicionFiscal"), combo_editable=True,
        ),
        Campo(
            "Relacion", "Relación", tipo="combo",
            opciones=_opciones_relacion_restringida(*relaciones), combo_editable=True,
        ),
        *campos_incluir_listado_facturacion(),
        # Pedido explícito de la clienta (Control de pagos): "a una
        # persona que es un paciente de Celeste... no tendría que
        # ofrecerme asignarle alguna afectación" — por defecto apagado
        # (`schema.sql`), se prende a mano por fila acá; filtra el
        # combo de "Persona" de Afectación (`control_pagos._opciones_
        # persona_familia`).
        Campo("DisponibleParaAfectacion", "Disponible para afectación", tipo="booleano"),
        *campos_libres(conn),
    ]

    def _al_abrir_dialogo(dialogo) -> None:
        habilitar_segun_incluir_listado(dialogo)
        if concepto_default is not None:
            _precargar_concepto_default(dialogo, concepto_default)

    return PantallaCRUD(
        conn, "PersonaFamilia", titulo, campos, anidado=anidado, columna_prioritaria="Nombre",
        al_abrir_dialogo=_al_abrir_dialogo, etiqueta_buscar=etiqueta_buscar,
        filtro_fijo={"Categoria": categoria},
    )


def pantalla_personas_de_la_familia(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    """Pedido explícito de la clienta: "A donde quedan 'Marcelo' y
    'Celeste' vamos a dejarlo como 'Personas de la familia'" + (ronda
    posterior) "Agregame una relación, 'Miembro de la familia' para
    poder asignarle a Celeste y a Marcelo, y al cargar en esa solapa
    que sea la única relación seteada por defecto". Ronda posterior:
    renombrado a "Familia y personas relacionadas" (solo el título
    visible — la `Categoria` interna en `PersonaFamilia` se deja
    "Personas de la familia" sin tocar, mismo criterio que cualquier
    renombre de este sistema) + segunda relación propia, "Persona
    vinculada con la familia" ("Agregar una relación... aplica a este
    catálogo unicamente") — las dos relaciones de esta pantalla caen
    al default "Personas de la familia" en `categoria_desde_relacion`
    (`app/negocio/facturacion_mensual.py`), así que no hizo falta
    sumar la nueva a `CATEGORIAS_POR_RELACION`."""
    return _pantalla_persona_familia(
        conn, categoria="Personas de la familia", titulo="Familia y personas relacionadas",
        etiqueta_buscar="Buscar persona",
        relaciones=("Miembro de la familia", "Persona vinculada con la familia"), anidado=anidado,
    )


def pantalla_pacientes_de_celeste(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    """Pedido explícito de la clienta: "adonde están los pacientes de
    Celeste otro catálogo que diga 'Pacientes de Celeste'" + (ronda
    posterior) "que sea 'Pacientes de Celeste' la unica relación
    seteada por defecto" + (ronda posterior) "En el concepto prefijado
    que quede 'Servicios profesionales período {mm-yyyy}'" — texto
    propio de esta categoría en vez del general (`concepto_default`,
    ver `_pantalla_persona_familia`)."""
    return _pantalla_persona_familia(
        conn, categoria="Pacientes de Celeste", titulo="Pacientes de Celeste",
        etiqueta_buscar="Buscar paciente", relaciones=("Paciente de Celeste",), anidado=anidado,
        concepto_default=CONCEPTO_A_FACTURAR_PACIENTES_DE_CELESTE,
    )


def pantalla_empresas_y_comercios(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    """Pedido explícito de la clienta: "Quiero agregar un catálogo
    llamado 'Empresas y comercios'... con el mismo diseño, campos y
    comportamientos que el de personas también" + (ronda posterior)
    "que sea 'Comercio vinculado' y 'Empresa vinculada' las únicas
    relaciones seteadas por defecto"."""
    return _pantalla_persona_familia(
        conn, categoria="Empresas y comercios", titulo="Empresas y comercios",
        etiqueta_buscar="Buscar empresa o comercio",
        relaciones=("Empresa vinculada", "Comercio vinculado"), anidado=anidado,
    )


def pantalla_obras_sociales_y_prepagas(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    """Pedido explícito de la clienta: "y otro que diga 'Obras sociales
    y prepagas'... con el mismo diseño, campos y comportamientos que el
    de personas también". Ronda posterior: renombrada a "Obras
    sociales, prepagas y equipos terapéuticos" (solo el título visible
    de la pantalla — la `Categoria` interna en `PersonaFamilia` se deja
    "Obras sociales y prepagas" sin tocar, mismo criterio que cualquier
    renombre de este sistema: cambia el texto, no la clave que lo
    gobierna). El pedido sobre las relaciones por defecto de esta
    pantalla llegó con el mismo texto literal que el de "Empresas y
    comercios" ('Comercio vinculado'/'Empresa vinculada') — se
    interpreta como un error de tipeo (copiado de la pregunta anterior)
    y se usan en cambio las dos relaciones que ya existían para este
    catálogo desde que se creó ("Obra social vinculada a Celeste"/
    "Prepaga vinculada a Celeste", ver el pedido original de "Nuevos
    catálogos..." en CLAUDE.md) — confirmado contra la base real de la
    clienta: "Obra social vinculada a Celeste" ya está en uso ahí, en
    esta misma categoría."""
    return _pantalla_persona_familia(
        conn, categoria="Obras sociales y prepagas", titulo="Obras sociales, prepagas y equipos terapéuticos",
        etiqueta_buscar="Buscar obra social, prepaga o equipo terapéutico",
        relaciones=("Obra social vinculada a Celeste", "Prepaga vinculada a Celeste"), anidado=anidado,
    )


def pantalla_inquilinos(conn: sqlite3.Connection, *, anidado: bool = False) -> PantallaCRUD:
    """Pedido explícito de la clienta: "Base de datos, nueva solapa
    'Inquilinos' — Agregame una solapa al final de la BD que diga
    'Inquilinos', mismo formato que el de personas de la familia, la
    quiero para agendar a los inquilinos de inmuebles que estén en la
    BD correspondientes... La relación que se tiene que agregar es
    'Inquilino', y para cargar a esa BD sería la única opción válida
    disponible." — mismo patrón que los otros cuatro catálogos de
    `PersonaFamilia` (ver `_pantalla_persona_familia`), con una sola
    Relación restringida (igual que "Pacientes de Celeste")."""
    return _pantalla_persona_familia(
        conn, categoria="Inquilinos", titulo="Inquilinos",
        etiqueta_buscar="Buscar inquilino", relaciones=("Inquilino",), anidado=anidado,
    )
