"""Placas (Etapa 9 / sección 3.8, separada de Archivos varios a pedido de
la clienta): buscar y asignar las placas de nombre de los profesionales
en el tablero de cada Unidad, y armar la selección puntual para
imprimir. Ver el docstring de `app.negocio.placas` para el modelo
completo — en particular, que no se lleva ningún historial: una
posición del tablero tiene como mucho una placa a la vez.

La apariencia de "ficha de papel" de las solapas se probó primero acá
y, aprobada por la clienta, pasó a `app/gui/estilos.py` (jerarquía 2)
para todas las pantallas — no queda nada de eso local en este
archivo.

Reordenamiento de formularios (Excel de la clienta): esta pantalla deja
de ser un formulario propio del menú y pasa a ser las dos primeras
solapas ("Búsqueda y asignación de placas"/"Impresión de placas en
papel", renombradas) de "Placas para timbres", junto al catálogo
"Placas" (el tablero de posiciones/nombre grabado — distinto de esta
pantalla operativa, aunque comparten nombre) como tercera solapa —
decisión de la clienta ante un caso que el Excel no contemplaba.
`PantallaPlacas` pasa a `_PanelPlacasOperativas`: ya no es, ella misma,
una pantalla con título y `QTabWidget` propio, sino un contenedor de
lógica compartida (la cola de impresión que arma Buscar y consume
Imprimir) que expone `panel_buscar`/`panel_imprimir` para que el
formulario contenedor los sume como solapas propias. El reinicio de
filtros al reingresar a la solapa de Buscar, antes en el `showEvent` de
la pantalla completa, pasa a `_PanelBuscarPlacas` (el widget que
realmente se muestra ahora)."""
from __future__ import annotations

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from reportlab.lib.pagesizes import A4

from app.gui.pantallas.reservas import (
    _opciones_edificio,
    _opciones_localidad,
    _opciones_profesional,
    _opciones_unidad,
    _texto_profesional,
)
from app.gui.widgets.eliminar_tecla import instalar_eliminar_con_tecla
from app.gui.widgets.foco import excluir_tabla_del_tab
from app.gui.widgets.foco import instalar_enter_avanza_foco
from app.gui.widgets.grilla_operativa import (
    _agregar_item_todos,
    _corregir_seleccion_todos,
    _FiltroColapsable,
    _ids_seleccionados,
    _lista_multiseleccion,
    _seleccionar_todos,
)
from app.gui.widgets.orden_tabla import OrdenTabla, clave_orden_codigo
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional, repoblar_combo_profesional
from app.negocio.archivos_generados import SUBCARPETA_PLACAS_PARA_IMPRIMIR, carpeta_archivos_varios
from app.negocio.placas import (
    agregar_a_cola_impresion,
    asignar_placa,
    liberar_posicion,
    listar_cola_impresion,
    listar_placas,
    nombre_estandar,
    nombre_grabado,
    placa_existente_en_unidad,
    placa_se_podria_liberar,
    posiciones_libres,
    quitar_de_cola_impresion,
    texto_para_imprimir,
    unidades_en_alcance,
    vaciar_cola_impresion,
)
from app.pdf.estilos import MARGEN, clave_orden_unidad
from app.pdf.placas_pdf import (
    ALTO_PLACA,
    ANCHO_PLACA,
    GAP_ENTRE_COLUMNAS,
    GAP_ENTRE_FILAS,
    MARGEN_INTERNO_HORIZONTAL_PLACA,
    MARGEN_INTERNO_PLACA,
    generar_pdf_placas_seleccionadas,
)
from app.repositorio.registro import obtener_repositorio

# Vista previa = una miniatura de la hoja A4 real, todo escalado con el
# MISMO factor (página, márgenes, placas, espacios Y tamaño de fuente) a
# partir de las medidas reales que usa el PDF (app.pdf.placas_pdf) — así
# se mantienen las proporciones de verdad en vez de una conversión cm/px
# aparte (la de antes no escalaba la fuente junto con la caja, así que
# el texto quedaba grande para el recuadro y las cajas se veían más
# "cuadradas" de lo que son en realidad).
_PAGINA_ANCHO_PX = 650
_ESCALA_PREVIA = _PAGINA_ANCHO_PX / A4[0]


def _pt_a_px(valor_puntos: float) -> int:
    return round(valor_puntos * _ESCALA_PREVIA)


_PAGINA_ALTO_PX = _pt_a_px(A4[1])
_PAGINA_MARGEN_PX = _pt_a_px(MARGEN)
_PREVIA_ANCHO_PX = _pt_a_px(ANCHO_PLACA)
_PREVIA_ALTO_PX = _pt_a_px(ALTO_PLACA)
_PREVIA_MARGEN_PX = _pt_a_px(MARGEN_INTERNO_PLACA)  # arriba/abajo
_PREVIA_MARGEN_HORIZONTAL_PX = max(_pt_a_px(MARGEN_INTERNO_HORIZONTAL_PLACA), 1)  # izquierda/derecha
_PREVIA_GAP_COLUMNAS_PX = _pt_a_px(GAP_ENTRE_COLUMNAS)
_PREVIA_GAP_FILAS_PX = _pt_a_px(GAP_ENTRE_FILAS)
# Tamaño de fuente FIJO e igual para todas las placas (no se achica según el
# texto: la clienta lo pidió así, para que no salten diferencias visuales
# entre una placa con un nombre corto y una con uno largo). Calibrado
# independiente del de app.pdf.placas_pdf (18pt): Qt sustituye "Calibri" por
# una fuente propia del sistema, que mide distinto que la Helvetica-
# BoldOblique de reportlab, así que escalar 18pt con _pt_a_px no reproduce el
# mismo corte de línea — se calibró por separado, en píxeles de esta vista
# previa, contra la misma referencia de la clienta: "Lic. Agustina
# Viavattene" (24 caracteres) entra en una sola línea; una letra más la baja
# a dos líneas.
_PREVIA_FUENTE_PX = 16
_PLACAS_POR_PAGINA = 20  # 2 columnas x 10 filas — con GAP_ENTRE_FILAS ampliado (+1mm, pedido de la clienta) ya no entran 11 filas en una A4, ver app.pdf.placas_pdf


def _fuente_placa_previa() -> QFont:
    fuente = QFont("Calibri")
    fuente.setBold(True)
    fuente.setItalic(True)
    fuente.setPixelSize(_PREVIA_FUENTE_PX)
    return fuente


def _envolver_lineas_previa(texto: str) -> list[str]:
    """Envuelve cada línea de `texto` a mano con QFontMetrics en vez de
    dejar el salto de palabra en manos de QLabel.setWordWrap: esa opción
    arma un QTextDocument interno (aun con texto plano) que suma su
    propio margen no configurable desde QLabel, así que corta antes de
    lo que sugiere QFontMetrics — la misma clase de desajuste que ya se
    había visto con RichText/"<br/>" en una ronda anterior. Envolviendo
    a mano, con la misma métrica que calibró _PREVIA_FUENTE_PX, el corte
    de línea coincide con la ficha real (nunca corta una palabra a la
    mitad, igual que el salto de línea natural de reportlab en el PDF)."""
    metricas = QFontMetrics(_fuente_placa_previa())
    ancho_disponible = _PREVIA_ANCHO_PX - 2 * _PREVIA_MARGEN_HORIZONTAL_PX
    resultado = []
    for linea in texto.split("\n"):
        actual = ""
        for palabra in linea.split(" "):
            candidato = f"{actual} {palabra}".strip()
            if actual and metricas.boundingRect(candidato).width() > ancho_disponible:
                resultado.append(actual)
                actual = palabra
            else:
                actual = candidato
        resultado.append(actual)
    return resultado


_ANCHO_BOTON_IMPRESION = 180  # Agregar a impresión / Quitar de la lista / Generar PDF, los tres iguales
_ANCHO_MINIMO_PANEL_FILTROS = 300
_ANCHO_BOTON_BUSCAR = 290  # Asignar posición placa nueva / Reasignar.../ Liberar posición, los tres iguales
_ALTO_BOTON_BUSCAR = 46  # medido: alto natural de los dos botones de 2 líneas, "Liberar..." (1 línea) lo iguala
_MAX_CARACTERES_LINEA_PLACA = 24  # calibrado contra "Lic. Agustina Viavattene", ver app.pdf.placas_pdf
_PADDING_COLUMNA_PLACAS = 20  # padding de las columnas cortas (Localidad/Edificio/Unidad/Posición/Profesional/Personalizada)


def _titulo_campo(texto: str) -> QLabel:
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("subtituloCampo")
    return etiqueta


def _lista_seleccion_simple() -> QListWidget:
    """Mismo criterio de altura que `_lista_multiseleccion` (compartida
    por Localidad/Edificio/Unidad de "Buscar y asignar"), pero de
    selección ÚNICA — acá se elige UNA placa puntual para imprimir, no
    un conjunto."""
    lista = QListWidget()
    lista.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
    lista.setMaximumHeight(90)
    return lista


class _PanelBuscarPlacas(QWidget):
    """Widget propio (en vez de un `QWidget()` liso) solo para poder
    engancharle un `showEvent`: `_PanelPlacasOperativas` ya no es, ella
    misma, la pantalla que se muestra (ver más abajo) — el reinicio de
    filtros al reingresar a esta solapa tiene que vivir en el widget que
    realmente se muestra."""

    def __init__(self, contenedor: "_PanelPlacasOperativas") -> None:
        super().__init__()
        self._contenedor = contenedor

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._reiniciar_filtros()

    def reiniciar(self) -> None:
        """F5: mismo reset completo que ya hace `showEvent` en esta
        solapa."""
        self._reiniciar_filtros()

    def _reiniciar_filtros(self) -> None:
        self._contenedor._cargar_combo_profesional_filtro()
        self._contenedor._orden.reiniciar()
        self._contenedor.combo_profesional_filtro.setCurrentIndex(0)
        self._contenedor._cargar_localidades()
        self._contenedor.combo_profesional_filtro.setFocus()


class _PanelImprimirPlacas(QWidget):
    """Mismo motivo que `_PanelBuscarPlacas`: necesita un `showEvent`
    propio (foco inicial en Profesional) y un `QWidget()` liso no admite
    pisarle el método de instancia."""

    def __init__(self, contenedor: "_PanelPlacasOperativas") -> None:
        super().__init__()
        self._contenedor = contenedor

    def showEvent(self, event) -> None:  # noqa: N802
        """Bug real reportado por la clienta: un profesional recién
        creado no aparecía acá hasta reiniciar TODO el sistema —
        `_cargar_combo_profesional_imprimir` lo repuebla acá,
        preservando la selección vigente (no corresponde resetear nada
        más, mismo criterio que el resto del showEvent de siempre).

        Bug real relacionado, encontrado después: asignar una posición
        nueva en "Búsqueda y asignación de placas" y venir derecho acá a
        imprimirla no la mostraba — `_cargar_placas_profesional_
        imprimir` (la lista de "Placa a imprimir" de la columna
        derecha) solo estaba conectada a `combo_profesional_imprimir.
        currentIndexChanged`, así que si el profesional seleccionado NO
        cambiaba de índice al repoblar el combo (el caso normal: sigue
        siendo el mismo profesional de antes), la lista de placas
        quedaba con los datos de la última vez que SÍ cambió de
        profesional, sin importar qué se hubiera asignado/liberado
        mientras tanto en la otra solapa. Se suma el llamado directo acá
        — `listar_placas` ya consulta la base en vivo, así que recién
        entrando a esta solapa siempre refleja lo que haya quedado
        asignado."""
        super().showEvent(event)
        self._contenedor._cargar_combo_profesional_imprimir()
        self._contenedor._cargar_placas_profesional_imprimir()
        self._contenedor.combo_profesional_imprimir.setFocus()

    def reiniciar(self) -> None:
        """F5: a diferencia de `showEvent` (que solo devuelve el foco),
        esto vuelve la solapa al estado de apertura de verdad — sin
        ningún profesional elegido, la lista de "Placas a imprimir"
        vacía y la vista previa en blanco. Pedido explícito de la
        clienta: la cola ahora se conserva al cerrar/reabrir el
        sistema (`ColaImpresionPlaca`) — F5 es justamente el pedido
        explícito de "empezar de cero" (ver CLAUDE.md), así que también
        vacía la cola persistida, no solo la vista en memoria."""
        c = self._contenedor
        c._cargar_combo_profesional_imprimir()
        c.combo_profesional_imprimir.setCurrentIndex(0)
        c._cargar_placas_profesional_imprimir()
        vaciar_cola_impresion(c.conn)
        c._cola_impresion.clear()
        c.lista_impresion.clear()
        c._actualizar_vista_previa()
        c.combo_profesional_imprimir.setFocus()


class _PanelPlacasOperativas(QWidget):
    """Buscar/asignar e Imprimir placas comparten estado (la cola de
    impresión que arma Buscar y consume Imprimir), así que siguen
    viviendo en una sola clase — pero ya no es, ella misma, una solapa:
    expone `panel_buscar`/`panel_imprimir` para que el formulario
    contenedor ("Placas para timbres") los sume como dos solapas propias
    en su `QTabWidget`, junto al catálogo Placas."""

    def __init__(self, conn: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._placas_actuales: list[sqlite3.Row] = []
        # Pedido explícito de la clienta: "que conserve los nombres
        # cargados al cerrar el sistema" — se reconstruye acá, ANTES de
        # armar la UI, para que `_armar_panel_imprimir` pueble
        # `lista_impresion` ya con lo que había quedado de la sesión
        # anterior (ver `ColaImpresionPlaca`/`app.negocio.placas`).
        self._cola_impresion: list[dict] = [
            {
                "id_item_cola": fila["IdItemCola"], "id_profesional": fila["IdProfesional"],
                "linea1": fila["Linea1"], "linea2": fila["Linea2"], "etiqueta_lista": fila["EtiquetaLista"],
            }
            for fila in listar_cola_impresion(conn)
        ]
        self._armar_ui()

    def _armar_ui(self) -> None:
        self.panel_buscar = self._armar_panel_buscar()
        self.panel_imprimir = self._armar_panel_imprimir()
        self._cargar_localidades()

    # --------------------------------------------------- buscar y asignar

    def _armar_panel_buscar(self) -> QWidget:
        panel = _PanelBuscarPlacas(self)
        panel.setObjectName("panelSolapa")
        layout_principal = QHBoxLayout(panel)

        panel_filtros = QWidget()
        panel_filtros.setMinimumWidth(_ANCHO_MINIMO_PANEL_FILTROS)
        columna_filtros = QVBoxLayout(panel_filtros)
        columna_filtros.setContentsMargins(0, 0, 0, 0)
        columna_filtros.addWidget(_titulo_campo("Profesional"))
        self.combo_profesional_filtro = QComboBox()
        self._cargar_combo_profesional_filtro()
        habilitar_busqueda_profesional(self.combo_profesional_filtro)
        self.combo_profesional_filtro.currentIndexChanged.connect(self._actualizar_tabla)
        columna_filtros.addWidget(self.combo_profesional_filtro)

        columna_filtros.addWidget(_titulo_campo("Localidad"))
        self.lista_localidad = _lista_multiseleccion()
        self.lista_localidad.itemSelectionChanged.connect(self._cargar_edificios)
        self._filtro_localidad = _FiltroColapsable(self.lista_localidad)
        columna_filtros.addWidget(self._filtro_localidad)

        columna_filtros.addWidget(_titulo_campo("Edificio"))
        self.lista_edificio = _lista_multiseleccion()
        self.lista_edificio.itemSelectionChanged.connect(self._cargar_unidades)
        self._filtro_edificio = _FiltroColapsable(self.lista_edificio)
        columna_filtros.addWidget(self._filtro_edificio)

        columna_filtros.addWidget(_titulo_campo("Unidad"))
        self.lista_unidad = _lista_multiseleccion()
        self.lista_unidad.itemSelectionChanged.connect(self._filtro_unidad_cambio)
        self._filtro_unidad = _FiltroColapsable(self.lista_unidad)
        columna_filtros.addWidget(self._filtro_unidad)

        # Pedido explícito de la clienta al revisar esta pantalla: los
        # tres botones de acción bajan de la columna de la tabla (donde
        # vivían en una fila horizontal) a la columna de Filtros, uno
        # debajo del otro, en este orden — mismo criterio que Nuevo/
        # Editar/Eliminar de los catálogos genéricos (botones debajo de
        # los filtros, en la misma columna).
        self.boton_asignar_nueva = QPushButton("Asignar posición de placa\na profesional")
        self.boton_asignar_nueva.setObjectName("botonPrimario")
        self.boton_asignar_nueva.setFixedWidth(_ANCHO_BOTON_BUSCAR)
        self.boton_asignar_nueva.setFixedHeight(_ALTO_BOTON_BUSCAR)
        self.boton_asignar_nueva.clicked.connect(self._asignar_nueva)
        self.boton_reasignar = QPushButton("Reasignar posición de placa\na otro profesional")
        self.boton_reasignar.setObjectName("botonSecundario")
        self.boton_reasignar.setFixedWidth(_ANCHO_BOTON_BUSCAR)
        self.boton_reasignar.setFixedHeight(_ALTO_BOTON_BUSCAR)
        self.boton_reasignar.clicked.connect(self._reasignar)
        self.boton_liberar = QPushButton("Liberar posición de placa")
        self.boton_liberar.setObjectName("botonSecundario")
        self.boton_liberar.setFixedWidth(_ANCHO_BOTON_BUSCAR)
        self.boton_liberar.setFixedHeight(_ALTO_BOTON_BUSCAR)
        self.boton_liberar.clicked.connect(self._liberar)
        # Pedido explícito de la clienta: no es una acción sobre la fila
        # elegida como los tres de arriba, sino un filtro más (mismo
        # criterio que "Filtros que solo afectan la visualización" —
        # ver `app.negocio.placas.placa_se_podria_liberar` para el
        # criterio exacto por categoría) — por eso es `checkable`
        # (marcado = filtro activo) en vez de disparar una acción al
        # click.
        self.boton_filtro_liberables = QPushButton("Posiciones que se\npodrían liberar")
        self.boton_filtro_liberables.setObjectName("botonSecundario")
        self.boton_filtro_liberables.setFixedWidth(_ANCHO_BOTON_BUSCAR)
        self.boton_filtro_liberables.setFixedHeight(_ALTO_BOTON_BUSCAR)
        self.boton_filtro_liberables.setCheckable(True)
        self.boton_filtro_liberables.toggled.connect(self._actualizar_tabla)
        columna_filtros.addWidget(self.boton_asignar_nueva)
        columna_filtros.addWidget(self.boton_reasignar)
        columna_filtros.addWidget(self.boton_liberar)
        columna_filtros.addWidget(self.boton_filtro_liberables)

        columna_filtros.addStretch()
        layout_principal.addWidget(panel_filtros)

        columna_tabla = QVBoxLayout()
        self.tabla = QTableWidget()
        excluir_tabla_del_tab(self.tabla)
        self.tabla.setColumnCount(7)
        self.tabla.setHorizontalHeaderLabels(
            ["Localidad", "Edificio", "Unidad", "Posición", "Profesional", "Nombre grabado", "Personalizada"]
        )
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.itemSelectionChanged.connect(self._actualizar_botones_tabla)
        # Pedido explícito de la clienta al revisar esta pantalla: ya no
        # todas las columnas se reparten el ancho por igual — las seis
        # cortas (Localidad/Edificio/Unidad/Posición/Profesional/
        # Personalizada) se ajustan a su contenido, y "Nombre grabado" es
        # la única en Stretch, así se queda con todo el ancho que las
        # otras seis dejan libre (para que entren sus dos líneas más la
        # barra separadora, ver `_ajustar_columnas`).
        header = self.tabla.horizontalHeader()
        for columna in (0, 1, 2, 3, 4, 6):
            header.setSectionResizeMode(columna, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self._orden = OrdenTabla(self.tabla, self._actualizar_tabla)
        instalar_eliminar_con_tecla(self.tabla, self._liberar)
        columna_tabla.addWidget(self.tabla, stretch=1)
        layout_principal.addLayout(columna_tabla, stretch=1)

        self._actualizar_botones_tabla()
        self._foco_buscar = instalar_enter_avanza_foco([
            self.combo_profesional_filtro, self._filtro_localidad.foco_widget(),
            self._filtro_edificio.foco_widget(), self._filtro_unidad.foco_widget(),
            self.boton_asignar_nueva, self.boton_reasignar, self.boton_liberar,
            self.boton_filtro_liberables,
        ], parent=panel)
        return panel

    def _cargar_combo_profesional_filtro(self) -> None:
        """Bug real reportado por la clienta: un profesional recién
        creado no aparecía acá hasta reiniciar TODO el sistema —
        `combo_profesional_filtro` se poblaba una sola vez, en
        `_armar_panel_buscar`."""
        opciones = [(None, "Todos los profesionales")] + list(_opciones_profesional(self.conn))
        repoblar_combo_profesional(self.combo_profesional_filtro, opciones)

    def _cargar_combo_profesional_imprimir(self) -> None:
        """Bug real reportado por la clienta: ver `_cargar_combo_
        profesional_filtro` — mismo motivo, acá sin sentinel "Todos"
        (siempre hay un profesional real elegido, igual que Liquidaciones
        simuladas)."""
        repoblar_combo_profesional(self.combo_profesional_imprimir, list(_opciones_profesional(self.conn)))

    def _cargar_localidades(self) -> None:
        self.lista_localidad.blockSignals(True)
        self.lista_localidad.clear()
        _agregar_item_todos(self.lista_localidad, "Todas las localidades")
        localidades = self.conn.execute(
            "SELECT DISTINCT e.IdLocalidad, loc.Localidad FROM Edificio e "
            "LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad ORDER BY loc.Localidad"
        ).fetchall()
        for fila in localidades:
            item = QListWidgetItem(fila["Localidad"] or "(Sin localidad)")
            item.setData(Qt.ItemDataRole.UserRole, fila["IdLocalidad"])
            self.lista_localidad.addItem(item)
        _seleccionar_todos(self.lista_localidad)
        self.lista_localidad.blockSignals(False)
        self._filtro_localidad.actualizar_resumen()
        self._cargar_edificios()

    def _cargar_edificios(self) -> None:
        _corregir_seleccion_todos(self.lista_localidad)
        self._filtro_localidad.actualizar_resumen()
        localidades = _ids_seleccionados(self.lista_localidad)
        self.lista_edificio.blockSignals(True)
        self.lista_edificio.clear()
        _agregar_item_todos(self.lista_edificio, "Todos los edificios")
        sql = "SELECT IdEdificio, Nombre FROM Edificio"
        parametros: list = []
        if localidades:
            marcas = []
            for localidad in localidades:
                if localidad is None:
                    marcas.append("IdLocalidad IS NULL")
                else:
                    marcas.append("IdLocalidad = ?")
                    parametros.append(localidad)
            sql += " WHERE " + " OR ".join(marcas)
        sql += " ORDER BY Nombre"
        for fila in self.conn.execute(sql, parametros).fetchall():
            item = QListWidgetItem(fila["Nombre"])
            item.setData(Qt.ItemDataRole.UserRole, fila["IdEdificio"])
            self.lista_edificio.addItem(item)
        _seleccionar_todos(self.lista_edificio)
        self.lista_edificio.blockSignals(False)
        self._filtro_edificio.actualizar_resumen()
        self._cargar_unidades()

    def _cargar_unidades(self) -> None:
        _corregir_seleccion_todos(self.lista_edificio)
        self._filtro_edificio.actualizar_resumen()
        ids_edificio = _ids_seleccionados(self.lista_edificio)
        self.lista_unidad.blockSignals(True)
        self.lista_unidad.clear()
        _agregar_item_todos(self.lista_unidad, "Todas las unidades")
        sql = (
            "SELECT u.IdUnidad, u.Departamento, e.Nombre AS NombreEdificio FROM Unidad u "
            "JOIN Edificio e ON e.IdEdificio = u.IdEdificio"
        )
        parametros: list = []
        if ids_edificio:
            placeholders = ", ".join("?" for _ in ids_edificio)
            sql += f" WHERE u.IdEdificio IN ({placeholders})"
            parametros = ids_edificio
        filas = sorted(
            self.conn.execute(sql, parametros).fetchall(), key=lambda f: (f["NombreEdificio"], f["Departamento"]),
        )
        for fila in filas:
            item = QListWidgetItem(f"{fila['NombreEdificio']} - {fila['Departamento']}")
            item.setData(Qt.ItemDataRole.UserRole, fila["IdUnidad"])
            self.lista_unidad.addItem(item)
        _seleccionar_todos(self.lista_unidad)
        self.lista_unidad.blockSignals(False)
        self._filtro_unidad.actualizar_resumen()
        self._actualizar_tabla()

    def _filtro_unidad_cambio(self) -> None:
        _corregir_seleccion_todos(self.lista_unidad)
        self._filtro_unidad.actualizar_resumen()
        self._actualizar_tabla()

    @staticmethod
    def _clave_orden(columna: int):
        claves = {
            0: lambda e: e["localidad"],
            1: lambda e: e["edificio"],
            2: lambda e: clave_orden_unidad(e["unidad"]),
            3: lambda e: e["placa"]["PosicionTablero"] or 0,
            4: lambda e: clave_orden_codigo(e["texto_profesional"]),
            5: lambda e: e["nombre"],
            6: lambda e: e["placa"]["EsPersonalizada"],
        }
        return claves[columna]

    def _posiciones_libres_en_alcance(self, ids_localidad, ids_edificio, ids_unidad) -> list[dict]:
        """Posiciones del tablero todavía SIN placa, dentro del mismo
        alcance de Localidad/Edificio/Unidad que el resto de la tabla
        (nunca acotadas por el filtro de Profesional — una posición
        libre no es de nadie). Pedido explícito de la clienta: el
        filtro "Posiciones que se podrían liberar" tiene que mostrar
        también estas, no solo las ocupadas que califican por
        categoría — da una foto completa de qué lugar hay disponible.
        Se devuelven como diccionarios "placa" livianos (`IdPlaca=None`)
        — `_DialogoPlaca`/`_reasignar` ya saben leer un `placa_existente`
        sin profesional (el mismo caso que una placa vieja sin dueño
        actual), así que seleccionar una de estas filas y usar
        "Reasignar..." funciona igual que asignar una nueva; `_liberar`
        y la tecla Delete quedan deshabilitados para estas filas
        (`_actualizar_botones_tabla`, `_liberar` — nada que liberar)."""
        libres = []
        for unidad in unidades_en_alcance(
            self.conn, ids_localidad=ids_localidad, ids_edificio=ids_edificio, ids_unidad=ids_unidad,
        ):
            for posicion in posiciones_libres(self.conn, unidad["IdUnidad"]):
                libres.append({
                    "IdPlaca": None, "IdUnidad": unidad["IdUnidad"], "PosicionTablero": posicion,
                    "IdProfesional": None, "NombreGrabado": None, "EsPersonalizada": 0,
                    "Departamento": unidad["Departamento"], "IdEdificio": unidad["IdEdificio"],
                    "NombreEdificio": unidad["NombreEdificio"], "DomicilioLocalidad": unidad["DomicilioLocalidad"],
                })
        return libres

    def _actualizar_tabla(self) -> None:
        ids_localidad = _ids_seleccionados(self.lista_localidad) or None
        ids_edificio = _ids_seleccionados(self.lista_edificio) or None
        ids_unidad = _ids_seleccionados(self.lista_unidad) or None
        placas = listar_placas(
            self.conn, ids_localidad=ids_localidad, ids_edificio=ids_edificio, ids_unidad=ids_unidad,
            id_profesional=self.combo_profesional_filtro.currentData(),
        )
        if self.boton_filtro_liberables.isChecked():
            placas = [p for p in placas if placa_se_podria_liberar(self.conn, p)]
            placas = placas + self._posiciones_libres_en_alcance(ids_localidad, ids_edificio, ids_unidad)
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        enriquecidos = []
        for placa in placas:
            profesional = repo_profesional.obtener(placa["IdProfesional"]) if placa["IdProfesional"] else None
            enriquecidos.append({
                "placa": placa,
                "localidad": placa["DomicilioLocalidad"] or "",
                "edificio": placa["NombreEdificio"],
                "unidad": placa["Departamento"],
                "texto_profesional": _texto_profesional(profesional) if profesional else "",
                "nombre": nombre_grabado(placa, profesional) if profesional else (placa["NombreGrabado"] or ""),
            })

        if self._orden.columna is not None:
            enriquecidos.sort(key=self._clave_orden(self._orden.columna), reverse=not self._orden.ascendente)
        else:
            # Localidad, Edificio, Unidad, Posición (sort estable: se ordena
            # primero por la clave menos significativa, pedido de la clienta).
            enriquecidos.sort(key=lambda e: e["placa"]["PosicionTablero"] or 0)
            enriquecidos.sort(key=lambda e: clave_orden_unidad(e["unidad"]))
            enriquecidos.sort(key=lambda e: e["edificio"])
            enriquecidos.sort(key=lambda e: e["localidad"])

        self._placas_actuales = [e["placa"] for e in enriquecidos]
        self.tabla.setRowCount(len(enriquecidos))
        for fila_idx, e in enumerate(enriquecidos):
            placa = e["placa"]
            self.tabla.setItem(fila_idx, 0, QTableWidgetItem(e["localidad"]))
            self.tabla.setItem(fila_idx, 1, QTableWidgetItem(e["edificio"]))
            item_unidad = QTableWidgetItem(e["unidad"])
            item_unidad.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla.setItem(fila_idx, 2, item_unidad)
            item_posicion = QTableWidgetItem(str(placa["PosicionTablero"]))
            item_posicion.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla.setItem(fila_idx, 3, item_posicion)
            self.tabla.setItem(fila_idx, 4, QTableWidgetItem(e["texto_profesional"]))
            # Pedido explícito de la clienta: un nombre grabado de dos
            # líneas se guarda con un salto de línea real (mismo formato
            # que arma `texto_para_imprimir`), pero en esta columna se
            # muestra con " / " en vez del salto — "la barra solo es
            # visual en el campo para que sepa a simple vista que se hizo
            # en dos líneas".
            self.tabla.setItem(fila_idx, 5, QTableWidgetItem(e["nombre"].replace("\n", " / ")))
            item_personalizada = QTableWidgetItem("Sí" if placa["EsPersonalizada"] else "No")
            item_personalizada.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla.setItem(fila_idx, 6, item_personalizada)
        self._ajustar_columnas()
        self._actualizar_botones_tabla()

    def _ajustar_columnas(self) -> None:
        self.tabla.resizeColumnsToContents()
        for columna in (0, 1, 2, 3, 4, 6):
            self.tabla.setColumnWidth(columna, self.tabla.columnWidth(columna) + _PADDING_COLUMNA_PLACAS)

    def _fila_seleccionada_placa(self) -> sqlite3.Row | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return self._placas_actuales[filas[0].row()]

    def _actualizar_botones_tabla(self) -> None:
        placa = self._fila_seleccionada_placa()
        hay_seleccion = placa is not None
        # Una posición LIBRE (ver `_posiciones_libres_en_alcance`) no
        # tiene `IdPlaca` real — "Reasignar..." la asigna de una
        # (`_DialogoPlaca` ya sabe armarse sin profesional previo), pero
        # "Liberar" no tiene nada que liberar.
        self.boton_reasignar.setEnabled(hay_seleccion)
        self.boton_liberar.setEnabled(hay_seleccion and placa["IdPlaca"] is not None)

    def _confirmar_sin_duplicado_en_unidad(
        self, *, titulo: str, id_unidad: int, id_profesional: int, excluir_posicion: int,
    ) -> bool:
        """Bug real reportado por la clienta (caso testigo R108: placas 25
        y 29 del mismo tablero, las dos a su nombre): avisa antes de
        asignar/reasignar si el profesional elegido ya tiene otra placa
        en esta misma unidad — más de una placa a la vez es válido ENTRE
        unidades distintas (ej. una estándar en una y una personalizada en
        otra), pero nunca tuvo sentido DENTRO de la misma. Devuelve True
        si está en condiciones de seguir (no había duplicado, o el
        operador eligió liberar la vieja), False si canceló."""
        duplicada = placa_existente_en_unidad(
            self.conn, id_unidad=id_unidad, id_profesional=id_profesional, excluir_posicion=excluir_posicion,
        )
        if duplicada is None:
            return True
        profesional = obtener_repositorio(self.conn, "Profesional").obtener(id_profesional)
        cuadro = QMessageBox(self)
        cuadro.setWindowTitle(titulo)
        cuadro.setText(
            f"{nombre_estandar(profesional)} ya tiene otra placa en esta misma unidad "
            f"(posición {duplicada['PosicionTablero']}).\n\n"
            "Un profesional no debería tener dos placas en el mismo tablero — "
            "¿liberás esa otra posición para seguir?"
        )
        boton_liberar = cuadro.addButton("Liberar la otra posición y continuar", QMessageBox.ButtonRole.AcceptRole)
        boton_cancelar = cuadro.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        cuadro.setDefaultButton(boton_cancelar)
        cuadro.exec()
        if cuadro.clickedButton() is boton_liberar:
            liberar_posicion(self.conn, duplicada["IdPlaca"])
            return True
        return False

    def _asignar_nueva(self) -> None:
        dialogo = _DialogoPlaca(self.conn, parent=self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        valores = dialogo.valores()
        if valores["id_unidad"] is None or valores["posicion"] is None:
            # Pedido explícito de la clienta: si la unidad elegida no tiene
            # ninguna posición libre en el tablero, el aviso sugiere la
            # alternativa real — reasignar una posición ya ocupada por otro
            # profesional — en vez de solo decir "no hay lugar".
            QMessageBox.warning(
                self, "Asignar placa nueva",
                "Esta unidad no tiene ninguna posición libre en el tablero.\n\n"
                "Para asignarle una placa a este profesional, primero hay que reasignar "
                "la posición de otro profesional (botón \"Reasignar posición de placa\").",
            )
            return
        if not self._confirmar_sin_duplicado_en_unidad(
            titulo="Asignar placa nueva", id_unidad=valores["id_unidad"], id_profesional=valores["id_profesional"],
            excluir_posicion=valores["posicion"],
        ):
            return
        try:
            asignar_placa(self.conn, **valores)
        except ValueError as error:
            QMessageBox.warning(self, "Asignar placa nueva", str(error))
            return
        self._actualizar_tabla()
        QMessageBox.information(self, "Asignar placa nueva", "Placa asignada con éxito.")

    def _reasignar(self) -> None:
        placa = self._fila_seleccionada_placa()
        if placa is None:
            return
        dialogo = _DialogoPlaca(self.conn, placa_existente=placa, parent=self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        valores = dialogo.valores()
        if not self._confirmar_sin_duplicado_en_unidad(
            titulo="Reasignar", id_unidad=valores["id_unidad"], id_profesional=valores["id_profesional"],
            excluir_posicion=valores["posicion"],
        ):
            return
        try:
            asignar_placa(self.conn, **valores)
        except ValueError as error:
            QMessageBox.warning(self, "Reasignar", str(error))
            return
        self._actualizar_tabla()
        QMessageBox.information(self, "Reasignar", "Placa reasignada con éxito.")

    def _liberar(self) -> None:
        placa = self._fila_seleccionada_placa()
        # Una posición ya LIBRE (ver `_posiciones_libres_en_alcance`) no
        # tiene `IdPlaca` real — nada que liberar. El botón ya queda
        # deshabilitado para esta fila (`_actualizar_botones_tabla`),
        # pero la tecla Delete (`instalar_eliminar_con_tecla`) llama a
        # esta acción directo sin mirar ese estado.
        if placa is None or placa["IdPlaca"] is None:
            return
        confirmacion = QMessageBox.question(
            self, "Liberar posición", "¿Confirmás dejar esta posición del tablero vacía?",
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return
        liberar_posicion(self.conn, placa["IdPlaca"])
        self._actualizar_tabla()
        QMessageBox.information(self, "Liberar posición", "Posición liberada con éxito.")

    # ------------------------------------------------------------ imprimir

    def _armar_panel_imprimir(self) -> QWidget:
        panel = _PanelImprimirPlacas(self)
        panel.setObjectName("panelSolapa")
        layout_principal = QHBoxLayout(panel)

        columna_izquierda = QVBoxLayout()
        columna_izquierda.addWidget(_titulo_campo("Buscar profesional"))
        self.combo_profesional_imprimir = QComboBox()
        self._cargar_combo_profesional_imprimir()
        habilitar_busqueda_profesional(self.combo_profesional_imprimir)
        self.combo_profesional_imprimir.currentIndexChanged.connect(self._cargar_placas_profesional_imprimir)
        columna_izquierda.addWidget(self.combo_profesional_imprimir)

        # Pedido explícito de la clienta: un profesional puede tener más de
        # una placa asignada (ej. una estándar en una unidad y una
        # personalizada en otra) — este selector colapsable (mismo widget
        # que Localidad/Edificio/Unidad de "Buscar y asignar") deja elegir
        # CUÁL de ellas imprimir, en vez de levantar "la primera
        # personalizada que aparezca" a ciegas.
        columna_izquierda.addWidget(_titulo_campo("Placa a imprimir"))
        self.lista_placa_imprimir = _lista_seleccion_simple()
        self.lista_placa_imprimir.itemSelectionChanged.connect(self._actualizar_boton_agregar_impresion)
        self._filtro_placa_imprimir = _FiltroColapsable(self.lista_placa_imprimir)
        columna_izquierda.addWidget(self._filtro_placa_imprimir)

        fila_agregar = QHBoxLayout()
        self.boton_agregar_impresion = QPushButton("Agregar a impresión")
        self.boton_agregar_impresion.setObjectName("botonSecundario")
        self.boton_agregar_impresion.setFixedWidth(_ANCHO_BOTON_IMPRESION)
        self.boton_agregar_impresion.clicked.connect(self._agregar_a_impresion)
        fila_agregar.addStretch()
        fila_agregar.addWidget(self.boton_agregar_impresion)
        fila_agregar.addStretch()
        columna_izquierda.addLayout(fila_agregar)

        columna_izquierda.addWidget(_titulo_campo("Placas a imprimir"))
        self.lista_impresion = QListWidget()
        for entrada in self._cola_impresion:  # lo que quedó cargado de la sesión anterior, ver __init__
            self.lista_impresion.addItem(entrada["etiqueta_lista"])
        columna_izquierda.addWidget(self.lista_impresion, stretch=1)

        fila_botones = QHBoxLayout()
        self.boton_quitar_impresion = QPushButton("Quitar de la lista")
        self.boton_quitar_impresion.setObjectName("botonSecundario")
        self.boton_quitar_impresion.setFixedWidth(_ANCHO_BOTON_IMPRESION)
        self.boton_quitar_impresion.clicked.connect(self._quitar_de_impresion)
        self.boton_generar_pdf = QPushButton("Generar PDF")
        self.boton_generar_pdf.setObjectName("botonPrimario")
        self.boton_generar_pdf.setFixedWidth(_ANCHO_BOTON_IMPRESION)
        self.boton_generar_pdf.clicked.connect(self._generar_pdf_impresion)
        fila_botones.addStretch()
        fila_botones.addWidget(self.boton_quitar_impresion)
        fila_botones.addWidget(self.boton_generar_pdf)
        columna_izquierda.addLayout(fila_botones)
        layout_principal.addLayout(columna_izquierda, stretch=1)

        columna_derecha = QVBoxLayout()
        columna_derecha.addWidget(_titulo_campo("Vista previa"))
        self.area_previa = QScrollArea()
        self.area_previa.setWidgetResizable(True)
        columna_derecha.addWidget(self.area_previa, stretch=1)
        layout_principal.addLayout(columna_derecha, stretch=1)
        self._actualizar_vista_previa()
        self._cargar_placas_profesional_imprimir()
        self._foco_imprimir = instalar_enter_avanza_foco([
            self.combo_profesional_imprimir, self._filtro_placa_imprimir.foco_widget(),
            self.boton_agregar_impresion, self.boton_quitar_impresion, self.boton_generar_pdf,
        ], parent=panel)

        return panel

    def _cargar_placas_profesional_imprimir(self) -> None:
        id_profesional = self.combo_profesional_imprimir.currentData()
        self.lista_placa_imprimir.blockSignals(True)
        self.lista_placa_imprimir.clear()
        if id_profesional is not None:
            for placa in listar_placas(self.conn, id_profesional=id_profesional):
                etiqueta = f"{placa['NombreEdificio']} - {placa['Departamento']} (Posición {placa['PosicionTablero']})"
                if placa["EsPersonalizada"]:
                    etiqueta += " - Personalizada"
                item = QListWidgetItem(etiqueta)
                item.setData(Qt.ItemDataRole.UserRole, placa["IdPlaca"])
                self.lista_placa_imprimir.addItem(item)
        if self.lista_placa_imprimir.count() == 1:
            self.lista_placa_imprimir.setCurrentRow(0)  # único resultado: se preselecciona sola
        self.lista_placa_imprimir.blockSignals(False)
        self._filtro_placa_imprimir.actualizar_resumen()
        self._actualizar_boton_agregar_impresion()

    def _placa_seleccionada_imprimir(self) -> sqlite3.Row | None:
        items = self.lista_placa_imprimir.selectedItems()
        if not items:
            return None
        return obtener_repositorio(self.conn, "Placa").obtener(items[0].data(Qt.ItemDataRole.UserRole))

    def _actualizar_boton_agregar_impresion(self) -> None:
        # Sin ninguna placa asignada, "Agregar a impresión" sigue andando
        # (imprime la ficha estándar, mismo criterio de siempre) — con más
        # de una y ninguna elegida, se bloquea: hay que elegir cuál.
        sin_placas = self.lista_placa_imprimir.count() == 0
        hay_seleccion = bool(self.lista_placa_imprimir.selectedItems())
        self.boton_agregar_impresion.setEnabled(sin_placas or hay_seleccion)

    def _agregar_a_impresion(self) -> None:
        id_profesional = self.combo_profesional_imprimir.currentData()
        if id_profesional is None:
            return
        # Pedido explícito de la clienta: un profesional puede tener más de
        # una placa asignada (ej. una estándar en una unidad y una
        # personalizada en otra) — se imprime la que esté elegida en
        # "Placa a imprimir", no "la primera personalizada que aparezca".
        placa = self._placa_seleccionada_imprimir()
        if placa is not None and placa["EsPersonalizada"] and placa["NombreGrabado"]:
            lineas = placa["NombreGrabado"].split("\n")
            linea1 = lineas[0]
            linea2 = lineas[1] if len(lineas) > 1 else None
            nombre_personalizado = placa["NombreGrabado"]
        else:
            linea1 = None
            linea2 = None
            nombre_personalizado = None

        etiqueta_base = self.combo_profesional_imprimir.currentText()
        etiqueta_lista = f"{etiqueta_base} (personalizada)" if nombre_personalizado else etiqueta_base
        id_item_cola = agregar_a_cola_impresion(
            self.conn, id_profesional=id_profesional, linea1=linea1, linea2=linea2, etiqueta_lista=etiqueta_lista,
        )
        self._cola_impresion.append({
            "id_item_cola": id_item_cola, "id_profesional": id_profesional,
            "linea1": linea1, "linea2": linea2, "etiqueta_lista": etiqueta_lista,
        })
        self.lista_impresion.addItem(etiqueta_lista)
        self._actualizar_vista_previa()

    def _quitar_de_impresion(self) -> None:
        fila = self.lista_impresion.currentRow()
        if fila < 0:
            return
        self.lista_impresion.takeItem(fila)
        entrada = self._cola_impresion.pop(fila)
        quitar_de_cola_impresion(self.conn, entrada["id_item_cola"])
        self._actualizar_vista_previa()

    def _textos_cola_impresion(self) -> list[str]:
        repo_profesional = obtener_repositorio(self.conn, "Profesional")
        textos = []
        for entrada in self._cola_impresion:
            profesional = repo_profesional.obtener(entrada["id_profesional"])
            if profesional is None:
                continue
            textos.append(texto_para_imprimir(profesional, linea1=entrada["linea1"], linea2=entrada["linea2"]))
        return textos

    @staticmethod
    def _armar_placa_previa(texto: str) -> QLabel:
        # El salto de línea NO se deja en manos de QLabel.setWordWrap: esa
        # opción arma internamente un QTextDocument (aun con texto plano)
        # que suma su propio margen interno no configurable desde QLabel, y
        # con eso corta antes de lo que sugiere QFontMetrics — la misma
        # clase de desajuste que ya se había visto con RichText/"<br/>". Se
        # envuelve a mano línea por línea con la MISMA QFontMetrics que
        # calibró _PREVIA_FUENTE_PX, para que coincida con la ficha real.
        etiqueta = QLabel("\n".join(_envolver_lineas_previa(texto)))
        etiqueta.setWordWrap(False)
        etiqueta.setFont(_fuente_placa_previa())
        etiqueta.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        etiqueta.setFixedSize(_PREVIA_ANCHO_PX, _PREVIA_ALTO_PX)  # tamaño físico fijo, como la placa real
        etiqueta.setStyleSheet(
            f"border: 1px solid black; padding: {_PREVIA_MARGEN_PX}px {_PREVIA_MARGEN_HORIZONTAL_PX}px;"
        )
        return etiqueta

    @staticmethod
    def _armar_pagina_previa(textos_pagina: list[str]) -> QFrame:
        """Una "hoja" A4 en miniatura (mismas proporciones reales) con
        hasta 22 placas — igual paginado que generar_pdf_placas_
        seleccionadas — para que la vista previa simule de verdad la
        hoja que va a salir impresa, no una lista suelta de recuadros."""
        pagina = QFrame()
        pagina.setFixedWidth(_PAGINA_ANCHO_PX)
        pagina.setMinimumHeight(_PAGINA_ALTO_PX)  # alto real de una A4 a esta escala; crece si hace falta más lugar
        pagina.setStyleSheet("background-color: #FFFFFF; border: 1px solid #999999;")
        grid = QGridLayout(pagina)
        grid.setContentsMargins(_PAGINA_MARGEN_PX, _PAGINA_MARGEN_PX, _PAGINA_MARGEN_PX, _PAGINA_MARGEN_PX)
        grid.setHorizontalSpacing(_PREVIA_GAP_COLUMNAS_PX)
        grid.setVerticalSpacing(_PREVIA_GAP_FILAS_PX)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        for indice, texto in enumerate(textos_pagina):
            fila, columna = divmod(indice, 2)
            grid.addWidget(_PanelPlacasOperativas._armar_placa_previa(texto), fila, columna)
        return pagina

    def _actualizar_vista_previa(self) -> None:
        contenedor = QWidget()
        layout_paginas = QVBoxLayout(contenedor)
        layout_paginas.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        layout_paginas.setSpacing(16)

        textos = self._textos_cola_impresion()
        for inicio in range(0, len(textos), _PLACAS_POR_PAGINA):
            layout_paginas.addWidget(self._armar_pagina_previa(textos[inicio:inicio + _PLACAS_POR_PAGINA]))

        self.area_previa.setWidget(contenedor)

    def _generar_pdf_impresion(self) -> None:
        if not self._cola_impresion:
            QMessageBox.information(self, "Generar PDF", "Todavía no agregaste ninguna placa a la lista.")
            return
        try:
            directorio = str(carpeta_archivos_varios(self.conn, SUBCARPETA_PLACAS_PARA_IMPRIMIR))
            entradas = [
                {"id_profesional": e["id_profesional"], "linea1": e["linea1"], "linea2": e["linea2"]}
                for e in self._cola_impresion
            ]
            ruta = generar_pdf_placas_seleccionadas(self.conn, directorio, entradas)
        except ValueError as error:
            QMessageBox.warning(self, "Generar PDF", str(error))
            return
        QMessageBox.information(self, "Generar PDF", f"Se generó el PDF en:\n{ruta}")
        vaciar_cola_impresion(self.conn)
        self._cola_impresion.clear()
        self.lista_impresion.clear()
        self._actualizar_vista_previa()


class _DialogoPlaca(QDialog):
    def __init__(self, conn: sqlite3.Connection, *, placa_existente: sqlite3.Row | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        self.placa_existente = placa_existente
        self.setWindowTitle("Reasignar placa" if placa_existente else "Asignar placa nueva")
        layout = QFormLayout(self)

        if placa_existente is None:
            # Pedido explícito de la clienta: Localidad/Edificio/Unidad se ven
            # y se eligen por separado (no un combo compacto "Edificio -
            # Unidad") — mismo criterio subido a regla general del sistema,
            # ver "Selectores de ubicación" en CLAUDE.md. Cascada real
            # (reusa `_opciones_localidad`/`_opciones_edificio`/
            # `_opciones_unidad`, import cruzado de `reservas.py` — mismo
            # criterio que el resto de las pantallas que arman esta misma
            # cascada). Si un nivel tiene una sola opción, se preselecciona y
            # se deshabilita — un combo deshabilitado queda afuera de la
            # cadena de foco de Qt sola, así que el foco pasa solo al
            # siguiente selector sin código extra.
            self.combo_localidad = QComboBox()
            self.combo_localidad.currentIndexChanged.connect(self._cargar_edificios_dialogo)
            layout.addRow("Localidad", self.combo_localidad)

            self.combo_edificio = QComboBox()
            self.combo_edificio.currentIndexChanged.connect(self._cargar_unidades_dialogo)
            layout.addRow("Edificio", self.combo_edificio)

            self.combo_unidad = QComboBox()
            self.combo_unidad.currentIndexChanged.connect(self._cargar_posiciones_libres)
            layout.addRow("Unidad", self.combo_unidad)

            self.combo_posicion = QComboBox()
            layout.addRow("Posición libre", self.combo_posicion)
            self._cargar_localidades_dialogo()
        else:
            unidad = obtener_repositorio(conn, "Unidad").obtener(placa_existente["IdUnidad"])
            edificio = obtener_repositorio(conn, "Edificio").obtener(unidad["IdEdificio"])
            localidad = (
                obtener_repositorio(conn, "Localidad").obtener(edificio["IdLocalidad"])
                if edificio["IdLocalidad"] else None
            )
            layout.addRow("Localidad", QLabel(localidad["Localidad"] if localidad else "(Sin localidad)"))
            layout.addRow("Edificio", QLabel(edificio["Nombre"]))
            layout.addRow("Unidad", QLabel(unidad["Departamento"]))
            layout.addRow("Posición", QLabel(str(placa_existente["PosicionTablero"])))

        self.combo_profesional = QComboBox()
        for id_profesional, etiqueta in _opciones_profesional(conn):
            self.combo_profesional.addItem(etiqueta, id_profesional)
        habilitar_busqueda_profesional(self.combo_profesional)
        if placa_existente is not None and placa_existente["IdProfesional"]:
            indice = self.combo_profesional.findData(placa_existente["IdProfesional"])
            if indice >= 0:
                self.combo_profesional.setCurrentIndex(indice)
        layout.addRow("Profesional", self.combo_profesional)

        # Pedido explícito de la clienta: el nombre personalizado admite
        # DOS líneas acá (antes un solo campo) — "si pongo texto en las dos
        # líneas las acomoda de acuerdo a lo que trabajamos por impresión",
        # mismo criterio de línea 1/línea 2 que ya usaba "Agregar a
        # impresión" (que ahora levanta esto de acá en vez de pedirlo de
        # nuevo, ver `_agregar_a_impresion`). Cada línea limitada a
        # `_MAX_CARACTERES_LINEA_PLACA` — el límite visual calibrado contra
        # "Lic. Agustina Viavattene" (ver `app.pdf.placas_pdf`).
        self.casilla_personalizada = QCheckBox("Nombre grabado personalizado")
        self.campo_linea1_personalizada = QLineEdit()
        self.campo_linea1_personalizada.setPlaceholderText("Línea 1")
        self.campo_linea1_personalizada.setMaxLength(_MAX_CARACTERES_LINEA_PLACA)
        self.campo_linea1_personalizada.setEnabled(False)
        self.campo_linea2_personalizada = QLineEdit()
        self.campo_linea2_personalizada.setPlaceholderText("Línea 2 (opcional)")
        self.campo_linea2_personalizada.setMaxLength(_MAX_CARACTERES_LINEA_PLACA)
        self.campo_linea2_personalizada.setEnabled(False)
        self.casilla_personalizada.toggled.connect(self.campo_linea1_personalizada.setEnabled)
        self.casilla_personalizada.toggled.connect(self.campo_linea2_personalizada.setEnabled)
        if placa_existente is not None and placa_existente["EsPersonalizada"]:
            self.casilla_personalizada.setChecked(True)
            lineas = (placa_existente["NombreGrabado"] or "").split("\n")
            self.campo_linea1_personalizada.setText(lineas[0])
            if len(lineas) > 1:
                self.campo_linea2_personalizada.setText(lineas[1])
        layout.addRow(self.casilla_personalizada)
        layout.addRow("Línea 1", self.campo_linea1_personalizada)
        layout.addRow("Línea 2", self.campo_linea2_personalizada)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        layout.addRow(botones)

    def _cargar_localidades_dialogo(self) -> None:
        self.combo_localidad.blockSignals(True)
        self.combo_localidad.clear()
        opciones = _opciones_localidad(self.conn)
        for id_localidad, etiqueta in opciones:
            self.combo_localidad.addItem(etiqueta, id_localidad)
        self.combo_localidad.blockSignals(False)
        self.combo_localidad.setEnabled(len(opciones) > 1)
        self._cargar_edificios_dialogo()

    def _cargar_edificios_dialogo(self) -> None:
        id_localidad = self.combo_localidad.currentData()
        self.combo_edificio.blockSignals(True)
        self.combo_edificio.clear()
        opciones = _opciones_edificio(self.conn, id_localidad)
        for id_edificio, etiqueta in opciones:
            self.combo_edificio.addItem(etiqueta, id_edificio)
        self.combo_edificio.blockSignals(False)
        self.combo_edificio.setEnabled(len(opciones) > 1)
        self._cargar_unidades_dialogo()

    def _cargar_unidades_dialogo(self) -> None:
        id_edificio = self.combo_edificio.currentData()
        self.combo_unidad.blockSignals(True)
        self.combo_unidad.clear()
        for id_unidad, etiqueta in _opciones_unidad(self.conn, id_edificio):
            self.combo_unidad.addItem(etiqueta, id_unidad)
        self.combo_unidad.blockSignals(False)
        self._cargar_posiciones_libres()

    def _cargar_posiciones_libres(self) -> None:
        id_unidad = self.combo_unidad.currentData()
        self.combo_posicion.clear()
        if id_unidad is None:
            return
        for posicion in posiciones_libres(self.conn, id_unidad):
            self.combo_posicion.addItem(str(posicion), posicion)

    def valores(self) -> dict:
        if self.placa_existente is None:
            id_unidad = self.combo_unidad.currentData()
            posicion = self.combo_posicion.currentData()
        else:
            id_unidad = self.placa_existente["IdUnidad"]
            posicion = self.placa_existente["PosicionTablero"]
        linea1 = self.campo_linea1_personalizada.text().strip()
        linea2 = self.campo_linea2_personalizada.text().strip()
        nombre_personalizado = "\n".join(linea for linea in (linea1, linea2) if linea) or None
        return {
            "id_unidad": id_unidad,
            "posicion": posicion,
            "id_profesional": self.combo_profesional.currentData(),
            "es_personalizada": self.casilla_personalizada.isChecked(),
            "nombre_grabado_personalizado": nombre_personalizado,
        }
