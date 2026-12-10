"""Ventana principal: navegación lateral + panel de contenido apilado.

Cada pantalla se registra como (nombre, categoría, fábrica) — la fábrica
recibe la conexión abierta y devuelve el QWidget de esa sección. Las
pantallas se instancian de una sola vez (no al hacer clic) para que
conserven su estado entre visitas dentro de la misma sesión."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import Callable

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QFontMetrics, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.gui.dialogos import preguntar_si_no
from app.gui.estilos import hoja_estilos, paleta
from app.gui.recursos import RUTA_ICONO
from app.gui.widgets.planilla_flotante import PlanillaFlotante
from app.negocio.avance_mes import puede_avanzarse_mes
from app.negocio.dias import periodo_actual
from app.negocio.plantillas_texto import resolver_plantilla
from app.negocio.secciones_activas import solapas_inactivas
from app.negocio.seguridad import nivel_alcanza
from app.version import NOMBRE_PROGRAMA, NOMBRE_Y_VERSION


def _pantalla_inicial() -> QWidget:
    """Pedido de la clienta: al abrir el sistema no se ve ninguna
    pantalla todavía (ni siquiera "Panel de control", que antes se abría
    sola) — solo el ícono del programa centrado, hasta el primer click
    en cualquier solapa del menú. Reemplaza la regla anterior ("al abrir
    el programa, siempre arranca en Panel de control")."""
    contenedor = QWidget()
    layout = QVBoxLayout(contenedor)
    etiqueta = QLabel()
    etiqueta.setAlignment(Qt.AlignmentFlag.AlignCenter)
    pixmap = QPixmap(str(RUTA_ICONO))
    if not pixmap.isNull():
        etiqueta.setPixmap(
            pixmap.scaled(200, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        )
    layout.addWidget(etiqueta)
    return contenedor


@dataclass
class Seccion:
    nombre: str
    fabrica: Callable[[sqlite3.Connection], QWidget]
    categoria: str = "General"
    ayuda: str = ""


_INDICE_PILA = Qt.ItemDataRole.UserRole
_CATEGORIA_SEPARADOR = Qt.ItemDataRole.UserRole + 1


def _ocultar_solapas_inactivas(conn: sqlite3.Connection, widget: QWidget, seccion: Seccion) -> None:
    """Pedido explícito de la clienta ("Secciones activas", segunda
    vuelta): "me gustaría tener el control de solapas por solapas para
    habilitar y deshabilitar... al pinchar en el nombre del formulario
    que despligue todas las solapas... y que con un check... poder
    realizar esa acción" — le saca a `widget` (recién construido por
    `seccion.fabrica(conn)`) cualquier solapa marcada inactiva desde esa
    pantalla (`app.gui.pantallas.configuracion._PanelSeccionesActivas`).
    Mismo momento/alcance que ocultar una Seccion entera: ningún atajo
    F-key ni "ir_a_solapa" la vuelve a encontrar (ya fallan en silencio
    si el texto pedido no está, sin romper). `findChild` alcanza aunque
    el `QTabWidget` esté en un layout intermedio, mismo criterio que
    `_panel_mas_interno`/`ir_a_solapa`."""
    inactivas = solapas_inactivas(conn, seccion.nombre, seccion.categoria)
    if not inactivas or widget is None:
        return
    pestanas = widget if isinstance(widget, QTabWidget) else widget.findChild(QTabWidget)
    if pestanas is None:
        return
    for indice in range(pestanas.count() - 1, -1, -1):
        if pestanas.tabText(indice) in inactivas:
            pestanas.removeTab(indice)


class VentanaPrincipal(QMainWindow):
    def __init__(self, conn: sqlite3.Connection, secciones: list[Seccion], *, id_nivel_usuario: int | None = None):
        super().__init__()
        self.conn = conn
        # Seguridad (ver CLAUDE.md): `id_nivel_usuario` es el nivel del
        # usuario logueado (gui_main.main arma el login antes de esta
        # ventana). `None` — el default, el que usan todos los tests que
        # construyen la ventana directo sin pasar por el login — no
        # filtra nada, para no tener que loguearse en cada test de
        # pantalla que no tiene nada que ver con Seguridad.
        if id_nivel_usuario is None:
            secciones_visibles = secciones
        else:
            secciones_visibles = [s for s in secciones if nivel_alcanza(conn, id_nivel_usuario, s.nombre)]
        self.setWindowTitle(NOMBRE_Y_VERSION)
        self.resize(1200, 800)
        self._aplicar_tema()
        # Pedido explícito de la clienta sobre el bug de maximizado (ver
        # `_cambiar_seccion`): variable que identifica que recién se
        # ingresó al sistema — se consulta al entrar a la primera solapa
        # real, dispara ahí el reafirmado doble, y se apaga sin volver a
        # tocarse mientras el sistema siga abierto.
        self._recien_ingresado = True

        self._navegacion = QListWidget()
        self._navegacion.setObjectName("navegacion")
        self._navegacion.setFixedWidth(240)
        # Defensivo, además de achicar la fuente de la categoría más abajo
        # (la causa real confirmada de la barra que apareció): un nombre de
        # espacio todavía más largo que el probado acá no tiene por qué
        # volver a mostrar la barra de scroll horizontal — con la política
        # en "siempre apagada", un texto de más simplemente se recorta
        # contra el borde del menú en vez de disparar una barra nueva.
        self._navegacion.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._pila = QStackedWidget()
        self._pantalla_inicial = _pantalla_inicial()
        self._pila.addWidget(self._pantalla_inicial)

        # Punto 20 (SistemaDF v0.11.2026.10): las dos categorías del menú
        # arrancan COLAPSADAS — clickear el separador de una categoría la
        # despliega/colapsa, acordeón. "Panel de control" tenía antes una
        # excepción (quedaba siempre visible sin importar el estado de su
        # categoría) porque el sistema arrancaba abriéndola sola; corrección
        # de la clienta tras sacar esa regla (ver `_pantalla_inicial`): ya
        # no hace falta — "Panel de control" se colapsa/expande con el
        # resto de los ítems de su categoría, como cualquier otro.
        self._categorias_expandidas: dict[str, bool] = {}
        self._separadores_por_categoria: dict[str, QListWidgetItem] = {}
        self._items_por_categoria: dict[str, list[QListWidgetItem]] = {}
        # Índice en `self._pila` -> Seccion. NO se puede asumir que
        # coincide con la posición de la Seccion en `self._secciones`
        # (`_pantalla_inicial` ocupa el índice 0 de la pila sin tener
        # Seccion propia, así que todo lo demás queda corrido).
        self._seccion_por_indice_pila: dict[int, Seccion] = {}

        categoria_actual = None
        for seccion in secciones_visibles:
            if seccion.categoria != categoria_actual:
                separador = QListWidgetItem()
                separador.setFlags(Qt.ItemFlag.ItemIsEnabled)
                # Pedido de la clienta: negrita en la etiqueta de categoría.
                # `::item:disabled` de `estilos.py` no le pega acá — el
                # ítem queda ENABLED (solo se le sacó ItemIsSelectable), así
                # que ese selector de QSS nunca matchea; se fija la fuente
                # directo sobre el ítem en vez de depender de esa regla.
                #
                # Bug real reportado por la clienta: el nombre del espacio
                # (categoría del segundo grupo, personalizable en
                # Configuración general — ej. "Espacio Ramos consultorios")
                # en mayúscula y negrita podía superar el ancho fijo del
                # menú (240px, con 14px de padding a cada lado — 212px
                # disponibles), disparando la barra de scroll horizontal
                # nativa de `QListWidget` (sin pedirla, nunca se había
                # configurado qué hacer con texto de más). Confirmado
                # midiendo con `QFontMetrics`: "ESPACIO RAMOS CONSULTORIOS"
                # a 13px negrita (el tamaño normal del resto del menú) da
                # 214px, ya por encima de los 212px disponibles en este
                # sandbox — la fuente real de Windows mide distinto (ver
                # "Metodología de trabajo" en CLAUDE.md), así que el
                # sobrante real podía ser todavía mayor. Un tamaño más
                # chico para la categoría (11px, sigue en negrita) deja
                # ese mismo texto en 181px, con margen de sobra.
                fuente_negrita = separador.font()
                fuente_negrita.setBold(True)
                fuente_negrita.setPixelSize(11)
                separador.setFont(fuente_negrita)
                separador.setData(_CATEGORIA_SEPARADOR, seccion.categoria)
                self._navegacion.addItem(separador)
                self._separadores_por_categoria[seccion.categoria] = separador
                self._categorias_expandidas.setdefault(seccion.categoria, False)
                self._items_por_categoria.setdefault(seccion.categoria, [])
                categoria_actual = seccion.categoria

            indice_pila = self._pila.count()
            widget = seccion.fabrica(conn)
            _ocultar_solapas_inactivas(conn, widget, seccion)
            self._pila.addWidget(widget)
            self._seccion_por_indice_pila[indice_pila] = seccion

            item = QListWidgetItem(seccion.nombre)
            item.setData(_INDICE_PILA, indice_pila)
            self._navegacion.addItem(item)
            self._items_por_categoria[seccion.categoria].append(item)

        for categoria in self._categorias_expandidas:
            self._aplicar_colapso(categoria)

        self._navegacion.itemClicked.connect(self._al_click_item_navegacion)

        # Pedido explícito de la clienta: no va en una fila propia arriba
        # de todo (eso le suma una línea extra que empuja el resto del
        # contenido hacia abajo) — flota (sin padre en ningún layout,
        # posición puesta a mano con `setGeometry`/`raise_`) a la altura
        # del título Nivel 1 de la pantalla que esté mostrándose en cada
        # momento, ocupando la mitad derecha de esa fila (ver
        # `_reposicionar_barra_fecha_ficticia`).
        self._barra_fecha_ficticia = QLabel(self)
        self._barra_fecha_ficticia.setObjectName("barraFechaFicticia")
        self._barra_fecha_ficticia.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._texto_barra_fecha_ficticia = ""
        self._barra_fecha_ficticia.hide()

        self._badge_periodo = QLabel()
        self._badge_periodo.setObjectName("badgePeriodo")
        self.statusBar().addPermanentWidget(self._badge_periodo)
        self._actualizar_badge_periodo()

        # Pedido general de la clienta: "en la línea donde se ve el
        # período... al borde de la izquierda" — `addWidget` (a diferencia
        # de `addPermanentWidget`, usado arriba para el período) ubica en
        # el área IZQUIERDA de la barra de estado, de siempre en Qt.
        #
        # Pedido explícito de la clienta (hilo "saldo actual"/atajos de
        # teclado): atajos F1-F12 completos como salto directo a una
        # solapa puntual del sistema (ver `ir_a_solapa`), con F5
        # ("Refrescar") en el medio ocupando el lugar del viejo F3
        # ("Reiniciar solapa" — el nombre de tecla cambió, el método
        # `_reiniciar_solapa_activa` sigue siendo el mismo). El orden es
        # el que pidió la clienta, no alfabético ni por categoría de menú.
        self._etiqueta_funciones = QLabel(
            "F1 – Ayuda / F2 – Planilla auxiliar / F3 – Regulares / F4 – Aisladas / F5 – Refrescar / "
            "F6 – Grilla / F7 – Mensajería / F8 – Predefinidos / F9 – Oferta / F10 – Profesionales / "
            "F11 – Pagos / F12 – Vista rápida"
        )
        self.statusBar().addWidget(self._etiqueta_funciones)

        self._planilla: PlanillaFlotante | None = None
        self._atajo_calculadora = QShortcut(Qt.Key.Key_F2, self)
        self._atajo_calculadora.activated.connect(self._abrir_calculadora)
        # Bug real reportado por la clienta: "con F2 de nuevo con la
        # planilla activa no cierra la pantalla" — `QShortcut` por
        # default usa `WindowShortcut` (solo dispara si la ventana
        # DUEÑA del atajo, acá `self`, tiene el foco), y la planilla es
        # otra ventana de nivel superior (`Qt.WindowType.Window`) — una
        # vez que ella tiene el foco, F2 registrado en `self` deja de
        # verse. `ApplicationShortcut` lo hace disparar sin importar
        # qué ventana de la MISMA aplicación esté activa.
        self._atajo_calculadora.setContext(Qt.ShortcutContext.ApplicationShortcut)

        self._atajo_regulares = QShortcut(Qt.Key.Key_F3, self)
        self._atajo_regulares.activated.connect(lambda: self.ir_a_solapa("Reservas", "Reservas regulares"))
        self._atajo_aisladas = QShortcut(Qt.Key.Key_F4, self)
        self._atajo_aisladas.activated.connect(lambda: self.ir_a_solapa("Reservas", "Reservas aisladas"))
        self._atajo_reiniciar = QShortcut(Qt.Key.Key_F5, self)
        self._atajo_reiniciar.activated.connect(self._reiniciar_solapa_activa)
        self._atajo_grilla = QShortcut(Qt.Key.Key_F6, self)
        self._atajo_grilla.activated.connect(lambda: self.ir_a_solapa("Grilla y mensajería", "Grilla semanal"))
        self._atajo_mensajeria = QShortcut(Qt.Key.Key_F7, self)
        self._atajo_mensajeria.activated.connect(
            lambda: self.ir_a_solapa("Grilla y mensajería", "Centro de mensajería")
        )
        self._atajo_predefinidos = QShortcut(Qt.Key.Key_F8, self)
        self._atajo_predefinidos.activated.connect(
            lambda: self.ir_a_solapa("Grilla y mensajería", "Mensajes predefinidos")
        )
        self._atajo_oferta = QShortcut(Qt.Key.Key_F9, self)
        self._atajo_oferta.activated.connect(lambda: self.ir_a_solapa("Disponibilidad", "Oferta de consultorios"))
        self._atajo_profesionales = QShortcut(Qt.Key.Key_F10, self)
        self._atajo_profesionales.activated.connect(
            lambda: self.ir_a_solapa("Profesionales", "Listado de profesionales")
        )
        self._atajo_pagos = QShortcut(Qt.Key.Key_F11, self)
        self._atajo_pagos.activated.connect(lambda: self.ir_a_solapa("Pagos", "Registrar pagos"))
        self._atajo_vista_rapida = QShortcut(Qt.Key.Key_F12, self)
        self._atajo_vista_rapida.activated.connect(
            lambda: self.ir_a_solapa("Vista rápida y configuración", "Vista rápida")
        )

        self._navegacion.currentRowChanged.connect(self._cambiar_seccion)

        fila_principal = QWidget()
        layout_fila = QHBoxLayout(fila_principal)
        layout_fila.setContentsMargins(0, 0, 0, 0)
        layout_fila.setSpacing(0)
        layout_fila.addWidget(self._navegacion)
        layout_fila.addWidget(self._pila, stretch=1)

        contenedor = QWidget()
        layout = QVBoxLayout(contenedor)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(fila_principal, stretch=1)
        self.setCentralWidget(contenedor)

        # Pedido de la clienta: al abrir, ninguna fila queda seleccionada
        # todavía (ni "Panel de control", que antes se abría sola) — se ve
        # el ícono centrado (`self._pantalla_inicial`, ya puesto como
        # página actual de `self._pila` más arriba) hasta el primer click
        # en cualquier solapa, que recién ahí dispara `_cambiar_seccion`
        # vía `currentRowChanged`. Reemplaza la regla anterior.
        #
        # Tiene que ir DESPUÉS de `setCentralWidget` (no antes, como
        # estaba): `_reposicionar_barra_fecha_ficticia` necesita que
        # `self._pila` ya sea descendiente real de `self` (`mapTo`
        # tira un warning de Qt y devuelve cualquier cosa si todavía no
        # lo es) para calcular una posición válida.
        self._actualizar_barra_fecha_ficticia()

        self._atajo_ayuda = QShortcut(Qt.Key.Key_F1, self)
        self._atajo_ayuda.activated.connect(self._mostrar_ayuda)

    def _texto_separador(self, categoria: str, expandida: bool) -> str:
        """Pedido de la clienta: sin los guiones decorativos alrededor del
        nombre de categoría — solo la flecha de expandir/colapsar y el
        nombre en mayúscula."""
        flecha = "▾" if expandida else "▸"
        return f"{flecha} {categoria.upper()}"

    def _aplicar_colapso(self, categoria: str) -> None:
        expandida = self._categorias_expandidas[categoria]
        self._separadores_por_categoria[categoria].setText(self._texto_separador(categoria, expandida))
        for item in self._items_por_categoria[categoria]:
            item.setHidden(not expandida)

    def _al_click_item_navegacion(self, item: QListWidgetItem) -> None:
        """Punto 20: clickear el separador de una categoría la despliega/
        colapsa — un ítem de pantalla normal (sin esta marca) no hace
        nada acá, la selección ya la maneja `currentRowChanged`."""
        categoria = item.data(_CATEGORIA_SEPARADOR)
        if categoria is None:
            return
        self._categorias_expandidas[categoria] = not self._categorias_expandidas[categoria]
        self._aplicar_colapso(categoria)

    def _abrir_calculadora(self) -> None:
        """F2 alterna la planilla flotante (pedido de la clienta: "en vez
        de la calculadora... una especie de planilla de Excel flotante" —
        reemplaza a la vieja `Calculadora`, ver `PlanillaFlotante`): la
        pone en pantalla la primera vez, la saca si se vuelve a apretar
        mientras ya está visible — "si vuelvo a presionar F2 que se
        cierre manteniendo los valores cargados" (se cumple solo, nunca
        se destruye ni se vacían sus datos, ver abajo). A diferencia de
        la vieja calculadora, la instancia NUNCA se destruye (bug de
        PySide6/shiboken al crear y destruir repetidas veces un
        `QTableWidget` de muchas celdas, ver el docstring de
        `PlanillaFlotante`) — se crea una sola vez y de ahí en más solo
        se oculta/muestra. Pedido explícito: "que la planilla se abra
        maximizada, y con la planilla activa" — `showMaximized()` en
        vez de `show()`, más `activateWindow()` para que el teclado
        quede listo sobre ella sin un click extra."""
        if self._planilla is None:
            self._planilla = PlanillaFlotante(self.conn, self)
        if self._planilla.isVisible():
            self._planilla.hide()
        else:
            self._planilla.showMaximized()
            self._planilla.activateWindow()

    def _panel_mas_interno(self) -> QWidget | None:
        """Baja por la cadena de `QTabWidget` anidados hasta el panel de
        verdad que se está viendo en este momento.

        Bug real encontrado al investigar el reporte de la clienta de que
        F5 "no hace nada" en Reservas aisladas (y, se confirmó, en
        absolutamente NINGUNA pantalla compuesta del sistema): el widget
        de una Seccion compuesta (Reservas, Grilla y mensajería, Llaves y
        otros conceptos, Placas para timbres, Backup y avance de mes,
        Liquidación, Pagos, Novedades, Profesionales, Estadísticas,
        Balance, Disponibilidad, Archivos y listas, Valores, cualquier
        catálogo armado con `PantallaCRUD`...) NUNCA es, él mismo, un
        `QTabWidget` — es un `QWidget` con título que contiene un
        `QTabWidget` propio como ATRIBUTO (`self.pestanas`, mismo
        criterio en todas), igual que ya asume `ir_a_solapa` más abajo.
        La versión anterior de este método comparaba el widget de la
        Seccion contra `isinstance(widget, QTabWidget)` — esa condición
        nunca era cierta para ninguna pantalla real del sistema, así que
        el método devolvía siempre el `QWidget` de más afuera sin bajar
        nunca a la solapa activa; como ese `QWidget` no tiene su propio
        `reiniciar()` (solo lo tienen los paneles internos de cada
        solapa), F5 no hacía absolutamente nada. Se busca el
        `QTabWidget` con `findChild` (alcanza aunque esté en un layout
        intermedio, no directamente como hijo) en vez de compararlo con
        el widget mismo, y se sigue bajando si la solapa activa a su vez
        tiene OTRO `QTabWidget` propio (una pantalla compuesta anidada
        dentro de otra). `visto` evita un loop infinito si alguna vez un
        `QTabWidget` quedara anidado dentro de sí mismo (no debería
        pasar, es una guarda defensiva nomás)."""
        widget = self._pila.currentWidget()
        visto: set[int] = set()
        while widget is not None and id(widget) not in visto:
            visto.add(id(widget))
            pestanas = widget if isinstance(widget, QTabWidget) else widget.findChild(QTabWidget)
            if pestanas is None:
                break
            siguiente = pestanas.currentWidget()
            if siguiente is None:
                break
            widget = siguiente
        return widget

    def _reiniciar_solapa_activa(self) -> None:
        """F5 ("Refrescar"): "reinicia la solapa, la resetea, como recién
        se entrara en ella" — mismo método (`reiniciar`) que cada panel ya
        implementa para el reseteo automático al cambiar de pestaña (ver
        #1.4); los paneles que todavía no lo tienen simplemente no hacen
        nada con el refresco propio, en vez de romper.

        Pedido explícito de la clienta (vuelve sobre una decisión de una
        ronda anterior, que lo había sacado de acá): "al presionar F5 en
        todas las pantallas, aparte de sus comportamientos propios, me
        haga el efecto de presionar maximizar dos veces para que la
        visualización se acomode" — en TODA pantalla, no solo al entrar al
        sistema. Se suma el mismo reafirmado (`_reafirmar_maximizado`,
        también usado en el ingreso al sistema vía `_recien_ingresado`)
        DESPUÉS del refresco propio del panel — no hace nada si la
        ventana no está maximizada."""
        panel = self._panel_mas_interno()
        if panel is not None and hasattr(panel, "reiniciar"):
            panel.reiniciar()
        self._reafirmar_maximizado(veces=2)

    def _reafirmar_maximizado(self, *, veces: int) -> None:
        """Repite el gesto manual que la clienta confirma que arregla el
        bug de maximizado (restaurar y volver a maximizar, no solo
        maximizar de nuevo sobre una ventana que Qt ya considera
        maximizada) `veces` veces seguidas. No hace nada si la ventana no
        está maximizada (no hay geometría que reafirmar).

        Cada paso se difiere con `QTimer.singleShot(0, ...)` encadenado
        — mismo criterio que `gui_main.main()` — para que cada
        restaurar/maximizar corra en su propia vuelta del loop de
        eventos real, dándole a Windows una vuelta completa para asentar
        la geometría entre un paso y el otro (en vez de encimarlos todos
        en el mismo frame con `processEvents()`, que era la mitigación
        anterior y no alcanzó)."""
        if not self.isMaximized():
            return

        pasos: list[Callable[[], None]] = []
        for _ in range(veces):
            pasos.append(self.showNormal)
            pasos.append(self.showMaximized)

        def _siguiente_paso(indice: int) -> None:
            if indice >= len(pasos):
                return
            pasos[indice]()
            QTimer.singleShot(0, lambda: _siguiente_paso(indice + 1))

        _siguiente_paso(0)

    def ir_a_seccion(self, nombre: str) -> QWidget | None:
        """Salta a la Seccion de nombre `nombre` (la selecciona en el menú
        lateral, como si el operador hubiera clickeado ahí) y devuelve su
        widget — para que una pantalla pueda mandar a otra (#22: "Confirmar
        reserva" de Lista de espera -> Reservas). Primera vez que hace
        falta este tipo de salto en el sistema; se pensó como un método
        chico y reusable en vez de algo hecho a medida para ese botón
        puntual, para que cualquier pantalla futura con la misma necesidad
        lo pueda reusar. None si no se encuentra `nombre` (mal escrito, o
        esa Seccion no está visible para el nivel del usuario logueado —
        ver Seguridad)."""
        for fila in range(self._navegacion.count()):
            item = self._navegacion.item(fila)
            indice_pila = item.data(_INDICE_PILA)
            if indice_pila is None:
                continue
            if self._seccion_por_indice_pila[indice_pila].nombre == nombre:
                categoria = self._seccion_por_indice_pila[indice_pila].categoria
                if not self._categorias_expandidas.get(categoria, True):
                    self._categorias_expandidas[categoria] = True
                    self._aplicar_colapso(categoria)
                self._navegacion.setCurrentRow(fila)
                return self._pila.widget(indice_pila)
        return None

    def ir_a_solapa(self, nombre_seccion: str, texto_solapa: str) -> QWidget | None:
        """Atajo de teclado F3-F12 (ver `_etiqueta_funciones`): salta a la
        Seccion `nombre_seccion` (vía `ir_a_seccion`) y, si es una pantalla
        compuesta con solapas propias (atributo `pestanas`, el `QTabWidget`
        que arma cada pantalla así — Reservas, Grilla y mensajería,
        Disponibilidad, Profesionales, Llaves y otros conceptos, Placas
        para timbres), se para además en la solapa de texto `texto_solapa`
        dentro de ella. Si la Seccion no tiene solapas propias (o no se
        encuentra `texto_solapa` entre ellas), se queda solo con el salto
        de `ir_a_seccion`, sin romper. `findChild` alcanza aunque el
        `QTabWidget` esté dentro de un layout intermedio, no directamente
        como hijo."""
        widget = self.ir_a_seccion(nombre_seccion)
        if widget is None:
            return None
        pestanas = widget.findChild(QTabWidget)
        if pestanas is None:
            return widget
        for indice in range(pestanas.count()):
            if pestanas.tabText(indice) == texto_solapa:
                pestanas.setCurrentIndex(indice)
                return pestanas.widget(indice)
        return widget

    def _mostrar_ayuda(self) -> None:
        """Ayuda contextual (Etapa 11): F1 muestra el texto de ayuda de
        la pantalla actualmente visible, tomado de Seccion.ayuda — salvo
        que se haya personalizado desde "Textos del sistema" (pedido de
        la clienta, ver `app.negocio.plantillas_texto`)."""
        indice_pila = self._pila.currentIndex()
        seccion = self._seccion_por_indice_pila.get(indice_pila)
        if seccion is None:
            return
        default = seccion.ayuda or "Esta pantalla todavía no tiene ayuda contextual cargada."
        texto = resolver_plantilla(self.conn, f"ayuda:{seccion.nombre}", default)
        QMessageBox.information(self, f"Ayuda — {seccion.nombre}", texto)

    def _aplicar_tema(self) -> None:
        """Modo oscuro/claro (Configuracion.ModoOscuro, default claro): la
        hoja de estilos cubre los widgets con nombre propio (títulos,
        botón primario, etc.) y la QPalette a nivel QApplication cubre el
        resto (campos, tablas, checkboxes, diálogos) sin tener que
        escribir una regla por cada pantalla. Se revisa en cada cambio de
        sección, igual que la barra de fecha ficticia, para que el
        cambio hecho en Configuración general se vea sin reiniciar."""
        cfg = self.conn.execute("SELECT ModoOscuro FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
        modo_oscuro = bool(cfg and cfg["ModoOscuro"])
        app = QApplication.instance()
        if app is not None:
            app.setPalette(paleta(modo_oscuro))
        self.setStyleSheet(hoja_estilos(modo_oscuro))

    def _actualizar_barra_fecha_ficticia(self) -> None:
        """Modo de fecha ficticia para testing (sección 2): barra bien
        visible mientras está activo, para no confundir datos de prueba
        con reales — se revisa en cada cambio de pantalla, ya que
        Configuración general puede activarlo/desactivarlo en cualquier
        momento durante la sesión.

        Fuera de ese modo, la misma barra (no se necesitan las dos a la
        vez: mientras la fecha ficticia está activa no corre el recorte
        de `fecha_actual` contra el período operativo) avisa si "Avanzar
        de mes" dejó al sistema parado un período por delante de la fecha
        real — pedido de la clienta ("no lo necesitaría, pero tampoco me
        molesta, agregalo por si acaso")."""
        cfg = self.conn.execute(
            "SELECT ModoFechaFicticia, FechaFicticia FROM Configuracion WHERE IdConfiguracion = 1"
        ).fetchone()
        if cfg and cfg["ModoFechaFicticia"] and cfg["FechaFicticia"]:
            self._texto_barra_fecha_ficticia = f"⚠ MODO FECHA FICTICIA ACTIVO — Hoy simulado: {cfg['FechaFicticia']} ⚠"
            self._barra_fecha_ficticia.show()
        elif not puede_avanzarse_mes(self.conn):
            self._texto_barra_fecha_ficticia = (
                f"⚠ AVANCE DE MES ADELANTADO — Período operativo: {self._periodo_legible()} "
                f"(fecha real de hoy: {date.today():%d-%m-%Y}) ⚠"
            )
            self._barra_fecha_ficticia.show()
        else:
            self._barra_fecha_ficticia.hide()
            return
        self._reposicionar_barra_fecha_ficticia()

    def _reposicionar_barra_fecha_ficticia(self) -> None:
        """Ubica la barra flotante a la altura del título Nivel 1
        (`tituloPantalla`) de la pantalla actualmente mostrada,
        ocupando la mitad derecha de su fila — pedido explícito de la
        clienta, para que quede "a la par de la etiqueta" sin agregar
        una línea propia que empuje el contenido de la solapa hacia
        abajo. Se llama cada vez que el texto/visibilidad cambia
        (`_actualizar_barra_fecha_ficticia`, en cada cambio de sección) y
        desde `resizeEvent` (cambia el ancho disponible al redimensionar
        o maximizar la ventana).

        Sin `tituloPantalla` a la vista (la pantalla de ícono inicial,
        antes de elegir cualquier sección) no hay ninguna fila a la que
        alinearse — este aviso es independiente de qué sección esté
        elegida, así que sigue mostrándose (no tiene sentido que
        desaparezca solo porque todavía no se clickeó ningún ítem del
        menú); se usa el borde superior del área de contenido como
        referencia en ese caso puntual, en vez de ocultarse.

        El texto real puede ser más largo que la mitad derecha
        disponible (sobre todo con la ventana no maximizada) — se elide
        con puntos suspensivos (`QFontMetrics.elidedText`, mismo
        recurso que ya usa el resto del sistema para columnas angostas)
        y el texto completo queda como *tooltip*, en vez de agrandar la
        fila o tapar el título."""
        if self._barra_fecha_ficticia.isHidden():
            return

        # Texto completo como default (cubre el caso de una ventana
        # todavía sin tamaño real asignado, ej. recién construida sin
        # `show()` — el ancho de `pantalla` da 0 y no hay nada para
        # elidir todavía) — el bloque de abajo lo puede acortar si
        # resulta que no entra en el espacio real disponible.
        self._barra_fecha_ficticia.setText(self._texto_barra_fecha_ficticia)
        self._barra_fecha_ficticia.setToolTip("")

        pantalla = self._pila.currentWidget()
        if pantalla is None:
            return
        titulo = pantalla.findChild(QLabel, "tituloPantalla")

        origen_pantalla = pantalla.mapTo(self, QPoint(0, 0))
        origen_titulo = titulo.mapTo(self, QPoint(0, 0)) if titulo else origen_pantalla
        alto_fila = titulo.height() if titulo else self._barra_fecha_ficticia.sizeHint().height()
        mitad_x = origen_pantalla.x() + pantalla.width() // 2
        ancho = origen_pantalla.x() + pantalla.width() - mitad_x
        if ancho <= 0:
            return
        self._barra_fecha_ficticia.setGeometry(mitad_x, origen_titulo.y(), ancho, alto_fila)
        metricas = QFontMetrics(self._barra_fecha_ficticia.font())
        margen_horizontal = 24  # mismo padding (6px 12px) de QLabel#barraFechaFicticia, los dos lados
        texto_elidido = metricas.elidedText(
            self._texto_barra_fecha_ficticia, Qt.TextElideMode.ElideRight, max(ancho - margen_horizontal, 0),
        )
        self._barra_fecha_ficticia.setText(texto_elidido)
        self._barra_fecha_ficticia.setToolTip(self._texto_barra_fecha_ficticia)
        self._barra_fecha_ficticia.raise_()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._reposicionar_barra_fecha_ficticia()

    def _actualizar_badge_periodo(self) -> None:
        """Miscelánea (ago-2026): el período en el que está posicionado el
        sistema tiene que estar siempre a la vista en cualquier pantalla —
        se revisa en cada cambio de sección, igual que la barra de fecha
        ficticia, para que un avance de mes se refleje sin reiniciar.

        Pedido de la clienta en el hilo de "saldo actual"/atajos de
        teclado: negrita y mayúscula — `.upper()` en el texto porque QSS
        no soporta text-transform, mismo criterio que `tituloPantalla`.
        Probado primero en azul (mismo tono que los encabezados de
        columna de las tablas, `COLOR_NIVEL_1_OSCURO`) — la clienta pidió
        pasarlo a color de texto normal (`estilos.py#badgePeriodo`),
        se ve mejor en negro."""
        self._badge_periodo.setText(f"Período {self._periodo_legible()}".upper())

    def _periodo_legible(self) -> str:
        anio, mes = periodo_actual(self.conn).split("-")
        return f"{mes}/{anio}"

    def _cambiar_seccion(self, fila: int) -> None:
        if fila < 0:
            return
        item = self._navegacion.item(fila)
        indice_pila = item.data(_INDICE_PILA)
        if indice_pila is None:
            return
        self._pila.setCurrentIndex(indice_pila)
        self._actualizar_barra_fecha_ficticia()
        self._actualizar_badge_periodo()
        self._aplicar_tema()
        # Bug real reportado por la clienta (Windows): mostrar por
        # primera vez una pantalla de verdad en `self._pila` (la
        # inicial, `_pantalla_inicial()`, es solo un ícono — nunca
        # forzó un layout pesado) puede destapar el mismo problema de
        # maximizado que ya se mitigó en `gui_main.main()` — la barra
        # de abajo (leyenda de funciones) queda tapada hasta maximizar
        # dos veces a mano. Mitigaciones anteriores (reafirmar una sola
        # vez, de forma sincrónica) no alcanzaron — la clienta sigue
        # reportando el mismo efecto. Pedido explícito de la clienta:
        # una variable que identifique que recién se ingresó al sistema
        # (`self._recien_ingresado`), consultada acá (el primer cambio de
        # página real), que dispare el reafirmado DOS veces y se apague
        # para no volver a tocarse mientras el sistema siga abierto —
        # repetirlo en cada click sería un parpadeo visible de más sin
        # necesidad.
        if self._recien_ingresado:
            self._recien_ingresado = False
            self._reafirmar_maximizado(veces=2)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Pedido de la clienta: al presionar la cruz de cerrar ventana
        tiene que aparecer un cuadro de diálogo preguntando si está
        segura de querer salir del sistema, y solo cerrar si confirma.

        `event.spontaneous()` distingue un cierre real iniciado por el
        usuario (click en la cruz, Alt+F4, cerrar desde la barra de
        tareas — el sistema operativo encola un evento "espontáneo") de
        uno disparado por código (ej. `widget.close()` que llama pytest-
        qt en el `qtbot.addWidget(ventana)` de decenas de tests, al
        terminar cada test, para destruir la ventana — ese cierre no es
        espontáneo). Sin esta distinción, cada uno de esos tests quedaría
        colgado esperando una respuesta a un `QMessageBox.question` que
        nadie puede contestar en un entorno headless."""
        if not event.spontaneous():
            event.accept()
            return
        # Pedido explícito de la clienta: los botones tienen que decir
        # "Sí"/"No" en español, no "Yes"/"No" — mismo mecanismo ya usado
        # en "Restablecer descuentos" de Pagos (`preguntar_si_no`, ver su
        # docstring en `app/gui/dialogos.py`), botones armados a mano
        # para no depender de que la traducción de Qt esté disponible.
        if preguntar_si_no(self, NOMBRE_PROGRAMA, "¿Seguro que querés salir del sistema?", default_si=False):
            event.accept()
        else:
            event.ignore()
