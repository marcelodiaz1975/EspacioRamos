# Historial archivado — Valores: Valores vigentes, Aumentos, Esquema de descuentos

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Valores: se saca "Deshacer último movimiento" de la solapa "Aumentos"

Pedido explícito de la clienta, mismo criterio ya aplicado en Llaves/
Reservas/Registro de ausencias/Cargos especiales/Centro de mensajería:
se borra el botón, su conexión (`clicked.connect(self._deshacer_ultimo)`)
y el método `_deshacer_ultimo` de `_PanelAumentos` (`app/gui/pantallas/
aumentos.py`), además de sacarlo de la cadena de foco Enter/Tab (pasa de
terminar en Simular→Confirmar→Editar porcentaje diferencial→Deshacer a
la misma cadena sin el último paso).

Distinto de los casos anteriores: acá `app.negocio.aumentos.
deshacer_ultimo_aumento` (la función que revierte valores de
consultorio/esquema de descuentos/liquidaciones regeneradas) NO se
borra — a diferencia de los helpers puramente de soporte de Llaves/
Reservas (que solo existían para alimentar el botón), esta es una
función de negocio completa, con su propia batería de tests dedicada
(`tests/test_aumentos.py`) independiente de la GUI; se deja intacta por
si hace falta usarla desde otro lado más adelante (soporte, un futuro
botón en otra pantalla, etc.), aunque hoy quede sin ningún consumidor
en la GUI. Solo se borran los dos tests GUI-side que ejercían el botón
en `test_gui_aumentos.py` (`test_deshacer_ultimo_movimiento_revierte`/
`test_deshacer_sin_movimientos_no_falla`) — los cuatro tests de negocio
de `deshacer_ultimo_aumento` en `test_aumentos.py` no se tocan.

## Valores vigentes: columnas sin scroll horizontal, Localidad/Edificio
## más anchas en Promedios

Tres pedidos de la clienta sobre la solapa "Valores vigentes" (de
"Valores"), revisada al mandarle la captura a pantalla completa:

- **Las dos tablas, sin scroll horizontal.** "Valores vigentes por
  horas regulares y aisladas" (`tabla_valores`, 6 columnas) quedaba con
  barra de scroll horizontal en un panel más angosto que el de otras
  pantallas — sus columnas usaban el `ResizeToContents` default de
  `_armar_tabla` (compartido con `_PanelPromedios`, ver abajo), que
  dimensiona cada columna a su contenido sin importar cuánto ancho haya
  disponible en el `GroupBox` que la contiene. Localidad/Edificio/
  Unidad/Consultorio se quedan en ese modo (contenido corto, no
  necesitan más); "Valor hora regular"/"Valor hora aislada" — las dos
  columnas que de ese modo quedaban más angostas que su propio título —
  pasan a `Stretch`, mismo criterio que "Totales por bloques" de
  Liquidaciones simuladas (columnas cortas a su ancho justo, las
  últimas en Stretch). Para que las dos en Stretch tuvieran lugar de
  sobra se acortó además su título ("Valor hora regular"/"...aislada" →
  "Valor regular"/"Valor aislada" — "hora" ya está en el título del
  `GroupBox` que las contiene, de sobra repetirlo en la columna, mismo
  criterio de acortar títulos largos que ya se usó en otras pantallas).
- **"Promedios de valor hora regular y aislada": Localidad/Edificio más
  anchas, sin espacio en blanco al final.** Esta tabla (`_PanelPromedios`,
  un `QGroupBox` con ancho fijo 720-780 sin relación con el contenido
  real) dejaba un hueco en blanco después de la última columna —
  `_ajustar_ancho` (nuevo) calcula el ancho de la TABLA (no ya del
  `GroupBox`, que se achica solo alrededor) como la suma real de sus 5
  columnas, sacando el rango fijo de siempre. Localidad/Edificio
  (columnas 0/1) pasan de `ResizeToContents` a `Interactive` para poder
  sumarles `_PADDING_COLUMNA_PROMEDIOS = 20` sobre su ancho justo (mismo
  mecanismo que "Día" en Liquidaciones simuladas: `resizeColumnToContents`
  + `setColumnWidth(... + padding)`, que solo pega en una columna que no
  siga en `ResizeToContents` continuo). Un colchón de 2px sobre la suma
  de columnas absorbe un residuo de redondeo de Qt entre el ancho
  "lógico" seteado por columna y el pixel real que termina pidiendo el
  viewport — sin él, quedaba un scroll horizontal de 1px.

**Bug real encontrado al revisar esto contra la pantalla completa, no
solo el panel suelto** (confirmado con captura — el panel aislado en un
test daba bien, la pantalla completa no): `_PanelPromedios` arma y
puebla su tabla durante `__init__` de `_PanelValoresVigentes` (el
`on_cambiar` que dispara `_PanelFiltrosJerarquico` al construirse, ver
el comentario ya existente sobre ese orden), momento en el que el
widget todavía es huérfano — no cuelga todavía del árbol de
`VentanaPrincipal`, que recién arma cada `Seccion` DESPUÉS de haberse
aplicado a SÍ MISMA (no a la `QApplication`) el `setStyleSheet` de
`hoja_estilos()`. Con la fuente default de Qt (sin el bold/14px real de
los encabezados de `estilos.py`), `_ajustar_ancho` calculaba anchos más
angostos que los que hacen falta una vez que el panel cuelga de verdad
de la ventana y hereda el estilo real — mismo motivo, ya documentado en
Reservas, por el que un `sizeHint` calculado durante la construcción no
siempre es el definitivo. Se corrige con un `showEvent` en
`_PanelPromedios` que vuelve a llamar `_ajustar_ancho()` al mostrarse de
verdad. Test de regresión
(`test_valores_vigentes_sin_scroll_horizontal_con_estilo_real_aplicado`)
replica el bug real aplicando `hoja_estilos()` al panel DESPUÉS de
construirlo (mismo mecanismo que ya usan varios tests de Reservas) en
vez de a toda la `QApplication` — necesario para que la medición
"antes de estilar" ocurra de verdad.

Tests nuevos en `tests/test_gui_valores.py`:
`test_promedios_localidad_y_edificio_mas_anchas_que_sin_padding`,
`test_promedios_sin_espacio_en_blanco_tras_la_ultima_columna`,
`test_valores_vigentes_sin_scroll_horizontal_con_estilo_real_aplicado`.

## DC-10 §1.2: valores a mano, resaltado, botón Restablecer y aviso de
## liquidaciones antes de confirmar (solapa "Aumentos")

Siguiente punto de la auditoría DC-01/DC-10 (hallazgo #30): "Al análisis
de aumentos le falta: resaltado visual de valores editados a mano vs.
calculados por %; botón 'Restablecer' por fila individual; y el aviso de
cuántas liquidaciones se van a regenerar aparece DESPUÉS de confirmar,
no antes." Los tres huecos eran reales — confirmado leyendo el código:
`app.negocio.aumentos.simular_aumento`/`confirmar_aumento` ya tenían
soporte completo para un override de valor final en $ por consultorio
(`valores_override`, "más específico todavía" que el % diferencial, ver
su propio docstring) desde que se armó esa pantalla, pero la GUI nunca
había expuesto ningún control para cargarlo — solo el % diferencial.

- **"Editar valores manuales"** (botón hermano de "Editar porcentaje
  diferencial", mismo criterio checkable): habilita a mano, en $, las
  columnas "Regular nuevo"/"Aislada nuevo" — hasta ahora siempre de solo
  lectura. Mismo criterio "un solo tipo de override por fila" que ya
  regía entre % general/diferencial ("nunca se muestran los dos
  juntos"): fijar un valor a mano en una fila limpia el % diferencial de
  esa fila y viceversa, en vez de dejar un estado ambiguo con los dos
  override activos a la vez.
- **Resaltado amarillo** (`COLOR_AMARILLO`, reusado de `estilos.py`, no
  un color nuevo) en la celda puntual ("Regular nuevo" o "Aislada
  nuevo") cuando ESE valor viene de un override a mano — nunca cuando
  sale de aplicar el % general o el diferencial, que siguen siendo
  "calculado por %" (un % puntual de esa fila sigue siendo un %, no una
  cifra tipeada a mano) — lectura literal del hallazgo, confirmada
  contra el ejemplo de la captura enviada.
- **Botón "Restablecer" por fila**: columna nueva sin título, un botón
  por fila (`setCellWidget`) deshabilitado si esa fila no tiene ningún
  override — clickearlo limpia el % diferencial Y el valor manual de
  esa fila de una sola vez, volviéndola a calcular por el % general.
- **Aviso de liquidaciones ANTES de confirmar**: `app.negocio.aumentos.
  cantidad_liquidaciones_a_regenerar(conn, periodo)` (nueva, extraída
  del mismo query que ya usaba `confirmar_aumento` para armar
  `ids_profesional`) se consulta antes de mostrar el cartel de
  confirmación, y la cantidad entra directo en el texto del cartel
  ("Hay N liquidación(es) ya emitida(s) para ese período: se van a
  regenerar con los valores nuevos" / "Todavía no hay ninguna
  liquidación emitida para ese período") — antes esa cantidad solo
  aparecía en el cartel de éxito, después de que ya se habían
  regenerado.

**Bug real encontrado al armar "Restablecer", no pedido** (destapado
comparando la geometría real contra lo esperado, no a ojo): `setCellWidget`
no borra solo el widget que reemplaza —a diferencia de `setItem`, que sí
limpia el item viejo— así que crear un botón "Restablecer" nuevo en
CADA render (`_simular`, tildar/destildar "Editar...") dejaba el botón
anterior huérfano, colgado del viewport sin ninguna posición asignada
por la tabla: Qt lo terminaba pintando en la esquina superior izquierda
del viewport, superpuesto contra "Localidad"/"Edificio" de la primera
fila en vez de desaparecer — `deleteLater()` tampoco alcanzaba, la
deleción queda pendiente del event loop, que entre un render y el
siguiente acá no llega a correr. Se resolvió reusando un solo botón por
consultorio (`self._botones_restablecer`, limpiado en `actualizar()`
junto con `_diferenciales`/`_valores_manuales`) en vez de crear uno
nuevo cada vez — solo se le actualiza el `setEnabled()` según corresponda.

Tests nuevos en `tests/test_aumentos.py` (tres: `cantidad_liquidaciones_
a_regenerar` sin emisiones es cero, cuenta profesionales distintos una
sola vez aunque tengan reemisión, coincide exactamente con lo que
`confirmar_aumento` termina regenerando) y en `tests/test_gui_aumentos.py`
(catorce: botón/columnas editables solo con el toggle prendido, fijar un
valor a mano actualiza la simulación sin que el % general/redondeo le
vuelvan a pegar, vaciar la celda saca solo ESE override, valor inválido
avisa sin romper, resaltado amarillo solo en la celda con override a
mano — nunca en la calculada por %—, valor manual y % diferencial se
excluyen mutuamente en una y otra dirección, "Restablecer" deshabilitado
sin override / limpia los dos tipos de override al clickear, el cartel
de confirmación menciona la cantidad real de liquidaciones — con y sin
liquidaciones emitidas—, confirmar aplica el valor manual al consultorio,
y el test de regresión del bug de los botones huérfanos).

## Séptima tanda de correcciones post-v1: Esquema de descuentos y
## Aumentos (edición por celda, en vez de checkbox global)

### Esquema de descuentos: mismo aviso de regeneración que Aumentos

`_PanelEsquemaDescuentos._confirmar_cambios` suma el mismo aviso que ya
tenía "Aumentos" (reusa `cantidad_liquidaciones_a_regenerar`, sin
duplicarla): antes de confirmar, si hay liquidaciones ya emitidas del
período en curso, el cartel dice cuántas y que van a quedar marcadas
como no enviadas. A diferencia de "Aumentos" (que regenera vía
`confirmar_aumento`, atado a `AumentoAplicado`/snapshot de "operación
importante"), acá se regenera directo con `regenerar_si_corresponde`
por cada profesional con liquidación emitida en el período — un cambio
de esquema de descuentos es más simple que un aumento, no necesita
ninguno de los efectos colaterales que sí tiene `confirmar_aumento`
(deshacer, snapshot).

### Aumentos: edición por click en la celda puntual, no por checkbox global

Pedido explícito de la clienta: en vez de dos botones checkable
("Editar porcentaje diferencial"/"Editar valores manuales") que
habilitaban la edición IN-PLACE de toda la columna a la vez, clickear
la celda puntual ("% diferencial", "Regular nuevo" o "Aislada nuevo")
abre un diálogo chico (`_DialogoValorFila`, genérico, reusado por los
tres) para fijar/quitar el override de ESA fila nomás — las otras filas
quedan intactas sin que haga falta "entrar/salir" de un modo de edición
global primero.

Se sacan los dos botones (`boton_editar`/`boton_editar_valores`) y los
flags `_editando_diferencial`/`_editando_valores` — las tres celdas
(`_COL_PORCENTAJE_DIFERENCIAL`/`_COL_REGULAR_NUEVO`/`_COL_AISLADA_
NUEVO`) pasan a ser SIEMPRE no editables in-place (`_celda_porcentaje`/
`_celda_monto_nuevo` sin el parámetro `editable`), y `tabla.itemChanged`
se reemplaza por `tabla.cellClicked` → `_al_click_celda(fila, columna)`,
que deriva a `_editar_diferencial`/`_editar_valor_manual` según la
columna. Un `QLabel` nuevo (`etiqueta_ayuda_edicion`) explica el
mecanismo donde antes estaban los botones. El resto de la lógica de
negocio (override mutuamente excluyente entre % diferencial/valor
manual, resaltado amarillo del valor manual, botón "Restablecer" por
fila) no cambió — solo cambió CÓMO se dispara la edición.

De paso, pedido explícito de revisar el foco visible en esta pantalla:
los `QRadioButton` de "Múltiplos de..." (el único lugar de todo el
sistema con `QRadioButton` en una cadena de foco) nunca habían tenido
ninguna regla `:focus` en `estilos.py` — mismo hueco que en su momento
tuvieron QComboBox/QCheckBox, mismo arreglo (`border` reservado,
transparente en reposo, color real al enfocar).

Tests: `tests/test_gui_aumentos.py` reescribe los ~13 tests que
dependían de los botones/edición in-place (ahora mockeando
`_DialogoValorFila` con un `_DialogoValorFalso`, mismo criterio que
`_DialogoFalso` de Pagos) y suma los de cancelar el diálogo sin cambiar
nada, más dos nuevos para el aviso/regeneración de Esquema de
descuentos. `tests/test_gui_estilos.py` suma `QRadioButton` a los dos
tests existentes de borde de foco reservado (texto de la hoja + render
real con muestreo de píxeles).

## Valores (las tres solapas): batch completo (#10.x del documento)

Undécima tanda de `v0.11.2026.10`, cerrando la décima sección del
documento ("VALORES"). A diferencia de la mayoría de las secciones
anteriores, acá dos de las tres solapas ya estaban completamente
cubiertas por tandas previas — se investigó cada punto contra el
código real antes de tocar nada, para no duplicar trabajo ya hecho:

- **Aumentos** (1.3/1.5/1.7/1.9/1.11 + "checks de múltiplos en
  columna"): confirmado, sin ningún cambio de código necesario. 1.3
  (orden PB/EP/piso de Unidad) ya se resolvió explícitamente para
  `aumentos.py` en la tanda GENERAL ("Orden natural de códigos..."
  más arriba, que también cubrió el combo de Unidad del filtro visual
  y `_cargar_consultorios_info`); 1.5 (`excluir_tabla_del_tab`) ya
  estaba llamado sobre la tabla de esta solapa; 1.7 (foco visible) ya
  sumó `QRadioButton` a la regla de borde reservado en la séptima
  tanda ("edición por celda, en vez de checkbox global"); 1.9
  (regenerar + marcar no enviada tras cualquier recálculo del período
  actual) ya se logra de punta a punta dentro de `confirmar_aumento`
  (`app.negocio.aumentos`), que llama `emitir_liquidacion` directo por
  cada profesional con liquidación emitida del período — mismo
  resultado que `regenerar_si_corresponde`, por un camino ya existente
  desde antes de este documento; 1.11 (alerta con el número real antes
  de confirmar, más alerta de éxito) ya estaba resuelto por
  `cantidad_liquidaciones_a_regenerar` (DC-10 §1.2, tanda anterior) y
  el cartel final de "Aumento confirmado". "Checks de múltiplos en
  columna": la grilla de checkboxes de "Múltiplos de..." ya se armaba
  en 2 columnas fijas (`indice // 2, indice % 2`) desde que se armó esa
  sección — confirmado leyendo el código, no es un pedido nuevo.
- **Esquema de descuentos** (1.9 si corresponde): confirmado, sin
  ningún cambio de código necesario — `_PanelEsquemaDescuentos.
  _confirmar_cambios` ya llama `regenerar_si_corresponde` por cada
  profesional con liquidación emitida en el período, sumado en la
  séptima tanda ("mismo aviso de regeneración que Aumentos").
- **Valores vigentes** (1.4/1.5 + reubicar tablas/anchos + foco sin
  título de pestaña): 1.5 ya estaba resuelto (`setFocusPolicy(
  ClickFocus)` + `setTabKeyNavigation(True)` puestos a mano sobre
  `tabla_valores`/la tabla de `_PanelPromedios`, funcionalmente
  idéntico a `excluir_tabla_del_tab`). "Reubicar tablas + anchos" ya
  quedó resuelto en la ronda "Valores vigentes: columnas sin scroll
  horizontal, Localidad/Edificio más anchas en Promedios" (ver más
  arriba en este documento) — sin ningún pedido nuevo que apunte a otra
  cosa, se tomó como ya cumplido.

  **1.4/"foco sin título de pestaña" era un hueco real**: esta solapa
  pasa DESNUDA a `addTab(...)` de "Valores" (sin `QTabWidget`/título
  propio — mismo criterio `panelSolapa` que el resto de las solapas
  "bare" de este sistema), así que necesitaba su propio `showEvent`
  para que el foco no se quedara en la barra de solapas al entrar —
  ninguno de los paneles de esta pantalla (`_PanelValoresVigentes`) lo
  tenía. Se suma `_PanelFiltrosJerarquico.reiniciar()` (recarga la
  cascada completa de Localidad/Edificio/Unidad/Consultorio volviendo
  los cuatro niveles a "Todas/os" y enfoca el primer filtro,
  `self._filtro_localidad.foco_widget()` — el botón-resumen del
  `_FiltroColapsable`, no la lista interna que arranca oculta) y
  `_PanelValoresVigentes.showEvent()`/`reiniciar()` (delega en el
  `reiniciar()` del panel de Filtros) — mismo patrón `showEvent` →
  `reiniciar()` ya usado en todo el sistema para el punto 1.4, y mismo
  método que F3 (`VentanaPrincipal._reiniciar_solapa_activa`) puede
  disparar por duck-typing sin necesitar ningún cambio ahí.

Tests nuevos: `tests/test_gui_valores.py`
(`test_valores_vigentes_reiniciar_recarga_filtros_y_enfoca_el_primero`
— deselecciona Localidad a mano, muestra el panel, y confirma que
`reiniciar()` volvió a seleccionar todo y que el foco llegó al primer
filtro; usa `qtbot.waitUntil` para el `hasFocus()`, no un assert
inmediato — bajo la plataforma `offscreen`, el foco puesto dentro de
`showEvent` no siempre se refleja en `hasFocus()` sin un tick más del
event loop, mismo criterio ya usado en varios tests de
`test_gui_reservas.py`). Suite combinada (`test_gui_valores.py` +
`test_gui_pantalla_grilla_operativa.py` + `test_gui_aumentos.py` +
`test_gui_grilla_y_mensajeria.py`): 72 passed, sin regresiones.

## Valores vigentes: cascada de filtros, tablas apiladas, anchos (nov-2026)

Pedido explícito de la clienta, tres partes sobre `_PanelFiltrosJerarquico`/`_PanelValoresVigentes`/`_PanelPromedios` (`app/gui/pantallas/grilla_operativa.py`):

**1) Cascada de filtros.** "En los filtros que no se pueda elegir unidad
o consultorio [si] no hay localidad y edificio seleccionado. Si hay
solo un edificio y una localidad sí que se pueda seleccionar ya que se
sabría de dónde es la unidad a consultar. No se puede seleccionar
consultorio sin antes haber seleccionado unidad". Localidad/Edificio/
Unidad/Consultorio son listas de MULTIselección (no un combo de una
sola opción, a diferencia de otros filtros en cascada del sistema), así
que "seleccionado" se toma literal: exactamente UNA localidad y UN
edificio tildados (no "Todas", no varios a la vez) — salvo que el
sistema entero solo tenga una localidad y un edificio posibles
(`_cantidad_real`, cuenta ítems reales sin contar "Todas/os"), caso en
el que esa única opción no tiene ninguna ambigüedad que evitar.
`_PanelFiltrosJerarquico._actualizar_habilitacion_unidad`/
`_actualizar_habilitacion_consultorio` (llamadas al final de
`_cargar_unidades`/`_cargar_consultorios`, ya con la selección de
arriba corregida) habilitan/deshabilitan el `_FiltroColapsable`
correspondiente (`setEnabled`, grisa el botón-resumen y bloquea
expandirlo) y, al deshabilitarse, fuerzan la selección de vuelta a
"Todas/os" (con `blockSignals` para no disparar una cascada recursiva
— el refresco real ya ocurre al final de la misma función que llamó a
este método).

**2) Reducir el panel de filtros un 20%.** "Reducí primero un 20% el
ancho de la columna de los filtros, ese ancho que se gana va para las
tablas" — `_PanelFiltrosJerarquico.setFixedWidth` pasa de 260 a
`round(260 * 0.8)` = 208. El ancho liberado no hay que repartirlo a
mano: con este panel en la columna de ancho fijo del `QHBoxLayout` y
las tablas del lado derecho con `stretch=1`, Qt se lo da solo.

**3) Tablas apiladas, no una al lado de la otra.** "Las tablas están
apelmazadas, las vamos a reubicar, una arriba de la otra... Primero
arriba la tabla de promedios, usá un tercio del alto de la pantalla,
redistribuí el ancho y dale mas ancho a las tres primeras columnas...
Abajo de esa tabla poné la otra, la de valores, que llegue hasta
abajo... redistribuí el ancho de las columnas... de esa segunda tabla
de valores". Antes el `QHBoxLayout` de `_PanelValoresVigentes` ponía
filtros/promedios/valores una al lado de la otra (tres columnas);
ahora filtros queda a la izquierda y a la derecha se arma un
`QVBoxLayout` (`panel_derecho`) con Promedios arriba (`stretch=1`) y
Valores abajo (`stretch=2`) — la proporción 1:2 da el tercio/dos
tercios pedido sin necesitar un alto fijo en píxeles, y se mantiene
sea cual sea el tamaño real de la ventana. Ambas tablas ya quedaban
escroleables (`_armar_tabla` deja `ScrollBarAsNeeded` en los dos ejes),
así que no hizo falta ningún cambio ahí.

La tabla de Valores (`tabla_valores`) ya repartía su ancho sobrante
entre "Valor regular"/"Valor aislada"/"Valor aislada con recargo" vía
`QHeaderView.ResizeMode.Stretch` (rondas anteriores) — al vivir ahora
en una fila propia, a todo el ancho de la pantalla, ese mecanismo ya
existente le alcanza solo, sin tocar nada.

La tabla de Promedios (`_PanelPromedios.tabla`) sí necesitó un cambio
real: antes vivía angosta al costado (una columna más del `QHBoxLayout`
viejo, sin `stretch`) y se fijaba a mano a la suma EXACTA de sus
columnas (`setFixedWidth`) para no dejar espacio en blanco después de
la última — pedido de una ronda anterior, hoy exactamente lo contrario
de lo que hace falta. Se saca ese `setFixedWidth` y se suma un reparto
de sobrante nuevo en `_ajustar_ancho`: Localidad/Edificio/Unidad pasan
las tres a `Interactive` (antes solo Localidad/Edificio — Unidad se
queda en `ResizeToContents`, que ignora cualquier `setColumnWidth`
manual, mismo motivo ya documentado para Localidad/Edificio) y se
llevan el sobrante (ancho disponible del viewport menos la suma natural
de las 5 columnas) en partes iguales entre las tres; "Promedio hora
regular"/"Promedio hora aislada" no participan, se quedan en su ancho
justo. `_TablaConAnchoDinamico` (duplicada en este módulo, mismo
criterio de "no centralizar entre módulos" del resto del sistema;
`_armar_tabla` suma un parámetro opcional `tabla` para poder pasarle
esta instancia en vez de que construya un `QTableWidget` liso) recalcula
el reparto en cada resize, no solo al repoblar filas o en el primer
`showEvent`.

Tests actualizados/nuevos en `tests/test_gui_pantalla_grilla_operativa.py`:
`test_filtros_de_valores_mantienen_ancho_fijo_al_desplegar` (208, no
260), `test_filtros_de_valores_se_redujeron_un_20_porciento`,
`test_unidad_deshabilitada_sin_localidad_y_edificio_especificos`,
`test_unidad_habilitada_con_localidad_y_edificio_especificos`,
`test_unidad_habilitada_si_sistema_tiene_un_solo_edificio_y_localidad`,
`test_unidad_se_fuerza_a_todas_al_deshabilitarse`,
`test_consultorio_deshabilitado_sin_unidad_especifica`,
`test_consultorio_habilitado_con_unidad_especifica`. En
`tests/test_gui_valores.py`: `test_promedios_localidad_y_edificio_
mas_anchas_que_sin_padding` (reescrito, ahora en una ventana angosta a
propósito, sin sobrante que repartir — el caso "ancho justo" sigue
intacto), `test_promedios_sin_espacio_en_blanco_tras_la_ultima_columna`
reemplazado por `test_promedios_redistribuye_el_sobrante_entre_las_
tres_primeras_columnas`, y `test_promedios_queda_arriba_de_valores_con_
un_tercio_del_alto` (confirma la proporción 1:2 geométricamente).

## Aumentos: filtros en dos columnas, tabla a ancho completo (nov-2026)

Pedido explícito de la clienta: "Vamos a poner los filtros de unidad en
la primer columna, y vamos a crear una segunda columna con los otros
elementos que ahora están abajo de los filtros. Ancho igual, mitad de
la pantalla a cada columna. Se mantiene el focus como está ahora. Abajo
de las dos columnas poné la tabla, redistribuí el ancho sobrante de la
pantalla entre todas las columnas en principio, se tiene que ver la
tabla entera con todo a la vista sin escrolear y sin espacio en
blanco."

`_PanelAumentos._armar_ui` (`app/gui/pantallas/aumentos.py`) pasa de un
`QHBoxLayout` (panel izquierdo apilado — filtros y acciones en una sola
columna — al lado de la tabla) a un `QVBoxLayout`: arriba, `fila_
superior` con dos columnas (`columna_filtros`: Período/Localidad/
Edificio/Unidad; `columna_acciones`: Porcentaje/Redondear/Múltiplo/
Simular/Confirmar/ayuda), cada una con `stretch=1` en el mismo
`QHBoxLayout` — Qt las reparte a la mitad sin necesitar ningún cálculo
de píxeles. Abajo, la tabla a todo el ancho (`stretch=1` en el
`QVBoxLayout` externo). La línea divisoria que separaba antes filtros
de acciones (apilados en una sola columna) se saca: ya no hace falta,
cada grupo vive en su propia columna — `_linea_divisoria` quedó sin
ningún otro llamador en este archivo y se borra entera (código
muerto), junto con el import de `QFrame` que solo ella usaba.

"Se mantiene el focus como está ahora": la cadena de `instalar_enter_
avanza_foco` se arma con la MISMA lista, en el MISMO orden, al final de
`_armar_ui` — el reacomodo visual en dos columnas no la toca (el orden
de foco de este mecanismo es explícito por lista, no depende de la
posición en pantalla).

Para la tabla, nueva función `_ajustar_columnas` (mismo criterio que
`reservas._ajustar_columnas`, agregada en la ronda de Reservas
extraordinarias): `resizeColumnsToContents()` + padding de siempre, y
el sobrante (ancho disponible del viewport menos la suma natural de
las 13 columnas) se reparte en partes iguales entre TODAS — no hay una
columna "más importante" en este listado, "en principio" (sus
palabras) deja la puerta abierta a una prioridad puntual en una futura
ronda si hiciera falta. `_TablaConAnchoDinamico` (duplicada en este
módulo, mismo criterio de "no centralizar entre módulos" del resto del
sistema) recalcula el reparto en cada resize, no solo al repoblar
filas (`_renderizar_tabla`, que antes solo llamaba a
`resizeColumnsToContents()` sin padding ni reparto).

Tests nuevos en `tests/test_gui_aumentos.py`:
`test_filtros_y_acciones_quedan_en_dos_columnas_de_ancho_igual`,
`test_foco_se_mantiene_igual_con_las_dos_columnas`,
`test_tabla_queda_debajo_de_las_dos_columnas_y_ocupa_todo_el_ancho`.

## Valores vigentes: Localidad/Edificio/Unidad al mismo ancho, valores -50% (nov-2026)

Pedido explícito de la clienta, ronda posterior a la de arriba, sobre
las dos tablas ya reordenadas (Promedios arriba, Valores abajo):

**Tabla de Promedios: "Que... Localidad, Edificio y Unidad tengan el
mismo ancho".** Antes (`_PanelPromedios._ajustar_ancho`) cada una
arrancaba de un ancho NATURAL propio (su contenido) y recibía la misma
PORCIÓN del sobrante — el resultado final típicamente no quedaba igual
entre las tres, porque dos anchos distintos más el mismo incremento
siguen siendo distintos. Ahora se calcula un ancho COMÚN: el máximo de
lo que necesita cada una por separado (incluida Unidad, que antes ni
se medía acá — quedaba con lo último que le hubiera dejado Qt) y se
aplica ese mismo valor a las tres. El sobrante de pantalla se sigue
repartiendo entre esas tres, pero ahora en partes EXACTAMENTE iguales
(`sobrante // 3`, sin el residuo de antes, que rompería la igualdad en
1-2px si la división no era exacta).

**Tabla de Valores: "Que se reduzcan los anchos de los tres valores un
50%, y ese sobrante dáselo a las columnas Localidad y Edificio. Contenido
de Unidad y de Consul (en lugar de Consultorio) centralizado".** Las
tres columnas de valor ("Valor regular"/"Valor aislada"/"...con
recargo") vivían en modo `Stretch` — se llevaban el 100% del ancho
sobrante del `QGroupBox`, repartido en partes iguales entre las tres,
sin forma de cederle nada a otra columna. Stretch no alcanza para "la
mitad a estas tres, la otra mitad a esas otras dos" — pasan a
`Interactive` (igual que Localidad/Edificio, que también necesitan
ancho fijado a mano ahora) y una nueva `_ajustar_ancho_valores`: mide
cuánto les daría el Stretch de siempre (disponible menos el ancho
natural de Localidad/Edificio/Unidad/Consul) y las deja en la MITAD de
eso; la otra mitad ("el sobrante liberado") se reparte por igual entre
Localidad y Edificio. Unidad/Consul no cambian de ancho (seguían en
`ResizeToContents`, no fue parte de este pedido) — sí cambia su
contenido, que pasa a centralizado (`item_centrado` para Unidad;
`_ItemNumerico` suma un parámetro `centrado: bool = False` para Consul,
que necesita seguir ordenando como número pero ya no a la derecha).
"Consultorio" pasa a llamarse "Consul" en el encabezado, mismo criterio
que otras tablas del sistema.

Tests actualizados/nuevos: `test_promedios_localidad_y_edificio_mas_
anchas_que_sin_padding` → `test_promedios_localidad_edificio_y_unidad_
quedan_al_mismo_ancho` (confirma las tres iguales al máximo natural);
`test_promedios_redistribuye_el_sobrante_entre_las_tres_primeras_
columnas` suma la aserción de igualdad tras repartir el sobrante;
`test_columnas_de_valores_numericas_alineadas_a_la_derecha`
(`test_gui_pantalla_grilla_operativa.py`) ya no espera a "Consul" a la
derecha, ahora centralizado; nuevos `test_tabla_valores_columna_
consultorio_se_llama_consul` y `test_tabla_valores_reduce_las_tres_
columnas_de_valor_un_50_porciento_y_se_lo_da_a_localidad_y_edificio`.
Suite completa: `test_gui_valores.py` (10 passed), `test_gui_pantalla_
grilla_operativa.py` (26 passed), `test_gui_estadisticas.py` incluido
en la misma corrida — sin regresiones.

## Aumentos: vuelta a una columna, columnas inmovilizadas, anchos (nov-2026)

Pedido explícito de la clienta, revirtiendo y extendiendo la ronda
anterior (dos columnas lado a lado + tabla a ancho completo sin
scroll):

**Vuelta a una sola columna.** "Volveme a poner en la primer columna
los filtros y todos los elementos, hasta la leyenda que está abajo de
los botones... Desarmamos esas dos columnas, no corren más." `_armar_ui`
vuelve al `QHBoxLayout` de siempre: una sola columna (Período,
Localidad, Edificio, Unidad, Porcentaje, Redondear + múltiplo, Simular,
Confirmar, la leyenda de ayuda) a la izquierda de la tabla, cada widget
en su `_ANCHO_CAMPO` de siempre (300px, ya probado sin cortar nada en
la ronda de dos columnas). Orden de foco sin cambios.

**Tabla a la derecha, con scroll horizontal y columnas inmovilizadas.**
"La tabla la ponemos a la derecha de la columna, arranca arriba como
antes. Que sea escroleable en horizontal, no hay manera que entre todo
en la misma pantalla. Que se inmovilice la navegación a partir de
Regular actual, o sea que hasta % diferencial esté todo a la vista,
como inmovilizar columnas en Excel." Dos cambios de fondo:

1. `_ajustar_columnas` deja de redistribuir el sobrante para forzar que
   todo entre sin escrolear (pedido de la ronda anterior, ahora al
   revés) — cada columna va a su ancho natural (contenido + padding);
   si la suma supera el disponible, la tabla escrolea nativamente.
2. Columnas inmovilizadas: mismo mecanismo que `GrillaOperativaWidget.
   activar_filas_y_columnas_fijas` (`app.gui.widgets.grilla_operativa`)
   — un overlay (`self._tabla_fija`, otro `QTableWidget`, hijo de
   `self.tabla`) posicionado encima de las columnas Localidad..%
   diferencial (`_COLUMNAS_FIJAS_AUMENTOS = (0..5)`), sincronizado a
   mano: mismo contenido por fila (`_sincronizar_tabla_fija`, clona
   cada `QTableWidgetItem` — no se puede compartir la misma instancia
   entre dos tablas), mismos anchos de columna, misma visibilidad de
   fila (el filtro de Localidad/Edificio/Unidad oculta filas en
   `self.tabla`, tienen que quedar ocultas también en el overlay), y el
   scroll VERTICAL de las dos sincronizado (`valueChanged.connect`, una
   sola dirección: real → overlay). Simplificado respecto del mecanismo
   de `GrillaOperativaWidget` (que inmoviliza filas Y columnas, con tres
   tablas superpuestas): acá no hace falta inmovilizar ninguna fila
   (alcanza con el encabezado horizontal nativo de Qt, que ya se
   mantiene fijo solo al escrolear VERTICAL — el problema a resolver es
   el eje horizontal), así que una sola tabla de encima alcanza.
   Geometría: `origen_x` sale de `self.tabla.viewport().pos().x()` (así
   se descuenta el ancho del encabezado vertical — números de fila — y
   el borde del frame, que el overlay no tiene) pero la Y arranca en 0
   (no en la Y del viewport), porque el overlay SÍ necesita mostrar su
   propio encabezado horizontal (el real escrolea junto con sus
   columnas al desplazar horizontalmente, no queda fijo solo) —
   confirmado con una captura que el primer intento (Y en el viewport,
   como el mecanismo de `GrillaOperativaWidget`) duplicaba una fila de
   encabezado de más, porque el propio encabezado del overlay ya
   reservaba ese espacio debajo del real. "% diferencial" (la única de
   las seis columnas fijas que se puede clickear para fijar un
   override) sigue funcionando igual desde el overlay: su
   `cellClicked` traduce el índice de columna (0..5) al real de
   `self.tabla` antes de delegarlo al mismo `_al_click_celda` de
   siempre.

**Contenido de tabla: "Consul"/Unidad centralizados.** "Consul" en vez
de "Consultorio" (encabezado) con el contenido centralizado, igual que
"Unidad" — nueva `_celda_centrada_no_editable` (mismo criterio que
`_celda_no_editable`, con `item_centrado` en vez de la alineación
default a la izquierda).

**Anchos desde %general en adelante.** "Ancho de las columnas desde
%general incluído en adelante iguales a %general a como está ahora."
Antes de implementar, se le preguntó a la clienta qué hacer si un
importe largo ("$ 123.456,78") no entra en el ancho angosto de
%general — confirmó: "ancho de %general, pero MAYOR si hace falta"
(el ancho de %general es un PISO común, nunca un tope que trunque un
importe). `_ajustar_columnas` calcula el ancho natural de %general
después del padding de siempre y lo aplica como mínimo a todas las
columnas desde ahí en adelante (`max(ancho_actual, piso)`, Regular
actual/nuevo, Dif. regular, Aislada actual/nuevo, Dif. aislada, y el
botón "Restablecer" — "en adelante" no distingue).

Tests nuevos/actualizados en `tests/test_gui_aumentos.py`:
`test_filtros_y_acciones_vuelven_a_una_sola_columna`/`test_foco_se_
mantiene_igual_tras_volver_a_una_columna` (reemplazan los de la ronda
de dos columnas), `test_tabla_queda_a_la_derecha_de_la_columna_y_
escrolea_en_horizontal` (reemplaza el de "sin escrolear"),
`test_columnas_fijas_muestran_las_mismas_seis_columnas_que_la_tabla_
real`, `test_columnas_fijas_siguen_el_filtro_visual_y_el_scroll_
vertical`, `test_click_en_porcentaje_diferencial_de_la_columna_fija_
abre_el_mismo_dialogo`, `test_unidad_y_consul_quedan_centralizados`,
`test_columnas_desde_general_en_adelante_al_piso_de_general_salvo_que_
necesiten_mas`. Suite completa: 49 passed, sin regresiones en
`test_gui_valores.py`/`test_gui_pantalla_grilla_operativa.py`.

**Corrección: inmovilizar solo hasta "Consul" (no hasta "%
diferencial").** Pedido explícito de la clienta sobre la ronda
anterior: "que quede inmovilizada luego de la columna de 'Consul',
hasta ahi quieto, lo demás se mueve con el escroleo" — "% general" y
"% diferencial" dejan de estar fijas y pasan a escrolear junto con el
resto de la tabla (Regular actual/nuevo, Dif. regular, Aislada
actual/nuevo, Dif. aislada, Restablecer). `_COLUMNAS_FIJAS_AUMENTOS`
pasa de seis a cuatro columnas: `(_COL_LOCALIDAD, _COL_EDIFICIO,
_COL_UNIDAD, _COL_CONSULTORIO)`. El mecanismo de overlay
(`self._tabla_fija`, `_sincronizar_tabla_fija`,
`_actualizar_geometria_tabla_fija`) es el mismo de la ronda anterior,
sin cambios — solo se angostó el conjunto de columnas que clona.

Como ninguna de las cuatro columnas que quedan fijas es clickeable
para editar (a diferencia de "% diferencial", que sí lo era y ahora
escrolea con el resto), se eliminó el passthrough de `cellClicked` del
overlay hacia `_al_click_celda` — ya no hace falta traducir ningún
click desde la tabla fija, porque ningún click en ella dispara nada.

Tests en `tests/test_gui_aumentos.py`:
`test_columnas_fijas_muestran_las_mismas_seis_columnas_que_la_tabla_
real` se renombró y corrigió a
`test_columnas_fijas_muestran_las_mismas_cuatro_columnas_que_la_tabla_
real` (ahora espera `(0, 1, 2, 3)` = Localidad/Edificio/Unidad/Consul).
Se eliminó `test_click_en_porcentaje_diferencial_de_la_columna_fija_
abre_el_mismo_dialogo`: probaba el passthrough de clicks que ya no
existe, porque "% diferencial" dejó de ser una columna fija. Suite
completa de `test_gui_aumentos.py`: 48 passed. Verificado visualmente
con captura offscreen: Localidad/Edificio/Unidad/Consul quedan fijas
al escrolear horizontalmente, "% general" en adelante se desplaza con
el resto de la tabla.


## Aumentos: período fijo no editable + bug real de alerta faltante

Seguimiento de la misma ronda de "Avance de mes: sacar pregunta de aumento +
Procesando + bug del badge de período" (ver `docs/historial/sistema.md`) —
estos dos últimos puntos son sobre la solapa Aumentos, no sobre Panel de
control.


`_PanelAumentos.campo_periodo` (solapa Aumentos) era texto libre: se
podía tipear cualquier período, sin relación con el vigente. Esto
explicaba los tres puntos juntos: el campo no se refrescaba solo al
volver a entrar a la solapa (`showEvent` nunca llamaba `actualizar()`,
solo `reiniciar()`/F5 lo hacía) — avanzar de mes en otra pantalla y
volver a Aumentos seguía mostrando el período viejo; y, al confirmar un
aumento para ese período ya cerrado/posterior, `confirmar_aumento` podía
llegar a `emitir_liquidacion`, que rechaza (`ValueError`) reemitir un
período que ya no es el actual/siguiente (DC-08 §6.2) — la excepción
cortaba `_confirmar` ANTES de la `QMessageBox.information` final, dejando
la sensación de "se aplicó sin ningún cartel" (los valores de consultorio
y el `AumentoAplicado` sí habían quedado escritos, por delante de ese
punto del método).

Fix de raíz, pedido explícito de la clienta ("no se pueden modificar
valores de períodos anteriores o posteriores, solo del mes en el cual
estoy parado"): `campo_periodo` pasa a `setReadOnly(True)` — ya no se
puede tipear otro período, solo se MUESTRA el vigente. Se saca del
`_foco` chain (no tiene sentido tabular a un campo sin nada para
escribir — mismo criterio que `campo_saldo_anterior`/`campo_saldo_actual`
de Liquidación, también readonly y también afuera de su cadena).
`showEvent` ahora llama a `_actualizar_periodo()` (refactor de la línea
que ya tenía `actualizar()`) antes de poner el foco en `combo_localidad`
(el primero de la cadena real) — a diferencia de un filtro elegido a
mano, mostrar el período vigente actualizado en cada entrada a la solapa
no le pisa ninguna decisión al operador (ya no hay nada que decidir ahí).
`_simular`/`_confirmar` dejan de leer `campo_periodo.text()` y usan
`periodo_actual(conn)` directo — con el campo fijo, son lo mismo, pero
así la lógica ya no depende de que el campo visual esté sincronizado.

Como red de protección adicional (el escenario de arriba debería quedar
descartado de por sí con el campo fijo, pero por si el período operativo
avanza mientras la solapa sigue abierta sin volver a mostrarse):
`_confirmar` envuelve el `confirmar_aumento(...)` en `try/except
ValueError`, mostrando `QMessageBox.warning` con el mensaje de la
excepción en vez de dejarla propagarse sin ningún aviso.

Tests nuevos/actualizados: `tests/test_gui_panel_control.py`
(`test_avanzar_mes_avanza_sin_preguntar_por_aumentos` reemplaza los tres
tests viejos de la pregunta de aumentos; `test_avanzar_mes_refresca_el_
badge_de_periodo_sin_cambiar_de_seccion`, con `date.today()` fijado a
mano, mismo criterio que el test de bloqueo de avance adelantado —
`ModoFechaFicticia` no sirve acá porque `periodo_actual` ignora
`PeriodoOperativoActual` mientras esa fecha ficticia está activa; los dos
tests de "vencidos" actualizados a 2 respuestas en vez de 3).
`tests/test_gui_aumentos.py`: `test_campo_periodo_no_es_editable`,
`test_mostrar_de_nuevo_la_solapa_refresca_el_periodo_sin_perder_lo_demas`,
`test_confirmar_aumento_muestra_alerta_si_confirmar_aumento_falla`
(`confirmar_aumento` mockeado para lanzar `ValueError`, confirma el
`QMessageBox.warning`); `test_foco_se_mantiene_igual_tras_volver_a_una_
columna` actualizado (sin `campo_periodo` en la cadena). pyflakes limpio.
Suite conjunta de `test_gui_panel_control.py`/`test_gui_aumentos.py`/
`test_aumentos.py`/`test_avance_mes.py`: 184 passed, 3 failed — los 3
son los ya documentados de `test_avance_mes.py` por el reloj real del
sandbox (ver "Fallos conocidos del sandbox/contenedor" más arriba).

