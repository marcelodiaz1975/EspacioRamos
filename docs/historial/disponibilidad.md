# Historial archivado — Disponibilidad: Oferta de consultorios, Lista de espera, Archivos para enviar

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Oferta de consultorios (formato solapa, botones unificados)

Pasó del `QSplitter` suelto (formulario / grilla operativa de referencia
/ detalle) a formato solapa: una sola pestaña "Nueva búsqueda"
(`panelSolapa` dentro de `QScrollArea`, `setDrawBase(False)`/`NoFrame`
como el resto) que envuelve ese mismo splitter tal cual estaba — no se
tocó la distribución interna (formulario a la izquierda, grilla de
referencia con sus propios filtros al medio, detalle a la derecha),
solo se le puso el marco de solapa por fuera. Se sacó el `QLabel`
"Nueva búsqueda" (`subtituloSeccion`) que quedaba adentro del
formulario: quedaba redundante contra el nombre de la solapa.

Los tres botones de abajo del formulario (`Generar PDF`, `Generar texto
WhatsApp`, `Nueva búsqueda`) usaban `botonAccion`/`botonDestacado` —
convención vieja, de antes de que se estandarizaran `botonPrimario`/
`botonSecundario`. Primero pasaron los tres a `botonSecundario` (ninguno
resaltado); en la siguiente ronda la clienta pidió puntualmente
`botonPrimario` para "Nueva búsqueda" (es la acción que arranca todo de
nuevo, la más "definitiva" de las tres), así que quedó: "Generar PDF" y
"Generar texto WhatsApp" en `botonSecundario`, "Nueva búsqueda" en
`botonPrimario` — mismo ancho fijo los tres (`_ANCHO_BOTON_ACCION =
220`), el estilo no cambia el ancho.

La cadena de foco de este formulario ya bajaba de arriba a abajo y
recorría de izquierda a derecha las filas con más de un control
(fechas Desde/Hasta, la grilla de checks de Días, horario, etc.) desde
antes de esta revisión — quedó confirmado que ya cumple la regla
general de foco (ver más arriba) sin tocar nada del armado de
`instalar_enter_avanza_foco`; el `showEvent` que ya tenía (enfoca
Profesional) sigue funcionando igual con la solapa nueva porque
`PantallaOferta` es la pantalla completa, no el contenido de una
pestaña individual (a diferencia de Reservas/Liquidación, donde cada
panel-solapa tiene su propio `showEvent`).

Mismo criterio aplicado de una en Liquidación mensual
(`_PanelEmisionArchivos`): "Calcular" (sin estilo antes) y los tres
"Emitir..." (`botonAccion`) pasan todos a `botonSecundario`, ancho fijo
`_ANCHO_BOTON_EMISION = 275` — hubo que subir `_ANCHO_PANEL_FILTROS` de
280 a 300 porque "Emitir liquidaciones seleccionadas" no entraba en el
ancho de botón que hacía falta dentro del panel viejo.

Como resultado de las dos migraciones no quedó ningún botón usando
`botonAccion`/`botonDestacado` en todo el sistema, esas dos reglas se
sacaron de `estilos.py` (muertas, no las usaba nadie más) — si en algún
momento hace falta un tercer nivel de énfasis de botón además de
`botonPrimario`/`botonSecundario`, se define de nuevo ahí mismo en vez
de reactivar las viejas.

## Archivos varios (formato solapa, elegir/ver separado de regenerar)

Pasó de tres botones sueltos en una fila (sin formato solapa, sin
`showEvent`) al formato estándar: solapa única "Documentos"
(`panelSolapa`/`QScrollArea`, `setDrawBase(False)`/`NoFrame` como el
resto), columna izquierda con el subtítulo explicativo y los botones,
columna derecha con un cuadro "Vista previa".

Los primeros tres botones ("Propuesta", "Disponibilidad", "Manual del
usuario" — antes "Regenerar Propuesta"/etc., `botonSecundario`)
cambiaron de comportamiento en una segunda vuelta de esta pantalla: ya
NO regeneran nada, solo eligen qué documento mirar
(`self._tipo_seleccionado`) y muestran en Vista previa el primer
archivo que YA existe en su subcarpeta (`_primer_archivo_existente`,
ordena por nombre y devuelve el primero — Propuesta/Disponibilidad
arman uno por localidad) sin generar nada nuevo. Un cuarto botón,
"Regenerar documento" (`botonPrimario` — pedido explícito de la
clienta: es la única de las cuatro acciones que efectivamente escribe
algo), llama al generador sobre el tipo elegido con los otros tres y
refresca la Vista previa con el resultado. Separar "elegir/ver" de
"regenerar" evita que simplemente mirar qué hay cargado dispare, de
paso, una regeneración no pedida. Los cuatro comparten un mismo ancho
fijo (`_ANCHO_BOTON = 200`, recalculado para las etiquetas más cortas
de esta vuelta — la más larga ahora es "Regenerar documento").
`showEvent` enfoca "Propuesta" al entrar a la pantalla, y una cadena
`instalar_enter_avanza_foco` explícita ([Propuesta → Disponibilidad →
Manual del usuario → Regenerar documento], con vuelta al principio)
cubre la regla general de foco de arriba a abajo — antes de esta vuelta
no había cadena armada, solo el orden nativo de Tab.

La Vista previa reusa `_pixmap_primera_pagina_pdf` de
`app/gui/pantallas/imagenes.py` (import directo del helper privado,
mismo criterio que otros imports cruzados del sistema, ej.
`_opciones_profesional`/`_texto_profesional` de `reservas.py`), que
ahora acepta un parámetro `escala` (default 0.6, sin tocar el
comportamiento de Gestor de archivos) — Archivos varios pide
`escala=1.3` para que se vea más grande y clara en su cuadro, más ancho
que el de esa otra pantalla. El pixmap además se escala con
`QPixmap.scaledToWidth` al ancho disponible del viewport (menos 24px de
margen, reservados para cuando aparece la barra de scroll vertical —
sin ese margen, la barra le come ancho al viewport recién DESPUÉS de
escalar y aparece una horizontal de sobra) y se fija con
`etiqueta_preview.setMinimumSize(pixmap.size())`: sin esto, el
`QScrollArea` (`widgetResizable=True`) achica la etiqueta al alto del
viewport y la imagen queda recortada en vez de poder bajarla con la
barra — forzar el mínimo al tamaño real de la imagen es lo que habilita
el scroll vertical. Si PyMuPDF no está instalado, o no hay ningún
archivo generado todavía, cae a un mensaje de texto en el mismo cuadro
en vez de romper — mismo criterio de "vista previa opcional" que Gestor
de archivos.

## Disponibilidad: Oferta de consultorios, columna angosta y grilla como en Reservas

Pedido de la clienta al revisar las capturas de "Disponibilidad": de las
tres solapas, solo "Oferta de consultorios" necesitaba ajustes ("las
otras dos están bien"). Cuatro pedidos sobre esa solapa:

- **Fondo del panel más claro (mismo tono que la solapa activa).** Mismo
  bug ya documentado en "Panel izquierdo gris en vez de blanco" (ver más
  arriba): `contenido` (el widget que se pasa a `scroll.setWidget(...)`)
  nunca tenía `objectName="panelSolapa"` puesto en esta pantalla — a
  diferencia de Reservas/Llaves, donde ya se había corregido. Se suma
  `contenido.setObjectName("panelSolapa")`, mismo criterio exacto que
  esas dos pantallas (alcanza con que lo tenga `contenido`, la cascada
  llega sola a `panel_form`/la grilla, sin tocar ningún widget nested).
- **Columna del formulario más angosta, ancho liberado a Filtros y a la
  grilla.** Medido con un script de geometría (mismo criterio de todo
  este apartado): antes de este cambio la columna medía 690px de
  sizeHint, dominada por la fila horizontal de los tres botones de
  acción ("Generar PDF"/"Generar texto WhatsApp"/"Nueva búsqueda", 220px
  cada uno, 660px sumados) — ninguno de los otros widgets del formulario
  se acercaba a esa medida. Se resolvió apilando verticalmente (mismo
  criterio que Reservas: `form.addWidget(boton)` uno debajo del otro, en
  vez de una fila con `QHBoxLayout`) las tres filas de botones/campos
  que hasta ahora iban horizontales sin necesitarlo: los tres botones de
  acción, "Agregar franja"/"Quitar franja" (189+172px lado a lado) y
  "Desde"/"Hasta (solo Aislada)" (432px de sizeHint entre los dos
  `QDateEdit`, sus etiquetas y los dos `addStretch()` — pasan a formato
  "etiqueta arriba, campo abajo", mismo criterio que "Vigencia desde"/
  "Vigencia hasta" en Reservas). De paso se envolvió con `setWordWrap`
  la etiqueta larga "Franjas agregadas a esta búsqueda..." (623px sin
  wrap) y se le sumó un salto de línea al checkbox "Cantidad de horas
  dentro del rango (en vez del rango completo)" (411px sin wrap, mismo
  mecanismo que el checkbox de reubicación de Reservas aisladas). La
  columna quedó en 370px de sizeHint (46% menos que los 690px
  originales) — el ancho liberado se lo lleva la grilla de al lado (de
  806px a 1112px), repartido entre `agrandar_panel_filtros(290)` (mismo
  valor que Reservas, antes 260px default) y el resto directo a
  `panel_grilla` (`stretch=1`, crece solo).
- **Filtros/días/referencias de la grilla como en Reservas.** La grilla
  embebida ("Grilla semanal", la referencia visual mientras se arma la
  búsqueda) llamaba `mostrar_leyenda_colores()` sin `compacta=True` y
  nunca llamaba `agrupar_dias_en_pares()` — quedaba con el criterio
  "grande" que usa Vista rápida en vez del compacto que ya usan las dos
  solapas de Reservas. Se suman las dos llamadas (`agrupar_dias_en_
  pares()`, `mostrar_leyenda_colores(compacta=True)`) junto con
  `agrandar_panel_filtros(290)` de arriba — las tres, opt-in, no afectan
  al resto de los usos de esta grilla compartida (Novedades, Grilla
  semanal de "Grilla y mensajería"). No se tocó `fijar_titulo_filtros`
  (sigue en "Grilla semanal", no en vacío) ni `renombrar_etiquetas_
  filtro()`: a diferencia de Reservas, acá el título describe la grilla
  entera como referencia visual, no un simple "Filtros" — la clienta no
  pidió sacarlo. El modo (Regular/Aislada) ya venía resuelto por
  `fijar_modo` según el "Tipo de búsqueda" elegido, y la leyenda ya
  cambiaba de referencias sola al cambiar de modo (la señal de `combo_
  modo` ya estaba conectada) — confirmado con un test nuevo, no hizo
  falta ningún cambio ahí.
- **Comentario sobre visualización**: apilar las tres filas horizontales
  (para angostar la columna) las volvió más ALTAS — el sizeHint vertical
  del formulario subió de 854px a 1031px. Contra una ventana de
  referencia (1500×850, la misma que usan las capturas), eso deja
  aproximadamente 270-310px de contenido por debajo del borde inferior
  visible sin scrollear (confirmado con un script de geometría: el botón
  "Nueva búsqueda", al final de la columna, termina en y=987 dentro del
  contenido scrolleable, contra un viewport de 720px) — hay que
  scrollear para llegar a "Detalle reducido", "Generar texto WhatsApp"/
  "Generar PDF" y "Nueva búsqueda". El panel ya tiene su `QScrollArea`
  propio de siempre (nada se corta ni queda inaccesible), pero conviene
  que la clienta lo sepa antes de dar esta vuelta por cerrada: angostar
  la columna trasladó parte de lo que antes se leía de un vistazo a
  scroll vertical.

Tests nuevos en `test_gui_oferta.py`: `test_contenido_dentro_del_scroll_
tiene_fondo_claro` (mismo criterio que Reservas/Llaves — cuenta
descendientes con `objectName() == "panelSolapa"`), `test_columna_del_
formulario_mas_angosta_que_antes`, `test_filtros_dias_y_referencias_
como_en_reservas`, `test_leyenda_cambia_de_referencias_segun_el_tipo_
de_busqueda`. El viejo `test_fecha_queda_pegada_a_su_etiqueta_sin_hueco`
(sobre la fila horizontal de fechas que ya no existe) se reescribe como
`test_fechas_desde_hasta_apiladas_en_vez_de_una_fila`, recorriendo el
layout en vez de buscar por texto (ambigüo: "Desde" se repite entre la
fila de fecha y la de horario).

### Segunda vuelta: reversiones, "Con placard" nuevo, botones al panel de Filtros

Pedido explícito de la clienta sobre la captura de la primera vuelta,
solo para "Oferta de consultorios" (Regular primero, "algo similar
sería para aislada... pero vamos con regular primero, luego vamos a
fondo con lo otro" — Aislada queda pendiente para una vuelta futura):

- **Regla general nueva: "prefiero siempre que los cuadros y tablas...
  sean escroleables y no la pantalla en sí".** Mismo tipo de regla
  general que "Foco (Enter/Tab): orden general" o "Selectores y fecha"
  más arriba — se aplica de acá en adelante, no dispara un barrido
  completo del sistema. Para esta pantalla puntual: "Franjas agregadas
  a esta búsqueda" (`lista_franjas`) pasa de un alto máximo fijo (90px)
  a `stretch=1` sin tope — crece hasta el pie de la columna en vez de
  quedar corta, y sigue teniendo su scroll propio de `QListWidget` para
  cuando hay más franjas de las que entran. Efecto medido con un script
  de geometría (ventana de referencia 1500×850, la misma de las
  capturas): el scroll de la pantalla completa (el `QScrollArea` externo
  de siempre) baja de ~270-310px de contenido oculto (medido en la
  primera vuelta) a solo 37px — no queda en cero (el piso real de
  `lista_franjas`, sumado a los márgenes de siempre, no da para más sin
  tocar otra cosa), pero la reducción es sustancial.
- **Se revierten dos apilados de la primera vuelta**: "Desde"/"Hasta
  (solo Aislada)" (la fecha) y "Agregar franja a la búsqueda"/"Quitar
  franja seleccionada" vuelven a su fila horizontal original, pedido
  explícito ("que estén en la misma fila", "a la par en la misma
  altura") — el ancho que esto le devuelve a la columna (`panel_form`
  pasa de 370px a 450px de sizeHint) se compensa de sobra con el punto
  siguiente.
- **Los tres botones de acción se mudan al panel de Filtros de la
  grilla**, debajo de "Referencias de colores" — pedido explícito
  ("Los tres botones ponelos uno arriba del otro al lado, abajo de las
  referencias de colores"), en el mismo orden de siempre (Generar PDF →
  Generar texto WhatsApp → Nueva búsqueda). Esto es lo que realmente
  angosta la columna del formulario (ya no cargan sus 660px de ancho
  ahí) y libera además todo el alto que ocupaban al pie de esa columna.
  Método nuevo en `GrillaOperativaWidget`, `agregar_widgets_debajo_de_
  leyenda(*widgets)` (opt-in, no afecta al resto de los usos de esta
  grilla compartida): inserta los widgets en `layout_filtros` justo
  antes del `addStretch()` final, así ese stretch sigue absorbiendo el
  resto del alto disponible después de ellos en vez de quedar
  "atrapado" entre la leyenda y los botones nuevos. Los botones se
  siguen construyendo en `_PanelOferta._armar_ui` (mismos métodos
  `self._generar_pdf`/etc., sin cambios) y quedan en la misma cadena de
  foco Enter/Tab de siempre — `instalar_enter_avanza_foco` instala el
  filtro por widget, no le importa de qué widget sean hijos, así que
  moverlos de padre no rompe el orden de Tab.
- **"Características pedidas" pasa a una grilla de 2 columnas por
  pares**, con un checkbox nuevo, "Con placard" — pedido explícito
  sobre el orden exacto: fila 1 "Con ventana"/"Apto camilla", fila 2
  "Con sillones"/"Con placard", fila 3 "Tamaño" + su combo, fila 4
  "Valor máximo por hora regular" + su spin. `Consultorio.Placard` ya
  existía en el schema (booleano, editable desde el catálogo de
  Consultorios) pero nunca se había conectado como criterio de
  búsqueda de Oferta — `Busqueda` (`app.negocio.oferta_busqueda`) suma
  el campo `placard: bool = False` y `_consultorios_candidatos` suma el
  filtro (`if busqueda.placard and not c["Placard"]: continue`), mismo
  patrón exacto que `apto_camilla`/`ventana`/`sillones`. Ninguna otra
  parte del sistema menciona estas características por su nombre (ni
  el resumen de franja, ni los PDF/texto generados), así que no hizo
  falta tocar nada más allá del filtro en sí.
- **"Detalle reducido" sube de posición**: pasa a vivir justo después
  de "Combinación con la próxima franja" y antes de "Agregar franja"/
  "Quitar franja" (antes estaba al final, justo arriba de los tres
  botones que ahora se mudaron) — interpretación propia ante la
  ambigüedad (la clienta no lo mencionó explícitamente en esta vuelta):
  como "Franjas agregadas a esta búsqueda" tiene que quedar como el
  último elemento de la columna (el que "llega al pie de la pantalla"),
  "Detalle reducido" no podía quedar después de esa lista.
- **"Franjas agregadas a esta búsqueda" pierde la aclaración entre
  paréntesis** ("si no agregás ninguna, se usa lo cargado arriba como
  franja única") — pedido explícito: "asi el título nomás". El
  comportamiento que describía esa aclaración no cambió, solo el texto.

Tests: `tests/test_oferta_busqueda.py` suma `test_placard_filtra_
candidatos` (mismo criterio que `test_sillones_y_tamano_filtran_
candidatos`). `test_gui_grilla_operativa.py` suma
`test_agregar_widgets_debajo_de_leyenda_quedan_despues_y_antes_del_
stretch`. `test_gui_oferta.py`: el de "apiladas" de la primera vuelta
se reemplaza por `test_fechas_desde_hasta_en_la_misma_fila` (compara
posición vertical); el de `lista_franjas` con alto fijo se reemplaza
por `test_lista_franjas_crece_hasta_el_pie_y_es_scroleable` (stretch=1,
sin tope de alto); el de ancho de columna actualiza su umbral (de <450
a <500, ahora por un motivo distinto: ya no son los tres botones los
que se sacaron, sino la fila de fechas que volvió); se suman
`test_agregar_y_quitar_franja_en_la_misma_fila`,
`test_etiqueta_franjas_agregadas_sin_texto_explicativo`,
`test_caracteristicas_pedidas_en_grilla_de_pares_con_placard` (compara
posiciones de fila/columna vía `grid.getItemPosition`, comparando
contra `pantalla._grid_caracteristicas` — nuevo atributo, necesario
porque el grid es un layout anidado dentro de `form`, no el layout
propio del widget padre de los checkboxes),
`test_placard_se_incluye_en_la_busqueda_armada`,
`test_botones_de_accion_viven_en_el_panel_de_filtros_de_la_grilla`.

### Tercera vuelta: sin título en la grilla, Profesional/Localidad alineados, Detalle pegado, "Hasta" más corto

Cuatro pedidos más de la clienta sobre "Oferta de consultorios" (siempre
Regular; Aislada sigue pendiente para más adelante):

- **Se saca el título "Grilla semanal"** del panel de Filtros de la
  grilla — `self.grilla.fijar_titulo_filtros("")`, mismo criterio que
  Reservas.
- **"Profesional" alineado con "Localidad".** Con el título sacado,
  "Localidad" (primer filtro del panel de Filtros, ya sin `renombrar_
  etiquetas_filtro()` en esta pantalla — sigue diciéndose "Localidad",
  no "Filtro de localidad") quedaba 6px más abajo que "Profesional"
  (primer campo de la columna del formulario) — medido con un script de
  geometría, no a ojo. A diferencia de Reservas (que parte de un margen
  superior en 0 para `form`), acá `form` nunca tuvo márgenes propios
  seteados — seguía con el default de Qt (9px) — así que alcanzó con
  subir el margen superior de `form` de 9 a 15px (`form.
  setContentsMargins(9, 15, 9, 9)`) para igualar las dos alturas exacto
  (confirmado: las dos etiquetas quedan al mismo `y` global).
- **"Detalle" pegado debajo de la grilla.** Mismo método opt-in que ya
  usa Reservas regulares, `self.grilla.dar_stretch_a_detalle()`: le
  saca el `stretch` a la tabla de la grilla (que se estiraba con
  relleno vacío hasta el pie de la columna) y se lo pasa al cuadro
  "Detalle", que ahora crece en su lugar — la tabla termina justo donde
  termina su contenido real, con "Detalle" inmediatamente debajo (el
  separador que queda es el spacing default de `layout_grilla`, 6px,
  mismo residual que ya acepta Reservas regulares para este mismo
  método, no se tocó).
- **"Hasta (solo Aislada)" pasa a "Hasta"** — pedido explícito, el
  comportamiento no cambia: sigue deshabilitado (gris) en modo Regular
  vía `_al_cambiar_tipo`, la aclaración entre paréntesis solo describía
  ese comportamiento en el texto, no lo cambiaba.
- **Ancho liberado a la segunda columna.** Acortar esa etiqueta bajó el
  sizeHint de `fila_fechas` (la fila que más pesaba en el ancho de la
  columna desde que "Agregar franja"/"Quitar franja" volvió a su fila
  horizontal) y con eso el de toda la columna, de 450px a 385px —
  `_ANCHO_PANEL_FILTROS_GRILLA` sube de 290 a 355 (mismo criterio que
  la primera vuelta: el ancho liberado en la columna del formulario se
  lo lleva el panel de Filtros de la grilla) para no dejarlo como
  espacio libre sin repartir.

Tests nuevos en `test_gui_oferta.py`: `test_etiqueta_hasta_sin_
aclaracion_de_aislada`, `test_profesional_alineado_con_localidad_de_la_
grilla`, `test_detalle_pegado_debajo_de_la_grilla_sin_relleno`,
`test_panel_filtros_de_la_grilla_mas_ancho`. El de "tiene título Grilla
semanal" se reescribe como `test_grilla_embebida_sin_titulo`.

### Cuarta vuelta: cuatro columnas (formulario / franjas+botones /
### filtros+referencias / grilla+Detalle)

Pedido explícito de la clienta, la reestructuración más grande de esta
solapa hasta ahora — sigue siendo Regular nomás, Aislada continúa
pendiente ("vamos con regular primero"):

- **"Agregar franja a la búsqueda"/"Quitar franja seleccionada" a dos
  líneas de texto.** `"Agregar franja\na la búsqueda"`/`"Quitar
  franja\nseleccionada"` (mismo mecanismo de salto de línea manual que
  `casilla_reubicacion` en Reservas aisladas) — más altos, y de paso más
  angostos (cada línea es más corta que el texto de una sola línea de
  antes), lo que termina de angostar la primera columna.
- **Segunda columna, nueva: "Franjas agregadas a esta búsqueda".** Lo
  que hasta la ronda anterior era el final de la primera columna
  (título + `lista_franjas`) pasa a vivir en un `panel_franjas` propio,
  agregado como segundo widget del `QSplitter` — junto con los tres
  botones de acción (`Generar PDF`/`Generar texto WhatsApp`/`Nueva
  búsqueda`), que la ronda anterior había mudado al panel de Filtros de
  la grilla y ahora se reubican acá, al pie de esta columna. Mismo
  mecanismo de siempre para "empujar algo al pie de una columna":
  `lista_franjas` es lo único con `stretch=1` en `columna_franjas` (el
  `QVBoxLayout` de este panel), así que absorbe todo el alto sobrante y
  cualquier widget agregado después de ella (los tres botones) queda
  pegado contra el borde inferior.
- **Tercera columna: Filtros + Referencias de colores, en una sola
  línea cada uno.** Se revierten los dos cambios "compactos" de la
  ronda anterior: `agrupar_dias_en_pares()` deja de llamarse (los días
  vuelven a una lista vertical, un check por línea) y `mostrar_leyenda_
  colores(compacta=True)` pasa a `mostrar_leyenda_colores()` (una sola
  columna de referencias, tamaño normal en vez del compactado a 2
  columnas). Como en esta ronda la columna de Filtros pasa a tener un
  ancho FIJO en vez de solo un tope (ver el bug de abajo), y la
  clienta pidió que las referencias "terminen al pie de la tercera
  columna", se agranda un poco la muestra de color (`agrandar_muestras_
  leyenda`, +6px de alto) y la letra (14px, un punto arriba del default
  de toda la app) — un residuo de ~3px entre el pie de esta columna y
  el de la primera quedó irreductible (confirmado probando varios
  valores de tamaño: agrandar la leyenda agranda por igual a la columna
  del formulario, que no tiene un alto "natural" fijo — ver el hallazgo
  de abajo — así que la brecha nunca se cierra del todo), aceptado como
  el mismo tipo de resto imperceptible que otras rondas de esta
  revisión.
- **Cuarta columna: la grilla escroleable + "Detalle" al pie del
  formulario.** Sin cambios de código nuevos acá — `dar_stretch_a_
  detalle()` (ya sumado en la ronda anterior) ya hacía exactamente esto:
  confirmado con un script de geometría que el borde inferior de
  "Detalle" coincide EXACTO (0px de diferencia) con el borde inferior
  de la primera columna, en cualquier tamaño probado.

**Dos bugs reales, no pedidos, encontrados al armar esta vuelta:**

- **"Referencias de colores" con texto recortado arriba y abajo, bug ya
  presente en `mostrar_leyenda_colores()` sin `compacta`** (nunca se
  había usado en producción sin `compacta=True` antes de esta ronda —
  confirmado reproduciéndolo también fuera de Oferta, con cualquier
  llamado a `mostrar_leyenda_colores()` a secas). Causa: `QLabel.
  sizeHint()` con `wordWrap=True` devuelve el alto de una sola línea SIN
  WRAPEAR (Qt no conoce el ancho final de la columna en ese momento), y
  `QGridLayout` arma la fila con ESE alto — con una descripción que
  necesita 2-3 líneas al ancho real de la columna, la fila queda más
  baja de lo que hace falta y, como `QLabel` alinea verticalmente al
  CENTRO por default (no arriba), el texto de más se recorta arriba Y
  abajo por igual, en vez de solo abajo (por eso se veía la mitad de
  cada descripción larga, con la primera y la última palabra cortadas).
  Arreglo: `LeyendaColores.fijar_ancho_etiqueta(ancho)` (nueva) calcula
  el alto real a mano con `QFontMetrics.boundingRect(...,
  TextWordWrap)` para ESE ancho puntual y lo fija con `setMinimumHeight`
  — no depende de que Qt vuelva a propagar el `sizeHint` después del
  wrap (que en la plataforma offscreen no siempre pasa, mismo
  `propagateSizeHints()` documentado en otras partes de esta grilla).
  `GrillaOperativaWidget.fijar_ancho_etiqueta_leyenda(ancho)` la expone
  — opt-in, sin afectar a Reservas (que sigue con `compacta=True`, texto
  corto, nunca disparó este bug).
- **El panel de Filtros de la grilla nunca llegaba a su ancho "máximo".**
  `agrandar_panel_filtros` solo pone un TOPE (`setMaximumWidth`): sin
  ningún `stretch` propio en el `QHBoxLayout` interno de la grilla
  (Filtros | grilla), este panel se quedaba en su ancho NATURAL
  (~190px, mucho menos que el tope) y toda la grilla (columna 4) se
  llevaba el resto — nadie lo había notado en rondas anteriores porque
  ahí el tope solo servía para no restringir de más un ancho que ya
  salía generoso solo. Acá sí hacía falta que el panel ocupara ese
  ancho de verdad, para que "Referencias de colores" tuviera sitio real.
  Arreglo puntual de esta pantalla (no tocado en `grilla_operativa.py`,
  que sigue sirviendo solo de tope para el resto de los usos):
  `self.grilla._panel_filtros.setMinimumWidth(_ANCHO_PANEL_FILTROS_
  GRILLA)`, dejándolo fijo (mínimo = máximo) en vez de solo topeado.
  `_ANCHO_PANEL_FILTROS_GRILLA` baja de 355 (ronda anterior, un tope que
  nunca se alcanzaba) a 250 (ahora sí un ancho real): con las cuatro
  columnas de esta vuelta, forzarlo a 355 de verdad le sacaba demasiado
  lugar a la grilla (columna 4) y disparaba scroll horizontal de toda la
  pantalla en vez de solo de la tabla.

**Hallazgo de geometría, documentado para no repetir el error:** la
primera columna (el formulario) NO tiene un alto "natural" fijo — sus
widgets (combos, checks, etc., con política de tamaño "Preferred") se
reparten cualquier alto de sobra que el `QSplitter` le imponga, en vez
de quedarse en su alto mínimo con hueco vacío al final. Esto significa
que agrandar CUALQUIER otra columna (ej. la leyenda de "Referencias de
colores") sube el alto de TODO el splitter, y la primera columna sube
con él en la misma medida — confirmado con un script de geometría
probando varios tamaños de muestra: el "pie" de la primera columna y el
de la leyenda suben exactamente lo mismo, así que la brecha entre
ambos nunca se cierra agrandando la leyenda. Para "hacer que algo
llegue al pie de una columna" hay que usar `stretch=1` en un widget de
ESA columna (como hace `dar_stretch_a_detalle`/`lista_franjas` en la
columna de franjas), no agrandar el contenido de otra columna esperando
que la brecha se achique.

Tests nuevos: `test_gui_grilla_operativa.py` suma
`test_fijar_ancho_etiqueta_leyenda_agranda_las_filas_que_wrappean`
(confirma que el bug de arriba queda cubierto) y `test_fijar_ancho_
etiqueta_leyenda_no_afecta_si_no_se_llama` (opt-in, Reservas no se ve
afectada). `test_gui_oferta.py` suma `test_pantalla_tiene_cuatro_
columnas`, `test_columna_de_franjas_tiene_titulo_lista_y_tres_botones_
al_pie`, `test_referencias_de_colores_sin_texto_recortado` y
`test_panel_filtros_de_la_grilla_ancho_fijo` (reemplaza a `test_panel_
filtros_de_la_grilla_mas_ancho`, que comparaba contra el tope viejo de
355). `test_botones_de_accion_viven_en_el_panel_de_filtros_de_la_grilla`
se reescribe como `test_botones_de_accion_viven_al_pie_de_la_columna_de_
franjas` (los botones ya no viven en Filtros). `test_filtros_dias_y_
referencias_como_en_reservas` se reescribe como `test_filtros_dias_y_
referencias_en_una_sola_linea` (justo lo contrario del criterio de la
ronda anterior). `test_columna_del_formulario_mas_angosta_que_antes` y
`test_lista_franjas_crece_hasta_el_pie_y_es_scroleable` se actualizan
para el nuevo lugar de `lista_franjas` (su propia columna, no ya el pie
del formulario).

### Quinta vuelta: Aislada tratada igual que Regular, y un bug de fondo
### en el tamaño de letra de la leyenda

Pedido explícito de la clienta: "vamos tipo de búsqueda aisladas de
manera similar a esta pantalla de regulares" — Oferta de consultorios no
tiene solapas separadas por tipo (a diferencia de Reservas): "Regular"/
"Aislada" es un solo combo (`combo_tipo`) sobre el mismo `_PanelOferta`,
así que "tratar Aislada igual" significa que el ajuste de tamaño de
"Referencias de colores" (columna 3) tiene que funcionar bien para las
dos, cambiando en caliente cada vez que se cambia el combo — no hay una
segunda pantalla que revisar aparte.

Diagnóstico: Aislada tiene 6 referencias contra las 8 de Regular — con
el mismo tamaño de muestra/letra que se había fijado para Regular (fijo,
una sola vez, en `_armar_ui`), Aislada dejaba un hueco en blanco grande
al pie de la columna de Filtros (menos filas, mismo alto total
disponible). `_ajustar_tamano_leyenda(tipo)` (nueva, en `_PanelOferta`)
resuelve esto aplicando un juego de valores de tamaño DISTINTO por tipo
— `_AJUSTE_ALTO_MUESTRA_LEYENDA_REGULAR`/`_TAMANO_FUENTE_LEYENDA_
REGULAR` y sus pares `..._AISLADA` (más grandes, para repartir el mismo
alto entre menos filas) — y se llama desde `_al_cambiar_tipo()`, justo
después de `self.grilla.fijar_modo(...)`, así que se re-aplica cada vez
que el combo "Tipo de búsqueda" cambia.

**Bug de fondo, no pedido, encontrado al armar esto** (y que en
retrospectiva ya afectaba un poco a la ronda anterior, sin llegar a
notarse): el tamaño de letra de la leyenda se venía fijando con
`self.grilla._leyenda_colores.setStyleSheet(f"QLabel {{ font-size:
Npx; }}")` — un `setStyleSheet` de CSS cambia lo que Qt PINTA pero NO lo
que devuelve `QLabel.font()`. Como `fijar_ancho_etiqueta_leyenda` mide
el alto necesario con `QFontMetrics(etiqueta.font())`, ese cálculo
seguía usando la letra VIEJA (la del tipo anterior, o el default de la
app si era la primera vez) mientras Qt terminaba pintando con la letra
NUEVA, más grande — el texto quedaba recortado arriba y abajo (`QLabel`
centra verticalmente por default), el mismo síntoma que el bug de ancho
resuelto en la ronda anterior, pero por una causa distinta. Se hizo
visible recién en esta vuelta porque antes Regular usaba un tamaño de
letra parecido al default (14px contra ~13px reales) — la diferencia
era chica y no llegaba a notarse — mientras que Aislada, con menos
filas, necesitaba un salto más grande (15px) que sí generó un recorte
visible.

Arreglo de fondo en `grilla_operativa.py` (no solo un parche de esta
pantalla): `LeyendaColores.fijar_tamano_fuente(puntos)` (nueva, mismo
criterio que `fijar_tamano_muestra`) guarda un tamaño de letra en píxeles
que `actualizar()` aplica con `QLabel.setFont` (no CSS) ANTES de medir
con `QFontMetrics` — así la letra que se mide es la misma que la que
Qt termina pintando, sin necesitar ningún orden particular de llamadas
para que coincidan. `GrillaOperativaWidget.fijar_tamano_fuente_leyenda`
la expone, opt-in — Reservas (que sigue con `hacer_compacta()` y su
`setStyleSheet` de toda la vida, sin haber tenido nunca este problema
porque su texto es corto y nunca dispara wrap) no se ve afectada.
`_PanelOferta._ajustar_tamano_leyenda` pasa a llamar `self.grilla.
fijar_tamano_fuente_leyenda(...)` en vez del `setStyleSheet` crudo.

**Efecto colateral real, no cosmético, de corregir la medición**: una
vez que el alto se calcula con la letra REAL (más alto del que se
pensaba, en los dos tipos), la pantalla completa necesitaba más alto
total del que entraba en la ventana de referencia (1500×850) sin
scrollear — confirmado con un script de geometría: la primera columna
(el formulario) no tiene un alto "natural" fijo, así que crecer
CUALQUIER otra columna sube el alto de todo el splitter parejo (mismo
hallazgo documentado en la ronda anterior). Se resolvió en tres pasos:
- `_ANCHO_PANEL_FILTROS_GRILLA` sube de 250 a 280 y el ancho de
  referencia para el wrap (`fijar_ancho_etiqueta_leyenda`) de 180 a 220
  — más ancho por línea, menos líneas de wrap, menos alto total pedido
  por columna (a costa de un poco más de scroll horizontal en la
  columna 4, de ~21px a ~51-65px según el tipo — aceptado, "la grilla
  escroleable" ya lo contemplaba).
- Con eso, Regular (a su tamaño de letra/muestra mínimo, sin ningún
  agrandado artificial) ya entra sin scroll vertical, con un residuo de
  9px entre el pie de la leyenda y el pie de la columna 1 — más grande
  que el 3px de la ronda anterior, pero imperceptible igual, y
  preferible a agrandar más y volver a necesitar scroll vertical.
- Aislada sube su propio juego de valores (`_AJUSTE_ALTO_MUESTRA_
  LEYENDA_AISLADA = 20`, `_TAMANO_FUENTE_LEYENDA_AISLADA = 15`, contra
  0/13 de Regular) hasta emparejar el mismo residuo de 9px que Regular
  — confirmado con el mismo script de geometría, iterando el valor
  hasta que los dos números de "gap" coincidieran.

Tests nuevos: `test_gui_grilla_operativa.py` suma `test_fijar_tamano_
fuente_leyenda_usa_setfont_no_solo_estilo` (confirma que el tamaño de
letra puesto ahí es el mismo que mide `QFontMetrics` después, en las dos
direcciones — letra más grande y más chica). `test_gui_oferta.py` suma
`test_leyenda_se_agranda_mas_en_aislada_que_en_regular` (compara el alto
de muestra entre los dos tipos) y `test_leyenda_de_aislada_sin_texto_
recortado` (mismo criterio que el test de Regular de la ronda anterior,
aplicado a Aislada).

### Sexta vuelta: sin scroll horizontal del formulario, domingo en el
### filtro de días de la grilla, confirmaciones sobre franjas/Detalle/grilla

Seis pedidos de la clienta sobre la captura de la ronda anterior, la
mayoría de verificación/afinado más que de diseño nuevo:

- **Se saca la etiqueta "Visualización:".** La clienta notó scroll
  horizontal en el formulario y preguntó si era por el combo "Reservas
  regulares"/"Reservas aisladas" (siempre deshabilitado acá, lo maneja
  "Tipo de búsqueda") quedando cortado. Confirmado con un script de
  geometría: la fila "Período: [combo] Visualización: [combo]" (dentro
  de `GrillaOperativaWidget`, compartida por Reservas/Novedades/Grilla
  semanal) fijaba el ancho MÍNIMO de toda la columna 4 en 391px — mucho
  más que lo que la tabla en sí necesita (70px, ya que scrollea sola) —
  y ese mínimo, sumado al de las otras tres columnas, superaba el ancho
  disponible y forzaba scroll horizontal de TODA la pantalla.
  `GrillaOperativaWidget.quitar_etiqueta_visualizacion()` (nueva, opt-in
  — el resto de los usos de esta grilla compartida se quedan con la
  etiqueta) oculta la etiqueta y le pone `setMaximumWidth(0)`, bajando
  ese mínimo a 303px.
- **Regla general nueva: "no quiero que sea escroleable en horizontal
  los formularios en general, solo la grilla".** Con la etiqueta
  sacada, medido de nuevo: el scroll horizontal de toda la pantalla
  bajó a 0 (antes ~51-65px según el tipo) — la tabla (columna 4) pasa a
  ser lo único que scrollea horizontal cuando hace falta (su propio
  `horizontalScrollBar`, ya tenía `ScrollBarAsNeeded` de siempre), con
  el resto del formulario siempre visible. Mismo criterio que la regla
  general de Reservas de "los cuadros scrollean, no la pantalla" —
  ahora extendida explícitamente al eje horizontal.
- **Franjas/Detalle escrolean solo si hace falta.** Verificado (sin
  ningún cambio de código): `lista_franjas` (`QListWidget`) y
  `texto_detalle` (`QTextEdit`) nunca tuvieron un
  `setVerticalScrollBarPolicy` explícito — ya scrollean con el
  comportamiento nativo de Qt (`ScrollBarAsNeeded`), mostrando su barra
  solo cuando el contenido no entra.
- **Confirmación: si se suma el domingo a `_DIAS_BUSQUEDA` (el campo
  "Días" del formulario, columna 1), queda Lunes/Martes/Miércoles/
  Jueves arriba y Viernes/Sábado/Domingo abajo.** Confirmado
  matemáticamente y con un test que monkeypatchea la lista a 7 días:
  `math.ceil(len(dias)/2)` da 4 columnas para 7 días, y
  `i // columnas, i % columnas` deja exactamente esa distribución (4+3)
  sin necesitar ningún cambio de código — el mismo algoritmo que ya
  arma la grilla de 6 días (3+3) hoy. `_DIAS_BUSQUEDA` sigue siendo una
  constante fija de 6 días (Lunes a Sábado, no depende de ningún
  parámetro de sistema pese a su comentario) — esto es una confirmación
  a futuro, no algo alcanzable hoy desde la GUI.
- **Si el domingo está configurado en el filtro "Día de la semana" de
  la grilla (columna 3), pasa a 2 columnas con el domingo solo al
  final.** A diferencia del caso de arriba, este filtro SÍ es
  alcanzable hoy: sale de `app.negocio.grilla.dias_grilla(conn)`, que
  lee `Configuracion.DiasGrilla` (editable desde "Configuración
  general" — sección "Grilla y ocupación" → "Días de grilla") y puede
  incluir domingo. `self._domingo_en_filtro_dia = "Domingo" in self.
  grilla._checks_dia` se calcula una vez al construir la pantalla, y si
  da `True` se llama `self.grilla.agrupar_dias_en_pares()` (mismo
  método que ya usa Reservas) — con 7 días este mismo método dado dos
  columnas fijas ya deja al séptimo (domingo, si el resto sigue en
  orden de semana) solo en su propia fila, sin necesitar ningún caso
  especial para "el último impar". Confirmado con un test que arma una
  base con el domingo en `DiasGrilla` y revisa la posición exacta.
  De paso, `_ajustar_tamano_leyenda` suma `_AJUSTE_EXTRA_MUESTRA_CON_
  DOMINGO` (una constante más, sumada a la de Regular/Aislada) cuando
  `_domingo_en_filtro_dia` es `True` — con los días a pares ocupando
  menos alto que la lista de 7 líneas de antes, la leyenda necesita un
  empujón extra para seguir llegando al pie de la columna; medido con
  una base de prueba con el domingo configurado (no a ojo, aunque sin
  captura de pantalla para la clienta — hoy ningún cliente real tiene
  el domingo activado, así que esta parte queda verificada por
  geometría y tests, no revisada visualmente).
- **Si se agregan más horarios a la grilla, que se vea completa y el
  espacio de más lo ceda "Detalle".** Confirmado (sin cambio de
  código): `dar_stretch_a_detalle()`, ya sumado en una ronda anterior,
  ya resuelve esto — deja la tabla con `stretch=0` (fija a su alto
  natural, nunca se recorta) y "Detalle" con `stretch=1` (absorbe
  cualquier diferencia, cediendo alto si la tabla necesita más).
  Probado con un script de geometría extendiendo el horario de la
  grilla a 0-24hs con fracciones de 30 minutos (27 filas, más del doble
  de lo habitual): la tabla se sigue viendo completa
  (`verticalScrollBar().maximum()` prácticamente 0) y "Detalle" se
  achica de forma proporcional, sin que la pantalla necesite scroll
  vertical.

**Ajuste fino de constantes, downstream de sacar la etiqueta
"Visualización:"**: al liberar esos 88px de ancho mínimo en la columna
4, el reparto de alto entre columnas cambió (mismo hallazgo de "la
primera columna no tiene un alto natural fijo" documentado en la ronda
anterior) — `_AJUSTE_ALTO_MUESTRA_LEYENDA_REGULAR`/`..._AISLADA` se
reajustan (de 10/30 a 3/23) para seguir sin scroll vertical con el
dataset real que usa `shot_oferta.py` (que difiere un poco del dataset
mínimo de los tests, por eso hizo falta afinar de nuevo mirando la
captura real y no solo el script de medición).

Tests nuevos en `test_gui_oferta.py`: `test_sin_etiqueta_visualizacion_
en_la_grilla`, `test_formulario_no_escrolea_horizontal_solo_la_grilla`,
`test_dias_con_domingo_agregado_quedan_4_y_3`, `test_filtro_dia_a_pares_
con_domingo_configurado`, `test_grilla_nunca_se_recorta_con_mas_
horarios_detalle_cede_espacio`.

### Séptima vuelta: bug real detrás de las "letras cortadas" (ancho mal
### asumido, no el tamaño de letra) y la grilla tapada por su propio scroll

Dos pedidos más de la clienta sobre la misma pantalla:

- **"Reducí un poco la fuente de las referencias de los colores para que
  aparezcan los textos completos sin letras cortadas" (las dos solapas).**
  Investigado con el mismo criterio de medición de siempre, el recorte
  NO era un problema de tamaño de letra en sí — era un bug real en
  `fijar_ancho_etiqueta_leyenda`: la llamada pasaba 220px como ancho de
  referencia para calcular cuántas líneas necesita cada descripción al
  wrapear, pero el ancho REAL renderizado de esa etiqueta (medido con
  `QLabel.width()` ya mostrada en pantalla, el mismo en Regular y en
  Aislada porque solo depende de `_ANCHO_PANEL_FILTROS_GRILLA`, no de la
  letra) es 186px. Con 220 de más, `QFontMetrics.boundingRect` calculaba
  menos líneas de wrap de las que el texto necesita a su ancho real —
  "Reservado a futuro + aislada confirmada este mes." wrapea a 2 líneas
  a 220px pero necesita 3 a los 186px reales, y esa tercera línea
  quedaba cortada contra la fila de abajo. Corregido el ancho a 186 en
  `fijar_ancho_etiqueta_leyenda(186)`, el recorte desaparece con
  CUALQUIER tamaño de letra — confirmado armando un test nuevo que mide
  contra el ancho REAL (`etiqueta.width()`, ya renderizada) en vez de
  contra `leyenda._ancho_etiqueta` (la asunción, que es exactamente lo
  que hacían los dos tests de la ronda anterior — por eso ninguno de los
  dos había detectado este bug: comparaban contra su propio valor
  equivocado, nunca contra la realidad).

  De todos modos se bajó la letra como pidió la clienta (13→12 en
  Regular, 15→11 en Aislada): con el ancho ya corregido no hace falta
  para evitar el recorte, pero la mayoría de las descripciones largas
  dejan de necesitar ese tercer renglón directamente, dando una leyenda
  más compacta y prolija. Bajar la letra achica el alto natural de cada
  descripción, así que `_AJUSTE_ALTO_MUESTRA_LEYENDA_REGULAR`/`..._
  AISLADA` (13/28) y `_AJUSTE_EXTRA_MUESTRA_CON_DOMINGO` (9) se
  volvieron a medir desde cero con el ancho y la letra ya corregidos —
  no alcanzaba con reusar los valores de la ronda anterior. Mismo
  hallazgo YA documentado de rondas previas: el dataset real de
  `shot_oferta.py` no coincide exactamente con el dataset mínimo de los
  tests (`_AJUSTE_ALTO_MUESTRA_LEYENDA_REGULAR` terminó en 9, no en el
  13 que alcanzaba en el dataset de test, para no pasarse del alto
  disponible con la captura real) — la tanda final de valores quedó
  verificada contra las dos capturas reales antes de darla por cerrada.

- **"La grilla está bien, solo dale más largo para que el scroll
  horizontal no tape lo último que se tendría que ver de la grilla, en
  este caso el horario de las 21hs con su línea inferior incluída."**
  Bug real, no puntual de esta pantalla en su causa pero sí en su
  efecto: `_construir_tabla` (`GrillaOperativaWidget`, compartida por
  Reservas, Novedades, Grilla semanal y Oferta) calcula el alto mínimo
  de `self.tabla` como la suma exacta de sus filas — correcto mientras
  la tabla no necesite scroll horizontal, pero en Oferta (la única
  pantalla donde esta grilla queda lo bastante angosta como para
  necesitarlo de forma habitual, con los seis días de la semana como
  columnas) la barra de scroll horizontal, al aparecer, le come al
  VIEWPORT el alto de su propia altura — con el widget dimensionado
  justo para la suma de filas, ese consumo tapaba la última fila
  (21:00) junto con su línea inferior, quedando a mitad de camino entre
  la última hora visible y la barra.

  Método nuevo, opt-in, `GrillaOperativaWidget.reservar_alto_scroll_
  horizontal()`: suma al alto mínimo de la tabla el valor de `QStyle.
  PM_ScrollBarExtent` (el alto real que el estilo activo le da a una
  barra de scroll horizontal) — sobra un poco de margen en blanco si la
  barra no llega a aparecer en algún caso puntual, pero nunca vuelve a
  faltar cuando sí aparece. Solo lo llama Oferta; no afecta al resto de
  los usos de esta grilla compartida. Con la grilla mostrando "modo
  regular" por default (el mismo `combo_modo` de siempre) y `fijar_modo(
  "regular")` sin disparar `currentIndexChanged` porque el índice no
  cambia, esta pantalla nunca vuelve a reconstruir la grilla de Regular
  después de armar la UI — el mismo motivo, ya documentado en rondas
  anteriores para otros métodos opt-in, por el que hacía falta que
  `reservar_alto_scroll_horizontal()` reaplique de una el alto extra
  (llamando a `_actualizar_grilla()`) si la tabla ya tiene filas armadas
  al momento de llamarlo, en vez de esperar a una reconstrucción real
  que en el modo por defecto nunca iba a llegar.

Tests nuevos: `test_gui_grilla_operativa.py`
(`test_reservar_alto_scroll_horizontal_suma_el_alto_de_la_barra`,
`test_reservar_alto_scroll_horizontal_es_opt_in`); `test_gui_oferta.py`
(`test_referencias_de_colores_sin_recorte_al_ancho_real_renderizado` —
el test de regresión real de este bug, ver el detalle de arriba;
`test_grilla_reserva_alto_para_que_el_scroll_horizontal_no_tape_la_
ultima_fila`, que confirma que el viewport de la tabla alcanza para
mostrar la suma completa de sus filas con la barra de scroll horizontal
ya presente).

### Octava vuelta: "inmovilizar paneles" en la grilla — columnas y filas
### de encabezado siempre visibles al escrolear

Pedido de la clienta sobre la grilla embebida de Oferta de consultorios:
"¿se puede dejar inmóvil la columna que dice día de la semana, unidad,
consultorio, tipo de bloques y horarios, y que lo que se escrolee sea
solo lo que está a la derecha?" — mismo concepto que "inmovilizar
paneles" de Excel. Antes de implementar se consultaron dos decisiones
(`AskUserQuestion`):

- **Alcance**: "solo Oferta de consultorios" por ahora — es la única
  pantalla donde esta grilla necesita scroll horizontal de forma
  habitual (ver rondas anteriores); la clienta pidió el cambio a las
  demás pantallas con esta grilla (Reservas, Novedades, Grilla semanal)
  solo si queda conforme con lo que ve acá.
- **Filas de encabezado al escrolear hacia abajo**: "fijar también el
  encabezado arriba" — no solo las columnas de la izquierda, también
  Día de la semana/Localidad/Edificio/Unidad/Consultorio quedan fijas
  arriba; solo se escrolea el bloque de datos, en las dos direcciones.

### Mecánica (`GrillaOperativaWidget.activar_filas_y_columnas_fijas`, opt-in)

`QTableWidget` no tiene un "inmovilizar paneles" nativo, y menos con
celdas armadas a mano vía `setCellWidget` (no hay un modelo compartido
que dos vistas puedan mirar en simultáneo, como en el ejemplo oficial
de Qt para una sola columna fija). Se arman tres tablas más chicas,
superpuestas ENCIMA de `self.tabla` con `setGeometry` (no dentro de
ningún layout — `self.tabla` sigue viviendo en el suyo, sin cambios):
`_tabla_esquina` (la intersección fija de arriba a la izquierda: filas
de encabezado × columnas Tipo de bloque/Horario), `_tabla_fila_fija`
(el resto de las filas de encabezado, con las mismas columnas de datos
que `self.tabla`) y `_tabla_columna_fija` (el resto de las columnas
fijas, con las mismas filas de datos que `self.tabla`) — entre las
tres cubren exactamente la porción que tiene que quedar fija, sin
superponerse entre sí.

Contenido: `_poner_texto_encabezado`/`_poner_texto_dato_fila` (los dos
únicos puntos por los que pasa CUALQUIER celda de encabezado/Tipo de
bloque/Horario, ver "Séptima vuelta" más arriba) duplican cada celda
hacia la tabla fija que corresponda además de escribirla en `self.tabla`
como siempre — un widget no puede tener dos padres, así que cada celda
se construye dos veces (instancias separadas de `_EtiquetaGrilla`, no
un problema: son widgets baratos y sin estado compartido). Ningún
llamador de estos dos métodos (`_agregar_encabezado_agrupado`,
`_agregar_encabezado_consultorio`, `_agregar_columna_tipo_bloque`, el
loop de horas de `_construir_tabla`) tuvo que tocarse — la duplicación
queda encapsulada ahí adentro, agnóstica de quién llama.

**Primer intento fallido, documentado para no repetirlo**: la primera
versión ocultaba las columnas/filas fijas en `self.tabla`
(`setColumnHidden`/`setRowHidden`) para que su propio scroll arrancara
directo en la primera fila/columna de DATOS, alineado 1 a 1 con las
tablas fijas sin necesitar ningún descuento de offset al sincronizar
los scrollbars. Se probó y resultó un error real, no solo cosmético:
Qt reacomoda el contenido VISIBLE de una tabla para no dejar hueco
donde antes había algo oculto — con las filas de encabezado ocultas,
las filas de DATOS se corrían hacia arriba para ocupar ese lugar, y
terminaban tapadas por `_tabla_fila_fija` (que se queda fija arriba)
en vez de aparecer debajo de ella. Confirmado con una captura de
prueba: la reserva "R1" cargada en la fila 9:00 desaparecía por
completo de la pantalla.

**Solución real**: `self.tabla` NO se toca — sigue con todas sus
filas/columnas visibles, escroleando en las dos direcciones exactamente
como antes de este pedido. Las tres tablas fijas, superpuestas encima,
simplemente TAPAN (con el contenido correcto, duplicado) la porción
que no tiene que scrollear; lo que hay debajo de ellas en `self.tabla`
en ese momento (sea la fila 0 sin scrollear, o cualquier fila de datos
después de scrollear) es irrelevante porque nunca se ve. Como ninguna
fila/columna se oculta, reenviar el VALOR del scrollbar de `self.tabla`
tal cual (sin ningún descuento) al de la tabla fija correspondiente ya
alinea perfectamente el contenido — confirmado con la matemática y con
una captura scrolleada al máximo en las dos direcciones (ver más
abajo). `setVerticalScrollMode`/`setHorizontalScrollMode` en
`ScrollPerPixel` (en las cuatro tablas) asegura que "el mismo valor" en
verdad signifique "el mismo desplazamiento en píxeles" en las dos.

Geometría (`_actualizar_geometria_tablas_fijas`): posiciona las tres
tablas fijas relativas a `self.tabla.viewport().pos()` (después del
borde/frame), midiendo el ancho/alto fijo sobre `_tabla_esquina` (no
sobre `self.tabla` directo — un cambio defensivo, no necesario hoy que
`self.tabla` no oculta nada, pero deja la cuenta blindada por si algún
día `self.tabla` llegara a ocultar alguna fila/columna por otro
motivo: Qt devuelve 0 de ancho/alto para una fila/columna oculta sin
importar lo que se le haya puesto con `setColumnWidth`/`setRowHeight`
— exactamente el bug que hizo fallar el primer intento, pero en la
MEDICIÓN en vez de en el contenido). Se recalcula con un
`eventFilter` en `self.tabla.viewport()` (dispara con cualquier
`QEvent.Type.Resize`) y, además, explícitamente al final de
`limitar_alto_grilla` — ese método achica `self.tabla` sin pasar por
`_construir_tabla`, así que sin este llamado extra las tablas fijas
podían quedar un instante con la geometría vieja (más alta) hasta que
el evento de resize llegara a disparar el filtro.

Verificación de punta a punta (scripts de geometría, no capturas para
la clienta — el comportamiento scrolleado no es algo que una captura
estática pueda mostrar bien): con más de un consultorio/día cargado, se
escroleó `self.tabla` al máximo horizontal y al máximo vertical (este
último forzando un tope con `limitar_alto_grilla`, ya que la grilla de
Oferta no lo usa y por eso normalmente nunca necesita scroll vertical
propio) y se confirmó en las dos capturas: las columnas Tipo de
bloque/Horario y las filas Día de la semana/Unidad/Consultorio quedan
fijas en su lugar, mostrando siempre el mismo contenido, mientras el
resto de la grilla (a la derecha/abajo) muestra los datos que
corresponden a la posición de scroll — sin ningún salto ni contenido
incorrecto.

Tests nuevos: `test_gui_grilla_operativa.py`
(`test_activar_filas_y_columnas_fijas_es_opt_in`,
`test_activar_filas_y_columnas_fijas_arma_las_tres_tablas_con_las_
dimensiones_correctas`, `test_activar_filas_y_columnas_fijas_duplica_
el_contenido`, `test_activar_filas_y_columnas_fijas_sincroniza_el_
scroll`, `test_activar_filas_y_columnas_fijas_geometria_cubre_la_
esquina_del_viewport`); `test_gui_oferta.py`
(`test_grilla_deja_fijas_las_columnas_y_las_filas_de_encabezado`, que
solo confirma que Oferta prende el mecanismo — el comportamiento del
mecanismo en sí queda cubierto en los tests de arriba).

### Novena vuelta: "inmovilizar paneles" en todas las pantallas con esta grilla

Después de ver la captura de Oferta con columnas/encabezado fijos, la
clienta pidió extender el mismo mecanismo a "todas las solapas del
sistema en el cual esté presente una grilla" — cumpliendo lo que había
quedado abierto en la ronda anterior ("solo Oferta por ahora... te pido
el cambio a todas las solapas si quedo conforme").

`GrillaOperativaWidget.activar_filas_y_columnas_fijas()` (el método
opt-in de la ronda anterior, sin cambios en su mecánica interna) pasa a
llamarse desde los seis usos restantes de esta grilla compartida,
sumado a Oferta:

- `reservas.py`: `_PanelReservasRegulares`/`_PanelReservasAisladas` (las
  dos solapas de "Reservas") — se llama al final del armado de
  `self.grilla`, después de `limitar_alto_grilla`/`agrandar_muestras_
  leyenda` (el resto de los métodos opt-in que ya usa esta pantalla),
  justo antes de agregar la grilla al layout. Sin ningún cambio de
  orden necesario: `limitar_alto_grilla` ya recalcula la geometría de
  las tablas fijas al final si el mecanismo está activo (ver el ajuste
  de robustez de la ronda anterior), así que da igual si se llama antes
  o después.
- `novedades.py`: `_PanelVacaciones`/`_PanelLicencias`/`_PanelAusencias`
  (las tres solapas con grilla de "Registro de ausencias") — estas tres
  pantallas nunca habían llamado ningún método opt-in de esta grilla
  compartida (ni `limitar_alto_grilla` ni `agrandar_panel_filtros`,
  nada); se suma solo esta llamada, sin tocar nada más de su armado.
- `grilla_operativa.py` (pantallas): `_PanelGrillaSemanal` (la solapa
  "Grilla semanal" de "Grilla y mensajería") — mismo criterio, una sola
  línea nueva antes de agregar la grilla al layout.

Verificación: sin ningún cambio de código en `GrillaOperativaWidget`
más allá de lo ya construido en la ronda anterior — solo se sumó el
llamado en seis lugares nuevos — la suite completa sigue dando los
mismos 15 fallos preexistentes de siempre (0 regresiones), confirmando
que el mecanismo es genuinamente agnóstico de quién lo usa. Capturas de
las cuatro pantallas (Reservas ×2, Registro de ausencias ×3 — con un
profesional elegido para que la vista previa muestre datos reales en
vez de quedar vacía, que es el comportamiento normal de esas tres
pantallas sin ningún profesional seleccionado, sin relación con este
cambio —, Grilla y mensajería) confirmaron visualmente que ninguna
quedó distinta a como se veía antes de prender el mecanismo: al no
necesitar scroll (todas menos Oferta caben enteras sin scrollear hoy),
las tres tablas fijas quedan invisiblemente superpuestas mostrando
exactamente el mismo contenido que ya se veía, listas para cuando algún
día haga falta scrollear (más consultorios, más días, una ventana más
chica).

Tests nuevos: `test_gui_reservas.py`
(`test_grillas_de_reservas_dejan_fijas_columnas_y_encabezado`, las dos
solapas); `test_gui_novedades.py`
(`test_grillas_de_registro_de_ausencias_dejan_fijas_columnas_y_
encabezado`, las tres solapas); `test_gui_grilla_y_mensajeria.py`
(`test_grilla_semanal_deja_fijas_columnas_y_encabezado`) — los tres
solo confirman `grilla._filas_columnas_fijas is True` en cada panel,
mismo criterio que el test equivalente de Oferta (el comportamiento del
mecanismo en sí ya está cubierto a fondo en `test_gui_grilla_
operativa.py`, no hace falta repetirlo por pantalla).

## DC-05 §1.1/§2.1: confirmado resuelto, más un hueco adyacente corregido en Lista de espera

Hallazgo de la auditoría DC-01/DC-10 (#17, v2: 🔸 PARCIAL / posible
decisión consciente — pedía confirmación antes de tocar nada porque el
v2 había encontrado un comentario en `grilla.py` ("Vacaciones y
ausencias NO afectan esta grilla") que parecía contradecir el hallazgo
viejo ("Registrar vacaciones o licencias no libera el consultorio para
aisladas de otro profesional"), sin estar seguro de si eran dos cosas
distintas.

**Confirmado: son dos cosas distintas, y el hallazgo original ya está
resuelto.** `verificar_conflictos_aislada` (`app.negocio.reservas`, el
gate real que corre al confirmar una reserva aislada) ya chequea
`esta_ausente` + `tiene_vacacion` + `tiene_licencia` — las tres liberan
el consultorio para asignárselo a otro profesional; los docstrings de
`tiene_vacacion`/`tiene_licencia` (`app.negocio.vacaciones`/`licencias`)
hasta citan "DC-05 §1.1"/"§2.1" explícitamente. El comentario de
`grilla.py` es sobre `calcular_ocupacion_regular` — la grilla semanal de
REFERENCIA visual (un patrón genérico por día de la semana, promediado
para todo un mes, usada en Oferta/Disponibilidad/Reservas/Novedades/
Grilla semanal) — que el documento pide explícitamente que ignore
excepciones puntuales. No hizo falta tocar nada de esa parte.

**Hueco real encontrado al investigar, corregido de paso** (consultado
con la clienta antes de tocarlo, no es parte del hallazgo #17 en sí):
`calcular_ocupacion_fecha` (`app.negocio.grilla` — ocupación de una
fecha PUNTUAL, no un día de semana genérico; DC-03 Mensaje 2 Variante B,
hallazgo #13, usada por Lista de espera para matchear pedidos contra
disponibilidad real día por día) solo chequeaba `esta_ausente`, dejando
afuera `tiene_vacacion`/`tiene_licencia` — mismo tipo de corrección que
ya tenía `verificar_conflictos_aislada`, aplicada acá con el mismo
criterio exacto: una reserva regular no ocupa esa fecha si el
profesional está ausente, de vacaciones O de licencia ese día.

Tests nuevos en `tests/test_grilla.py`: `test_ocupacion_fecha_libera_
por_vacacion_puntual`/`test_ocupacion_fecha_libera_por_licencia_
puntual` (mismo patrón que el ya existente `test_ocupacion_fecha_
libera_por_ausencia_puntual` — confirman que la fecha dentro del período
libera el consultorio y que OTRA fecha fuera de ese período sigue
ocupada).

## DC-07 §6: Oferta de consultorios — valor en el pie de cada foto,
## Apto camilla solo para no activos, Edificio/Localidad solo si hay más de uno

Hallazgo de la auditoría DC-01/DC-10 (#32, confirmado parcialmente ❌
SIGUE en el v2 solo para el punto de "Apto camilla"; los otros dos
puntos del v1 — "estructura de secciones distinta a la documentada" y
"el valor no queda debajo de cada foto sino aparte" — habían quedado
sin re-verificar). No se tiene el texto original de DC-07 §6 en el
repositorio (mismo caso que DC-06 §3 en su momento) — consultada la
clienta, eligió que se propusiera un diseño a partir del resumen del
hallazgo en vez de pasar el documento.

Investigando antes de proponer nada: el propio docstring de
`tabla_fotos` (`app/pdf/fotos_pdf.py`) ya anticipaba la solución para
"Oferta de consultorios por búsqueda" vía su parámetro
`pie_personalizado` — un pie de foto totalmente a medida, documentado
ahí desde que se armó esa función, nunca usado hasta ahora por ningún
llamador. Comparado contra los PDF hermanos: Propuesta siempre
anonimiza y muestra "✔ Apto camilla"; Disponibilidad nunca anonimiza y
nunca la muestra; Oferta (el único de los tres que depende del
profesional dueño del pedido puntual) no mostraba la aclaración en
ningún caso — bug real, confirmado contra el criterio de los otros dos.

Antes de implementar se le mostraron a la clienta, en varias rondas,
ejemplos concretos (primero texto, después PDF reales generados con
datos de prueba, antes/después) para cada decisión de diseño — mismo
criterio de "mostrar antes de implementar" ya usado para otras
funcionalidades de esta lista:

- **Estructura de secciones**: no se tocó — sin un documento DC-07 §6
  real contra el que comparar, no hay una fuente de verdad confiable
  de cuál sería "la estructura correcta"; se dejó la actual (3
  secciones: Criterios de búsqueda → Coincidencias → Consultorios que
  intervienen en las ofertas) tal cual.
- **"✔ Apto camilla"**: se corrige para que aparezca únicamente cuando
  el pedido es de un profesional NO activo (anonimizado) — mismo
  criterio que Propuesta (que siempre anonimiza y siempre la muestra);
  un profesional activo sigue el criterio de Disponibilidad (nunca la
  muestra).
- **El valor "aparte"**: se elimina la lista de texto plano que iba
  DESPUÉS de las fotos (una línea "Consultorio N - unidad - Edificio:
  $valor/hora" por cada consultorio, repitiendo lo que ya mostraba el
  pie de cada foto sin el valor) y se mergea todo en un único pie por
  foto, vía `pie_personalizado` — mismo pie, con el valor adentro, sin
  texto repetido aparte.

Sobre el contenido final del pie, la clienta pidió además sumar
Localidad (no estaba en el pedido original de "el valor no queda
debajo de cada foto"): "Que se vea todo en la línea al pie de la foto
y suprimí la línea posterior. Al pie de la foto: consultorio, unidad,
edificio, localidad, valor y apto camilla si aplica." Y, en la vuelta
final de revisión (ya con dos PDF de ejemplo mostrando Edificio y
Localidad siempre presentes): "Si, conforme. Lo único, aclarar solo
localidad y edificio cuando haya más de uno, repito por las dudas" —
Edificio y Localidad dejan de mostrarse SIEMPRE y pasan a aclararse
solo cuando hay ambigüedad real dentro de ese PDF puntual.

### Implementación

`_pie_foto_oferta(imagen, anonimizar, decimales, *, mostrar_edificio,
mostrar_localidad)` (`app/pdf/oferta_pdf.py`, nueva) arma el pie único:
Consultorio + Unidad siempre, Edificio y Localidad cada uno CONDICIONAL
a su propio flag, valor siempre, y "✔ Apto camilla" solo si
`anonimizar` (NO activo) y el consultorio lo tiene. Localidad usa el
mismo fallback "(Sin localidad)" que el resto del sistema.

`_bloque_consultorios_intervinientes` calcula los dos flags UNA sola
vez para todo el PDF (no por grupo de edificio dentro del loop), antes
de recorrer `ids_edificio_orden`:
- `mostrar_edificio` reusa tal cual `multi` (`len(ids_edificio_orden) >
  1`), que esa función ya calculaba desde antes de este pedido para
  decidir si imprime el encabezado "Edificio {Nombre}" por grupo —
  mismo criterio exacto, sin duplicar el cálculo: si solo hay un
  edificio interviniendo, ni el encabezado ni el pie lo mencionan; con
  más de uno, los dos lo hacen.
- `mostrar_localidad` es nuevo: `len({img["DomicilioLocalidad"] for img
  in imagenes}) > 1` — sobre las imágenes (no sobre `consultorios`, que
  no trae Localidad), porque es lo único con esa columna disponible
  (`imagenes_de_consultorios`, ver abajo). Un edificio sin localidad
  cargada cuenta como un valor (`None`) distinto de cualquier localidad
  real — si ese es el único caso distinto entre todas las fotos, sigue
  siendo "más de uno" y se aclara igual (ambigüedad real: alguna foto
  es de un edificio con localidad y otra no).

`app/pdf/fotos_pdf.py::imagenes_de_consultorios` suma `DomicilioLocalidad`
a su SELECT (`LEFT JOIN Localidad` vía `Edificio.IdLocalidad`, mismo
alias que el resto del sistema) — cambio en la consulta compartida por
los cuatro PDF que usan esta sección (Liquidación, Propuesta,
Disponibilidad, Oferta), inocuo para los otros tres porque ninguno lee
esa columna todavía.

### Tests

`tests/test_pdf_oferta.py` suma: `test_pie_de_foto_incluye_el_valor_sin_lista_aparte`
(el valor queda en el mismo pie, "Valor hora regular" — el texto de la
lista vieja — ya no aparece en ningún lado);
`test_apto_camilla_solo_para_profesional_no_activo` (aparece para "C",
no aparece para "R", mismo consultorio);
`test_pie_de_foto_sin_edificio_ni_localidad_con_uno_solo` (con un solo
edificio/localidad, el pie no los menciona);
`test_pie_de_foto_con_edificio_y_localidad_cuando_hay_mas_de_uno` (con
dos edificios en dos localidades distintas, el pie de cada foto
menciona ambos). El pre-existente `test_orden_consultorios_activo_por_
piso_y_departamento` (verifica el orden por piso vía el texto del pie)
necesitó sumar una `Imagen` por consultorio de prueba — antes se apoyaba
en la lista de texto aparte, que mostraba el Departamento de cada
consultorio sin necesitar ninguna foto cargada; al eliminarse esa lista,
el Departamento solo aparece a través del pie de una foto real.

Las aserciones sobre "✔ Apto camilla" se escriben sin el signo "✔"
(solo "Apto camilla", mismo criterio que los tests ya existentes de
Disponibilidad/Liquidación/Oferta por búsqueda): el extractor de texto
de PyMuPDF no siempre devuelve ese glifo tal cual con la fuente
embebida en el PDF (confirmado probando — el mismo PDF que se ve
correcto al abrirlo devuelve un carácter de control distinto al
extraer texto), así que el signo en sí no es un criterio de test
confiable en ningún PDF de este sistema.

## Reservas: resolución de Lista de espera 100% automática (auditoría #12)

Hallazgo de la auditoría DC-01/DC-10 (#12, DC-10 §2.2 paso 5): al
confirmar una reserva regular que coincide con un pedido Activo de Lista
de espera de ese profesional, el sistema preguntaba con un cartel Sí/No
("¿Marcar como resuelto el pedido de Lista de espera de este
profesional?") antes de marcarlo `Resuelto`. Pedido explícito de la
clienta sobre este hallazgo: "Pasalo a automático" — se saca el cartel
por completo, la resolución queda incondicional (siempre que haya
exactamente un pedido Activo de ese profesional; con más de uno sigue
quedando a criterio manual, no hay forma de saber cuál de todos se
acaba de cubrir, eso no cambió).

`app/gui/pantallas/reservas.py`: `_ofrecer_resolver_lista_espera`
(preguntaba, y solo si confirmaban llamaba `marcar_resuelto`) se
renombra `_resolver_lista_espera_si_corresponde` y llama `marcar_
resuelto` directo, sin ningún `QMessageBox.question` de por medio. Mismo
único call site de antes (al confirmar una reserva regular, después de
`crear_reserva_regular`).

Tests en `tests/test_gui_reservas.py`: el nombre del test que confirmaba
la resolución automática con un solo pedido se actualiza
(`test_crear_reserva_regular_resuelve_pedido_unico_de_lista_de_espera_
automaticamente`); se borra el que probaba la opción de decir "No" al
cartel (funcionalidad retirada); el de "no resuelve con más de un
pedido activo" se simplifica, sacando el monkeypatch de `QMessageBox.
question` que ya no hace falta.

## Lista de espera: botón "Confirmar reserva" (auditoría #22)

Pedido explícito de la clienta sobre el hallazgo #22 de la auditoría
("el detalle de cobertura está, pero no hay ningún atajo para iniciar
una reserva regular precargada desde un pedido seleccionado"): un botón
`botonPrimario`, "Confirmar reserva", a la izquierda de "Descartar
pedido", habilitado solo con una fila que tenga alguna cobertura real
(mismo criterio que ya decide `_mostrar_cobertura`). Al tocarlo, salta a
Reservas > Reservas regulares con la cobertura ya precargada (profesional,
consultorio, día(s), horario) — el operador la revisa y confirma con
"Crear reserva regular" de siempre, no se crea sola. El cierre del
pedido (pasar a "Resuelto") no necesitó ningún código nuevo:
`_resolver_lista_espera_si_corresponde` (DC-10 §2.2 paso 5) ya lo hacía
solo apenas se crea cualquier reserva regular del profesional.

Antes de tocar código se le planteó a la clienta, y confirmó
entendimiento, sobre tres puntos:

- **Ver la cobertura antes de accionar el botón**: ya existe — el
  cuadro "Cobertura de la coincidencia seleccionada" (`_mostrar_
  cobertura`) ya muestra día/horario/consultorio al seleccionar la fila,
  antes de tocar ningún botón.
- **Con más de una opción de consultorio, ¿cuál toma?** El primer grupo
  en orden de días de la semana (Lunes primero) — ver `grupos_cobertura`
  más abajo. Si la cobertura necesita más de un grupo para cubrir todo
  el pedido, un cartel previo lista TODAS las partes antes de saltar a
  Reservas (ver el tercer punto).
- **¿La opción (a) puede confundir al operador?** Sí, podía — se
  detectó un problema real al diseñarla: el cierre automático del
  pedido se dispara con la PRIMERA reserva regular creada del
  profesional, no con "cubrir todo lo pedido". Con una cobertura de
  varias partes, confirmar solo la primera ya marca el pedido
  "Resuelto" aunque falte cargar el resto — si el operador tuviera que
  volver a Lista de espera para la parte 2, el pedido ya no aparecería
  ahí (solo lista pedidos Activos). Se resolvió con una COLA interna en
  Reservas (ver `precargar_desde_pedido` más abajo): el operador nunca
  necesita volver a Lista de espera — cada "Crear reserva regular"
  exitoso precarga sola la parte siguiente, dentro de la misma pantalla,
  y el pedido recién se marca Resuelto cuando no queda ninguna parte
  pendiente.

### `grupos_cobertura` (`app/negocio/lista_espera.py`)

Agrupa los tramos de una `Coincidencia` por (consultorio, horario) —
cada grupo es lo que SÍ se puede cargar en una sola `ReservaRegular`
(`crear_reserva_regular` toma un solo horario por vez, ese es el límite
real, no uno inventado para esta funcionalidad). Un pedido Verde con un
solo bloque da un único grupo; pero Verde solo garantiza un ÚNICO
consultorio en todo el pedido, no un único horario — un pedido con dos
bloques de horario distinto (ej. "martes 9-12" + "jueves 14-17", mismo
consultorio los dos) sigue necesitando dos grupos. Lo mismo, por el
motivo contrario, si la cobertura combina más de un consultorio
(Amarillo/Naranja/Rojo). Los grupos quedan ordenados por el día de la
semana más temprano de cada uno.

### `precargar_desde_pedido` (`_PanelReservasRegulares`, `app/gui/
pantallas/reservas.py`)

Carga el primer grupo en el formulario (reusa `_seleccionar_ubicacion`,
ya existente para "Modificar reserva") y guarda el resto en
`self._cola_precarga_pedido`. `_crear()` suma, al final, un chequeo
nuevo: si queda algo en la cola, precarga la parte siguiente Y
`return`s ahí mismo — sin llamar a `_resolver_lista_espera_si_
corresponde` ni a `_resetear_formulario()` todavía. Recién cuando la
cola queda vacía (el caso de siempre, o la última parte de una
cobertura de varias) sigue el camino de siempre: resuelve el pedido
Activo del profesional si corresponde, y resetea el formulario. En el
uso manual de toda la vida la cola siempre está vacía, así que el
comportamiento no cambia en nada.

### `VentanaPrincipal.ir_a_seccion` (`app/gui/main_window.py`)

Primera vez que una pantalla necesita saltar a otra en todo el sistema
— no había ningún mecanismo para esto. Se sumó un método chico y
reusable en vez de algo hecho a medida para este botón puntual: busca
la `Seccion` por nombre, la selecciona en el menú lateral (como si el
operador hubiera clickeado ahí) y devuelve su widget. `_PanelListaEspera.
_confirmar_reserva` llega a la ventana con `self.window()` (hasta dónde
cuelga el panel en tiempo real) en vez de recibirla por parámetro — esta
pantalla también se instancia sola en los tests, sin ventana principal
de verdad detrás, así que el método chequea `hasattr(ventana, "ir_a_
seccion")` antes de usarlo y no hace nada si no está (en vez de romper).

### GUI (`app/gui/pantallas/lista_espera.py`)

`_texto_lugar` (nuevo, a nivel de módulo) factoriza el armado "{Edificio}
- {Unidad} - Consultorio {N}" que `_mostrar_cobertura` ya tenía inline,
para reusarlo también en el cartel de "Confirmar reserva". Con más de
un grupo, el cartel (`QMessageBox.question`) enumera "Parte 1/N",
"Parte 2/N"... con el detalle de cada uno, antes de preguntar si
continuar — si el operador dice que no, no pasa nada (ni navega ni
precarga).

Tests nuevos: `tests/test_lista_espera.py` (`grupos_cobertura` — Verde
de un solo grupo, Verde con horarios distintos en dos grupos, Amarillo
combinando dos consultorios en dos grupos, orden por día de la semana,
lista vacía sin tramos); `tests/test_main_window.py` (`ir_a_seccion`
selecciona y devuelve el widget, nombre inexistente devuelve `None` sin
romper); `tests/test_gui_reservas.py` (`precargar_desde_pedido` carga
el primer grupo y deja el resto en cola, avanza de parte en parte y
recién resuelve el pedido al final, con un solo grupo resuelve de una);
`tests/test_gui_lista_espera.py` (botón deshabilitado sin selección o
sin cobertura, habilitado con cobertura, un solo grupo navega sin
preguntar nada, más de un grupo avisa con el detalle de las partes
antes de navegar, cancelar el cartel no navega, el pedido se cierra
solo al confirmar en Reservas, instanciada sola sin ventana principal
no rompe).

## Disponibilidad (las tres solapas): batch completo (#14.x del documento)

Decimocuarta tanda de `v0.11.2026.10`, cerrando la sección
"DISPONIBILIDAD". 1.2 (selector de profesional)/1.5 (`excluir_tabla_
del_tab`)/1.7 (foco visible)/1.8 (líneas de grilla)/1.10 (fecha con día
de semana + sábado en negro, 1.13) ya estaban resueltos desde tandas
anteriores en las tres solapas (confirmado leyendo el código). Lo que
faltaba era 1.3 (orden de unidad) en dos de las tres, 1.4 en las tres
(con un hallazgo real sobre Oferta: no aplica, decisión previa ya
documentada) y los puntos propios de cada una.

### Oferta de consultorios

- **1.3 — orden de Unidad**: `_cargar_unidades` ordenaba por
  `(NombreEdificio, Departamento)` alfabético puro — mismo hueco ya
  corregido en otras pantallas en rondas anteriores (`clave_orden_
  unidad`, de `app.pdf.estilos`), nunca cerrado acá. Corregido con el
  mismo helper y mismo criterio PB/EP/piso ascendente.
- **1.4 — confirmado que NO aplica, decisión previa documentada**: la
  propia función `_nueva_busqueda` ya tenía, desde una ronda anterior,
  el comentario "Único punto que limpia el formulario a propósito —
  entrar y salir de la pantalla NO lo resetea (confirmado por la
  clienta: la última búsqueda queda cargada tal cual se la dejó)" —
  mismo criterio ya aplicado en Liquidaciones (Estado de cuenta):
  cuando hay una decisión previa de la clienta que contradice la regla
  general nueva, se respeta la decisión previa, documentada acá de
  nuevo para que quede claro que no es un olvido sino algo
  deliberadamente sin tocar.
- **1.11**: ya cubierto — "Generar PDF" avisa la ruta generada,
  "Generar texto WhatsApp" abre un diálogo con el resultado. "Agregar
  franja"/"Quitar franja" no suman ningún cartel (operaciones de lista
  en memoria, con feedback visual inmediato) — mismo criterio que el
  resto del sistema para acciones chicas de UI sin consecuencia
  persistente.
- **"Reducir proporcional"**: no implementado — ambigüedad sin el texto
  original del punto a la vista, queda pendiente de una aclaración
  puntual antes de implementarse (mismo criterio que "autocierre de
  tanda" de Pagos).

### Lista de espera

- **1.3 — orden de Unidad**: mismo hueco exacto que Oferta, en
  `_cargar_unidades` — corregido con el mismo helper.
- **1.4 — hueco real, `reiniciar()` nuevo**: a diferencia de Oferta,
  esta pantalla no tiene ninguna decisión previa documentada que
  contradiga la regla general — `showEvent` solo enfocaba Profesional,
  sin resetear nada del formulario "Nuevo pedido" (Profesional,
  cascada Localidad/Edificio/Unidad, días, tipo O/Y, horario, cantidad
  de horas, bloques pendientes, combinación de bloques/consultorios,
  características, comentarios, y el modo "editando" si había uno en
  curso). `reiniciar()` nuevo (llamado desde `showEvent`, descubrible
  por F3) vuelve todo a su default de recién construida.
- **Confirmar eliminar pedido**: `_descartar` borraba el pedido sin
  preguntar nada — el pedido no se vuelve a ver después (la tabla solo
  lista Activos), así que se suma un `QMessageBox.question` con el
  nombre del profesional antes de marcarlo Descartado, más un
  `QMessageBox.information` de éxito al terminar.
- **"Renombrar botones" / "Editar pedido"**: investigado, ya resuelto
  de una ronda anterior (#22) — "Editar pedido" ya existe como tercer
  botón, con su propio flujo de precarga del formulario
  (`_cargar_pedido_en_formulario`) — ningún cambio de código hizo
  falta. Mismo criterio documentado otras veces en este archivo: el
  checklist de trabajo es un resumen propio armado sin el texto
  original, así que a veces señala algo que investigar y resulta ya
  estar cubierto.

### Archivos para enviar

- **1.4 — hueco real, `reiniciar()` nuevo**: el único estado de esta
  pantalla es `_tipo_seleccionado` (qué documento se eligió ver) — sin
  resetear, volver a la solapa seguía mostrando la vista previa del
  último documento elegido. `reiniciar()` nuevo lo vuelve a `None` y la
  Vista previa al texto de ayuda default.

Tests nuevos: `tests/test_gui_oferta.py`
(`test_unidades_quedan_en_orden_pb_ep_piso_no_alfabetico`);
`tests/test_gui_lista_espera.py`
(`test_descartar_pide_confirmacion_y_no_descarta_si_se_cancela`,
`test_reiniciar_vuelve_el_formulario_de_nuevo_pedido_al_default`,
`test_unidades_quedan_en_orden_pb_ep_piso_no_alfabetico`);
`tests/test_gui_archivos_varios.py` (`test_reiniciar_vuelve_a_sin_
seleccion`). Suite combinada `test_gui_oferta.py`+`test_gui_lista_
espera.py`+`test_gui_archivos_varios.py`+`test_gui_disponibilidad.py`:
145 passed. Suite completa: 2484 passed, sin regresiones (un
segfault intermitente de `grilla_operativa.py::paintEvent` apareció en
una corrida y no se reprodujo en la siguiente — mismo hallazgo de
estabilidad ya documentado más arriba en este archivo, WA_
StyledBackground + paintEvent manual bajo la plataforma `offscreen`,
no relacionado con los cambios de esta tanda).


## Oferta de consultorios: bloque máximo dentro del rango buscado + aclaración de bloques rígidos

Hilo nuevo. Tres pedidos sobre el motor de búsqueda de disponibilidad
(`app.negocio.oferta_busqueda`), distinto del resto del sistema:

### 1. `cantidad_horas_minimas` es un mínimo, no un techo

"Si pongo como requisito que con una hora alcanza para cubrir el
pedido, el sistema ofrece solo la primera hora del rango. Necesito que
ofrezca el bloque TOTAL disponible, luego el profesional decide dentro
del bloque qué hora tomar." Aclarado con la clienta antes de tocar
código (el primer ejemplo que dio se salía del rango buscado): el
bloque ofrecido nunca puede exceder `[hora_desde, hora_hasta)` de la
búsqueda — "si pongo un rango de una hora dentro de 9 a 13hs no me
tiene que ofrecer la hora de las 8hs; si pongo de 8 a 13hs ahí sí."

`_opciones_con_duracion` (`oferta_busqueda.py`) probaba únicamente
ventanas de la duración MÍNIMA exacta (`cantidad_horas_minimas`, o todo
el rango si no se puso), devolviendo la primera que cerraba — por eso
"libre de 9 a 12" con 1 hora mínima ofrecía 9-10 y nada más. Ahora
prueba primero el rango completo pedido y lo va achicando de a una hora
recién si no cierra (a igual longitud, sigue preferiendo el inicio más
temprano, mismo criterio de antes), sin agrandarlo nunca más allá de lo
buscado. El profesional ve el bloque real completo dentro de ese techo.

Tests nuevos: `tests/test_oferta_busqueda.py`
(`test_cantidad_horas_minimas_ofrece_el_bloque_mas_grande_no_solo_el_
minimo` — libre 9 a 12 dentro de una búsqueda 9-13, ofrece el bloque
entero; `test_cantidad_horas_minimas_nunca_ofrece_horas_fuera_del_
rango_buscado` — libre 8 a 13, búsqueda desde las 9, nunca ofrece la
hora de las 8). El test preexistente
`test_cantidad_horas_minimas_encuentra_subrango` sigue pasando sin
tocarlo: en ese caso el bloque libre real YA era exactamente la
duración mínima, así que no hay nada más grande para ofrecer.

### 2. Aclaración de bloques rígidos en el documento (PDF y WhatsApp)

"Cuando la oferta implique bloques rígidos, que se vea una aclaración
similar a las de las liquidaciones aclarando cuáles son esas horas y
que se deben tomar juntas sin fraccionar." Confirmado con la clienta:
va como comentario GENERAL del documento (mismo lugar que los avisos de
edificio/hora aislada superpuesta), no repetido línea por línea.

`bloques_rigidos_comentario(conn, listas_alternativas)`
(`app.negocio.oferta_busqueda_texto`, nueva — compartida por PDF y
WhatsApp, mismo patrón que `edificios_comentario`/`avisos_planos`):
recorre todos los tramos de todas las alternativas/opciones del
documento y, contra cada `BloqueRigido` activo cuyo `DiasLogica`
incluya el día de esa alternativa, chequea solapamiento de horas (mismo
criterio que `reservas.verificar_bloques_rigidos`, acá solo
informativo — todavía no se está reservando nada). Una línea por cada
(bloque, día) realmente involucrado, sin duplicar aunque varios tramos
lo repitan: "El tramo de 9 a 11hs de los Lunes es un bloque rígido: hay
que tomarlo completo, sin fraccionarlo." Insertada en
`_texto_comentario` (PDF) y en el armado de `comentario` (WhatsApp),
entre los avisos de edificio y los de hora aislada superpuesta.

La base sembrada por defecto (`sembrar_bloques_rigidos`) ya trae dos
bloques rígidos reales (9-11hs y 18-21hs) — varios tests preexistentes
de Oferta que buscaban justo en esas franjas (`_busqueda_simple`,
9-11hs) empezaron a mostrar el comentario nuevo de rebote; se
corrigieron pasando un horario fuera de esas franjas donde el test en
sí no necesitaba esas horas puntuales, o desactivando los bloques
rígidos de la base para el único test que sí necesitaba mantener
exactamente "9 a 11hs" en sus aserciones.

Tests nuevos: `tests/test_pdf_oferta_busqueda.py`/`tests/
test_oferta_busqueda_whatsapp.py`
(`test_comentario_aclara_bloque_rigido_involucrado`,
`test_comentario_sin_bloque_rigido_involucrado_no_lo_menciona`).

## Oferta de consultorios: nota de bloques rígidos pasa a texto único editable

Seguimiento del hilo anterior (ver `docs/historial/disponibilidad.md`,
"Oferta de consultorios: bloque máximo..."): la aclaración de bloques
rígidos armaba una línea distinta por cada (bloque, día) involucrado en
la oferta. Pedido de la clienta: "no me gusta que se detalle lo mismo
día por día" — un ÚNICO texto fijo para todos los casos, y que sea
editable desde "Textos del sistema" (mismo mecanismo que el resto de
los mensajes automáticos, `app.negocio.plantillas_texto`).

`hay_bloque_rigido_involucrado(conn, listas_alternativas)`
(`oferta_busqueda_texto.py`, reemplaza a `bloques_rigidos_comentario`):
ahora solo devuelve `bool` — SI corresponde mostrar la nota, nunca
arma texto. El texto en sí es la plantilla nueva
`oferta_busqueda_nota_bloques_rigidos` (`DEFAULT_OFERTA_BUSQUEDA_
NOTA_BLOQUES_RIGIDOS`, sin variables — "Este texto no tiene variables
— es fijo, igual para cualquier pantalla", mismo criterio que la ayuda
F1), con el texto que pasó la clienta de ejemplo inicial. Se resuelve
con `resolver_plantilla` tanto en el PDF (`_texto_comentario`) como en
el WhatsApp (mismo bloque `comentario`) — aparece en el mismo lugar de
siempre (la sección "Comentario"), sigue condicionado a que la oferta
realmente toque un bloque rígido activo (no se muestra siempre).

Tests actualizados: `tests/test_pdf_oferta_busqueda.py`/`tests/
test_oferta_busqueda_whatsapp.py` (`test_comentario_aclara_bloque_
rigido_involucrado` ahora compara contra el texto de fábrica completo
en vez de los fragmentos día/hora de la versión vieja;
`test_comentario_de_bloques_rigidos_es_personalizable`, nuevo, confirma
que un texto guardado vía `guardar_texto_personalizado` reemplaza al
de fábrica en ambos documentos).

## Oferta de consultorios: layout (borde, ancho de columna, scroll al entrar) + lógica de combinación con "horas mínimas" (hilo nuevo, nov-2026)

Pedido explícito de la clienta, mismo hilo que el de Grilla semanal (ver
`docs/historial/grilla_mensajeria.md`): "se ve raro al ingresar al
sistema, luego con la navegación se va acomodando de una manera
distinta... no se ve la línea de la izquierda del cuadro de 'Franjas
agregadas a esta búsqueda'... achicá la columna al mínimo... la tercera
columna dejala del mismo ancho", más un bug de lógica en la búsqueda con
"con X horas alcanza".

**Layout:**

- **Borde izquierdo invisible de "Franjas agregadas a esta búsqueda"**
  (`self.lista_franjas`, oferta.py): el `QListWidget` no tenía ningún
  `objectName`/regla QSS propia — se quedaba con el marco nativo
  `StyledPanel` sunken de la plataforma, que en el estilo nativo de
  Windows (la PC real de la clienta) termina casi invisible de ese
  lado. Mismo criterio que el resto de los cuadros importantes del
  sistema (`QTableView`, `#muestraLeyenda`, botones, combos): se suma
  `objectName="listaFranjas"` + `QListWidget#listaFranjas { border: 1px
  solid #000000; }` en `estilos.py` — un borde negro explícito, parejo
  en los cuatro lados, que no depende del estilo nativo.
- **Columna "Franjas agregadas" al mínimo**: `panel_franjas` pasa de
  `setMaximumWidth(_ANCHO_BOTON_ACCION + 16)` a `setFixedWidth(_ANCHO_
  BOTON_ACCION + 8)`, con el margen horizontal del layout bajado de los
  9px default de Qt a 4px (mismo criterio que `_ESPACIADO_FORM` en
  Reservas) — la columna no puede terminar más ancha de lo que
  realmente necesitan los tres botones de abajo, y la diferencia
  (~32px medidos) queda para la grilla (columna 4). La tercera columna
  (el panel de Filtros de la grilla embebida, `_ANCHO_PANEL_FILTROS_
  GRILLA`) no se tocó, pedido explícito de la clienta.
- **"Se ve raro al ingresar, se acomoda distinto después de navegar"**:
  `self.splitter` reparte sus columnas la primera vez que resuelve su
  layout; la columna 1 (`panel_form`, el formulario de búsqueda) es la
  única de las tres sin ancho fijo/tope propio — su reparto inicial
  depende del `sizeHint` de un formulario largo, que puede calcularse
  antes de que la pantalla cuelgue de verdad del árbol de la ventana
  real con su hoja de estilos aplicada (mismo motivo ya documentado en
  `_PanelPromedios.showEvent`, Valores vigentes: un widget recién
  construido, todavía huérfano, mide con la fuente sin estilar). A
  diferencia de esa pantalla, acá nada volvía a pedirle al `QSplitter`
  que repartiera de nuevo sus columnas una vez mostrado de verdad —
  quedaba con el reparto inicial hasta que algún otro evento (cambiar
  de solapa y volver) forzaba un relayout real. `showEvent` ahora llama
  a `_reacomodar_columnas_splitter()` (y de nuevo vía `QTimer.
  singleShot(0, ...)`, mismo patrón que Reservas regulares/Grilla
  semanal, para la pasada ya con el layout de toda la ventana resuelto)
  — vuelve a pedirle al `splitter` que reparta sus columnas según el
  `sizeHint` ACTUAL (ya con el estilo real puesto) de `panel_form`,
  dejando la pantalla estable desde la primera entrada. No se pudo
  reproducir el síntoma exacto (barra de scroll apenas visible) en el
  sandbox offscreen con los tamaños de ventana probados — el fix aplica
  el mismo mecanismo ya probado para esta clase de bug en otras
  pantallas de este sistema.

**Lógica — "cantidad de horas dentro del rango" (horas mínimas)
devolvía solo UNA alternativa:** bug real reportado con un ejemplo
concreto: "si yo tengo un consultorio libre entre 8 y 18hs y otro entre
8 y 14hs, pongo una búsqueda para ese día de 9 a 18hs, con 4 horas
alcanza... me tendría que poner ambos consultorios como alternativa,
uno me tendría que decir de 9 a 18hs, y otro de 9 a 14hs, solo me pone
el de 9 a 18hs". `_opciones_con_duracion` (`app/negocio/
oferta_busqueda.py`) probaba, de mayor a menor longitud, una ÚNICA
ventana horaria compartida entre TODOS los consultorios candidatos, y
devolvía apenas encontraba alguna opción — el consultorio libre todo el
rango pedido "ganaba" en la primera vuelta (la más larga) y la función
nunca llegaba a probar una ventana más corta, así que la alternativa
más corta de otro consultorio (que también cumplía el mínimo) quedaba
afuera.

Nueva función `_opciones_individuales_por_consultorio` (+ `_mejor_
bloque_individual`): en vez de compartir una ventana entre todos, cada
consultorio candidato (de cualquier edificio del alcance) calcula POR
SU CUENTA el bloque más largo posible dentro de [hora_desde,
hora_hasta) que arranque con al menos la duración mínima pedida —
mismo criterio de "el más largo posible, el rango pedido como techo,
nunca agrandado" que ya tenía la función vieja, pero sin que el
consultorio con el bloque más largo le tape la alternativa (más corta)
a otro. Con el rango pedido completo (checkbox sin tildar) da
exactamente el mismo resultado que antes — un consultorio libre todo
el rango solo tiene UN bloque posible, el rango entero. Las opciones de
COMBINACIÓN (más de un consultorio a la vez, amarillo/naranja) siguen
sin cambios: se sigue ofreciendo como respaldo una sola (la primera que
cierra, no todas las combinaciones posibles) — el pedido de la clienta
era sobre consultorios que cubren solos, no sobre combinaciones.

Tests nuevos en `tests/test_oferta_busqueda.py`:
`test_cantidad_horas_minimas_ofrece_el_bloque_propio_de_cada_
consultorio` (reproduce el ejemplo exacto de la clienta: 9-18hs/9-14hs,
dos alternativas verdes separadas) y `test_cantidad_horas_minimas_
consultorio_que_no_llega_al_minimo_no_se_ofrece` (un consultorio con
menos horas libres que el mínimo pedido no se ofrece ni con un bloque
corto). Los tres tests viejos de `cantidad_horas_minimas` (subrango,
"bloque más grande no solo el mínimo", "nunca fuera del rango pedido")
siguen pasando sin tocarlos.

## Oferta de consultorios: default de combinación, orden de salida, scroll residual, avisos fuera del documento (hilo nuevo, nov-2026)

Cuatro pedidos puntuales de la clienta sobre esta misma solapa, en un
mismo mensaje.

**"Requisitos de búsqueda" arranca en "Sin combinación de
consultorios"** (antes "Combinar, mismo edificio", índice 2 del combo) —
`combo_combinacion.setCurrentIndex(0)` tanto en `_armar_ui` como en
`_nueva_busqueda` (el reset de "Nueva búsqueda"/F5). El caso más común
es buscar un consultorio que cubra todo el pedido solo.

**Orden de las alternativas en el PDF y el texto de WhatsApp**: día de
la semana (ya ordenaba bien — `_dias_seleccionados` en cascada Lunes→
Sábado para Regular, fecha calendario para Aislada), después localidad,
edificio, unidad (`clave_orden_unidad` — letras tipo PB/EP antes que
pisos numéricos, mismo criterio ya usado en toda la app) y consultorio.
Antes el orden dentro de cada día era el que diera una consulta SQL sin
`ORDER BY` — arbitrario. `_consultorios_candidatos`
(`app/negocio/oferta_busqueda.py`) suma Localidad/NombreEdificio/
Departamento a la fila de cada candidato (antes solo traía lo
imprescindible para resolver disponibilidad); `_clave_orden_opcion` +
`resolver_busqueda` ordenan `Alternativa.opciones` con esos datos,
usando el PRIMER tramo de cada opción como representante (en una
combinación, `_combinacion_subrango` ya arranca esa lista en la hora más
temprana). Al ordenarse accá, en el dato crudo, preview/PDF/WhatsApp
(que comparten `alternativas_planas`) quedan consistentes entre sí
solos, sin tocar cada consumidor por separado.

**Barra de scroll vertical mínima, todavía visible después del fix de
la ronda anterior** (que reacomodaba el ancho de las columnas del
splitter en `showEvent`, pero nunca tocó el ALTO): medido con un script
de geometría, `panel_form` (columna 1, el formulario de búsqueda, ~22
campos entre labels/combos/checks) es la columna más alta de las
cuatro y la que termina fijando el alto total — nunca tuvo un
`setSpacing` propio, así que usaba el espaciado nativo de Qt (6px) entre
cada ítem. `form.setSpacing(4)` (mismo criterio ya aplicado en Reservas,
`_ESPACIADO_FORM`) baja el `sizeHint` de esa columna de 692px a 646px
(46px recuperados) — confirmado que alcanza para que el escenario que
antes necesitaba scroll (un tamaño de ventana límite, medido con un
script) deje de necesitarlo.

**Avisos de hora aislada asignada: salen del PDF/texto, pasan a un
alerta en pantalla** — pedido explícito: el profesional no tiene por qué
ver ese dato interno del espacio. `_texto_comentario` (PDF) y el armado
de `bloque_comentario` (WhatsApp) ya no reciben/imprimen `avisos`;
`avisos_planos`/`avisos_para_documento` (nueva, `oferta_busqueda_
texto.py`) se usan en cambio desde `_PanelOferta._generar_y_mostrar`
(`oferta.py`) para un `QMessageBox.information` propio, antes de abrir
la previsualización — común a "Generar PDF" y "Generar texto WhatsApp",
un solo punto de entrada para los dos.

De paso, bug real encontrado al revisar el pedido ("si tengo alguna
reserva anterior a esa fecha... que no me avise"): `_avisos_aislada_
regular` recorría el MES completo de `fecha_desde` desde el día 1,
así que una búsqueda que arranca a mitad de mes podía avisar de una
hora aislada en una fecha ANTERIOR a la propia búsqueda — ruido sin
sentido, esa fecha no es parte de lo que se está ofreciendo. Ahora
arranca en `max(primer_dia_mes, fecha_desde)`.

Tests nuevos: `tests/test_gui_oferta.py`
(`test_combinacion_de_consultorios_arranca_en_sin_combinar`,
`test_generar_avisa_en_pantalla_hora_aislada_sin_mostrarla_en_el_
documento` — confirma las dos cosas a la vez: aviso en pantalla Y
ausencia en el PDF generado), `tests/test_oferta_busqueda.py`
(`test_opciones_ordenadas_por_localidad_edificio_unidad_consultorio`,
`test_regular_no_avisa_hora_aislada_anterior_a_la_fecha_desde`),
`tests/test_pdf_oferta_busqueda.py` (`test_comentario_incluye_aviso_
de_hora_aislada_con_un_solo_edificio` renombrado a `test_comentario_
no_incluye_aviso_de_hora_aislada`, invertido para confirmar la ausencia).

## "Detalle reducido" reemplazado por "Identificar unidad"/"Identificar consultorio", y nuevo "Comentarios" fijo (nov-2026)

Dos pedidos explícitos de la clienta en el mismo hilo, ambos tocando el
documento (PDF y texto de WhatsApp) de Oferta de consultorios:

**1. El check único "Detalle reducido (sin identificar el consultorio
puntual)" se reemplaza por dos checks en la misma línea**, debajo de
"Combinación con la próxima franja": "Identificar unidad" e
"Identificar consultorio", los dos activados por defecto (mismo
resultado que el default de siempre). Comportamiento pedido:
desactivar "Identificar unidad" desactiva de una "Identificar
consultorio" también (no tiene sentido identificar el consultorio sin
identificar antes la unidad que lo contiene) y la deja INHABILITADA
mientras tanto (`_PanelOferta._al_desmarcar_identificar_unidad`) —
reactivarla no la vuelve a tildar sola, el operador la tilda a mano si
la quiere de nuevo. Con las dos activadas se obtiene el detalle
completo de siempre (unidad + consultorio); con solo "Identificar
unidad" se reproduce EXACTO el viejo "detalle reducido" (unidad sin
consultorio); con las dos desactivadas (solo posible desactivando
primero "Identificar unidad") se obtiene un modo nuevo, "solo días y
horarios": ni unidad ni consultorio, y TAMPOCO el edificio (aunque la
búsqueda involucre más de uno) — nombrar el edificio sin la unidad
seguiría siendo identificar el lugar, lo que el modo justamente evita.

`CriteriosGlobales.detalle_reducido: bool` (`app/negocio/
oferta_busqueda.py`) se reemplaza por `identificar_unidad: bool = True`
/ `identificar_consultorio: bool = True`. `identificacion_efectiva`
(nueva, `app/negocio/oferta_busqueda_texto.py`) normaliza las dos
banderas a `(mostrar_unidad, mostrar_consultorio)` —
`identificar_consultorio=True` con `identificar_unidad=False` (que la
pantalla ya impide, pero un `CriteriosGlobales` armado a mano podría
pasar) no muestra ninguno de los dos. `detalle_tramo`/`lineas_opcion`
suman el parámetro `mostrar_unidad`; el comentario de direcciones de
edificio (`edificios_comentario`) también queda gateado por `mostrar_
unidad` (sin ningún edificio nombrado en las alternativas, aclarar su
dirección no tiene con qué correlacionarse, y de paso revelaría
ubicación exacta que el modo "solo días y horarios" quiere evitar).

**2. El texto del comentario del documento (PDF y WhatsApp) cambia a un
modelo fijo de tres líneas, SIEMPRE presentes** (pedido explícito, con
el texto exacto a usar): "Reservas regulares: ...", "Reservas
aisladas: ...", "Alternativas ofrecidas: ...". Reemplaza a la vieja
"nota de bloques rígidos" (`DEFAULT_OFERTA_BUSQUEDA_NOTA_BLOQUES_
RIGIDOS`, un único párrafo, condicionado a `hay_bloque_rigido_
involucrado` — si la búsqueda no tocaba un BloqueRigido activo, no se
mostraba nada) — el primer párrafo del texto nuevo cubre esa misma
información, pero ahora SIEMPRE, sin condición. La función `hay_
bloque_rigido_involucrado` queda sin uso (no se usaba en ningún otro
lado) y se elimina.

`DEFAULT_OFERTA_BUSQUEDA_COMENTARIOS_FIJOS` (`app/negocio/
plantillas_texto.py`) reemplaza a `DEFAULT_OFERTA_BUSQUEDA_NOTA_
BLOQUES_RIGIDOS` — mismo criterio que el texto que reemplaza: UN ÚNICO
texto editable desde "Textos del sistema" (clave `oferta_busqueda_
comentarios_fijos`), tres líneas separadas por salto de línea, cada
una ya con su etiqueta en texto plano ("Reservas regulares: ...") —
sin markup de WhatsApp (`*`/`_`) embebido en el texto editable, mismo
motivo que el resto de los textos compartidos entre PDF y WhatsApp en
este módulo (el PDF no entiende esa sintaxis). `comentarios_fijos`
(nueva, `oferta_busqueda_texto.py`) resuelve la plantilla y devuelve
la lista de líneas no vacías, compartida por los dos formatos.

Como el comentario ya no puede quedar vacío (las tres líneas fijas
siempre están), la sección deja de omitirse — y como ahora agrupa más
de un tipo de contenido (direcciones de edificio + los tres
comentarios fijos), el título pasa de "Comentario" a "Comentarios"
(pedido explícito, singular → plural) en los dos formatos.

Tests actualizados/nuevos: `tests/test_gui_oferta.py`
(`test_identificar_unidad_y_consultorio_arrancan_marcados`,
`test_desmarcar_identificar_unidad_desmarca_y_deshabilita_consultorio`,
`test_armar_criterios_refleja_los_dos_checks`),
`tests/test_pdf_oferta_busqueda.py`/`tests/test_oferta_busqueda_
whatsapp.py` (`test_detalle_reducido_omite_consultorio*` y
`test_detalle_reducido_no_muestra_valor` migrados a
`identificar_consultorio=False`; `test_solo_dias_y_horarios_omite_
unidad*` nuevos para el modo sin ubicación; `test_comentario_siempre_
presente_con_los_tres_textos_fijos` y `test_comentarios_fijos_son_
personalizables` reemplazan a los tests de la vieja nota de bloques
rígidos; `test_alternativa_unica_no_se_numera`/`test_combinacion_dos_
lineas_en_una_sola_alternativa` ajustados para no confundir "Alternativa
1" con el "Alternativas ofrecidas:" del comentario fijo, ahora siempre
presente).

## Previsualización siempre con detalle completo, comentarios opt-in individuales, "Seleccionar solo una opción por bloque" (nov-2026)

Batch de pedidos de la clienta sobre la pantalla de previsualización
("Previsualización de la oferta", `_DialogoPrevisualizacion`), más dos
bugs reportados aparte (pago de categoría A sin regenerar el
portapapeles; "PLACAS PARA LOS TIMBRES" duplicado — este último
investigado sin poder reproducirse con el código commiteado, la clienta
pidió dejarlo en stand-by hasta que vuelva a aparecer).

**1. Bug real: registrar/modificar/eliminar un pago (o deshacer el
último movimiento) a un profesional categoría A no actualizaba el
"Detalle reserva" del portapapeles.** Reservas aisladas ya regeneraba y
copiaba sola ese mensaje al confirmar/cancelar/modificar una reserva,
pero Pagos nunca lo hacía — ese mensaje incluye la línea de pagos del
mes/saldo pendiente, así que cualquier movimiento de pago lo deja
desactualizado. `_PanelRegistrarPago._actualizar_portapapeles_si_es_
aislada` (`app/gui/pantallas/pagos.py`), llamada desde las cuatro
acciones (`_registrar`/`_modificar`/`_eliminar`/`_deshacer_ultimo`,
pedido explícito de la clienta: "también Modificar/Eliminar/Deshacer"):
si el profesional es categoría A, regenera `mensaje_detalle_reserva_
aislada` con `periodo_actual` y lo copia, mismo mecanismo que Reservas.
Tests nuevos en `tests/test_gui_pagos.py` (uno por cada una de las
cuatro acciones, más uno confirmando que una categoría R no toca el
portapapeles).

**2. La previsualización ahora SIEMPRE identifica la ubicación
completa (Localidad si hay más de una/Edificio si hay más de uno/
Unidad/Consultorio), sin importar "Identificar unidad/consultorio" ni
la categoría del profesional.** Bug de diseño real: antes reusaba el
mismo texto que termina en el documento final (`lineas_opcion` con
`identificacion_efectiva(globales)` + `anonimizar` según categoría) —
al desactivar los checks para que el PROFESIONAL no identifique el
consultorio, la operadora perdía esa misma información en SU propia
pantalla de selección, justo donde más la necesita para decidir qué
tildar/destildar.

`previsualizar_documento` (`app/negocio/oferta_busqueda_texto.py`) ya
no usa `identificacion_efectiva`/`categoria_es_activa` para armar el
texto de cada fila — nueva `_lineas_opcion_previsualizacion` llama a
`detalle_tramo` siempre con `mostrar_unidad=True, mostrar_
consultorio=True, anonimizar=False`, y antepone la Localidad
("{Localidad} - ...") cuando hay más de una entre los resultados
(`mapa_consultorios_basico` suma `IdLocalidad`/`NombreLocalidad` vía
LEFT JOIN a Localidad, antes ausente de esa consulta). El documento
final (PDF/WhatsApp) no cambia: sigue usando `identificacion_efectiva`/
`anonimizar` como siempre, la previsualización es una vista aparte solo
para la operadora.

**3. "Seleccionar solo una opción por bloque"** (no es un comentario,
check aparte en el mismo diálogo): ejemplo de la clienta — buscando un
rango con "cantidad de horas mínimas", si aparecen alternativas que se
superponen en horario (ej. 9-13hs y 9-12hs) y otras que no se superponen
con nada (ej. 14-18hs), al tildar el check se auto-destildan las
perdedoras de cada grupo superpuesto (todas salvo la de mayor
extensión), dejando intactas las que no se superponen con ninguna otra.

`previsualizar_documento` ahora devuelve también el rango horario de
cada opción (`hora_inicio`, `hora_fin` — min/max de sus tramos, un solo
tramo salvo combinación), así el diálogo puede calcular superposiciones
sin tocar la base de datos de nuevo. Nueva `opciones_a_destildar_por_
bloque` (`oferta_busqueda_texto.py`, función pura y testeable aparte de
la GUI): agrupa por día (unión por conjuntos disjuntos, cubre también
superposición transitiva — A con B, B con C, sin que A y C se toquen) y
devuelve las tripletas a destildar de cada grupo de tamaño > 1, salvo
la(s) de mayor extensión. **Empate exacto de extensión entre las que se
superponen: no destilda a ninguna de las dos** — decisión explícita de
la clienta al preguntarle el criterio ("no tengo claro un criterio...
deja las dos o más opciones tildadas y eso queda a mi criterio en el
momento").

El check es de una sola vía: tildarlo aplica el auto-destilde una vez
sobre la lista ya armada (destildando filas, no removiéndolas — se
puede revertir a mano volviendo a tildar una fila); destildar el check
NO reitilda lo que ya se auto-destildó, para no pisar un ajuste manual
posterior.

**4. Los tres comentarios fijos pasan de un único bloque siempre
presente a tres entradas independientes, opt-in, todas destildadas por
defecto.** Pedido explícito de la clienta, reestructura lo armado la
ronda anterior: `DEFAULT_OFERTA_BUSQUEDA_COMENTARIOS_FIJOS` (una sola
clave `oferta_busqueda_comentarios_fijos`) se separa en tres constantes
y tres claves propias en `app/negocio/plantillas_texto.py`
(`oferta_busqueda_comentario_reservas_regulares`/`_reservas_aisladas`/
`_alternativas_ofrecidas`), cada una su propia fila editable en
"Textos del sistema".

`comentarios_fijos(conn, incluidos)` (`oferta_busqueda_texto.py`) pasa
a recibir el conjunto de claves tildadas y devuelve solo esas líneas,
siempre en el mismo orden fijo (regulares/aisladas/alternativas) sin
importar el orden de tildado — vacío si no se tildó ninguna (la
sección "Comentarios" completa desaparece del documento en ese caso,
igual que antes de la ronda anterior). `generar_pdf_oferta_busqueda`/
`generar_texto_oferta_busqueda` suman el parámetro `comentarios_
incluidos: set[str] | None`, threadeado desde la pantalla.

`_DialogoPrevisualizacion` suma un `QGroupBox("Comentarios a incluír")`
arriba de los botones "Confirmar y generar"/"Cancelar", con un
`QCheckBox` por comentario (`_COMENTARIOS_DISPONIBLES`), todos
destildados al abrir — `comentarios_incluidos()` (nuevo método) junta
los tildados y se pasa a `generador(...)` en `_generar_y_mostrar` junto
con `excluir`.

Tests nuevos: `tests/test_oferta_busqueda_previsualizacion.py`
(`test_categoria_c_no_se_anonimiza_en_la_previsualizacion` — reemplaza
al test viejo que afirmaba lo contrario —,
`test_identificar_unidad_desactivado_no_afecta_la_previsualizacion`,
`test_localidad_se_antepone_solo_si_hay_mas_de_una`,
`test_opciones_a_destildar_por_bloque_*` — cinco casos: ejemplo real,
sin superposición, empate, superposición transitoria, agrupado por día
por separado). `tests/test_gui_oferta.py`
(`test_previsualizacion_siempre_identifica_unidad_y_consultorio_
aunque_los_checks_esten_apagados`, `test_comentarios_a_incluir_
arrancan_todos_destildados`, `test_tildar_comentario_lo_incluye_en_el_
pdf_generado`, `test_seleccionar_solo_una_opcion_por_bloque_destilda_
la_mas_corta`, `test_seleccionar_solo_una_opcion_por_bloque_empate_no_
destilda_ninguna`, `test_destildar_una_opcion_a_mano_despues_de_tildar_
no_se_revierte_al_destildar_el_check`). `tests/test_pdf_oferta_
busqueda.py`/`tests/test_oferta_busqueda_whatsapp.py` reescritos para
el nuevo modelo opt-in (`test_comentario_ausente_sin_nada_tildado`,
`test_comentario_incluye_solo_los_tildados_en_orden_fijo`,
`test_comentario_de_reservas_regulares_es_personalizable`,
`test_comentario_personalizado_no_aparece_si_no_se_tildo`).
`tests/test_plantillas_texto.py` (conteo de claves únicas, 11 → 13).

## "Tipo de búsqueda" precargado según categoría; corrección del criterio de "Seleccionar solo una opción por bloque" (nov-2026)

Dos pedidos sobre lo armado en la ronda anterior:

**1. "Tipo de búsqueda" se precarga según la categoría del profesional
elegido, pero sigue siendo editable siempre** ("aunque se pueda
modificar a 'Regular', es decir en ningún momento queda deshabilitado
ese filtro"). Solo categoría A precarga "Aislada" — R/B/E/X/C precargan
"Regular". `_cargar_profesionales` pasa a usar `_opciones_profesional_
con_categoria` (ya existía, reusada de Reservas aisladas/
extraordinarias) en vez de `_opciones_profesional`, para tener la
categoría de cada profesional sin una consulta aparte
(`self._categoria_por_profesional`, mismo patrón que esas dos
pantallas). Nueva `_ajustar_tipo_busqueda_segun_profesional`, llamada
al cambiar `combo_profesional` (`currentIndexChanged`, nuevo
`_al_cambiar_profesional`) y explícitamente después de recargar el
combo y en "Nueva búsqueda" (`_nueva_busqueda` ya no fuerza "Regular" a
secas, deja que esta función decida según quién quedó seleccionado).
Nunca se llama a `setEnabled(False)` sobre `combo_tipo` — el pedido es
solo sobre el VALOR inicial, no sobre poder cambiarlo después.

**2. Bug real reportado por la clienta sobre "Seleccionar solo una
opción por bloque":** con criterio 8-18hs y 3hs mínimas, aparecían las
alternativas 8-13hs y 11-14hs para el mismo día (se superponen en
11-13hs) — al tildar el check, la primera versión de esta función
destildaba 11-14hs por ser "más corta" que 8-13hs dentro del mismo
grupo superpuesto. Mal: 11-14hs cubre una hora (13-14hs) que 8-13hs NO
cubre, así que destildarla deja afuera disponibilidad real que el
profesional sí podría aprovechar.

El criterio correcto no es "la más extensa de cada grupo superpuesto"
sino CONTENCIÓN: una opción se destilda solo si existe OTRA opción del
mismo día cuyo rango horario la cubre POR COMPLETO (y que sea
realmente más extensa — un empate exacto de rango no destilda a
ninguna de las dos, mismo criterio ya acordado con la clienta). Dos
opciones que se superponen sin que ninguna contenga a la otra se dejan
tildadas las dos, aunque una sea más larga que la otra en total.
`opciones_a_destildar_por_bloque` (`oferta_busqueda_texto.py`) se
reescribe entera con este criterio — mucho más simple que la versión
anterior (agrupar por superposición transitiva vía unión de conjuntos
disjuntos, elegir la más extensa de cada grupo): ahora es una
comparación par a par dentro de cada día, sin necesitar agrupar nada,
porque "está contenida en alguna otra" ya es la pregunta correcta
directamente, sin pasar por componentes conexas.

Tests: `tests/test_oferta_busqueda_previsualizacion.py`
(`test_opciones_a_destildar_por_bloque_destilda_la_contenida_por_
completo` reemplaza al test con el nombre viejo "mantiene_la_mas_
extensa...";
`test_opciones_a_destildar_por_bloque_no_destilda_superpuestas_que_no_
se_contienen` es el caso real reportado por la clienta;
`test_opciones_a_destildar_por_bloque_empate_exacto_no_destilda_a_
ninguna` ahora prueba un empate de RANGO idéntico, no solo de
extensión; se elimina el test de "superposición transitiva" — ya no
aplica, tres opciones que se superponen de a pares sin que ninguna
contenga del todo a otra ya no pierden ninguna, a diferencia de lo que
asumía por error la versión anterior). `tests/test_gui_oferta.py`
(`test_elegir_profesional_categoria_a_precarga_tipo_busqueda_aislada`,
`test_elegir_profesional_categoria_r_precarga_tipo_busqueda_regular`,
`test_elegir_profesional_categorias_x_c_b_e_precargan_tipo_busqueda_
regular`, `test_tipo_busqueda_precargado_sigue_siendo_editable_a_
mano`).

## La búsqueda de disponibilidad de horas aisladas ahora contempla feriados, ausencias, vacaciones y licencias (nov-2026)

Pedido explícito de la clienta, acotado a Aislada (no toca Regular ni la
grilla — "los feriados no me interesa distinguirlos visualmente... la
grilla no se toca"): si un profesional tiene una reserva regular pero
está de vacaciones/licencia/ausente esa fecha puntual, o la fecha es un
feriado/día no laborable, ese horario queda libre ese día y la Oferta
de consultorios (tipo Aislada) tiene que poder ofrecerlo — antes no lo
hacía, perdiendo disponibilidad real.

`_ocupado_fecha` (`app/negocio/oferta_busqueda.py`, usada solo por la
rama `TIPO_AISLADA` de `resolver_busqueda`) marcaba ocupado cualquier
horario con una `ReservaRegular` vigente ese día de la semana, sin
ninguna excepción. Se suman las mismas cuatro condiciones que ya usa
`verificar_conflictos_aislada` (`app.negocio.reservas`, al validar una
reserva aislada nueva a mano) y `calcular_ocupacion_fecha`
(`app.negocio.grilla`, DC-03 Mensaje 2 Variante B) para el mismo tipo
de pregunta ("¿el profesional regular va a estar este día puntual?"):
`es_feriado_relevante` (`app.negocio.feriados`), `esta_ausente`
(`app.negocio.ausencias`), `tiene_vacacion` (`app.negocio.vacaciones`),
`tiene_licencia` (`app.negocio.licencias`) — si cualquiera aplica, esa
`ReservaRegular` no ocupa nada ese día, igual que ya pasaba en esos
otros dos lugares. `TIPO_REGULAR` sigue sin tocarse: `_ocupado_regular`/
`calcular_ocupacion_regular` promedian el mes por día de semana
genérico a propósito, sin mirar excepciones de un día puntual — mismo
criterio de siempre ("la disponibilidad regular se calcula IGNORANDO
las horas aisladas/excepciones puntuales").

Tests nuevos en `tests/test_oferta_busqueda.py`: uno por cada una de
las cuatro condiciones (`test_aislada_ofrece_horario_regular_liberado_
por_ausencia/vacacion/licencia/feriado`) más el caso base sin ninguna
excepción (`test_aislada_no_ofrece_horario_regular_sin_ninguna_
excepcion`, confirma que sigue ocupado como siempre). `_ocupar_regular`
pasa a devolver el `IdProfesional` que crea, para poder cargarle
ausencias/vacaciones/licencias en estos tests nuevos (los llamadores
existentes, que no usaban el valor de retorno, no se ven afectados).

## Bug real: la grilla de disponibilidad no contemplaba una liberación que termina a fin del mes activo

Reportado por la clienta: cargó una liberación (`VigenciaFin` de una
reserva regular activa al ÚLTIMO día del mes en curso, liberando un
bloque a partir del mes siguiente) y, al regenerar los archivos de
Disponibilidad y Propuesta, la grilla de esos documentos seguía
mostrando ese horario en rojo (ocupado) en vez de amarillo (1 libre con
ventana) — no estaba contemplando que ese consultorio se libera el mes
que viene.

Investigado en `app/negocio/grilla.py` (`calcular_ocupacion_regular`,
usada tanto por el PDF de Disponibilidad standalone como por la
sección "Disponibilidad" embebida en Propuesta/Liquidación — y también
por `oferta_busqueda._ocupado_regular`, así que el mismo bug afectaba
la búsqueda de Oferta de consultorios): el mecanismo que ya existía
para esto (`_termina_mes_siguiente`, "una reserva cuya VigenciaFin cae
en el mes siguiente al mes activo marca el slot como disponible")
chequeaba que `VigenciaFin` cayera DENTRO del rango del mes siguiente
(`primer_dia_mes(mes_siguiente) <= fin <= ultimo_dia_mes(mes_
siguiente)`) — pero una `VigenciaFin` en el ÚLTIMO día del mes ACTIVO
(el caso más común y más urgente de liberar: "fin de la reserva activa
a fin de [este mes]") caía FUERA de ese rango (antes de que arranque el
mes siguiente), así que paradójicamente NO calificaba, mientras que una
reserva que termina más tarde (dentro del mes siguiente) sí lo hacía.

Renombrada a `_termina_pronto` y relajado el piso del rango: ahora
alcanza con que `VigenciaFin <= ultimo_dia_mes(mes_siguiente)` (sin
exigir que sea `>= primer_dia_mes(mes_siguiente)`) — `_reserva_
relevante`, que ya se llama siempre antes en `calcular_ocupacion_
regular`, garantiza el piso real (`fin >= primer_dia_mes(mes_activo)`),
así que no hacía falta duplicarlo acá. Con esto, una reserva que
termina en cualquier punto del mes activo O del mes siguiente se
considera "a liberarse pronto" y el slot pasa a verse disponible.

Test nuevo en `tests/test_grilla.py`: `test_reserva_que_termina_a_fin_
del_mes_activo_ya_figura_disponible` (reproduce el caso real reportado:
`VigenciaFin` al 31 del mes activo). Suite de `tests/test_grilla.py`:
19 passed. Verificado sin regresiones en las suites relacionadas
(`test_grilla_pdf.py`, `test_oferta_busqueda*.py`, `test_lista_
espera.py`, `test_pdf_disponibilidad.py`, `test_pdf_oferta_busqueda.py`,
`test_pdf_propuesta.py`, `test_pdf_liquidacion.py`): 231 passed en
total entre todas.

## Archivos para enviar: cartel "Procesando..." mientras se regeneran los archivos

Pedido explícito de la clienta: "Agregar relojito de arena y leyenda
procesando como en las liquidaciones durante el tiempo en el que se
regeneran los archivos." `_PanelArchivosVarios._regenerar_seleccionado`
(`app/gui/pantallas/archivos_varios.py`, solapa "Archivos para enviar"
de "Disponibilidad") llamaba directo a `generar_pdfs_propuesta_por_
localidad`/`generar_pdfs_disponibilidad_por_localidad` (un PDF por
localidad, `app/pdf/propuesta_pdf.py`/`app/pdf/disponibilidad_pdf.py`)
sin ningún indicador — a diferencia de Liquidaciones, el loop "uno por
localidad" vive DENTRO de esas funciones de negocio, no en la pantalla,
así que no alcanzaba con envolver la llamada en `with Procesando(...)`
a secas (el cartel se mostraría pero quedaría congelado, sin animar,
durante toda la regeneración).

Las dos funciones suman un parámetro opcional `on_avance: Callable[[],
None] | None = None`, llamado una vez por cada PDF de localidad ya
generado (mismo criterio en ambas, mínimo cambio: un `if on_avance is
not None: on_avance()` dentro del loop que ya armaba la lista de
rutas). `_regenerar_seleccionado` pasa `procesando.tick` como ese
callback:

```python
with Procesando(self, f"Regenerando {etiqueta}...") as procesando:
    rutas = self._generador(clave)(self.conn, directorio, on_avance=procesando.tick)
```

Mismo mecanismo compartido (`app/gui/widgets/procesando.py`) que ya
usan las liquidaciones — nada nuevo ahí.

Tests: `tests/test_pdf_disponibilidad.py`/`tests/test_pdf_propuesta.py`
(+1 cada uno: `on_avance` se llama una vez por localidad generada).
`tests/test_gui_archivos_varios.py` (+1: `Procesando` se instancia una
vez al regenerar; el test existente `test_regenerar_sin_archivos_
generados_no_rompe_la_vista_previa`, que monkeypatchea el generador con
un lambda de dos argumentos, se actualiza a tres con `on_avance=None`
para no romper con la nueva firma). pyflakes limpio en los tres
archivos de `app/` tocados y los tres de test.

## Oferta de consultorios: comentario libre en la previsualización

Pedido explícito de la clienta:

> "Agregame en el cuadro de diálogo para generar el texto o el PDF un
> cuadro de texto libre para agregar un comentario al final del
> archivo o del texto generado como si fuera un punto como los tres
> checks que están prefijados."

El "cuadro de diálogo" es `_DialogoPrevisualizacion` (`app/gui/
pantallas/oferta.py`), el mismo que ya tenía el cuadro "Comentarios a
incluír" con los tres checks fijos ("Reservas regulares"/"Reservas
aisladas"/"Alternativas ofrecidas", editables en "Textos del
sistema"). Se le suma, debajo de esos tres y dentro del mismo
`QGroupBox`, un `QPlainTextEdit` ("Comentario libre") + método
`comentario_libre()` (texto recortado con `.strip()`). A diferencia de
los tres checks (que recuerdan el estado de la búsqueda), este campo
arranca vacío en cada previsualización — no hay nada que recordar, es
puntual de esa generación.

El valor viaja junto con `comentarios_incluidos` por toda la cadena ya
existente — `_generar_y_mostrar` lo lee del diálogo y lo pasa a
`generador(...)`, que a su vez lo reenvía a `generar_pdf_oferta_
busqueda`/`generar_texto_oferta_busqueda` (ambos suman el parámetro
`comentario_libre: str | None = None`, recortado también del lado del
negocio por si se llama directo desde un test o desde otra pantalla
sin pasar por este diálogo). En los dos casos se agrega como un punto
más del mismo bloque "Comentarios"/"*Comentarios*", DESPUÉS de los
tres fijos (si alguno está tildado) — mismo criterio de "la sección
entera desaparece si no hay nada que mostrar" que ya regía para los
fijos: vacío (tras `.strip()`) no agrega ninguna línea ni dispara el
título "Comentarios" por sí solo.

Para el PDF (`app/pdf/oferta_busqueda_pdf.py`, `_texto_comentario`):
los tres comentarios fijos son texto de plantilla ya controlado (vía
"Textos del sistema"), pero el comentario libre lo tipea la operadora
al momento de cada generación — sin tratamiento, un "&"/"<"/">" suelto
rompería el mini-XML que interpreta `Paragraph` de ReportLab. Se le
aplica `xml.sax.saxutils.escape` (escapa esos tres caracteres) antes de
reemplazar saltos de línea por `<br/>` (mismo patrón ya usado en
`manual_pdf.py`/`placas_pdf.py` para texto libre con salto de línea en
un PDF). Para el texto de WhatsApp (`app/negocio/oferta_busqueda_
whatsapp.py`) no hace falta ningún escape — ahí el texto se copia tal
cual al portapapeles, sin ningún parser de markup de por medio.

Tests nuevos: `tests/test_gui_oferta.py` (+2: el campo arranca vacío en
cada previsualización nueva, un comentario cargado con espacios de más
llega recortado al PDF generado). `tests/test_oferta_busqueda_
whatsapp.py` (+3: aparece como un punto más, vacío no agrega la
sección, se suma después de los fijos). `tests/test_pdf_oferta_
busqueda.py` (+3: mismos tres casos que el texto de WhatsApp, más uno
de caracteres especiales sin romper el PDF). pyflakes limpio en
`app/gui/pantallas/oferta.py`, `app/negocio/oferta_busqueda_whatsapp.
py`, `app/pdf/oferta_busqueda_pdf.py` y los tres archivos de test
tocados. Suite conjunta de `tests/test_gui_oferta.py`/`tests/test_
oferta_busqueda_whatsapp.py`/`tests/test_pdf_oferta_busqueda.py`: 131
passed, 1 failed — el fallo es el ya documentado de calibración de
fuentes del sandbox (`test_grilla_reserva_alto_para_que_el_scroll_
horizontal_no_tape_la_ultima_fila`, ver CLAUDE.md, "Fallos conocidos
del sandbox/contenedor"), ajeno a esta ronda.

## Oferta de consultorios: bug real — un consultorio con dos ventanas libres separadas por un tramo ocupado solo ofrecía la primera

Bug real reportado por la clienta, con su base real adjunta para
investigar:

> "Tengo una oferta de consultorios para hacer, por un pedido de una
> hora regular para los jueves o los viernes entre 15 y 18hs. Cuando
> la marco, no me ofrece una hora de los viernes de 17 a 18hs que se
> libera en diciembre sobre el consultorio 3 del 15 'H'."

Investigado contra una copia de la base real: el consultorio 3 de "15
'H'" (`IdConsultorio=18`) tenía, los viernes, una reserva de 16 a 17hs
de otro profesional (sin fecha de fin) y una de 17 a 18hs que terminaba
el 30-11 (`VigenciaFin='2026-11-30'`) — esa última se libera justo al
entrar diciembre, el mes que busca por defecto una Oferta Regular
(`fecha_inicio_default`: 1er día del mes siguiente al período en
curso). Confirmado que `_reserva_relevante`/`_termina_pronto`
(`app/negocio/grilla.py`, de una ronda anterior) ya excluían bien esa
reserva de diciembre — el 17-18 SÍ calculaba como libre.

**Causa raíz real:** con "Cantidad de horas dentro del rango" tildada
(pedido de "una hora", no el bloque de 15 a 18hs entero),
`_mejor_bloque_individual` (`app/negocio/oferta_busqueda.py`)
encontraba, para el consultorio 18 un viernes de diciembre, DOS
ventanas libres separadas por la reserva de 16-17 (15-16 libre, 16-17
ocupado, 17-18 libre) — pero la función devolvía un solo bloque por
consultorio (el primero que alcanzaba el mínimo probando de más largo
a más corto), así que siempre ganaba 15-16 y el 17-18 (el que se
acababa de liberar, el que de verdad le importaba ofrecer) nunca se
mostraba. El mecanismo de "cada consultorio ofrece su propio bloque"
(de una ronda anterior) ya resolvía el caso de consultorios DISTINTOS
tapándose entre sí, pero no contemplaba que un mismo consultorio
pudiera tener más de una ventana libre separada por un hueco ocupado
en el medio.

**Fix:** `_mejor_bloque_individual` se reemplaza por `_bloques_libres_
individual`, que devuelve TODOS los sub-rangos maximales libres de
ese consultorio dentro de lo pedido (no solo el primero) — cada uno,
si alcanza el mínimo, se ofrece como una alternativa "verde" propia.
`_opciones_individuales_por_consultorio` itera ahora sobre la lista
completa en vez de un único bloque. Confirmado contra la base real:
el consultorio 18 ahora aparece dos veces en la búsqueda (15-16 y
17-18), y buscando "Jueves o Viernes" juntos con el mínimo de 1 hora
ambos días pasan a tener alternativas (antes la combinación entera
quedaba sin ninguna, al no encontrar el 17-18 que hacía falta para que
Viernes calificara con la cobertura mínima que correspondía — ver
`resolver_busqueda`: "Regular: todos los días pedidos tienen que
coincidir").

Test nuevo en `tests/test_oferta_busqueda.py`:
`test_cantidad_horas_minimas_ofrece_los_dos_bloques_de_un_mismo_
consultorio` (mismo escenario exacto: un consultorio con 16-17
ocupado dentro de una búsqueda de 15 a 18hs con 1 hora mínima,
confirma que se ofrecen 15-16 Y 17-18 del mismo consultorio). Los
tests preexistentes de "cantidad de horas mínimas" (un solo bloque por
consultorio, el más largo posible, nunca fuera del rango pedido)
siguen pasando sin tocarlos — ninguno tenía un consultorio con dos
ventanas libres separadas, así que el caso nuevo no les pisa nada.
pyflakes limpio en `app/negocio/oferta_busqueda.py` y el archivo de
test. Suite conjunta de `test_oferta_busqueda.py`/`test_oferta_
busqueda_whatsapp.py`/`test_pdf_oferta_busqueda.py`/`test_gui_oferta.
py`/`test_grilla.py`/`test_grilla_pdf.py`/`test_lista_espera.py`/
`test_pdf_propuesta.py`/`test_pdf_disponibilidad.py`: 336 passed, 1
failed — el fallo es el ya documentado de calibración de fuentes del
sandbox (`test_grilla_reserva_alto_para_que_el_scroll_horizontal_no_
tape_la_ultima_fila`, ver "Fallos conocidos del sandbox/contenedor"
más arriba), ajeno a esta ronda.


## Oferta de consultorios: bug real — VigenciaFin dentro del mes buscado no garantiza un hueco libre ese mes para el día de semana pedido

Uno de cuatro pedidos sueltos de la clienta en un mismo mensaje (ver también
reservas.md/llaves.md para los otros tres de ese mismo mensaje).

Bug real reportado por la clienta, con su base real adjunta para
investigar: un consultorio con una reserva regular de los viernes
cuya `VigenciaFin` caía el 31/12 (un jueves) se ofrecía como
alternativa "verde" para una búsqueda Regular desde diciembre — pero
el último viernes antes del 31/12 es el 25/12, y el próximo ya es
1/1/27: ningún viernes de diciembre queda realmente libre, el
consultorio recién se libera en enero.

Investigado: `oferta_busqueda._ocupado_regular` reutilizaba
`grilla.calcular_ocupacion_regular`, que trata cualquier `VigenciaFin`
dentro del mes activo (o el siguiente) como "liberado" para TODO ese
mes — aproximación a propósito para la vista humana de Disponibilidad/
Propuesta (`grilla._termina_pronto`, con su propio caso real
documentado: "VigenciaFin en el último día del mes activo"). Para una
búsqueda atada a un día de semana puntual, esa aproximación mensual
puede estar directamente mal si el patrón semanal no alinea con el
límite de mes: el consultorio del caso real nunca tiene ningún viernes
libre en diciembre, pero `calcular_ocupacion_regular` lo daba por
liberado igual.

**Fix:** `_ocupado_regular` deja de reutilizar `calcular_ocupacion_
regular` (que sigue sin tocarse — la usan el PDF de Disponibilidad y
Propuesta con su propio criterio, pensado para revisión humana, caso
distinto) y recorre cada fecha REAL de `dia_semana` dentro de
[`fecha_desde` si cae en el mes buscado, fin de mes] contra
`ReservaRegular.VigenciaInicio`/`VigenciaFin` directo. El slot queda
ocupado para el mes solo si TODAS esas fechas están cubiertas (por una
reserva sola o por más de una combinada sin dejar ningún hueco) — si
queda al menos una ocurrencia libre dentro del mes, alcanza para poder
arrancar el compromiso semanal nuevo desde ahí, así que se sigue
ofreciendo ese mismo mes (mismo criterio que ya tenía aceptado la
clienta para "VigenciaFin cae justo el último día del mes activo": no
exige que esté libre desde el día 1 del mes).

Tests nuevos en `tests/test_oferta_busqueda.py`:
`test_regular_no_ofrece_un_consultorio_si_ninguna_ocurrencia_del_dia_esta_libre_este_mes`
(el caso real exacto: viernes con VigenciaFin 31/12, sin alternativas
en diciembre, sí en enero) y
`test_regular_ofrece_un_consultorio_si_la_ultima_ocurrencia_del_dia_coincide_con_la_liberacion`
(caso borde opuesto: la última ocurrencia del día pedido en el mes ya
cae después de la liberación — sigue ofreciéndose ese mismo mes).
pyflakes limpio en `app/negocio/oferta_busqueda.py` y el archivo de
test. Suite conjunta de `test_oferta_busqueda.py`/`test_oferta_
busqueda_whatsapp.py`/`test_pdf_oferta_busqueda.py`/`test_gui_oferta.
py`/`test_grilla.py`/`test_grilla_pdf.py`/`test_lista_espera.py`/
`test_pdf_propuesta.py`/`test_pdf_disponibilidad.py`: ver corrida final
antes de este commit.

pyflakes limpio en `app/gui/pantallas/llaves.py`, `app/gui/pantallas/
reservas.py`, `app/negocio/mensajes.py`, `app/negocio/oferta_busqueda.
py` y los archivos de test tocados de los cuatro puntos.


## PDF con grillas: texto de las referencias de color amarillo/amarillo con círculo naranja

Pedido explícito de la clienta:

> "En los distintos PDF en los cuales aparecen las grillas están las
> referencias de colores. En la referencia amarilla, el texto que diga
> 'Solo un consultorio disponible, el mismo con ventana'. En la
> referencia amarilla con el círculo naranja adentro, el texto que diga
> 'Solo un consultorio disponible, el mismo sin ventana'."

Investigado: `_tabla_leyenda` (`app/pdf/grilla_pdf.py`) es la ÚNICA
tabla de referencias de color de todo el sistema — la arma `secciones_
disponibilidad`, reusada tanto por Disponibilidad como por Propuesta
(los dos PDF con grilla de colores verde/amarillo/rojo). Ya tenía un
texto casi idéntico al pedido ("Solo un consultorio disponible con/sin
ventana", sin el "el mismo") — se ajusta la redacción exacta pedida en
las dos celdas correspondientes (amarillo liso: "con ventana"; amarillo
con `_CeldaDosTonos` (círculo naranja): "sin ventana") — ningún cambio
de layout, colores ni mapeo semántico, solo texto.

pyflakes limpio en `app/pdf/grilla_pdf.py`. Ningún test asertaba el
texto literal viejo. Suite de `test_grilla_pdf.py`/`test_pdf_
disponibilidad.py`/`test_pdf_propuesta.py`: 42 passed.

