# Historial archivado — Llaves y otros conceptos

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Llaves (solapa, botones a la izquierda, tablas apiladas a la derecha)

Última pantalla sin revisar del sistema. Pasó del `QSplitter` viejo de
dos paneles anchos (Tipos+Accesos a la izquierda, Movimientos a la
derecha, cada tabla con sus propios botones al lado) a formato solapa
única "Llaves" (`panelSolapa`/`QScrollArea`, `setDrawBase(False)`/
`NoFrame` como el resto) con una separación total entre botones y
tablas: columna izquierda de ancho fijo (`_ANCHO_BOTON = 280`,
calculado para "Devolución copia del profesional") con los diez
botones de las tres secciones, sin ninguna tabla; columna derecha con
las tres tablas apiladas una arriba de la otra (Tipos, Accesos,
Movimientos, en ese orden) — pedido explícito de la clienta sobre el
`QSplitter` viejo.

Los diez botones, de arriba a abajo (todos `botonSecundario` salvo el
último, pedido explícito de la clienta — antes "Nuevo" y "Asignar…"
eran los dos `botonPrimario` de la pantalla):
"Nuevo tipo de llave" / "Editar tipo de llave" / "Eliminar tipo de
llave", línea divisoria, "Agregar acceso de llave" / "Eliminar acceso
de llave", línea divisoria, "Ingresar copia al stock" / "Registrar
pérdida" / "Devolución copia del profesional" / "Asignar copia a
profesional" (`botonPrimario` — la única acción que la clienta marcó
como "más definitiva" de la pantalla). Los nombres también cambiaron
(ninguno lleva ya puntos suspensivos, mismo criterio que Profesionales
al sacárselos a "Agregar archivo") y el orden de los cuatro botones de
Movimientos se invirtió respecto de antes (Ingresar → Pérdida →
Devolución → Asignar, en vez de Ingresar → Asignar → Devolución →
Pérdida).

"Deshacer último movimiento" (cubría cualquier alta/edición/baja de
esta pantalla, con su propio mecanismo genérico `_marcar_ultimo`/
`_ultimo`) se sacó por completo a pedido explícito de la clienta al
darle la lista final de diez botones — confirmado aparte, porque no
estaba en la lista y es una pérdida de funcionalidad real, no solo
estética. Se borró también todo el código que solo existía para
alimentarlo: `_cargo_especial_creado` y el cómputo de `cargos_antes`/
`cargo_nuevo` en `_asignar`/`_registrar_devolucion` no tenían ningún
otro uso.

Alto de las tablas (pedido explícito de la clienta, distinto del
`stretch=1` parejo que tenían las tres antes): Tipos y Accesos quedan
con un alto FIJO calculado para mostrar 6 y 3 filas respectivamente sin
scroll (`_alto_para_filas`, a partir de `verticalHeader().
defaultSectionSize()` + el alto del encabezado — ambas tablas siguen
siendo scrolleables si hay más filas de las que entran, el alto fijo
solo define cuántas se ven sin tener que scrollear), y Movimientos se
queda con `stretch=1`, es decir todo el alto que sobra en la pantalla
después de las otras dos. Cada tabla conserva su campo de observación
(`campo_observacion_tipo`/`_acceso`/`_movimiento`) inmediatamente
debajo, en la misma columna derecha — no son botones, así que no
tenían lugar en la columna de botones y quedaron junto a su tabla, que
es de donde toman y a donde guardan el valor.

La cadena de foco Enter/Tab no sigue el orden puramente visual esta
vez (los botones y los campos de observación quedaron en columnas
separadas): se mantuvo el mismo orden lógico por sección que ya tenía
la pantalla antes de esta revisión (observación de Tipo → sus tres
botones → observación de Acceso → sus dos botones → observación de
Movimiento → sus cuatro botones, sin Deshacer), interpretación propia
ante la ambigüedad de qué es "más arriba" cuando dos columnas
independientes tienen contenido a la misma altura — confirmado con la
clienta: "de arriba a abajo el foco, intuitivo", el criterio actual
queda tal cual.

Con esto, Llaves — la última pantalla de la revisión "uno por uno" —
queda formalmente cerrada, y no quedan puntos abiertos pendientes de
confirmación en ninguna de las pantallas del sistema.

Segunda vuelta (tres pedidos sobre esta misma pantalla):

- **Títulos de sección sin negrita.** "Tipos de llaves"/"Accesos
  habilitados con la llave"/"Movimientos de llaves" pasan de
  `subtituloSeccion` (Nivel 2, negrita) a `subtituloCampo` (Nivel 3,
  mismo peso que el texto normal, sin nada que lo distinga) — pedido
  explícito de la clienta: no son solapas reales, van "como los de
  otros formularios". El título Nivel 1 ("LLAVES") y el nombre de la
  solapa ("Llaves") sí quedan como estaban — son los dos casos de esta
  pantalla que sí usan una fuente realmente distinta (mayúscula
  itálica el primero, la "ficha" de la solapa el segundo), la clienta
  los dejó afuera del pedido.
- **Cada grupo de botones alineado contra el título de su tabla.** Los
  diez botones dejaron de apilarse en una sola columna corrida (las
  tres secciones seguidas) para alinearse, grupo por grupo, contra el
  comienzo de la barra de título de su tabla correspondiente — pedido
  explícito de la clienta. Se resolvió con un único `QGridLayout` de 3
  filas × 2 columnas (antes eran dos `QWidget` con su propio
  `QVBoxLayout`, uno para todos los botones y otro para las tres
  tablas): columna 0 = grupo de botones de esa sección
  (`_grupo_botones`, un widget nuevo por sección con ancho fijo, sin
  builder repetido), columna 1 = título+tabla+observación de esa
  sección envueltos en su propio widget. Cada grupo de botones se
  agrega con `Qt.AlignmentFlag.AlignTop` (sin ese flag, `QGridLayout`
  estira el widget para llenar toda la fila en vez de dejarlo arriba
  del todo) — como la fila la termina definiendo el contenido más alto
  (la tabla, con su alto fijo o su `stretch`), el grupo de botones
  correspondiente queda "colgado" desde arriba exactamente a la altura
  de su título, sin necesitar ningún cálculo manual de espaciado.
  `setRowStretch(2, 1)` en la fila de Movimientos sigue logrando que
  esa fila (botones y tabla por igual) se quede con el resto del alto
  disponible, mismo criterio que la vuelta anterior.
- **Sin líneas divisorias.** Las dos que separaban los tres grupos de
  botones se sacaron — dejaron de hacer falta al quedar cada grupo ya
  separado visualmente por la distancia entre filas de la grilla.

Tercera vuelta (cuatro pedidos más sobre esta misma pantalla):

- **Botones alineados contra el primer registro, no contra el título.**
  Se corrigió el criterio de la vuelta anterior: el primer botón de
  cada grupo tiene que arrancar a la altura de la primera FILA de datos
  de su tabla (después del encabezado), no a la altura del título de la
  sección. `_alto_hasta_primera_fila(titulo, tabla)` calcula ese salto
  (alto del título + alto del encabezado de la tabla + su borde) y
  `_grupo_botones` lo antepone como un widget espaciador de alto fijo
  antes del primer botón del grupo — mismo mecanismo de `QGridLayout` +
  `AlignTop` que la vuelta anterior, solo que ahora el "colgado desde
  arriba" empieza más abajo. Para poder calcular el offset hizo falta
  invertir el orden de construcción: antes se armaban los diez botones
  y recién después las tres tablas; ahora cada sección arma primero su
  título+tabla (columna 1) y con esos dos widgets ya construidos arma
  después su grupo de botones (columna 0), sección por sección.
- **Títulos en negrita, mismo tamaño.** Vuelven a la negrita que tenían
  con `subtituloSeccion` en la revisión original, pero sin volver a ese
  tamaño (15px) — se quedan en el tamaño normal de `subtituloCampo` (la
  clienta pidió "ese tamaño pero en negrita"). Como ningún objectName
  existente combina tamaño normal con negrita, `_titulo_seccion` le
  suma un `setStyleSheet("font-weight: bold;")` puntual encima del
  `subtituloCampo` de la vuelta anterior, en vez de sumar un objectName
  nuevo a `estilos.py` para un caso que hoy solo usa esta pantalla.
- **Las tres tablas ya scrolleaban internamente** (columna que
  corresponde a esta revisión, no algo que haya hecho falta cambiar):
  se comprobó con un diagnóstico aparte que Tipos/Accesos (alto fijo,
  ver vuelta 1) y Movimientos (alto por `stretch`) ya mostraban su
  propia scrollbar vertical apenas su contenido no entraba en el alto
  asignado, sin que el `QScrollArea` externo de la solapa tuviera que
  scrollear la página entera. Se sumaron tres tests (uno por tabla) que
  fuerzan el desborde y confirman `verticalScrollBar().maximum() > 0`,
  para dejar esto cubierto de acá en adelante.
- **Más ancho en las columnas de Tipos y Accesos.** Tipos tenía anchos
  manuales fijos (no usa `resizeColumnsToContents`, porque "Nombre del
  tipo de llave" necesita espacio propio) — se subieron a mano
  (200→240, 70→100, 120→150, 90→120, 95→125, 65→95). Accesos pasa de
  `resizeColumnsToContents()` puro a sumarle `_PADDING_COLUMNA` (30px,
  mismo criterio y mismo valor que `bloques_rigidos._ajustar_columnas`/
  `novedades._ajustar_columnas`). Movimientos no se tocó — el pedido
  fue puntualmente sobre "las dos primeras tablas".

Cuarta vuelta: Accesos pide directamente el DOBLE de ancho en las
cuatro columnas (no un padding más generoso como Tipos) —
`_ajustar_columnas` suma un parámetro `factor` (default 1, sin cambiar
a nadie más que la llame) que multiplica el resultado de
`resizeColumnsToContents() + _PADDING_COLUMNA`; Accesos es la única
que lo llama con `factor=2`.

## Planilla de importación: revisión de cobertura (hueco real en Llaves, decisión consciente)

Pedido de la clienta: revisar la planilla de importación completa
("por las dudas"), con dudas puntuales sobre si la hoja "Llaves" cubre
todo lo necesario, si falta algún campo nuevo en alguna hoja existente,
o si habría que sumar alguna hoja más.

Repaso sistemático de `app.importacion.definiciones.COLUMNAS_PLANTILLA`
contra `schema.sql`, entidad por entidad: Localidad/Edificio/Unidad/
Consultorio/Profesion/Profesional/ReservaRegular/FechasEspeciales/
Responsable/PlanPago están completas (todo lo que corresponde cargar al
importar ya tiene su columna — lo que falta en cada una son campos que
el propio sistema calcula o gestiona en vivo, como `SaldoCuentaActual`
o `MontoTotalAPagar`, nunca algo que debiera venir de la planilla).

**Confirmada la duda sobre Llaves — hueco real, no una percepción
equivocada.** La hoja "Llave" solo da de alta el TIPO de llave (`Tipo`
+ `ValorDepositoActual`) — pero el modelo de Llaves tiene tres tablas
(sección 3.7 más arriba): `Llave` (el tipo), `LlaveAcceso` (a qué
Edificio/Unidad abre) y `LlaveMovimiento` (stock existente y
asignaciones ya vigentes a profesionales). Ninguna de las dos últimas
se puede cargar por planilla — un tipo de llave importado queda sin
ningún acceso configurado y sin ninguna copia en stock ni asignada,
hasta que alguien entra a mano a la pantalla de Llaves a completarlo.
Consecuencia práctica: el aviso "le falta la llave" de Reservas
(`llaves_faltantes_para_reserva`) nunca dispara para una llave
importada así, y si un profesional ya tenía una copia física antes de
usar el sistema, se lo va a mostrar como "sin llave" hasta que se
registre a mano el Ingreso + la Asignación correspondientes.

Dos alternativas de diseño se le plantearon a la clienta
(`AskUserQuestion`) antes de tocar nada: sumar columnas de acceso/stock
directo a la misma hoja "Llave" (cubre el caso común, un tipo con un
solo acceso), o una hoja nueva "LlaveMovimiento" referenciando el tipo
por una columna de referencia inventada para la importación (más
flexible, soporta accesos/asignaciones múltiples, pero más compleja de
llenar). **Decisión: dejarlo como está** — no se implementa ninguna de
las dos; el acceso y el stock/asignaciones de Llaves se siguen
configurando a mano desde la pantalla después de importar.

También se consultó sumar "Bloques rígidos" como hoja nueva (dato de
configuración inicial parecido a Fechas especiales, que sí se importa,
pero fuera del alcance original de la Etapa 1) — **decisión: no**, son
pocos bloques por sistema, más simple cargarlos a mano.

### Tres correcciones menores, sí implementadas

Encontradas de paso en la misma revisión, de alcance chico y acotado
— confirmadas con la clienta antes de tocarlas, implementadas sobre su
"sí, corregí los tres":

- **Hoja "Llave" sin `Observacion`**: la tabla `Llave` tiene esa
  columna (una nota libre sobre el tipo, ej. "está un poco gastada"),
  pero la planilla no la ofrecía. `COLUMNAS_PLANTILLA["Llave"]` suma
  `"Observacion"` al final de la lista.
- **Fila de Llave con `Tipo` vacío rompía TODA la importación**: `
  importar_hoja` armaba `datos["Nombre"] = siguiente_nombre_llave(conn,
  datos["Tipo"])`, y esa función hace `_LETRA_POR_TIPO[tipo]` — con
  `Tipo` en blanco (`None`) o mal tipeado, un `KeyError` sin capturar
  (el `try/except` de esa fila solo atrapaba `sqlite3.Error`/
  `ValueError`) interrumpía el loop completo en vez de reportarse como
  el error de esa única fila, como hace cualquier otra validación de
  este módulo. Se agrega una validación explícita antes de llamar a esa
  función (`tipo not in _LETRA_POR_TIPO`, importado cruzado de
  `app.negocio.llaves` — mismo criterio de import cruzado que ya usa
  este módulo) que levanta un `ValueError` con un mensaje claro,
  atrapado por el mecanismo normal: la fila se reporta como error y el
  resto de la hoja sigue importándose.
- **Hoja "Placa" no valida que la Posición esté dentro del tablero**:
  `asignar_placa` (la función de negocio que usa la pantalla al cargar
  a mano) valida que la posición esté entre 1 y
  `Unidad.CantLimitePlacas`, pero la importación hacía `repo.crear(
  **datos)` directo, sin pasar por esa validación — una planilla con
  una posición fuera de rango quedaba cargada igual, sin ningún aviso.
  `_resolver_referencias` (caso "Placa") suma el mismo chequeo
  (`1 <= PosicionTablero <= CantLimitePlacas`) antes de confirmar la
  unidad resuelta — si falla, se agrega a `errores` (mismo mecanismo
  que "no se encontró la unidad") y la fila se saltea sin romper el
  resto de la hoja.

Tests nuevos en `tests/test_importacion.py` (ninguna de las dos hojas
tenía cobertura de tests hasta ahora, otra señal de que este costado no
se había puesto a prueba): `test_importar_llave_guarda_observacion`,
`test_importar_llave_sin_tipo_reporta_error_y_no_rompe_las_demas_filas`
(confirma que el resto de la hoja sigue importándose después de la fila
con el error), `test_importar_placa_posicion_fuera_del_tablero_
reporta_error`, `test_importar_placa_posicion_dentro_del_tablero_
se_guarda`.

## Llaves y otros conceptos: Movimientos y tenencias (batch #16.x del documento)

Decimosexta tanda de `v0.11.2026.10`. 1.2 (selector de profesional,
`_DialogoAsignar`)/1.3 (orden de unidad, ya resuelto en una tanda
anterior en los tres lugares — `_accesos`, el combo de "Agregar
acceso" y la tabla de Accesos)/1.5 (`excluir_tabla_del_tab` en las tres
tablas)/1.7 (foco visible en combos/checks, regla general)/1.12
(período solo actual o siguiente, por construcción del combo nuevo —
ver abajo) confirmados ya resueltos, sin cambios. Lo que faltaba:

- **Período a imputar en los diálogos de Asignar/Devolución**:
  `asignar_llave`/`devolver_llave` (`app.negocio.llaves`) ya soportaban
  `periodo_imputado` desde que se armó el Subtipo "Depósito de llave" —
  nunca había ningún control en la GUI para elegir "el siguiente", el
  depósito/reintegro siempre caía en el período actual por el default
  del parámetro. Se suma el mismo combo "Período actual"/"Período
  siguiente" que ya usan Reservas aisladas/extraordinarias para esta
  misma decisión, a `_DialogoAsignar` y `_DialogoDevolucion` (que ahora
  recibe `conn` como parámetro nuevo, para poder resolver el período
  real en `valores()`).
- **1.9 — regenerar liquidación del período actual**: mismo criterio
  que Cargos especiales — `_asignar`/`_registrar_devolucion` llaman
  `regenerar_si_corresponde` cuando el depósito/reintegro cobrado cae
  en el período en curso (nunca cuando cae en el siguiente, ni cuando
  no se cobra/reintegra nada).
- **1.10 — fecha con día de la semana**: `_fecha_edit` (compartida por
  los diálogos de Asignar/Devolución/Ingreso/Pérdida) usaba
  "dd-MM-yyyy" sin el día — hueco real, pasa a "ddd dd-MM-yyyy" como el
  resto del sistema (el sábado en negro ya estaba, vía `aplicar_color_
  sabado_negro`, aplicado desde antes de esta tanda).
- **1.11 — alerta de éxito**: "Asignar"/"Registrar devolución"/
  "Registrar pérdida" nunca avisaban nada al terminar con éxito — se
  suma un `QMessageBox.information` a cada uno, mismo criterio que el
  resto del sistema.
- **"Check Bonificar depósito"**: no implementado — sin ningún rastro
  en el código ni en CLAUDE.md de qué debería hacer exactamente (¿exime
  de pagar el depósito a un profesional puntual? ¿a qué categoría?),
  queda pendiente de aclaración antes de implementarse.
- **"Nueva solapa 'Stock de llaves por profesional'"**: no
  implementado — es una pantalla/reporte nuevo completo, sin ninguna
  especificación de qué columnas o agrupamiento debería mostrar más
  allá del nombre. Mismo criterio que el resto de los puntos
  genuinamente ambiguos de este documento: no se inventa el alcance,
  queda pendiente de una definición puntual con la clienta antes de
  programarlo.
- **Estado de cuenta (Cargos especiales)**: confirmado sin ningún punto
  propio pendiente (ya cubierto por #93/#94) — 1.4 deliberadamente NO
  aplicado, mismo criterio ya documentado para "Estado de cuenta" de
  Liquidaciones: este panel conserva a propósito el profesional
  elegido entre una consulta y la siguiente, nunca tuvo `showEvent`
  propio y no se le agrega uno ahora.

Tests nuevos: `tests/test_gui_llaves.py`
(`test_dialogo_asignar_periodo_siguiente_imputa_al_mes_que_viene`,
`test_asignar_con_deposito_al_mes_actual_regenera_liquidacion_no_
enviada`, `test_dialogo_asignar_fecha_muestra_dia_de_la_semana`,
`test_asignar_con_exito_muestra_alerta`, `test_dialogo_devolucion_
periodo_siguiente_imputa_al_mes_que_viene`, `test_dialogo_devolucion_
fecha_muestra_dia_de_la_semana`), más la aserción nueva de `PeriodoImputado`
sumada a `test_asignar_crea_movimiento_y_cargo_especial`. Suite
combinada `test_gui_llaves.py`+`test_llaves.py`: 99 passed. Suite
completa: 2490 passed, sin regresiones (mismo segfault intermitente ya
documentado, no relacionado con esta tanda — confirmado con una
segunda corrida limpia).

## Llaves: bonificado/abonado (punto 4) y "Stock de llaves por profesional" dentro de la solapa existente (punto 5)

Cierra los dos puntos de Llaves que habían quedado pendientes de
definición en la lista de cinco ("check Bonificar depósito" y la
eventual nueva solapa "Stock de llaves por profesional") — la clienta
los resolvió explícitamente: punto 4 con una aclaración de para qué
sirve, punto 5 con un pedido puntual de prototipo DENTRO de la solapa
"Movimientos y tenencias de llaves" ("No hagas la solapa por ahora"),
con una lista de cambios concretos y pedido de captura antes de darlo
por cerrado.

### Punto 4 — "Depósito bonificado" vs "Depósito abonado"

Aclaración de la clienta sobre para qué sirve esta distinción: "que me
memorice también qué depósito les cobro y qué les bonifico... para que
a la hora de la devolución de la llave sepa yo si le tengo que
reintegrar el depósito o ya con el reintegro de la llave alcanza". El
dato de fondo YA existía (`LlaveMovimiento.DepositoCobrado`, que
`_DialogoDevolucion` ya usaba para pre-tildar "Reintegrar depósito") —
lo que faltaba era hacerlo EXPLÍCITO en los dos diálogos, en vez de
quedar escondido detrás de un checkbox genérico "Cobrar depósito".

`texto_estado_deposito(deposito_cobrado: bool) -> str` (nuevo,
`app.negocio.llaves`): "Abonado"/"Bonificado", único punto de verdad
para este texto — lo usan tanto la GUI (la columna "Depósito" de
"Stock de llaves por profesional", ver punto 5) como, en su momento,
la planilla de importación (que ya tenía su propia columna
`DepositoAbonado`, ver más abajo).

`_DialogoAsignar` (`app/gui/pantallas/llaves.py`): el checkbox "Cobrar
depósito" se reemplaza por un selector explícito, `combo_deposito`
("Depósito bonificado (no se cobra nada)"/"Depósito abonado (se cobra
el monto)"), arrancando en "Bonificado" (mismo default que tenía el
checkbox sin tildar) — "Monto cobrado" (`spin_monto`) pasa a
deshabilitado por default y solo se habilita al elegir "Abonado"
(`_al_cambiar_deposito`, conectado DESPUÉS de construir `spin_monto`
para no dispararse contra un atributo que todavía no existe en el
primer `addItem`). `valores()` sigue devolviendo exactamente el mismo
contrato de siempre (`cobrar_deposito`/`monto_cobrado`) para
`asignar_llave`, sin tocar la capa de negocio.

`_DialogoDevolucion`: suma una línea de texto, ANTES del checkbox
"Reintegrar depósito", mostrando el estado original tal cual quedó
registrado al asignar — "Depósito original: Abonado ($3.000)" o
"Depósito original: Bonificado (no se cobró nada — no corresponde
reintegrar)" — el checkbox sigue pre-tildándose solo según ese mismo
dato, esta etiqueta solo lo hace visible en vez de que la clienta tenga
que recordarlo o abrir el historial de movimientos para confirmarlo.

### Punto 5 — "Stock de llaves por profesional", dentro de "Movimientos y tenencias de llaves"

Pedido explícito y detallado de la clienta, implementado tal cual lo
describió, con el prototipo ya armado antes de pedir confirmación
("Si me entendiste prearmalo y mostrame una captura de pantalla"):

- **"Accesos habilitados con la llave" se achica hasta el ancho justo
  de sus columnas** (incluida "Nombre"). `panel_accesos` pasa de una
  columna sola a un `QHBoxLayout` con dos mitades — `panel_accesos_izq`
  (título + `tabla_accesos` + observación, SIN stretch) a la izquierda,
  `panel_stock` (la tabla nueva, CON `stretch=1`) a la derecha, para
  que se quede con el ancho que Accesos deja libre. `_actualizar_
  accesos` pasa a correr `_ajustar_columnas`/fijar el ancho de
  `tabla_accesos` SIEMPRE (antes solo con un Tipo seleccionado) y el
  ancho queda FIJO (`setFixedWidth`, suma de las 4 columnas + el marco)
  en vez de estirarse con el resto de la fila. De paso, el "doble de
  ancho" que esta misma tabla pedía en una ronda anterior
  ("Accesos pide directamente el DOBLE de ancho", `factor=2`) queda
  SUPERADO por este pedido nuevo y más específico ("acortar", no
  agrandar) — `factor` vuelve a 1.
- **Tabla nueva, "Stock de llaves por profesional"** (`self.tabla_
  stock`, 3 columnas: Profesional/Tipo de llave/Depósito): una fila por
  cada `LlaveMovimiento` Tipo="Asignación" todavía ABIERTA (sin
  Devolución/Pérdida que la cierre) — reusa `self._movimientos_
  actuales` (ya enriquecido por `_actualizar_movimientos`, que ahora
  también guarda `_categoria_profesional`) sin repetir la consulta;
  `_actualizar_stock()` se llama al final de `_actualizar_movimientos`,
  así que se refresca sola ante cualquier alta/baja de movimiento. La
  columna "Depósito" usa `texto_estado_deposito` (punto 4). Alto fijo a
  3 filas (`_FILAS_VISIBLES_ACCESOS`, mismo criterio que Accesos, para
  que las dos tablas de la fila quedaran parejas), con
  `setStretchLastSection(True)` (mismo criterio que "Estado de cuenta"
  de Cargos especiales) para que "Depósito" se lleve el ancho sobrante.
- **Orden fijo, NO por click de encabezado**: pedido explícito —
  categoría B,R,E,A,X (constante nueva, `_ORDEN_CATEGORIA_STOCK`,
  DISTINTA de la jerarquía global B,R,A,E,X,C que usa `clave_orden_
  profesional`/`_opciones_profesional` para el resto de los selectores
  del sistema — acá E va antes que A) y, dentro de cada categoría,
  código natural (`clave_orden_codigo`, reusado tal cual).
- **Los dos botones de Accesos suben, alineados contra el INICIO de la
  tabla** (su borde de arriba, sin saltear el encabezado) — DISTINTO
  del criterio `_alto_hasta_primera_fila` que usan Tipos/Movimientos
  (alineados contra la primera fila de DATOS, saltando el encabezado).
  Se suma `_alto_hasta_la_tabla(titulo)` (nueva, devuelve solo el alto
  del título) para este caso puntual.
- **Buscador de profesional, debajo de "Eliminar acceso de llave"**:
  `combo_filtro_stock`, mismo widget/criterio que "punto 1.2" del
  documento general (`habilitar_busqueda_profesional`), con "Todos los
  profesionales" como primera opción — filtra `tabla_stock` sin tocar
  `tabla_accesos`. Se agrega al mismo `QWidget` que devuelve `_grupo_
  botones` para Accesos (`grupo_accesos.layout().addWidget(...)`, en
  vez de pasarlo como un botón más — `_grupo_botones` solo fija ancho y
  apila, sirve igual para un combo) y se suma a la cadena de foco
  general de la pantalla, entre "Eliminar acceso de llave" y el campo
  de observación de Movimientos.

Captura enviada a la clienta (ventana completa, `VentanaPrincipal` +
`ir_a_seccion("Llaves y otros conceptos")`, con tres profesionales de
categorías B/R/E con tenencias abiertas de ejemplo) para confirmar el
prototipo antes de darlo por cerrado — pendiente de su revisión.

### Punto 6 — planilla de importación de ejemplo

La hoja "Llave" de la planilla de importación YA tenía, de una ronda
anterior ("Planilla de importación de Llaves: tipos, accesos y
tenencias en una sola hoja"), una columna `DepositoAbonado` (SI/NO)
que ya alimenta `LlaveMovimiento.DepositoCobrado` al importar una
tenencia histórica — sin generar ningún `CargoEspecial` (es un dato de
antes de empezar a usar el sistema, no un cobro nuevo) — así que no
hizo falta ningún cambio de código para este punto, solo generar y
enviar un archivo de ejemplo: `app.importacion.plantillas.
generar_plantillas` más 4 filas de muestra agregadas a mano a la hoja
"Llave" (una llave de Edificio con una tenencia abonada y otra
bonificada, una de Unidad sin tenencia todavía, una "No especificada"
abonada) — verificado que importa sin errores contra una base de
prueba antes de enviarlo.

## Llaves/Oferta: ronda de ajustes sobre la captura del prototipo de Stock

Tres pedidos puntuales de la clienta al revisar la captura del
prototipo "Stock de llaves por profesional" (punto 5) y la de Oferta de
la vuelta anterior:

### Llaves: investigación de los campos de observación (consultado, sin tocar nada)

Pregunta de la clienta: "¿Muestran algo los campos de texto que están
abajo de la tabla 'Accesos...' y de la tabla 'Movimientos...'? Si no
tienen función alguna los eliminaría para ganar espacio." Investigado
contra el código (`campo_observacion_acceso`/`campo_observacion_
movimiento`, `_actualizar_observacion_*`/`_guardar_observacion_*`): SÍ
tienen función real — muestran y permiten editar la `Observacion` de la
fila actualmente SELECCIONADA en su tabla correspondiente (`LlaveAcceso.
Observacion`/`LlaveMovimiento.Observacion`), guardando al perder el
foco (`editingFinished`). Quedan deshabilitados y vacíos cuando no hay
ninguna fila elegida — lo que probablemente los hace parecer "sin
función" a primera vista, si no se los ve justo después de clickear una
fila. No se tocó nada: la clienta condicionó la eliminación a que NO
tuvieran función ("si no tienen función alguna los eliminaría"), y
estos sí la tienen — queda pendiente de que confirme si, sabiendo esto,
los quiere eliminar igual (perdería la posibilidad de anotar una
observación por acceso/movimiento) o prefiere conservarlos.

### Llaves: buscador de Stock a la par del título, tablas alineadas de punta a punta

Dos pedidos sobre la misma zona: "Reubicá el selector de profesional,
ponelo a la par de la etiqueta 'Stock de llaves por profesional' apenas
termina la misma sin ninguna otra etiqueta adicional. La tabla ponela
bien a la par de la que está a la izquierda, que tengan el mismo alto
que empiecen y terminen en el mismo lugar de la pantalla."

- **Combo a la par del título**: `combo_filtro_stock` (antes debajo de
  "Eliminar acceso de llave", con su propia etiqueta "Buscar
  profesional\n(filtra Stock de llaves)") se saca de la columna de
  botones por completo — ni el combo ni esa etiqueta quedan ahí. El
  título "Stock de llaves por profesional" pasa a vivir en un `QWidget`
  propio con un `QHBoxLayout` (título + combo, sin ninguna etiqueta de
  más), reemplazando al `QLabel` suelto que tenía antes.
- **Bug real de geometría detrás del desalineado** (confirmado con un
  script, medición pixel a pixel, mismo criterio de todo este
  documento): las dos tablas NO arrancaban ni terminaban en el mismo
  lugar, aun con el mismo alto fijo (`_FILAS_VISIBLES_ACCESOS` en las
  dos). Causa en dos capas:
  1. Un `QHBoxLayout` con un `QLabel` (14px de alto natural) y un
     `QComboBox` editable (20px, por el borde reservado para el foco +
     el padding de `estilos.py`) agregado con `addLayout` a un
     `QVBoxLayout` reporta, bajo la plataforma `offscreen`, un
     `sizeHint()` de esa fila completamente fuera de rango (144px
     medidos contra un alto real de 20px) — mismo tipo de inestabilidad
     de `sizeHint()` ya documentado para la leyenda de colores de
     Reservas/Oferta. Se corrige envolviendo el título+combo en un
     `QWidget` con `setFixedHeight` explícito (el mismo alto, medido en
     vivo con `combo.sizeHint().height()`, que también se le aplica a
     `titulo_accesos` del otro lado) — ninguno de los dos títulos
     depende más de un `sizeHint()` de layout anidado.
  2. Con los dos títulos ya al mismo alto fijo, seguía quedando un
     desalineado de pie a pie: `panel_accesos_izq` (con el campo
     `campo_observacion_acceso` DEBAJO de su tabla) es más alto que
     `panel_stock` (que no tiene ningún campo equivalente) — dentro del
     `QHBoxLayout` que los contiene (`fila_accesos`), por default Qt
     estira `panel_stock` hasta igualar esa altura mayor, y como ningún
     hijo de `panel_stock` puede crecer de verdad (título y tabla con
     alto fijo), ese sobrante se reparte como relleno ANTES, ENTRE y
     DESPUÉS de los dos — título y tabla terminaban corridos hacia
     abajo en la misma medida, en vez de quedar arriba del todo.
     Corregido agregando `panel_stock` a `fila_accesos` con
     `alignment=Qt.AlignmentFlag.AlignTop` (en vez de dejarlo en el
     alineamiento default, que estira/rellena) — el sobrante cae entero
     DEBAJO de `panel_stock`, invisible, sin correr nada adentro.
     Confirmado con el mismo script: título y tabla de Stock terminan
     en el píxel EXACTO que los de "Accesos habilitados con la llave",
     en las dos puntas.

Tests nuevos en `tests/test_gui_llaves.py`:
`test_combo_filtro_stock_vive_a_la_par_del_titulo_sin_etiqueta_propia`
(el combo está en la misma fila que el título, sin ninguna etiqueta
extra, y ya no cuelga de la columna de botones de Accesos);
`test_tablas_de_accesos_y_stock_empiezan_y_terminan_a_la_misma_altura`
(compara `mapTo`/`rect()` de las dos tablas y de los dos títulos,
mostrando la pantalla de verdad — no alcanza con `sizeHint()` para este
caso, ver el bug de arriba).

### Oferta de consultorios: columna de franjas estirada hasta el pie

Pedido explícito de la clienta sobre la captura de la vuelta anterior
(la que restauró "Agregar franja"/"Quitar franja" en la columna 1,
compactados): "el cuadro de la segunda columna, el de las franjas,
quedó extremadamente chico. Estiralo para que el botón 'Nueva búsqueda'
termine a la misma altura que los botones de agregar y quitar franja."

Con `lista_franjas` fijada a un alto chico (`_ALTO_LISTA_FRANJAS = 48`,
de la vuelta anterior, pensada para un pedido de "achicar" que esta
vuelta revierte) y un `columna_franjas.addStretch()` al final, el hueco
sobrante quedaba TODO abajo de "Nueva búsqueda" en vez de repartirse —
exactamente lo opuesto de lo que se busca ahora. Se revierte al
criterio de antes de esa ronda: `lista_franjas` vuelve a `stretch=1` sin
tope de alto (sigue teniendo su propio scroll si hay más franjas de las
que entran) y se saca el `addStretch()` final — con la lista como único
elemento flexible de la columna, absorbe sola el alto de sobra que le
imponga el `QSplitter` (que iguala las cuatro columnas a la más alta —
la del formulario, con los botones de franja ya restaurados en su pie),
empujando los tres botones de acción hasta el borde inferior de la
columna. Constante `_ALTO_LISTA_FRANJAS` se elimina (sin otro uso).

Confirmado con un script de geometría: `boton_nueva.bottom()` (columna
2) y `boton_quitar_franja.bottom()` (columna 1) coinciden en el mismo
píxel exacto (diferencia de 0px, contra la ventana de referencia
1500×850).

Tests en `tests/test_gui_oferta.py`: el test de "alto fijo" de la ronda
anterior se reemplaza por
`test_lista_franjas_estirada_hasta_el_pie_y_escrolea_con_mas_de_las_que_
entran` (stretch=1, sin tope de alto, sigue escrolleando con 20 franjas
cargadas).

## Llaves/Oferta: segunda ronda — qué muestra el cuadro de Accesos, columnas de Stock/Movimientos achicadas, cierre de Oferta

Cuarto conjunto de pedidos sobre la captura del prototipo de Stock:

- **"¿El cuadro de abajo de Accesos qué tendría que mostrar?"** Mismo
  mecanismo exacto que los de Tipos/Movimientos (ya confirmados por la
  clienta como funcionales): muestra y permite editar la `Observacion`
  de la fila ACTUALMENTE SELECCIONADA en "Accesos habilitados con la
  llave" (`campo_observacion_acceso`/`_actualizar_observacion_acceso`/
  `_guardar_observacion_acceso`, sin cambios de código — ya estaba así
  desde antes de esta vuelta, confirmado leyendo el código y
  reproduciéndolo con un script en vivo). Punto importante para
  entender por qué puede parecer "que no muestra nada": como "Accesos"
  depende de qué Tipo de llave esté seleccionado en la tabla de arriba
  (`_actualizar_accesos` solo puebla `tabla_accesos` cuando hay un
  `_tipo_seleccionado()`), el cuadro de observación de Accesos se queda
  deshabilitado y vacío hasta que se elige PRIMERO una fila en "Tipos
  de llaves" Y DESPUÉS una fila en "Accesos" — sin ese primer paso, no
  hay ninguna fila de Acceso que seleccionar, así que el cuadro
  correctamente no muestra nada (no es un bug, es la cascada Tipo →
  Acceso que esta pantalla siempre tuvo).
- **"Achicá la columna de Depósito en la tabla Stock para que se vea
  horizontalmente de una sin escrolear."** `self.tabla_stock.
  horizontalHeader().setStretchLastSection(True)` se saca — medido con
  un script de geometría: esa llamada le daba a "Depósito"
  ("Abonado"/"Bonificado", el texto más corto de las tres columnas)
  TODO el ancho que "Profesional"/"Tipo de llave" dejaban libre dentro
  de `panel_stock` (hasta 233px en el escenario de prueba, contra
  ~103px que necesita de sobra con el mismo padding que las otras dos
  columnas — `_ajustar_columnas`, sin cambios). Sin el stretch, la
  columna queda al ancho justo como el resto de la tabla, y lo que
  sobra del panel se queda en blanco a la derecha en vez de hincharla.
- **"En movimientos de llaves también achicá columnas... si se
  puede."** Dos ajustes reversibles, sin pérdida de información:
  - Los encabezados "Depósito cobrado"/"Depósito reintegrado" pasan a
    "Dep. cobrado"/"Dep. reintegrado" — esas dos columnas se
    dimensionaban por el ANCHO DEL TÍTULO (más largo que el contenido
    real, "$5.000"/vacío), así que abreviarlo angosta la columna sin
    tocar nada del dato.
  - La columna "Fecha" pasaba el nombre completo del día de la semana
    ("Lunes 19-10-2026", vía `_fecha_larga`) — inconsistente con el
    resto del sistema, que abrevia a 3 letras (`"ddd dd-MM-yyyy"`, ej.
    "lun 19-10-2026", ya usado en Registro de ausencias/Reservas/
    Configuración general). `_fecha_larga` pasa a `dia[:3]` en vez del
    nombre completo — mismo dato (el día de la semana sigue mostrándose),
    columna más angosta.
  - **Límite real, documentado**: estos dos cambios ahorran espacio
    real (medido: ~75px sobre un total de ~1188px en el escenario de
    prueba) pero no alcanzan, por sí solos, para eliminar el scroll
    horizontal cuando "Tipo de llave" trae un nombre de llave largo
    (el nombre incluye el del edificio, sección 3.7/"nomenclatura
    automática") o cuando "Profesional" necesita su ancho mínimo ya
    establecido (`>= 180px`, cubierto por un test existente). Achicar
    esas dos columnas de verdad implicaría truncar contenido real
    (nombre del profesional o de la llave) — no pedido explícitamente
    esta vuelta, así que se deja como la limitación aceptada de este
    "si se puede": el ahorro logrado es neto y sin pérdida de
    información, pero no garantiza cero scroll con nombres largos.
- **"Conforme con oferta de consultorios, cerralo."** Confirmado por la
  clienta — la solapa "Franjas agregadas a esta búsqueda" con
  `stretch=1` (de la ronda anterior) queda cerrada, sin más cambios
  pendientes sobre Oferta de consultorios en esta vuelta.

Tests nuevos en `tests/test_gui_llaves.py`:
`test_columna_deposito_de_stock_no_se_estira_mas_alla_de_su_contenido`
(confirma `stretchLastSection() is False` y que la columna no supera el
doble de su ancho justo con padding) y
`test_fecha_de_movimientos_usa_el_dia_de_la_semana_abreviado` (el texto
de la celda arranca con una abreviatura de 3 letras, nunca con el
nombre completo del día). `test_columnas_de_deposito_cobrado_y_
reintegrado_tienen_el_mismo_ancho` se actualiza para medir contra "Dep.
reintegrado" (el título nuevo) en vez de "Depósito reintegrado".

## Planilla de importación de Llaves: rediseño en tres hojas (Llave / LlaveAcceso / LlaveMovimiento)

Pedido de la clienta, surgido al preguntar si la planilla de importación
"toma el tipo de llave, el nombre, el acceso y el stock" a partir de
cargar, por profesional, todas las llaves ya distribuidas. Investigado
antes de responder: SÍ tomaba todo eso, pero con un hueco real que la
clienta no había contemplado — la hoja única "Llave" de aquel momento
(ver "Planilla de importación de Llaves: tipos, accesos y tenencias en
una sola hoja", más arriba) creaba un Tipo de llave NUEVO por cada fila,
sin ningún mecanismo de fusión: si varios profesionales tenían copia de
la MISMA llave física (mismo Tipo + Edificio), cada fila terminaba en un
"Tipo de llave" propio con 1 copia/1 asignada/0 disponibles, en vez de un
único Tipo con varias copias — funcionaba igual para la alerta de "le
falta la llave" en Reservas, pero dejaba el catálogo "Tipos de llaves"
fragmentado en entradas que a simple vista parecen duplicadas.

Consultada la clienta con tres alternativas (`AskUserQuestion`), eligió
una cuarta, más clara, que ella misma propuso: tres hojas separadas, una
por cada tabla real del modelo (`Llave`/`LlaveAcceso`/`LlaveMovimiento`)
— "Tipos de llave" (con stock inicial de 1000 para que la importación
nunca falle por falta de stock, ajustado a mano después), "Accesos de
llave" y "Llaves distribuidas por profesional" (una fila por cada copia
ya repartida, con si abonó el depósito o fue bonificado). Confirmado con
ella que entendí bien antes de tocar código (preguntó "avisame si me
expliqué").

### El problema que su propio diseño no resolvía: cómo enlazar las tres hojas

El `Nombre` de un Tipo de llave lo arma el sistema solo (`siguiente_
nombre_llave`, "Tipo llave E1"...) — no hay forma de saberlo de antemano
al escribir la planilla, así que las hojas "Accesos" y "Llaves
distribuidas" necesitaban alguna forma de decir "esta fila es sobre ESE
Tipo de la hoja 1" sin depender de ese nombre. Consultado aparte
(`AskUserQuestion`, tres opciones), eligió la recomendada: un "Código"
propio, inventado por ella (cualquier texto corto, ej. "LL-01"), que la
hoja "Llave" suma como columna nueva y las hojas "LlaveAcceso"/
"LlaveMovimiento" repiten (columna "CodigoLlave") para decir a qué Tipo
se refiere cada una de sus filas — nunca se guarda en la base, es
puramente de planilla, solo sirve para que la importación una las tres
hojas entre sí durante esa corrida.

### Modelo nuevo (`app/importacion/definiciones.py`)

`COLUMNAS_PLANTILLA` reemplaza la vieja entrada única `"Llave"` por tres,
consecutivas (el orden del dict es el orden real de importación, vía
`ENTIDADES_IMPORTABLES = list(COLUMNAS_PLANTILLA.keys())` — "Llave"
tiene que procesarse antes que las otras dos, que la referencian):

- **"Llave"**: `Codigo, Tipo, ValorDepositoActual, Observacion` — sin los
  tres `CampoLibre` de siempre: a diferencia de los catálogos genéricos
  (`PantallaCRUD`), la tabla `Llave` nunca los sumó (esta pantalla está
  "armada a mano, no `PantallaCRUD`" — ver esa sección más arriba), no
  hay columna a la que mapearlos.
- **"LlaveAcceso"**: `CodigoLlave, Edificio, Unidad, Nombre, Observacion`
  — Edificio es obligatorio (`LlaveAcceso.IdEdificio` es `NOT NULL`),
  Unidad opcional (solo para una llave de Tipo "Unidad" que apunta a una
  puntual).
- **"LlaveMovimiento"**: `CodigoLlave, Profesional, DepositoAbonado` —
  una fila por cada copia ya repartida; `Profesional` por Código, mismo
  criterio que el resto de la planilla.

### Mecánica (`app/importacion/importar_excel.py`)

`importar_planilla` arma `mapa_codigo_llave: dict[str, int] = {}` una
sola vez, ANTES del loop sobre `ENTIDADES_IMPORTABLES`, y lo pasa a cada
llamada de `importar_hoja` (parámetro nuevo, `mapa_codigo_llave`) — tiene
que vivir ahí, no dentro de `importar_hoja`, porque necesita persistir
ENTRE una llamada y la siguiente: la hoja "Llave" lo completa, las otras
dos lo leen después. `_resolver_referencias` suma un parámetro homónimo
y un helper nuevo, `_buscar_codigo_llave(codigo, mapa_codigo_llave,
errores)`, compartido por las ramas `"LlaveAcceso"`/`"LlaveMovimiento"` —
resuelve "CodigoLlave" contra el mapa en memoria, nunca contra ninguna
columna de la base (ese Código no se guarda en ningún lado).

`_ya_existe_identico` se renombra `_buscar_identico` y pasa a devolver el
**Id** de la fila igual ya cargada (no solo un bool) — necesario para
"Llave": si la fila de la hoja 1 resulta duplicada de un Tipo ya
existente (ej. toda la planilla se reimporta sin querer), igual hace
falta ese Id para que `mapa_codigo_llave[codigo]` apunte al Tipo YA
existente, y así "LlaveAcceso"/"LlaveMovimiento" de esa misma corrida
sigan pudiendo resolver su "CodigoLlave" en vez de reportar "no
encontrado" — un reimport completo de la planilla entera queda prolijo
(Llave se marca duplicada, LlaveAcceso/LlaveMovimiento se procesan
igual, apuntando al Tipo correcto) en vez de romper en cascada.

"LlaveAcceso"/"LlaveMovimiento" nunca se tratan como duplicadas de una
fila ya existente — mismo criterio (sin cambios de fondo) que ya regía
para los accesos/tenencias de la vieja hoja única: un acceso o una
tenencia nueva siempre se agrega, no se compara.

`importar_hoja`, rama `"Llave"`: valida que "Codigo" venga completo
(error de fila si falta) y que sea único DENTRO de esta misma hoja
(error si se repite); si pasa, crea la `Llave` (mismo armado de
`Nombre`/validación de `Tipo` de siempre, ahora SIN pasarle `id_edificio`
a `siguiente_nombre_llave` — el edificio todavía no se sabe en este
punto, se carga recién en "LlaveAcceso") e ingresa sola
`_STOCK_INICIAL_IMPORTACION = 1000` copias de stock
(`ingresar_copias(..., observacion="Stock inicial de importación
(ajustar con Ingreso/Pérdida)")`) — la clienta ajusta el número real a
mano después, desde la pantalla de Llaves.

Rama `"LlaveAcceso"`: llama a `agregar_acceso_llave` directo (reusa sus
mismas validaciones de siempre — una llave Tipo Edificio no admite más
de un edificio, Tipo Unidad exige una unidad puntual). Rama
`"LlaveMovimiento"`: mismo armado de siempre para la tenencia histórica
("Asignación" sin `CargoEspecial`, el depósito cobrado/monto sale de
`DepositoAbonado` + `Llave.ValorDepositoActual` del Tipo resuelto) — ya
no necesita `ingresar_copias` propio (consume del stock inicial que la
hoja "Llave" ya precargó).

### Instrucciones (`app/importacion/plantillas.py`)

La hoja "Instrucciones" de la planilla descargable suma un bloque nuevo
explicando las tres hojas, el orden de carga, qué es "Codigo"/
"CodigoLlave" y por qué, y el ajuste manual de stock pendiente después
de importar — mismo criterio que el resto de esa hoja (texto plano,
una línea por `ws.append`).

### Tests

`tests/test_importacion.py`: se borran los 7 tests de la vieja hoja
única (duplicada con edificio/profesional mezclados, accesos y
tenencias armados desde la misma fila) y se arma una batería nueva —
por hoja (`Llave`: guarda Código, ingresa stock inicial, sin Código
reporta error sin romper el resto, sin Tipo ídem, Código duplicado en
la misma hoja reporta error, duplicado real no se vuelve a crear;
`LlaveAcceso`: crea el acceso, Código inexistente reporta error,
Edificio inexistente reporta error; `LlaveMovimiento`: con/sin depósito
abonado, profesional inexistente, Código inexistente) más dos de punta a
punta: las tres hojas juntas enlazan por Código al mismo `IdLlave`, y
reimportar toda la planilla deja "Llave" duplicada pero "LlaveAcceso"
sigue resolviendo el Código contra el Tipo ya existente.

## Llaves: diálogo de carga a profesional — ya estaba resuelto

Pedido: "Cuando se cargue una llave a un profesional que por defecto
en el cuadro de diálogo el depósito sea 'Depósito abonado (se cobra el
monto)'." Investigado antes de tocar nada: `_DialogoAsignar.combo_
deposito` (`app/gui/pantallas/llaves.py`) ya agrega "Depósito abonado
(se cobra el monto)" como PRIMER ítem (índice 0, el default de todo
`QComboBox` recién creado) desde una ronda anterior — ya documentado en
un comentario en el propio código ("pedido explícito posterior de la
clienta: cuando asigno una llave por defecto que el depósito sea
Depósito abonado") y cubierto por un test ya existente,
`test_dialogo_asignar_arranca_en_abonado_con_monto_habilitado`
(`tests/test_gui_llaves.py`), que sigue pasando tal cual. Lo único que
puede forzarlo a "Bonificado" es `_al_cambiar_profesional` cuando el
profesional elegido es categoría B (regla de negocio aparte, confirmada
por la clienta en su momento: "un profesional B nunca paga depósito").
No hacía falta ningún cambio de código — este pedido quedaba
satisfecho por trabajo de una ronda anterior; se cierra solo con la
verificación.


## Llaves (Movimientos y tenencias): default de depósito ya resuelto + bug real en "Devolución" con la tabla filtrada

Tres pedidos de la clienta sobre `_DialogoAsignar`/`_PanelLlaves`
(`app/gui/pantallas/llaves.py`):

> "Que al asignar una llave el valor dentro del cuadro de diálogo por
> defecto en el campo 'Depósito' sea 'Depósito abonado (se cobra el
> monto)' para todos los profesionales, salvo para los de categoría B,
> así que por defecto sea 'Depósito bonificado (no se cobra nada)'.
> Igualmente que se pueda setear como depósito bonificado al resto de
> las categorías de profesionales. Cuando filtro en la tabla de abajo
> por profesional, selecciono la llave por la cual quiero hacer una
> devolución, pero al pinchar en el botón 'Devolución copia del
> profesional' me ofrece devolver otra llave, la que tenía marcada con
> la tabla sin filtrar."

### Los dos primeros puntos: ya estaban resueltos

Investigado antes de tocar nada: `combo_deposito` ya arranca en
"Abonado" (índice 0) para cualquier profesional, y `_al_cambiar_
profesional` solo fuerza "Bonificado" y DESHABILITA el combo cuando la
categoría elegida es B (de una ronda anterior, "un profesional B nunca
paga depósito") — para cualquier otra categoría el combo queda
habilitado, así que ya se puede elegir "Bonificado" a mano, y `valores()`
ya respetaba esa elección (`cobrar_deposito = combo_deposito.
currentData() == "abonado"`, sin ningún caso especial por categoría). No
hacía falta ningún cambio de código — se cierra solo con la
verificación: test nuevo parametrizado en `tests/test_gui_llaves.py`,
`test_dialogo_asignar_permite_bonificado_para_cualquier_categoria_no_
b` (R/A/E/X, confirma default "Abonado" + combo habilitado + se puede
pasar a "Bonificado" y queda en `valores()`).

### El tercer punto: bug real — "Devolución" ofrecía la llave de otra fila cuando la tabla estaba filtrada

Investigado en `_actualizar_movimientos`: la lista completa
(`self._movimientos_actuales`, ordenada) se queda SIN filtrar a
propósito porque `_actualizar_stock` la necesita completa — lo que
`combo_filtro_movimientos` filtra es solo una lista aparte
(`filas_movimientos`) con la que se llena `tabla_movimientos`. Pero
`_movimiento_seleccionado()` (el helper que usan TODOS los botones de
esta sección — Devolución, Pérdida, el campo Observación) indexaba
`filas[0].row()` (la posición de la fila seleccionada EN LA TABLA, que
refleja lo filtrado) contra `self._movimientos_actuales` (la lista SIN
filtrar) — con un filtro activo que ocultaba alguna fila anterior, la
posición ya no coincidía entre las dos listas y devolvía el movimiento
de otra fila.

Fix: `self._movimientos_mostrados` (nueva), guarda exactamente la
lista `filas_movimientos` con la que se armó la tabla en el último
refresco — `_movimiento_seleccionado()` indexa contra ESA lista en vez
de `self._movimientos_actuales`. `self._movimientos_actuales` sigue
sin tocarse (`_actualizar_stock` sigue leyendo la lista completa, sin
filtrar).

Test nuevo en `tests/test_gui_llaves.py`:
`test_movimiento_seleccionado_respeta_el_filtro_de_profesional` — dos
profesionales con una asignación cada uno, filtra por el que NO queda
primero en la lista sin filtrar (el orden por defecto agrupa
"Asignación" por apellido, así que hay que elegir el apellido que
ordena después para que la fila 0 filtrada y la fila 0 sin filtrar
sean movimientos distintos) y confirma que `_movimiento_seleccionado()`
devuelve el de la fila realmente marcada. Confirmado que el test
reproduce el bug exacto revirtiendo el fix a mano (falla, trae el
movimiento del otro profesional) y pasa con el fix aplicado.

pyflakes limpio en `app/gui/pantallas/llaves.py` y el archivo de test.
Suite conjunta de `test_llaves.py`/`test_gui_llaves.py`: 129 passed.


## Llaves (Movimientos y tenencias): defaults de Devolución + columna "Período imputado" + rediseño de la solapa

Seis pedidos de la clienta sobre la solapa "Movimientos y tenencias de
llaves" (`app/gui/pantallas/llaves.py`), todos juntos:

> "Quiero que cuando se cargue una devolución, se ofrezca por defecto
> como monto a reintegrar el importe del depósito actual de la llave en
> cuestión. Cuando se cargue la devolución, también que aparezca por
> defecto que el período a imputar es el siguiente, no el actual. La
> única excepción, que marque por defecto período actual si es comienzo
> de mes y la liquidación aún no se emitió. Achicame las columnas de la
> tabla "Movimientos de llaves" para dar lugar a una nueva columna.
> "Período imputado", con formato "yyyy-mm", una palabra arriba de la
> otra [...]. La vamos a ubicar luego de "Dep. reintegrado". Para darle
> lugar a esa columna, sacale un poco de ancho a "Dep. cobrado" y "Dep.
> cobrado". Que esas columnas se pasen a llamar "Depósito cobrado", y
> "Depósito reintegrado", duplicá el alto de la celda de título y poné
> en esas columnas una palabra arriba de la otra en la etiqueta del
> título, luego reducí al mínimo el ancho de esas dos columnas sin
> apelmazar el título. Que depósito cobrado tenga el ancho de depósito
> reintegrado que es mas alta. Abajo de la tabla "Accesos habilitados
> con la llave" hay un cuadro que no tiene sentido alguno, eliminalo.
> Subí la tabla "Movimientos de llaves" abajo de las tablas de arriba
> por ese espacio que se ganó al eliminar ese cuadro obsoleto. El
> filtro de profesionales que está arriba del botón "Ingresar copia al
> stock" movelo al costado de la etiqueta "Movimientos de llaves"
> arriba de la tabla de abajo, para que quede parecido al formato de
> "Stock de llaves por profesional"."

### 1-2. Defaults de `_DialogoDevolucion`: monto = depósito actual, período = siguiente salvo excepción

`spin_monto` arrancaba en `movimiento["MontoCobrado"] or 0` (lo que se
había cobrado en su momento) — ahora arranca en `Llave.
ValorDepositoActual` de la llave de ese movimiento (el depósito vigente
HOY, que puede haber cambiado desde que se asignó). `combo_periodo`
arrancaba siempre en "Período actual" — ahora arranca en "Período
siguiente", salvo la excepción pedida: "Período actual" si HOY
(`fecha_actual(conn)`, no la fecha real del sistema — mismo criterio de
"hoy operativo" que el resto de la app) es día 1 del mes Y todavía no
existe una `LiquidacionEmitida` para ese profesional en el período
actual (`emitida/no emitida`, sin importar `EstadoEnvio` — cualquier
fila ya alcanza para considerarla "emitida").

### 3-4. Columna nueva "Período imputado" + encabezado de dos líneas en Depósito cobrado/reintegrado

`LlaveMovimiento` no tenía ninguna columna que ligara un movimiento con
el `CargoEspecial` que pudo haber generado (solo `CargoEspecial.
IdLlave` liga al tipo de llave, no al movimiento puntual) — para poder
mostrar el período en la tabla hizo falta guardarlo directo en el
movimiento. Columna nueva `LlaveMovimiento.PeriodoImputado` (`TEXT`,
`app/db/schema.sql` + `_COLUMNAS_NUEVAS` en `app/db/migraciones.py`):
`asignar_llave`/`devolver_llave` (`app/negocio/llaves.py`) calculan el
período resuelto (el que ya se le pasaba a `crear_cargo_especial`) UNA
vez y lo guardan tanto en el `LlaveMovimiento.crear(...)` como en el
`crear_cargo_especial(...)` — queda en `None` cuando no hubo depósito
cobrado/reintegrado (Pérdida, o Asignación/Devolución sin depósito).

En la tabla: columna nueva en el índice 7 (antes de "Observación", que
pasa de 7 a 8 — `setColumnCount(8)`→`9`), encabezado "Período\nimputado"
(con salto de línea literal, mismo mecanismo ya usado en Registrar
pagos: Qt duplica el alto de TODA la fila de encabezados y angosta la
columna al ancho de la palabra más larga, sin código manual extra),
celda centrada con `item_centrado` (ni texto libre ni importe, mismo
criterio que la columna homónima de Registrar pagos). Los encabezados
de las columnas 5/6 pasan de "Dep. cobrado"/"Dep. reintegrado" (una
sola línea) a "Depósito\ncobrado"/"Depósito\nreintegrado" (dos líneas) —
mismo mecanismo de salto de línea, que de paso angosta cada columna al
ancho de su palabra más larga en vez de necesitar que quepa el título
entero en una sola línea. El `ancho_deposito = max(columnWidth(5),
columnWidth(6))` que ya igualaba las dos columnas (de una ronda
anterior, cuando el contenido numérico podía ser más ancho que el
título) se deja sin tocar — con el título en dos líneas ahora es ese
`max(...)` el que efectivamente decide el ancho final de ambas
columnas, y sigue siendo "la que sea más ancha" sin importar si ese
ancho lo impone el título o el contenido.

### 5. Cuadro sin sentido debajo de "Accesos habilitados con la llave"

Era `campo_observacion_acceso`, un `QLineEdit` editable que mostraba y
guardaba la Observación del acceso seleccionado en `tabla_accesos` —
remanente de una ronda anterior, sin ninguna etiqueta ni indicación de
qué era, que ya no tenía ningún uso real reportado por la clienta.
Eliminado por completo: el campo, su conexión a `editingFinished`, la
conexión de `tabla_accesos.itemSelectionChanged` que lo actualizaba, y
los métodos `_actualizar_observacion_acceso`/`_guardar_observacion_
acceso`.

### 6. Tabla "Movimientos de llaves" sube + filtro de profesional al costado del título

Al sacar el cuadro del punto 5, la fila de la grilla donde vive
"Movimientos de llaves" queda más corta y sube automáticamente (mismo
`QGridLayout` de siempre, sin ningún código adicional para este punto
puntual). `combo_filtro_movimientos` (antes una fila propia arriba del
botón "Ingresar copia al stock", en la columna de botones) se mueve a
una fila título+combo al lado de la etiqueta "Movimientos de llaves"
(`fila_titulo_movimientos`, mismo patrón ya usado para "Stock de llaves
por profesional"/`fila_titulo_stock`).

**Bug de alineación encontrado al mover el combo:** la fila
título+combo queda más alta (23px, la altura del combo) que la
etiqueta sola (15px) que antes usaba `_alto_hasta_primera_fila` para
calcular cuánto espaciador ponerle arriba al primer botón del grupo
("Ingresar copia al stock") — con el espaciador calculado contra la
altura vieja, el botón quedaba 7px más arriba que la primera fila de
datos de la tabla. Fix: `_alto_hasta_primera_fila` pasa a recibir un
`int` (la altura ya resuelta) en vez de un `QLabel` — en el call site de
Movimientos se le pasa `max(titulo_movimientos.sizeHint().height(),
combo_filtro_movimientos.sizeHint().height())`. Confirmado con un
script offscreen (`.mapToGlobal(.rect().topLeft()).y()` sobre el botón
y sobre la tabla): antes del fix, botón en y=455 vs. primera fila de la
tabla en y≈462 (7px de diferencia); después, y=463 vs. y≈462 (1px, la
misma tolerancia que ya tenía esta pantalla en otras filas antes de
esta ronda).

Cadena de foco (`instalar_enter_avanza_foco`) actualizada para reflejar
los dos cambios de layout (orden visual real, de arriba hacia abajo):
sin `campo_observacion_acceso` (eliminado), y con
`combo_filtro_movimientos` corrido a su nueva posición (antes de
`campo_observacion_movimiento`, después de `combo_filtro_stock`).

### Tests y verificación

`tests/test_llaves.py` (negocio): `test_asignar_llave_sin_deposito`
ampliado (`PeriodoImputado is None`); dos tests nuevos,
`test_asignar_llave_con_deposito_guarda_periodo_imputado_en_el_
movimiento`/`test_devolver_llave_con_reintegro_guarda_periodo_
imputado_en_el_movimiento` (período dinámico vía `sumar_meses(periodo_
actual(conn), 1)`, no un literal — `crear_cargo_especial` solo acepta
el período actual o el siguiente, un literal fijo rompe según en qué
período esté corriendo la suite); `test_devolver_llave_sin_reintegro_
no_genera_cargo` ampliado (`PeriodoImputado is None`).

`tests/test_gui_llaves.py`: `test_orden_de_foco_sigue_el_orden_visual_
de_los_botones` actualizado a la cadena nueva; `test_columnas_de_
deposito_cobrado_y_reintegrado_tienen_el_mismo_ancho` reescrito para el
título en dos líneas (ya no exige que el ancho alcance para el título
entero en una sola línea, sino para la palabra más larga de las tres:
"Depósito"/"cobrado"/"reintegrado"); test nuevo `test_encabezado_de_
deposito_cobrado_y_reintegrado_duplica_el_alto` (mismo criterio que el
test análogo de Registrar pagos: `header.height() > fontMetrics().
height()`); `test_tabla_movimientos_suma_columna_observacion` corregido
al índice nuevo (7→8); test nuevo `test_tabla_movimientos_suma_columna_
periodo_imputado` (asigna con depósito vía `_DialogoAsignar` monkeypar-
cheado, confirma encabezado "Período\nimputado" en el índice 7 y el
valor guardado en la celda).

pyflakes limpio en `app/gui/pantallas/llaves.py`, `app/negocio/llaves.
py` y los dos archivos de test. Suite conjunta de `test_llaves.py`/
`test_gui_llaves.py`/`test_migraciones.py`: 181 passed. Captura de
pantalla offscreen (con `hoja_estilos()` aplicada) confirmó visualmente
los 6 puntos: ancho igual en Depósito cobrado/reintegrado (73px cada
una en la corrida sin estilos, 81px con estilos — el mismo valor en
ambas columnas en los dos casos), encabezado de esas columnas y de
Período imputado partido en dos líneas con el alto de la fila de
encabezados duplicado, columna Período imputado ubicada entre Depósito
reintegrado y Observación, cuadro de Observación de acceso ya no
aparece debajo de "Accesos habilitados con la llave", tabla de
Movimientos subida a continuación directa de la fila de arriba, y el
filtro de profesional al costado de la etiqueta "Movimientos de
llaves" con el mismo formato que "Stock de llaves por profesional".


## Mensajes de categoría A: bug real — una llave imputada a otro período no aparecía en el detalle de ese período

Bug real reportado por la clienta mientras revisaba el caso A3 Lucía
de la ronda de arriba, con el caso testigo de A30 Morgana en la misma
base real:

> "Tengo llaves que registré en noviembre para imputar en el mes de
> diciembre, como el caso de A30, no me la incluyó en el detalle, me
> lo corroborás por favor..?"

Investigado contra la base real: el depósito de A30 (`LlaveMovimiento.
Fecha='2026-11-29'`) tanto en `movimiento_periodo_aislada` como en el
propio `mensaje_detalle_reserva_aislada` (`app/negocio/mensajes.py`)
filtraba la tabla `LlaveMovimiento` por `Fecha LIKE 'AAAA-MM-%'` (la
fecha REAL en que se cargó el movimiento) — a diferencia de
`CargoEspecial`/`HistorialPagos`, en esas mismas dos funciones, que ya
filtran por `PeriodoImputado` (a qué período se imputa económicamente,
columna que existe justo para este caso: "Llaves: devolución monto/
período default" de una ronda anterior). Una llave cargada a fin de
noviembre con "Período a imputar" en diciembre quedaba buscándose
siempre en el mes de su fecha real (noviembre), nunca en el período al
que en verdad se imputó.

**Fix:** las dos consultas de `LlaveMovimiento` en `mensajes.py` pasan
de `Fecha LIKE ?` a `COALESCE(PeriodoImputado, substr(Fecha, 1, 7)) =
?` — un movimiento con `PeriodoImputado` cargado (cualquiera creado con
el código ya corregido de `asignar_llave`/`devolver_llave`) se cuenta
en el período al que se imputó; uno viejo, de antes de que existiera
esa columna (siempre `NULL`), sigue cayendo en el mes de su `Fecha`
real, mismo comportamiento de siempre — el fallback no les cambia nada.
`app/negocio/balance.py` (`fuera_de_liquidacion_periodo`, Panel de
control) se deja SIN TOCAR a propósito: su propio docstring documenta
que es un reporte deliberadamente "por Fecha real del mes" (qué pasó
de verdad ese mes calendario), un concepto distinto al saldo imputado
de un A — no es el mismo bug.

**Caso A30 puntual (sin fix de código posible):** sus dos movimientos
de llave en la base real tienen `PeriodoImputado = NULL` — quedaron
creados con una versión de la app anterior a que existiera esta
columna, así que no hay ningún período imputado que recuperar para
ellos. El fix de código alcanza para toda llave que se registre de acá
en adelante (una vez que la clienta actualice la app que tiene en uso),
pero esos dos movimientos puntuales necesitan una corrección a mano
si corresponde que entren en diciembre.

Tests nuevos: `tests/test_mensajes.py`
(`test_movimiento_periodo_aislada_llave_usa_periodo_imputado_no_fecha_real`,
`test_movimiento_periodo_aislada_llave_sin_periodo_imputado_usa_la_fecha`,
`test_detalle_aislada_deposito_de_llave_usa_periodo_imputado_no_fecha_real`
— mismo escenario exacto: llave con `Fecha='2026-11-29'`/
`PeriodoImputado='2026-12'`, confirma que no cuenta en noviembre y sí
en diciembre; el segundo test confirma que sin `PeriodoImputado` sigue
cayendo en el mes de la fecha, sin romper los tests preexistentes que
nunca pasaban esta columna). pyflakes limpio en `app/negocio/
mensajes.py` y el archivo de test. Suite conjunta de `test_mensajes.py`/
`test_llaves.py`/`test_pagos.py`/`test_balance.py`/`test_panel_control.
py`/`test_gui_mensajeria.py`/`test_gui_llaves.py`: 394 passed, 3 failed
— los 3 son los ya documentados de `test_gui_mensajeria.py` por el
reloj real del sandbox cerca de fin de mes (ver "Fallos conocidos del
sandbox/contenedor" más arriba), ajenos a esta ronda.


## Movimientos y tenencias de llaves: copiar al portapapeles el mensaje de categoría A al cargar una llave o un cargo especial

Pedido explícito de la clienta:

> "Recién cargué a un profesional categoría A una llave para el período
> en curso, cuando completa el proceso me tiene que cargar en el
> portapapeles el mensaje incluyendo esa llave que acabo de cargar,
> mismo comportamiento para cuando quiera cargar un cargo especial."

Patrón ya existente en el sistema, nunca extraído a un helper compartido
(cada pantalla tiene su propia copia): `_actualizar_portapapeles_si_es_
aislada` en Registrar pagos (`app/gui/pantallas/pagos.py`, ronda de
"Horas aisladas: mensajes con importe desactualizado...") y
`_copiar_mensaje_detalle` en Reservas aisladas — las dos regeneran y
copian solas, sin que el operador tenga que volver a Centro de
mensajería, el "DETALLE RESERVA {MES}" (`mensaje_detalle_reserva_
aislada`, `app/negocio/mensajes.py`) de un profesional categoría A
después de cualquier movimiento que lo afecte. Confirmado leyendo esa
función: no tiene ningún chequeo interno de categoría (solo valida que
el profesional exista) — es el llamador el que tiene que decidir
cuándo corresponde copiar, igual que ya hace `pagos.py` con su propio
`if profesional["CategoriaProfesional"] != "A": return`. Confirmado
también que el mensaje SÍ incluye las líneas de depósito/reintegro de
llave ("+ Depósito por llave .../- Reintegro depósito llave ...",
`app/negocio/mensajes.py`, sección 1 del cuerpo del mensaje) — es
exactamente lo que hace falta actualizar.

**Llaves** (`app/gui/pantallas/llaves.py`, `_PanelLlaves`): método nuevo
`_actualizar_portapapeles_si_es_aislada(self, id_profesional)` (mismo
cuerpo que la versión de `pagos.py`: guard de categoría A, `mensaje_
detalle_reserva_aislada(..., periodo=periodo_actual(self.conn))` en
`try/except ValueError`, `QGuiApplication.clipboard().setText(...)`),
llamado tanto desde `_asignar` (el caso pedido explícitamente) como
desde `_registrar_devolucion` — una devolución también cambia la línea
de reintegro del mismo mensaje, así que copiarla de nuevo ahí sigue el
mismo criterio sin que la clienta tenga que pedirlo aparte. No se
sumó a `_registrar_perdida`: la consulta de `mensaje_detalle_reserva_
aislada` solo trae movimientos `Tipo IN ('Asignación', 'Devolución')`,
una Pérdida no aparece nunca en ese mensaje, así que no habría nada que
actualizar.

**Cargos especiales** (`app/gui/pantallas/novedades.py`,
`_PanelCargosEspeciales`): mismo método nuevo, mismo cuerpo, llamado al
final de `_crear` (después de confirmar el alta y de la regeneración de
liquidación si correspondía).

Tests nuevos: `tests/test_gui_llaves.py`
(`test_asignar_llave_a_categoria_a_actualiza_el_portapapeles`, confirma
"DETALLE RESERVA" y "Depósito por llave" en el texto copiado;
`test_asignar_llave_a_categoria_r_no_toca_el_portapapeles`, un R no
dispara ninguna copia; `test_registrar_devolucion_a_categoria_a_
actualiza_el_portapapeles`); `tests/test_gui_novedades.py`
(`test_crear_cargo_especial_a_categoria_a_actualiza_el_portapapeles`,
`test_crear_cargo_especial_a_categoria_r_no_toca_el_portapapeles`) —
mismo mecanismo de monkeypatch de `QGuiApplication.clipboard()` ya usado
en `tests/test_gui_pagos.py`. pyflakes limpio en `app/gui/pantallas/
llaves.py`, `app/gui/pantallas/novedades.py` y los dos archivos de
test. Suite conjunta de `test_gui_llaves.py`/`test_llaves.py`/`test_gui_
novedades.py`/`test_gui_pagos.py`: 394 passed, sin fallos nuevos.


## Llaves: nueva opción de Depósito "Ajuste (no se cobra pero se devuelve)"

Pedido explícito de la clienta:

> "Aparte de 'Déposito abonado' y 'Depósito bonificado' agregame una
> tercer opción, 'Ajuste (no se cobra pero se devuelve)'. El
> comportamiento es un mix entre las otras dos opciones, no se cobra,
> pero recuerda que en el caso de reintegro de llaves hay que devolver
> el depósito. Es para que esto me permita hacer ajustes fáciles por
> llaves que me quedaron mal asignadas desde antes."

Investigado el modelo antes de tocar código (`app/negocio/llaves.py`):
`LlaveMovimiento.DepositoCobrado` servía dos propósitos a la vez — (1)
decidir si `asignar_llave` genera un `CargoEspecial` real y (2)
pre-tildar "Reintegrar depósito" en `_DialogoDevolucion`. El modo nuevo
necesita separarlos: no genera cargo (como Bonificado) pero sí tiene
que recordar que corresponde reintegrar (como Abonado) — no alcanza con
reusar el booleano existente.

**Modelo de datos:** columna nueva `LlaveMovimiento.AjusteSinCobro`
(`INTEGER NOT NULL DEFAULT 0`, `schema.sql` + `_COLUMNAS_NUEVAS` en
`app/db/migraciones.py`), significativa solo en una fila `Tipo=
'Asignación'`. `DepositoCobrado` se queda en 0 para este modo (ningún
cobro real: sigue siendo correcto para todo lo que ya lee ese campo
como "plata efectivamente cobrada" — `balance.py`, `mensajes.py`, la
columna "Dep. cobrado" de la tabla "Movimientos de llaves").

**`asignar_llave`** (`app/negocio/llaves.py`) suma el parámetro
`ajuste_sin_cobro: bool = False`. Con `True`: no llama a `crear_cargo_
especial` (igual que `cobrar_deposito=False`), pero sí resuelve y
guarda `MontoCobrado` (default `Llave.ValorDepositoActual`, igual que
Abonado) y `AjusteSinCobro=1` — `MontoCobrado` ya era, antes de este
cambio, el campo que `devolver_llave` usa como default del monto a
reintegrar (`asignacion["MontoCobrado"] or 0.0`), así que **`devolver_
llave` no necesitó ningún cambio**: una devolución sobre una asignación
de Ajuste ya reintegra el monto guardado sin que el negocio tenga que
saber en qué modo se asignó. `PeriodoImputado` se queda en blanco para
Ajuste, mismo criterio que Bonificado (ninguno de los dos genera cargo
que imputar).

**GUI** (`app/gui/pantallas/llaves.py`):
- `_DialogoAsignar.combo_deposito` suma la tercera opción. `_al_cambiar_
  deposito` habilita `spin_monto` para "abonado" Y "ajuste" (antes solo
  para "abonado") — el operador necesita poder fijar el importe
  referencia para el reintegro futuro. `valores()` devuelve `ajuste_
  sin_cobro` y resuelve `monto_cobrado` para cualquiera de los dos
  modos que lo necesite. La restricción existente de categoría B
  ("nunca paga depósito", fuerza Bonificado y deshabilita el combo
  entero) no se tocó — no tiene sentido ofrecerle un modo de corrección
  a una categoría que nunca cobra ni devuelve nada.
- `_DialogoDevolucion`: el texto informativo "Depósito original: ..."
  suma un tercer caso ("Ajuste (…), no se cobró nada pero corresponde
  reintegrarlo") y `casilla_reintegro` arranca tildada tanto para
  Abonado como para Ajuste (antes solo `DepositoCobrado`).
- `texto_estado_deposito` (`app/negocio/llaves.py`) suma el parámetro
  `ajuste_sin_cobro` y devuelve "Ajuste" — usado en la columna 2 de
  "Stock de llaves por profesional" (antes solo Abonado/Bonificado).

Tests nuevos: `tests/test_llaves.py`
(`test_asignar_llave_con_ajuste_no_genera_cargo_pero_guarda_monto`,
`test_asignar_llave_con_ajuste_y_monto_manual_distinto_al_default`,
`test_devolver_llave_asignada_con_ajuste_reintegra_el_monto_guardado` —
confirma explícitamente que `devolver_llave` no necesitó tocarse);
`tests/test_gui_llaves.py`
(`test_dialogo_asignar_ofrece_ajuste_con_monto_habilitado_y_sin_
cobrar`, `test_asignar_con_ajuste_no_genera_cargo_especial`, `test_
dialogo_devolucion_muestra_ajuste_y_pretilda_reintegro`). pyflakes
limpio en `app/negocio/llaves.py`, `app/gui/pantallas/llaves.py`,
`app/db/migraciones.py` y los dos archivos de test tocados. Suite
conjunta de `test_llaves.py`/`test_gui_llaves.py`/`test_migraciones.
py`: 196 passed. Suite más amplia (`test_balance.py`/`test_mensajes.
py`/`test_gui_pagos.py`/`test_gui_novedades.py`, por los distintos
lugares que leen columnas de `LlaveMovimiento`): 342 passed, sin
fallos nuevos. Captura de pantalla offscreen (con `hoja_estilos()`
aplicada) confirmó visualmente el combo con las tres opciones y "Monto
cobrado" habilitado con Ajuste seleccionado.


## Llaves: diálogo Asignar — bug real, el depósito no arrancaba siempre en "Abonado"

Uno de cuatro pedidos sueltos de la clienta en un mismo mensaje (ver también
reservas.md/disponibilidad.md para los otros tres de ese mismo mensaje).

Investigado: `combo_profesional` en `_DialogoAsignar` usa
`_opciones_profesional` (jerarquía de categoría B/R/A/E/X/C), así que
con algún profesional B en el sistema, el combo arranca
seleccionándolo a ÉL — y `_al_cambiar_profesional()`, llamada al final
de `__init__` para dejar el estado inicial coherente, fuerza
"Bonificado" y deshabilita el combo apenas se abre el diálogo, SIN que
el operador haya tocado nada todavía. El diálogo parecía arrancar en
"Bonificado" en vez de "Abonado" siempre que hubiera algún B, que es
el caso común.

**Fix:** se saca la llamada a `_al_cambiar_profesional()` del final de
`__init__` — el combo "Depósito" se queda en su default hardcodeado
("Abonado", habilitado) hasta que el operador elija un profesional a
propósito (sigue conectada a `combo_profesional.currentIndexChanged`,
así que cualquier cambio real de selección sigue forzando "Bonificado"
para un B, como siempre). Red de protección agregada en `accept()`
(override nuevo): vuelve a evaluar `_al_cambiar_profesional()` justo
antes de cerrar con Aceptado — cubre el caso de que el operador deje
el default (un B) sin tocar el combo y confirme directo, donde Qt
nunca dispara `currentIndexChanged` (el índice nunca cambió).

Tests: `tests/test_gui_llaves.py`:
`test_dialogo_asignar_fuerza_bonificado_para_categoria_b` reescrito
para ejercitar un cambio real de selección (pasa primero por R, ya que
B queda preseleccionado por default); nuevos
`test_dialogo_asignar_arranca_en_abonado_aunque_el_default_profesional_sea_categoria_b`
y
`test_dialogo_asignar_corrige_a_bonificado_al_confirmar_sin_tocar_el_combo`.


## Llaves: Asignar precarga el profesional filtrado en "Movimientos de llaves"

Tercer pedido de la misma ronda de "Centro de mensajería: dos bugs reales
(violeta con plazo automático, R sin reservas vigentes)" (ver
`docs/historial/grilla_mensajeria.md`).

`_DialogoAsignar` (`app/gui/pantallas/llaves.py`) suma el parámetro
`id_profesional_default` — si viene con un id, el combo "Profesional"
arranca en ESE profesional (en vez de en el primero de la jerarquía de
categorías de siempre). `_PanelLlaves._asignar` se lo pasa desde
`self.combo_filtro_movimientos.currentData()` — con el filtro en "Todos
los profesionales" (`None`), el diálogo se comporta exactamente igual
que antes.

Tests nuevos en `tests/test_gui_llaves.py`:
`test_asignar_con_filtro_de_movimientos_activo_precarga_ese_
profesional`, `test_asignar_sin_filtro_de_movimientos_no_precarga_
ningun_profesional` (confirma que sin filtro, o pasando `None` a
propósito, el combo queda igual que sin el parámetro nuevo).

pyflakes limpio en `app/negocio/liquidaciones.py`, `app/negocio/
mensajeria.py`, `app/gui/pantallas/mensajeria.py`, `app/gui/pantallas/
llaves.py` y los tres archivos de test tocados. Suite conjunta de
`test_liquidaciones.py`/`test_mensajeria_negocio.py`/`test_gui_
mensajeria.py`/`test_gui_llaves.py`/`test_llaves.py`/`test_liquidacion_
simulada.py`/`test_avance_mes.py`: 342 passed, 3 failed — los 3 son los
ya documentados de `test_avance_mes.py` por el reloj real del sandbox
(ver "Fallos conocidos del sandbox/contenedor" más arriba), confirmado
reproduciéndolos igual con `git stash`, ajenos a esta ronda.


## Llaves y otros conceptos: carteles de proceso exitoso en todos los casos

Pedido explícito de la clienta:

> "Agregame en las solapas de ese formulario los carteles de alerta de
> proceso exitoso en todos los casos."

Investigado (`app/gui/pantallas/llaves.py`/`novedades.py`): de las tres
solapas, "Estado de cuenta" es de solo lectura (sin ninguna acción que
pudiera necesitar un cartel) y "Registro de cargos especiales" ya tenía
el cartel en "Crear"/"Modificar" — solo faltaba en "Eliminar". La que
de verdad no tenía ninguno era "Movimientos y tenencias de llaves": de
sus nueve acciones, solo "Asignar"/"Registrar devolución"/"Registrar
pérdida" ya avisaban (ronda anterior, punto #1.11) — "Nuevo tipo de
llave", "Editar tipo de llave", "Eliminar tipo de llave", "Agregar
acceso de llave", "Eliminar acceso de llave" e "Ingresar copia al
stock" quedaban mudos.

Se suma `QMessageBox.information(...)` al final de esas seis acciones
(mismo texto "{Acción} con éxito.", mismo criterio que el resto del
sistema) y una más en "Eliminar cargo especial" (`_PanelCargosEspeciales.
_eliminar`, `novedades.py`) — ningún cambio de comportamiento más allá
del cartel nuevo.

Tests nuevos: `tests/test_gui_llaves.py` (6: uno por cada acción nueva,
mismo patrón que el ya existente `test_asignar_con_exito_muestra_
alerta` — monkeypatch de `QMessageBox.information` capturando llamadas);
`tests/test_gui_novedades.py` (`test_eliminar_cargo_especial_muestra_
alerta_de_exito`). pyflakes limpio en los cuatro archivos. Suite de
`test_gui_llaves.py`/`test_gui_novedades.py`: 257 passed.

