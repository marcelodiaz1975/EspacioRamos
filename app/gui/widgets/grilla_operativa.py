"""Widget reutilizable de la "Grilla Operativa" (miscelánea, ago-2026):
filtros (localidad/edificio/unidad/día de semana/profesional) + selector
de período (mes en curso por defecto, sin rango Desde/Hasta — la clienta
pidió sacarlo) + modo de visualización + la grilla en sí
(encabezados apilados como en el PDF de Disponibilidad: Día de la
semana > Localidad > Edificio > Unidad > Consultorio, omitiendo
Localidad/Edificio cuando solo hay uno, más las columnas Tipo de
bloque/Horario y las líneas gruesas estructurales, igual que el PDF) +
cuadro de texto de detalle al hacer clic en una celda.

Se monta en la pantalla "Grilla operativa" y, más adelante, en los
formularios de reservas/vacaciones/licencias/ausencias (cada uno la
reutiliza tal cual, según se vaya conectando).

Colores: verde y rojo son versiones bien claras de los que usan los PDF
(para que el código dentro de la celda se siga leyendo con fondo de
color) — no comparten constante con `app/pdf/estilos.py` a propósito,
así un cambio de paleta de un lado no mueve el otro sin querer.
Amarillo y el azul oscuro del filtro de profesional sí quedan iguales
que en el resto de la app."""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Callable

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QPolygon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStyle,
    QTableWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.gui.estilos import COLOR_AMARILLO, COLOR_AZUL_OSCURO, COLOR_NIVEL_1
from app.gui.widgets.foco import excluir_tabla_del_tab
from app.gui.widgets.orden_tabla import clave_orden_profesional
from app.gui.widgets.selector_profesional import habilitar_busqueda_profesional
from app.negocio.avance_mes import puede_avanzarse_mes
from app.negocio.dias import fecha_a_dia_semana, parsear_periodo, periodo_actual, primer_dia_mes, sumar_meses, ultimo_dia_mes
from app.pdf.estilos import clave_orden_unidad
from app.negocio.grilla import dias_grilla
from app.negocio.grilla_operativa import (
    AMARILLO,
    AZUL_OSCURO,
    BLANCA,
    BLANCO,
    NEGRA,
    ROJO,
    VERDE,
    CeldaGrillaOperativa,
    calcular_grilla_operativa,
    claves_con_ausencia,
)

_COLOR_VERDE_CLARO = "#C8E6C9"
_COLOR_ROJO_CLARO = "#FFCDD2"
_COLOR_HEX = {BLANCO: "#FFFFFF", VERDE: _COLOR_VERDE_CLARO, AMARILLO: COLOR_AMARILLO, ROJO: _COLOR_ROJO_CLARO, AZUL_OSCURO: COLOR_AZUL_OSCURO}
_FUENTE_HEX = {BLANCA: "#FFFFFF"}  # "negra" es el default de _CeldaGrilla, no hace falta mapearla
_ANCHO_CODIGO_CORTO = "A99"  # letra + 2 dígitos
_ANCHO_CODIGO_LARGO = "A999"  # letra + 3 dígitos
_GROSOR_GRUESO = 3  # línea estructural — mismo criterio visual que _GROSOR_GRUESO de grilla_pdf.py
# Pedido de la clienta al revisar Grilla semanal: las separaciones de
# UNIDAD (dentro de un mismo día) se distinguen con un color/grosor
# intermedio entre la línea fina de grilla (#999999, 1px) y la línea
# gruesa negra que separa DÍAS (#000000, 3px) — ni tan sutil como la
# primera, ni tan marcada como la segunda. Mismo criterio para la línea
# horizontal que separa la fila "Día de la semana" del resto.
_COLOR_LINEA_UNIDAD = "#666666"
_GROSOR_MEDIO = 2

# Columnas fijas de cada fila de datos (igual que "Tipo Bloque"/"Horario" en el PDF).
_COL_TIPO_BLOQUE = 0
_COL_HORARIO = 1
_COL_DATOS_INICIO = 2
_CELDA_VACIA = CeldaGrillaOperativa(
    color_aro=BLANCO, color_centro=BLANCO, color_fuente=NEGRA, codigo=None, detalle="", id_profesional_mostrado=None,
)


def _tipo_bloque_por_hora(conn: sqlite3.Connection, horas: list[int]) -> dict[int, str]:
    filas = conn.execute("SELECT HoraInicio, HoraFin FROM BloqueRigido WHERE Activo = 1").fetchall()
    return {h: ("Rígido" if any(f["HoraInicio"] <= h < f["HoraFin"] for f in filas) else "Flexible") for h in horas}


class _CeldaGrilla(QWidget):
    """Una celda de datos: fondo = color de aro, triángulo derecho
    (1/4 de la celda, dividida con una cruz en diagonal) = color de
    centro (si distinto del aro), código encima. Widget propio (no
    QTableWidgetItem) para poder pintar la división y manejar el clic
    sin un delegate aparte."""

    def __init__(
        self, celda: CeldaGrillaOperativa, clave: tuple[int, str, int], on_click,
        bordes: frozenset[str] = frozenset(), dibujar_separador: bool = True, parent=None,
    ):
        super().__init__(parent)
        self.celda = celda
        self._clave = clave
        self._on_click = on_click
        self._bordes = bordes
        # `dibujar_separador` (pensado para `LeyendaColores`, ver ese uso):
        # la línea fina gris (abajo/derecha, ver `_dibujar_bordes_gruesos`)
        # se dibuja SIEMPRE, sin pasar por `bordes` — es el separador entre
        # celdas VECINAS de la grilla real, que una muestra suelta de la
        # leyenda no tiene. Quedaba oculta detrás del marco negro de 4
        # caras que envolvía cada muestra (Punto #9.1.2) hasta que ese
        # marco se sacó a pedido de la clienta — recién ahí se hizo visible
        # como un resto de "L" gris, bug real reportado con foto/video de
        # la app real ("recuadros alrededor de las referencias" seguía
        # después de sacar el borde del QFrame).
        self._dibujar_separador = dibujar_separador
        self.setMinimumHeight(24)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (nombre impuesto por Qt)
        self._on_click(self._clave)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        rect = self.rect()
        painter.fillRect(rect, QColor(_COLOR_HEX[self.celda.color_aro]))
        if self.celda.color_centro != self.celda.color_aro:
            # Celda dividida con una cruz en diagonal (de esquina a
            # esquina) en 4 triángulos — izquierda/arriba/abajo quedan
            # del color de aro (3/4) y el de la derecha pasa al color de
            # centro (1/4).
            centro = rect.center()
            triangulo_derecho = QPolygon([rect.topRight(), QPoint(centro.x(), centro.y()), rect.bottomRight()])
            painter.setBrush(QColor(_COLOR_HEX[self.celda.color_centro]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(triangulo_derecho)
        if self.celda.codigo:
            painter.setPen(QColor(_FUENTE_HEX.get(self.celda.color_fuente, "#000000")))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.celda.codigo)
        _dibujar_bordes_gruesos(painter, rect, self._bordes, dibujar_separador=self._dibujar_separador)
        painter.end()


def _dibujar_bordes_gruesos(
    painter: QPainter, rect, bordes: frozenset[str], dibujar_separador: bool = True,
) -> None:
    # Línea fina propia — reemplaza a la cuadrícula nativa de la tabla
    # (desactivada): con "showGrid" activo, Qt le resta 1px a la altura de
    # columnas angostas como Tipo Bloque/Horario para dejarle lugar a su
    # propia línea, y esas celdas quedan 1px más bajas que las de datos —
    # la línea gruesa de esa fila no se dibuja donde debería.
    #
    # Solo abajo y a la derecha (no las 4 caras): pedido general de la
    # clienta ("líneas internas de la grilla... se ven como unas dobles
    # líneas... como que están más encimados unos cuadritos"). Causa real:
    # cada celda pintaba su propio marco completo — el límite ENTRE dos
    # celdas vecinas quedaba pintado DOS VECES, una por cada lado (el
    # borde derecho de la celda de la izquierda Y el borde izquierdo de la
    # celda de la derecha), en dos columnas de píxeles distintas y
    # contiguas en vez de una sola línea compartida de 1px. Pintando solo
    # abajo/derecha, cada límite interno lo traza una única celda (la de
    # arriba/la de la izquierda) — el borde exterior superior/izquierdo de
    # la grilla sigue cerrado porque ahí ya cae la línea gruesa estructural
    # (día/encabezado), nunca la fina.
    #
    # `dibujar_separador=False` (pensado para `LeyendaColores`, ver
    # `_CeldaGrilla.__init__`): esta línea separa UNA celda de su VECINA de
    # al lado/abajo — una muestra suelta de la leyenda no tiene vecinas, así
    # que dibujarla ahí es un resto de borde sin sentido (bug real,
    # confirmado con foto/video de la app real: quedaba un resto en "L"
    # gris después de sacar el marco negro del `QFrame` que lo tapaba).
    if dibujar_separador:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#999999"), 1))
        esquina = rect.bottomRight()
        painter.drawLine(rect.bottomLeft(), esquina)
        painter.drawLine(rect.topRight(), esquina)

    # "right"/"bottom"/"left"/"top" (sin sufijo) = línea estructural
    # gruesa y negra, de siempre (separa días/encierra el bloque de
    # encabezado). Los "_medio" son el color/grosor intermedio nuevo
    # (separaciones de unidad, y la fila "Día de la semana" del resto).
    pen_fuerte = QPen(QColor("#000000"), _GROSOR_GRUESO)
    pen_medio = QPen(QColor(_COLOR_LINEA_UNIDAD), _GROSOR_MEDIO)
    for lado, pen in (
        ("right", pen_fuerte), ("bottom", pen_fuerte), ("left", pen_fuerte), ("top", pen_fuerte),
        ("right_medio", pen_medio), ("bottom_medio", pen_medio),
    ):
        if lado not in bordes:
            continue
        painter.setPen(pen)
        if lado.startswith("right"):
            painter.drawLine(rect.topRight(), rect.bottomRight())
        elif lado.startswith("bottom"):
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        elif lado.startswith("left"):
            painter.drawLine(rect.topLeft(), rect.bottomLeft())
        elif lado.startswith("top"):
            painter.drawLine(rect.topLeft(), rect.topRight())


class _EtiquetaGrilla(QWidget):
    """Celda de texto (encabezado azul o etiqueta de fila) pintada a mano,
    igual que _CeldaGrilla — un QLabel con "border" por CSS achica el
    widget en 1px respecto de sus vecinos pintados con QPainter y las
    líneas gruesas quedan cortadas/desalineadas en el borde; pintando
    todo con el mismo mecanismo se evita ese desfasaje."""

    def __init__(
        self, texto: str, tamano_fuente: int, negrita: bool = True,
        fondo: str | None = None, color_texto: str = "#000000",
        bordes: frozenset[str] = frozenset(), parent=None,
    ):
        super().__init__(parent)
        self._texto = texto
        self._fondo = fondo
        self._color_texto = color_texto
        self._bordes = bordes
        fuente = self.font()
        fuente.setPointSize(tamano_fuente)
        fuente.setBold(negrita)
        self.setFont(fuente)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        rect = self.rect()
        if self._fondo:
            painter.fillRect(rect, QColor(self._fondo))
        painter.setPen(QColor(self._color_texto))
        painter.drawText(rect.adjusted(1, 1, -1, -1), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._texto)
        _dibujar_bordes_gruesos(painter, rect, self._bordes)
        painter.end()


TODOS = object()  # sentinel del ítem "Todas las X" de los filtros en cascada (Localidad/Edificio/Unidad)


def _lista_multiseleccion() -> QListWidget:
    lista = QListWidget()
    lista.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    lista.setMaximumHeight(90)
    return lista


def _agregar_item_todos(lista: QListWidget, etiqueta: str) -> QListWidgetItem:
    """Ítem "Todas las X" — tildado por defecto (confirmado por la
    clienta), en vez de tildar uno por uno cada valor real de la lista."""
    item = QListWidgetItem(etiqueta)
    fuente = item.font()
    fuente.setBold(True)
    item.setFont(fuente)
    item.setData(Qt.ItemDataRole.UserRole, TODOS)
    lista.addItem(item)
    return item


def _corregir_seleccion_todos(lista: QListWidget) -> None:
    """Mutuamente excluyente con los ítems reales: si al tildar algo real
    queda el ítem "Todas las X" tildado junto con otros (ej. Ctrl+clic),
    se destilda "Todas las X" y quedan los reales — un clic simple ya lo
    resuelve solo (Qt selecciona en exclusiva al clickear sin Ctrl)."""
    seleccionados = lista.selectedItems()
    if len(seleccionados) <= 1:
        return
    item_todos = next((it for it in seleccionados if it.data(Qt.ItemDataRole.UserRole) is TODOS), None)
    if item_todos is not None:
        lista.blockSignals(True)
        item_todos.setSelected(False)
        lista.blockSignals(False)


def _seleccionar_todos(lista: QListWidget) -> None:
    """Vuelve al estado por defecto: solo tildado el ítem "Todas las X"."""
    for i in range(lista.count()):
        item = lista.item(i)
        item.setSelected(item.data(Qt.ItemDataRole.UserRole) is TODOS)


def _ids_seleccionados(lista: QListWidget) -> list[int]:
    """[] si está tildado "Todas las X" (sin filtro) — para usar como
    condición de un WHERE de un nivel intermedio de la cascada (Localidad/
    Edificio), donde "sin filtro" ya significa "no restringir"."""
    return [
        item.data(Qt.ItemDataRole.UserRole) for item in lista.selectedItems()
        if item.data(Qt.ItemDataRole.UserRole) is not TODOS
    ]


def _ids_reales(lista: QListWidget) -> list[int]:
    """Como `_ids_seleccionados`, pero para el nivel hoja del filtro (acá,
    Unidad): con "Todas las X" tildado, devuelve el conjunto real
    COMPLETO de la lista en vez de [] — al contrario que el nivel
    intermedio, acá [] tiene que seguir significando "nada tildado" (el
    caso especial de un profesional nuevo sin nada reservado todavía,
    ver `filtrar_por_unidades`)."""
    seleccionados = lista.selectedItems()
    if any(item.data(Qt.ItemDataRole.UserRole) is TODOS for item in seleccionados):
        return [
            lista.item(i).data(Qt.ItemDataRole.UserRole) for i in range(lista.count())
            if lista.item(i).data(Qt.ItemDataRole.UserRole) is not TODOS
        ]
    return [item.data(Qt.ItemDataRole.UserRole) for item in seleccionados]


class _FiltroColapsable(QWidget):
    """Envuelve una QListWidget de multiselección (Localidad/Edificio/
    Unidad/Consultorio) para que arranque colapsada — mostrando solo un
    botón-resumen de la selección vigente ("Todas las localidades", "2
    seleccionadas") — y recién se despliegue al pincharla, en vez de
    mostrar la lista entera siempre abierta (confirmado por la clienta)."""

    def __init__(self, lista: QListWidget, parent=None):
        super().__init__(parent)
        self._lista = lista
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self._boton = QPushButton()
        self._boton.setCheckable(True)
        self._boton.clicked.connect(self._alternar)
        layout.addWidget(self._boton)
        layout.addWidget(lista)
        lista.setVisible(False)
        lista.itemSelectionChanged.connect(self.actualizar_resumen)
        lista.itemSelectionChanged.connect(self._colapsar_si_una_sola_seleccion)
        self.actualizar_resumen()

    def _alternar(self) -> None:
        self._lista.setVisible(self._boton.isChecked())

    def _colapsar_si_una_sola_seleccion(self) -> None:
        """Pedido de la clienta al revisar Grilla semanal, aplicado a
        todos los filtros colapsables del sistema (Localidad/Edificio/
        Unidad en cualquier pantalla que embeba `GrillaOperativaWidget`):
        elegir un único valor (el caso más común) contrae el menú solo,
        sin tener que volver a tocar el botón-resumen — pero si queda
        más de uno tildado (selección múltiple con Ctrl+clic en curso),
        se deja desplegado para poder seguir sumando valores sin que se
        cierre en cada clic."""
        if len(self._lista.selectedItems()) == 1:
            self._boton.setChecked(False)
            self._lista.setVisible(False)

    def foco_widget(self) -> QWidget:
        """El widget que recibe el foco cuando este filtro forma parte de
        una cadena de Enter-avanza-foco: el botón-resumen, no la lista
        (que arranca oculta y quedaría siempre salteada, al no estar
        `isVisible()`)."""
        return self._boton

    def actualizar_resumen(self) -> None:
        """Público: hay que llamarlo a mano después de repoblar la lista
        con `blockSignals(True)` (como hacen los `_cargar_*` en cascada),
        porque en ese tramo `itemSelectionChanged` no dispara solo."""
        seleccionados = self._lista.selectedItems()
        if len(seleccionados) == 1:
            self._boton.setText(seleccionados[0].text())
        elif not seleccionados:
            self._boton.setText("(nada seleccionado)")
        else:
            self._boton.setText(f"{len(seleccionados)} seleccionadas")


def unidades_con_reserva_vigente(conn: sqlite3.Connection, id_profesional: int | None) -> list[int]:
    """Unidades donde el profesional ya tiene alguna reserva regular
    cargada — para que quien embeba la grilla como vista previa
    (Reservas, Vacaciones, Licencias, Ausencias) la acote a "lo que el
    profesional ya tiene reservado" sin que el operador tenga que tocar
    el filtro de Unidad a mano. Devuelve `[]` para un profesional nuevo
    sin nada reservado todavía."""
    if id_profesional is None:
        return []
    filas = conn.execute(
        "SELECT DISTINCT u.IdUnidad FROM ReservaRegular r "
        "JOIN Consultorio c ON c.IdConsultorio = r.IdConsultorio "
        "JOIN Unidad u ON u.IdUnidad = c.IdUnidad WHERE r.IdProfesional = ?",
        (id_profesional,),
    ).fetchall()
    return [f["IdUnidad"] for f in filas]


def dias_con_reserva_vigente(conn: sqlite3.Connection, id_profesional: int | None) -> list[str]:
    """Días de la semana en los que el profesional ya tiene alguna
    reserva regular cargada — mismo espíritu que `unidades_con_reserva_
    vigente`, para acotar también el filtro de Día de la semana de la
    vista previa y que no quede tan alargada."""
    if id_profesional is None:
        return []
    filas = conn.execute(
        "SELECT DISTINCT DiaSemana FROM ReservaRegular WHERE IdProfesional = ?", (id_profesional,)
    ).fetchall()
    return [f["DiaSemana"] for f in filas]


def pares_dia_unidad_con_reserva_vigente(conn: sqlite3.Connection, id_profesional: int | None) -> set[tuple[str, int]]:
    """Combinaciones (día, unidad) donde el profesional tiene efectivamente
    alguna reserva regular — más preciso que cruzar `unidades_con_reserva_
    vigente` con `dias_con_reserva_vigente` por separado: ese cruce
    muestra TODAS las unidades del profesional en TODOS sus días, aunque
    en un día puntual solo tenga reservado uno de esos lugares. Se usa
    para acotar la grilla exactamente a lo que el profesional tiene
    reservado (`GrillaOperativaWidget.filtrar_por_pares_unidad_dia`)."""
    if id_profesional is None:
        return set()
    filas = conn.execute(
        "SELECT DISTINCT r.DiaSemana, u.IdUnidad FROM ReservaRegular r "
        "JOIN Consultorio c ON c.IdConsultorio = r.IdConsultorio "
        "JOIN Unidad u ON u.IdUnidad = c.IdUnidad WHERE r.IdProfesional = ?",
        (id_profesional,),
    ).fetchall()
    return {(f["DiaSemana"], f["IdUnidad"]) for f in filas}


def pares_dia_unidad_con_reserva(conn: sqlite3.Connection, id_profesional: int | None) -> set[tuple[str, int]]:
    """Como `pares_dia_unidad_con_reserva_vigente`, pero sumando también
    las reservas aisladas confirmadas (su Fecha, no un patrón recurrente)
    — mismo criterio que `unidades_con_reserva`/`dias_con_reserva`, para
    la vista previa de Reservas aisladas."""
    if id_profesional is None:
        return set()
    pares = set(pares_dia_unidad_con_reserva_vigente(conn, id_profesional))
    filas = conn.execute(
        "SELECT DISTINCT a.Fecha, u.IdUnidad FROM ReservaAislada a "
        "JOIN Consultorio c ON c.IdConsultorio = a.IdConsultorio "
        "JOIN Unidad u ON u.IdUnidad = c.IdUnidad WHERE a.IdProfesional = ? AND a.Estado = 'Confirmada'",
        (id_profesional,),
    ).fetchall()
    for f in filas:
        pares.add((fecha_a_dia_semana(date.fromisoformat(f["Fecha"])), f["IdUnidad"]))
    return pares


def unidades_con_reserva(conn: sqlite3.Connection, id_profesional: int | None) -> list[int]:
    """Como `unidades_con_reserva_vigente`, pero considerando también las
    reservas aisladas confirmadas — para la vista previa de Reservas
    aisladas, donde el profesional puede no tener nunca una reserva
    regular (ej. categoría A)."""
    if id_profesional is None:
        return []
    filas = conn.execute(
        "SELECT DISTINCT u.IdUnidad FROM ReservaRegular r "
        "JOIN Consultorio c ON c.IdConsultorio = r.IdConsultorio "
        "JOIN Unidad u ON u.IdUnidad = c.IdUnidad WHERE r.IdProfesional = ? "
        "UNION "
        "SELECT DISTINCT u.IdUnidad FROM ReservaAislada a "
        "JOIN Consultorio c ON c.IdConsultorio = a.IdConsultorio "
        "JOIN Unidad u ON u.IdUnidad = c.IdUnidad WHERE a.IdProfesional = ? AND a.Estado = 'Confirmada'",
        (id_profesional, id_profesional),
    ).fetchall()
    return [f["IdUnidad"] for f in filas]


def dias_con_reserva(conn: sqlite3.Connection, id_profesional: int | None) -> list[str]:
    """Como `dias_con_reserva_vigente`, pero sumando el día de la semana
    de cada reserva aislada confirmada del profesional (su Fecha, no un
    patrón recurrente) — mismo uso que `unidades_con_reserva`."""
    if id_profesional is None:
        return []
    dias = set(dias_con_reserva_vigente(conn, id_profesional))
    filas = conn.execute(
        "SELECT Fecha FROM ReservaAislada WHERE IdProfesional = ? AND Estado = 'Confirmada'", (id_profesional,)
    ).fetchall()
    for f in filas:
        dias.add(fecha_a_dia_semana(date.fromisoformat(f["Fecha"])))
    return list(dias)


def _opciones_profesional_grilla(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    """Mismo formato canónico "{código} - {tratamiento} {nombre}
    {apellido}" que `reservas._texto_profesional` — duplicado acá (en
    vez de importado) porque `reservas.py` ya importa este módulo y
    crearía un import circular. Mismo orden que `reservas.
    _opciones_profesional` (jerarquía de categorías B/R/A/E/X/C, código
    natural dentro de cada una), también duplicado acá por el mismo
    motivo."""
    filas = conn.execute(
        "SELECT IdProfesional, IdCodigo, Tratamiento, Apellido, NombrePila, CategoriaProfesional FROM Profesional"
    ).fetchall()
    filas = sorted(filas, key=lambda f: clave_orden_profesional(f["CategoriaProfesional"], f["IdCodigo"]))
    opciones = []
    for p in filas:
        partes = [x for x in (p["Tratamiento"], p["NombrePila"], p["Apellido"]) if x]
        nombre = " ".join(partes) if partes else p["Apellido"]
        texto = f"{p['IdCodigo']} - {nombre}" if p["IdCodigo"] else nombre
        opciones.append((p["IdProfesional"], texto))
    return opciones


REFERENCIAS_REGULAR: list[tuple[CeldaGrillaOperativa, str]] = [
    (CeldaGrillaOperativa(BLANCO, BLANCO, NEGRA, None, "", None), "Sin novedades (el código, si lo hay, sigue vigente)."),
    (CeldaGrillaOperativa(VERDE, VERDE, NEGRA, None, "", None), "Se libera en el futuro."),
    (CeldaGrillaOperativa(ROJO, ROJO, NEGRA, None, "", None), "Reservado a futuro (todavía no vigente)."),
    (CeldaGrillaOperativa(AMARILLO, AMARILLO, NEGRA, None, "", None), "Libre de regular, con hora aislada asignada."),
    (CeldaGrillaOperativa(ROJO, AMARILLO, NEGRA, None, "", None), "Reservado a futuro + aislada confirmada este mes."),
    (CeldaGrillaOperativa(BLANCO, VERDE, NEGRA, None, "", None), "Reservado, pero libre por ausencia/vacación/licencia."),
    (CeldaGrillaOperativa(BLANCO, AMARILLO, NEGRA, None, "", None), "Igual, con aislada confirmada en ese hueco."),
    (CeldaGrillaOperativa(AZUL_OSCURO, AZUL_OSCURO, BLANCA, None, "", None), "Profesional filtrado."),
]

REFERENCIAS_AISLADA: list[tuple[CeldaGrillaOperativa, str]] = [
    (CeldaGrillaOperativa(ROJO, ROJO, NEGRA, None, "", None), "Bloqueado por una reserva regular."),
    (CeldaGrillaOperativa(VERDE, VERDE, NEGRA, None, "", None), "Libre de reserva regular."),
    (CeldaGrillaOperativa(ROJO, VERDE, NEGRA, None, "", None), "Reservado, pero libera un hueco por ausencia/vacación/licencia."),
    (CeldaGrillaOperativa(ROJO, AMARILLO, NEGRA, None, "", None), "Igual, con aislada confirmada en ese hueco."),
    (CeldaGrillaOperativa(AMARILLO, AMARILLO, NEGRA, None, "", None), "Libre + aislada asignada."),
    (CeldaGrillaOperativa(AZUL_OSCURO, AZUL_OSCURO, BLANCA, None, "", None), "Profesional filtrado."),
]


class LeyendaColores(QGroupBox):
    """Referencia de qué significa cada color/combinación — reusa
    `_CeldaGrilla` (la misma clase que pinta la grilla real) para que la
    muestra sea pixel a pixel igual a lo que se ve arriba, en vez de
    reimplementar el dibujo del triángulo acá aparte. Pública porque la
    usan tanto la pantalla "Vista rápida" (debajo de la grilla completa,
    a 2 columnas) como el propio `GrillaOperativaWidget` embebido en
    Reservas (a 1 columna, en el panel de Filtros — ver
    `mostrar_leyenda_colores`)."""

    def __init__(self, columnas: int = 2, parent=None):
        super().__init__("Referencias de colores", parent)
        self._columnas = columnas
        self._tamano_muestra = (40, 24)
        self._ancho_etiqueta: int | None = None
        self._tamano_fuente: int | None = None
        self._alinear_izquierda = False
        self._layout = QGridLayout(self)
        self.actualizar("regular")

    def fijar_columnas(self, columnas: int) -> None:
        """Cambia la cantidad de columnas de referencias (2 por defecto,
        o lo que haya dejado `hacer_compacta`) — pensado para Reservas
        aisladas, que en su rediseño a 4 columnas la pasa a 1 sola (una
        referencia por fila) en vez de pisar `self._columnas` desde
        afuera. No vuelve a llamar `actualizar` sola, mismo criterio que
        el resto de estos `fijar_*`."""
        self._columnas = columnas

    def quitar_marco(self, margen_superior: int | None = None) -> None:
        """Saca el marco nativo de `QGroupBox` (borde + área reservada
        del título) — pedido explícito de la clienta al revisar Reservas
        aisladas ("sacale el recuadro que recubre las referencias de
        colores"): el título "Referencias de colores" se queda (sigue
        funcionando como encabezado suelto de la columna), solo se saca
        la caja que lo envuelve. `QGroupBox` no tiene esta regla en
        `estilos.py` (solo `#panelFiltrosGrilla::title`, ver ese
        archivo) — se pisa acá, por instancia, para no afectar al resto
        de los usos de esta leyenda (Vista rápida, Oferta de
        consultorios), que se quedan con la caja de siempre. Sin margen
        propio del layout tampoco: la caja le sumaba un padding interno
        que ya no hace falta compensar sin el marco."""
        self.setStyleSheet("QGroupBox { border: none; }")
        # Sin tocar el margen de ARRIBA (lo sigue calculando Qt para
        # dejarle lugar al título, que se queda — sacarlo de acá daba un
        # bug real: la primera referencia quedaba dibujada encima del
        # título, tapándole el arranque del texto). Los otros tres lados
        # sí se achican: ya no hace falta compensar el padding que traía
        # el marco que se sacó. `margen_superior` (opcional) pisa ese
        # mínimo nativo con un valor más grande — pedido explícito de la
        # clienta sobre Reservas aisladas ("queda apelmazada con la
        # primera referencia... bajá un poco la posición de las
        # referencias con respecto a la etiqueta"): el mínimo nativo
        # alcanza para no recortar el título, pero queda demasiado
        # pegado a la primera fila. Nunca hay que pasarle algo MENOR al
        # mínimo nativo (sí recortaría el título) — queda a cargo de
        # quien lo use.
        margen_titulo = margen_superior if margen_superior is not None else self._layout.contentsMargins().top()
        self._layout.setContentsMargins(0, margen_titulo, 0, 0)

    def alinear_contenido_izquierda(self, espaciado_horizontal: int = 4) -> None:
        """Pedido explícito de la clienta ("las referencias pueden estar
        alineadas a la izquierda y el texto puede arrancar pegado a la
        referencia"): cada muestra y su etiqueta quedan ancladas arriba a
        la izquierda de su celda (en vez de ocupar/centrarse en todo el
        espacio de sobra que le puede tocar a esa columna) y el espacio
        entre la muestra y el texto se achica del default de Qt (6px) a
        `espaciado_horizontal`. No vuelve a llamar `actualizar` sola,
        mismo criterio que el resto de estos `fijar_*`/`alinear_*`."""
        self._alinear_izquierda = True
        self._layout.setHorizontalSpacing(espaciado_horizontal)

    def hacer_compacta(self) -> None:
        """Pedido de la clienta al revisar Reservas: dos columnas de
        referencias en vez de una, con la muestra de color y la letra más
        chicas — para que entren dos por fila dentro del panel angosto de
        Filtros embebido ahí, sin tener que agrandarlo demasiado. Solo la
        usa quien la pida explícitamente (ver `GrillaOperativaWidget.
        mostrar_leyenda_colores(compacta=True)`); "Vista rápida"/Oferta de
        consultorios, con más ancho disponible, se quedan con el tamaño
        normal."""
        self._columnas = 2
        self._tamano_muestra = (28, 16)
        self.setStyleSheet("QLabel { font-size: 10px; }")

    def fijar_tamano_muestra(self, ancho: int, alto: int) -> None:
        """Agranda (o achica) el tamaño de cada muestra de color —
        pensado para Reservas aisladas, que reparte en los "cuadraditos"
        el alto de sobra que gana el panel de Filtros al alinearse contra
        una grilla más alta (en vez de dejarlo como espacio en blanco
        vacío al final, que es lo que haría el `addStretch()` de
        `layout_filtros` por su cuenta). No vuelve a llamar `actualizar`
        — quien la use tiene que refrescar la leyenda después (ver
        `GrillaOperativaWidget.agrandar_muestras_leyenda`)."""
        self._tamano_muestra = (ancho, alto)

    def fijar_ancho_etiqueta(self, ancho: int) -> None:
        """Fija el ancho con el que se calcula el alto de cada etiqueta de
        referencia (ver `actualizar`) — pensado para Oferta de
        consultorios (a una sola columna, `columnas=1`, donde varias
        descripciones no entran en una sola línea). Sin esto, cada fila
        de la grilla se dimensiona con `QLabel.sizeHint()`, que devuelve
        el alto de una sola línea SIN WRAPEAR (Qt no conoce todavía el
        ancho final de la columna en ese momento) — con un texto más
        largo que ese ancho, la fila queda más baja de lo que el texto
        wrapeado necesita, y como `QLabel` alinea verticalmente al centro
        por default, el texto de más queda recortado arriba y abajo en
        vez de solo abajo (bug real, detectado al revisar Oferta de
        consultorios). Se calcula el alto real a mano con `QFontMetrics.
        boundingRect(..., TextWordWrap)` para ESTE ancho puntual, sin
        depender de que Qt vuelva a propagar el `sizeHint` después del
        wrap (que en la plataforma offscreen no siempre pasa, ver
        `propagateSizeHints()` en otras partes de esta grilla). No vuelve
        a llamar `actualizar` sola — quien la use tiene que refrescar la
        leyenda después, mismo criterio que `fijar_tamano_muestra`."""
        self._ancho_etiqueta = ancho

    def fijar_tamano_fuente(self, puntos: int) -> None:
        """Fija el tamaño (en píxeles) de la letra de cada descripción —
        pensado para Oferta de consultorios, que agranda la letra un poco
        más en modo Aislada (6 referencias) que en Regular (8) para
        repartir el mismo alto total entre menos filas. A diferencia de
        `hacer_compacta` (que achica la letra con un `setStyleSheet` de
        toda la vida, sin que nada dependa después de medirla), acá el
        tamaño se aplica con `QLabel.setFont` en `actualizar` — un
        `setStyleSheet` con `font-size` cambia lo que se PINTA pero no lo
        que devuelve `QLabel.font()`, así que el `QFontMetrics` de
        `fijar_ancho_etiqueta` seguía midiendo con la letra vieja (más
        chica) mientras Qt ya dibujaba con la nueva (más grande) —
        recorte real, detectado al ajustar la leyenda de Aislada.
        `setFont` cambia las dos cosas a la vez. No vuelve a llamar
        `actualizar` sola, mismo criterio que el resto de estos
        `fijar_*`."""
        self._tamano_fuente = puntos

    def actualizar(self, modo: str) -> None:
        # `deleteLater` sola no alcanza: la destrucción real queda diferida
        # al próximo paso del loop de eventos, así que el widget viejo
        # seguía visible (superpuesto con el nuevo) hasta ese momento —
        # bug real, visible al cambiar de "Reservas regulares" a
        # "Reservas aisladas" en caliente. `hide()` lo saca de pantalla ya.
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

        referencias = REFERENCIAS_REGULAR if modo == "regular" else REFERENCIAS_AISLADA
        for i, (celda, texto) in enumerate(referencias):
            fila, columna = divmod(i, self._columnas)
            muestra = _CeldaGrilla(celda, (0, "Lunes", 0), lambda *_: None, dibujar_separador=False)
            muestra.setFixedSize(*self._tamano_muestra)
            # Punto #9.1.2 (SistemaDF v0.11.2026.10): "que los cuadritos de
            # las referencias de colores sean recuadrados con una línea
            # finita negra... para que se vean delimitados" — a diferencia
            # de una celda real de la grilla (que solo pinta abajo/derecha,
            # ver `_dibujar_bordes_gruesos`), acá conviene un marco CERRADO
            # en las 4 caras. Se probó primero con `WA_StyledBackground`
            # directo sobre `_CeldaGrilla` (el QSS de `estilos.py` le
            # dibujaría el borde encima, acotado por objectName) — se
            # descartó: combinar ese atributo con el `paintEvent` propio de
            # `_CeldaGrilla` (que no llama a `super().paintEvent()`)
            # terminó en un segfault real, reproducido corriendo la suite
            # completa (confirmado con/sin el cambio, no es un falso
            # positivo). Un `QFrame` envolvente SÍ soporta un borde de QSS
            # de forma nativa (mismo mecanismo que cualquier otro borde de
            # este sistema, ej. `QFrame#tarjetaAlerta`), sin tocar el
            # paintEvent compartido por el resto de los usos de esta celda
            # en la grilla real.
            #
            # Bug real reportado con foto/video de la app real, aclarado
            # después por la clienta: lo que se veía no era UN borde de
            # más, era el MISMO borde (el de este `QFrame`) dibujado
            # alrededor de un área más grande que la muestra de color —
            # sin `setFixedSize` acá, `marco_muestra` quedaba estirado por
            # el grid layout a TODO el ancho/alto de su celda (columnas
            # con `alineacion=0`, "sin alinear a la izquierda", estiran el
            # widget para ocupar toda la celda), una "celda invisible" más
            # grande que la muestra de color de adentro — el borde quedaba
            # alrededor de esa celda estirada, no pegado al contorno real
            # de la muestra. `setFixedSize` (mismo tamaño que `muestra`,
            # sin margen) hace que el `QFrame` nunca pueda ser más grande
            # que la muestra que envuelve, así el borde queda pegado
            # justo a su contorno, sea cual sea el ancho real de la
            # columna del grid.
            marco_muestra = QFrame()
            marco_muestra.setObjectName("muestraLeyenda")
            marco_muestra.setFixedSize(*self._tamano_muestra)
            layout_marco = QHBoxLayout(marco_muestra)
            layout_marco.setContentsMargins(0, 0, 0, 0)
            layout_marco.addWidget(muestra)
            alineacion = (
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                if self._alinear_izquierda else Qt.AlignmentFlag(0)
            )
            self._layout.addWidget(marco_muestra, fila, columna * 2, alineacion)
            etiqueta = QLabel(texto)
            etiqueta.setWordWrap(True)
            if self._tamano_fuente is not None:
                # `setFont` (no un `setStyleSheet` de CSS) para que
                # `QLabel.font()` — y por lo tanto el `QFontMetrics` de
                # abajo — reflejen el tamaño real, ver `fijar_tamano_
                # fuente`.
                fuente = etiqueta.font()
                fuente.setPixelSize(self._tamano_fuente)
                etiqueta.setFont(fuente)
            if self._ancho_etiqueta is not None:
                metrica = QFontMetrics(etiqueta.font())
                rect = metrica.boundingRect(QRect(0, 0, self._ancho_etiqueta, 0), Qt.TextFlag.TextWordWrap, texto)
                etiqueta.setMinimumHeight(rect.height() + 4)
            self._layout.addWidget(etiqueta, fila, columna * 2 + 1, alineacion)


class GrillaOperativaWidget(QWidget):
    def __init__(
        self, conn: sqlite3.Connection, on_actualizar: Callable[[list[int]], None] | None = None, parent=None,
    ):
        super().__init__(parent)
        self.conn = conn
        self._on_actualizar = on_actualizar
        self._resultado: dict[tuple[int, str, int], CeldaGrillaOperativa] = {}
        self._pares_dia_unidad: set[tuple[str, int]] | None = None
        self._resaltar_ausencias = False
        self._filtro_exclusivo_profesional = False
        self._alto_maximo_grilla: int | None = None
        # Alto (px) de fila de encabezado/dato de la grilla — ver
        # `fijar_alto_filas` para el único uso de hoy (Reservas aisladas).
        self._alto_fila_encabezado = 26
        self._alto_fila_dato = 24
        self._reservar_alto_scroll_horizontal = False
        self._filas_columnas_fijas = False
        self._filas_encabezado_actual = 0
        self._tabla_esquina: QTableWidget | None = None
        self._tabla_fila_fija: QTableWidget | None = None
        self._tabla_columna_fija: QTableWidget | None = None
        self._armar_ui()
        self._cargar_localidades()
        self.actualizar()

    # ------------------------------------------------------------- armado

    def _armar_ui(self) -> None:
        layout_principal = QHBoxLayout(self)
        # Sin margen propio (pedido de la clienta al revisar Reservas: el
        # título "Filtros" quedaba más abajo que "Profesional" en la
        # columna de al lado) — este widget ya vive embebido dentro de
        # otro contenedor con su propio margen, así que sumar el de acá
        # encima solo corría el panel de Filtros hacia abajo sin ninguna
        # necesidad. Cambio general, sin riesgo: solo achica un margen
        # vacío, no toca contenido — aplica a todos los usos de esta
        # grilla (Reservas, Oferta, Novedades, Grilla semanal).
        layout_principal.setContentsMargins(0, 0, 0, 0)

        panel_filtros = QGroupBox("Filtros")
        panel_filtros.setObjectName("panelFiltrosGrilla")
        panel_filtros.setMaximumWidth(260)
        self._panel_filtros = panel_filtros
        layout_filtros = QVBoxLayout(panel_filtros)

        self._etiqueta_localidad = QLabel("Localidad")
        layout_filtros.addWidget(self._etiqueta_localidad)
        self.lista_localidad = _lista_multiseleccion()
        self.lista_localidad.itemSelectionChanged.connect(self._cargar_edificios)
        self._filtro_localidad = _FiltroColapsable(self.lista_localidad)
        layout_filtros.addWidget(self._filtro_localidad)

        self._etiqueta_edificio = QLabel("Edificio")
        layout_filtros.addWidget(self._etiqueta_edificio)
        self.lista_edificio = _lista_multiseleccion()
        self.lista_edificio.itemSelectionChanged.connect(self._cargar_unidades)
        self._filtro_edificio = _FiltroColapsable(self.lista_edificio)
        layout_filtros.addWidget(self._filtro_edificio)

        self._etiqueta_unidad = QLabel("Unidad")
        layout_filtros.addWidget(self._etiqueta_unidad)
        self.lista_unidad = _lista_multiseleccion()
        self.lista_unidad.itemSelectionChanged.connect(self._unidad_seleccion_cambio)
        self._filtro_unidad = _FiltroColapsable(self.lista_unidad)
        layout_filtros.addWidget(self._filtro_unidad)

        self._etiqueta_dia = QLabel("Día de la semana")
        layout_filtros.addWidget(self._etiqueta_dia)
        self._checks_dia: dict[str, QCheckBox] = {}
        contenedor_dias = QWidget()
        layout_dias = QVBoxLayout(contenedor_dias)
        layout_dias.setContentsMargins(0, 0, 0, 0)
        for dia in dias_grilla(self.conn):
            check = QCheckBox(dia)
            check.setChecked(True)
            check.stateChanged.connect(self.actualizar)
            self._checks_dia[dia] = check
            layout_dias.addWidget(check)
        self._contenedor_dias = contenedor_dias
        layout_filtros.addWidget(contenedor_dias)

        layout_filtros.addWidget(QLabel("Profesional"))
        self.campo_profesional = QComboBox()
        self.campo_profesional.addItem("Sin selección", None)
        for id_, etiqueta in _opciones_profesional_grilla(self.conn):
            self.campo_profesional.addItem(etiqueta, id_)
        habilitar_busqueda_profesional(self.campo_profesional)
        self.campo_profesional.currentIndexChanged.connect(self.actualizar)
        layout_filtros.addWidget(self.campo_profesional)

        # Oculta por defecto: la pantalla "Vista rápida" ya trae su propia
        # leyenda (debajo de la grilla completa) y no la necesita acá —
        # la muestra quien la pida (Reservas) llamando a
        # `mostrar_leyenda_colores()`.
        self._leyenda_colores = LeyendaColores(columnas=1)
        self._leyenda_colores.hide()
        layout_filtros.addWidget(self._leyenda_colores)

        layout_filtros.addStretch()
        layout_principal.addWidget(panel_filtros)

        panel_grilla = QWidget()
        layout_grilla = QVBoxLayout(panel_grilla)
        self._layout_grilla = layout_grilla
        self._panel_grilla = panel_grilla

        fila_controles = QHBoxLayout()
        self._fila_controles = fila_controles
        fila_controles.addWidget(QLabel("Período:"))
        self.combo_periodo = QComboBox()
        periodo_base = periodo_actual(self.conn)
        indice_default = 0
        # Pedido explícito de la clienta: si el operador está "parado"
        # (avance de mes) en un período que la fecha real todavía no
        # alcanzó, se puede seguir viendo la grilla del mes anterior (el
        # que la fecha real sí vive hoy) — mismo chequeo que usa Avance
        # de mes para saber si está "adelantado" (`puede_avanzarse_mes`
        # devuelve False en ese caso). Apenas la fecha real alcanza el
        # período operativo, esta opción deja de ofrecerse sola — no es
        # un estado que haya que apagar a mano. El default sigue siendo
        # siempre el período donde está parado, nunca el anterior.
        if not puede_avanzarse_mes(self.conn):
            periodo_anterior = sumar_meses(periodo_base, -1)
            self.combo_periodo.addItem(periodo_anterior, periodo_anterior)
            indice_default = 1
        for i in range(13):
            periodo = sumar_meses(periodo_base, i)
            self.combo_periodo.addItem(periodo, periodo)
        self.combo_periodo.setCurrentIndex(indice_default)
        self.combo_periodo.currentIndexChanged.connect(self._periodo_cambiado)
        # Pedido explícito de la clienta (reportado en Reservas aisladas,
        # pero el combo es compartido — Reservas/Oferta/Novedades/Grilla
        # semanal): el ancho NATURAL ("2026-10" + flecha, ~72px) le deja
        # muy poco margen de sobra al texto (~50px de ancho real) — con
        # los 13 períodos no entrando todos en la altura visible de la
        # pantalla real de la clienta, el desplegable saca un scrollbar
        # vertical que le come ese margen y corta el texto. Ancho mínimo
        # más generoso para que sobre lugar de verdad, scrollbar incluido.
        self.combo_periodo.setMinimumWidth(100)
        fila_controles.addWidget(self.combo_periodo)

        self._etiqueta_visualizacion = QLabel("Visualización:")
        fila_controles.addWidget(self._etiqueta_visualizacion)
        self.combo_modo = QComboBox()
        self.combo_modo.addItem("Reservas regulares", "regular")
        self.combo_modo.addItem("Reservas aisladas", "aislada")
        self.combo_modo.currentIndexChanged.connect(self.actualizar)
        self.combo_modo.currentIndexChanged.connect(self._actualizar_leyenda_colores)
        fila_controles.addWidget(self.combo_modo)
        fila_controles.addStretch()
        layout_grilla.addLayout(fila_controles)
        # Todo lo que en esta columna NO es la tabla en sí (la fila
        # Período/Visualización + el espaciado antes de la grilla + los
        # márgenes de `layout_grilla`, arriba y abajo) — `limitar_alto_
        # grilla` lo descuenta del tope que le pasan (pensado para esa
        # columna entera, no para la tabla sola) para que la grilla en sí
        # quede alineada con la columna de al lado. Sin los márgenes acá,
        # el tope que se le termina poniendo a `self` (el widget entero)
        # queda MÁS CHICO que lo que su propio layout necesita de mínimo
        # (margen + fila + tabla + margen), y el contenido desborda el
        # tope en vez de quedar alineado.
        margenes_grilla = layout_grilla.contentsMargins()
        self._alto_fila_controles = (
            margenes_grilla.top() + margenes_grilla.bottom()
            + fila_controles.sizeHint().height() + layout_grilla.spacing()
        )

        self.tabla = QTableWidget()
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.horizontalHeader().setVisible(False)
        self.tabla.verticalHeader().setVisible(False)
        # La cuadrícula fina la dibuja cada celda por su cuenta (ver
        # _dibujar_bordes_gruesos) — la nativa de Qt le resta 1px de alto
        # a columnas angostas y desalinea las líneas gruesas.
        self.tabla.setShowGrid(False)
        self.tabla.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.tabla.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # Pedido general de la clienta ("los focos no pasan nunca de los
        # filtros a las tablas"): esta grilla es de referencia visual, no
        # un control de carga — Tab nunca debería poder aterrizar en ella
        # desde los filtros de al lado (solo un click la selecciona).
        excluir_tabla_del_tab(self.tabla)
        layout_grilla.addWidget(self.tabla, stretch=1)

        self.etiqueta_detalle = QLabel("Detalle:")
        layout_grilla.addWidget(self.etiqueta_detalle)
        self.texto_detalle = QTextEdit()
        self.texto_detalle.setReadOnly(True)
        self.texto_detalle.setMaximumHeight(90)
        layout_grilla.addWidget(self.texto_detalle)
        # Sin esto, cualquier alto de sobra que la grilla no pudiera
        # absorber (por ejemplo, con `limitar_alto_grilla` puesto un tope)
        # se lo repartía Qt entre el resto de los items de este layout sin
        # stretch propio (la fila Período/Visualización, empujando la
        # grilla hacia abajo) en vez de quedar como espacio muerto acá al
        # final, que es invisible y no descoloca nada — no cambia el
        # comportamiento por defecto del resto de los usos de esta grilla
        # (`self.tabla` ya se lleva cualquier sobra primero, por su propio
        # `stretch=1`, antes de que le toque algo a este spacer).
        layout_grilla.addStretch()

        layout_principal.addWidget(panel_grilla, stretch=1)

    def _periodo_cambiado(self) -> None:
        self.actualizar()

    # ------------------------------------------------------------ filtros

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
            for loc in localidades:
                if loc is None:
                    marcas.append("IdLocalidad IS NULL")
                else:
                    marcas.append("IdLocalidad = ?")
                    parametros.append(loc)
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
        sql = "SELECT u.IdUnidad, u.Departamento, e.Nombre AS NombreEdificio FROM Unidad u JOIN Edificio e ON e.IdEdificio = u.IdEdificio"
        parametros: list = []
        if ids_edificio:
            placeholders = ", ".join("?" for _ in ids_edificio)
            sql += f" WHERE u.IdEdificio IN ({placeholders})"
            parametros = ids_edificio
        filas = self.conn.execute(sql, parametros).fetchall()
        # Orden por edificio (alfabético) y, dentro de cada uno, por piso
        # (PB, después EP, después ascendente numérico) — clave_orden_unidad
        # no se puede expresar en el ORDER BY de SQL.
        filas = sorted(filas, key=lambda f: (f["NombreEdificio"], clave_orden_unidad(f["Departamento"])))
        for fila in filas:
            item = QListWidgetItem(f"{fila['NombreEdificio']} - {fila['Departamento']}")
            item.setData(Qt.ItemDataRole.UserRole, fila["IdUnidad"])
            self.lista_unidad.addItem(item)
        _seleccionar_todos(self.lista_unidad)
        self.lista_unidad.blockSignals(False)
        self._filtro_unidad.actualizar_resumen()
        self.actualizar()

    def _dias_seleccionados(self) -> list[str]:
        return [dia for dia, check in self._checks_dia.items() if check.isChecked()]

    def reiniciar_filtros(self) -> None:
        """Vuelve Localidad/Edificio/Unidad/Día/Profesional al estado
        "recién abierta la pantalla" — todos seleccionados en cascada
        (`_cargar_localidades` ya arma esa cascada completa para la
        carga inicial, así que alcanza con reusarla), los días todos
        tildados, "Sin selección" en Profesional. No toca Período ni
        Visualización (viven afuera del cuadro "Filtros", no son parte
        de este reset)."""
        self._cargar_localidades()
        for check in self._checks_dia.values():
            check.setChecked(True)
        self.campo_profesional.setCurrentIndex(0)

    def _id_profesional_filtro(self) -> int | None:
        return self.campo_profesional.currentData()

    def ids_unidad_seleccionadas(self) -> list[int]:
        """Unidades actualmente tildadas en el filtro — la misma lista que
        recibe `on_actualizar` en cada refresco, para que otras secciones
        de la pantalla (valores, estadísticas) se mantengan sincronizadas
        con la selección de la grilla sin necesidad de leerla de vuelta
        (el callback puede dispararse durante `__init__`, antes de que el
        que lo llama termine de guardar la referencia al widget)."""
        return _ids_reales(self.lista_unidad)

    def filtrar_por_unidad(self, id_unidad: int | None) -> None:
        """Acota la selección de unidades a una sola — o la vuelve a
        mostrar todas con `None`. Pensado para cuando otro formulario (ej.
        el alta de una reserva) embebe la grilla como vista previa y
        quiere mostrarla acotada al consultorio que se está por reservar,
        sin que el usuario tenga que tocar el filtro de Unidad a mano."""
        self.filtrar_por_unidades([id_unidad] if id_unidad is not None else None)

    def filtrar_por_unidades(self, ids_unidad: list[int] | None) -> None:
        """Como `filtrar_por_unidad`, pero para un conjunto — para cuando
        el formulario no reserva un consultorio puntual (ej. Vacaciones/
        Licencias/Ausencias) sino que afecta a todas las unidades donde
        el profesional ya tiene algo reservado.

        `None` (sin lista) vuelve a mostrar todas las unidades — filtro
        libre. Una lista se toma tal cual, incluida la vacía: eso deja la
        grilla sin ninguna unidad tildada (grilla vacía), a propósito
        para el caso de un profesional nuevo sin nada reservado todavía.
        Quien la llame decide cuál de las dos quiere pasando `None` o
        `[]` según corresponda."""
        self.lista_unidad.blockSignals(True)
        self.lista_unidad.clearSelection()
        if ids_unidad is None:
            _seleccionar_todos(self.lista_unidad)
        else:
            objetivo = set(ids_unidad)
            for i in range(self.lista_unidad.count()):
                item = self.lista_unidad.item(i)
                if item.data(Qt.ItemDataRole.UserRole) in objetivo:
                    item.setSelected(True)
        self.lista_unidad.blockSignals(False)
        self._filtro_unidad.actualizar_resumen()
        self.actualizar()

    def filtrar_por_dias(self, dias: list[str] | None) -> None:
        """Como `filtrar_por_unidades`, pero para el filtro de Día de la
        semana: `None` tilda todos los días (sin filtro); una lista —
        incluida la vacía — tilda exactamente esos, dejando la grilla sin
        ningún día marcado si viene vacía."""
        objetivo = set(self._checks_dia) if dias is None else set(dias)
        for dia, check in self._checks_dia.items():
            check.blockSignals(True)
            check.setChecked(dia in objetivo)
            check.blockSignals(False)
        self.actualizar()

    def filtrar_por_pares_unidad_dia(self, pares: set[tuple[str, int]] | None) -> None:
        """Restringe las columnas mostradas a los (día, unidad) donde el
        profesional tiene efectivamente algo reservado — más preciso que
        cruzar el filtro de Unidad con el de Día (que muestra TODAS las
        unidades elegidas en TODOS los días elegidos, aunque el
        profesional no tenga nada en esa combinación puntual: ej. no
        mostrar el edificio del miércoles también el lunes si ese lunes
        no tiene nada ahí). `None` saca la restricción — vuelve al cruce
        completo. Los consultorios de cada unidad se siguen mostrando
        todos, aunque tenga reservado solo uno."""
        self._pares_dia_unidad = set(pares) if pares is not None else None
        self.actualizar()

    def activar_resalte_ausencias(self, activar: bool = True) -> None:
        """Enciende el resalte en verde con letra negra de los horarios
        propios del profesional filtrado (celda azul oscuro) donde además
        tiene una ausencia registrada — solo lo usa la pantalla de
        Ausencias, el resto de las que embeben esta grilla queda con el
        comportamiento de siempre."""
        self._resaltar_ausencias = activar
        self.actualizar()

    def fijar_modo(self, modo: str) -> None:
        """Deja la grilla siempre en `modo` ("regular"/"aislada") y
        bloquea el combo de "Visualización" — para los usos "vista
        previa" embebidos donde el modo tiene que coincidir siempre con
        el contexto (Reservas: cada solapa fuerza el suyo) y no tiene
        sentido dejar que el usuario lo cambie a mano."""
        self.combo_modo.setCurrentIndex(self.combo_modo.findData(modo))
        self.combo_modo.setEnabled(False)

    def quitar_etiqueta_visualizacion(self) -> None:
        """Saca la etiqueta "Visualización:" de la fila de controles,
        dejando solo el combo — pensado para Oferta de consultorios, que
        ya deja ese combo deshabilitado (`fijar_modo`, siempre a cargo
        de "Tipo de búsqueda") y necesitaba ganar el ancho que ocupaba la
        etiqueta para no forzar scroll horizontal en columnas angostas.
        Opt-in, no afecta al resto de los usos de esta grilla compartida
        (Reservas, Novedades, Grilla semanal), donde el combo sigue
        activo y la etiqueta sigue teniendo sentido."""
        self._etiqueta_visualizacion.setVisible(False)
        self._etiqueta_visualizacion.setMaximumWidth(0)

    def reservar_alto_scroll_horizontal(self) -> None:
        """Suma al alto mínimo de la grilla el espacio que ocupa la barra
        de scroll horizontal (`QStyle.PM_ScrollBarExtent`) — sin esto, esa
        barra aparece "comiéndose" el alto del viewport de `self.tabla`
        justo cuando hace falta (columnas más angostas que el contenido),
        tapando la última fila con su línea inferior. Pensado para Oferta
        de consultorios, la única pantalla donde esta grilla queda lo
        bastante angosta como para necesitar scroll horizontal de forma
        habitual. Opt-in — no afecta al resto de los usos de esta grilla
        compartida (Reservas, Novedades, Grilla semanal), que no la
        llaman. Si la grilla ya tiene filas armadas (el modo "regular" es
        el default de `combo_modo` — `fijar_modo("regular")` no dispara
        `currentIndexChanged` porque el índice no cambia, así que esta
        pantalla nunca vuelve a reconstruir la grilla de Regular después
        de armar la UI, a diferencia de Aislada, que sí cambia el combo),
        lo aplica de una llamando a `_actualizar_grilla()` — mismo
        criterio que `limitar_alto_grilla`."""
        self._reservar_alto_scroll_horizontal = True
        if self.tabla.rowCount():
            self._actualizar_grilla()

    def activar_filas_y_columnas_fijas(self) -> None:
        """Deja siempre visibles las dos columnas de la izquierda (Tipo de
        bloque/Horario) y las filas de encabezado de arriba (Día de la
        semana/Localidad/Edificio/Unidad/Consultorio) al escrolear —
        "inmovilizar paneles", al estilo Excel: solo se escrolea, en las
        dos direcciones, el bloque de datos (abajo a la derecha). Pedido
        explícito de la clienta sobre Oferta de consultorios, la única
        pantalla donde esta grilla necesita scroll horizontal de forma
        habitual. Opt-in — no afecta al resto de los usos de esta grilla
        compartida (Reservas, Novedades, Grilla semanal).

        Mecánica: se arman tres tablas más chicas, superpuestas ENCIMA de
        `self.tabla` (`_tabla_esquina`, la intersección fija de arriba a
        la izquierda; `_tabla_fila_fija`, el resto de las filas de
        encabezado; `_tabla_columna_fija`, el resto de las columnas
        fijas), posicionadas con `setGeometry` sobre la esquina superior
        izquierda de su viewport. `_construir_tabla` las llena con el
        MISMO contenido que `self.tabla` (`_poner_texto_encabezado`/
        `_poner_texto_dato_fila` duplican cada celda hacia la tabla fija
        que corresponda, ver esos métodos) — `self.tabla` en sí NO se
        toca (sigue con todas sus filas/columnas visibles, escroleando
        como siempre en las dos direcciones); las tres tablas de encima
        simplemente tapan, con el contenido correcto, la porción que
        tiene que quedar fija. Los scrollbars de `self.tabla` se
        reenvían tal cual (mismo valor, sin ningún descuento) a los de
        `_tabla_fila_fija`/`_tabla_columna_fija`: como NINGUNA columna/
        fila de `self.tabla` se oculta, a un scroll horizontal `v`
        cualquiera, lo que se ve arrancando en el borde de la zona fija
        (columna de datos 0, en el sistema de coordenadas de `self.tabla`)
        es exactamente lo mismo que muestra `_tabla_fila_fija` arrancando
        en SU columna 0 al mismo valor `v` — se probó primero ocultando
        las filas/columnas fijas de `self.tabla` (para que su scroll
        arrancara ya en los datos) y resultó ser un error real: Qt
        reacomoda el contenido VISIBLE para no dejar hueco donde antes
        había una fila/columna oculta, así que las filas de datos
        terminaban corridas hacia arriba, tapadas por `_tabla_fila_fija`
        en vez de mostrarse debajo de ella."""
        if self._filas_columnas_fijas:
            return
        self._filas_columnas_fijas = True
        self._armar_tablas_fijas()
        if self.tabla.rowCount():
            self._actualizar_grilla()

    def _armar_tablas_fijas(self) -> None:
        for nombre in ("_tabla_esquina", "_tabla_fila_fija", "_tabla_columna_fija"):
            tabla_fija = QTableWidget(self.tabla)
            tabla_fija.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            tabla_fija.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
            tabla_fija.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            tabla_fija.horizontalHeader().setVisible(False)
            tabla_fija.verticalHeader().setVisible(False)
            tabla_fija.setShowGrid(False)
            tabla_fija.setFrameShape(QTableWidget.Shape.NoFrame)
            tabla_fija.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            tabla_fija.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            setattr(self, nombre, tabla_fija)
        # Scroll por píxel (no por ítem) en las cuatro tablas — para que
        # reenviar el VALOR del scrollbar de `self.tabla` tal cual a la
        # tabla fija correspondiente alcance, sin tener que traducir entre
        # dos unidades de medida distintas.
        for tabla in (self.tabla, self._tabla_fila_fija, self._tabla_columna_fija):
            tabla.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            tabla.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tabla.horizontalScrollBar().valueChanged.connect(self._tabla_fila_fija.horizontalScrollBar().setValue)
        self.tabla.verticalScrollBar().valueChanged.connect(self._tabla_columna_fija.verticalScrollBar().setValue)
        self.tabla.viewport().installEventFilter(self)
        self._actualizar_geometria_tablas_fijas()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if (
            self._filas_columnas_fijas and watched is self.tabla.viewport()
            and event.type() == QEvent.Type.Resize
        ):
            self._actualizar_geometria_tablas_fijas()
        return super().eventFilter(watched, event)

    def _actualizar_geometria_tablas_fijas(self) -> None:
        if not self._filas_columnas_fijas:
            return
        viewport = self.tabla.viewport()
        origen = viewport.pos()
        # Mide sobre `_tabla_esquina` (mismas medidas que `self.tabla` para
        # estas dos columnas/estas filas) en vez de sobre `self.tabla`
        # directo — más allá de que hoy da lo mismo, mantiene esta cuenta
        # independiente de si el día de mañana `self.tabla` llega a ocultar
        # alguna fila/columna por otro motivo (Qt devuelve 0 de ancho/alto
        # para una fila/columna oculta, sin importar lo que se le haya
        # puesto con `setColumnWidth`/`setRowHeight`).
        ancho_fijo = self._tabla_esquina.columnWidth(_COL_TIPO_BLOQUE) + self._tabla_esquina.columnWidth(_COL_HORARIO)
        alto_fijo = sum(self._tabla_esquina.rowHeight(f) for f in range(self._filas_encabezado_actual))
        self._tabla_esquina.setGeometry(origen.x(), origen.y(), ancho_fijo, alto_fijo)
        self._tabla_fila_fija.setGeometry(
            origen.x() + ancho_fijo, origen.y(), max(viewport.width() - ancho_fijo, 0), alto_fijo,
        )
        self._tabla_columna_fija.setGeometry(
            origen.x(), origen.y() + alto_fijo, ancho_fijo, max(viewport.height() - alto_fijo, 0),
        )
        for tabla_fija in (self._tabla_esquina, self._tabla_fila_fija, self._tabla_columna_fija):
            tabla_fija.raise_()

    def fijar_titulo_filtros(self, titulo: str) -> None:
        """Cambia el título del panel de Filtros — pensado para usos
        embebidos donde tiene más sentido otro nombre (ej. Oferta de
        consultorios: "Grilla semanal", porque ahí funciona como
        referencia visual completa de la semana, no solo como filtros)."""
        self._panel_filtros.setTitle(titulo)

    def quitar_marco_panel_filtros(self, margen_superior: int | None = None) -> None:
        """Saca el marco nativo de `QGroupBox` del panel de Filtros
        embebido (mismo mecanismo que `LeyendaColores.quitar_marco`,
        ver esa clase) — pensado para Reservas regulares, que ya vacía
        el título con `fijar_titulo_filtros("")` pero se queda con el
        borde nativo y el alto que reserva para un título (aunque esté
        vacío). Opt-in: Oferta de consultorios/Novedades/Grilla semanal,
        que SÍ usan el título de este panel, no lo llaman y se quedan
        con el marco de siempre."""
        self._panel_filtros.setStyleSheet("QGroupBox { border: none; }")
        margenes = self._panel_filtros.layout().contentsMargins()
        margen_arriba = margen_superior if margen_superior is not None else margenes.top()
        self._panel_filtros.layout().setContentsMargins(
            margenes.left(), margen_arriba, margenes.right(), margenes.bottom(),
        )

    def agrandar_panel_filtros(self, ancho: int) -> None:
        """Sube el ancho máximo del panel de Filtros (260px por defecto)
        — pensado para Reservas, que angosta su propia columna del
        formulario de al lado (`_ANCHO_COMBO_PROFESIONAL`) y usa ese
        ancho liberado acá, para que la leyenda de colores compacta (ver
        `mostrar_leyenda_colores(compacta=True)`) entre cómoda a dos
        columnas."""
        self._panel_filtros.setMaximumWidth(ancho)

    def fijar_ancho_panel_filtros(self, ancho: int) -> None:
        """Como `agrandar_panel_filtros`, pero con `setFixedWidth` (mínimo
        Y máximo) en vez de solo un tope — pensado para Grilla semanal,
        que necesita el ancho REAL del panel (no solo un tope que puede
        quedar sin usar, ver `agrandar_panel_filtros`) para calcular bien
        el alto de "Referencias de colores" a una sola columna
        (`fijar_ancho_etiqueta_leyenda`, que mide el wrap de cada
        descripción contra un ancho de referencia — si el ancho real
        termina siendo más angosto que ese, el texto wrapeado necesita
        más líneas de las reservadas y queda recortado abajo). Opt-in:
        el resto de los usos de esta grilla compartida (Reservas, Oferta
        de consultorios, Novedades) siguen con `agrandar_panel_filtros`,
        sin cambios."""
        self._panel_filtros.setFixedWidth(ancho)

    def fijar_alto_filas(self, alto_encabezado: int, alto_dato: int) -> None:
        """Achica (o agranda) el alto de fila de encabezado/dato de la
        grilla (26px/24px por defecto) — pensado para Reservas aisladas,
        que en su rediseño de 4 columnas le dedica una columna propia solo
        a la grilla (ver `_PanelReservasAisladas`) y necesita que entren
        las 14 horas (8 a 22hs, configuración de hoy) sin scroll vertical.
        Hay que llamarlo ANTES de la primera construcción real de la
        grilla (mismo criterio que `limitar_alto_grilla`) para que
        aplique desde la primera vez. Opt-in: el resto de los usos de
        esta grilla compartida (Oferta, Novedades, Grilla semanal,
        Reservas regulares) no lo llaman y se quedan con el alto de
        siempre."""
        self._alto_fila_encabezado = alto_encabezado
        self._alto_fila_dato = alto_dato

    def extraer_panel_filtros(self) -> QGroupBox:
        """Saca el panel de Filtros (Localidad/Edificio/Unidad/Día/
        Profesional, con "Referencias de colores" adentro si no se sacó
        aparte con `extraer_leyenda_colores`) de este widget para que el
        llamador lo reubique en otro lado — pensado para Reservas
        aisladas, que en su rediseño de 4 columnas arma una columna
        propia solo con estos filtros (mismo criterio que
        `extraer_detalle`: devuelve el mismo objeto, no una copia). El
        resto de los usos de esta grilla compartida (Oferta, Novedades,
        Grilla semanal, Reservas regulares) no lo llaman y el panel sigue
        embebido al lado de la grilla, como siempre."""
        self.layout().removeWidget(self._panel_filtros)
        return self._panel_filtros

    def extraer_leyenda_colores(self) -> "LeyendaColores":
        """Saca "Referencias de colores" del panel de Filtros (hay que
        llamarlo DESPUÉS de `mostrar_leyenda_colores`) para que el
        llamador la reubique en otro lado — pensado para Reservas
        aisladas, que en su rediseño de 4 columnas la separa en su propia
        columna, por encima de "Detalle" (mismo criterio que
        `extraer_detalle`: devuelve el mismo objeto, no una copia)."""
        self._panel_filtros.layout().removeWidget(self._leyenda_colores)
        return self._leyenda_colores

    def agrupar_dias_en_pares(self) -> None:
        """El filtro "Día de la semana" pasa de una lista vertical (un
        check por línea) a una grilla de 2 columnas fijas — mismo
        criterio ya usado en el campo "Días" del alta de Reservas
        regulares. Pedido puntual de la clienta al revisar Reservas, para
        ganar alto vertical en el panel de Filtros angosto embebido ahí;
        el resto de los usos de esta grilla (Oferta, Novedades, Grilla
        semanal) se quedan con la lista de siempre. Se arma reemplazando
        el contenedor de los checks ya construidos en `_armar_ui` (no
        re-crea los `QCheckBox`, solo los reubica) con `layout.
        replaceWidget`, que no necesita saber en qué posición del layout
        estaba el widget viejo."""
        contenedor_nuevo = QWidget()
        grid = QGridLayout(contenedor_nuevo)
        grid.setContentsMargins(0, 0, 0, 0)
        for i, dia in enumerate(self._checks_dia):
            grid.addWidget(self._checks_dia[dia], i // 2, i % 2)
        self._panel_filtros.layout().replaceWidget(self._contenedor_dias, contenedor_nuevo)
        self._contenedor_dias.deleteLater()
        self._contenedor_dias = contenedor_nuevo

    def renombrar_etiquetas_filtro(self) -> None:
        """Pedido de la clienta al revisar Reservas: sin el título
        "Filtros" del panel (se saca aparte, con `fijar_titulo_filtros(
        "")`), cada filtro individual pasa a nombrarse "Filtro de
        localidad"/"Filtro de edificio"/"Filtro de unidad"/"Filtro de día
        de la semana" — más explícito para no perder el contexto que daba
        el título de arriba. "Profesional" queda igual, no lo pidió."""
        self._etiqueta_localidad.setText("Filtro de localidad")
        self._etiqueta_edificio.setText("Filtro de edificio")
        self._etiqueta_unidad.setText("Filtro de unidad")
        self._etiqueta_dia.setText("Filtro de día de la semana")

    def widgets_filtro_para_foco(self) -> list[QWidget]:
        """Pedido de la clienta al revisar Reservas ("el Tab se salta el
        filtro de Día de la semana entre Unidad y Profesional"): el panel
        de Filtros de esta grilla nunca tuvo una cadena explícita de
        `instalar_enter_avanza_foco` (a diferencia de la columna del
        formulario de al lado, que sí la tiene) — dependía del orden
        nativo de Tab de Qt, que `agrupar_dias_en_pares()` termina
        rompiendo: reparenta los checks de día a un contenedor nuevo
        DESPUÉS de construido el resto del panel, y Qt los reinserta al
        final de la cadena nativa en vez de mantenerlos en su lugar
        (confirmado: sin este método, Tab desde "Filtro de unidad" caía
        directo en "Profesional", salteando los días).

        Devuelve, en el mismo orden visual de arriba a abajo (y de
        izquierda a derecha dentro de la grilla de días, que respeta el
        mismo orden de inserción que `dias_grilla`), los widgets que
        reciben foco de verdad: el botón-resumen de cada filtro
        colapsable (`_FiltroColapsable.foco_widget()`, no la lista
        interna — arranca oculta), cada check de día y el combo de
        Profesional. Opt-in: quien no lo llame sigue con el orden nativo
        de siempre (Oferta de consultorios ya arma su propia cadena
        propia por otro lado, con el mismo criterio de `foco_widget()`)."""
        return [
            self._filtro_localidad.foco_widget(),
            self._filtro_edificio.foco_widget(),
            self._filtro_unidad.foco_widget(),
            *(self._checks_dia[dia] for dia in self._checks_dia),
            self.campo_profesional,
        ]

    def mostrar_leyenda_colores(self, compacta: bool = False) -> None:
        """Revela la leyenda de referencias de colores en el panel de
        Filtros, debajo del combo de Profesional — pensado para los usos
        "vista previa" embebidos (Reservas, Oferta de consultorios) donde
        conviene tenerla a mano ahí mismo; "Vista rápida" no la llama
        porque ya trae la suya propia, debajo de la grilla completa.
        `compacta=True` (Reservas, panel de Filtros angosto) la pasa a
        dos columnas con muestra y letra más chicas — ver `LeyendaColores.
        hacer_compacta`; Oferta de consultorios, con más ancho
        disponible, se queda con el tamaño normal."""
        if compacta:
            self._leyenda_colores.hacer_compacta()
        self._actualizar_leyenda_colores()
        self._leyenda_colores.show()

    def _actualizar_leyenda_colores(self) -> None:
        self._leyenda_colores.actualizar(self.combo_modo.currentData() or "regular")

    def tamano_muestra_leyenda(self) -> tuple[int, int]:
        """(ancho, alto) actual de cada muestra de color de "Referencias
        de colores" — para que quien la use pueda calcular cuánto
        agrandarlas a partir del tamaño de hoy, sin acceder a
        `_leyenda_colores` desde afuera."""
        return self._leyenda_colores._tamano_muestra

    def agregar_widgets_debajo_de_leyenda(self, *widgets: QWidget) -> None:
        """Agrega widgets al panel de Filtros, debajo de "Referencias de
        colores" — pensado para Oferta de consultorios, que mueve ahí sus
        tres botones de acción (Generar PDF/Generar texto WhatsApp/Nueva
        búsqueda), antes al pie del formulario. Se insertan justo antes
        del `addStretch()` final de `layout_filtros` (así ese stretch
        sigue absorbiendo el resto del alto disponible, después de los
        widgets nuevos) — opt-in, no afecta al resto de los usos de esta
        grilla compartida."""
        layout = self._panel_filtros.layout()
        indice = layout.count() - 1  # justo antes del addStretch() final
        for widget in widgets:
            layout.insertWidget(indice, widget)
            indice += 1

    def fijar_ancho_etiqueta_leyenda(self, ancho: int) -> None:
        """Fija el ancho de referencia para calcular el alto de las
        etiquetas de "Referencias de colores" y refresca la leyenda con
        ese valor — ver `LeyendaColores.fijar_ancho_etiqueta` para el
        detalle del bug que resuelve. Pensado para Oferta de
        consultorios, que usa la leyenda a una sola columna con
        descripciones largas."""
        self._leyenda_colores.fijar_ancho_etiqueta(ancho)
        self._actualizar_leyenda_colores()

    def fijar_tamano_fuente_leyenda(self, puntos: int) -> None:
        """Fija el tamaño de letra de "Referencias de colores" (en
        píxeles, vía `QLabel.setFont` — no un `setStyleSheet` de CSS, ver
        `LeyendaColores.fijar_tamano_fuente` para el motivo) y refresca
        la leyenda con ese valor. Pensado para Oferta de consultorios,
        que agranda la letra un poco más en modo Aislada que en Regular
        para que la leyenda llegue al pie de la columna en los dos
        casos."""
        self._leyenda_colores.fijar_tamano_fuente(puntos)
        self._actualizar_leyenda_colores()

    def agrandar_muestras_leyenda(self, ancho: int, alto: int) -> None:
        """Agranda las muestras de color de "Referencias de colores" a
        `(ancho, alto)` y refresca la leyenda para que tome el tamaño
        nuevo — pensado para Reservas aisladas: cuando la grilla se
        muestra completa (sin recortar, ver `limitar_alto_grilla`) queda
        más alta que el panel de Filtros de al lado, y la clienta pidió
        repartir esa diferencia entre los cuadraditos de la leyenda (no
        dejarla como hueco en blanco) para que el panel de Filtros
        termine a la misma altura que el borde inferior de la grilla."""
        self._leyenda_colores.fijar_tamano_muestra(ancho, alto)
        self._actualizar_leyenda_colores()

    def quitar_marco_leyenda_colores(self, margen_superior: int | None = None) -> None:
        """Saca el marco nativo de `QGroupBox` de "Referencias de
        colores" (ver `LeyendaColores.quitar_marco`) sin que el llamador
        tenga que tocar `_leyenda_colores` directo — pensado para
        Reservas regulares, mismo pedido explícito de la clienta ya
        aplicado antes en Reservas aisladas ("sacale el recuadro que
        recubre las referencias de colores")."""
        self._leyenda_colores.quitar_marco(margen_superior)

    def fijar_margen_superior_grilla(self, margen: int) -> None:
        """Fija el margen de arriba de esta columna (Período/
        Visualización + la grilla, `self._layout_grilla`) — pensado para
        Reservas regulares: esta columna vive al lado del panel de
        Filtros dentro del mismo `self` (`layout_principal`, sin margen
        propio), así que el margen por defecto de Qt (9px) la deja
        arrancando más abajo que "Filtro de localidad" (ver `quitar_
        marco_panel_filtros`, que sí lo pisa) en vez de a la misma
        altura. No toca el resto de los márgenes (izquierda/derecha/
        abajo)."""
        margenes = self._layout_grilla.contentsMargins()
        self._layout_grilla.setContentsMargins(margenes.left(), margen, margenes.right(), margenes.bottom())

    def dar_stretch_a_detalle(self) -> None:
        """La grilla (`self.tabla`) tiene `stretch=1` por defecto: si esta
        columna queda con más alto asignado del que necesita (por ejemplo,
        forzada por un panel_form vecino más alto, dentro de un
        `QSplitter`), esa cede de sobra hoy la absorbe la grilla, quedando
        con relleno en blanco debajo de la última hora — la grilla ya
        tiene su propio alto mínimo (`setMinimumHeight`, calculado fila por
        fila) para no recortarse, no le hace falta además estirarse de
        más. Pensado para Reservas regulares (pedido explícito de la
        clienta, "que quede parejo" con el formulario de al lado): pasa
        ese sobrante al cuadro "Detalle" en su lugar, que crece en vez de
        la grilla y así termina a la misma altura que la columna de al
        lado — sin afectar al resto de los usos de esta grilla compartida
        (Oferta, Novedades, Grilla semanal, Reservas aisladas), que se
        quedan con el reparto de siempre."""
        self._layout_grilla.setStretchFactor(self.tabla, 0)
        self._layout_grilla.setStretchFactor(self.texto_detalle, 1)
        self.texto_detalle.setMaximumHeight(16_777_215)  # sin límite (máximo de Qt)

    def agregar_espacio_antes_de_detalle(self, espacio: int) -> None:
        """Suma `espacio` px de separación entre la grilla (`self.tabla`)
        y lo que sigue (la etiqueta "Detalle:", o directo el cuadro
        `texto_detalle` si la etiqueta ya se ocultó, ver `ocultar_
        etiqueta_detalle`) — pensado para Reservas regulares (pedido
        explícito de la clienta: "bajá un poco la etiqueta 'Detalle'
        ... para que no se superponga con la grilla").

        Widget REAL (`self._espacio_antes_detalle`, un `QWidget` vacío
        con `setFixedHeight`), no un `insertSpacing` — mismo criterio
        que el resto de los anchos/altos de esta sección (ver el
        historial de `_ajustar_alto_detalle` en reservas.py sobre por
        qué un `QSpacerItem` no es confiable bajo un layout acotado por
        `setMaximumHeight`, a diferencia de un widget real). Queda
        guardado como atributo para que `fijar_espacio_y_alto_cuadro_
        detalle` pueda agrandarlo después (Reservas regulares, para
        bajar el techo del cuadro sin mover su pie). Se SUMA al
        espaciado parejo por defecto de `layout_grilla` (el de la hoja
        de estilos nativa de Qt — no un número fijo propio del sistema,
        puede resolver distinto en la PC real de Windows que en este
        sandbox, igual que las diferencias de fuente ya documentadas en
        "Metodología de trabajo") — `espacio` tiene que ser lo bastante
        generoso como para que el gap real nunca dependa de cuánto
        aporte ese default ambiguo por su cuenta."""
        self._espacio_antes_detalle = QWidget()
        self._espacio_antes_detalle.setFixedHeight(espacio)
        indice = self._layout_grilla.indexOf(self.etiqueta_detalle)
        self._layout_grilla.insertWidget(indice, self._espacio_antes_detalle)

    def agregar_widget_fila_controles(self, widget: QWidget) -> None:
        """Suma `widget` al final de la fila "Período/Visualización"
        (`fila_controles`), antes del `addStretch()` final — queda a la
        derecha del combo "Visualización". Pensado para Reservas
        regulares: "El check de ver historial completo ponelo a la
        derecha del cuadro de visualización arriba de la grilla, para
        que la tabla suba bien arriba pegada a los botones y a la
        referencia de colores como estaba antes de la incorporación de
        este check" — el check vivía en su propia fila encima de la
        tabla de abajo (`_PanelReservasRegulares`), empujándola; movido
        acá no agrega ninguna fila nueva al layout de esa tabla."""
        self._fila_controles.insertWidget(self._fila_controles.count() - 1, widget)

    def ocultar_etiqueta_detalle(self) -> None:
        """Saca la etiqueta "Detalle:" de `layout_grilla` por completo
        (no solo `.hide()`, que dejaría su lugar reservado en el
        layout) — pedido explícito de la clienta, Reservas regulares:
        "una vez reducido el cuadro, para no tener más problemas,
        eliminá la etiqueta que dice 'Detalle', que quede solo el
        cuadro". `self.texto_detalle` (el cuadro) sigue siendo el mismo
        objeto, en el mismo lugar del layout — solo cambia qué hay
        arriba de él (el espacio de `agregar_espacio_antes_de_detalle`
        pasa a tocar directo contra `self.tabla`, sin la etiqueta en
        medio). No afecta a Reservas aisladas, que no llama a este
        método (saca la etiqueta con `extraer_detalle()` para
        reubicarla en otro lado, un caso distinto)."""
        self._layout_grilla.removeWidget(self.etiqueta_detalle)
        self.etiqueta_detalle.hide()

    def fijar_espacio_y_alto_cuadro_detalle(self, espacio: int, alto_cuadro: int) -> None:
        """Fija juntos el alto del espacio antes de "Detalle" (`self.
        _espacio_antes_detalle`, ver `agregar_espacio_antes_de_
        detalle`) y el del cuadro `texto_detalle` — pensado para
        Reservas regulares: "respetá sí o sí la posición en pantalla de
        donde termina [el cuadro]... con esa referencia, reducí a la
        mitad la altura del cuadro para que baje la posición en
        pantalla de donde comienza". Los dos altos se fijan juntos
        porque los calcula quien llama (`_ajustar_alto_detalle`,
        reservas.py) a partir del mismo sobrante total repartido en dos
        — fijar uno sin el otro dejaría el reparto a medio hacer."""
        self._espacio_antes_detalle.setFixedHeight(espacio)
        self.texto_detalle.setFixedHeight(alto_cuadro)

    def achicar_detalle(self, alto: int) -> None:
        """Baja el alto máximo del cuadro "Detalle" (90px por defecto, con
        un alto natural bastante más chico que eso todavía) — pensado para
        Reservas aisladas: acá es esta columna (grilla + Detalle), no la
        del formulario, la que termina fijando cuánto hay que scrollear
        (el formulario es más corto, sin el campo "Días" ni "Vigencia" de
        Reservas regulares), así que hay que achicarla a ELLA para
        recuperar alto y poder mostrar más filas en la tabla de abajo sin
        perder de vista "Detalle"/"% Descuento" — pedido explícito de la
        clienta al ver que sobraba lugar debajo de los dos."""
        self.texto_detalle.setMaximumHeight(alto)

    def extraer_detalle(self) -> tuple[QLabel, QTextEdit]:
        """Saca la etiqueta "Detalle:" y el cuadro de texto de la columna
        de la grilla (donde quedan angostos, con solo la mitad del ancho
        de esta grilla disponible) y los devuelve para que quien la use
        los reubique en otro lado con más ancho — pensado para Reservas
        aisladas, que los pasa a ocupar todo el ancho de esta grilla
        (Filtros + grid juntos) debajo de todo, en vez de la columna
        angosta de la grilla nomás ("no entra" en Reservas regulares, que
        se queda con el criterio de siempre — ver `dar_stretch_a_
        detalle`). Devuelve los mismos objetos (no copias): `self.
        texto_detalle` sigue siendo válido y sigue recibiendo el
        contenido en `_actualizar_detalle`, solo cambia de padre al
        agregarlo a otro layout."""
        self._layout_grilla.removeWidget(self.etiqueta_detalle)
        self._layout_grilla.removeWidget(self.texto_detalle)
        return self.etiqueta_detalle, self.texto_detalle

    def alto_natural_filtros(self) -> int:
        """Alto natural (`sizeHint`) del panel de Filtros — pensado para
        que quien la use pueda alinear la grilla a esa misma altura
        (`limitar_alto_grilla`) sin tener que medirla por su cuenta ni
        acceder a `self._panel_filtros` desde afuera."""
        return self._panel_filtros.sizeHint().height()

    def alto_natural_grilla(self) -> int:
        """Alto natural (`sizeHint`) de esta misma columna (Período/
        Visualización + la grilla) ANTES de aplicarle ningún tope —
        pensado para pasarle un "tope igual a lo que ya mide hoy" a
        `limitar_alto_grilla` (dejarla scrolleable a futuro sin cambiar
        nada visible ahora), sin tener que acceder a `self._panel_grilla`
        desde afuera. Hay que llamarlo con la grilla ya construida (después
        de `fijar_modo`/`actualizar`), igual que `alto_natural_filtros`."""
        return self._panel_grilla.sizeHint().height()

    def limitar_alto_grilla(self, alto: int) -> None:
        """Pone un tope de alto FIJO a esta columna (Período/Visualización
        + la grilla, `self.tabla`), en vez de dejarla crecer siempre a su
        alto natural (la suma exacta de las filas de la grilla — ver
        `_construir_tabla`) — pensado para Reservas, que quiere que esta
        columna termine alineada con el resto del panel de Filtros de al
        lado (la última referencia de colores, por ejemplo) en vez de
        imponer su propio alto al resto de la columna. `alto` es el alto
        de TODA la columna (como la mide `alto_natural_filtros()` del
        panel de al lado, para que sean directamente comparables) — acá
        adentro se le descuenta la fila Período/Visualización, que no
        existe del otro lado, antes de aplicárselo a la tabla en sí. A
        partir de acá la grilla scrollea sola si su contenido no entra en
        ese alto — a propósito, por si el día de mañana hace falta
        mostrar más horarios sin agrandar el panel. Hay que llamarlo
        ANTES de la primera construcción real de la grilla (`actualizar()`
        /cambio de filtros) para que aplique desde la primera vez; si la
        grilla ya tiene filas armadas, también lo aplica de una sobre el
        alto ya calculado.

        Además de topear `self.tabla`, topea el ALTO DE TODO ESTE WIDGET
        (`self`) en `alto` — sin esto, quien lo use dentro de un
        `QSplitter` (Reservas) lo sigue estirando a la altura de lo que
        haya del otro lado (el formulario), y el hueco que deja adentro
        (entre el pie de la tabla ya achicada y el borde de este widget)
        termina siendo un espacio muerto que empuja hacia abajo a
        cualquier cosa que se agregue DESPUÉS de esta grilla en el mismo
        panel (ej. "Detalle" en Reservas aisladas, que la clienta pidió
        pegado justo debajo, sin hueco)."""
        alto_tabla = alto - self._alto_fila_controles
        self._alto_maximo_grilla = alto_tabla
        if self.tabla.rowCount():
            self.tabla.setMaximumHeight(alto_tabla)
            self.tabla.setMinimumHeight(min(self.tabla.minimumHeight(), alto_tabla))
        self.setMaximumHeight(alto)
        # Con filas/columnas fijas activas, achicar `self.tabla` acá (sin
        # pasar por `_construir_tabla`) puede cambiar el alto real de su
        # viewport antes de que el evento de resize llegue a disparar el
        # `eventFilter` — recalcular de una evita que las tablas fijas
        # queden con la geometría vieja (más alta) por un instante.
        self._actualizar_geometria_tablas_fijas()

    def activar_filtro_exclusivo_profesional(self, activar: bool = True) -> None:
        """Con un profesional elegido en el filtro, no alcanza con
        pintarlo de azul entre lo demás — hay que mostrar ÚNICAMENTE sus
        propias celdas, dejando en blanco cualquier otra (aunque el
        consultorio esté ocupado por otro profesional a otra hora). Pensado
        para los usos "vista previa" embebidos (Reservas, Vacaciones,
        Licencias, Ausencias): la pantalla de Grilla operativa standalone
        no activa esto, ahí sí importa ver quién más ocupa cada lugar."""
        self._filtro_exclusivo_profesional = activar
        self.actualizar()

    def filtrar_por_profesional(self, id_profesional: int | None) -> None:
        """Fija el filtro de profesional (el que pinta de azul su celda
        actual) a uno puntual, o lo limpia con `None` — mismo uso que
        `filtrar_por_unidad`."""
        indice = self.campo_profesional.findData(id_profesional)
        self.campo_profesional.blockSignals(True)
        self.campo_profesional.setCurrentIndex(indice if indice >= 0 else 0)
        self.campo_profesional.blockSignals(False)
        self.actualizar()

    # ------------------------------------------------------------- grilla

    def _unidad_seleccion_cambio(self) -> None:
        _corregir_seleccion_todos(self.lista_unidad)
        self._filtro_unidad.actualizar_resumen()
        self.actualizar()

    def actualizar(self) -> None:
        self._actualizar_grilla()
        if self._on_actualizar:
            self._on_actualizar(self.ids_unidad_seleccionadas())

    def _actualizar_grilla(self) -> None:
        ids_unidad = _ids_reales(self.lista_unidad)
        dias = self._dias_seleccionados()
        periodo = self.combo_periodo.currentData()
        modo = self.combo_modo.currentData() or "regular"

        if not ids_unidad or not dias or not periodo:
            self.tabla.setRowCount(0)
            self.tabla.setColumnCount(0)
            self.tabla.setMinimumHeight(0)
            self._limpiar_tablas_fijas()
            self._resultado = {}
            return

        columnas = self._columnas(ids_unidad, dias)
        if not columnas:
            self.tabla.setRowCount(0)
            self.tabla.setColumnCount(0)
            self.tabla.setMinimumHeight(0)
            self._limpiar_tablas_fijas()
            self._resultado = {}
            return

        cfg = self.conn.execute(
            "SELECT HoraInicioGrilla, HoraFinGrilla FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()
        hora_ini = int(cfg["HoraInicioGrilla"]) if cfg else 8
        hora_fin = int(cfg["HoraFinGrilla"]) if cfg else 22
        horas = list(range(hora_ini, hora_fin))

        ids_consultorio = sorted({c["id_consultorio"] for c in columnas})
        id_profesional_filtro = self._id_profesional_filtro()
        ausente_en = None
        if self._resaltar_ausencias and id_profesional_filtro is not None:
            anio, mes = parsear_periodo(periodo)
            desde = primer_dia_mes(anio, mes).isoformat()
            hasta = ultimo_dia_mes(anio, mes).isoformat()
            ausente_en = claves_con_ausencia(
                self.conn, id_profesional_filtro, ids_consultorio, dias, hora_ini, hora_fin, desde, hasta,
            )
        self._resultado = calcular_grilla_operativa(
            self.conn, ids_consultorio, dias, hora_ini, hora_fin, periodo,
            modo=modo, id_profesional_filtro=id_profesional_filtro, ausente_en=ausente_en,
        )
        if self._filtro_exclusivo_profesional and id_profesional_filtro is not None:
            self._resultado = {
                clave: celda if celda.id_profesional_mostrado == id_profesional_filtro else _CELDA_VACIA
                for clave, celda in self._resultado.items()
            }
        self._construir_tabla(columnas, horas)

    def _columnas(self, ids_unidad: list[int], dias: list[str]) -> list[dict]:
        placeholders = ", ".join("?" for _ in ids_unidad)
        filas = self.conn.execute(
            f"""
            SELECT c.IdConsultorio, c.NumeroConsultorio, u.IdUnidad, u.Departamento,
                   e.IdEdificio, e.Nombre AS NombreEdificio, loc.Localidad AS DomicilioLocalidad
            FROM Consultorio c JOIN Unidad u ON u.IdUnidad = c.IdUnidad JOIN Edificio e ON e.IdEdificio = u.IdEdificio
            LEFT JOIN Localidad loc ON loc.IdLocalidad = e.IdLocalidad
            WHERE u.IdUnidad IN ({placeholders})
            """,
            ids_unidad,
        ).fetchall()
        base = [
            {
                "id_consultorio": f["IdConsultorio"], "numero_consultorio": f["NumeroConsultorio"],
                "id_unidad": f["IdUnidad"], "departamento": f["Departamento"],
                "id_edificio": f["IdEdificio"], "nombre_edificio": f["NombreEdificio"],
                "localidad": f["DomicilioLocalidad"] or "(Sin localidad)",
            }
            for f in filas
        ]
        # Localidad/Edificio alfabético (ya lo hacía SQL); Unidad por piso
        # (PB, EP, ascendente numérico — clave_orden_unidad, no expresable
        # en SQL) y Consultorio numérico ascendente.
        base.sort(key=lambda c: (c["localidad"], c["nombre_edificio"], clave_orden_unidad(c["departamento"]), c["numero_consultorio"]))
        columnas = []
        for dia in dias:
            for base_col in base:
                if self._pares_dia_unidad is not None and (dia, base_col["id_unidad"]) not in self._pares_dia_unidad:
                    continue
                columnas.append({**base_col, "dia": dia})
        return columnas

    def _limpiar_tablas_fijas(self) -> None:
        if not self._filas_columnas_fijas:
            return
        for tabla_fija in (self._tabla_esquina, self._tabla_fila_fija, self._tabla_columna_fija):
            tabla_fija.setRowCount(0)
            tabla_fija.setColumnCount(0)
        self._filas_encabezado_actual = 0

    def _construir_tabla(self, columnas: list[dict], horas: list[int]) -> None:
        n_localidades = len({c["localidad"] for c in columnas})
        n_edificios = len({c["id_edificio"] for c in columnas})
        mostrar_localidad = n_localidades > 1
        mostrar_edificio = n_edificios > 1

        filas_encabezado = 3 + int(mostrar_localidad) + int(mostrar_edificio)  # Día [+Localidad][+Edificio] + Unidad + Consultorio
        n_filas = filas_encabezado + len(horas)
        n_columnas = _COL_DATOS_INICIO + len(columnas)
        # `_poner_texto_dato_fila` la necesita para calcular en qué fila de
        # `_tabla_columna_fija` cae cada fila de datos (ver "Filas y
        # columnas fijas" más abajo) — se fija ANTES de armar ninguna
        # celda, no solo al final, para que ya esté disponible desde la
        # primera llamada.
        self._filas_encabezado_actual = filas_encabezado

        # setRowCount(0)/setColumnCount(0) primero: QTableWidget.clear() no
        # garantiza liberar los cellWidget de la grilla anterior, y sin esto
        # quedan widgets huérfanos superpuestos al reconstruir con otros
        # filtros.
        self.tabla.setRowCount(0)
        self.tabla.setColumnCount(0)
        self.tabla.setRowCount(n_filas)
        self.tabla.setColumnCount(n_columnas)

        ancho_columna = self._ancho_columna(columnas, horas)
        self.tabla.setColumnWidth(_COL_TIPO_BLOQUE, 45)
        self.tabla.setColumnWidth(_COL_HORARIO, 50)
        for col in range(_COL_DATOS_INICIO, n_columnas):
            self.tabla.setColumnWidth(col, ancho_columna)
        for fila in range(filas_encabezado):
            self.tabla.setRowHeight(fila, self._alto_fila_encabezado)
        for fila in range(filas_encabezado, n_filas):
            self.tabla.setRowHeight(fila, self._alto_fila_dato)

        if self._filas_columnas_fijas:
            # Mismas dimensiones/anchos/altos que `self.tabla`, repartidos
            # entre las tres tablas fijas: `_tabla_esquina` (encabezado ×
            # columnas fijas), `_tabla_fila_fija` (encabezado × columnas de
            # datos) y `_tabla_columna_fija` (filas de datos × columnas
            # fijas) — el contenido en sí lo llenan `_poner_texto_
            # encabezado`/`_poner_texto_dato_fila` más abajo, duplicando
            # cada celda hacia la tabla fija que corresponda.
            self._tabla_esquina.setRowCount(0)
            self._tabla_esquina.setColumnCount(0)
            self._tabla_esquina.setRowCount(filas_encabezado)
            self._tabla_esquina.setColumnCount(_COL_DATOS_INICIO)
            self._tabla_fila_fija.setRowCount(0)
            self._tabla_fila_fija.setColumnCount(0)
            self._tabla_fila_fija.setRowCount(filas_encabezado)
            self._tabla_fila_fija.setColumnCount(len(columnas))
            self._tabla_columna_fija.setRowCount(0)
            self._tabla_columna_fija.setColumnCount(0)
            self._tabla_columna_fija.setRowCount(len(horas))
            self._tabla_columna_fija.setColumnCount(_COL_DATOS_INICIO)

            self._tabla_esquina.setColumnWidth(_COL_TIPO_BLOQUE, 45)
            self._tabla_esquina.setColumnWidth(_COL_HORARIO, 50)
            self._tabla_columna_fija.setColumnWidth(_COL_TIPO_BLOQUE, 45)
            self._tabla_columna_fija.setColumnWidth(_COL_HORARIO, 50)
            for col in range(len(columnas)):
                self._tabla_fila_fija.setColumnWidth(col, ancho_columna)
            for fila in range(filas_encabezado):
                self._tabla_esquina.setRowHeight(fila, self._alto_fila_encabezado)
                self._tabla_fila_fija.setRowHeight(fila, self._alto_fila_encabezado)
            for i in range(len(horas)):
                self._tabla_columna_fija.setRowHeight(i, self._alto_fila_dato)

        limites_dia = self._limites_dia(columnas)
        limites_unidad = self._limites_unidad(columnas)
        es_primera_fila_encabezado = 0  # la fila "Día de la semana" siempre es la fila 0
        es_ultima_fila_encabezado = filas_encabezado - 1  # la fila "Consultorio"

        fila_actual = 0
        self._agregar_encabezado_agrupado(
            fila_actual, columnas, lambda c: c["dia"], "Día de la semana", limites_dia, limites_unidad,
            es_primera_fila_encabezado, es_ultima_fila_encabezado, mayusculas=True,
        )
        fila_actual += 1
        if mostrar_localidad:
            self._agregar_encabezado_agrupado(
                fila_actual, columnas, lambda c: (c["dia"], c["localidad"]), "Localidad", limites_dia, limites_unidad,
                es_primera_fila_encabezado, es_ultima_fila_encabezado,
            )
            fila_actual += 1
        if mostrar_edificio:
            self._agregar_encabezado_agrupado(
                fila_actual, columnas, lambda c: (c["dia"], c["localidad"], c["nombre_edificio"]), "Edificio",
                limites_dia, limites_unidad, es_primera_fila_encabezado, es_ultima_fila_encabezado,
            )
            fila_actual += 1
        self._agregar_encabezado_agrupado(
            fila_actual, columnas, lambda c: (c["dia"], c["localidad"], c["nombre_edificio"], c["id_unidad"]),
            "Unidad", limites_dia, limites_unidad, es_primera_fila_encabezado, es_ultima_fila_encabezado,
            texto=lambda c: c["departamento"],
        )
        fila_actual += 1
        self._agregar_encabezado_consultorio(fila_actual, columnas, limites_dia, limites_unidad, es_ultima_fila_encabezado)
        fila_actual += 1

        tipo_por_hora = _tipo_bloque_por_hora(self.conn, horas)
        limites_bloque = {
            i for i, h in enumerate(horas)
            if i == len(horas) - 1 or tipo_por_hora[h] != tipo_por_hora[horas[i + 1]]
        }
        self._agregar_columna_tipo_bloque(filas_encabezado, horas, tipo_por_hora)

        for i, hora in enumerate(horas):
            fila = filas_encabezado + i
            borde_inferior = i in limites_bloque
            bordes_horario: set[str] = {"right"}
            if borde_inferior:
                bordes_horario.add("bottom")
            self._poner_texto_dato_fila(fila, _COL_HORARIO, f"{hora}:00", bordes=frozenset(bordes_horario))
            for j, columna in enumerate(columnas):
                col = _COL_DATOS_INICIO + j
                clave = (columna["id_consultorio"], columna["dia"], hora)
                celda = self._resultado.get(clave)
                if celda is None:
                    continue
                bordes_dato: set[str] = set()
                if j in limites_dia:
                    bordes_dato.add("right")
                elif j in limites_unidad:
                    bordes_dato.add("right_medio")
                if borde_inferior:
                    bordes_dato.add("bottom")
                widget = _CeldaGrilla(celda, clave, self._mostrar_detalle, bordes=frozenset(bordes_dato))
                self.tabla.setCellWidget(fila, col, widget)

        # Alto mínimo = suma exacta de las filas que se acaban de armar, para
        # que la grilla se vea siempre entera (sin scrollbar interno) y sea
        # el contenedor que la embebe (splitter/quien la use) el que crezca
        # para darle lugar, en vez de recortarla a un alto fijo arbitrario.
        # Salvo que se haya pedido un tope (`limitar_alto_grilla`, pensado
        # para Reservas): ahí la grilla queda con alto FIJO en ese tope, y
        # es ella la que scrollea internamente si hace falta más lugar del
        # que tiene — a futuro, si algún día hace falta mostrar más
        # horarios en la misma altura, ya queda cubierto sin tocar nada
        # más.
        alto_filas_encabezado = sum(self.tabla.rowHeight(f) for f in range(filas_encabezado))
        alto_filas_datos = sum(self.tabla.rowHeight(f) for f in range(filas_encabezado, n_filas))
        alto_natural = alto_filas_encabezado + alto_filas_datos + 4
        if self._reservar_alto_scroll_horizontal:
            # Sin esto, el alto mínimo de la tabla alcanza justo para la
            # suma de filas, sin dejarle lugar a la barra de scroll
            # horizontal — que, al aparecer, le come al VIEWPORT el
            # espacio de su propia altura, tapando la última fila (acá,
            # el horario más tardío, con su línea inferior incluida).
            # Reservar de más este alto (aunque la barra no llegue a
            # aparecer en algún caso puntual) solo deja un margen en
            # blanco chico debajo de la última fila, nunca un recorte.
            alto_natural += self.tabla.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        if self._alto_maximo_grilla is not None:
            self.tabla.setMinimumHeight(min(alto_natural, self._alto_maximo_grilla))
            self.tabla.setMaximumHeight(self._alto_maximo_grilla)
        else:
            self.tabla.setMinimumHeight(alto_natural)

        if self._filas_columnas_fijas:
            self._actualizar_geometria_tablas_fijas()

    def _limites_dia(self, columnas: list[dict]) -> set[int]:
        return {i for i in range(len(columnas)) if i == len(columnas) - 1 or columnas[i]["dia"] != columnas[i + 1]["dia"]}

    def _limites_unidad(self, columnas: list[dict]) -> set[int]:
        """Igual criterio que `_limites_dia`, pero por unidad — el color
        intermedio nuevo (`_COLOR_LINEA_UNIDAD`) se dibuja en estos
        límites cuando no coinciden también con un límite de día (que ya
        se pinta con la línea negra gruesa de siempre)."""
        return {
            i for i in range(len(columnas))
            if i == len(columnas) - 1 or columnas[i]["id_unidad"] != columnas[i + 1]["id_unidad"]
        }

    def _agregar_columna_tipo_bloque(self, filas_encabezado: int, horas: list[int], tipo_por_hora: dict[int, str]) -> None:
        inicio = 0
        for i in range(1, len(horas) + 1):
            if i == len(horas) or tipo_por_hora[horas[i]] != tipo_por_hora[horas[inicio]]:
                self._poner_texto_dato_fila(
                    filas_encabezado + inicio, _COL_TIPO_BLOQUE, tipo_por_hora[horas[inicio]],
                    span_filas=i - inicio, bordes=frozenset({"left", "bottom"}),
                )
                inicio = i

    def _ancho_columna(self, columnas: list[dict], horas: list[int]) -> int:
        codigos_largos = any(
            celda.codigo and len(celda.codigo) > 3
            for c in columnas
            for h in horas
            if (celda := self._resultado.get((c["id_consultorio"], c["dia"], h))) is not None
        )
        metrica = self.fontMetrics()
        texto = _ANCHO_CODIGO_LARGO if codigos_largos else _ANCHO_CODIGO_CORTO
        return metrica.horizontalAdvance(texto) + 14

    def _agregar_encabezado_agrupado(
        self, fila: int, columnas: list[dict], clave_grupo, etiqueta_columna_0: str, limites_dia: set[int],
        limites_unidad: set[int], primera_fila: int, ultima_fila: int, texto=None, mayusculas: bool = False,
    ) -> None:
        # Columna de etiqueta (Tipo Bloque/Horario fusionadas): además del
        # recuadro de "todo lo azul junto" (arriba en la primera fila,
        # abajo en la última), siempre lleva el borde izquierdo/derecho
        # que la separa del resto — es el mismo recuadro que envuelve
        # Tipo Bloque + Horario de punta a punta (encabezado y datos).
        bordes_etiqueta = {"left", "right"}
        if fila == primera_fila:
            bordes_etiqueta.add("top")
            # Pedido de la clienta: la fila "Día de la semana" (siempre la
            # primera) se separa del resto con el color intermedio nuevo
            # — en toda la fila, no solo en esta etiqueta de la izquierda.
            bordes_etiqueta.add("bottom_medio")
        if fila == ultima_fila:
            bordes_etiqueta.add("bottom")
        self._poner_texto_encabezado(fila, _COL_TIPO_BLOQUE, etiqueta_columna_0, span=2, bordes=frozenset(bordes_etiqueta))

        inicio = 0
        actual = clave_grupo(columnas[0])
        for i in range(1, len(columnas) + 1):
            clave = clave_grupo(columnas[i]) if i < len(columnas) else None
            if clave != actual:
                texto_grupo = texto(columnas[inicio]) if texto else str(actual[-1] if isinstance(actual, tuple) else actual)
                if mayusculas:
                    texto_grupo = texto_grupo.upper()
                bordes: set[str] = set()
                if (i - 1) in limites_dia:
                    bordes.add("right")
                elif (i - 1) in limites_unidad:
                    # Cualquier transición de grupo en ESTA fila que no sea
                    # un cambio de día implica, por jerarquía, un cambio de
                    # unidad (localidad/edificio/unidad son todos niveles
                    # más específicos que día) — siempre cae acá.
                    bordes.add("right_medio")
                if fila == primera_fila:
                    bordes.add("top")
                    bordes.add("bottom_medio")
                if fila == ultima_fila:
                    bordes.add("bottom")
                self._poner_texto_encabezado(
                    fila, _COL_DATOS_INICIO + inicio, texto_grupo, span=i - inicio, bordes=frozenset(bordes),
                )
                inicio = i
                actual = clave

    def _agregar_encabezado_consultorio(
        self, fila: int, columnas: list[dict], limites_dia: set[int], limites_unidad: set[int], ultima_fila: int,
    ) -> None:
        bordes_etiqueta = {"left", "right", "bottom"} if fila == ultima_fila else {"left", "right"}
        self._poner_texto_encabezado(fila, _COL_TIPO_BLOQUE, "Consultorio", span=2, bordes=frozenset(bordes_etiqueta))
        for i, columna in enumerate(columnas):
            bordes: set[str] = set()
            if i in limites_dia:
                bordes.add("right")
            elif i in limites_unidad:
                bordes.add("right_medio")
            if fila == ultima_fila:
                bordes.add("bottom")
            self._poner_texto_encabezado(
                fila, _COL_DATOS_INICIO + i, str(columna["numero_consultorio"]), bordes=frozenset(bordes),
            )

    def _poner_texto_encabezado(
        self, fila: int, col: int, texto: str, span: int = 1, bordes: frozenset[str] = frozenset(),
    ) -> None:
        # Las columnas de etiqueta (Tipo Bloque/Horario fusionadas) tienen
        # textos largos ("Día de la semana") — letra más chica ahí para
        # que entren en 2-3 líneas en vez de desbordar la celda.
        tamano = 7 if col == _COL_TIPO_BLOQUE else 8
        self._colocar_etiqueta_encabezado(self.tabla, fila, col, texto, tamano, span, bordes)
        if not self._filas_columnas_fijas:
            return
        # Con las filas/columnas fijas activas (Oferta), cada celda de
        # encabezado se duplica hacia la tabla fija que corresponda —
        # `_tabla_esquina` para la etiqueta de la columna 0 (fusionada con
        # la 1, `span=2` cubre justo su ancho de 2 columnas), `_tabla_
        # fila_fija` para los valores agrupados por día/localidad/edificio/
        # unidad/consultorio (mismo `fila`, columna corrida para que
        # arranque en 0 — esa tabla solo tiene las columnas de datos).
        if col == _COL_TIPO_BLOQUE:
            self._colocar_etiqueta_encabezado(self._tabla_esquina, fila, 0, texto, tamano, span, bordes)
        else:
            self._colocar_etiqueta_encabezado(
                self._tabla_fila_fija, fila, col - _COL_DATOS_INICIO, texto, tamano, span, bordes,
            )

    def _colocar_etiqueta_encabezado(
        self, tabla: QTableWidget, fila: int, col: int, texto: str, tamano: int, span: int, bordes: frozenset[str],
    ) -> None:
        etiqueta = _EtiquetaGrilla(texto, tamano, fondo=COLOR_NIVEL_1, color_texto="#FFFFFF", bordes=bordes)
        if span > 1:
            tabla.setSpan(fila, col, 1, span)
        tabla.setCellWidget(fila, col, etiqueta)

    def _poner_texto_dato_fila(
        self, fila: int, col: int, texto: str, span_filas: int = 1, bordes: frozenset[str] = frozenset(),
    ) -> None:
        self._colocar_etiqueta_dato(self.tabla, fila, col, texto, span_filas, bordes)
        if not self._filas_columnas_fijas:
            return
        # Tipo de bloque (col 0) y Horario (col 1) son siempre columnas
        # fijas — la fila se corre para que `_tabla_columna_fija` (que solo
        # tiene las filas de DATOS, sin las de encabezado) arranque en 0.
        self._colocar_etiqueta_dato(
            self._tabla_columna_fija, fila - self._filas_encabezado_actual, col, texto, span_filas, bordes,
        )

    def _colocar_etiqueta_dato(
        self, tabla: QTableWidget, fila: int, col: int, texto: str, span_filas: int, bordes: frozenset[str],
    ) -> None:
        etiqueta = _EtiquetaGrilla(texto, 7, bordes=bordes)
        if span_filas > 1:
            tabla.setSpan(fila, col, span_filas, 1)
        tabla.setCellWidget(fila, col, etiqueta)

    def _mostrar_detalle(self, clave: tuple[int, str, int]) -> None:
        celda = self._resultado.get(clave)
        self.texto_detalle.setPlainText(celda.detalle if celda else "")
