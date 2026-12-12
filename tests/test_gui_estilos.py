from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QPushButton, QRadioButton, QVBoxLayout, QWidget

from app.gui.estilos import COLOR_FOCO, hoja_estilos, paleta


def test_hoja_estilos_claro_y_oscuro_son_distintas():
    assert hoja_estilos(False) != hoja_estilos(True)


def test_hoja_estilos_claro_usa_fondo_claro():
    assert "#F5F5F5" in hoja_estilos(False)


def test_hoja_estilos_oscuro_usa_fondo_oscuro():
    assert "#1E2124" in hoja_estilos(True)


def test_paleta_clara_fuerza_resalte_naranja_suave_en_vez_del_celeste_por_defecto():
    """Confirmado por la clienta: la fila/ítem seleccionado no puede ser
    celeste/azul (se confunde con el azul de los títulos) en NINGÚN
    modo, no solo en el oscuro — probado primero en gris, después
    cambiado a naranja suave a pedido de la clienta."""
    p = paleta(False)
    predeterminada = QPalette()
    assert p.color(QPalette.ColorRole.Highlight) != predeterminada.color(QPalette.ColorRole.Highlight)
    assert p.color(QPalette.ColorRole.Highlight).name() == "#f2c4a0"
    assert p.color(QPalette.ColorRole.Window) == predeterminada.color(QPalette.ColorRole.Window)


def test_paleta_oscura_tiene_fondo_oscuro():
    p = paleta(True)
    assert p.color(QPalette.ColorRole.Window).name() == "#1e2124"
    assert p.color(QPalette.ColorRole.WindowText).name() == "#e8e6e3"


def test_paleta_oscura_tambien_tiene_resalte_naranja_suave():
    p = paleta(True)
    assert p.color(QPalette.ColorRole.Highlight).name() == "#8a5a32"


def test_hoja_estilos_tiene_boton_secundario_celeste_suave():
    """botonSecundario: mismo padding que botonPrimario, pero con un
    celeste suave — para botones que necesitan destacarse un poco sin
    llegar al azul fuerte de botonPrimario."""
    assert "botonSecundario" in hoja_estilos(False)
    assert "botonSecundario" in hoja_estilos(True)


def test_boton_primario_y_secundario_tienen_borde_negro_finito():
    for modo_oscuro in (False, True):
        hoja = hoja_estilos(modo_oscuro)
        assert "border: 1px solid #000000; border-radius: 4px; padding: 8px 16px" in hoja.split(
            "QPushButton#botonPrimario {"
        )[1]
        assert "border: 1px solid #000000; border-radius: 4px; padding: 8px 16px" in hoja.split(
            "QPushButton#botonSecundario {"
        )[1]


def test_titulo_pantalla_es_italica():
    assert "font-style: italic" in hoja_estilos(False).split("QLabel#tituloPantalla {")[1].split("}")[0]


def test_subtitulo_campo_no_es_negrita():
    """Se probó en negrita, pero la clienta pidió sacarla al revisar
    Registro de ausencias: jerarquía 3 queda con el mismo peso que el
    texto normal."""
    assert "font-weight: bold" not in hoja_estilos(False).split("QLabel#subtituloCampo {")[1].split("}")[0]


def test_encabezado_de_tabla_usa_azul_mas_oscuro_que_boton_primario():
    from app.gui.estilos import COLOR_NIVEL_1, COLOR_NIVEL_1_OSCURO
    assert COLOR_NIVEL_1_OSCURO != COLOR_NIVEL_1
    hoja = hoja_estilos(False)
    assert COLOR_NIVEL_1_OSCURO in hoja.split("QHeaderView::section {")[1].split("}")[0]


def test_titulo_pantalla_y_subtitulo_seccion_son_negros_no_azules():
    """Jerarquía 1 y 2 probadas primero en azul (COLOR_NIVEL_1), la
    clienta pidió pasarlas a negro (color de texto normal) — es un
    cambio global, no solo de Lista de espera, porque tituloPantalla y
    subtituloSeccion ya las usan todas las pantallas."""
    from app.gui.estilos import COLOR_NIVEL_1

    bloque_titulo = hoja_estilos(False).split("QLabel#tituloPantalla {")[1].split("}")[0]
    bloque_solapa = hoja_estilos(False).split("QLabel#subtituloSeccion {")[1].split("}")[0]
    assert COLOR_NIVEL_1 not in bloque_titulo
    assert COLOR_NIVEL_1 not in bloque_solapa
    assert "#1A1A1A" in bloque_titulo
    assert "#1A1A1A" in bloque_solapa


def test_qtabbar_tab_tiene_el_mismo_formato_de_jerarquia_2():
    """Jerarquía 2 pasó a implementarse como una solapa real de
    QTabWidget (QTabBar::tab) en vez de solo un QLabel simulándola.
    Tamaño (14px) probado primero en Placas y aprobado por la clienta:
    más chico que antes (15px), sigue más grande que el texto normal."""
    bloque = hoja_estilos(False).split("QTabBar::tab {")[1].split("}")[0]
    assert "font-size: 14px" in bloque
    assert "font-weight: bold" in bloque
    assert "#1A1A1A" in bloque


def test_encabezado_de_columna_esta_en_negrita():
    bloque = hoja_estilos(False).split("QHeaderView::section {")[1].split("}")[0]
    assert "font-weight: bold" in bloque


def test_numeros_de_fila_quedan_centrados_globalmente():
    """Pedido de la clienta al revisar Llaves: los números de fila
    (encabezado vertical) centrados en cualquier tabla que se toque —
    QSS no soporta text-align para QHeaderView::section, así que se usa
    qproperty-defaultAlignment sobre QHeaderView:vertical."""
    hoja = hoja_estilos(False)
    bloque = hoja.split("QHeaderView:vertical {")[1].split("}")[0]
    assert "qproperty-defaultAlignment: AlignCenter" in bloque


def test_solapas_tienen_apariencia_de_ficha_de_papel():
    """Probado primero en Placas y aprobado por la clienta para todas
    las pantallas: la solapa activa funde su fondo con el panel de
    contenido y pierde la línea de abajo (border-bottom-color igual al
    fondo del panel) — el borde la envuelve arriba/izquierda/derecha
    nada más. La inactiva conserva su fondo y su borde de abajo, y baja
    unos px para quedar "detrás" de la activa, como una ficha. El borde
    (pane y solapas) es negro — se probó en un gris oscuro a tono con
    el fondo de la inactiva al revisar Registro de ausencias, pero la
    clienta pidió volver al negro al revisar Vista rápida/Estadísticas,
    para todas las pantallas ("como está en Lista de espera")."""
    for modo_oscuro, superficie in ((False, "#FFFFFF"), (True, "#2A2E33")):
        hoja = hoja_estilos(modo_oscuro)
        bloque_panel = hoja.split("QTabWidget::pane {")[1].split("}")[0]
        bloque_tab = hoja.split("QTabBar::tab {")[1].split("}")[0]
        bloque_seleccionada = hoja.split("QTabBar::tab:selected {")[1].split("}")[0]
        bloque_inactiva = hoja.split("QTabBar::tab:!selected {")[1].split("}")[0]
        assert superficie in bloque_panel
        assert "border: 1px solid #000000" in bloque_panel
        assert "top: -1px" in bloque_panel
        assert "border: 1px solid #000000" in bloque_tab
        assert superficie in bloque_seleccionada
        assert f"border-bottom-color: {superficie}" in bloque_seleccionada
        assert "margin-top: 2px" in bloque_inactiva


def test_boton_tiene_anillo_de_foco_en_la_hoja_de_estilos():
    """Pedido explícito de la clienta: "toco Tab, pasa de botón en
    botón, pero no veo dónde estoy parado" — ver el comentario largo en
    estilos.py sobre por qué `outline` (y no `border`) y por qué este
    arreglo quedó acotado a QPushButton (es el único tipo de widget
    donde se comprobó que `outline` se pinta de verdad en este Qt)."""
    for modo_oscuro in (False, True):
        bloque = hoja_estilos(modo_oscuro).split("QPushButton:focus {")[1].split("}")[0]
        assert f"outline: 2px solid {COLOR_FOCO}" in bloque


def test_boton_primario_muestra_el_anillo_de_foco_al_recibir_foco_real(qtbot):
    """Confirma el renderizado real (captura + muestreo de píxeles), no
    solo el texto de la hoja de estilos — `outline` no se pinta igual en
    todos los tipos de widget de Qt, así que el texto del QSS por sí
    solo no garantiza que se vea."""
    ventana = QWidget()
    ventana.setStyleSheet(hoja_estilos(False))
    boton = QPushButton("Crear pedido")
    boton.setObjectName("botonPrimario")
    QVBoxLayout(ventana).addWidget(boton)
    qtbot.addWidget(ventana)
    ventana.show()
    qtbot.waitExposed(ventana)
    boton.setFocus()
    qtbot.waitUntil(lambda: boton.hasFocus())

    objetivo = tuple(int(COLOR_FOCO[i : i + 2], 16) for i in (1, 3, 5))
    imagen = ventana.grab().toImage()
    geometria = boton.geometry()
    hay_anillo = any(
        abs(imagen.pixelColor(x, y).red() - objetivo[0]) < 25
        and abs(imagen.pixelColor(x, y).green() - objetivo[1]) < 25
        and abs(imagen.pixelColor(x, y).blue() - objetivo[2]) < 25
        for x in range(geometria.x(), geometria.x() + geometria.width())
        for y in range(geometria.y(), geometria.y() + geometria.height())
    )
    assert hay_anillo


def test_boton_dialogo_estandar_muestra_el_anillo_de_foco_al_recibir_foco_real(qtbot):
    """Pedido explícito de la clienta sobre "Control de pagos": "que
    cuando esté en el botón 'Aceptar' se visualice de alguna manera que
    está haciendo foco en él" — el Aceptar/Cancelar de fábrica de
    `QDialogButtonBox` NO muestra el anillo de foco de arriba (sin
    objectName propio, Qt lo pinta con el estilo nativo de la
    plataforma, no por QSS) — confirmado con una captura real antes de
    escribir el fix: sin `botonDialogoEstandar`, este mismo test falla.
    Con el objectName (border fino, sin cambiar fondo/padding), Qt pasa
    a pintarlo por QSS y el `outline` ya existente se pinta."""
    dialogo = QDialog()
    dialogo.setStyleSheet(hoja_estilos(False))
    boton = QPushButton("Aceptar")
    boton.setObjectName("botonDialogoEstandar")
    QVBoxLayout(dialogo).addWidget(boton)
    qtbot.addWidget(dialogo)
    dialogo.show()
    qtbot.waitExposed(dialogo)
    boton.setFocus()
    qtbot.waitUntil(lambda: boton.hasFocus())

    objetivo = tuple(int(COLOR_FOCO[i : i + 2], 16) for i in (1, 3, 5))
    imagen = dialogo.grab().toImage()
    geometria = boton.geometry()
    hay_anillo = any(
        abs(imagen.pixelColor(x, y).red() - objetivo[0]) < 25
        and abs(imagen.pixelColor(x, y).green() - objetivo[1]) < 25
        and abs(imagen.pixelColor(x, y).blue() - objetivo[2]) < 25
        for x in range(geometria.x(), geometria.x() + geometria.width())
        for y in range(geometria.y(), geometria.y() + geometria.height())
    )
    assert hay_anillo


def test_combobox_y_checkbox_tienen_borde_de_foco_reservado_en_la_hoja_de_estilos():
    """Pedido explícito de la clienta sobre Reservas ("no veo en los
    cheks... por ejemplo"): a diferencia de QPushButton, `outline` no se
    pinta en QComboBox/QCheckBox en este Qt — acá hace falta `border`,
    reservado siempre para no correr el contenido de alrededor al ganar/
    perder el foco. `QComboBox` en reposo pasa a negro (regla general
    posterior, "recuadro alrededor del filtro seleccionable" — antes
    transparente, solo se veía al enfocar), mismo ancho de 2px."""
    for modo_oscuro in (False, True):
        hoja = hoja_estilos(modo_oscuro)
        bloque_combo_reposo = hoja.split("QComboBox {")[1].split("}")[0]
        assert "border: 2px solid #000000" in bloque_combo_reposo
        bloque_combo_foco = hoja.split("QComboBox:focus {")[1].split("}")[0]
        assert f"border: 2px solid {COLOR_FOCO}" in bloque_combo_foco
        bloque_check_reposo = hoja.split("QCheckBox {")[1].split("}")[0]
        assert "border: 2px solid transparent" in bloque_check_reposo
        bloque_check_foco = hoja.split("QCheckBox:focus {")[1].split("}")[0]
        assert f"border: 2px solid {COLOR_FOCO}" in bloque_check_foco
        # Mismo hueco encontrado al revisar Aumentos — el único QRadioButton
        # de todo el sistema que pasa por la cadena de foco ("Múltiplos de...").
        bloque_radio_reposo = hoja.split("QRadioButton {")[1].split("}")[0]
        assert "border: 2px solid transparent" in bloque_radio_reposo
        bloque_radio_foco = hoja.split("QRadioButton:focus {")[1].split("}")[0]
        assert f"border: 2px solid {COLOR_FOCO}" in bloque_radio_foco


def test_combobox_y_checkbox_muestran_el_borde_de_foco_al_recibir_foco_real(qtbot):
    """Mismo criterio que el botón: confirma el renderizado real, no
    solo el texto de la hoja de estilos."""
    ventana = QWidget()
    ventana.setStyleSheet(hoja_estilos(False))
    layout = QVBoxLayout(ventana)
    otro = QPushButton("Otro")
    combo = QComboBox()
    combo.addItems(["Uno", "Dos"])
    check = QCheckBox("Un check")
    radio = QRadioButton("Un radio")
    for w in (otro, combo, check, radio):
        layout.addWidget(w)
    qtbot.addWidget(ventana)
    ventana.show()
    qtbot.waitExposed(ventana)
    otro.setFocus()
    qtbot.waitUntil(lambda: otro.hasFocus())

    objetivo = tuple(int(COLOR_FOCO[i : i + 2], 16) for i in (1, 3, 5))

    def hay_anillo(widget):
        imagen = ventana.grab().toImage()
        geometria = widget.geometry()
        return any(
            abs(imagen.pixelColor(x, y).red() - objetivo[0]) < 25
            and abs(imagen.pixelColor(x, y).green() - objetivo[1]) < 25
            and abs(imagen.pixelColor(x, y).blue() - objetivo[2]) < 25
            for x in range(geometria.x(), geometria.x() + geometria.width())
            for y in range(geometria.y(), geometria.y() + geometria.height())
        )

    assert not hay_anillo(combo)
    assert not hay_anillo(check)
    assert not hay_anillo(radio)

    combo.setFocus()
    qtbot.waitUntil(lambda: combo.hasFocus())
    assert hay_anillo(combo)

    check.setFocus()
    qtbot.waitUntil(lambda: check.hasFocus())
    assert hay_anillo(check)

    radio.setFocus()
    qtbot.waitUntil(lambda: radio.hasFocus())
    assert hay_anillo(radio)


def test_panel_dentro_de_una_solapa_hereda_el_mismo_fondo_claro():
    """El widget que se agrega con addTab() no hereda el fondo del
    QTabWidget::pane solo (Qt lo pinta transparente por defecto, así
    que en la práctica se ve el fondo de la ventana) — necesita el
    objectName "panelSolapa" para que esta regla lo pinte del mismo
    tono claro que la solapa activa y el pane."""
    for modo_oscuro, superficie in ((False, "#FFFFFF"), (True, "#2A2E33")):
        hoja = hoja_estilos(modo_oscuro)
        bloque = hoja.split("QWidget#panelSolapa {")[1].split("}")[0]
        assert superficie in bloque
