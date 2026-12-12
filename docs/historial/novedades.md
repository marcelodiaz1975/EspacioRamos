# Historial archivado — Registro de ausencias (Vacaciones, Licencias, Ausencias) y Cargos especiales

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Cargos especiales y Centro de mensajería: se sacan sus "Deshacer..."

Pedido explícito de la clienta al ver las capturas de "Llaves y otros
conceptos" (solapa "Registro de cargos especiales") y de "Grilla y
mensajería" (solapa "Centro de mensajería"): sacar el botón "Deshacer
último movimiento"/"Deshacer última acción" de las dos — mismo criterio
ya aplicado antes en Llaves y en Reservas ("cubría cualquier alta/
edición/baja de esta pantalla, se sacó por completo a pedido explícito
porque no estaba en la lista final de botones que dio la clienta —
pérdida de funcionalidad real, no solo estética"). Acá también se borra
todo el código que solo existía para alimentar ese botón, no solo el
widget.

- **Cargos especiales** (`_PanelCargosEspeciales`, `app/gui/pantallas/
  novedades.py`): se borra el botón, su conexión
  (`clicked.connect(self._deshacer_ultimo)`) y el método `_deshacer_
  ultimo` entero, además de sacarlo de la cadena de foco Enter/Tab
  (pasa de Buscar→Tipo→Concepto→Monto→Período→Crear→Modificar→
  Eliminar→Deshacer a la misma cadena sin el último paso).
  `_bloqueado_por_llave` (el guardarraíl que impide tocar un cargo
  ligado a una llave) se queda intacto — sigue haciendo falta para
  Modificar/Eliminar, que no se tocaron.
- **Centro de mensajería** (`_PanelCentroMensajeria`, `app/gui/
  pantallas/mensajeria.py`): a diferencia de Llaves/Cargos especiales,
  acá "Deshacer última acción" no borraba un solo tipo de registro —
  revertía CUALQUIERA de cuatro acciones distintas (marcar/desmarcar
  "Enviada", generar el texto marrón de "mensaje previo" o el celeste
  de "mensaje aislada"), guardadas en un diccionario `self._ultima_
  accion` que se iba pisando en cada acción mutante. Sacar el botón por
  sí solo hubiera dejado ese diccionario (y todo lo que lo alimentaba)
  como código muerto, así que se borró todo junto: el atributo
  `_ultima_accion`, los cuatro lugares donde se lo pisaba
  (`_al_cambiar_enviada`/`_desmarcar_enviada`/`_marcar_como_enviada`/
  `_generar_y_mostrar`/`_texto_para_boton`) y los tres métodos que solo
  existían para leerlo (`_deshacer_ultima_accion`/`_deshacer_marcar_
  enviada`/`_revertir_bandera_mensajeria`). De paso se sacó el respaldo
  de PDF previo que hacía `_marcar_como_enviada` antes de generar el
  nuevo (leer a memoria el archivo viejo con ese nombre, si existía,
  para poder restaurarlo al deshacer) — sin la opción de deshacer, ese
  respaldo no tenía ningún otro consumidor, así que quedaba leyendo un
  archivo a memoria en cada marcado sin que nada lo usara después.
  Tests borrados en bloque (mismo criterio: eran pruebas de la
  funcionalidad que se retira, no de otra cosa): los ocho de la sección
  "deshacer última acción" al final de `test_gui_mensajeria.py`
  (sin acciones, marcar enviada con/sin PDF previo, restaurar saldo
  actual, violeta restaura plazo extendido, desmarcar enviada, generar
  texto marrón/aislada, y el de "generar texto sin mutación no deja
  nada para deshacer" — este último ya no tiene sentido sin el
  concepto de "última acción" a probar).

## Registro de ausencias: se saca "Deshacer último movimiento" de las
## tres solapas con alta/edición (Vacaciones, Licencias, Ausencias)

Pedido explícito de la clienta, mismo criterio ya aplicado antes en
Llaves, Reservas y Cargos especiales/Centro de mensajería: el botón
"Deshacer último movimiento" cubría cualquier alta/anulación de la
solapa (anulaba la última Vacación/Licencia/Ausencia cargada en todo el
sistema, sin importar el profesional del filtro), y se saca por
completo — no estaba en la lista final de botones que dio la clienta.
"Tipos de licencia" (la cuarta solapa, un catálogo `PantallaCRUD`
anidado) nunca tuvo este botón, no fue parte del pedido.

Se borra, en `_PanelVacaciones`/`_PanelLicencias`/`_PanelAusencias`
(`app/gui/pantallas/novedades.py`) — cada una con su propia
implementación, ninguna compartía estado con otro método salvo
`_cancelar_registro` (que Anular ya usa, se queda intacto): el widget
del botón, su conexión (`clicked.connect(self._deshacer_ultimo)`) y el
método `_deshacer_ultimo` entero. Ninguna de las tres tenía este botón
sumado a su cadena de foco Enter/Tab (`instalar_enter_avanza_foco`
termina en el botón "Crear..." de cada una), así que no hizo falta
tocar ningún `_foco`.

Tests borrados en bloque en `test_gui_novedades.py` (mismo criterio:
eran pruebas de la funcionalidad que se retira, no de otra cosa): los 9
de "deshacer_ultimo_movimiento_{vacaciones,licencia,ausencia}_
{sin_registros_no_falla,anula_la_ultima_sin_importar_filtro,
cancelado_por_usuario_no_borra}". `test_botones_secundarios_de_las_
tres_solapas_son_celestes` (confirma que Modificar/Anular quedan en
`botonSecundario`) pierde su aserción sobre los tres "Deshacer..." y su
docstring, que los mencionaba.

## Novedades: vacaciones/licencias nunca chocan con una aislada ya cargada (auditoría #16, decisión consciente)

Hallazgo de la auditoría (#16): "al cargar una Vacación o Licencia, el
sistema no avisa ni bloquea si ya hay una Reserva Aislada de OTRO
profesional ocupando ese mismo consultorio/horario gracias al lugar que
dejó vacante el profesional ausente". Investigado antes de proponer
nada: `crear_vacacion`/`crear_licencia` en efecto no hacen ningún chequeo
contra `ReservaAislada` — solo `cancelar_vacacion`/`cancelar_licencia` lo
hacen (`aisladas_bloqueadas_por_anulacion`, para impedir anular una
vacación si eso dejaría "huérfana" una aislada que ya ocupó ese lugar).

Confirmado con la clienta que esto no es un hueco: una reserva aislada
SOLO se puede cargar en un consultorio/horario ya liberado por una
vacación/licencia/ausencia existente (`verificar_conflictos_aislada`
exige que el lugar esté libre o vacante) — es decir, el orden real
siempre es "primero se vacía el lugar, después se ocupa". Al CREAR una
vacación/licencia nueva no puede existir todavía ninguna aislada que
dependa de ella (no hay ninguna aislada previa que "choque" con un
vaciado que recién está ocurriendo) — el caso que sí importa (anular una
vacación que una aislada ya está usando) ya está cubierto por el
chequeo que SÍ existe en `cancelar_vacacion`/`cancelar_licencia`.

Hallazgo cerrado sin cambio de código — mismo criterio que otras
decisiones ya documentadas en este archivo (DC-07 §2.5/§3.3, hallazgo
#33): no es un bug, agregar el chequeo sería redundante.

## Registro de ausencias (Vacaciones): combo acotado a reserva activa, cálculo en vivo del período (auditoría #20)

Hallazgo de la auditoría (#20, DC-10 §1.1 F19): "el combo Profesional de
la solapa Vacaciones no se acota a quienes realmente pueden tomar
vacaciones, y no hay ningún cálculo en vivo mientras se eligen las
fechas Desde/Hasta — solo se sabe el impacto real al confirmar". Pedido
explícito de la clienta sobre los dos puntos: "acortá la lista de
alguna manera a que solo se pueda buscar profesionales con reservas
regulares activas. No se pueden cargar vacaciones a quién no tiene
reserva regular. Y sumá el cálculo en vivo, me parece interesante y
útil."

### Combo acotado a reserva regular activa

`_opciones_profesional_vacaciones(conn)` (nueva, `app/gui/pantallas/
novedades.py`) reemplaza, SOLO en `_PanelVacaciones`, el `_opciones_
profesional(self.conn, _CATEGORIAS_TODAS)` genérico que seguían usando
Licencias/Ausencias/Cargos especiales (esas tres pantallas no fueron
parte de este pedido, se quedan igual). Devuelve categoría R/B/E
(`CATEGORIAS_CON_DERECHO_A_VACACIONES`, ya existente) CON una
`ReservaRegular` vigente HOY (mismo criterio de "activa" que `app.
negocio.panel_control._reserva_regular_activa`: `VigenciaInicio <= hoy
AND (VigenciaFin IS NULL OR VigenciaFin >= hoy)`).

Este combo cumple doble función en esta pantalla (elegir a quién
crearle una vacación nueva, Y filtrar el historial de la tabla de
abajo) — acotarlo solo a los elegibles de HOY hubiera dejado sin forma
de filtrar el historial de alguien que ya tiene vacaciones cargadas
pero hoy dejó de reservar regular. Por eso la lista es la UNIÓN de "
elegible hoy" con "ya tiene al menos una `Vacacion` registrada" (un
`OR EXISTS` contra la tabla `Vacacion`, no solo el filtro de reserva
activa) — nadie con historial real desaparece de la lista, aunque ya
no se le pueda cargar una vacación nueva.

### Cálculo en vivo al elegir Desde/Hasta

`simular_vacacion(conn, *, id_profesional, fecha_desde, fecha_hasta)`
(nueva, `app/negocio/vacaciones.py`, devuelve el dataclass `Simulacion
Vacacion`) extrae el cálculo que ya hacía `crear_vacacion` de punta a
punta (valor bonificado, fracción de semana consumida, % de cupo
consumido/restante, la advertencia de "excede el cupo disponible" si
corresponde) SIN llegar a guardar nada — `crear_vacacion` pasa a
delegar en esta función (mismo resultado exacto, confirmado con la
suite completa de `tests/test_vacaciones.py` sin tocarla).

`_PanelVacaciones` suma `self.etiqueta_simulacion_periodo` (un `QLabel`
con `setWordWrap`, ubicado justo debajo de los campos Desde/Hasta, antes
de los tres botones de acción) y `_actualizar_simulacion_periodo`, que
llama a `simular_vacacion` con el profesional/fechas tal cual están
tipeados en ESE momento — conectado a `combo_profesional.
currentIndexChanged` (vía `_profesional_cambio`) y a `campo_desde.
dateChanged`/`campo_hasta.dateChanged` directo, así que se recalcula
sin necesitar ningún botón. Sin profesional elegido, o si `simular_
vacacion` tira `ValueError` (ej. un período que cruza de año), muestra
un guión en vez de romper. También se vuelve a llamar después de Crear/
Anular (el cupo ya consumido cambia, así que la vista previa del mismo
período tiene que reflejarlo).

Tests nuevos en `tests/test_gui_novedades.py`: `test_combo_vacaciones_
solo_incluye_profesionales_con_reserva_regular_activa` (categoría R sin
reserva y categoría sin derecho quedan afuera), `test_combo_vacaciones_
conserva_a_quien_ya_tiene_historial_aunque_hoy_no_califique` (alguien
con una vacación ya cargada sigue en el combo aunque se le cierre la
`ReservaRegular`), `test_simulacion_en_vivo_del_periodo_se_actualiza_al_
cambiar_las_fechas` (guión sin profesional, texto real al elegir
fechas), `test_simulacion_en_vivo_se_recalcula_despues_de_crear_una_
vacacion` (el mismo período muestra un texto distinto después de
confirmar). El test preexistente de "filtra por profesional" se ajustó:
el "otro profesional" que antes era categoría A sin ninguna reserva (ya
no entraría al combo acotado) pasa a ser categoría R con su propia
`ReservaRegular` vigente, preservando la intención original del test
(un profesional elegible sin ninguna vacación cargada muestra la tabla
vacía).

## Registro de ausencias (las cuatro solapas): batch completo (#13.x del documento)

Decimotercera tanda de `v0.11.2026.10`, cerrando la sección "REGISTRO DE
AUSENCIAS". 1.2/1.5/1.7/1.8/1.9/1.10/1.11/1.12/1.13 ya estaban resueltos
desde tandas anteriores en las tres solapas con alta (confirmado leyendo
el código, sin ningún cambio): selector de profesional buscable
(`habilitar_busqueda_profesional`), `excluir_tabla_del_tab` en las tres
tablas, foco visible en combos/checks (regla general de `estilos.py`),
`activar_filas_y_columnas_fijas()`/`reservar_alto_scroll_horizontal()`
en la grilla embebida de las tres, `regenerar_si_corresponde` ya
llamado al crear/cancelar en Vacaciones y Licencias (tanda anterior,
"Vacaciones/Licencias: regenerar..."), `confirmar_datos_antes_de_crear`
ya conectado en Vacaciones/Ausencias, botones secundarios ya
deshabilitados sin selección en Ausencias, día de semana abreviado ya
en `_campo_fecha`, sábado en negro ya aplicado vía
`aplicar_color_sabado_negro` en esa misma fábrica. Lo que faltaba era
puntualmente **1.4** (reset de filtros al volver a la solapa) en las
tres, y un hallazgo de ancho de columna en el catálogo anidado "Tipos
de licencia".

### 1.4 — `reiniciar()` en Vacaciones/Licencias/Ausencias

Mismo hueco exacto ya corregido en Liquidaciones/Pagos: el `showEvent`
de las tres solo reiniciaba el orden de la tabla y refocaba
Profesional, sin devolver ningún campo a su valor de recién construida
— `combo_profesional` quedaba en el profesional que se hubiera elegido
la última vez, `spin_anio`/`campo_desde`/`campo_hasta` en lo que se
hubiera tipeado, etc. Las tres suman `reiniciar()` (llamado desde
`showEvent`, descubrible por F3 vía duck-typing, sin ningún cambio en
`main_window.py`):

- **Vacaciones**: Profesional a "Todos los profesionales", Año
  calendario al actual (`fecha_actual(conn).year`), Desde/Hasta a hoy.
- **Licencias**: Profesional a "Todos los profesionales", Tipo de
  licencia al primero (con su % de bonificación recargado vía
  `_precargar_porcentaje`, ya que `combo_tipo.setCurrentIndex(0)`
  puede no disparar `currentIndexChanged` si ya estaba en esa
  posición), Desde a hoy, Hasta al sentinel "(sin fecha)"
  (`_FECHA_SIN_DATO`, importado de `reservas.py`).
- **Ausencias**: Profesional a "Todos los profesionales", Motivo al
  primero, Desde/Hasta a hoy, "Horario puntual" destildado con su
  horario default (9 a 10).

### Tipos de licencia — columna "Nombre" muy pegada al contenido

Hallazgo real, no puntual de este catálogo: `PantallaCRUD.actualizar()`
(`crud_generico.py`) solo llamaba `resizeColumnsToContents()`, sin
ningún padding extra — a diferencia de `novedades._ajustar_columnas`/
`llaves._ajustar_columnas` (+30px sobre el ancho justo), que sí lo
tienen desde hace tiempo. Con un texto largo en "Nombre" (ej. una
licencia con nombre descriptivo largo), la columna quedaba exactamente
al ancho del texto, sin ningún margen de respiro — se notaba más en
este catálogo anidado (dentro de "Registro de ausencias") que en el
resto, pero el hueco real es compartido por los ~14 catálogos genéricos
que pasan por `PantallaCRUD`.

Corregido de una sola vez en el lugar común: `crud_generico.py` suma
`_PADDING_COLUMNA = 30` y, después de `resizeColumnsToContents()`, le
suma ese padding a cada columna (`setColumnWidth(col, columnWidth(col)
+ _PADDING_COLUMNA)`) — mismo criterio y mismo valor que las otras dos
pantallas armadas a mano, ahora centralizado para que cualquier
catálogo genérico (presente o futuro) quede parejo sin tener que
acordarse de aplicarlo pantalla por pantalla.

Tests nuevos: `tests/test_gui_novedades.py`
(`test_vacaciones_reiniciar_vuelve_filtros_al_default`,
`test_licencias_reiniciar_vuelve_filtros_al_default`,
`test_ausencias_reiniciar_vuelve_filtros_al_default` — las tres
muestran la pantalla de verdad, `pantalla.pestanas.setCurrentWidget(
panel)` para Licencias/Ausencias antes de llamar `reiniciar()`
directo, ya que `setFocus()` sobre un widget oculto no deja
`hasFocus()` en verdadero bajo la plataforma `offscreen`);
`tests/test_catalogos.py`
(`test_tabla_de_catalogo_generico_suma_padding_sobre_el_ancho_justo` —
mide el ancho real del texto más largo con `QFontMetrics` y confirma
que la columna queda por encima de ese ancho justo, no solo igual).
Suite combinada `test_gui_novedades.py`+`test_catalogos.py`+
`test_crud_generico.py`: 190 passed. Suite completa: 2479 passed, sin
regresiones.

## Vacaciones: layout como Reservas regulares

Batch de 4 pedidos explícitos de la clienta sobre `_PanelVacaciones`
(`app/gui/pantallas/novedades.py`), todos con la misma referencia
visual ("como en reservas regulares"). Explícitamente, el mismo
tratamiento se aplica DESPUÉS a Licencias (`_PanelLicencias`), recién
cuando la clienta dé el OK sobre esta ronda — no tocado todavía.

1. **Alineación "pixel 85".** "Que los elementos de las tres columnas
   arranquen en el pixel 85 como en reservas regulares" — mismo
   mecanismo que esa pantalla (`_ALTO_TITULO_COLUMNAS_REGULARES`/
   `_ALTO_BASE_GRUPO_GRILLA` en `reservas.py`), con valores PROPIOS de
   esta pantalla (`_ALTO_TITULO_COLUMNAS_VACACIONES`/`_ALTO_BASE_GRUPO_
   GRILLA_VACACIONES`, ambos en 7/6 — coincidentemente los mismos
   números que Reservas regulares, porque son hechos de chroma de Qt
   — margen de `QVBoxLayout`, colchón de `QGroupBox` — no algo que
   dependa del contenido de cada formulario; medido programáticamente
   contra el panel de Filtros de la grilla igual que esa pantalla, con
   delta 0 confirmado): "Profesional" (columna 1, `form.set
   ContentsMargins`) y "Filtro de localidad"/"Período:" (columnas 2 y
   3, `quitar_marco_panel_filtros`/`fijar_margen_superior_grilla`)
   arrancan a la misma altura.
2. **Sin título "Grilla operativa", grilla ampliada, "Detalle" como en
   Reservas regulares.** `grupo_grilla` pasa de `QGroupBox("Vista
   previa: grilla operativa")` a `QGroupBox()` sin título. Mismo
   tratamiento visual que esa pantalla: `mostrar_leyenda_colores(
   compacta=True)`, `quitar_marco_leyenda_colores(20)` (margen
   explícito — sin él, "Referencias de colores" queda apelmazada con
   la primera fila, mismo bug ya documentado en Reservas regulares/
   aisladas), `fijar_titulo_filtros("")` + `renombrar_etiquetas_
   filtro()`, `quitar_marco_panel_filtros(...)`, `fijar_margen_
   superior_grilla(...)`, `dar_stretch_a_detalle()` y `agregar_espacio_
   antes_de_detalle(8)`.

   **A diferencia de Reservas regulares, NO se llama `limitar_alto_
   grilla`:** esa pantalla la usa para toparle el alto a la grilla
   contra `panel_form` (que ahí es la columna MÁS LARGA de las dos).
   En Vacaciones es al revés — `panel_form` (Profesional/Año/Desde/
   Hasta/3 botones/2 etiquetas de cupo) es más corto que el panel de
   Filtros de la grilla (4 combos de ubicación + Día + Profesional +
   leyenda) — toparla a la altura de `panel_form` apretaba el panel de
   Filtros por debajo de lo que necesita, superponiendo sus propias
   filas entre sí (confirmado con una captura real antes de sacarlo).
   Sin el tope, el splitter deja que la columna más alta (la grilla)
   marque el alto real, y el `addStretch()` de siempre en `panel_form`
   la acompaña sin hueco — más simple que la máquina completa de
   Reservas regulares (`_presupuesto_columna_grilla`/`_ajustar_alto_
   detalle`/reajuste dinámico post-`showEvent`), que resuelve un caso
   de precisión que acá no hace falta.

   **Bug real encontrado con una captura real durante la implementación:**
   mover la tabla de abajo FUERA del `scroll` de arriba (ver punto 3)
   hizo que, por primera vez, `scroll` (splitter+grilla) y `panel_
   tabla` compitieran por el alto de la ventana en `layout_externo`
   — sin un piso explícito, `layout_externo` apretaba `scroll` por
   debajo de lo que su contenido necesita (la columna de la grilla,
   con "Detalle" ya estirado) en vez de reducir primero "Vacaciones
   tomadas" (que tiene su propio scroll nativo de sobra para eso),
   superponiendo la grilla con "Detalle" — confirmado con una captura
   que mostraba "Detalle:" encima de la fila de las 19:00 y
   "Referencias de colores" tachada por la primera fila de la leyenda.
   `scroll.setMinimumHeight(contenido.sizeHint().height())` (un piso
   fijo, calculado una sola vez al construir la pantalla) asegura que
   sea siempre "Vacaciones tomadas" la que cede espacio primero.
3. **Tabla de abajo: ancho y scroll propio.** "A continuación poner la
   tabla, amplia el ancho de las columnas para que se aproveche el
   ancho de la pantalla... Que la tabla sea escroleable" — Desde/
   Hasta/Valor bonificado/Cupo utilizado %/Cupo restante % pasan a
   `QHeaderView.ResizeMode.Stretch` (mismo criterio que Registrar
   pagos/Liquidaciones simuladas), Profesional/Año calendario se
   quedan con su ancho natural + padding de `_ajustar_columnas`
   (sin cambios, sigue siendo compartida con Licencias/Ausencias).
   `panel_tabla` ("Vacaciones tomadas") sale del `scroll` que antes
   envolvía splitter Y tabla juntos (dejando que la PÁGINA entera
   escroleara en vez de la tabla sola) y pasa a vivir directo en
   `layout_externo` con `stretch=1` (mismo criterio que Reservas
   regulares) — necesita su propio `objectName("panelSolapa")`
   (convención "Panel izquierdo gris" de CLAUDE.md) porque ya no
   hereda el tono claro de `contenido`.
4. **Fecha alineada a la derecha.** Desde/Hasta de la tabla pasan de
   `QTableWidgetItem` liso a `item_numero` (mismo helper que ya usan
   los importes).

Tests nuevos en `tests/test_gui_novedades.py`:
`test_vacaciones_fechas_desde_hasta_alineadas_a_la_derecha`,
`test_vacaciones_columnas_desde_hasta_en_adelante_se_estiran_al_ancho_
de_la_pantalla`, `test_vacaciones_grilla_sin_titulo_de_vista_previa`,
`test_vacaciones_tabla_queda_fuera_del_scroll_superior`, `test_
vacaciones_profesional_y_filtro_de_localidad_arrancan_a_la_misma_
altura`. Verificado visualmente con capturas offscreen (incluyendo
el escroleo del panel superior, para confirmar que "Referencias de
colores"/"Detalle" renderizan sin superponerse). Suite completa de
`test_gui_novedades.py`: 107 passed. Suite completa del proyecto:
2978 passed, mismos 10 fallos preexistentes del entorno, sin
regresiones nuevas.

## Vacaciones: grilla fija en "Reservas regulares", sin leyenda ni detalle

Ronda siguiente a la de arriba, sobre la misma solapa. Seis pedidos
explícitos de la clienta, todos sobre `self.grilla` de `_PanelVacaciones`:

1. **Visualización fija en "Reservas regulares".** `self.grilla.
   fijar_modo("regular")` — mismo mecanismo que esa pantalla, bloquea
   el combo "Visualización".
2. **Sin colores salvo el azul oscuro del profesional filtrado, sin
   referencias de colores.** `self.grilla.activar_filtro_exclusivo_
   profesional(True)` — ya existía (pensado justamente para "usos
   vista previa embebidos" como este) y hace exactamente lo pedido:
   deja en blanco cualquier celda que no sea del profesional filtrado.
   La ronda anterior había sumado `mostrar_leyenda_colores(compacta=
   True)` — se saca: sin colores que explicar, no hace falta leyenda
   (default de esta grilla compartida: oculta si no se llama a ese
   método).
3. **Sin cuadro "Detalle" ni su etiqueta.** `self.grilla.extraer_
   detalle()` los saca de `_layout_grilla` (su contenedor de layout
   de siempre) y, como acá no se los reubica en ningún otro lado
   (a diferencia de Reservas aisladas, que sí los reubica), se
   ocultan con `.hide()` — sin esto quedarían flotando, fuera de
   cualquier layout pero igual visibles en su última posición. Quedan
   sin efecto (y se sacan) los dos ajustes de la ronda anterior
   pensados solo para ESE cuadro: `dar_stretch_a_detalle()` y
   `agregar_espacio_antes_de_detalle(8)`.
4. **Mantiene el comportamiento de mostrar días/horarios/consultorios
   del profesional filtrado.** Sin cambios — `_sincronizar_grilla` (la
   misma de siempre) sigue acotando la grilla a los pares (día,
   unidad) donde el profesional elegido tiene una reserva regular
   vigente.
5. **Altura de la grilla fija, igual con "Todos los profesionales" que
   con un profesional elegido.** Investigado: con "Todos" (sin
   profesional puntual), `_sincronizar_grilla` deja la grilla sin
   ningún día/unidad marcado — grilla vacía, alto 0 (atajo explícito
   de `_actualizar_grilla` en `grilla_operativa.py` cuando no hay
   columnas). Con un profesional elegido, la cantidad de FILAS
   (horas de Configuración, `HoraInicioGrilla`/`HoraFinGrilla`) es
   SIEMPRE la misma sin importar cuál — solo cambia el ANCHO (sus
   propios días/consultorios). Se mide una sola vez, al construir la
   pantalla: se fuerza momentáneamente la grilla sin ningún filtro
   (`filtrar_por_unidades(None)`/`filtrar_por_dias(None)`/`filtrar_
   por_pares_unidad_dia(None)` — "todos los días, todas las unidades,
   sin restricción de pares", el mismo sentinel `None` que esos tres
   métodos ya usan para "sin filtro") para que arme sus filas reales,
   se mide `alto_natural_grilla()` (método público ya existente) y se
   fija ese valor con `self.grilla.setMinimumHeight(...)` (API nativa
   de `QWidget`, no hizo falta sumar nada a `grilla_operativa.py`) —
   así la grilla nunca vuelve a colapsar a 0, esté "Todos" seleccionado
   o no. La llamada real a `_sincronizar_grilla()`, más abajo en el
   mismo método, deja el filtro real (vacío con "Todos") sin tocar el
   alto ya fijado.
6. **La tabla arranca más arriba, sigue escroleable.** Consecuencia
   directa de sacar leyenda y detalle: el alto natural de `self.grilla`
   es menor, así que `scroll.setMinimumHeight(contenido.sizeHint().
   height())` (mecanismo de la ronda anterior, sin tocar) termina
   dándole menos alto al panel de arriba y más a "Vacaciones tomadas"
   — sin necesitar ningún cambio nuevo en esa mecánica.

Tests nuevos en `tests/test_gui_novedades.py`:
`test_vacaciones_visualizacion_de_la_grilla_queda_fija_en_regulares`,
`test_vacaciones_solo_azul_oscuro_sin_otros_colores`, `test_vacaciones_
sin_cuadro_de_detalle_ni_etiqueta`, `test_vacaciones_grilla_misma_
altura_con_todos_o_un_profesional`. Verificado visualmente con
capturas offscreen (estado "Todos los profesionales" y con un
profesional elegido, confirmando el mismo alto de grilla — 469px en
ambos casos en el sandbox — y que solo el profesional filtrado queda
en azul oscuro, el resto en blanco). Suite completa de `test_gui_
novedades.py`: 111 passed.

## Licencias y Ausencias por motivos varios: mismo layout que Vacaciones

Pedido explícito de la clienta, ronda siguiente a la de arriba: "Todos
los cambios que te pedí en la solapa de Vacaciones replicalos en estas
solapas" (Licencias y Ausencias por motivos varios) — las dos rondas de
Vacaciones (pixel 85 / grilla ampliada / tabla escroleable, y después
grilla fija en "Reservas regulares" sin leyenda ni detalle) combinadas,
sin pedir nada nuevo propio de estas dos pantallas.

Aplicado tal cual a `_PanelLicencias` y `_PanelAusencias` en
`novedades.py` — mismo patrón, mismos métodos de `GrillaOperativaWidget`
que ya se habían usado en Vacaciones (`fijar_modo("regular")`,
`activar_filtro_exclusivo_profesional(True)`, `fijar_titulo_filtros("")`
+ `renombrar_etiquetas_filtro()`, `quitar_marco_panel_filtros(...)`,
`fijar_margen_superior_grilla(...)`, `extraer_detalle()` + `.hide()` en
los dos widgets, el alto fijo vía filtros en `None` + `alto_natural_
grilla()` + `setMinimumHeight`, `scroll.setMinimumHeight(contenido.
sizeHint().height())`, tabla movida fuera del `scroll` superior con
columnas en modo Stretch desde la segunda en adelante — Licencias:
"Tipo"/"Desde"/"Hasta"/"Bonificación"/"Valor bonificado"; Ausencias:
"Desde"/"Hasta"/"Horario"/"Motivo"/"Origen" — "Profesional" se queda con
su ancho natural en las dos). Fechas Desde/Hasta de ambas tablas pasan
de `QTableWidgetItem` a `item_numero` (alineadas a la derecha, mismo
criterio que Vacaciones).

Las dos constantes de alto que ya usaba Vacaciones para este cálculo
(antes con sufijo `_VACACIONES`) se generalizaron a `_ALTO_TITULO_
COLUMNAS_NOVEDADES`/`_ALTO_BASE_GRUPO_GRILLA_NOVEDADES` porque
describen hechos de "chrome" de Qt que no dependen de qué paneles tenga
cada formulario (margen default de `QVBoxLayout`, padding de borde de
`QGroupBox`) — confirmado empíricamente antes de reusarlas: con los
mismos valores, la grilla de Licencias y la de Ausencias arrancan
exactamente al pixel 85 igual que Vacaciones (ver captura), sin
necesitar un ajuste propio por panel.

Decisión explícita de alcance: NO se tocó el `activar_resalte_
ausencias(True)` propio de Ausencias (pre-existente, de una ronda
anterior sin relación con esta) — sigue resaltando en verde la celda
del profesional filtrado si tiene una ausencia registrada ese día/hora.
No hay conflicto con el nuevo `activar_filtro_exclusivo_profesional
(True)`: ese filtro solo vacía las celdas de OTROS profesionales, nunca
toca las celdas del profesional filtrado (que es justo lo que
resalte_ausencias puede recolorear). `test_panel_ausencias_grilla_
resalta_verde_donde_hay_ausencia` (ronda anterior) sigue pasando sin
cambios.

Tests nuevos en `tests/test_gui_novedades.py` (9 por panel, mismo
criterio que los de Vacaciones de las dos rondas anteriores, adaptados
a las columnas propias de cada tabla):
`test_licencias_fechas_desde_hasta_alineadas_a_la_derecha`,
`test_licencias_columnas_tipo_en_adelante_se_estiran_al_ancho_de_la_
pantalla`, `test_licencias_grilla_sin_titulo_de_vista_previa`,
`test_licencias_tabla_queda_fuera_del_scroll_superior`,
`test_licencias_profesional_y_filtro_de_localidad_arrancan_a_la_misma_
altura`, `test_licencias_visualizacion_de_la_grilla_queda_fija_en_
regulares`, `test_licencias_solo_azul_oscuro_sin_otros_colores`,
`test_licencias_sin_cuadro_de_detalle_ni_etiqueta`, `test_licencias_
grilla_misma_altura_con_todos_o_un_profesional`; y los mismos nueve
para Ausencias (`test_ausencias_...`, mismos nombres con el prefijo
cambiado). Suite completa de `tests/test_gui_novedades.py`: 129
passed (111 + 18 nuevos). Verificado visualmente con capturas offscreen
de ambos paneles (estado "Todos" y con un profesional elegido): mismo
layout que Vacaciones, sin superposición, grilla fija en "Reservas
regulares" con solo el azul oscuro del profesional filtrado, sin
leyenda ni cuadro de detalle, tabla arrancando debajo de la grilla y
escroleable por separado.

## Ausencias por motivos varios: alerta de proceso exitoso al crear

Punto #9.1.9 — faltaba, `_PanelAusencias._crear` (`app/gui/pantallas/
novedades.py`) no mostraba nada al completar el registro (a diferencia
de Vacaciones/Licencias, que sí avisan pero solo cuando hay
advertencias de por medio). Se sumó `QMessageBox.information(...,
"Ausencia cargada con éxito.")`, incondicional, al final de `_crear`.
Test nuevo: `test_crear_ausencia_muestra_alerta_final_de_exito`.

## Cargos especiales: Ajuste/Bonificación con el signo al revés + alerta de éxito

Pedido explícito de la clienta: "el subtipo ajuste obliga a un débito
(importe positivo) en contra del profesional, y el subtipo
bonificación obliga a un crédito a favor del profesional (importe
negativo)" — invierte el pedido original (`_actualizar_tipo_segun_
subtipo`, que tenía Bonificación bloqueada en Débito y Ajuste editable
por defecto en Crédito). Aclaración de la clienta sobre el motivo de
la confusión: el resto del sistema mira Débito/Crédito desde la óptica
del espacio, pero acá tiene más sentido mirarlo desde el impacto en la
cuenta del PROFESIONAL. Arreglado invirtiendo literalmente los roles
de los dos subtipos en `_actualizar_tipo_segun_subtipo` (ahora Ajuste
es el bloqueado en Débito, Bonificación el editable por defecto en
Crédito — Ítem libre no cambia) y en el único otro lugar que
distinguía el subtipo bloqueado (`_modificar_seleccionada`, precarga
del Tipo real guardado). `crear_cargo_especial` (`app/negocio/
pagos.py`) no se tocó — nunca acopló Subtipo a Tipo, solo valida que
el signo del monto sea consistente con el Tipo elegido, sin importar
el Subtipo. De paso, mismo pedido que Ausencias: alerta final de
éxito al cargar el registro (faltaba, igual que en esa otra solapa).
Tests actualizados/nuevos en `tests/test_gui_novedades.py`:
`test_subtipo_ajuste_fuerza_tipo_debito_y_lo_bloquea` (antes era sobre
Bonificación), `test_subtipo_bonificacion_deja_tipo_editable_por_
defecto_credito` (antes era sobre Ajuste), `test_modificar_cargo_
especial_sin_llave_precarga_el_subtipo` (monto pasa a positivo, ya que
ahora prueba Ajuste bloqueado en Débito), `test_crear_cargo_especial_
muestra_alerta_final_de_exito` (nuevo).

## Registro de ausencias: alerta de éxito en las cuatro solapas

Pedido explícito de la clienta sobre Vacaciones/Licencias/Ausencias
(Tipos de licencia ya la tenía: es el catálogo genérico
`PantallaCRUD`, que ya avisa "Registro creado/editado/eliminado con
éxito." sin tocar nada). Dos huecos reales en las otras tres:

- "Crear..." en Vacaciones/Licencias solo avisaba cuando había
  advertencias de por medio (Ausencias ya avisaba siempre, de una
  ronda anterior) — pasa a avisar siempre ("Vacación cargada con
  éxito."/"Licencia cargada con éxito."), sumando las advertencias
  debajo del mensaje cuando las hay, en vez de reemplazarlo.
- "Anular..." (botón `_cancelar`) no avisaba nada en ninguna de las
  tres — se agrega el aviso ("... anulada con éxito.") solo en el
  método del botón, no en `_cancelar_registro` (el helper compartido
  con "Modificar...", que primero anula y recién después deja el
  formulario precargado para dar de alta la versión corregida —
  avisar ahí sería prematuro, la alerta de éxito real de un
  "Modificar" llega sola al tocar "Crear..." después).

Tests nuevos en `tests/test_gui_novedades.py`:
`test_crear_vacacion_muestra_alerta_final_de_exito`,
`test_anular_vacacion_muestra_alerta_final_de_exito`,
`test_crear_licencia_muestra_alerta_final_de_exito`,
`test_anular_licencia_muestra_alerta_final_de_exito`,
`test_anular_ausencia_muestra_alerta_final_de_exito`.

## Vacaciones: orden por defecto Año calendario → Desde → Hasta → Código de profesional

Pedido explícito de la clienta: "que la tabla esté ordenada primero por
'Año calendario' de menor a mayor, luego por 'Desde', luego por
'Hasta', luego por Código de profesional." `_PanelVacaciones.actualizar`
(`app/gui/pantallas/novedades.py`) ordenaba antes por código de
profesional primero y Desde como único desempate — se invierte la
prioridad completa: la clave de orden pasa a ser `(FechaDesde[:4],
FechaDesde, FechaHasta, clave_orden_codigo(...))`. "Año calendario" es
literalmente el año de `FechaDesde` (mismo valor que ya muestra esa
columna en la tabla, `r["FechaDesde"][:4]`), así que ordenar por
`FechaDesde` completo ya alcanza para los dos primeros criterios a la
vez — se deja igual el año explícito como primer elemento de la tupla
para que la intención quede clara en el código, aunque sea redundante
hoy. El orden por click en un encabezado (`OrdenTabla`) no se toca —
sigue aplicándose DESPUÉS como un `sort` estable adicional, este orden
de base solo cambia el desempate entre filas iguales en esa columna.

Test nuevo en `tests/test_gui_novedades.py`:
`test_vacaciones_orden_por_defecto_anio_desde_hasta_codigo` — arma dos
profesionales (R1/R2, insertados a propósito en el orden inverso al que
tienen que terminar en la tabla) y vacaciones fuera de orden cubriendo
los cuatro niveles de desempate (años distintos, mismo Desde con Hasta
distinto, mismo Desde Y Hasta con código distinto). Suite completa de
`test_gui_novedades.py`: 144 passed.

## Tipos de licencia: un alta nueva no se veía en Licencias sin reiniciar todo el programa

Bug real reportado por la clienta:

> "Cree un nuevo tipo de licencia, y tuve que salir del programa y
> volver a ingresar para que pueda usar ese concepto para registrar
> con un profesional."

Investigado antes de tocar nada: `_PanelLicencias.combo_tipo`
(`app/gui/pantallas/novedades.py`, solapa "Licencias" de "Registro de
ausencias") armaba el combo "Tipo de licencia" leyendo el catálogo
`TipoLicencia` UNA sola vez, en `_armar_ui` (al construir la
pantalla) — a diferencia de `combo_profesional`, que ya tenía su
propio `_cargar_combo_profesional()` recargado en cada `reiniciar()`
(volver a entrar a la solapa o F5, ver bug análogo ya resuelto en
rondas anteriores para Vacaciones/Licencias/Ausencias/Cargos
especiales). Como `_PanelLicencias` es una instancia única que vive
toda la sesión (no se reconstruye al cambiar de solapa), un alta nueva
en el catálogo "Tipos de licencia" (otra pantalla) nunca se reflejaba
en este combo hasta reiniciar TODO el programa.

`_cargar_combo_tipo()`, nueva, mismo patrón que `_cargar_combo_
profesional` (`blockSignals` para no disparar `_tipo_cambio` por cada
ítem agregado al repoblar) — se llama tanto en `_armar_ui` (reemplaza
el loop inline que armaba el combo una sola vez) como en
`reiniciar()`, justo antes de `combo_tipo.setCurrentIndex(0)`. Con
esto, un Tipo de licencia nuevo ya aparece con solo volver a entrar a
la solapa "Licencias" (o F5) — no hace falta reiniciar el programa.

Test nuevo en `tests/test_gui_novedades.py`:
`test_licencias_combo_tipo_se_actualiza_al_volver_a_la_solapa` (crea
un Tipo de licencia nuevo con el panel ya construido, dispara
`showEvent` y confirma que aparece en el combo) — mismo criterio que
`test_licencias_combo_profesional_se_actualiza_al_volver_a_la_solapa`,
ya existente para el caso análogo de profesionales. pyflakes limpio en
`app/gui/pantallas/novedades.py` y el archivo de test. Suite conjunta
de `tests/test_gui_novedades.py`/`tests/test_licencias.py`: 158
passed.


## Vacaciones: selector de fecha arranca en 1/1 del año que viene (o hoy) + recalcular si cambia la reserva regular

Tres pedidos de la clienta sobre `_PanelVacaciones` (`app/gui/pantallas/
novedades.py`) y el modelo de negocio de `vacaciones.py`:

> "Si yo estoy parado en diciembre, y tengo que cargar vacaciones para
> 2027, quiero que el selector de fecha arranque seteado en el 1/1/27.
> Si ya llegaramos a estar en el 2027, que ese selector arranque en el
> día de la fecha real. Si yo tengo a un profesional que me confirmó
> vacaciones ahora para enero, las registro, si luego ese profesional
> me modifica la reserva, el sistema debe detectar que hay vacaciones
> agendadas y debe rehacer el cálculo de las mismas en base a la
> reserva vigente al período de vacaciones."

### 1-2. Desde/Hasta arrancan en 1/1 del año elegido si es futuro, en hoy si es el actual

`campo_desde`/`campo_hasta` arrancaban siempre en el día de hoy, sin
importar qué "Año calendario a imputar" (`spin_anio`, admite cualquier
año, "para consultar años anteriores o cargar por adelantado el que
viene") estuviera elegido — cargar vacaciones de 2027 parado en
diciembre de 2026 los dejaba en una fecha de 2026, que ni siquiera
entra en el año que se está imputando.

`_actualizar_fecha_default_por_anio` (nueva): si el año elegido es
POSTERIOR al año de `fecha_actual(conn).year`, el default pasa a ser el
1/1 de ESE año; si es el año en curso (el caso de siempre), sigue
siendo hoy. Se llama desde `reiniciar()` (entrada a la solapa/F5 —
siempre resuelve a "hoy", porque ahí el año recién se acaba de resetear
al actual) y desde `_anio_cambio()` (cuando el operador cambia el año a
mano — el único momento en que puede resolver a un 1/1 futuro).

Tests nuevos en `tests/test_gui_novedades.py`:
`test_fecha_default_vacaciones_arranca_en_hoy_cuando_el_anio_es_el_actual`,
`test_fecha_default_vacaciones_salta_al_1_de_enero_si_se_elige_un_anio_futuro`,
`test_fecha_default_vacaciones_vuelve_a_hoy_si_se_corrige_el_anio_al_actual`.

### 3. Modificar la reserva regular después de agendar una vacación dejaba sus valores congelados y desactualizados

`crear_vacacion` (`app/negocio/vacaciones.py`) congela
`ValorSemanalAlMomentoDelRegistro`/`ValorBonificado`/`FraccionSemana
Consumida`/los dos `Cupo*Porcentaje` en base a la reserva regular
VIGENTE AL MOMENTO DE REGISTRAR la vacación (`fecha_actual(conn)`, "hoy").
Si el profesional modifica después esa reserva (otro horario, otro
día) para un período que incluye o es posterior a una vacación ya
agendada, esos valores quedan leyendo una reserva que ya no corre más
— nada los recalculaba.

`simular_vacacion` suma dos parámetros nuevos, ambos con default que
preserva el comportamiento de siempre (`crear_vacacion` no los pasa):
`fecha_referencia_horas` (qué fecha usar para "reserva vigente" al
calcular horas semanales/valor semanal — default "hoy", pero
`recalcular_vacacion` pasa el FechaDesde de la propia vacación, "la
reserva vigente al período de vacaciones" tal cual lo pidió la
clienta) y `excluir_id_vacacion` (para que el cupo "ya consumido" del
año no cuente la fracción que esta misma vacación ya tenía guardada —
si no, se duplicaría al recalcular). `_semanas_consumidas_en_anio` 
suma el mismo parámetro de exclusión.

`recalcular_vacacion(conn, id_vacacion)` (nueva): repite el cálculo de
`simular_vacacion` para una vacación YA EXISTENTE con esos dos
parámetros, y graba el resultado sobre la misma fila (sin tocar
FechaDesde/FechaHasta). `recalcular_vacaciones_profesional(conn,
id_profesional)` (nueva): recalcula todas las vacaciones "agendadas"
de ese profesional —`FechaHasta >= fecha_actual(conn)`, una vacación ya
terminada no se toca, ya se usó para liquidar un período cerrado— en
orden cronológico (para que el cupo "ya consumido" que ve cada una ya
refleje el recálculo de las anteriores del mismo año).

Se llama desde `_PanelReservasRegulares._modificar_seleccionada`
(`app/gui/pantallas/reservas.py`), justo después de que
`modificar_reserva_regular` se aplica con éxito — "si luego ese
profesional me modifica la reserva" es específicamente el botón
"Modificar reserva" de Reservas regulares, no se tocó el camino de
Crear/Eliminar.

Tests nuevos en `tests/test_vacaciones.py`:
`test_recalcular_vacacion_refleja_la_reserva_modificada_despues_de_registrarla`,
`test_recalcular_vacaciones_profesional_solo_toca_las_que_no_terminaron`,
`test_recalcular_vacacion_no_duplica_su_propia_fraccion_en_el_cupo`. Test
nuevo en `tests/test_gui_reservas.py`:
`test_modificar_reserva_regular_recalcula_las_vacaciones_agendadas_del_profesional`
(crea una reserva Lunes 1hs, agenda una vacación a futuro sobre ese
Lunes, modifica la reserva a 3hs vía "Modificar reserva", confirma que
el `ValorBonificado` de la vacación ya agendada pasa a reflejar las
3hs nuevas).

pyflakes limpio en `app/gui/pantallas/novedades.py`,
`app/gui/pantallas/reservas.py`, `app/negocio/vacaciones.py` y los tres
archivos de test tocados. Suite conjunta de `test_vacaciones.py`/
`test_gui_novedades.py`/`test_gui_reservas.py`/`test_liquidaciones.py`/
`test_reservas.py`: ver corrida final antes de este commit.


## Montos: bug real — tipear el decimal con "." en vez de "," lo multiplicaba por 100

Bug real reportado por la clienta sobre "Monto" de Cargos especiales:

> "Cuando pongo en monto el número con el punto con decimales no me lo
> toma, si con coma, tiene que ser con punto."

Investigado: `spin_monto` (`_PanelCargosEspeciales`, `app/gui/pantallas/
novedades.py`) era un `QDoubleSpinBox` plano, sin ningún parseo propio —
Qt resuelve el separador decimal de lo tipeado según el locale del
sistema operativo donde corre la instalación. Confirmado con un repro
forzando el locale a español/argentino (`QLocale`, decimal en ","): "." se
lee como separador de MILES, no como decimal — tipear "150.50" quedaba
en 15050 (el monto multiplicado por 100), silenciosamente, sin ningún
error. Con el locale "C" del sandbox (decimal en ".") el mismo caso no
reproduce, por eso no se había detectado antes.

**Bug más amplio de lo reportado:** `_SpinMonto`/`_SpinMoneda`
(duplicadas en `reservas.py`/`pagos.py`/`configuracion.py` — el widget
de moneda "$ 1.234,56" que usan Reserva extraordinaria, Registrar pagos,
Llaves y los campos de moneda de Configuración general) tenían la
MISMA falla por otra vía: su propio `valueFromText` hacía `texto.
replace(".", "").replace(",", ".")` sin condición — asumía siempre "."
de miles y "," de decimal, así que un "." tipeado como decimal (ej.
"150.50") se leía igual mal (15050), con o sin el locale del sistema de
por medio. Mismo bug, en más pantallas de las que reportó la clienta.

**Fix, de alcance general** (mismo criterio que toda convención subida
a `estilos.py`: un bug confirmado en una pantalla que se repite en otras
se arregla en el mecanismo compartido, no pantalla por pantalla):
`parsear_moneda(texto)` nueva en `app/negocio/formato.py` (inverso de
`formatear_moneda`) — acepta "," O "." como decimal sin ambigüedad: el
separador decimal es el ÚLTIMO "," o "." tipeado, siempre que tenga 1 o
2 dígitos después (ningún monto real tiene 3 o más decimales); un único
separador seguido de 3 dígitos (ej. "1.234") se interpreta como de
miles, no como decimal. Soporta además "$"/"-$" (lo que ya antepone
`formatear_moneda` al re-editar un valor cargado).

Aplicado a:
- `_SpinMonto`/`_SpinMoneda` (`reservas.py`/`pagos.py`/`configuracion.
  py`): `valueFromText` pasa a delegar en `parsear_moneda` en vez de su
  propio reemplazo de caracteres.
- `_SpinImporteControlPagos` (`control_pagos.py`): tenía su PROPIO
  override puntual para aceptar "." además de "," (pedido explícito de
  la clienta en una ronda anterior, solo para los campos "Importe" de
  Control de pagos) — queda redundante una vez que `_SpinMonto` ya
  acepta los dos en todo el sistema, así que se sacó (la clase se deja,
  vacía, por si hace falta volver a diferenciarla).
- `SpinMontoSimple` (nueva, `app/gui/widgets/spin_monto.py`): mismo
  parseo (`parsear_moneda`), pero sin la presentación completa de moneda
  de `_SpinMonto` (sin "$", sin separador de miles en pantalla) — para
  los campos de monto que ya se mostraban "pelados" con un
  `QDoubleSpinBox` plano antes de esta ronda y la clienta no pidió
  cambiarles el formato visual, solo la aceptación del ".". Reemplaza al
  `QDoubleSpinBox` plano en los 5 campos de monto reales del sistema que
  lo usaban: `spin_monto` de Cargos especiales (el reportado),
  `spin_monto` de `_DialogoRefinanciarPlan` y de `_PanelPlanesPago`
  ("Monto a refinanciar", `pagos.py`), `spin_saldo` de
  `_DialogoAjustarSaldo` (Reinicio de prueba) y `spin_valor_maximo`
  ("Valor máximo por hora regular", Oferta de consultorios). Otros
  `QDoubleSpinBox` planos del sistema (porcentajes, horas, MB) no son
  montos y no comparten este bug — no se tocaron.

Tests nuevos: `tests/test_formato.py` (`test_parsear_moneda_acepta_
punto_como_decimal`, el caso real reportado, más coma, separador de
miles con cada decimal, un solo separador con 3 dígitos → de miles,
negativo con formato moneda completo, vacío); `tests/test_gui_novedades.
py` (`test_spin_monto_de_cargo_especial_acepta_punto_como_decimal`);
`tests/test_gui_pagos.py` (`test_spin_monto_refinanciar_y_planes_pago_
aceptan_punto_como_decimal`); `tests/test_gui_reinicio_prueba.py`
(`test_dialogo_ajustar_saldo_acepta_punto_como_decimal`); `tests/
test_gui_oferta.py` (`test_spin_valor_maximo_acepta_punto_como_
decimal`). Los tests de `_SpinImporteControlPagos` preexistentes
(`tests/test_gui_control_pagos.py`, acepta "1500.50"/"1500,50") siguen
pasando igual, ahora heredados de `_SpinMonto` en vez de su propio
override.

pyflakes limpio en `app/negocio/formato.py`, `app/gui/widgets/spin_
monto.py` (nuevo), `app/gui/pantallas/reservas.py`/`pagos.py`/
`configuracion.py`/`control_pagos.py`/`novedades.py`/`oferta.py`/
`reinicio_prueba.py` y los cinco archivos de test tocados. Suite
conjunta de `test_formato.py`/`test_gui_novedades.py`/`test_gui_pagos.
py`/`test_gui_reinicio_prueba.py`/`test_gui_oferta.py`/`test_gui_
control_pagos.py`/`test_gui_configuracion.py`/`test_gui_llaves.py`/
`test_gui_reservas.py`/`test_control_pagos.py`/`test_reinicio_prueba.
py`/`test_pagos.py`: 855 passed, 3 failed — los 3 son los ya
documentados de calibración de fuentes del sandbox (`test_gui_oferta.
py`/`test_gui_reservas.py`, ver "Fallos conocidos del sandbox/
contenedor" más arriba), ajenos a esta ronda.


## Registro de ausencias/Cargos especiales: cartel al tocar "Modificar" avisando que anuló y precargó el formulario

Pedido de la clienta sobre Cargos especiales:

> "Modificar cargo espacial lo elimina, no abre cuadro de diálogo para
> modificar algún registro."

Y sobre Licencias:

> "El botón modificar reserva elimina la reserva, eso debe pasar en
> todas las solapas del registro de ausencias, corroborar."

Investigado antes de tocar nada: el mecanismo de "Modificar" en las
cuatro solapas (Vacaciones/Licencias/Ausencias/Cargos especiales) es el
MISMO, intencional, desde varias rondas atrás (documentado más arriba
en este mismo archivo y en `docs/historial/novedades.md`) — anula el
registro seleccionado y precarga el formulario de arriba con sus datos
para dar de alta la versión corregida, nunca abrió un cuadro de diálogo
aparte en ninguna de las cuatro. El hueco real: no mostraba NINGÚN
cartel en el momento de tocar "Modificar" (el aviso de éxito real llega
recién al volver a tocar "Crear...", de una ronda anterior que
documentaba explícitamente por qué no se avisaba antes: "avisar ahí
sería prematuro") — sin mirar que el formulario se completó solo, da la
sensación de que el botón "solo borró" el registro.

Confirmado con la clienta (`AskUserQuestion`, antes de tocar código):
de las tres opciones (agregar un cartel al anular, cambiar a un diálogo
modal, dejarlo como está) elige la primera — mantener el mecanismo
actual, sumando el aviso que faltaba.

**Fix:** cada uno de los cuatro `_modificar_seleccionada` (`app/gui/
pantallas/novedades.py`) agrega, después de precargar el formulario, un
`QMessageBox.information` nuevo (mismo título que ya usaba el método,
"Modificar {vacaciones/licencia/ausencia/cargo especial}") con el texto
"{Vacación/Licencia/Ausencia/Cargo especial} anulad{a/o}. Corregí los
datos en el formulario y volvé a tocar '{Crear.../Cargar...}' para
confirmar los cambios." — ningún cambio en la lógica de datos (anular +
precargar sigue igual), solo el cartel nuevo al final de cada método.

Tests nuevos en `tests/test_gui_novedades.py`:
`test_modificar_vacacion_avisa_que_se_anulo_para_corregir_y_reconfirmar`,
`test_modificar_licencia_avisa_que_se_anulo_para_corregir_y_reconfirmar`,
`test_modificar_ausencia_avisa_que_se_anulo_para_corregir_y_reconfirmar`,
`test_modificar_cargo_especial_avisa_que_se_anulo_para_corregir_y_
reconfirmar` (cada uno monkeypatchea `QMessageBox.information` para
capturar el texto, en vez de usar el default no-op de la fixture
`_sin_dialogos_modales`, y confirma que aparece exactamente un cartel
con "anulad{a/o}" en el texto). pyflakes limpio en `app/gui/pantallas/
novedades.py` y el archivo de test. Suite de `test_gui_novedades.py`:
153 passed. Suite conjunta de `test_vacaciones.py`/`test_licencias.py`/
`test_ausencias.py`/`test_pagos.py`/`test_liquidaciones.py`: 176
passed, sin fallos nuevos.


## Licencias: selector de año en Hasta — ya estaba resuelto

Pedido de la clienta:

> "El botón modificar reserva elimina la reserva, eso debe pasar en
> todas las solapas del registro de ausencias, corroborar. El selector
> de año en hasta que esté por defecto en el año en curso del mes en
> donde estoy parado virtualmente."

Investigado antes de tocar nada: el campo "Hasta" de Licencias arranca
en el sentinel `_FECHA_SIN_DATO` (`QDate(2000, 1, 1)`, "(sin fecha)") —
el hallazgo real de la clienta que esto describe ("el selector de
fecha hasta... me lleva al año 2000") ya se investigó y arregló en una
ronda anterior: `_instalar_calendario_arranca_hoy`/
`_FiltroCalendarioArrancaHoy` (`app/gui/pantallas/reservas.py`, ya
importado en `novedades.py` para Licencias) re-paginea el popup del
calendario a `fecha_actual(conn).year`/`.month` — "hoy operativo", el
mes del período virtual en donde está parado el operador, no el año
real del sentinel ni siquiera la fecha real del sistema si hay un
avance de mes adelantado de por medio — mientras el campo siga en
"(sin fecha)", sin tocar su valor real. Ya hay un test que confirma
exactamente esta garantía: `test_licencias_hasta_calendario_arranca_
hoy_mientras_este_en_sin_fecha` (`tests/test_gui_novedades.py`). No
hacía falta ningún cambio de código — este pedido coincide exactamente
con ese fix ya cerrado.


## Vacaciones/Licencias: agendar para un mes futuro no tiene que regenerar la liquidación del período en curso

Bug real reportado por la clienta:

> "Parado en diciembre agendé unas vacaciones a R49 Yazmin para enero,
> me puso a la liquidación en el centro de mensajería como para mandar
> en amarillo. No tendría que haber tocado eso."

Investigado: `_PanelVacaciones._crear`/`_cancelar_registro` y
`_PanelLicencias._crear`/`_cancelar_registro` (`app/gui/pantallas/
novedades.py`) llamaban a `regenerar_si_corresponde(..., periodo=
periodo_actual(conn))` SIEMPRE, sin mirar si la vacación/licencia
recién creada o anulada caía dentro del período en curso — y
`regenerar_si_corresponde` siempre regenera (deja "no enviada") cuando
se la llama, sin comparar contra nada (ese es justamente su trabajo
para los casos en que sí corresponde). Una vacación agendada para un
mes FUTURO no afecta en nada el cálculo del período en curso
(`_prorratear_valor_bonificado` daría 0 de por sí, por no solaparse los
rangos), así que regenerar esa liquidación era un no-op económico que
de todas formas la dejaba "no enviada" — el síntoma exacto reportado.

**Fix:** `_rango_afecta_periodo_actual(conn, fecha_desde, fecha_hasta)`
nueva (`novedades.py`) — mismo criterio de intersección de rangos que
`liquidaciones._prorratear_valor_bonificado`, aplicado ANTES de llamar
a `regenerar_si_corresponde` en los cuatro call sites (Vacaciones
Crear/Anular, Licencias Crear/Anular) — si no hay intersección con el
mes del período operativo vigente, ni se regenera ni se vuelve a
marcar "no enviada". `fecha_hasta=None` (licencia sin fecha de fin)
se trata como abierta hacia adelante.

Tests nuevos: `tests/test_gui_novedades.py`
(`test_crear_vacacion_de_mes_futuro_no_regenera_liquidacion_del_
periodo_actual`, el caso real de R49 Yazmin; `test_crear_licencia_de_
mes_futuro_no_regenera_liquidacion_del_periodo_actual`, mismo criterio
para Licencias). Los dos tests preexistentes `test_crear_vacacion_
regenera_liquidacion_enviada`/`test_crear_licencia_regenera_
liquidacion_enviada` tenían las fechas hardcodeadas a "2026-09" (ya no
coincide con `periodo_actual(conn)` en el sandbox actual, dependencia
del reloj real ya documentada en otros archivos) — se corrigen para
derivar las fechas de `periodo_actual(conn)` en vez de un literal fijo,
sin cambiar la garantía que prueban. pyflakes limpio en `app/gui/
pantallas/novedades.py` y el archivo de test. Suite de `test_gui_
novedades.py`: 157 passed.


## Vacaciones: el valor de un consultorio ya no queda congelado para una vacación agendada a futuro

Aclaración explícita de la clienta, cargando vacaciones para el año
que viene:

> "Estoy cargando vacaciones para el año que viene, al final de cada
> registro, si excede el cupo sale un alerta avisando que x cantidad se
> va a cobrar normalmente. Esa x cantidad es a ese momento, no se
> tiene que congelar el valor ya que puede haber cambios en los
> valores de los consultorios para el momento de las vacaciones, por
> las dudas te hago esta aclaración, y aplica a cuando excede el cupo
> y cuando no también."

Investigado: `crear_vacacion` (`app/negocio/vacaciones.py`) congela
`ValorSemanalAlMomentoDelRegistro`/`ValorBonificado` (y los derivados
del cupo) contra la reserva/tarifa VIGENTE al momento de cargar la
vacación — ya existía `recalcular_vacaciones_profesional` (ronda
anterior) para el caso de "el profesional modifica su reserva regular
después de agendar una vacación", enganchado desde "Modificar reserva"
en `reservas.py`. Pero faltaba el caso que describe la clienta: si lo
que cambia es el VALOR del consultorio (`Consultorio.
ValorHoraRegularActual`), nada volvía a tocar las vacaciones ya
agendadas — mismo gap que ya se había encontrado y resuelto para las
reservas aisladas agendadas (`recalcular_valor_aisladas_agendadas`,
`app.negocio.aumentos`) pero nunca para vacaciones. Confirmado que
`ValorHoraRegularActual` solo cambia desde DOS lugares del código:
`aumentos.confirmar_aumento` (un aumento general) y la edición directa
del campo en el catálogo "Consultorios" (`PantallaCRUD`/
`_al_actualizar_consultorio`).

**Fix:** `recalcular_vacaciones_consultorio(conn, id_consultorio)`
nueva (`app/negocio/vacaciones.py`) — recalcula toda vacación agendada
de cualquier profesional con una `ReservaRegular` en ese consultorio
(reusa `recalcular_vacaciones_profesional` ya existente, uno por
profesional). Enganchada en los dos lugares que tocan el valor:
`confirmar_aumento` (justo al lado de `recalcular_valor_aisladas_
agendadas`, mismo criterio) y `_al_actualizar_consultorio`
(`app/gui/pantallas/catalogos.py`, solo si `ValorHoraRegularActual`
realmente cambió respecto al registro anterior). Con esto, el "x
cantidad" del alerta de cupo excedido —y el `ValorBonificado` en
general, exceda o no el cupo, como pidió la clienta ("aplica a cuando
excede el cupo y cuando no también")— ya no queda congelado con el
valor de hoy: si el consultorio cambia de tarifa antes de que la
vacación realmente ocurra, se recalcula solo con la tarifa nueva.

Pendiente, no resuelto en esta ronda (gap pre-existente, no pedido
explícitamente): Licencias tiene el mismo mecanismo de congelamiento
(`ValorBonificado`, "mismo criterio que vacaciones" según su propio
docstring) pero ni siquiera tiene el recálculo por cambio de RESERVA
que Vacaciones ya tenía desde antes — no existe ningún `recalcular_
licencia`/`recalcular_licencias_profesional`. Si la clienta lo pide,
es una ronda aparte (crear esas funciones desde cero y engancharlas en
los mismos tres lugares: modificar reserva, aumento, edición de
catálogo).

Tests nuevos: `tests/test_vacaciones.py`
(`test_recalcular_vacaciones_consultorio_refleja_el_valor_hora_nuevo`,
`test_recalcular_vacaciones_consultorio_no_toca_profesionales_de_otro_
consultorio`); `tests/test_aumentos.py`
(`test_confirmar_aumento_recalcula_vacaciones_agendadas_del_
consultorio`); `tests/test_catalogos.py`
(`test_editar_valor_hora_regular_consultorio_recalcula_vacaciones_
agendadas`). pyflakes limpio en los tres archivos de `app/` tocados
(`app/negocio/vacaciones.py`, `app/negocio/aumentos.py`, `app/gui/
pantallas/catalogos.py`) + los tres archivos de test. Suite de
`test_vacaciones.py`/`test_aumentos.py`/`test_gui_aumentos.py`/`test_
catalogos.py`/`test_gui_novedades.py`/`test_reservas.py`: 423 passed.


## Licencias/Aisladas: mismo criterio de "no congelar" que Vacaciones + Facturas para emitir (Acumular/Importe/F5) + foco visible en "Aceptar" de Control de pagos

Respuesta de la clienta sobre el gap pendiente de la ronda anterior
(Licencias sin ningún recálculo, ni siquiera por cambio de reserva):

> "Si, hace lo mismo para licencias y para todo lo que hoy por hoy
> congele un valor para el futuro. Lo que siempre cuenta es el valor
> al momento del evento, ya sea vacación, licencia, hora aisalada,
> etc.
>
> Formulario 'Facturación mensual' - Solapa 'Facturas para emitir'
> * Conforme con el cambio a doble alto de las filas, está mucho mas
>   legible
> * Redistribuímos un poco los botones y cerramos la tarea.
> * La etiqueta del botón 'X' cambiala a 'Acumular'
> * Abajo del botón 'Concepto' agregame uno que diga 'Importe' con el
>   símbolo de copiar también adelante como en los otros botones. Al
>   presionar ahi me copia el importe en números, sin signo de moneda
>   ni separadores de miles"

Seguido, en el mismo hilo: "Agregame a las tareas, a presionar F5 en
'Facturas para emitir' que esté seleccionado el período anterior, no
el actual."

Y, sobre "Carga y control" (Control de pagos): "que el foco de N°
Transacción pase por el botón 'Subir comprobante de pago' antes de
llegar al botón 'Aceptar', y que cuando esté en el botón 'Aceptar' se
visualice de alguna manera que está haciendo foco en él."

**Licencias: recálculo completo, mismo patrón que Vacaciones.**
Investigado antes de escribir código: exactamente tres columnas del
esquema representan "un valor congelado para un evento futuro" —
`ReservaAislada.ValorHoraAlMomentoDeLaReserva`, `Vacacion.
ValorSemanalAlMomentoDelRegistro`, `Licencia.ValorSemanalAlMomentoDel
Registro` (más el propio `ValorBonificado` de cada una) — y tres
caminos distintos pueden cambiar el valor hora de un consultorio
(modificar una reserva regular, un aumento, o editar el catálogo
"Consultorios" directo). `app/negocio/licencias.py` se reescribe:
`simular_licencia(conn, *, id_profesional, id_tipo_licencia,
fecha_desde, fecha_hasta, porcentaje_bonificacion=None,
fecha_referencia_horas=None)` nueva (`SimulacionLicencia`, dataclass)
extrae TODO el cálculo que antes vivía inline en `crear_licencia`
(validación de tipo/duración máxima, `horas_semanales_vigentes`/
`obtener_porcentaje_descuento`/`calcular_valor_semanal_regular` —
ahora contra `fecha_referencia_horas`, no siempre "hoy") —
`crear_licencia` pasa a ser un wrapper fino sobre esta función que
persiste el resultado. `recalcular_licencia(conn, id_licencia)` nueva
vuelve a simular con `fecha_referencia_horas=licencia["FechaDesde"]` y
actualiza solo `ValorSemanalAlMomentoDelRegistro`/`ValorBonificado`,
sin tocar fechas/porcentaje. `recalcular_licencias_profesional(conn,
id_profesional)` recalcula toda Licencia "agendada" (`FechaHasta >=
fecha_actual(conn)`) de ese profesional — a diferencia de Vacaciones,
Licencias NO tiene cupo anual, así que no hace falta ningún orden
cronológico ni exclusión de la propia fila al recalcular (docstring
propio del módulo ya lo aclaraba: "A diferencia de vacaciones no hay
cupo anual"). `recalcular_licencias_consultorio(conn, id_consultorio)`
reusa el helper nuevo compartido `ids_profesional_con_reserva_en_
consultorio(conn, id_consultorio)` (`app/negocio/valores.py`,
factorizado de la SQL que antes vivía duplicada inline en
`vacaciones.recalcular_vacaciones_consultorio`, ahora reusada por los
dos módulos).

Los tres puntos de enganche, mismo patrón que ya tenía Vacaciones:
`reservas.py::_modificar_seleccionada` (al lado de `recalcular_
vacaciones_profesional`, ahora también `recalcular_licencias_
profesional`); `aumentos.confirmar_aumento` (al lado de `recalcular_
vacaciones_consultorio`, ahora también `recalcular_licencias_
consultorio`); `catalogos._al_actualizar_consultorio` (mismo chequeo
"¿`ValorHoraRegularActual` cambió de verdad?" ya usado para
Vacaciones, ahora dispara los dos recálculos).

**Aisladas: mismo gap, para la edición directa del catálogo.**
`recalcular_valor_aisladas_agendadas` (`app/negocio/reservas.py`) ya
existía — pero solo se llamaba desde `confirmar_aumento`, nunca desde
una edición DIRECTA de "Valor hora aislada actual" en el catálogo
"Consultorios". `_al_actualizar_consultorio` suma el mismo chequeo
("¿`ValorHoraAisladaActual` cambió de verdad?") y llama a esa función
tratando la edición como "un aumento que rige desde el período actual
en adelante" (`periodo_actual(conn)` — una edición de catálogo no
tiene ningún período propio).

Tests nuevos: `tests/test_licencias.py` (17 en total, 5 nuevos:
`recalcular_licencia` tras modificar la reserva, `recalcular_
licencias_profesional` solo toca las agendadas, `recalcular_licencias_
consultorio` en sus dos casos — refleja el valor nuevo/no toca otro
consultorio); `tests/test_catalogos.py` (2 nuevos:
`test_editar_valor_hora_regular_consultorio_recalcula_licencias_
agendadas`, `test_editar_valor_hora_aislada_consultorio_actualiza_
tarifa_congelada_de_aisladas_agendadas`). pyflakes limpio en los seis
archivos de `app/` tocados (`app/negocio/valores.py`, `vacaciones.py`,
`licencias.py`, `app/gui/pantallas/reservas.py`, `app/negocio/
aumentos.py`, `app/gui/pantallas/catalogos.py`) + los dos archivos de
test. Suite de `test_licencias.py`/`test_catalogos.py`/`test_
vacaciones.py`/`test_aumentos.py`/`test_reservas.py`: 156 passed.

